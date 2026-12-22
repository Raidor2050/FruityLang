"""Songs as files, made by FruityLang itself: MP3, WAV, FLAC and OGG, a file for every channel, and
MIDI. (An FL Studio project is written by files.py.)

The sound is worked out in a process of its own, so the song goes on playing and can be edited
while it is made, and a VST3 that crashes there takes nothing with it. That process reads a job
(a JSON file) and keeps writing how far it is beside it.
"""

from __future__ import annotations

import contextlib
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

from fruitylang.paths import fruity_home
from fruitylang.studio import model

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.export")

AUDIO = ("mp3", "wav", "flac", "ogg")
ALL = (*AUDIO, "mid", "flp")
RATE = 44100
PPQ = 480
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


def midi(p: model.Project, tempo: float) -> bytes:
    """The open arrangement: a track for every channel that plays something."""
    from fruitylang.studio.here import events

    tracks = [
        _track(
            _meta(3, p.name.encode("utf-8")[:120])
            + _meta(0x51, round(60e6 / tempo).to_bytes(3, "big"))
            + _meta(0x58, bytes((4, 2, 24, 8)))
        )
    ]
    by: dict[int, list[tuple[int, int, int, int]]] = {}  # (tick, 0 = let go first, key, velocity)
    for at, length, ch, key, vel in events(p)[0]:
        if ch < len(p.rack):
            start = round(at * PPQ)
            end = max(start + 1, round((at + length) * PPQ))
            by.setdefault(ch, []).extend(
                [(start, 1, key, max(1, round(vel * 127))), (end, 0, key, 0)]
            )
    for n, ch in enumerate(sorted(by)):
        chan = n % 15  # sixteen there are, and the tenth is for drum kits
        chan += chan >= 9
        body, now = _meta(3, p.rack[ch].name.encode("utf-8")[:120]), 0
        for at, on, key, vel in sorted(by[ch]):
            body += _count(at - now) + bytes((0x90 | chan if on else 0x80 | chan, key & 127, vel))
            now = at
        tracks.append(_track(body))
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(tracks), PPQ) + b"".join(tracks)


# ── sound, in the other process ───────────────────────────────────────────


def _write(path: Path, sound: Any) -> None:
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    how: dict[str, Any] = {".wav": {"subtype": "PCM_24"}, ".flac": {"subtype": "PCM_24"}}
    how |= {".mp3": {"compression_level": 0.0, "bitrate_mode": "CONSTANT"}}  # 320 kbit/s
    how |= {".ogg": {"compression_level": 0.2}}
    with soundfile.SoundFile(  # pyright: ignore[reportUnknownMemberType]
        path, "w", RATE, 2, **how.get(path.suffix, {})
    ) as f:
        for at in range(0, len(sound), 65536):  # the OGG writer can't take a whole song at once
            f.write(sound[at : at + 65536])  # pyright: ignore[reportUnknownMemberType]


def work(job_file: Path) -> int:
    """The other process: what the job says, into files. Its parts are [name, channel], or no
    channel for all of the song."""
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
        if job["shared"]:  # others work beside this one: a core for each
            suite.dll().lang_crew(0)
        parts: list[tuple[str, int | None]] = job["parts"]
        for n, (title, only) in enumerate(parts):
            song = p if only is None else alone(p, only)

            def tell(done: float, n: int = n) -> None:
                say(done=(n + done) / len(parts))

            sound = here.render(song, float(p.tempo or 130), RATE, tell)
            if only is not None and abs(sound).max(initial=0.0) < QUIET:
                continue
            for f in job["formats"]:
                path = Path(job["folder"]) / f"{title}.{f}"
                _write(path, sound)
                out.append(str(path))
        say(done=1.0, ok=True)
        return 0
    except Exception as e:
        say(done=1.0, error=str(e)[:300] or type(e).__name__)
        return 1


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

    names = [r.name for r in p.rack] + [o.name for o in audio_of(p)]
    out: list[tuple[int, str]] = []
    taken: set[str] = set()
    for ch in sorted({e[2] for e in events(p)[0]}):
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


class Exporter:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.procs: list[subprocess.Popen[bytes]] = []

    def start(self, formats: list[str], *, parts: bool = False) -> dict[str, Any]:
        """Make these files in ~/FruityLang/Exports. Progress comes as ``job`` events."""
        files, song = self.studio.files, self.studio.project.model_copy(deep=True)
        if bad := [f for f in formats if f not in ALL]:
            raise ValueError(f"FruityLang can't write {bad[0]}. It writes {', '.join(ALL)}")
        if not formats:
            raise ValueError("pick a format first")
        if not song.clips and not song.outside:
            raise ValueError("The playlist is empty, so there's nothing to export yet")
        if files.busy:
            raise ValueError("still busy with the last job")
        files.busy = "Exporting"
        threading.Thread(
            target=self._go, args=(song, formats, parts), name="fruity-export", daemon=True
        ).start()
        return {"started": True}

    def close(self) -> None:
        for p in self.procs:
            if p.poll() is None:
                p.kill()

    def _go(self, song: model.Project, formats: list[str], parts: bool) -> None:
        files = self.studio.files
        try:
            out = self.make(song, formats, parts, files._say)  # pyright: ignore[reportPrivateUsage]
            text = f"Exported {len(out)} file{'s'[: len(out) != 1]}"
            files.busy = ""
            files._say("done", text=text, files=out)  # pyright: ignore[reportPrivateUsage]
        except Exception as e:
            log.exception("export")
            files.busy = ""
            files._say("error", text=str(e)[:300])  # pyright: ignore[reportPrivateUsage]

    def make(
        self, song: model.Project, formats: list[str], parts: bool, say: Callable[..., None]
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
        out: list[str] = []
        if "mid" in formats:
            path = folder / f"{name}.mid"
            path.write_bytes(midi(song, float(song.tempo or 130)))
            out.append(str(path))
        if "flp" in formats:
            out.append(str(self.studio.files.write(song, folder / f"{name}.flp")[0]))
        sound = [f for f in formats if f in AUDIO]
        if sound:
            out += self._sound(song, sound, parts, folder, name, say)
        return out

    def _sound(
        self, song: model.Project, formats: list[str], parts: bool, folder: Path, name: str,
        say: Callable[..., None],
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
        if sys.platform == "win32":
            quiet |= subprocess.BELOW_NORMAL_PRIORITY_CLASS  # what plays now comes first
        jobs: list[Path] = []
        self.procs = []
        for n, share in enumerate(shares([*whole, *rest], many)):
            job = work_in / f"{time.time_ns()}-{n}.json"
            doc = {"song": song.model_dump(mode="json"), "formats": formats, "parts": share,
                   "folder": str(folder), "shared": bool(rest)}  # fmt: skip
            job.write_text(json.dumps(doc), encoding="utf-8")
            jobs.append(job)
            self.procs.append(
                subprocess.Popen(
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
            if text != last:
                last = text
                say("working", text=text, done=done)
            time.sleep(0.2)
        for job in jobs:
            for f in (job, job.with_suffix(".said")):
                with contextlib.suppress(OSError):
                    f.unlink()
        bad = [x for x in states if not x.get("ok")]
        if bad:
            why = bad[0].get("error") or "a plugin in it stopped the export"
            raise RuntimeError(f"The song couldn't be exported: {why}")
        return [str(f) for x in states for f in x.get("files", [])]


def _literal(name: str) -> str:
    """A name for glob, with nothing in it that means something there."""
    return "".join(f"[{c}]" if c in "[]*?" else c for c in name)
