from functools import lru_cache
from pathlib import Path
from typing import List, Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded strictly from environment variables."""

    model_config = SettingsConfigDict(
        env_file=(".env", "../.env"),
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_env: str = "development"
    app_name: str = "ALUMNX AI"
    debug: bool = False
    api_prefix: str = "/api"

    # Security
    jwt_secret_key: str = Field(
        default="dev-only-insecure-secret-change-in-production",
        min_length=16,
    )
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 1440

    # Optional bootstrap admin
    admin_email: Optional[str] = None
    admin_password: Optional[str] = None
    admin_full_name: str = "Alumnx Admin"

    # CORS
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    # Rate limit
    rate_limit_requests_per_minute: int = 60

    # Database
    database_url: Optional[str] = None
    supabase_url: Optional[str] = None

    # Gemini
    gemini_api_key: Optional[str] = None
    gemini_model: str = "gemini-2.5-flash"

    # Pricing (USD per 1M tokens) - None means unconfigured (never invent rates)
    gemini_input_price_per_1m_tokens: Optional[float] = None
    gemini_output_price_per_1m_tokens: Optional[float] = None
    embedding_price_per_1m_tokens: Optional[float] = 0.0

    # Knowledge base
    alumnx_kb_doc_url: str = (
        "https://docs.google.com/document/d/"
        "12lz4L7rbOod86ouZ_ir5pd_uwySbnuw6uUKwNaZcd84/edit"
    )
    alumnx_kb_export_url: str = (
        "https://docs.google.com/document/d/"
        "12lz4L7rbOod86ouZ_ir5pd_uwySbnuw6uUKwNaZcd84/export?format=txt"
    )
    alumnx_kb_local_path: str = "app/data/knowledge_base.txt"
    faiss_index_dir: str = "app/data/faiss_index"

    # RAG
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    rag_chunk_size: int = 750
    rag_chunk_overlap: int = 120
    rag_top_k: int = 6
    rag_hybrid_alpha: float = 0.65

    # MCP
    alumnx_mcp_url: Optional[str] = None
    alumnx_mcp_timeout_seconds: int = 30

    # Resume upload
    max_resume_size_mb: int = 5

    @property
    def cors_origin_list(self) -> List[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]

    @property
    def effective_database_url(self) -> str:
        if self.database_url and self.database_url.strip():
            url = self.database_url.strip()
            # Normalize postgres:// to postgresql+psycopg2://
            if url.startswith("postgres://"):
                url = "postgresql+psycopg2://" + url[len("postgres://") :]
            elif url.startswith("postgresql://"):
                url = "postgresql+psycopg2://" + url[len("postgresql://") :]
            return url
        if self.app_env.strip().lower() == "production":
            raise RuntimeError(
                "DATABASE_URL must be configured when APP_ENV=production; "
                "silent SQLite fallback is disabled in production."
            )
        data_dir = Path("app/data")
        data_dir.mkdir(parents=True, exist_ok=True)
        return f"sqlite:///{(data_dir / 'alumnx_local.db').as_posix()}"

    @property
    def pricing_configured(self) -> bool:
        return (
            self.gemini_input_price_per_1m_tokens is not None
            and self.gemini_output_price_per_1m_tokens is not None
            and self.gemini_input_price_per_1m_tokens >= 0
            and self.gemini_output_price_per_1m_tokens >= 0
        )

    @property
    def max_resume_size_bytes(self) -> int:
        return self.max_resume_size_mb * 1024 * 1024

    @property
    def is_gemini_configured(self) -> bool:
        return bool(self.gemini_api_key and self.gemini_api_key.strip())

    @property
    def is_mcp_configured(self) -> bool:
        return bool(self.alumnx_mcp_url and self.alumnx_mcp_url.strip())


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
