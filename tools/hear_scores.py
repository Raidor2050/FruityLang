"""Balance the genres' written songs by measuring them, and record a few bars of each.

    python tools/hear_scores.py                 every song: measure, then record
    python tools/hear_scores.py --only "Marea"  one of them
    python tools/hear_scores.py --record        only the recordings

Each part of a song's biggest section is rendered by itself and its loudness compared with where
that part belongs; the difference goes into core/fruitylang/studio/scores.txt as a "mix" line.
The recordings go to core/fruitylang/studio/hear (the ear button in the Sounds tab).
"""

from __future__ import annotations

import argparse
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "core"))

import numpy as np
import soundfile

from fruitylang.studio import edits, export, genres, model, scores, suite

RATE = 44100
# LUFS of each part alone, before the master
WANT = {"kick": -20.0, "snare": -21.5, "hat": -31.0, "open": -31.0, "perc": -34.0, "bass": -20.5,
        "chords": -24.0, "lead": -21.5, "pad": -30.0, "arp": -29.5, "counter": -28.0,
        "impact": -27.0, "crash": -29.0}  # fmt: skip
OTHER: dict[str, dict[str, float]] = {
    "trap": {"bass": -18.0, "kick": -20.5}, "drill": {"bass": -18.0, "kick": -20.5},
    "techno": {"lead": -24.0, "chords": -26.0, "kick": -18.5, "perc": -31.0},
    "trance": {"arp": -27.5, "kick": -19.0}, "house": {"chords": -22.5, "kick": -19.0},
    "lofi": {"kick": -21.0, "snare": -23.5, "chords": -22.5, "hat": -33.0},
    "boombap": {"kick": -19.0, "snare": -20.0}, "dnb": {"snare": -19.5, "bass": -19.5},
    "futurebass": {"chords": -21.5}, "amapiano": {"bass": -18.5, "perc": -31.0},
    "afrobeats": {"perc": -30.0}, "reggaeton": {"perc": -31.0, "snare": -20.0},
    "garage": {"kick": -20.0, "bass": -19.5, "perc": -32.0}, "jersey": {"kick": -18.5},
    "phonk": {"bass": -18.0, "lead": -20.5, "perc": -30.0},
    "afrohouse": {"kick": -19.5, "perc": -28.0, "chords": -25.5, "snare": -25.0},
    "rnb": {"kick": -21.0, "snare": -22.0, "chords": -22.5, "hat": -33.0},
    "disco": {"kick": -19.5, "bass": -19.5, "open": -29.0, "pad": -27.0},
    "dubstep": {"snare": -19.0, "bass": -18.0, "chords": -26.0},
    "cinematic": {"kick": -21.0, "perc": -25.0, "chords": -21.5, "pad": -26.0, "hat": -34.0},
}  # fmt: skip
LOUD = -11.0  # of the whole mix
NAMES = [*genres.DRUMS, "bass", "chords", "lead", *genres.MORE_OF.values()]


def song(s: scores.Score) -> tuple[model.Project, float]:
    p = edits.apply(model.Project(), genres.compose(s.genre, score=s.name, seed=1, key=s.key))
    return p, float(p.tempo or s.tempo)


def biggest(p: model.Project) -> model.Section:
    """The last full section with the hook in it."""

    def has(x: model.Section, what: str) -> bool:
        return any(c.pattern.startswith(what) and c.start == x.start for c in p.clips)

    return [x for x in p.sections if has(x, "beat") and has(x, "lead")][-1]


def cut(p: model.Project, start: float, bars: float) -> model.Project:
    q = p.model_copy(deep=True)
    q.clips = [
        c.model_copy(update={"start": c.start - start, "bars": min(c.bars, start + bars - c.start)})
        for c in q.clips if start <= c.start < start + bars
    ]  # fmt: skip
    q.automation, q.sections = [], []
    return q


def loudness(x: Any, tempo: float, bars: float) -> float:
    x = x[: int(bars * 240 / tempo * RATE)]
    return float(suite.measure(x[:, 0], x[:, 1], RATE)[0])


def one(name: str, measure: bool) -> tuple[str, dict[str, float], str]:
    from fruitylang.studio.here import Here

    here, said = Here(), ""
    s = next(x for x in scores.every() if x.name == name)
    mix = dict(s.mix)
    if measure:
        for turn in range(2):  # the second look sets the master for the new balance
            p, tempo = song(s)
            top = biggest(p)
            q = cut(p, top.start, 4)
            if turn == 0:
                q.mixer["0"].effects.clear()
                for i, r in enumerate(q.rack):
                    part = NAMES[i]
                    if part not in WANT:
                        continue
                    alone = export.alone(q, i)
                    for k in [k for k in alone.mixer if k not in ("0", str(r.insert))]:
                        del alone.mixer[k]
                    got = loudness(here.render(alone, tempo), tempo, 4)
                    want = OTHER.get(s.genre, {}).get(part, WANT[part])
                    if got > -60:
                        mix[part] = round(max(-9.0, min(12.0, mix.get(part, 0) + want - got)), 1)
                    said += f" {part} {got:.0f}"
                s.mix = mix
            else:
                got = loudness(here.render(q, tempo), tempo, 4)
                mix["master"] = round(mix.get("master", 0) + max(-3, min(4, LOUD - got)), 1)
                s.mix = mix
    p, tempo = song(s)
    top = biggest(p)
    bars = 4 if tempo < 100 else 8
    x = here.render(cut(p, top.start, bars), tempo)
    end = int(bars * 240 / tempo * RATE)
    got, x = loudness(x, tempo, bars), x[: end + RATE]
    x[end:] *= np.linspace(1, 0, len(x) - end)[:, None] ** 2
    file = scores.heard(s)
    file.parent.mkdir(exist_ok=True)
    with soundfile.SoundFile(file, "w", RATE, 2, compression_level=0.75) as f:
        for at in range(0, len(x), 65536):  # it can't take it all at once
            f.write(x[at : at + 65536])
    m = np.abs(np.fft.rfft(x.mean(1))) ** 2
    hz = np.fft.rfftfreq(len(x), 1 / RATE)
    bands = [m[(hz >= a) & (hz < b)].sum() / m.sum() for a, b in
             ((20, 120), (120, 500), (500, 2500), (2500, 16000))]  # fmt: skip
    said += f" | {got:.1f} LUFS, bands {[round(float(10 * np.log10(b + 1e-9))) for b in bands]}"
    return name, mix, f"{s.genre}/{name}:{said} | {file.stat().st_size // 1024} kB"


def main() -> None:
    ask = argparse.ArgumentParser()
    ask.add_argument("--only", nargs="*", default=[])
    ask.add_argument("--record", action="store_true")
    ask.add_argument("--many", type=int, default=3)
    a = ask.parse_args()
    names = [s.name for s in scores.every() if not a.only or s.name in a.only]
    path = Path(scores.__file__).with_name("scores.txt")
    with ProcessPoolExecutor(a.many) as pool:
        for name, mix, said in pool.map(one, names, [not a.record] * len(names)):
            print(said, flush=True)
            if a.record:
                continue
            text = path.read_text(encoding="utf-8")
            line = "mix " + " ".join(f"{k}={v:g}" for k, v in mix.items())
            at = re.search(rf"^= \w+ \| {re.escape(name)} \|.*\nform .*\n(mix .*\n)?", text, re.M)
            assert at
            head = at[0][: -len(at[1])] if at[1] else at[0]
            text = text[: at.start()] + head + line + "\n" + text[at.end() :]
            path.write_text(text, encoding="utf-8", newline="\n")


if __name__ == "__main__":
    main()
