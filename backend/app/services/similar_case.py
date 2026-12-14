"""类案检索：案情摘要混合检索案例库 → LLM 对比分析相似点与要旨。"""
from sqlalchemy.orm import Session

from app.core.llm import extract_json, get_llm
from app.models import Case
from app.rag.retriever import format_context, hybrid_search
from app.services.extraction import elements_summary
from app.services.prompts import render


def search_similar(db: Session, case: Case) -> dict:
    summary = elements_summary(case)
    hits = hybrid_search(summary, ["cases", "mediation"], 5)
    if not hits:
        result = {"summary": "案例库暂无可比对的类案，请先在知识库上传案例材料。",
                  "comparisons": [], "refs": []}
    else:
        prompt = render("similar_case", case_text=case.raw_text[:1500], context=format_context(hits))
        result = extract_json(get_llm().invoke(prompt).content)
        if not isinstance(result, dict):
            raise ValueError("类案分析结果格式异常")
        result["refs"] = [{"source": h["source"], "collection": h["collection"],
                           "collection_label": h["collection_label"],
                           "content": h["content"]} for h in hits]
    case.similar_cases = result
    db.commit()
    return result