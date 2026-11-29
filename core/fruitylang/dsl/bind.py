"""Bind a checked ``Song`` to a real project: the plan's concrete ops (decision D12).

FL's API can't create channels, so a ``track`` claims existing ones:

1. a channel already named like the track (case-insensitive) is reused;
2. otherwise the track claims the next unclaimed channels in rack order,
   one per mixer insert in its route (``-> mixer 1..6`` claims six).

Single-channel tracks rename their channel. Multi-channel tracks (kits) keep
the channel names and name their inserts after them, so "Kick" stays "Kick".
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, Field

from fruitylang.dsl.check import MixSpec, Song, TrackSpec
from fruitylang.ops.plan import Binding, Pending, Plan
from fruitylang.ops.registry import Step, step

BEATS_PER_BAR = 4  # the DSL has no time signature yet; FL's default is 4/4
GENERIC_NAME = re.compile(
    r"^(?:(?:sampler|audio clip|3x ?osc|channel|insert|track|layer|fpc)(?: ?#? ?\d+)?)?$", re.I
)


TRACK_ORDER = (
    "channels.set_name",
    "channels.set_color",
    "channels.route_to_mixer",
    "mixer.set_name",
    "mixer.set_color",
    "playlist.set_name",
    "playlist.set_color",
)


class ChannelInfo(BaseModel):
    index: int
    name: str
    color: int = 0
    mixer: int = 0


class MixerInfo(BaseModel):
    index: int
    name: str
    color: int = 0


class Snapshot(BaseModel):
    """`project.snapshot` as the compiler sees it."""

    state: dict[str, Any] = Field(default_factory=dict[str, Any])
    channels: list[ChannelInfo] = Field(default_factory=list[ChannelInfo])
    mixer: list[MixerInfo] = Field(default_factory=list[MixerInfo])
    playlist: list[dict[str, Any]] = Field(default_factory=list[dict[str, Any]])
    patterns: list[dict[str, Any]] = Field(default_factory=list[dict[str, Any]])
    undo: dict[str, int] = Field(default_factory=dict[str, int])

    @property
    def ppq(self) -> int:
        return int(self.state.get("ppq", 96))

    @property
    def mixer_count(self) -> int:
        return int(self.state.get("counts", {}).get("mixer", len(self.mixer) or 127))


class BindError(Exception):
    def __init__(self, message: str, hint: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.hint = hint


def is_generic(name: str) -> bool:
    return bool(GENERIC_NAME.match(name.strip()))


def claim_channels(song: Song, snap: Snapshot) -> dict[str, list[int]]:
    free = [c.index for c in snap.channels]
    by_name = {c.name.strip().lower(): c.index for c in snap.channels}
    claims: dict[str, list[int]] = {}
    for t in song.tracks:  # pass 1: exact name matches (single-channel tracks)
        index = by_name.get(t.name.lower())
        if t.channel_count == 1 and index is not None and index in free:
            claims[t.name] = [index]
            free.remove(index)
    needed = sum(t.channel_count for t in song.tracks if t.name not in claims)
    if needed > len(free):
        short = [t for t in song.tracks if t.name not in claims]
        detail = ", ".join(f"`{t.name}` needs {t.channel_count}" for t in short)
        raise BindError(
            f"not enough channels: {detail}, and {len(free)} are free "
            f"(the project has {len(snap.channels)})",
            f"Add {needed - len(free)} more in FL's Channel rack (FL's API can't create them), "
            "or route tracks to fewer mixer inserts.",
        )
    for t in song.tracks:  # pass 2: next unclaimed channels in rack order
        if t.name in claims:
            continue
        claims[t.name] = free[: t.channel_count]
        del free[: t.channel_count]
    return claims


def bind(song: Song, snap: Snapshot, *, name: str | None = None) -> Plan:
    plan = Plan(name=name or song.session or "FruityLang plan")
    plan.meta = {
        k: v
        for k, v in {
            "session": song.session,
            "tempo": song.tempo,
            "key": " ".join(song.key) if song.key else None,
            "swing": song.swing,
        }.items()
        if v is not None
    }
    steps: list[Step] = []
    if song.tempo is not None:
        steps.append(step("transport.set_tempo", bpm=song.tempo))

    for ins in (i for t in song.tracks for i in t.inserts):
        if ins >= snap.mixer_count - 1:
            raise BindError(f"mixer insert {ins} doesn't exist in this project")

    claims = claim_channels(song, snap)
    channel_names = {c.index: c.name for c in snap.channels}
    track_steps: list[Step] = []
    for t in song.tracks:
        chans = claims[t.name]
        plan.bindings.append(
            Binding(
                track=t.name,
                channels=chans,
                inserts=list(t.inserts),
                playlist=t.order,
                color=t.color,
            )
        )
        track_steps += _track_steps(t, chans, channel_names)
    # Group by kind (stable), so the plan card reads "Rename 3 channels · Route 9 ...".
    steps += sorted(track_steps, key=lambda s: TRACK_ORDER.index(s.op))

    for m in song.mix:
        track = song.track(m.track)
        assert track is not None
        steps += _mix_steps(m, track, claims[track.name])

    if song.sections:
        bar = snap.ppq * BEATS_PER_BAR
        at = 0
        seen: dict[str, int] = {}
        for section, bars in song.sections:
            seen[section] = seen.get(section, 0) + 1
            label = section if seen[section] == 1 else f"{section} {seen[section]}"
            steps.append(step("arrangement.add_marker", ticks=at * bar, name=label))
            plan.markers.append((at * bar, label))
            at += bars
        plan.meta["length_bars"] = at

    for p in song.parts:
        plan.pending.append(Pending(track=p.track, what=p.describe(), reason="music engine, M3"))

    if steps:
        what = song.session or "Plan"
        steps.append(step("ui.set_hint", text=f"FruityLang: {what} is set up"[:200]))
    plan.steps = steps
    return plan


def _track_steps(t: TrackSpec, chans: list[int], names: dict[int, str]) -> list[Step]:
    out: list[Step] = []
    single = len(chans) == 1
    for k, ch in enumerate(chans):
        if single:
            out.append(step("channels.set_name", index=ch, name=t.name))
        if t.color is not None:
            out.append(step("channels.set_color", index=ch, color=t.color))
        if t.inserts:
            insert = t.inserts[k]
            out.append(step("channels.route_to_mixer", index=ch, mixer=insert))
            current = names.get(ch, "")
            label = (
                t.name if single else (current if not is_generic(current) else f"{t.name} {k + 1}")
            )
            out.append(step("mixer.set_name", index=insert, name=label))
            if t.color is not None:
                out.append(step("mixer.set_color", index=insert, color=t.color))
    out.append(step("playlist.set_name", index=t.order, name=t.name))
    if t.color is not None:
        out.append(step("playlist.set_color", index=t.order, color=t.color))
    return out


def _mix_steps(m: MixSpec, t: TrackSpec, chans: list[int]) -> list[Step]:
    out: list[Step] = []
    if not t.inserts:  # check only lets mute/solo through for unrouted tracks
        op = "channels.mute" if m.kind == "mute" else "channels.solo"
        return [step(op, index=ch, on=True) for ch in chans]
    for insert in t.inserts:
        match m.kind:
            case "gain":
                out.append(step("mixer.set_volume", index=insert, db=float(m.value)))
            case "width":
                out.append(step("mixer.set_stereo_sep", index=insert, sep=float(m.value)))
            case "pan":
                out.append(step("mixer.set_pan", index=insert, pan=float(m.value)))
            case "mute":
                out.append(step("mixer.mute", index=insert, on=True))
            case "solo":
                out.append(step("mixer.solo", index=insert, on=True))
            case _:
                raise AssertionError(m.kind)
    return out
