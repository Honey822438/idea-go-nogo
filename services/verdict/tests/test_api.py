from fastapi.testclient import TestClient
from test_engine import SPEC_CONFIG_TEXT, request

from src.main import app


def test_endpoints(monkeypatch, tmp_path):
    cfg = tmp_path / "verdict.yaml"
    cfg.write_text(SPEC_CONFIG_TEXT)
    monkeypatch.setenv("VERDICT_CONFIG_PATH", str(cfg))
    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        assert client.get("/ready").json()["engine"] == "m11@v1"
        body = request().model_dump(mode="json")
        assert client.post("/verdict", json=body).json()["verdict"] == "GO"
        changed = client.post("/whatif", json={"base": body, "changes": {"competition": 3}})
        assert changed.json()["version"] == 2
        assert client.post("/verdict", json={}).status_code == 422
