"""按当前 .env 的 embedding 重建全部向量索引：python scripts/reindex.py（backend 目录运行）。

换 embedding 模型（如 bge-small-zh-v1.5 → bge-m3，512→1024 维）、改切分参数后必须运行：
集合按维度绑定，旧向量无法与新模型混用。
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.db import SessionLocal, init_db  # noqa: E402
from app.core.vectorstore import COLLECTIONS, reset_collection  # noqa: E402
from app.models import Document  # noqa: E402
from app.services.ingest import index_document  # noqa: E402


def main() -> None:
    init_db()
    db = SessionLocal()
    try:
        used = {c for (c,) in db.query(Document.collection).distinct()} & set(COLLECTIONS)
        for key in sorted(used or COLLECTIONS):
            reset_collection(key)
        print(f"已清空集合: {', '.join(sorted(used or COLLECTIONS))}")

        docs = db.query(Document).order_by(Document.id).all()
        for doc in docs:
            if doc.collection not in COLLECTIONS:
                continue
            try:
                doc.chunk_count = index_document(doc)
                doc.status = "ready"
                doc.error = ""
            except Exception as e:  # noqa: BLE001 重建失败需落库可查
                doc.status = "failed"
                doc.error = str(e)[:500]
            db.commit()
            print(f"[{doc.status}] {doc.collection}/{doc.filename} -> {doc.chunk_count} chunks")
        print(f"重建完成，共 {len(docs)} 个文档。")
    finally:
        db.close()


if __name__ == "__main__":
    main()
