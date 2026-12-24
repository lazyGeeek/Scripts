"""Terminal output: short, colored, one line per event."""

from __future__ import annotations

import os
import sys

_color = sys.stdout.isatty() and "NO_COLOR" not in os.environ


def set_color(enabled: bool) -> None:
    global _color
    _color = enabled


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _color else text


def bold(t: str) -> str:   return _c("1", t)
def dim(t: str) -> str:    return _c("2", t)
def red(t: str) -> str:    return _c("31", t)
def green(t: str) -> str:  return _c("32", t)
def yellow(t: str) -> str: return _c("33", t)
def blue(t: str) -> str:   return _c("34", t)
def cyan(t: str) -> str:   return _c("36", t)


# status -> (symbol, color function, word used in summaries)
STATUS = {
    "ok":   ("✓", green,  "done"),
    "warn": ("!", yellow, "partly done"),
    "fail": ("✗", red,    "failed"),
    "skip": ("–", dim,    "skipped"),
}


def symbol(status: str) -> str:
    sym, color, _ = STATUS[status]
    return color(sym)


def duration(seconds: float) -> str:
    if seconds < 60:
        return f"{seconds:.1f}s"
    m, s = divmod(int(seconds), 60)
    return f"{m}m{s:02d}s"


def human_size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


# ---------------------------------------------------------------- printing

def step_header(index: int, total: int, title: str, description: str) -> None:
    print(f"\n{cyan('▶')} {bold(f'Step {index}/{total}: {title}')} {dim('— ' + description)}")


def tool_line(status: str, name: str, note: str, seconds: float | None = None) -> None:
    took = dim(f" ({duration(seconds)})") if seconds is not None else ""
    print(f"  {symbol(status)} {name:<12} {note}{took}")


def info(msg: str) -> None:  print(f"  {blue('•')} {msg}")
def warn(msg: str) -> None:  print(f"  {yellow('!')} {msg}")
def error(msg: str) -> None: print(f"{red('✗')} {msg}", file=sys.stderr)


_verbose = False


def set_verbose(enabled: bool) -> None:
    global _verbose
    _verbose = enabled


def debug(msg: str) -> None:
    if _verbose:
        print(dim(f"    $ {msg}"))
