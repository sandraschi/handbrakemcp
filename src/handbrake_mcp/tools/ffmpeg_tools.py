"""ffmpeg tools: cuts, joins, remuxes, audio, subtitles and stills next to HandBrake's encodes."""

from typing import Annotated, Any, Literal

from pydantic import Field

from handbrake_mcp.services.ffmpeg import get_ffmpeg_service
from handbrake_mcp.tools.utility_tools import _error_response

Operation = Literal[
    "trim",
    "join",
    "remux",
    "extract_audio",
    "normalize_audio",
    "extract_subtitles",
    "add_subtitles",
    "frame",
    "contact_sheet",
    "gif",
]


async def run_operation(
    operation: str,
    input_path: str,
    output_path: str | None = None,
    overwrite: bool = False,
    dry_run: bool = False,
    wait_seconds: float = 0,
    **params: Any,
) -> dict[str, Any]:
    """Prepare and start one operation. Shared by the MCP tool and the REST route."""
    service = get_ffmpeg_service()
    job = await service.prepare(operation, input_path, output_path, overwrite, **params)
    result: dict[str, Any] = {
        "success": True,
        "operation": operation,
        "output_path": str(job.output_path),
        "warnings": job.plan.warnings,
        "command": service.command_text(job),
    }
    if dry_run:
        return {**result, "status": "dry_run", "message": f"Nothing was run. Would write {job.output_path}"}
    job_id = service.start(job)
    await service.wait(job_id, wait_seconds)
    result.update(job_id=job_id, status=job.status, progress=job.progress)
    if job.status == "completed":
        result["message"] = f"Wrote {job.output_path}"
    elif job.status == "failed":
        result.update(success=False, message=job.error, error=job.error)
    else:
        result["message"] = f"Running in the background. Check get_job_status('{job_id}')."
    return result


async def ffmpeg_probe(
    input_path: Annotated[str, Field(description="Media file to inspect", min_length=1, max_length=1000)],
) -> dict[str, Any]:
    """Read container, duration and tracks of any audio, video or subtitle file with ffprobe.

    Works on files HandBrake cannot open (audio only, stills, odd containers) and
    returns the exact codecs that decide whether a cut, join or remux can be
    lossless. For choosing transcode settings (crop, interlacing, disc titles)
    use scan_media instead.

    ## Return Format
    `{"success": True, "message": str, "path": str, "container": str, "duration_seconds": float,
    "size_bytes": int, "bitrate": int, "video": [{"track", "codec", "width", "height", "fps",
    "pix_fmt", "bit_depth", "hdr"}], "audio": [{"track", "codec", "language", "channels",
    "sample_rate", ...}], "subtitles": [{"track", "codec", "language", "format", "forced"}],
    "chapters": int, "cover_art": bool}`; on failure `{"success": False, "message": str}`.

    ## Examples
    `ffmpeg_probe("D:/video/talk.mkv")` -> h264 1920x1080, 2 audio tracks, 1 text subtitle track.

    Notes:
     - Read-only; nothing is written. Local files only.
     - Track numbers start at 1 per kind and are what ffmpeg_ops' `track` expects.
    """
    try:
        data = await get_ffmpeg_service().probe(input_path)
    except Exception as e:  # noqa: BLE001 - surfaced to the caller as a structured error
        return _error_response("ffmpeg_probe", e)
    v = data["video"][0] if data["video"] else None
    picture = f"{v['codec']} {v['width']}x{v['height']} {v['fps']} fps" if v else "no video"
    summary = f"{picture}, {len(data['audio'])} audio, {len(data['subtitles'])} subtitle track(s)"
    if data["duration_seconds"]:
        summary += f", {data['duration_seconds']:.1f}s"
    return {"success": True, "message": summary, **data}


async def ffmpeg_ops(
    operation: Annotated[Operation, Field(description="What to do; see the operation list in the docstring")],
    input_path: Annotated[str, Field(description="Source file", min_length=1, max_length=1000)],
    output_path: Annotated[
        str | None, Field(description="Output file; default is a new name next to the source", max_length=1000)
    ] = None,
    start: Annotated[str | None, Field(description="trim, frame, gif: start time, 90.5 or 00:01:30")] = None,
    end: Annotated[str | None, Field(description="trim, gif: end time (or use duration)")] = None,
    duration: Annotated[str | None, Field(description="trim, gif: length (or use end)")] = None,
    precise: Annotated[
        bool | None, Field(description="trim: exact cut by re-encoding; default is a lossless keyframe cut")
    ] = None,
    append: Annotated[
        list[str] | None, Field(description="join: files to add after input_path, in order", max_length=200)
    ] = None,
    container: Annotated[Literal["mp4", "mkv", "mov", "webm"] | None, Field(description="remux: new container")] = None,
    track: Annotated[
        int | None, Field(description="extract_audio, normalize_audio, extract_subtitles: track number, default 1")
    ] = None,
    format: Annotated[  # noqa: A002 - the natural parameter name for callers
        str | None,
        Field(description="extract_audio: copy|mp3|aac|opus|flac|wav (default copy); extract_subtitles: srt|ass|vtt"),
    ] = None,
    loudness: Annotated[
        float | None, Field(description="normalize_audio: target LUFS, default -16 (EBU R128 broadcast is -23)")
    ] = None,
    subtitle_path: Annotated[str | None, Field(description="add_subtitles: .srt, .ass, .ssa or .vtt file")] = None,
    language: Annotated[str | None, Field(description="add_subtitles: 3-letter code, e.g. eng or deu")] = None,
    columns: Annotated[int | None, Field(description="contact_sheet: columns, default 4")] = None,
    rows: Annotated[int | None, Field(description="contact_sheet: rows, default 4")] = None,
    width: Annotated[
        int | None, Field(description="contact_sheet: px per image, default 320; gif: px, default 480")
    ] = None,
    fps: Annotated[int | None, Field(description="gif: frames per second, default 12")] = None,
    overwrite: Annotated[bool, Field(description="Replace output_path if it exists")] = False,
    dry_run: Annotated[bool, Field(description="Only return the ffmpeg command")] = False,
    wait_seconds: Annotated[
        int, Field(description="Wait this long for the result before returning a running job", ge=0, le=120)
    ] = 15,
) -> dict[str, Any]:
    """Edit media with ffmpeg: the jobs HandBrake cannot do, most of them without quality loss.

    [RATIONALE] One tool with an operation switch, because the operations share the
    same source, output, job and safety handling. To change codec, resolution or
    file size, use transcode_video (HandBrake) instead.

    Operations (parameters in brackets are optional):
     - trim: keep one part. start and/or end or duration, [precise]. Lossless unless precise.
     - join: append files with identical streams, lossless. append.
     - remux: change the container without re-encoding. container.
     - extract_audio: save one audio track. [track, format]. Lossless by default.
     - normalize_audio: even out loudness in two passes, video copied. [track, loudness].
     - extract_subtitles: save a subtitle track. [track, format].
     - add_subtitles: add a subtitle file as a selectable track. subtitle_path, [language].
     - frame: one still image. [start], default 10% in.
     - contact_sheet: grid of frames over the whole video. [columns, rows, width].
     - gif: animated GIF, 5 s by default, 60 s at most. [start, end or duration, fps, width].

    ## Return Format
    `{"success": bool, "message": str, "operation": str, "status": "completed"|"processing"|"failed"|"dry_run",
    "job_id": str, "progress": float, "output_path": str, "warnings": [str], "command": [str]}`.
    Invalid input gives `{"success": False, "message": str}` before anything runs.

    ## Examples
    `ffmpeg_ops("trim", "D:/v/talk.mp4", start="00:01:30", end="00:04:00")`
    `ffmpeg_ops("join", "D:/v/part1.mp4", append=["D:/v/part2.mp4"], output_path="D:/v/whole.mp4")`
    `ffmpeg_ops("extract_audio", "D:/v/talk.mkv", track=2, format="mp3")`

    Notes:
     - Read `warnings`: they say what was dropped or is approximate.
     - Longer jobs return status "processing"; use get_job_status and cancel_job with the job_id.
     - Existing files are never replaced unless overwrite=true, and never the source.
     - A parameter that does not belong to the operation is an error, not ignored.
    """
    try:
        return await run_operation(
            operation,
            input_path,
            output_path,
            overwrite,
            dry_run,
            wait_seconds,
            start=start,
            end=end,
            duration=duration,
            precise=precise,
            append=append,
            container=container,
            track=track,
            format=format,
            loudness=loudness,
            subtitle_path=subtitle_path,
            language=language,
            columns=columns,
            rows=rows,
            width=width,
            fps=fps,
        )
    except Exception as e:  # noqa: BLE001 - surfaced to the caller as a structured error
        return _error_response("ffmpeg_ops", e)


def register(mcp: Any) -> None:
    """Register both ffmpeg tools on a server."""
    mcp.tool(
        name="ffmpeg_probe",
        description="Read container, duration, codecs and tracks of any media file with ffprobe",
        tags={"ffmpeg", "inspect", "media", "audio", "video"},
        annotations={"readOnlyHint": True, "openWorldHint": False},
    )(ffmpeg_probe)
    mcp.tool(
        name="ffmpeg_ops",
        description=(
            "Edit media with ffmpeg: trim, join, remux, extract or normalise audio, "
            "extract or add subtitles, frame, contact sheet, GIF"
        ),
        tags={"ffmpeg", "edit", "media", "audio", "video", "subtitles"},
        # destructive only through overwrite=true, which replaces an existing file
        annotations={"readOnlyHint": False, "destructiveHint": True, "openWorldHint": False},
    )(ffmpeg_ops)
