from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api import analytics, auth, chat, feedback, jobs, resume, system
from app.core.config import get_settings
from app.core.database import SessionLocal, init_db
from app.core.security import hash_password
from app.models.entities import User
from app.rag.pipeline import rag_pipeline

settings = get_settings()


def _bootstrap_admin() -> None:
    """Create configured admin account from environment variables (never hardcoded)."""
    if not (settings.admin_email and settings.admin_password):
        return
    db = SessionLocal()
    try:
        email = settings.admin_email.strip().lower()
        existing = db.query(User).filter(User.email == email).first()
        if not existing:
            db.add(
                User(
                    email=email,
                    full_name=settings.admin_full_name,
                    hashed_password=hash_password(settings.admin_password),
                    role="admin",
                )
            )
            db.commit()
    finally:
        db.close()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # In production (e.g., Vercel serverless), Supabase migrations are already applied via Alembic;
    # avoid running DDL create_all on every cold start.
    if settings.app_env.strip().lower() != "production":
        init_db()
    _bootstrap_admin()
    rag_pipeline.ensure_initialized()
    yield


app = FastAPI(
    title="ALUMNX AI - Intelligent Career Assistant API",
    description=(
        "Production REST API powering Alumnx AI Labs' grounded Knowledge Base RAG chatbot, "
        "resume parser & analyzer, Alumnx Jobs MCP ranking engine, token tracking, and analytics."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["*"],
)


@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def global_exception_handler(_request: Request, exc: Exception):
    # Never leak stack traces, keys, or DB strings to clients.
    return JSONResponse(
        status_code=500,
        content={"detail": f"An unexpected server error occurred ({type(exc).__name__})."},
    )


prefix = settings.api_prefix
app.include_router(system.router, prefix=prefix)
app.include_router(auth.router, prefix=prefix)
app.include_router(chat.router, prefix=prefix)
app.include_router(resume.router, prefix=prefix)
app.include_router(jobs.router, prefix=prefix)
app.include_router(analytics.router, prefix=prefix)
app.include_router(feedback.router, prefix=prefix)


@app.get("/")
def root():
    return {
        "name": settings.app_name,
        "subtitle": "Your Intelligent Career Assistant",
        "docs": "/docs",
        "health": f"{prefix}/health",
    }
