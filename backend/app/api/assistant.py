"""调解员智能助手 API：会话管理 + SSE 流式对话。"""
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.db import SessionLocal, get_db
from app.models import ChatMessage, ChatSession
from app.services.assistant import stream_answer

router = APIRouter()


class SessionCreate(BaseModel):
    case_id: int | None = None
    title: str = "新会话"


@router.post("/sessions")
def create_session(req: SessionCreate, db: Session = Depends(get_db)):
    session = ChatSession(case_id=req.case_id, title=req.title)
    db.add(session)
    db.commit()
    db.refresh(session)
    return {"id": session.id, "case_id": session.case_id, "title": session.title}


@router.get("/sessions")
def list_sessions(db: Session = Depends(get_db)):
    return [{"id": s.id, "case_id": s.case_id, "title": s.title,
             "created_at": s.created_at.isoformat()}
            for s in db.scalars(select(ChatSession).order_by(ChatSession.id.desc()))]


@router.get("/sessions/{session_id}/messages")
def list_messages(session_id: int, db: Session = Depends(get_db)):
    msgs = db.scalars(select(ChatMessage).where(ChatMessage.session_id == session_id)
                      .order_by(ChatMessage.id)).all()
    return [{"id": m.id, "role": m.role, "content": m.content, "refs": m.refs,
             "created_at": m.created_at.isoformat()} for m in msgs]


@router.delete("/sessions/{session_id}")
def delete_session(session_id: int, db: Session = Depends(get_db)):
    session = db.get(ChatSession, session_id)
    if not session:
        raise HTTPException(404, "会话不存在")
    for m in db.scalars(select(ChatMessage).where(ChatMessage.session_id == session_id)):
        db.delete(m)
    db.delete(session)
    db.commit()
    return {"ok": True}


class ChatReq(BaseModel):
    session_id: int
    message: str = Field(min_length=1)


@router.post("/chat")
def chat(req: ChatReq):
    # SSE 生成器生命周期长于请求依赖，使用独立会话并在结束时关闭
    db = SessionLocal()
    session = db.get(ChatSession, req.session_id)
    if not session:
        db.close()
        raise HTTPException(404, "会话不存在")

    def event_stream():
        try:
            yield from stream_answer(db, session, req.message)
        finally:
            db.close()

    return StreamingResponse(event_stream(), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})