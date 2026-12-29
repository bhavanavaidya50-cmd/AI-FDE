from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.analytics import service as analytics_service
from app.core.database import get_db
from app.core.security import get_current_user
from app.models.entities import User

router = APIRouter(prefix="/analytics", tags=["Analytics"])


@router.get("/overview")
def overview(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return analytics_service.get_overview(db, user=current_user, start_date=start_date, end_date=end_date)


@router.get("/categories")
def categories(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return analytics_service.get_categories(db, user=current_user, start_date=start_date, end_date=end_date)


@router.get("/sentiment")
def sentiment(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return analytics_service.get_sentiment(db, user=current_user, start_date=start_date, end_date=end_date)


@router.get("/feedback")
def feedback(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return analytics_service.get_feedback(db, user=current_user, start_date=start_date, end_date=end_date)


@router.get("/tokens")
def tokens(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return analytics_service.get_tokens(db, user=current_user, start_date=start_date, end_date=end_date)


@router.get("/conversations")
def conversations(
    start_date: Optional[str] = Query(default=None),
    end_date: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    return analytics_service.get_conversations_table(
        db,
        user=current_user,
        start_date=start_date,
        end_date=end_date,
        category=category,
    )
