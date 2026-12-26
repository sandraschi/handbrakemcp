
## [1.3.0] - 2026-12-26

ffmpeg joins HandBrake: cut, join, convert containers and handle audio and subtitles,
from an AI client or the new Edit page.

### Added
- **`ffmpeg_ops`**: the jobs HandBrake does not do, most of them without re-encoding:
  `trim`, `join`, `remux`, `extract_audio`, `normalize_audio`, `extract_subtitles`,
  `add_subtitles`, `frame`, `contact_sheet` and `gif`. Existing files are only replaced
  with `overwrite=true`, the source never; a failed or cancelled job leaves no partial
  file. `dry_run=true` returns the command. Raw ffmpeg arguments are not accepted.
- **`ffmpeg_probe`**: container, duration and all tracks of any media file.
- `get_job_status`, `cancel_job` and the job list cover both engines.
- Dashboard: **Edit** page for all ten operations, and a new overview where you choose a
  file, see what is in it and start from there. Jobs can be cancelled from the list.
- `POST /api/ffmpeg/probe`, `POST /api/ffmpeg/run`, `POST /api/jobs/{job_id}/cancel`, and an
  `ffmpeg` block in `/health`.
- `FFMPEG_PATH` setting. ffmpeg is a separate, optional install; without it only the two
  ffmpeg tools and the Edit page are unavailable.

### Fixed
- `handbrake_agentic_workflow` and `handbrake_optimize_library` failed on every call: they
  used a `ctx.sample` signature FastMCP 3 does not have. Their prompts also named tools
  that do not exist.
- The Status and Tools pages and the log panel always asked port 10875, so in the
  installed app (11274) they stayed empty.
- The top bar said "System Online" even when the backend was down.
- `search_tools` ranks tools whose description matches above mere docstring mentions.
- The installed app opened a console window for every HandBrakeCLI, ffmpeg and nvidia-smi
  call. They now run hidden.
- Phone width: the sidebar starts as an icon rail and opens over the page.

## [1.2.1] - 2026-12-21

Fixes the Claude Desktop extension, which did not start in 1.2.0.

### Fixed
- **`.mcpb` crashed at startup** with `SettingsError: error parsing value for field
  "file_patterns"`. The bundle passes `FILE_PATTERNS` as a comma-separated string and
  empty strings for unset settings, and pydantic-settings tried to read list settings
  as JSON. List settings (`WATCH_FOLDERS`, `FILE_PATTERNS`, `WEBHOOK_EVENTS`,
  `EMAIL_RECIPIENTS`) now accept a JSON list, a comma-separated string or an empty value.
  The desktop app and the `uv` stdio config were not affected.
- The release is now checked by the fleet pack's clean-environment launch (BUG-110):
  the bundle is started exactly as Claude Desktop starts it, without the developer's
  environment, and must answer an MCP handshake.

## [1.2.0] - 2026-12-21

HandBrake 1.12 support, source inspection, working help, chat, and the first release
with a desktop installer and a self-contained Claude Desktop bundle.

### Added
- **`scan_media`**: inspects a source with `HandBrakeCLI --scan --json` and returns per
  title the codec, resolution, frame rate, bit depth, HDR (`PQ (HDR10)` / `HLG`), BT.2020,
  interlacing, crop, audio tracks (language, codec, channels, layout) and subtitle tracks
  (text or bitmap, forced).
- **HandBrakeCLI 1.12 option allowlist**: `transcode_video(options=...)` is checked
  against the real 1.12 option list. Unknown names and non-existent flags (`use-nvenc`,
  `use-qsv`, `two-pass`, ...) fail before the encode starts, with a hint. 1.12-only
  options (`bm3d`, `deband`, the audio filters such as `loudnorm` and `acompressor`) are
  refused with a version message on an older CLI. Options are passed as `--key=value`.
- `--no-stdin` is added on HandBrakeCLI 1.12+, and the CLI always gets an empty stdin.
- **Chat page** in the dashboard: streams from a local Ollama model (it never auto-picks
  an installed model), using the `handbrake-expert` skill as its base prompt.
  `/api/skills`, `/api/llm/providers`, `/api/llm/models` and `/api/llm/chat/stream`.
- **Skill** `handbrake-expert` rewritten for scan-first routing, the options rules and the
  1.12 filter presets; served as `skill://handbrake-expert/SKILL.md`.
- `python -m handbrake_mcp` (stdio, or HTTP when `MCP_PORT` is set).
- `GET /api/v1/request-log` for the installer smoke test.
- Windows desktop installer (`handbrake-mcp-1.2.0-setup.exe`). The installed app runs its
  backend on 127.0.0.1:11274, beside a dev stack on 10875.

### Fixed
- **Help tools reported nothing**: `help`, `multilevel_help`, `advanced_help`,
  `tool_categories`, `search_tools` and `system_status` read a documentation registry
  that no tool filled, so they reported "0 tools" and "not found". They now read the
  live tool list and the skill.
- `system_status` printed the Python version as the server version;
  `get_provider_status` always said version "unknown". Both now report the package
  version, and `system_status` also shows the HandBrakeCLI version.
- **Progress** stayed at `None`: the parser looked up `Progress` inside the object it had
  already unwrapped.
- The `.mcpb` bundle started only where its dependencies happened to be installed. It now
  launches with `uv run`, which installs them, and finds its package under `src/`.
- The stdio entry point used by the `.mcpb` did not register the agentic tools.
- `show_status_card` used an annotation key MCP ignores (`readonly`); now `readOnlyHint`.
- Installer: the desktop app killed its own process and any process on the backend
  port at start; the CSP blocked every API call; the backend's output was discarded.
- `native/tauri.conf.json` and the Tauri capabilities were never in git (a `*.json`
  ignore rule), so a fresh clone could not build the installer.

### Removed
- `get_loaded_models`, a duplicate of `get_presets`.

### Changed
- One version source, `handbrake_mcp.__version__` (pyproject, manifests and the native
  shell are kept in step).
- The skill moved into the package (`src/handbrake_mcp/skills/`), so pip installs, the
  `.mcpb` and the desktop app all ship it.

## [Unreleased] — 2026-10-23 (app bugs)

### Fixed
- **Log page crash (was: guaranteed white screen)**: `/api/logs*` never existed on the canonical backend — the page fetched a 404 body, `setEntries(undefined)`, and crashed on the next render. Added `GET /api/logs` (+ export, DELETE) backed by a new in-memory `services/activity_log.py` ring (stdlib logging bridge captures service events; HTTP layer logs transcodes). Frontend hardened with `Array.isArray` guards regardless.
- **Transcode page gutted UI fixed**: hardcoded `127.0.0.1:10875` → shared `API_BASE`; added server-side file picker (`GET /api/browse`, new `FileBrowser.tsx` — real local paths, works in browser and Tauri, no native plugin needed); added Video (encoder/RF/bitrate), Resolution (w/h/max), Audio (tracks/all/audio encoder/bitrate/language), Subtitle (track/burn/SRT file+lang) controls wired through a new `options` field on `POST /api/transcode` (allowlist extended: `vb`, `audio-lang-list`, `subtitle-burned`, `srt-*`, `maxWidth/Height`, ...).
- **Preset discovery was broken**: `--preset-list` prints to *stderr* (service only read stdout → permanent 3-item fallback) and the parser checked `startswith("  ")` after `strip()` (dead branch). Fixed both; dashboard now lists the real ~100 presets.
- **Progress never moved**: `--json` progress is pretty-printed multi-line (`Progress.Working.Progress`, 0..1 fraction), never single-line `{"Progress": n}`. Added buffered `_extract_progress` + unit tests; short encodes still jump 0→100 (pipe buffering) — completion path guarantees 100.
- **Cancel race + teardown lock**: a cancel landing during process exit overwrote `cancelled` with `failed`; double-started test jobs left a HandBrake holding `input.mp4` so fixture cleanup blew up on Windows. Service now preserves terminal `cancelled`; tests build one job run and reap the process handle.

## [Unreleased] — 2026-10-23 (onboarding)

### Added
- **GUI-vs-CLI trap closed**: the #1 new-user confusion — `C:\Program Files\HandBrake\HandBrake.exe` exists but no engine. `probe_handbrake_cli()` now reports `gui_present`, `/health` passes it through with a `hint`, the Dashboard CTA and Settings panel name the trap explicitly, and ONBOARDING documents it. Probe unit test added.
- **Onboarding gate (HIGH → closed)**: `docs/ONBOARDING.md` (7-section standard: purpose, free-forever cost table, CLI prerequisites, winget steps, 6 pitfalls, `/health` sanity check, declared doubles). INSTALL.md top quote + README onboarding pointer.
- **Backend signal**: `/health` now returns `handbrake: {cli_available, cli_path, cli_version, instance_configured}` via non-raising `probe_handbrake_cli()` (PATH + WinGet fallback). Missing-CLI error now names the winget command and the onboarding doc.
- **Webapp cues**: red under-hero `data-testid="onboarding-cue"` CTA on the Dashboard when `instance_configured === false`; Transcoding Engine panel in Settings (live badge + install command); Help page onboarding pointer. No MOCK content anywhere — empty states were already honest, declared in ONBOARDING § Declared doubles.
- Probe unit tests (present/missing); suite: **8 passed, 3 skipped**.

## [Unreleased] — 2026-10-23 (assfix deferreds)

### Added
- HandBrakeCLI 1.11.2 installed on Goliath (winget) — integration tests run against the real engine.
- `show_status_card` Prefab tool (`app=True`) for in-chat status cards.
- Session-context injection on all channels: `.cursorrules` block, `.windsurfrules`, `.github/copilot-instructions.md`, `.claude-plugin/plugin.json` + `hooks/hooks.json`, `.opencode/skills/handbrake/`, `.agents/skills/handbrake/`.
- Shared `_error_response()` helper (TECH §7.1 Pattern 3), wired into provider-status + job/transcode routes.
- Rebuilt `skills/handbrake-expert/SKILL.md` (frontmatter, agent routing, verified tool catalog, 3 workflows, error recovery).
- `web_sota/bun.lock` (bun 1.3.14 migration).

### Fixed
- **Test harness**: dead unittest-style `asyncSetUp` (never ran under pytest) replaced with `integration_test_setup` fixture; unit fixture now isolates the RAM gate; RAM-gated transcode tests skip honestly on loaded hosts; wrong `progress == 1.0` assertion → `100.0`; dead `unittest.main()` removed. Suite: **6 passed, 3 skipped** (was 2 passed / 7 failed).
- **Legacy entry**: `main.py` CORS wildcard removed, deprecated `@app.on_event` → lifespan, `mcp.app` (missing in FastMCP 3.x, crashed on import) → `mcp.http_app`.
- **Docstring wave**: every tool now carries `## Return Format` + `## Examples`; signatures use `Annotated[..., Field(...)]` (agentic `ctx` untouched).
- Removed 11 tracked `.bak` dross files; deduped ruff `ignore` list.
- Live-proven: `uvicorn handbrake_mcp.server:app` → `/health` 200 (17 tools), `/api/capabilities` 200.

### Notes
- Docker stack still maps host port 8000 (container-internal convention; not the live path — native Windows on 10874/10875 is). `manifest.json`/`glama.json` remain git-ignored via the `*.json` line (pre-existing) — on-disk fixes are local-only until that ignore is narrowed.

## [Unreleased] — 2026-10-22 (assfix)

### Fixed (assfix handbrake-mcp, SOTA Score 14/100 → in progress)
- **CRITICAL CORS wildcard**: `allow_origins` no longer contains `"*"`; explicit localhost/goliath/tauri origins + unconditional LAN/Tauri `allow_origin_regex` (`src/handbrake_mcp/server.py`).
- **CRITICAL MCPB `${PWD}`**: `manifest.json` + `mcpb/manifest.json` `PYTHONPATH` now `${__dirname}` (Claude Desktop does not expand `${PWD}`); manifests bumped to 1.1.1 to match pyproject.
- **HIGH silent swallows**: removed `S110`/`S112` from ruff `ignore`; fixed 3 real `except: pass` sites (bridge proxy, nvidia-smi probe, disk-space check) to log warnings.
- **HIGH lifespan**: FastAPI app now composes `mcp_app.lifespan` (session manager starts for real clients, BUG-038 class).
- **HIGH shutdown**: new `handbrake_shutdown` MCP tool + `POST /api/shutdown` (200 now, exit ~500 ms later) for the fleet launcher.
- **HIGH justfile gaps**: added `serve`, `test`, `fmt`, `mcpb-pack` recipes.
- **HIGH pyright source errors**: widened `transcode_video options` type, `batch_transcode jobs` typing with safe casts, `os.sys.platform` → `sys.platform`, `get_provider_status` return `dict[str, Any]`.
- **MEDIUM gates**: added `T20` to ruff select; added `pytest-cov` to `dependency-groups dev` (collect works, 9 tests); added `.pre-commit-config.yaml` + `scripts/pre-commit-biome.ps1`; `.gitignore` now covers `node_modules/`, `*.mcpb`, `reports/`, `*.bak.*`.

### Known remaining (deferred, still OPEN)
- 7 pytest failures are environmental (Goliath RAM ~87% trips the 85% resource gate; HandBrakeCLI not installed → integration tests cannot run).
- Runt sole domain skill (`SUGGESTED: skillbuild handbrake-mcp`), docstring `## Return Format`/`## Examples` + `Annotated` wave, bun migration, Prefab cards, session-context channels, launcher unification.

## [Unreleased] — 2026-06-14

### Added
- Tauri native wrapper (native/ directory) with bundle.resources + std::process::Command
- CUA-NSIS: just cua-nsis-test recipe, scripts/cua-smoke.py, scripts/cua-nsis-config.json
- Tauri CORS: tauri://localhost origins for WebView API access
- NSIS installer at dist/ and native/target/release/bundle/nsis/

### Changed
- Frontend API calls use absolute http://127.0.0.1:{port} URLs in production build
- CORS middleware includes allow_origin_regex for tauri.localhost
# Changelog

All notable changes to this project will be documented in this file.

## [1.1.1] - 2026-04-09

### Added
- **SOTA Industrial Dashboard**: Finalized the `web_sota` frontend with premium aesthetics and hardening.
- **FastAPI REST Bridge**: Implemented a robust `/api/tools` discovery layer and enabled HTTP mode by default.
- **Agentic Workflow**: Registered high-level orchestration tools for automated transcoding sequences.
- **Documentation Hub**: Created `docs/index.md` as a unified entry point for industrial standards.

### Fixed
- **Tool Discovery**: Resolved 500/404 errors in tool registration via `FastMCP.to_mcp_tool()`.
- **Runtime Stability**: Implemented defensive null-safety in the React dashboard to prevent UI crashes.
- **Networking**: Standardized on IPv4 loopback (127.0.0.1) for reliable cross-service communication.

### Changed
- **Branding**: Updated repository to SOTA v13.1 Industrial Stable status.
- **Build Process**: Resolved TypeScript linting errors blocking production builds.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.0.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.1.0] - 2026-04-09

### Added
- **Industrial Dashboard (v13.1)**: New React-based control plane in `web_sota` optimized for Stability and Telemetry.
- **FastAPI Mount Pattern**: Backend now uses regulated FastAPI mounting for FastMCP REST bridge compatibility.
- **127.0.0.1 Networking Standard**: Codified IPv4 loopback requirement for all cross-service communication to bypass Windows IPv6 resolution issues.

### Fixed
- **Frontend "Red Screen" Crash**: Fixed JavaScript hoisting/initialization error in `logger-panel.tsx` where telemetry polling preceded variable initialization.
- **IPv6 Connectivity Loop**: Resolved connectivity failures where `localhost` resolution to `::1` caused requests to bypass the IPv4-bound backend.
- **Build Breakage**: Removed unmanaged `framer-motion` dependency and resolved `APPS_CATALOG` naming mismatches in the frontend.
- **TypeScript Compliance**: Resolved multiple implicit `any` errors and schema-interface mismatches.

### Changed
- Dashboard layout aligned with **OSC MCP "Gold Standard"** for industrial-grade reliability.
- Updated `README.md` and `PLAN.md` to reflect SOTA v13.1 status.

---

## [1.0.0] - 2025-09-23

### Added
- Initial release of HandBrake MCP Server.
- Core transcoding tools and job management.
- Enterprise CI/CD pipeline and professional documentation system.
