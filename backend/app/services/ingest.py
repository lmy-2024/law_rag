"""文档入库服务：保存原文件 → 解析 → 切分 → 向量化入 Chroma，API 与导入脚本共用。"""
import shutil
import uuid
from pathlib import Path

from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.vectorstore import COLLECTIONS, delete_document_chunks, get_vectorstore
from app.models import Document
from app.rag.loader import load_file
from app.rag.splitter import split_document


def index_document(doc: Document) -> int:
    """解析 doc.filepath → 切分 → 写入 Chroma，返回 chunk 数（入库与重建索引共用）。"""
    text = load_file(Path(doc.filepath))
    chunks = split_document(text, doc.filename, doc.doc_type)
    if not chunks:
        raise ValueError("文档内容为空或无法解析")
    ids, texts, metas = [], [], []
    for i, c in enumerate(chunks):
        chunk_id = f"doc_{doc.id}_{i}"
        meta = {**c["metadata"], "doc_id": doc.id, "chunk_id": chunk_id,
                "filename": doc.filename, "doc_type": doc.doc_type,
                "collection": doc.collection}
        ids.append(chunk_id)
        texts.append(c["content"])
        metas.append(meta)
    get_vectorstore(doc.collection).add_texts(texts, metadatas=metas, ids=ids)
    return len(chunks)


def ingest_file(db: Session, src_path: str | Path, collection: str,
                filename: str | None = None, doc_type: str | None = None) -> Document:
    """入库单个文件，失败时记录 status=failed 与错误信息。"""
    s = get_settings()
    if collection not in COLLECTIONS:
        raise ValueError(f"未知知识库集合: {collection}")
    src_path = Path(src_path)
    filename = filename or src_path.name
    doc_type = doc_type or COLLECTIONS[collection]["default_doc_type"]

    stored = s.upload_dir / f"{uuid.uuid4().hex}_{filename}"
    shutil.copyfile(src_path, stored)
    doc = Document(collection=collection, filename=filename, filepath=str(stored),
                   doc_type=doc_type, status="parsing")
    db.add(doc)
    db.commit()
    db.refresh(doc)

    try:
        doc.chunk_count = index_document(doc)
        doc.status = "ready"
    except Exception as e:  # noqa: BLE001 入库失败需落库可查
        doc.status = "failed"
        doc.error = str(e)[:500]
    db.commit()
    db.refresh(doc)
    return doc


def delete_document(db: Session, doc: Document) -> None:
    delete_document_chunks(doc.collection, doc.id)
    Path(doc.filepath).unlink(missing_ok=True)
    db.delete(doc)
    db.commit()