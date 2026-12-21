"""scan_media: parsing real HandBrakeCLI --scan --json output, and the MCP tool wiring."""

from pathlib import Path

import pytest

from handbrake_mcp.services.scan import parse_scan

FIXTURE = Path(__file__).parent / "fixtures" / "scan_hdr10_mkv.txt"


def test_parse_real_hdr10_scan():
    """Fixture: HandBrakeCLI 1.11.2 scan of a 3 s HEVC 10-bit PQ MKV, 2 audio, 1 SRT."""
    result = parse_scan(FIXTURE.read_text(encoding="utf-8"))
    assert result["title_count"] == 1
    t = result["titles"][0]
    v = t["video"]
    assert (v["codec"], v["width"], v["height"], v["fps"], v["bit_depth"]) == ("hevc", 1280, 720, 24.0, 10)
    assert v["hdr"] == "PQ (HDR10)" and v["bt2020"] is True
    assert [(a["track"], a["language"], a["channels"]) for a in t["audio"]] == [(1, "deu", 1), (2, "eng", 2)]
    assert t["audio"][0]["default"] is True
    assert t["subtitles"] == [
        {"track": 1, "language": "deu", "format": "text", "source": "UTF-8", "name": None, "forced": False}
    ]
    assert 2.9 < t["duration_seconds"] < 3.2


def test_parse_scan_without_title_set():
    with pytest.raises(ValueError, match="no 'JSON Title Set'"):
        parse_scan("[12:00:00] hb_init: starting libhb thread\nNo title found.\n")


def test_parse_scan_empty_title_list():
    with pytest.raises(ValueError, match="no titles"):
        parse_scan('JSON Title Set: {"MainFeature": -1, "TitleList": []}')


async def test_scan_media_tool_registered_on_both_entry_points():
    from handbrake_mcp.server import mcp as http_mcp
    from handbrake_mcp.stdio_main import mcp as stdio_mcp

    for server in (http_mcp, stdio_mcp):
        names = {t.name for t in await server.list_tools()}
        assert {"scan_media", "transcode_video", "handbrake_agentic_workflow"} <= names
