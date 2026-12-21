"""Help tools are derived from the live tool list, so they must cover every registered tool."""

from fastmcp import Client

from handbrake_mcp import __version__
from handbrake_mcp.stdio_main import mcp


async def _call(client, name, args=None):
    r = await client.call_tool(name, args or {})
    return r.structured_content.get("result", r.structured_content) if r.structured_content else r.content[0].text


async def test_categories_cover_every_registered_tool():
    async with Client(mcp) as c:
        registered = {t.name for t in await c.list_tools()}
        cats = await _call(c, "tool_categories")
        listed = {n for names in cats.values() for n in names}
        assert listed == registered
        assert "other" not in cats, f"uncategorised tools: {cats.get('other')}"


async def test_help_for_every_tool_and_unknown():
    async with Client(mcp) as c:
        for t in await c.list_tools():
            text = await _call(c, "help", {"tool_name": t.name, "level": "full"})
            assert text.startswith(f"# {t.name}"), t.name
        text = await _call(c, "help", {"tool_name": "scan"})
        assert "not found" in text and "scan_media" in text


async def test_multilevel_and_status_report_real_counts_and_version():
    async with Client(mcp) as c:
        n = len(await c.list_tools())
        text = await _call(c, "multilevel_help")
        assert text.startswith(f"# HandBrake MCP {__version__}: {n} tools")
        status = await _call(c, "system_status")
        assert f"# HandBrake MCP {__version__}" in status and f"## Tools ({n})" in status


async def test_search_and_guides():
    async with Client(mcp) as c:
        assert (await _call(c, "search_tools", {"query": "hdr"}))[0] == "scan_media"
        examples = await _call(c, "advanced_help", {"help_type": "examples"})
        assert "## Workflows" in examples and "scan_media" in examples
        assert "Unknown help_type" in await _call(c, "advanced_help", {"help_type": "nope"})
