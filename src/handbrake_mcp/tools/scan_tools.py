"""Source inspection tool: what is in this file before choosing settings."""

from typing import Annotated, Any

from pydantic import Field

from handbrake_mcp.services.handbrake import get_handbrake_service
from handbrake_mcp.tools.utility_tools import _error_response

_mcp_instance = None
_pending_tools: list = []


def set_mcp_instance(mcp_instance):
    """Set the MCP instance for decorator-based tool registration."""
    global _mcp_instance
    _mcp_instance = mcp_instance


def tool(*args, **kwargs):
    """Defer registration until the MCP instance is set."""

    def decorator(func):
        _pending_tools.append((func, args, kwargs))
        return func

    return decorator


def register_pending_tools():
    """Register all pending tools with the MCP instance."""
    if _mcp_instance is None:
        raise RuntimeError("MCP instance not set. Call set_mcp_instance() first.")
    for func, args, kwargs in _pending_tools:
        globals()[func.__name__] = _mcp_instance.tool(*args, **kwargs)(func)


@tool(
    name="scan_media",
    description="Inspect a video source (codec, resolution, fps, HDR, audio and subtitle tracks) before transcoding",
    tags={"video", "scan", "inspect", "handbrake", "media"},
    annotations={"readOnlyHint": True, "openWorldHint": False},
)
async def scan_media(
    input_path: Annotated[str, Field(description="Video file to inspect", min_length=1, max_length=1000)],
    title: Annotated[
        int, Field(default=0, ge=0, le=999, description="Title to scan; 0 = all titles (discs), files have one")
    ] = 0,
) -> dict[str, Any]:
    """Inspect a video source with HandBrakeCLI --scan so settings can be chosen from facts.

    Call this before transcode_video when the right settings depend on the
    source: keep HDR (hdr is "PQ (HDR10)" or "HLG") with a 10-bit encoder,
    pick audio tracks by language, burn forced subtitles, deinterlace when
    interlace_detected is true, or skip re-encoding a file that is already
    the target codec and size.

    ## Return Format
    `{"success": True, "message": str, "path": str, "main_feature": int|None, "title_count": int,
    "titles": [{"index", "duration_seconds", "video": {"codec", "width", "height", "fps", "bit_depth",
    "hdr", "bt2020", "interlace_detected", "crop"}, "audio": [{"track", "language", "codec",
    "channels", "layout", "default", "commentary", ...}], "subtitles": [{"track", "language",
    "format", "forced"}], "chapters": int}]}`; on failure `{"success": False, "message": str}`.

    ## Examples
    `scan_media("D:/video/movie.mkv")` -> 1 title, h265 3840x2160 23.976 fps, PQ (HDR10), 2 audio tracks.
    `scan_media("E:/", title=0)` scans every title of a mounted disc.

    Notes:
     - Read-only; nothing is written.
     - Audio track numbers are what transcode_video's options {"audio": "1,2"} expect.
    """
    try:
        data = await get_handbrake_service().scan(input_path, title)
    except Exception as e:  # noqa: BLE001 - surfaced to the caller as a structured error
        return _error_response("scan_media", e)
    first = data["titles"][0]
    v = first["video"]
    summary = (
        f"{data['title_count']} title(s); title {first['index']}: {v['codec']} {v['width']}x{v['height']} "
        f"{v['fps']} fps{', ' + v['hdr'] if v['hdr'] else ''}, {len(first['audio'])} audio, "
        f"{len(first['subtitles'])} subtitle track(s), {first['duration_seconds']:.0f}s"
    )
    return {"success": True, "message": summary, **data}
