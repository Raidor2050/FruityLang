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
from typing import TYPE_CHECKING, Any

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
        end = time.monotonic() + 60
        while s.files.busy and time.monotonic() < end:
            time.sleep(0.1)
        song, live = s.project, s.channels()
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

    def _place(
        self, song: model.Project, pattern: model.Pattern, lane: int, start: float, bars: float
    ) -> dict[str, Any]:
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
        self, data: bytes, lane: int, start: float, bars: float, insert: int | None = None
    ) -> dict[str, Any]:
        """A microphone take: kept as a WAV, on its own channel and mixer track."""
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
        s.forget_library()
        live = s.channels()
        index = None
        if not s.project.rack and live:  # a project of FL's own: the sound goes straight in
            index = self._into_fl(path, name, live, insert)
        with s.lock:
            song = s.project.model_copy(deep=True)
            color = COLORS[len(song.patterns) % len(COLORS)]
            if index is None:
                insert = free_insert(song, []) if insert is None else insert
                index = len(song.rack)
                song.rack.append(
                    model.Instrument(
                        name=name, sound=str(path), color=color, insert=insert, cut=True
                    )
                )
                self._strip(song, insert, name, color)
            elif insert is None:
                insert = free_insert(song, live)
            whole = max(1, min(model.MAX_PATTERN, math.ceil(bars - 1e-6)))
            row = [100] + [0] * (whole * model.STEPS_PER_BAR - 1)
            pattern = model.Pattern(
                id=new_id("p"), name=name, color=color, bars=whole, rows={str(index): row}
            )
            out = self._place(song, pattern, lane, start, min(bars, whole))
            s.put(song.model_dump())
        return {**out, "channel": index, "insert": insert, "path": str(path)}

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

    def _singer(self, song: model.Project, lane: int) -> int | None:
        """The channel that plays a tune on that track: what already plays there, else the best
        melody sound of the rack. None: there is only drums."""
        live = [] if song.rack else self.studio.channels()
        names = {i: r.name for i, r in enumerate(song.rack)} or {
            int(c["index"]): str(c.get("name", "")) for c in live
        }
        pitched = [i for i, n in names.items() if role(n) not in DRUMS]
        for clip in song.clips:
            pat = song.pattern(clip.pattern) if clip.lane == lane else None
            for key in (*pat.roll, *pat.notes) if pat else ():
                if int(key) in pitched:
                    return int(key)
        best = [i for i in pitched if role(names[i]) == "melody"]
        best.sort(key=lambda i: next((n for n, p in enumerate(TUNES) if p in names[i].lower()), 9))
        plain = [i for i in pitched if role(names[i]) != "bass" and not self._take(song, i)]
        return next(iter([*best, *plain]), None)

    @staticmethod
    def _take(song: model.Project, i: int) -> bool:
        return i < len(song.rack) and is_take(song.rack[i].sound)

    def hum(
        self, data: bytes, lane: int, start: int, tempo: float, zero: float, free: bool = True
    ) -> dict[str, Any]:
        """A hummed or sung tune as notes on that track. The recording itself isn't kept."""
        from fruitylang.studio import analysis, catalog, hum
        from fruitylang.studio.reference import key_name

        if not (10 <= tempo <= 999 and math.isfinite(zero)):
            raise ValueError("That tempo or start time can't be right")
        s = self.studio
        song = s.project
        channel = self._singer(song, lane)
        added = channel is None
        if channel is None:
            if not song.rack and s.channels():  # FL's own project, with only drums in it
                raise ValueError("Add an instrument first: this project only has drums")
            sound = catalog.sound("FL Keys")
            with s.lock:
                song = s.project.model_copy(deep=True)
                channel, insert = len(song.rack), free_insert(song, [])
                color = COLORS[channel % len(COLORS)]
                song.rack.append(
                    model.Instrument(name="Keys", sound=str(sound), color=color, insert=insert)
                )
                self._strip(song, insert, "Keys", color)
        name = song.rack[channel].name if channel < len(song.rack) else ""
        said = key_name(song.key) or str(analysis.analyze(song, []).get("key") or "")
        root, _, scale = said.partition(" ")
        key = (analysis.PITCHES.index(root), scale) if root in analysis.PITCHES else None
        tune = hum.transcribe(
            hum.load(data),
            tempo,
            zero,
            free=free,
            key=key,
            middle=43 if role(name) == "bass" else 67,
        )
        at = max(0, start + tune.first)
        room = min(
            (c.start - at for c in song.clips if c.lane == lane and c.start > at), default=999
        )
        bars = next((b for b in (1, 2, 4, 8) if b >= tune.bars), -(-tune.bars // 4) * 4)
        bars = bars if bars <= room else tune.bars
        if added:
            with s.lock:
                s.put(song.model_dump())
        out = self.notes(channel, tune.notes, lane, at, bars, name="Hum")
        return {**out, "start": at, "bars": bars, "notes": tune.notes, "times": tune.times,
                "key": key_name(tune.key), "sound": name or "Keys", "added": added}  # fmt: skip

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
    ) -> dict[str, Any]:
        """Played notes ([step, length, note, velocity]) as a pattern for that channel."""
        if not notes:
            raise ValueError("no notes were played")
        s = self.studio
        with s.lock:
            song = s.project.model_copy(deep=True)
            live = s.channels() if not song.rack else []
            names = [r.name for r in song.rack] or [str(c.get("name", "")) for c in live]
            if channel >= len(names):
                raise ValueError(f"there's no channel {channel}")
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
                    "roll": {str(channel): notes},
                }
            )
            out = self._place(song, pattern, lane, start, min(bars, whole))
            s.put(song.model_dump())
        return {**out, "channel": channel, "insert": insert}
