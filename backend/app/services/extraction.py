"""案件要素抽取：LLM 按 JSON schema 抽取，结果落库可人工修正。"""
import json

from sqlalchemy.orm import Session

from app.core.llm import extract_json, get_llm
from app.models import Case
from app.services.prompts import render


def extract_elements(db: Session, case: Case) -> dict:
    prompt = render("extraction", case_text=case.raw_text)
    reply = get_llm().invoke(prompt).content
    elements = extract_json(reply)
    if not isinstance(elements, dict):
        raise ValueError("要素抽取结果格式异常")
    case.elements = elements
    db.commit()
    return elements


def elements_summary(case: Case) -> str:
    """案件要素的文本摘要，供检索与下游提示词使用。"""
    if case.elements:
        return json.dumps(case.elements, ensure_ascii=False)
    return case.raw_text[:800]