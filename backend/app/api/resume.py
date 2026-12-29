from typing import List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.rate_limit import enforce_rate_limit
from app.core.security import get_current_user
from app.models.entities import ResumeProfile, ResumeUpload, User
from app.schemas.schemas import ResumeProfileResponse, ResumeUploadResponse
from app.services.resume_analyzer import analyze_resume_profile
from app.services.resume_parser import parse_resume_bytes

router = APIRouter(prefix="/resume", tags=["Resume Analysis"])


def _to_profile_response(profile: ResumeProfile) -> ResumeProfileResponse:
    return ResumeProfileResponse(
        resume_id=profile.resume_id,
        skills=profile.skills_json or [],
        technical_skills=profile.technical_skills_json or [],
        programming_languages=profile.programming_languages_json or [],
        frameworks=profile.frameworks_json or [],
        education=profile.education_json or [],
        qualifications=profile.qualifications_json or [],
        work_experience=profile.work_experience_json or [],
        internships=profile.internships_json or [],
        projects=profile.projects_json or [],
        certifications=profile.certifications_json or [],
        experience_level=profile.experience_level,
        years_experience_est=profile.years_experience_est,
        ai_analysis=profile.ai_analysis_json,
    )


def _to_upload_response(upload: ResumeUpload) -> ResumeUploadResponse:
    return ResumeUploadResponse(
        id=upload.id,
        original_filename=upload.original_filename,
        file_type=upload.file_type,
        file_size_bytes=upload.file_size_bytes,
        status=upload.status,
        created_at=upload.created_at,
        profile=_to_profile_response(upload.profile) if upload.profile else None,
    )


@router.get("", response_model=List[ResumeUploadResponse])
def list_resumes(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    uploads = (
        db.query(ResumeUpload)
        .filter(ResumeUpload.user_id == current_user.id)
        .order_by(ResumeUpload.created_at.desc())
        .all()
    )
    return [_to_upload_response(u) for u in uploads]


@router.post("/upload", response_model=ResumeUploadResponse, status_code=status.HTTP_201_CREATED)
async def upload_resume(
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _: None = Depends(enforce_rate_limit),
):
    settings = get_settings()
    content = await file.read()
    # Immediately validate size, extension, and magic bytes; never save file publicly.
    try:
        extracted = parse_resume_bytes(
            filename=file.filename or "resume",
            content=content,
            max_bytes=settings.max_resume_size_bytes,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Failed to parse the uploaded document. Ensure it is a valid, unencrypted PDF or DOCX file.",
        )

    safe_name = (file.filename or "resume").replace("\\", "/").split("/")[-1][:200]
    upload = ResumeUpload(
        user_id=current_user.id,
        original_filename=safe_name,
        file_type=extracted.file_type,
        file_size_bytes=len(content),
        sha256_hash=extracted.sha256_hash,
        raw_text=extracted.raw_text,
        status="parsed",
    )
    db.add(upload)
    db.flush()

    profile = ResumeProfile(
        resume_id=upload.id,
        user_id=current_user.id,
        skills_json=extracted.skills,
        technical_skills_json=extracted.technical_skills,
        programming_languages_json=extracted.programming_languages,
        frameworks_json=extracted.frameworks,
        education_json=extracted.education,
        qualifications_json=extracted.qualifications,
        work_experience_json=extracted.work_experience,
        internships_json=extracted.internships,
        projects_json=extracted.projects,
        certifications_json=extracted.certifications,
        experience_level=extracted.experience_level,
        years_experience_est=extracted.years_experience_est,
    )
    db.add(profile)
    db.commit()
    db.refresh(upload)
    return _to_upload_response(upload)


@router.get("/{resume_id}", response_model=ResumeUploadResponse)
def get_resume(
    resume_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    upload = (
        db.query(ResumeUpload)
        .filter(ResumeUpload.id == resume_id, ResumeUpload.user_id == current_user.id)
        .first()
    )
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    return _to_upload_response(upload)


@router.post("/{resume_id}/analyze", response_model=ResumeUploadResponse)
def analyze_resume(
    resume_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    _: None = Depends(enforce_rate_limit),
):
    upload = (
        db.query(ResumeUpload)
        .filter(ResumeUpload.id == resume_id, ResumeUpload.user_id == current_user.id)
        .first()
    )
    if not upload or not upload.profile:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")

    analysis = analyze_resume_profile(db, resume=upload, profile=upload.profile, user=current_user)
    upload.profile.ai_analysis_json = analysis
    upload.status = "analyzed"
    db.commit()
    db.refresh(upload)
    return _to_upload_response(upload)


@router.delete("/{resume_id}", status_code=status.HTTP_200_OK)
def delete_resume(
    resume_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    upload = (
        db.query(ResumeUpload)
        .filter(ResumeUpload.id == resume_id, ResumeUpload.user_id == current_user.id)
        .first()
    )
    if not upload:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Resume not found.")
    db.delete(upload)
    db.commit()
    return {"status": "deleted", "id": resume_id}
