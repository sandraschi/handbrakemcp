---
name: handbrake-expert
description: Expert video transcoding with HandBrakeCLI 1.12 and lossless edits with ffmpeg - scan, transcode with filters, batch, trim, join, remux, audio, subtitles, monitor, troubleshoot
---

# HandBrake Expert Skill

Domain skill for the handbrake-mcp server. Two audiences: **agents** (tool-first
workflows below) and **humans** (codec and filter guidance at the bottom).
The Chat page of the dashboard uses this file as its base prompt; there the
assistant only advises and cannot start or cancel jobs.

## Agent routing

- Unknown source -> `scan_media` first. Never guess codec, HDR, audio
  languages or interlacing; read them.
- Single file or a defined list -> `transcode_video` / `batch_transcode` directly.
  Do NOT invoke the agentic workflow for something one tool call answers.
- Cut, join, new container, audio, subtitles, stills, GIF -> `ffmpeg_ops`, not
  a transcode.
- Vague multi-step goal ("make my library iPad-ready") ->
  `handbrake_agentic_workflow(goal)` for a sampled plan, then execute it.
- Fleet maintenance, launcher, or packaging questions -> repo docs
  (`docs/`, `INSTALL.md`), not these tools.

## Tool catalog (real names, verified against `mcp.list_tools()`)

| Operation | Signature | Returns |
|---|---|---|
| `scan_media` | `(input_path, title=0)` | `{success, message, titles[{video{codec,width,height,fps,bit_depth,hdr,bt2020,interlace_detected,crop}, audio[...], subtitles[...], chapters, duration_seconds}]}` |
| `transcode_video` | `(input_path, output_path, preset?, options?)` | `TranscodeResponse(job_id, status, ...)` |
| `batch_transcode` | `(jobs[{input_path, output_path, preset?, options?}], default_preset?)` | `list[TranscodeResponse]`, one per job |
| `ffmpeg_probe` | `(input_path)` | `{success, message, container, duration_seconds, video[...], audio[...], subtitles[...]}` for any media file |
| `ffmpeg_ops` | `(operation, input_path, output_path?, ...)` | `{success, status, job_id, output_path, warnings, command}`; see "ffmpeg edits" |
| `get_job_status` | `(job_id)` | `JobStatusResponse(status, progress 0-100, ...)` |
| `cancel_job` | `(job_id)` | `bool` |
| `get_presets` | `()` | `list[str]` preset names |
| `get_provider_status` / `system_status` / `show_status_card` | `()` | health dict (CLI version, presets, active jobs) / text / Prefab card |
| `help` / `multilevel_help` / `advanced_help` / `tool_categories` / `search_tools` | `(...)` | formatted help strings |
| `handbrake_agentic_workflow` | `(goal)` + sampling ctx | Markdown plan |
| `handbrake_optimize_library` | `(source_dir, target_device)` + sampling ctx | device strategy |
| `handbrake_shutdown` | `()` | exits ~500 ms after responding |

Resource: `skill://handbrake-expert/SKILL.md` (this file).

## `options`: HandBrakeCLI long options

`options` takes HandBrakeCLI long option names without dashes. They override
the preset. Rules the server enforces:

- Names are checked against the HandBrakeCLI 1.12 option list. Unknown or
  fake names raise `ValueError` with the reason, listing every bad option.
  The request is never half-applied.
- `true` = flag / the filter's default preset; a string = a preset name
  or `key=value:key=value` settings; `false` / omitted = not passed.
- Hardware encoding is chosen by **encoder name**, not by a flag:
  `nvenc_av1`, `nvenc_h265`, `nvenc_h265_10bit`, `qsv_h265`, `vt_h265` (Mac).
  `use-nvenc` / `use-qsv` do not exist and are rejected.
- 1.12-only options (`bm3d`, `deband`, the audio filters) are rejected with a
  version message when the installed CLI is older. `get_provider_status`
  shows the CLI version. The GUI and the CLI are separate installs: updating
  the GUI does not update the CLI.
- Not allowed (set by the server or outside a job): `input`, `output`,
  `preset`, preset/queue import/export, `json`, `no-stdin`.

Common keys: `encoder`, `quality` (RF), `vb`, `encoder-preset`,
`encoder-tune`, `encopts`, `multi-pass`, `rate` + `cfr`/`vfr`/`pfr`,
`width`/`height`/`maxWidth`/`maxHeight`, `crop-mode`, `audio` (track list
"1,2"), `aencoder`, `mixdown`, `ab`, `subtitle`, `subtitle-burned`,
`subtitle-forced`, `start-at`/`stop-at`, `title`, `main-feature`,
`enable-hw-decoding`.

## Workflows

### Workflow 0: scan, then decide

```python
s = await scan_media("/videos/movie.mkv")
v = s["titles"][0]["video"]
opts = {"encoder": "x265_10bit", "quality": 22}
if v["hdr"]:  # "PQ (HDR10)" or "HLG": keep it, use a 10-bit encoder
    opts["encoder"] = "nvenc_h265_10bit"
if v["interlace_detected"]:
    opts["bwdif"] = True
eng = [a["track"] for a in s["titles"][0]["audio"] if a["language"] == "eng"]
if eng:
    opts["audio"] = ",".join(map(str, eng))
r = await transcode_video("/videos/movie.mkv", "/videos/movie.mp4", "H.265 MKV 2160p60 4K", opts)
```

### Workflow 1: transcode and track to completion

```python
r = await transcode_video("/videos/in.mp4", "/videos/out.mkv", preset="Fast 1080p30")
# poll every 5-30 s until terminal
s = await get_job_status(r.job_id)  # queued -> processing -> completed
```

Progress is a real 0-100 value parsed from `--json` output; very short
encodes may jump straight to 100.

### Workflow 2: batch a folder, then report

```python
jobs = [{"input_path": str(p), "output_path": str(p.with_suffix(".mkv"))} for p in Path("/watch").glob("*.mp4")]
results = await batch_transcode(jobs, default_preset="Fast 1080p30")
failed = [x for x in results if x.status == "failed"]
for x in results:
    await get_job_status(x.job_id)  # final states for the report
```

### Workflow 3: stuck or unwanted job

```python
s = await get_job_status("job_12345")
if s.status in ("queued", "processing"):
    await cancel_job("job_12345")
```

### Workflow 4: fix the audio of a film (1.12+)

```python
await transcode_video(
    src,
    dst,
    "HQ 1080p30 Surround",
    {
        "mixdown": "stereo",
        "dialoguenhance": True,  # louder speech
        "acompressor": "moderate",  # tame explosions
        "acompressor-tune": "voice",
        "loudnorm": True,  # EBU R128, -24 LUFS
    },
)
```

Audio filter values are per audio track, comma-separated; an empty entry
leaves that track alone: `"loudnorm": "default,"` = track 1 only.

## ffmpeg edits (`ffmpeg_ops`)

Use HandBrake to change how a video is encoded; use `ffmpeg_ops` to cut,
join, repackage or take parts out. Most operations copy the streams, so they
take seconds and lose no quality.

| Operation | Needs | Optional | Result |
|---|---|---|---|
| `trim` | `start` and/or `end` or `duration` | `precise` | one part of the file |
| `join` | `append` (list, in order) | | files with identical streams as one |
| `remux` | `container` mp4/mkv/mov/webm | | same streams, new container |
| `extract_audio` | | `track`, `format` copy/mp3/aac/opus/flac/wav | one audio track |
| `normalize_audio` | | `track`, `loudness` (LUFS, -16) | even loudness, video copied |
| `extract_subtitles` | | `track`, `format` srt/ass/vtt | subtitle file (PGS: `.sup`) |
| `add_subtitles` | `subtitle_path` | `language` | selectable subtitle track |
| `frame` | | `start` | one still |
| `contact_sheet` | | `columns`, `rows`, `width` | grid of stills |
| `gif` | | `start`, `end`/`duration`, `fps`, `width` | animated GIF, 60 s at most |

```python
await ffmpeg_probe("/videos/talk.mkv")  # tracks and codecs of any media file
await ffmpeg_ops("trim", "/videos/talk.mkv", start="00:01:30", end="00:04:00")
await ffmpeg_ops("remux", "/videos/talk.mkv", container="mp4")  # instead of a re-encode
await ffmpeg_ops("extract_audio", "/videos/talk.mkv", track=2, format="mp3")
```

- A lossless `trim` starts at an earlier keyframe, often up to a few seconds
  early. `precise=true` is exact and re-encodes.
- `join` refuses files that differ in codec, size, frame rate or audio; run
  them through `transcode_video` with one preset first.
- Read `warnings` in the result: they name dropped tracks. Tell the user.
- Without `output_path` a new name next to the source is used. Existing files
  are only replaced with `overwrite=true`, the source never.
- `dry_run=true` returns the command without running it.
- Jobs longer than `wait_seconds` (15) return `status="processing"`; follow
  them with `get_job_status(job_id)`, stop them with `cancel_job(job_id)`.
- ffmpeg is a separate install: `winget install -e --id Gyan.FFmpeg`. Without
  it only these two tools are unavailable.

## HandBrake 1.12 filters (CLI preset names from libhb)

| Option | Presets | Use for |
|---|---|---|
| `bm3d` | default (sigma=1), medium (3), strong (6), or `sigma=N` | best-quality video denoise; very slow |
| `deband` | default, or `1thr=..:range=16:blur=1` | banding in gradients, anime, dark scenes |
| `nlmeans` (+`nlmeans-tune`) | ultralight ... strong | fast general denoise |
| `dialoguenhance` | default (`original=1:enhance=1:voice=2`) | quiet speech |
| `acompressor` (+`acompressor-tune` none/voice/music) | default, light, moderate, strong, nightmode | dynamic range |
| `alimiter` | default | stop peaks clipping |
| `loudnorm` | default (`i=-24.0:lra=7.0:tp=-2.0`) | consistent loudness across a library |
| `adeclick` / `adeclip` | default | vinyl, damaged audio |
| `afftdn` / `anlmeans` | default | hiss, background noise |
| `agate` | default | silence noise between speech |
| `crossfeed` | default (`strength=0.2:range=0.5:slope=0.5`) | headphone listening |
| `stereowiden` | default | narrow stereo |

Also new in 1.12: 3.0, 4.0 and quad mixdowns; "7.1 (5F/2R/LFE)" is now
"7.1 (SDDS)"; x265 MCSTF is off by default (`encopts: "mcstf=1"` to restore).

## Errors and recovery

- `transcode_video` **raises** on bad input (missing file, unsupported
  extension, unknown preset, invalid options); MCP clients see a tool error
  with the message. Jobs that fail later show `status="failed"` and `error`
  in `get_job_status`.
- `scan_media` never raises: `{"success": False, "message": ...}`.
- `get_job_status` returns `status="not_found"` for expired/unknown ids.
- Starting encodes while host RAM is over the 85% service gate raises
  `ValueError`; free memory or wait, do NOT retry in a tight loop.
- Integration tests skip transcode cases on a loaded host for the same reason
  (see `tests/test_handbrake.py::skip_if_host_loaded`).

## Configuration

- `HandBrakeCLI` must be on PATH (`winget install HandBrake.HandBrake.CLI`;
  on Mac the CLI is a separate download from the GUI).
- Server: stdio via `handbrake_mcp.stdio_main`; HTTP bridge
  `handbrake_mcp.server:app` on 127.0.0.1:10875 (`/health`, `/api/shutdown`).
- Dashboard (`web_sota/`) on 10874. Canonical entry is `server.py`;
  `main.py` is the legacy/Docker entry.
- Chat backend: Ollama at `OLLAMA_BASE_URL` (default `http://127.0.0.1:11434`);
  model = request `model`, else `HANDBRAKE_LLM_MODEL`, else the model Ollama
  already has loaded. It never auto-loads an installed model.

## Human guidance: codec selection (RTX 4090 / Goliath)

| Scenario | Codec | Rationale |
|---|---|---|
| Archival | x265 HEVC 10-bit | efficiency + compatibility |
| Speed | AV1 NVENC | peak 4090 throughput |
| HDR source | x265 10-bit or NVENC HEVC/AV1 10-bit | 8-bit encoders drop HDR |
| Universal playback | x264 | plays everywhere |
| Mac, fast | VideoToolbox HEVC (`vt_h265`); constant quality needs macOS 27+ | hardware encode |

- Audio: AAC for mobile, Auto Passthru for DTS/AC3 preservation.
- Containers: MKV for library preservation, MP4 for web/older hardware.
  Bitmap subtitles (PGS/VobSub, `format: "bitmap"` in `scan_media`) can only
  be passed through to MKV or burned in.
- Quality starting point: CRF-equivalent 24-28; verify on your own eyes.

## Troubleshooting

- Dashboard unreachable -> backend on 10875? `GET /health` 200?
- NVENC failure -> NVIDIA drivers current? `nvidia-smi` on PATH?
- Empty preset list -> CLI missing (fallback list engages); install HandBrakeCLI.
- "needs HandBrakeCLI 1.12" -> the CLI is older than the GUI; upgrade the CLI.
- Chat says "none is loaded" -> `ollama run <model>` or set `HANDBRAKE_LLM_MODEL`.
- `POST /api/shutdown` is the orderly stop (fleet launcher calls it pre-restart).
