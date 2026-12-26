"""ffmpeg_ops and ffmpeg_probe: command building, input checks, and real runs on generated clips."""

import asyncio
import shutil
import subprocess
from pathlib import Path

import pytest
from fastmcp import Client

from handbrake_mcp.services import ffmpeg_commands as fc
from handbrake_mcp.services.ffmpeg import FfmpegService, get_ffmpeg_service, local_path
from handbrake_mcp.stdio_main import mcp

needs_ffmpeg = pytest.mark.skipif(not (shutil.which("ffmpeg") and shutil.which("ffprobe")), reason="ffmpeg missing")


def probe(**over):
    base = {
        "duration_seconds": 100.0,
        "video": [
            {
                "track": 1,
                "codec": "h264",
                "width": 1920,
                "height": 1080,
                "fps": 25.0,
                "pix_fmt": "yuv420p",
                "bit_depth": 8,
                "hdr": None,
            }
        ],
        "audio": [{"track": 1, "codec": "aac", "sample_rate": 48000, "channels": 2, "language": "eng"}],
        "subtitles": [],
        "cover_art": False,
    }
    return {**base, **over}


SRT = {"track": 1, "codec": "subrip", "language": "deu", "format": "text"}
PGS = {"track": 2, "codec": "hdmv_pgs_subtitle", "language": "eng", "format": "bitmap"}

# ---------------------------------------------------------------- pure


@pytest.mark.parametrize(("text", "seconds"), [("90", 90), ("1:30", 90), ("00:01:30.5", 90.5), (12.25, 12.25)])
def test_parse_time(text, seconds):
    assert fc.parse_time(text) == seconds


@pytest.mark.parametrize("bad", ["", "abc", "-5", "1:2:3:4", "10s"])
def test_parse_time_rejects(bad):
    with pytest.raises(ValueError, match="not a time"):
        fc.parse_time(bad)


@pytest.mark.parametrize(
    ("operation", "params", "message"),
    [
        ("explode", {}, "Unknown operation"),
        ("trim", {"fps": 10}, "does not use fps"),
        ("remux", {}, "needs container"),
        ("join", {"append": []}, "needs append"),
        ("extract_audio", {"format": "exe"}, "not supported"),
        ("gif", {"fps": 500}, "between 1 and 50"),
        ("add_subtitles", {"subtitle_path": "x.srt", "language": "German"}, "3-letter"),
    ],
)
def test_check_params_rejects(operation, params, message):
    with pytest.raises(ValueError, match=message):
        fc.check_params(operation, params)


@pytest.mark.parametrize(
    ("params", "message"),
    [
        ({}, "needs start"),
        ({"start": "200"}, "past the end"),
        ({"start": "50", "end": "40"}, "must be after"),
        ({"end": "5", "duration": "5"}, "not both"),
    ],
)
def test_trim_range_errors(params, message):
    with pytest.raises(ValueError, match=message):
        fc.build_plan("trim", Path("a.mp4"), Path("b.mp4"), probe(), params)


def test_subtitles_follow_the_container():
    p = probe(subtitles=[SRT, PGS])
    mp4 = fc.build_plan("remux", Path("a.mkv"), Path("a.mp4"), p, {"container": "mp4"})
    assert "mov_text" in mp4.args and "0:s:1" not in mp4.args
    assert "hdmv_pgs_subtitle" in mp4.warnings[0]
    mkv = fc.build_plan("trim", Path("a.mkv"), Path("b.mkv"), p, {"start": "0", "end": "5"})
    assert "0:s:1" in mkv.args and not mkv.warnings


def test_join_refuses_different_streams():
    other = probe(video=[{**probe()["video"][0], "width": 1280, "height": 720}])
    with pytest.raises(ValueError, match="size is 1280x720, not 1920x1080"):
        fc.join_plan([(Path("a.mp4"), probe()), (Path("b.mp4"), other)], Path("c.mp4"))


def test_concat_list_escapes_quotes():
    assert fc.concat_list([Path("D:/it's here.mp4")]) == "file 'D:/it'\\''s here.mp4'\n"


@pytest.mark.parametrize("bad", ["http://x/y.mp4", "concat:a.mp4|b.mp4", "D:/a\nb.mp4", "", "pipe:0"])
def test_only_local_paths(bad):
    with pytest.raises(ValueError, match="not a local file path"):
        local_path(bad, "input_path")


async def test_both_servers_register_the_tools_with_hints():
    from handbrake_mcp.server import mcp as http_mcp

    for server in (mcp, http_mcp):
        tools = {t.name: t for t in await server.list_tools()}
        assert tools["ffmpeg_probe"].annotations.readOnlyHint is True
        assert tools["ffmpeg_ops"].annotations.readOnlyHint is False


async def test_missing_ffmpeg_is_explained(monkeypatch, tmp_path):
    monkeypatch.setattr("handbrake_mcp.services.ffmpeg.find_binaries", lambda: {"ffmpeg": None, "ffprobe": None})
    service = FfmpegService()
    status = await service.status()
    assert status["available"] is False and "winget" in status["hint"]
    f = tmp_path / "a.mp4"
    f.write_bytes(b"x")
    with pytest.raises(Exception, match="ffmpeg not found"):
        await service.prepare("trim", str(f), start="1")


async def test_agentic_tools_sample_the_client():
    async def handler(messages, params, context):
        return "1. scan_media"

    async with Client(mcp, sampling_handler=handler) as c:
        r = await c.call_tool("handbrake_agentic_workflow", {"goal": "shrink films"})
        assert "1. scan_media" in r.content[0].text
        r = await c.call_tool("handbrake_optimize_library", {"source_dir": "D:/x", "target_device": "iPad"})
        assert "1. scan_media" in r.content[0].text


# ---------------------------------------------------------------- real ffmpeg


def run_ffmpeg(*args):
    subprocess.run(["ffmpeg", "-v", "error", "-y", *map(str, args)], check=True, timeout=60)


@pytest.fixture(scope="module")
def clip(tmp_path_factory):
    """6 s MKV with a name that needs quoting: h264, German and English audio, one SRT track."""
    d = tmp_path_factory.mktemp("it's media")
    srt = d / "subs.srt"
    cues = [("01,000", "03,000", "Grüß Gott"), ("03,200", "03,800", "inside"), ("05,000", "05,500", "after")]
    text = "\n".join(f"{i}\n00:00:{a} --> 00:00:{b}\n{t}\n" for i, (a, b, t) in enumerate(cues, 1))
    srt.write_text(text, encoding="utf-8")
    out = d / "clip ä.mkv"
    run_ffmpeg(
        *("-f", "lavfi", "-i", "testsrc2=s=320x180:r=25:d=6"),
        *("-f", "lavfi", "-i", "sine=440:d=6", "-f", "lavfi", "-i", "sine=880:d=6", "-i", srt),
        *("-map", "0", "-map", "1", "-map", "2", "-map", "3", "-c:v", "libx264", "-g", "25", "-c:a", "aac"),
        *("-metadata:s:a:0", "language=deu", "-metadata:s:a:1", "language=eng", "-metadata:s:s:0", "language=deu"),
        out,
    )
    return out


async def ops(operation, source, **kw):
    async with Client(mcp) as c:
        args = {"operation": operation, "input_path": str(source), "wait_seconds": 60, **kw}
        return (await c.call_tool("ffmpeg_ops", args)).structured_content


async def done(operation, source, **kw):
    r = await ops(operation, source, **kw)
    assert r["success"] and r["status"] == "completed", r
    out = Path(r["output_path"])
    assert out.is_file() and not list(out.parent.glob("*.part*"))
    return out, r


@needs_ffmpeg
async def test_probe_real_file(clip):
    async with Client(mcp) as c:
        r = (await c.call_tool("ffmpeg_probe", {"input_path": str(clip)})).structured_content
    assert r["success"] and r["video"][0]["codec"] == "h264" and r["video"][0]["fps"] == 25.0
    assert [a["language"] for a in r["audio"]] == ["deu", "eng"]
    assert r["subtitles"][0]["format"] == "text"


@needs_ffmpeg
@pytest.mark.parametrize("precise", [None, True])
async def test_trim(clip, tmp_path, precise):
    out, r = await done("trim", clip, output_path=str(tmp_path / "t.mkv"), start="2", end="0:04", precise=precise)
    info = await get_ffmpeg_service().probe(out)
    # Lossless: ffmpeg seeks to a keyframe before the start, here one 1 s GOP early (the warning says so).
    assert 1.9 <= info["duration_seconds"] <= (2.2 if precise else 3.3)
    assert len(info["audio"]) == 2 and len(info["subtitles"]) == 1
    assert "Lossless cut" in r["warnings"][0] or precise
    if precise:
        srt, _ = await done("extract_subtitles", out, output_path=str(tmp_path / "t.srt"))
        text = srt.read_text(encoding="utf-8")
        assert "00:00:01,200 --> 00:00:01,800" in text and "after" not in text
        first = "-v error -select_streams v -show_entries packet=pts_time -read_intervals %+#1 -of csv=p=0"
        pts = subprocess.run(["ffprobe", *first.split(), str(out)], capture_output=True, text=True, timeout=30).stdout
        assert float(pts.strip().strip(",")) < 0.1  # picture starts at once, not after the first subtitle


@needs_ffmpeg
async def test_remux_and_join(clip, tmp_path):
    mp4, _ = await done("remux", clip, container="mp4", output_path=str(tmp_path / "it's.mp4"))
    info = await get_ffmpeg_service().probe(mp4)
    assert info["subtitles"][0]["codec"] == "mov_text" and info["video"][0]["codec"] == "h264"
    joined, r = await done("join", mp4, append=[str(mp4), str(mp4)])
    assert 17.5 <= (await get_ffmpeg_service().probe(joined))["duration_seconds"] <= 18.6
    assert any("Subtitle" in w for w in r["warnings"])


@needs_ffmpeg
async def test_audio(clip, tmp_path):
    copy, _ = await done("extract_audio", clip, track=2, output_path=str(tmp_path / "a.m4a"))
    info = await get_ffmpeg_service().probe(copy)
    assert info["audio"][0]["codec"] == "aac" and not info["video"]
    mp3, _ = await done("extract_audio", clip, format="mp3", output_path=str(tmp_path / "a.mp3"))
    assert (await get_ffmpeg_service().probe(mp3))["audio"][0]["codec"] == "mp3"


@needs_ffmpeg
async def test_normalize_hits_the_target(clip, tmp_path):
    out, r = await done("normalize_audio", clip, loudness=-20, output_path=str(tmp_path / "n.mkv"))
    assert len(r["command"]) == 2  # measure, then apply
    log = subprocess.run(
        ["ffmpeg", "-hide_banner", "-i", str(out), "-map", "0:a:0", "-af", "ebur128", "-f", "null", "-"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
    ).stderr
    level = float(log.rsplit("I:", 1)[1].split("LUFS")[0])
    assert abs(level + 20) <= 1
    assert len((await get_ffmpeg_service().probe(out))["audio"]) == 2


@needs_ffmpeg
async def test_subtitles_out_and_in(clip, tmp_path):
    srt, _ = await done("extract_subtitles", clip, output_path=str(tmp_path / "s.srt"))
    assert "Grüß Gott" in srt.read_text(encoding="utf-8")
    ansi = tmp_path / "ansi.srt"
    ansi.write_bytes(srt.read_text(encoding="utf-8").encode("cp1252"))
    out, r = await done(
        "add_subtitles", clip, subtitle_path=str(ansi), language="eng", output_path=str(tmp_path / "with.mkv")
    )
    assert [s["language"] for s in (await get_ffmpeg_service().probe(out))["subtitles"]] == ["deu", "eng"]
    assert "Windows-1252" in r["warnings"][0]
    back, _ = await done("extract_subtitles", out, track=2, output_path=str(tmp_path / "back.srt"))
    assert "Grüß Gott" in back.read_text(encoding="utf-8")


@needs_ffmpeg
async def test_pictures(clip, tmp_path):
    frame, _ = await done("frame", clip, start="3", output_path=str(tmp_path / "100%d.jpg"))
    assert frame.name == "100%d.jpg"
    sheet, _ = await done("contact_sheet", clip, columns=3, rows=2, width=160, output_path=str(tmp_path / "s.png"))
    v = (await get_ffmpeg_service().probe(sheet))["video"][0]
    assert (v["width"], v["height"]) == (3 * 160 + 2 * 4 + 2 * 4, 2 * 90 + 4 + 2 * 4)
    gif, _ = await done("gif", clip, duration="2", output_path=str(tmp_path / "g.gif"))
    assert (await get_ffmpeg_service().probe(gif))["video"][0]["width"] == 320  # never upscaled


@needs_ffmpeg
async def test_never_overwrites_by_accident(clip, tmp_path):
    out = tmp_path / "keep.mkv"
    out.write_text("precious")
    r = await ops("trim", clip, end="2", output_path=str(out))
    assert r["success"] is False and "already exists" in r["message"] and out.read_text() == "precious"
    r = await ops("trim", clip, end="2", output_path=str(clip), overwrite=True)
    assert r["success"] is False and "input files" in r["message"]
    r = await ops("trim", clip, end="2", output_path=str(tmp_path / "dry.mkv"), dry_run=True)
    assert r["status"] == "dry_run" and r["command"][0].startswith("ffmpeg ") and not (tmp_path / "dry.mkv").exists()


@needs_ffmpeg
async def test_failed_job_keeps_the_existing_file(clip, tmp_path):
    out = tmp_path / "keep.webm"
    out.write_text("precious")
    r = await ops("trim", clip, end="2", output_path=str(out), overwrite=True)  # h264 does not fit in WebM
    assert r["success"] is False and r["status"] == "failed" and "exit code" in r["error"]
    assert out.read_text() == "precious" and not list(tmp_path.glob("*.part*"))


@needs_ffmpeg
async def test_cancel_stops_ffmpeg_and_cleans_up(tmp_path):
    src = tmp_path / "long.mkv"
    run_ffmpeg("-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=60", "-c:v", "libx264", "-preset", "ultrafast", src)
    async with Client(mcp) as c:
        args = {"operation": "trim", "input_path": str(src), "start": "0", "precise": True, "wait_seconds": 0}
        r = (await c.call_tool("ffmpeg_ops", args)).structured_content
        job = get_ffmpeg_service().jobs[r["job_id"]]
        while job.process is None and job.status in ("queued", "processing"):
            await asyncio.sleep(0.02)
        assert (await c.call_tool("cancel_job", {"job_id": r["job_id"]})).data is True
        status = (await c.call_tool("get_job_status", {"job_id": r["job_id"]})).structured_content
    assert status["status"] == "cancelled"
    # Removing the partial file only works on Windows once the real ffmpeg (not just a shim) is gone.
    assert [f.name for f in tmp_path.iterdir()] == ["long.mkv"]


@needs_ffmpeg
def test_rest_routes(clip, tmp_path):
    from fastapi.testclient import TestClient

    from handbrake_mcp.server import app

    with TestClient(app) as http:
        assert http.get("/health").json()["ffmpeg"]["available"] is True
        assert http.post("/api/ffmpeg/probe", json={"input_path": str(clip)}).json()["video"][0]["width"] == 320
        assert "Unknown fields" in http.post("/api/ffmpeg/run", json={"operation": "trim", "x": 1}).json()["message"]
        body = {"operation": "frame", "input_path": str(clip), "output_path": str(tmp_path / "f.jpg")}
        job_id = http.post("/api/ffmpeg/run", json=body).json()["job_id"]
        rows = {j["job_id"]: j for j in http.get("/api/jobs").json()["jobs"]}
        assert rows[job_id]["engine"] == "ffmpeg"
        assert http.post("/api/jobs/nope/cancel").json()["status"] == "error"
