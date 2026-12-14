"""Chroma 向量库管理：四个知识库集合，嵌入式持久化，无需外部服务。"""
from functools import lru_cache

import chromadb
from langchain_chroma import Chroma

from app.config import get_settings
from app.core.embeddings import get_embeddings

# 知识库集合注册表：key -> 展示信息
COLLECTIONS: dict[str, dict] = {
    "laws": {"label": "法律法规", "description": "法律、行政法规、地方性法规等法条原文", "default_doc_type": "statute"},
    "interpretations": {"label": "司法解释", "description": "最高法/最高检司法解释与指导性文件", "default_doc_type": "statute"},
    "cases": {"label": "类案案例", "description": "裁判文书与典型案例，用于类案检索", "default_doc_type": "case"},
    "mediation": {"label": "调解案例", "description": "人民调解典型案例与调解方案", "default_doc_type": "case"},
}


def collection_name(key: str) -> str:
    if key not in COLLECTIONS:
        raise ValueError(f"未知知识库集合: {key}")
    return f"kb_{key}"


@lru_cache
def get_chroma_client() -> chromadb.ClientAPI:
    s = get_settings()
    s.ensure_dirs()
    return chromadb.PersistentClient(path=str(s.chroma_dir))


def get_vectorstore(key: str) -> Chroma:
    """LangChain 向量库句柄（同一进程内共享底层 client）。"""
    return Chroma(
        client=get_chroma_client(),
        collection_name=collection_name(key),
        embedding_function=get_embeddings(),
    )


def delete_document_chunks(key: str, doc_id: int) -> None:
    col = get_chroma_client().get_or_create_collection(collection_name(key))
    col.delete(where={"doc_id": doc_id})


def collection_stats(key: str) -> int:
    col = get_chroma_client().get_or_create_collection(collection_name(key))
    return col.count()