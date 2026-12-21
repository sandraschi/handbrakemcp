from pathlib import Path

"""
HandBrake MCP Server

Standardized FastMCP 3.1.0+ compliant server for video transcoding.
Provides dual-mode support (stdio/HTTP) and modular tool registration.
"""

import argparse
import asyncio
import logging
import os
import subprocess
import sys
from contextlib import asynccontextmanager

import psutil
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastmcp import FastMCP
from fastmcp import __version__ as _fastmcp_version
from fastmcp.server import create_proxy

import handbrake_mcp.tools.agentic_workflow

# Import tools for registration
import handbrake_mcp.tools.handbrake_tools
import handbrake_mcp.tools.help_tools
import handbrake_mcp.tools.scan_tools
import handbrake_mcp.tools.status_tools
from handbrake_mcp import __version__
from handbrake_mcp.chat_routes import register_skill_resources
from handbrake_mcp.chat_routes import router as chat_router
from handbrake_mcp.core.config import settings
from handbrake_mcp.request_log import record_request
from handbrake_mcp.request_log import router as request_log_router
from handbrake_mcp.services.notification_service import notification_service
from handbrake_mcp.services.processing_service import processing_service
from handbrake_mcp.services.watch_service import watch_service
from handbrake_mcp.tools.utility_tools import _error_response

# Configure logging
logging.basicConfig(
    level=settings.log_level.upper(),
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    stream=sys.stderr,
)
logger = logging.getLogger(__name__)


async def process_new_file(file_path):
    """Callback for file watch service."""
    logger.info(f"New file detected: {file_path}")
    try:
        output_dir = settings.processed_folder or file_path.parent
        await processing_service.process_file(
            input_path=file_path,
            output_dir=output_dir,
            preset=settings.default_preset,
            delete_original=settings.delete_original_after_processing,
        )
    except Exception as e:
        logger.error(f"Processing failed for {file_path}: {e}")


# Lifecycle manager for startup and shutdown
@asynccontextmanager
async def lifespan(mcp_instance: FastMCP):
    """Initialize and shut down background services."""
    logger.info("Initializing background services...")

    from handbrake_mcp.services.activity_log import ActivityLogHandler, activity_log

    logging.getLogger("handbrake_mcp").addHandler(ActivityLogHandler(activity_log))
    activity_log.log("server", "HandBrake MCP bridge starting", meta={"transport": "dual"})

    # Initialize notification service
    try:
        await notification_service.initialize()
    except Exception as e:
        logger.error(f"Failed to initialize notifications: {e}")

    # Start folder watching if configured
    if settings.watch_folders:
        logger.info(f"Starting watch service for: {settings.watch_folders}")
        try:
            await watch_service.start(callback=process_new_file, watch_dirs=settings.watch_folders)
        except Exception as e:
            logger.error(f"Failed to start watch service: {e}")

    yield

    logger.info("Shutting down services...")
    if watch_service.is_running():
        await watch_service.stop()
    await notification_service.shutdown()


# Initialize FastMCP app with conversational features
mcp = FastMCP(
    "HandBrake MCP",
    version=__version__,
    lifespan=lifespan,
    instructions="""You are HandBrake MCP, an automation server for video transcoding on Windows.

FEATURES:
- Conversational tool returns for natural AI interaction
- Sampling capabilities for agentic workflows (SEP-1577)
- Dual-mode transport support (stdio/HTTP)
- Automated folder watching and processing

USAGE:
1. Use help_ops() to discover available transcoding presets.
2. Use handbrake_ops("transcode", ...) to convert files.
3. Use status_ops() to monitor active encoding jobs.
""",
)

# MCP Bridge: proxy tools from other MCP servers via MCP_BRIDGE_URLS
_bridge_proxies: list[str] = []
bridge_urls = os.getenv("MCP_BRIDGE_URLS", "")
if bridge_urls:
    for url in bridge_urls.split(","):
        url = url.strip()
        if url:
            try:
                mcp.add_provider(create_proxy(url))
                _bridge_proxies.append(url)
            except Exception as e:
                logger.warning(f"Skipping unreachable MCP bridge {url}: {e}")

# Mount the MCP app first so the parent lifespan can compose its session manager
# (BUG-038 class: a bare FastAPI lifespan never starts the FastMCP session manager).
mcp_app = mcp.http_app(path="/")


@asynccontextmanager
async def app_lifespan(app_instance: FastAPI):
    """Parent lifespan that also enters the mounted MCP sub-app lifespan."""
    async with mcp_app.lifespan(app_instance):
        yield


# Initialize FastAPI for custom routes and dashboard support
# Standard FastAPI pattern with CORS support
app = FastAPI(
    title="HandBrake MCP SOTA Bridge",
    description="Universal media ingestion engine with Agentic Workflows",
    version=__version__,
    lifespan=app_lifespan,
)

_tauri = os.environ.get("HANDBRAKE_TAURI", "").lower() in ("1", "true", "yes")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:10874",
        "http://localhost:10874",
        "http://goliath:10874",
        "http://tauri.localhost",
        "https://tauri.localhost",
        "tauri://localhost",
    ],
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1|goliath|tauri\.localhost)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mandatory SOTA 3.2: FastAPI Mounting Pattern
# This enables the MCP protocol at /mcp while keeping /api for custom routes
# Register via portmanteau pattern managers
handbrake_mcp.tools.handbrake_tools.set_mcp_instance(mcp)
handbrake_mcp.tools.help_tools.set_mcp_instance(mcp)
handbrake_mcp.tools.status_tools.set_mcp_instance(mcp)
handbrake_mcp.tools.agentic_workflow.set_mcp_instance(mcp)
handbrake_mcp.tools.scan_tools.set_mcp_instance(mcp)

handbrake_mcp.tools.handbrake_tools.register_pending_tools()
handbrake_mcp.tools.help_tools.register_pending_tools()
handbrake_mcp.tools.status_tools.register_pending_tools()
handbrake_mcp.tools.scan_tools.register_pending_tools()

# Bundled skills as skill:// resources, plus the webapp chat/skills backend.
register_skill_resources(mcp)
app.include_router(chat_router)

# Backend-receipt oracle for the installer CUA smoke test.
app.middleware("http")(record_request)
app.include_router(request_log_router)

# =============================================================================
# SOTA 3.2 FEATURES: SAMPLING & PROMPTS
# =============================================================================


@mcp.prompt()
def advanced_transcoding_guide():
    """Returns a SOTA guide for hardware-accelerated transcoding constants."""
    return """
# HandBrake Transcoding Gold Standard (2026)

1. **NVENC (RTX 4090)**: Use `AV1 NVENC` for the best speed/quality ratio.
   - Recommended CRF-equivalent: 24-28 (Constant Quality).
   - Speed Preset: P4 or P5.
2. **Audio**: Use `Opus` at 128k for stereo, `E-AC3` for surround.
3. **Containers**: Always use `MKV` for preservation, `MP4` for web compatibility.
"""


# =============================================================================
# MANDATORY CAPABILITY INTROSPECTION (SOTA 2026)
# =============================================================================


@app.get("/api/capabilities")
async def get_capabilities():
    """Runtime source of truth for HandBrake MCP capabilities."""
    from datetime import datetime

    # Introspect registered tools
    # FastMCP 3.2+ uses async methods for listing
    tools = await mcp.list_tools()
    prompts = await mcp.list_prompts()

    return {
        "status": "ok",
        "server": {"name": "handbrake-mcp", "version": __version__, "fastmcp": _fastmcp_version},
        "tool_surface": {
            "total": len(tools),
            "portmanteau_count": 3,
            "atomic_count": 0,
            "portmanteau_tools": ["handbrake_ops", "status_ops", "help_ops"],
            "atomic_tools": [],
        },
        "features": {"sampling": True, "agentic_workflows": True, "prompts": True, "resources": False, "skills": True},
        "inventory": {
            "workflow_tools": ["handbrake_agentic_workflow"],
            "prompt_names": [p.name for p in prompts],
            "resource_uris": [],
            "skill_uris": ["skill://handbrake-expert/SKILL.md"],
        },
        "runtime": {"transport": "dual", "surface_mode": "portmanteau"},
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }


# =============================================================================
# CUSTOM HTTP ROUTES (FastAPI)
# =============================================================================


@app.get("/api/v1/diagnostics")
async def diagnostics():
    """Fleet diagnostics endpoint for CUA-NSIS smoke testing."""
    import platform

    tools = await mcp.list_tools()
    return {
        "status": "ok",
        "server": "handbrake-mcp",
        "version": __version__,
        "uptime_seconds": 0,
        "tool_count": len(tools),
        "tools": [{"name": t.name} for t in tools],
        "system": {"windows": platform.system() == "Windows"},
        "errors": [],
    }


@app.post("/api/shutdown")
async def api_shutdown():
    """Orderly exit for the fleet launcher: respond 200 now, exit ~500 ms later.

    The launcher calls this before Restart-Service so crawlers/writers can
    checkpoint state instead of being hard-killed mid-write.
    """
    import threading

    logger.info("POST /api/shutdown requested — exiting in ~500 ms")
    timer = threading.Timer(0.5, lambda: os._exit(0))
    timer.daemon = True
    timer.start()
    return {"status": "shutting_down"}


@app.get("/health")
async def health():
    """System health endpoint for the SOTA dashboard.

    The `handbrake` block is the onboarding signal: `instance_configured`
    is True only when HandBrakeCLI is actually runnable. The Dashboard red
    onboarding CTA (`data-testid="onboarding-cue"`) keys off it.
    """
    cpu_percent = psutil.cpu_percent()
    memory = psutil.virtual_memory()
    tools = await mcp.list_tools()

    from handbrake_mcp.services.handbrake import probe_handbrake_cli

    cli = probe_handbrake_cli()
    cli_version = "unknown"
    if cli["available"]:
        try:
            from handbrake_mcp.services.handbrake import get_handbrake_service

            cli_version = await get_handbrake_service().get_handbrake_version()
        except Exception as e:
            logger.warning(f"HandBrakeCLI version probe failed: {e}")

    # Attempt to get GPU temp via nvidia-smi
    gpu_temp = "N/A"
    gpu_util = "N/A"
    gpu_model = "Not Detected"

    try:
        # Run nvidia-smi to get temp and utilization
        # Using -L first to check if GPU exists to avoid errors on non-NVIDIA systems
        res_list = await asyncio.to_thread(
            subprocess.run, ["nvidia-smi", "-L"], capture_output=True, text=True, check=False
        )
        if res_list.returncode == 0:
            gpu_model = res_list.stdout.strip().split("\n")[0]

            res = await asyncio.to_thread(
                subprocess.run,
                ["nvidia-smi", "--query-gpu=temperature.gpu,utilization.gpu", "--format=csv,noheader,nounits"],
                capture_output=True,
                text=True,
                check=False,
            )
            if res.returncode == 0:
                parts = res.stdout.strip().split(",")
                if len(parts) >= 2:
                    gpu_temp = parts[0].strip()
                    gpu_util = parts[1].strip()
    except Exception as e:
        logger.warning(f"nvidia-smi probe failed, GPU telemetry unavailable: {e}")

    return {
        "status": "ok",
        "server": "handbrake-mcp",
        "version": __version__,
        "tool_count": len(tools),
        "handbrake": {
            "cli_available": cli["available"],
            "cli_path": cli["path"],
            "cli_version": cli_version,
            "gui_present": cli["gui_present"],
            "instance_configured": bool(cli["available"]),
            "hint": (
                "HandBrake GUI found but the HandBrakeCLI engine is missing "
                "(the GUI never ships the CLI): install it with "
                "'winget install -e --id HandBrake.HandBrake.CLI', then restart the terminal."
                if (not cli["available"] and cli["gui_present"])
                else None
            ),
        },
        "system": {
            "cpu_percent": cpu_percent,
            "memory": {"percent": memory.percent, "available_gb": round(memory.available / (1024**3), 2)},
            "gpu": {"temp_c": gpu_temp, "utilization_percent": gpu_util, "model": gpu_model},
        },
    }


# =============================================================================
# INDUSTRIAL CONTROL API (SOTA 2026)
# =============================================================================


@app.get("/api/tools")
async def list_tools():
    """Industrial tool discovery for the dashboard (Fixes 404/500)."""
    tools = await mcp.list_tools()
    tool_list = []
    for t in tools:
        try:
            mcp_tool = t.to_mcp_tool()
            tool_list.append(
                {"name": mcp_tool.name, "description": mcp_tool.description, "inputSchema": mcp_tool.inputSchema}
            )
        except Exception as e:
            logger.error(f"Failed to map tool {t.name}: {e}")

    return {"status": "ok", "tools": tool_list}


@app.get("/api/presets")
async def get_presets():
    """Fetch live HandBrake presets from the system CLI."""
    try:
        from handbrake_mcp.services.handbrake import get_handbrake_service

        hb = get_handbrake_service()
        presets = await hb.get_presets()
        return {"status": "ok", "presets": presets}
    except Exception as e:
        logger.error(f"Failed to fetch presets: {e}")
        return {"status": "error", "message": str(e), "presets": ["Fast 1080p30", "HQ 1080p30 Surround"]}


@app.get("/api/jobs")
async def list_jobs():
    """Return the status of all current transcoding jobs."""
    try:
        from handbrake_mcp.services.handbrake import get_handbrake_service

        hb = get_handbrake_service()
        job_list = []
        for _job_id, job in hb.jobs.items():
            job_list.append(
                {
                    "job_id": job.job_id,
                    "input": str(job.input_path),
                    "output": str(job.output_path),
                    "preset": job.preset,
                    "status": job.status,
                    "progress": job.progress,
                    "error": job.error,
                }
            )
        return {"status": "ok", "jobs": job_list}
    except Exception as e:
        return _error_response("list_jobs", e, extra={"status": "error"})


@app.get("/api/logs")
async def get_logs(
    limit: int = 50,
    offset: int = 0,
    level: str | None = None,
    kind: str | None = None,
    search: str | None = None,
    sort: str = "desc",
    after_id: str | None = None,
    tail: bool = False,
):
    """Query the server activity ring (powers the Dashboard Logging page)."""
    from handbrake_mcp.services.activity_log import activity_log

    return {
        "status": "ok",
        **activity_log.entries(
            limit=max(1, min(limit, 500)),
            offset=max(0, offset),
            level=level or None,
            kind=kind or None,
            search=search or None,
            sort=sort if sort in ("asc", "desc") else "desc",
            after_id=after_id or None,
        ),
    }


@app.get("/api/logs/export")
async def export_logs(format: str = "json"):
    """Download the activity ring as JSON or CSV."""
    from fastapi.responses import PlainTextResponse

    from handbrake_mcp.services.activity_log import activity_log

    if format not in ("json", "csv"):
        return {"status": "error", "message": "format must be json or csv"}
    content, media_type = activity_log.export(format)
    return PlainTextResponse(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename=logs.{format}"},
    )


@app.delete("/api/logs")
async def clear_logs():
    """Empty the activity ring (Dashboard Clear button)."""
    from handbrake_mcp.services.activity_log import activity_log

    dropped = activity_log.clear()
    activity_log.log("api", f"Activity log cleared ({dropped} entries dropped)")
    return {"status": "ok", "cleared": dropped}


@app.get("/api/browse")
async def browse_files(path: str | None = None):
    """Browse the *server's* filesystem for the dashboard file picker.

    The webapp and the video files live on the same machine, so the picker
    browses server-side paths (a browser `<input type=file>` would only yield
    fake paths the backend cannot open). `path=None` lists Windows drives.
    """
    import string

    if not path:
        drives = []
        for letter in string.ascii_uppercase:
            candidate = Path(f"{letter}:\\")
            try:
                if candidate.exists():
                    drives.append({"name": f"{letter}:\\", "path": str(candidate), "type": "drive"})
            except OSError:
                continue
        try:
            home = str(Path.home())
        except Exception:
            home = ""
        return {"status": "ok", "cwd": "", "parent": None, "entries": drives, "home": home}

    try:
        target = Path(path).expanduser().resolve()
    except Exception as e:
        return {"status": "error", "message": f"Invalid path: {e}"}
    if not target.exists() or not target.is_dir():
        return {"status": "error", "message": "Not a directory"}
    try:
        entries = []
        for child in sorted(target.iterdir(), key=lambda p: (p.is_file(), p.name.lower())):
            try:
                entries.append(
                    {
                        "name": child.name,
                        "path": str(child),
                        "type": "file" if child.is_file() else "dir",
                        "size": child.stat().st_size if child.is_file() else None,
                    }
                )
            except OSError:
                continue
        parent = str(target.parent) if target.parent != target else None
        return {"status": "ok", "cwd": str(target), "parent": parent, "entries": entries}
    except Exception as e:
        return _error_response("browse_files", e, extra={"status": "error"})


@app.post("/api/transcode")
async def start_transcode(data: dict):
    """Trigger a transcoding job directly from the dashboard.

    Body: `{input, output?, preset?, options?}`. `options` is a dict of
    HandBrakeCLI flags (e.g. `{"quality": "24", "audio-lang-list": "eng"}`)
    passed through the service allowlist (`_sanitize_options`).
    """
    from handbrake_mcp.services.activity_log import activity_log

    try:
        from handbrake_mcp.services.handbrake import get_handbrake_service

        hb = get_handbrake_service()

        input_path = data.get("input")
        output_path = data.get("output")
        preset = data.get("preset", settings.default_preset)
        options = data.get("options") or {}

        if not input_path:
            return {"status": "error", "message": "Input path is required"}
        if not isinstance(options, dict):
            return {"status": "error", "message": "options must be an object"}

        # Default output path if not provided
        if not output_path:
            p = Path(input_path)
            output_path = str(p.with_suffix(".mkv"))

        job_id = await hb.transcode(input_path, output_path, preset, options=options)
        activity_log.log(
            "api",
            f"Job queued: {job_id}",
            meta={"job_id": job_id, "input": str(input_path), "preset": str(preset)},
        )
        return {"status": "ok", "job_id": job_id, "message": "Job queued successfully"}
    except Exception as e:
        activity_log.log("api", f"Transcode rejected: {e}", level="ERROR")
        return _error_response("start_transcode", e, extra={"status": "error"})


# Mount the MCP app to the FastAPI instance
# FastMCP 3.2 provides http_app() for this purpose
# (mcp_app created above so app_lifespan can compose it; path="/" avoids BUG-008 double-prefix)
app.mount("/mcp", mcp_app)


@mcp.tool(
    name="handbrake_shutdown",
    description="Orderly shutdown of the HandBrake MCP server (responds immediately, exits ~500 ms later so in-flight writes flush)",
    tags={"admin", "lifecycle", "shutdown"},
)
async def handbrake_shutdown() -> dict:
    """Orderly self-termination for agents and the fleet launcher.

    ## Return Format
    `{"success": bool, "message": str}` — message confirms the exit delay.

    ## Examples
    `handbrake_shutdown()` → `{"success": True, "message": "shutting down in ~500 ms"}`.
    """
    import threading

    logger.info("handbrake_shutdown requested — exiting in ~500 ms")
    timer = threading.Timer(0.5, lambda: os._exit(0))
    timer.daemon = True
    timer.start()
    return {"success": True, "message": "handbrake-mcp shutting down in ~500 ms"}


def run():
    """SOTA-compliant entry point with CLI argument support."""
    import uvicorn

    # Check MCP_PORT env var (set by Tauri backend.rs spawn) before CLI
    env_port = os.environ.get("MCP_PORT") or os.environ.get("PORT")
    env_host = os.environ.get("MCP_HOST", "127.0.0.1")

    parser = argparse.ArgumentParser(description="HandBrake MCP Server")
    parser.add_argument("--http", action="store_true", help="Run in HTTP mode", default=bool(env_port))
    parser.add_argument("--host", type=str, default=env_host, help="Host for HTTP mode")
    parser.add_argument("--port", type=int, default=int(env_port) if env_port else 10875, help="Port for HTTP mode")
    parser.add_argument("--log-level", type=str, default="info", help="Log level")
    args, _unknown = parser.parse_known_args()

    if args.http:
        logger.info(f"Starting HandBrake MCP Bridge on http://{args.host}:{args.port}")
        logger.info(f"MCP Endpoint: http://{args.host}:{args.port}/mcp")
        logger.info(f"Health Endpoint: http://{args.host}:{args.port}/health")
        logger.info(f"Capabilities Endpoint: http://{args.host}:{args.port}/api/capabilities")
        uvicorn.run(app, host=args.host, port=args.port, log_level=args.log_level.lower())
    else:
        logger.info("Starting HandBrake MCP on stdio transport")
        mcp.run(transport="stdio")


if __name__ == "__main__":
    run()
