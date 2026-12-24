"""External tools: describe them, check they exist, install them on Debian."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from . import ui


@dataclass(frozen=True)
class Tool:
    name: str            # short name, also the output folder name
    binary: str          # command looked up on PATH
    apt: str | None      # Debian package that provides it (None = can't auto-install)
    about: str = ""      # one-line human description

    def installed(self) -> bool:
        return shutil.which(self.binary) is not None


def is_debian() -> bool:
    """True on Debian and Debian-based systems (Ubuntu, Kali, ...)."""
    try:
        text = Path("/etc/os-release").read_text()
    except OSError:
        return False
    fields = dict(
        line.split("=", 1) for line in text.splitlines() if "=" in line
    )
    ids = (fields.get("ID", "") + " " + fields.get("ID_LIKE", "")).replace('"', "")
    return "debian" in ids.split()


_apt_updated = False


def ensure_installed(tools: list[Tool], *, allow_install: bool, log_file: Path) -> dict[str, str]:
    """Install missing tools with apt. Returns {tool name: reason} for tools still missing."""
    global _apt_updated
    missing = [t for t in tools if not t.installed()]
    if not missing:
        return {}

    unavailable = {t.name: f"not installed, no package known for '{t.binary}'"
                   for t in missing if not t.apt}
    todo = [t for t in missing if t.apt]
    if not todo:
        return unavailable

    reason = None
    if not allow_install:
        reason = "not installed (auto-install is off)"
    elif not is_debian():
        reason = "not installed (auto-install works only on Debian)"
    elif os.geteuid() != 0 and not shutil.which("sudo"):
        reason = "not installed (run as root or install sudo)"
    if reason:
        return unavailable | {t.name: reason for t in todo}

    prefix: list[str] = []
    if os.geteuid() != 0:
        prefix = ["sudo"]
        # ask for the password up front, visibly, so apt itself can run quietly
        if subprocess.run(["sudo", "-v"]).returncode != 0:
            return unavailable | {t.name: "not installed (sudo was refused)" for t in todo}

    names = ", ".join(t.name for t in todo)
    packages = sorted({t.apt for t in todo if t.apt})
    ui.info(f"Installing {names} {ui.dim('(apt: ' + ' '.join(packages) + ')')}")
    log_file.parent.mkdir(parents=True, exist_ok=True)

    apt = prefix + ["env", "DEBIAN_FRONTEND=noninteractive", "apt-get", "-y", "-q"]
    with log_file.open("a") as log:
        if not _apt_updated:
            subprocess.run(apt + ["update"], stdout=log, stderr=subprocess.STDOUT)
            _apt_updated = True
        subprocess.run(apt + ["install", *packages], stdout=log, stderr=subprocess.STDOUT)

    for t in todo:
        if not t.installed():
            unavailable[t.name] = f"install failed — see {log_file}"
    return unavailable
