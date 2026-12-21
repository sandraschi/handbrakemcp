"""Chat/skills backend routes and the skill:// resource."""

import json

import pytest
from fastapi.testclient import TestClient

from handbrake_mcp import chat_routes
from handbrake_mcp.server import app, mcp


@pytest.fixture
def client():
    return TestClient(app)


def _sse_payloads(text: str) -> list:
    out = []
    for line in text.splitlines():
        if line.startswith("data: "):
            data = line[6:]
            out.append(data if data == "[DONE]" else json.loads(data))
    return out


def test_skills_lists_bundled_skill(client):
    skills = client.get("/api/skills").json()["skills"]
    assert [s["name"] for s in skills] == ["handbrake-expert"]
    assert skills[0]["uri"] == "skill://handbrake-expert/SKILL.md"
    assert "scan_media" in skills[0]["content"]


def test_single_skill_and_404(client):
    assert client.get("/api/skills/handbrake-expert").json()["name"] == "handbrake-expert"
    assert client.get("/api/skills/nope").status_code == 404


async def test_skill_resource_registered():
    uris = {str(r.uri) for r in await mcp.list_resources()}
    assert "skill://handbrake-expert/SKILL.md" in uris


def test_build_messages_order_and_filtering():
    msgs = chat_routes.build_messages(
        {
            "system": "sys",
            "messages": [{"role": "user", "content": "a"}, {"role": "tool", "content": "x"}, {"role": "assistant"}],
            "prompt": "b",
        }
    )
    assert msgs == [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "a"},
        {"role": "user", "content": "b"},
    ]


async def test_resolve_model_never_auto_picks_installed(monkeypatch):
    monkeypatch.delenv("HANDBRAKE_LLM_MODEL", raising=False)

    async def installed_only():
        return {"installed": ["huge-70b:latest"], "loaded": [], "error": None}

    monkeypatch.setattr(chat_routes, "_models", installed_only)
    model, err = await chat_routes.resolve_model(None)
    assert model is None and "none is loaded" in err and "huge-70b" in err

    async def one_loaded():
        return {"installed": ["huge-70b:latest", "small:3b"], "loaded": ["small:3b"], "error": None}

    monkeypatch.setattr(chat_routes, "_models", one_loaded)
    assert await chat_routes.resolve_model(None) == ("small:3b", None)
    assert await chat_routes.resolve_model("explicit") == ("explicit", None)
    monkeypatch.setenv("HANDBRAKE_LLM_MODEL", "configured")
    assert await chat_routes.resolve_model(None) == ("configured", None)


def test_stream_reports_ollama_down(client, monkeypatch):
    monkeypatch.delenv("HANDBRAKE_LLM_MODEL", raising=False)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://127.0.0.1:9")  # nothing listens on discard
    r = client.post("/api/llm/chat/stream", json={"prompt": "hi"})
    payloads = _sse_payloads(r.text)
    assert "Ollama not reachable" in payloads[0]["error"]
    assert payloads[-1] == "[DONE]"
    providers = client.get("/api/llm/providers").json()["providers"]
    assert providers[0]["available"] is False


def test_stream_rejects_empty_prompt(client, monkeypatch):
    monkeypatch.setenv("HANDBRAKE_LLM_MODEL", "any")
    payloads = _sse_payloads(client.post("/api/llm/chat/stream", json={"system": "s"}).text)
    assert payloads == [{"error": "Empty prompt"}, "[DONE]"]
