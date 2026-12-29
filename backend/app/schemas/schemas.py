from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# =============================================================================
# Auth
# =============================================================================
class RegisterRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=2, max_length=120)


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    full_name: str
    role: str
    is_active: bool
    created_at: datetime


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserResponse


# =============================================================================
# Chat & Tokens
# =============================================================================
class SourceReference(BaseModel):
    chunk_id: str
    section: str
    source_url: str
    excerpt: str
    score: float


class TokenUsageItem(BaseModel):
    stage: str
    model_name: str
    input_tokens: int
    output_tokens: int
    total_tokens: int
    estimated_cost_usd: Optional[float] = None
    cost_configured: bool = False


class TokenSummary(BaseModel):
    total_input_tokens: int = 0
    total_output_tokens: int = 0
    total_tokens: int = 0
    total_estimated_cost_usd: Optional[float] = None
    cost_configured: bool = False
    breakdown: List[TokenUsageItem] = Field(default_factory=list)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=4000)
    conversation_id: Optional[str] = None
    regenerate: bool = False


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    role: str
    content: str
    sources: List[SourceReference] = Field(default_factory=list)
    latency_ms: Optional[int] = None
    model_name: Optional[str] = None
    created_at: datetime
    feedback: Optional[str] = None
    token_summary: Optional[TokenSummary] = None


class ConversationListItem(BaseModel):
    id: str
    title: str
    message_count: int = 0
    total_tokens: int = 0
    estimated_cost_usd: Optional[float] = None
    category: Optional[str] = None
    sentiment: Optional[str] = None
    feedback_source: Optional[str] = None
    created_at: datetime
    updated_at: datetime


class ConversationRenameRequest(BaseModel):
    title: str = Field(min_length=1, max_length=255)


class ConversationDetailResponse(BaseModel):
    id: str
    title: str
    created_at: datetime
    updated_at: datetime
    messages: List[MessageResponse]
    token_summary: TokenSummary


class ChatResponse(BaseModel):
    conversation_id: str
    conversation_title: str
    user_message: MessageResponse
    assistant_message: MessageResponse
    category: str
    sentiment: Optional[str] = None
    sentiment_source: str = "ai_evaluated"
    token_summary: TokenSummary
    warning: Optional[str] = None


# =============================================================================
# Resume & Jobs
# =============================================================================
class ResumeProfileResponse(BaseModel):
    resume_id: str
    skills: List[str] = Field(default_factory=list)
    technical_skills: List[str] = Field(default_factory=list)
    programming_languages: List[str] = Field(default_factory=list)
    frameworks: List[str] = Field(default_factory=list)
    education: List[str] = Field(default_factory=list)
    qualifications: List[str] = Field(default_factory=list)
    work_experience: List[str] = Field(default_factory=list)
    internships: List[str] = Field(default_factory=list)
    projects: List[str] = Field(default_factory=list)
    certifications: List[str] = Field(default_factory=list)
    experience_level: str = "entry"
    years_experience_est: Optional[float] = None
    ai_analysis: Optional[Dict[str, Any]] = None


class ResumeUploadResponse(BaseModel):
    id: str
    original_filename: str
    file_type: str
    file_size_bytes: int
    status: str
    created_at: datetime
    profile: Optional[ResumeProfileResponse] = None


class JobSearchRequest(BaseModel):
    keyword: str = Field(min_length=1, max_length=200)
    location: Optional[str] = Field(default=None, max_length=120)
    resume_id: Optional[str] = None
    limit: int = Field(default=10, ge=1, le=50)


class JobRecommendationRequest(BaseModel):
    resume_id: str
    role_filter: Optional[str] = Field(default=None, max_length=120)
    limit: int = Field(default=10, ge=1, le=50)


class ScoreBreakdown(BaseModel):
    technical_skill_overlap: float
    required_skill_match: float
    relevant_experience: float
    educational_qualification: float
    role_relevance: float
    seniority_compatibility: float


class JobCardResponse(BaseModel):
    id: str
    job_title: str
    company: Optional[str] = None
    location: Optional[str] = None
    employment_type: Optional[str] = None
    description_summary: Optional[str] = None
    job_url: Optional[str] = None
    match_score: float
    score_breakdown: Optional[ScoreBreakdown] = None
    matching_skills: List[str] = Field(default_factory=list)
    missing_skills: List[str] = Field(default_factory=list)
    match_explanation: Optional[str] = None
    recommended_preparation: List[str] = Field(default_factory=list)
    search_mode: str = "keyword"
    created_at: datetime


class JobsResultResponse(BaseModel):
    status: Literal["ok", "mcp_unconfigured", "mcp_error"]
    message: Optional[str] = None
    tools_discovered: List[str] = Field(default_factory=list)
    tool_used: Optional[str] = None
    jobs: List[JobCardResponse] = Field(default_factory=list)


# =============================================================================
# Feedback
# =============================================================================
class FeedbackCreateRequest(BaseModel):
    conversation_id: str
    message_id: str
    feedback_category: Literal["happy", "neutral", "not_happy"]
    comment: Optional[str] = Field(default=None, max_length=1000)


class FeedbackResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    conversation_id: str
    message_id: str
    feedback_category: str
    comment: Optional[str] = None
    source: str = "human_provided"
    created_at: datetime


# =============================================================================
# Knowledge Base & Settings
# =============================================================================
class KBStatusResponse(BaseModel):
    doc_url: str
    local_file_exists: bool
    indexed_chunks: int
    embedding_model: str
    vector_backend: str
    degraded: bool = False
    degraded_reason: Optional[str] = None
    last_indexed_at: Optional[str] = None
    content_hash: Optional[str] = None


class SystemConfigStatus(BaseModel):
    gemini_configured: bool
    gemini_model: str
    pricing_configured: bool
    input_price_per_1m_tokens: Optional[float] = None
    output_price_per_1m_tokens: Optional[float] = None
    mcp_configured: bool
    database_dialect: str
    knowledge_base: KBStatusResponse
