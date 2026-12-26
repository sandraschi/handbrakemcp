"""Help and tool discovery for the HandBrake MCP server.

Everything here is derived from two sources of truth, so help cannot drift
from the code again:

- the live tool list (``await mcp.list_tools()``: names, descriptions,
  parameters, annotations, docstrings), and
- the bundled skill ``handbrake_mcp/skills/handbrake-expert/SKILL.md`` for the guides
  (workflows, filters, troubleshooting).

The previous version read a ``@tool_documentation`` registry that no tool
populated, so every help tool reported "0 tools" and "not found".
"""

from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import Field

_mcp_instance = None
_pending_tools: list = []

# Display grouping. Tools not listed here still appear, under "other".
CATEGORIES: dict[str, list[str]] = {
    "transcoding": ["transcode_video", "batch_transcode"],
    "inspection": ["scan_media", "ffmpeg_probe", "get_presets"],
    "editing": ["ffmpeg_ops"],
    "jobs": ["get_job_status", "cancel_job"],
    "status": ["get_provider_status", "system_status", "show_status_card"],
    "agentic": ["handbrake_agentic_workflow", "handbrake_optimize_library"],
    "help": ["help", "multilevel_help", "advanced_help", "tool_categories", "search_tools"],
    "server": ["handbrake_shutdown"],
}

# advanced_help guide kind -> SKILL.md "## " section titles (prefix match).
GUIDES: dict[str, list[str]] = {
    "overview": ["Agent routing", "`options`"],
    "examples": ["Workflows", "ffmpeg edits"],
    "troubleshooting": ["Errors and recovery", "Troubleshooting"],
    "performance": ["Human guidance", "HandBrake 1.12 filters"],
}


def set_mcp_instance(mcp_instance):
    """Set the MCP instance for decorator-based tool registration."""
    global _mcp_instance
    _mcp_instance = mcp_instance


def _get_mcp_instance():
    if _mcp_instance is None:
        raise RuntimeError("MCP instance not set. Call set_mcp_instance() first.")
    return _mcp_instance


def tool(*args, **kwargs):
    """Defer registration until the MCP instance is set."""

    def decorator(func):
        _pending_tools.append((func, args, kwargs))
        return func

    return decorator


def register_pending_tools():
    """Register all pending tools with the MCP instance."""
    mcp = _get_mcp_instance()
    for func, args, kwargs in _pending_tools:
        globals()[func.__name__] = mcp.tool(*args, **kwargs)(func)


# ---------------------------------------------------------------- helpers


async def _tools() -> dict[str, Any]:
    return {t.name: t for t in await _get_mcp_instance().list_tools()}


def _category_of(name: str) -> str:
    for cat, names in CATEGORIES.items():
        if name in names:
            return cat
    return "other"


def _params(t: Any) -> list[tuple[str, str, bool, str]]:
    """(name, type, required, description) from the tool's JSON schema."""
    schema = getattr(t, "parameters", None) or {}
    required = set(schema.get("required", []))
    out = []
    for pname, p in (schema.get("properties") or {}).items():
        ptype = p.get("type") or "/".join(x.get("type", "?") for x in p.get("anyOf", [])) or "any"
        out.append((pname, ptype, pname in required, p.get("description", "")))
    return out


def _docstring(t: Any) -> str:
    fn = getattr(t, "fn", None)
    return (getattr(fn, "__doc__", None) or "").strip()


def _signature(t: Any) -> str:
    parts = [p if req else f"{p}?" for p, _, req, _ in _params(t)]
    return f"{t.name}({', '.join(parts)})"


def _skill_sections(titles: list[str]) -> str:
    from handbrake_mcp.chat_routes import list_skills

    skills = list_skills()
    if not skills:
        return "(skill not bundled with this build)"
    text = skills[0]["content"]
    chunks = re.split(r"(?m)^## ", text)
    picked = [f"## {c.rstrip()}" for c in chunks[1:] if any(c.startswith(t) for t in titles)]
    return "\n\n".join(picked) or "(no matching section)"


# ---------------------------------------------------------------- tools


@tool(
    name="help",
    description="Help for one tool: signature, parameters, behaviour hints and full docstring",
    tags={"help", "documentation", "information"},
    annotations={"readOnlyHint": True, "openWorldHint": False},
)
async def get_tool_help(
    tool_name: Annotated[
        str, Field(description="Registered tool name (see multilevel_help)", min_length=1, max_length=100)
    ],
    level: Annotated[str, Field(default="basic", description='Detail level: "basic"|"detailed"|"full"')] = "basic",
) -> str:
    """Help for one registered tool, built from its live MCP metadata.

    ## Return Format
    Markdown text. basic: signature + description; detailed: + parameters and
    hints; full: + the tool's complete docstring.

    ## Examples
    `help("scan_media")`, `help("transcode_video", "full")`.
    """
    tools = await _tools()
    t = tools.get(tool_name)
    if t is None:
        close = [n for n in tools if tool_name.lower() in n.lower() or n.lower() in tool_name.lower()]
        hint = f" Did you mean: {', '.join(close)}?" if close else ""
        return f"Tool '{tool_name}' not found.{hint} Available: {', '.join(sorted(tools))}"
    lines = [f"# {t.name}  ({_category_of(t.name)})", "", f"`{_signature(t)}`", "", t.description or ""]
    if level in ("detailed", "full"):
        params = _params(t)
        lines += ["", "## Parameters"]
        lines += [f"- `{n}` ({ty}{', required' if req else ''}): {d}" for n, ty, req, d in params] or ["- none"]
        ann = getattr(t, "annotations", None)
        if ann is not None:
            hints = {k: v for k, v in ann.model_dump(exclude_none=True).items() if k != "title"}
            if hints:
                lines += ["", "## Hints", ", ".join(f"{k}={v}" for k, v in hints.items())]
    if level == "full":
        doc = _docstring(t)
        if doc:
            lines += ["", "## Documentation", doc]
    return "\n".join(lines)


@tool(
    name="tool_categories",
    description="All registered tools grouped by category",
    tags={"help", "documentation", "categories"},
    annotations={"readOnlyHint": True, "openWorldHint": False},
)
async def get_tool_categories() -> dict[str, list[str]]:
    """Registered tools grouped by category; unknown tools fall under "other".

    ## Return Format
    `{category: [tool_name, ...]}`, only categories that have tools.

    ## Examples
    `tool_categories()` -> `{"transcoding": ["batch_transcode", "transcode_video"], ...}`.
    """
    grouped: dict[str, list[str]] = {}
    for name in sorted(await _tools()):
        grouped.setdefault(_category_of(name), []).append(name)
    return grouped


async def get_tools_by_category(category: str) -> list[str]:
    """Tool names in one category (empty when unknown)."""
    return (await get_tool_categories()).get(category, [])


@tool(
    name="search_tools",
    description="Search tools by name, description, category or parameter",
    tags={"help", "documentation", "search", "discovery"},
    annotations={"readOnlyHint": True, "openWorldHint": False},
)
async def search_tools(
    query: Annotated[
        str, Field(description="Keyword matched against names, descriptions, categories", min_length=1, max_length=200)
    ],
) -> list[str]:
    """Tool names whose name, description, category, tags or parameters contain every query word.

    ## Return Format
    `list[str]` of tool names, best matches (name hits) first.

    ## Examples
    `search_tools("hdr")` -> `["scan_media", ...]`; `search_tools("job")`.
    """
    words = [w for w in query.lower().split() if w]
    hits: list[tuple[int, str]] = []
    for name, t in (await _tools()).items():
        hay = " ".join(
            [name, t.description or "", _category_of(name), " ".join(getattr(t, "tags", None) or [])]
            + [f"{p} {d}" for p, _, _, d in _params(t)]
            + [_docstring(t)]
        ).lower()
        if all(w in hay for w in words):
            description = (t.description or "").lower()
            rank = 0 if any(w in name.lower() for w in words) else 1 if any(w in description for w in words) else 2
            hits.append((rank, name))
    return [n for _, n in sorted(hits)]


@tool(
    name="multilevel_help",
    description="Overview of every tool: basic, detailed, full, or categories",
    tags={"help", "documentation", "information", "categories"},
    annotations={"readOnlyHint": True, "openWorldHint": False},
)
async def get_multilevel_help(
    level: Annotated[
        str, Field(default="basic", description='Help depth: "basic"|"detailed"|"full"|"categories"')
    ] = "basic",
    filter_by: Annotated[str | None, Field(default=None, description="Optional category/tool substring filter")] = None,
) -> str:
    """System-wide help from the live tool list.

    ## Return Format
    Markdown. basic: one line per tool by category; detailed: + signatures;
    full: help(tool, "detailed") for each tool; categories: category -> tools.

    ## Examples
    `multilevel_help()`, `multilevel_help("detailed", filter_by="transcod")`.
    """
    from handbrake_mcp import __version__

    tools = await _tools()
    grouped = await get_tool_categories()
    if filter_by:
        f = filter_by.lower()
        grouped = {
            c: [n for n in names if f in c.lower() or f in n.lower()]
            for c, names in grouped.items()
            if any(f in c.lower() or f in n.lower() for n in names)
        }
    total = sum(len(v) for v in grouped.values())
    lines = [f"# HandBrake MCP {__version__}: {total} tools", ""]
    if level == "categories":
        lines += [f"- **{c}**: {', '.join(n)}" for c, n in grouped.items()]
        return "\n".join(lines)
    if level == "full":
        for names in grouped.values():
            for n in names:
                lines += [await get_tool_help(n, "detailed"), ""]
        return "\n".join(lines)
    for cat, names in grouped.items():
        lines += [f"## {cat}"]
        for n in names:
            t = tools[n]
            lines.append(
                f"- `{_signature(t)}`: {t.description}" if level == "detailed" else f"- `{n}`: {t.description}"
            )
        lines.append("")
    lines += [
        "Start with `scan_media(input_path)` on an unknown source, then `transcode_video`.",
        'More: `help("<tool>", "full")`, `advanced_help("examples")`, resource `skill://handbrake-expert/SKILL.md`.',
    ]
    return "\n".join(lines)


@tool(
    name="advanced_help",
    description="Guides from the bundled skill: overview, examples, troubleshooting, performance",
    tags={"help", "documentation", "advanced", "troubleshooting"},
    annotations={"readOnlyHint": True, "openWorldHint": False},
)
async def get_advanced_help(
    tool_name: Annotated[str | None, Field(default=None, description="Tool to focus on; None = system-wide")] = None,
    help_type: Annotated[
        str, Field(default="overview", description='Guide kind: "overview"|"examples"|"troubleshooting"|"performance"')
    ] = "overview",
) -> str:
    """Guides taken from handbrake_mcp/skills/handbrake-expert/SKILL.md (one source for chat, MCP and docs).

    ## Return Format
    Markdown: the matching skill sections; with tool_name, that tool's full help first.

    ## Examples
    `advanced_help(help_type="examples")`, `advanced_help("transcode_video", "troubleshooting")`.

    Notes:
     - overview: routing and the options rules; examples: workflows;
       troubleshooting: errors and recovery; performance: codecs and 1.12 filters.
    """
    if help_type not in GUIDES:
        return f"Unknown help_type '{help_type}'. Use one of: {', '.join(GUIDES)}"
    parts = []
    if tool_name:
        parts.append(await get_tool_help(tool_name, "full"))
    parts.append(_skill_sections(GUIDES[help_type]))
    return "\n\n---\n\n".join(parts)
