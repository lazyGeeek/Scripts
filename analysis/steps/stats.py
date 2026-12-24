"""Step 3: basic numbers for each table."""

from __future__ import annotations

import json

from core import Step, Tool


class StatsStep(Step):
    name = "stats"
    title = "Statistics"
    description = "row counts and per-field summaries of CSV tables"
    tools = (
        Tool("mlr", "mlr", "miller", "Miller: awk/sed for CSV and JSON"),
    )

    def run(self) -> None:
        csvs = self.files("*.csv")
        top = int(self.options.get("top", 5))     # how many tables to name in findings

        with self.tool("mlr") as t:
            if not csvs:
                t.skip("no CSV files")
            counts: dict[str, int] = {}
            for f in csvs:
                t.run(["--icsv", "--opprint", "summary", f], save_as=self.out_name(f))
                proc = t.run(["--icsv", "--ojson", "count", f])
                try:
                    counts[self.rel(f)] = int(json.loads(proc.stdout)[0]["count"])
                except (ValueError, LookupError, TypeError):
                    pass
            total = sum(counts.values())
            t.note = f"{len(csvs)} table(s), {total:,} rows"
            if counts:
                biggest = sorted(counts.items(), key=lambda kv: -kv[1])[:top]
                self.finding(f"{total:,} rows in {len(counts)} table(s). Biggest: "
                             + ", ".join(f"{n} ({c:,})" for n, c in biggest) + ".")
                empty = [n for n, c in counts.items() if c == 0]
                if empty:
                    self.finding(f"{len(empty)} table(s) have no rows: {', '.join(empty[:10])}")
