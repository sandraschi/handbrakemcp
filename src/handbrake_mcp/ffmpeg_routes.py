"""REST routes for the dashboard: ffmpeg edits, and one job list for both engines."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, Body

from handbrake_mcp.services.activity_log import activity_log
from handbrake_mcp.services.ffmpeg import get_ffmpeg_service
from handbrake_mcp.services.ffmpeg_commands import OPERATIONS
from handbrake_mcp.services.handbrake import HandBrakeError, get_handbrake_service
from handbrake_mcp.tools.ffmpeg_tools import run_operation

logger = logging.getLogger(__name__)
router = APIRouter()

_COMMON = {"operation", "input_path", "output_path", "overwrite", "dry_run"}


@router.post("/api/ffmpeg/probe")
async def api_probe(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Tracks and duration of ``{"input_path"}``. POST, so file names stay out of URLs and access logs."""
    try:
        return {"status": "ok", **await get_ffmpeg_service().probe(str(body.get("input_path") or ""))}
    except Exception as e:  # noqa: BLE001 - shown to the user
        return {"status": "error", "message": str(e)}


@router.post("/api/ffmpeg/run")
async def api_run(body: dict[str, Any] = Body(...)) -> dict[str, Any]:
    """Start (or with ``dry_run`` only describe) an operation; same parameters as the ffmpeg_ops tool."""
    known = _COMMON.union(*(req | opt for req, opt in OPERATIONS.values()))
    unknown = sorted(set(body) - known)
    if unknown:
        return {"status": "error", "message": f"Unknown fields: {', '.join(unknown)}"}
    params = {k: v for k, v in body.items() if k not in _COMMON}
    try:
        result = await run_operation(
            str(body.get("operation") or ""),
            str(body.get("input_path") or ""),
            body.get("output_path") or None,
            bool(body.get("overwrite")),
            bool(body.get("dry_run")),
            **params,
        )
    except Exception as e:  # noqa: BLE001 - shown to the user
        activity_log.log("api", f"ffmpeg job rejected: {e}", level="ERROR")
        return {"status": "error", "message": str(e)}
    if not body.get("dry_run"):
        activity_log.log("api", f"ffmpeg {result['operation']} queued: {result['job_id']}")
    return {**result, "status": "ok", "job_status": result["status"]}


def _row(job: Any, engine: str) -> dict[str, Any]:
    return {
        "job_id": job.job_id,
        "engine": engine,
        "input": str(job.input_path),
        "output": str(job.output_path),
        "preset": job.preset,
        "status": job.status,
        "progress": job.progress,
        "error": job.error,
    }


@router.get("/api/jobs")
async def list_jobs() -> dict[str, Any]:
    """HandBrake and ffmpeg jobs, newest first per engine. Works with either engine missing."""
    rows = [_row(j, "ffmpeg") for j in reversed(get_ffmpeg_service().jobs.values())]
    try:
        rows += [_row(j, "handbrake") for j in reversed(get_handbrake_service().jobs.values())]
    except HandBrakeError as e:
        logger.debug("no HandBrake jobs: %s", e)
    rows.sort(key=lambda r: r["status"] not in ("processing", "queued"))
    return {"status": "ok", "jobs": rows}


@router.post("/api/jobs/{job_id}/cancel")
async def cancel(job_id: str) -> dict[str, Any]:
    """Cancel a job of either engine."""
    from handbrake_mcp.tools.handbrake_tools import cancel_any_job

    if await cancel_any_job(job_id):
        activity_log.log("api", f"Job cancelled: {job_id}")
        return {"status": "ok", "message": "Job cancelled"}
    return {"status": "error", "message": "This job is not running."}
