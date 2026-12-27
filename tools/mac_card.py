"""Puts the Mac's files in a release, and tells installed Macs about them in its latest.json.

python3 tools/mac_card.py v0.38.0 FOLDER   (the `mac` workflow does it, after the release is made)
"""

from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path


def main(tag: str, folder: Path) -> None:
    files = sorted([*folder.glob("*.dmg"), *folder.glob("*.zip")])
    for _ in range(60):  # the release itself is made from the PC, about now
        if not subprocess.run(["gh", "release", "view", tag], capture_output=True).returncode:
            break
        time.sleep(20)
    subprocess.run(["gh", "release", "upload", tag, *map(str, files), "--clobber"], check=True)
    get = ["gh", "release", "download", tag, "-p", "latest.json", "-D", str(folder), "--clobber"]
    subprocess.run(get, check=True)
    card = folder / "latest.json"
    said = json.loads(card.read_text("utf-8"))
    base = said["url"].rsplit("/", 1)[0]
    said["mac"] = {
        f.stem.removeprefix("FruityLang-Mac-"): {
            "url": f"{base}/{f.name}",
            "size": f.stat().st_size,
            "sha256": hashlib.sha256(f.read_bytes()).hexdigest(),
        }
        for f in files
        if f.suffix == ".zip"
    }
    card.write_text(json.dumps(said, indent=1), "utf-8")
    subprocess.run(["gh", "release", "upload", tag, str(card), "--clobber"], check=True)
    # now everything is there: the website's links and installed copies may find it
    done = ["gh", "release", "edit", tag, "--prerelease=false", "--latest"]
    subprocess.run(done, check=True)
    print(json.dumps(said["mac"], indent=1))


if __name__ == "__main__":
    main(sys.argv[1], Path(sys.argv[2]))
