"""Takes: what was sung or played becomes a pattern, a clip and a mixer track, in one step.

The Studio page does the recording (its clock hears the click and the microphone together);
this keeps the result. Nothing that is already in the song is replaced.
"""

from __future__ import annotations

import io
import math
import re
import time
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import soundfile  # pyright: ignore[reportMissingTypeStubs]

from fruitylang.paths import fruity_home
from fruitylang.studio import assets, model
from fruitylang.studio.edits import new_id
from fruitylang.studio.roles import DRUMS, role

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

COLORS = ("#ff6370", "#ff8a3d", "#ffd84d", "#a6f04f", "#4ff0b8", "#4fd8ff", "#a98bff", "#ff7ad9")


def folder() -> Path:
    return fruity_home() / "Samples" / "Recordings"


def is_take(sound: str) -> bool:
    return bool(sound) and Path(sound).parent == folder()


def free_name(project: model.Project, base: str) -> str:
    """ "Recording 3": the first number no pattern, channel or file has."""
    used = {p.name for p in project.patterns} | {r.name for r in project.rack}
    n = 1
    while f"{base} {n}" in used or (folder() / f"{base} {n}.wav").exists():
        n += 1
    return f"{base} {n}"


def free_insert(project: model.Project, live: list[dict[str, Any]]) -> int:
    """The first mixer track nothing uses yet."""
    used = {0} | {r.insert or 0 for r in project.rack} | {int(c.get("mixer") or 0) for c in live}
    used |= {int(k) for k, s in project.mixer.items() if s.name or any(s.effects.values())}
    return next((i for i in range(1, 127) if i not in used), 126)


TUNES = ("lead", "melod", "hum", "pluck", "bell", "key", "piano", "flute", "synth")  # best first


def free_lane(project: model.Project, lane: int, start: float, bars: float) -> int:
    """The chosen track, or the next one with room there: a take never covers a clip."""
    busy = {
        c.lane
        for c in (*project.clips, *project.automation)
        if c.start < start + bars and c.start + c.bars > start
    }
    while lane in busy:
        lane += 1
    return lane


def loudest(data: bytes) -> float:
    """The highest peak in a recording, 0 to 1 (more when it clips)."""
    with soundfile.SoundFile(io.BytesIO(data)) as f:  # pyright: ignore
        blocks = f.blocks(blocksize=1 << 16, dtype="float32")  # pyright: ignore
        return max((float(abs(b).max(initial=0)) for b in blocks), default=0.0)  # pyright: ignore


RAW = " raw"


def raw_of(path: Path) -> Path:
    return path if path.stem.endswith(RAW) else path.with_name(f"{path.stem}{RAW}{path.suffix}")


def without_room(path: Path, noise: float = 15, low: float = 45) -> float:
    """The file gets quieter pauses, and the take as it was is kept beside it. How many dB."""
    from fruitylang.studio import cleaning

    x, rate = soundfile.read(path, dtype="float32", always_2d=True)  # pyright: ignore
    y, less = cleaning.clean(x.mean(axis=1), int(rate), noise, low)  # pyright: ignore
    kind: str = soundfile.info(path).subtype  # pyright: ignore
    path.replace(raw_of(path))
    soundfile.write(path, y, rate, subtype=kind)  # pyright: ignore
    return less


class Recorder:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio

    def ready(self, start: int) -> dict[str, Any]:
        """Before the count-in: what can play behind the take. FL is brought up to date first.

        `backing`: "fl" plays the song, "studio" means the page plays the song's own samples
        (FL has another project open, which is left alone), "none" when there's nothing there.
        `tempo` is the one both will run at.
        """
        s = self.studio
        if s.player.playing:
            s.player.stop()
        s.turns.hush()  # FL may be playing something else: not under a take
        end = time.monotonic() + 60
        while s.files.busy and time.monotonic() < end:
            time.sleep(0.1)
        song = s.project
        if s.engine.apart and s.here.able:  # our own player is the clock, and plays all of it
            empty = not (song.clips or song.outside) or start >= song.length()
            return {"backing": "none" if empty else "fl", "fl": not empty, "tempo": song.tempo}
        live = s.channels()
        ours = s.engine.fake or not song.rack or s.files.ours()
        fl = bool(live) and ours
        if fl and not s.engine.fake and song.rack and s.files.stale():
            s.files.open()  # about 2 s
        tempo = song.tempo
        if fl:
            at = float(s.engine.raw("transport.get_state", {}).get("tempo") or 0)
            if tempo and abs(at - tempo) > 0.01:
                s.engine.op("transport.set_tempo", {"bpm": tempo})
            tempo = tempo or at or None
        empty = not song.clips or start >= song.length()
        backing = "none" if empty else "fl" if fl else "studio"
        return {"backing": backing, "fl": fl, "tempo": tempo}

    @staticmethod
    def waiting(song: model.Project, lane: int, channel: int) -> model.Clip | None:
        """A template's track has clips of a pattern that is still empty: the first take on its own
        sound goes in there, so that it plays wherever the template put it."""
        if not 0 <= lane < len(song.lanes) or song.lanes[lane].plays != channel:
            return None
        clip = min((c for c in song.clips if c.lane == lane), key=lambda c: c.start, default=None)
        its = song.pattern(clip.pattern) if clip else None
        full = (
            its is None or its.notes or any(its.roll.values()) or any(map(any, its.rows.values()))
        )
        return None if full else clip

    def place(
        self, song: model.Project, pattern: model.Pattern, lane: int, start: float, bars: float
    ) -> dict[str, Any]:
        its = pattern.channels()
        clip = self.waiting(song, lane, next(iter(its))) if len(its) == 1 else None
        there = song.pattern(clip.pattern) if clip else None
        if clip and there:
            there.bars, there.rows, there.roll = pattern.bars, pattern.rows, pattern.roll
            there.own = pattern.own
            return {"clip": clip.id, "pattern": there.id, "lane": lane, "name": there.name,
                    "start": clip.start}  # fmt: skip
        lane = free_lane(song, lane, start, bars)
        if lane > 98:
            raise ValueError("there's no free track there")
        while len(song.lanes) <= lane:
            song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
        clip = model.Clip(id=new_id("c"), pattern=pattern.id, lane=lane, start=start, bars=bars)
        song.patterns.append(pattern)
        song.clips.append(clip)
        return {"clip": clip.id, "pattern": pattern.id, "lane": lane, "name": pattern.name}

    def _strip(self, song: model.Project, insert: int, name: str, color: str) -> None:
        strip = song.mixer.setdefault(str(insert), model.Strip())
        if not strip.name:
            strip.name, strip.color = name, color

    def audio(
        self, data: bytes, lane: int, start: float, bars: float, insert: int | None = None,
        clean: bool = False, noise: float = 15, low: float = 45, sound: str = "",
    ) -> dict[str, Any]:  # fmt: skip
        """A microphone take: kept as a WAV, on its own channel and mixer track. `clean`: without
        the room's noise (cleaning.py: `noise` dB of it, and nothing below `low` Hz), and as it was
        recorded beside it, for `raw`. `sound`: a VoiceNox preset for a mixer track of its own."""
        if not (0 <= noise <= 40 and 0 <= low <= 400):
            raise ValueError("That much cleaning isn't possible")
        try:
            length: float = soundfile.info(io.BytesIO(data)).duration  # pyright: ignore
        except Exception:
            raise ValueError("that isn't a recording (send a WAV)") from None
        if length < 0.1:
            raise ValueError("the recording is empty")
        if loudest(data) < 1e-4:
            raise ValueError("Nothing was heard in that take. Check the microphone and its level")
        s = self.studio
        with s.lock:
            name = free_name(s.project, "Recording")
            folder().mkdir(parents=True, exist_ok=True)
            path = folder() / f"{name}.wav"
            path.write_bytes(data)
        less = without_room(path, noise, low) if clean and (noise or low) else 0.0
        s.forget_library()
        live = s.channels()
        index = None
        if not s.project.rack and live:  # a project of FL's own: the sound goes straight in
            index = self._into_fl(path, name, live, insert)
        with s.lock:
            song = s.project.model_copy(deep=True)
            color = COLORS[len(song.patterns) % len(COLORS)]
            if index is None:
                if insert is None and lane < len(song.lanes):  # a template's track has its own
                    insert = song.lanes[lane].insert or None
                insert = free_insert(song, []) if insert is None else insert
                index = len(song.rack)
                song.rack.append(
                    model.Instrument(
                        name=name, sound=str(path), color=color, insert=insert, cut=True
                    )
                )
                self._strip(song, insert, name, color)
                strip = song.mixer[str(insert)]
                if sound and not any(strip.effects.values()):
                    from fruitylang.studio import dress

                    dress.studio(song, strip, sound)
            elif insert is None:
                insert = free_insert(song, live)
            whole = max(1, min(model.MAX_PATTERN, math.ceil(bars - 1e-6)))
            row = [100] + [0] * (whole * model.STEPS_PER_BAR - 1)
            pattern = model.Pattern(
                id=new_id("p"), name=name, color=color, bars=whole, rows={str(index): row},
                own=model.Own(tempo=song.tempo or 0, key=song.key, asked=bool(song.key)),
            )  # fmt: skip
            out = self.place(song, pattern, lane, start, min(bars, whole))
            s.put(song.model_dump())
        return {**out, "channel": index, "insert": insert, "path": str(path),
                "cleaned": round(less, 1), "raw": raw_of(path).is_file()}  # fmt: skip

    def raw(self, clip: str, on: bool) -> dict[str, Any]:
        """A cleaned take as it was recorded (`on`), or cleaned again."""
        s = self.studio
        with s.lock:
            song = s.project.model_copy(deep=True)
            c = next((x for x in song.clips if x.id == clip), None)
            p = song.pattern(c.pattern) if c else None
            took = [int(k) for k in p.rows if self._take(song, int(k))] if p else []
            if not took:
                raise ValueError("That recording isn't in the song any more")
            ins = song.rack[took[0]]
            now = Path(ins.sound)
            path = raw_of(now) if on else now.with_name(now.name.replace(RAW, ""))
            if not path.is_file():
                raise ValueError(f"{path.name} isn't there any more")
            ins.sound, ins.fresh = str(path), True
            s.put(song.model_dump())
        return {"clip": clip, "raw": on, "path": str(path)}

    def _into_fl(
        self, path: Path, name: str, live: list[dict[str, Any]], insert: int | None
    ) -> int:
        s = self.studio
        if s.engine.fake:
            raise ValueError("the simulator can't load sounds into its own project")
        assets.load_into_fl(path)
        end = time.monotonic() + 12
        while time.monotonic() < end:
            time.sleep(0.2)
            now = s.channels()
            if len(now) > len(live):
                index = int(now[-1]["index"])
                to = free_insert(s.project, live) if insert is None else insert
                s.engine.op("channels.route_to_mixer", {"index": index, "mixer": to})
                s.engine.op("mixer.set_name", {"index": to, "name": name})
                return index
        raise ValueError(f"FL didn't take the recording. It's kept as {path.name} under Samples")

    def _singer(self, song: model.Project, lane: int, at: float = 0) -> int | None:
        """The channel that plays a tune on that track: the sound of the notes already on it,
        nearest in time first; else that of the nearest track with notes; else the best melody
        sound of the rack. None: there is only drums."""
        live = [] if song.rack else self.studio.channels()
        own = song.lanes[lane].plays if 0 <= lane < len(song.lanes) else None
        if own is not None and own < len(song.rack):  # a template's track knows its sound
            return own
        names = {i: r.name for i, r in enumerate(song.rack)} or {
            int(c["index"]): str(c.get("name", "")) for c in live
        }
        pitched = [i for i, n in names.items() if role(n) not in DRUMS and not self._take(song, i)]
        near: list[tuple[int, float, int, int]] = []
        for clip in song.clips:
            pat = song.pattern(clip.pattern)
            if pat is None or clip.mute:
                continue
            when = max(0.0, clip.start - at, at - (clip.start + clip.bars))
            for key in (*pat.roll, *pat.notes):
                if int(key) in pitched and (pat.roll.get(key) or pat.notes.get(key)):
                    near.append((abs(clip.lane - lane), when, clip.lane > lane, int(key)))
        if near:
            return min(near)[3]
        best = [i for i in pitched if role(names[i]) == "melody"]
        best.sort(key=lambda i: next((n for n, p in enumerate(TUNES) if p in names[i].lower()), 9))
        plain = [i for i in pitched if role(names[i]) != "bass" and not self._take(song, i)]
        return next(iter([*best, *plain]), None)

    @staticmethod
    def _lane_of(song: model.Project, channel: int, lane: int) -> int:
        """The track whose notes lent the sound: this one when it has them."""
        lanes = sorted(
            {c.lane for c in song.clips if (p := song.pattern(c.pattern)) is not None
             and (str(channel) in p.roll or str(channel) in p.notes) and p.hum == {}},
            key=lambda x: abs(x - lane),
        )  # fmt: skip
        return lanes[0] if lanes else lane

    def _voice_in_fl(self, clip: str) -> int | None:
        """A song whose sounds are all FL's own: the recording goes into FL's channel rack, after
        FL's channels, so nothing lands on top of one of them. FL's channel number for it."""
        s = self.studio
        song = s.project
        c = next((x for x in song.clips if x.id == clip), None)
        here = song.pattern(c.pattern) if c else None
        if song.rack or here is None or not here.hum.get("wav") or here.hum.get("twin"):
            return None
        chans = s.channels()
        if not chans:
            return None  # FL isn't there: it goes in the song's own rack
        path = Path(here.hum["wav"])
        if not path.is_file():
            return None  # `voice` says so
        had = next((int(x["index"]) for x in chans if x.get("name") == path.stem), None)
        if had is not None:
            return had
        assets.load_into_fl(path)
        for _ in range(40):  # FL takes it from the command line in a moment
            time.sleep(0.25)
            now = s.channels()
            if len(now) > len(chans):
                got = next((int(x["index"]) for x in now if x.get("name") == path.stem), None)
                return got if got is not None else len(now) - 1
        raise ValueError("FL didn't take the recording. Try again")

    @staticmethod
    def _take(song: model.Project, i: int) -> bool:
        return i < len(song.rack) and is_take(song.rack[i].sound)

    def hum(
        self, data: bytes, lane: int, start: int, tempo: float, zero: float, free: bool = True
    ) -> dict[str, Any]:
        """A hummed or sung tune as notes on that track. The recording is kept beside it, cut to
        line up with the notes, so the clip can play either (see `voice`)."""
        from fruitylang.studio import analysis, catalog, hum, suite

        if not (10 <= tempo <= 999 and math.isfinite(zero)):
            raise ValueError("That tempo or start time can't be right")
        s = self.studio
        song = s.project
        channel = self._singer(song, lane, start)
        added = channel is None
        if channel is None:
            if not song.rack and s.channels():  # FL's own project, with only drums in it
                raise ValueError("Add an instrument first: this project only has drums")
            sound = catalog.sound("Heavenly Grand" if suite.plugins() else "FL Keys")
            with s.lock:
                song = s.project.model_copy(deep=True)
                channel, insert = len(song.rack), free_insert(song, [])
                color = COLORS[channel % len(COLORS)]
                song.rack.append(
                    model.Instrument(name="Keys", sound=str(sound), color=color, insert=insert)
                )
                self._strip(song, insert, "Keys", color)
        name = song.rack[channel].name if channel < len(song.rack) else ""
        key = hum.key_of(song.key or str(analysis.analyze(song, []).get("key") or ""))
        middle = 43 if role(name) == "bass" else 67
        tune = hum.transcribe(hum.load(data), tempo, zero, free=free, key=key, middle=middle)
        at = max(0, start + tune.first)
        room = (
            min((c.start - at for c in song.clips if c.lane == lane and c.start > at), default=999)
            if not self.waiting(song, lane, channel)
            else 999
        )
        bars = next((b for b in (1, 2, 4, 8) if b >= tune.bars), -(-tune.bars // 4) * 4)
        bars = bars if bars <= room else tune.bars
        if added:
            with s.lock:
                s.put(song.model_dump())
        out = self.notes(channel, tune.notes, lane, at, bars, name="Hum")
        sung = hum.cut(data, tune.zero, bars * 240 / tempo)
        with s.lock:
            song = s.project.model_copy(deep=True)
            folder().mkdir(parents=True, exist_ok=True)
            path = folder() / f"{free_name(song, 'Hum voice')}.wav"
            path.write_bytes(sung)
            pattern = song.pattern(str(out["pattern"]))
            if pattern is not None:
                pattern.hum = {"wav": str(path)}
                s.put(song.model_dump())

        def redo(ear: list[Any]) -> tuple[hum.Tune, list[Any]]:
            t = hum.transcribe(
                hum.load(data), tempo, zero, free=free, key=key, middle=middle, ear=ear
            )
            return t, t.notes

        hum.again(s, data, tune, str(out["pattern"]), channel, redo, 15 / tempo)
        return {**out, "bars": bars, "notes": tune.notes, "times": tune.times,
                "key": tune.key, "sound": name or "Keys", "added": added,
                "from": self._lane_of(song, channel, lane)}  # fmt: skip

    def voice(self, clip: str, split: bool = False) -> dict[str, Any]:
        """A hummed clip plays its recording instead of its notes, or its notes again. `split`:
        both, with the recording on a track of its own."""
        s = self.studio
        in_fl = self._voice_in_fl(clip)
        with s.lock:
            song = s.project.model_copy(deep=True)
            c = next((x for x in song.clips if x.id == clip), None)
            here = song.pattern(c.pattern) if c else None
            if c is None or here is None or not here.hum.get("wav"):
                raise ValueError("That clip has no recording")
            path = Path(here.hum["wav"])
            twin = song.pattern(here.hum.get("twin", ""))
            if twin is None:
                if here.hum.get("voice"):
                    raise ValueError("Its notes were deleted")
                if not path.is_file():
                    raise ValueError(f"{path.name} isn't there any more")
                index = next((i for i, r in enumerate(song.rack) if r.sound == str(path)), None)
                index = in_fl if index is None and not song.rack else index
                if index is None:
                    index, insert = len(song.rack), free_insert(song, [])
                    color = COLORS[(len(song.patterns) + 2) % len(COLORS)]
                    song.rack.append(
                        model.Instrument(
                            name=path.stem, sound=str(path), color=color, insert=insert, cut=True
                        )
                    )
                    self._strip(song, insert, path.stem, color)
                twin = model.Pattern(
                    id=new_id("p"), name=f"{here.name} voice", bars=here.bars,
                    color=(index < len(song.rack) and song.rack[index].color) or here.color,
                    rows={str(index): [100] + [0] * (here.bars * model.STEPS_PER_BAR - 1)},
                    hum={"wav": str(path), "twin": here.id, "voice": "1"},
                )  # fmt: skip
                song.patterns.append(twin)
                here.hum["twin"] = twin.id
            notes, voice = (twin, here) if here.hum.get("voice") else (here, twin)
            made = ""
            if split:
                c.pattern = notes.id
                lane = free_lane(song, c.lane + 1, c.start, c.bars)
                if lane > 98:
                    raise ValueError("there's no free track there")
                while len(song.lanes) <= lane:
                    song.lanes.append(model.Lane(name=f"Track {len(song.lanes) + 1}"))
                more = c.model_copy(update={"id": new_id("c"), "pattern": voice.id, "lane": lane})
                song.clips.append(more)
                made = more.id
            else:
                c.pattern = twin.id
            now = c.pattern
            s.put(song.model_dump())
        return {"clip": clip, "pattern": now, "voice": now == voice.id, "split": made}

    def notes(
        self,
        channel: int,
        notes: list[list[float]],
        lane: int,
        start: float,
        bars: float,
        insert: int | None = None,
        *,
        name: str = "",
        more: dict[int, list[list[float]]] | None = None,
    ) -> dict[str, Any]:
        """Played notes ([step, length, note, velocity]) as a pattern for that channel. `more`:
        what other channels played in the same take, as drum pads do."""
        if not notes:
            raise ValueError("no notes were played")
        s = self.studio
        with s.lock:
            song = s.project.model_copy(deep=True)
            live = s.channels() if not song.rack else []
            names = [r.name for r in song.rack] or [str(c.get("name", "")) for c in live]
            for ch in (channel, *(more or {})):
                if not 0 <= ch < len(names):
                    raise ValueError(f"there's no channel {ch}")
            whole = max(1, min(model.MAX_PATTERN, math.ceil(bars - 1e-6)))
            base = re.sub(r"\s+\d+$", "", names[channel].strip()) or "Take"
            color = COLORS[len(song.patterns) % len(COLORS)]
            if song.rack:
                ins = song.rack[channel]
                color = ins.color or color
                if insert is not None and insert != ins.insert:
                    ins.insert = insert
                if ins.insert:
                    self._strip(song, ins.insert, ins.name, color)
                insert = ins.insert
            pattern = model.Pattern.model_validate(
                {
                    "id": new_id("p"),
                    "name": free_name(song, name or f"{base} take"),
                    "color": color,
                    "bars": whole,
                    "roll": {str(channel): notes, **{str(c): n for c, n in (more or {}).items()}},
                }
            )
            out = self.place(song, pattern, lane, start, min(bars, whole))
            s.put(song.model_dump())
        return {**out, "channel": channel, "insert": insert, "start": out.get("start", start)}

    def route(self, clip: str, insert: int) -> dict[str, Any]:
        """The mixer track a take goes to; 0 is a new one. Only the take moves: a sound other
        patterns play too is copied, and the copy plays the take."""
        s = self.studio
        with s.lock:
            song = s.project.model_copy(deep=True)
            c = next((x for x in song.clips if x.id == clip), None)
            p = song.pattern(c.pattern) if c else None
            if p is None:
                raise ValueError("that recording isn't in the song any more")
            if not song.rack:
                raise ValueError("this song's sounds are in FL Studio: route them in its mixer")
            if not 0 <= insert <= 126:
                raise ValueError("mixer tracks go from 1 to 126")
            insert = insert or free_insert(song, [])
            copied: list[str] = []
            for key in sorted({*p.roll, *p.rows}, key=int):
                ch = int(key)
                if ch >= len(song.rack) or song.rack[ch].insert == insert:
                    continue
                ins = song.rack[ch]
                if any(
                    q.id != p.id and (q.roll.get(key) or any(q.rows.get(key, [])))
                    for q in song.patterns
                ):
                    copied.append(ins.name)
                    base = re.sub(r"\s+\d+$", "", ins.name) or "Take"
                    ins = ins.model_copy(deep=True, update={"name": free_name(song, base)})
                    song.rack.append(ins)
                    parts = cast("tuple[dict[str, Any], ...]", (p.roll, p.rows, p.notes))
                    for part in parts:
                        if key in part:
                            part[str(len(song.rack) - 1)] = part.pop(key)
                ins.insert, ins.fresh = insert, True
                self._strip(song, insert, ins.name, ins.color)
            s.put(song.model_dump())
        return {"clip": clip, "insert": insert, "copied": " and ".join(copied)}
