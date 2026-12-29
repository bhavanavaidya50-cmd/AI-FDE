import io
import os
import sys
from pathlib import Path
from types import SimpleNamespace

import docx
import pytest
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

TEST_DB = BACKEND_DIR / "app" / "data" / "test_e2e_phase2.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-e2e-phase2-suite-1234567890"
os.environ["GEMINI_API_KEY"] = ""
os.environ["ALUMNX_MCP_URL"] = ""
os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "500"

from app.core.config import get_settings
from app.core.database import Base, engine
from app.main import app
from app.mcp.alumnx_mcp import _build_args_from_schema, _parse_markdown_jobs, extract_tool_schema
from app.rag.pipeline import rag_pipeline
from app.services.token_tracker import compute_cost_usd


@pytest.fixture(scope="module")
def client():
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    rag_pipeline.build_index(force_rebuild=True)
    with TestClient(app) as c:
        yield c
    if TEST_DB.exists():
        try:
            engine.dispose()
            TEST_DB.unlink()
        except OSError:
            pass


def _make_pdf_bytes() -> bytes:
    """Build a minimal valid single-page PDF in pure Python (no pymupdf dependency)."""
    text = (
        "Priya Nair Skills: Python, FastAPI, RAG, FAISS, SQL, Docker, 3 years of experience "
        "Education: B.Tech Computer Science Work Experience: Backend Engineer building APIs"
    )
    stream = f"BT /F1 11 Tf 50 720 Td ({text}) Tj ET".encode("latin-1")
    objs = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >> endobj\n",
        f"4 0 obj << /Length {len(stream)} >> stream\n".encode("latin-1") + stream + b"\nendstream endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
    ]
    out = bytearray(b"%PDF-1.4\n")
    offsets = [0]
    for obj in objs:
        offsets.append(len(out))
        out.extend(obj)
    xref_pos = len(out)
    out.extend(f"xref\n0 {len(objs) + 1}\n0000000000 65535 f \n".encode("latin-1"))
    for off in offsets[1:]:
        out.extend(f"{off:010d} 00000 n \n".encode("latin-1"))
    out.extend(f"trailer << /Size {len(objs) + 1} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("latin-1"))
    return bytes(out)


def _make_docx_bytes() -> bytes:
    d = docx.Document()
    d.add_paragraph("Rohan Verma")
    d.add_paragraph("Skills")
    d.add_paragraph("TypeScript, React, Python, LangChain, PostgreSQL, MCP")
    d.add_paragraph("Education")
    d.add_paragraph("M.Tech Artificial Intelligence")
    d.add_paragraph("Projects")
    d.add_paragraph("Built an enterprise RAG assistant with citation tracking")
    buf = io.BytesIO()
    d.save(buf)
    return buf.getvalue()


def test_mcp_schema_compatibility_v1_and_v2():
    # MCP 2.x uses snake_case `input_schema`
    tool_v2 = SimpleNamespace(
        name="search_jobs_by_keyword",
        input_schema={"type": "object", "properties": {"query": {"type": "string"}, "limit": {"type": "integer"}}},
    )
    schema_v2 = extract_tool_schema(tool_v2)
    assert "query" in schema_v2["properties"]
    args_v2 = _build_args_from_schema(schema_v2, {"keyword": "AI Engineer", "limit": 5})
    assert args_v2 == {"query": "AI Engineer", "limit": 5}

    # MCP 1.x uses camelCase `inputSchema`
    tool_v1 = SimpleNamespace(
        name="search_jobs_by_resume",
        inputSchema={"type": "object", "properties": {"resumeText": {"type": "string"}, "topN": {"type": "number"}}},
    )
    schema_v1 = extract_tool_schema(tool_v1)
    assert _build_args_from_schema(schema_v1, {"resume_text": "Python RAG", "limit": 5}) == {
        "resumeText": "Python RAG",
        "topN": 5,
    }


def test_mcp_markdown_job_parser():
    md = (
        "Here are jobs matching your resume:\n\n"
        "1. **AI Automation Engineer** at DataBeat\n"
        "   Experience: 0-3 yrs | Location: Hyderabad, India | Skills: Python, SQL, FastAPI\n"
        "   Apply: https://alumnx.com/jobs/7896e8d9\n"
    )
    parsed = _parse_markdown_jobs(md)
    assert len(parsed) == 1
    assert parsed[0]["job_title"] == "AI Automation Engineer"
    assert parsed[0]["company"] == "DataBeat"
    assert parsed[0]["location"] == "Hyderabad, India"
    assert parsed[0]["job_url"] == "https://alumnx.com/jobs/7896e8d9"
    assert parsed[0]["skills"] == ["Python", "SQL", "FastAPI"]


def test_production_disables_sqlite_fallback(monkeypatch):
    from app.core.config import Settings

    prod_settings = Settings(app_env="production", database_url="")
    with pytest.raises(RuntimeError, match="silent SQLite fallback is disabled"):
        _ = prod_settings.effective_database_url


def test_rag_reports_degraded_state_when_embeddings_unavailable():
    rag_pipeline.build_index(force_rebuild=True)
    st = rag_pipeline.status()
    assert st["degraded"] is True
    assert st["degraded_reason"]
    assert "bm25-degraded" in st["vector_backend"]


def test_resume_rejects_empty_corrupted_and_invalid_files(client: TestClient):
    reg = client.post(
        "/api/auth/register",
        json={"email": "badfiles@example.com", "password": "Password!123", "full_name": "Bad Files"},
    )
    tok = (
        reg.json()["access_token"]
        if reg.status_code == 201
        else client.post("/api/auth/login", json={"email": "badfiles@example.com", "password": "Password!123"}).json()["access_token"]
    )
    h = {"Authorization": f"Bearer {tok}"}

    # Empty PDF
    r_empty = client.post("/api/resume/upload", headers=h, files={"file": ("empty.pdf", b"", "application/pdf")})
    assert r_empty.status_code == 400

    # Corrupted PDF
    r_corrupt_pdf = client.post("/api/resume/upload", headers=h, files={"file": ("corrupt.pdf", b"%PDF-1.4\ngarbage", "application/pdf")})
    assert r_corrupt_pdf.status_code in {400, 422}

    # Corrupted DOCX
    r_corrupt_docx = client.post(
        "/api/resume/upload",
        headers=h,
        files={"file": ("corrupt.docx", b"PK\x03\x04not-a-valid-docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")},
    )
    assert r_corrupt_docx.status_code in {400, 422}

    # Invalid extension
    r_txt = client.post("/api/resume/upload", headers=h, files={"file": ("notes.txt", b"hello", "text/plain")})
    assert r_txt.status_code == 400


def test_configured_pricing_cost_math(monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "gemini_input_price_per_1m_tokens", 0.30)
    monkeypatch.setattr(settings, "gemini_output_price_per_1m_tokens", 2.50)

    cost, configured = compute_cost_usd("llm_generation", 1000, 400)
    assert configured is True
    # (1000/1e6)*0.30 + (400/1e6)*2.50 = 0.0003 + 0.0010 = 0.0013
    assert cost == pytest.approx(0.0013, rel=1e-6)


def test_full_end_to_end_user_journey_and_isolation(client: TestClient):
    # 1. Register & verify login
    r1 = client.post(
        "/api/auth/register",
        json={"email": "e2e_user1@example.com", "password": "Password!123", "full_name": "E2E User One"},
    )
    assert r1.status_code == 201
    token1 = client.post(
        "/api/auth/login",
        json={"email": "e2e_user1@example.com", "password": "Password!123"},
    ).json()["access_token"]
    h1 = {"Authorization": f"Bearer {token1}"}

    r2 = client.post(
        "/api/auth/register",
        json={"email": "e2e_user2@example.com", "password": "Password!123", "full_name": "E2E User Two"},
    )
    assert r2.status_code == 201
    h2 = {"Authorization": f"Bearer {r2.json()['access_token']}"}

    # 2. Multi-turn RAG chat & memory persistence
    t1 = client.post("/api/chat", headers=h1, json={"message": "What are the plans and fees for the AI FDE Accelerator?"})
    assert t1.status_code == 200
    t1_data = t1.json()
    conv_id = t1_data["conversation_id"]
    msg_id = t1_data["assistant_message"]["id"]
    assert any("20,060" in s["excerpt"] or "Accelerator" in s["section"] for s in t1_data["assistant_message"]["sources"])

    t2 = client.post(
        "/api/chat",
        headers=h1,
        json={"conversation_id": conv_id, "message": "Great, what happens on Saturdays during the cohort?"},
    )
    assert t2.status_code == 200
    assert t2.json()["conversation_id"] == conv_id
    conv_detail = client.get(f"/api/conversations/{conv_id}", headers=h1).json()
    assert len(conv_detail["messages"]) == 4

    # 3. Real PDF & DOCX resume upload + analysis
    pdf_up = client.post(
        "/api/resume/upload",
        headers=h1,
        files={"file": ("priya_resume.pdf", _make_pdf_bytes(), "application/pdf")},
    )
    assert pdf_up.status_code == 201
    pdf_body = pdf_up.json()
    assert "RAG" in pdf_body["profile"]["skills"]
    assert any("B.Tech" in q for q in pdf_body["profile"]["qualifications"])

    docx_up = client.post(
        "/api/resume/upload",
        headers=h1,
        files={
            "file": (
                "rohan_resume.docx",
                _make_docx_bytes(),
                "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
            )
        },
    )
    assert docx_up.status_code == 201
    docx_body = docx_up.json()
    assert "MCP" in docx_body["profile"]["skills"]
    assert any("M.Tech" in q for q in docx_body["profile"]["qualifications"])

    analyzed = client.post(f"/api/resume/{pdf_body['id']}/analyze", headers=h1)
    assert analyzed.status_code == 200
    assert analyzed.json()["status"] == "analyzed"
    assert analyzed.json()["profile"]["ai_analysis"]["analysis_source"] in {"gemini_ai", "parser_summary"}

    # 4. Cross-user resume isolation
    assert client.get(f"/api/resume/{pdf_body['id']}", headers=h2).status_code == 404
    assert client.delete(f"/api/resume/{pdf_body['id']}", headers=h2).status_code == 404

    # 5. MCP resume-based job search fails transparently (no fabricated jobs) when unconfigured
    rec = client.post("/api/jobs/recommendations", headers=h1, json={"resume_id": pdf_body["id"]})
    assert rec.status_code == 200
    assert rec.json()["status"] == "mcp_unconfigured"
    assert rec.json()["jobs"] == []

    # 6. Explicit human feedback strictly separated from AI-evaluated sentiment
    fb = client.post(
        "/api/feedback",
        headers=h1,
        json={"conversation_id": conv_id, "message_id": msg_id, "feedback_category": "happy", "comment": "Accurate KB excerpts"},
    )
    assert fb.status_code == 201
    sent = client.get("/api/analytics/sentiment", headers=h1).json()
    assert sent["human_provided"]["happy"] == 1
    assert sent["human_provided"]["source"] == "human_provided"
    assert sent["ai_evaluated"]["source"] == "ai_evaluated"
    assert sent["ai_evaluated"]["total"] == 2

    # 7. Analytics isolation: user 2 sees zero of user 1's records
    ov1 = client.get("/api/analytics/overview", headers=h1).json()
    ov2 = client.get("/api/analytics/overview", headers=h2).json()
    assert ov1["total_conversations"] == 1
    assert ov1["total_queries"] == 2
    assert ov1["feedback_count"] == 1
    assert ov2["total_conversations"] == 0
    assert ov2["total_queries"] == 0
    assert ov2["feedback_count"] == 0
