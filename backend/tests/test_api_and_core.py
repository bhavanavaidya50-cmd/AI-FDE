import os
import sys
from pathlib import Path

# Ensure backend app is importable
BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))
os.chdir(BACKEND_DIR)

# Use isolated in-memory/temp SQLite DB for automated tests
TEST_DB = BACKEND_DIR / "app" / "data" / "test_alumnx.db"
if TEST_DB.exists():
    TEST_DB.unlink()

os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB.as_posix()}"
os.environ["JWT_SECRET_KEY"] = "test-secret-key-for-automated-pytest-suite-123456"
os.environ["GEMINI_API_KEY"] = ""
os.environ["ALUMNX_MCP_URL"] = ""
os.environ["RATE_LIMIT_REQUESTS_PER_MINUTE"] = "500"

import pytest
from fastapi.testclient import TestClient

from app.core.database import Base, engine
from app.main import app
from app.mcp.alumnx_mcp import FORBIDDEN_MCP_TOOLS, alumnx_mcp_client
from app.rag.pipeline import rag_pipeline
from app.services.job_ranker import rank_jobs
from app.services.resume_parser import detect_and_validate_file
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


def _auth_header(client: TestClient, email: str, password: str = "StrongPass!123", name: str = "Test User") -> dict:
    reg = client.post(
        "/api/auth/register",
        json={"email": email, "password": password, "full_name": name},
    )
    if reg.status_code == 201:
        token = reg.json()["access_token"]
    else:
        login = client.post("/api/auth/login", json={"email": email, "password": password})
        assert login.status_code == 200
        token = login.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def test_health_and_rag_index(client: TestClient):
    res = client.get("/api/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["kb_indexed_chunks"] > 5


def test_rag_retrieves_real_alumnx_content():
    hits = rag_pipeline.retrieve("Who founded Alumnx AI Labs and what is the AI FDE Accelerator fee?", top_k=5)
    assert len(hits) > 0
    combined = " ".join(h.chunk.text for h in hits)
    assert "Vijender" in combined
    assert "20,060" in combined or "25,000" in combined or "Accelerator" in combined


def test_token_cost_does_not_invent_rates():
    cost, configured = compute_cost_usd("llm_generation", 1000, 500)
    assert cost is None
    assert configured is False


def test_auth_chat_persistence_feedback_and_analytics(client: TestClient):
    headers = _auth_header(client, "learner@example.com")

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["email"] == "learner@example.com"

    # Unauthenticated access must fail
    assert client.get("/api/conversations").status_code == 401

    # Chat turn
    chat_res = client.post(
        "/api/chat",
        headers=headers,
        json={"message": "What is the fee and duration of the AI FDE Accelerator cohort?"},
    )
    assert chat_res.status_code == 200
    data = chat_res.json()
    conv_id = data["conversation_id"]
    assistant_msg_id = data["assistant_message"]["id"]
    assert data["category"] in {"Programs and Courses", "Cohorts"}
    assert data["sentiment_source"] == "ai_evaluated"
    assert len(data["assistant_message"]["sources"]) > 0
    assert data["token_summary"]["total_tokens"] > 0

    # Follow-up in same conversation
    follow = client.post(
        "/api/chat",
        headers=headers,
        json={
            "message": "Thanks, that is very helpful! Also how do I contact Alumnx?",
            "conversation_id": conv_id,
        },
    )
    assert follow.status_code == 200
    assert follow.json()["conversation_id"] == conv_id

    # Conversation detail & rename
    detail = client.get(f"/api/conversations/{conv_id}", headers=headers)
    assert detail.status_code == 200
    assert len(detail.json()["messages"]) == 4

    rename = client.patch(
        f"/api/conversations/{conv_id}",
        headers=headers,
        json={"title": "Accelerator Fee Questions"},
    )
    assert rename.status_code == 200
    assert rename.json()["title"] == "Accelerator Fee Questions"

    # Human feedback
    fb = client.post(
        "/api/feedback",
        headers=headers,
        json={
            "conversation_id": conv_id,
            "message_id": assistant_msg_id,
            "feedback_category": "happy",
            "comment": "Clear citation of Knowledge Base sections.",
        },
    )
    assert fb.status_code == 201
    assert fb.json()["source"] == "human_provided"

    # Analytics endpoints reflect real DB records & separate human vs AI sentiment
    ov = client.get("/api/analytics/overview", headers=headers).json()
    assert ov["total_conversations"] == 1
    assert ov["total_queries"] == 2
    assert ov["feedback_count"] == 1
    assert ov["user_satisfaction_pct"] == 100.0

    sent = client.get("/api/analytics/sentiment", headers=headers).json()
    assert sent["human_provided"]["source"] == "human_provided"
    assert sent["human_provided"]["happy"] == 1
    assert sent["ai_evaluated"]["source"] == "ai_evaluated"
    assert sent["ai_evaluated"]["total"] == 2

    cats = client.get("/api/analytics/categories", headers=headers).json()
    assert cats["total"] == 2

    toks = client.get("/api/analytics/tokens", headers=headers).json()
    assert toks["total_tokens"] > 0

    table = client.get("/api/analytics/conversations", headers=headers).json()
    assert table["total"] == 1
    assert table["conversations"][0]["feedback_source"] == "Human Provided"

    # User isolation: a second user cannot read or delete the first user's conversation
    other_headers = _auth_header(client, "other@example.com", name="Other User")
    assert client.get(f"/api/conversations/{conv_id}", headers=other_headers).status_code == 404
    assert client.delete(f"/api/conversations/{conv_id}", headers=other_headers).status_code == 404

    # Owner deletes conversation
    assert client.delete(f"/api/conversations/{conv_id}", headers=headers).status_code == 200


def test_mcp_blocks_forbidden_tools_and_handles_unconfigured(client: TestClient):
    import asyncio

    assert "post_job" in FORBIDDEN_MCP_TOOLS
    forbidden = asyncio.run(alumnx_mcp_client.invoke_search("post_job"))
    assert forbidden.status == "mcp_error"
    assert "forbidden" in forbidden.message.lower()

    headers = _auth_header(client, "jobsuser@example.com")
    resp = client.post("/api/jobs/search", headers=headers, json={"keyword": "AI Engineer"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "mcp_unconfigured"
    assert body["jobs"] == []


def test_job_ranking_transparent_scoring():
    raw_jobs = [
        {
            "job_title": "AI Engineer (RAG & Agents)",
            "company": "Example Corp",
            "location": "Hyderabad",
            "description": "Build LLM applications with Python, FastAPI, RAG, and FAISS. 2+ years experience. B.Tech preferred.",
            "required_skills": ["Python", "FastAPI", "RAG"],
            "url": "https://alumnx.com/jobs/example-1",
        },
        {
            "job_title": "Principal iOS Architect",
            "company": "Mobile Corp",
            "description": "10+ years Swift and UIKit.",
            "required_skills": ["Swift"],
        },
    ]
    ranked = rank_jobs(
        raw_jobs,
        candidate_skills=["Python", "FastAPI", "RAG", "SQL"],
        candidate_education=["B.Tech Computer Science"],
        candidate_level="early-career",
        candidate_years=2.0,
        query_hint="AI Engineer",
    )
    assert len(ranked) == 2
    assert ranked[0]["job_title"] == "AI Engineer (RAG & Agents)"
    assert ranked[0]["match_score"] > ranked[1]["match_score"]
    assert "Python" in ranked[0]["matching_skills"]
    assert "score_breakdown" in ranked[0]


def test_resume_file_validation_rejects_disguised_files():
    with pytest.raises(ValueError):
        detect_and_validate_file("fake.pdf", b"not-a-pdf-header", 5 * 1024 * 1024)
    with pytest.raises(ValueError):
        detect_and_validate_file("malware.exe", b"MZ...", 5 * 1024 * 1024)
    with pytest.raises(ValueError):
        detect_and_validate_file("huge.pdf", b"%PDF" + b"0" * 2048, 1024)
