import re
from typing import Any, Dict, List, Optional

from app.services.resume_parser import (
    FRAMEWORKS_AND_LIBS,
    PROGRAMMING_LANGUAGES,
    TECHNICAL_TOOLS_AND_CONCEPTS,
    _find_terms,
)

_ALL_KNOWN_SKILLS = PROGRAMMING_LANGUAGES + FRAMEWORKS_AND_LIBS + TECHNICAL_TOOLS_AND_CONCEPTS


def _pick_first(raw: Dict[str, Any], *keys: str) -> Optional[str]:
    for k in keys:
        val = raw.get(k)
        if val is not None and str(val).strip():
            return str(val).strip()
    return None


def _extract_job_skills(raw: Dict[str, Any], combined_text: str) -> List[str]:
    explicit: List[str] = []
    for k in ("skills", "required_skills", "must_have_skills", "technologies", "tags"):
        val = raw.get(k)
        if isinstance(val, list):
            explicit.extend(str(v).strip() for v in val if str(v).strip())
        elif isinstance(val, str) and val.strip():
            explicit.extend(p.strip() for p in re.split(r"[,;|/]", val) if p.strip())

    inferred_from_text = _find_terms(combined_text.lower(), _ALL_KNOWN_SKILLS)
    seen = set()
    out: List[str] = []
    for item in explicit + inferred_from_text:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            out.append(item)
    return out


def _seniority_score(candidate_level: str, job_title: str, job_desc: str) -> float:
    text = f"{job_title} {job_desc}".lower()
    if any(w in text for w in ("principal", "staff", "director", "vp", "architect")):
        job_band = 3
    elif any(w in text for w in ("senior", "sr.", "lead", "manager")):
        job_band = 2
    elif any(w in text for w in ("mid", "ii", "associate", "2+", "3+")):
        job_band = 1
    else:
        job_band = 0

    cand_map = {"entry": 0, "early-career": 1, "mid-career": 2, "mid-senior": 2, "lead/senior": 3}
    cand_band = cand_map.get((candidate_level or "entry").lower(), 1)
    diff = abs(cand_band - job_band)
    return {0: 100.0, 1: 78.0, 2: 48.0, 3: 25.0}.get(diff, 40.0)


def _education_score(candidate_quals: List[str], job_desc: str) -> float:
    low = job_desc.lower()
    mentions_degree = any(
        w in low for w in ("bachelor", "b.tech", "b.e", "master", "m.tech", "mba", "degree", "phd")
    )
    if not mentions_degree:
        return 80.0
    if not candidate_quals:
        return 45.0
    joined = " ".join(candidate_quals).lower()
    if any(w in low for w in ("phd", "doctorate")) and "phd" not in joined:
        return 55.0
    if any(w in low for w in ("master", "m.tech", "mba")) and any(
        w in joined for w in ("master", "m.tech", "mtech", "m.sc", "mca", "mba", "phd")
    ):
        return 100.0
    if any(w in joined for w in ("b.tech", "btech", "b.e", "bachelor", "b.sc", "bca", "master", "m.tech")):
        return 92.0
    return 65.0


def rank_job(
    raw_job: Dict[str, Any],
    *,
    candidate_skills: List[str],
    candidate_education: List[str],
    candidate_level: str,
    candidate_years: Optional[float],
    query_hint: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Transparent multi-factor job ranking layer over raw Alumnx MCP job listings.
    Strictly grounded in returned job fields — never invents employer requirements.
    """
    title = _pick_first(raw_job, "job_title", "title", "role", "position") or "Untitled Role"
    company = _pick_first(raw_job, "company", "company_name", "employer", "organization")
    location = _pick_first(raw_job, "location", "city", "work_location")
    emp_type = _pick_first(raw_job, "employment_type", "job_type", "type", "work_mode")
    description = _pick_first(raw_job, "description", "description_summary", "summary", "details") or ""
    job_url = _pick_first(raw_job, "url", "job_url", "apply_url", "link", "application_url")

    combined_text = f"{title}\n{description}"
    job_skills = _extract_job_skills(raw_job, combined_text)
    cand_set = {s.lower() for s in candidate_skills}

    matching = [s for s in job_skills if s.lower() in cand_set]
    missing = [s for s in job_skills if s.lower() not in cand_set]

    # 1. Technical skill overlap (weight 35%)
    if job_skills:
        skill_overlap = (len(matching) / len(job_skills)) * 100.0
    else:
        skill_overlap = 50.0 if candidate_skills else 30.0

    # 2. Required skill match (weight 20%) — checks explicit required_skills when returned
    req_raw = raw_job.get("required_skills") or raw_job.get("must_have_skills")
    if isinstance(req_raw, list) and req_raw:
        req_lower = [str(r).strip().lower() for r in req_raw if str(r).strip()]
        req_hits = sum(1 for r in req_lower if r in cand_set)
        required_match = (req_hits / len(req_lower)) * 100.0 if req_lower else skill_overlap
    else:
        required_match = skill_overlap

    # 3. Relevant experience (weight 15%)
    yr_match = re.findall(r"(\d+)\+?\s*(?:years?|yrs?)", description.lower())
    if yr_match and candidate_years is not None:
        req_yrs = min(int(y) for y in yr_match if int(y) <= 25)
        if candidate_years >= req_yrs:
            exp_score = 100.0
        else:
            exp_score = max(25.0, (candidate_years / max(1, req_yrs)) * 100.0)
    else:
        exp_score = 70.0 if candidate_level != "entry" else 60.0

    # 4. Educational qualification (weight 10%)
    edu_score = _education_score(candidate_education, description)

    # 5. Role relevance (weight 10%)
    hint_tokens = {
        t for t in re.findall(r"[a-z0-9]+", (query_hint or "").lower()) if len(t) > 2
    }
    title_tokens = {t for t in re.findall(r"[a-z0-9]+", title.lower()) if len(t) > 2}
    if hint_tokens:
        overlap = len(hint_tokens & title_tokens) / len(hint_tokens)
        role_rel = min(100.0, 45.0 + overlap * 55.0)
    else:
        ai_hits = sum(
            1 for w in ("ai", "ml", "fde", "python", "data", "engineer", "developer", "llm", "genai")
            if w in title_tokens
        )
        role_rel = min(100.0, 50.0 + ai_hits * 18.0)

    # 6. Seniority compatibility (weight 10%)
    sen_score = _seniority_score(candidate_level, title, description)

    weighted = (
        0.35 * skill_overlap
        + 0.20 * required_match
        + 0.15 * exp_score
        + 0.10 * edu_score
        + 0.10 * role_rel
        + 0.10 * sen_score
    )
    match_score = round(max(0.0, min(100.0, weighted)), 1)

    desc_summary = description[:360].strip() + ("..." if len(description) > 360 else "") if description else None

    if matching:
        explanation = (
            f"Matches {len(matching)} of {len(job_skills)} skills explicitly mentioned in the job listing "
            f"({', '.join(matching[:5])}). Seniority compatibility scored {round(sen_score)}%."
        )
    elif job_skills:
        explanation = (
            "Limited direct overlap with skills explicitly listed in the returned job description. "
            "Review the missing skills below before applying."
        )
    else:
        explanation = (
            "The returned job listing did not enumerate specific technical skills, so ranking "
            "is based on role relevance, experience, and seniority alignment."
        )

    prep = [
        f"Review and build a small hands-on example using {skill}."
        for skill in missing[:4]
    ]
    if not prep:
        prep.append("Prepare clear project walkthroughs explaining architecture, trade-offs, and evaluation.")

    return {
        "job_title": title,
        "company": company,
        "location": location,
        "employment_type": emp_type,
        "description_summary": desc_summary,
        "job_url": job_url,
        "match_score": match_score,
        "score_breakdown": {
            "technical_skill_overlap": round(skill_overlap, 1),
            "required_skill_match": round(required_match, 1),
            "relevant_experience": round(exp_score, 1),
            "educational_qualification": round(edu_score, 1),
            "role_relevance": round(role_rel, 1),
            "seniority_compatibility": round(sen_score, 1),
        },
        "matching_skills": matching[:15],
        "missing_skills": missing[:15],
        "match_explanation": explanation,
        "recommended_preparation": prep,
        "raw_payload": raw_job,
    }


def rank_jobs(
    raw_jobs: List[Dict[str, Any]],
    *,
    candidate_skills: List[str],
    candidate_education: List[str],
    candidate_level: str,
    candidate_years: Optional[float],
    query_hint: Optional[str] = None,
    role_filter: Optional[str] = None,
) -> List[Dict[str, Any]]:
    ranked = [
        rank_job(
            j,
            candidate_skills=candidate_skills,
            candidate_education=candidate_education,
            candidate_level=candidate_level,
            candidate_years=candidate_years,
            query_hint=query_hint,
        )
        for j in raw_jobs
    ]
    if role_filter and role_filter.strip():
        rf = role_filter.strip().lower()
        ranked = [r for r in ranked if rf in r["job_title"].lower() or rf in (r["description_summary"] or "").lower()]
    ranked.sort(key=lambda r: r["match_score"], reverse=True)
    return ranked
