"""知识库管理 API：集合、文档上传/列表/删除、混合检索测试。"""
import tempfile
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.core.vectorstore import COLLECTIONS, collection_stats
from app.models import Document
from app.rag.loader import SUPPORTED_EXTS
from app.rag.retriever import hybrid_search
from app.services.ingest import delete_document, ingest_file

router = APIRouter()


def _doc_out(d: Document) -> dict:
    return {"id": d.id, "collection": d.collection, "filename": d.filename,
            "doc_type": d.doc_type, "chunk_count": d.chunk_count, "status": d.status,
            "error": d.error, "created_at": d.created_at.isoformat()}


@router.get("/collections")
def list_collections():
    return [{"key": k, **v, "chunk_count": collection_stats(k)} for k, v in COLLECTIONS.items()]


@router.get("/documents")
def list_documents(collection: str | None = None, db: Session = Depends(get_db)):
    stmt = select(Document).order_by(Document.id.desc())
    if collection:
        stmt = stmt.where(Document.collection == collection)
    return [_doc_out(d) for d in db.scalars(stmt)]


@router.post("/documents")
async def upload_document(
    file: UploadFile = File(...),
    collection: str = Form(...),
    doc_type: str | None = Form(None),
    db: Session = Depends(get_db),
):
    if collection not in COLLECTIONS:
        raise HTTPException(400, f"未知知识库集合: {collection}")
    suffix = Path(file.filename or "").suffix.lower()
    if suffix not in SUPPORTED_EXTS:
        raise HTTPException(400, f"不支持的文件类型: {suffix}")
    with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
        tmp.write(await file.read())
        tmp_path = tmp.name
    try:
        doc = ingest_file(db, tmp_path, collection, filename=file.filename, doc_type=doc_type)
    finally:
        Path(tmp_path).unlink(missing_ok=True)
    if doc.status == "failed":
        raise HTTPException(422, f"文档解析失败: {doc.error}")
    return _doc_out(doc)


@router.delete("/documents/{doc_id}")
def remove_document(doc_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, doc_id)
    if not doc:
        raise HTTPException(404, "文档不存在")
    delete_document(db, doc)
    return {"ok": True}


class SearchReq(BaseModel):
    query: str = Field(min_length=1)
    collections: list[str] | None = None
    top_k: int | None = Field(default=None, ge=1, le=20)


@router.post("/search")
def search(req: SearchReq):
    hits = hybrid_search(req.query, req.collections, req.top_k)
    return {"query": req.query, "hits": hits}