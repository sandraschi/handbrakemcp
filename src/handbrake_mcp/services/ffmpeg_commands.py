"""ffmpeg command building: ffprobe parsing and one builder per operation.

Pure functions only (no processes), so every command line is unit-testable.
There is deliberately no raw-argument passthrough: ffmpeg can read URLs and
write anywhere, so callers pick an operation and typed parameters instead.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# Local files only: a crafted .m3u8 or concat list must not make ffmpeg fetch URLs.
SAFE_INPUT = ["-protocol_whitelist", "file"]
LOUDNORM_MEASURED = "<measured>"

MP4_FAMILY = {".mp4", ".m4v", ".mov"}
_TEXT_SUBS = {"subrip", "ass", "ssa", "mov_text", "webvtt", "text"}
_HDR = {"smpte2084": "PQ (HDR10)", "arib-std-b67": "HLG"}

# operation -> (required, optional) parameters. A parameter that does not
# belong to the operation is an error, never silently ignored.
OPERATIONS: dict[str, tuple[set[str], set[str]]] = {
    "trim": (set(), {"start", "end", "duration", "precise"}),
    "join": ({"append"}, set()),
    "remux": ({"container"}, set()),
    "extract_audio": (set(), {"track", "format"}),
    "normalize_audio": (set(), {"track", "loudness"}),
    "extract_subtitles": (set(), {"track", "format"}),
    "add_subtitles": ({"subtitle_path"}, {"language"}),
    "frame": (set(), {"start"}),
    "contact_sheet": (set(), {"columns", "rows", "width"}),
    "gif": (set(), {"start", "end", "duration", "fps", "width"}),
}

# codec name -> file extension for a lossless copy of an audio track
_COPY_EXT = {
    "aac": ".m4a",
    "alac": ".m4a",
    "ac3": ".ac3",
    "eac3": ".eac3",
    "mp3": ".mp3",
    "flac": ".flac",
    "opus": ".opus",
    "vorbis": ".ogg",
    "dts": ".dts",
}
_AUDIO_FORMATS = {
    "mp3": (".mp3", ["-c:a", "libmp3lame", "-q:a", "2"]),
    "aac": (".m4a", ["-c:a", "aac", "-b:a", "192k"]),
    "opus": (".opus", ["-c:a", "libopus", "-b:a", "128k"]),
    "flac": (".flac", ["-c:a", "flac"]),
    "wav": (".wav", ["-c:a", "pcm_s16le"]),
}
_CONTAINERS = {"mp4": ".mp4", "mkv": ".mkv", "mov": ".mov", "webm": ".webm"}
_SUB_FORMATS = {"srt": (".srt", "srt"), "ass": (".ass", "ass"), "vtt": (".vtt", "webvtt")}


@dataclass
class Plan:
    """What to run: ffmpeg arguments without the binary, the output path or -progress."""

    args: list[str]
    seconds: float | None = None  # expected output duration, for progress
    warnings: list[str] = field(default_factory=list)
    measure: list[str] | None = None  # loudness analysis pass, run first
    concat: list[Path] | None = None  # files for the concat list, placeholder "<list>" in args


# ---------------------------------------------------------------- probe


def _num(value: Any, kind: Callable[[Any], Any] = float) -> Any:
    try:
        return kind(value)
    except (TypeError, ValueError):
        return None


def _fps(rate: str | None) -> float | None:
    num, _, den = (rate or "").partition("/")
    n, d = _num(num), _num(den or 1)
    return round(n / d, 3) if n and d else None


def parse_probe(output: str) -> dict[str, Any]:
    """Summarise ``ffprobe -print_format json`` output; tracks are numbered from 1 per kind."""
    data = json.loads(output)
    fmt = data.get("format") or {}
    video: list[dict[str, Any]] = []
    audio: list[dict[str, Any]] = []
    subs: list[dict[str, Any]] = []
    cover = False
    for s in data.get("streams") or []:
        tags = s.get("tags") or {}
        disp = s.get("disposition") or {}
        kind, codec, lang = s.get("codec_type"), s.get("codec_name"), tags.get("language")
        if kind == "video" and disp.get("attached_pic"):
            cover = True
        elif kind == "video":
            pix = s.get("pix_fmt") or ""
            depth = _num(s.get("bits_per_raw_sample"), int) or (10 if "10" in pix else 12 if "12" in pix else 8)
            video.append(
                {
                    "track": len(video) + 1,
                    "codec": codec,
                    "width": s.get("width"),
                    "height": s.get("height"),
                    "fps": _fps(s.get("avg_frame_rate")) or _fps(s.get("r_frame_rate")),
                    "pix_fmt": pix or None,
                    "bit_depth": depth,
                    "hdr": _HDR.get(s.get("color_transfer") or ""),
                }
            )
        elif kind == "audio":
            audio.append(
                {
                    "track": len(audio) + 1,
                    "codec": codec,
                    "language": lang,
                    "title": tags.get("title"),
                    "channels": s.get("channels"),
                    "sample_rate": _num(s.get("sample_rate"), int),
                    "bitrate": _num(s.get("bit_rate"), int),
                    "default": bool(disp.get("default")),
                }
            )
        elif kind == "subtitle":
            subs.append(
                {
                    "track": len(subs) + 1,
                    "codec": codec,
                    "language": lang,
                    "title": tags.get("title"),
                    "format": "text" if codec in _TEXT_SUBS else "bitmap",
                    "forced": bool(disp.get("forced")),
                }
            )
    if not (video or audio or subs):
        raise ValueError("ffprobe found no video, audio or subtitle tracks in this file")
    return {
        "container": fmt.get("format_name"),
        "duration_seconds": _num(fmt.get("duration")),
        "size_bytes": _num(fmt.get("size"), int),
        "bitrate": _num(fmt.get("bit_rate"), int),
        "video": video,
        "audio": audio,
        "subtitles": subs,
        "chapters": len(data.get("chapters") or []),
        "cover_art": cover,
    }


# ---------------------------------------------------------------- helpers


def parse_time(value: str | float | int, name: str = "time") -> float:
    """Seconds from ``90``, ``"90.5"``, ``"1:30"`` or ``"00:01:30.5"``."""
    text = str(value).strip()
    if not re.fullmatch(r"(\d+:)?(\d+:)?\d+(\.\d+)?", text):
        raise ValueError(f"{name}: '{value}' is not a time. Use seconds (90.5) or HH:MM:SS (00:01:30).")
    seconds = 0.0
    for part in text.split(":"):
        seconds = seconds * 60 + float(part)
    return seconds


def _t(seconds: float) -> str:
    return f"{seconds:.3f}"


def _range(probe: dict[str, Any], p: dict[str, Any], default_length: float | None = None) -> tuple[float, float | None]:
    """(start, end) in seconds, checked against the source length."""
    if p.get("end") is not None and p.get("duration") is not None:
        raise ValueError("Give either end or duration, not both.")
    total = probe["duration_seconds"]
    start = parse_time(p["start"], "start") if p.get("start") is not None else 0.0
    end: float | None = None
    if p.get("end") is not None:
        end = parse_time(p["end"], "end")
    elif p.get("duration") is not None:
        end = start + parse_time(p["duration"], "duration")
    elif default_length is not None:
        end = start + default_length
    if total is not None and start >= total:
        raise ValueError(f"start {start:g}s is past the end of the file ({total:g}s).")
    if end is not None and end <= start:
        raise ValueError(f"end {end:g}s must be after start {start:g}s.")
    if end is not None and total is not None:
        end = min(end, total)
    return start, end


def _track(probe: dict[str, Any], kind: str, p: dict[str, Any]) -> dict[str, Any]:
    tracks = probe[kind]
    n = p.get("track") or 1
    label = kind.rstrip("s")
    if not tracks:
        raise ValueError(f"This file has no {label} track.")
    if n > len(tracks):
        raise ValueError(f"There is no {label} track {n}; the file has {len(tracks)}.")
    return tracks[n - 1]


def _need_video(probe: dict[str, Any]) -> dict[str, Any]:
    if not probe["video"]:
        raise ValueError("This file has no video track.")
    return probe["video"][0]


def _subtitle_args(probe: dict[str, Any], ext: str, warnings: list[str]) -> tuple[list[str], int]:
    """Map and convert subtitle tracks to what the target container can hold."""
    args: list[str] = []
    kept = 0
    dropped = []
    for i, s in enumerate(probe["subtitles"]):
        codec = None
        if ext == ".mkv":
            codec = "srt" if s["codec"] in ("mov_text", "text") else "copy"
        elif s["format"] == "text" and ext in MP4_FAMILY:
            codec = "mov_text"
        elif s["format"] == "text" and ext == ".webm":
            codec = "webvtt"
        if codec is None:
            dropped.append(f"{s['track']} ({s['codec']})")
            continue
        args += ["-map", f"0:s:{i}", f"-c:s:{kept}", codec]
        kept += 1
    if dropped:
        warnings.append(f"{ext} cannot hold subtitle track(s) {', '.join(dropped)}; dropped. MKV keeps them.")
    return args, kept


def _copy_all(probe: dict[str, Any], ext: str, warnings: list[str]) -> tuple[list[str], int]:
    """Map every real track; video and audio copied by the caller's -c options."""
    subs, kept = _subtitle_args(probe, ext, warnings)
    args = ["-map", "0:V?", "-map", "0:a?", *subs]
    if ext == ".mkv":
        args += ["-map", "0:t?"]  # fonts for ASS subtitles
    if probe["cover_art"]:
        warnings.append("Embedded cover art is not carried over.")
    return args, kept


def _faststart(ext: str) -> list[str]:
    return ["-movflags", "+faststart"] if ext in MP4_FAMILY else []


def _hdr_note(video: dict[str, Any], warnings: list[str]) -> None:
    if video["hdr"]:
        warnings.append(f"The source is {video['hdr']}; colours in the image will look washed out (no tone mapping).")


# ---------------------------------------------------------------- builders


def _trim(src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    if all(p.get(k) is None for k in ("start", "end", "duration")):
        raise ValueError("trim needs start, end or duration.")
    start, end = _range(probe, p)
    warnings: list[str] = []
    ext = out.suffix.lower()
    cut = ["-ss", _t(start), *(["-to", _t(end)] if end is not None else [])]
    maps, _ = _copy_all(probe, ext, warnings)
    if p.get("precise"):
        video = probe["video"][0] if probe["video"] else None
        if ext == ".webm":
            codecs = ["-c:v", "libvpx-vp9", "-crf", "24", "-b:v", "0", "-c:a", "libopus"]
        elif video and (video["bit_depth"] or 8) > 8:
            codecs = ["-c:v", "libx265", "-crf", "18", "-pix_fmt", "yuv420p10le", "-tag:v", "hvc1", "-c:a", "aac"]
        elif video:
            codecs = ["-c:v", "libx264", "-crf", "18", "-c:a", "aac", "-b:a", "192k"]
        else:
            codecs = _audio_encoder(ext)
        # Without these a subtitle that starts before the cut delays picture and sound,
        # and subtitles after the cut are kept.
        codecs = [*codecs, "-ss", "0", *(["-t", _t(end - start)] if end is not None else [])]
        if start and probe["subtitles"]:
            warnings.append("A subtitle that is already on screen at the start of the cut is dropped.")
    else:
        codecs = ["-c:v", "copy", "-c:a", "copy", "-avoid_negative_ts", "make_zero"]
        if start and probe["video"]:
            warnings.append(
                "Lossless cut: the start snaps back to the previous keyframe, often up to a few seconds early. "
                "Use precise=true for an exact cut (re-encodes)."
            )
    total = probe["duration_seconds"]
    length = (end - start) if end is not None else (total - start if total else None)
    return Plan([*cut, *SAFE_INPUT, "-i", str(src), *maps, *codecs, *_faststart(ext)], length, warnings)


def _signature(probe: dict[str, Any]) -> dict[str, Any]:
    v = probe["video"][0] if probe["video"] else {}
    return {
        "video codec": v.get("codec"),
        "size": f"{v.get('width')}x{v.get('height')}",
        "pixel format": v.get("pix_fmt"),
        "frame rate": v.get("fps"),
        "audio": [(a["codec"], a["sample_rate"], a["channels"]) for a in probe["audio"]],
    }


def join_plan(sources: list[tuple[Path, dict[str, Any]]], out: Path) -> Plan:
    """Lossless join; refuses files whose streams differ, which would produce a broken file."""
    first = _signature(sources[0][1])
    problems = []
    for path, probe in sources[1:]:
        other = _signature(probe)
        problems += [f"{path.name}: {k} is {other[k]}, not {first[k]}" for k in first if other[k] != first[k]]
    if problems:
        raise ValueError(
            "These files cannot be joined without re-encoding: "
            + "; ".join(problems)
            + ". Convert them with transcode_video using one preset, then join the results."
        )
    warnings = []
    if any(probe["subtitles"] for _, probe in sources):
        warnings.append("Subtitle tracks are not carried into a joined file.")
    lengths = [probe["duration_seconds"] for _, probe in sources]
    ext = out.suffix.lower()
    args = ["-f", "concat", "-safe", "0", *SAFE_INPUT, "-i", "<list>", "-map", "0:V?", "-map", "0:a?", "-c", "copy"]
    return Plan(
        [*args, *_faststart(ext)],
        sum(lengths) if all(lengths) else None,
        warnings,
        concat=[path for path, _ in sources],
    )


def concat_list(files: list[Path]) -> str:
    """concat demuxer list; a quote inside a name is written as '\\''."""
    return "".join("file '" + f.as_posix().replace("'", "'\\''") + "'\n" for f in files)


def _remux(src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    warnings: list[str] = []
    ext = out.suffix.lower()
    maps, _ = _copy_all(probe, ext, warnings)
    # Apple players need the hvc1 tag to recognise HEVC in MP4/MOV.
    hevc = ext in MP4_FAMILY and probe["video"] and probe["video"][0]["codec"] == "hevc"
    tag = ["-tag:v", "hvc1"] if hevc else []
    args = [*SAFE_INPUT, "-i", str(src), *maps, "-c:v", "copy", "-c:a", "copy", *tag, *_faststart(ext)]
    return Plan(args, probe["duration_seconds"], warnings)


def _extract_audio(src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    t = _track(probe, "audio", p)
    fmt = p.get("format") or "copy"
    codec = ["-c:a", "copy"] if fmt == "copy" else _AUDIO_FORMATS[fmt][1]
    args = [*SAFE_INPUT, "-i", str(src), "-map", f"0:a:{t['track'] - 1}", "-vn", *codec]
    return Plan(args, probe["duration_seconds"])


def _audio_encoder(ext: str) -> list[str]:
    for file_ext, args in _AUDIO_FORMATS.values():
        if file_ext == ext:
            return args
    return ["-c:a", "libopus" if ext == ".webm" else "aac"]


def _normalize_audio(src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    t = _track(probe, "audio", p)
    k = t["track"] - 1
    target = p["loudness"] if p.get("loudness") is not None else -16.0
    base = f"loudnorm=I={target:g}:TP=-1.5:LRA=11"
    ext = out.suffix.lower()
    warnings: list[str] = []
    maps, _ = _copy_all(probe, ext, warnings)
    encoder = _audio_encoder(ext)[1]
    # loudnorm works at 192 kHz internally; go back to the source rate.
    rate = 48000 if encoder == "libopus" else min(t["sample_rate"] or 48000, 48000)
    bitrate = [f"-b:a:{k}", f"{max(t['channels'] or 2, 2) * 96}k"] if encoder in ("aac", "libopus") else []
    if encoder == "libmp3lame":
        bitrate = [f"-q:a:{k}", "2"]
    args = [*SAFE_INPUT, "-i", str(src), *maps, "-c:v", "copy", "-c:a", "copy"]
    args += [f"-filter:a:{k}", f"{base}:{LOUDNORM_MEASURED}:linear=true", f"-c:a:{k}", encoder]
    args += [*bitrate, f"-ar:a:{k}", str(rate), *_faststart(ext)]
    measure = [*SAFE_INPUT, "-i", str(src), "-map", f"0:a:{k}", "-af", f"{base}:print_format=json", "-f", "null", "-"]
    return Plan(args, probe["duration_seconds"], warnings, measure=measure)


def loudnorm_values(log: str) -> str:
    """Second-pass loudnorm settings from the first pass's JSON report."""
    start, end = log.rfind("{"), log.rfind("}")
    if start < 0 or end < start:
        raise ValueError("ffmpeg did not report loudness measurements.")
    m = json.loads(log[start : end + 1])
    keys = {"I": "input_i", "TP": "input_tp", "LRA": "input_lra", "thresh": "input_thresh"}
    if any("inf" in str(m[v]) for v in keys.values()):
        raise ValueError("The audio track is silent, so there is nothing to normalise.")
    parts = [f"measured_{k}={float(m[v])}" for k, v in keys.items()]
    return ":".join([*parts, f"offset={float(m['target_offset'])}"])


def _extract_subtitles(src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    t = _track(probe, "subtitles", p)
    if t["format"] == "bitmap" and t["codec"] != "hdmv_pgs_subtitle":
        raise ValueError(f"Subtitle track {t['track']} is {t['codec']}: images, not text. It needs OCR.")
    if t["format"] == "bitmap" and p.get("format"):
        raise ValueError(
            "PGS subtitles are images and cannot become text without OCR. Omit format to save a .sup file."
        )
    codec = "copy" if t["format"] == "bitmap" else _SUB_FORMATS[p.get("format") or "srt"][1]
    args = [*SAFE_INPUT, "-i", str(src), "-map", f"0:s:{t['track'] - 1}", "-c:s", codec]
    return Plan(args, probe["duration_seconds"])


def _add_subtitles(src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    sub = Path(p["subtitle_path"])
    ext = out.suffix.lower()
    if ext not in MP4_FAMILY | {".mkv", ".webm"}:
        raise ValueError(f"{ext} files cannot hold a subtitle track. Use an .mkv or .mp4 output.")
    warnings: list[str] = []
    charenc: list[str] = []
    try:
        sub.read_bytes().decode("utf-8")
    except UnicodeDecodeError:
        charenc = ["-sub_charenc", "CP1252"]
        warnings.append("The subtitle file is not UTF-8; read as Windows-1252. Check accented characters.")
    maps, kept = _copy_all(probe, ext, warnings)
    codec = "mov_text" if ext in MP4_FAMILY else "webvtt" if ext == ".webm" else "copy"
    if charenc and codec == "copy":
        codec = "ass" if sub.suffix.lower() in (".ass", ".ssa") else "srt"
    args = [*SAFE_INPUT, "-i", str(src), *charenc, *SAFE_INPUT, "-i", str(sub), *maps]
    args += ["-map", "1:s:0", "-c:v", "copy", "-c:a", "copy", f"-c:s:{kept}", codec]
    if p.get("language"):
        args += [f"-metadata:s:s:{kept}", f"language={p['language']}"]
    return Plan([*args, *_faststart(ext)], probe["duration_seconds"], warnings)


def _frame(src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    video = _need_video(probe)
    warnings: list[str] = []
    _hdr_note(video, warnings)
    total = probe["duration_seconds"] or 0.0
    start = _range(probe, p)[0] if p.get("start") is not None else total * 0.1
    args = ["-ss", _t(start), *SAFE_INPUT, "-i", str(src), "-map", "0:V:0", "-frames:v", "1", "-q:v", "2"]
    return Plan([*args, "-update", "1"], None, warnings)


def _contact_sheet(src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    video = _need_video(probe)
    total = probe["duration_seconds"]
    if not total:
        raise ValueError("The file reports no duration, so frames cannot be spread over it.")
    warnings: list[str] = []
    _hdr_note(video, warnings)
    cols, rows, width = p.get("columns") or 4, p.get("rows") or 4, p.get("width") or 320
    # Long films: decode keyframes only, which is many times faster and close enough.
    fast = ["-skip_frame", "nokey"] if total > 600 else []
    vf = f"fps={cols * rows}/{total:.3f},scale={width}:-2,tile={cols}x{rows}:padding=4:margin=4"
    args = [*fast, *SAFE_INPUT, "-i", str(src), "-map", "0:V:0", "-vf", vf, "-frames:v", "1", "-q:v", "3"]
    return Plan([*args, "-update", "1"], None, warnings)


def _gif(src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    video = _need_video(probe)
    warnings: list[str] = []
    _hdr_note(video, warnings)
    start, end = _range(probe, p, default_length=5.0)
    length = (end or start + 5.0) - start
    if length > 60:
        raise ValueError(f"A {length:.0f}s GIF would be enormous. Keep it to 60 s, or trim to MP4 instead.")
    width = min(p.get("width") or 480, video["width"] or 480)
    graph = (
        f"[0:V:0]fps={p.get('fps') or 12},scale={width}:-2:flags=lanczos,split[a][b];"
        "[a]palettegen=stats_mode=diff[p];[b][p]paletteuse=dither=bayer:bayer_scale=5"
    )
    args = ["-ss", _t(start), "-t", _t(length), *SAFE_INPUT, "-i", str(src), "-filter_complex", graph, "-loop", "0"]
    return Plan(args, length, warnings)


_BUILDERS: dict[str, Callable[[Path, Path, dict[str, Any], dict[str, Any]], Plan]] = {
    "trim": _trim,
    "remux": _remux,
    "extract_audio": _extract_audio,
    "normalize_audio": _normalize_audio,
    "extract_subtitles": _extract_subtitles,
    "add_subtitles": _add_subtitles,
    "frame": _frame,
    "contact_sheet": _contact_sheet,
    "gif": _gif,
}


def check_params(operation: str, params: dict[str, Any]) -> dict[str, Any]:
    """Validate parameter names, choices and ranges; returns the ones that were set."""
    if operation not in OPERATIONS:
        raise ValueError(f"Unknown operation '{operation}'. Use one of: {', '.join(OPERATIONS)}")
    required, optional = OPERATIONS[operation]
    p = {k: v for k, v in params.items() if v is not None}
    extra = sorted(set(p) - required - optional)
    if extra:
        allowed = ", ".join(sorted(required | optional))
        raise ValueError(f"{operation} does not use {', '.join(extra)}. It takes: {allowed}.")
    missing = sorted(k for k in required if not p.get(k))
    if missing:
        raise ValueError(f"{operation} needs {', '.join(missing)}.")
    choices = {
        "extract_audio": {"format": ["copy", *_AUDIO_FORMATS]},
        "extract_subtitles": {"format": list(_SUB_FORMATS)},
        "remux": {"container": list(_CONTAINERS)},
    }.get(operation, {})
    for name, allowed_values in choices.items():
        if name in p and p[name] not in allowed_values:
            raise ValueError(f"{name}: '{p[name]}' is not supported. Use one of: {', '.join(allowed_values)}")
    limits = {
        "track": (1, 100),
        "loudness": (-70, -5),
        "columns": (1, 20),
        "rows": (1, 20),
        "width": (16, 7680),
        "fps": (1, 50),
    }
    for name, (low, high) in limits.items():
        if name in p and not low <= p[name] <= high:
            raise ValueError(f"{name} must be between {low} and {high}, not {p[name]}.")
    if "language" in p and not re.fullmatch(r"[a-z]{3}", p["language"]):
        raise ValueError("language must be a 3-letter code such as eng, deu or jpn.")
    return p


def default_output(operation: str, src: Path, probe: dict[str, Any], p: dict[str, Any]) -> Path:
    """Output path next to the source when the caller gives none."""
    suffix, ext = src.suffix.lower(), src.suffix.lower()
    tag = operation
    if operation == "trim":
        tag = "trimmed"
    elif operation == "join":
        tag = "joined"
    elif operation == "remux":
        return src.with_suffix(_CONTAINERS[p["container"]])
    elif operation == "extract_audio":
        t = _track(probe, "audio", p)
        fmt = p.get("format") or "copy"
        ext = _COPY_EXT.get(t["codec"], ".mka") if fmt == "copy" else _AUDIO_FORMATS[fmt][0]
        tag = f"audio{t['track']}"
    elif operation == "normalize_audio":
        tag = "normalized"
    elif operation == "extract_subtitles":
        t = _track(probe, "subtitles", p)
        ext = ".sup" if t["format"] == "bitmap" else _SUB_FORMATS[p.get("format") or "srt"][0]
        tag = t["language"] or f"sub{t['track']}"
    elif operation == "add_subtitles":
        tag, ext = "subtitled", suffix if suffix in MP4_FAMILY | {".mkv", ".webm"} else ".mkv"
    elif operation in ("frame", "contact_sheet"):
        ext = ".jpg"
    elif operation == "gif":
        tag, ext = "clip", ".gif"
    return src.with_name(f"{src.stem}_{tag}{ext}")


def build_plan(operation: str, src: Path, out: Path, probe: dict[str, Any], p: dict[str, Any]) -> Plan:
    """Command plan for one single-input operation (join has its own function)."""
    if operation == "remux" and out.suffix.lower() != _CONTAINERS[p["container"]]:
        raise ValueError(f"output_path must end in {_CONTAINERS[p['container']]} for container={p['container']}.")
    if operation in ("frame", "contact_sheet") and out.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
        raise ValueError("The output must be a .jpg, .png or .webp file.")
    if operation == "gif" and out.suffix.lower() != ".gif":
        raise ValueError("The output must be a .gif file.")
    return _BUILDERS[operation](src, out, probe, p)
