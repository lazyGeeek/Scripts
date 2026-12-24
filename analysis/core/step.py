"""Base class for analysis steps.

A step is a class with:
    name, title, description   -> identity and the one-line "what is this for"
    tools                      -> external programs it needs (auto-installed)
    run()                      -> the work; use `with self.tool("x") as t:` blocks

Inside a tool block call t.run([...], save_as="file.txt") as many times as needed
and set t.note to a short human result ("12 files checked"). Each block prints
ONE line and its output lands in ROOT/<step>/<tool>/.
Use self.finding("...") for plain-language conclusions that go to summary.md.
"""

from __future__ import annotations

import json
import shlex
import subprocess
import time
import traceback
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from . import ui
from .config import Config
from .tools import Tool, ensure_installed


class ToolUnavailable(Exception):
    """Raised by ToolRun.run when the tool could not be installed."""


@dataclass
class ToolResult:
    name: str
    status: str          # ok | warn | fail | skip
    note: str
    seconds: float


@dataclass
class StepResult:
    name: str
    title: str
    status: str
    seconds: float
    tools: list[ToolResult] = field(default_factory=list)
    findings: list[str] = field(default_factory=list)
    finished: str = ""

    @classmethod
    def load(cls, path: Path) -> "StepResult | None":
        """Read a result saved by an earlier run (ROOT/<step>/result.json)."""
        try:
            d = json.loads(path.read_text())
            d["tools"] = [ToolResult(**t) for t in d.get("tools", [])]
            return cls(**d)
        except (OSError, ValueError, TypeError):
            return None


class ToolRun:
    """Context manager around one tool's work inside a step."""

    def __init__(self, step: "Step", tool: Tool):
        self.step, self.tool = step, tool
        self.dir = step.dir / tool.name
        self.note = ""
        self.runs = 0
        self.failures = 0
        self._skip: str | None = None
        self._start = 0.0

    # -- used by step code ------------------------------------------------
    def run(self, args: list[str], save_as: str | None = None, *,
            count_failure: bool = True, stdin: str | None = None) -> subprocess.CompletedProcess:
        """Run the tool. stdout -> save_as (if given), stderr -> errors.log."""
        if self.tool.name in self.step.unavailable:
            raise ToolUnavailable(self.step.unavailable[self.tool.name])
        cmd = [self.tool.binary, *map(str, args)]
        ui.debug(shlex.join(cmd))
        self.dir.mkdir(parents=True, exist_ok=True)
        self.runs += 1
        try:
            proc = subprocess.run(cmd, input=stdin, capture_output=True, text=True,
                                  errors="replace", timeout=self.step.cfg.timeout)
        except subprocess.TimeoutExpired:
            proc = subprocess.CompletedProcess(cmd, 124, "", f"timed out after {self.step.cfg.timeout}s\n")

        if save_as:
            (self.dir / save_as).write_text(proc.stdout)
        if proc.stderr.strip() or proc.returncode:
            with (self.dir / "errors.log").open("a") as log:
                log.write(f"$ {shlex.join(cmd)}  (exit {proc.returncode})\n{proc.stderr}\n")
        if proc.returncode and count_failure:
            self.failures += 1
        return proc

    def skip(self, reason: str) -> None:
        self._skip = reason

    def save(self, filename: str, text: str) -> Path:
        """Write any extra file (e.g. a parsed table) into the tool folder."""
        self.dir.mkdir(parents=True, exist_ok=True)
        path = self.dir / filename
        path.write_text(text)
        return path

    # -- context manager --------------------------------------------------
    def __enter__(self) -> "ToolRun":
        self._start = time.monotonic()
        return self

    def __exit__(self, exc_type, exc, tb) -> bool:
        secs = time.monotonic() - self._start
        if exc_type and not issubclass(exc_type, Exception):
            return False                         # let Ctrl-C etc. through
        if isinstance(exc, ToolUnavailable):
            status, note = "fail", str(exc)
        elif exc:
            self.save("errors.log", "".join(traceback.format_exception(exc_type, exc, tb)))
            status, note = "fail", f"crashed: {exc} — see {self._rel('errors.log')}"
        elif self._skip is not None:
            status, note = "skip", self._skip
        elif self.runs and self.failures == self.runs:
            status, note = "fail", f"all {self.runs} run(s) failed — see {self._rel('errors.log')}"
        elif self.failures:
            status = "warn"
            note = f"{self.note or 'done'}; {self.failures} of {self.runs} failed — see {self._rel('errors.log')}"
        else:
            status, note = "ok", self.note or "done"

        self.step.results.append(ToolResult(self.tool.name, status, note, secs))
        ui.tool_line(status, self.tool.name, note, secs)
        return True                              # step continues with the next tool

    def _rel(self, filename: str) -> str:
        return str((self.dir / filename).relative_to(self.step.cfg.root))


class Step:
    name: str = ""
    title: str = ""
    description: str = ""
    tools: tuple[Tool, ...] = ()

    def __init__(self, cfg: Config):
        self.cfg = cfg
        self.dir = cfg.root / self.name
        self.results: list[ToolResult] = []
        self.findings: list[str] = []
        self.unavailable: dict[str, str] = {}   # tool name -> why it can't run

    # -- helpers for subclasses ------------------------------------------
    @property
    def options(self) -> dict:
        """Per-step options from the config file: {"options": {"<step>": {...}}}."""
        return self.cfg.options.get(self.name, {})

    def tool(self, name: str) -> ToolRun:
        for t in self.tools:
            if t.name == name:
                return ToolRun(self, t)
        raise KeyError(f"{self.name}: tool '{name}' is not listed in {type(self).__name__}.tools")

    def files(self, *patterns: str) -> list[Path]:
        """Data files under the input folder matching any glob (case-insensitive ext)."""
        found: set[Path] = set()
        for pat in patterns or ("*",):
            for variant in {pat, pat.lower(), pat.upper()}:
                found.update(p for p in self.cfg.input.rglob(variant) if p.is_file())
        return sorted(found)

    def rel(self, path: Path) -> str:
        """Path relative to the data folder, for display."""
        try:
            return str(path.relative_to(self.cfg.input))
        except ValueError:
            return str(path)

    def out_name(self, path: Path, suffix: str = ".txt") -> str:
        """Unique flat filename for a data file: 'sub/a.csv' -> 'sub__a.csv.txt'."""
        return self.rel(path).replace("/", "__") + suffix

    def finding(self, text: str) -> None:
        self.findings.append(text)

    def run(self) -> None:
        raise NotImplementedError

    # -- driver -----------------------------------------------------------
    def execute(self) -> StepResult:
        start = time.monotonic()
        self.dir.mkdir(parents=True, exist_ok=True)
        self.unavailable = ensure_installed(list(self.tools), allow_install=self.cfg.install,
                                            log_file=self.cfg.log_dir / "install.log")
        try:
            self.run()
        except Exception as e:  # bug in the step itself
            log = self.cfg.log_dir / f"{self.name}.crash.log"
            log.parent.mkdir(parents=True, exist_ok=True)
            log.write_text(traceback.format_exc())
            msg = f"step crashed: {e} — see {log.relative_to(self.cfg.root)}"
            ui.tool_line("fail", "step", msg)
            self.results.append(ToolResult("step", "fail", msg, 0))

        result = StepResult(self.name, self.title, self._overall(),
                            time.monotonic() - start, self.results, self.findings,
                            f"{datetime.now():%Y-%m-%d %H:%M}")
        self.write_summary(result)
        (self.dir / "result.json").write_text(json.dumps(asdict(result), indent=2))
        return result

    def _overall(self) -> str:
        states = {r.status for r in self.results}
        if not states or states == {"skip"}:
            return "skip"
        if "fail" in states:
            return "fail" if states <= {"fail", "skip"} else "warn"
        return "warn" if "warn" in states else "ok"

    def write_summary(self, r: StepResult) -> None:
        word = ui.STATUS[r.status][2]
        lines = [
            f"# {self.title}",
            "",
            f"_{self.description}_",
            "",
            f"- **Result:** {word}",
            f"- **When:** {r.finished} (took {ui.duration(r.seconds)})",
            f"- **Data:** `{self.cfg.input}`",
            "",
            "## What we found",
            "",
            *([f"- {f}" for f in r.findings] or ["- Nothing to report."]),
            "",
            "## Tools",
            "",
            "| Tool | Result | Details | Output |",
            "|------|--------|---------|--------|",
        ]
        for t in r.tools:
            out = f"[`{t.name}/`]({t.name}/)" if (self.dir / t.name).is_dir() else "—"
            lines.append(f"| {t.name} | {ui.STATUS[t.status][2]} | {t.note} | {out} |")
        (self.dir / "summary.md").write_text("\n".join(lines) + "\n")
