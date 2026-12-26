# BUILD_LOG.md - handbrake-mcp NSIS Build Records

## Build 2026-12-26 (v1.3.0)

**Status:** Built and smoke-tested. Artifacts: `dist/handbrake-mcp-1.3.0-setup.exe`
(29.6 MB, sha256 prefix `e74e02dd7f4e`), `dist/handbrake-mcp-1.3.0.mcpb` (92 KB),
`dist/install.ps1`. Adds ffmpeg tools, the Edit page and the new overview.

### Pre-build audit (A-J)
`native/src`, `run_server.py`, hooks and CSP unchanged since 1.2.0. Gap found: with
`console=False` every HandBrakeCLI, ffmpeg and nvidia-smi call opened its own console
window. They now start with `CREATE_NO_WINDOW` (`core/config.py` `NO_WINDOW`).
Known deviation from F: `backend.rs` still looks for a flat backend exe before
`resources/`. No released installer ever put one there; reverse the order at the next
change to `native/src`.

### Failures and fixes
1. CUA run 1: `Install NSIS` failed with WinError 2. Pass `--installer` a full Windows path.
2. CUA run 2: 11/12, blank window on the Edit page. The Status page cached `{jobs: [...]}`
   under the query key where Edit and Overview expect a list, so visiting Status first
   crashed them. Status now uses the shared `fetchJobs`. All 90 page-to-page routes
   checked in the browser, then rebuilt.
3. `.mcpb` pack: refused `.bak` files in `mcpb/`; then the clean launch failed under
   PowerShell 7.6 because the packer set `MCP_PORT` to an empty string instead of
   removing it (fixed in the shared packer).
4. Installer size back from 36.7 to 29.6 MB: Pillow and the other CUA-only packages are
   in the spec `excludes` now.

### Verification
- `.mcpb`, clean unpack, no repo venv: `STDIO OK handbrake-mcp 1.3.0, 18 tools`.
- Frozen backend: `/health` ok, `handbrake-expert` skill present, stdio `1.3.0, 19 tools`.
- CUA v18 on the shipped installer: 12/12, 10 pages, 225 backend requests, clean
  uninstall. A window watcher saw no console window while the app ran.

## Build 2026-12-21 (v1.2.1)

**Status:** Built and smoke-tested. Artifacts: `dist/handbrake-mcp-1.2.1-setup.exe`
(36.7 MB, sha256 prefix `f2c489738691`), `dist/handbrake-mcp-1.2.1.mcpb` (72 KB),
`dist/install.ps1`. Patch release for the `.mcpb` startup crash (BUG-110).

### Pre-build audit
No change to `native/`, the spec, `run_server.py` or `web_sota/` since 1.2.0 except
the version, so the 1.2.0 A-J audit below still holds.

### Failures and fixes
1. CUA runs 1 and 2: 11/12, `No window found for nav click-through` (run 2 also missed
   the window in phase 4). A manual probe found the `HandBrake MCP` Tauri window within
   5 s every time, so it was the lookup timing, not the app. `cua_find_window` swallowed
   its exceptions; it now logs why it gave up. Run 3: 12/12.

### Verification
- `.mcpb`: pack step 10b (clean unpack, no repo venv, as Claude Desktop runs it):
  `STDIO OK handbrake-mcp 1.2.1, 16 tools`.
- Frozen backend: `/health` ok, `handbrake-expert` skill present, stdio `1.2.1, 17 tools`.
- CUA v18 on the shipped installer: 12/12, 9 pages, 31 backend requests, clean uninstall.

### Open
- Installer grew 29.6 -> 36.7 MB: PyInstaller now collects Pillow (pulled in by the
  CUA dev dependencies added for 1.2.0; the server never imports it). Add `PIL`,
  `pywinauto`, `pytesseract`, `comtypes` to the spec `excludes` at the next build and
  re-run CUA.

## Build 2026-12-21 (v1.2.0)

**Status:** Built and smoke-tested. Artifacts: `dist/handbrake-mcp-1.2.0-setup.exe`
(29.6 MB, sha256 `83fc0b8ab12a9698fdfb7bb4611ec2e9f4cfe5e62c2e001787f056a7bd115a89`),
`dist/handbrake-mcp-v1.2.0.mcpb` / `handbrake-mcp.mcpb` (72 KB), `dist/install.ps1`.
First installer since 0.1.0 (2026-08-26).

### Pre-build audit (TAURI_PRODUCTION_PITFALLS A-J) - gaps fixed
- A: the installed app spawned its backend on the dev port 10875. Now 11274
  (WEBAPP_PORTS `handbrake-mcp-native`); build.ps1 checks backend.rs, the CSP and the
  baked `VITE_API_BASE` agree.
- B: `csp: null`; explicit CSP with `connect-src` 11274. FleetCard used a relative
  `/api` fetch.
- D: `run_server.py` put `src/` on `sys.path` even when frozen; added eager
  `_datetime` / `_strptime` / `mcp.types` and the BUG-108 devnull guard.
- E: the spec did not ship `skills/` (chat, `skill://` and `advanced_help` would have
  been empty); the skill now lives in the package. Fleet hiddenimports added.
- F: `free_port` killed `handbrake-mcp-native` (the app itself) and any PID on the
  port; now only the backend image. Backend output went to null, now to
  `backend-spawn.log`.
- G: backend killed and reaped on `ExitRequested` as well as `Exit`.
- H: frozen smoke was "alive for 5 s"; now `/health`, `/api/skills` (skill must be
  present) and a stdio handshake. BUG-104 tree kill. Output renamed to the contract name.
- I: hooks use `nsis_tauri_utils::KillProcessCurrentUser`.
- `native/tauri.conf.json` and `native/capabilities/` were never in git (a `*.json`
  ignore rule): a clean clone could not build the installer. Un-ignored and committed.

### Failures during the build and their fixes
1. `just build-native` failed before doing anything: the justfile redefined
   `mcpb-pack`, which the imported `fleet.just` already defines, so no recipe parsed.
   Removed the duplicate.
2. First CUA run: 10/12, `pywinauto` was not in the venv, so every GUI phase was
   skipped and the backend-receipt check saw 0 pages. Added `pywinauto`,
   `pytesseract`, `pillow` as dev dependencies.

### Verification
- Frozen backend: `/health` ok, `/api/skills` lists `handbrake-expert`, stdio handshake
  `HandBrake MCP 1.2.0, 17 tools`.
- CUA smoke v18 on the exact installer: 12/12 phases, pywinauto ran, 9 pages clicked
  (Overview, Tools, Status, Transcode, Chat, Help, Fleet Navigation, Settings,
  Logging), backend received 31 requests during the click-through, diagnostics report
  1.2.0 with 17 tools, clean uninstall. Result in `cua-reports/cua-result.json`.
- `.mcpb`: fleet pack checks (import isolation, AST, pollution, launch) pass; from a
  clean unpacked copy `uv run` builds the env and the stdio handshake returns
  `handbrake-mcp 1.2.0, 16 tools`.
- PyInstaller warnings (not failures): `key_value.aio.stores.vault` submodules skipped
  (optional extra), `tzdata` and `pycparser` tables not found.

### Not covered
- HandBrakeCLI on this machine is 1.11.2 (winget has no 1.12 CLI yet), so the 1.12
  filters were tested only through option validation, not a real 1.12 encode.
- The installer is not code-signed.
