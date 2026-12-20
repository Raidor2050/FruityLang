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

    def notes(
        self,
        channel: int,
        notes: list[list[float]],
        lane: int,
        start: float,
        bars: float,
        insert: int | None = None,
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
                    "name": free_name(song, f"{base} take"),
                    "color": color,
                    "bars": whole,
                    "roll": {str(channel): notes},
                }
            )
            out = self._place(song, pattern, lane, start, min(bars, whole))
            s.put(song.model_dump())
        return {**out, "channel": channel, "insert": insert}
