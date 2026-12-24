# analysis

A template for step-by-step data analysis. It uses only the Python 3 standard library. Any external tools it needs are installed with `apt` on Debian and Debian-based systems.

## Run

```bash
./analyze.py --root ~/case1                # all steps; data is read from ~/case1/data
./analyze.py profile -r ~/case1            # one step
./analyze.py 1 3 -r ~/case1                # steps by number
./analyze.py 2-3 -r ~/case1 -i /mnt/dump   # a range, with the data somewhere else
./analyze.py -c config.json                # settings from a file (see config.example.json)
./analyze.py --list                        # steps, their tools, and which are installed
```

| Option | Meaning |
|--------|---------|
| `-r, --root DIR` | Workspace folder. Results are written here. |
| `-i, --input DIR` | Data folder. Default: `ROOT/data`. |
| `-c, --config FILE` | JSON settings. Command-line options override them. |
| `-t, --timeout SEC` | Longest time one tool run may take. Default: 600. |
| `--no-install` | Don't install missing tools. Report them as missing instead. |
| `--no-color` | Plain output. Setting `NO_COLOR=1` does the same. |
| `-v, --verbose` | Print every command that runs. |

Exit codes: `0` ok, `1` a step failed, `2` bad settings, `130` stopped with Ctrl-C.

## Output layout

```
ROOT/
├── summary.md              ← overview of every step that has run
├── logs/                   ← apt install log, crash logs
└── <step>/
    ├── summary.md          ← what was found, plus a table of the tools
    ├── result.json         ← the same, machine-readable
    └── <tool>/             ← the tool's raw output, plus errors.log
```

## Adding a step

1. Create `steps/mystep.py`:

```python
from core import Step, Tool

class MyStep(Step):
    name = "mystep"                          # folder name and CLI name
    title = "My step"
    description = "one line: what this step tells you"
    tools = (Tool("tshark", "tshark", "tshark", "packet analyzer"),)
    #            name     binary    apt package

    def run(self):
        pcaps = self.files("*.pcap")
        with self.tool("tshark") as t:      # prints ONE line when the block ends
            if not pcaps:
                t.skip("no capture files")
            for f in pcaps:
                t.run(["-r", f, "-q", "-z", "io,phs"], save_as=self.out_name(f))
            t.note = f"{len(pcaps)} capture(s) analysed"
        self.finding("Plain-language conclusion for summary.md")
```

2. Add `MyStep` to the `STEPS` list in `steps/__init__.py`. Its position in the list sets the run order and the step number.

Notes:

- A tool block catches its own errors. If one tool fails, the step records it and moves on to the next tool.
- If a non-zero exit code is a normal result and not an error, call `t.run(..., count_failure=False)`. For example, `jq` exits non-zero on invalid JSON.
- Per-step settings live in the config file under `options.<step name>`. Read them in the step with `self.options`.
- Keep `--input` outside the step folders. If the data folder is the root itself, later runs will scan earlier results as if they were data.
