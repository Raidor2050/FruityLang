"""Puts the Android app out: a release of its own, and the button on the website.

    python tools/release_mobile.py notes.md     # the version is the one in mobile/app/start.js

It is never GitHub's "latest" release: that one belongs to Windows, where installed copies look
for their updates. Phones look at mobile.json on the website instead.
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_apk import apk, version

REPO = "Raidor2050/FruityLang"


def run(*cmd: str) -> str:
    done = subprocess.run(
        cmd, cwd=ROOT, check=True, capture_output=True, text=True, encoding="utf-8"
    )
    return done.stdout.strip()


def main(notes: str) -> None:
    name = version()[0]
    tag, app = f"mobile-v{name}", apk()
    page = ROOT / "site" / "index.html"
    text = page.read_text("utf-8")
    for pattern, new in (
        (r"(releases/download/)mobile-v[\d.]+(/FruityLang\.apk)", tag),
        (
            r'(<span id="android-version">)[^<]*(</span>)',
            f"Version {name}, {app.stat().st_size / 1e6:.1f} MB",
        ),
    ):
        text, n = re.subn(pattern, rf"\g<1>{new}\g<2>", text)
        if n != 1:
            raise SystemExit(f"nothing to fill in on the website for {new!r}")
    page.write_text(text, "utf-8", newline="\n")
    (ROOT / "site" / "mobile.json").write_text(
        json.dumps({"version": name}) + "\n", "utf-8", newline="\n"
    )
    run("git", "add", "site")
    if run("git", "status", "--porcelain", "--", "site"):
        run("git", "commit", "-m", f"Website: offers FruityLang for Android {name}", "--", "site")
    run("git", "push", "origin", "HEAD")
    head = run("git", "rev-parse", "HEAD")
    title = f"FruityLang for Android {name}"
    run(
        "gh",
        "release",
        "create",
        tag,
        str(app),
        "--repo",
        REPO,
        "--target",
        head,
        "--latest=false",
        "--title",
        title,
        "--notes-file",
        notes,
    )
    run("git", "fetch", "-q", "origin", "gh-pages")
    if run("git", "rev-parse", "HEAD:site") != run("git", "rev-parse", "origin/gh-pages^{tree}"):
        new = run(
            "git", "commit-tree", "HEAD:site", "-p", "origin/gh-pages", "-m", f"Website: {title}"
        )
        run("git", "push", "origin", f"{new}:refs/heads/gh-pages")
    print(f"out: https://github.com/{REPO}/releases/tag/{tag}")


if __name__ == "__main__":
    main(sys.argv[1])
