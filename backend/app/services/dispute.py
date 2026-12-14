"""争议焦点识别：要素 + RAG 法律依据 → LLM 生成焦点列表（附引用）。"""
from sqlalchemy.orm import Session

from app.core.llm import extract_json, get_llm
from app.models import Case
from app.rag.retriever import format_context, hybrid_search
from app.services.extraction import elements_summary, extract_elements
from app.services.prompts import render


def _refs(hits: list[dict]) -> list[dict]:
    return [{"source": h["source"], "collection": h["collection"],
             "collection_label": h["collection_label"], "content": h["content"]} for h in hits]


def identify_disputes(db: Session, case: Case) -> dict:
    if not case.elements:
        extract_elements(db, case)
    elements_text = elements_summary(case)
    query = f"{case.elements.get('dispute_type', '')} {' '.join(case.elements.get('claims', []))}"
    hits = hybrid_search(query.strip() or case.raw_text[:200], ["laws", "interpretations"], 6)
    prompt = render("dispute", elements=elements_text, context=format_context(hits) or "（知识库未检索到相关法条）")
    result = extract_json(get_llm().invoke(prompt).content)
    if not isinstance(result, dict) or "focuses" not in result:
        raise ValueError("争议焦点结果格式异常")
    result["refs"] = _refs(hits)
    case.disputes = result
    db.commit()
    return result