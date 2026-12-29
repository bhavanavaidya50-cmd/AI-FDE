from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import get_current_user
from app.models.entities import Conversation, Message, User, UserFeedback
from app.schemas.schemas import FeedbackCreateRequest, FeedbackResponse

router = APIRouter(prefix="/feedback", tags=["Feedback"])


@router.post("", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
def submit_feedback(
    payload: FeedbackCreateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    conv = (
        db.query(Conversation)
        .filter(
            Conversation.id == payload.conversation_id,
            Conversation.user_id == current_user.id,
        )
        .first()
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found.")

    msg = (
        db.query(Message)
        .filter(
            Message.id == payload.message_id,
            Message.conversation_id == conv.id,
        )
        .first()
    )
    if not msg:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found.")

    existing = (
        db.query(UserFeedback)
        .filter(
            UserFeedback.user_id == current_user.id,
            UserFeedback.message_id == msg.id,
        )
        .first()
    )
    if existing:
        existing.feedback_category = payload.feedback_category
        existing.comment = payload.comment.strip() if payload.comment else None
        db.commit()
        db.refresh(existing)
        return FeedbackResponse(
            id=existing.id,
            conversation_id=existing.conversation_id,
            message_id=existing.message_id,
            feedback_category=existing.feedback_category,
            comment=existing.comment,
            source="human_provided",
            created_at=existing.created_at,
        )

    fb = UserFeedback(
        user_id=current_user.id,
        conversation_id=conv.id,
        message_id=msg.id,
        feedback_category=payload.feedback_category,
        comment=payload.comment.strip() if payload.comment else None,
    )
    db.add(fb)
    db.commit()
    db.refresh(fb)
    return FeedbackResponse(
        id=fb.id,
        conversation_id=fb.conversation_id,
        message_id=fb.message_id,
        feedback_category=fb.feedback_category,
        comment=fb.comment,
        source="human_provided",
        created_at=fb.created_at,
    )
