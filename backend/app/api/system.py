from fastapi import APIRouter, Depends, HTTPException, status

from app.core.config import get_settings
from app.core.database import engine
from app.core.security import get_current_user, require_admin
from app.models.entities import User
from app.rag.pipeline import rag_pipeline
from app.schemas.schemas import KBStatusResponse, SystemConfigStatus

router = APIRouter(tags=["System & Health"])


@router.get("/health")
def health_check():
    settings = get_settings()
    rag_pipeline.ensure_initialized()
    kb = rag_pipeline.status()
    return {
        "status": "ok",
        "service": settings.app_name,
        "environment": settings.app_env,
        "database_dialect": engine.dialect.name,
        "gemini_configured": settings.is_gemini_configured,
        "mcp_configured": settings.is_mcp_configured,
        "pricing_configured": settings.pricing_configured,
        "kb_indexed_chunks": kb["indexed_chunks"],
        "vector_backend": kb["vector_backend"],
        "rag_degraded": kb["degraded"],
    }


@router.get("/system/status", response_model=SystemConfigStatus)
def system_status(_: User = Depends(get_current_user)):
    settings = get_settings()
    rag_pipeline.ensure_initialized()
    return SystemConfigStatus(
        gemini_configured=settings.is_gemini_configured,
        gemini_model=settings.gemini_model,
        pricing_configured=settings.pricing_configured,
        input_price_per_1m_tokens=settings.gemini_input_price_per_1m_tokens,
        output_price_per_1m_tokens=settings.gemini_output_price_per_1m_tokens,
        mcp_configured=settings.is_mcp_configured,
        database_dialect=engine.dialect.name,
        knowledge_base=KBStatusResponse(**rag_pipeline.status()),
    )


@router.post("/system/kb/reindex", response_model=KBStatusResponse)
def reindex_knowledge_base(_: User = Depends(require_admin)):
    return KBStatusResponse(**rag_pipeline.build_index(force_rebuild=True))


@router.post("/system/kb/sync", response_model=KBStatusResponse)
async def sync_knowledge_base(_: User = Depends(require_admin)):
    try:
        st = await rag_pipeline.sync_from_google_docs()
        return KBStatusResponse(**st)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Failed to sync Knowledge Base from Google Docs: {type(exc).__name__}",
        )
