"""Status and system monitoring tools for HandBrake MCP server.

This module contains system status and monitoring tools:
- get_system_status: versions, tools by category, configuration, resources
- show_status_card: the same as a Prefab card
"""

from handbrake_mcp.core.config import settings

from .help_tools import get_tool_categories

# Import MCP instance for decorator registration
# This will be set by the registration system
_mcp_instance = None


def set_mcp_instance(mcp_instance):
    """Set the MCP instance for decorator-based tool registration."""
    global _mcp_instance
    _mcp_instance = mcp_instance


def _get_mcp_instance():
    """Get the MCP instance, raising an error if not set."""
    if _mcp_instance is None:
        raise RuntimeError("MCP instance not set. Call set_mcp_instance() first.")
    return _mcp_instance


# Store tools to be registered later
_pending_tools = []


def tool(*args, **kwargs):
    """Decorator to register a tool with the MCP instance."""

    def decorator(func):
        # Store the tool info for later registration
        _pending_tools.append((func, args, kwargs))
        return func

    return decorator


def register_pending_tools():
    """Register all pending tools with the MCP instance."""
    mcp = _get_mcp_instance()
    for func, args, kwargs in _pending_tools:
        # Apply the MCP tool decorator
        decorated_func = mcp.tool(*args, **kwargs)(func)
        # Replace the original function with the decorated one
        globals()[func.__name__] = decorated_func


@tool(
    name="system_status",
    description="Server and HandBrakeCLI versions, tools by category, configuration and host resources",
    tags={"status", "system", "monitoring", "health"},
    annotations={"readOnlyHint": True, "openWorldHint": False},
)
async def get_system_status() -> str:
    """Server status as text: versions, tools, configuration, resources, jobs.

    ## Return Format
    Markdown text with sections Server, HandBrakeCLI, Tools, Configuration, Resources.

    ## Examples
    `system_status()` -> "# HandBrake MCP 1.2.1 ... HandBrakeCLI 1.12.0 ... 16 tools ...".

    Notes:
     - The 1.12 filters need HandBrakeCLI 1.12; the CLI is a separate install from the GUI.
     - Encodes are refused while host memory is above 85%.
    """
    import platform

    import psutil

    from handbrake_mcp import __version__
    from handbrake_mcp.services.ffmpeg import get_ffmpeg_service
    from handbrake_mcp.services.handbrake import HandBrakeError, get_handbrake_service, probe_handbrake_cli

    probe = probe_handbrake_cli()
    cli_line = "not found (winget install HandBrake.HandBrake.CLI)"
    jobs_line = "n/a"
    max_jobs: object = "n/a"
    if probe["available"]:
        try:
            hb = get_handbrake_service()
            version = await hb.get_handbrake_version()
            cli_line = f"{version} at {probe['path']}"
            if not version.startswith("1.12") and version != "unknown":
                cli_line += " (1.12 filters unavailable until the CLI is upgraded)"
            jobs = list(hb.jobs.values())
            jobs_line = f"{sum(j.status == 'processing' for j in jobs)} processing / {len(jobs)} total"
            max_jobs = hb._max_concurrent_jobs
        except HandBrakeError as e:
            cli_line = f"error: {e}"

    ff = await get_ffmpeg_service().status()
    categories = await get_tool_categories()
    mem = psutil.virtual_memory().percent
    lines = [
        f"# HandBrake MCP {__version__}",
        "",
        "## Server",
        f"- Python {platform.python_version()} on {platform.platform()}",
        "",
        "## HandBrakeCLI",
        f"- {cli_line}",
        f"- GUI installed: {probe['gui_present']}",
        f"- Jobs: {jobs_line}",
        "",
        "## ffmpeg",
        f"- {ff['version']} at {ff['path']}" if ff["available"] else f"- not found. {ff['hint']}",
        "",
        f"## Tools ({sum(len(v) for v in categories.values())})",
        *[f"- {c}: {', '.join(names)}" for c, names in categories.items()],
        "",
        "## Configuration",
        f"- Default preset: {settings.default_preset}",
        f"- Max concurrent jobs: {max_jobs}",
        f"- Log level: {settings.log_level}",
        "",
        "## Resources",
        f"- CPU {psutil.cpu_percent()}%, memory {mem}%{' (above the 85% encode gate)' if mem > 85 else ''}, "
        f"disk {psutil.disk_usage('/').percent}%",
        "",
        'More: `multilevel_help()`, `help("scan_media")`, `advanced_help("troubleshooting")`.',
    ]
    return "\n".join(lines)


@tool(
    name="show_status_card",
    description="Show HandBrake MCP status as a rich Prefab card (jobs, presets, resources)",
    tags={"status", "card", "prefab", "ui"},
    app=True,
    annotations={"readOnlyHint": True, "openWorldHint": False},
)
async def show_status_card() -> dict:
    """Show HandBrake MCP status as a rich Prefab card.

    Renders active/transcode job counts, HandBrake presets, and CPU/memory
    telemetry in chat — no need to parse JSON.

    ## Return Format
    `PrefabApp` with a status card view.

    ## Examples
    `show_status_card()` → card with job counts + resource gauges.
    """
    import psutil
    from prefab_ui.app import PrefabApp
    from prefab_ui.components import Card, CardContent, Column, Grid, Heading, Muted, Separator, Text

    from handbrake_mcp.services.handbrake import get_handbrake_service

    hb = get_handbrake_service()
    jobs = list(hb.jobs.values())
    active = sum(1 for j in jobs if j.status == "processing")
    try:
        presets = await hb.get_presets()
    except Exception:
        presets = []
    cpu = psutil.cpu_percent()
    mem = psutil.virtual_memory().percent

    with Column(gap=4, css_class="p-4") as view:
        Heading(f"HandBrake MCP — Status ({active}/{len(jobs)} active)")
        Separator()
        with Grid(columns=3, gap=3):
            with Card(), CardContent(css_class="pt-4"):
                Muted("Jobs")
                Heading(f"{active} active / {len(jobs)} total")
            with Card(), CardContent(css_class="pt-4"):
                Muted("Presets")
                Heading(str(len(presets)))
                Text(", ".join(presets[:3]) if presets else "CLI unavailable")
            with Card(), CardContent(css_class="pt-4"):
                Muted("Resources")
                Heading(f"CPU {cpu}% / MEM {mem}%")

    return PrefabApp(view=view, title="HandBrake MCP Status")
