"""Finish the mix: any song, mixed the way FruityLang mixes its own.

Every part is played by itself, faster than it sounds and in another process, and measured in
LUFS. Then its volume goes where that kind of part sits on a record, it gets an EQ that keeps it
out of the others' way, the bass is held steady, and the master is finished. All of it is ordinary
knobs and effects the user can turn, and one Undo takes it back.
"""

from __future__ import annotations

import contextlib
import json
import logging
import math
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang import ending
from fruitylang.paths import fruity_home
from fruitylang.studio import edits, genres, model, suite
from fruitylang.studio.roles import DRUMS, role

if TYPE_CHECKING:
    from collections.abc import Callable

    from fruitylang.studio.service import Studio

log = logging.getLogger(__name__)
RATE = 44100
BARS = 8
ALL = -1  # the whole mix, in place of a channel's number
# where each kind of part sits, in LUFS while it plays, before the master lifts it all
SITS = {"kick": -18.0, "snare": -20.0, "clap": -20.0, "openhat": -29.0, "hat": -31.0, "tom": -27.0,
        "cymbal": -29.0, "perc": -30.0, "bass": -21.0, "melody": -21.5, "other": -21.5}  # fmt: skip
CLEAN = {"kick": "Kick, Tight", "snare": "Snare, Crisp", "clap": "Snare, Crisp",
         "openhat": "Hats, Clean", "hat": "Hats, Clean", "cymbal": "Hats, Clean",
         "tom": "Percussion, Clean", "perc": "Percussion, Clean", "bass": "Bass, Clear",
         "melody": "Chords, Behind", "other": "Chords, Behind"}  # fmt: skip
EQS = ("Paring", "Fruity Parametric EQ", "EQUO", "Fruity 7 Band EQ")
LIDS = ("Cold Press", "Juicer", "Fruity Limiter", "Maximus", "Fruity Soft Clipper")
GOAL = {"Club": -9.5, "Loud": -9.5, "Finished": -11.5, "Warm and Soft": -13.0}  # LUFS
PUSH = 4.0  # dB into the limiter, until the whole mix has been heard
HARDEST = 12.0  # more than that flattens a song
FARTHEST = 12.0  # dB a volume moves at most: more than that and it was meant that way


def roles_of(p: model.Project) -> dict[int, str]:
    """What each channel that plays something is for: by its name, else by how low it plays."""
    pitches: dict[int, list[int]] = {}
    for pat in p.patterns:
        for ch, row in pat.rows.items():
            if any(row):
                pitches.setdefault(int(ch), []).append(60)
        for ch, notes in pat.roll.items():
            pitches.setdefault(int(ch), []).extend(int(n[2]) for n in notes)
    out: dict[int, str] = {}
    for ch, some in pitches.items():
        if some and ch < len(p.rack):
            kind = role(p.rack[ch].name)
            if kind in ("melody", "other"):
                kind = "bass" if sorted(some)[len(some) // 2] < 46 else "melody"
            out[ch] = kind
    return out


def _power(pat: model.Pattern, ch: str) -> float:
    """How much of that channel there is in a bar of the pattern."""
    steps = sum(v * v for v in pat.rows.get(ch, []) if v)
    notes = sum(n[3] * n[3] * max(0.5, min(8, n[1])) for n in pat.roll.get(ch, []))
    return (steps + notes) / max(1, pat.bars)


def _together(p: model.Project, kinds: dict[int, str]) -> int:
    """How many of the tunes and chords play at once, where the most of them do."""
    tunes = [str(ch) for ch, k in kinds.items() if k in ("melody", "other")]
    has = {pat.id: {ch for ch in tunes if _power(pat, ch)} for pat in p.patterns}
    bars: dict[int, set[str]] = {}
    for c in p.clips:
        for bar in range(int(c.start), math.ceil(c.start + c.bars)):
            bars.setdefault(bar, set()).update(has.get(c.pattern, ()))
    return max((len(x) for x in bars.values()), default=len(tunes))


def _alone(p: model.Project, ch: int) -> model.Project | None:
    """The pattern where that channel plays strongest, with nothing else and no effects."""
    from fruitylang.studio.export import alone

    # by how hard it plays: a quiet intro would have it turned up far too much
    busy = {pat.id: _power(pat, str(ch)) for pat in p.patterns}
    if not any(busy.values()):
        return None
    pat = max(p.patterns, key=lambda x: busy[x.id])
    one = alone(p, ch)
    one.rack[ch].mute = False
    one.clips = [model.Clip(id="only", pattern=pat.id, lane=0, start=0, bars=min(BARS, pat.bars))]
    one.lanes, one.outside, one.automation, one.mixer = [], [], [], {}
    return one


def _fullest(p: model.Project) -> model.Project:
    """The eight bars where the most goes on."""
    one = p.model_copy(deep=True)
    power = {pat.id: sum(_power(pat, ch) for ch in {*pat.rows, *pat.roll}) for pat in p.patterns}
    starts = range(0, max(1, p.length() - BARS + 1), 4)
    at = max(starts, key=lambda b: sum(
        power.get(c.pattern, 0) * max(0, min(b + BARS, c.start + c.bars) - max(b, c.start))
        for c in p.clips
    ))  # fmt: skip
    one.clips = [
        c.model_copy(update={"start": c.start - at})
        for c in p.clips
        if c.start >= at and c.start < at + BARS
    ] or p.clips
    # a clip that began before those bars starts again with them
    one.clips += [
        c.model_copy(update={"id": c.id + "-on", "start": 0, "bars": c.start + c.bars - at})
        for c in p.clips
        if c.start < at < c.start + c.bars
    ]
    one.outside, one.automation, one.sections = [], [], []
    return one


def _push(one: model.Project, goal: float, hear: Callable[[model.Project], float]) -> float:
    """dB into the master's limiter for that loudness. The limiter takes some of it back, how much
    depends on the song: so it is heard, turned and heard again."""
    press = next(fx for fx in one.mixer["0"].effects.values() if fx and fx.name == "Cold Press")
    push = press.knobs.get("push", PUSH / 18) * 18
    for _ in range(3):
        press.knobs["push"] = push / 18
        off = goal - hear(one)
        push = max(0.0, min(HARDEST, push + off * 1.2))
        if abs(off) < 0.5:
            break
    return round(push, 2)


def work(job_file: Path) -> int:
    """The other process: how loud each channel is by itself, or the whole mix."""
    from fruitylang.studio.here import Here

    said, loud = job_file.with_suffix(".said"), {}

    def say(**data: Any) -> None:
        tmp = said.with_suffix(".tmp")
        tmp.write_text(json.dumps({"loud": loud, **data}), encoding="utf-8")
        with contextlib.suppress(OSError):
            tmp.replace(said)

    try:
        job = json.loads(job_file.read_text(encoding="utf-8"))
        if job.get("read"):  # every mixer track, for a question about it (mixread.py)
            from fruitylang.studio import mixread

            say(done=1.0, ok=True, read=mixread.work(job, say))
            return 0
        p, here = model.Project.model_validate(job["song"]), Here()
        tempo = float(p.tempo or 130)

        def hear(one: model.Project) -> float:
            n = int(min(BARS, one.length()) * 240 / tempo * RATE)
            x = here.render(one, tempo, RATE)[:n]
            return round(suite.measure(x[:, 0], x[:, 1], RATE)[0], 2)

        for n, ch in enumerate(job["channels"]):
            if ch == ALL:
                loud[str(ch)] = _push(_fullest(p), job["goal"], hear)
            elif (one := _alone(p, ch)) is not None:
                loud[str(ch)] = hear(one)
            say(done=(n + 1) / len(job["channels"]))
        say(done=1.0, ok=True)
        return 0
    except Exception as e:
        say(done=1.0, error=str(e)[:300] or type(e).__name__)
        return 1


def plan(p: model.Project, loud: dict[int, float]) -> list[dict[str, Any]]:
    """The edits that mix it, from how loud each channel was. Done twice, the second does nothing
    but settle the volumes."""
    kinds = {ch: k for ch, k in roles_of(p).items() if ch in loud}
    tunes = _together(p, kinds)
    hits = {"snare", "clap"} <= set(kinds.values())  # both on the same beat: a little less of each
    moves: dict[int, float] = {}
    for ch, kind in kinds.items():
        if loud[ch] > -60:
            many = max(1.0, tunes / 2) if kind in ("melody", "other") else 1.0
            by = SITS[kind] - 10 * math.log10(many) - loud[ch]
            by -= 2.5 if hits and kind in ("snare", "clap") else 0
            moves[ch] = max(-FARTHEST, min(FARTHEST, by))
    # what a fader can't give any more comes from the EQ that is put on that track. Where there's
    # no new EQ, everything else comes down instead
    short = {ch: by - 20 * math.log10(math.expm1(2.4) / _gain(p.rack[ch]))
             for ch, by in moves.items()}  # fmt: skip
    lift = {ch: min(12.0, v) for ch, v in short.items() if v > 0 and _fresh(p, ch)}
    down = max(-8.0, min([0.0, *(-v for ch, v in short.items() if ch not in lift)]))
    out: list[dict[str, Any]] = []
    taken = {r.insert for r in p.rack if r.insert} | {int(k) for k in p.mixer}
    on: dict[int, set[str]] = {}
    for ch, kind in sorted(kinds.items()):
        r = p.rack[ch]
        insert = r.insert or next((i for i in range(1, 127) if i not in taken), 0)
        if not insert:
            continue
        taken.add(insert)
        on.setdefault(insert, set()).add(kind)
        edit: dict[str, Any] = {"do": "instrument", "index": ch}
        if ch in moves:
            gain = _gain(r) * 10 ** ((moves[ch] + down) / 20)
            edit["volume"] = round(max(0.05, min(1.0, math.log1p(gain) / 2.4)), 3)
        if not r.insert:
            edit["insert"] = insert
        strip = p.mixer.get(str(insert))
        if not (strip and strip.name) and sum(1 for x in p.rack if x.insert == insert) < 2:
            out.append({"do": "strip", "insert": insert, "name": r.name[:24]})
        out.append(edit)
    lifts = {p.rack[ch].insert or 0: v for ch, v in lift.items()}
    lifts |= {
        e["insert"]: lift[e["index"]] for e in out if "insert" in e and e.get("index") in lift
    }
    for insert, kind in on.items():
        have = _have(p, insert)
        drums = kind <= DRUMS
        if len(kind) == 1 and not any(n.startswith(EQS) for n in have.values()):
            chain = ["Paring: " + CLEAN[next(iter(kind))]]
        elif drums and len(kind) > 1 and not any(n.startswith("Grip") for n in have.values()):
            chain = ["Grip: Drum Bus"]  # a whole kit on one track
        else:
            chain = []
        if kind == {"bass"} and not any(n.startswith("Grip") for n in have.values()):
            chain.append("Grip: Bass, Steady")
        new = _onto(insert, have, chain)
        if new and insert in lifts:
            new[0]["knobs"] = {"out": round((lifts[insert] + 24) / 36, 3)}
        out += new
    have = _have(p, 0)
    if not any(n.startswith(LIDS) for n in have.values()):
        last = genres.MIXED[p.genre][4] if p.genre in genres.MIXED else "Finished"
        out += _onto(0, have, ["Grip: Bus Glue", "Cold Press: " + last])
        if out[-1].get("effect", "").startswith("Cold Press"):  # and it gives back what came down
            out[-1]["knobs"] = {"push": round(min(1.0, (PUSH - down) / 18), 3)}
    return out


def _fresh(p: model.Project, ch: int) -> bool:
    """Whether that channel gets a new EQ on a track of its own."""
    insert = p.rack[ch].insert
    if not insert:
        return True
    have = _have(p, insert).values()
    alone = sum(1 for r in p.rack if r.insert == insert) == 1
    return alone and len(have) < 10 and not any(n.startswith(EQS) for n in have)


def _gain(r: model.Instrument) -> float:
    return math.expm1(2.4 * (0.78125 if r.volume is None else max(0.01, r.volume)))


def _have(p: model.Project, insert: int) -> dict[int, str]:
    strip = p.mixer.get(str(insert))
    return {int(k): fx.name for k, fx in strip.effects.items() if fx} if strip else {}


def _onto(insert: int, have: dict[int, str], chain: list[str]) -> list[dict[str, Any]]:
    """Behind what is there already, as far as there's room."""
    first = max(have, default=-1) + 1
    return [{"do": "effect", "insert": insert, "slot": slot, "effect": fx}
            for slot, fx in enumerate(chain, first) if slot < 10]  # fmt: skip


class Mixing:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self.proc: subprocess.Popen[bytes] | None = None

    def start(self, *, staged: bool = False) -> dict[str, Any]:
        """Mix the open song, or (`staged`) what the Create tab holds. Progress comes as ``job``
        events, then ``project``."""
        s, song = self.studio, self.studio.project.model_copy(deep=True)
        if staged:
            from fruitylang.studio import jam

            song = jam.staged(song)
            ours = {c.pattern for c in song.clips}
            song.patterns = [p for p in song.patterns if p.id in ours]
        if not suite.plugins():
            raise ValueError("FruityLang's own plugins are missing, and the mix is made with them")
        channels = sorted(roles_of(song))
        if not channels:
            raise ValueError("There's nothing to mix yet: no channel has notes")
        if s.files.busy:
            raise ValueError("still busy with the last job")
        s.files.busy = "Mixing"
        threading.Thread(
            target=self._go, args=(song, channels), name="fruity-mix", daemon=True
        ).start()
        return {"started": True, "channels": len(channels)}

    def close(self) -> None:
        ending.end(self.proc)

    def _go(self, song: model.Project, channels: list[int]) -> None:
        files = self.studio.files
        say = files._say  # pyright: ignore[reportPrivateUsage]
        try:
            loud = self.listen(song, channels, say)
            with self.studio.lock:
                now = self.studio.project
                rack = [r.sound for r in now.rack]
                same = {
                    ch: v for ch, v in loud.items() if rack[ch : ch + 1] == [song.rack[ch].sound]
                }
                todo = plan(now, same)
            last = todo[-1] if todo else {}
            if str(last.get("effect", "")).startswith("Cold Press"):
                goal = GOAL[str(last["effect"]).split(": ")[1]]
                push = self.listen(edits.apply(song, todo), [ALL], say, goal)[ALL]
                last["knobs"] = {"push": round(push / 18, 3)}
            with self.studio.lock:
                self.studio.edit(todo)
            files.busy = ""
            say("done", text=f"Mixed {len(same)} parts and finished the master", files=[])
        except Exception as e:
            log.exception("mix")
            files.busy = ""
            say("error", text=str(e)[:300])

    def listen(
        self, song: model.Project, channels: list[int], say: Any, goal: float = 0.0
    ) -> dict[int, float]:
        doc = {"song": song.model_dump(mode="json"), "channels": channels, "goal": goal}
        what = "the whole mix" if channels == [ALL] else "each part"
        state = self.other(doc, say, f"Mixing: listening to {what}")
        return {int(k): float(v) for k, v in state["loud"].items()}

    def other(self, doc: dict[str, Any], say: Any, telling: str) -> dict[str, Any]:
        """`work` in another process; what it said last."""
        folder = fruity_home() / "cache" / "mix"
        folder.mkdir(parents=True, exist_ok=True)
        job = folder / f"{time.time_ns()}.json"
        said = job.with_suffix(".said")
        job.write_text(json.dumps(doc), encoding="utf-8")
        me = [] if getattr(sys, "frozen", False) else ["-m", "fruitylang.launcher"]
        quiet = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0
        state: dict[str, Any] = {}
        last = ""
        try:
            self.proc = ending.run(
                [sys.executable, *me, "--mix", str(job)], creationflags=quiet, close_fds=True,
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                env=dict(os.environ),
            )  # fmt: skip
            while True:
                over = self.proc.poll() is not None
                with contextlib.suppress(OSError, ValueError):
                    state = json.loads(said.read_text(encoding="utf-8"))
                text = f"{telling}, {round(state.get('done', 0) * 100)}%"
                if over:
                    break
                if text != last:
                    last = text
                    say("working", text=text, done=state.get("done", 0))
                time.sleep(0.2)
        finally:
            for f in (job, said):
                with contextlib.suppress(OSError):
                    f.unlink()
        if not state.get("ok"):
            raise RuntimeError(state.get("error") or "A plugin in it stopped the listening")
        return state
