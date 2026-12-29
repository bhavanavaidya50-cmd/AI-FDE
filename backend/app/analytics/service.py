from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy.orm import Session

from app.agents.classifier import QUERY_CATEGORIES
from app.models.entities import (
    Conversation,
    Message,
    QueryCategory,
    SentimentAnalysis,
    TokenUsage,
    User,
    UserFeedback,
)


def _parse_date(val: Optional[str], end_of_day: bool = False) -> Optional[datetime]:
    if not val:
        return None
    try:
        dt = datetime.fromisoformat(val.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        if end_of_day and len(val) == 10:
            dt = dt + timedelta(days=1) - timedelta(seconds=1)
        return dt
    except ValueError:
        return None


def _date_key(dt: Optional[datetime]) -> str:
    if not dt:
        return "unknown"
    return dt.strftime("%Y-%m-%d")


def _in_range(dt: Optional[datetime], start: Optional[datetime], end: Optional[datetime]) -> bool:
    if not dt:
        return False
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    if start and dt < start:
        return False
    if end and dt > end:
        return False
    return True


def _scoped_filter(
    *,
    user: User,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
):
    start_dt = _parse_date(start_date)
    end_dt = _parse_date(end_date, end_of_day=True)
    is_admin = user.role == "admin"
    return is_admin, start_dt, end_dt


def get_overview(
    db: Session,
    *,
    user: User,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    is_admin, start_dt, end_dt = _scoped_filter(user=user, start_date=start_date, end_date=end_date)

    conv_q = db.query(Conversation).filter(Conversation.is_deleted.is_(False))
    tok_q = db.query(TokenUsage)
    fb_q = db.query(UserFeedback)
    sent_q = db.query(SentimentAnalysis)
    if not is_admin:
        conv_q = conv_q.filter(Conversation.user_id == user.id)
        tok_q = tok_q.filter(TokenUsage.user_id == user.id)
        fb_q = fb_q.filter(UserFeedback.user_id == user.id)
        sent_q = sent_q.filter(SentimentAnalysis.user_id == user.id)

    convs = [c for c in conv_q.all() if _in_range(c.created_at, start_dt, end_dt)]
    conv_ids = {c.id for c in convs}

    msgs = (
        db.query(Message).filter(Message.conversation_id.in_(conv_ids)).all()
        if conv_ids
        else []
    )
    user_queries = [m for m in msgs if m.role == "user"]
    latencies = [m.latency_ms for m in msgs if m.role == "assistant" and m.latency_ms is not None]

    tokens = [t for t in tok_q.all() if _in_range(t.created_at, start_dt, end_dt)]
    total_in = sum(t.input_tokens for t in tokens)
    total_out = sum(t.output_tokens for t in tokens)
    total_tokens = sum(t.total_tokens for t in tokens)
    cost_vals = [t.estimated_cost_usd for t in tokens if t.cost_configured and t.estimated_cost_usd is not None]
    any_unconfigured_llm = any(
        (not t.cost_configured) and t.stage in {"llm_generation", "sentiment_evaluation", "resume_analysis"}
        for t in tokens
    )
    total_cost = round(sum(cost_vals), 6) if (cost_vals and not any_unconfigured_llm) else None

    feedbacks = [f for f in fb_q.all() if _in_range(f.created_at, start_dt, end_dt)]
    happy_count = sum(1 for f in feedbacks if f.feedback_category == "happy")
    satisfaction_pct = round((happy_count / len(feedbacks)) * 100, 1) if feedbacks else None

    # Conversations over time
    conv_by_day: Dict[str, int] = defaultdict(int)
    for c in convs:
        conv_by_day[_date_key(c.created_at)] += 1
    conversations_over_time = [
        {"date": d, "conversations": conv_by_day[d]} for d in sorted(conv_by_day.keys())
    ]

    total_users = db.query(User).count() if is_admin else 1

    return {
        "scope": "global_admin" if is_admin else "personal",
        "total_conversations": len(convs),
        "total_queries": len(user_queries),
        "total_users": total_users,
        "total_input_tokens": total_in,
        "total_output_tokens": total_out,
        "total_tokens": total_tokens,
        "estimated_cost_usd": total_cost,
        "cost_configured": bool(cost_vals and not any_unconfigured_llm),
        "avg_response_time_ms": round(sum(latencies) / len(latencies)) if latencies else None,
        "user_satisfaction_pct": satisfaction_pct,
        "feedback_count": len(feedbacks),
        "ai_sentiment_count": sum(1 for s in sent_q.all() if _in_range(s.created_at, start_dt, end_dt)),
        "conversations_over_time": conversations_over_time,
    }


def get_categories(
    db: Session,
    *,
    user: User,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    is_admin, start_dt, end_dt = _scoped_filter(user=user, start_date=start_date, end_date=end_date)
    q = db.query(QueryCategory)
    if not is_admin:
        q = q.filter(QueryCategory.user_id == user.id)
    rows = [r for r in q.all() if _in_range(r.created_at, start_dt, end_dt)]
    counts = Counter(r.category for r in rows)
    total = len(rows)
    distribution = [
        {
            "category": cat,
            "count": counts.get(cat, 0),
            "percentage": round((counts.get(cat, 0) / total) * 100, 1) if total else 0.0,
        }
        for cat in QUERY_CATEGORIES
    ]
    return {"total": total, "distribution": distribution}


def get_sentiment(
    db: Session,
    *,
    user: User,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    """Strictly separates AI-evaluated sentiment from Human-provided feedback."""
    is_admin, start_dt, end_dt = _scoped_filter(user=user, start_date=start_date, end_date=end_date)
    sent_q = db.query(SentimentAnalysis)
    fb_q = db.query(UserFeedback)
    if not is_admin:
        sent_q = sent_q.filter(SentimentAnalysis.user_id == user.id)
        fb_q = fb_q.filter(UserFeedback.user_id == user.id)

    ai_rows = [r for r in sent_q.all() if _in_range(r.created_at, start_dt, end_dt)]
    fb_rows = [r for r in fb_q.all() if _in_range(r.created_at, start_dt, end_dt)]

    ai_counts = Counter(r.sentiment for r in ai_rows)
    fb_counts = Counter(r.feedback_category for r in fb_rows)

    return {
        "ai_evaluated": {
            "source": "ai_evaluated",
            "total": len(ai_rows),
            "positive": ai_counts.get("positive", 0),
            "neutral": ai_counts.get("neutral", 0),
            "negative": ai_counts.get("negative", 0),
        },
        "human_provided": {
            "source": "human_provided",
            "total": len(fb_rows),
            "happy": fb_counts.get("happy", 0),
            "neutral": fb_counts.get("neutral", 0),
            "not_happy": fb_counts.get("not_happy", 0),
        },
        "comparison": [
            {
                "label": "Positive / Happy",
                "human_provided": fb_counts.get("happy", 0),
                "ai_evaluated": ai_counts.get("positive", 0),
            },
            {
                "label": "Neutral",
                "human_provided": fb_counts.get("neutral", 0),
                "ai_evaluated": ai_counts.get("neutral", 0),
            },
            {
                "label": "Negative / Not Happy",
                "human_provided": fb_counts.get("not_happy", 0),
                "ai_evaluated": ai_counts.get("negative", 0),
            },
        ],
    }


def get_feedback(
    db: Session,
    *,
    user: User,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    is_admin, start_dt, end_dt = _scoped_filter(user=user, start_date=start_date, end_date=end_date)
    q = db.query(UserFeedback)
    if not is_admin:
        q = q.filter(UserFeedback.user_id == user.id)
    rows = [r for r in q.order_by(UserFeedback.created_at.desc()).all() if _in_range(r.created_at, start_dt, end_dt)]
    counts = Counter(r.feedback_category for r in rows)
    return {
        "source": "human_provided",
        "total": len(rows),
        "distribution": [
            {"category": "happy", "label": "Happy", "count": counts.get("happy", 0)},
            {"category": "neutral", "label": "Neutral", "count": counts.get("neutral", 0)},
            {"category": "not_happy", "label": "Not Happy", "count": counts.get("not_happy", 0)},
        ],
        "recent": [
            {
                "id": r.id,
                "conversation_id": r.conversation_id,
                "message_id": r.message_id,
                "feedback_category": r.feedback_category,
                "comment": r.comment,
                "created_at": r.created_at.isoformat(),
            }
            for r in rows[:20]
        ],
    }


def get_tokens(
    db: Session,
    *,
    user: User,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
) -> Dict[str, Any]:
    is_admin, start_dt, end_dt = _scoped_filter(user=user, start_date=start_date, end_date=end_date)
    q = db.query(TokenUsage)
    if not is_admin:
        q = q.filter(TokenUsage.user_id == user.id)
    rows = [r for r in q.all() if _in_range(r.created_at, start_dt, end_dt)]

    by_stage: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"stage": "", "input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "estimated_cost_usd": 0.0}
    )
    by_day: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"date": "", "input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "estimated_cost_usd": 0.0}
    )
    by_conv: Dict[str, Dict[str, Any]] = defaultdict(
        lambda: {"conversation_id": "", "input_tokens": 0, "output_tokens": 0, "total_tokens": 0, "estimated_cost_usd": 0.0}
    )

    any_cost = False
    for r in rows:
        dk = _date_key(r.created_at)
        st = by_stage[r.stage]
        st["stage"] = r.stage
        st["input_tokens"] += r.input_tokens
        st["output_tokens"] += r.output_tokens
        st["total_tokens"] += r.total_tokens

        dy = by_day[dk]
        dy["date"] = dk
        dy["input_tokens"] += r.input_tokens
        dy["output_tokens"] += r.output_tokens
        dy["total_tokens"] += r.total_tokens

        if r.conversation_id:
            cv = by_conv[r.conversation_id]
            cv["conversation_id"] = r.conversation_id
            cv["input_tokens"] += r.input_tokens
            cv["output_tokens"] += r.output_tokens
            cv["total_tokens"] += r.total_tokens

        if r.cost_configured and r.estimated_cost_usd is not None:
            any_cost = True
            st["estimated_cost_usd"] += r.estimated_cost_usd
            dy["estimated_cost_usd"] += r.estimated_cost_usd
            if r.conversation_id:
                by_conv[r.conversation_id]["estimated_cost_usd"] += r.estimated_cost_usd

    conv_list = sorted(by_conv.values(), key=lambda x: x["total_tokens"], reverse=True)[:15]
    for item in conv_list:
        item["short_id"] = item["conversation_id"][:8]
        item["estimated_cost_usd"] = round(item["estimated_cost_usd"], 6) if any_cost else None

    day_list = [by_day[k] for k in sorted(by_day.keys())]
    for item in day_list:
        item["estimated_cost_usd"] = round(item["estimated_cost_usd"], 6) if any_cost else None

    stage_list = list(by_stage.values())
    for item in stage_list:
        item["estimated_cost_usd"] = round(item["estimated_cost_usd"], 6) if any_cost else None

    return {
        "total_input_tokens": sum(r.input_tokens for r in rows),
        "total_output_tokens": sum(r.output_tokens for r in rows),
        "total_tokens": sum(r.total_tokens for r in rows),
        "cost_configured": any_cost,
        "by_stage": stage_list,
        "over_time": day_list,
        "by_conversation": conv_list,
    }


def get_conversations_table(
    db: Session,
    *,
    user: User,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    category: Optional[str] = None,
) -> Dict[str, Any]:
    is_admin, start_dt, end_dt = _scoped_filter(user=user, start_date=start_date, end_date=end_date)
    conv_q = db.query(Conversation).filter(Conversation.is_deleted.is_(False))
    if not is_admin:
        conv_q = conv_q.filter(Conversation.user_id == user.id)
    convs = [
        c
        for c in conv_q.order_by(Conversation.created_at.desc()).all()
        if _in_range(c.created_at, start_dt, end_dt)
    ]

    rows: List[Dict[str, Any]] = []
    for c in convs:
        msg_count = db.query(Message).filter(Message.conversation_id == c.id).count()
        toks = db.query(TokenUsage).filter(TokenUsage.conversation_id == c.id).all()
        total_tok = sum(t.total_tokens for t in toks)
        cost_vals = [t.estimated_cost_usd for t in toks if t.cost_configured and t.estimated_cost_usd is not None]
        any_unconf = any(
            (not t.cost_configured) and t.stage in {"llm_generation", "sentiment_evaluation"}
            for t in toks
        )
        est_cost = round(sum(cost_vals), 6) if (cost_vals and not any_unconf) else None

        latest_cat = (
            db.query(QueryCategory)
            .filter(QueryCategory.conversation_id == c.id)
            .order_by(QueryCategory.created_at.desc())
            .first()
        )
        cat_name = latest_cat.category if latest_cat else "Other"
        if category and category != "All" and cat_name != category:
            continue

        latest_fb = (
            db.query(UserFeedback)
            .filter(UserFeedback.conversation_id == c.id)
            .order_by(UserFeedback.created_at.desc())
            .first()
        )
        if latest_fb:
            sentiment = latest_fb.feedback_category
            feedback_source = "Human Provided"
        else:
            latest_sent = (
                db.query(SentimentAnalysis)
                .filter(SentimentAnalysis.conversation_id == c.id)
                .order_by(SentimentAnalysis.created_at.desc())
                .first()
            )
            sentiment = latest_sent.sentiment if latest_sent else "neutral"
            feedback_source = "AI Evaluated" if latest_sent else "Pending"

        rows.append(
            {
                "conversation_id": c.id,
                "title": c.title,
                "user_id": c.user_id,
                "message_count": msg_count,
                "total_tokens": total_tok,
                "estimated_cost_usd": est_cost,
                "question_category": cat_name,
                "sentiment": sentiment,
                "feedback_source": feedback_source,
                "date": c.created_at.isoformat(),
            }
        )

    return {"total": len(rows), "conversations": rows}
