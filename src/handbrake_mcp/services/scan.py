"""Source inspection via ``HandBrakeCLI --scan --json``.

HandBrakeCLI prints log lines, then ``JSON Title Set: { ... }`` on stdout.
``parse_scan`` turns that into a compact summary an agent can pick settings
from (codec, resolution, frame rate, HDR, audio and subtitle tracks).
"""

from __future__ import annotations

import json
from typing import Any

_MARKER = "JSON Title Set:"

# HandBrake colour enums (libavutil AVColorTransferCharacteristic / primaries).
_TRANSFER = {16: "PQ (HDR10)", 18: "HLG"}
_PRIMARIES_BT2020 = 9


def _duration_seconds(d: dict[str, Any]) -> float:
    ticks = d.get("Ticks")
    if isinstance(ticks, (int, float)) and ticks > 0:
        return round(ticks / 90000.0, 3)  # HandBrake ticks are 90 kHz
    return float(d.get("Hours", 0) * 3600 + d.get("Minutes", 0) * 60 + d.get("Seconds", 0))


def _fps(fr: dict[str, Any]) -> float | None:
    num, den = fr.get("Num"), fr.get("Den")
    if isinstance(num, (int, float)) and isinstance(den, (int, float)) and den:
        return round(num / den, 3)
    return None


def _title_summary(t: dict[str, Any]) -> dict[str, Any]:
    geo = t.get("Geometry") or {}
    color = t.get("Color") or {}
    transfer = color.get("Transfer")
    hdr = _TRANSFER.get(transfer) if isinstance(transfer, int) else None
    return {
        "index": t.get("Index"),
        "name": t.get("Name"),
        "duration_seconds": _duration_seconds(t.get("Duration") or {}),
        "container": t.get("Container"),
        "video": {
            "codec": t.get("VideoCodec"),
            "width": geo.get("Width"),
            "height": geo.get("Height"),
            "fps": _fps(t.get("FrameRate") or {}),
            "bit_depth": color.get("BitDepth"),
            "chroma_subsampling": color.get("ChromaSubsampling"),
            "hdr": hdr,
            "bt2020": color.get("Primary") == _PRIMARIES_BT2020,
            "interlace_detected": bool(t.get("InterlaceDetected")),
            "crop": t.get("Crop"),
        },
        "audio": [
            {
                "track": a.get("TrackNumber"),
                "language": a.get("LanguageCode"),
                "codec": a.get("CodecName"),
                "channels": a.get("ChannelCount"),
                "layout": a.get("ChannelLayout"),
                "sample_rate": a.get("SampleRate"),
                "bitrate": a.get("BitRate"),
                "description": a.get("Description"),
                "default": bool((a.get("Attributes") or {}).get("Default")),
                "commentary": bool((a.get("Attributes") or {}).get("Commentary")),
            }
            for a in t.get("AudioList") or []
        ],
        "subtitles": [
            {
                "track": s.get("TrackNumber", i + 1),
                "language": s.get("LanguageCode"),
                "format": s.get("Format"),  # "text" or "bitmap" (bitmap can only be burned in or passed to MKV)
                "source": s.get("SourceName"),
                "name": s.get("Name"),
                "forced": bool((s.get("Attributes") or {}).get("Forced")),
            }
            for i, s in enumerate(t.get("SubtitleList") or [])
        ],
        "chapters": len(t.get("ChapterList") or []),
    }


def parse_scan(output: str) -> dict[str, Any]:
    """Summarise ``--scan --json`` stdout. Raises ValueError when no title set is present."""
    idx = output.find(_MARKER)
    if idx < 0:
        raise ValueError("HandBrakeCLI scan produced no 'JSON Title Set' (unreadable or unsupported source)")
    data, _ = json.JSONDecoder().raw_decode(output[idx + len(_MARKER) :].lstrip())
    titles = data.get("TitleList") or []
    if not titles:
        raise ValueError("HandBrakeCLI found no titles in the source")
    return {
        "main_feature": data.get("MainFeature"),
        "title_count": len(titles),
        "titles": [_title_summary(t) for t in titles],
    }
