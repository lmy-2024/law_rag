"""全局配置：读取仓库根目录 .env，集中管理模型、检索与存储参数。"""
from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=REPO_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    app_name: str = "法律 RAG 知识库"
    api_token: str = ""

    # LLM
    llm_provider: str = "openai_compat"  # openai_compat / ollama / mock
    openai_base_url: str = "https://api.deepseek.com/v1"
    openai_api_key: str = ""
    llm_model: str = "deepseek-chat"
    ollama_base_url: str = "http://localhost:11434/v1"
    ollama_model: str = "qwen2.5:7b"
    llm_temperature: float = 0.2
    llm_timeout: int = 120

    # Embedding
    embedding_provider: str = "local"  # local / openai_compat
    embedding_model: str = "BAAI/bge-m3"
    embedding_local_source: str = "modelscope"  # local 时模型来源: modelscope / hf
    modelscope_endpoint: str = "https://modelscope.cn"
    embedding_base_url: str = ""
    embedding_api_key: str = ""
    hf_endpoint: str = "https://hf-mirror.com"  # 仅 embedding_local_source=hf 时生效

    # 精排（交叉编码器，可选增强层；模型来源沿用 embedding_local_source）
    rerank_enabled: bool = False
    rerank_model: str = "BAAI/bge-reranker-v2-m3"
    rerank_candidates: int = 20  # RRF 融合后取前 N 个候选送精排
    rerank_max_length: int = 512  # 精排截断长度（CPU 延迟与长文精度的权衡）

    # 检索
    chunk_size: int = 500
    chunk_overlap: int = 80
    retrieval_top_k: int = 6
    rrf_k: int = 60

    # 存储
    data_dir: Path = REPO_ROOT / "data"

    @property
    def upload_dir(self) -> Path:
        return self.data_dir / "uploads"

    @property
    def generated_dir(self) -> Path:
        return self.data_dir / "generated"

    @property
    def chroma_dir(self) -> Path:
        return self.data_dir / "chroma"

    @property
    def models_cache_dir(self) -> Path:
        return self.data_dir / "models_cache"

    @property
    def modelscope_cache_dir(self) -> Path:
        return self.models_cache_dir / "modelscope"

    @property
    def sqlite_path(self) -> Path:
        return self.data_dir / "law_rag.db"

    def ensure_dirs(self) -> None:
        for p in (self.data_dir, self.upload_dir, self.generated_dir,
                  self.chroma_dir, self.models_cache_dir, self.modelscope_cache_dir):
            p.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()