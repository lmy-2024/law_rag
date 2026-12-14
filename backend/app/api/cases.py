"""案件管理 API：创建/列表/详情/修改（含要素人工修正）/删除。"""
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import get_db
from app.models import Case, GeneratedDoc

router = APIRouter()


def _case_out(c: Case, full: bool = False) -> dict:
    data = {"id": c.id, "title": c.title,
            "dispute_type": (c.elements or {}).get("dispute_type", ""),
            "has_elements": c.elements is not None,
            "has_disputes": c.disputes is not None,
            "has_similar": c.similar_cases is not None,
            "created_at": c.created_at.isoformat(), "updated_at": c.updated_at.isoformat()}
    if full:
        data.update({"raw_text": c.raw_text, "elements": c.elements,
                     "disputes": c.disputes, "similar_cases": c.similar_cases})
    return data


def get_case_or_404(db: Session, case_id: int) -> Case:
    case = db.get(Case, case_id)
    if not case:
        raise HTTPException(404, "案件不存在")
    return case


class CaseCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    raw_text: str = Field(min_length=10)


class CaseUpdate(BaseModel):
    title: str | None = None
    raw_text: str | None = None
    elements: dict | None = None


@router.get("")
def list_cases(db: Session = Depends(get_db)):
    return [_case_out(c) for c in db.scalars(select(Case).order_by(Case.id.desc()))]


@router.post("")
def create_case(req: CaseCreate, db: Session = Depends(get_db)):
    case = Case(title=req.title, raw_text=req.raw_text)
    db.add(case)
    db.commit()
    db.refresh(case)
    return _case_out(case, full=True)


@router.get("/{case_id}")
def get_case(case_id: int, db: Session = Depends(get_db)):
    return _case_out(get_case_or_404(db, case_id), full=True)


@router.put("/{case_id}")
def update_case(case_id: int, req: CaseUpdate, db: Session = Depends(get_db)):
    case = get_case_or_404(db, case_id)
    if req.title is not None:
        case.title = req.title
    if req.raw_text is not None:
        case.raw_text = req.raw_text
    if req.elements is not None:
        case.elements = req.elements
    db.commit()
    db.refresh(case)
    return _case_out(case, full=True)


@router.delete("/{case_id}")
def delete_case(case_id: int, db: Session = Depends(get_db)):
    case = get_case_or_404(db, case_id)
    for doc in db.scalars(select(GeneratedDoc).where(GeneratedDoc.case_id == case_id)):
        Path(doc.filepath).unlink(missing_ok=True)
        db.delete(doc)
    db.delete(case)
    db.commit()
    return {"ok": True}