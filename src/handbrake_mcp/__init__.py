"""HandBrake MCP Server: video transcoding through HandBrakeCLI over MCP."""

# Single source of the server version: pyproject.toml, manifest.json,
# mcpb/manifest.json and native/ must match (tests/test_version.py checks).
__version__ = "1.2.1"
__all__ = ["__version__"]
