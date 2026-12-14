"""Reranker 工厂：bge-reranker-v2-m3 交叉编码器精排，懒加载，CPU 推理。

模型来源沿用 EMBEDDING_LOCAL_SOURCE：modelscope 经 model_hub 下载（约 2.2GB，
跳过 onnx/imgs），hf 走镜像；也可直接配置为已下载的本地目录。
首次开启精排的检索才会触发下载/加载，关闭时零开销。
"""
import os
from functools import lru_cache
from pathlib import Path

from app.config import get_settings


def resolve_rerank_model() -> str:
    """定位精排模型目录：已是本地路径则直接用；modelscope 源先下载再返回目录。"""
    s = get_settings()
    if Path(s.rerank_model).exists():
        return s.rerank_model
    if s.embedding_local_source != "modelscope":
        return s.rerank_model  # 交给 sentence-transformers 走 HuggingFace 镜像下载
    from app.core.model_hub import download_model

    return str(download_model(s.rerank_model, s.modelscope_cache_dir,
                              s.modelscope_endpoint))


@lru_cache
def get_reranker():
    """CrossEncoder 懒加载单例：(query, chunk) 成对编码打分，精度高于双编码器。"""
    s = get_settings()
    os.environ.setdefault("HF_ENDPOINT", s.hf_endpoint)
    from sentence_transformers import CrossEncoder

    return CrossEncoder(
        resolve_rerank_model(),
        device="cpu",
        max_length=s.rerank_max_length,
    )