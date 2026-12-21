"""``python -m handbrake_mcp``: stdio by default; HTTP when MCP_PORT/PORT is set or --http is passed."""

from handbrake_mcp.server import run

if __name__ == "__main__":
    run()
