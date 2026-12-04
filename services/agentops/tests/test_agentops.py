import pytest
from conftest import ROOT
from fastapi.testclient import TestClient

from src.main import app

RECORD = {
    "run_id": "run_1",
    "step_id": 1,
    "agent": "competition_scorer",
    "kind": "llm_call",
    "cost_usd": 0.01,
    "latency_ms": 900,
    "ts": "2026-12-04T10:00:00Z",
}


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("TRACE_DIR", str(tmp_path))
    monkeypatch.setenv("BUDGETS_PATH", str(ROOT / "config" / "budgets.yaml"))
    with TestClient(app) as test_client:
        yield test_client


def spend(client, **usage):
    return client.post("/budget/check", json={"run_id": "run_1", "usage": usage}).json()


def test_trace_round_trip_and_metrics(client):
    assert client.get("/ready").status_code == 200
    assert client.post("/trace", json=RECORD).status_code == 201
    assert client.get("/runs/run_1/trace").json()[0]["agent"] == "competition_scorer"
    assert "agentops_cost_usd 0.01" in client.get("/metrics").text
    assert "competition_scorer" in client.get("/dashboard").text


def test_bad_run_id_is_refused(client):
    assert client.post("/trace", json={**RECORD, "run_id": "../x"}).status_code == 422


def test_budget_stops_then_approval_raises_the_cap(client):
    assert spend(client, steps=60)["allowed"]
    over = spend(client, steps=61)
    assert not over["allowed"] and over["needs_approval"] and over["exceeded"] == ["steps"]
    assert client.post("/budget/approve", json={"run_id": "run_1"}).json()["limits"]["steps"] == 90
    assert spend(client, steps=61)["usage"]["steps"] == 61


def test_approvals_are_bounded(client):
    for _ in range(5):
        state = client.post("/budget/approve", json={"run_id": "run_1"}).json()
    assert state["approvals"] == 2
    assert not spend(client, steps=1000)["needs_approval"]
