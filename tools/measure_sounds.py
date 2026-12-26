"""How loud each preset of FruityLang's own instruments is, into `studio/loud.json`.

Create puts a new part where that kind of part sits on a record the moment it is made: it can only
do that if it knows how loud the sound is. Each preset plays a phrase of its kind (a bass low, a
pad as chords, a lead as a line), at the rack's usual volume, and is measured in LUFS.

    python tools/measure_sounds.py            all of them, in three processes
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parents[1] / "core"))

from fruitylang.studio import catalog, model, suite  # noqa: E402

OUT = HERE.parents[1] / "core" / "fruitylang" / "studio" / "loud.json"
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
HELD = {"Pads", "Strings", "Choir", "Orchestra", "Ambience"}
CHORDS = {"Chords", "Stabs", "Keys", "Pianos", "Organs"}
SHARE = 3


# still coming up when the phrase is over: these count as on long notes
SWELLS = {"Orchard": -22.0, "Third Act": -23.0}


def phrase(group: str) -> list[tuple[float, float, int, int]]:
    if group in LOW:
        return [(s, 3.5, n, 104) for s, n in ((0, 36), (4, 36), (10, 41), (16, 34), (24, 39))]
    if group in HELD:
        return [(s, 15.5, n + k, 84) for s, n in ((0, 57), (16, 53)) for k in (0, 4, 7)]
    if group in CHORDS:
        return [(s, 6, n + k, 92) for s, n in ((0, 57), (8, 57), (16, 53), (26, 55))
                for k in (0, 3, 7)]  # fmt: skip
    tune = (69, 72, 76, 74, 72, 67, 69, 64)
    return [(i * 4.0, 3.0, n, 92) for i, n in enumerate(tune)]


def work(share: int, out: Path) -> None:
    from fruitylang.studio.here import Here

    here, loud = Here(), {}
    every = [(p["name"], s) for p in suite.plugins() if p["kind"] == "instrument"
             and p["name"] != "Beatmaker" for s in p["presets"] if s["group"] != "Drums"]  # fmt: skip  # noqa: E501
    for plugin, s in every[share::SHARE]:
        name = f"{plugin}: {s['name']}"
        song = model.Project(tempo=120)
        song.rack.append(model.Instrument(name="Sound", sound=str(catalog.sound(name)), insert=1))
        song.patterns.append(model.Pattern(id="p", bars=2, roll={"0": phrase(s["group"])}))
        song.clips.append(model.Clip(id="c", pattern="p", lane=0, start=0, bars=2))
        x = here.render(song, 120.0, 44100)[: 4 * 44100]
        loud[name] = round(suite.measure(x[:, 0], x[:, 1], 44100)[0], 1)
        if plugin in SWELLS and loud[name] < -27:  # it is still coming up: as on long notes
            loud[name] = SWELLS[plugin]
    out.write_text(json.dumps(loud), encoding="utf-8")


def main() -> int:
    if len(sys.argv) == 3:
        work(int(sys.argv[1]), Path(sys.argv[2]))
        return 0
    parts = [OUT.with_suffix(f".{i}") for i in range(SHARE)]
    jobs = [subprocess.Popen([sys.executable, str(HERE), str(i), str(p)])
            for i, p in enumerate(parts)]  # fmt: skip
    if any([j.wait() for j in jobs]):
        return 1
    loud = {k: v for p in parts for k, v in json.loads(p.read_text(encoding="utf-8")).items()}
    for p in parts:
        p.unlink()
    lines = ",\n".join(f"{json.dumps(k)}: {v}" for k, v in sorted(loud.items()))
    OUT.write_text("{\n" + lines + "\n}\n", encoding="utf-8")
    print(f"{len(loud)} sounds, {min(loud.values())} to {max(loud.values())} LUFS")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
