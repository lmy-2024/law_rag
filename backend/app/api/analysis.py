"""案件分析 API：要素抽取 / 争议焦点识别 / 类案检索。"""
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.cases import get_case_or_404
from app.core.db import get_db
from app.core.llm import LLMNotConfiguredError
from app.services.dispute import identify_disputes
from app.services.extraction import extract_elements
from app.services.similar_case import search_similar

router = APIRouter()


def _run(fn, db: Session, case_id: int):
    case = get_case_or_404(db, case_id)
    try:
        return fn(db, case)
    except LLMNotConfiguredError as e:
        raise HTTPException(503, str(e))
    except ValueError as e:
        raise HTTPException(502, f"AI 结果解析失败: {e}")
    except Exception as e:  # noqa: BLE001 模型/网络异常统一转 502
        raise HTTPException(502, f"AI 服务调用失败: {e}")


@router.post("/{case_id}/extract")
def extract(case_id: int, db: Session = Depends(get_db)):
    return _run(extract_elements, db, case_id)


@router.post("/{case_id}/disputes")
def disputes(case_id: int, db: Session = Depends(get_db)):
    return _run(identify_disputes, db, case_id)


@router.post("/{case_id}/similar")
def similar(case_id: int, db: Session = Depends(get_db)):
    return _run(search_similar, db, case_id)