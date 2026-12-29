from typing import List

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.agents.orchestrator import run_chat_turn
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import get_current_user
from app.models.entities import (
    Conversation,
    Message,
    QueryCategory,
    SentimentAnalysis,
    TokenUsage,
    User,
    UserFeedback,
)
from app.schemas.schemas import (
    ChatRequest,
    ChatResponse,
    ConversationDetailResponse,
    ConversationListItem,
    ConversationRenameRequest,
    MessageResponse,
    SourceReference,
)
from app.services.token_tracker import summarize_token_rows

router = APIRouter(tags=["Chat & Conversations"])


@router.post("/chat", response_model=ChatResponse)
def chat(
    payload: ChatRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _: None = Depends(enforce_rate_limit),
):
    return run_chat_turn(
        db,
        user=current_user,
        user_text=payload.message,
        conversation_id=payload.conversation_id,
        regenerate=payload.regenerate,
    )


@router.get("/conversations", response_model=List[ConversationListItem])
def list_conversations(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    convs = (
        db.query(Conversation)
        .filter(
            Conversation.user_id == current_user.id,
            Conversation.is_deleted.is_(False),
        )
        .order_by(Conversation.updated_at.desc())
        .all()
    )
    items: List[ConversationListItem] = []
    for c in convs:
        msg_count = db.query(Message).filter(Message.conversation_id == c.id).count()
        toks = db.query(TokenUsage).filter(TokenUsage.conversation_id == c.id).all()
        summary = summarize_token_rows(toks)
        latest_cat = (
            db.query(QueryCategory)
            .filter(QueryCategory.conversation_id == c.id)
            .order_by(QueryCategory.created_at.desc())
            .first()
        )
        latest_fb = (
            db.query(UserFeedback)
            .filter(UserFeedback.conversation_id == c.id)
            .order_by(UserFeedback.created_at.desc())
            .first()
        )
        latest_sent = (
            db.query(SentimentAnalysis)
            .filter(SentimentAnalysis.conversation_id == c.id)
            .order_by(SentimentAnalysis.created_at.desc())
            .first()
        )
        items.append(
            ConversationListItem(
                id=c.id,
                title=c.title,
                message_count=msg_count,
                total_tokens=summary.total_tokens,
                estimated_cost_usd=summary.total_estimated_cost_usd,
                category=latest_cat.category if latest_cat else None,
                sentiment=latest_fb.feedback_category if latest_fb else (latest_sent.sentiment if latest_sent else None),
                feedback_source="Human Provided" if latest_fb else ("AI Evaluated" if latest_sent else None),
                created_at=c.created_at,
                updated_at=c.updated_at,
            )
        )
    return items


@router.get("/conversations/{conversation_id}", response_model=ConversationDetailResponse)
def get_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
            Conversation.is_deleted.is_(False),
        )
        .first()
    )
    if not conv:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Conversation not found.",
        )

    messages = (
        db.query(Message)
        .filter(Message.conversation_id == conv.id)
        .order_by(Message.created_at.asc())
        .all()
    )
    all_tokens = db.query(TokenUsage).filter(TokenUsage.conversation_id == conv.id).all()
    fb_rows = db.query(UserFeedback).filter(UserFeedback.conversation_id == conv.id).all()
    fb_by_msg = {f.message_id: f.feedback_category for f in fb_rows}
    tok_by_msg = {}
    for t in all_tokens:
        if t.message_id:
            tok_by_msg.setdefault(t.message_id, []).append(t)

    msg_responses = [
        MessageResponse(
            id=m.id,
            conversation_id=m.conversation_id,
            role=m.role,
            content=m.content,
            sources=[SourceReference(**s) for s in (m.sources_json or [])],
            latency_ms=m.latency_ms,
            model_name=m.model_name,
            created_at=m.created_at,
            feedback=fb_by_msg.get(m.id),
            token_summary=summarize_token_rows(tok_by_msg[m.id]) if m.id in tok_by_msg else None,
        )
        for m in messages
    ]

    return ConversationDetailResponse(
        id=conv.id,
        title=conv.title,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=msg_responses,
        token_summary=summarize_token_rows(all_tokens),
    )


@router.patch("/conversations/{conversation_id}", response_model=ConversationListItem)
def rename_conversation(
    conversation_id: str,
    payload: ConversationRenameRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
            Conversation.is_deleted.is_(False),
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    conv.title = payload.title.strip()
    db.commit()
    db.refresh(conv)
    msg_count = db.query(Message).filter(Message.conversation_id == conv.id).count()
    toks = db.query(TokenUsage).filter(TokenUsage.conversation_id == conv.id).all()
    summary = summarize_token_rows(toks)
    return ConversationListItem(
        id=conv.id,
        title=conv.title,
        message_count=msg_count,
        total_tokens=summary.total_tokens,
        estimated_cost_usd=summary.total_estimated_cost_usd,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_200_OK)
def delete_conversation(
    conversation_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == conversation_id,
            Conversation.user_id == current_user.id,
            Conversation.is_deleted.is_(False),
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")
    db.delete(conv)
    db.commit()
    return {"status": "deleted", "id": conversation_id}
