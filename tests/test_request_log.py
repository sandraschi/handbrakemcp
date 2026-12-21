"""Request-log oracle used by the installer CUA smoke test."""

from fastapi.testclient import TestClient

from handbrake_mcp.server import app


def test_request_log_counts_api_calls_but_not_itself():
    client = TestClient(app)
    before = client.get("/api/v1/request-log").json()["count"]
    client.get("/health")
    client.get("/api/skills")
    data = client.get("/api/v1/request-log").json()
    assert data["count"] == before + 2
    assert [r["path"] for r in data["requests"][-2:]] == ["/health", "/api/skills"]
    assert data["requests"][-1]["status"] == 200
