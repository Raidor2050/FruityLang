"""FL's own plugins, as FruityLang has them: their knobs, and a sound of our own that stands in.

Reeverb, Delay, Limiter, Sytrus and the rest only exist inside FL. So that the app needn't wait for
FL, or show FL's window, it knows them itself:

* `stock.json` has their knobs, where every preset has them, and FL's words for the values. It was
  read from FL Studio 21. What FL tells about others is added to the user's own copy (`learn`).
* `stand` says which of our effects, turned how, comes nearest. FruityLang plays the song with
  those. FL plays the song with its own.

A song keeps a turned knob as `knobs[number]`, 0 to 1. FL is told at once when it has the song, and
otherwise as soon as it opens it (`Project.owed`, see files.py).
"""

# pyright: basic
from __future__ import annotations

import itertools
import json
import logging
import math
import re
import threading
from functools import cache
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home
from fruitylang.studio import suite

log = logging.getLogger("fruitylang.stock")

SHOWN = 32  # knobs at a time, as FL's script answers
Knobs = dict[str, float]
Row = dict[str, Any]
Stand = tuple[str, Knobs]  # one of our effects, or "stand" (plugins/src/stand.cpp), and its knobs

_lock = threading.Lock()


def _own() -> Path:
    return fruity_home() / "cache" / "stock.json"


@cache
def _bundled() -> dict[str, Row]:
    try:
        text = Path(__file__).with_name("stock.json").read_text(encoding="utf-8")
        return json.loads(text)
    except (OSError, ValueError) as e:
        log.warning("FL's plugins aren't known: %s", e)
        return {}


@cache
def _learned() -> dict[str, Row]:
    try:
        return dict(json.loads(_own().read_text(encoding="utf-8")))
    except (OSError, ValueError, TypeError):
        return {}


def about(key: str) -> Row | None:
    return _bundled().get(key) or _learned().get(key)


def what(sound: str, name: str = "") -> tuple[str, str] | None:
    """(plugin, preset) of a sound or an effect's name, when it's one of FL's. The preset file
    says it by its place: ".../Fruity Reeverb 2/Drum Room.fst", ".../Sytrus/Pad/Choir.fst"."""
    if sound:
        low = sound.replace("\\", "/")
        if not low.lower().endswith(".fst") or suite.what(sound) is not None:
            return None
        parts = [Path(low).stem, *(p.name for p in list(Path(low).parents)[:3])]
        keys = [p.lower() for p in parts]
        for i, k in enumerate(keys):
            if about(k):
                return k, "/".join(reversed(keys[:i]))
        if m := re.search(r"/plugin presets/(?:generators|effects)/([^/]+)/(.+)\.fst$", low, re.I):
            return m[1].lower(), m[2].lower()
        plugin = parts[0] if "plugin database" in low.lower() else parts[1]
        return plugin.lower(), "" if plugin == parts[0] else keys[0]
    key = name.split(":")[0].strip().lower()
    return (key, "") if about(key) else None


def _preset(key: str, preset: str) -> dict[str, float]:
    got: list[float] = []
    for source in (_bundled(), _learned()):
        rows = (source.get(key) or {}).get("presets", {})
        got = rows.get(preset) or rows.get(preset.split("/")[-1]) or got
    names = (about(key) or {}).get("knobs", [])
    # FL says a few outside 0 to 1, for knobs it doesn't show
    return {str(k[0]): max(0.0, min(1.0, float(v))) for k, v in zip(names, got, strict=False)}


def known(key: str, preset: str) -> bool:
    """Do we know where this preset has every knob?"""
    return bool(_preset(key, preset))


def values(key: str, preset: str, moved: Knobs) -> Knobs:
    """Where every knob stands."""
    base = {**_preset(key, ""), **_preset(key, preset)}  # some presets were read less far
    return {**base, **{k: v for k, v in moved.items() if k.isdigit()}}


def text(key: str, n: str, v: float) -> str:
    """The value in FL's words, between the places it was read at."""
    p = about(key) or {}
    said = p.get("words", {}).get(n)
    if not said:
        return f"{round(v * 100)}%"
    i = min(len(said) - 2, max(0, int(v * (len(said) - 1))))
    part = v * (len(said) - 1) - i
    a, b = str(said[i]), str(said[i + 1])
    x, y = re.search(r"-?\d+(?:\.\d+)?", a), re.search(r"-?\d+(?:\.\d+)?", b)
    shape_a = a.replace(x[0], "#", 1) if x else a
    shape_b = b.replace(y[0], "#", 1) if y else b
    if not x or not y or shape_a != shape_b or a.count(":"):
        return a if part < 0.5 else b
    places = len(x[0].split(".")[1]) if "." in x[0] else 0
    value = float(x[0]) + (float(y[0]) - float(x[0])) * part
    return shape_a.replace("#", f"{value:.{min(places, 2)}f}", 1)


def params(
    key: str, preset: str, moved: Knobs, start: int = 0, find: str = "", most: int = SHOWN
) -> dict[str, Any] | None:
    """Its knobs the way FL's script lists them. None when FL has to be asked."""
    p = about(key)
    if p is None or not p["knobs"]:
        return None
    now, out, more = values(key, preset, moved), [], None
    for n, name in p["knobs"]:
        if n < start or find.lower() not in name.lower():
            continue
        if len(out) == most:
            more = n
            break
        v = now.get(str(n), 0.5)
        out.append({"param": n, "name": name, "value": round(v, 4), "text": text(key, str(n), v)})
    worded(key, out)
    sure = known(key, preset)
    return {"key": key, "plugin": p["name"], "count": len(p["knobs"]), "params": out, "more": more,
            "sure": sure}  # fmt: skip


def worded(key: str, rows: list[Row]) -> None:
    """FL's words for eleven places along each knob, so a page can say them while it turns."""
    said = (about(key) or {}).get("words", {})
    for r in rows:
        if w := said.get(str(r["param"])):
            r["words"] = w


def learn(key: str, preset: str, name: str, rows: list[Row], start: int, whole: bool) -> None:
    """What FL said about a plugin we didn't know, or a preset. Kept for the next time."""
    if start or not whole or not rows or known(key, preset):
        return
    with _lock:
        mine = _learned()
        p = mine.setdefault(key, {"name": name, "knobs": [], "presets": {}, "words": {}})
        p["knobs"] = p["knobs"] or [[int(r["param"]), str(r["name"])] for r in rows]
        now = {int(r["param"]): float(r["value"]) for r in rows}
        p["presets"][preset] = [now.get(int(k[0]), 0.5) for k in p["knobs"]]
        try:
            _own().parent.mkdir(parents=True, exist_ok=True)
            _own().write_text(json.dumps(mine), encoding="utf-8")
        except OSError as e:
            log.info("not kept: %s", e)


# ── FL's calls for a change ───────────────────────────────────────────────


def moves(
    index: int, slot: int, was: tuple[str, Knobs], now: tuple[str, Knobs]
) -> list[tuple[str, dict[str, Any]]] | None:
    """What to turn in FL to go from one to the other. None: FL has to load it again."""
    a, b = what(was[0]), what(now[0])
    if a is None or b is None or a[0] != b[0]:
        return None if was[0] != now[0] else []
    if a[1] != b[1]:  # another preset: by its knobs when they are all there is to it
        if a[0] not in ALL_KNOBS or not (known(*a) and known(*b)):
            return None
        old, new = values(*a, was[1]), values(*b, now[1])
    else:
        old, new = dict(was[1]), dict(now[1])
        for k in old.keys() - new.keys():  # back to how the preset has it
            v = _preset(*a).get(k)
            if v is None:
                return None
            new[k] = v
    args = {"index": index, "slot": slot}
    return [
        ("plugin.set", {**args, "param": int(k), "value": v})
        for k, v in new.items()
        if k.isdigit() and abs(old.get(k, -1.0) - v) > 1e-5
    ]


# ── which of our effects comes nearest, turned how ────────────────────────


def _norm(kind: str, lo: float, hi: float, v: float) -> float:
    if kind == "exp":
        n = math.log(max(v, 1e-9) / lo) / math.log(hi / lo)
    elif kind == "cube":
        n = max(0.0, (v - lo) / (hi - lo)) ** (1 / 3)
    else:
        n = (v - lo) / (hi - lo)
    return max(0.0, min(1.0, n))


@cache
def _scales(unit: str) -> dict[str, tuple[str, float, float]]:
    if unit == "stand":
        return {r[0]: (r[1], r[2], r[3]) for r in suite.stands()}
    p = suite.by_name(unit)
    out = {k["id"]: (k["kind"], float(k["lo"]), float(k["hi"])) for k in (p or {})["params"]}
    lists = {k["id"]: len(k["list"].split(",")) for k in (p or {})["params"] if k.get("list")}
    return {**out, **{k: ("lin", 0.0, float(max(1, n - 1))) for k, n in lists.items()}}


def _turned(unit: str, **real: float) -> Stand:
    scales = _scales(unit)
    return unit, {k: _norm(*scales[k], v) for k, v in real.items()}


class _At:
    """One plugin's knobs by name: as they stand (0 to 1), or as FL says their value."""

    def __init__(self, key: str, preset: str, moved: Knobs) -> None:
        self.key, self.now = key, values(key, preset, moved)
        knobs = (about(key) or {})["knobs"]
        self.n = {name.lower(): str(n) for n, name in reversed(knobs)}
        for n, name in knobs:  # the second one of a name: "type:2"
            if self.n[name.lower()] != str(n):
                self.n.setdefault(f"{name.lower()}:2", str(n))

    def __call__(self, name: str, other: float = 0.0) -> float:
        return self.now.get(self.n.get(name.lower(), ""), other)

    def real(self, name: str, other: float) -> float:
        """In its own unit: Hz, seconds, dB. Between two readings, in a straight line."""
        n = self.n.get(name.lower(), "")
        said = (about(self.key) or {}).get("words", {}).get(n)
        if not said or n not in self.now:
            return other
        x = max(0.0, min(1.0, self.now[n])) * (len(said) - 1)
        i = min(len(said) - 2, int(x))
        a, b = _number(said[i]), _number(said[i + 1])
        if a is None and b is None:
            return other
        a, b = b if a is None else a, a if b is None else b
        return float(a + (b - a) * (x - i))  # type: ignore[operator]


def _number(s: str) -> float | None:
    if "INF" in s.upper() or "-oo" in s:
        return -80.0
    if s.lower() == "off":
        return None
    pair = re.match(r"\s*([\d.]+)\s*:\s*([\d.]+)", s)
    if pair:
        return float(pair[1]) / max(0.01, float(pair[2]))
    m = re.search(r"-?\d+(?:\.\d+)?", s)
    if m is None:
        return None
    v, unit = float(m[0]), s[m.end() :].strip().lower()
    return v * 1000 if unit.startswith("khz") else v / 1000 if unit.startswith("ms") else v


def _db(level: float) -> float:
    return -80.0 if level <= 0.0001 else 20 * math.log10(level)


def _wet(dry: float, wet: float) -> float:
    """Our effects have one mix knob: both full in the middle."""
    if dry <= 0.001 and wet <= 0.001:
        return 0.0
    return 0.5 * wet / dry if wet <= dry else 1 - 0.5 * dry / wet


def _tone(hz: float) -> float:
    return max(0.0, min(1.0, math.log(max(hz, 200) / 700) / math.log(20000 / 700)))


# the lengths Boomerang can have, in beats
ECHOES = [2, 1.5, 1, 0.75, 2 / 3, 0.5, 1 / 3, 0.25]


def _echo(beats: float) -> int:
    return min(range(len(ECHOES)), key=lambda i: abs(math.log(ECHOES[i] / max(beats, 0.01))))


def _line(x: float, *dots: tuple[float, float]) -> float:
    """Straight between the places it was measured at."""
    for (a, y), (b, z) in itertools.pairwise(dots):
        if x <= b:
            return y + (z - y) * max(0.0, (x - a) / (b - a))
    return dots[-1][1]


def _fader(v: float) -> float:
    """A volume knob of FL's in dB: 0.8 is as it was."""
    dots = (0, -80), (0.1, -36), (0.3, -16.7), (0.6, -6.2), (0.8, 0), (1, 5.6)
    return _line(v, *dots)


# How FL Studio 21 itself sounds: noise through each effect, rendered by FL and compared.


def _reverb(k: _At) -> Stand:
    old = k.key == "fruity reeverb"  # says nothing about its values: the second has the same
    size, sep = k("Room size", 0.5), k("Stereo separation", 0.5)
    wet = k("Reverb") * 2.2 if old else k("Wet level") / 0.8 * 1.2
    return _turned(
        "halo", size=0.15 + size * 0.85, mix=_wet(k("Dry") if old else k("Dry level") / 0.8, wet),
        decay=1.3 * (0.1 + 19.9 * k("Decay") if old else k.real("Decay time", 1.5)),
        pre=k("Predelay") if old else k.real("Predelay", 0.0),
        tone=_tone(500 + 21600 * min(k("High cut", 1), k("High damping", 1))),
        locut=max(20.0, 3000 * k("Low cut")), width=min(1.0, 2 - 2 * sep), shimmer=0, duck=0,
        move=0.2 + 0.6 * k("Mod Depth"),
    )  # fmt: skip


def _luxe(k: _At) -> Stand:
    on = k("Toggle reverb", 1) > 0.5
    dry, wet = (10 ** (k.real(f"Output {x} level", 0) / 20) for x in ("dry", "wet"))
    return _turned(
        "halo", mix=_wet(dry, wet * 1.05 if on else 0), decay=k.real("Reverb decay", 4),
        size=0.3 + k("Reverb size") * 0.7, pre=k.real("Reverb pre-delay", 0.01),
        tone=0.35 + k("Reverb brightness") * 0.6, locut=max(20, k.real("Input low cut", 20)),
        shimmer=k("Feedback gain") if k("Toggle feedback") > 0.5 else 0, duck=0,
        freeze=k("Reverb freeze mode") > 0.5, width=min(1, k.real("Output stereo width", 1)),
    )  # fmt: skip


def _delay3(k: _At) -> Stand:
    beats = k("Time", 0.25) * 16 / 4  # in steps, up to 16
    ping, lines = 0.5 <= k("Delay type", 0.33) < 0.85, k("Delay type") < 0.85
    wet = k("Output wet", 1) * k("Input wet", 1) if lines else 0
    return _turned(
        "boomerang", mix=_wet(k("Output dry", 1), wet), time=_echo(beats), cross=float(ping),
        fb=min(0.97, k("Feedback level", 0.5) * 1.25), smear=k("Diffusion level") * 0.6,
        tone=_tone(k.real("Feedback cutoff", 20000)), wow=k("Modulation time") * 0.3, duck=0,
        grit=k("Distortion") * 0.6,
    )  # fmt: skip


def _delay2(k: _At) -> Stand:
    two = k.key == "fruity delay 2"
    beats = k("Time", 0.19) * 4 if two else (1 + k("Steps") * 15) / 4
    ping = k("Feedback mode") > 0.7 if two else k("Mode") > 0.6
    wet, dry = k("Input volume" if two else "Input", 0.5), k("Dry level", 0.8) if two else 0.8
    return _turned(
        "boomerang", mix=_wet(dry, wet), time=_echo(beats), cross=float(ping), duck=0,
        fb=min(0.97, k("Feedback level" if two else "Feedback", 0.5) * 1.1), grit=0, wow=0,
        tone=0.15 + 0.85 * k("Cutoff freq" if two else "Cutoff", 1),
    )  # fmt: skip


def _filter(k: _At) -> Stand:
    v, r = k("Cutoff frequency", 1), k("Resonance")
    cut = math.exp(_line(
        v, (0, 2.3), (0.1, 4.69), (0.2, 5.58), (0.3, 6.18), (0.45, 6.91), (0.5, 7.13), (0.6, 7.45),
        (0.8, 8.34), (1, 9.7),
    ))  # fmt: skip
    q = _line(r, (0, 0.95), (0.2, 1.2), (0.4, 1.5), (0.6, 2), (0.8, 2.9), (1, 4.8))
    return _turned(
        "stand", cut=cut, res=q, lp=k("Low pass", 1) ** 2, bp=k("Band pass") ** 2,
        hp=k("High pass") ** 2, twice=k("X 2") > 0.5,
    )  # fmt: skip


def _fast_lp(k: _At) -> Stand:
    v, r = k("Cutoff", 1), min(1, k("Resonance") * 3)
    soft = 8.3 * math.exp(7.1 * v)  # without resonance one gentle slope, which two far apart make
    cut = math.sqrt(soft * 21000)
    q = cut / (soft + 21000)
    return _turned("stand", cut=cut * (soft * 3.7 / cut) ** r, res=q + r * 7 * k("Resonance"), lp=1,
                   mix=min(1.0, (1 - v) / 0.04))  # fmt: skip


def _free(k: _At) -> Stand:
    kind = [1, 2, 3, 4, 5, 6, 7][min(6, round(k("Type") * 6))]
    return _turned(
        "stand", t1=kind, f1=k.real("Frequency", 1000), g1=k.real("Gain", 0),
        q1=0.13 + k("Q") * 20 if kind < 5 else 0.4 + k("Q") * 4,
    )  # fmt: skip


def _width(octaves: float) -> float:
    return 1 / (2 * math.sinh(math.log(2) / 2 * octaves))


def _eq(k: _At) -> Stand:
    two, real = k.key.endswith("2"), {}
    for i in range(1, 8):
        kind, w = round(k(f"Band {i} type", 0.857) * 7), k(f"Band {i} width", 0.39)
        if not two:  # the first counts the other way round
            w = min(1.0, 1.25 * math.exp(-3.6 * w - 1.4 * w * w))
        hz = 20 * 1000 ** k(f"Band {i} freq") if two else k.real(f"Band {i} freq", 1000)
        if kind in (5, 7):
            q = 1.3 - 0.95 * w
        else:
            q = min(20, 0.16 * max(w, 0.05) ** -1.8) if kind < 4 else _width(5.05 * w + 0.05)
        gain = (k(f"Band {i} level", 0.5) - 0.5) * 36
        real |= {f"t{i}": kind, f"f{i}": hz, f"g{i}": gain, f"q{i}": q}
    level = k("Main level", 0.5)
    return _turned("stand", **real, out=(level - 0.5) * 36 if two else _db(level * 2))


def _eq7(k: _At) -> Stand:
    real: dict[str, float] = {}
    for i, hz in enumerate((63, 250, 500, 1500, 3000, 5000, 8000), 1):
        kind = 5 if i == 1 else 7 if i == 7 else 6
        real |= {f"t{i}": kind, f"f{i}": hz, f"q{i}": 0.8 if kind == 6 else 0.45}
        real[f"g{i}"] = (k(f"Band {i} level", 0.5) - 0.5) * 36
    return _turned("stand", **real)


def _bass(k: _At) -> Stand:
    return _turned("stand", t1=5, f1=20 + 75 * k("Frequency", 0.5), g1=13 * k("Amount"), q1=1.15)


def _compressor(k: _At) -> Stand:
    knee = [0, 6, 7, 15][round(k("Type") * 7) % 4]
    return _turned(
        "stand", thr=k.real("Threshold", 0), ratio=max(1, k.real("Ratio", 1)), knee=knee,
        att=k.real("Attack", 0.015), rel=k.real("Release", 0.2), up=k.real("Gain", 0),
    )  # fmt: skip


def _limiter(k: _At) -> Stand:
    return _turned(  # its compressor goes by how loud it is, not by the peaks: 6 dB later
        "stand", pre=k.real("Gain", 0), clip=k.real("Soft saturation threshold", 0),
        top=k.real("Limiter ceiling", 0), let=k.real("Limiter release time", 0.09),
        thr=min(0, k.real("Comp threshold", 0) + 6), ratio=max(1, k.real("Comp ratio", 1)),
        knee=max(0, k("Comp knee", 0.5) - 0.5) * 24, att=k.real("Comp attack time", 0),
        rel=k.real("Comp release time", 0.25),
    )  # fmt: skip


def _clipper(k: _At) -> Stand:
    return _turned("stand", clip=k.real("Threshold", 0), out=2.1 * _db(k("Post gain", 0.8) / 0.8))


def _level(k: _At) -> Stand:
    pan = k("Balance" if k.key == "fruity balance" else "Panning", 0.5) * 2 - 1
    if k.key == "fruity balance":
        pan = math.copysign(1 - (1 - abs(pan)) ** 1.48, pan)
    wide = 2 - 2 * k("Stereo separation", 0.5)
    return _turned("stand", pan=pan, out=_fader(k("Volume", 0.8)), wide=wide)


def _dirt(k: _At) -> Stand:
    if k.key == "fruity fast dist":
        drive = 0.15 + 0.6 * k("Pre amp", 0.5) + 0.3 * (1 - k("Threshold", 1))
        out = max(-24.0, _db(k("Post gain", 1)) - 3 - 6 * (1 - k("Threshold", 1)))
        return _turned("pulp", type=2, drive=min(1, drive), mix=k("Mix level", 1), out=out)
    if k.key == "fruity blood overdrive":
        drive = 0.08 + (0.9 if k("x100") > 0.5 else 0.6) * k("Pre amp")
        return _turned("pulp", type=1, drive=drive, mix=1, hicut=20000 - 14000 * k("Post filter"),
                       out=-24 * (1 - k("Post gain", 1)))  # fmt: skip
    if k.key == "fruity squeeze":  # as it opens it does nothing
        mix = k("Mix", 0.5) if max(k("Steps"), k("Amount")) > 0.02 else 0
        return _turned("pulp", type=0, drive=0, bits=k("Steps"), rate=k("Amount") * 0.6, mix=mix)
    drive = k("Pre amp", 0.5) - 0.5  # the shape itself isn't a knob: a straight line, as it opens
    mix = k("Mix level", 1) if drive > 0.01 else 0
    return _turned("pulp", type=0, drive=max(0, drive) * 1.2, mix=mix)


def _chorus(k: _At) -> Stand:
    if "phaser" in k.key:
        old = k.key == "fruity phaser"
        return _turned("drift", mix=k("Dry - Wet", 0.5) if old else k("Mix", 0.5) * 0.7, chorus=0,
                       phaser=0.8, wow=0, age=0,
                       rate=max(0.05, k.real("Sweep frequency", 0.5)))  # fmt: skip
    if k.key == "fruity chorus":
        return _turned("drift", mix=1 if k("Wet only") > 0.5 else 0.33, chorus=k("Depth", 0.4),
                       rate=max(0.05, k.real("LFO 1 Frequency", 0.5)), phaser=0)  # fmt: skip
    rate, mix = k("Modulation rate", 0.4), k("Mix", 0.5) * (1 if "hyper" in k.key else 0.66)
    if k.key == "fruity flanger":
        rate, mix = k("Rate", 0.4), 0.7 * _wet(k("Dry", 0.7), k("Wet", 0.6))
        return _turned("drift", mix=mix, chorus=0.3 * k("Depth", 0.4), phaser=k("Feed") * 0.8,
                       rate=max(0.05, 5 * rate**2.4), wow=0)  # fmt: skip
    if k.key == "fruity flangus":
        mix = 0.66 * _wet(k("Dry level", 0.87), k("Wet level", 0.87))
    return _turned("drift", mix=mix, chorus=0.5, rate=0.1 + 2 * rate**2, phaser=0, wow=0)


def _bands(k: _At) -> Stand:
    return _turned("juicer", juice=0.08, clip=0, mix=0.4, out=-1)


def _split(k: _At) -> Stand:
    low, mid, high = (max(-36.0, k.real(f"{x} main output", 0)) for x in ("Low", "Mid", "High"))
    return _turned(
        "stand", t1=5, f1=k.real("Low/Mid Freq", 200), g1=low - mid, q1=0.7, out=mid,
        t2=7, f2=k.real("Mid/High Freq", 2500), g2=high - mid, q2=0.7,
    )  # fmt: skip


def _shift(k: _At) -> Stand:
    top = [20000.0, 200.0, 20.0][min(2, round(k("Type:2", 0.5) * 2))]
    v = k("Frequency", 0.5) * 2 - 1
    hz = math.copysign((top ** abs(v) - 1) / (top - 1) * top, v)
    return _turned("stand", shift=hz, ring=k("Type") > 0.75, blend=k("Dry/Wet mix", 1))


def _transient(k: _At) -> Stand:
    on = k("Effect", 1) > 0.5
    return _turned(
        "stand", snap=(k("Attack", 0.5) * 2 - 1) * on, tail=(k("Release", 0.5) * 2 - 1) * on,
        out=k.real("Gain", 0) * on, clip=-9 * k("Drive") * on,
    )  # fmt: skip


def _pitch(k: _At) -> Stand:
    return _turned("stand", pitch=k.real("Pitch", 0), grain=k.real("Duration", 0.085),
                   mix=k("Mix", 1))  # fmt: skip


def _crossed(k: _At) -> Stand:
    def level(name: str, at: float) -> float:  # "-3.0dB inverted"
        v = k(name, at)
        said = k.real(name, 0)
        return math.copysign(10 ** (said / 20) if said > -60 else 0.0, v - 0.5)

    away = 2 * k("Left / right delay", 0.5) - 1
    late = 0.5 * math.copysign(abs(away) ** 3.6, away)
    return _turned(
        "stand", ll=level("Left channel volume", 0.75), rr=level("Right channel volume", 0.75),
        rl=level("Right into left channel volume", 0.5), late=late,
        lr=level("Left into right channel volume", 0.5),
    )  # fmt: skip


def _phase(k: _At) -> Stand:
    n = round(k("State", 1) * 2)  # neither, left, right
    return _turned("stand", ll=-1 if n == 1 else 1, rr=-1 if n == 2 else 1)


# what Gross Beat's volume slots do, by FL's names for them: step (beats), how much of it is open,
# and its shape (0 gate, 1 in, 2 out, 3 round)
GATES = [
    (r"(\d)/(\d+) bt gate", None), (r"trance", (0.25, 0.55, 0)), (r"1st step", (4, 0.0625, 0)),
    (r"dynamic", (0.25, 0.7, 2)), (r"gate in", (0.25, 0.8, 1)), (r"end fade", (4, 1, 2)),
    (r"sidechain", (1, 0.55, 1)), (r"\bam\b", (0.25, 1, 3)), (r"mute", (4, 0, 0)),
]  # fmt: skip


def _gross(k: _At) -> Stand:
    said = (about(k.key) or {}).get("words", {}).get(k.n.get("volume slot", ""), [])
    v = k("Volume slot")
    name = str(said[round(v * (len(said) - 1))]).lower() if said and v > 0.01 else ""
    for pattern, how in GATES:
        if m := re.search(pattern, name):
            step, duty, bend = how or (int(m[1]) / int(m[2]), 0.5, 0)
            return _turned("stand", gate=k("Volume mix", 1), step=step, duty=duty, bend=bend)
    return _turned("stand")


def _equo(k: _At) -> Stand:
    """Its 31 bands, as seven."""
    n = min(7, round(k("Morph between banks") * 7))
    real: dict[str, float] = {}
    for i in range(7):
        some = [
            k(f"Bank {n} - volume - band {b}", 0.5)
            for b in range(1 + i * 31 // 7, 1 + (i + 1) * 31 // 7)
        ]
        hz = 20 * 1000 ** min(1, max(0.02, (i + 0.5) / 7 + k("Band shift", 0.5) - 0.5))
        gain = (sum(some) / len(some) - 0.5) * 36 * k("Band mix", 1)
        real |= {f"t{i + 1}": 6, f"f{i + 1}": hz, f"g{i + 1}": gain, f"q{i + 1}": 0.75}
    return _turned("stand", **real, out=_db(k("Output volume", 0.5) * 2))


def _love(k: _At) -> Stand:
    f = "Filter 1 - "
    cut, r = k(f + "Cutoff frequency", 0.5), k(f + "Resonance / bandwidth", 0.5)
    lp, bp, hp = k(f + "Low / gain / drive", 1), k(f + "Band"), k(f + "High")
    return _turned("stand", cut=20 * 1000**cut, res=0.6 + 6 * r * r, lp=lp, bp=bp, hp=hp,
                   out=_fader(k("Master level", 0.8)))  # fmt: skip


def _bank(k: _At) -> Stand:
    multi = k.key == "multiband delay"
    wet = k("Wet/Dry mix", 0.5) if multi else _wet(k("Dry", 0.5), k("Wet", 0.5))
    beats = 0.25 + (k("Delay scale", 0.3) if multi else k("Delay 1 - Time", 0.3)) * 1.75
    fb = k("Delay feedback") if multi else k("Feedback")
    return _turned("boomerang", mix=wet, time=_echo(beats), fb=min(0.9, fb), tone=0.8, grit=0,
                   wow=0, duck=0, smear=0.3 if multi else 0)  # fmt: skip


def _send(k: _At) -> Stand:
    return _turned("stand", out=_fader(k("Dry level", 1) * 0.8))


def _mute(k: _At) -> Stand:
    return _turned("stand", out=-80 if k("Mute", 1) < 0.5 else 0)


def _distructor(k: _At) -> Stand:
    names = [n for _, n in (about(k.key) or {})["knobs"]]
    amps = [k(n) for n in names if n.endswith("Pre amp")]
    return _turned("pulp", type=1, drive=0.2 + 0.7 * max(amps, default=0), mix=0.8, out=-3)


def _pedals(k: _At) -> Stand:
    on = sum(k(f"Box{i} Enable") > 0.5 for i in range(1, 6))
    return _turned("pulp", type=1, drive=0.12 + 0.12 * on, mix=0.75, out=-3 - on)


def _effector(k: _At) -> Stand:
    if k("FX Bypass", 1) < 0.5:
        return _turned("stand")
    kind, x, y, wet = (
        round(k("Effect Kind") * 11),
        k("Param X", 0.5),
        k("Param Y", 0.5),
        k("Wet Mix", 1),
    )
    if kind <= 1:
        return _turned("pulp", type=1, drive=x, bits=y * 0.7 if kind else 0, mix=wet, out=-6 * x)
    if kind in (2, 3):
        return _turned(
            "stand", cut=30 * 600**x, res=0.6 + 8 * y * y, hp=kind == 3, lp=kind == 2, mix=wet
        )
    if kind in (4, 5, 6):
        return _turned(
            "drift", rate=0.1 + 4 * x * x, phaser=y if kind == 5 else 0, chorus=y, mix=wet, wow=0
        )
    if kind in (7, 8):
        return _turned(
            "boomerang", time=_echo(0.25 + x), fb=y * 0.9, mix=wet * 0.5, duck=0, wow=0, grit=0
        )
    if kind == 9:
        return _turned("halo", size=x, decay=0.5 + 5 * y, mix=wet * 0.5, duck=0, shimmer=0)
    return _turned("stand", gate=wet, step=0.25 + x, duty=max(0.1, y))


def _through(k: _At) -> Stand:
    return _turned("stand")


STANDS: dict[str, Any] = {
    "frequency splitter": _split, "frequency shifter": _shift, "transient processor": _transient,
    "pitch shifter": _pitch, "fruity stereo shaper": _crossed, "fruity phase inverter": _phase,
    "gross beat": _gross, "equo": _equo, "fruity love philter": _love, "fruity delay bank": _bank,
    "multiband delay": _bank, "fruity send": _send, "fruity mute 2": _mute,
    "distructor": _distructor, "hardcore": _pedals, "effector": _effector,
    # they look, measure, record or steer: the sound goes through as it was
    **dict.fromkeys(
        ("fruity center", "fruity peak controller", "fruity x-y controller", "fruity scratcher",
         "tuner", "wave candy", "edison", "newtone", "pitcher", "fruity lsd"), _through),
    "fruity reeverb 2": _reverb, "fruity reeverb": _reverb, "luxeverb": _luxe,
    "fruity delay 3": _delay3, "fruity delay 2": _delay2, "fruity delay": _delay2,
    "fruity filter": _filter, "fruity fast lp": _fast_lp, "fruity free filter": _free,
    "fruity parametric eq 2": _eq, "fruity parametric eq": _eq, "fruity 7 band eq": _eq7,
    "fruity bass boost": _bass, "fruity compressor": _compressor, "fruity limiter": _limiter,
    "fruity soft clipper": _clipper, "fruity balance": _level, "fruity stereo enhancer": _level,
    "fruity panomatic": _level, "fruity fast dist": _dirt, "fruity blood overdrive": _dirt,
    "fruity squeeze": _dirt, "fruity waveshaper": _dirt, "fruity chorus": _chorus,
    "fruity flanger": _chorus, "fruity phaser": _chorus, "fruity flangus": _chorus,
    "hyper chorus": _chorus, "vintage chorus": _chorus, "vintage phaser": _chorus,
    "maximus": _bands, "fruity multiband compressor": _bands, "soundgoodizer": _bands,
}  # fmt: skip
# these come near, but don't do quite the same
LOOSE = {"gross beat", "equo", "fruity love philter", "effector", "pitcher", "fruity send"}
# nothing in them but knobs, so another preset is only other knobs
ALL_KNOBS = {
    k
    for k in STANDS
    if k not in ("fruity waveshaper", "maximus", "soundgoodizer", "gross beat", "edison", "newtone")
}
# FL plugins we have no stand-in for, but which sound like one of ours
NEAR = [
    (r"re+verb|convolv", ("halo", {"mix": 0.25})), (r"delay|echo", ("boomerang", {"mix": 0.25})),
    (r"chorus|flang|phaser", ("drift", {"mix": 0.4})), (r"dist|hardcore", ("pulp", {"mix": 0.5})),
]  # fmt: skip


def stand(sound: str, name: str, moved: Knobs) -> Stand | None:
    """What plays here for one of FL's effects. None: nothing comes near, so it's left out."""
    got = what(sound, name)
    if got and got[0] in STANDS and (about(got[0]) or got[0] == "soundgoodizer"):
        if got[0] == "soundgoodizer":
            return _turned("juicer", juice=0.6, clip=0.1, mix=1)
        return STANDS[got[0]](_At(*got, moved))
    low = f"{name} {Path(sound).stem}".lower()
    return next((s for pattern, s in NEAR if re.search(pattern, low)), None)


# ── FL's synths: the nearest sound of ours, and the knobs that are the same thing ──

# ours -> what FL's plugins call it, what it's called when it's surely this one, what it isn't
_NOT = r"lfo|pan|velo|tension|slope|noise|scale|blur|sof|track|delay|chorus|reverb|\bfx|rev\d|str\d"
_ENV = r"filter|\bflt|svf|egf|\beg\b|mod|pitch|cut|free|osc|\bo\d|\beg\d|env 2|resonance|lvl"
SAME: list[tuple[str, str, str, str]] = [
    ("e_a", r"attack|\batk", r"amp|vol|master|vca|^attack|^env", f"{_NOT}|{_ENV}"),
    ("e_d", r"decay|\bdec\b", r"amp|vol|master|vca|^decay|^env", f"{_NOT}|{_ENV}"),
    ("e_s", r"sustain|\bsus\b", r"amp|vol|master|vca|^sustain|^env", f"{_NOT}|{_ENV}"),
    ("e_r", r"release|\brel\b", r"amp|vol|master|vca|^release|^env", f"{_NOT}|{_ENV}"),
    ("f_cut", r"cutoff|filter freq|svf cut", r"^(filter|flt|svf|vcf)",
     r"lfo|env|track|follow|delay|lo-cut|noise|scale|master filter"),
    ("f_res", r"\breso|resonance|\bres\b|emph", r"^(filter|flt|svf|vcf)",
     r"lfo|env|noise|scale|offset|self|lo-cut|master filter"),
    ("f_env", r"(filter|flt|eg|svf).*(env|eg|amount|amt)|env mod", r"amount|amt",
     r"attack|decay|sustain|release|atk|dec\b|sus\b|rel\b|lfo"),
    ("glide", r"glide time|slide time|portamento", r"time", r"mode|velocity"),
    ("drive", r"drive|distortion", r"master|over", r"delay|on$|sub|hp$|tone|vol"),
    ("noise", r"noise", r"mix|level|balance", r"pan|mute|mono|velo|ratio|flt|rate|reso|cut"),
    ("a_det", r"unison.*(pitch|dt|detune)|detun", r"unison", r"lfo|tension|stereo|gen "),
    ("chorus", r"chorus", r"mix|wet|depth",
     r"on$|on/off|enable|rate|speed|type|cross|order|delay"),
    ("rev", r"reverb|\brev1", r"mix|wet", r"on$|on/off|enable|type|cut|size|color|damp|decay"),
    ("delay", r"delay", r"mix|wet|volume",
     r"on$|on/off|enable|type|cut|time|left|right|mod|fdbk|feedback|blur|pre|chorus|reverb|lfo|osc"),
    ("l_rate", r"lfo.*(rate|speed)", r"^lfo", r"chorus|osc\d"),
]  # fmt: skip


@cache
def _alike(key: str) -> dict[str, str]:
    """FL's knob number -> ours."""
    out: dict[str, str] = {}
    for ours, word, sure, isnt in SAME:
        fits = [
            (not re.search(sure, name.lower()), i, str(n))
            for i, (n, name) in enumerate((about(key) or {"knobs": []})["knobs"])
            if re.search(word, name.lower()) and not re.search(isnt, name.lower())
        ]
        if fits and min(fits)[2] not in out:
            out[min(fits)[2]] = ours
    return out


def synth(key: str, preset: str, moved: Knobs, start: Knobs) -> Knobs:
    """The sound that plays in a synth's place, turned as far as the synth was from its preset."""
    if not moved or about(key) is None:
        return {}
    was, out = values(key, preset, {}), {}
    for n, ours in _alike(key).items():
        if n in moved and ours in start and abs(moved[n] - was.get(n, 0.5)) > 1e-4:
            out[ours] = max(0.0, min(1.0, start[ours] + moved[n] - was.get(n, 0.5)))
    return out
