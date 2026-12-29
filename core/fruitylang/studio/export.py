"""Songs as files, made by FruityLang itself: MP3, WAV, FLAC and OGG, a file for every channel, and
MIDI. (An FL Studio project is written by files.py.)

The sound is worked out in a process of its own, so the song goes on playing and can be edited
while it is made, and a VST3 that crashes there takes nothing with it. That process reads a job
(a JSON file) and keeps writing how far it is beside it.
"""

from __future__ import annotations

import contextlib
import itertools
import json
import logging
import os
import struct
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang import ending
from fruitylang.paths import fruity_home
from fruitylang.studio import model
from fruitylang.studio.roles import role

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.export")

AUDIO = ("mp3", "wav", "flac", "ogg")
ALL = (*AUDIO, "mid", "flp")
RATE = 44100
QUALITY = {"cd": (44100, "PCM_24"), "video": (48000, "PCM_24"), "studio": (96000, "FLOAT")}
LOUD = {"mix": None, "stream": -14.0, "loud": -9.0}  # LUFS; "mix" leaves it as you hear it
TOP = -1.0  # dBTP: what streaming services ask for, so nothing clips when they re-encode it
PPQ = 480
TOGETHER = 0.8  # what the stems of a song peak at when they're played together: -2 dB
QUIET = 1e-4  # a stem with nothing louder than this has nothing in it


# ── MIDI ──────────────────────────────────────────────────────────────────


def _count(n: int) -> bytes:
    out = [n & 127]
    while n := n >> 7:
        out.append(n & 127 | 128)
    return bytes(reversed(out))


def _meta(kind: int, data: bytes) -> bytes:
    return bytes((0, 0xFF, kind)) + _count(len(data)) + data


def _track(body: bytes) -> bytes:
    body += b"\0\xff\x2f\0"
    return b"MTrk" + struct.pack(">I", len(body)) + body


# the keys of a drum kit every program and keyboard knows (General MIDI), best first
KIT = {
    "kick": (36, 35), "snare": (38, 40, 37), "clap": (39,), "hat": (42, 44, 70), "openhat": (46,),
    "tom": (45, 48, 41, 50, 43), "cymbal": (49, 57, 51, 55), "perc": (56, 54, 75, 76, 77, 64, 63),
}  # fmt: skip


def kit(p: model.Project, played: dict[int, set[int]]) -> dict[int, int]:
    """The drum key for each channel that is a drum: named as one, and always at its own pitch."""
    out: dict[int, int] = {}
    for ch in sorted(played):
        what = role(p.rack[ch].name)
        if what in KIT and played[ch] == {model.ROOT}:
            free = [k for k in (*KIT[what], *KIT["perc"]) if k not in out.values()]
            out[ch] = free[0] if free else KIT[what][0]
    return out


def midi(p: model.Project, tempo: float) -> bytes:
    """The open arrangement: a track for every channel that plays something. Drums are on MIDI's
    drum channel, so they are drums wherever the file is opened."""
    from fruitylang.studio.here import events

    tracks = [
        _track(
            _meta(3, p.name.encode("utf-8")[:120])
            + _meta(0x51, round(60e6 / tempo).to_bytes(3, "big"))
            + _meta(0x58, bytes((4, 2, 24, 8)))
        )
    ]
    keys: dict[tuple[int, int], dict[int, tuple[int, int]]] = {}  # start -> (end, velocity)
    for at, length, ch, key, vel in events(p)[0]:
        if ch < len(p.rack) and not p.rack[ch].mute:
            start = round(at * PPQ)
            end, loud = max(start + 1, round((at + length) * PPQ)), max(1, round(vel * 127))
            same = keys.setdefault((ch, key & 127), {})
            old = same.get(start, (0, 0))  # twice at once is one key in MIDI
            same[start] = max(end, old[0]), max(loud, old[1])
    by: dict[int, list[tuple[int, int, int, int]]] = {}  # (tick, 0 = let go first, key, velocity)
    for (ch, key), same in keys.items():
        starts = sorted(same)
        for start, then in zip(starts, [*starts[1:], 1 << 40], strict=True):
            end, loud = same[start]  # a key is let go before it is hit again
            by.setdefault(ch, []).extend([(start, 1, key, loud), (min(end, then), 0, key, 0)])
    played: dict[int, set[int]] = {}
    for ch, key in keys:
        played.setdefault(ch, set()).add(key)
    drums, n = kit(p, played), 0
    for ch in sorted(by):
        chan = n % 15  # sixteen there are, and the tenth is for drum kits
        chan += chan >= 9
        if ch in drums:
            chan = 9
        else:
            n += 1
        body, now = _meta(3, p.rack[ch].name.encode("utf-8")[:120]), 0
        for at, on, own, vel in sorted(by[ch]):
            key = drums.get(ch, own)
            body += _count(at - now) + bytes((0x90 | chan if on else 0x80 | chan, key, vel))
            now = at
        tracks.append(_track(body))
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ) + b"".join(tracks)


# ── sound, in the other process ───────────────────────────────────────────


def _write(path: Path, sound: Any, rate: int = RATE, bits: str = "PCM_24") -> None:
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    if rate > 48000 and path.suffix in (".mp3", ".ogg"):  # they stop at 48 kHz
        from fruitylang.studio.stems import resample

        sound, rate = resample(sound.T, rate, 48000).T, 48000
    how: dict[str, Any] = {".wav": {"subtype": bits}, ".flac": {"subtype": "PCM_24"}}
    how |= {".mp3": {"compression_level": 0.0, "bitrate_mode": "CONSTANT"}}  # 320 kbit/s
    how |= {".ogg": {"compression_level": 0.2}}
    with soundfile.SoundFile(  # pyright: ignore[reportUnknownMemberType]
        path, "w", rate, 2, **how.get(path.suffix, {})
    ) as f:
        for at in range(0, len(sound), 65536):  # the OGG writer can't take a whole song at once
            f.write(sound[at : at + 65536])  # pyright: ignore[reportUnknownMemberType]


def work(job_file: Path) -> int:
    """The other process: what the job says, into files. Its parts are [name, channel], or no
    channel for all of the song."""
    import numpy

    from fruitylang.studio import suite
    from fruitylang.studio.here import Here

    job = json.loads(job_file.read_text(encoding="utf-8"))
    said = job_file.with_suffix(".said")
    out: list[str] = []

    def say(**data: Any) -> None:
        tmp = said.with_suffix(".tmp")
        tmp.write_text(json.dumps({"files": out, **data}), encoding="utf-8")
        with contextlib.suppress(OSError):  # being read just now: the next one says more
            tmp.replace(said)

    try:
        p, here = model.Project.model_validate(job["song"]), Here()
        if not here.able:
            raise RuntimeError("FruityLang's sound engine is missing")
        suite.dll().lang_crew(0 if job["shared"] else 1)  # shared: others work beside this one
        parts: list[tuple[str, int | None]] = job["parts"]
        (rate, bits), goal = QUALITY[job["quality"]], LOUD[job["loud"]]
        measured: dict[str, float] = {}
        tempo = float(p.tempo or 130)
        told = Path(job["told"]) if job.get("told") else None
        raw, first = before_master(p) if told else p, int(bool(told and parts[0][1] is None))
        steps = len(parts) + first
        if told and first:  # how loud the parts are together, for whoever makes them
            sound = here.render(raw, tempo, rate, lambda x: say(done=x / steps), bare=True)
            tmp = told.with_suffix(".new")
            tmp.write_text(repr(level(sound)), encoding="utf-8")
            tmp.replace(told)
            del sound
        for n, (title, only) in enumerate(parts, first):
            song = p if only is None else alone(raw, only)

            def tell(done: float, n: int = n) -> None:
                say(done=(n + done) / steps)

            sound = here.render(song, tempo, rate, tell, bare=only is not None)
            if only is not None and told:
                sound *= _wait(told)
            if job.get("from"):  # a part: what was sounding already comes along
                sound = sound[round(job["from"] * 240 / tempo * rate) :].copy()
                n_in = min(len(sound), round(0.004 * rate))
                sound[:n_in] *= numpy.linspace(0, 1, n_in, dtype=sound.dtype)[:, None]
            if only is not None and abs(sound).max(initial=0.0) < QUIET:
                continue
            if only is None:
                if goal is not None:
                    sound, met = suite.finish(sound, rate, goal, TOP)
                else:
                    met = suite.measure(sound[:, 0], sound[:, 1], rate)
                measured = {"loud": round(met[0], 1), "peak": round(met[1], 1)}
            for f in job["formats"]:
                path = Path(job["folder"]) / f"{title}.{f}"
                _write(path, sound, rate, bits)
                out.append(str(path))
        say(done=1.0, ok=True, **measured)
        return 0
    except Exception as e:
        say(done=1.0, error=str(e)[:300] or type(e).__name__)
        return 1


def before_master(p: model.Project) -> model.Project:
    """The song without the effects on the master. A limiter treats one part alone otherwise than
    all of them together, so parts that went through it would never add up to the song."""
    out = p.model_copy(deep=True)
    if "0" in out.mixer:
        out.mixer["0"].effects = {}
    out.automation = [a for a in out.automation if a.target.on != "effect" or a.target.index]
    return out


def level(sound: Any) -> float:
    """How much all the parts are turned down so that together they stay under full."""
    top = float(abs(sound).max(initial=0.0))
    return min(1.0, TOGETHER / top) if top > 0 else 1.0


def _wait(told: Path) -> float:
    """The parts' shared level, once the process that makes the whole song has worked it out."""
    while True:  # ended from outside when that one can't
        with contextlib.suppress(OSError, ValueError):
            return float(told.read_text(encoding="utf-8"))
        time.sleep(0.1)


def until(p: model.Project, end: int) -> model.Project:
    """The song up to that bar. What is held across it ends there."""
    out = p.model_copy(deep=True)
    for k in ("clips", "automation", "outside"):
        some = [x for x in getattr(out, k) if x.start < end]
        for x in some:
            x.bars = min(x.bars, end - x.start)
        setattr(out, k, some)
    return out


def part(p: model.Project, first: int, count: int) -> model.Project:
    """Some bars of the song as a song of their own."""
    out = until(p, first + count)
    lengths = {x.id: x.bars for x in p.patterns}
    clips: list[model.Clip] = []
    for c in out.clips:
        if c.start + c.bars <= first + 1e-6 or c.pattern not in lengths:
            continue
        gone = max(0.0, first - c.start)
        c.offset = (c.offset + gone) % lengths[c.pattern]
        c.start, c.bars = max(0.0, c.start - first), c.bars - gone
        clips.append(c)
    out.clips = clips
    lying: list[model.Outside] = []
    for o in out.outside:
        gone = max(0.0, first - o.start)
        if o.bars > gone + 1e-6:
            o.offset += gone
            o.start, o.bars = max(0.0, o.start - first), o.bars - gone
            lying.append(o)
    out.outside = lying
    out.automation = _curves(out.automation, first)
    out.sections = [
        s.model_copy(update={"start": max(0.0, s.start - first)})
        for s in p.sections
        if first <= s.start < first + count
    ]
    out.span = None
    return out


def _curves(some: list[model.Automation], first: int) -> list[model.Automation]:
    """Automation from that bar on. A knob starts where it had got to by then."""
    from fruitylang.studio.here import bend

    out: list[model.Automation] = []
    rest: dict[str, model.Automation] = {}  # what a knob was left at, by which it is
    for a in sorted(some, key=lambda a: a.start):
        if a.start >= first:
            a.start -= first
            out.append(a)
            continue
        beat = min(first - a.start, a.bars) * 4
        dots = sorted(a.points)
        value = dots[0][1]
        for (b0, v0, _), (b1, v1, t) in itertools.pairwise(dots):
            if beat >= b1:
                value = v1
            elif beat > b0:
                value = v0 + (v1 - v0) * bend(t, (beat - b0) / (b1 - b0))
        left = a.start + a.bars - first
        points = [(0.0, value, 0.0), *((b - beat, v, t) for b, v, t in dots if b > beat)]
        now = a.model_copy(update={"start": 0.0, "bars": left, "points": points})
        if left > 1e-6:
            rest.pop(a.target.model_dump_json(), None)
            out.append(now)
        elif not a.mute:
            flat = [(0.0, value, 0.0), (0.25, value, 0.0)]
            rest[a.target.model_dump_json()] = now.model_copy(
                update={"bars": 1 / 16, "points": flat}
            )
    began = {a.target.model_dump_json() for a in out if a.start <= 0 and not a.mute}
    return [*(a for k, a in rest.items() if k not in began), *out]


def baked(p: model.Project) -> model.Project:
    """The song with its swing written into the notes, for FL Studio."""
    if not p.swing:
        return p
    out = p.model_copy(deep=True)
    out.swing = 0
    for pat in out.patterns:
        for key, row in pat.rows.items():
            pitch, notes = pat.notes.get(key, []), pat.roll.setdefault(key, [])
            for s, v in enumerate(row[: pat.steps()]):
                if v > 0:
                    note = (pitch[s] if s < len(pitch) else 0) or model.ROOT
                    notes.append((float(s), 1.0, note, v))
        pat.rows, pat.notes = {}, {}
        for key, notes in pat.roll.items():
            pat.roll[key] = [
                (at + p.swing / 2, max(0.12, n - p.swing / 2), note, v)
                if round(at) % 2 and abs(at - round(at)) < 0.02
                else (at, n, note, v)
                for at, n, note, v in notes
            ]
    return out


def alone(p: model.Project, channel: int) -> model.Project:
    """The song with only that channel in it, through the same mixer."""
    one = p.model_copy(deep=True)
    for n, r in enumerate(one.rack):
        r.mute = r.mute or n != channel
    for n, o in enumerate(audio_of(one)):
        o.mute = o.mute or len(one.rack) + n != channel
    return one


def audio_of(p: model.Project) -> list[model.Outside]:
    from fruitylang.studio.here import audio_clips

    return audio_clips(p)


def shares(parts: list[Any], many: int) -> list[list[Any]]:
    """The parts over so many processes. The whole song comes first and is the most work."""
    if many < 2 or len(parts) < 2:
        return [parts]
    rest = parts[1:]
    return [parts[:1], *(x for i in range(many - 1) if (x := rest[i :: many - 1]))]


def stems(p: model.Project) -> list[tuple[int, str]]:
    """The channels that play something, with a name for the file of each."""
    from fruitylang.studio.files import safe_name
    from fruitylang.studio.here import events

    lying = audio_of(p)
    names = [r.name for r in p.rack] + [o.name for o in lying]
    out: list[tuple[int, str]] = []
    taken: set[str] = set()
    # a piece of a recording is its channel's, not a part of its own
    own = {len(p.rack) + n: getattr(o, "channel", -1) for n, o in enumerate(lying)}
    heard = {e[2] for e in events(p)[0]}
    for ch in sorted({own[ch] if own.get(ch, -1) >= 0 else ch for ch in heard}):
        if ch >= len(names) or (ch < len(p.rack) and p.rack[ch].mute):
            continue
        name = base = safe_name(names[ch])
        n = 2
        while name.lower() in taken:
            name, n = f"{base} {n}", n + 1
        taken.add(name.lower())
        out.append((ch, name))
    return out


# ── and from here ─────────────────────────────────────────────────────────


class Stopped(Exception):
    """Somebody pressed Stop."""


class Exporter:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.procs: list[subprocess.Popen[bytes]] = []
        self.met: dict[str, float] = {}  # how loud the last one came out
        self.stopped = False

    def start(
        self,
        formats: list[str],
        *,
        parts: bool = False,
        pattern: str = "",
        quality: str = "cd",
        loud: str = "mix",
        bars: tuple[int, int] | None = None,
    ) -> dict[str, Any]:
        """Make these files in ~/FruityLang/Exports, of the song, of one pattern, or of some of
        its `bars` (first, how many). Progress comes as ``job`` events."""
        files, song = self.studio.files, self.studio.project.model_copy(deep=True)
        if bad := [f for f in formats if f not in ALL]:
            raise ValueError(f"FruityLang can't write {bad[0]}. It writes {', '.join(ALL)}")
        if not formats:
            raise ValueError("pick a format first")
        if quality not in QUALITY or loud not in LOUD:
            raise ValueError(f"quality is {', '.join(QUALITY)}; loudness is {', '.join(LOUD)}")
        if pattern:
            pat = song.pattern(pattern)
            if pat is None or not pat.channels():
                raise ValueError("That pattern has no notes yet")
            song.clips = [model.Clip(id="only", pattern=pat.id, lane=0, start=0, bars=pat.bars)]
            song.lanes, song.outside, song.automation = [], [], []
            song.name = f"{song.name} - {pat.name}"
        if not song.clips and not song.outside:
            raise ValueError("The playlist is empty, so there's nothing to export yet")
        if bars and not pattern:
            first, count = max(0, bars[0]), bars[1]
            if count < 1 or first >= song.length():
                raise ValueError("There's nothing in those bars")
            count = min(count, song.length() - first)
            bars = (first, count) if (first, count) != (0, song.length()) else None
            if bars:
                song.name += f" - bars {first + 1} to {first + count}"
        else:
            bars = None
        if files.busy:
            raise ValueError("still busy with the last job")
        files.busy, self.stopped = "Exporting", False
        threading.Thread(
            target=self._go,
            args=(song, formats, parts, quality, loud, bars),
            name="fruity-export",
            daemon=True,
        ).start()
        return {"started": True}

    def close(self) -> None:
        for p in self.procs:
            ending.end(p)

    def cancel(self) -> dict[str, Any]:
        """Stop the one that runs."""
        if self.studio.files.busy != "Exporting":
            return {"stopped": False}
        self.stopped = True
        self.close()
        return {"stopped": True}

    def _go(
        self, song: model.Project, formats: list[str], parts: bool, quality: str, loud: str,
        bars: tuple[int, int] | None,
    ) -> None:  # fmt: skip
        files = self.studio.files
        try:
            say = files._say  # pyright: ignore[reportPrivateUsage]
            out = self.make(song, formats, parts, say, quality, loud, bars)
            text = f"Exported {len(out)} file{'s'[: len(out) != 1]}"
            if "loud" in self.met:
                text += f". {self.met['loud']:g} LUFS, peaks at {self.met['peak']:g} dB"
            files.busy = ""
            files._say("done", text=text, files=out)  # pyright: ignore[reportPrivateUsage]
        except Stopped:
            files.busy = ""
            files._say("done", text="Export stopped", files=[])  # pyright: ignore[reportPrivateUsage]
        except Exception as e:
            log.exception("export")
            files.busy = ""
            files._say("error", text=str(e)[:300])  # pyright: ignore[reportPrivateUsage]
        finally:
            self.stopped = False

    def make(
        self,
        song: model.Project,
        formats: list[str],
        parts: bool,
        say: Callable[..., None],
        quality: str = "cd",
        loud: str = "mix",
        bars: tuple[int, int] | None = None,
    ) -> list[str]:
        from fruitylang.studio.files import safe_name

        folder = fruity_home() / "Exports"
        stem, n = safe_name(song.name), 1
        while (
            any(folder.glob(f"{_literal(name := stem if n == 1 else f'{stem} {n}')}.*"))
            or (folder / name).exists()
        ):
            n += 1
        if parts:  # many files: a folder of their own
            folder /= name
        folder.mkdir(parents=True, exist_ok=True)
        self.met = {}
        try:
            return self._all(song, formats, parts, folder, name, say, quality, loud, bars)
        except Stopped:  # the name was free before, so all there is of it is from now
            for f in [*folder.iterdir()] if parts else [*folder.glob(f"{_literal(name)}.*")]:
                with contextlib.suppress(OSError):
                    f.unlink()
            if parts:
                with contextlib.suppress(OSError):
                    folder.rmdir()
            raise

    def _all(
        self, song: model.Project, formats: list[str], parts: bool, folder: Path, name: str,
        say: Callable[..., None], quality: str, loud: str, bars: tuple[int, int] | None,
    ) -> list[str]:  # fmt: skip
        out: list[str] = []
        whole = song
        if bars:
            song = part(whole, *bars)
        if "mid" in formats:
            path = folder / f"{name}.mid"
            path.write_bytes(midi(song, float(song.tempo or 130)))
            out.append(str(path))
        if "flp" in formats:
            out.append(str(self.studio.files.write(baked(song), folder / f"{name}.flp")[0]))
        sound = [f for f in formats if f in AUDIO]
        if sound:
            if bars:
                song = until(whole, sum(bars))
            first = bars[0] if bars else 0
            out += self._sound(song, sound, parts, folder, name, say, quality, loud, first)
        return out

    def _sound(
        self, song: model.Project, formats: list[str], parts: bool, folder: Path, name: str,
        say: Callable[..., None], quality: str, loud: str, first: int = 0,
    ) -> list[str]:  # fmt: skip
        work_in = fruity_home() / "cache" / "export"
        work_in.mkdir(parents=True, exist_ok=True)
        for old in work_in.glob("*"):
            with contextlib.suppress(OSError):
                old.unlink()
        whole: list[tuple[str, int | None]] = [(name, None)]
        rest = [(f"{name} - {title}", i) for i, title in stems(song)] if parts else []
        many = max(1, min(4, (os.cpu_count() or 2) - 1))  # one is left for you
        me = [] if getattr(sys, "frozen", False) else ["-m", "fruitylang.launcher"]
        quiet = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        # at normal priority: what plays has its own, higher one, and below normal a busy PC would
        # hardly let it work
        jobs: list[Path] = []
        told = work_in / f"{time.time_ns()}.level"
        self.procs = []
        for n, share in enumerate(shares([*whole, *rest], many)):
            if self.stopped:
                break
            job = work_in / f"{time.time_ns()}-{n}.json"
            doc = {"song": song.model_dump(mode="json"), "formats": formats, "parts": share,
                   "folder": str(folder), "shared": bool(rest), "quality": quality,
                   "loud": loud, "from": first, "told": str(told) if rest else ""}  # fmt: skip
            job.write_text(json.dumps(doc), encoding="utf-8")
            jobs.append(job)
            self.procs.append(
                ending.run(
                    [sys.executable, *me, "--render", str(job)], creationflags=quiet,
                    close_fds=True, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            )  # fmt: skip
        states: list[dict[str, Any]] = [{} for _ in jobs]
        last = ""
        while True:
            over = all(p.poll() is not None for p in self.procs)
            for n, job in enumerate(jobs):
                with contextlib.suppress(OSError, ValueError):
                    states[n] = json.loads(job.with_suffix(".said").read_text(encoding="utf-8"))
            done = sum(float(x.get("done", 0)) for x in states) / len(states)
            text = f"Exporting, {round(done * 100)}%"
            if over:
                break
            if not told.exists() and self.procs[0].poll() is not None:
                self.close()  # nobody is left to say how loud the others should be
            if text != last:
                last = text
                say("working", text=text, done=done, stop="/project/export/cancel")
            time.sleep(0.2)
            if self.stopped:  # also one that began just then
                self.close()
        for job in jobs:
            for f in (job, job.with_suffix(".said"), told):
                with contextlib.suppress(OSError):
                    f.unlink()
        if self.stopped:
            raise Stopped
        bad = [x for x in states if not x.get("ok")]
        if bad:
            why = bad[0].get("error") or "a plugin in it stopped the export"
            raise RuntimeError(f"The song couldn't be exported: {why}")
        self.met = next((x for x in states if "loud" in x), dict[str, float]())
        return [str(f) for x in states for f in x.get("files", [])]


def _literal(name: str) -> str:
    """A name for glob, with nothing in it that means something there."""
    return "".join(f"[{c}]" if c in "[]*?" else c for c in name)
