from typing import Optional, Tuple

from app.services.gemini_service import gemini_service, GeminiResult

QUERY_CATEGORIES = [
    "Programs and Courses",
    "Cohorts",
    "Career Guidance",
    "Job Opportunities",
    "Resume Analysis",
    "Organization Information",
    "Other",
]

_CATEGORY_KEYWORDS = {
    "Programs and Courses": [
        "accelerator", "program", "course", "curriculum", "week", "fee", "price",
        "cost", "gst", "mentorship", "standard", "placement support", "syllabus",
        "rag", "mcp", "orchard", "certificate", "workshop", "project",
    ],
    "Cohorts": [
        "cohort", "batch", "date", "schedule", "timing", "jan", "feb", "saturday",
        "live session", "start", "duration", "evening", "weekday", "talent hunt",
    ],
    "Resume Analysis": [
        "resume", "cv", "profile", "skill gap", "skills", "experience level",
        "strength", "ats", "portfolio", "audit",
    ],
    "Job Opportunities": [
        "job", "jobs", "hiring", "role", "vacancy", "opening", "salary", "lpa",
        "internship", "referral", "career opportunity", "apply", "recruiter",
        "placement", "board",
    ],
    "Career Guidance": [
        "career", "roadmap", "interview", "transition", "fresher", "senior",
        "switch", "advice", "mistake", "learn", "fde", "ai engineer", "ml engineer",
        "data scientist", "mock",
    ],
    "Organization Information": [
        "alumnx", "vijender", "founder", "ceo", "hyderabad", "address", "contact",
        "email", "phone", "whatsapp", "about", "company", "who is", "success story",
        "alumni", "agrigpt", "corporate", "iit",
    ],
}


def classify_query(query: str) -> Tuple[str, float]:
    """Deterministic keyword-scoring classifier across the 7 required analytics categories."""
    q = (query or "").lower()
    best_cat = "Other"
    best_score = 0
    for cat, keywords in _CATEGORY_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in q)
        if hits > best_score:
            best_score = hits
            best_cat = cat
    if best_score == 0:
        return "Other", 0.35
    confidence = min(0.96, 0.55 + 0.1 * best_score)
    return best_cat, round(confidence, 2)


_POS_WORDS = {
    "thanks", "thank", "great", "awesome", "helpful", "love", "amazing", "clear",
    "good", "excellent", "appreciate", "nice", "perfect", "excited", "useful",
}
_NEG_WORDS = {
    "bad", "confusing", "useless", "wrong", "terrible", "frustrated", "hate",
    "disappointed", "poor", "unhelpful", "annoyed", "stuck", "error", "broken",
    "expensive", "scam", "worst",
}


def heuristic_sentiment(text: str) -> Tuple[str, float, str]:
    tokens = set((text or "").lower().replace(".", " ").replace(",", " ").split())
    pos = len(tokens & _POS_WORDS)
    neg = len(tokens & _NEG_WORDS)
    if pos > neg:
        return "positive", min(0.85, 0.55 + 0.1 * pos), "Positive phrasing detected in message context."
    if neg > pos:
        return "negative", min(0.85, 0.55 + 0.1 * neg), "Negative phrasing detected in message context."
    return "neutral", 0.6, "Informational or neutral query tone."


def evaluate_sentiment_with_ai(
    user_message: str,
    assistant_reply: str,
) -> tuple[str, float, str, Optional[GeminiResult]]:
    """
    Independently evaluate conversational sentiment (AI Evaluated).
    Uses Gemini when configured; falls back to transparent lexicon heuristic otherwise.
    Never conflated with human-provided UserFeedback.
    """
    prompt = (
        "Classify the user's sentiment from this conversation turn.\n"
        "Respond strictly as JSON: "
        '{"sentiment": "positive"|"neutral"|"negative", "confidence": 0.0-1.0, "rationale": "short reason"}\n\n'
        f"User message:\n<<<{user_message[:1200]}>>>\n\n"
        f"Assistant response:\n<<<{assistant_reply[:800]}>>>"
    )
    parsed, result = gemini_service.generate_json(
        prompt,
        system_instruction="You are a concise sentiment evaluator. Return valid JSON only.",
        temperature=0.0,
        max_output_tokens=150,
    )
    if parsed and parsed.get("sentiment") in {"positive", "neutral", "negative"}:
        try:
            conf = float(parsed.get("confidence", 0.7))
        except (TypeError, ValueError):
            conf = 0.7
        conf = max(0.0, min(1.0, conf))
        rationale = str(parsed.get("rationale", "AI-evaluated from conversational context."))[:400]
        return parsed["sentiment"], round(conf, 2), rationale, result

    sent, conf, rationale = heuristic_sentiment(user_message)
    return sent, conf, rationale, (result if result.input_tokens or result.output_tokens else None)
