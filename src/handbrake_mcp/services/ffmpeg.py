"""ffmpeg jobs: the edits HandBrake cannot do (cut, join, remux, extract, stills).

Output is written to ``<name>.part<ext>`` and renamed when ffmpeg succeeds, so a
failed or cancelled job never leaves a half-written file under the final name.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import tempfile
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import psutil

from handbrake_mcp.core.config import NO_WINDOW, settings
from handbrake_mcp.services.ffmpeg_commands import (
    LOUDNORM_MEASURED,
    SAFE_INPUT,
    Plan,
    build_plan,
    check_params,
    concat_list,
    default_output,
    join_plan,
    loudnorm_values,
    parse_probe,
)

logger = logging.getLogger(__name__)

MAX_RUNNING = 5
INSTALL_HINT = "Install it with 'winget install -e --id Gyan.FFmpeg' and restart, or set FFMPEG_PATH."


class FfmpegError(Exception):
    """ffmpeg or ffprobe is missing or failed."""


@dataclass
class FfmpegJob:
    """One ffmpeg job; field names match TranscodeJob so job lists can mix both."""

    job_id: str
    operation: str
    input_path: Path
    output_path: Path
    plan: Plan
    status: str = "queued"
    progress: float = 0.0
    error: str | None = None
    process: asyncio.subprocess.Process | None = None
    task: asyncio.Task | None = field(default=None, repr=False)

    @property
    def preset(self) -> str:
        """Label shown where HandBrake jobs show their preset."""
        return f"ffmpeg {self.operation.replace('_', ' ')}"


def find_binaries() -> dict[str, str | None]:
    """Paths of ffmpeg and ffprobe (PATH, FFMPEG_PATH, winget links), None when missing."""
    links = Path(settings.winget_hbb_path).parent
    ffmpeg = shutil.which(settings.ffmpeg_path or "ffmpeg") or shutil.which("ffmpeg", path=str(links))
    ffprobe = shutil.which("ffprobe", path=str(Path(ffmpeg).parent)) if ffmpeg else None
    return {"ffmpeg": ffmpeg, "ffprobe": ffprobe or shutil.which("ffprobe") or shutil.which("ffprobe", path=str(links))}


def local_path(value: str | Path, name: str) -> Path:
    """Absolute local path; rejects URLs, ffmpeg protocols and control characters."""
    text = str(value).strip()
    rest = text[2:] if len(text) > 1 and text[1] == ":" and text[0].isalpha() else text
    if not text or ":" in rest or any(ord(c) < 32 or c in '<>"|?*' for c in text):
        raise ValueError(f"{name}: '{value}' is not a local file path.")
    return Path(text).expanduser().resolve()


def _existing_file(value: str | Path, name: str) -> Path:
    path = local_path(value, name)
    if not path.is_file():
        raise FileNotFoundError(f"{name} not found: {path}")
    return path


def _kill_tree(pid: int) -> None:
    """Kill the process and its children: scoop's ffmpeg.exe is a shim that starts the real one."""
    try:
        root = psutil.Process(pid)
        for proc in [*root.children(recursive=True), root]:
            try:
                proc.kill()
            except psutil.NoSuchProcess:
                continue
    except psutil.NoSuchProcess:
        logger.debug("ffmpeg process %s already gone", pid)


class FfmpegService:
    """Runs ffmpeg operations as background jobs."""

    def __init__(self) -> None:
        self.jobs: dict[str, FfmpegJob] = {}
        self._counter = 0
        self._version: tuple[str, str] | None = None  # (binary path, version)

    @staticmethod
    def _binary(name: str) -> str:
        path = find_binaries()[name]
        if not path:
            raise FfmpegError(f"{name} not found. {INSTALL_HINT}")
        return path

    async def status(self) -> dict[str, Any]:
        """Availability and version; never raises."""
        found = find_binaries()
        path = found["ffmpeg"]
        if path and (self._version is None or self._version[0] != path):
            try:
                out, _ = await self._capture([path, "-version"])
                self._version = (path, out.split(" ", 3)[2])
            except (FfmpegError, OSError, IndexError) as e:
                logger.warning("ffmpeg version probe failed: %s", e)
        available = bool(path and found["ffprobe"])
        return {
            "available": available,
            "path": path,
            "ffprobe_path": found["ffprobe"],
            "version": self._version[1] if path and self._version else None,
            "hint": None if available else INSTALL_HINT,
        }

    @staticmethod
    async def _capture(cmd: list[str]) -> tuple[str, str]:
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            creationflags=NO_WINDOW,
        )
        try:
            out, err = await asyncio.wait_for(proc.communicate(), timeout=60)
        except TimeoutError:
            _kill_tree(proc.pid)
            raise FfmpegError(f"{Path(cmd[0]).stem} did not answer within 60 s") from None
        if proc.returncode != 0:
            raise FfmpegError(err.decode(errors="replace").strip()[-500:] or f"exit code {proc.returncode}")
        return out.decode(errors="replace"), err.decode(errors="replace")

    async def probe(self, input_path: str | Path) -> dict[str, Any]:
        """Container, duration and tracks of any media file ffprobe can read."""
        path = _existing_file(input_path, "input_path")
        cmd = [self._binary("ffprobe"), "-v", "error", *SAFE_INPUT, "-print_format", "json"]
        out, _ = await self._capture([*cmd, "-show_format", "-show_streams", "-show_chapters", str(path)])
        return {"path": str(path), **parse_probe(out)}

    async def prepare(
        self,
        operation: str,
        input_path: str,
        output_path: str | None = None,
        overwrite: bool = False,
        **params: Any,
    ) -> FfmpegJob:
        """Validate everything and build the command; nothing runs yet."""
        p = check_params(operation, params)
        ffmpeg = self._binary("ffmpeg")
        src = _existing_file(input_path, "input_path")
        probe = await self.probe(src)
        sources = [src]
        if operation == "join":
            sources += [_existing_file(f, "append") for f in p["append"]]
        if operation == "add_subtitles":
            sub = _existing_file(p["subtitle_path"], "subtitle_path")
            if sub.suffix.lower() not in (".srt", ".ass", ".ssa", ".vtt"):
                raise ValueError("subtitle_path must be an .srt, .ass, .ssa or .vtt file.")
            p["subtitle_path"] = str(sub)
            sources.append(sub)

        if output_path:
            out = local_path(output_path, "output_path")
            if not out.suffix:
                raise ValueError("output_path needs a file extension, for example .mp4.")
        else:
            out = self._free_name(default_output(operation, src, probe, p), overwrite, sources)
        if any(out == s for s in sources):
            raise ValueError("output_path is one of the input files. Choose another name.")
        if out.is_dir():
            raise ValueError(f"output_path is a folder: {out}")
        if out.exists() and not overwrite:
            raise FileExistsError(f"{out} already exists. Set overwrite=true to replace it.")
        if any(j.output_path == out and j.status in ("queued", "processing") for j in self.jobs.values()):
            raise ValueError(f"Another ffmpeg job is already writing {out}.")

        if operation == "join":
            probes = [(s, probe if s == src else await self.probe(s)) for s in sources]
            plan = join_plan(probes, out)
        else:
            plan = build_plan(operation, src, out, probe, p)
        logger.debug("prepared %s with %s", operation, ffmpeg)
        return FfmpegJob("", operation, src, out, plan)

    def _free_name(self, wanted: Path, overwrite: bool, sources: list[Path]) -> Path:
        busy = {j.output_path for j in self.jobs.values() if j.status in ("queued", "processing")} | set(sources)
        candidate, n = wanted, 2
        while candidate in busy or (candidate.exists() and not overwrite):
            candidate = wanted.with_name(f"{wanted.stem}_{n}{wanted.suffix}")
            n += 1
        return candidate

    @staticmethod
    def command_text(job: FfmpegJob) -> list[str]:
        """The command lines a job runs, for people to read."""
        import subprocess

        lines = [job.plan.measure] if job.plan.measure else []
        return [subprocess.list2cmdline(["ffmpeg", *a]) for a in [*lines, [*job.plan.args, str(job.output_path)]]]

    def start(self, job: FfmpegJob) -> str:
        """Queue a prepared job; returns its id (ff_1_name)."""
        running = sum(j.status in ("queued", "processing") for j in self.jobs.values())
        if running >= MAX_RUNNING:
            raise ValueError(
                f"{running} ffmpeg jobs are already running (limit {MAX_RUNNING}). Wait for one to finish."
            )
        self._counter += 1
        job.job_id = f"ff_{self._counter}_{job.input_path.stem}"[:100]
        self.jobs[job.job_id] = job
        job.task = asyncio.create_task(self._run_job(job))
        return job.job_id

    async def _run_job(self, job: FfmpegJob) -> None:
        part = job.output_path.with_name(f"{job.output_path.stem}.part{job.output_path.suffix}")
        list_file: str | None = None
        try:
            if job.status == "cancelled":  # cancelled before the task got its first turn
                return
            job.status = "processing"
            job.output_path.parent.mkdir(parents=True, exist_ok=True)
            args = job.plan.args
            passes = 2 if job.plan.measure else 1
            if job.plan.measure:
                log = await self._run(job, job.plan.measure, 0, passes)
                values = loudnorm_values(log)
                args = [a.replace(LOUDNORM_MEASURED, values) for a in args]
            if job.plan.concat:
                fd, list_file = tempfile.mkstemp(prefix="handbrake-mcp-", suffix=".txt")
                with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                    f.write(concat_list(job.plan.concat))
                args = [list_file if a == "<list>" else a for a in args]
            await self._run(job, [*args, str(part)], passes - 1, passes)
            if not part.is_file() or part.stat().st_size == 0:
                raise FfmpegError("ffmpeg finished but wrote nothing (is the chosen range empty?)")
            os.replace(part, job.output_path)
            job.progress = 100.0
            job.status = "completed"
            logger.info("ffmpeg %s completed: %s", job.operation, job.output_path)
        except Exception as e:  # noqa: BLE001 - background task: recorded on the job
            if job.status != "cancelled":
                job.status = "failed"
                job.error = str(e)
                logger.error("ffmpeg job %s failed: %s", job.job_id, e)
        finally:
            job.process = None
            for leftover in (part, Path(list_file) if list_file else None):
                if leftover is not None:
                    try:
                        leftover.unlink(missing_ok=True)
                    except OSError as e:
                        logger.warning("could not remove %s: %s", leftover, e)

    async def _run(self, job: FfmpegJob, args: list[str], step: int, steps: int) -> str:
        """Run one ffmpeg pass, updating progress; returns the end of its log."""
        if job.status == "cancelled":
            raise FfmpegError("cancelled")
        cmd = [self._binary("ffmpeg"), "-hide_banner", "-nostdin", "-nostats", "-y", "-progress", "pipe:1", *args]
        proc = await asyncio.create_subprocess_exec(
            *cmd,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            creationflags=NO_WINDOW,
        )
        job.process = proc
        if job.status == "cancelled":  # cancelled while the process was starting
            _kill_tree(proc.pid)
        log: deque[str] = deque(maxlen=60)

        async def read_log() -> None:
            async for line in proc.stderr:
                log.append(line.decode(errors="replace").rstrip())

        async def read_progress() -> None:
            async for line in proc.stdout:
                key, _, value = line.decode(errors="replace").strip().partition("=")
                if key == "out_time_us" and value.lstrip("-").isdigit() and job.plan.seconds:
                    done = min(max(int(value) / 1e6 / job.plan.seconds, 0.0), 1.0)
                    job.progress = round((step + done) / steps * 100 * 0.99, 1)  # 100 only once the file is in place

        await asyncio.gather(read_log(), read_progress())
        code = await proc.wait()
        if job.status == "cancelled":
            raise FfmpegError("cancelled")
        if code != 0:
            raise FfmpegError(f"ffmpeg failed (exit code {code}): " + " | ".join(list(log)[-4:]))
        return "\n".join(log)

    async def wait(self, job_id: str, seconds: float) -> None:
        """Wait up to ``seconds`` for a job to end; it keeps running after that."""
        job = self.jobs[job_id]
        if job.task and seconds > 0:
            await asyncio.wait({job.task}, timeout=seconds)

    async def cancel(self, job_id: str) -> bool:
        """Stop a running job and remove its partial output; False when it is not running."""
        job = self.jobs.get(job_id)
        if job is None or job.status not in ("queued", "processing"):
            return False
        job.status = "cancelled"
        if job.process is not None:
            _kill_tree(job.process.pid)
        await self.wait(job_id, 10)
        return True


_service: FfmpegService | None = None


def get_ffmpeg_service() -> FfmpegService:
    """The process-wide ffmpeg service."""
    global _service
    if _service is None:
        _service = FfmpegService()
    return _service
