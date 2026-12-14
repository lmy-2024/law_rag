"""一键导入 sample_data 示例数据：python scripts/import_samples.py（在 backend 目录运行）。"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.db import SessionLocal, init_db  # noqa: E402
from app.services.ingest import ingest_file  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
SAMPLE_DIR = REPO_ROOT / "sample_data"
# 子目录 -> 知识库集合
DIR_COLLECTION = {"laws": "laws", "interpretations": "interpretations",
                  "cases": "cases", "mediation": "mediation"}


def main() -> None:
    init_db()
    db = SessionLocal()
    total = 0
    try:
        for sub, collection in DIR_COLLECTION.items():
            folder = SAMPLE_DIR / sub
            if not folder.exists():
                continue
            for path in sorted(folder.iterdir()):
                if path.suffix.lower() not in {".txt", ".md", ".pdf", ".docx"}:
                    continue
                doc = ingest_file(db, path, collection)
                print(f"[{doc.status}] {collection}/{path.name} -> {doc.chunk_count} chunks")
                total += 1
    finally:
        db.close()
    print(f"导入完成，共 {total} 个文档。")


if __name__ == "__main__":
    main()