"""The Mix/DJ tab's crate: songs, what is known of them, their parts, and mixes on tape.

A song goes in as a file of the user's, or as a song FruityLang made. It is listened to once
(djlook.py), several at a time and in processes of their own (djears.py), so what plays goes on
playing. What was found is kept for good in DJ/Analysis, so a song that comes back is known at
once. Its sound is read from the file when a deck wants it, which takes under a second.
"""

# pyright: basic
from __future__ import annotations

import contextlib
import json
import logging
import os
import re
import subprocess
import sys
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.paths import fruity_home
from fruitylang.studio import djclips, model
from fruitylang.studio.djears import STAY, Ear, crew, fingerprint
from fruitylang.studio.djears import put as _put
from fruitylang.studio.djlists import Lists, read_m3u
from fruitylang.studio.roles import DRUMS

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.dj")

RATE = 44100
KINDS = (".wav", ".mp3", ".flac", ".ogg", ".aif", ".aiff", ".opus")
PARTS = ("drums", "bass", "vocals")  # the rest is what is left when these are taken away
READY = 200_000_000  # bytes of sound kept in memory for the decks
CLIPS = 40  # clips of songs that are closed which stay ready for the decks
MOST = 5000  # files from one folder at a time
PADS = 8
MINE = ("title", "artist", "genre", "cues", "stars", "plays", "last")  # what the user made of it
HEARD = ("seconds", "frames", "tempo", "even", "first", "beats", "down", "key", "sure", "loud",
         "peak", "phrases", "energy", "cover")  # fmt: skip
SAYS = {"intro": "Intro", "verse": "Groove", "build": "Build", "drop": "Drop", "chorus": "Peak",
        "break": "Break", "outro": "Outro"}  # fmt: skip


def folder() -> Path:
    at = fruity_home() / "DJ"
    at.mkdir(parents=True, exist_ok=True)
    return at


def ready() -> Path:
    at = fruity_home() / "cache" / "dj"
    at.mkdir(parents=True, exist_ok=True)
    return at


def kept() -> Path:
    """What is known of each song: its waveform, cover and all that was heard."""
    at = folder() / "Analysis"
    at.mkdir(parents=True, exist_ok=True)
    return at


def _together(waves: list[tuple[str, Any]]) -> dict[str, Any]:
    """Waves of one name added up, and all as long as the longest: each rings out its own way."""
    import numpy as np

    long = max(len(x) for _, x in waves)
    sound: dict[str, Any] = {}
    for name, x in waves:
        x = np.pad(x, ((0, long - len(x)), (0, 0)))
        sound[name] = sound[name] + x if name in sound else x
    return sound


def clean(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" .")[:100] or "Song"


class Pour:
    """A song's sound while it is read: whoever wants it gets each piece as soon as it is there."""

    def __init__(self) -> None:
        self.parts: list[bytes] = []
        self.size = 0
        self.over = False
        self.error = ""
        self.more = threading.Condition()

    def add(self, some: bytes) -> None:
        with self.more:
            self.parts.append(some)
            self.size += len(some)
            self.more.notify_all()

    def end(self, error: str = "") -> None:
        with self.more:
            self.over, self.error = True, error
            self.more.notify_all()

    def first(self) -> None:
        """Waits for the first piece, so that a song that can't be read says so at once."""
        with self.more:
            self.more.wait_for(lambda: self.parts or self.over)
            if self.error:
                raise ValueError(self.error)

    def __iter__(self) -> Iterator[bytes]:
        i = 0
        while True:
            with self.more:
                self.more.wait_for(lambda at=i: at < len(self.parts) or self.over)
                if i >= len(self.parts):
                    if self.error:
                        raise ValueError(self.error)
                    return
                some = self.parts[i]
            i += 1
            yield some


# ── the other process ─────────────────────────────────────────────────────


def work(job_file: Path) -> int:
    """{"do": "stay", ...}: a listener (djears.py). {"do": "render", ...}: a part of a song, and
    how far it is stands in a file beside the job."""
    job = json.loads(job_file.read_text(encoding="utf-8"))
    try:
        if job["do"] == "stay":
            from fruitylang.studio.djears import stay

            return stay(job)
        _render(job, job_file.with_suffix(".said"))
        return 0
    except Exception as e:
        log.exception("dj")
        _put(job_file.with_suffix(".said"), {"error": str(e)[:200] or type(e).__name__})
        return 1


def _render(job: dict[str, Any], said: Path) -> None:
    """One part of a song FruityLang made, as it plays, before the master."""
    import numpy as np

    from fruitylang.studio import suite
    from fruitylang.studio.here import Here

    p, here = model.Project.model_validate(job["song"]), Here()
    if not here.able:
        raise RuntimeError("FruityLang's sound engine is missing")
    suite.dll().lang_crew(0)  # others work beside this one
    for n, r in enumerate(p.rack):
        r.mute = r.mute or n not in job["channels"]
    if not job["clips"]:  # audio on the playlist plays in one part only
        p.outside = []
    if "0" in p.mixer:
        p.mixer["0"].effects = {}
    p.automation = [a for a in p.automation if a.target.on != "effect" or a.target.index]
    had = 0.0

    def tell(done: float) -> None:
        nonlocal had
        if done - had > 0.04:
            had = done
            _put(said, {"done": done})

    sound = here.render(p, float(p.tempo or 120), RATE, tell)
    np.save(job["to"], sound.astype(np.float32))
    _put(said, {"done": 1.0, "ok": True})


def _music(p: Path) -> bool:
    return p.suffix.lower() in KINDS and p.is_file()


def _order(p: Path) -> list[Any]:
    """As people count: 2 before 10."""
    return [(int(t), "") if t.isdigit() else (0, t) for t in re.split(r"(\d+)", str(p).lower())]


def _start(job: dict[str, Any]) -> tuple[subprocess.Popen[bytes], Path]:
    at = ready() / f"job-{time.time_ns()}.json"
    at.write_text(json.dumps(job), encoding="utf-8")
    me = [] if getattr(sys, "frozen", False) else ["-m", "fruitylang.launcher"]
    quiet = 0
    if sys.platform == "win32":
        quiet = subprocess.CREATE_NO_WINDOW
    p = subprocess.Popen(
        [sys.executable, *me, "--dj", str(at)], creationflags=quiet, close_fds=True,
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )  # fmt: skip
    return p, at


def _shared(groups: dict[str, list[int]], p: model.Project) -> list[tuple[str, list[int]]]:
    """The parts as jobs, the longest cut up so every free core has some. What shares a mixer
    insert stays together, since its effects hear all of it."""
    used = {c.pattern for c in p.clips if not c.mute}
    heard = {int(k) for q in p.patterns if q.id in used for k in (*q.rows, *q.notes, *q.roll)}
    jobs: list[tuple[str, list[list[int]]]] = []
    for name, chans in groups.items():
        by: dict[Any, list[int]] = {}
        for ch in (c for c in chans if c in heard):
            insert = p.rack[ch].insert
            by.setdefault(insert if insert else f"own {ch}", []).append(ch)
        if by:
            jobs.append((name, list(by.values())))
    room = min(10, (os.cpu_count() or 4) + 2)
    while len(jobs) < room:
        name, sets = max(jobs, key=lambda j: sum(len(s) for s in j[1]) if len(j[1]) > 1 else 0,
                         default=("", []))  # fmt: skip
        if len(sets) < 2 or sum(len(s) for s in sets) < 4:
            break
        jobs.remove((name, sets))
        jobs += [(name, sets[::2]), (name, sets[1::2])]
    return [(name, [ch for s in sets for ch in s]) for name, sets in jobs]


def _done_with(job: Path) -> None:
    for f in (job, job.with_suffix(".said")):
        with contextlib.suppress(OSError):
            f.unlink()


# ── from here ─────────────────────────────────────────────────────────────


def suggest(row: dict[str, Any]) -> list[dict[str, Any] | None]:
    """Eight hot cues where a DJ would put them: where it starts, and where its parts do."""
    beats = beats_of(row)
    bars = beats[row.get("down", 0) :: 4]
    want = {"drop": 0, "chorus": 1, "break": 2, "build": 3, "outro": 1, "verse": 4, "intro": 0}
    seen: dict[str, int] = {}
    rows: list[tuple[int, dict[str, Any]]] = []
    for p in row.get("phrases", []):
        if p["bar"] >= len(bars):
            continue
        kind = p["kind"]
        n = seen[kind] = seen.get(kind, 0) + 1
        name = SAYS.get(kind, "Part") + (f" {n}" if n > 1 else "")
        cue = {"at": round(max(0.0, bars[p["bar"]]), 4), "name": name, "kind": kind}
        rows.append((want.get(kind, 5) + n, cue))
    rows = sorted(rows, key=lambda r: r[0])[:PADS]
    out: list[dict[str, Any] | None] = [c for _, c in sorted(rows, key=lambda r: r[1]["at"])]
    return out + [None] * (PADS - len(out))


def beats_of(row: dict[str, Any]) -> list[float]:
    if row.get("beats"):
        return row["beats"]
    if not row.get("tempo"):
        return []
    step, first = 60 / row["tempo"], row.get("first", 0.0)
    return [first + i * step for i in range(int(max(0.0, row["seconds"] - first) / step) + 1)]


class Box:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.path = fruity_home() / "DJ" / "crate.json"
        self.lock = threading.RLock()
        self.wake = threading.Condition(self.lock)
        self.rows: dict[str, dict[str, Any]] = {}
        self.lists = Lists(self, fruity_home() / "DJ" / "playlists.json")
        self._read = False
        self._todo: list[str] = []  # what waits, the next one first
        self._now: set[str] = set()  # what is being listened to
        self._ears = 0
        self._saved = 0.0
        self._sounds: OrderedDict[str, Pour] = OrderedDict()
        self._procs: list[subprocess.Popen[bytes]] = []
        self._over = False
        self.making: dict[str, Any] = {}  # {"what", "text", "done"} while a song is being made
        self._press: list[str] = []  # clips of the playlist that a deck wants, to be made
        self._pressing = False
        self._tape: Any = None
        self._tape_at = Path()
        if (fruity_home() / "DJ" / "turned-down.json").is_file():  # it ended while a deck was live
            threading.Thread(target=_volumes_back, name="fruity-dj-back", daemon=True).start()

    # ── the crate ─────────────────────────────────────────────────────────

    def _load(self) -> None:
        if self._read:
            return
        self._read = True
        with contextlib.suppress(OSError, ValueError, AttributeError):
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            self.rows = {str(r["id"]): r for r in doc["tracks"]}
        from fruitylang.studio.djlook import VERSION

        for r in self.rows.values():  # an older FruityLang couldn't read it: this one may
            if r["state"] == "error" and r.get("v", 1) < VERSION and Path(r["path"]).is_file():
                r["state"] = "waiting"
        if any("print" not in r for r in self.rows.values() if r["state"] == "ready"):
            threading.Thread(target=self._move_in, name="fruity-dj-move", daemon=True).start()

    def _move_in(self) -> None:
        """What FruityLang before 0.22 knew of its songs lay in the cache, beside their sound."""
        with self.lock:
            rows = [r for r in self.rows.values() if "print" not in r and r["state"] == "ready"]
        for r in rows:
            with contextlib.suppress(OSError):
                mark = fingerprint(Path(r["path"]))
                for end in (".wave", ".cover"):
                    old, new = ready() / f"{r['id']}{end}", kept() / f"{mark}{end}"
                    if old.is_file() and not new.is_file():
                        old.replace(new)
                with self.lock:
                    r["print"] = mark
        with self.lock:
            self._save()
        for f in ready().glob("t*.*"):
            if re.fullmatch(r"t[0-9a-f]+\.(pcm|json|wave|cover)", f.name):
                with contextlib.suppress(OSError):
                    f.unlink()

    def _save(self, soon: bool = False) -> None:
        """`soon`: there is more to come, so not each time."""
        now = time.monotonic()
        if soon and (self._todo or self._now) and now - self._saved < 2:
            return
        self._saved = now
        self.path.parent.mkdir(parents=True, exist_ok=True)
        rows = [r for r in self.rows.values() if r["kind"] != "clip" or r["state"] == "ready"]
        _put(self.path, {"version": 1, "tracks": rows})

    def say(self, what: str, **data: Any) -> None:
        self.studio.emit({"event": "dj", "what": what, **data})

    def crate(self) -> dict[str, Any]:
        with self.lock:
            self._load()
            self._clips()
            self._again()
            return {"tracks": [self._short(r) for r in self.rows.values()], "making": self.making,
                    "lists": self.lists.all(), "layouts": self.layouts(),
                    "stems": self.studio.splitter.state()}  # fmt: skip

    def _short(self, r: dict[str, Any]) -> dict[str, Any]:
        from fruitylang.studio.reference import camelot

        out = {k: v for k, v in r.items() if k not in ("beats", "path", "print", "frames", "v")}
        out["there"] = r["state"] == "clip" or Path(r["path"]).is_file()
        if r["state"] == "clip":  # known before it is made
            out.update({k: v for k, v in r["known"].items() if k != "first"})
        out["camelot"] = camelot(out.get("key") or "")
        out["parts"] = {k: v[0] for k, v in (r.get("parts") or {}).items()}
        return out

    def _row(self, which: str) -> dict[str, Any]:
        self._load()
        if which not in self.rows:
            raise ValueError("That song isn't in the crate any more")
        return self.rows[which]

    def track(self, which: str) -> dict[str, Any]:
        with self.lock:
            r = self._row(which)
            return {**self._short(r), "beats": r.get("beats")}

    def add(self, paths: list[str], into: dict[str, Any] | None = None) -> dict[str, Any]:
        """Files, folders of them (looked through to the bottom) and .m3u8 playlists. `into`:
        {"id"} a playlist they go in, or {"name"} a new one for them."""
        found: list[Path] = []
        for p in map(Path, paths):
            if p.is_dir():
                some = (f for f in p.rglob("*") if f.suffix.lower() in KINDS and f.is_file())
                found += sorted((f for f, _ in zip(some, range(MOST), strict=False)), key=_order)
            elif p.suffix.lower() in (".m3u", ".m3u8") and p.is_file():
                text = p.read_bytes().decode("utf-8", "replace")
                found += [f for f in read_m3u(text, p.parent) if _music(f)]
                into = into or {"name": p.stem}
            elif _music(p):
                found.append(p)
        if not found:
            raise ValueError("No music there. The decks take WAV, MP3, FLAC and OGG files")
        with self.lock:
            self._load()
            have = {str(r["path"]).lower(): r["id"] for r in self.rows.values()}
            was = len(have)
            ids = []
            for f in found:
                if (low := str(f).lower()) not in have:
                    have[low] = self._new(f)["id"]
                ids.append(have[low])
            self._save()
            out: dict[str, Any] = {"ids": ids, "new": len(have) - was}
            if into and into.get("id"):
                out["list"] = self.lists.change(str(into["id"]), {"add": ids})
            elif into:
                out["list"] = self.lists.make({"name": into.get("name"), "tracks": ids})
        self.go()
        return out

    def folder(self) -> dict[str, Any]:
        """The user points at a folder. Its songs stay where they are, and make a playlist."""
        from fruitylang.studio import picker

        at = picker.folder("Choose a folder of music")
        return self.add([at], {"name": Path(at).name}) if at else {"ids": [], "new": 0}

    def bring(self, data: bytes, name: str, into: str = "") -> dict[str, Any]:
        """A file dropped on the page: kept in FruityLang's own folder. An .m3u8: what it names."""
        name = clean(name)
        if Path(name).suffix.lower() in (".m3u", ".m3u8"):
            files = [str(f) for f in read_m3u(data.decode("utf-8", "replace")) if _music(f)]
            if not files:
                raise ValueError(f"None of the songs in {name} are on this PC")
            return self.add(files, {"name": Path(name).stem})
        if Path(name).suffix.lower() not in KINDS:
            raise ValueError("The decks take WAV, MP3, FLAC and OGG files")
        at = folder() / "Files"
        at.mkdir(parents=True, exist_ok=True)
        path = at / name
        if not (path.is_file() and path.stat().st_size == len(data)):
            n = 2
            while path.exists():
                path, n = at / f"{Path(name).stem} {n}{Path(name).suffix}", n + 1
            path.write_bytes(data)
        return self.add([str(path)], {"id": into} if into else None)

    def _new(self, path: Path, **more: Any) -> dict[str, Any]:
        n = int(time.time() * 1000)
        while f"t{n:x}" in self.rows:
            n += 1
        row = {"id": f"t{n:x}", "path": str(path), "title": path.stem, "artist": "", "kind": "file",
               "state": "waiting", "added": round(time.time()), "cues": [None] * PADS,
               **more}  # fmt: skip
        self.rows[row["id"]] = row
        self._todo.append(row["id"])
        return row

    def change(self, which: str, body: dict[str, Any]) -> dict[str, Any]:
        """Any of title, artist, cues (8 of {"at", "name", "color"?, "end"?} or null), key, tempo,
        first, down, phrases, stars, played."""
        with self.lock:
            r = self._row(which)
            for k in ("title", "artist"):
                if k in body:
                    r[k] = str(body[k])[:160]
            if "key" in body:
                r["key"] = str(body["key"])[:12]
            if "cues" in body:
                r["cues"] = [self._cue(c) for c in (list(body["cues"]) + [None] * PADS)[:PADS]]
            if "stars" in body:
                r["stars"] = max(0, min(5, int(body["stars"])))
            if body.get("played"):
                r["plays"] = int(r.get("plays", 0)) + 1
                r["last"] = round(time.time())
            if "phrases" in body:
                r["phrases"] = [
                    {"bar": max(0, int(p["bar"])), "bars": max(1, int(p["bars"])),
                     "kind": p["kind"] if p["kind"] in SAYS else "verse",
                     "full": float(p.get("full", 0.7))} for p in body["phrases"][:200]
                ]  # fmt: skip
            if "tempo" in body or "first" in body or "down" in body:
                tempo = float(body.get("tempo", r.get("tempo", 120)))
                if not 40 <= tempo <= 260:
                    raise ValueError("A tempo is between 40 and 260 BPM")
                if "tempo" in body or "first" in body:  # set by hand: one even grid
                    was = beats_of(r)
                    r["tempo"], r["even"] = round(tempo, 3), True
                    r["first"] = float(body.get("first", was[0] if was else 0.0)) % (60 / tempo)
                    r.pop("beats", None)
                r["down"] = int(body.get("down", r.get("down", 0))) % 4
            self._save()
            return self._short(r)

    @staticmethod
    def _cue(c: Any) -> dict[str, Any] | None:
        if not c:
            return None
        out: dict[str, Any] = {"at": max(0.0, round(float(c["at"]), 4))}
        for k in ("name", "kind", "color"):
            if c.get(k):
                out[k] = str(c[k])[:40]
        if c.get("end"):
            out["end"] = round(float(c["end"]), 4)
        return out

    def drop(self, which: str) -> dict[str, Any]:
        """Out of the crate and its playlists. The file itself stays where it is, and so does
        what is known of the song, with its cues, for when it comes back."""
        with self.lock:
            r = self._row(which)
            del self.rows[which]
            self._todo = [i for i in self._todo if i != which]
            self._sounds.pop(which, None)
            self._save()
            self.lists.forget(which)
        from fruitylang.studio.djlook import VERSION

        at = kept() / f"{r.get('print', '-')}.json"
        if r["state"] == "ready" and "print" in r:
            with contextlib.suppress(OSError, ValueError):
                doc = json.loads(at.read_text(encoding="utf-8")) if at.is_file() else {}
                mine = {k: r[k] for k in MINE if k in r}
                doc = {k: v for k, v in doc.items() if k not in HEARD}  # its grid as it is now
                known = {k: r[k] for k in HEARD if k in r}
                _put(at, {"v": VERSION, **doc, **known, "mine": mine})
        return {"removed": which}

    # ── what lies on the playlist ─────────────────────────────────────────

    def _clips(self) -> None:
        """The clips of the open song stand in the crate, as they are now. One is made into sound
        when a deck wants it."""
        p = self.studio.project
        now = {c["id"]: c for c in djclips.clips_of(p)}
        known: dict[str, Any] = {"tempo": float(p.tempo or 120), "first": 0.0}
        if re.match(r"\w#? (major|minor)$", p.key or ""):
            known["key"] = p.key
        for r in self.rows.values():
            if r["kind"] == "clip":
                r["here"] = r["id"] in now
        for n, (i, c) in enumerate(now.items()):
            r = self.rows.get(i)
            if r is None:
                r = self.rows[i] = {
                    "id": i, "path": "", "kind": "clip", "state": "clip", "mark": "",
                    "added": round(time.time()), "cues": [None] * PADS,
                }  # fmt: skip
            if r["mark"] != c["mark"]:
                if r.get("bars") != c["bars"] or r["known"]["tempo"] != known["tempo"]:
                    r["cues"] = [None] * PADS
                for k in (*HEARD, "error"):
                    r.pop(k, None)
                r.update(state="clip", known=known, busy=False)
            r.update(here=True, place=n, mark=c["mark"], bars=c["bars"], title=c["title"],
                     artist=f"{c['what']}  ·  {c['says']}", color=c["color"],
                     genre=p.genre)  # fmt: skip
        listed = {t for one in self.lists.all() for t in one["tracks"]}
        gone = [r for r in self.rows.values()
                if r["kind"] == "clip" and not r["here"] and r["id"] not in listed]  # fmt: skip
        old = sorted((r for r in gone if r["state"] == "ready"), key=lambda r: -r["added"])[CLIPS:]
        for r in [r for r in gone if r["state"] != "ready"] + old:
            del self.rows[r["id"]]
            self._unmake(r)

    def _unmake(self, r: dict[str, Any]) -> None:
        """The sound FruityLang made of a clip that has changed or gone."""
        self._sounds.pop(r["id"], None)
        at = Path(r["path"]) if r["path"] else None
        if at is not None and at.parent == folder() / "Clips":
            with contextlib.suppress(OSError):
                at.unlink()
            for f in kept().glob(f"{r.get('print') or '-'}.*"):
                with contextlib.suppress(OSError):
                    f.unlink()

    def make(self, which: str, first: bool = True) -> None:
        """A clip of the playlist is wanted: made into sound, one after another."""
        with self.lock:
            r = self._row(which)
            if r["state"] != "clip" or self._over:
                return
            if which in self._press:
                self._press.remove(which)
            self._press.insert(0 if first else len(self._press), which)
            r["busy"] = True
            if self._pressing:
                return
            self._pressing = True
        threading.Thread(target=self._made, name="fruity-dj-clips", daemon=True).start()

    def _made(self) -> None:
        while True:
            with self.lock:
                if not self._press or self._over:
                    self._pressing = False
                    return
                which = self._press.pop(0)
                r = self.rows.get(which)
                if r is None or r["state"] != "clip":
                    continue
                mark, short = r["mark"], self._short(r)
                song = self.studio.project.model_copy(deep=True)
            self.say("track", track=short, left=0)
            try:
                path, why = self._clip(song, which, mark), ""
            except Exception as e:
                log.exception("making a clip for the decks")
                path, why = None, str(e)[:200] or "FruityLang couldn't play that clip"
            with self.lock:
                r = self.rows.get(which)
                if r is None or r["mark"] != mark:  # it changed meanwhile: from the start
                    if path is not None:
                        path.unlink(missing_ok=True)
                    if r is not None and r["state"] == "clip":
                        self._press.append(which)
                    continue
                r["busy"] = False
                if path is None:
                    r.update(state="error", error=why)
                    if not self._over:
                        self.say("track", track=self._short(r), left=0)
                    continue
                self._unmake(r)
                r.update(path=str(path), state="waiting")
                self._todo.insert(0, which)
            self.go()

    def _clip(self, p: model.Project, which: str, mark: str) -> Path:
        import numpy as np
        import soundfile

        one, chans, bars = djclips.alone(p, which)
        to = ready() / f"part-{time.time_ns()}.npy"
        doc = {"do": "render", "song": one.model_dump(mode="json"), "channels": chans,
               "clips": True, "to": str(to)}  # fmt: skip
        proc, job = _start(doc)
        self._procs.append(proc)
        try:
            proc.wait(600)
            said = json.loads(job.with_suffix(".said").read_text(encoding="utf-8"))
            if not said.get("ok"):
                raise ValueError(said.get("error") or "A plugin in it stopped")
            x = np.load(to)
        finally:
            self._procs.remove(proc)
            _done_with(job)
            with contextlib.suppress(OSError):
                to.unlink()
        if float(np.abs(x).max(initial=0.0)) < 1e-4:
            raise ValueError("That clip makes no sound")
        at = folder() / "Clips"
        at.mkdir(parents=True, exist_ok=True)
        path = at / f"{which}-{mark[:8]}.flac"
        sound = djclips.round_and_round(x, float(one.tempo or 120), bars, RATE)
        soundfile.write(str(path), sound, RATE, subtype="PCM_16")
        return path

    # ── listening to them ─────────────────────────────────────────────────

    def _again(self) -> None:
        """What was still waiting when FruityLang closed."""
        waiting = [r["id"] for r in self.rows.values() if r["state"] == "waiting"
                   and r["id"] not in self._todo and r["id"] not in self._now]  # fmt: skip
        if waiting:
            self._todo += waiting
            self.go()

    def anew(self, ids: list[str]) -> dict[str, Any]:
        """Listened to again from the start. Its cues stay."""
        with self.lock:
            for i in ids:
                r = self._row(i)
                if i in self._now or r["state"] == "clip":
                    continue
                for k in ("tempo", "beats", "first", "known"):
                    if k != "known" or r["kind"] == "file":
                        r.pop(k, None)
                r.update(state="waiting", anew=True)
                self._todo = [i, *(t for t in self._todo if t != i)]
            self._save()
        self.go()
        return {"ids": ids}

    def sooner(self, which: str) -> dict[str, Any]:
        """The user wants this one: it is listened to next."""
        with self.lock:
            r = self._row(which)
            if which in self._todo:
                self._todo.remove(which)
                self._todo.insert(0, which)
        if r["state"] == "clip":
            self.make(which)
        if r["state"] == "waiting":
            self.go()
        return self._short(r)

    def warm(self) -> None:
        """The Mix/DJ tab is open: a listener stands by."""
        with self.lock:
            if not self._ears and not self._over:
                self._more(True)
        threading.Thread(target=_volumes_back, name="fruity-dj-back", daemon=True).start()

    def go(self) -> None:
        with self.lock:
            if self._over:
                return
            self.wake.notify_all()
            while self._ears < min(crew(), len(self._todo) + len(self._now)):
                self._more(False)

    def _more(self, early: bool) -> None:
        self._ears += 1
        threading.Thread(target=self._run, args=(early,), name="fruity-dj", daemon=True).start()

    def _next(self) -> str | None:
        """The next song, or None when there has been none for a while."""
        with self.wake:
            end = time.monotonic() + STAY
            while not self._over:
                while self._todo:
                    i = self._todo.pop(0)
                    if i in self.rows:
                        self._now.add(i)
                        return i
                left = end - time.monotonic()
                if left <= 0:
                    break
                self.wake.wait(left)
            self._ears -= 1
            return None

    def _run(self, early: bool) -> None:
        ear: Ear | None = None
        try:
            if early:
                with contextlib.suppress(Exception):
                    ear = Ear(ready(), kept())
            while (which := self._next()) is not None:
                try:
                    with self.lock:
                        r = self.rows.get(which)
                    if r is None:
                        continue
                    mark, got = self._known(r)
                    if got is None:
                        ear = ear or Ear(ready(), kept())
                        ask = {"path": r["path"], "print": mark, **r.get("known", {})}
                        got = ear.ask(ask, lambda: self._over)
                    if not self._over:
                        self._heard(which, got, mark)
                except Exception as e:
                    if ear is not None:
                        ear.proc.kill()
                        ear = None
                    if not self._over:
                        log.exception("listening to a song")
                        why = str(e) if isinstance(e, (ValueError, FileNotFoundError)) else ""
                        self._heard(which, {"error": why or "FruityLang couldn't listen to it"})
                finally:
                    with self.lock:
                        self._now.discard(which)
                        self._save(soon=True)
        finally:
            if ear is not None:
                ear.close()

    def _known(self, r: dict[str, Any]) -> tuple[str, dict[str, Any] | None]:
        """Its fingerprint, and what is known if it was listened to before."""
        from fruitylang.studio.djlook import VERSION

        path = Path(r["path"])
        if not path.is_file():
            raise ValueError(f"{path.name} isn't where it was")
        mark = fingerprint(path)
        at = kept() / f"{mark}.json"
        if r.get("known") or r.get("anew") or not at.with_suffix(".wave").is_file():
            return mark, None
        with contextlib.suppress(OSError, ValueError):
            got = json.loads(at.read_text(encoding="utf-8"))
            if got.get("v", 0) >= VERSION and "tempo" in got and "phrases" in got:
                return mark, got
        return mark, None

    def _heard(self, which: str, got: dict[str, Any], mark: str = "") -> None:
        with self.lock:
            r = self.rows.get(which)
            if r is None:
                return
            twin = None
            for o in self.rows.values():
                same = mark and o.get("print") == mark and o["kind"] == r["kind"]
                if same and o is not r and r["kind"] != "clip":
                    twin = o
            if twin is not None and twin["state"] == "ready":  # the same song from another place
                if not Path(twin["path"]).is_file():
                    twin["path"] = r["path"]
                del self.rows[which]
                self.lists.forget(which, twin["id"])
                self._now.discard(which)
                left = len(self._todo) + len(self._now)
                self.say("same", id=which, now=self._short(twin), left=left)
                return
            anew = r.pop("anew", False)
            r["v"] = got.get("v", r.get("v", 1))
            if "error" in got:
                r.update(state="error", error=got["error"])
            else:
                got = dict(got)
                names, mine = got.pop("tags", {}), got.pop("mine", {})
                r.pop("error", None)
                if "tempo" not in r:
                    known = r.get("known", {})
                    r.update(got)
                    if known.get("key"):
                        r["key"], r["sure"] = known["key"], 1.0
                    if r["kind"] == "file" and not anew:
                        r["title"] = names.get("title") or r["title"]
                        r["artist"] = names.get("artist") or r["artist"]
                        r["genre"] = names.get("genre") or r.get("genre", "")
                    if r["kind"] == "clip":
                        r["phrases"], made = djclips.marks(r["bars"], r["tempo"])
                        r["cues"] = r["cues"] if any(r["cues"]) else made
                    if not any(r["cues"]):
                        r["cues"] = suggest(r)
                    r.update(mine)
                r["state"], r["print"] = "ready", mark
            self._now.discard(which)
            short = self._short(r)
            left = len(self._todo) + len(self._now)
        self.say("track", track=short, left=left)

    # ── what the decks take ───────────────────────────────────────────────

    def _file(self, r: dict[str, Any], end: str) -> Path:
        """What is kept of a song, or where an older FruityLang kept it."""
        f = kept() / f"{r.get('print') or '-'}{end}"
        return f if f.is_file() else ready() / f"{r['id']}{end}"

    def wave(self, which: str) -> bytes:
        r = self._row(which)
        with contextlib.suppress(OSError):
            return self._file(r, ".wave").read_bytes()
        import numpy as np

        from fruitylang.studio import djlook

        x = np.frombuffer(self._sound(r), "<i2").reshape(-1, 2)
        got = djlook.picture(djlook.half(x))
        if r.get("print"):
            (kept() / f"{r['print']}.wave").write_bytes(got)
        return got

    def cover(self, which: str) -> bytes:
        r = self._row(which)
        with contextlib.suppress(OSError):
            return self._file(r, ".cover").read_bytes()
        return b""

    def _pour(self, r: dict[str, Any]) -> Pour:
        """Read from its file, and kept in memory for the few songs that were wanted last."""
        which = r["id"]
        with self.lock:
            if (had := self._sounds.get(which)) is not None:
                self._sounds.move_to_end(which)
                return had
            path = Path(r["path"])
            if not path.is_file():
                raise ValueError(
                    f"{path.name} isn't where it was. Add it again from where it is now"
                )
            got = self._sounds[which] = Pour()
        threading.Thread(target=self._filling, args=(which, path, got), daemon=True).start()
        return got

    def _filling(self, which: str, path: Path, into: Pour) -> None:
        from fruitylang.studio import djlook

        try:
            for some in djlook.pieces(path):
                into.add(some)
            into.end()
        except Exception as e:
            into.end(str(e))
        with self.lock:
            if into.error and self._sounds.get(which) is into:
                del self._sounds[which]
            while sum(p.size for p in self._sounds.values()) > READY and len(self._sounds) > 1:
                self._sounds.popitem(last=False)
        t = threading.Timer(240, self._let_go, (which, into))
        t.daemon = True
        t.start()

    def _sound(self, r: dict[str, Any]) -> bytes:
        return b"".join(self._pour(r))

    def _let_go(self, which: str, was: Pour) -> None:
        with self.lock:
            if self._sounds.get(which) is was:
                del self._sounds[which]

    def pour(self, which: str) -> Iterator[bytes]:
        """The song's sound from the start on, as fast as it can be read."""
        got = self._pour(self._row(which))
        got.first()
        return iter(got)

    def soon(self, which: str) -> dict[str, Any]:
        """It may go onto a deck in a moment: its sound is read already."""
        r = self._row(which)
        if r["state"] == "clip":
            self.make(which, first=False)
        if r["state"] == "ready" and Path(r["path"]).is_file():
            threading.Thread(target=self._quietly, args=(r,), daemon=True).start()
        return {"id": which}

    def _quietly(self, r: dict[str, Any]) -> None:
        with contextlib.suppress(Exception):
            self._sound(r)

    def sound(self, which: str, part: str = "") -> bytes:
        """16-bit stereo at 44.1 kHz: all of it, or one part, exactly as long."""
        r = self._row(which)
        if not part:
            return self._sound(r)
        if part not in (r.get("parts") or {}):
            raise ValueError("That song hasn't been taken apart")
        import numpy as np
        import soundfile

        long = int(r.get("frames") or len(self._sound(r)) // 4)
        path = Path(r["parts"][part][1])
        if not path.is_file():
            raise ValueError("That song's parts aren't there any more. Take it apart again")
        x, _ = soundfile.read(str(path), dtype="int16", always_2d=True)
        if r.get("front"):
            x = x[int(r["front"]) :]
        x = x[:long]
        if len(x) < long:
            x = np.pad(x, ((0, long - len(x)), (0, 0)))
        return x.astype("<i2").tobytes()

    # ── taking a song apart ───────────────────────────────────────────────

    def split(self, which: str, fetch: bool = False) -> dict[str, Any]:
        r = self._row(which)
        if r.get("parts"):
            return self._short(r)
        got = self.studio.splitter.start(
            {"path": r["path"], "title": f"{r['title']} (DJ)", "artist": r["artist"],
             "fetch": fetch}
        )  # fmt: skip
        threading.Thread(target=self._splitting, args=(which,), daemon=True).start()
        return got

    def _splitting(self, which: str) -> None:
        import soundfile

        from fruitylang.studio import stems

        said = -1.0
        while not self._over:
            now = self.studio.splitter.now
            if now["phase"] in ("done", "error", ""):
                break
            if now.get("done", 0) != said:
                said = now.get("done", 0)
                self.say("split", id=which, phase=now["phase"], done=said)
            time.sleep(0.3)
        now = self.studio.splitter.now
        if now["phase"] != "done":
            return self.say("split", id=which, phase=now["phase"] or "stopped",
                            text=now.get("text", ""))  # fmt: skip
        files = stems.read(now["id"])["stems"]
        names = {"drums": "Drums", "bass": "Bass", "vocals": "Vocals"}
        with self.lock:
            r = self.rows.get(which)
            if r is None:
                return None
            some = next(iter(files.values()))
            r["front"] = max(
                0,
                soundfile.info(str(some)).frames
                - int(r.get("frames") or round(r["seconds"] * RATE)),
            )
            r["parts"] = {k: [names[k], files[k]] for k in PARTS if k in files}
            self._save()
            short = self._short(r)
        self.say("split", id=which, phase="done")
        return self.say("track", track=short, left=len(self._todo))

    # ── songs FruityLang makes ────────────────────────────────────────────

    def songs(self) -> list[dict[str, str]]:
        from fruitylang.studio import songs

        return self.studio.songbox.rows(songs.folder(), ".flang", 60)

    def song(self, body: dict[str, Any]) -> dict[str, Any]:
        """{} the open song, or {"path"}: one that was saved. Onto the decks with its real parts."""
        from fruitylang.studio import songs

        if path := body.get("path"):
            at = Path(str(path))
            if at.parent != songs.folder() or not at.is_file():
                raise ValueError("That song isn't there any more")
            p = model.load(at)
        else:
            p = self.studio.project.model_copy(deep=True)
        if not p.clips:
            raise ValueError("The playlist is empty, so there's no song to mix yet")
        return self._cook(p, "song", p.name)

    def dream(self, body: dict[str, Any]) -> dict[str, Any]:
        """A new song that follows one: {"after": id, "genre"?, "tempo"?, "move"?: steps along the
        key wheel}. In a key and a tempo that mix with it, with its parts apart."""
        from fruitylang.studio import edits, genres
        from fruitylang.studio.djlook import NAMES

        r = self._row(str(body["after"]))
        tempo = float(body.get("tempo") or r.get("tempo") or 124)
        m = re.match(r"(\w#?) (major|minor)$", r.get("key") or "")
        root, mode = (NAMES.index(m.group(1)), m.group(2)) if m else (9, "minor")
        root = (root + 7 * int(body.get("move") or 0)) % 12
        genre = str(body.get("genre") or "") or r.get("genre") or ""
        if genre not in genres.BY_ID:
            genre = min(genres.BY_TEMPO.values(), key=lambda g: abs(g.tempo - tempo)).id
        g = genres.BY_ID[genre]
        fold = min((tempo, tempo * 2, tempo / 2), key=lambda t: abs(t - g.tempo))
        todo = genres.compose(genre, key=f"{NAMES[root]} {mode}", tempo=round(fold, 2),
                              name=f"{g.name} dream", avoid=str(r.get("form") or ""))  # fmt: skip
        p = edits.apply(model.Project(), todo)
        p.genre = genre
        return self._cook(p, "dream", f"{g.name} dream", f"After {r['title']}")

    def _cook(self, p: model.Project, kind: str, title: str, artist: str = "") -> dict[str, Any]:
        with self.lock:
            if self.making:
                raise ValueError("One song is being made already")
            self.making = {"what": kind, "text": f"Making {title}", "done": 0.0}
        threading.Thread(target=self._cooking, args=(p, kind, title, artist), daemon=True,
                         name="fruity-dj-cook").start()  # fmt: skip
        return self.making

    def _cooking(self, p: model.Project, kind: str, title: str, artist: str) -> None:
        try:
            path, parts = self._bake(p, title)
            with self.lock:
                self._load()
                had = [i for i, r in self.rows.items() if r["path"] == str(path)]
                for i in had:
                    del self.rows[i]
                known = {"tempo": float(p.tempo or 120), "first": 0.0}
                if re.match(r"\w#? (major|minor)$", p.key or ""):
                    known["key"] = p.key  # pyright: ignore[reportArgumentType]
                row = self._new(path, kind=kind, title=title, artist=artist or "FruityLang",
                                genre=p.genre, known=known, parts=parts)  # fmt: skip
                self._save()
            self.making = {}
            self.say("made", id=row["id"], kind=kind)
            self.go()
        except Exception as e:
            log.exception("making a song for the decks")
            self.making = {}
            if not self._over:
                self.say("making", text=str(e)[:200], bad=True)

    def _bake(self, p: model.Project, title: str) -> tuple[Path, dict[str, list[str]]]:
        import numpy as np
        import soundfile

        from fruitylang.studio import mixing

        groups: dict[str, list[int]] = {"drums": [], "bass": [], "vocals": [], "rest": []}
        kinds, voice = mixing.roles_of(p), False
        from fruitylang.studio.singing import is_voice

        for ch, kind in kinds.items():
            if p.rack[ch].mute:
                continue
            if is_voice(p, ch) or re.search(r"voc|voice|sing|hum", p.rack[ch].name.lower()):
                groups["vocals"].append(ch)
                voice = True
            else:
                groups["drums" if kind in DRUMS else "bass" if kind == "bass" else "rest"].append(
                    ch
                )
        if not voice:  # no singing in it: the tune is what stands in front
            lead = [ch for ch in groups["rest"]
                    if re.search(r"lead|melod|tune|hook", p.rack[ch].name.lower())]  # fmt: skip
            groups["vocals"] = lead
            groups["rest"] = [ch for ch in groups["rest"] if ch not in lead]
        song = p.model_dump(mode="json")
        jobs = []
        shared = _shared(groups, p)
        if any(o.sound and not o.mute for o in p.outside) and not any(
            n == "rest" for n, _ in shared
        ):
            shared.append(("rest", []))
        clips = next((i for i, (n, _) in enumerate(shared) if n == "rest"), -1)
        for i, (name, chans) in enumerate(shared):
            if chans or i == clips:
                to = ready() / f"part-{time.time_ns()}.npy"
                doc = {"do": "render", "song": song, "channels": chans,
                       "clips": i == clips, "to": str(to)}  # fmt: skip
                jobs.append((name, to, *_start(doc)))
        if not jobs:
            raise ValueError("Nothing in that song plays")
        self._procs += [j[2] for j in jobs]
        states: dict[str, dict[str, Any]] = {}
        said = -1.0
        while True:
            over = all(j[2].poll() is not None for j in jobs)
            for _, to, _, job in jobs:
                with contextlib.suppress(OSError, ValueError):
                    text = job.with_suffix(".said").read_text(encoding="utf-8")
                    states[to.stem] = json.loads(text)
            done = sum(float(s.get("done", 0)) for s in states.values()) / len(jobs)
            if over:
                break
            if done - said > 0.01:
                said = done
                self.making = {**self.making, "done": round(done, 3)}
                self.say("making", **{k: v for k, v in self.making.items() if k != "what"})
            time.sleep(0.2)
        try:
            for j in jobs:
                self._procs.remove(j[2])
                _done_with(j[3])
            if bad := [s for s in states.values() if not s.get("ok")]:
                raise ValueError(bad[0].get("error") or "A plugin in it stopped the song")
            sound = _together([(name, np.load(to)) for name, to, *_ in jobs])
        finally:
            for j in jobs:
                with contextlib.suppress(OSError):
                    j[1].unlink()
        whole = np.sum(list(sound.values()), axis=0)
        gain = 0.97 / max(1e-3, float(np.abs(whole).max()))
        at = folder() / "Songs"
        at.mkdir(parents=True, exist_ok=True)
        name = clean(title)
        path, n = at / f"{name}.wav", 2
        while path.exists():
            path, n = at / f"{name} {n}.wav", n + 1
        soundfile.write(str(path), whole * gain, RATE, subtype="PCM_16")
        beside = at / f"{path.stem} parts"
        beside.mkdir(exist_ok=True)
        parts: dict[str, list[str]] = {}
        says = {"drums": "Drums", "bass": "Bass", "vocals": "Vocals" if voice else "Tune"}
        for k, x in sound.items():
            if k in says:
                to = beside / f"{k}.wav"
                soundfile.write(str(to), np.clip(x * gain, -1, 1), RATE, subtype="PCM_16")
                parts[k] = [says[k], str(to)]
        return path, parts

    # ── a mix on tape ─────────────────────────────────────────────────────

    def tape(self, body: dict[str, Any]) -> dict[str, Any]:
        """{"do": "start", "rate"}, `reel`, then {"do": "stop", "tracks": [[seconds, name]]}."""
        import soundfile

        if body.get("do") == "start":
            self._cut()
            at = fruity_home() / "Mixes"
            at.mkdir(parents=True, exist_ok=True)
            base = f"Mix {time.strftime('%Y-%m-%d %H.%M')}"
            path, n = at / f"{base}.wav", 2
            while path.exists():
                path, n = at / f"{base} ({n}).wav", n + 1
            rate = int(body.get("rate") or RATE)
            if not 8000 <= rate <= 192000:
                raise ValueError("That sample rate can't be right")
            self._tape = soundfile.SoundFile(str(path), "w", rate, 2, subtype="PCM_16")
            self._tape_at = path
            return {"path": str(path)}
        if self._tape is None:
            raise ValueError("No mix is being recorded")
        seconds = self._tape.frames / self._tape.samplerate
        self._cut()
        rows = [(max(0.0, float(t)), str(n)[:200]) for t, n in body.get("tracks") or []][:500]
        if rows:
            text = "\n".join(f"{int(t // 60):02d}:{int(t % 60):02d}  {n}" for t, n in rows)
            self._tape_at.with_suffix(".txt").write_text(text + "\n", encoding="utf-8")
        return {"path": str(self._tape_at), "name": self._tape_at.name,
                "seconds": round(seconds, 1)}  # fmt: skip

    def reel(self, data: bytes) -> dict[str, Any]:
        import numpy as np

        if self._tape is None:
            raise ValueError("No mix is being recorded")
        x = np.frombuffer(data[: len(data) // 4 * 4], "<i2").reshape(-1, 2)
        self._tape.write(x)
        return {"frames": len(x)}

    def _cut(self) -> None:
        if self._tape is not None:
            self._tape.close()
            self._tape = None

    # ── controllers ───────────────────────────────────────────────────────

    def layouts(self, body: dict[str, Any] | None = None) -> dict[str, Any]:
        """The controller on the table and the layouts the user made: {"chosen", "own": [...]}."""
        at = fruity_home() / "DJ" / "layouts.json"
        if body is not None:
            own = body.get("own", [])
            if not isinstance(own, list) or len(json.dumps(own)) > 2_000_000:
                raise ValueError("That layout can't be kept")
            doc = {"chosen": str(body.get("chosen") or "ddj-200")[:60], "own": own}
            at.parent.mkdir(parents=True, exist_ok=True)
            _put(at, doc)
            return doc
        with contextlib.suppress(OSError, ValueError):
            doc = json.loads(at.read_text(encoding="utf-8"))
            if isinstance(doc.get("own"), list):
                return doc
        return {"chosen": "ddj-200", "own": []}

    def close(self) -> None:
        with self.wake:
            self._over = True
            self.wake.notify_all()
            if self._read and (self._todo or self._now):
                self._save()
        self._cut()
        for p in list(self._procs):
            if p.poll() is None:
                p.kill()


def _volumes_back() -> None:
    from fruitylang.studio import djlive

    with contextlib.suppress(Exception):
        djlive.down.back()


def routes(api: Any, studio: Callable[[], Studio], wrap: Callable[..., Any], upload: Any) -> None:
    """The Mix/DJ part of the API."""
    from fastapi import Body
    from fastapi.responses import Response, StreamingResponse

    raw = {"Cache-Control": "no-store"}

    def out(fn: Callable[[], bytes], kind: str = "application/octet-stream") -> Any:
        got = wrap(fn)
        if isinstance(got, dict):
            return Response(got["result"], media_type=kind, headers=raw)
        return got

    @api.get("/dj/crate")
    def dj_crate() -> Any:
        """The Mix/DJ tab's songs with tempo, key, energy, phrases and cues, the playlists and the
        layouts."""
        return wrap(lambda: studio().dj.crate())

    @api.post("/dj/open")
    def dj_open() -> Any:
        """The tab is open: a listener stands by, so the first song needn't wait for one."""
        return wrap(lambda: studio().dj.warm())

    @api.get("/dj/sources")
    def dj_sources() -> Any:
        """Programs with sound that a deck can play live, those that play now first. Their sound
        comes over the WebSocket /api/v1/dj/live."""
        from fruitylang.studio import djlive

        return wrap(lambda: {"programs": djlive.sources()})

    @api.post("/dj/add")
    def dj_add(body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{"paths": files, folders or .m3u8, "into"?: {"id"} a playlist or {"name"} a new one}:
        into the crate, and listened to. The files stay where they are."""
        return wrap(lambda: studio().dj.add([str(p) for p in body["paths"]], body.get("into")))

    @api.post("/dj/folder")
    def dj_folder() -> Any:
        """Opens Windows' box to choose a folder. Its songs make a playlist."""
        return wrap(lambda: studio().dj.folder())

    @api.post("/dj/again")
    def dj_again(body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{"ids"}: listened to once more. Their cues stay."""
        return wrap(lambda: studio().dj.anew([str(i) for i in body["ids"]]))

    @api.post("/dj/first/{which}")
    def dj_first(which: str) -> Any:
        """A song that waits is listened to next."""
        return wrap(lambda: studio().dj.sooner(which))

    @api.post("/dj/soon/{which}")
    def dj_soon(which: str) -> Any:
        """Its sound is read ahead, because it may go onto a deck."""
        return wrap(lambda: studio().dj.soon(which))

    @api.post("/dj/lists")
    def dj_list_new(body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{"name"?, "tracks"?}: a playlist of the crate, saved."""
        return wrap(lambda: studio().dj.lists.make(body))

    @api.patch("/dj/lists/{which}")
    def dj_list_change(which: str, body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{"name"?, "tracks"?, "add"?, "before"?, "remove"?, "place"?}"""
        return wrap(lambda: studio().dj.lists.change(which, body))

    @api.delete("/dj/lists/{which}")
    def dj_list_drop(which: str) -> Any:
        """The playlist only: its songs stay in the crate."""
        return wrap(lambda: studio().dj.lists.drop(which))

    @api.post("/dj/lists/{which}/file")
    def dj_list_file(which: str) -> Any:
        """As .m3u8, in FruityLang's DJ/Playlists folder."""
        return wrap(lambda: studio().dj.lists.write(which, folder() / "Playlists"))

    @api.post("/dj/file")
    def dj_file(name: str, into: str = "", data: bytes = upload) -> Any:
        """The body is a song from the user's PC: kept in FruityLang's folder and the crate, and
        in the playlist `into`."""
        return wrap(lambda: studio().dj.bring(data, name, into))

    @api.get("/dj/songs")
    def dj_songs() -> Any:
        """The songs saved in FruityLang, which can go onto the decks."""
        return wrap(lambda: studio().dj.songs())

    @api.post("/dj/song")
    def dj_song(body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{} the open song, {"path"} a saved one: made into sound with its parts apart."""
        return wrap(lambda: studio().dj.song(body))

    @api.post("/dj/dream")
    def dj_dream(body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{"after": id, "genre"?, "tempo"?, "move"?}: writes a song that mixes with it."""
        return wrap(lambda: studio().dj.dream(body))

    @api.get("/dj/track/{which}")
    def dj_track(which: str) -> Any:
        """One song, with every beat when its tempo wanders."""
        return wrap(lambda: studio().dj.track(which))

    @api.patch("/dj/track/{which}")
    def dj_change(which: str, body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """Its title, artist, cues, key, beat grid (tempo, first, down), phrases or stars."""
        return wrap(lambda: studio().dj.change(which, body))

    @api.delete("/dj/track/{which}")
    def dj_drop(which: str) -> Any:
        """Out of the crate. The file stays."""
        return wrap(lambda: studio().dj.drop(which))

    @api.get("/dj/wave/{which}")
    def dj_wave(which: str) -> Any:
        """Its waveform: low, middle and high, a byte each, 150 times a second."""
        return out(lambda: studio().dj.wave(which))

    @api.get("/dj/cover/{which}")
    def dj_cover(which: str) -> Any:
        """The picture the file carries, or nothing."""
        return out(lambda: studio().dj.cover(which), "image/*")

    @api.get("/dj/sound/{which}")
    def dj_sound(which: str, part: str = "") -> Any:
        """16-bit stereo at 44.1 kHz. `part`: drums, bass or vocals, once taken apart."""
        if part:
            return out(lambda: studio().dj.sound(which, part))
        got = wrap(lambda: studio().dj.pour(which))
        if isinstance(got, dict):
            kind = "application/octet-stream"
            return StreamingResponse(got["result"], media_type=kind, headers=raw)
        return got

    @api.post("/dj/split/{which}")
    def dj_split(which: str, body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """Takes a song apart into drums, bass, vocals and the rest. {"fetch"} as /songs/stems."""
        return wrap(lambda: studio().dj.split(which, bool(body.get("fetch"))))

    @api.post("/dj/tape")
    def dj_tape(body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{"do": "start", "rate"} or {"do": "stop", "tracks"}: the mix as a WAV, with its songs."""
        return wrap(lambda: studio().dj.tape(body))

    @api.post("/dj/reel")
    def dj_reel(data: bytes = upload) -> Any:
        """The next piece of the mix being recorded: 16-bit stereo."""
        return wrap(lambda: studio().dj.reel(data))

    @api.put("/dj/layouts")
    def dj_layouts(body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{"chosen", "own"}: the controller, and the layouts made here."""
        return wrap(lambda: studio().dj.layouts(body))

    @api.post("/dj/lights")
    def dj_lights(body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{"rows": [[status, number, value]]}: to the lights of the controller."""
        return wrap(lambda: studio().keyboard.lights(body["rows"]))
