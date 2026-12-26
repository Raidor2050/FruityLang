"""Draw a small outline of every preset's real sound, for the sound picker.

    python tools/draw_waves.py            # play them all without a speaker, write waves.json
    python tools/draw_waves.py --check    # only say which presets the file doesn't have yet
    python tools/draw_waves.py some/FruityLangSound.dll    # with another build of the plugins

Run it after presets were added or changed and the plugins were built. An instrument plays a note
or a chord that suits its group, a kit plays one bar, an effect gets a chord and a kick and then
silence, so its tail shows.

waves.json is {plugin id: {preset name: text}}. The text is one letter per number, 0 to 61 in
`LETTERS`: 48 peaks, 48 averages (how full it is there), then how bright, wide, long and hard the
sound is. The page reads it in web/suite.js (lyWave).
"""

from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from itertools import pairwise
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_plugins
from check_plugins import LOW, RATE, ROOT, beatmaker, load, run

OUT = ROOT / "core" / "fruitylang" / "studio" / "waves.json"
LETTERS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
COLUMNS = 48
TEMPO = 120.0
SECONDS = 2.0  # one bar
HELD = 1.25  # how long the note is held, so what comes after it shows too
# these groups ring this many times longer, and so does their picture
LONG = {"Impacts": 3, "Braams": 3, "Rolls": 2, "Wobbles": 2}
DEEP = (*LOW, "Glides", "Growls", "Impacts")  # played on a low key
CHORD = ("Pads", "Keys", "Pianos", "Choir", "Strings", "Organs", "Arps", "Voices", "Ambience",
         "Orchestra")  # fmt: skip
# one bar for a kit: (eighth, key); 36 is the kick, 38 the snare, 42 the hat
BAR = ((0, 36), (0, 42), (1, 42), (2, 38), (2, 42), (3, 42), (4, 36), (4, 42), (5, 36), (6, 38),
       (6, 42), (7, 46))  # fmt: skip
Part = tuple[str, int, int, int]


def describe() -> list[dict[str, Any]]:
    return json.loads(load().lang_describe().decode("utf-8"))["plugins"]


def notes(plug: dict[str, Any], pre: dict[str, Any]) -> list[tuple[float, float, int]]:
    """(from, to, key), in seconds."""
    drum, bass = pre["group"] == "Drums", pre["group"] in DEEP
    held = [36] if bass else [60, 64, 67] if pre["group"] in CHORD else [60]
    if plug["id"] == "beatmaker":
        drum, held = beatmaker(plug, pre)
    out = [(0.0, HELD * LONG.get(pre["group"], 1), k) for k in held] if not drum else []
    if drum:
        step = SECONDS / 8
        out += [(at * step, (at + 0.8) * step, k) for at, k in BAR]
    return out


def play(d: Any, i: int, plug: dict[str, Any], n: int) -> Any:
    """One preset, SECONDS long or more, as [left, right]."""
    u = d.lang_new(i, RATE)
    try:
        d.lang_preset(u, n)
        if plug["kind"] == "effect":
            t = np.arange(int(RATE * SECONDS)) / RATE
            # a little wide already, or an effect that makes it wider wouldn't show
            chord = [
                sum(((t * f * by) % 1 - 0.5) for f in (220, 277.18, 329.63)) * 0.16
                for by in (1, 1.004)
            ]
            kick = np.sin(2 * np.pi * 52 * (t % 0.5)) * np.exp(-(t % 0.5) * 14) * 0.6
            y = (np.stack(chord) + kick) * np.clip((HELD - t) * 200, 0, 1)
            return run(d, u, y.astype(np.float32), 0.0, 1, TEMPO)
        plan = notes(plug, plug["presets"][n])
        whole = SECONDS * LONG.get(plug["presets"][n]["group"], 1)
        turns = sorted({0.0, whole} | {x for a, b, _ in plan for x in (a, b)})
        parts = []
        for a, b in pairwise(turns):
            for _, off, key in plan:
                if off == a:
                    d.lang_note(u, key, 0)
            for on, _, key in plan:
                if on == a:
                    d.lang_note(u, key, 0.85)
            size = round(b * RATE) - round(a * RATE)
            parts.append(run(d, u, np.zeros((2, size), np.float32), a * TEMPO / 60, 1, TEMPO))
        return np.concatenate(parts, axis=1)
    finally:
        d.lang_free(u)


def letters(x: Any) -> str:
    return "".join(LETTERS[round(float(v) * 61)] for v in np.clip(np.nan_to_num(x), 0, 1))


def outline(x: Any) -> str:
    """What waves.json says about a sound."""
    x = np.nan_to_num(x)
    mono, top = np.abs(x).max(0), float(np.abs(x).max())
    if top < 1e-5:
        return "0" * (COLUMNS * 2 + 4)
    cut = np.array_split(mono / top, COLUMNS)
    peaks = np.array([c.max() for c in cut])
    full = np.array([np.sqrt((c**2).mean()) for c in cut])
    # what it is like
    power = (np.abs(np.fft.rfft(x, axis=1)) ** 2).sum(0)
    hz = np.fft.rfftfreq(x.shape[1], 1 / RATE)
    power[hz < 25] = 0
    middle = float((power * hz).sum() / max(1e-12, power.sum()))
    bright = (np.log2(max(middle, 40.0)) - 5.3) / 7
    side, mid = ((x[0] - x[1]) ** 2).sum(), ((x[0] + x[1]) ** 2).sum()
    wide = np.sqrt(side / max(1e-12, side + mid)) / 0.7
    long = float(np.count_nonzero(full > 0.06)) / COLUMNS * x.shape[1] / RATE / SECONDS
    at = np.abs(mono[: RATE // 2]) / max(1e-9, float(mono[: RATE // 2].max()))
    quick = 1 - np.argmax(at > 0.5) / RATE / 0.12
    # rough: a lot of high end, or a lot far above its strongest tone, as in a driven 808
    above = min(1500.0, 5 * max(30.0, float(hz[int(power.argmax())])))
    rough = float(power[hz > above].sum() / max(1e-12, power.sum())) ** 0.5
    hard = 0.45 * np.clip(quick, 0, 1) + 0.55 * rough
    return letters(np.concatenate([peaks**0.8, full**0.8, [bright, wide, long, hard]]))


def draw(part: Part) -> list[tuple[str, str, str]]:
    dll, i, first, last = part
    check_plugins.DLL = Path(dll)
    d = load()
    plug = json.loads(d.lang_describe().decode("utf-8"))["plugins"][i]
    return [
        (plug["id"], plug["presets"][n]["name"], outline(play(d, i, plug, n)))
        for n in range(first, last)
    ]


def main() -> int:
    for other in (x for x in sys.argv[1:] if not x.startswith("-")):
        check_plugins.DLL = Path(other).resolve()
    plugs = describe()
    if "--check" in sys.argv:
        had = json.loads(OUT.read_text("utf-8")) if OUT.is_file() else {}
        gone = [f"{p['id']}: {s['name']}" for p in plugs for s in p["presets"]
                if s["name"] not in had.get(p["id"], {})]  # fmt: skip
        print("\n".join(gone) or "every preset has its outline")
        return 1 if gone else 0
    began = time.perf_counter()
    dll = str(check_plugins.DLL)
    parts = [(dll, i, n, min(n + 8, len(p["presets"]))) for i, p in enumerate(plugs)
             for n in range(0, len(p["presets"]), 8)]  # fmt: skip
    out: dict[str, dict[str, str]] = {p["id"]: {} for p in plugs}
    with ProcessPoolExecutor(6) as pool:
        for some in pool.map(draw, parts):
            for plug, name, text in some:
                out[plug][name] = text
    flat = [f"{p}: {n}" for p, all_ in out.items() for n, t in all_.items() if not t.strip("0")]
    # one plugin per line, so a change is easy to see
    lines = [f"{json.dumps(p)}: {json.dumps(v, ensure_ascii=False)}" for p, v in out.items()]
    OUT.write_text("{\n" + ",\n".join(lines) + "\n}\n", encoding="utf-8", newline="\n")
    print(f"{sum(map(len, out.values()))} outlines in {time.perf_counter() - began:.0f} s, "
          f"{OUT.stat().st_size // 1024} KB")  # fmt: skip
    if flat:
        print("silent:", ", ".join(flat))
    return 0


if __name__ == "__main__":
    sys.exit(main())
