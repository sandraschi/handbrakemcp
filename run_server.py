"""PyInstaller entry point: HTTP sidecar for the Tauri shell, stdio for AI clients.

MCP_PORT (or PORT) set -> HTTP on that port (the Tauri shell sets it);
otherwise stdio.
"""

import os
import sys

if not getattr(sys, "frozen", False):
    # Dev run from the repo root; the frozen build already has the package.
    sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "src"))

# Eager imports for the frozen build (TAURI_PRODUCTION_PITFALLS.md section E).
import _datetime  # noqa: E402, F401
import _strptime  # noqa: E402, F401

import mcp.types  # noqa: E402, F401

port = os.environ.get("MCP_PORT") or os.environ.get("PORT")
if port:
    # BUG-108: console=False leaves sys.stdout/stderr as None and uvicorn's
    # logging setup crashes on them. Only in HTTP mode: stdio needs the pipes.
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")  # noqa: SIM115
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")  # noqa: SIM115
    host = os.environ.get("MCP_HOST", "127.0.0.1")
    # Replace PyInstaller's frozen argv so argparse in run() sees only these.
    sys.argv = ["run_server.py", "--http", "--host", host, "--port", str(port)]
else:
    sys.argv = ["run_server.py", "--stdio"]

from handbrake_mcp.server import run  # noqa: E402

run()
