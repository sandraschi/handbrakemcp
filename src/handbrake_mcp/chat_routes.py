"""Webapp chat + skills backend.

Routes the Chat page needs (fleet WEBAPP_SOTA chat contract):

- ``GET  /api/skills``             bundled skills ``{skills: [{name, uri, description, content}]}``
- ``GET  /api/skills/{name}``      one skill
- ``GET  /api/llm/providers``      backend-side provider health (the browser never calls Ollama)
- ``GET  /api/llm/models``         installed and currently loaded Ollama models
- ``POST /api/llm/chat/stream``    SSE ``data: {"c": chunk}`` ... ``data: [DONE]``;
                                   failures as ``data: {"error": msg}``

Model choice never auto-picks the first installed model (fleet BUG-030: that
silently loads a 20 GB model into VRAM). Order: request ``model``, then
``HANDBRAKE_LLM_MODEL``, then a model Ollama already has loaded, else an
error that says what to do.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

import httpx
from fastapi import APIRouter, Body, HTTPException
from fastapi.responses import StreamingResponse

logger = logging.getLogger(__name__)

router = APIRouter()

# Inside the package so pip installs, the .mcpb bundle and the PyInstaller
# backend all carry it (repo-root skills/ was in none of them).
SKILLS_DIR = Path(__file__).resolve().parent / "skills"


def _ollama_base() -> str:
    return os.environ.get("OLLAMA_BASE_URL", "http://127.0.0.1:11434").rstrip("/")


def _read_skill(path: Path) -> dict[str, Any]:
    text = path.read_text(encoding="utf-8")
    name, description = path.parent.name, ""
    front = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.DOTALL)
    if front:
        for line in front.group(1).splitlines():
            key, _, value = line.partition(":")
            if key.strip() == "name" and value.strip():
                name = value.strip()
            elif key.strip() == "description":
                description = value.strip()
    return {"name": name, "uri": f"skill://{name}/SKILL.md", "description": description, "content": text}


def list_skills() -> list[dict[str, Any]]:
    """Bundled skills, read from ``skills/*/SKILL.md`` (empty when not shipped)."""
    if not SKILLS_DIR.is_dir():
        return []
    return [_read_skill(p) for p in sorted(SKILLS_DIR.glob("*/SKILL.md"))]


def register_skill_resources(mcp: Any) -> None:
    """Expose every bundled skill as an MCP ``skill://<name>/SKILL.md`` resource."""

    def _make_reader(content: str):
        def _reader() -> str:  # no parameters: a parameter would make this a URI template
            return content

        return _reader

    for skill in list_skills():
        _reader = _make_reader(skill["content"])
        mcp.resource(skill["uri"], name=skill["name"], description=skill["description"], mime_type="text/markdown")(
            _reader
        )


@router.get("/api/skills")
async def api_skills() -> dict[str, Any]:
    """Bundled skills for the Chat (base prompt) and Skills pages."""
    return {"skills": list_skills()}


@router.get("/api/skills/{name}")
async def api_skill(name: str) -> dict[str, Any]:
    """One bundled skill by name."""
    for skill in list_skills():
        if skill["name"] == name:
            return skill
    raise HTTPException(status_code=404, detail=f"Skill not found: {name}")


async def _ollama_json(client: httpx.AsyncClient, path: str) -> dict[str, Any]:
    r = await client.get(f"{_ollama_base()}{path}", timeout=3.0)
    r.raise_for_status()
    return r.json()


async def _models() -> dict[str, Any]:
    """Installed and loaded Ollama models; each call is wrapped so one failure is not a 500."""
    installed: list[str] = []
    loaded: list[str] = []
    error: str | None = None
    async with httpx.AsyncClient() as client:
        try:
            installed = [m["name"] for m in (await _ollama_json(client, "/api/tags")).get("models", [])]
        except Exception as e:  # noqa: BLE001 - reported, not raised
            error = f"Ollama not reachable at {_ollama_base()}: {e.__class__.__name__}"
        if error is None:
            try:
                loaded = [m["name"] for m in (await _ollama_json(client, "/api/ps")).get("models", [])]
            except Exception as e:  # noqa: BLE001 - older Ollama without /api/ps
                logger.info(f"Ollama /api/ps unavailable: {e}")
    return {"installed": installed, "loaded": loaded, "error": error}


@router.get("/api/llm/providers")
async def api_llm_providers() -> dict[str, Any]:
    """Provider health as seen from the backend."""
    m = await _models()
    return {
        "providers": [
            {
                "id": "ollama",
                "name": "Ollama",
                "base_url": _ollama_base(),
                "available": m["error"] is None,
                "error": m["error"],
                "configured_model": os.environ.get("HANDBRAKE_LLM_MODEL") or None,
            }
        ]
    }


@router.get("/api/llm/models")
async def api_llm_models(provider: str = "ollama") -> dict[str, Any]:
    """Installed and loaded models for ``provider`` (only ``ollama`` today)."""
    if provider != "ollama":
        return {"success": False, "error_type": "not_implemented", "error": f"Provider '{provider}' not supported"}
    m = await _models()
    return {"success": m["error"] is None, "provider": "ollama", **m}


async def resolve_model(requested: str | None) -> tuple[str | None, str | None]:
    """(model, error). Never falls back to an arbitrary installed model."""
    if requested:
        return requested, None
    configured = os.environ.get("HANDBRAKE_LLM_MODEL")
    if configured:
        return configured, None
    m = await _models()
    if m["error"]:
        return None, m["error"] + ". Start Ollama (ollama serve)."
    if m["loaded"]:
        return m["loaded"][0], None
    hint = f" Installed: {', '.join(m['installed'][:5])}." if m["installed"] else " No models installed."
    return None, (
        "No chat model selected and none is loaded in Ollama. Set HANDBRAKE_LLM_MODEL, "
        "or load one (ollama run <model>)." + hint
    )


def _sse(payload: dict[str, Any] | str) -> str:
    return f"data: {payload if isinstance(payload, str) else json.dumps(payload)}\n\n"


def build_messages(data: dict[str, Any]) -> list[dict[str, str]]:
    """System prompt, prior turns, then the new prompt, in Ollama chat format."""
    messages: list[dict[str, str]] = []
    system = str(data.get("system") or "").strip()
    if system:
        messages.append({"role": "system", "content": system})
    for m in data.get("messages") or []:
        if isinstance(m, dict) and m.get("content") and m.get("role") in ("user", "assistant"):
            messages.append({"role": m["role"], "content": str(m["content"])})
    prompt = str(data.get("prompt") or "").strip()
    if prompt:
        messages.append({"role": "user", "content": prompt})
    return messages


@router.post("/api/llm/chat/stream")
async def api_llm_chat_stream(body: dict[str, Any] | None = Body(default=None)) -> StreamingResponse:
    """Stream an Ollama chat completion as SSE ``{"c": chunk}`` lines, then ``[DONE]``."""
    data = body if isinstance(body, dict) else {}

    async def gen() -> AsyncIterator[str]:
        model, error = await resolve_model(str(data.get("model") or "").strip() or None)
        messages = build_messages(data)
        if error is None and not any(m["role"] == "user" for m in messages):
            error = "Empty prompt"
        if error is not None:
            yield _sse({"error": error})
            yield _sse("[DONE]")
            return
        try:
            async with httpx.AsyncClient(timeout=httpx.Timeout(300.0, connect=5.0)) as client:
                async with client.stream(
                    "POST", f"{_ollama_base()}/api/chat", json={"model": model, "messages": messages, "stream": True}
                ) as r:
                    if r.status_code != 200:
                        detail = (await r.aread()).decode(errors="replace")[:300]
                        yield _sse({"error": f"Ollama HTTP {r.status_code} for model '{model}': {detail}"})
                    else:
                        async for line in r.aiter_lines():
                            if not line.strip():
                                continue
                            try:
                                payload = json.loads(line)
                            except ValueError:
                                continue
                            if payload.get("error"):
                                yield _sse({"error": str(payload["error"])})
                                break
                            chunk = (payload.get("message") or {}).get("content", "")
                            if chunk:
                                yield _sse({"c": chunk})
        except Exception as e:  # noqa: BLE001 - streamed to the user as an error line
            logger.exception("chat stream failed")
            yield _sse({"error": f"{e.__class__.__name__}: {str(e)[:200]}"})
        yield _sse("[DONE]")

    return StreamingResponse(gen(), media_type="text/event-stream")
