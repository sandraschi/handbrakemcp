# Development

Build, test and release commands for handbrake-mcp. End-user install steps are in
[INSTALL.md](../INSTALL.md) and the README's Download section.

## From source

```powershell
git clone https://github.com/sandraschi/handbrake-mcp
cd handbrake-mcp
just
```

This opens an interactive dashboard showing all available commands. Run `just bootstrap`
to install dependencies, then `just serve` or `just dev` to start.

## Gates

```powershell
uv run ruff check src tests
uv run ruff format --check src tests
uv run pytest -q
```

Web app (`web_sota/`):

```powershell
$env:PATH = "C:\Users\sandr\.bun\bin;$env:PATH"
bunx tsc -b --noEmit
bunx biome ci .
```

## Recipes (`just`)

| Recipe | What it does |
|---|---|
| `just bootstrap` | Install dependencies |
| `just serve` | Run the server |
| `just test` | Run the test suite |
| `just lint` / `just fix` / `just fmt` | Lint, autofix, format |
| `just mcpb-pack` | Build the Claude Desktop bundle (fleet pack script) |
| `just build-native` | Build the Windows installer (frontend, PyInstaller backend, Tauri NSIS) |
| `just cua-nsis-test` | Install, launch, click through and uninstall the built installer |
| `just check-sec` / `just audit-deps` | Security and dependency audits |

## Versions

`src/handbrake_mcp/__init__.py` `__version__` is the source. Keep these equal to it:
`pyproject.toml`, `manifest.json`, `mcpb/manifest.json`, `mcpb/pyproject.toml`,
`native/tauri.conf.json`, `native/Cargo.toml`.

## Ports

| Port | Use |
|---|---|
| 10874 | Dashboard (Vite dev server) |
| 10875 | Dev backend (FastAPI + MCP HTTP `/mcp`) |
| 11274 | Installed desktop app backend (`handbrake-mcp-native` in WEBAPP_PORTS.md) |

The installed app must never use 10875: it would kill or be shadowed by a dev backend.
`native/build.ps1` checks that `backend.rs`, the CSP and the baked `VITE_API_BASE` agree.

## Release

1. Versions synced, gates green, tree clean.
2. `just mcpb-pack` -> `dist/handbrake-mcp-v{ver}.mcpb`, `dist/handbrake-mcp.mcpb`, `dist/install.ps1`.
3. `just build-native` -> `dist/handbrake-mcp-{ver}-setup.exe`. Read
   `mcp-central-docs/standards/TAURI_PRODUCTION_PITFALLS.md` first, then record the build in
   [BUILD_LOG.md](../BUILD_LOG.md).
4. `just cua-nsis-test` on that exact installer (writes `cua-reports/cua-result.json`).
5. `SHA256SUMS.txt` over the assets; `check-release-gate.ps1 -Repo . -Local -Version {ver}`.
6. Tag `v{ver}`, push, `gh release create` with the setup exe, both `.mcpb` names,
   `install.ps1` and `SHA256SUMS.txt`.
