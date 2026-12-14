"""混合检索与入库/删除集成测试（假 embedding，无需真实模型）。"""
from app.models import Document
from app.rag.retriever import hybrid_search
from app.services.ingest import delete_document, ingest_file


def test_ingest_and_hybrid_search(db, sample_statute):
    doc = ingest_file(db, sample_statute, "laws")
    assert doc.status == "ready"
    assert doc.chunk_count == 2

    hits = hybrid_search("借款逾期利息", ["laws"], 3)
    assert hits, "混合检索应有召回"
    assert any("第六百七十六条" in h["source"] for h in hits)
    assert all(h["collection"] == "laws" for h in hits)
    assert hits[0]["rrf_score"] > 0


def test_delete_document_cleans_vectors(db, sample_statute):
    for old in db.query(Document).all():
        delete_document(db, old)
    doc = ingest_file(db, sample_statute, "laws")
    delete_document(db, doc)
    assert db.get(Document, doc.id) is None
    assert hybrid_search("借款逾期利息", ["laws"], 3) == []


def test_unknown_collection_rejected(db, sample_statute):
    import pytest

    with pytest.raises(ValueError):
        ingest_file(db, sample_statute, "not_exist")