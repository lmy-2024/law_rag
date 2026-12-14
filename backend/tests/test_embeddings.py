"""本地模型定位与 ModelScope 下载筛选规则测试（不触网）。"""
from types import SimpleNamespace

import app.core.embeddings as emb
from app.core.model_hub import _wanted


def test_local_path_passthrough(monkeypatch, tmp_path):
    model_dir = tmp_path / "my-model"
    model_dir.mkdir()
    monkeypatch.setattr(emb, "get_settings", lambda: SimpleNamespace(
        embedding_model=str(model_dir), embedding_local_source="modelscope"))
    assert emb.resolve_local_model() == str(model_dir)


def test_hf_source_keeps_model_id(monkeypatch):
    monkeypatch.setattr(emb, "get_settings", lambda: SimpleNamespace(
        embedding_model="BAAI/bge-m3", embedding_local_source="hf"))
    assert emb.resolve_local_model() == "BAAI/bge-m3"


def test_modelscope_source_downloads_to_cache(monkeypatch, tmp_path):
    called = {}

    def fake_download(model_id, cache_dir, endpoint):
        called.update(model=model_id, cache=cache_dir, endpoint=endpoint)
        return tmp_path / "bge-m3"

    monkeypatch.setattr("app.core.model_hub.download_model", fake_download)
    monkeypatch.setattr(emb, "get_settings", lambda: SimpleNamespace(
        embedding_model="BAAI/bge-m3", embedding_local_source="modelscope",
        modelscope_cache_dir=tmp_path / "ms", modelscope_endpoint="https://ms.example"))
    assert emb.resolve_local_model() == str(tmp_path / "bge-m3")
    assert called == {"model": "BAAI/bge-m3", "cache": tmp_path / "ms",
                      "endpoint": "https://ms.example"}


def test_wanted_skips_onnx_and_images():
    assert _wanted("config.json")
    assert _wanted("1_Pooling/config.json")
    assert _wanted("pytorch_model.bin")
    assert not _wanted("onnx/model.onnx_data")
    assert not _wanted("imgs/long.jpg")
