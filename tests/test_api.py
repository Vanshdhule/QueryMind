"""
Quick smoke tests — run with:  pytest tests/test_api.py -v

These use httpx TestClient, so no real server needed.
They DO need a live MySQL connection and a valid NVIDIA API key in .env
"""

import pytest
from fastapi.testclient import TestClient
from app.main import app

client = TestClient(app)


def test_health():
    r = client.get("/health")
    assert r.status_code == 200
    data = r.json()
    assert data["status"] in ("ok", "degraded")
    assert "db_connected" in data


def test_schema():
    r = client.get("/schema")
    assert r.status_code == 200
    data = r.json()
    assert "tables" in data
    assert isinstance(data["tables"], list)


def test_query_generate_only():
    """Generate SQL but don't execute."""
    r = client.post("/query", json={
        "question": "How many rows are in each table?",
        "execute": False,
    })
    assert r.status_code == 200
    data = r.json()
    assert "sql" in data
    assert data["sql"].strip().upper().startswith("SELECT")
    assert data["results"] is None


def test_query_execute():
    """Generate and execute a simple query."""
    r = client.post("/query", json={
        "question": "Show me 3 records from any table",
        "execute": True,
        "result_limit": 3,
    })
    assert r.status_code == 200
    data = r.json()
    assert "sql" in data
    assert "latency_ms" in data
