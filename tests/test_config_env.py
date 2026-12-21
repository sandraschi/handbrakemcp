"""Settings must load from the env the .mcpb manifest passes (user_config defaults, empty strings)."""

import json
from pathlib import Path

import pytest

from handbrake_mcp.core.config import Settings

MANIFEST = Path(__file__).resolve().parents[1] / "mcpb" / "manifest.json"


def _manifest_env() -> dict[str, str]:
    """mcp_config.env with ${user_config.x} expanded the way Claude Desktop does (default or empty)."""
    m = json.loads(MANIFEST.read_text(encoding="utf-8"))
    out = {}
    for key, val in m["server"]["mcp_config"]["env"].items():
        if val.startswith("${user_config."):
            name = val[len("${user_config.") : -1]
            default = m["user_config"].get(name, {}).get("default")
            val = "" if default is None else str(default).lower() if isinstance(default, bool) else str(default)
        if "${" not in val:
            out[key] = val
    return out


def test_settings_load_from_manifest_env(monkeypatch):
    for k, v in _manifest_env().items():
        monkeypatch.setenv(k, v)
    s = Settings(_env_file=None)
    assert s.file_patterns == ["*.mp4", "*.mkv", "*.avi", "*.mov", "*.m4v"]
    assert s.watch_folders == []
    assert s.email_recipients == []


@pytest.mark.parametrize(
    ("raw", "expected"),
    [("a@x.org, b@y.org", ["a@x.org", "b@y.org"]), ('["a@x.org"]', ["a@x.org"]), ("", [])],
)
def test_list_fields_accept_comma_json_and_empty(monkeypatch, raw, expected):
    monkeypatch.setenv("EMAIL_RECIPIENTS", raw)
    assert Settings(_env_file=None).email_recipients == expected
