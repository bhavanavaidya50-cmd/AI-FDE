from dataclasses import dataclass
from typing import Iterable, List, Optional

from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.entities import TokenUsage
from app.schemas.schemas import TokenSummary, TokenUsageItem


def estimate_tokens(text: str) -> int:
    """Fallback token estimator (~4 chars/token) used only when SDK omits usage metadata."""
    if not text:
        return 0
    return max(1, (len(text) + 3) // 4)


def compute_cost_usd(
    stage: str,
    input_tokens: int,
    output_tokens: int,
) -> tuple[Optional[float], bool]:
    """
    Compute estimated cost strictly from configured pricing rates.
    Never invents pricing rates: returns (None, False) if Gemini pricing is unconfigured.
    """
    settings = get_settings()
    if stage == "embedding_generation":
        rate = settings.embedding_price_per_1m_tokens
        if rate is None:
            return None, False
        cost = (input_tokens / 1_000_000.0) * rate
        return round(cost, 8), True

    if stage in {"query_processing", "retrieval"}:
        # Local preprocessing / vector search incurs zero external API cost.
        return 0.0, True

    if not settings.pricing_configured:
        return None, False

    in_rate = settings.gemini_input_price_per_1m_tokens or 0.0
    out_rate = settings.gemini_output_price_per_1m_tokens or 0.0
    cost = (input_tokens / 1_000_000.0) * in_rate + (output_tokens / 1_000_000.0) * out_rate
    return round(cost, 8), True


@dataclass
class RecordedUsage:
    stage: str
    model_name: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    estimated_cost_usd: Optional[float]
    cost_configured: bool


def record_token_usage(
    db: Session,
    *,
    stage: str,
    model_name: str,
    input_tokens: int,
    output_tokens: int,
    user_id: Optional[str] = None,
    conversation_id: Optional[str] = None,
    message_id: Optional[str] = None,
) -> TokenUsage:
    in_tok = max(0, int(input_tokens))
    out_tok = max(0, int(output_tokens))
    total_tok = in_tok + out_tok
    cost, configured = compute_cost_usd(stage, in_tok, out_tok)

    row = TokenUsage(
        user_id=user_id,
        conversation_id=conversation_id,
        message_id=message_id,
        stage=stage,
        model_name=model_name,
        input_tokens=in_tok,
        output_tokens=out_tok,
        total_tokens=total_tok,
        estimated_cost_usd=cost,
        cost_configured=configured,
    )
    db.add(row)
    return row


def summarize_token_rows(rows: Iterable[TokenUsage]) -> TokenSummary:
    items: List[TokenUsageItem] = []
    total_in = 0
    total_out = 0
    total_tok = 0
    total_cost = 0.0
    any_unconfigured_llm = False
    any_cost_recorded = False

    for r in rows:
        total_in += r.input_tokens
        total_out += r.output_tokens
        total_tok += r.total_tokens
        if r.cost_configured and r.estimated_cost_usd is not None:
            total_cost += r.estimated_cost_usd
            any_cost_recorded = True
        elif r.stage in {"llm_generation", "sentiment_evaluation", "resume_analysis"}:
            any_unconfigured_llm = True

        items.append(
            TokenUsageItem(
                stage=r.stage,
                model_name=r.model_name,
                input_tokens=r.input_tokens,
                output_tokens=r.output_tokens,
                total_tokens=r.total_tokens,
                estimated_cost_usd=r.estimated_cost_usd,
                cost_configured=r.cost_configured,
            )
        )

    configured = (not any_unconfigured_llm) and any_cost_recorded
    return TokenSummary(
        total_input_tokens=total_in,
        total_output_tokens=total_out,
        total_tokens=total_tok,
        total_estimated_cost_usd=round(total_cost, 8) if configured else (
            round(total_cost, 8) if any_cost_recorded and not any_unconfigured_llm else None
        ),
        cost_configured=configured,
        breakdown=items,
    )
