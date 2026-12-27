"""Measure the sounds picked for each genre and write down the fader each one needs.

    python tools/hear_shelves.py                  every genre
    python tools/hear_shelves.py --only trap lofi

A genre's own first song is taken, the sound put on its part, and four bars of that part rendered
alone with the genre's mix on it. How far that is from where the part belongs goes into
core/fruitylang/studio/shelves.txt behind the sound's name. Sounds that stay too quiet are said.
"""

from __future__ import annotations

import argparse
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import hear_scores as hs

from fruitylang.studio import export, scores
from fruitylang.studio.model import Project

FILE = Path(scores.__file__).with_name("shelves.txt")


def one(genre: str, part: str, names: list[str]) -> tuple[str, str, list[tuple[str, float, float]]]:
    from fruitylang.studio import edits, genres
    from fruitylang.studio.here import Here

    here, out = Here(), []
    some = [s for s in scores.of(genre) if s.notes.get(part)]
    s = some[0] if some else scores.of(genre)[0]
    keep = dict(s.sounds)
    for name in names:
        s.sounds = {**keep, part: name}
        mix, s.mix = s.mix, {k: v for k, v in s.mix.items() if k != part}
        p = edits.apply(Project(), genres.compose(genre, score=s.name, seed=1, key=s.key))
        s.mix = mix
        i = next((i for i, r in enumerate(p.rack) if hs.NAMES[i] == part), None)
        clip = next((c for c in p.clips if c.pattern == part and c.bars >= 2), None)
        if i is None or clip is None:
            out.append((name, 0.0, 0.0))
            continue
        q = p.model_copy(deep=True)
        q.clips = [clip.model_copy(update={"start": 0, "bars": min(4, clip.bars)})]
        q.automation, q.sections = [], []
        q.mixer["0"].effects.clear()
        alone = export.alone(q, i)
        for k in [k for k in alone.mixer if k not in ("0", str(p.rack[i].insert))]:
            del alone.mixer[k]
        tempo = float(p.tempo or s.tempo)
        got = hs.loudness(here.render(alone, tempo), tempo, min(4, clip.bars))
        want = hs.OTHER.get(genre, {}).get(part, hs.WANT[part])
        out.append((name, max(-12.0, min(12.0, want - got)), got - want))
    s.sounds = keep
    return genre, part, out


def main() -> None:
    ask = argparse.ArgumentParser()
    ask.add_argument("--only", nargs="*", default=[])
    ask.add_argument("--many", type=int, default=3)
    a = ask.parse_args()
    lines = FILE.read_text(encoding="utf-8").splitlines()
    jobs, genre = [], ""
    for line in lines:
        if line.startswith("= "):
            genre = line[2:]
        elif line and not line.startswith("#") and (not a.only or genre in a.only):
            part, _, rest = line.partition(" ")
            jobs.append((genre, part, [x.rpartition("=")[0] for x in rest.split("; ")]))
    done = {}
    with ProcessPoolExecutor(a.many) as pool:
        for g, part, some in pool.map(one, *zip(*jobs, strict=True)):
            done[g, part] = "; ".join(f"{n}={db:.1f}" for n, db, _ in some)
            low = [f"{n} {off:.0f}" for n, _, off in some if off < -12]
            print(g, part, len(some), "too quiet:" if low else "", *low, flush=True)
    genre, out = "", []
    for line in lines:
        genre = line[2:] if line.startswith("= ") else genre
        part = line.partition(" ")[0]
        out.append(f"{part} {done[genre, part]}" if (genre, part) in done else line)
    FILE.write_text("\n".join(out) + "\n", encoding="utf-8", newline="\n")


if __name__ == "__main__":
    sys.exit(main())
