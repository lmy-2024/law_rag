"""pytest 全局配置：隔离数据目录 + mock LLM + 确定性假 embedding（不依赖真实模型）。"""
import os
import tempfile
from pathlib import Path

# 必须在导入 app 之前设置环境
_TMP = tempfile.mkdtemp(prefix="law_rag_test_")
os.environ["DATA_DIR"] = _TMP
os.environ["LLM_PROVIDER"] = "mock"
os.environ["EMBEDDING_PROVIDER"] = "local"
os.environ["RERANK_ENABLED"] = "false"  # 隔离真实 .env：测试不加载精排模型

import pytest  # noqa: E402
from langchain_core.embeddings import Embeddings  # noqa: E402


class FakeEmbeddings(Embeddings):
    """字符直方图向量：无需下载模型，中文重叠文本仍有相似度。"""

    dim = 64

    def _vec(self, text: str) -> list[float]:
        v = [0.0] * self.dim
        for ch in text:
            v[ord(ch) % self.dim] += 1.0
        norm = sum(x * x for x in v) ** 0.5 or 1.0
        return [x / norm for x in v]

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._vec(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vec(text)


@pytest.fixture(autouse=True)
def _fake_embeddings(monkeypatch):
    import app.core.vectorstore as vs

    monkeypatch.setattr(vs, "get_embeddings", lambda: FakeEmbeddings())
    yield


@pytest.fixture()
def db():
    from app.core.db import SessionLocal, init_db

    init_db()
    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture()
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture()
def sample_statute(tmp_path: Path) -> Path:
    p = tmp_path / "中华人民共和国民法典(节选).txt"
    p.write_text(
        "中华人民共和国民法典（节选）\n\n"
        "第六百六十七条 借款合同是借款人向贷款人借款，到期返还借款并支付利息的合同。\n\n"
        "第六百七十六条 借款人未按照约定的期限返还借款的，应当按照约定或者国家有关规定支付逾期利息。\n",
        encoding="utf-8",
    )
    return p