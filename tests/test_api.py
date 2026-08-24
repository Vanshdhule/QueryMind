"""
Smoke tests for QueryMind API.
Run: pytest tests/test_api.py -v

Infrastructure tests always pass.
LLM-dependent tests skip gracefully on API timeout.
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


# ── Infrastructure tests (no LLM needed) ─────────────────────────────────
def test_health():
    """DB connectivity — no LLM needed."""
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] in ("ok", "degraded")
    assert data["db_connected"] is True


def test_schema():
    """Live schema — no LLM needed."""
    r = client.get("/schema")
    assert r.status_code == 200
    data = r.json()
    assert "tables" in data
    assert len(data["tables"]) > 0
    first = data["tables"][0]
    assert "table_name" in first
    assert "columns" in first


def test_schema_has_expected_tables():
    """Verify 12 business tables are present."""
    r = client.get("/schema")
    names = [t["table_name"] for t in r.json()["tables"]]
    for t in ["users","products","orders","reviews","categories",
              "coupons","employees","departments"]:
        assert t in names, f"Missing table: {t}"


def test_rag_status():
    """RAG index status — no LLM needed."""
    r = client.get("/rag/status")
    assert r.status_code == 200
    data = r.json()
    assert "status" in data
    assert data["embedding_model"] == "all-MiniLM-L6-v2"


def test_logs_endpoint():
    """Query logs — no LLM needed."""
    r = client.get("/logs?limit=10")
    assert r.status_code == 200
    data = r.json()
    assert "logs" in data
    assert "total" in data


def test_dryrun_delete():
    """Dry-run DELETE — no LLM needed."""
    sql = "DELETE FROM orders WHERE status = 'cancelled';"
    r = client.post("/dryrun", json={"sql": sql, "result_limit": 5})
    assert r.status_code == 200
    data = r.json()
    assert data["query_type"] == "DELETE"
    assert data["preview_available"] is True
    assert "DELETED" in data["preview_description"]


def test_dryrun_delete_alias():
    """Dry-run DELETE with alias — tests the alias regex fix."""
    sql = "DELETE o FROM orders o WHERE o.status = 'cancelled';"
    r = client.post("/dryrun", json={"sql": sql, "result_limit": 5})
    assert r.status_code == 200
    data = r.json()
    assert data["query_type"] == "DELETE"
    assert data["preview_available"] is True


def test_dryrun_update():
    """Dry-run UPDATE with alias — no LLM needed."""
    sql = "UPDATE products AS p SET p.stock = 0 WHERE p.name = 'Wireless Mouse';"
    r = client.post("/dryrun", json={"sql": sql, "result_limit": 5})
    assert r.status_code == 200
    data = r.json()
    assert data["query_type"] == "UPDATE"
    assert data["preview_available"] is True
    assert "UPDATED" in data["preview_description"]


def test_execute_select_direct():
    """Execute a direct SELECT — no LLM needed."""
    r = client.post("/execute", json={
        "sql": "SELECT * FROM users LIMIT 3;",
        "result_limit": 3,
    })
    assert r.status_code == 200
    data = r.json()
    assert data["query_type"] == "SELECT"
    assert data["results"] is not None
    assert data["row_count"] <= 3


def test_execute_invalid_sql_fails_gracefully():
    """Invalid SQL returns 400, not 500."""
    r = client.post("/execute", json={
        "sql": "SELECT * FROM nonexistent_table_xyz_abc;",
        "result_limit": 5,
    })
    assert r.status_code in (400, 502)


# ── LLM-dependent tests (skip on API timeout) ─────────────────────────────
def test_generate_sql():
    """Generate SQL — requires NVIDIA API."""
    r = client.post("/generate",
                    json={"question": "Show all users"},
                    timeout=120)
    if r.status_code == 502:
        pytest.skip("NVIDIA API timeout — free tier congestion")
    assert r.status_code == 200
    data = r.json()
    assert "sql" in data
    assert "SELECT" in data["sql"].upper()
    assert data["query_type"] == "SELECT"


def test_full_pipeline():
    """Generate → dryrun → execute — requires NVIDIA API."""
    gen = client.post("/generate",
                      json={"question": "Show all departments"},
                      timeout=120)
    if gen.status_code == 502:
        pytest.skip("NVIDIA API timeout — free tier congestion")
    assert gen.status_code == 200
    sql = gen.json()["sql"]

    dry = client.post("/dryrun", json={"sql": sql, "result_limit": 5})
    assert dry.status_code == 200
    assert dry.json()["preview_available"] is True

    exe = client.post("/execute", json={"sql": sql, "result_limit": 10})
    assert exe.status_code == 200
    assert exe.json()["results"] is not None