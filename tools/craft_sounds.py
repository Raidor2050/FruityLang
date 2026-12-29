# ruff: noqa: E501
"""Measures every preset the way crafting.py listens, into `studio/crafted.json`.

New sounds are made to fit words like "darker than usual", so it has to know what is usual: each
preset plays one note and becomes a row of numbers. Run it again when presets are added.

    python tools/craft_sounds.py           every preset (about a minute)
    python tools/craft_sounds.py try       a sound for each trait, and whether it shows
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "core"))

from fruitylang.studio import crafting as C  # noqa: E402
from fruitylang.studio import suite, voices  # noqa: E402

OUT = HERE.parents[1] / "core" / "fruitylang" / "studio" / "crafted.json"


def measure() -> None:
    low = {v.full for part in C.LOW for v in voices.choices(part)}

    def one(at: tuple[str, tuple[int, int, str]]) -> tuple[str, list[float]] | None:
        name, (i, n, group) = at
        if group in voices.NOT_A_TUNE:
            return None
        note = 40 if name in low else 64
        h = C.hear(C.play(i, n, {}, note), note)
        return None if h["silent"] else (name, [round(h[f], 3) for f in C.FEATURES])

    with ThreadPoolExecutor(C.CREW) as crew:
        rows = dict(r for r in crew.map(one, C._where().items()) if r)
    OUT.write_text("{\n" + ",\n".join(f" {json.dumps(k)}: {json.dumps(v)}" for k, v in sorted(rows.items())) + "\n}\n",
                   encoding="utf-8")  # fmt: skip
    print(len(rows), "of", len(C._where()), "sounds", f"{OUT.stat().st_size / 1e3:.0f} KB")


def tryout() -> None:
    parts, bad = ("bass", "lead", "pad", "pluck"), 0
    for n, t in enumerate(C.HOW):
        part = parts[n % 4]
        at = time.monotonic()
        m = C.craft({t: 1.0}, part, seed=n, seconds=0.9)
        z = {f: (m.heard[f] - C.usual(part)[f][0]) / C.usual(part)[f][1] for f in C.FEATURES}
        goal = C.goals({t: 1.0})
        ok = all(z[f] * g > 0.25 for f, g in goal.items() if abs(g) >= 1)
        bad += not ok
        shows = " ".join(f"{f} {z[f]:+.1f}/{g:+.1f}" for f, g in goal.items())
        print(f"{'  ' if ok else '! '}{t:11}{part:6}{m.score:5.1f}  {shows}  peak {m.heard['peak']:.2f} off {m.heard['off']:+.0f}  {m.name}  <- {m.base}  {time.monotonic() - at:.1f} s")  # fmt: skip
    print(bad, "that don't show")


if __name__ == "__main__":
    tryout() if sys.argv[1:] == ["try"] else measure()
    assert suite.dll() is not None
