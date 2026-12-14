"""文书生成 API：类型列表、生成、预览、docx 下载。"""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.cases import get_case_or_404
from app.core.db import get_db
from app.core.llm import LLMNotConfiguredError
from app.models import GeneratedDoc
from app.services.docgen import DOC_TYPES, generate_doc

router = APIRouter()


def _doc_out(d: GeneratedDoc) -> dict:
    return {"id": d.id, "case_id": d.case_id, "doc_type": d.doc_type,
            "title": d.title, "created_at": d.created_at.isoformat()}


@router.get("/types")
def list_types():
    return [{"key": k, "label": v["label"]} for k, v in DOC_TYPES.items()]


class GenerateReq(BaseModel):
    case_id: int
    doc_type: str
    extra_text: str = ""


@router.post("/generate")
def generate(req: GenerateReq, db: Session = Depends(get_db)):
    case = get_case_or_404(db, req.case_id)
    try:
        record = generate_doc(db, case, req.doc_type, req.extra_text)
    except LLMNotConfiguredError as e:
        raise HTTPException(503, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:  # noqa: BLE001
        raise HTTPException(502, f"AI 服务调用失败: {e}")
    return {**_doc_out(record), "content": record.content}


@router.get("")
def list_docs(case_id: int | None = None, db: Session = Depends(get_db)):
    stmt = select(GeneratedDoc).order_by(GeneratedDoc.id.desc())
    if case_id is not None:
        stmt = stmt.where(GeneratedDoc.case_id == case_id)
    return [_doc_out(d) for d in db.scalars(stmt)]


@router.get("/{doc_id}")
def get_doc(doc_id: int, db: Session = Depends(get_db)):
    record = db.get(GeneratedDoc, doc_id)
    if not record:
        raise HTTPException(404, "文书不存在")
    return {**_doc_out(record), "content": record.content}


@router.get("/{doc_id}/download")
def download(doc_id: int, db: Session = Depends(get_db)):
    record = db.get(GeneratedDoc, doc_id)
    if not record or not Path(record.filepath).exists():
        raise HTTPException(404, "文书文件不存在")
    return FileResponse(record.filepath, filename=f"{record.title}.docx",
                        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document")