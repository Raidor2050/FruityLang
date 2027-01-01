"""Studio service: the project on disk, the live player and the sound library, in the daemon."""

from __future__ import annotations

import contextlib
import copy
import json
import logging
import os
import re
import secrets
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.paths import fruity_home
from fruitylang.studio import (
    analysis,
    arrange,
    art,
    assets,
    blend,
    catalog,
    edits,
    fitting,
    foreign,
    genres,
    hand,
    midi,
    model,
    natives,
    pools,
    racks,
    skins,
    suite,
)
from fruitylang.studio.assistant import Assistant
from fruitylang.studio.djbox import Box
from fruitylang.studio.dock import Dock
from fruitylang.studio.ears import Ears
from fruitylang.studio.export import Exporter
from fruitylang.studio.faces import Faces
from fruitylang.studio.files import Files, fill
from fruitylang.studio.here import Here
from fruitylang.studio.keyboard import Keyboard
from fruitylang.studio.merge import Copies, merge
from fruitylang.studio.mirror import Mirror
from fruitylang.studio.mixing import Mixing
from fruitylang.studio.natives import Natives
from fruitylang.studio.player import Player
from fruitylang.studio.record import Recorder
from fruitylang.studio.songs import KIND, Songs, file_for
from fruitylang.studio.songs import folder as songs_folder
from fruitylang.studio.songs import kept as kept_folder
from fruitylang.studio.songs import read as read_song
from fruitylang.studio.stems import Splitter
from fruitylang.studio.system import System
from fruitylang.studio.through import Through
from fruitylang.studio.tryouts import Tryouts
from fruitylang.studio.turns import HERE_TOO, Turns
from fruitylang.update import Updater

if TYPE_CHECKING:
    from fruitylang.daemon.engine import Engine

log = logging.getLogger("fruitylang.studio")


def _channel_op(index: int, field: str, value: Any) -> tuple[str, dict[str, Any]]:
    op, arg = {
        "name": ("channels.set_name", "name"), "insert": ("channels.route_to_mixer", "mixer"),
        "volume": ("channels.set_volume", "value"), "pan": ("channels.set_pan", "pan"),
    }[field]  # fmt: skip
    return op, {"index": index, arg: value}


MIDI = (".mid", ".midi", ".rmi")
AUDIO = {".wav", ".mp3", ".ogg", ".flac", ".aif", ".aiff"}


def same_song(old: model.Project, new: model.Project) -> bool:
    """Is this the open song at another moment, not another song put in its place?"""
    if not old.linked or old.linked == new.linked:
        return False
    if new.linked:
        return Path(new.linked).parent == Path(old.linked).parent
    shared = {a.id for a in old.arrangements} & {a.id for a in new.arrangements}
    return old.name == new.name and bool(shared)


SOUND_STARTS = (b"RIFF", b"RIFX", b"RF64", b"FORM", b"fLaC", b"OggS", b"ID3", b"\xff")


def is_sound(data: bytes) -> bool:
    """Does it start the way sound files do, and hold more than a header? FL reads the rest."""
    return len(data) > 64 and data.startswith(SOUND_STARTS)


def first_kit() -> str:
    """The first drum kit of The LangLibrary."""
    for p in suite.plugins()[:1]:
        for n, s in enumerate(p["presets"]):
            if s["group"] == "Drums":
                return str(suite.preset_file(p, n))
    return ""


class Studio:
    clicks = False  # the metronome
    click_loud = 0.7  # and how loud it is

    def __init__(self, engine: Engine, path: Path | None = None) -> None:
        self.engine = engine
        self.path = path or fruity_home() / "studio" / "current.json"
        kit = "" if engine.fake else first_kit()  # so a first song sounds, with nothing else here
        self.project = model.load(self.path) if self.path.is_file() else model.starter(kit)
        self._library: list[assets.Sound] | None = None
        self._looked = False  # through the folders themselves, since the start
        self.lock = threading.RLock()
        self.rev = 0
        self._fits = 0  # which change of tempo the clips are being fitted to
        self._run = secrets.token_hex(3)  # copies of an earlier run mean nothing to this one
        self.song = 0  # counts the songs opened: an edit of the last one isn't for this one
        self.copies = Copies()
        self._ours_at: tuple[float, bool] = (0.0, False)
        self._last_form: dict[str, str] = {}  # so a genre's next song is laid out differently
        self.files = Files(self)
        self.songbox = Songs(self)
        self.faces = Faces(self)
        self.dock = Dock()
        self.skins = skins.Learner(self)
        self._quieted: set[int] = set()  # the tracks FL was told to silence
        self.player = Player(
            engine.raw, lambda: self.project, self.emit, self._native, self._fl_pattern
        )
        self.here = Here()
        self.player.here, self.player.here_now = self.here, self.plays_here
        self.turns = Turns(self)
        self.player.why = lambda: self.turns.who()[1]
        self.player.hush, self.player.no_sound = self.turns.hush, self.turns.no_sound
        self._here_at: tuple[float, bool] = (0.0, False)
        if os.environ.get(HERE_TOO) == "silent" and self.here.able:
            suite.dll().lang_loud(0.0)
        self._fill()
        self.keyboard = Keyboard(self)
        self.exporter = Exporter(self)
        self.splitter = Splitter(self)
        self.mixing = Mixing(self)
        self.dj = Box(self)
        self.use_speaker()
        self.tryouts = Tryouts(self)
        self._strips: tuple[str, list[dict[str, Any]]] = ("", [])  # the mixer when last seen
        self._hosted_now: dict[str, dict[int, float]] = {}  # VST3 knobs as last seen
        self.recorder = Recorder(self)
        self.mirror, self.hand = Mirror(self), hand.Hand(self)
        self.natives = Natives(self)
        self.player.without = self.natives.without
        self.assistant = Assistant(self)
        self.system = System(engine)
        self.updates = Updater(engine.emit)
        self.ears = Ears(self.emit, fake=engine.fake)  # the Create tab's voice commands
        self.through = Through(self)  # the microphone through the mixer

    def hush(self) -> None:
        """The window is gone: nothing is heard any more, whatever was playing."""
        self.through.off()
        self.player.stop()
        if self.here.able:
            self.here.demo(False)
            self.here.unshow()
            self.here.rest()

    def close(self) -> None:
        self.through.close()
        self.ears.stop()
        self.exporter.close()
        self.splitter.close()
        self.mixing.close()
        self.dj.close()
        self.keyboard.close()
        self.mirror.close()
        self.hand.close()
        self.system.close()
        self.assistant.cancel()
        self.player.stop()
        if self.here.able:
            self.here.unshow()
            self.here.rest()

    def emit(self, event: dict[str, Any]) -> None:
        self.engine.emit("studio", event)

    # ── project ───────────────────────────────────────────────────────────

    def get(self) -> dict[str, Any]:
        return model.as_json(self.project)

    def look(self) -> dict[str, Any]:
        """The song for a page that will save it: `base` goes along with what it saves."""
        with self.lock:
            doc = json.loads(self.project.model_dump_json())
            return {"song": doc, "opened": self.song, "base": self._base(doc)}

    def _base(self, doc: dict[str, Any]) -> str:
        return self.copies.keep(f"{self._run}.{self.rev}", self.song, doc)

    def save(self, doc: dict[str, Any], base: str) -> dict[str, Any]:
        """The song as a page has it, that started from `base`. What changed here since then
        stays. ``merged``: so there's more in the song now than the page knows of. ``other``:
        another song was opened meanwhile, and nothing was written."""
        with self.lock:
            had = self.copies.get(base)
            if had is not None and had[0] != self.song:
                return {"other": True, "base": base}
            if had is None or base == f"{self._run}.{self.rev}":
                out = self.put(doc)
                return {**out, "base": self._base(json.loads(self.project.model_dump_json()))}
            mine = json.loads(model.Project.model_validate(doc).model_dump_json())
            now = json.loads(self.project.model_dump_json())
            both = merge(had[1], now, mine)
            if both == now:
                out: dict[str, Any] = {"saved": True, "rev": self.rev}
            else:
                out = self.put(both)
            if both == mine:
                return {**out, "base": self._base(mine)}
            name = self.copies.keep(f"{self._run}.{self.rev}m", self.song, mine)
            return {**out, "base": name, "merged": True}

    def put(self, doc: dict[str, Any], *, follow: bool = True) -> dict[str, Any]:
        project = model.Project.model_validate(doc)
        self.mirror.touched = time.monotonic()
        with self.lock:
            old = self.project
            if same_song(old, project):
                # Which file FL has open is ours to know. A page that edits while a new file is
                # being written, or an undo to before one was, still names the old file.
                project.linked, project.built, project.base = old.linked, old.built, old.base
            if project.linked == old.linked:
                model.mark_changes(old, project)
            fitting.born(old, project)
            self.project = project
            model.save(project, self.path)
            self.rev += 1
            rev = self.rev
        self._here_at = (0.0, False)
        self.player.refresh()
        self.keyboard.refresh()
        self.through.changed()
        self.emit({"event": "project", "rev": rev})
        out = {"saved": True, "length": project.length(), "rev": rev}
        linked = project.linked and project.linked == old.linked
        if follow and linked and not self.engine.fake and not self.engine.apart:
            calls = self._follow(old, project)
            out["sync"] = calls is None
            if calls is not None:
                self.hand.follow(old, project, calls)
        return out

    def adopt(self, project: model.Project, *, other: bool = False) -> None:
        """Take a project the file engine just wrote out, without marking changes. `other`: it's
        another song than the one that was open."""
        with self.lock:
            self.song += other
            self.project = project
            model.save(project, self.path)
            self.rev += 1
        self.through.changed(other)
        self.emit({"event": "project", "rev": self.rev})

    def _native(self, sure: bool = False) -> bool:
        """True when FL has exactly this song open, so FL can play its own playlist. `sure`: play
        was pressed in FL, so that's what has to play, brought up to date if need be."""
        if not self._in_fl():
            return False
        if self.files.stale():
            if not sure and not self._needs_fl(self.project):
                return False  # plain beats: the live player follows edits while they play
            self.files.open()
        if self.files.stale():
            if self._needs_fl(self.project):  # never another version of the playlist than this
                raise ValueError(
                    "FL Studio didn't get the song, so it isn't played there. Try again"
                )
            return False
        self.natives.pay()
        self.tell_lanes(self.project)  # a file from before a solo doesn't know of it
        return True

    def plays_here(self) -> bool:
        """Does FruityLang play this song by itself? (studio/turns.py decides)"""
        return self.turns.who()[0] == "here"

    def _here(self, sure: bool = False) -> bool:
        """Where a key that's played sounds: where the music is, so never in both. `sure`: the page
        knows FL hasn't got the sound."""
        p = self.player
        if p.playing and not self.engine.fake:
            return p.alone
        at, yes = self._here_at
        if time.monotonic() - at > 1.5 or (sure and not yes):
            yes = p.alone if p.playing else self.plays_here()
            yes = yes or (sure and self.here.able and not self.engine.fake)
            if yes and not p.playing:
                self.here.load(self.project)
            self._here_at = (time.monotonic(), yes)
        return yes

    def ready_here(self) -> None:
        """The song's sounds stand ready, so the first key is as quick as the next."""
        if self.here.able and not self.player.playing:
            self.here.load(self.project)
            self._here_at = (time.monotonic(), True)

    def key_on(self, index: int, note: int, velocity: int, here: bool = False) -> None:
        """A key played on a channel: here, or on FL's channel."""
        if self._here(here):
            self.here.hit(index, note, velocity / 127)
        else:
            args = {"index": index, "note": note, "velocity": velocity}
            self.engine.raw("channels.trigger_note", args)

    def keys_on(self, notes: list[list[int]], here: bool = False) -> None:
        if self._here(here):
            for i, n, v in notes:
                self.here.hit(i, n, v / 127)
        else:
            self.engine.raw("channels.play_notes", {"notes": notes})

    def turn(self, at: str, knob: str, value: float) -> None:
        """A knob of one of our plugins, in the song: heard at once, here and in FL."""
        value = max(0.0, min(1.0, value))
        self.here.turn(at, knob, value)
        engine = self.engine
        if engine.fake or at == "try" or engine.apart or not engine.link() or not self._ours_now():
            return
        kind, *where = at.split(":")
        p = self.project
        sound = p.rack[int(where[0])].sound if kind == "ch" else ""
        if kind == "fx":
            fx = p.mixer[where[0]].effects.get(where[1])
            sound = fx.preset if fx else ""
        ours = suite.what(sound)
        if natives.what(natives.item(p, at)) is not None:
            self.natives.turning(at)
            n = int(knob)
        elif ours is None and foreign.what(sound) is None:
            return
        else:
            n = self.here.ids(ours[0]).get(knob) if ours else foreign.fl_param(sound, knob)
        args = {"index": int(where[0]), "slot": int(where[1]) if kind == "fx" else -1}
        if n is not None:
            now = {**args, "param": n, "value": value}
            self.engine.latest(("plugin", at, n), "plugin.set", now)

    def level(self, to: str, value: float) -> None:
        """A level under someone's hand, heard at once: "mix:3:volume", "ch:0:pan", "fx:1:2:mix".
        The song keeps it when the page saves."""
        kind, index, *rest = to.split(":")
        if self.here.able and self.engine.apart:
            slot = int(rest[0]) if kind == "fx" else 0
            self.here.level(kind, int(index), rest[-1], value, slot)

    def _ours_now(self) -> bool:
        at, yes = self._ours_at
        if time.monotonic() - at > 2:
            yes = self.files.ours()
            self._ours_at = (time.monotonic(), yes)
        return yes

    @staticmethod
    def _needs_fl(p: model.Project) -> bool:
        """The live player has steps only: no curves, no held notes, none of FL's audio clips."""
        return bool(p.automation or p.outside) or any(x.roll for x in p.patterns)

    def _in_fl(self) -> bool:
        """Is this song's project the one FL has open? A song with sounds of its own is opened
        there first: played on another project's channels it would be the wrong sounds."""
        p, files = self.project, self.files
        if self.engine.fake:
            return False
        files.settle()
        if self.tryouts.showing():  # FL still has those: the song itself again
            return bool(files.open()["opened"])
        if p.linked and files.ours():
            return True
        if not p.rack or not self.engine.link():
            return False
        done = files.open()
        if not done["opened"]:
            raise ValueError(str(done["text"]))
        return True

    def _fl_pattern(self, pid: str) -> tuple[int, int] | None:
        """FL's number for this pattern, and the bars it counts, when FL should play it itself:
        chords, held notes, swing and quick rolls are more than steps. None: the live player
        does it, or has to."""
        if not self._in_fl():
            return None
        song = self.project
        pat = song.pattern(pid)
        samples = {
            i for i, r in enumerate(song.rack) if r.sound.lower().endswith((".wav", ".ogg", ".mp3"))
        }
        if pat is None or pat.plain(samples):
            return None
        if self.files.stale():
            self.files.open()
            if self.files.stale():
                return None
        n = self.mirror.number(pid)
        rows: list[dict[str, Any]] = self.engine.raw("patterns.list", {}) or []
        there = next((r for r in rows if r["index"] == n), None)
        # FL goes by where the notes end, so it leaves out empty bars at the end
        if n is None or there is None or there["name"] != pat.name:
            return None
        bars = -(-int(there["length"]) // 16)
        return (n, bars) if 0 < bars <= pat.bars else None

    def tell_lanes(self, song: model.Project) -> bool:
        """FL's tracks on and off as the song has them. FL counts them from 1."""
        now = model.silent_lanes(song.lanes)
        try:
            tracks = sorted(now | self._quieted)
            calls = [("playlist.mute", {"index": i + 1, "on": i in now}) for i in tracks]
            failed = [r for r in self.engine.many(calls) if isinstance(r, Exception)]
            if failed:
                raise failed[0]
        except Exception as e:
            log.info("FL's tracks: %s", e)
            return False
        self._quieted = now
        return True

    def _follow(self, old: model.Project, new: model.Project) -> list[hand.Call] | None:
        """What a mixer or rack change takes in FL. Levels, names and knobs go live (hand.py); a
        new sound or effect needs the project reopened (about 2 s): None when that was started.
        Clips, held notes and automation only matter when FL plays or is looked at, so FL gets
        them then."""
        if old.rack == new.rack and old.mixer == new.mixer:
            return []
        if not self.files.ours():
            return []
        if self.files.busy:  # FL is opening it: what changed now goes there right after
            only = all(not x.fresh for x in (*new.rack, *new.mixer.values()))
            if only and not any(
                fx and fx.fresh for s in new.mixer.values() for fx in s.effects.values()
            ):
                return []
        reopen = len(old.rack) != len(new.rack)
        calls: list[tuple[str, dict[str, Any]]] = []
        for i, ins in enumerate(new.rack[: len(old.rack)]):
            was = old.rack[i]
            same = foreign.moves(
                i, -1, (was.sound, was.knobs, was.state), (ins.sound, ins.knobs, ins.state)
            )
            if ins.fresh and (same is None or ins.cut != was.cut or was.fresh):
                reopen = True
            elif ins.fresh:
                calls += same or []
                for k in ("name", "insert", "volume", "pan"):
                    v = getattr(ins, k)
                    if v is not None and v != getattr(was, k):
                        calls.append(_channel_op(i, k, v))
        for key, strip in new.mixer.items():
            before = old.mixer.get(key, model.Strip())
            for s, fx in strip.effects.items():
                had = before.effects.get(s)
                if fx is None or had is None or had.fresh:
                    reopen = reopen or (fx is None) != (had is None) or bool(fx and fx.fresh)
                    continue
                if not fx.fresh:
                    continue
                same = foreign.moves(
                    int(key),
                    int(s),
                    (had.preset, had.knobs, had.state),
                    (fx.preset, fx.knobs, fx.state),
                )
                if same is None:
                    reopen = True
                else:
                    calls += same
            for k, op, arg in (
                ("volume", "mixer.set_volume", "value"),
                ("pan", "mixer.set_pan", "pan"),
                ("name", "mixer.set_name", "name"),
            ):
                v = getattr(strip, k)
                if v is not None and v != getattr(before, k):
                    calls.append((op, {"index": int(key), arg: v}))
            off = new.silent(key)
            if off is not None and off != bool(old.silent(key)):
                calls.append(("mixer.mute", {"index": int(key), "on": off}))
        if reopen:
            self.files.sync()
            return None
        for item in (*new.rack, *new.mixer.values()):
            item.fresh = False
        for fx in (x for s in new.mixer.values() for x in s.effects.values() if x):
            fx.fresh = False
        return calls

    # ── starting points ───────────────────────────────────────────────────

    def new(self, genre: str | None = None, **how: Any) -> dict[str, Any]:
        """A blank song, or a whole one in a genre (see `genres.compose`), ready to open in FL."""
        song = model.Project(loop=True)
        if genre:
            last = self._last_form.get(genre, "")
            song = edits.apply(song, genres.compose(genre, avoid=last, **how))
            self._last_form[genre] = song.arrangements[0].name
            blend.mark(song)
        elif how.get("name"):
            song.name = str(how["name"]).strip()[:120] or song.name
        self.player.stop()
        self.keep()
        self.adopt(song, other=True)
        self.songbox.belongs(None, same=not genre)
        return {"name": song.name, "length": song.length()}

    def from_template(self, tid: str, genre: str = "", full: bool = False, seed: int | None = None
                      ) -> dict[str, Any]:  # fmt: skip
        """A song set up from one of the Temps tab's templates, or from one of your own."""
        from fruitylang.studio import temps

        song = temps.own(tid) if tid.startswith("my-") else temps.build(tid, genre, full, seed)
        self.player.stop()
        self.keep()
        self.adopt(song, other=True)
        self.songbox.belongs(None, same=False)
        return {"name": song.name, "length": song.length(), "steps": len(song.temp.steps)
                if song.temp else 0}  # fmt: skip

    def keep(self) -> None:
        """Put the current song aside before something replaces it, unless it is saved."""
        from fruitylang.studio.files import safe_name

        if not self.project.clips and not self.project.rack:
            return
        if self.songbox.path and not self.songbox.changed():
            return
        folder = kept_folder()
        stem, n = safe_name(self.project.name), 1
        doc = self.project.model_dump_json(indent=1)
        while (f := folder / f"{stem}{'' if n == 1 else f' {n}'}.json").is_file():
            if f.read_text(encoding="utf-8") == doc:
                return
            n += 1
        model.save(self.project, f)

    def songs(self) -> dict[str, Any]:
        """What can be opened: songs you saved, ones FruityLang put aside when they weren't, and
        FL's recent files."""
        from fruitylang.studio.files import recent_projects

        recent = [] if self.engine.fake else recent_projects()
        return {
            "songs": self.songbox.rows(songs_folder(), KIND, 200),
            "kept": self.songbox.rows(kept_folder(), ".json", 30),
            "folder": str(songs_folder()),
            "projects": [{"name": p.stem, "path": str(p)} for p in recent[:20]],
        }

    def open_song(self, path: str) -> dict[str, Any]:
        """Open a saved or kept song, or read an FL project (which is never written to)."""
        p = Path(path)
        if p.suffix.lower() in (".json", KIND):
            homes = {songs_folder().resolve(), kept_folder().resolve()}
            if not homes & set(p.resolve().parents):
                raise ValueError("that isn't one of FruityLang's songs")
            song = read_song(p)
            if self.engine.apart:
                fill(song)
        else:
            song = self.files.read(p)
        self.player.stop()
        self.keep()
        if p.resolve().parent == songs_folder().resolve():
            song.name = song.name if file_for(song.name) == p else p.stem  # renamed in Explorer
            self.adopt(song, other=True)
            self.songbox.belongs(p, same=True)
        else:
            self.adopt(song, other=True)
            self.songbox.belongs(None, same=True)
        return {"name": song.name, "patterns": len(song.patterns), "clips": len(song.clips),
                "channels": len(song.rack)}  # fmt: skip

    # ── mixer and plugins ─────────────────────────────────────────────────

    def strips(self) -> list[dict[str, Any]]:
        """The mixer: FL's live one, with the Studio's effects where FL hasn't caught up."""
        p = self.project
        want = max([8, *(int(k) for k in p.mixer), *(r.insert or 0 for r in p.rack)])
        used = [int(c.get("mixer", 0)) for c in self.channels()]
        count = min(127, max([want, *used]) + 2)
        live: list[dict[str, Any]] = []
        if not p.linked or self.files.ours() or self.engine.fake:
            with contextlib.suppress(Exception):
                live = list(self.engine.raw("mixer.strips", {"count": count}) or [])
            if live:
                self._strips = (p.name, copy.deepcopy(live))
            elif self._strips[0] == p.name:  # FL is busy: as it was a moment ago
                live = copy.deepcopy(self._strips[1])
        if not live:
            live = [
                {"index": i, "name": "Master" if i == 0 else f"Insert {i}", "color": 0,
                 "volume": 0.8, "pan": 0.0, "muted": False, "solo": False, "effects": {}}
                for i in range(count)
            ]  # fmt: skip
        ours = self.files.ours()
        for row in live:
            s = p.mixer.get(str(row["index"]))
            if s is None:
                continue
            if s.name:
                row["name"] = s.name
            if s.color:
                row["hex"] = s.color
            row["solo"] = s.solo
            row["muted"] = bool(row["muted"]) if s.mute is None else s.mute
            if not ours:
                row["volume"] = row["volume"] if s.volume is None else s.volume
                row["pan"] = row["pan"] if s.pan is None else s.pan
            for slot, fx in s.effects.items():
                if fx is None:
                    row["effects"].pop(slot, None)
                else:
                    row["effects"][slot] = fx.name
                    row.setdefault("mix", {})[slot] = [fx.mix, fx.on]
        return live

    def plugins(self, query: str, kind: str | None, limit: int) -> list[dict[str, str]]:
        return catalog.search(query, kind, limit)

    def all_plugins(self, refresh: bool) -> dict[str, Any]:
        out = catalog.overview(refresh=refresh)
        art.describe([*out["plugins"], *out["unscanned"]])
        names = [p["name"] for p in (*out["unscanned"], *out["plugins"])]
        art.fetch(names, lambda n: self.emit({"event": "art", "name": n}))
        return out

    def add_plugin(self, filename: str, data: bytes, kind: str) -> dict[str, Any]:
        from fruitylang.setup.install import find_fl_user_dir

        out = art.add(filename, data, kind, find_fl_user_dir(None))
        catalog.items(refresh=True)
        return out

    def suite(self) -> dict[str, Any]:
        """FruityLang's own plugins, with every knob, preset and picture."""
        return {"plugins": suite.plugins(), "scenes": suite.scenes()}

    # ── other makers' VST3s, played here (studio/foreign.py) ──────────────

    def hosted_unit(self, at: str) -> Any:
        unit = self.here.other(at, self.project)
        if unit is None:
            sound = self.here.item(at, self.project)[0]
            ref = foreign.what(sound) if sound else None
            if ref is None:
                raise ValueError("that isn't a VST3 FruityLang can play")
            raise ValueError(f"FruityLang can't play it: {foreign.why(ref)}")
        return unit

    def hosted(self, at: str) -> dict[str, Any]:
        """A VST3 of another maker in the song, loaded here: what it is, every knob, its window."""
        unit = self.hosted_unit(at)
        knobs = [
            p
            for p in foreign.params(unit)
            if not (p["flags"] & 16) and not str(p["name"]).startswith("MIDI CC")
        ]
        self._hosted_now[at] = {p["id"]: p["value"] for p in knobs}
        rev, shows, dead = foreign.seen(unit)
        fl = not self.engine.fake and bool(self.engine.link()) and self._ours_now()
        return {**foreign.about(unit), "params": knobs, "rev": rev, "window": shows,
                "dead": dead, "fl": fl}  # fmt: skip

    def hosted_turn(self, at: str, param: int, value: float) -> dict[str, Any]:
        """A knob: heard at once, here and in FL. Its words come back."""
        self.turn(at, str(param), value)
        unit = self.hosted_unit(at)
        self._hosted_now.setdefault(at, {})[param] = value
        return {"text": foreign.text(unit, param, value)}

    def hosted_window(self, at: str, on: bool) -> dict[str, Any]:
        self.dock.drop(at)
        return {"window": foreign.edit(self.hosted_unit(at), on)}

    def hosted_seen(self, at: str) -> dict[str, Any]:
        rev, shows, dead = foreign.seen(self.hosted_unit(at))
        return {"rev": rev, "window": shows, "dead": dead, "size": self.dock.size(at)}

    def hosted_take(self, at: str) -> dict[str, Any]:
        """Its state as its own window left it, for the song to keep. FL, when it has the song,
        gets the knobs that moved at once, so it needn't open the song again."""
        unit = self.hosted_unit(at)
        state = foreign.save(unit)
        if not state:
            raise ValueError("it won't say what it is set to")
        self.here.kept(at, state)
        was = self._hosted_now.get(at, {})
        now = {p["id"]: (p["index"], p["value"]) for p in foreign.params(unit)}
        self._hosted_now[at] = {k: v for k, (_, v) in now.items()}
        kind, *where = at.split(":")
        if was and not self.engine.fake and self.engine.link() and self._ours_now():
            slot = int(where[1]) if kind == "fx" else -1
            calls: list[tuple[str, dict[str, Any]]] = [
                ("plugin.set", {"index": int(where[0]), "slot": slot, "param": i, "value": v})
                for k, (i, v) in now.items()
                if k in was and abs(was[k] - v) > 1e-6
            ]
            with contextlib.suppress(Exception):
                if calls:
                    self.engine.many(calls)
                foreign.mirrored.add(state)
        return {"state": state}

    @staticmethod
    def hosted_probe(path: str) -> dict[str, Any]:
        """Try a .vst3 in a process of its own: its sounds, and whether each plays here."""
        got = foreign.probe(path) or {"classes": [], "why": "it took too long to load"}
        sounds = [
            {"cid": c.get("cid", ""), "name": c.get("name", ""), "ok": bool(c.get("ok")),
             "kind": "instrument" if c.get("instrument") else "effect",
             "vendor": c.get("vendor", ""), "why": c.get("why", "")}
            for c in got.get("classes", [])
        ]  # fmt: skip
        return {"path": path, "sounds": sounds, "why": got.get("why", "")}

    def edit(self, changes: list[dict[str, Any]]) -> dict[str, Any]:
        """Apply small edits (see `edits`): all of them, or none if one is wrong."""
        with self.lock:
            before = self.project
            after = edits.apply(before, changes)
            out = self.put(after.model_dump())
        return {**out, "changed": edits.diff(before, after)}

    def arrange(self, e: dict[str, Any]) -> dict[str, Any]:
        """Shuffle, open, copy or cut up arrangements (see `arrange.act`). FL gets it on play."""
        with self.lock:
            before = self.project
            song = before.model_copy(deep=True)
            arrange.act(song, e, self.names)
            out = self.put(song.model_dump(), follow=False)
        return {**out, "changed": edits.diff(before, self.project), **self.forms()}

    def names(self) -> dict[str, str]:
        return {str(c["index"]): str(c["name"]) for c in self.rack()}

    def forms(self, genre: str = "") -> dict[str, Any]:
        """What the arrangement helper shows: the open arrangement, its sections, forms to try."""
        song = self.project
        name = next(a.name for a in song.arrangements if a.id == song.arrangement)
        return {
            "name": name,
            "sections": [s.model_dump() for s in arrange.sections(song)],
            **arrange.listing(genre or song.genre),
            "genres": sorted(arrange.FORMS),
            "shuffled": bool(song.take) and song.take == arrange.signature(song),
        }

    def tempo(self, bpm: float) -> dict[str, Any]:
        out: dict[str, Any] = {"bpm": bpm}
        self.mirror.touched = time.monotonic()
        # with FL closed it's kept in the song, and another project in FL keeps its own
        if self.engine.fake or (
            self.engine.detect_fl() and (not self.project.rack or self.turns.has_song())
        ):
            out = self.engine.op("transport.set_tempo", {"bpm": bpm})
        with self.lock:
            told = "result" in out and not self.files.stale()
            song = self.project.model_copy(update={"tempo": bpm})
            if self.project.tempo and self.project.tempo != bpm:
                song = song.model_copy(deep=True)
                fitting.born(self.project, song)
            self.project = song
            if told:
                self.hand.agreed(self.project)
            model.save(self.project, self.path)
        if self.player.alone:
            self.player.refresh()
        self._refit()
        return out

    def _refit(self) -> None:
        """Clips that follow the playlist's tempo, or keep to their own, after it changed.
        Recordings are made anew, which takes a while, so it happens beside everything else."""
        if not any(p.own.paced for p in self.project.patterns):
            return
        self._fits += 1
        mine = self._fits

        def go() -> None:
            for _ in range(20):
                song = self.project.model_copy(deep=True)
                rev = self.rev
                try:
                    if not fitting.follow(song):
                        return
                except Exception:
                    log.exception("fitting clips to the new tempo")
                    return
                with self.lock:
                    if mine != self._fits:
                        return
                    if rev == self.rev and song.tempo == self.project.tempo:
                        self.put(song.model_dump())
                        return

        threading.Thread(target=go, name="fitting", daemon=True).start()

    def channels(self) -> list[dict[str, Any]]:
        """FL's channel rack, or nothing while FL is away. The song's when it does without FL."""
        if self.engine.apart:
            return self.rack() if self.project.rack else []
        with contextlib.suppress(Exception):
            return list(self.engine.raw("channels.list", {}) or [])
        return []

    def analyze(self) -> dict[str, Any]:
        return analysis.analyze(self.project, self.channels(), self.player.peaks)

    def import_midi(self, data: bytes, name: str, start: int, lane: int) -> dict[str, Any]:
        with self.lock:
            project, report = midi.add_to(
                self.project, data, self.rack(), name=name, start=start, lane=lane,
                grow=bool(self.project.rack),
            )  # fmt: skip
            had = {p.id for p in self.project.patterns}
            for p in project.patterns:
                if p.id not in had:
                    p.own.tempo = float(report.get("tempo") or 120)
            return {**self.put(project.model_dump()), **report}

    # ── keys ──────────────────────────────────────────────────────────────

    def key(self) -> str:
        return self.project.key or str(self.analyze().get("key") or "")

    def change_key(self, to: str) -> dict[str, Any]:
        """Move the song to another key: 'F# minor', '+2', '-3', 'relative' or 'original'."""
        from fruitylang.studio import keys

        now = self.key()
        if not now:
            raise ValueError("there are no notes yet, so there's no key to change")
        to = to.strip()
        if to.lower() == "original":
            to = self.project.original_key or now
        elif to.lower() == "relative":
            to = keys.relative(now)
        elif re.fullmatch(r"[+-]\d+", to):
            root, scale = keys.tidy(now)
            to = keys.spell(root + int(to), scale)
        names = {int(c["index"]): str(c["name"]) for c in self.rack()}
        song = keys.change(self.project, to, now, names)
        with self.lock:
            out = self.put(song.model_dump())
        return {**out, "key": song.key, "original": song.original_key}

    def pitch(self, index: int, semitones: int) -> dict[str, Any]:
        """Re-pitch one channel's sample, keeping its length."""
        from fruitylang.studio import keys

        song = self.project.model_copy(deep=True)
        if not 0 <= index < len(song.rack):
            raise ValueError("Press Open in FL first, then sounds can be re-pitched")
        keys.repitch(song.rack[index], semitones)
        with self.lock:
            return {**self.put(song.model_dump()), "pitch": semitones}

    # ── songs the user has ────────────────────────────────────────────────

    def _media(self) -> list[Path]:
        """MIDI and audio files on this PC where people keep them."""
        home = Path.home()
        roots = [home / n for n in ("Downloads", "Documents", "Music", "Desktop")]
        fl = assets.fl_install_dir()
        if fl is not None:
            roots.append(fl / "Data" / "Patches" / "Scores")
        out: list[Path] = []
        for root in (*roots, fruity_home() / "Samples"):
            for folder, dirs, names in os.walk(root):
                if folder.count(os.sep) - str(root).count(os.sep) > 6:
                    dirs.clear()
                dirs[:] = [d for d in dirs if not d.startswith(".") and d != "node_modules"]
                out += [Path(folder, n) for n in names if n.lower().endswith((*MIDI, *AUDIO))]
                if len(out) > 40000:
                    return out
        return out

    def find_song(self, query: str) -> list[dict[str, str]]:
        """The user's own files for a song: MIDI first (exact notes), then recordings."""
        words = [w for w in re.findall(r"[a-z0-9]+", query.lower()) if w not in ("by", "the")]
        if not words:
            return []
        hits = [
            p for p in self._media()
            if sum(w in f"{p.parent.name} {p.stem}".lower() for w in words) >= len(words) // 2 + 1
            and any(w in p.stem.lower() for w in words)
        ]  # fmt: skip
        hits.sort(key=lambda p: (p.suffix.lower() not in MIDI, len(p.stem)))
        return [
            {"name": p.name, "path": str(p),
             "kind": "midi" if p.suffix.lower() in MIDI else "audio"}
            for p in hits[:20]
        ]  # fmt: skip

    def import_song(self, path: str, start: int = 0, lane: int = 0) -> dict[str, Any]:
        """One of the user's files as editable notes: MIDI is read, a recording is listened to."""
        p = Path(path)
        if not p.is_file() or p.suffix.lower() not in (*MIDI, *AUDIO):
            raise ValueError("that isn't a MIDI or audio file on this PC")
        if p.suffix.lower() in MIDI:
            return self.import_midi(p.read_bytes(), p.stem, start, lane)
        return self.listen(p.read_bytes(), p.stem)

    def listen(self, data: bytes, name: str, tempo: float | None = None) -> dict[str, Any]:
        """Audio -> a new song: drums, chords, bass and lead written out as editable notes."""
        from fruitylang.studio.listen import listen

        self.emit({"event": "job", "phase": "working", "text": "Listening to the song"})
        heard = listen(data, tempo)
        title = re.sub(r"\s*[\[(].*?[\])]", "", name).strip() or "From audio"
        song = edits.apply(model.Project(), genres.compose(
            "house", key=heard.key, tempo=heard.tempo, name=title, seed=1, plain=True))  # fmt: skip
        song.patterns, song.clips, song.automation, song.sections = [], [], [], []
        song.genre, song.arrangements[0].name = "", "Arrangement 1"
        drums = {i: {s: (v, 0) for s, v in enumerate(heard.drums[part]) if v}
                 for i, part in enumerate(("kick", "snare", "hat"))}  # fmt: skip
        drums = {i: row for i, row in drums.items() if row}
        parts: list[tuple[str, Any, Any]] = [
            ("Drums", drums, {}), ("Bass", {}, {5: heard.bass}),
            ("Chords", {}, {6: heard.chord_notes}), ("Lead", {}, {7: heard.lead}),
        ]  # fmt: skip
        for lane, (label, cells, roll) in enumerate(parts):
            roll = {k: v for k, v in roll.items() if v}
            if cells or roll:
                midi.place(song, cells, roll, label, 0, lane)
        self.player.stop()
        self.keep()
        self.adopt(model.Project.model_validate(song.model_dump()), other=True)
        self.songbox.belongs(None, same=False)
        self.emit({"event": "job", "phase": "done", "text": "Written out"})
        return {"name": title, "tempo": heard.tempo, "key": heard.key, "bars": heard.bars,
                "chords": heard.chords[:32]}  # fmt: skip

    def import_audio(self, data: bytes, name: str, replace: int | None = None) -> dict[str, Any]:
        """Keep a dropped audio file in ~/FruityLang/Samples and add it to FL's rack."""
        dst = self.keep_audio(data, name)
        return {**self.load(str(dst), replace), "path": str(dst)}

    def keep_audio(self, data: bytes, name: str) -> Path:
        """A copy of a sound in ~/FruityLang/Samples; the one that is there if it's the same."""
        p = Path(re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", name))
        if p.suffix.lower() not in AUDIO:
            raise ValueError("drop a .mid file or a sound (wav, mp3, ogg, flac, aiff)")
        if not is_sound(data):
            raise ValueError(f"{p.name} is empty or isn't a sound FL Studio can play")
        folder = fruity_home() / "Samples"
        folder.mkdir(parents=True, exist_ok=True)
        dst, n = folder / p.name, 2
        while dst.exists() and dst.read_bytes() != data:
            dst, n = folder / f"{p.stem} {n}{p.suffix}", n + 1
        dst.write_bytes(data)
        self._library = None  # it now shows under Samples too
        return dst

    # ── library ───────────────────────────────────────────────────────────

    def forget_library(self) -> None:
        """A file was added: look again next time."""
        self._library = None

    def _scan(self) -> list[assets.Sound]:
        from fruitylang.setup.install import find_fl_user_dir

        found = assets.library(find_fl_user_dir(None))
        assets.remember(found)
        return found

    def _look_again(self, before: list[assets.Sound]) -> None:
        now = self._scan()
        if self._library is before and now != before:
            self._library = now
            self.emit({"event": "library"})

    def library(self, *, refresh: bool = False) -> list[dict[str, Any]]:
        if self._library is None or refresh:
            before = None if refresh or self._looked else assets.remembered()
            self._looked = True
            if before is None:
                self._library = self._scan()
            else:  # looking through thousands of files takes seconds: first what there was
                self._library = before
                threading.Thread(target=self._look_again, args=(before,), daemon=True).start()
        return [*(s.as_dict() for s in self._library), *pools.listing()]

    def rack(self) -> list[dict[str, Any]]:
        """The channel rack: FL's when it has this song (or any other) open, else the song's."""
        p = self.project
        if not p.rack or self.files.ours():
            live = self.channels()
            for c, ins in zip(live, p.rack, strict=False):
                c["hex"] = ins.color
            if live:
                return live
        return [
            {"index": i, "name": r.name, "hex": r.color, "mixer": r.insert or 0, "muted": r.mute,
             "solo": r.solo,
             "volume": 0.78 if r.volume is None else r.volume, "away": True}
            for i, r in enumerate(p.rack)
        ]  # fmt: skip

    def channel(self, index: int, want: dict[str, Any]) -> bool:
        """Change a channel in the song itself. False when it's one only FL has."""
        if not self.engine.apart and self.files.ours():
            return False
        with self.lock:
            p = self.project
            if not 0 <= index < len(p.rack):
                return False
            song = p.model_copy(deep=True)
            if "solo" in want:
                racks.solo(song, index, bool(want["solo"]), also=bool(want.get("also")))
            for k, v in want.items():
                if k == "mute":
                    song.rack[index].mute = song.rack[index].held = bool(v)
                elif k not in ("solo", "also"):
                    setattr(song.rack[index], k, v)
            self.put(song.model_dump())
        return True

    def _fill(self) -> None:
        """A song whose sounds were only in FL gets them, so it plays here as well."""
        if self.engine.apart:
            try:
                if fill(self.project):
                    model.save(self.project, self.path)
            except Exception as e:  # its FL project can't be read: it stays as it is
                log.warning("sounds from the FL project: %s", e)

    def use_speaker(self) -> None:
        from fruitylang.setup import locate

        if self.here.able and not self.engine.fake:
            self.here.speaker(str(locate.load_config().get("speaker") or ""))

    def sound_state(self) -> dict[str, Any]:
        """How the sound engine is doing: "load" 0 to 1, "ms" to the speakers, the keyboards."""
        load, ms = self.here.health() if self.here.able else (0.0, 0.0)
        return {"load": round(load, 3), "ms": round(ms, 1), "keyboards": self.keyboard.names}

    def metronome(self, on: bool, loud: float | None = None) -> dict[str, Any]:
        """A click on every beat, from FruityLang's own player and from FL's when that's linked.
        `loud`: 0 to 1, for FruityLang's own."""
        if loud is not None:
            self.click_loud = max(0.0, min(1.0, loud))
        if self.here.able:
            self.here.metro(on, self.click_loud)
        self.clicks = on
        if self.engine.apart or not (self.engine.fake or self.engine.link()):
            return {"on": on}
        return self.engine.raw("transport.metronome", {"on": on})

    def sound_file(self, path: str) -> Path:
        """A library sound as an audio file, to listen to before using it."""
        if pools.is_free(path):
            return pools.fetch(path)
        p = Path(path)
        known = path in {r.sound for r in self.project.rack}
        if not known:  # looking through every sound takes a while: not for what the song uses
            if self._library is None:
                self.library()
            known = path in {s.path for s in self._library or []}
        if p.suffix.lower() not in AUDIO or not known:
            raise ValueError("only samples can be previewed here")
        real = assets.real_path(path)
        if not real.is_file():
            raise FileNotFoundError(f"{p.name} isn't on this PC any more")
        return real

    def load(self, path: str, replace: int | None = None) -> dict[str, Any]:
        """Add a sound as a new channel, or put it in place of channel `replace`."""
        p = pools.fetch(path) if pools.is_free(path) else Path(path)
        song = self.project
        if song.rack or not self.channels():
            # the song has its own rack: it goes in the project, and FL follows
            e: dict[str, Any] = {"do": "instrument", "sound": str(p)}
            if replace is not None and replace < len(song.rack):
                e["index"] = replace
            out = self.edit([e])
            index = e.get("index", len(self.project.rack) - 1)
            rack: list[Any] = self.project.rack
            return {**out, "index": index, "name": rack[index].name}
        if replace is not None:
            raise ValueError("This project's sounds are only in FL. Press Open in FL first")
        if pools.is_free(path):
            before = len(self.channels())
            assets.load_into_fl(p)
            return {"channels_before": before}
        known = p.suffix.lower() == ".fst" or self._library is None
        if not known and str(p) not in {s.path for s in self._library or []}:
            raise ValueError("that sound isn't in the library")
        before = int(self.engine.raw("transport.get_state", {})["counts"]["channels"])
        assets.load_into_fl(p)
        return {"channels_before": before}
