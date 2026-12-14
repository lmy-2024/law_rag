"""文档解析：PDF(PyMuPDF) / DOCX(python-docx) / TXT / MD。"""
from pathlib import Path

SUPPORTED_EXTS = {".pdf", ".docx", ".txt", ".md"}


def load_file(path: str | Path) -> str:
    path = Path(path)
    ext = path.suffix.lower()
    if ext not in SUPPORTED_EXTS:
        raise ValueError(f"不支持的文件类型: {ext}（支持 {', '.join(sorted(SUPPORTED_EXTS))}）")
    if ext == ".pdf":
        import pymupdf

        with pymupdf.open(path) as doc:
            return "\n".join(page.get_text() for page in doc)
    if ext == ".docx":
        from docx import Document as DocxDocument

        doc = DocxDocument(str(path))
        parts = [p.text for p in doc.paragraphs if p.text.strip()]
        for table in doc.tables:
            for row in table.rows:
                parts.append(" | ".join(c.text for c in row.cells))
        return "\n".join(parts)
    return path.read_text(encoding="utf-8", errors="ignore")