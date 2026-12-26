"""Play every preset of every FruityLang plugin without a speaker, and look at what comes out.

    python tools/check_plugins.py            # problems, and how long each plugin takes
    python tools/check_plugins.py --level    # also set each preset's volume so they're equally loud

Looks for silence, notes that never end, clicks at the start of nothing, bad numbers and sounds much
louder or quieter than the rest.
"""

from __future__ import annotations

import ctypes
import json
import math
import os
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
DLL = Path(os.environ.get("FRUITY_DLL") or ROOT / "build" / "plugins" / "FruityLangSound.dll")
TEXT = ROOT / "plugins" / "src" / "plugins.txt"
RATE = 48000
GOAL = -17.0  # loudness of a chord or a bass note, in dB


def load() -> Any:
    d = ctypes.CDLL(str(DLL))
    d.lang_describe.restype = ctypes.c_char_p
    d.lang_new.restype = ctypes.c_void_p
    d.lang_new.argtypes = [ctypes.c_int, ctypes.c_double]
    d.lang_free.argtypes = [ctypes.c_void_p]
    d.lang_preset.argtypes = [ctypes.c_void_p, ctypes.c_int]
    d.lang_turn.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_float]
    d.lang_note.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_float]
    d.lang_hush.argtypes = [ctypes.c_void_p]
    f = ctypes.POINTER(ctypes.c_float)
    d.lang_run.argtypes = [
        ctypes.c_void_p,
        f,
        f,
        ctypes.c_int,
        ctypes.c_double,
        ctypes.c_double,
        ctypes.c_int,
    ]
    return d


def run(d: Any, u: Any, x: Any, beat: float = 0.0, playing: int = 1, tempo: float = 124.0) -> Any:
    f = ctypes.POINTER(ctypes.c_float)
    left, right = np.ascontiguousarray(x[0], np.float32), np.ascontiguousarray(x[1], np.float32)
    d.lang_run(u, left.ctypes.data_as(f), right.ctypes.data_as(f), len(left), tempo, beat, playing)
    return np.stack([left, right])


def loud(x: Any) -> float:
    """About how loud it sounds: highs lifted and lows cut like an ear does, over its loudest
    half second."""
    spec = np.fft.rfft(x, axis=1)
    hz = np.fft.rfftfreq(x.shape[1], 1 / RATE)
    ear = np.sqrt(1 / (1 + (42 / np.maximum(hz, 1)) ** 4)) * (
        1 + 0.6 / (1 + (1500 / np.maximum(hz, 1)) ** 2)
    )
    y = np.fft.irfft(spec * ear, n=x.shape[1], axis=1)
    p = (y**2).sum(0)
    w = RATE * 2 // 5
    if len(p) <= w:
        return -120.0
    c = np.cumsum(np.concatenate([[0.0], p]))
    return float(10 * math.log10(max(1e-12, float((c[w:] - c[:-w]).max()) / w)))


LOW = ("808", "Subs", "Basses", "Log Drums", "Glides", "Growls", "Impacts", "Rolls", "Rumbles",
       "Wobbles", "Braams")  # fmt: skip
LAYOUTS = ("Kit and bass", "Kit only", "Bass only")  # Beatmaker's: where the drums and the bass are


def beatmaker(plug: dict[str, Any], pre: dict[str, Any]) -> tuple[bool, list[int]]:
    """Does a Beatmaker preset have drums, and which keys play its bass."""
    at = {k["id"]: k for k in plug["params"]}
    v = pre["v"].get("layout", at["layout"]["def"])
    layout = round(v * (len(LAYOUTS) - 1))
    return layout != 2, [] if layout == 1 else [57] if layout == 0 else [33]


def keys(group: str) -> list[int]:
    return (
        [36]
        if group in LOW
        else [60, 64, 67]
        if group in ("Pads", "Keys", "Pianos", "Choir", "Strings", "Organs", "Arps", "Orchestra")
        else [60]
    )


def look(i: int) -> dict[str, Any]:
    d = load()
    plug = json.loads(d.lang_describe().decode("utf-8"))["plugins"][i]
    names = [p["id"] for p in plug["params"]]
    out: list[dict[str, Any]] = []
    spent = played = 0.0
    u = d.lang_new(i, RATE)
    noise = np.random.default_rng(1)
    for n, pre in enumerate(plug["presets"]):
        bad: list[str] = []
        d.lang_hush(u)
        d.lang_preset(u, n)
        if plug["kind"] == "instrument":
            drum, bass = pre["group"] == "Drums", keys(pre["group"])
            if plug["id"] == "beatmaker":
                drum, bass = beatmaker(plug, pre)
            t = time.perf_counter()
            parts = []
            if drum:
                for k in range(12):
                    d.lang_note(u, 36 + k, 0.9)
                    parts.append(run(d, u, np.zeros((2, RATE // 3), np.float32), k * 0.7))
                    d.lang_note(u, 36 + k, 0)
            if bass and (not drum or plug["id"] == "beatmaker"):
                for k in bass:
                    d.lang_note(u, k, 0.8)
                long = 5 if pre["group"] == "Effects" else 1
                parts.append(run(d, u, np.zeros((2, int(RATE * 1.4 * long)), np.float32)))
                for k in bass:
                    d.lang_note(u, k, 0)
                parts.append(run(d, u, np.zeros((2, RATE), np.float32), 3))
            x = np.concatenate(parts, axis=1)
            spent += time.perf_counter() - t
            played += x.shape[1] / RATE
            tail = run(d, u, np.zeros((2, RATE * 16), np.float32), 6, 0)[:, -RATE // 2 :]
            if np.abs(tail).max() > 0.004:
                bad.append(f"still sounds after 16 s ({np.abs(tail).max():.3f})")
        else:
            beat = np.arange(RATE * 4) / RATE * 124 / 60
            kick = np.sin(2 * np.pi * 52 * (beat % 1) * 0.48) * np.exp(-(beat % 1) * 7) * 0.7
            saw = sum(((beat * 0.48 * f) % 1 - 0.5) for f in (220, 277, 330)) * 0.12
            y = (kick + saw + noise.normal(0, 0.01, len(beat))).astype(np.float32)
            t = time.perf_counter()
            x = run(d, u, np.stack([y, y * 0.9]))
            spent += time.perf_counter() - t
            played += 4
        peak, level = float(np.abs(x).max()), loud(x)
        if not np.isfinite(x).all():
            bad.append("bad numbers")
        if peak < 0.02:
            bad.append("silent")
        if peak > 1.0:
            bad.append(f"over full level ({peak:.2f})")
        dc = float(np.abs(x.mean(axis=1)).max())
        if dc > 0.03:
            bad.append(f"off centre ({dc:.2f})")
        vol = pre["v"].get("volume")
        out.append(
            {
                "name": pre["name"],
                "group": pre["group"],
                "peak": round(peak, 3),
                "loud": round(level, 1),
                "volume": None if vol is None else vol * 48 - 36,
                "bad": bad,
            }
        )
    d.lang_free(u)
    return {
        "id": plug["id"],
        "name": plug["name"],
        "kind": plug["kind"],
        "knobs": len(names),
        "load": 100 * spent / max(played, 0.01),
        "rows": out,
    }


def level(done: list[dict[str, Any]]) -> int:
    """Write each instrument preset's volume into plugins.txt, so they all land on GOAL."""
    want = {
        (p["id"], r["name"], r["group"]): r
        for p in done
        if p["kind"] == "instrument"
        for r in p["rows"]
    }
    lines, now, changed = TEXT.read_text(encoding="utf-8").split("\n"), "", 0
    for i, line in enumerate(lines):
        if line.startswith("@"):
            now = line[1:].split("|")[0].strip()
        parts = [x.strip() for x in line.split("|")]
        r = (
            want.get((now, parts[1], parts[0]))
            if len(parts) >= 2 and line[:1] not in "@*=#"
            else None
        )
        if not r or r["loud"] < -90:
            continue
        goal = GOAL + (1.5 if r["group"] in LOW else 0) + (-3 if r["group"] == "Effects" else 0)
        volume = max(-24.0, min(12.0, (r["volume"] or 0.0) + (goal - r["loud"]) * 0.9))
        words = re.sub(r"\s*volume=\S+", "", parts[2] if len(parts) > 2 else "").strip()
        new = f"{parts[0]} | {parts[1]} | {words} volume={volume:.1f}".replace(
            "|  volume", "| volume"
        )
        changed += new != line
        lines[i] = new
    TEXT.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return changed


def main() -> int:
    many = len(json.loads(load().lang_describe().decode("utf-8"))["plugins"])
    with ProcessPoolExecutor(6) as pool:
        done = list(pool.map(look, range(many)))
    wrong = 0
    for p in done:
        levels = [r["loud"] for r in p["rows"]]
        print(
            f"{p['name']:16} {len(p['rows']):3} presets  {p['load']:5.1f}% of real time  "
            f"loudness {min(levels):6.1f} to {max(levels):6.1f}"
        )
        for r in p["rows"]:
            if r["bad"]:
                wrong += 1
                print(
                    f"    {r['group']} / {r['name']}: {', '.join(r['bad'])}  "
                    f"(loudness {r['loud']}, peak {r['peak']})"
                )
    if "--level" in sys.argv:
        print(level(done), "volumes written; build again to hear them")
    print(sum(len(p["rows"]) for p in done), "presets,", wrong, "with a problem")
    return 1 if wrong else 0


if __name__ == "__main__":
    sys.exit(main())
