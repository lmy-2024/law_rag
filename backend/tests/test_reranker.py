"""精排层测试：模型定位规则 + hybrid_search 精排开关行为（假 reranker，不触网）。"""
from types import SimpleNamespace

import pytest

import app.core.reranker as rr
from app.config import get_settings
from app.models import Document
from app.rag.retriever import hybrid_search
from app.services.ingest import delete_document, ingest_file


@pytest.fixture()
def clean_kb(db):
    """前后双向清理知识库，避免与其他测试文件互相残留。"""
    def _clean():
        for old in db.query(Document).all():
            delete_document(db, old)
    _clean()
    yield db
    _clean()


def test_rerank_local_path_passthrough(monkeypatch, tmp_path):
    model_dir = tmp_path / "my-reranker"
    model_dir.mkdir()
    monkeypatch.setattr(rr, "get_settings", lambda: SimpleNamespace(
        rerank_model=str(model_dir), embedding_local_source="modelscope"))
    assert rr.resolve_rerank_model() == str(model_dir)


def test_rerank_hf_source_keeps_model_id(monkeypatch):
    monkeypatch.setattr(rr, "get_settings", lambda: SimpleNamespace(
        rerank_model="BAAI/bge-reranker-v2-m3", embedding_local_source="hf"))
    assert rr.resolve_rerank_model() == "BAAI/bge-reranker-v2-m3"


def test_rerank_modelscope_downloads_to_cache(monkeypatch, tmp_path):
    called = {}

    def fake_download(model_id, cache_dir, endpoint):
        called.update(model=model_id, cache=cache_dir, endpoint=endpoint)
        return tmp_path / "reranker"

    monkeypatch.setattr("app.core.model_hub.download_model", fake_download)
    monkeypatch.setattr(rr, "get_settings", lambda: SimpleNamespace(
        rerank_model="BAAI/bge-reranker-v2-m3", embedding_local_source="modelscope",
        modelscope_cache_dir=tmp_path / "ms", modelscope_endpoint="https://ms.example"))
    assert rr.resolve_rerank_model() == str(tmp_path / "reranker")
    assert called == {"model": "BAAI/bge-reranker-v2-m3", "cache": tmp_path / "ms",
                      "endpoint": "https://ms.example"}


class FakeReranker:
    """按 chunk 中"逾期"出现次数打分：确定性验证精排重排效果。"""

    def predict(self, pairs, show_progress_bar=False):
        return [float(doc.count("逾期")) for _, doc in pairs]


def test_hybrid_search_rerank_reorders(clean_kb, sample_statute, monkeypatch):
    db = clean_kb
    ingest_file(db, sample_statute, "laws")
    s = get_settings()
    monkeypatch.setattr(s, "rerank_enabled", True)
    monkeypatch.setattr(s, "rerank_candidates", 10)
    monkeypatch.setattr(rr, "get_reranker", lambda: FakeReranker())

    hits = hybrid_search("借款逾期利息", ["laws"], 3)
    assert hits
    assert all("rerank_score" in h for h in hits)
    scores = [h["rerank_score"] for h in hits]
    assert scores == sorted(scores, reverse=True)
    # 含"逾期"的第六百七十六条应被精排到最前
    assert "第六百七十六条" in hits[0]["source"]


def test_hybrid_search_rerank_disabled(clean_kb, sample_statute, monkeypatch):
    db = clean_kb
    ingest_file(db, sample_statute, "laws")
    monkeypatch.setattr(get_settings(), "rerank_enabled", False)
    hits = hybrid_search("借款逾期利息", ["laws"], 3)
    assert hits
    assert all("rerank_score" not in h for h in hits)