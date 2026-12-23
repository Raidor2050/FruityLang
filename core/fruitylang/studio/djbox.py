"""The Mix/DJ tab's crate: songs, what is known of them, their parts, and mixes on tape.

A song goes in as a file of the user's, or as a song FruityLang made. It is read and listened to
(djlook.py) in a process of its own, so what plays goes on playing. Its sound is kept ready for
the decks as plain 16-bit samples in the cache, made again from the file when they are gone.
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
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.paths import fruity_home
from fruitylang.studio import model
from fruitylang.studio.roles import DRUMS

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

log = logging.getLogger("fruitylang.dj")

RATE = 44100
KINDS = (".wav", ".mp3", ".flac", ".ogg", ".aif", ".aiff", ".opus")
PARTS = ("drums", "bass", "vocals")  # the rest is what is left when these are taken away
ROOM = 6_000_000_000  # bytes of sound kept ready
MOST = 400  # files from one folder at a time
PADS = 8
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


def clean(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" .")[:100] or "Song"


# ── the other process ─────────────────────────────────────────────────────


def work(job_file: Path) -> int:
    """{"do": "look", "items": [{"id", "path", "tempo"?, "first"?}]} or {"do": "render", ...}.
    What came of each is a file beside the sound."""
    job = json.loads(job_file.read_text(encoding="utf-8"))
    try:
        if job["do"] == "render":
            _render(job, job_file.with_suffix(".said"))
        else:
            for item in job["items"]:
                _look(item)
        return 0
    except Exception as e:
        log.exception("dj")
        _put(job_file.with_suffix(".said"), {"error": str(e)[:200] or type(e).__name__})
        return 1


def _put(path: Path, row: Any) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(row), encoding="utf-8")
    for _ in range(20):  # someone may be reading it this very moment
        try:
            tmp.replace(path)
            return
        except OSError:
            time.sleep(0.02)


def _look(item: dict[str, Any]) -> None:
    from fruitylang.studio import djlook

    at, path = ready(), Path(item["path"])
    try:
        names, cover = djlook.tags(path)
        x = djlook.sound(path)
        row = djlook.look(x, item.get("tempo"), item.get("first"))
        (at / f"{item['id']}.wave").write_bytes(djlook.picture(djlook.half(x)))
        x.tofile(at / f"{item['id']}.pcm")
        if cover:
            (at / f"{item['id']}.cover").write_bytes(cover)
        _put(at / f"{item['id']}.json", {**row, "tags": names, "cover": bool(cover)})
    except ValueError as e:
        _put(at / f"{item['id']}.json", {"error": str(e)})
    except Exception as e:
        log.exception("looking at %s", path.name)
        _put(
            at / f"{item['id']}.json", {"error": f"{path.name} can't be read ({type(e).__name__})"}
        )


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


def _start(job: dict[str, Any]) -> tuple[subprocess.Popen[bytes], Path]:
    at = ready() / f"job-{time.time_ns()}.json"
    at.write_text(json.dumps(job), encoding="utf-8")
    me = [] if getattr(sys, "frozen", False) else ["-m", "fruitylang.launcher"]
    quiet = 0
    if sys.platform == "win32":
        quiet = subprocess.CREATE_NO_WINDOW
        if job["do"] == "look":
            quiet |= subprocess.BELOW_NORMAL_PRIORITY_CLASS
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
        self.rows: dict[str, dict[str, Any]] = {}
        self._read = False
        self._todo: list[str] = []
        self._busy = False
        self._procs: list[subprocess.Popen[bytes]] = []
        self._over = False
        self.making: dict[str, Any] = {}  # {"what", "text", "done"} while a song is being made
        self._tape: Any = None
        self._tape_at = Path()

    # ── the crate ─────────────────────────────────────────────────────────

    def _load(self) -> None:
        if self._read:
            return
        self._read = True
        with contextlib.suppress(OSError, ValueError, AttributeError):
            doc = json.loads(self.path.read_text(encoding="utf-8"))
            self.rows = {str(r["id"]): r for r in doc["tracks"]}

    def _save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        _put(self.path, {"version": 1, "tracks": list(self.rows.values())})

    def say(self, what: str, **data: Any) -> None:
        self.studio.emit({"event": "dj", "what": what, **data})

    def crate(self) -> dict[str, Any]:
        with self.lock:
            self._load()
            self._again()
            return {"tracks": [self._short(r) for r in self.rows.values()], "making": self.making,
                    "layouts": self.layouts(), "stems": self.studio.splitter.state()}  # fmt: skip

    def _short(self, r: dict[str, Any]) -> dict[str, Any]:
        from fruitylang.studio.reference import camelot

        out = {k: v for k, v in r.items() if k not in ("beats", "path")}
        out["camelot"] = camelot(r.get("key") or "")
        out["there"] = Path(r["path"]).is_file()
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

    def add(self, paths: list[str]) -> dict[str, Any]:
        """Files, or folders of them (looked through to the bottom)."""
        found: list[Path] = []
        for p in map(Path, paths):
            if p.is_dir():
                some = (f for f in p.rglob("*") if f.suffix.lower() in KINDS and f.is_file())
                found += [f for f, _ in zip(some, range(MOST), strict=False)]
            elif p.is_file() and p.suffix.lower() in KINDS:
                found.append(p)
        if not found:
            raise ValueError("No music there. The decks take WAV, MP3, FLAC and OGG files")
        with self.lock:
            self._load()
            have = {str(r["path"]).lower(): r["id"] for r in self.rows.values()}
            new = [f for f in found if str(f).lower() not in have]
            ids = [self._new(f)["id"] for f in new]
            ids += [have[str(f).lower()] for f in found if str(f).lower() in have]
            self._save()
        self.go()
        return {"ids": ids, "new": len(new)}

    def bring(self, data: bytes, name: str) -> dict[str, Any]:
        """A file dropped on the page: kept in FruityLang's own folder."""
        name = clean(name)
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
        return self.add([str(path)])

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
        """Out of the crate. The file itself stays where it is."""
        with self.lock:
            self._row(which)
            del self.rows[which]
            self._todo = [i for i in self._todo if i != which]
            self._save()
        self._forget(which)
        return {"removed": which}

    @staticmethod
    def _forget(which: str) -> None:
        for f in ready().glob(f"{which}.*"):
            with contextlib.suppress(OSError):
                f.unlink()

    # ── listening to them ─────────────────────────────────────────────────

    def _again(self) -> None:
        """What was still waiting when FruityLang closed."""
        waiting = [r["id"] for r in self.rows.values()
                   if r["state"] == "waiting" and r["id"] not in self._todo]  # fmt: skip
        if waiting and not self._busy:
            self._todo += waiting
            self.go()

    def go(self) -> None:
        with self.lock:
            if self._busy or not self._todo or self._over:
                return
            self._busy = True
        threading.Thread(target=self._run, name="fruity-dj", daemon=True).start()

    def _run(self) -> None:
        many = 2 if (os.cpu_count() or 2) >= 6 else 1
        try:
            while not self._over:
                with self.lock:
                    now, self._todo = self._todo[:60], self._todo[60:]
                    items = [{"id": i, "path": r["path"], **r.get("known", {})}
                             for i in now if (r := self.rows.get(i))]  # fmt: skip
                    if not items:
                        self._busy = False
                        return
                jobs = [_start({"do": "look", "items": items[n::many]})
                        for n in range(many) if items[n::many]]  # fmt: skip
                self._procs += [p for p, _ in jobs]
                left = {i["id"] for i in items}
                for i in left:  # an old answer isn't this one
                    with contextlib.suppress(OSError):
                        (ready() / f"{i}.json").unlink()
                while left:
                    over = all(p.poll() is not None for p, _ in jobs)
                    for i in list(left):
                        with contextlib.suppress(OSError, ValueError):
                            got = json.loads((ready() / f"{i}.json").read_text(encoding="utf-8"))
                            left.discard(i)
                            self._heard(i, got)
                    if over:
                        break
                    time.sleep(0.12)
                for i in left:
                    self._heard(i, {"error": "FruityLang couldn't listen to it"})
                for p, job in jobs:
                    self._procs.remove(p)
                    _done_with(job)
                self._tidy()
        except Exception:
            log.exception("the crate")
            self._busy = False

    def _heard(self, which: str, got: dict[str, Any]) -> None:
        with self.lock:
            r = self.rows.get(which)
            if r is None:
                return
            if "error" in got:
                r.update(state="error", error=got["error"])
            else:
                names = got.pop("tags", {})
                fresh = r["state"] == "waiting" and "tempo" not in r
                r.pop("error", None)
                if fresh:
                    known = r.get("known", {})
                    r.update(got)
                    if known.get("key"):
                        r["key"], r["sure"] = known["key"], 1.0
                    if r["kind"] == "file":
                        r["title"] = names.get("title") or r["title"]
                        r["artist"] = names.get("artist") or r["artist"]
                        r["genre"] = names.get("genre") or r.get("genre", "")
                    r["cues"] = suggest(r)
                r["state"] = "ready"
            self._save()
            short = self._short(r)
        self.say("track", track=short, left=len(self._todo))

    def _tidy(self) -> None:
        """The cache stays under its size: the sounds not used the longest go first."""
        files = []
        for f in ready().glob("*.pcm"):
            with contextlib.suppress(OSError):
                s = f.stat()
                files.append((s.st_mtime, s.st_size, f))
        total = sum(s for _, s, _ in files)
        for _, size, f in sorted(files, key=lambda r: r[0]):
            if total < ROOM:
                break
            with contextlib.suppress(OSError):
                f.unlink()
                total -= size

    # ── what the decks take ───────────────────────────────────────────────

    def wave(self, which: str) -> bytes:
        r = self._row(which)
        f = ready() / f"{which}.wave"
        if not f.is_file():
            self._make(r)
        return f.read_bytes()

    def cover(self, which: str) -> bytes:
        self._row(which)
        with contextlib.suppress(OSError):
            return (ready() / f"{which}.cover").read_bytes()
        return b""

    def _make(self, r: dict[str, Any]) -> None:
        from fruitylang.studio import djlook

        path = Path(r["path"])
        if not path.is_file():
            raise ValueError(f"{path.name} isn't where it was. Add it again from where it is now")
        x = djlook.sound(path)
        (ready() / f"{r['id']}.wave").write_bytes(djlook.picture(djlook.half(x)))
        x.tofile(ready() / f"{r['id']}.pcm")

    def sound(self, which: str, part: str = "") -> bytes:
        """16-bit stereo at 44.1 kHz: all of it, or one part, exactly as long."""
        r = self._row(which)
        f = ready() / f"{which}.pcm"
        if not f.is_file():
            self._make(r)
        with contextlib.suppress(OSError):
            os.utime(f)
        if not part:
            return f.read_bytes()
        if part not in (r.get("parts") or {}):
            raise ValueError("That song hasn't been taken apart")
        import numpy as np
        import soundfile

        long = f.stat().st_size // 4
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
            r["front"] = max(0, soundfile.info(str(some)).frames - round(r["seconds"] * RATE))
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
            genre = min(genres.GENRES, key=lambda g: abs(g.tempo - tempo)).id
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
                    self._forget(i)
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
            sound: dict[str, Any] = {}
            for name, to, *_ in jobs:
                x = np.load(to)
                sound[name] = sound[name] + x if name in sound else x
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
        self._over = True
        self._cut()
        for p in list(self._procs):
            if p.poll() is None:
                p.kill()


def routes(api: Any, studio: Callable[[], Studio], wrap: Callable[..., Any], upload: Any) -> None:
    """The Mix/DJ part of the API."""
    from fastapi import Body
    from fastapi.responses import Response

    raw = {"Cache-Control": "no-store"}

    def out(fn: Callable[[], bytes], kind: str = "application/octet-stream") -> Any:
        got = wrap(fn)
        if isinstance(got, dict):
            return Response(got["result"], media_type=kind, headers=raw)
        return got

    @api.get("/dj/crate")
    def dj_crate() -> Any:
        """The Mix/DJ tab's songs with tempo, key, energy, phrases and cues, and the layouts."""
        return wrap(lambda: studio().dj.crate())

    @api.post("/dj/add")
    def dj_add(body: dict[str, Any] = Body()) -> Any:  # noqa: B008
        """{"paths": files or folders}: into the crate, and listened to."""
        return wrap(lambda: studio().dj.add([str(p) for p in body["paths"]]))

    @api.post("/dj/file")
    def dj_file(name: str, data: bytes = upload) -> Any:
        """The body is a song from the user's PC: kept in FruityLang's folder and the crate."""
        return wrap(lambda: studio().dj.bring(data, name))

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
        return out(lambda: studio().dj.sound(which, part))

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
