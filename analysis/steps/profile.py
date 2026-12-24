"""Step 2: what is inside the structured files?"""

from __future__ import annotations

from core import Step, Tool


class ProfileStep(Step):
    name = "profile"
    title = "Profile"
    description = "check CSV columns and JSON validity"
    tools = (
        Tool("csvstat", "csvstat", "csvkit", "per-column statistics for CSV"),
        Tool("jq", "jq", "jq", "JSON processor"),
    )

    def run(self) -> None:
        # options example — config.json: {"options": {"profile": {"csv": ["*.csv", "*.tsv"]}}}
        csvs = self.files(*self.options.get("csv", ["*.csv"]))
        jsons = self.files(*self.options.get("json", ["*.json"]))

        with self.tool("csvstat") as t:
            if not csvs:
                t.skip("no CSV files")
            for f in csvs:
                t.run([f], save_as=self.out_name(f))
            t.note = f"{len(csvs)} CSV file(s) profiled"

        with self.tool("jq") as t:
            if not jsons:
                t.skip("no JSON files")
            broken = []
            for f in jsons:
                # exit code != 0 means invalid JSON: a finding, not a tool failure
                proc = t.run(["-c", "{type: type, items: length}", f],
                             save_as=self.out_name(f), count_failure=False)
                if proc.returncode:
                    broken.append(self.rel(f))
            t.note = f"{len(jsons) - len(broken)} valid, {len(broken)} broken"
            if broken:
                self.finding(f"{len(broken)} JSON file(s) can't be parsed: {', '.join(broken[:10])}"
                             + (" …" if len(broken) > 10 else ""))
            elif jsons:
                self.finding(f"All {len(jsons)} JSON file(s) are valid.")
