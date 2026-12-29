import hashlib
import io
import re
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple


# Curated canonical skill taxonomy used strictly for matching against extracted resume text.
PROGRAMMING_LANGUAGES = [
    "python", "javascript", "typescript", "java", "c++", "c#", "go", "golang",
    "rust", "sql", "r", "scala", "kotlin", "swift", "php", "ruby", "bash", "shell",
    "html", "css",
]

FRAMEWORKS_AND_LIBS = [
    "react", "next.js", "nextjs", "vue", "angular", "tailwind", "tailwindcss",
    "fastapi", "flask", "django", "node.js", "nodejs", "express", "spring boot",
    "pytorch", "tensorflow", "keras", "scikit-learn", "sklearn", "pandas", "numpy",
    "langchain", "langgraph", "llamaindex", "crewai", "google adk", "agno",
    "huggingface", "transformers", "streamlit", "gradio", "sqlalchemy", "pydantic",
]

TECHNICAL_TOOLS_AND_CONCEPTS = [
    "machine learning", "deep learning", "nlp", "natural language processing",
    "computer vision", "generative ai", "genai", "llm", "llms", "rag",
    "retrieval-augmented generation", "prompt engineering", "fine-tuning",
    "embeddings", "vector database", "faiss", "pinecone", "chroma", "chromadb",
    "weaviate", "qdrant", "pgvector", "bm25", "mcp", "model context protocol",
    "ai agents", "agentic ai", "multi-agent", "rest api", "graphql", "microservices",
    "docker", "kubernetes", "git", "github", "ci/cd", "aws", "azure", "gcp",
    "google cloud", "vercel", "render", "supabase", "postgresql", "postgres",
    "mysql", "mongodb", "redis", "elasticsearch", "spark", "airflow", "mlops",
    "langsmith", "ragas", "evaluation", "guardrails", "openapi", "linux",
    "data analysis", "data science", "statistics", "power bi", "tableau", "excel",
]

DEGREE_PATTERNS = [
    r"\b(?:b\.?tech|b\.?e\.?|bachelor(?:'s)?(?:\s+of\s+[a-z\s]+)?|b\.?sc|bca)\b[^\n]{0,80}",
    r"\b(?:m\.?tech|m\.?e\.?|master(?:'s)?(?:\s+of\s+[a-z\s]+)?|m\.?sc|mca|mba)\b[^\n]{0,80}",
    r"\b(?:ph\.?d|doctorate)\b[^\n]{0,80}",
    r"\bdiploma\b[^\n]{0,80}",
]

CERT_SECTION_KEYWORDS = {"certification", "certifications", "certificates", "licenses"}
EDU_SECTION_KEYWORDS = {"education", "academic", "academics", "qualification", "qualifications"}
EXP_SECTION_KEYWORDS = {"experience", "work experience", "employment", "career history", "professional experience"}
INTERN_SECTION_KEYWORDS = {"internship", "internships"}
PROJ_SECTION_KEYWORDS = {"project", "projects", "key projects", "academic projects"}


@dataclass
class ExtractedResume:
    raw_text: str
    file_type: str
    sha256_hash: str
    skills: List[str] = field(default_factory=list)
    technical_skills: List[str] = field(default_factory=list)
    programming_languages: List[str] = field(default_factory=list)
    frameworks: List[str] = field(default_factory=list)
    education: List[str] = field(default_factory=list)
    qualifications: List[str] = field(default_factory=list)
    work_experience: List[str] = field(default_factory=list)
    internships: List[str] = field(default_factory=list)
    projects: List[str] = field(default_factory=list)
    certifications: List[str] = field(default_factory=list)
    experience_level: str = "entry"
    years_experience_est: Optional[float] = None


def detect_and_validate_file(filename: str, content: bytes, max_bytes: int) -> Tuple[str, str]:
    """Validate extension, magic bytes, and size to prevent disguised malicious uploads."""
    if not content:
        raise ValueError("Uploaded file is empty.")
    if len(content) > max_bytes:
        raise ValueError(f"File exceeds maximum allowed size of {max_bytes // (1024 * 1024)} MB.")

    lower = (filename or "").lower().strip()
    if lower.endswith(".pdf"):
        if not content.startswith(b"%PDF"):
            raise ValueError("File extension is .pdf but content is not a valid PDF document.")
        return "pdf", lower
    if lower.endswith(".docx"):
        # DOCX files are ZIP archives starting with PK\x03\x04
        if not content.startswith(b"PK\x03\x04"):
            raise ValueError("File extension is .docx but content is not a valid DOCX archive.")
        return "docx", lower

    raise ValueError("Only PDF (.pdf) and Word (.docx) resume files are supported.")


def extract_text_from_pdf(content: bytes) -> str:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(content))
    if reader.is_encrypted:
        raise ValueError("Encrypted PDF resumes are not supported. Please upload an unencrypted PDF.")
    parts: List[str] = []
    for page in reader.pages:
        txt = page.extract_text() or ""
        if txt.strip():
            parts.append(txt.strip())
    return "\n\n".join(parts).strip()


def extract_text_from_docx(content: bytes) -> str:
    from docx import Document

    doc = Document(io.BytesIO(content))
    parts: List[str] = []
    for para in doc.paragraphs:
        t = para.text.strip()
        if t:
            parts.append(t)
    for table in doc.tables:
        for row in table.rows:
            cells = [c.text.strip() for c in row.cells if c.text.strip()]
            if cells:
                parts.append(" | ".join(cells))
    return "\n".join(parts).strip()


def _find_terms(text_lower: str, vocabulary: List[str]) -> List[str]:
    found: List[str] = []
    for term in vocabulary:
        escaped = re.escape(term)
        pattern = rf"(?<![a-z0-9]){escaped}(?![a-z0-9])"
        if re.search(pattern, text_lower):
            # Pretty canonical casing for display
            found.append(term.upper() if len(term) <= 3 and term.isalpha() else term.title() if " " in term else term)
    # Deduplicate preserving order
    seen = set()
    unique = []
    for item in found:
        key = item.lower()
        if key not in seen:
            seen.add(key)
            unique.append(item)
    return unique


def _split_sections(raw_text: str) -> Dict[str, List[str]]:
    sections: Dict[str, List[str]] = {"general": []}
    current = "general"
    for line in raw_text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        cleaned_hdr = re.sub(r"[:\-_•]+$", "", stripped).strip().lower()
        if len(stripped) <= 45 and cleaned_hdr in (
            CERT_SECTION_KEYWORDS
            | EDU_SECTION_KEYWORDS
            | EXP_SECTION_KEYWORDS
            | INTERN_SECTION_KEYWORDS
            | PROJ_SECTION_KEYWORDS
            | {"skills", "technical skills", "summary", "objective", "achievements"}
        ):
            current = cleaned_hdr
            sections.setdefault(current, [])
            continue
        sections.setdefault(current, []).append(stripped)
    return sections


def _estimate_experience(text_lower: str, work_lines: List[str], intern_lines: List[str]) -> tuple[str, Optional[float]]:
    years_matches = re.findall(r"(\d+(?:\.\d+)?)\+?\s*(?:years?|yrs?)\s+(?:of\s+)?(?:experience|exp)?", text_lower)
    years: Optional[float] = None
    if years_matches:
        vals = [float(v) for v in years_matches if float(v) <= 45]
        if vals:
            years = max(vals)

    if years is not None:
        if years >= 8:
            return "lead/senior", years
        if years >= 4:
            return "mid-senior", years
        if years >= 1:
            return "early-career", years
        return "entry", years

    if len(work_lines) >= 6:
        return "mid-career", None
    if work_lines:
        return "early-career", None
    if intern_lines:
        return "entry", 0.5
    return "entry", None


def parse_resume_bytes(filename: str, content: bytes, max_bytes: int) -> ExtractedResume:
    """Securely parse PDF/DOCX bytes in memory (no public files saved)."""
    file_type, _ = detect_and_validate_file(filename, content, max_bytes)
    sha256_hash = hashlib.sha256(content).hexdigest()

    if file_type == "pdf":
        raw_text = extract_text_from_pdf(content)
    else:
        raw_text = extract_text_from_docx(content)

    if len(raw_text.strip()) < 20:
        raise ValueError("Could not extract sufficient text from the resume. Ensure it is not a scanned image PDF.")

    text_lower = raw_text.lower()
    langs = _find_terms(text_lower, PROGRAMMING_LANGUAGES)
    frameworks = _find_terms(text_lower, FRAMEWORKS_AND_LIBS)
    tech = _find_terms(text_lower, TECHNICAL_TOOLS_AND_CONCEPTS)

    combined_skills: List[str] = []
    seen = set()
    for s in langs + frameworks + tech:
        if s.lower() not in seen:
            seen.add(s.lower())
            combined_skills.append(s)

    sections = _split_sections(raw_text)

    def collect(keys: set[str], limit: int = 12) -> List[str]:
        out: List[str] = []
        for k, lines in sections.items():
            if k in keys:
                out.extend(lines)
        return out[:limit]

    education = collect(EDU_SECTION_KEYWORDS, 10)
    work_exp = collect(EXP_SECTION_KEYWORDS, 18)
    internships = collect(INTERN_SECTION_KEYWORDS, 10)
    projects = collect(PROJ_SECTION_KEYWORDS, 12)
    certs = collect(CERT_SECTION_KEYWORDS, 10)

    # Extract explicit qualification mentions even if section heading was non-standard
    qualifications: List[str] = []
    seen_q = set()
    for pat in DEGREE_PATTERNS:
        for m in re.findall(pat, raw_text, flags=re.IGNORECASE):
            clean_m = " ".join(m.strip().split())
            if clean_m.lower() not in seen_q:
                seen_q.add(clean_m.lower())
                qualifications.append(clean_m[:120])

    if not education and qualifications:
        education = qualifications[:6]

    exp_level, years_est = _estimate_experience(text_lower, work_exp, internships)

    return ExtractedResume(
        raw_text=raw_text[:25000],
        file_type=file_type,
        sha256_hash=sha256_hash,
        skills=combined_skills,
        technical_skills=tech,
        programming_languages=langs,
        frameworks=frameworks,
        education=education,
        qualifications=qualifications[:10],
        work_experience=work_exp,
        internships=internships,
        projects=projects,
        certifications=certs,
        experience_level=exp_level,
        years_experience_est=years_est,
    )
