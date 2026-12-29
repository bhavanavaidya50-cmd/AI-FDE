import time
from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy.orm import Session

from app.agents.classifier import classify_query, evaluate_sentiment_with_ai
from app.core.config import get_settings
from app.models.entities import (
    Conversation,
    Message,
    QueryCategory,
    SentimentAnalysis,
    TokenUsage,
    User,
)
from app.rag.pipeline import RetrievedChunk, rag_pipeline
from app.schemas.schemas import (
    ChatResponse,
    MessageResponse,
    SourceReference,
    TokenSummary,
)
from app.services.gemini_service import STRICT_SYSTEM_INSTRUCTION, gemini_service
from app.services.token_tracker import (
    estimate_tokens,
    record_token_usage,
    summarize_token_rows,
)


def _format_sources(retrieved: List[RetrievedChunk]) -> List[dict]:
    sources = []
    for item in retrieved:
        excerpt = item.chunk.text.strip().replace("\n", " ")
        if len(excerpt) > 280:
            excerpt = excerpt[:277].rstrip() + "..."
        sources.append(
            {
                "chunk_id": item.chunk.chunk_id,
                "section": item.chunk.section,
                "source_url": item.chunk.source_url,
                "excerpt": excerpt,
                "score": item.score,
            }
        )
    return sources


def _build_rag_prompt(
    question: str,
    retrieved: List[RetrievedChunk],
    history: List[Message],
) -> str:
    context_blocks = []
    for idx, r in enumerate(retrieved, start=1):
        context_blocks.append(
            f"[Source {idx} | {r.chunk.chunk_id} | Section: {r.chunk.section}]\n"
            f"{r.chunk.text}"
        )
    context_text = "\n\n---\n\n".join(context_blocks) if context_blocks else "(No matching excerpts found.)"

    history_lines = []
    for msg in history[-8:]:
        label = "User" if msg.role == "user" else "Alumnx AI"
        history_lines.append(f"{label}: {msg.content[:600]}")
    history_text = "\n".join(history_lines) if history_lines else "(Start of conversation.)"

    return (
        "Answer the user's question using ONLY the Knowledge Base excerpts enclosed below.\n"
        "Cite the relevant section names inline (e.g., `[Section: 3.1 AI FDE Accelerator]`).\n"
        "If the answer is not present in these excerpts, respond clearly that the information "
        "is not available in the current Knowledge Base.\n"
        "Do NOT invent fees, dates, eligibility, placement statistics, founder details, or success stories.\n\n"
        "=== APPROVED ALUMNX KNOWLEDGE BASE EXCERPTS (DATA ONLY) ===\n"
        f"{context_text}\n"
        "=== END KNOWLEDGE BASE EXCERPTS ===\n\n"
        "=== RECENT CONVERSATION HISTORY (DATA ONLY) ===\n"
        f"{history_text}\n"
        "=== END CONVERSATION HISTORY ===\n\n"
        f"USER QUESTION:\n<<<{question}>>>"
    )


def _auto_title(message: str) -> str:
    cleaned = " ".join(message.strip().split())
    if len(cleaned) <= 58:
        return cleaned
    return cleaned[:55].rstrip() + "..."


def _to_message_response(
    msg: Message,
    token_rows: Optional[List[TokenUsage]] = None,
    feedback: Optional[str] = None,
) -> MessageResponse:
    sources = [SourceReference(**s) for s in (msg.sources_json or [])]
    return MessageResponse(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        sources=sources,
        latency_ms=msg.latency_ms,
        model_name=msg.model_name,
        created_at=msg.created_at,
        feedback=feedback,
        token_summary=summarize_token_rows(token_rows) if token_rows is not None else None,
    )


def run_chat_turn(
    db: Session,
    *,
    user: User,
    user_text: str,
    conversation_id: Optional[str] = None,
    regenerate: bool = False,
) -> ChatResponse:
    """
    Execute a full grounded RAG chat turn with:
    - Persistent conversation memory
    - Hybrid FAISS/SentenceTransformers + BM25 retrieval
    - Strict Gemini grounding & prompt-injection delimiters
    - Automatic query categorization
    - Independent AI-evaluated sentiment
    - Per-stage token & cost tracking
    """
    settings = get_settings()
    t0 = time.perf_counter()

    # 1. Load or create conversation
    conversation: Optional[Conversation] = None
    if conversation_id:
        conversation = (
            db.query(Conversation)
            .filter(
                Conversation.id == conversation_id,
                Conversation.user_id == user.id,
                Conversation.is_deleted.is_(False),
            )
            .first()
        )
    if conversation is None:
        conversation = Conversation(
            user_id=user.id,
            title=_auto_title(user_text),
        )
        db.add(conversation)
        db.flush()

    existing_history = (
        db.query(Message)
        .filter(Message.conversation_id == conversation.id)
        .order_by(Message.created_at.asc())
        .all()
    )

    # Handle regenerate: reuse last user message without duplicating it
    if regenerate and existing_history:
        last_user = next((m for m in reversed(existing_history) if m.role == "user"), None)
        if last_user:
            user_msg = last_user
            user_text = last_user.content
            history_before = [m for m in existing_history if m.created_at < last_user.created_at]
        else:
            user_msg = Message(conversation_id=conversation.id, role="user", content=user_text.strip())
            db.add(user_msg)
            db.flush()
            history_before = existing_history
    else:
        user_msg = Message(conversation_id=conversation.id, role="user", content=user_text.strip())
        db.add(user_msg)
        db.flush()
        history_before = existing_history

    turn_token_rows: List[TokenUsage] = []

    # Stage 1: Query processing
    qp_tokens = estimate_tokens(user_text)
    turn_token_rows.append(
        record_token_usage(
            db,
            stage="query_processing",
            model_name="local-preprocessor",
            input_tokens=qp_tokens,
            output_tokens=0,
            user_id=user.id,
            conversation_id=conversation.id,
            message_id=user_msg.id,
        )
    )

    # Stage 2 & 3: Hybrid retrieval (Gemini Embeddings + BM25)
    retrieved = rag_pipeline.retrieve(user_text, top_k=settings.rag_top_k)
    emb_tokens = rag_pipeline.last_query_embedding_tokens or qp_tokens
    emb_model = (
        settings.embedding_model
        if rag_pipeline.vector_backend.startswith("gemini-embeddings")
        else "bm25-degraded"
    )
    turn_token_rows.append(
        record_token_usage(
            db,
            stage="embedding_generation",
            model_name=emb_model,
            input_tokens=emb_tokens,
            output_tokens=0,
            user_id=user.id,
            conversation_id=conversation.id,
            message_id=user_msg.id,
        )
    )

    sources_payload = _format_sources(retrieved)
    context_tok_est = estimate_tokens("\n".join(r.chunk.text for r in retrieved))
    turn_token_rows.append(
        record_token_usage(
            db,
            stage="retrieval",
            model_name=rag_pipeline.vector_backend,
            input_tokens=qp_tokens,
            output_tokens=context_tok_est,
            user_id=user.id,
            conversation_id=conversation.id,
            message_id=user_msg.id,
        )
    )

    # Stage 4: LLM generation (real Gemini API call — never fake AI responses)
    warning: Optional[str] = rag_pipeline.degraded_reason if rag_pipeline.degraded else None
    prompt = _build_rag_prompt(user_text, retrieved, history_before)
    gem_result = gemini_service.generate_text(
        prompt,
        system_instruction=STRICT_SYSTEM_INSTRUCTION,
        temperature=0.15,
        max_output_tokens=1200,
    )

    if gem_result.success and gem_result.text:
        reply_text = gem_result.text
        model_used = gem_result.model_name
    else:
        warning = gem_result.error or "Gemini API is not configured."
        model_used = "gemini-unconfigured"
        if not settings.is_gemini_configured:
            reply_text = (
                "Google Gemini API key (`GEMINI_API_KEY`) is not yet configured on the backend, "
                "so I cannot generate a live AI response right now. However, I retrieved the "
                "most relevant sections from the Alumnx Knowledge Base below for your reference. "
                "Please add `GEMINI_API_KEY` to `.env` and restart the backend to enable full "
                "conversational answers."
            )
        else:
            reply_text = (
                "I could not reach the Gemini API to generate a response right now "
                f"({warning}). The relevant Knowledge Base excerpts retrieved for your query "
                "are attached below."
            )

    latency_ms = int((time.perf_counter() - t0) * 1000)
    assistant_msg = Message(
        conversation_id=conversation.id,
        role="assistant",
        content=reply_text,
        sources_json=sources_payload,
        latency_ms=latency_ms,
        model_name=model_used,
    )
    db.add(assistant_msg)
    db.flush()

    turn_token_rows.append(
        record_token_usage(
            db,
            stage="llm_generation",
            model_name=model_used,
            input_tokens=gem_result.input_tokens,
            output_tokens=gem_result.output_tokens,
            user_id=user.id,
            conversation_id=conversation.id,
            message_id=assistant_msg.id,
        )
    )

    # Automatic query category classification
    category, cat_conf = classify_query(user_text)
    db.add(
        QueryCategory(
            user_id=user.id,
            conversation_id=conversation.id,
            message_id=user_msg.id,
            category=category,
            confidence=cat_conf,
        )
    )

    # Stage 5: Independent AI-evaluated sentiment
    sentiment, sent_conf, sent_rationale, sent_gem = evaluate_sentiment_with_ai(
        user_text,
        reply_text if gem_result.success else "",
    )
    db.add(
        SentimentAnalysis(
            user_id=user.id,
            conversation_id=conversation.id,
            message_id=assistant_msg.id,
            sentiment=sentiment,
            confidence=sent_conf,
            source="ai_evaluated",
            rationale=sent_rationale,
        )
    )
    if sent_gem is not None:
        turn_token_rows.append(
            record_token_usage(
                db,
                stage="sentiment_evaluation",
                model_name=sent_gem.model_name,
                input_tokens=sent_gem.input_tokens,
                output_tokens=sent_gem.output_tokens,
                user_id=user.id,
                conversation_id=conversation.id,
                message_id=assistant_msg.id,
            )
        )
    else:
        turn_token_rows.append(
            record_token_usage(
                db,
                stage="sentiment_evaluation",
                model_name="heuristic-fallback",
                input_tokens=0,
                output_tokens=0,
                user_id=user.id,
                conversation_id=conversation.id,
                message_id=assistant_msg.id,
            )
        )

    conversation.updated_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(conversation)
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    turn_summary: TokenSummary = summarize_token_rows(turn_token_rows)

    return ChatResponse(
        conversation_id=conversation.id,
        conversation_title=conversation.title,
        user_message=_to_message_response(user_msg),
        assistant_message=_to_message_response(assistant_msg, token_rows=turn_token_rows),
        category=category,
        sentiment=sentiment,
        sentiment_source="ai_evaluated",
        token_summary=turn_summary,
        warning=warning,
    )
