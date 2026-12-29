"""How full a finished song usually is, from the lows to the highs.

    python tools/measure_mixes.py          writes core/fruitylang/studio/mixes.json

One written song of every genre is heard the way `studio/mixread.py` hears the open one, and the
middle of them all is kept: that is what "more in the low mids than usual" is measured against.
"""

from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

import numpy as np

from fruitylang.studio import edits, genres, mixread, model, scores
from fruitylang.studio.roles import role

RAW = Path(__file__).resolve().parents[1] / "build" / "words" / "mixes_raw.json"
TO = Path(mixread.__file__).with_name("mixes.json")


def one(genre: str) -> tuple[str, dict[str, Any]]:
    s = scores.of(genre)[0]
    p = edits.apply(model.Project(), genres.compose(s.genre, score=s.name, seed=1, key=s.key))
    got = mixread.hear(p)
    for k, t in got["tracks"].items():
        t["name"] = mixread._named(p, int(k), t["chans"])  # pyright: ignore[reportPrivateUsage]
    return genre, got


def main() -> None:
    if sys.argv[1:] == ["card"]:  # from what was measured before
        return card(json.loads(RAW.read_text("utf-8")))
    every = [g for g in (sys.argv[1:] or list(genres.BY_ID)) if scores.of(g)]
    rows: list[dict[str, float]] = []
    raw: dict[str, Any] = {}
    with ProcessPoolExecutor(2) as crew:
        for genre, got in crew.map(one, every):
            m = got["master"]
            rows.append(m["bands"])
            raw[genre] = got
            RAW.write_text(json.dumps(raw), encoding="utf-8")
            shares = " ".join(f"{k} {10 * np.log10(v + 1e-4):6.1f}" for k, v in m["bands"].items())
            hid = ", ".join(f"{r['who']}<{r['by']} {r['much']}" for r in got["hides"][:4])
            print(f"{genre:11} {m['lufs']:6.1f} {m['peak']:5.1f}  {shares}  wide {m['wide']}"
                  f"  {hid}", flush=True)  # fmt: skip
    if len(rows) >= 8:
        card(raw)


def card(raw: dict[str, Any]) -> None:
    rows = [r["master"]["bands"] for r in raw.values()]
    out: dict[str, tuple[float, float]] = {}
    for place in rows[0]:
        db = 10 * np.log10(np.array([r[place] for r in rows]) + 1e-4)
        mid = float(np.median(db))
        far = float(np.percentile(np.abs(db - mid), 75))
        out[place] = round(float(10 ** (mid / 10)), 4), round(far, 2)
    loud: dict[str, list[float]] = {}
    for r in raw.values():
        for t in r["tracks"].values():
            name = t["name"].lower()
            kind = mixread.tune(name)
            kind = kind or role(name)
            if t["lufs"] > -60:
                loud.setdefault(kind, []).append(t["lufs"])
    sits: dict[str, tuple[float, float]] = {}
    for kind, some in loud.items():
        if len(some) >= 5 and kind != "effect":
            mid = float(np.median(some))
            far = float(np.percentile(np.abs(np.array(some) - mid), 75))
            sits[kind] = round(mid, 1), round(far, 1)
    TO.write_text(json.dumps({"bands": out, "sits": sits}), encoding="utf-8")
    print(out, sits)


if __name__ == "__main__":
    main()
