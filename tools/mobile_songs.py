"""The phone's songs: FruityLang's own 42 (studio/scores.txt), as scenes for the fruit band.

    python tools/mobile_songs.py        # -> mobile/app/songs.json and mobile/app/levels.json

Every part is played alone by the phone's own sound core and measured, so a song is in balance
the moment it starts. Needs `python tools/build_mobile.py pc` first.
"""

from __future__ import annotations

import ctypes
import json
import math
import re
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "core"))

from fruitylang.studio import genres, kits, scores
from fruitylang.studio.edits import row_cells

APP = ROOT / "mobile" / "app"
ROLES = ("drums", "bass", "chords", "pad", "lead", "arp", "counter")
# how loud each of them is alone, in LUFS: what a mix is built on
SITS = {"drums": -17.0, "bass": -18.5, "chords": -22.5, "pad": -27.0, "lead": -21.5, "arp": -26.0,
        "counter": -24.0}  # fmt: skip
LIFT = {"lofi": ("drums", -1.5), "boombap": ("drums", 1.0), "techno": ("drums", 1.0),
        "cinematic": ("pad", 3.0), "trance": ("lead", 1.0), "dubstep": ("bass", 1.0)}  # fmt: skip
PAN = {"arp": 0.22, "counter": -0.2}
WHOLE_SONG = -13.0
F = ctypes.c_float
TRACKS = 12


def core() -> Any:
    d = ctypes.CDLL(str(ROOT / "build" / "mobile" / "pocket.dll"))
    i, dbl, s = ctypes.c_int, ctypes.c_double, ctypes.c_char_p
    d.pk_open.argtypes = [dbl, i]
    d.pk_catalog.restype = s
    d.pk_sound.argtypes = [i, i, i, s]
    d.pk_effect.argtypes = [i, i, i]
    d.pk_mix.argtypes = [i, i, F]
    d.pk_set.argtypes = [i, F]
    d.pk_bounce.argtypes = [s, s, dbl, i, i]
    d.pk_open(48000, 0)
    return d


def presets(catalog: list[dict[str, Any]]) -> dict[str, tuple[int, int]]:
    """ "Plugin: Preset" -> their numbers."""
    return {f"{p['name']}: {n[1] if isinstance(n, list) else n}": (p["i"], k)
            for p in catalog for k, n in enumerate(p["presets"])}  # fmt: skip


def fader(gain: float) -> float:
    return round(min(1.0, max(0.05, math.sqrt(gain / 2))), 3)


def notes(some: Any) -> list[list[float]]:
    return [[round(a, 2), round(b, 2), int(c), int(v)] for a, b, c, v in sorted(some)]


def song(s: scores.Score, named: dict[str, tuple[int, int]], levels: dict[str, float]
         ) -> dict[str, Any]:  # fmt: skip
    keys: dict[str, int] = {}
    kit = (0, 0)
    for part in genres.DRUMS:
        got, what, _ = kits._find(s.genre, part, s.kit, s.pieces.get(part, ""))
        pieces = kits._pieces(got)
        keys[part], kit = 36 + pieces.index(what), got[:2]

    def drums(beat: dict[str, str], steps: int) -> list[list[float]]:
        return notes((i, 1, keys[p], v) for p, row in beat.items()
                     for i, v in enumerate(row_cells(row, steps)) if v)  # fmt: skip

    _, echo, hall, _ = genres.MIX[s.genre]
    back = genres.MIXED[s.genre][3]
    tracks: list[dict[str, Any]] = []
    for role in ROLES:
        if role != "drums" and not s.notes.get(role):
            continue
        plugin, preset = kit if role == "drums" else named[s.sounds[role]]
        rev = {"drums": 0.05, "bass": 0, "chords": 0.2, "pad": 0.35, "lead": hall * 0.6,
               "arp": hall * 0.6, "counter": hall * 0.7}[role]  # fmt: skip
        ech = {"lead": echo * 0.7, "arp": echo * 0.8}.get(role, 0)
        pump = {"bass": back, "chords": back * 0.8, "pad": back, "arp": back * 0.5}.get(role, 0)
        t: dict[str, Any] = {"role": role, "p": plugin, "n": preset, "pan": PAN.get(role, 0),
                             "rev": round(rev, 2), "echo": round(ech, 2), "pump": round(pump, 2)}  # fmt: skip
        for part, name, mix in s.fx:
            if part != role or role == "drums":
                continue
            if name.startswith("Halo"):
                t["rev"] = round(min(0.6, t["rev"] + mix * 0.5), 2)
            elif name.startswith("Boomerang"):
                t["echo"] = round(min(0.6, t["echo"] + mix * 0.6), 2)
            elif "fx" not in t:
                t["fx"] = [*named[name], round(mix, 2)]
        tracks.append(t)

    def part(role: str, answer: bool = False) -> dict[str, Any] | None:
        name = f"{role}2" if answer and s.notes.get(f"{role}2") else role
        some = s.notes.get(name)
        return {"bars": s.bars[name], "notes": notes(some)} if some else None

    beat = {"bars": 2, "notes": drums(s.beat, 32)}
    light = {"bars": 2, "notes": drums(s.light, 32)}
    plans = [
        ("Main", {"drums": beat, "bass": part("bass"), "chords": part("chords"),
                  "pad": part("pad"), "lead": part("lead")}),
        ("Lift", {"drums": beat, "bass": part("bass", True), "chords": part("chords"),
                  "pad": part("pad"), "lead": part("lead", True), "arp": part("arp"),
                  "counter": part("counter")}),
        ("Verse", {"drums": light, "bass": part("bass"), "chords": part("chords"),
                   "arp": part("arp")}),
        ("Break", {"chords": part("chords"), "pad": part("pad"), "lead": part("lead"),
                   "counter": part("counter")}),
    ]  # fmt: skip
    ends = genres.ENDS.get(s.genre, genres.ENDS[""])
    fill = {p: r[: 32 - len(ends[p])] + ends[p] if p in ends else r
            for p, r in ((p, (r * 2)[:32]) for p, r in s.beat.items())}  # fmt: skip
    last = {"bars": 1, "notes": [[a - 16, b, c, v] for a, b, c, v in drums(fill, 32) if a >= 16]}

    form, seen = [], 0
    for word in s.form.split("|"):
        name, bars, plays = word.split()
        full = "B" in plays or ("k" in plays and "t" in plays)
        off: list[str] = []
        if "l" in plays:
            scene = 2
        elif not full and "k" not in plays and "t" not in plays:
            scene = 3
            off += [] if "m" in plays else ["lead", "counter"]
            off += [] if "c" in plays else ["chords", "pad"]
            if "b" in plays:  # only the bass, or with it: from the main part
                scene = 0
                off = ["drums", *([] if "m" in plays else ["lead"]),
                       *([] if "c" in plays else ["chords", "pad"])]  # fmt: skip
        else:
            scene = seen % 2 if "m" in plays else 0
            seen += "m" in plays
            off += [] if "b" in plays else ["bass"]
            off += [] if "c" in plays else ["chords", "pad"]
            off += [] if "m" in plays else ["lead"]
        form.append({"name": name, "scene": scene, "bars": int(bars), "off": off,
                     "fill": int("f" in plays or "u" in plays)})  # fmt: skip
    root, mode = s.root, s.key.split()[1]
    finish = genres.MIXED[s.genre][4]
    return {
        "genre": s.genre, "name": s.name, "about": s.about, "tempo": s.tempo, "root": root,
        "mode": mode, "swing": s.swing, "tracks": tracks, "finish": named[f"Cold Press: {finish}"][1],
        "scenes": [{"name": n, "parts": {r: p for r, p in ps.items() if p}} for n, ps in plans],
        "fill": last, "form": form,
    }  # fmt: skip


def trim(level: float) -> float:
    return 10 ** ((-22 - level) / 20)


def text(tracks: list[dict[str, Any]], scene: dict[str, Any], bars: int) -> bytes:
    out = [f"{bars * 4} 0 1"]
    for i, t in enumerate(tracks):
        p = scene["parts"].get(t["role"])
        if p:
            long = p["bars"] * 16
            out.append(f"{i} " + " ".join(
                f"{a + r},{b},{int(c)},{int(v)}" for r in range(0, bars * 16, long)
                for a, b, c, v in p["notes"] if a + r < bars * 16))  # fmt: skip
    return "\n".join(out).encode()


def balance(job: tuple[dict[str, Any], dict[str, float]]) -> dict[str, Any]:
    """Every part as loud as it should be, and the master pushed to where a song belongs."""
    import soundfile

    from fruitylang.studio import suite

    s, levels = job
    d = core()
    lift = LIFT.get(s["genre"])

    def heard(scene: int, only: int, bars: int = 2) -> float:
        d.pk_bounce(text(s["tracks"], s["scenes"][scene], bars), path.encode(), 0.4, 16, only)
        x, rate = soundfile.read(path, dtype="float32")
        return suite.measure(x[:, 0].copy(), x[:, 1].copy(), rate)[0]

    with tempfile.TemporaryDirectory(dir=ROOT / "build" / "mobile") as tmp:
        path = str(Path(tmp) / "a.wav")
        d.pk_set(0, s["tempo"])
        d.pk_set(6, 9)  # only the ceiling
        d.pk_set(7, 0)
        d.pk_set(1, 0.8)
        gains = []
        for i, t in enumerate(s["tracks"]):
            d.pk_sound(i, t["p"], t["n"], b"")
            for what, v in enumerate((0.25, t["pan"], t["rev"], t["echo"], 0)):
                d.pk_mix(i, what, v)
            d.pk_mix(i, 7, t["role"] == "drums")
            d.pk_effect(i, *(t["fx"][:2] if "fx" in t else (-1, 0)))
            d.pk_mix(i, 5, t["fx"][2] if "fx" in t else 1)
        for i, t in enumerate(s["tracks"]):
            scene = next(k for k, x in enumerate(s["scenes"]) if t["role"] in x["parts"])
            want = SITS[t["role"]] + (lift[1] if lift and lift[0] == t["role"] else 0)
            gains.append(
                0.25
                * 10
                ** (
                    (
                        want
                        - max(-60.0, heard(scene, i, 4 if t["role"] in ("lead", "counter") else 2))
                    )
                    / 20
                )
            )
        for i, t in enumerate(s["tracks"]):
            own = levels[f"{t['p']}/{t['n']}"]
            t["vol"] = fader(gains[i] / trim(own))
            d.pk_mix(i, 0, 2 * t["vol"] ** 2 * trim(own))
            d.pk_mix(i, 4, t["pump"])
        push, now = 0.0, 0.0
        d.pk_set(6, s["finish"])
        for _ in range(3):
            d.pk_set(7, push / 18)
            now = heard(1, -1)
            if abs(WHOLE_SONG - now) < 0.4:
                break
            push = min(16.0, max(0.0, push + (WHOLE_SONG - now) * 1.1))
        s["push"] = round(push / 18, 3)
        s["loud"] = round(now, 1)
    return s


def kits_heard(job: tuple[int, int]) -> float:
    """How loud a drum kit is, on a beat every kit gets."""
    import soundfile

    from fruitylang.studio import suite

    d = core()
    d.pk_set(6, 9), d.pk_set(7, 0), d.pk_set(1, 0.8), d.pk_set(0, 110)
    d.pk_sound(0, *job, b"")
    for what, v in enumerate((0.25, 0, 0, 0, 0)):
        d.pk_mix(0, what, v)
    beat = " ".join(f"{a},1,{36 + k},{v}" for k, row in ((0, "0 6 10"), (3, "4 12"), (6, "0 2 4 6 8 10 12 14"))
                    for a in row.split() for v in (100 if k < 6 else 80,))  # fmt: skip
    with tempfile.TemporaryDirectory(dir=ROOT / "build" / "mobile") as tmp:
        path = str(Path(tmp) / "a.wav")
        d.pk_bounce(f"4 0 1\n0 {beat}".encode(), path.encode(), 0.2, 16, 0)
        x, rate = soundfile.read(path, dtype="float32")
        return round(suite.measure(x[:, 0].copy(), x[:, 1].copy(), rate)[0] + 12.04 - 5, 1)


def main() -> None:
    catalog = json.loads(core().pk_catalog())
    loud = json.loads((ROOT / "core/fruitylang/studio/loud.json").read_text("utf-8"))
    named = presets(catalog)
    levels = {f"{p}/{n}": loud.get(name, -22.0) for name, (p, n) in named.items()}
    fx = {p["i"] for p in catalog if p["fx"]}
    missing = [n for n in named if n not in loud and named[n][0] not in fx]
    if sys.argv[1:] != ["draft"]:
        with ProcessPoolExecutor(3) as pool:
            for n, v in zip(
                missing, pool.map(kits_heard, [named[n] for n in missing], chunksize=8), strict=True
            ):
                levels["{}/{}".format(*named[n])] = v if v > -45 else -22.0
    every = [song(s, named, levels) for s in scores.every()]
    if sys.argv[1:] == ["draft"]:
        done = [{**s, "push": 0.2, "loud": 0.0, "tracks": [{**t, "vol": 0.5} for t in s["tracks"]]}
                for s in every]  # fmt: skip
    else:
        with ProcessPoolExecutor(3) as pool:
            done = list(pool.map(balance, [(s, levels) for s in every]))
    for s in done:
        print(f"{s['genre']:11} {s['name']:24} {s.pop('loud'):6} LUFS, push {s['push'] * 18:4.1f}  "
              + " ".join(f"{t['role'][:2]}{t['vol']:.2f}" for t in s["tracks"]))  # fmt: skip
    about = [{"id": g.id, "name": g.name, "about": g.about, "tempo": g.tempo, "scale": g.scale,
              "beat": g.beat, "bass": g.bass, "chords": g.chords, "lead": g.lead,
              "seventh": g.seventh, "swing": g.swing, "progression": g.progression}
             for g in genres.GENRES]  # fmt: skip
    dump = json.dumps({"genres": about, "songs": done}, separators=(",", ":"))
    dump = re.sub(r"(\d)\.0(?=[,\]}])", r"\1", dump)
    (APP / "songs.json").write_text(dump, "utf-8")
    by: dict[str, list[int]] = {}
    for p in catalog:
        by[str(p["i"])] = [round(-10 * levels[f"{p['i']}/{n}"]) for n in range(len(p["presets"]))]
    (APP / "levels.json").write_text(json.dumps(by, separators=(",", ":")), "utf-8")
    print(len(done), "songs,", len(dump) // 1024, "KB;", len(missing), "kits measured")


if __name__ == "__main__":
    main()
