from typing import List, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import get_current_user
from app.mcp.alumnx_mcp import alumnx_mcp_client
from app.models.entities import JobRecommendation, ResumeUpload, User
from app.schemas.schemas import (
    JobCardResponse,
    JobRecommendationRequest,
    JobSearchRequest,
    JobsResultResponse,
    ScoreBreakdown,
)
from app.services.job_ranker import rank_jobs

router = APIRouter(prefix="/jobs", tags=["Jobs & MCP"])


def _persist_and_format_jobs(
    db: Session,
    *,
    user: User,
    resume_id: Optional[str],
    search_mode: str,
    query: Optional[str],
    ranked: List[dict],
) -> List[JobCardResponse]:
    cards: List[JobCardResponse] = []
    for item in ranked:
        rec = JobRecommendation(
            user_id=user.id,
            resume_id=resume_id,
            search_mode=search_mode,
            query=query,
            job_title=item["job_title"],
            company=item.get("company"),
            location=item.get("location"),
            employment_type=item.get("employment_type"),
            description_summary=item.get("description_summary"),
            job_url=item.get("job_url"),
            match_score=item["match_score"],
            score_breakdown_json=item.get("score_breakdown"),
            matching_skills_json=item.get("matching_skills", []),
            missing_skills_json=item.get("missing_skills", []),
            match_explanation=item.get("match_explanation"),
            recommended_preparation=item.get("recommended_preparation", []),
            raw_payload_json=item.get("raw_payload"),
        )
        db.add(rec)
        db.flush()
        cards.append(
            JobCardResponse(
                id=rec.id,
                job_title=rec.job_title,
                company=rec.company,
                location=rec.location,
                employment_type=rec.employment_type,
                description_summary=rec.description_summary,
                job_url=rec.job_url,
                match_score=rec.match_score,
                score_breakdown=ScoreBreakdown(**item["score_breakdown"]) if item.get("score_breakdown") else None,
                matching_skills=rec.matching_skills_json or [],
                missing_skills=rec.missing_skills_json or [],
                match_explanation=rec.match_explanation,
                recommended_preparation=rec.recommended_preparation or [],
                search_mode=rec.search_mode,
                created_at=rec.created_at,
            )
        )
    db.commit()
    return cards


@router.get("/mcp/tools")
async def discover_mcp_tools(_: User = Depends(get_current_user)):
    """Read-only discovery of exposed Alumnx MCP tool names and schemas (never leaks MCP URL)."""
    result = await alumnx_mcp_client.discover_tools()
    return {
        "status": result.status,
        "message": result.message,
        "tools_discovered": result.tools_discovered,
        "tool_schemas": result.tool_schemas,
        "allowed_tools": ["search_jobs_by_keyword", "search_jobs_by_resume"],
        "forbidden_tools_blocked": ["post_job", "create_job", "delete_job", "update_job"],
    }


@router.post("/search", response_model=JobsResultResponse)
async def search_jobs(
    payload: JobSearchRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _: None = Depends(enforce_rate_limit),
):
    candidate_skills: List[str] = []
    candidate_edu: List[str] = []
    candidate_level = "early-career"
    candidate_years = None
    resume_id = None

    if payload.resume_id:
        resume = (
            db.query(ResumeUpload)
            .filter(ResumeUpload.id == payload.resume_id, ResumeUpload.user_id == current_user.id)
            .first()
        )
        if resume and resume.profile:
            resume_id = resume.id
            candidate_skills = resume.profile.skills_json or []
            candidate_edu = resume.profile.qualifications_json or resume.profile.education_json or []
            candidate_level = resume.profile.experience_level
            candidate_years = resume.profile.years_experience_est

    mcp_result = await alumnx_mcp_client.search_jobs_by_keyword(
        keyword=payload.keyword,
        location=payload.location,
        limit=payload.limit,
    )
    if mcp_result.status != "ok":
        return JobsResultResponse(
            status=mcp_result.status,
            message=mcp_result.message,
            tools_discovered=mcp_result.tools_discovered,
            tool_used=mcp_result.tool_used,
            jobs=[],
        )

    ranked = rank_jobs(
        mcp_result.jobs,
        candidate_skills=candidate_skills,
        candidate_education=candidate_edu,
        candidate_level=candidate_level,
        candidate_years=candidate_years,
        query_hint=payload.keyword,
    )
    cards = _persist_and_format_jobs(
        db,
        user=current_user,
        resume_id=resume_id,
        search_mode="keyword",
        query=payload.keyword,
        ranked=ranked[: payload.limit],
    )
    return JobsResultResponse(
        status="ok",
        tools_discovered=mcp_result.tools_discovered,
        tool_used=mcp_result.tool_used,
        jobs=cards,
    )


@router.post("/recommendations", response_model=JobsResultResponse)
async def recommend_jobs_by_resume(
    payload: JobRecommendationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _: None = Depends(enforce_rate_limit),
):
    resume = (
        db.query(ResumeUpload)
        .filter(ResumeUpload.id == payload.resume_id, ResumeUpload.user_id == current_user.id)
        .first()
    )
    if not resume or not resume.profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    mcp_result = await alumnx_mcp_client.search_jobs_by_resume(
        resume_text=resume.raw_text,
        skills=resume.profile.skills_json or [],
        limit=payload.limit,
    )
    if mcp_result.status != "ok":
        return JobsResultResponse(
            status=mcp_result.status,
            message=mcp_result.message,
            tools_discovered=mcp_result.tools_discovered,
            tool_used=mcp_result.tool_used,
            jobs=[],
        )

    ranked = rank_jobs(
        mcp_result.jobs,
        candidate_skills=resume.profile.skills_json or [],
        candidate_education=resume.profile.qualifications_json or resume.profile.education_json or [],
        candidate_level=resume.profile.experience_level,
        candidate_years=resume.profile.years_experience_est,
        query_hint=payload.role_filter,
        role_filter=payload.role_filter,
    )
    cards = _persist_and_format_jobs(
        db,
        user=current_user,
        resume_id=resume.id,
        search_mode="resume",
        query=payload.role_filter or resume.original_filename,
        ranked=ranked[: payload.limit],
    )
    return JobsResultResponse(
        status="ok",
        tools_discovered=mcp_result.tools_discovered,
        tool_used=mcp_result.tool_used,
        jobs=cards,
    )
