"""Embedding 工厂：默认本地 bge-small-zh（数据不出网），可切换云端 OpenAI 兼容接口。"""
import os
from functools import lru_cache

from langchain_core.embeddings import Embeddings

from app.config import get_settings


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
    # 本地模型：经 hf-mirror 下载，缓存在 data/models_cache
    os.environ.setdefault("HF_ENDPOINT", s.hf_endpoint)
    from langchain_huggingface import HuggingFaceEmbeddings

    return HuggingFaceEmbeddings(
        model_name=s.embedding_model,
        cache_folder=str(s.models_cache_dir),
        model_kwargs={"device": "cpu"},
        encode_kwargs={"normalize_embeddings": True},
    )