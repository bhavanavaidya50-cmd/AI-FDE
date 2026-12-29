import uuid
from datetime import datetime, timezone

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from app.core.database import Base


def _uuid() -> str:
    return str(uuid.uuid4())


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(String(36), primary_key=True, default=_uuid)
    email = Column(String(255), unique=True, nullable=False, index=True)
    full_name = Column(String(150), nullable=False)
    hashed_password = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="user", index=True)  # user | admin
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    conversations = relationship("Conversation", back_populates="user", cascade="all, delete-orphan")
    resumes = relationship("ResumeUpload", back_populates="user", cascade="all, delete-orphan")
    feedbacks = relationship("UserFeedback", back_populates="user", cascade="all, delete-orphan")


class Conversation(Base):
    __tablename__ = "conversations"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(255), nullable=False, default="New Conversation")
    is_deleted = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    user = relationship("User", back_populates="conversations")
    messages = relationship(
        "Message",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="Message.created_at",
    )


class Message(Base):
    __tablename__ = "messages"

    id = Column(String(36), primary_key=True, default=_uuid)
    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    role = Column(String(20), nullable=False)  # user | assistant | system
    content = Column(Text, nullable=False)
    sources_json = Column(JSON, nullable=True)
    latency_ms = Column(Integer, nullable=True)
    model_name = Column(String(100), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    conversation = relationship("Conversation", back_populates="messages")


class ResumeUpload(Base):
    __tablename__ = "resume_uploads"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    file_type = Column(String(20), nullable=False)  # pdf | docx
    file_size_bytes = Column(Integer, nullable=False)
    sha256_hash = Column(String(64), nullable=False, index=True)
    raw_text = Column(Text, nullable=False)
    status = Column(String(30), nullable=False, default="parsed")  # parsed | analyzed | error
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    user = relationship("User", back_populates="resumes")
    profile = relationship(
        "ResumeProfile",
        back_populates="resume",
        uselist=False,
        cascade="all, delete-orphan",
    )


class ResumeProfile(Base):
    __tablename__ = "resume_profiles"

    id = Column(String(36), primary_key=True, default=_uuid)
    resume_id = Column(
        String(36),
        ForeignKey("resume_uploads.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)

    skills_json = Column(JSON, nullable=False, default=list)
    technical_skills_json = Column(JSON, nullable=False, default=list)
    programming_languages_json = Column(JSON, nullable=False, default=list)
    frameworks_json = Column(JSON, nullable=False, default=list)
    education_json = Column(JSON, nullable=False, default=list)
    qualifications_json = Column(JSON, nullable=False, default=list)
    work_experience_json = Column(JSON, nullable=False, default=list)
    internships_json = Column(JSON, nullable=False, default=list)
    projects_json = Column(JSON, nullable=False, default=list)
    certifications_json = Column(JSON, nullable=False, default=list)
    experience_level = Column(String(50), nullable=False, default="entry")
    years_experience_est = Column(Float, nullable=True)

    ai_analysis_json = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow)

    resume = relationship("ResumeUpload", back_populates="profile")


class JobRecommendation(Base):
    __tablename__ = "job_recommendations"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    resume_id = Column(
        String(36),
        ForeignKey("resume_uploads.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    search_mode = Column(String(20), nullable=False, default="keyword")  # keyword | resume
    query = Column(String(500), nullable=True)

    job_title = Column(String(300), nullable=False)
    company = Column(String(255), nullable=True)
    location = Column(String(255), nullable=True)
    employment_type = Column(String(100), nullable=True)
    description_summary = Column(Text, nullable=True)
    job_url = Column(String(1000), nullable=True)

    match_score = Column(Float, nullable=False, default=0.0, index=True)
    score_breakdown_json = Column(JSON, nullable=True)
    matching_skills_json = Column(JSON, nullable=False, default=list)
    missing_skills_json = Column(JSON, nullable=False, default=list)
    match_explanation = Column(Text, nullable=True)
    recommended_preparation = Column(JSON, nullable=False, default=list)
    raw_payload_json = Column(JSON, nullable=True)

    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)


class TokenUsage(Base):
    __tablename__ = "token_usage"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    message_id = Column(
        String(36),
        ForeignKey("messages.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    stage = Column(String(50), nullable=False, index=True)
    # Stages: query_processing | embedding_generation | retrieval | llm_generation | sentiment_evaluation | resume_analysis
    model_name = Column(String(120), nullable=False)
    input_tokens = Column(Integer, nullable=False, default=0)
    output_tokens = Column(Integer, nullable=False, default=0)
    total_tokens = Column(Integer, nullable=False, default=0)
    estimated_cost_usd = Column(Float, nullable=True)
    cost_configured = Column(Boolean, nullable=False, default=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    __table_args__ = (
        Index("ix_token_usage_conv_created", "conversation_id", "created_at"),
    )


class UserFeedback(Base):
    __tablename__ = "user_feedback"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    message_id = Column(
        String(36),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    feedback_category = Column(String(20), nullable=False, index=True)  # happy | neutral | not_happy
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)

    user = relationship("User", back_populates="feedbacks")


class SentimentAnalysis(Base):
    __tablename__ = "sentiment_analysis"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    message_id = Column(
        String(36),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    sentiment = Column(String(20), nullable=False, index=True)  # positive | neutral | negative
    confidence = Column(Float, nullable=True)
    source = Column(String(30), nullable=False, default="ai_evaluated")  # always ai_evaluated here
    rationale = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)


class QueryCategory(Base):
    __tablename__ = "query_categories"

    id = Column(String(36), primary_key=True, default=_uuid)
    user_id = Column(String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    conversation_id = Column(
        String(36),
        ForeignKey("conversations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    message_id = Column(
        String(36),
        ForeignKey("messages.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    category = Column(String(80), nullable=False, index=True)
    confidence = Column(Float, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utcnow, index=True)
