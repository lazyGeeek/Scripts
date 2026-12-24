"""Settings: defaults < JSON config file < command-line arguments."""

from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path


class ConfigError(Exception):
    pass


@dataclass
class Config:
    root: Path                       # workspace; results go to root/<step>/...
    input: Path                      # where the raw data lives (default root/data)
    steps: list[str] = field(default_factory=lambda: ["all"])
    install: bool = True             # auto-install missing tools
    timeout: int = 600               # seconds per tool call
    verbose: bool = False
    color: bool = True
    list_only: bool = False
    options: dict = field(default_factory=dict)   # per-step options: {"step": {...}}

    @property
    def log_dir(self) -> Path:
        return self.root / "logs"


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="analyze.py",
        description="Run data-analysis steps. Results go to ROOT/<step>/<tool>/ "
                    "plus a summary.md per step.",
        epilog="Examples:\n"
               "  ./analyze.py --root ~/case1             # all steps\n"
               "  ./analyze.py profile --root ~/case1     # one step\n"
               "  ./analyze.py 1 3 --root ~/case1         # steps by number\n"
               "  ./analyze.py 2-3 -c config.json         # range, settings from file\n"
               "  ./analyze.py --list                     # show steps and tools",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("steps", nargs="*", help="step names, numbers or ranges (default: all)")
    p.add_argument("-r", "--root", help="workspace folder (results are written here)")
    p.add_argument("-i", "--input", help="data folder (default: ROOT/data)")
    p.add_argument("-c", "--config", help="JSON config file")
    p.add_argument("-t", "--timeout", type=int, help="max seconds per tool run (default 600)")
    p.add_argument("--no-install", action="store_true", help="don't install missing tools")
    p.add_argument("--no-color", action="store_true", help="plain output")
    p.add_argument("-l", "--list", action="store_true", help="list steps and tools, then exit")
    p.add_argument("-v", "--verbose", action="store_true", help="show every command run")
    return p


def load(argv: list[str] | None = None) -> Config:
    args = build_parser().parse_args(argv)

    file_cfg: dict = {}
    if args.config:
        path = Path(args.config).expanduser()
        try:
            file_cfg = json.loads(path.read_text())
        except OSError as e:
            raise ConfigError(f"cannot read config {path}: {e.strerror}")
        except json.JSONDecodeError as e:
            raise ConfigError(f"config {path} is not valid JSON (line {e.lineno}): {e.msg}")
        if not isinstance(file_cfg, dict):
            raise ConfigError(f"config {path} must be a JSON object")

    def pick(cli, key, default=None):
        return cli if cli not in (None, [], False) else file_cfg.get(key, default)

    root = pick(args.root, "root")
    if not root and not args.list:
        raise ConfigError("no root folder given — use --root DIR or \"root\" in the config file")
    root = Path(root or ".").expanduser().resolve()
    data = pick(args.input, "input")
    data = Path(data).expanduser().resolve() if data else root / "data"

    cfg = Config(
        root=root,
        input=data,
        steps=[str(s) for s in pick(args.steps, "steps", ["all"])],
        install=not args.no_install and file_cfg.get("install", True),
        timeout=int(pick(args.timeout, "timeout", 600)),
        verbose=args.verbose or file_cfg.get("verbose", False),
        color=not args.no_color and file_cfg.get("color", True),
        list_only=args.list,
        options=file_cfg.get("options", {}),
    )

    if not cfg.list_only and not cfg.input.is_dir():
        raise ConfigError(f"data folder not found: {cfg.input}")
    return cfg
