"""HandBrake MCP Server: video transcoding through HandBrakeCLI over MCP."""

# Single source of the server version: pyproject.toml, manifest.json,
# mcpb/manifest.json and native/ must match (tests/test_version.py checks).
__version__ = "1.2.1"

# Sent to MCP clients by both entry points (server.py and stdio_main.py).
INSTRUCTIONS = """Video transcoding with HandBrakeCLI, and editing with ffmpeg.

- Unknown file: scan_media (HandBrake view, HDR, crop) or ffmpeg_probe (any media file).
- Change codec, resolution, size or filters: transcode_video, batch_transcode; presets from get_presets.
- Cut, join, change container, audio, subtitles, stills, GIF: ffmpeg_ops. Mostly lossless, no re-encode.
- Follow a job of either kind with get_job_status, stop it with cancel_job.
- Help: multilevel_help, or the resource skill://handbrake-expert/SKILL.md.
"""
__all__ = ["INSTRUCTIONS", "__version__"]
