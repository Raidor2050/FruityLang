"""Lining a MIDI file up with the song that is playing.

While the video plays in YouTube's own player, the computer's sound is listened to for a few
seconds at a time (the same loopback of the speakers as levels.py). It is turned at once into two
kinds of numbers: which of the twelve notes sound, and when something is struck. The sound itself
is never kept, written or sent, and the numbers go when the match is made.

The same numbers are worked out from the MIDI file's notes. Sliding one along the other gives where
the file starts on the video, how much faster or slower it runs, and whether it's in another key.
"""

# pyright: basic
from __future__ import annotations

import ctypes as C
import itertools
import sys
import threading
import time
from collections import OrderedDict
from typing import Any

import numpy as np
from numpy.typing import NDArray

FINE = 100  # strikes, per second
WIDE = 20  # notes, per second
SIZE = 4096
_heard: OrderedDict[str, dict[str, Any]] = OrderedDict()
_number = itertools.count(1)
_lock = threading.Lock()
_one = threading.Lock()


def _smooth(x: Any, width: float) -> Any:
    n = int(width * 3)
    w = np.exp(-0.5 * (np.arange(-n, n + 1) / width) ** 2)
    return np.convolve(x, w / w.sum(), "same")


def features(x: Any, rate: int) -> dict[str, Any]:
    """Sound -> the notes (12 by time, 20 a second) and the strikes (100 a second)."""
    x = np.asarray(x, np.float32)
    x = x / (float(np.abs(x).max(initial=0)) or 1)
    n = max(1, int(len(x) / rate * WIDE))
    freq = np.fft.rfftfreq(SIZE * 2, 1 / rate)
    use = np.nonzero((freq > 60) & (freq < 2000))[0]
    pitch = 69 + 12 * np.log2(freq[use] / 440)
    near = np.round(pitch).astype(int)
    pull = np.exp(-0.5 * ((pitch - near) / 0.18) ** 2) / (1 + (freq[use] / 900) ** 2)
    table = np.zeros((12, len(use)), np.float32)
    table[near % 12, np.arange(len(use))] = pull
    pad = np.pad(x, SIZE)
    window = np.hanning(SIZE * 2).astype(np.float32)
    notes = np.zeros((12, n), np.float32)
    for a in range(0, n, 256):
        at = (np.arange(a, min(n, a + 256)) * rate / WIDE).astype(int)
        mag = np.abs(np.fft.rfft(pad[at[:, None] + np.arange(SIZE * 2)] * window, axis=1))[:, use]
        notes[:, a : a + 256] = (np.sqrt(mag) @ table.T).T
    short = 1024
    m = max(1, int(len(x) / rate * FINE))
    pad = np.pad(x, short)
    window = np.hanning(short).astype(np.float32)
    f = np.fft.rfftfreq(short, 1 / rate)
    edges = [30, 120, 400, 1500, 5000, 12000]
    bands = [np.nonzero((f >= a) & (f < b))[0] for a, b in itertools.pairwise(edges)]
    loud = np.zeros((len(bands), m))
    for a in range(0, m, 1024):
        at = (np.arange(a, min(m, a + 1024)) * rate / FINE).astype(int) + short // 2
        mag = np.abs(np.fft.rfft(pad[at[:, None] + np.arange(short)] * window, axis=1))
        for i, b in enumerate(bands):
            loud[i, a : a + 1024] = np.log1p(40 * mag[:, b].mean(axis=1)) if len(b) else 0
    rise = np.maximum(0, np.diff(loud, axis=1, prepend=loud[:, :1]))
    rise /= rise.std(axis=1, keepdims=True) + 1e-3
    return {"notes": notes, "hits": rise.sum(axis=0)}


def from_midi(parts: list[dict[str, Any]], end: float) -> dict[str, Any]:
    """The same two, from a file's notes ([step, long, pitch, velocity, second, seconds])."""
    notes = np.zeros((12, int(end * WIDE) + WIDE), np.float32)
    hits = np.zeros(int(end * FINE) + FINE)
    for p in parts:
        drums = p["part"] == "drums"
        loud = {"melody": 1.3, "bass": 1.0, "chords": 0.8, "drums": 1.0}[p["part"]]
        for _, _, pitch, vel, on, long in p["notes"]:
            v = loud * (0.3 + vel / 127)
            hits[min(len(hits) - 1, round(on * FINE))] += v * (1.4 if drums else 0.7)
            if drums:
                continue
            a = min(notes.shape[1] - 1, int(on * WIDE))
            b = max(a + 1, min(notes.shape[1], round((on + min(long, 6)) * WIDE)))
            for up, share in ((0, 1.0), (7, 0.25), (4, 0.08)):  # a note brings its overtones
                notes[(int(pitch) + up) % 12, a:b] += v * share
    return {"notes": np.sqrt(notes), "hits": np.minimum(hits, 4)}


def _shape(notes: Any) -> Any:
    """Each moment against its own average and size, so loudness doesn't count."""
    x = notes - notes.mean(axis=0, keepdims=True)
    return x / (np.sqrt((x**2).sum(axis=0, keepdims=True)) + 0.05 * float(np.abs(x).max() or 1))


def _at_pace(notes: Any, pace: float) -> Any:
    """The file's notes as they'd be if it ran `pace` times as fast."""
    n = int(notes.shape[1] / pace)
    at = np.minimum(notes.shape[1] - 1, (np.arange(n) * pace).astype(int))
    return notes[:, at]


def align(file: dict[str, Any], spots: list[tuple[float, dict[str, Any]]],
          paces: list[float]) -> dict[str, Any]:  # fmt: skip
    """`spots`: (video second it began at, what was heard). Gives `at`: pairs of a video second and
    the file's second there; `sure` from 0 to 1; and `shift`, how many semitones the sound is
    above the file."""
    shapes = [(t, _shape(h["notes"])) for t, h in spots]
    long = max(int(t * WIDE) + s.shape[1] for t, s in shapes)
    size = 1 << int(np.ceil(np.log2(long + file["notes"].shape[1] / min(paces) + 60 * WIDE)))
    # every spot in its place on one line of video time, once for each of the twelve keys
    line = np.zeros((12, size))
    for t, s in shapes:
        a = int(t * WIDE)
        line[:, a : a + s.shape[1]] += s
    frames = sum(s.shape[1] for _, s in shapes)
    heard = np.conj(np.fft.rfft(line, axis=1))
    found: list[tuple[float, float, int, int]] = []

    def places(pace: float, up: int, song: NDArray[Any] | None = None) -> NDArray[Any]:
        if song is None:
            song = np.fft.rfft(_shape(_at_pace(file["notes"], pace)), size, axis=1)
        return np.fft.irfft((song * np.roll(heard, -up, axis=0)).sum(axis=0), size)

    def off(i: int) -> int:
        return i if i < size // 2 else i - size

    for pace in paces:
        song = np.fft.rfft(_shape(_at_pace(file["notes"], pace)), size, axis=1)
        for up in range(12):
            both = places(pace, up, song)
            found += [(float(both[i]) / frames, pace, up, off(int(i)))
                      for i in np.argpartition(both, -3)[-3:]]  # fmt: skip
    found.sort(reverse=True)
    # the notes say about where; the strikes say exactly where
    soft = _smooth(file["hits"], 2.0)
    struck = [(t, _smooth(h["hits"] - h["hits"].mean(), 1.5)) for t, h in spots]

    def closely(score: float, pace: float, up: int, late: int) -> dict[str, Any]:
        at: list[tuple[float, float]] = []
        hit = 0.0
        for t, x in struck:
            centre = len(x) / 2 / FINE
            guess = (t + late / WIDE) * pace
            top, where = -1.0, 0.0
            for by in np.arange(-0.3, 0.301, 0.01):
                n = (guess + by + np.arange(len(x)) / FINE * pace) * FINE
                y = np.interp(n, np.arange(len(soft)), soft, left=0, right=0)
                y = y - y.mean()
                c = float((x * y).sum() / (np.sqrt((x**2).sum() * (y**2).sum()) + 1e-9))
                c -= 0.12 * abs(by) / 0.3
                if c > top:
                    top, where = c, float(by)
            hit += max(0.0, top) / len(spots)
            at.append((round(t + centre, 3), round(guess + where + centre * pace, 3)))
        return {"total": score + 0.6 * hit, "notes": score, "hits": hit, "at": at,
                "shift": (up + 6) % 12 - 6, "place": (pace, up, late)}  # fmt: skip

    best: dict[str, Any] = {"total": 0.0}
    tried: list[tuple[float, int]] = []
    for score, pace, up, late in found[:40]:
        if any(abs(p - pace) < 1e-9 and abs(q - late) < 3 for p, q in tried):
            continue
        tried.append((pace, late))
        one = closely(score, pace, up, late)
        if one["total"] > best["total"]:
            best = one
    if best.get("at"):  # a song that says the same again fits there as well: then the first time
        pace, up, late = best["place"]
        both = places(pace, up) / frames
        near = sorted((abs(off(int(i))), off(int(i)), float(both[i]))
                      for i in np.flatnonzero(both > best["notes"] - 0.005))  # fmt: skip
        seen: list[int] = []
        for far, at, score in near:
            if far >= abs(late) or len(seen) > 8:
                break
            if all(abs(at - x) > 2 for x in seen):
                seen.append(at)
                one = closely(score, pace, up, at)
                if one["total"] > best["total"] - 0.005:
                    best = one
                    break
    if not best.get("at"):
        return {"sure": 0.0, "at": [], "shift": 0}
    # the wrong song reaches about 0.35 and 0.1; the right one is well above both
    sure = max(0.0, min(1.0, 1.6 * (best["notes"] - 0.3) + 1.6 * (best["hits"] - 0.1)))
    return {"sure": round(sure, 2), "at": best["at"], "shift": best["shift"],
            "notes": round(best["notes"], 3), "hits": round(best["hits"], 3)}  # fmt: skip


def paces_for(file_tempo: float, song_tempo: float | None) -> list[float]:
    """The speeds worth trying: about the file's own, and the one the song's tempo asks for."""
    some = list(np.arange(0.95, 1.0501, 0.0025))
    if song_tempo and file_tempo:
        for k in (0.5, 1, 2):
            want = song_tempo / file_tempo * k
            if 0.6 < want < 1.7 and not 0.95 <= want <= 1.05:
                some += list(np.arange(want - 0.01, want + 0.0101, 0.0025))
    return [float(p) for p in some]


# ── listening ─────────────────────────────────────────────────────────────


def hear(length: float) -> dict[str, Any]:
    """Listen to what the computer plays for a few seconds. The answer has a number to match with,
    and `began`: how long after the call the first of it was played."""
    from fruitylang.studio import levels

    if sys.platform not in ("win32", "darwin"):
        raise ValueError("Matching by ear works on Windows and the Mac")
    length = max(3.0, min(20.0, length))
    called = time.perf_counter()
    if not _one.acquire(timeout=1):
        raise ValueError("It's already listening")
    try:
        if sys.platform == "win32":
            C.windll.ole32.CoInitializeEx(None, 0)
        try:
            out = levels.output()
        except OSError as e:
            text = "Windows has no speakers to listen to" if sys.platform == "win32" else str(e)
            raise ValueError(text) from None
        blocks: list[Any] = []
        count, began = 0, None
        try:
            end = time.perf_counter() + length + 1.5
            while time.perf_counter() < end and count < length * out.rate:
                time.sleep(0.01)
                for x in out.read():
                    if began is None:  # this block has just ended
                        began = time.perf_counter() - called - len(x) / out.rate
                    blocks.append(x)
                    count += len(x)
        except OSError:
            raise ValueError("The speakers changed while listening. Try again") from None
        finally:
            out.close()
    finally:
        _one.release()
    sound = np.concatenate(blocks) if blocks else np.zeros(1, np.float32)
    if len(sound) < out.rate * 2 or float(np.sqrt(np.mean(sound**2))) < 1e-5:
        raise ValueError("Nothing could be heard. Is the video playing, and its sound on?")
    return {"heard": keep(features(sound, out.rate)), "began": round(began or 0.0, 4),
            "seconds": round(len(sound) / out.rate, 2), **_sense(sound, out.rate)}  # fmt: skip


def _sense(sound: Any, rate: int) -> dict[str, Any]:
    """The key and tempo of what was heard. A few seconds can fool it: the page believes it only
    when two places in the song say the same."""
    from fruitylang.studio import listen

    try:
        got = listen.hear(listen.mono(np.asarray(sound, np.float32)[None, :], rate))
    except (ValueError, IndexError, FloatingPointError):
        return {"key": "", "tempo": None}
    return {"key": got.key, "tempo": got.tempo}


def keep(what: dict[str, Any]) -> str:
    ident = f"h{next(_number)}"
    with _lock:
        _heard[ident] = what
        while len(_heard) > 8:
            _heard.popitem(last=False)
    return ident


def match(body: dict[str, Any]) -> dict[str, Any]:
    """{"id": a file that was read, "spots": [{"heard", "t": the video's second it began at}],
    "tempo"?: the song's}."""
    from fruitylang.studio import stems, tunes

    ident = str(body.get("id") or "")
    file = tunes.got(ident)
    with _lock:
        spots = [(float(s["t"]), _heard[str(s["heard"])]) for s in body.get("spots") or []
                 if str(s.get("heard")) in _heard]  # fmt: skip
    if not spots:
        raise ValueError("Listen to the song first")
    if "stems" in file:  # the recording itself: the same numbers, from its sound
        return align(
            stems.numbers(ident), spots, [float(p) for p in np.arange(0.99, 1.0101, 0.001)]
        )
    tempo = float(body.get("tempo") or 0) or None
    return align(
        from_midi(file["parts"], float(file["seconds"])),
        spots,
        paces_for(float(file["tempo"]), tempo),
    )
