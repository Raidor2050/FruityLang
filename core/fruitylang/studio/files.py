"""The Studio's song as a real FL Studio project: build it, open it in FL, import, export audio.

FL's scripting can't add clips, effects or automation, so FruityLang writes a project file that
has them and hands it to FL, which opens it in about two seconds. When FL already has our project
open we save it there first and build on that file, so knob turns made in FL are kept.

We only ever write new files under ~/FruityLang/Projects. Someone else's .flp is read, never
written.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import logging
import math
import re
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.flp import build as B
from fruitylang.flp import events as E
from fruitylang.flp import facts as F
from fruitylang.paths import fruity_home
from fruitylang.studio import assets, catalog, foreign, model, natives, stock, suite
from fruitylang.studio.edits import COLORS

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

SYNC_AFTER = 1.2  # seconds without another change before FL opens the song again
log = logging.getLogger("fruitylang.studio")
FORMATS = ("mp3", "wav", "ogg", "flac")
BLANK = ("Data", "Templates", "Minimal", "Empty", "Empty.flp")


ASKING = "FL wants to know if it should save the project it has open. Answer it in FL"


def safe_name(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" .")[:80] or "Untitled"


def blank() -> B.Base:
    fl = assets.fl_install_dir()
    path = fl.joinpath(*BLANK) if fl else None
    if path is None or not path.is_file():
        raise FileNotFoundError(
            "An FL Studio project is made from FL's own empty one, so FL has to be on this PC. "
            "MIDI and audio exports work without it"
        )
    return B.take_apart(E.load(path))


# Raise this when a fix changes the files we write, so songs already built are built again.
WRITER = 6


def fingerprint(p: model.Project) -> str:
    """Everything that ends up in the project file, and the version of what writes it."""
    ours = {"linked", "built", "base", "loop", "span", "version", "outside", "take", "genre", "jam"}
    doc = p.model_dump(exclude={**dict.fromkeys(ours, True), "arrangements": {"__all__": {"take"}}})
    for item in [*doc["rack"], *doc["mixer"].values()]:
        item.pop("fresh", None)
        if item.get("mute") is False:  # newer than 0.14
            item.pop("mute")
    for a in doc["arrangements"]:
        for o in a["outside"]:
            for k in ("sound", "offset", "volume", "pan", "insert"):  # newer than 0.14
                o.pop(k)
    for item in [*doc["rack"], *(x for s in doc["mixer"].values() for x in s["effects"].values())]:
        if not item:
            continue
        item.pop("late", None)
        # newer than 0.9.8; and those of FL's own plugins are turned in FL, not written
        if not item["knobs"] or stock.what(item.get("sound", item.get("preset", "")), ""):
            item.pop("knobs")
    for pat in doc["patterns"]:
        pat.pop("source", None)  # FL's file has no use for these
        pat.pop("hum", None)
        pat.pop("genre", None)
        pat.pop("own", None)
    for lane in [*doc["lanes"], *(x for a in doc["arrangements"] for x in a["lanes"])]:
        if not lane["solo"]:  # newer than 0.9.4
            lane.pop("solo")
        lane.pop("color")  # only how it looks here
    for ins in doc["rack"]:
        ins.pop("solo")
        ins.pop("held")  # what it silences is in "mute"
        ins.pop("stretch")  # it is in the sound's own file
    if not doc["swing"]:  # newer than 0.26
        doc.pop("swing")
    for strip in doc["mixer"].values():
        for fx in strip["effects"].values():
            if fx:
                fx.pop("fresh", None)
        if not strip["solo"]:  # newer than 0.9.0: as it was, or every song would look changed
            strip.pop("solo")
        if strip["mute"] is None:
            strip.pop("mute")
    digest = hashlib.sha1(json.dumps(doc, sort_keys=True).encode()).hexdigest()[:16]
    return f"{WRITER}-{digest}"


# ── song -> FL ─────────────────────────────────────────────────────────────


def _lacking(out: Any, ours: Any, theirs: dict[str, Any], what: tuple[str, ...]) -> None:
    for k in what:
        v = getattr(ours, k)
        if v is None or v == "" or v == theirs.get(k):
            continue
        if not isinstance(v, float) or abs(v - (theirs.get(k) or 0.0)) > 0.002:
            setattr(out, k, v)


def to_song(
    p: model.Project,
    base: B.Base,
    tempo: float,
    known: dict[str, int] | None = None,
    there: F.Facts | None = None,
) -> B.Song:
    """`known`: FL's ids of the arrangements it has. Without it, they're matched in order.
    `there`: what the base has. Levels FL was only told live are written when it lacks them."""
    ppq = base.file.ppq
    sixteenth = ppq / 4

    def ticks(x: float) -> int:
        return round(x * sixteenth)

    song = B.Song(title=p.name, tempo=tempo, arrs=[])
    have = len(base.channels)
    for i, ins in enumerate(p.rack):
        new = i >= have or ins.fresh
        if new and not ins.sound and i >= have:
            raise ValueError(f"channel {i + 1} ({ins.name}) has no sound")
        c = B.Channel(name=ins.name if new else "")
        if new:
            c.sound = foreign.file_for(ins.sound, ins.knobs, ins.state) if ins.sound else None
            if c.sound is not None and not c.sound.is_file():
                raise FileNotFoundError(f"the sound for {ins.name} is gone: {c.sound}")
            c.color, c.insert, c.volume, c.pan = ins.color, ins.insert, ins.volume, ins.pan
            c.cut_self = ins.cut
        elif there is not None and i < len(there["channels"]):
            _lacking(c, ins, there["channels"][i], ("name", "color", "insert", "volume", "pan"))
        song.channels.append(c)

    index: dict[str, int] = {}
    for pat in p.patterns:
        part = B.Part(pat.name, pat.color)
        for key, row in pat.rows.items():
            pitch = pat.notes.get(key, [])
            for s, v in enumerate(row[: pat.steps()]):
                if v > 0:
                    note = (pitch[s] if s < len(pitch) else 0) or model.ROOT
                    part.notes.append(B.Note(int(key), ticks(s), ticks(1), note, v))
        for key, notes in pat.roll.items():
            for start, length, note, vel in notes:
                # nothing rings past the pattern's end: FL would take it for a bar longer
                room = pat.steps() - start
                end = min(length, room) if room > 0 else length
                part.notes.append(B.Note(int(key), ticks(start), ticks(end), note, vel))
        index[pat.id] = len(song.parts)
        song.parts.append(part)

    for key, s in p.mixer.items():
        ins = B.Insert()
        if s.fresh:
            ins = B.Insert(name=s.name, color=s.color, volume=s.volume, pan=s.pan)
        had: dict[str, Any] = there["inserts"].get(key, {}) if there is not None else {}
        if had and not s.fresh:
            _lacking(ins, s, had, ("name", "color", "volume", "pan"))
        for slot, fx in s.effects.items():
            if fx is None:
                ins.effects[int(slot)] = None
            elif fx.fresh:
                ins.effects[int(slot)] = B.Fx(
                    foreign.file_for(fx.preset, fx.knobs, fx.state), "", fx.mix, fx.on
                )
            elif had.get("mix", {}).get(slot, [fx.mix, fx.on]) != [fx.mix, fx.on]:
                ins.effects[int(slot)] = B.Fx(None, "", fx.mix, fx.on)
        ins.muted = p.silent(key)
        song.inserts[int(key)] = ins
    if known is None:
        known = {a.id: b[0].int for a, b in zip(p.arrangements, base.arrs, strict=False)}
    for n, a in enumerate(p.every()):
        arr = B.Arr(a.name, tracks=[lane.name for lane in a.lanes], base=known.get(a.id))
        arr.off = model.silent_lanes(a.lanes)
        arr.marks = [(ticks(x.start * 16), x.name) for x in a.sections]
        arr.clips = _placed(p, a, index, ticks, song)
        song.arrs.append(arr)
        song.now = n if a.id == p.arrangement else song.now
    return song


def _placed(
    p: model.Project, arr: model.Arrangement, index: dict[str, int],
    ticks: Callable[[float], int], song: B.Song,
) -> list[B.Placed]:  # fmt: skip
    """An arrangement's clips. Its automation is added to the song on the way."""
    out: list[B.Placed] = []
    bar = ticks(16)
    in_fl = [F.reach((n.start + n.length) / bar for n in part.notes) for part in song.parts]
    for c in arr.clips:
        pat = p.pattern(c.pattern)
        if pat is None:
            continue
        # a clip plays its pattern once in FL, so a longer clip becomes several
        at, end, offset = c.start, c.start + c.bars, c.offset % pat.bars
        # One clip of a whole pattern follows it when it grows in FL. Not when FL measures the
        # pattern differently, nor for repeats: each would grow over the next one.
        follows = in_fl[index[pat.id]] == pat.bars and c.bars <= pat.bars + 1e-6
        while at < end - 1e-6:
            n = min(pat.bars - offset, end - at)
            out.append(
                B.Placed(
                    index[pat.id],
                    c.lane,
                    ticks(at * 16),
                    ticks(n * 16),
                    ticks(offset * 16),
                    cut=not follows or offset + n < pat.bars - 1e-6,
                    mute=c.mute,
                )
            )
            at, offset = at + n, 0.0

    for a in arr.automation:
        t = a.target
        if t.on == "mixer":
            param, dest = B.mixer_target(t.index, str(t.param))
        elif t.on == "effect":
            param, dest = B.effect_target(t.index, t.slot or 0, int(t.param))
        else:
            param, dest = B.channel_target(t.index, t.param)
        n = len(song.automation)
        song.automation.append(B.Automation(a.name, a.points, param, dest))
        out.append(
            B.Placed(
                n, a.lane, ticks(a.start * 16), ticks(a.bars * 16), automation=True, mute=a.mute
            )
        )
    return out


def from_song(song: B.Song, ppq: int, path: Path) -> model.Project:
    """An FL project as a Studio song. What the Studio can't show stays in the file."""
    bar = ppq * 4
    p = model.Project(name=song.title if song.title != "Untitled" else path.stem, base=str(path))
    p.tempo = max(10.0, min(522.0, song.tempo))
    for i, c in enumerate(song.channels):
        p.rack.append(
            model.Instrument(
                name=c.name or f"Channel {i + 1}", color=c.color, insert=c.insert, fresh=False
            )
        )
    longest: dict[int, int] = {}
    for c in (c for a in song.arrs for c in a.clips):
        longest[c.part] = max(longest.get(c.part, 0), c.offset + c.length)
    for i, part in enumerate(song.parts):
        end = max([n.start + 1 for n in part.notes] + [longest.get(i, 0)])
        pat = model.Pattern(
            id=f"p{i + 1}",
            name=part.name,
            color=COLORS[i % len(COLORS)],
            bars=max(1, min(model.MAX_PATTERN, math.ceil(end / bar))),
        )
        for n in part.notes:
            row = pat.roll.setdefault(str(n.channel), [])
            length = n.length or ppq / 4  # a step-sequencer step has no length
            row.append((n.start * 4 / ppq, length * 4 / ppq, n.key, max(1, n.velocity)))
        p.patterns.append(pat)
    p.arrangements = []
    for k, arr in enumerate(song.arrs, 1):
        lanes = max([8, *(c.track + 1 for c in arr.clips)])
        a = model.Arrangement(id=f"arr{k}", name=arr.name[:60] or f"Arrangement {k}")
        a.lanes = [model.Lane(name=f"Track {i + 1}") for i in range(min(lanes, 500))]
        a.clips = [
            model.Clip(
                id=f"c{k}-{i}" if k > 1 else f"c{i}",
                pattern=f"p{c.part + 1}",
                lane=c.track,
                start=c.start / bar,
                bars=c.length / bar,
                offset=c.offset / bar,
            )
            for i, c in enumerate(arr.clips, 1)
        ]
        p.arrangements.append(a)
    first = p.arrangements[0]
    p.arrangement, p.lanes, p.clips = first.id, first.lanes, first.clips
    p.arrangements[0] = model.Arrangement(id=first.id, name=first.name)
    p.show(p.arrangements[song.now].id)
    return model.Project.model_validate(p.model_dump())


def with_sounds(p: model.Project, base: B.Base) -> None:
    """What an FL project's channels and mixer are made of, so the song plays here: its samples,
    its VST3s with their own settings, and for FL's own plugins the ones that stand in for them.
    Nothing of it counts as changed, so FL's own copy stays as it was."""
    there = F.facts(base)
    for ins, c, events in zip(p.rack, there["channels"], base.channels, strict=False):
        if c["kind"] == B.AUTOMATION:
            continue
        ins.volume, ins.pan = max(0.0, min(1.0, c["volume"])), max(-1.0, min(1.0, c["pan"]))
        ins.sound, ins.knobs, ins.state = _held(c.get("state"), events, c["plugin"], "Generators")
        ins.sound = ins.sound or c["sample"]
    for (key, i), events in zip(there["inserts"].items(), base.inserts, strict=False):
        used = i["effects"] or i["name"] or i["muted"] or i["pan"] or abs(i["volume"] - 0.8) > 0.001
        if not used or int(key) > 126:
            continue
        s = p.mixer.setdefault(key, model.Strip(fresh=False))
        s.fresh, s.name, s.color = False, i["name"], i["color"]
        s.volume, s.pan = max(0.0, min(1.0, i["volume"])), max(-1.0, min(1.0, i["pan"]))
        s.mute = True if i["muted"] else None
        slots: list[list[E.Event]] = [[]]
        for e in events:
            slots[-1].append(e)
            if e.id == B.SLOT:
                slots.append([])
        for slot, name in i["effects"].items():
            state = i.get("states", {}).get(slot)
            sound, knobs, blob = _held(state, slots[int(slot)], name, "Effects")
            mix, on = i["mix"].get(slot, [1.0, True])
            s.effects[slot] = model.Effect(
                name=name, preset=sound, knobs=knobs, state=blob, on=on, fresh=False,
                mix=max(0.0, min(1.0, mix)),
            )  # fmt: skip


def fill(p: model.Project) -> bool:
    """A song from before FruityLang played by itself: some of its channels only have a sound in
    the FL project it came from. They get it from there. True when there was something to do."""
    lacks = [r for r in p.rack if not r.sound]
    clips = [o for a in p.arrangements for o in a.outside if not o.sound and not o.automation]
    path = next((Path(x) for x in (p.linked, p.base) if x and Path(x).is_file()), None)
    if path is None or not (lacks or clips):
        return False
    there = p.model_copy(deep=True)
    base = B.take_apart(E.load(path))
    with_sounds(there, base)
    facts = F.facts(base)["channels"]
    names = [c["name"] for c in facts]
    done = False
    for i, (r, full) in enumerate(zip(p.rack, there.rack, strict=True)):
        if not r.sound and full.sound and i < len(names) and names[i] == r.name:
            r.sound, r.knobs, r.state = full.sound, full.knobs, full.state
            r.volume = full.volume if r.volume is None else r.volume
            r.pan = full.pan if r.pan is None else r.pan
            done = True
    for key, s in there.mixer.items():
        if key not in p.mixer:
            p.mixer[key] = s
            done = True
    samples = {c["name"]: c for c in facts if c["sample"]}
    for o in clips:
        if c := samples.get(o.name):
            o.sound, o.insert = c["sample"], c["insert"]
            o.volume, o.pan = max(0.0, min(1.0, c["volume"])), max(-1.0, min(1.0, c["pan"]))
            done = True
    return done


def _held(
    ours: list[Any] | None, events: list[E.Event], plugin: str, folder: str
) -> tuple[str, dict[str, float], str]:
    """(sound, knobs, state) of the plugin in a channel or a mixer slot."""
    if ours:
        return suite.sound_of(ours), dict(ours[2]), ""
    data = next((e.data for e in events if e.id == B.STATE), b"")
    if (vst := foreign.saved(data)) is not None:
        return vst[0], {}, vst[1]
    own = next((i for i in catalog.items() if i.plugin == plugin and not i.preset), None)
    if own is not None:
        return own.path, {}, ""
    # not on this PC: said by where its presets would be, which is how it is known everywhere
    return (f"Plugin presets/{folder}/{plugin}/Default.fst" if plugin else ""), {}, ""


# ── windows ────────────────────────────────────────────────────────────────


FACES = "FruityLang faces"  # what the projects are called that only serve to learn faces


def _windows(pid: int) -> list[tuple[int, str]]:
    if sys.platform != "win32":
        return []
    import ctypes
    from ctypes import wintypes

    u32 = ctypes.WinDLL("user32")
    found: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd: int, _l: int) -> bool:
        owner = wintypes.DWORD()
        u32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if owner.value == pid and u32.IsWindowVisible(hwnd):
            buf = ctypes.create_unicode_buffer(256)
            u32.GetWindowTextW(hwnd, buf, 256)
            found.append((hwnd, buf.value))
        return True

    u32.EnumWindows(each, 0)
    return found


def fl_busy(engine: Any) -> bool:
    """Is FL's window stuck for now (loading, or waiting for something)?"""
    if engine.fake or sys.platform != "win32":
        return False
    import ctypes

    hung = ctypes.WinDLL("user32").IsHungAppWindow
    return any(hung(hwnd) for proc in engine.detect_fl() for hwnd, _ in _windows(proc.pid))


def open_title(engine: Any, reported: str = "") -> str:
    """Name of the project open in FL, "" when it has none.

    FL's scripts only ever see "FL Studio 21" as the title, so the name is read off FL's own
    window. The simulator has no window and reports a full title instead.
    """
    titles = [reported]
    if not engine.fake:
        titles += [title for proc in engine.detect_fl() for _, title in _windows(proc.pid)]
    for title in titles:
        parts = re.split(r" [-\u2013] FL Studio", title)
        if len(parts) > 1:
            return parts[0].strip(" *")
    return ""


# FL's boxes that only tell you something: a missing plugin or sample, a file it can't read. FL
# goes on without it, but answers nothing until the box is closed. "Confirm" asks about unsaved
# work, so that one is never touched.
TELLS = ("Problems", "Missing", "Error", "Warning")


def _close(hwnd: int) -> None:
    import ctypes

    ctypes.WinDLL("user32").PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE: FL asks about unsaved work


def dont_save(pid: int, opened: str) -> bool:
    """Answer FL's "Save changes?" with No, only while the file it has open is one of ours to throw
    away (its name starts with `opened`)."""
    if sys.platform != "win32":
        return False
    import ctypes
    from ctypes import wintypes

    seen = _windows(pid)
    ask = next((h for h, title in seen if title == "Confirm"), 0)
    if not ask or not any(t.startswith(opened) and "FL Studio" in t for _, t in seen):
        return False
    user = ctypes.WinDLL("user32")
    buttons: list[tuple[int, int]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd: int, _l: int) -> bool:
        kind, at = ctypes.create_unicode_buffer(32), wintypes.RECT()
        user.GetClassNameW(ctypes.c_void_p(hwnd), kind, 32)
        user.GetWindowRect(ctypes.c_void_p(hwnd), ctypes.byref(at))
        if kind.value == "TQuickFocusBtn":
            buttons.append((at.left, hwnd))
        return True

    user.EnumChildWindows(ctypes.c_void_p(ask), each, 0)
    if len(buttons) != 3:  # Yes, No, Cancel: they don't say so themselves
        return False
    no = ctypes.c_void_p(sorted(buttons)[1][1])
    for message in (0x0201, 0x0202):  # the mouse down, and up
        user.PostMessageW(no, message, 1 if message == 0x0201 else 0, 12 << 16 | 20)
    return True


def recent_projects() -> list[Path]:
    """FL's own recent files, newest first."""
    if sys.platform != "win32":
        return []
    import winreg

    out: list[Path] = []
    with contextlib.suppress(OSError):
        key = r"Software\Image-Line\FL Studio 21\MRU"
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key) as k:
            for i in range(30):
                try:
                    out.append(Path(str(winreg.QueryValueEx(k, str(i))[0])))
                except OSError:
                    break
    return [p for p in out if p.suffix.lower() == ".flp" and p.is_file()]


class Files:
    """Keeps one FL project file and the Studio's song in step."""

    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self._sync = threading.Lock()
        self._syncing, self._due = False, 0.0
        self._seen: tuple[Any, float, bool] = (None, 0.0, True)  # was it behind when last looked at
        self._spot: tuple[str, int, str | None, int] | None = None  # what played before a sync
        self._lock = threading.RLock()
        self.busy = ""
        self.last: dict[str, Any] = {}
        self._looked = -9.0

    def skip_boxes(self) -> list[str]:
        """Close FL's warnings so it can go on, and say so here. Looked for once a second."""
        now, engine = time.monotonic(), self.studio.engine
        if engine.fake or now - self._looked < 1:
            return []
        self._looked = now
        shut: list[str] = []
        for proc in engine.detect_fl():
            for hwnd, title in _windows(proc.pid):
                # a channel can be called "Error 808": its window has FL's icons in the title
                if title.startswith(TELLS) and "FL Studio" not in title and title.isprintable():
                    _close(hwnd)
                    shut.append(title)
        if shut:
            log.info("closed FL's %s", shut)
            text = "FL couldn't find a plugin or file in this project, so it went on without it"
            engine.emit("studio", {"event": "fl", "what": "warning", "text": text})
        return shut

    def _say(self, phase: str, **data: Any) -> None:
        self.last = {"phase": phase, **data}
        self.studio.engine.emit("studio", {"event": "job", "phase": phase, **data})

    # ── what FL has open ──────────────────────────────────────────────────

    def info(self) -> dict[str, Any]:
        with contextlib.suppress(Exception):
            got = self.studio.engine.raw("project.info", {})
            if isinstance(got, dict):
                return dict(got)  # pyright: ignore[reportUnknownArgumentType]
        return {}

    def ours(self) -> bool:
        """Does FL have this song's project open?"""
        p = self.studio.project
        return bool(p.linked) and self.title() == p.name

    def title(self) -> str:
        engine = self.studio.engine  # the real one says it in its window: no need to ask FL
        return open_title(engine, str(self.info().get("title", "")) if engine.fake else "")

    def in_front(self) -> bool:
        """Is FL the window the user has in front of them?"""
        engine = self.studio.engine
        if engine.fake or sys.platform != "win32":
            return False
        import ctypes
        from ctypes import wintypes

        user, pid = ctypes.WinDLL("user32"), wintypes.DWORD()
        user.GetForegroundWindow.restype = wintypes.HWND
        user.GetWindowThreadProcessId.argtypes = (wintypes.HWND, ctypes.POINTER(wintypes.DWORD))
        user.GetWindowThreadProcessId(user.GetForegroundWindow(), ctypes.byref(pid))
        return any(p.pid == pid.value for p in engine.detect_fl())

    def stale(self, p: model.Project | None = None) -> bool:
        """Is the song more than FL has? FL may have been told what its file doesn't say yet."""
        p = p or self.studio.project
        mark = fingerprint(p)
        if p.built == mark:
            return False
        return not (self.studio.hand.has(mark) and self.ours())  # what it was told goes with it

    def state(self) -> dict[str, Any]:
        p = self.studio.project
        ours = self.ours()
        return {
            "open": ours,
            "current": ours and not self.stale(),
            "sync": self.sync_state(),
            "fl": assets.fl_exe() is not None,
            "clicks": self.studio.clicks,
            "linked": p.linked,
            "name": p.name,
            "song": self.studio.songbox.state(),
            "songs": str(fruity_home() / "Songs"),
            "busy": self.busy,
            "last": self.last,
            "folder": str(fruity_home() / "Projects"),
        }

    def sync_state(self) -> dict[str, str]:
        """Are FruityLang and FL in step? For the button: what it is, and why, in a few words.
        "synced", "working", "behind" (FL lacks something), "other" (it has another project),
        "closed"."""
        s = self.studio
        if s.engine.apart:
            return {"is": "apart", "text": "FruityLang plays by itself"}
        if self.busy or self._syncing or not s.hand.settle(0):
            return {"is": "working", "text": self.busy or "Telling FL"}
        if s.engine.fake or not s.engine.detect_fl():
            return {"is": "closed", "text": "FL Studio is closed. Press to open this song in it"}
        if not self.ours():
            return {
                "is": "other",
                "text": "FL Studio doesn't have this song open. Press to open it",
            }
        # asked every second: only worked out again when the song is another, or after a while
        key, now = (id(s.project), s.rev, s.hand.at, s.project.built), time.monotonic()
        if self._seen[0] != key or now - self._seen[1] > 3:
            self._seen = (key, now, self.stale())
        if not self._seen[2]:
            return {"is": "synced", "text": "FL Studio has everything that's here"}
        what = s.hand.lacks()
        return {"is": "behind", "text": f"FL Studio gets {what} when you press this, or go to FL"}

    def bring(self) -> dict[str, Any]:
        """The user wants this song in FL, in front of them. When FL has all of it there's nothing
        to open: that would only cost seconds."""
        s = self.studio
        if s.engine.apart:
            return self.hand_over()
        if not s.engine.fake and not s.tryouts.showing():
            self.settle()
            if self.ours() and not self.stale() and s.natives.pay():
                self._to_front()
                text = "FL Studio has everything that's here"
                return {"path": s.project.linked, "opened": True, "text": text, "same": True}
        return self.open()

    def _to_front(self) -> None:
        if sys.platform != "win32":
            return
        import ctypes

        user = ctypes.WinDLL("user32")
        for p in self.studio.engine.detect_fl():
            for hwnd, title in _windows(p.pid):
                if "FL Studio" in title:
                    h = ctypes.c_void_p(hwnd)
                    if user.IsIconic(h):
                        user.ShowWindowAsync(h, 9)
                    user.SetForegroundWindow(h)
                    return

    def current_file(self) -> Path | None:
        """The saved file of the project open in FL, when it isn't one of ours."""
        title = self.title()
        for p in recent_projects()[:5]:
            if title and title.lower() in (p.stem.lower(), p.name.lower()):
                return p
        return None

    # ── building ──────────────────────────────────────────────────────────

    def fingerprint(self, p: model.Project) -> str:
        return fingerprint(p)

    to_song = staticmethod(to_song)
    blank = staticmethod(blank)
    safe_name = staticmethod(safe_name)

    def save_in_fl(self, path: Path) -> bool:
        """Ask FL to save our own file, so what was changed by hand in FL is kept."""
        self.studio.engine.newest.flush()
        if not self.info().get("changed"):
            return False
        before = path.stat().st_mtime_ns
        others = {f: f.stat().st_mtime_ns for f in path.parent.glob("*.flp") if f != path}
        with contextlib.suppress(Exception):
            self.studio.engine.raw("project.save", {})
            for _ in range(60):
                time.sleep(0.05)
                if path.stat().st_mtime_ns != before:
                    time.sleep(0.2)
                    return True
        for f, then in others.items():  # it has another of this song's files open: follow it
            if f.stat().st_mtime_ns != then:
                self._relink(path, f)
                return True
        log.warning("FL didn't save %s", path)
        return False

    def newest(self, path: Path) -> Path:
        """The file FL has open is the last one written. When that isn't `path`, go by it: FL's
        "Save new version" makes one too."""
        with contextlib.suppress(OSError, ValueError):
            last = max(path.parent.glob("*.flp"), key=lambda f: f.stat().st_mtime_ns)
            if last != path and last.stat().st_mtime_ns > path.stat().st_mtime_ns:
                self._relink(path, last)
                return Path(self.studio.project.linked or path)
        return path

    def _relink(self, old: Path, new: Path) -> None:
        studio = self.studio
        log.warning("FL has %s open, not %s", new.name, old.name)
        with studio.lock:
            if Path(studio.project.linked or "") != old:
                return
            p = studio.project.model_copy(update={"linked": str(new)})
            studio.mirror.moved(old, new)
            studio.adopt(p)

    def base(self) -> tuple[B.Base, bool]:
        p = self.studio.project
        linked = Path(p.linked) if p.linked else None
        if linked and linked.is_file():
            if self.ours() and self.save_in_fl(linked):
                linked = Path(self.studio.project.linked or linked)
            return B.take_apart(E.load(linked)), True
        if p.base and Path(p.base).is_file():
            return B.take_apart(E.load(Path(p.base))), True
        if not p.rack and p.channels():
            # the song uses the sounds of the project open in FL
            now = self.current_file()
            if now is None:
                raise ValueError(
                    "This song plays sounds from the project open in FL. Save that project in FL "
                    "once, then try again, or start from a template."
                )
            return B.take_apart(E.load(now)), True
        return blank(), False

    def build(self) -> Path:
        """Write the song as a new .flp. Never replaces a file."""
        studio = self.studio
        with self._lock, studio.lock:
            studio.mirror.pull()  # first what was made in FL since
            base, real = self.base()
            p = studio.project.model_copy(deep=True)
            if real:  # channels added in FL by hand join the rack
                there = F.facts(base)["channels"]
                while there and there[-1]["kind"] == B.AUTOMATION:
                    there.pop()  # automation comes after the rack
                for c in B.read(base).channels[len(p.rack) : len(there)]:
                    p.rack.append(
                        model.Instrument(name=c.name, color=c.color, insert=c.insert, fresh=False)
                    )
            elif not p.rack:
                raise ValueError("There's nothing to build yet. Make a beat or pick a template")
            tempo = p.tempo or 130.0
            if self.ours():
                with contextlib.suppress(Exception):
                    tempo = float(studio.engine.raw("transport.get_state", {})["tempo"])
            song = to_song(
                p, base, tempo, studio.mirror.arrangements(p) if real else None,
                F.facts(base) if real else None,
            )  # fmt: skip
            song.dropped = studio.mirror.dropped(p)
            data = B.build(song, base, blank())
            folder = fruity_home() / "Projects" / safe_name(p.name)
            folder.mkdir(parents=True, exist_ok=True)
            n = 1
            while (out := folder / f"{safe_name(p.name)} {n}.flp").exists():
                n += 1
            out.write_bytes(data)
            p.tempo, p.linked = tempo, str(out)
            for _, item, _ in natives.every(p):
                if item.fresh:  # the file has its preset: all of its knobs are still to be turned
                    item.late = dict(item.knobs)
            for item in (*p.rack, *p.mixer.values()):
                item.fresh = False
            for strip in p.mixer.values():
                for fx in strip.effects.values():
                    if fx:
                        fx.fresh = False
            p.built = fingerprint(p)
            studio.mirror.wrote(p, out, data)
            studio.adopt(p)
        return out

    # ── a song handed over to FL (FruityLang works by itself, FL is only a place it can go) ──

    def write(self, song: model.Project, out: Path) -> tuple[Path, dict[str, dict[str, float]]]:
        """The song as an FL Studio project of its own, and the knobs of FL's own plugins that
        such a file can't hold. The song itself, and any project made before, stay as they are."""
        p = song.model_copy(deep=True)
        first = next((Path(x) for x in (p.linked, p.base) if x and Path(x).is_file()), None)
        # what only the project it was read from has (its synths, its settings) is taken from there
        real = bool(p.base) or any(not r.sound for r in p.rack)
        if real and first is None:
            raise ValueError("The FL project this song came from is gone, and it has the sounds")
        base = B.take_apart(E.load(first)) if real and first else blank()
        if not p.rack:
            raise ValueError("There's nothing to export yet. Make a beat or pick a genre")
        if not real:
            for item in (*p.rack, *p.mixer.values()):
                item.fresh = True
            for fx in (x for s in p.mixer.values() for x in s.effects.values() if x):
                fx.fresh = True
        made = to_song(
            p, base, p.tempo or 130.0, self.studio.mirror.arrangements(p) if real else None,
            F.facts(base) if real else None,
        )  # fmt: skip
        for c, r in zip(made.channels, p.rack, strict=False):
            c.off = r.mute
        made.dropped = self.studio.mirror.dropped(p) if real else set()
        data = B.build(made, base, blank())
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
        return out, {
            at: knobs for at, it, _ in natives.every(p)
            if (knobs := dict(it.knobs) if it.fresh else dict(it.late))
        }  # fmt: skip

    def hand_over(self) -> dict[str, Any]:
        """Open the song in FL Studio, as a project of its own. FruityLang doesn't follow it."""
        studio, exe = self.studio, assets.fl_exe()
        if studio.engine.fake:
            raise ValueError("The simulator can't open projects: use the real FL Studio")
        if exe is None:
            raise FileNotFoundError("FL Studio isn't on this PC. Export the song as audio instead")
        if self.busy:
            raise ValueError("still busy with the last job")
        with self._lock:
            self.busy = "Opening in FL"
            try:
                self._say("working", text="Opening in FL Studio")
                p = studio.project.model_copy(deep=True)
                name = safe_name(p.name)
                folder, n = fruity_home() / "Projects" / name, 1
                while (path := folder / f"{name} {n}.flp").exists():
                    n += 1
                path, owed = self.write(p, path)
                suite.install_quietly()  # FL finds our plugins, which the song may be made of
                with studio.engine.visit():
                    ok, turned = self._give(exe, path, p.name, owed)
            finally:
                self.busy = ""
        text = "Open in FL Studio" if ok else "FL is still opening it, or is asking you something"
        if ok and owed and not turned:
            some = sorted({natives.item_name(p, at) for at in owed})
            more = f" and {len(some) - 3} more" if len(some) > 3 else ""
            names = ", ".join(some[:3])
            text += f". {names}{more} opened with the preset, not the knobs you turned"
        self._say("done", text=text, ok=ok)
        return {"path": str(path), "opened": ok, "text": text}

    def _give(
        self, exe: Path, path: Path, name: str, owed: dict[str, dict[str, float]]
    ) -> tuple[bool, bool]:
        """FL opens it, and turns the knobs of its own plugins when its script answers."""
        engine = self.studio.engine
        was = bool(engine.look_for_fl())
        subprocess.Popen([str(exe), str(path)], close_fds=True, cwd=str(exe.parent))
        end, ok = time.monotonic() + (30 if was else 75), False
        while time.monotonic() < end and not ok:
            time.sleep(0.3)
            self.skip_boxes()
            ok = open_title(engine) in (name, path.stem, path.name)
            if not ok and self._asking() and self.last.get("text") != ASKING:
                self._say("working", text=ASKING)
                end += 60
        if not ok or not owed:
            return ok, True
        end = time.monotonic() + 10
        while time.monotonic() < end and not engine.link():
            engine.watch_once()
            time.sleep(0.4)
        try:
            calls = [
                ("plugin.set", {"index": i, "slot": slot, "param": int(k), "value": v})
                for at, knobs in owed.items()
                for i, slot in (natives.place(at),)
                for k, v in knobs.items()
            ]
            engine.many(calls)
            engine.raw("project.save", {})
            time.sleep(1.0)  # it saves after it answers
        except Exception as e:  # no script in this FL: the presets are right, the knobs aren't
            log.info("FL didn't take the knobs: %s", e)
            return ok, False
        return ok, True

    def open(self, path: Path | None = None) -> dict[str, Any]:
        """Build if needed and open it in FL. Waits until FL has it."""
        studio = self.studio
        if studio.engine.fake:
            raise ValueError("The simulator can't open projects: use the real FL Studio")
        if studio.engine.apart:
            return self.hand_over()
        exe = assets.fl_exe()
        if exe is None:
            raise FileNotFoundError("Can't find FL Studio's program. Open it yourself once")
        if studio.skins.state["running"]:
            studio.skins.stop(handed=True)  # the user wants the song now; the faces can wait
            end = time.monotonic() + 20
            while studio.skins.state["running"] and time.monotonic() < end:
                time.sleep(0.1)
        with self._lock:
            self.busy = "Opening in FL"
            try:
                alone = studio.player.playing and studio.player.alone
                if not alone:  # our own player doesn't need FL: it goes on
                    self._spot = studio.player.spot() or self._spot
                    studio.player.stop(keep=True)  # it may be a play that has it opened
                if path is None:
                    linked = studio.project.linked
                    fresh = self.stale() or not linked or not Path(linked).is_file()
                    path = self.build() if fresh else Path(linked)
                self._say("working", text="Opening in FL Studio")
                before = self.info().get("loads", -1)
                running = bool(studio.engine.detect_fl())
                subprocess.Popen([str(exe), str(path)], close_fds=True, cwd=str(exe.parent))
                ok = self._wait_loaded(before if running else -1, 25 if running else 60)
            finally:
                self.busy = ""
        if ok:
            studio.hand.forget()
            # knobs FL's own plugins have here but not in the file
            studio.natives.pay()
        text = "Open in FL Studio" if ok else self._why_not()
        self._say("done", text=text, ok=ok)
        return {"path": str(path), "opened": ok, "text": text}

    def show_file(self, path: Path) -> bool:
        """Have FL open a file as it is, without it becoming the song here."""
        exe, engine = assets.fl_exe(), self.studio.engine
        if exe is None:
            raise FileNotFoundError("Can't find FL Studio's program. Open it yourself once")
        with self._lock:
            before, running = self.info().get("loads", -1), bool(engine.detect_fl())
            subprocess.Popen([str(exe), str(path)], close_fds=True, cwd=str(exe.parent))
            return self._wait_loaded(before if running else -1, 40 if running else 90, FACES)

    def _wait_loaded(self, before: int, seconds: float, throwaway: str = "") -> bool:
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            time.sleep(0.25)
            self.skip_boxes()
            for proc in self.studio.engine.detect_fl() if throwaway else ():
                dont_save(proc.pid, throwaway)
            got = self.info()
            if got and int(got.get("loads", -1)) != before and int(got.get("loads", 0)) > 0:
                self.studio.mirror.loads = int(got["loads"])
                return True
            if self._asking() and self.last.get("text") != ASKING:
                self._say("working", text=ASKING)
                end += 60  # the person may need a moment to answer
        return False

    def _asking(self) -> bool:
        """Is FL showing its "Save changes?" box?"""
        fl = self.studio.engine.detect_fl() if not self.studio.engine.fake else []
        return any(title == "Confirm" for proc in fl for _, title in _windows(proc.pid))

    def _why_not(self) -> str:
        return ASKING if self._asking() else "FL is still opening it, or is asking you something"

    def sync(self) -> None:
        """Bring FL up to date in the background (a sound or effect changed).

        Opening a project holds FL up, so it waits for a moment without such changes: five
        effects in a row open it once. A change made while FL is opening it isn't forgotten.
        """
        with self._sync:
            self._due = time.monotonic() + SYNC_AFTER
            if self._syncing:
                return
            self._syncing = True

        def go() -> None:
            self._spot, ok = None, False
            while True:
                while (wait := self._due - time.monotonic()) > 0:
                    time.sleep(min(wait, 0.1))
                while self.studio.skins.state["running"]:  # FL is showing its plugins' faces
                    time.sleep(0.5)
                asked = self._due
                try:
                    ok = bool(self.open().get("opened"))
                except Exception as e:
                    ok = False
                    log.exception("sync")
                    self._say("error", text=str(e)[:300])
                with self._sync:
                    if self._due == asked:
                        self._syncing = False
                        break
            if ok and self._spot:  # it was playing: carry on, now with the new sound
                with contextlib.suppress(Exception):
                    self.studio.player.resume(self._spot)

        threading.Thread(target=go, name="fruity-sync", daemon=True).start()

    def settle(self) -> None:
        """Wait until FL has what is on its way to it. Music that starts before then would be the
        song as it was, and cut off."""
        with self._sync:
            if self._syncing:
                self._due = min(self._due, time.monotonic())  # no need to wait for more changes
        while self._syncing:
            time.sleep(0.03)
        with self._lock:  # opened by hand
            pass
        self.studio.hand.settle()

    # ── importing ─────────────────────────────────────────────────────────

    def read(self, path: Path) -> model.Project:
        if path.suffix.lower() != ".flp" or not path.is_file():
            raise ValueError("that isn't an FL Studio project")
        base = B.take_apart(E.load(path))
        song = from_song(B.read(base), base.file.ppq, path)
        if self.studio.engine.apart:
            with_sounds(song, base)
        return self.studio.mirror.brought(song, path, F.facts(base))

    # ── audio ─────────────────────────────────────────────────────────────

    def export(self, formats: list[str], *, close: bool = False) -> dict[str, Any]:
        """Render the song to audio. FL can't render while it's open, so `close` allows us to
        close it for the render and open it again after."""
        bad = [f for f in formats if f not in FORMATS]
        if bad or not formats:
            raise ValueError(f"export to {', '.join(FORMATS)}")
        studio = self.studio
        if studio.engine.fake:
            raise ValueError("The simulator can't render audio: use the real FL Studio")
        running = bool(studio.engine.look_for_fl())
        if running and not close:
            return {
                "confirm": True,
                "text": "FL Studio has to close while it renders, then it reopens. Go ahead?",
            }
        if self.busy:
            raise ValueError("still busy with the last job")
        self.busy = "Exporting"
        threading.Thread(
            target=self._export, args=(formats, running), name="fruity-export", daemon=True
        ).start()
        return {"started": True}

    def _export(self, formats: list[str], running: bool) -> None:
        with self.studio.engine.visit():
            (self._export_linked if self.studio.engine.live else self._export_once)(
                formats, running
            )

    def _export_once(self, formats: list[str], running: bool) -> None:
        """FL renders a project written for this alone."""
        try:
            p, work = self.studio.project.model_copy(deep=True), fruity_home() / "cache" / "render"
            suite.install_quietly()
            path, owed = self.write(p, work / "song" / f"{safe_name(p.name)}.flp")
            exe = assets.fl_exe()
            if exe is None:
                raise FileNotFoundError("FL Studio isn't on this PC")
            if owed:
                self._say("working", text="Setting the knobs in FL")
                self._give(exe, path, p.name, owed)
            if running or owed:
                self._say("working", text="Closing FL for the render")
                self._close_fl()
            self._say("working", text="Rendering")
            out = self._render(path, formats)
            self.busy = ""
            self._say("done", text=f"Exported {len(out)} file{'s'[: len(out) > 1]}", files=out)
        except Exception as e:
            log.exception("export")
            self.busy = ""
            self._say("error", text=str(e)[:300])
        finally:
            self.busy = ""

    def _export_linked(self, formats: list[str], running: bool) -> None:
        try:
            self.studio.player.stop()
            linked = self.studio.project.linked
            if self.ours() or self.stale() or not linked or not Path(linked).is_file():
                path = self.build()
            else:
                path = Path(linked)
            opened = self.studio.natives.owed()
            if opened:  # the file hasn't got those knobs until FL has turned them
                self._say("working", text="Setting the knobs in FL")
                if not self.open(path)["opened"] or self.studio.natives.owed():
                    raise ValueError("FL has to open the song once before it can be exported")
                self.save_in_fl(path)
                path = Path(self.studio.project.linked or path)
            if running or opened:
                self._say("working", text="Closing FL for the render")
                self._close_fl()
            self._say("working", text="Rendering")
            out = self._render(path, formats)
            self._say("done", text=f"Exported {len(out)} file{'s'[: len(out) > 1]}", files=out)
            if running:
                exe = assets.fl_exe()
                subprocess.Popen([str(exe), str(path)], close_fds=True)
        except Exception as e:
            log.exception("export")
            self._say("error", text=str(e)[:300])
        finally:
            self.busy = ""

    def _close_fl(self) -> None:
        for proc in self.studio.engine.detect_fl():
            for hwnd, title in _windows(proc.pid):
                if "FL Studio" in title:
                    _close(hwnd)
        end = time.monotonic() + 90
        while self.studio.engine.detect_fl():
            if time.monotonic() > end:
                raise TimeoutError("FL didn't close. Answer its question, then export again.")
            time.sleep(0.3)

    def _render(self, path: Path, formats: list[str]) -> list[str]:
        exe = assets.fl_exe()
        if exe is None:
            raise FileNotFoundError("Can't find FL Studio's program")
        work = fruity_home() / "cache" / "render"
        work.mkdir(parents=True, exist_ok=True)
        for old in (f for f in work.iterdir() if f.is_file()):
            with contextlib.suppress(OSError):
                old.unlink()
        src = work / path.name
        src.write_bytes(path.read_bytes())  # FL writes the audio next to the project
        proc = subprocess.Popen([str(exe), "/R", f"/E{','.join(formats)}", str(src)])
        end = time.monotonic() + 1200
        problem = ""
        while proc.poll() is None:
            time.sleep(0.4)
            for hwnd, title in _windows(proc.pid):
                if title.startswith(TELLS):
                    problem = title  # e.g. a VST that moved: FL goes on without it
                    _close(hwnd)
            if time.monotonic() > end:
                proc.kill()
                raise TimeoutError("The render took over 20 minutes, so it was stopped.")
        folder = fruity_home() / "Exports"
        folder.mkdir(parents=True, exist_ok=True)
        out: list[str] = []
        stem, n = safe_name(self.studio.project.name), 1
        while any((folder / f"{stem}{'' if n == 1 else f' {n}'}.{f}").exists() for f in formats):
            n += 1
        for f in formats:
            made = src.with_suffix(f".{f}")
            if made.is_file() and made.stat().st_size > 1000:
                dst = folder / f"{stem}{'' if n == 1 else f' {n}'}.{f}"
                made.replace(dst)
                out.append(str(dst))
        if not out:
            why = f" FL said: {problem}." if problem else ""
            raise RuntimeError(f"FL closed without writing any audio.{why}")
        return out

    def show(self, path: str) -> dict[str, Any]:
        """Reveal a file we made in Explorer."""
        p = Path(path).resolve()
        home = fruity_home().resolve()
        if p == home / "Songs":
            p.mkdir(parents=True, exist_ok=True)
        if home not in p.parents or not p.exists():
            raise ValueError("that file isn't in the FruityLang folder")
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", str(p)])
        elif sys.platform == "darwin":
            from fruitylang import mac

            mac.reveal(p)
        return {"shown": str(p)}
