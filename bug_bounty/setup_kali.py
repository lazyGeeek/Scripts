#!/usr/bin/env python3
"""
Kali setup: Go, Neovim, JetBrainsMono Nerd Font.

Usage:
    ./setup_kali.py                 # interactive menu
    ./setup_kali.py go nvim font    # non-interactive
    ./setup_kali.py all
    GO_VERSION=1.23.4 ./setup_kali.py go

PATH entries are appended to ~/.zshrc (Kali's default shell).
Standard library only.
"""

from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request
import zipfile
from pathlib import Path

# ----------------------------------------------------------------------
# Output
# ----------------------------------------------------------------------

_COLOR = sys.stdout.isatty() and os.environ.get("NO_COLOR") is None


def _c(code: str, text: str) -> str:
    return f"\033[{code}m{text}\033[0m" if _COLOR else text


def info(msg: str) -> None: print(f"{_c('34', '[*]')} {msg}")
def ok(msg: str) -> None:   print(f"{_c('32', '[+]')} {msg}")
def warn(msg: str) -> None: print(f"{_c('33', '[!]')} {msg}")
def err(msg: str) -> None:  print(f"{_c('31', '[-]')} {msg}", file=sys.stderr)
def bold(text: str) -> str: return _c("1", text)


class SetupError(Exception):
    pass


# ----------------------------------------------------------------------
# Configuration
# ----------------------------------------------------------------------

HOME = Path.home()
ZSHRC = HOME / ".zshrc"

ARCH_MAP = {  # uname -m -> (go arch, nvim arch)
    "x86_64": ("amd64", "x86_64"),
    "amd64": ("amd64", "x86_64"),
    "aarch64": ("arm64", "arm64"),
    "arm64": ("arm64", "arm64"),
}

GO_INSTALL_DIR = Path("/usr/local/go")
GOPATH_DIR = HOME / ".go"
GO_BIN_DIR = GOPATH_DIR / "bin"
GO_MODCACHE = GOPATH_DIR / "pkg" / "mod"

NVIM_INSTALL_DIR = Path("/opt/nvim")

FONT_VERSION = os.environ.get("FONT_VERSION", "v3.5.1")
FONT_DIR = HOME / ".local" / "share" / "fonts" / "JetBrainsMono"


# ----------------------------------------------------------------------
# Helpers
# ----------------------------------------------------------------------

def require_commands(*names: str) -> None:
    missing = [n for n in names if shutil.which(n) is None]
    if missing:
        raise SetupError(f"Missing required commands: {', '.join(missing)}")


def run(*cmd: str | Path, capture: bool = False) -> str:
    """Run a command; raise SetupError with stderr on failure."""
    res = subprocess.run(
        [str(c) for c in cmd],
        text=True,
        stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )
    if res.returncode != 0:
        detail = (res.stderr or "").strip().splitlines()[-1:] or ["no output"]
        raise SetupError(f"`{' '.join(map(str, cmd))}` failed: {detail[0]}")
    return res.stdout or ""


def download(url: str, dest: Path, retries: int = 3) -> None:
    info(f"Downloading {url.rsplit('/', 1)[-1]}")
    last: Exception | None = None
    for _ in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "setup-kali"})
            with urllib.request.urlopen(req, timeout=60) as r, open(dest, "wb") as f:
                shutil.copyfileobj(r, f)
            return
        except OSError as e:  # URLError/HTTPError are OSError subclasses
            last = e
    raise SetupError(f"Download failed: {url} ({last})")


def fetch_text(url: str) -> str:
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.read().decode()
    except OSError as e:
        raise SetupError(f"Request failed: {url} ({e})") from e


def safe_extract_tar(archive: Path, dest: Path) -> None:
    with tarfile.open(archive) as tf:
        if sys.version_info >= (3, 12):
            tf.extractall(dest, filter="data")
        else:
            root = dest.resolve()
            for m in tf.getmembers():
                if not (dest / m.name).resolve().is_relative_to(root):
                    raise SetupError(f"Unsafe path in archive: {m.name}")
            tf.extractall(dest)


def sudo_replace(src: Path, dest: Path) -> None:
    """Replace dest (system dir) with src using sudo."""
    run("sudo", "rm", "-rf", dest)
    run("sudo", "mkdir", "-p", dest.parent)
    run("sudo", "mv", src, dest)
    run("sudo", "chown", "-R", "root:root", dest)


# ----------------------------------------------------------------------
# Installer
# ----------------------------------------------------------------------

class KaliSetup:
    def __init__(self) -> None:
        machine = platform.machine().lower()
        if machine not in ARCH_MAP:
            raise SetupError(f"Unsupported architecture: {machine}")
        self.go_arch, self.nvim_arch = ARCH_MAP[machine]
        self.path_changed = False
        self._tmp = tempfile.TemporaryDirectory(prefix="setup_kali.")
        self.tmp = Path(self._tmp.name)

    def cleanup(self) -> None:
        self._tmp.cleanup()

    # -- shared -------------------------------------------------------

    def add_to_path(self, entry: Path) -> None:
        line = f'export PATH="$PATH:{entry}"'
        ZSHRC.touch(exist_ok=True)
        if line not in ZSHRC.read_text().splitlines():
            with ZSHRC.open("a") as f:
                f.write(line + "\n")
            self.path_changed = True
            ok(f"Added to PATH in ~/.zshrc: {entry}")

    # -- Go -----------------------------------------------------------

    @staticmethod
    def latest_go_version() -> str:
        first = fetch_text("https://go.dev/VERSION?m=text").splitlines()[0].strip()
        if not first.startswith("go"):
            raise SetupError(f"Unexpected Go version response: {first!r}")
        return first[2:]

    def install_go(self) -> None:
        version = os.environ.get("GO_VERSION") or self.latest_go_version()
        info(bold(f"Installing Go {version} ({self.go_arch})"))

        archive = self.tmp / "go.tar.gz"
        download(f"https://go.dev/dl/go{version}.linux-{self.go_arch}.tar.gz", archive)

        extract = self.tmp / "go_extract"
        extract.mkdir()
        safe_extract_tar(archive, extract)
        sudo_replace(extract / "go", GO_INSTALL_DIR)

        GO_BIN_DIR.mkdir(parents=True, exist_ok=True)
        GO_MODCACHE.mkdir(parents=True, exist_ok=True)
        go = GO_INSTALL_DIR / "bin" / "go"
        run(go, "env", "-w",
            f"GOPATH={GOPATH_DIR}", f"GOBIN={GO_BIN_DIR}", f"GOMODCACHE={GO_MODCACHE}")

        self.add_to_path(GO_INSTALL_DIR / "bin")
        self.add_to_path(GO_BIN_DIR)
        ok(f"{run(go, 'version', capture=True).split()[2]} installed")

    # -- Neovim -------------------------------------------------------

    def install_nvim(self) -> None:
        info(bold(f"Installing Neovim ({self.nvim_arch})"))
        name = f"nvim-linux-{self.nvim_arch}"

        archive = self.tmp / "nvim.tar.gz"
        download(
            f"https://github.com/neovim/neovim/releases/latest/download/{name}.tar.gz",
            archive,
        )
        safe_extract_tar(archive, self.tmp)
        sudo_replace(self.tmp / name, NVIM_INSTALL_DIR)

        self.add_to_path(NVIM_INSTALL_DIR / "bin")
        ver = run(NVIM_INSTALL_DIR / "bin" / "nvim", "--version", capture=True)
        ok(f"{ver.splitlines()[0]} installed")

    # -- Font ---------------------------------------------------------

    def install_font(self) -> None:
        info(bold(f"Installing JetBrainsMono Nerd Font {FONT_VERSION}"))
        require_commands("fc-cache")

        archive = self.tmp / "JetBrainsMono.zip"
        download(
            "https://github.com/ryanoasis/nerd-fonts/releases/download/"
            f"{FONT_VERSION}/JetBrainsMono.zip",
            archive,
        )
        FONT_DIR.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(archive) as zf:
            zf.extractall(FONT_DIR)  # zipfile strips absolute / ".." paths
        run("fc-cache", "-f", FONT_DIR)
        ok(f"Font installed to {FONT_DIR}")


# ----------------------------------------------------------------------
# CLI
# ----------------------------------------------------------------------

STEPS = {
    "go": ("Go", "install_go"),
    "nvim": ("Neovim", "install_nvim"),
    "font": ("JetBrainsMono Nerd Font", "install_font"),
}
MENU = {"1": ["go"], "2": ["nvim"], "3": ["font"], "4": list(STEPS)}


def run_steps(setup: KaliSetup, keys: list[str]) -> bool:
    """Run steps; a failed step is reported and the rest still run."""
    all_ok = True
    for key in keys:
        try:
            getattr(setup, STEPS[key][1])()
        except SetupError as e:
            err(f"{STEPS[key][0]}: {e}")
            all_ok = False
    return all_ok


def menu(setup: KaliSetup) -> None:
    while True:
        print(f"\n{bold('Kali setup')}")
        for num, keys in MENU.items():
            label = "All" if len(keys) > 1 else STEPS[keys[0]][0]
            print(f"  {num}) {label}")
        print("  q) Quit")
        try:
            choice = input("> ").strip().lower()
        except EOFError:
            print()
            return
        if choice in ("q", "5"):
            return
        if choice in MENU:
            run_steps(setup, MENU[choice])
        else:
            warn(f"Invalid option: {choice}")


def main(argv: list[str]) -> int:
    if os.geteuid() == 0:
        warn("Running as root: files will go to root's home. Run as your user instead.")

    args = [a.lower() for a in argv]
    if any(a in ("-h", "--help") for a in args):
        print(__doc__.strip())
        return 0
    if args == ["all"]:
        args = list(STEPS)
    bad = [a for a in args if a not in STEPS]
    if bad:
        err(f"Unknown step(s): {', '.join(bad)}  (choose from: {', '.join(STEPS)}, all)")
        return 2

    try:
        require_commands("sudo")
        setup = KaliSetup()
    except SetupError as e:
        err(str(e))
        return 1

    try:
        success = run_steps(setup, args) if args else (menu(setup) or True)
    except KeyboardInterrupt:
        print()
        warn("Interrupted")
        success = False
    finally:
        setup.cleanup()

    if setup.path_changed:
        warn("PATH updated. Run: source ~/.zshrc  (or open a new terminal)")
    return 0 if success else 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
