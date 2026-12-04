from conftest import ROOT
from fastapi.testclient import TestClient
from test_engine import request

from src.main import app


def test_endpoints(monkeypatch):
    monkeypatch.setenv("VERDICT_CONFIG_PATH", str(ROOT / "config" / "verdict.yaml"))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").json()["engine"] == "m11@v1"
        body = request().model_dump(mode="json")
        assert client.post("/verdict", json=body).json()["verdict"] == "GO"
        changed = client.post("/whatif", json={"base": body, "changes": {"competition": 3}})
        assert changed.json()["version"] == 2
        assert client.post("/verdict", json={}).status_code == 422
