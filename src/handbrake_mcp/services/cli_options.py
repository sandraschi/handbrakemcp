"""HandBrakeCLI option allowlist.

Generated from the getopt table in HandBrake's ``test/test.c`` at tag
``1.12.0`` and diffed against ``1.11.2`` (the only option removed in 1.12 is
``qsv-async-depth``). Option names are passed through unchanged as
``--name=value`` so both required and optional-argument options work
(``--deband medium`` would leave ``medium`` as a stray positional argument).

Options the service sets itself, options that read or write arbitrary
files outside the job (preset/queue import and export), and query-only
options (lists, help, scan) are not allowed here.
"""

from __future__ import annotations

# fmt: off
# Every option HandBrakeCLI 1.12.0 accepts, minus the denied set below.
ALLOWED_OPTIONS: frozenset[str] = frozenset(
    {
        # --- general / source selection
        "title", "main-feature", "angle", "chapters", "min-duration", "max-duration",
        "keep-duplicate-titles", "no-dvdnav", "start-at", "stop-at",
        "enable-hw-decoding", "disable-hw-decoding", "enable-qsv-decoding", "disable-qsv-decoding",
        # --- destination
        "format", "markers", "no-markers", "optimize", "no-optimize", "ipod-atom", "no-ipod-atom",
        "align-av", "no-align-av", "inline-parameter-sets", "no-inline-parameter-sets",
        "keep-metadata", "no-metadata",
        # --- video
        "encoder", "encoder-preset", "encoder-tune", "encopts", "encoder-profile", "encoder-level",
        "quality", "vb", "multi-pass", "no-multi-pass", "turbo", "no-turbo",
        "rate", "vfr", "cfr", "pfr", "hdr-dynamic-metadata", "no-hdr-dynamic-metadata",
        "x264-preset", "x264-tune", "x264-profile", "h264-profile", "h264-level",
        "x265-preset", "x265-tune", "h265-profile", "h265-level",
        "qsv-preset", "qsv-implementation", "qsv-adapter",
        # --- audio
        "audio", "audio-lang-list", "all-audio", "first-audio", "aencoder", "audio-copy-mask",
        "audio-fallback", "ab", "aq", "ac", "mixdown", "normalize-mix", "arate", "drc", "gain",
        "adither", "aname", "keep-aname", "no-keep-aname",
        # --- audio filters (1.12+)
        "adeclick", "no-adeclick", "adeclip", "no-adeclip", "afftdn", "no-afftdn",
        "anlmeans", "no-anlmeans", "agate", "no-agate", "acompressor", "no-acompressor",
        "acompressor-tune", "alimiter", "no-alimiter", "dialoguenhance", "no-dialoguenhance",
        "crossfeed", "no-crossfeed", "stereowiden", "no-stereowiden", "loudnorm", "no-loudnorm",
        # --- picture
        "width", "height", "maxWidth", "maxHeight", "crop", "crop-mode",
        "crop-threshold-pixels", "crop-threshold-frames", "non-anamorphic", "auto-anamorphic",
        "loose-anamorphic", "custom-anamorphic", "display-width", "keep-display-aspect",
        "no-keep-display-aspect", "pixel-aspect", "itu-par", "no-itu-par", "modulus",
        "color-matrix", "color-range", "pad", "no-pad", "rotate",
        # --- video filters
        "comb-detect", "no-comb-detect", "deinterlace", "no-deinterlace", "decomb", "no-decomb",
        "bwdif", "no-bwdif", "detelecine", "no-detelecine", "hqdn3d", "no-hqdn3d", "denoise",
        "nlmeans", "no-nlmeans", "nlmeans-tune", "bm3d", "no-bm3d", "chroma-smooth",
        "no-chroma-smooth", "chroma-smooth-tune", "unsharp", "no-unsharp", "unsharp-tune",
        "lapsharp", "no-lapsharp", "lapsharp-tune", "deblock", "no-deblock", "deblock-tune",
        "deband", "no-deband", "grayscale", "no-grayscale", "colorspace", "no-colorspace",
        # --- subtitles
        "subtitle", "subtitle-lang-list", "all-subtitles", "first-subtitle", "subtitle-forced",
        "subtitle-burned", "subtitle-default", "subname", "keep-subname", "no-keep-subname",
        "native-language", "native-dub",
        "srt-file", "srt-codeset", "srt-offset", "srt-lang", "srt-default", "srt-burn",
        "ssa-file", "ssa-offset", "ssa-lang", "ssa-default", "ssa-burn",
    }
)

# Options that first appeared in HandBrakeCLI 1.12.0.
SINCE_1_12: frozenset[str] = frozenset(
    {
        "acompressor", "acompressor-tune", "adeclick", "adeclip", "afftdn", "agate", "alimiter",
        "anlmeans", "bm3d", "crossfeed", "deband", "dialoguenhance", "loudnorm", "stereowiden",
        "no-acompressor", "no-adeclick", "no-adeclip", "no-afftdn", "no-agate", "no-alimiter",
        "no-anlmeans", "no-bm3d", "no-crossfeed", "no-deband", "no-dialoguenhance",
        "no-loudnorm", "no-stereowiden",
    }
)
# fmt: on

# Accepted by older versions of this server but never real HandBrakeCLI options.
RENAMED: dict[str, str] = {
    "use-nvenc": "pick an NVENC encoder instead, e.g. encoder='nvenc_av1' or 'nvenc_h265'",
    "use-qsv": "pick a QSV encoder instead, e.g. encoder='qsv_h265'; decoding: enable-qsv-decoding",
    "use-opencl": "OpenCL was removed from HandBrake; use enable-hw-decoding",
    "acodec": "use 'aencoder'",
    "scodec": "subtitle codecs are not selectable; use 'subtitle' / 'subtitle-burned'",
    "sencoder": "subtitle encoders are not selectable; use 'subtitle' / 'subtitle-burned'",
    "two-pass": "use 'multi-pass'",
    "qsv-async-depth": "removed in HandBrake 1.12",
}

DENIED: dict[str, str] = {
    "input": "pass input_path instead",
    "output": "pass output_path instead",
    "preset": "pass preset instead",
    "preset-import-file": "preset files are not imported per job",
    "preset-import-gui": "set by the server",
    "preset-export": "exporting presets is not a transcode option",
    "preset-export-file": "exporting presets is not a transcode option",
    "preset-export-description": "exporting presets is not a transcode option",
    "queue-import-file": "queue files are not imported per job",
    "json": "set by the server",
    "no-stdin": "set by the server",
}


def parse_version(version: str | None) -> tuple[int, ...]:
    """'1.12.0' -> (1, 12, 0); unknown or empty -> ()."""
    if not version:
        return ()
    parts: list[int] = []
    for piece in version.split("."):
        if not piece.isdigit():
            break
        parts.append(int(piece))
    return tuple(parts)


def option_error(name: str, cli_version: str | None) -> str | None:
    """Why ``name`` cannot be used with this CLI, or None when it can."""
    if name in DENIED:
        return f"'{name}' is not allowed: {DENIED[name]}"
    if name in RENAMED:
        return f"'{name}' is not a HandBrakeCLI option: {RENAMED[name]}"
    if name not in ALLOWED_OPTIONS:
        return f"'{name}' is not a known HandBrakeCLI option"
    version = parse_version(cli_version)
    if name in SINCE_1_12 and version and version < (1, 12):
        return f"'{name}' needs HandBrakeCLI 1.12 or later (installed: {cli_version})"
    return None


def supports_no_stdin(cli_version: str | None) -> bool:
    """True when the CLI understands --no-stdin (1.12+)."""
    version = parse_version(cli_version)
    return bool(version) and version >= (1, 12)
