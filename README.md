# HandBrake MCP Server

<p align="center">
  <a href="https://github.com/casey/just"><img src="https://img.shields.io/badge/just-ready_to_go-7c5cfc?style=flat-square&logo=just&logoColor=white" alt="Just"></a>
  <a href="https://github.com/astral-sh/ruff"><img src="https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json" alt="Ruff"></a>
  <a href="https://python.org"><img src="https://img.shields.io/badge/Python-3.13+-3776AB?style=flat-square&logo=python&logoColor=white" alt="Python"></a>
  <a href="https://github.com/PrefectHQ/fastmcp"><img src="https://img.shields.io/badge/FastMCP-3.2-7c5cfc?style=flat-square" alt="FastMCP"></a>
</p>


> 📖 **[Installation Guide](INSTALL.md)** — quick start, manual setup, and troubleshooting
>
> 🆕 **First time? Start with [Onboarding](docs/ONBOARDING.md)** — install HandBrakeCLI (the transcoding engine, ~15 MB) before expecting live encodes.

[![CI/CD Pipeline](https://github.com/sandraschi/handbrake-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/sandraschi/handbrake-mcp/actions/workflows/ci.yml)
[![Docker](https://img.shields.io/badge/Docker-Supported-blue)](https://www.docker.com/)
[![Kubernetes](https://img.shields.io/badge/Kubernetes-Ready-blue)](https://kubernetes.io/)
[![Security](https://img.shields.io/badge/Security-Enabled-red)](SECURITY.md)
[![Community](https://img.shields.io/badge/Community-Active-blueviolet)](https://github.com/sandraschi/handbrake-mcp/discussions)

A **production-ready**, **FastMCP 3.4-compliant** server for professional video transcoding using HandBrakeCLI. Features an **Industrial SOTA Dashboard (v13.1)**, enterprise-grade CI/CD, and robust 127.0.0.1 networking for maximum stability.

## Download (1.3.0)

From [Releases](https://github.com/sandraschi/handbrakemcp/releases/latest):

- **Windows desktop app**: `handbrake-mcp-1.3.0-setup.exe`. Dashboard, chat and the MCP
  backend in one per-user install. The installer is **not code-signed**: Windows
  SmartScreen shows a warning, choose *More info* > *Run anyway*. The installed app
  serves on `127.0.0.1:11274`, so it runs beside a dev checkout on 10875.
- **Claude Desktop (Windows) extension**, Claude Desktop only:
  ```powershell
  irm https://github.com/sandraschi/handbrakemcp/releases/latest/download/install.ps1 | iex
  ```
  or open `handbrake-mcp-1.3.0.mcpb`. Quit Claude Desktop from the tray and restart it afterwards.
- **Any other MCP client** (Cursor, VS Code, Claude Code): see
  [Claude Desktop Integration](#3-claude-desktop-integration) for the `uv` stdio config.

Every option needs **HandBrakeCLI**, which is a separate install from the HandBrake GUI
(see [Installing HandBrakeCLI](#installing-handbrakecli)).

### ffmpeg edits

HandBrake changes how a video is encoded. `ffmpeg_ops` does the jobs around it, most of
them in seconds and without quality loss: trim, join, change container (MKV to MP4),
extract or even out audio, extract or add subtitles, still image, contact sheet, GIF.
`ffmpeg_probe` shows what is in any media file. In the dashboard, use the **Edit** page.

ffmpeg is a separate, optional install:

```powershell
winget install -e --id Gyan.FFmpeg
```

On macOS `brew install ffmpeg`, on Debian/Ubuntu `sudo apt install ffmpeg`. If it is not
on PATH, set `FFMPEG_PATH`.

### HandBrake 1.12

HandBrake 1.12.0 (2026-12-20) fixes a set of memory-safety bugs and adds filters. This
server knows the 1.12 option set:

- New filters `bm3d` (denoise), `deband`, and audio filters such as `loudnorm` and
  `acompressor`, passed through `transcode_video(options=...)`.
- `--no-stdin` is passed automatically on 1.12, so an encode never waits on keyboard input.
- With an older CLI, 1.12-only options are rejected with a clear message instead of
  failing mid-encode. `system_status` and `get_provider_status` show the CLI version.

**The GUI and the CLI update separately.** Upgrading the HandBrake app does not upgrade
`HandBrakeCLI`. When the winget package `HandBrake.HandBrake.CLI` reaches 1.12, run
`winget upgrade HandBrake.HandBrake.CLI`. Until then, everything except the 1.12 filters works on 1.11.

### What's new in 1.3.0

- `ffmpeg_ops` and `ffmpeg_probe`: ten ffmpeg jobs around the encode, most of them without
  re-encoding. See [ffmpeg edits](#ffmpeg-edits).
- Dashboard: an **Edit** page, a new overview that starts from a file you choose, a job list
  with cancel buttons, and a layout that works on a phone.
- The two agentic tools work again, and the installed app no longer opens console windows.

### What's new in 1.2.1

- The Claude Desktop extension starts again: 1.2.0's `.mcpb` crashed at startup on its
  own default settings. If you installed the 1.2.0 extension, install 1.2.1 over it.

### What's new in 1.2.0

- `scan_media`: reads codec, resolution, frame rate, HDR (HDR10/HLG), audio and subtitle
  tracks before you choose settings.
- `options` are checked against the real HandBrakeCLI option list. Wrong or invented
  names fail before the encode starts, with a hint (for example `use-nvenc` points to the
  `nvenc_*` encoders).
- Help tools now cover every tool: `help`, `multilevel_help`, `search_tools`,
  `tool_categories`, `advanced_help` and `system_status` read the live tool list and the
  bundled skill.
- Chat page in the dashboard, backed by a local Ollama model and the `handbrake-expert` skill.
- Fixes: progress reporting, the `.mcpb` bundle now brings its own dependencies, and the
  desktop app no longer collides with a dev backend. See [CHANGELOG.md](CHANGELOG.md).

## Quick Start

Use the [Download](#download-130) above. To run from source instead (the `just`
dashboard, `just bootstrap`, `just serve`), see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md#from-source).

### Manual Setup

If you don't have `just` installed:

##  Features

###  **Core Video Processing**
- ** Professional Transcoding**: Convert between all major video formats (MP4, MKV, AVI, MOV, M4V, etc.)
- ** Batch Processing**: Process multiple files simultaneously with intelligent queue management
- ** Watch Folders**: Automatic processing of new video files with configurable patterns
- ** Real-time Progress**: Live job status updates with detailed progress tracking
- ** Quality Presets**: 50+ optimized HandBrake presets for different use cases
- ** Custom Options**: Fine-tune encoding with advanced HandBrake CLI parameters

###  **Enterprise Infrastructure**
- ** CI/CD Pipeline**: Automated testing, building, and deployment across multiple platforms
- ** Real CLI Integration Testing**: Comprehensive testing with actual HandBrakeCLI calls
- ** Docker Support**: Multi-stage builds with security scanning and monitoring
- ** Kubernetes Ready**: Complete deployment manifests for scalable production use
- ** Monitoring**: Prometheus metrics, Grafana dashboards, and health checks
- ** Security**: Vulnerability scanning, SBOM generation, and security  practices
- ** Professional Documentation**: MkDocs with GitHub Pages deployment and versioned docs
- ** Automated Releases**: Changelog generation, release validation, and community notifications

###  **Advanced Documentation System**
- ** Multiline Decorators**: Self-documenting tools with comprehensive metadata
- ** Multilevel Help**: Basic, detailed, and full documentation levels
- ** Advanced Help**: Troubleshooting, examples, and performance optimization guides
- ** Tool Search**: Find tools by name, description, or category
- ** System Status**: Real-time system health and resource monitoring

###  **MCP Tool Surface (FastMCP 3.4)**
- ** 7 Core Tools**: `transcode_video`, `batch_transcode`, `get_job_status`, `cancel_job`, `get_presets`, `scan_media`, `get_provider_status`
- ** 2 ffmpeg Tools**: `ffmpeg_ops` (ten operations), `ffmpeg_probe`
- ** 5 Help Tools**: `help`, `multilevel_help`, `advanced_help`, `tool_categories`, `search_tools`
- ** 2 Status Tools**: `system_status`, `show_status_card` (Prefab card)
- ** 2 Agentic Tools**: `handbrake_agentic_workflow`, `handbrake_optimize_library` (need a client that supports sampling)
- ** Skill**: `skill://handbrake-expert/SKILL.md`, the routing and options guide the help tools and chat use
- ** Rich Documentation**: Every tool includes detailed descriptions, examples, and usage notes
- ** Cross-references**: Related tools and workflows for enhanced discoverability

###  **Modern GitHub Features**
- ** GitHub Discussions**: Community Q&A and feature discussions
- ** GitHub Wiki**: Comprehensive documentation and troubleshooting guides
- ** Issue/PR Templates**: Professional bug reports and feature requests
- ** Community Health**: Automated stale issue management and metrics
- ** Security Policy**: Responsible disclosure and vulnerability reporting
- ** Contributing Guide**: Clear development and contribution guidelines
- ** Repository Profile**: Enhanced project showcase and discoverability

##  Quick Start

### Prerequisites

- **Python 3.12+** - Required for core functionality
- **HandBrakeCLI** - Professional video transcoding engine
- **(Optional) ffmpeg** - For the [ffmpeg edits](#ffmpeg-edits)
- **Git** - For cloning the repository
- **(Optional) MCPB CLI** - For packaging distribution bundles
- **(Optional) Docker** - For containerized deployment
- **(Optional) Kubernetes** - For production deployment

### Installing HandBrakeCLI

#### Windows
```powershell
# Using Windows Package Manager (recommended)
winget install HandBrake.HandBrake.CLI

# Verify installation
HandBrakeCLI --version
```

The CLI package is separate from the GUI (`HandBrake.HandBrake`) and is updated
separately: `winget upgrade HandBrake.HandBrake.CLI`.

#### macOS
```bash
# Using Homebrew
brew install handbrake

# Verify installation
HandBrakeCLI --version
```

#### Linux (Ubuntu/Debian)
```bash
# Add HandBrake PPA
sudo add-apt-repository ppa:stebbins/handbrake-releases
sudo apt update
sudo apt install handbrake-cli

# Verify installation
HandBrakeCLI --version
```

## 🚀 Installation & Setup

### 1. Prerequisites
- **Python 3.12+** - Core runtime (managed via `uv` recommended).
- **HandBrakeCLI** - Transcoding engine.
- **[uv](https://docs.astral.sh/uv/)** - Modern Python package and tool manager.

### 2. Quick Deployment
You can run the server directly without manual installation using `uvx`:
```powershell
uvx handbrake-mcp-stdio
```

### 3. Claude Desktop Integration
Add the following to your `claude_desktop_config.json`:
```json
"handbrake-mcp": {
  "command": "uv",
  "args": [
    "--directory", 
    "D:/Dev/repos/handbrake-mcp", 
    "run", 
    "handbrake-mcp-stdio"
  ]
}
```

## 📊 Industrial Dashboard (v13.1)
The project includes a premium, SOTA-compliant dashboard for real-time transcoding management.

### Starting the Dashboard
```powershell
cd web_sota
.\start.bat
```
Visit `http://127.0.0.1:10874` to access the control plane (backend on 10875).

## 📦 Packaging & Distribution
This repository is SOTA 2026 compliant and uses the officially validated `@anthropic-ai/mcpb` workflow for distribution.

Build commands (`.mcpb` bundle, NSIS installer) are in [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).

### Prerequisites
- [uv](https://docs.astral.sh/uv/) installed (RECOMMENDED)
- Python 3.12+

## 🛠️ Usage

### **Start the Server**

#### FastMCP stdio (Default for Claude)
```powershell
uv run python -m handbrake_mcp.server
```

#### FastAPI Service (For Dashboard)
```powershell
uv run python -m handbrake_mcp.server --http
```

###  **Discover Available Tools**

The server includes a comprehensive self-documentation system:

```python
# Get basic help for all tools
multilevel_help("basic")

# Get detailed help for specific tools
help("transcode_video", "detailed")

# Get comprehensive documentation
multilevel_help("full")

# Search for tools by functionality
search_tools("video")
search_tools("batch")

# Browse tools by category
tool_categories()

# Versions (server + HandBrakeCLI), tools, limits, host resources
system_status()
```

Help is built from the live tool list and the bundled `handbrake-expert` skill, so it
always matches the tools that are actually registered.

###  **Industrial Dashboard**

The server includes a premium, SOTA-v13.1 compliant dashboard in `web_sota`. To run it:

```bash
cd web_sota
npm install
npm run dev
```

> [!IMPORTANT]
> **Windows Networking**: If you encounter "Connection Refused" errors, ensure the dashboard is configured to connect to `127.0.0.1` rather than `localhost`. Modern Windows systems resolve `localhost` to IPv6 `::1`, which may bypass the backend IPv4 listeners.

###  **Core MCP Tools**

#### **Video Processing**
- **`transcode_video`** - Single file transcoding with professional quality settings
- **`batch_transcode`** - Multi-file batch processing with parallel execution

#### **Job Management**
- **`get_job_status`** - Real-time progress monitoring with detailed status
- **`cancel_job`** - Immediate job termination with resource cleanup

#### **Configuration & Discovery**
- **`get_presets`** - List all available HandBrake presets
- **`scan_media`** - Inspect a source before encoding: codec, resolution, fps, HDR, audio and subtitle tracks
- **`get_provider_status`** - Comprehensive system health and capabilities

#### **Help & Documentation**
- **`help`** - Tool-specific help at different detail levels
- **`multilevel_help`** - System-wide help (basic, detailed, full, categories)
- **`advanced_help`** - Advanced guides (examples, troubleshooting, performance)
- **`tool_categories`** - Browse tools by functional category
- **`search_tools`** - Find tools by keyword (name, description, parameters)
- **`system_status`** - Server and HandBrakeCLI versions, tools, configuration and resources
- **`show_status_card`** - The same status as a Prefab card in clients that render them

#### **Agentic (needs a client with sampling)**
- **`handbrake_agentic_workflow`** - Plan a multi-step goal, then run it with the tools above
- **`handbrake_optimize_library`** - Ask for a preset and quality strategy for a folder and device

###  **Usage Examples**

#### **Basic Video Transcoding**
```python
# Simple conversion with default settings
result = transcode_video("/videos/input.mp4", "/videos/output.mkv")

# High-quality conversion with custom preset
result = transcode_video(
    "/videos/movie.mkv",
    "/videos/movie_hq.mp4",
    preset="HQ 1080p30"
)

# Custom encoding options
result = transcode_video(
    "/videos/input.avi",
    "/videos/output.mp4",
    options={"quality": "20", "encoder": "x264"}
)

# Inspect first, then choose: keep HDR with a 10-bit encoder, use 1.12 filters
info = scan_media("/videos/movie.mkv")
result = transcode_video(
    "/videos/movie.mkv",
    "/videos/movie_av1.mkv",
    options={"encoder": "nvenc_av1", "quality": 30, "deband": True, "bm3d": "medium", "loudnorm": True},
)
```

`options` takes HandBrakeCLI long option names without dashes. Unknown names, flags
that do not exist (such as `use-nvenc`), and 1.12-only options on an older CLI are
rejected before the encode starts.

#### **Batch Processing**
```python
# Process multiple files
results = batch_transcode([
    {
        "input_path": "/videos/movie1.mp4",
        "output_path": "/videos/movie1.mkv",
        "preset": "Fast 1080p30"
    },
    {
        "input_path": "/videos/movie2.mp4",
        "output_path": "/videos/movie2.mp4"
    }
])

# Check progress of batch jobs
for result in results:
    status = get_job_status(result.job_id)
    print(f"Job {result.job_id}: {status.status} ({status.progress}%)")
```

#### **Job Monitoring & Control**
```python
# Monitor job progress
job_id = "transcode_2025_01_22_143022"
while True:
    status = get_job_status(job_id)
    if status.status in ["completed", "failed", "cancelled"]:
        print(f"Job finished: {status.status}")
        if status.error:
            print(f"Error: {status.error}")
        break
    print(f"Progress: {status.progress}%")
    time.sleep(5)

# Cancel problematic job
cancel_job("job_12345")
```

#### **System Management**
```python
# Check system health
status = get_provider_status()
print(f"Active jobs: {status['active_jobs']}")
print(f"Available presets: {len(status['supported_presets'])}")

# Get available presets
presets = get_presets()
fast_presets = [p for p in presets if "Fast" in p]
print(f"Fast presets: {fast_presets}")
```

###  **Advanced Documentation Access**

#### **Multilevel Help System**
```python
# Basic overview of all tools
help_overview = multilevel_help("basic")

# Detailed information about specific tools
transcode_help = multilevel_help("detailed", "transcode_video")

# Complete documentation for all tools
full_docs = multilevel_help("full")

# Browse tools by category
categories = multilevel_help("categories")
```

#### **Advanced Help Types**
```python
# Usage examples and  practices
examples = advanced_help("examples")

# Troubleshooting guide
troubleshooting = advanced_help("troubleshooting")

# Performance optimization guide
performance = advanced_help("performance")

# System overview
overview = advanced_help("overview")
```

###  **Self-Documenting Tools**

Every tool includes comprehensive documentation accessible through the help system:

```python
# Get full documentation for any tool
full_doc = help("transcode_video", "full")
print(full_doc)
```

This will show:
- Complete tool description with features
- Parameter documentation with types and examples
- Multiple usage examples (basic, advanced, real-world)
- Return value specifications
- Important notes and warnings
- Related tools and workflows
- Version information

##  Packaging & Distribution

This repository uses the SOTA 2026 packing workflow. See the [Installation](#installation-options) section for details on generating distribution bundles.


## 📖 Documentation & Resources
For detailed technical guides, standards, and advanced usage, please refer to the local documentation hub:
- **[Documentation Index](docs/index.md)**: Your primary entry point for guides and help.
- **[CHANGELOG.md](CHANGELOG.md)**: Track version history and industrialization milestones.

## 🤝 Contributing
Contributions are welcome! Please follow the materialist efficiency standards-based development patterns outlined in our internal documentation.

## 📜 License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

---
**HandBrake MCP | Industrial Transcoding Control Plane | 2026**


## 🛡️ Industrial Quality Stack

This project adheres to **SOTA 14.1** industrial standards for high-fidelity agentic orchestration:

- **Python (Core)**: [Ruff](https://astral.sh/ruff) for linting and formatting. Zero-tolerance for `print` statements in core handlers (`T201`).
- **Webapp (UI)**: [Biome](https://biomejs.dev/) for sub-millisecond linting. Strict `noConsoleLog` enforcement.
- **Protocol Compliance**: Hardened `stdout/stderr` isolation to ensure crash-resistant JSON-RPC communication.
- **Automation**: [Justfile](./justfile) recipes for all fleet operations (`just lint`, `just fix`, `just dev`).
- **Security**: Automated audits via `bandit` and `safety`.
