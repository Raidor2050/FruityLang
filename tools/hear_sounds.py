"""What each preset of FruityLang's own instruments sounds like, into `studio/heard.json`.

Create picks sounds by how they are described ("a warm wide pad", "something plucky and bright"),
so it has to know: each preset plays one long note, and this writes down how far off the key it is
(cents), how sure its pitch is, how bright, how fast it starts, how long it rings, how wide it is
and how rough. A preset more than a few cents off belongs back in plugins.txt.

    python tools/hear_sounds.py            all of them, in three processes, and what is out of tune
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from typing import Any

import numpy as np

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "core"))

from fruitylang.studio import catalog, model, suite  # noqa: E402

OUT = HERE.parents[1] / "core" / "fruitylang" / "studio" / "heard.json"
LOW = {
    "Subs",
    "808",
    "Basses",
    "Log Drums",
    "Glides",
    "Growls",
    "Impacts",
    "Rolls",
    "Rumbles",
    "Wobbles",
    "Braams",
}
SHARE = 3
RATE = 44100


def tuning(mono: Any, note: int) -> tuple[float, float]:
    """(cents off, how much of the sound is on the note's own harmonics)."""
    n = 1 << 18
    cut = mono[: int(1.6 * RATE)]
    mag = np.abs(np.fft.rfft(cut * np.hanning(len(cut)), n)) ** 2
    hz = RATE / n
    f0 = 440 * 2 ** ((note - 69) / 12)
    total = float(mag[int(25 / hz) :].sum()) + 1e-12
    cents, weight, on = 0.0, 0.0, 0.0
    for k in (0.25, 0.5, 1, 1.5, 2, 3, 4, 5, 6, 7, 8, 10, 12):
        f = f0 * k
        if f < 28 or f > 9000:
            continue
        a, b = int(f * 2 ** (-60 / 1200) / hz), int(f * 2 ** (60 / 1200) / hz) + 1
        band = mag[a:b]
        power = float(band.sum())
        on += power
        if k in (0.25, 0.5, 1, 2, 4, 8) and power > 0:
            at = float((band * np.arange(a, b)).sum() / power) * hz
            if at * 0.035 > 2:  # near the bottom a cent is finer than the picture
                cents += power * 1200 * np.log2(at / f)
                weight += power
    return (cents / weight if weight else 0.0), min(1.0, on / total)


def listen(x: Any, note: int) -> dict[str, float]:
    mono = x.mean(axis=1)
    off, sure = tuning(mono[int(0.12 * RATE) :], note)
    size = 512
    env = np.sqrt((mono[: len(mono) // size * size].reshape(-1, size) ** 2).mean(axis=1) + 1e-14)
    top = float(env.max())
    rise = int(np.argmax(env > top * 0.6)) * size / RATE
    late = float(env[int(1.6 * RATE / size) : int(1.9 * RATE / size)].mean()) / (top + 1e-9)
    spec = np.abs(np.fft.rfft(mono[: 2 * RATE])) ** 2
    f = np.fft.rfftfreq(2 * RATE, 1 / RATE)
    bright = float((spec * np.log2(np.maximum(f, 20) / 20)).sum() / (spec.sum() + 1e-12))
    side = (x[:, 0] - x[:, 1]) / 2
    wide = float(np.sqrt((side**2).mean() / ((mono**2).mean() + 1e-12)))
    return {
        "off": round(off, 1), "sure": round(sure, 2), "bright": round(bright, 2),
        "rise": round(rise, 3), "ring": round(late, 2), "wide": round(min(2.0, wide), 2),
    }  # fmt: skip


def work(share: int, out: Path) -> None:
    from fruitylang.studio.here import Here

    here, heard = Here(), {}
    every = [(p["name"], s) for p in suite.plugins() if p["kind"] == "instrument"
             and p["name"] != "Beatmaker" for s in p["presets"] if s["group"] != "Drums"]  # fmt: skip  # noqa: E501
    for plugin, s in every[share::SHARE]:
        name = f"{plugin}: {s['name']}"
        note = 45 if s["group"] in LOW else 69
        song = model.Project(tempo=120)
        song.rack.append(model.Instrument(name="Sound", sound=str(catalog.sound(name)), insert=1))
        song.patterns.append(model.Pattern(id="p", bars=1, roll={"0": [(0, 15.5, note, 96)]}))
        song.clips.append(model.Clip(id="c", pattern="p", lane=0, start=0, bars=1))
        heard[name] = listen(here.render(song, 120.0, RATE)[: 3 * RATE], note)
    out.write_text(json.dumps(heard), encoding="utf-8")


def main() -> int:
    if len(sys.argv) == 3:
        work(int(sys.argv[1]), Path(sys.argv[2]))
        return 0
    parts = [OUT.with_name(f"heard-{i}.json") for i in range(SHARE)]
    jobs = [subprocess.Popen([sys.executable, str(HERE), str(i), str(p)])
            for i, p in enumerate(parts)]  # fmt: skip
    if any([j.wait() for j in jobs]):
        return 1
    heard: dict[str, dict[str, float]] = {}
    for p in parts:
        heard |= json.loads(p.read_text(encoding="utf-8"))
        p.unlink()
    rows = [f" {json.dumps(k)}: {json.dumps(heard[k])}" for k in sorted(heard)]
    OUT.write_text("{\n" + ",\n".join(rows) + "\n}\n", encoding="utf-8")
    for name, h in sorted(heard.items(), key=lambda x: -abs(x[1]["off"])):
        if abs(h["off"]) > 6 and h["sure"] > 0.3:
            print(f"{h['off']:+7.1f} cents  sure {h['sure']:.2f}  {name}")
    print(len(heard), "sounds")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
