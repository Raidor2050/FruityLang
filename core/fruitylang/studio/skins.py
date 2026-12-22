"""The real faces of FL's own plugins, learned from the FL Studio on this computer.

FL's plugins only run inside FL, so FruityLang can't show their window by itself. It can learn it:
with the window open it turns every knob, sees what changes in the picture, and keeps how that
spot looks at seventeen places along the way. From then on the page shows that very face, and its
knobs move and work, FL or not.

The pictures are the plugin's own, so they stay on this computer (`fruity_home()/skins`). They are
never part of FruityLang, of a song, or of anything it sends.
"""

# pyright: basic
from __future__ import annotations

import contextlib
import json
import logging
import math
import re
import shutil
import struct
import threading
import time
import zlib
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

import numpy as np

from fruitylang.paths import fruity_home

log = logging.getLogger("fruitylang.skins")

STEPS = 17  # places along a knob that are kept
FEW, LONE = 24, 12  # more knobs than FEW are found by number, LONE of the rest one by one
SHOWS = (0, 4, 8, 12, 16)  # of those, where a shared display is kept
CELL = 4  # px: what changed is looked at in squares of this size
FADE = 3  # of 255: a picture that still changes this much isn't done yet
OFF = 14  # of 255: less than this is no change
MANY = 1000  # knobs at most
VERSION = 1
SKIP = re.compile(r"reserved|aftertouch|not used|---|^chn\.", re.I)
Shot = Callable[[], Any]  # -> the window's picture, height x width x 4: blue first
Turn = Callable[[list[tuple[int, float]]], None]
Rect = tuple[int, int, int, int]

# Pages behind tabs: where in the window to click to get there
TABS: dict[str, Sequence[tuple[str, float, float]]] = {
    "minisynth": [
        (n, 65 + 117 * i, 76)
        for i, n in enumerate(("OSCILLATOR", "OSC ENV", "FILTER", "FILTER ENV", "LFO", "DELAY"))
    ]
    + [("CHORUS", 692, 244), ("PHASER", 692, 330), ("DISTORTION", 692, 416)],
    "maximus": [(n, 36, -167 + 25.3 * i) for i, n in enumerate(("LOW", "MID", "HIGH", "MASTER"))],
    "sytrus": [
        (n, 42 + 67.9 * i, 62)
        for i, n in enumerate(
            (
                "MAIN",
                "OP 1",
                "OP 2",
                "OP 3",
                "OP 4",
                "OP 5",
                "OP 6",
                "FILT 1",
                "FILT 2",
                "FILT 3",
                "FX",
            )
        )
    ],
    "morphine": [
        (n, 57, 159 + 23.4 * i)
        for i, n in enumerate(("MODULATION", "MORPH MIX", "GEN A", "GEN B", "GEN C", "GEN D"))
    ],
    "harmor": [("PART A", 854, 394), ("EFFECTS", 942, 394), ("PART B", 356, 394)],
}


def folder(key: str) -> Path:
    return fruity_home() / "skins" / re.sub(r"[^a-z0-9]+", "-", key.lower()).strip("-")


def png(a: Any) -> bytes:
    h, w, _ = a.shape
    rows = np.zeros((h, w * 3 + 1), np.uint8)
    rows[:, 1:] = a.reshape(h, w * 3)

    def part(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    head = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    body = zlib.compress(rows.tobytes(), 6)
    return b"\x89PNG\r\n\x1a\n" + part(b"IHDR", head) + part(b"IDAT", body) + part(b"IEND", b"")


def cells(a: Any, b: Any, calm: Any | None = None, off: int = OFF) -> Any:
    """The squares in which two pictures differ, of those that are `calm` by themselves."""
    h, w, _ = a.shape
    H, W = -(-h // CELL), -(-w // CELL)
    out = np.zeros((H, W), bool)
    # nearly all of it is the same to the bit, and that is quick to see: only the rest is weighed
    other = a.reshape(h, w * 4).view(np.uint32) != b.reshape(h, w * 4).view(np.uint32)
    rows = np.nonzero(other.any(1))[0]
    if not len(rows):
        return out
    top, end = rows[0] // CELL * CELL, min(h, (rows[-1] // CELL + 1) * CELL)
    ys, xs = np.nonzero(other[top:end])
    ys += top
    far = (a[ys, xs, :3] - b[ys, xs, :3] + np.uint8(off) > 2 * off).any(1)  # wraps, on purpose
    out[ys[far] // CELL, xs[far] // CELL] = True
    return out if calm is None else out & calm


def clumps(m: Any, gap: int = 1) -> list[Any]:
    """The squares that lie together (up to `gap` apart), the largest clump first."""
    left, out = {(int(y), int(x)) for y, x in zip(*np.nonzero(m), strict=True)}, []
    while left:
        todo, one = [left.pop()], []
        while todo:
            y, x = todo.pop()
            one.append((y, x))
            for dy in range(-1 - gap, 2 + gap):
                for dx in range(-1 - gap, 2 + gap):
                    if (n := (y + dy, x + dx)) in left:
                        left.remove(n)
                        todo.append(n)
        out.append(np.array(one))
    return sorted(out, key=len, reverse=True)


def around(c: Any, w: int, h: int) -> Rect:
    (y, x), (b, r) = c.min(0) * CELL, (c.max(0) + 1) * CELL
    r, b = min(int(r), w), min(int(b), h)
    return int(x), int(y), r - int(x), b - int(y)


def _settled(shot: Shot, was: Any, calm: Any | None, wait: float, still: float = 0.045) -> Any:
    """The picture once it has changed and then stood `still` (knobs glide to their place), or as
    it is when nothing happened for `wait`."""
    begin = since = time.monotonic()
    last, moved = was, False
    while True:
        now = shot()
        at = time.monotonic()
        if now.shape != was.shape or at - begin > 0.7:
            return now
        if cells(now, last, calm, FADE).any():  # some marks fade out rather than jump
            moved, since, last = True, at, now
        if at - since > (still if moved else wait):
            return now
        time.sleep(0.009)


def page(
    shot: Shot, turn: Turn, knobs: list[tuple[int, str, float]]
) -> tuple[Any, list[dict[str, Any]]]:
    """One page of a window: its picture, and every knob found on it.

    A knob: {"p": number, "at": rects of its own, "looks": [[those rects] per place], "show":
    rects that others change too (a curve, a display), "shows": [[those] per place of SHOWS]}."""
    first = base = shot()
    end = time.monotonic() + 2
    while time.monotonic() < end:  # it may still be opening, or gliding to where it was
        time.sleep(0.12)
        first, base = base, shot()
        if first.shape == base.shape and not cells(first, base, None, FADE).any():
            break
    first = base
    h, w, _ = base.shape
    # running meters and curves aren't knobs (calm), nor worth waiting for (quiet)
    calm = np.ones((-(-h // CELL), -(-w // CELL)), bool)
    quiet = calm.copy()
    for _ in range(8):
        time.sleep(0.05)
        now = shot()
        if now.shape != base.shape:
            return page(shot, turn, knobs)
        calm &= ~cells(now, first)
        quiet &= ~cells(now, first, None, FADE)

    def cut(now: Any, rects: list[Rect]) -> list[Any]:
        src = now if now.shape == base.shape else base
        return [src[y : y + b, x : x + r, 2::-1].copy() for x, y, r, b in rects]

    def looks(change: list[tuple[int, float]]) -> Any:
        before = shot()
        turn(change)
        return _settled(shot, before, quiet, 0.08)

    # 1: which are on this page at all? Sixteen at a time, and none of those that change nothing
    here: list[tuple[int, str, float]] = []
    for i in range(0, len(knobs), 16):
        some = knobs[i : i + 16]
        if len(knobs) > 24:
            now = looks([(p, 0.0 if v > 0.5 else 1.0) for p, _n, v in some])
            back = looks([(p, v) for p, _n, v in some])
            if now.shape == base.shape and not cells(now, back, calm).any():
                continue
        here += some
    # 2: where is each? One at a time to both ends, the last one going back meanwhile. Many of
    # them by number instead: a picture per binary digit, with only the knobs turned that have it.
    touched = coded(here, base, looks, calm) if len(here) > FEW else {}
    late: list[tuple[int, float]] = []
    for p, _name, v in [k for k in here if k[0] not in touched][: LONE if len(here) > FEW else FEW]:
        found = np.zeros_like(cells(base, base))
        for alt in (1.0, 0.0):
            if abs(alt - v) < 0.02:
                continue
            now = looks([*late, (p, alt)])
            late = [(p, v)]
            if now.shape != base.shape:  # it made the window larger: not this one
                turn(late)
                late = []
                time.sleep(0.3)
                break
            found |= cells(now, base, calm)
        if found.any():
            touched[p] = found
    base = looks(late) if late else shot()
    if not touched or base.shape != first.shape:
        return first, []
    # those that seem to share a spot once more, from rest: what was still gliding back drops out
    sums = np.sum(list(touched.values()), 0)
    for p, _name, v in reversed(here if len(here) <= FEW else []):
        if p in touched and (touched[p] & (sums > 1)).sum() > 2:
            again = np.zeros_like(touched[p])
            for alt in (0.0, 1.0):
                if abs(alt - v) >= 0.02:
                    now = looks([(p, alt)])
                    again |= cells(now, base, calm) if now.shape == base.shape else touched[p]
                    looks([(p, v)])
            touched[p] &= again
            if not again.any():
                del touched[p]
    # one that changes half the window (on/off, a mode) says nothing about where the others are
    vast = {p for p, m in touched.items() if m.mean() > 0.3 or len(clumps(m)) > 14}
    plain = [m for p, m in touched.items() if p not in vast]
    count = np.sum(plain, 0) if plain else np.zeros_like(cells(base, base), int)
    start = {p: v for p, _n, v in here}

    # 3: how does each look along its way? All together, but for the vast ones. A pointer also
    # comes by places it never was in at either end: what changes there is the nearest knob's.
    def sweep(group: list[int]) -> list[Any]:
        every = [looks([(p, i / (STEPS - 1)) for p in group]) for i in range(STEPS)]
        looks([(p, start[p]) for p in group])
        return [now if now.shape == base.shape else base for now in every]

    owns = {p: touched[p] & (count <= 1) for p in touched if p not in vast}
    frames = sweep(list(owns)) if owns else []
    moved = np.zeros_like(cells(base, base))
    for now in frames:
        moved |= cells(now, base, calm)
    left = moved & (count == 0)
    for _ in range(8):  # a row of buttons is followed from one to the next
        nearest(owns, left)
        before, left = left, left & ~np.any(list(owns.values()), 0) if owns else left
        if not left.any() or left.sum() == before.sum():
            break
    out: list[dict[str, Any]] = []
    for p, m in touched.items():
        others = count - (0 if p in vast else m)
        own = [around(c, w, h) for c in clumps(owns.get(p, m & (others == 0))) if len(c) > 1][:8]
        pair = [around(c, w, h) for c in clumps(m & (others == 1)) if len(c) > 3][:2]
        if p in vast:
            own = [r for r in own if r[2] * r[3] < 6000][:2]
        rects = [r for r in own or pair if r[2] * r[3] < w * h * 0.45]
        show = [around(c, w, h) for c in clumps(m & (others > 0), 2) if len(c) > 5][:2]
        if rects:
            shown = show if own and p not in vast else []
            its = sweep([p]) if p in vast else frames
            out.append(
                {
                    "p": p,
                    "at": rects,
                    "show": shown,
                    "looks": [cut(f, rects) for f in its],
                    "shows": [],
                }
            )
    late = []
    for k in out:
        for i in SHOWS if k["show"] else ():
            now = looks([*late, (k["p"], i / (STEPS - 1))])
            late = [(k["p"], start[k["p"]])]
            k["shows"].append(cut(now, k["show"]))
    return looks(late) if late else shot(), out


def coded(
    here: list[tuple[int, str, float]], base: Any, looks: Callable[..., Any], calm: Any
) -> dict[int, Any]:
    """The squares of each of many knobs, from a few pictures: knob n is turned in picture d when
    digit d of n + 1 is one, and in its opposite when it's zero. A square that changed in exactly
    one of each pair spells the number of its knob; the others belong to several."""
    digits = (len(here)).bit_length()
    number = np.zeros_like(cells(base, base), int)
    clear = np.ones_like(number, bool)
    for d in range(digits):
        seen = []
        for want in (1, 0):
            some = [(p, v) for n, (p, _n, v) in enumerate(here, 1) if (n >> d & 1) == want]
            now = looks([(p, 0.0 if v > 0.5 else 1.0) for p, v in some])
            same = now.shape == base.shape
            seen.append(cells(now, base, calm) if same else np.zeros_like(clear))
            looks(some)
        number += seen[0].astype(int) << d
        clear &= seen[0] ^ seen[1]
    out: dict[int, Any] = {}
    for n, (p, _name, _v) in enumerate(here, 1):
        mine = clear & (number == n)
        if mine.sum() > 1:
            out[p] = mine
    return out


def nearest(owns: dict[int, Any], more: Any, reach: int = 11) -> None:
    """Give every square of `more` to the knob nearest to it, at most `reach` squares away."""
    if not owns or not more.any():
        return
    names = list(owns)
    ys, xs = np.nonzero(more)
    best = np.full(len(ys), reach + 0.5)
    whose = np.full(len(ys), -1)
    for n, p in enumerate(names):
        y, x = np.nonzero(owns[p])
        if not len(y):
            continue
        for i in range(0, len(ys), 2000):
            part = slice(i, i + 2000)
            far = np.hypot(ys[part, None] - y[None], xs[part, None] - x[None]).min(1)
            closer = far < best[part]
            best[part] = np.where(closer, far, best[part])
            whose[part] = np.where(closer, n, whose[part])
    for n, p in enumerate(names):
        owns[p][ys[whose == n], xs[whose == n]] = True


def spots(k: dict[str, Any], which: list[int], keep: list[int]) -> list[list[int]]:
    """A row of buttons lights up another one at every place: where each of them is. Empty for
    anything that just turns or slides."""
    if not 2 <= len(keep) <= 14:
        return []
    out: list[list[int]] = []
    for i in keep:
        total, sx, sy = 0.0, 0.0, 0.0
        for n, (x, y, _w, _h) in enumerate(k["at"]):
            all_ = np.stack([k["looks"][j][n] for j in keep]).astype(np.int16)
            usual = np.median(all_, 0) if len(keep) > 2 else all_[1 if i == keep[0] else 0]
            off = np.abs(k["looks"][i][n].astype(np.int16) - usual).max(2)
            off = np.where(off > OFF, off, 0)
            total += float(off.sum())
            sy += float((off.sum(1) * (np.arange(off.shape[0]) + y)).sum())
            sx += float((off.sum(0) * (np.arange(off.shape[1]) + x)).sum())
        if not total:
            return []
        out.append([round(sx / total), round(sy / total)])
    gaps = [math.dist(a, b) for n, a in enumerate(out) for b in out[:n]]
    return out if len(keep) > 2 and min(gaps) >= 11 else []


def _kind(k: dict[str, Any]) -> tuple[str, list[int], list[int]]:
    """(what it is, which of the kept looks every place shows, the looks to keep)."""
    keep: list[int] = []
    which: list[int] = []
    for i, look in enumerate(k["looks"]):
        same = next((n for n, j in enumerate(keep) if all(
            np.abs(a.astype(np.int16) - b.astype(np.int16)).max(initial=0) <= OFF
            for a, b in zip(look, k["looks"][j], strict=True))), None)  # fmt: skip
        if same is None:
            keep.append(i)
        which.append(len(keep) - 1 if same is None else same)
    _x, _y, w, h = max(k["at"], key=lambda r: r[2] * r[3])
    if len(keep) == 2:
        return "switch", which, keep
    return (
        ("across" if w > 2.4 * h and len(keep) > 6 else "list" if len(keep) < 7 else "knob"),
        which,
        keep,
    )


def _about(a: Any, x: float, y: float) -> Any:
    """What a tab looks like: it lights up when its page opens."""
    return a[max(0, int(y) - 7) : int(y) + 8, max(0, int(x) - 12) : int(x) + 13].copy()


def _still(
    first: tuple[Any, list[dict[str, Any]]], base: Any, found: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    """The first page's knobs that stand on this one too: beside its tabs, not in them."""
    was, knobs = first
    here = {k["p"] for k in found}
    taken = np.zeros(base.shape[:2], bool)
    for k in found:
        for x, y, w, h in k["at"]:
            taken[y : y + h, x : x + w] = True
    return [
        k
        for k in knobs
        if k["p"] not in here
        and was.shape == base.shape
        and not any(
            taken[y : y + h, x : x + w].any()
            or not np.array_equal(was[y : y + h, x : x + w], base[y : y + h, x : x + w])
            for x, y, w, h in k["at"]
        )
    ]


def learn(
    key: str,
    name: str,
    shot: Shot,
    turn: Turn,
    knobs: list[tuple[int, str, float]],
    click: Callable[[float, float], None] | None = None,
) -> dict[str, Any]:
    """Learn a window that is open, and keep it. `knobs`: (number, name, where it stands)."""
    knobs = [k for k in knobs if not SKIP.search(k[1])][:MANY]
    where = folder(key)
    fresh = where.with_name(where.name + ".new")
    shutil.rmtree(fresh, ignore_errors=True)
    fresh.mkdir(parents=True)
    pages: list[dict[str, Any]] = []
    left = list(knobs)
    first: tuple[Any, list[dict[str, Any]]] | None = None
    try:
        for n, (title, x, y) in enumerate(TABS.get(key) or [("", -1.0, -1.0)]):
            if x >= 0 and click:
                y = y if y >= 0 else shot().shape[0] + y  # some are counted from below
                for _ in range(6 if n else 1):  # Harmor doesn't feel every click
                    was = _about(shot(), x, y)
                    click(x, y)
                    time.sleep(0.35)
                    if not np.array_equal(was, _about(shot(), x, y)):
                        break
            base, found = page(shot, turn, left)
            if first is None:
                first = (base, list(found))
            else:
                found += _still(first, base, found)
            tab = (int(x), int(y)) if x >= 0 else None
            pages.append(_keep(fresh, n, title, base, found, tab))
            if len(knobs) > 60:  # a large one: what was found on one page isn't on the next
                seen = {k["p"] for k in found}
                left = [k for k in left if k[0] not in seen]
    finally:
        turn([(p, v) for p, _n, v in knobs])
    skin = {
        "version": VERSION,
        "key": key,
        "name": name,
        "steps": STEPS,
        "shows": SHOWS,
        "pages": pages,
    }
    (fresh / "skin.json").write_text(json.dumps(skin), encoding="utf-8")
    shutil.rmtree(where, ignore_errors=True)
    fresh.rename(where)
    return skin


def _keep(
    to: Path,
    n: int,
    title: str,
    base: Any,
    found: list[dict[str, Any]],
    tab: tuple[int, int] | None,
) -> dict[str, Any]:
    """Write a page: its picture, and all looks of its knobs in one more."""
    (to / f"page{n}.png").write_bytes(png(base[:, :, 2::-1]))
    tiles: list[Any] = []
    marks: list[dict[str, Any]] = []
    for k in found:
        kind, which, keep = _kind(k)
        if len(keep) < 2:
            continue
        marks.append(
            {"p": k["p"], "kind": kind, "at": k["at"], "which": which, "show": k["show"],
             "xy": [[len(tiles) + n * len(k["at"]) + i for i in range(len(k["at"]))]
                    for n in range(len(keep))],
             "shows": [], "spots": spots(k, which, keep)}
        )  # fmt: skip
        for i in keep:
            tiles += k["looks"][i]
        for look in k["shows"]:
            marks[-1]["shows"].append(list(range(len(tiles), len(tiles) + len(look))))
            tiles += look
    # laid in rows, the high ones first
    wide = max([1024, *(t.shape[1] for t in tiles)])
    order = sorted(range(len(tiles)), key=lambda i: -tiles[i].shape[0])
    places: list[tuple[int, int]] = [(0, 0)] * len(tiles)
    x = y = tall = 0
    for i in order:
        h, w, _ = tiles[i].shape
        if x + w > wide:
            x, y, tall = 0, y + tall, 0
        places[i] = (x, y)
        x, tall = x + w, max(tall, h)
    if tiles:
        sheet = np.zeros((y + tall, wide, 3), np.uint8)
        for (x, y), t in zip(places, tiles, strict=True):
            sheet[y : y + t.shape[0], x : x + t.shape[1]] = t
        (to / f"looks{n}.png").write_bytes(png(sheet))
    for s in marks:
        for part in ("xy", "shows"):
            s[part] = [[places[i] for i in look] for look in s[part]]
    h, w, _ = base.shape
    return {"title": title, "w": w, "h": h, "tab": tab, "knobs": marks}


def get(key: str) -> dict[str, Any] | None:
    try:
        skin = json.loads((folder(key) / "skin.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return skin if skin.get("version") == VERSION else None


def file(key: str, name: str) -> bytes:
    if not re.fullmatch(r"(page|looks)\d+\.png", name):
        raise ValueError("no such picture")
    try:
        return (folder(key) / name).read_bytes()
    except OSError as e:
        raise ValueError("no such picture") from e


def known() -> list[str]:
    try:
        return sorted(p.parent.name for p in (fruity_home() / "skins").glob("*/skin.json"))
    except OSError:
        return []


# ── the run through all of them ───────────────────────────────────────────

# FL hangs on these in a file of ours, or lets no other program turn anything in them
NEVER = frozenset(
    ("vfx envelope", "vfx sequencer", "vfx color mapper", "vfx key mapper", "fruity slicer",
     "wave traveller", "soundgoodizer", "fruity wrapper", "midi out", "patcher", "vfx script",
     "zgameeditor visualizer", "layer", "sampler", "audio clip", "automation clip")
)  # fmt: skip
PER_FILE = 14  # plugins in one throwaway project: a full one takes FL far longer to open
WORKERS = 3


class Learner:
    """Learns the faces in a project of its own, so the user's song is never turned at."""

    def __init__(self, studio: Any) -> None:
        self.studio = studio
        self.state: dict[str, Any] = {
            "running": False,
            "done": 0,
            "all": 0,
            "name": "",
            "failed": [],
        }
        self._stop = threading.Event()
        self._handed = False
        self._inside = threading.Lock()  # windows inside FL's main one lie over each other

    # what there is to learn
    def todo(self, keys: list[str] | None = None) -> list[tuple[str, str, Path]]:
        """(kind, name, its .fst) of FL's own plugins whose face isn't known yet."""
        from fruitylang.studio import catalog, stock

        out: dict[str, tuple[str, str, Path]] = {}
        for i in catalog.items():
            key = i.plugin.lower()
            if i.preset or key in out or key in NEVER or not i.path.lower().endswith(".fst"):
                continue
            if stock.about(key) and (key in keys if keys else get(key) is None):
                out[key] = (i.kind, i.plugin, Path(i.path))
        return list(out.values())

    def start(self, keys: list[str] | None = None) -> dict[str, Any]:
        studio = self.studio
        if studio.engine.fake:
            raise ValueError("The faces come from the real FL Studio")
        if studio.engine.apart:
            raise ValueError("FL's plugins show their faces over the live link: Settings has it")
        if self.state["running"]:
            return self.state
        todo = self.todo([k.lower() for k in keys] if keys else None)
        if not todo:
            raise ValueError("Every face is here already")
        self._stop.clear()
        self._handed = False
        self.state = {"running": True, "done": 0, "all": len(todo), "name": "", "failed": []}
        threading.Thread(target=self._go, args=(todo,), name="fruity-faces", daemon=True).start()
        return self.state

    def stop(self, handed: bool = False) -> dict[str, Any]:
        """`handed`: FL opens something else next, so it needn't get its project back first."""
        self._handed = handed
        self._stop.set()
        return self.state

    def _say(self, **what: Any) -> None:
        self.state.update(what)
        self.studio.engine.emit("studio", {"event": "faces", **self.state})

    def _go(self, todo: list[tuple[str, str, Path]]) -> None:
        from fruitylang.studio import files

        studio = self.studio
        # what FL gets back at the end: the song, or whatever else the user had open there
        back = studio.project.linked if studio.files.ours() else studio.files.current_file()
        where = fruity_home() / "cache" / "faces"
        try:
            studio.player.stop()
            where.mkdir(parents=True, exist_ok=True)
            synths = [t for t in todo if t[0] != "effect"]
            effects = [t for t in todo if t[0] == "effect"]
            for part in (synths, effects):
                for i in range(0, len(part), PER_FILE):
                    if self._stop.is_set():
                        return
                    path = where / f"{files.FACES} {int(time.time())}.flp"
                    path.write_bytes(project(part[i : i + PER_FILE]))
                    if studio.files.show_file(path):
                        self.many(part[i : i + PER_FILE])
        except Exception as e:
            log.exception("faces")
            self.state["error"] = str(e)[:300]
        finally:
            shutil.rmtree(where, ignore_errors=True)
            try:
                if back and Path(back).is_file() and not self._handed:
                    studio.files.show_file(Path(back))
            except Exception as e:
                log.info("giving FL its project back: %s", e)
            self._say(running=False, name="")

    def many(self, part: list[tuple[str, str, Path]]) -> None:
        """Those of the project FL has open, a few at a time."""
        from concurrent.futures import ThreadPoolExecutor

        def one(n: int) -> None:
            kind, name, _path = part[n]
            if self._stop.is_set():
                return
            self._say(name=name)
            try:
                if kind == "effect":
                    self.one(name, 1 + n // 10, n % 10)
                else:
                    self.one(name, n, -1)
            except Exception as e:
                log.info("face of %s: %s", name, e)
                self.state["failed"].append(name)
            self._say(done=self.state["done"] + 1)

        with ThreadPoolExecutor(WORKERS) as pool:
            list(pool.map(one, range(len(part))))

    def one(self, name: str, index: int, slot: int) -> dict[str, Any]:
        faces, raw = self.studio.faces, self.studio.engine.raw
        held, hwnd = self._inside.acquire(), 0  # one that opens lies over the others in FL
        try:
            for tries in range(30):
                try:
                    if slot < 0:
                        hwnd = faces.open(channel=index, name=name[:30])["id"]
                    else:
                        hwnd = faces.open(insert=index, slot=slot)["id"]
                    break
                except Exception as e:  # FL is still busy loading, and says so
                    if "unsafe" not in str(e) or tries == 29 or self._stop.is_set():
                        raise
                    time.sleep(1)
            if faces.loose(hwnd):  # on the desktop it's in nobody's way
                self._inside.release()
                held = False
            else:
                faces.raise_(hwnd)
            return self._learn(name, hwnd, index, slot, raw)
        finally:
            if hwnd:
                with contextlib.suppress(ValueError):
                    faces.close(hwnd)
            if held:
                time.sleep(0.15)
                self._inside.release()

    def _learn(self, name: str, hwnd: int, index: int, slot: int, raw: Any) -> dict[str, Any]:
        faces = self.studio.faces
        at = {"index": index, "slot": slot}
        knobs: list[tuple[int, str, float]] = []
        start: int | None = 0
        while start is not None and len(knobs) < MANY:
            r = raw("plugin.params", {**at, "find": "", "start": start})
            knobs += [
                (int(p["param"]), str(p["name"]), min(1.0, max(0.0, float(p["value"]))))
                for p in r["params"]
            ]
            start = r.get("more")
        faces.fit(hwnd)

        def shot() -> Any:
            if self._stop.is_set():
                raise InterruptedError
            pic = faces.now(hwnd)
            return np.frombuffer(pic.pixels, np.uint8).reshape(pic.height, pic.width, 4)

        def turn(change: list[tuple[int, float]]) -> None:
            for i in range(0, len(change), 24):
                self.studio.engine.many(
                    [("plugin.set", {**at, "param": p, "value": v}) for p, v in change[i : i + 24]]
                )

        def click(x: float, y: float) -> None:
            faces.click(hwnd, int(x), int(y))

        return learn(name.lower(), name, shot, turn, knobs, click)


def project(part: list[tuple[str, str, Path]]) -> bytes:
    """A project with one of each."""
    from fruitylang.flp import build as B
    from fruitylang.studio import catalog, files

    song = B.Song(title=files.FACES, tempo=120.0, arrs=[])
    if part[0][0] == "effect":
        for n, (_kind, _name, path) in enumerate(part):
            song.inserts.setdefault(1 + n // 10, B.Insert()).effects[n % 10] = B.Fx(
                path, "", 1.0, True
            )
        some = next(Path(i.path) for i in catalog.items() if i.plugin == "3x Osc" and not i.preset)
        song.channels.append(B.Channel(name="3x Osc", sound=some, volume=0.0))
    else:
        for _kind, name, path in part:
            song.channels.append(B.Channel(name=name[:30], sound=path, volume=0.0))
    song.parts.append(B.Part("a", ""))
    song.arrs.append(B.Arr("a", tracks=["1"], base=None))
    return bytes(B.build(song, files.blank(), files.blank()))
