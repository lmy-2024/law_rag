"""调解员智能助手：案件上下文 + RAG 引用 + 流式对话，会话历史落库。"""
import json
from typing import Iterator

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.llm import build_llm
from app.models import Case, ChatMessage, ChatSession
from app.rag.retriever import format_context, hybrid_search
from app.services.prompts import render

HISTORY_LIMIT = 10


def case_context(case: Case | None) -> str:
    if not case:
        return "当前未关联具体案件。"
    parts = [f"当前案件：{case.title}", f"案情原文：{case.raw_text[:1200]}"]
    if case.elements:
        parts.append(f"案件要素：{json.dumps(case.elements, ensure_ascii=False)}")
    if case.disputes:
        focuses = [f["focus"] for f in case.disputes.get("focuses", [])]
        parts.append(f"已识别争议焦点：{'；'.join(focuses)}")
    return "\n".join(parts)


def stream_answer(db: Session, session: ChatSession, message: str) -> Iterator[str]:
    """SSE 生成器：先推送引用，再流式推送回答 token，最后 done。"""
    case = db.get(Case, session.case_id) if session.case_id else None
    hits = hybrid_search(message, None, 5)
    refs = [{"source": h["source"], "collection_label": h["collection_label"],
             "content": h["content"]} for h in hits]
    yield f"event: refs\ndata: {json.dumps(refs, ensure_ascii=False)}\n\n"

    db.add(ChatMessage(session_id=session.id, role="user", content=message))
    db.commit()

    system = render("assistant", case_context=case_context(case),
                    context=format_context(hits) or "（未检索到相关资料）")
    history = db.scalars(
        select(ChatMessage).where(ChatMessage.session_id == session.id)
        .order_by(ChatMessage.id.desc()).limit(HISTORY_LIMIT)
    ).all()[::-1]
    messages = [SystemMessage(content=system)]
    messages += [HumanMessage(m.content) if m.role == "user" else AIMessage(m.content)
                 for m in history[:-1]]
    messages.append(HumanMessage(message))

    chunks: list[str] = []
    try:
        for chunk in build_llm(streaming=True).stream(messages):
            text = chunk.content
            if text:
                chunks.append(text)
                yield f"event: token\ndata: {json.dumps(text, ensure_ascii=False)}\n\n"
    finally:
        answer = "".join(chunks)
        if answer:
            db.add(ChatMessage(session_id=session.id, role="assistant",
                               content=answer, refs=refs))
            if session.title == "新会话":
                session.title = message[:30]
            db.commit()
    yield "event: done\ndata: {}\n\n"