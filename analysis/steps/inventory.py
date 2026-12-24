"""Step 1: what data do we have?"""

from __future__ import annotations

from collections import Counter

from core import Step, Tool, ui

BATCH = 500   # files per `file` call, keeps the command line short


class InventoryStep(Step):
    name = "inventory"
    title = "Inventory"
    description = "list the data files, their types and sizes"
    tools = (
        Tool("file", "file", "file", "detects file types"),
        Tool("du", "du", "coreutils", "measures disk usage"),
    )

    def run(self) -> None:
        files = self.files()
        if not files:
            self.finding("The data folder is empty.")

        with self.tool("file") as t:
            if not files:
                t.skip("no files")
            else:
                types: Counter[str] = Counter()
                rows = []
                for i in range(0, len(files), BATCH):
                    proc = t.run(["--mime-type", "-F", "\t", "--", *files[i:i + BATCH]])
                    for line in proc.stdout.splitlines():
                        path, _, mime = line.rpartition("\t")
                        mime = mime.strip()
                        types[mime] += 1
                        rows.append(f"{mime}\t{path}")
                t.save("types.tsv", "\n".join(sorted(rows)) + "\n")
                t.note = f"{len(files)} files, {len(types)} kinds"
                top = ", ".join(f"{n}× {m}" for m, n in types.most_common(5))
                self.finding(f"{len(files)} files. Most common types: {top}.")

        with self.tool("du") as t:
            proc = t.run(["-ab", self.cfg.input], save_as="sizes.txt")
            last = proc.stdout.strip().splitlines()[-1:] or ["0"]
            total = int(last[0].split("\t")[0] or 0)
            t.note = f"total {ui.human_size(total)}"
            self.finding(f"Total size: {ui.human_size(total)}.")
