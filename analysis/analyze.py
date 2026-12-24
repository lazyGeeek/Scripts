#!/usr/bin/env python3
"""
Master script: runs one, several or all analysis steps.

    ./analyze.py --root ~/case1              # all steps, data in ~/case1/data
    ./analyze.py profile stats -r ~/case1    # chosen steps
    ./analyze.py 2-3 -c config.json          # by number, settings from file
    ./analyze.py --list                      # what steps/tools exist

Results:  ROOT/<step>/<tool>/...   ROOT/<step>/summary.md   ROOT/summary.md
Standard library only; external tools are installed with apt (Debian).
"""

from __future__ import annotations

import sys
import time
from datetime import datetime

from core import Config, ConfigError, StepResult, ui
from core.config import load
from steps import STEPS


def select_steps(wanted: list[str]) -> list[type]:
    """Turn ["all"] / ["profile", "3"] / ["1-2"] into step classes, in run order."""
    by_name = {s.name: i for i, s in enumerate(STEPS)}
    chosen: set[int] = set()
    for w in wanted:
        w = w.strip().lower()
        if w == "all":
            chosen.update(range(len(STEPS)))
        elif w in by_name:
            chosen.add(by_name[w])
        elif w.isdigit() and 1 <= int(w) <= len(STEPS):
            chosen.add(int(w) - 1)
        elif "-" in w and all(p.isdigit() for p in w.split("-", 1)):
            a, b = map(int, w.split("-", 1))
            if not (1 <= a <= b <= len(STEPS)):
                raise ConfigError(f"step range {w} is outside 1-{len(STEPS)}")
            chosen.update(range(a - 1, b))
        else:
            names = ", ".join(s.name for s in STEPS)
            raise ConfigError(f"unknown step '{w}' — choose from: {names}, all, or 1-{len(STEPS)}")
    return [STEPS[i] for i in sorted(chosen)]


def list_steps() -> None:
    print(ui.bold("Steps") + ui.dim("  (✓ tool installed, ✗ will be installed on first run)"))
    for i, s in enumerate(STEPS, 1):
        print(f"  {ui.cyan(str(i))}. {ui.bold(s.name):<12} {s.description}")
        for t in s.tools:
            mark = ui.symbol("ok") if t.installed() else ui.symbol("fail")
            print(f"       {mark} {t.name:<10} {ui.dim(t.about)}")


def write_overall_summary(cfg: Config) -> None:
    """ROOT/summary.md covering every step that has ever run in this root."""
    lines = [
        "# Analysis summary",
        "",
        f"- **Data:** `{cfg.input}`",
        f"- **Updated:** {datetime.now():%Y-%m-%d %H:%M}",
        "",
        "| Step | Result | When | Key findings | Details |",
        "|------|--------|------|--------------|---------|",
    ]
    for s in STEPS:
        r = StepResult.load(cfg.root / s.name / "result.json")
        if r is None:
            lines.append(f"| {s.title} | not run yet | — | — | — |")
            continue
        key = "<br>".join(r.findings[:3]) or "—"
        lines.append(f"| {r.title} | {ui.STATUS[r.status][2]} | {r.finished} | {key} "
                     f"| [summary]({r.name}/summary.md) |")
    (cfg.root / "summary.md").write_text("\n".join(lines) + "\n")


def main(argv: list[str] | None = None) -> int:
    try:
        cfg = load(argv)
        ui.set_color(cfg.color and ui._color)
        ui.set_verbose(cfg.verbose)
        if cfg.list_only:
            list_steps()
            return 0
        selected = select_steps(cfg.steps)
    except ConfigError as e:
        ui.error(str(e))
        return 2

    cfg.root.mkdir(parents=True, exist_ok=True)
    print(f"{ui.bold('Data:')} {cfg.input}\n{ui.bold('Results:')} {cfg.root}")

    start = time.monotonic()
    results: list[StepResult] = []
    try:
        for i, step_cls in enumerate(selected, 1):
            ui.step_header(i, len(selected), step_cls.title, step_cls.description)
            results.append(step_cls(cfg).execute())
    except KeyboardInterrupt:
        print()
        ui.error("Stopped by user. Finished steps are saved.")
        write_overall_summary(cfg)
        return 130

    took = time.monotonic() - start
    write_overall_summary(cfg)

    counts = {s: sum(r.status == s for r in results) for s in ui.STATUS}
    parts = [ui.STATUS[s][1](f"{n} {ui.STATUS[s][2]}") for s, n in counts.items() if n]
    print(f"\n{ui.bold('Finished')} in {ui.duration(took)}: {', '.join(parts)}")
    print(f"{ui.bold('Report:')} {cfg.root / 'summary.md'}")
    return 1 if counts["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())
