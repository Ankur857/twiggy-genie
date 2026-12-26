"""Authenticated conversational AI Chat API with persistent sessions and optional SSE streaming."""

from datetime import datetime, timezone
import json
import uuid
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.encoders import jsonable_encoder
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from agent.graph import run_agent
from database import get_db
from dependencies import get_current_user
from models import ChatMessage, ChatSession, User
from schemas import (
    ChatRequest,
    ChatResponse,
    ChatSessionDetail,
    ChatSessionSummary,
)


router = APIRouter(prefix="/api/chat", tags=["AI Chat"])


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _get_or_create_session(
    db: Session,
    user_id: int,
    session_id: str | None,
    first_message: str,
) -> ChatSession:
    if session_id:
        session = db.get(ChatSession, session_id)
        if session is None or session.user_id != user_id:
            raise HTTPException(
                status_code=404,
                detail={"code": "SESSION_NOT_FOUND", "message": "Chat session not found."},
            )
        return session

    title = first_message.strip()[:80] or "New Conversation"
    now = _utcnow()
    session = ChatSession(
        id=str(uuid.uuid4()),
        user_id=user_id,
        title=title,
        state_json={},
        created_at=now,
        updated_at=now,
    )
    db.add(session)
    db.flush()
    return session


def _process_chat_turn(
    db: Session,
    user: User,
    payload: ChatRequest,
) -> dict[str, Any]:
    session = _get_or_create_session(db, user.id, payload.session_id, payload.message)
    now = _utcnow()

    db.add(
        ChatMessage(
            session_id=session.id,
            role="user",
            content=payload.message.strip(),
            created_at=now,
        )
    )
    db.flush()

    incoming_constraints = (
        payload.constraints.model_dump(exclude_none=True)
        if payload.constraints is not None
        else None
    )

    result = run_agent(
        db,
        user_id=user.id,
        message=payload.message.strip(),
        session_state=session.state_json or {},
        incoming_constraints=incoming_constraints,
    )

    structured_payload = jsonable_encoder({
        "recommendations": result["recommendations"],
        "cart": result["cart"],
        "order_preview": result["order_preview"],
        "order": result["order"],
        "tracking": result["tracking"],
        "requires_clarification": result["requires_clarification"],
        "requires_confirmation": result["requires_confirmation"],
        "active_constraints": result["active_constraints"],
        "guardrail_events": result["guardrail_events"],
        "provider": result["provider"],
    })

    db.add(
        ChatMessage(
            session_id=session.id,
            role="assistant",
            content=result["reply"],
            tool_calls_json=jsonable_encoder(result["tool_calls"]),
            structured_data_json=structured_payload,
            created_at=_utcnow(),
        )
    )
    session.state_json = jsonable_encoder(result["session_state"])
    session.updated_at = _utcnow()
    db.commit()

    return jsonable_encoder({
        "session_id": session.id,
        "reply": result["reply"],
        "provider": result["provider"],
        "tool_calls": result["tool_calls"],
        "recommendations": result["recommendations"],
        "cart": result["cart"],
        "order_preview": result["order_preview"],
        "order": result["order"],
        "tracking": result["tracking"],
        "requires_clarification": result["requires_clarification"],
        "requires_confirmation": result["requires_confirmation"],
        "active_constraints": result["active_constraints"],
        "guardrail_events": result["guardrail_events"],
    })


@router.post("", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return _process_chat_turn(db, current_user, payload)


@router.post("/stream")
def chat_stream(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """SSE streaming chat endpoint emitting status, tool calls, token chunks, and final structured payload."""
    result = _process_chat_turn(db, current_user, payload)

    def event_gen():
        for tc in result.get("tool_calls", []):
            yield f"event: tool\ndata: {json.dumps(tc)}\n\n"
        text = result.get("reply", "")
        chunk_size = 48
        for i in range(0, len(text), chunk_size):
            yield f"event: token\ndata: {json.dumps({'delta': text[i:i+chunk_size]})}\n\n"
        yield f"event: done\ndata: {json.dumps(result)}\n\n"

    return StreamingResponse(event_gen(), media_type="text/event-stream")


@router.get("/sessions", response_model=list[ChatSessionSummary])
def list_sessions(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sessions = list(
        db.scalars(
            select(ChatSession)
            .where(ChatSession.user_id == current_user.id)
            .order_by(ChatSession.updated_at.desc())
        ).all()
    )
    summaries: list[dict[str, Any]] = []
    for s in sessions:
        count = db.scalar(
            select(func.count()).select_from(ChatMessage).where(ChatMessage.session_id == s.id)
        ) or 0
        summaries.append({
            "id": s.id,
            "title": s.title,
            "created_at": s.created_at,
            "updated_at": s.updated_at,
            "message_count": count,
        })
    return summaries


@router.get("/sessions/{session_id}", response_model=ChatSessionDetail)
def get_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.get(ChatSession, session_id)
    if session is None or session.user_id != current_user.id:
        raise HTTPException(
            status_code=404,
            detail={"code": "SESSION_NOT_FOUND", "message": "Chat session not found."},
        )
    return {
        "id": session.id,
        "title": session.title,
        "state": session.state_json or {},
        "created_at": session.created_at,
        "updated_at": session.updated_at,
        "messages": [
            {
                "id": m.id,
                "role": m.role,
                "content": m.content,
                "tool_calls": m.tool_calls_json,
                "structured_data": m.structured_data_json,
                "created_at": m.created_at,
            }
            for m in session.messages
        ],
    }


@router.delete("/sessions/{session_id}")
def delete_session(
    session_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    session = db.get(ChatSession, session_id)
    if session is None or session.user_id != current_user.id:
        raise HTTPException(
            status_code=404,
            detail={"code": "SESSION_NOT_FOUND", "message": "Chat session not found."},
        )
    db.delete(session)
    db.commit()
    return {"deleted": True, "session_id": session_id}
