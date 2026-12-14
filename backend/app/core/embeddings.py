"""Embedding 工厂：默认本地 bge 系列（数据不出网，可从 ModelScope 下载），可切换云端 OpenAI 兼容接口。"""
import os
from functools import lru_cache
from pathlib import Path

from langchain_core.embeddings import Embeddings

from app.config import get_settings


def resolve_local_model() -> str:
    """定位本地模型目录：已是本地路径则直接用；modelscope 源先下载再返回目录。"""
    s = get_settings()
    if Path(s.embedding_model).exists():
        return s.embedding_model
    if s.embedding_local_source != "modelscope":
        return s.embedding_model  # 交给 sentence-transformers 走 HuggingFace 镜像下载
    from app.core.model_hub import download_model

    return str(download_model(s.embedding_model, s.modelscope_cache_dir,
                              s.modelscope_endpoint))


@lru_cache
def get_embeddings() -> Embeddings:
    s = get_settings()
    if s.embedding_provider == "openai_compat":
        from langchain_openai import OpenAIEmbeddings

        return OpenAIEmbeddings(
            base_url=s.embedding_base_url or s.openai_base_url,
            api_key=s.embedding_api_key or s.openai_api_key,
            model=s.embedding_model,
            check_embedding_ctx_length=False,  # 兼容非 OpenAI 官方服务
        )
    # 本地模型：modelscope 源经 model_hub 下载，缓存在 data/models_cache
    os.environ.setdefault("HF_ENDPOINT", s.hf_endpoint)
    from langchain_huggingface import HuggingFaceEmbeddings

    return HuggingFaceEmbeddings(
        model_name=resolve_local_model(),
        cache_folder=str(s.models_cache_dir),
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )