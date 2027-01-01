"""Publish an update: every installed FruityLang then offers it.

    cd core
    uv run python ../tools/release.py 0.8.0              # bump, test, build, commit, tag, publish
    uv run python ../tools/release.py 0.8.0 --dry-run    # everything up to the publishing
    uv run python ../tools/release.py --folder           # only refresh "Install FruityLang"

The notes are the version's section in CHANGELOG.md (or [Unreleased]'s text). Needs the GitHub
CLI signed in (`gh auth login`) and a git remote called `origin`.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "core"
# FRUITY_DIST: another folder, so a FruityLang.exe that is open isn't replaced under itself
EXE = Path(os.environ.get("FRUITY_DIST") or ROOT / "dist") / "FruityLang.exe"
FOLDER = ROOT / "Install FruityLang"
LOOPMIDI = ROOT / ".vendor" / "loopMIDI" / "download" / "unzipped" / "loopMIDISetup.exe"
VERSIONED = {
    CORE / "fruitylang" / "__init__.py": r'(__version__ = ")[^"]+(")',
    CORE / "pyproject.toml": r'(?m)(^version = ")[^"]+(")',
    CORE / "uv.lock": r'(name = "fruitylang"\r?\nversion = ")[^"]+(")',
}


def run(*cmd: str, cwd: Path = ROOT) -> None:
    print("  " + " ".join(cmd), flush=True)
    subprocess.run(cmd, cwd=cwd, check=True)


def read(*cmd: str) -> str:
    return subprocess.run(
        cmd, cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8"
    ).stdout.strip()


def bump(version: str) -> None:
    for path, pattern in VERSIONED.items():
        text = path.read_bytes().decode("utf-8")
        new, n = re.subn(pattern, rf"\g<1>{version}\g<2>", text, count=1)
        if n != 1:
            raise SystemExit(f"no version found in {path}")
        path.write_bytes(new.encode("utf-8"))


def notes(version: str) -> str:
    text = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")
    m = re.search(rf"(?ms)^### {re.escape(version)}\b[^\n]*\n(.*?)(?=^##|\Z)", text)
    if not m or not m[1].strip():
        raise SystemExit(
            f"write a '### {version}' section in CHANGELOG.md first: it is what people see"
        )
    return m[1].strip()


def whole(version: str) -> None:
    """The program to hand out is the one that carries everything. Running it where it lies installs
    it there and leaves only its small starter under its name, so a copy is tried instead."""
    was = EXE.read_bytes()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as at:
        copy, to = Path(at) / "Try.exe", Path(at) / "app"
        copy.write_bytes(was)
        to.mkdir()
        done = subprocess.run([str(copy), "--unfold", str(to)], capture_output=True, timeout=300)
        new = to / "FruityLang.new.exe"
        if done.returncode or not new.is_file() or not (to / f"FruityLang-{version}").is_dir():
            raise SystemExit(f"{EXE} can't unpack itself as {version}: build it again")
        if read(str(new), "version") != version:
            raise SystemExit("the built exe reports another version")
    if EXE.read_bytes() != was:
        raise SystemExit(f"{EXE} changed while it was tried: build it again")


def card(version: str, text: str) -> Path:
    """What installed copies read to know there's something new (see fruitylang/update.py)."""
    out = ROOT / "build" / "latest.json"
    out.parent.mkdir(exist_ok=True)
    data = {
        "version": version,
        "notes": text[:4000],
        "url": f"https://github.com/Raidor2050/FruityLang/releases/download/v{version}/{EXE.name}",
        "size": EXE.stat().st_size,
        "sha256": hashlib.sha256(EXE.read_bytes()).hexdigest(),
    }
    out.write_text(json.dumps(data, indent=1), encoding="utf-8")
    return out


def site(version: str) -> None:
    """The website says which version it offers. Its download links always lead to the newest."""
    page = ROOT / "site" / "index.html"
    text = page.read_bytes().decode("utf-8")
    size = f"{round(EXE.stat().st_size / 1048576)} MB"
    ask = '.assets[] | select(.name == "FruityLang-Mac-arm64.dmg") | .size'
    dmg = read("gh", "release", "view", f"v{version}", "--json", "assets", "-q", ask)
    for pattern, new in (
        (r'(<span class="version">)[^<]*(</span>)', f"Version {version}"),
        (r'(<span id="size">)[^<]*(</span>)', size),
        (r'(<span id="mac-size">)[^<]*(</span>)', f"{round(int(dmg) / 1048576)} MB"),
    ):
        text, n = re.subn(pattern, rf"\g<1>{new}\g<2>", text)
        if not n:
            raise SystemExit(f"nothing to fill in on the website for {new!r}")
    page.write_bytes(text.encode("utf-8"))
    if read("git", "status", "--porcelain", "--", "site/index.html"):
        run("git", "commit", "-m", f"Website: offers {version}", "--", "site/index.html")
    run("git", "fetch", "-q", "origin", "gh-pages")
    if read("git", "rev-parse", "HEAD:site") != read("git", "rev-parse", "origin/gh-pages^{tree}"):
        message = f"Website: offers {version}"
        new = read("git", "commit-tree", "HEAD:site", "-p", "origin/gh-pages", "-m", message)
        run("git", "push", "origin", f"{new}:refs/heads/gh-pages")
    run("git", "push", "origin", "HEAD")


ASK_RUN = r'(.[0] // {}) | "\(.databaseId // "") \(.conclusion // "")"'


def wait_for_mac(tag: str, minutes: int = 90) -> None:
    """tools/mac_card.py makes the release the latest one when the Mac's files are in it."""
    asked = 0
    for _ in range(minutes * 2):
        if read("gh", "release", "view", tag, "--json", "isPrerelease") == '{"isPrerelease":false}':
            return
        look = ("gh", "run", "list", "-w", "mac.yml", "-b", tag, "-L", "1", "--json")
        run_id, _, how = read(*look, "databaseId,conclusion", "-q", ASK_RUN).partition(" ")
        if how == "failure" and asked < 3:  # often there is only no Mac free at that moment
            asked += 1
            run("gh", "run", "rerun", run_id, "--failed")
        time.sleep(30)
    raise SystemExit(f"{tag} waits for its Mac files: see the `mac` workflow on GitHub")


def make_folder() -> None:
    """Everything a new computer needs, in one folder to copy."""
    files = FOLDER / "files"
    files.mkdir(parents=True, exist_ok=True)
    shutil.copy2(EXE, FOLDER / "Install FruityLang.exe")
    if LOOPMIDI.is_file():  # for your own computers; never published (see its licence)
        shutil.copy2(LOOPMIDI, files / LOOPMIDI.name)
    digest = hashlib.sha256(EXE.read_bytes()).hexdigest()
    (FOLDER / "READ ME.txt").write_text(README.format(sha=digest), encoding="utf-8-sig")
    print(f"ready: {FOLDER}")


README = """INSTALL FRUITYLANG

1. Copy this whole folder to the new computer.
2. Double-click "Install FruityLang.exe" and press Install.
   If Windows shows "Windows protected your PC", choose More info, then Run anyway.
   (The app isn't code-signed, so Windows doesn't know it yet.)
3. If loopMIDI is missing, Windows asks once for permission. Say yes.

It finds FL Studio 21 and Claude Code by itself. If FL Studio is somewhere unusual, press
"Find it" next to FL Studio.

What it can't do for you:
 - install FL Studio 21. Install that first, and open it once.
 - sign in to Claude. Open a terminal, type "claude" and sign in with your own plan. Only the
   prompt needs it; everything else works without.

It needs the internet only for parts this PC is missing (Claude Code, and WebView2 on a few PCs).

Updates: FruityLang looks at GitHub and offers them under Settings.
Remove: Windows Settings > Apps > FruityLang. Your songs stay in your user folder.

IN THIS FOLDER
 Install FruityLang.exe     the program, which installs itself
                            SHA-256 {sha}
 files\\loopMIDISetup.exe    loopMIDI by Tobias Erichsen, unchanged and signed by him. It is free
                            for private use. Please don't pass this file on: send people to
                            tobias-erichsen.de instead. Without it, the installer gets it there.

Not affiliated with Image-Line. FL Studio is a trademark of Image-Line Software.
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Publish a FruityLang update on GitHub")
    ap.add_argument("version", nargs="?", help="e.g. 0.8.0")
    ap.add_argument("--dry-run", action="store_true", help="stop before anything is published")
    ap.add_argument("--folder", action="store_true", help="only refresh the install folder")
    a = ap.parse_args()
    if a.folder:
        make_folder()
        return 0
    if not a.version or not re.fullmatch(r"\d+\.\d+\.\d+", a.version):
        ap.error("give a version like 0.8.0")
    text = notes(a.version)
    if not a.dry_run:
        read("git", "remote", "get-url", "origin")
        read("gh", "auth", "status")
    bump(a.version)
    py = sys.executable
    run(py, "-m", "ruff", "check", ".", cwd=CORE)
    run(py, "-m", "pytest", "-q", cwd=CORE)
    run(py, str(ROOT / "tools" / "build_exe.py"), cwd=CORE)
    whole(a.version)
    make_folder()
    if a.dry_run:
        print(f"\nDry run: {a.version} is built and ready. Nothing was published.\n\n{text}")
        return 0
    tag = f"v{a.version}"
    run("git", "add", "-A")
    run("git", "commit", "-m", f"{a.version}: release")
    run("git", "tag", tag)
    run("git", "push", "origin", "HEAD", tag)
    installer = ROOT / "build" / "Install.FruityLang.exe"
    shutil.copy2(EXE, installer)  # the same program: under this name it installs itself
    files = [str(EXE), str(installer), str(card(a.version, text))]
    # not "the latest" yet: GitHub's Macs add their files first (.github/workflows/mac.yml), so
    # that the website's Mac button always leads somewhere
    run("gh", "release", "create", tag, *files, "--title", tag, "--notes", text, "--prerelease")
    wait_for_mac(tag)
    site(a.version)  # last, so the page never names a version nobody can download yet
    print(f"\n{a.version} is out. Installed copies offer it within a few hours.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
