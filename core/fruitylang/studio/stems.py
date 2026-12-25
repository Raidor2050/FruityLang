"""Real stems: the user's own copy of a song, taken apart into drums, bass, vocals and the rest.

A model called HT-Demucs (Meta, MIT licence; the ONNX copy is StemSplitio's, MIT) does it on this
computer, in a process of its own. It is 166 MB, so it isn't inside FruityLang: it is fetched once,
when the user asks for it, checked against the sum below and kept in the FruityLang folder.

The sound is always a file the user has. YouTube doesn't let programs take a video's sound or split
it, so that is never done; the stems can be lined up with the video and played beside it, exactly
as a MIDI file is (match.py). What each stem plays is written out as notes as well (listen.py).
"""

# pyright: basic
from __future__ import annotations

import contextlib
import io
import json
import logging
import math
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

import numpy as np

from fruitylang.paths import fruity_home
from fruitylang.studio import hearing, model, ort

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.stems")

REVISION = "d54ed9eb60e258ea82131c6ee14578628816456a"
SOURCE = (f"https://huggingface.co/StemSplitio/htdemucs-onnx/resolve/{REVISION}/"
          "htdemucs_fp16weights.onnx")  # fmt: skip
SUM = "d05c269d0178d2a72ad484b10b11dd370193fc923201c3b27a99f848745db70a"
SIZE = 165_612_636
RATE = 44100
PIECE = 343_980  # samples the model takes at once: 7.8 s
OUT = ("drums", "bass", "other", "vocals")  # in the model's order
NAMES = {"drums": "Drums", "bass": "Bass", "other": "Other", "vocals": "Vocals"}
COLORS = {"drums": "#3fd6dd", "bass": "#ff6fa8", "other": "#ffc46b", "vocals": "#b18cff"}
LANES = {"drums": "drums", "bass": "bass", "other": "chords", "vocals": "melody"}
LONGEST = 12 * 60  # seconds


def model_file() -> Path:
    return fruity_home() / "stems" / "htdemucs-1.onnx"


def folder() -> Path:
    return fruity_home() / "Stems"


def able() -> bool:
    return ort.dll() is not None


# ── in the other process ──────────────────────────────────────────────────


def decode(data: bytes) -> Any:
    """Any common audio file as (2, samples) at 44.1 kHz."""
    import soundfile

    try:
        raw, rate = soundfile.read(io.BytesIO(data), dtype="float32", always_2d=True)
    except Exception:
        raise ValueError("that audio file can't be read: try WAV, MP3, FLAC or OGG") from None
    x = np.asarray(raw[: int(rate * LONGEST), :2], np.float32).T
    if x.shape[0] == 1:
        x = np.repeat(x, 2, axis=0)
    if x.shape[1] < rate * 4 or float(np.abs(x).max()) < 1e-3:
        raise ValueError("that's too short or too quiet to take apart")
    return resample(x, rate, RATE) if rate != RATE else x


def resample(x: Any, had: int, want: int) -> Any:
    """Through its spectrum, over a length both rates divide evenly."""
    n, both = x.shape[1], math.gcd(had, want)
    up, down = want // both, had // both
    least = math.ceil((n + 4096) / down)
    k = min(m << max(0, math.ceil(math.log2(least / m))) for m in (1, 3, 5, 9, 15))
    out = [
        np.fft.irfft(np.fft.rfft(one, k * down)[: k * min(up, down) // 2 + 1], k * up)
        for one in x.astype(np.float32)
    ]
    return (np.stack(out)[:, : int(n * want / had)] * (want / had)).astype(np.float32)


def split(x: Any, run: Callable[[Any], Any], tell: Callable[[float], None]) -> Any:
    """(2, samples) -> (4, 2, samples), in pieces that overlap by a quarter."""
    total, over = x.shape[1], PIECE // 4
    mean, size = float(x.mean()), float(x.std()) + 1e-8
    x = (x - mean) / size
    fade = np.minimum(1, np.minimum(np.arange(1, PIECE + 1), np.arange(PIECE, 0, -1)) / over)
    out, weight = np.zeros((4, 2, total), np.float32), np.zeros(total, np.float32)
    starts = list(range(0, max(1, total - over), PIECE - over))
    for i, a in enumerate(starts):
        piece = x[:, a : a + PIECE]
        n = piece.shape[1]
        got = run(np.pad(piece, ((0, 0), (0, PIECE - n)))[None])
        out[:, :, a : a + n] += got[:, :, :n] * fade[:n].astype(np.float32)
        weight[a : a + n] += fade[:n].astype(np.float32)
        tell((i + 1) / len(starts))
    return out / np.maximum(weight, 1e-6) * size


def work(job_file: Path) -> int:
    """`--stems job.json`: {"sound", "into", "model"}. Leaves four WAVs, the notes and the numbers
    to match by; says how far it is beside the job."""
    import soundfile

    from fruitylang.studio import listen, match

    job = json.loads(job_file.read_text(encoding="utf-8"))
    into, said = Path(job["into"]), job_file.with_suffix(".said")

    def say(**data: Any) -> None:
        tmp = said.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        with contextlib.suppress(OSError):
            tmp.replace(said)

    try:
        say(done=0.0)
        x = decode(Path(job["sound"]).read_bytes())
        engine = ort.Model(Path(job["model"]), max(1, (os.cpu_count() or 2) - 1))
        shape = (1, 4, 2, PIECE)
        parts = split(x, lambda p: engine.run(p, b"mix", b"stems", shape)[0],
                      lambda part: say(done=0.92 * part))  # fmt: skip
        down = [listen.mono(p, RATE) for p in (x, *parts)]
        heard = listen.hear(down[0], None, dict(zip(OUT, down[1:], strict=True)))
        # the first bar line of the song goes on a bar line of the playlist
        bar = 240 / heard.tempo
        lead = math.ceil(heard.first / bar - 1e-3) * bar - heard.first
        front = round(max(0.0, lead) * RATE)
        into.mkdir(parents=True, exist_ok=True)
        files: dict[str, str] = {}
        for name, p in zip(OUT, parts, strict=True):
            path = into / f"{NAMES[name]}.wav"
            sound = np.pad(p, ((0, 0), (front, 0))).T
            if float(np.abs(sound).max()) < 0.01:
                continue
            soundfile.write(path, np.clip(sound, -1, 1), RATE, subtype="PCM_16")
            files[name] = path.name
        what = match.features(np.pad(down[0], (round(front / RATE * listen.RATE), 0)), listen.RATE)
        np.savez_compressed(into / "match.npz", **what)
        shift = round((heard.first + max(0.0, lead)) / bar) * 16
        lines = heard.lines().items()
        notes = {k: [[round(n[0] + shift, 3), *n[1:]] for n in v] for k, v in lines}
        row = {
            "tempo": heard.tempo,
            "key": heard.key,
            "files": files,
            "notes": notes,
            "chords": heard.chords,
            "seconds": round((x.shape[1] + front) / RATE, 2),
        }
        (into / "stems.json").write_text(json.dumps(row), encoding="utf-8")
        say(done=1.0, ok=True)
        return 0
    except Exception as e:
        log.exception("taking the song apart")
        say(error=str(e) if isinstance(e, ValueError) else f"{type(e).__name__}: {e}"[:200])
        return 1


# ── from here ─────────────────────────────────────────────────────────────


class Splitter:
    """The one job at a time, and the model's one download."""

    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.proc: subprocess.Popen[bytes] | None = None
        self.now: dict[str, Any] = {"phase": ""}  # "", model, working, done, error
        self._stop = threading.Event()
        self._lock = threading.Lock()

    def state(self) -> dict[str, Any]:
        ready = model_file().is_file()
        return {**self.now, "able": able(), "model": ready, "size": SIZE}

    def _say(self, **data: Any) -> None:
        self.now = data
        self.studio.emit({"event": "stems", **data})

    def start(self, body: dict[str, Any]) -> dict[str, Any]:
        """{"path", "title", "artist"?}. Fetches the model first if "fetch" says it may."""
        sound = Path(str(body.get("path") or ""))
        if not sound.is_file():
            raise ValueError("that file isn't there any more")
        if not able():
            raise ValueError("This build of FruityLang can't split songs")
        if not model_file().is_file() and not body.get("fetch"):
            raise ValueError("The splitter hasn't been downloaded yet")
        title = str(body.get("title") or sound.stem)[:120]
        artist = str(body.get("artist") or "")[:80]
        with self._lock:
            if self.now["phase"] in ("model", "working"):
                raise ValueError("One song is being taken apart already")
            self._stop.clear()
            self.now = {"phase": "working", "done": 0.0}
        threading.Thread(target=self._go, args=(sound, place(title, artist)), daemon=True,
                         name="fruity-stems").start()  # fmt: skip
        return self.state()

    def stop(self) -> dict[str, Any]:
        self._stop.set()
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
        return self.state()

    close = stop

    def _go(self, sound: Path, into: Path) -> None:
        try:
            if not model_file().is_file():
                self._fetch()
            self._split(sound, into)
            self._say(phase="done", id=ident(into), name=into.name)
        except Exception as e:
            if self._stop.is_set():
                self._say(phase="")
                return
            log.warning("stems: %s", e)
            why = str(e) if isinstance(e, ValueError) else "The song couldn't be taken apart"
            self._say(phase="error", text=why)

    def _fetch(self) -> None:
        at, part = model_file(), model_file().with_suffix(".part")
        at.parent.mkdir(parents=True, exist_ok=True)

        def tell(done: float) -> None:
            if self._stop.is_set():
                raise InterruptedError
            self._say(phase="model", done=round(done, 3))

        try:
            hearing.grab(SOURCE, SIZE, SUM, part, tell)
            part.replace(at)
        except (OSError, ValueError) as e:
            log.warning("the splitter didn't come: %s", e)
            raise ValueError("The download stopped. Check the internet and try again") from None
        finally:
            with contextlib.suppress(OSError):
                part.unlink()

    def _split(self, sound: Path, into: Path) -> None:
        work_in = fruity_home() / "cache" / "stems"
        work_in.mkdir(parents=True, exist_ok=True)
        number = time.time_ns()
        job, fresh = work_in / f"{number}.json", work_in / str(number)
        doc = {"sound": str(sound), "into": str(fresh), "model": str(model_file())}
        job.write_text(json.dumps(doc), encoding="utf-8")
        me = [] if getattr(sys, "frozen", False) else ["-m", "fruitylang.launcher"]
        quiet = 0
        if sys.platform == "win32":
            quiet = subprocess.CREATE_NO_WINDOW  # normal priority, or a busy PC leaves it standing
        said: dict[str, Any] = {}
        try:
            self.proc = subprocess.Popen(
                [sys.executable, *me, "--stems", str(job)], creationflags=quiet, close_fds=True,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
            )  # fmt: skip
            over = False
            while not over:
                over = self.proc.poll() is not None
                with contextlib.suppress(OSError, ValueError):
                    said = json.loads(job.with_suffix(".said").read_text(encoding="utf-8"))
                self._say(phase="working", done=round(float(said.get("done", 0)), 3))
                self._stop.wait(0.5)
            if self._stop.is_set():
                raise InterruptedError
            if not said.get("ok"):
                raise ValueError(said.get("error") or "The splitter stopped by itself")
            into.mkdir(parents=True, exist_ok=True)
            for f in fresh.iterdir():  # over the last time, only once all of it is there
                f.replace(into / f.name)
        finally:
            for f in (job, job.with_suffix(".said")):
                with contextlib.suppress(OSError):
                    f.unlink()
            shutil.rmtree(fresh, ignore_errors=True)


def place(title: str, artist: str) -> Path:
    from fruitylang.studio import songbook

    return folder() / songbook.place(title, artist).name


def ident(at: Path) -> str:
    return f"s:{at.name}"


def bring(data: bytes, name: str) -> dict[str, Any]:
    """A file dropped on the window: kept with the stems, so it can be split again."""
    clean = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" .")[:120]
    if Path(clean).suffix.lower() not in (".wav", ".mp3", ".flac", ".ogg", ".aif", ".aiff"):
        raise ValueError("Pick a WAV, MP3, FLAC or OGG file")
    at = folder() / "Originals"
    at.mkdir(parents=True, exist_ok=True)
    (at / clean).write_bytes(data)
    return {"path": str(at / clean), "name": clean}


def read(which: str) -> dict[str, Any]:
    """Stems that were made, in the same shape as a MIDI file that was read (tunes.look)."""
    at = folder() / Path(which.removeprefix("s:")).name
    try:
        row = json.loads((at / "stems.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise ValueError("Those stems aren't there any more") from None
    step = 15 / float(row["tempo"])
    parts = [
        {"part": LANES[k], "name": NAMES[k],
         "notes": [[*n, round(n[0] * step, 4), round(n[1] * step, 4)] for n in v]}
        for k, v in row["notes"].items() if v
    ]  # fmt: skip
    files = {k: str(at / f) for k, f in row["files"].items() if (at / f).is_file()}
    return {
        "id": ident(at), "name": at.name, "tempo": row["tempo"], "key": row["key"],
        "seconds": row["seconds"], "count": sum(len(p["notes"]) for p in parts), "parts": parts,
        "clock": [[0, 0], [1600, 1600 * step]], "remarks": [], "stems": files,
    }  # fmt: skip


def numbers(which: str) -> dict[str, Any]:
    with np.load(folder() / Path(which.removeprefix("s:")).name / "match.npz") as z:
        return {k: z[k] for k in ("notes", "hits")}


def put(out: model.Project, song: dict[str, Any], lane: int, tempo: float) -> list[str]:
    """The four sounds on tracks of their own, from bar 1. Gives the new clips."""
    from fruitylang.studio.edits import new_id

    clips: list[str] = []
    for name, path in song["stems"].items():
        index = len(out.rack)
        out.rack.append(model.Instrument(name=NAMES[name], sound=path, color=COLORS[name],
                                         insert=min(126, index + 1), cut=True))  # fmt: skip
        bars = max(1, min(model.MAX_PATTERN, math.ceil(song["seconds"] * tempo / 240)))
        row = [100] + [0] * (bars * model.STEPS_PER_BAR - 1)
        p = model.Pattern(id=new_id("p"), name=NAMES[name], color=COLORS[name], bars=bars,
                          rows={str(index): row},
                          own=model.Own(tempo=song.get("tempo") or 0, key=song.get("key") or "",
                                        asked=True))  # fmt: skip
        while len(out.lanes) <= lane:
            out.lanes.append(model.Lane(name=f"Track {len(out.lanes) + 1}"))
        if out.lanes[lane].name == f"Track {lane + 1}":
            out.lanes[lane].name = NAMES[name]
        clip = model.Clip(id=new_id("c"), pattern=p.id, lane=lane, start=0, bars=bars)
        out.patterns.append(p)
        out.clips.append(clip)
        clips.append(clip.id)
        lane += 1
    return clips
