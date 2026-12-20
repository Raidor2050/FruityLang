"""Typed ops: one registry for argument validation, plan text and undo.

Every op the device script handles (except the plumbing ``hello``) has an
``OpSpec`` here. A test keeps three lists equal: this registry, the script's
handlers and the Lane A rows of the capability table.

* ``Args`` is a pydantic model. The daemon validates every step before it
  leaves for FL, and the same models give the M4 planner its JSON schema.
* ``describe`` gives one human sentence per step; ``label`` groups steps on
  the plan card ("Rename 9 channels").
* Ops are absolute (decision D13): each write returns ``{"before": {...}}``.
  ``inverse`` turns a step plus its ``before`` into the step that undoes it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from fruitylang.ops.capabilities import BY_OP, Lane, OpCapability


class Args(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Step(BaseModel):
    """One op with its arguments, as sent inside ``plan.run``."""

    model_config = ConfigDict(frozen=True)

    op: str
    args: dict[str, Any] = Field(default_factory=dict[str, Any])

    def wire(self) -> dict[str, Any]:
        return {"op": self.op, "args": self.args}


# ── argument models ───────────────────────────────────────────────────────

MixerIndex = Field(ge=0, le=126)
ChannelIndex = Field(ge=0, le=998)
PatternIndex = Field(ge=1, le=999)
PlaylistIndex = Field(ge=1, le=500)
Color = Field(ge=0, le=0xFFFFFF)
Name = Field(max_length=128)
Window = Literal["mixer", "channel_rack", "playlist", "piano_roll", "browser"]


class NoArgs(Args):
    pass


class OnArgs(Args):
    on: bool = True


class TempoArgs(Args):
    bpm: float = Field(ge=10, le=522)


class PositionArgs(Args):
    bar: int | None = Field(default=None, ge=1, le=100000)
    beat: int = Field(default=1, ge=1, le=32)
    tick: int = Field(default=0, ge=0, le=959)
    beats_per_bar: int = Field(default=4, ge=1, le=32)
    ticks: int | None = Field(default=None, ge=0)
    song: bool = True  # switch to song mode first (ignored when `mode` is given)
    mode: Literal["song", "pattern"] | None = None  # set FL's mode explicitly (used by undo)


class LoopArgs(Args):
    mode: Literal["song", "pattern"]


class MixerOnArgs(Args):
    index: int = MixerIndex
    on: bool = True


class MixerVolumeArgs(Args):
    index: int = MixerIndex
    db: float | None = Field(default=None, ge=-200, le=5.7)
    value: float | None = Field(default=None, ge=0, le=1)


class MixerPanArgs(Args):
    index: int = MixerIndex
    pan: float = Field(ge=-1, le=1)


class MixerNameArgs(Args):
    index: int = MixerIndex
    name: str = Name


class MixerColorArgs(Args):
    index: int = MixerIndex
    color: int = Color


class MixerRouteArgs(Args):
    src: int = MixerIndex
    dst: int = MixerIndex
    on: bool = True


class MixerSepArgs(Args):
    index: int = MixerIndex
    sep: float = Field(ge=-1, le=1)


class PluginParamArgs(Args):
    index: int = MixerIndex
    slot: int = Field(ge=0, le=9)
    param: int = Field(ge=0)
    value: float | None = Field(default=None, ge=0, le=1)


class ChannelArgs(Args):
    index: int = ChannelIndex


class ChannelOnArgs(Args):
    index: int = ChannelIndex
    on: bool = True


class ChannelNameArgs(Args):
    index: int = ChannelIndex
    name: str = Name


class ChannelColorArgs(Args):
    index: int = ChannelIndex
    color: int = Color


class ChannelVolumeArgs(Args):
    index: int = ChannelIndex
    value: float = Field(ge=0, le=1)


class ChannelPanArgs(Args):
    index: int = ChannelIndex
    pan: float = Field(ge=-1, le=1)


class ChannelRouteArgs(Args):
    index: int = ChannelIndex
    mixer: int = MixerIndex


class StepGridArgs(Args):
    index: int = ChannelIndex
    length: int = Field(default=16, ge=1, le=512)
    bits: list[int] | None = None
    pitch: list[int | None] | None = None
    velocity: list[int | None] | None = None

    @field_validator("bits")
    @classmethod
    def _bits(cls, v: list[int] | None) -> list[int] | None:
        if v is not None and any(b not in (0, 1) for b in v):
            raise ValueError("bits must be 0 or 1")
        return v


class TriggerArgs(Args):
    index: int = ChannelIndex
    note: int = Field(ge=0, le=127)
    velocity: int = Field(default=100, ge=0, le=127)


class PatternArgs(Args):
    index: int = PatternIndex


class PatternNameArgs(Args):
    index: int = PatternIndex
    name: str = Name


class PatternColorArgs(Args):
    index: int = PatternIndex
    color: int = Color


class PlaylistArgs(Args):
    index: int = PlaylistIndex


class PlaylistOnArgs(Args):
    index: int = PlaylistIndex
    on: bool = True


class PlaylistNameArgs(Args):
    index: int = PlaylistIndex
    name: str = Name


class PlaylistColorArgs(Args):
    index: int = PlaylistIndex
    color: int = Color


class MarkerArgs(Args):
    ticks: int = Field(ge=0)
    name: str = Field(max_length=64)


class JumpMarkerArgs(Args):
    name: str | None = Field(default=None, max_length=64)
    ticks: int | None = Field(default=None, ge=0)


class WindowArgs(Args):
    window: Window


class HintArgs(Args):
    text: str = Field(max_length=200)


class UndoNameArgs(Args):
    name: str = Field(max_length=128)


class UndoArgs(Args):
    steps: int = Field(ge=1, le=64)
    expect_count: int = Field(ge=0)


class SnapshotArgs(Args):
    mixer: int = Field(default=32, ge=0, le=127)
    playlist: int = Field(default=16, ge=0, le=500)


# ── specs ─────────────────────────────────────────────────────────────────

Inverse = Callable[[Mapping[str, Any], Mapping[str, Any]], "Step | None"]


def _restore(op: str, keep: tuple[str, ...]) -> Inverse:
    """Undo = the same op, with the identity args kept and the target args from `before`."""

    def inverse(args: Mapping[str, Any], before: Mapping[str, Any]) -> Step | None:
        return Step(op=op, args={**{k: args[k] for k in keep if k in args}, **before})

    return inverse


def _volume_inverse(args: Mapping[str, Any], before: Mapping[str, Any]) -> Step | None:
    return Step(op="mixer.set_volume", args={"index": args["index"], "value": before["value"]})


def _play_inverse(args: Mapping[str, Any], before: Mapping[str, Any]) -> Step | None:
    return Step(op="transport.play" if before.get("playing") else "transport.stop")


def _select_inverse(op: str) -> Inverse:
    def inverse(args: Mapping[str, Any], before: Mapping[str, Any]) -> Step | None:
        return Step(op=op, args={"index": before["index"]})

    return inverse


def _plugin_inverse(args: Mapping[str, Any], before: Mapping[str, Any]) -> Step | None:
    if "value" not in before:
        return None  # a read
    keep = {k: args[k] for k in ("index", "slot", "param")}
    return Step(op="mixer.plugin_param", args={**keep, "value": before["value"]})


def _grid_inverse(args: Mapping[str, Any], before: Mapping[str, Any]) -> Step | None:
    if "bits" not in before:
        return None  # a read
    return Step(
        op="channels.step_grid",
        args={"index": args["index"], "length": args.get("length", 16), **before},
    )


@dataclass(frozen=True)
class OpSpec:
    name: str
    args: type[Args]
    describe: Callable[[Mapping[str, Any]], str]
    label: str  # plan-card group, with {n} for the count
    inverse: Inverse | None = None  # None: nothing to undo, or only FL's undo can
    write: bool = True  # changes the project
    undo_note: str | None = None  # shown when the op can't be compensated

    @property
    def capability(self) -> OpCapability:
        return BY_OP[self.name]

    @property
    def reversible(self) -> bool:
        return self.inverse is not None or not self.write

    def validate(self, args: Mapping[str, Any] | None = None) -> Step:
        model = self.args.model_validate(dict(args or {}))
        return Step(op=self.name, args=model.model_dump(exclude_none=True))


def _ins(i: Any) -> str:
    return "Master" if i == 0 else f"Insert {i}"


def _hex(c: Any) -> str:
    return f"#{int(c):06X}"


def _onoff(a: Mapping[str, Any], verb: str, what: str) -> str:
    return f"{verb if a.get('on', True) else 'Un' + verb.lower()} {what}"


SPECS: tuple[OpSpec, ...] = (
    # transport
    OpSpec("transport.play", NoArgs, lambda a: "Play", "Play", _play_inverse),
    OpSpec("transport.stop", NoArgs, lambda a: "Stop", "Stop", _play_inverse),
    OpSpec(
        "transport.record",
        OnArgs,
        lambda a: "Arm recording" if a.get("on", True) else "Disarm recording",
        "Recording",
        _restore("transport.record", ()),
    ),
    OpSpec(
        "transport.set_tempo",
        TempoArgs,
        lambda a: f"Set tempo to {a['bpm']:g} BPM",
        "Set tempo",
        _restore("transport.set_tempo", ()),
    ),
    OpSpec(
        "transport.set_position",
        PositionArgs,
        lambda a: f"Move to bar {a['bar']}" if a.get("bar") else f"Move to tick {a.get('ticks')}",
        "Move playhead",
        _restore("transport.set_position", ()),
    ),
    OpSpec(
        "transport.set_loop_mode",
        LoopArgs,
        lambda a: f"Switch to {a['mode']} mode",
        "Loop mode",
        _restore("transport.set_loop_mode", ()),
    ),
    OpSpec("transport.get_state", NoArgs, lambda a: "Read transport", "Read", write=False),
    # mixer
    OpSpec(
        "mixer.set_volume",
        MixerVolumeArgs,
        lambda a: (
            f"{_ins(a['index'])} volume {a['db']:+g} dB"
            if a.get("db") is not None
            else f"{_ins(a['index'])} fader {a.get('value')}"
        ),
        "Set {n} mixer volumes",
        _volume_inverse,
    ),
    OpSpec(
        "mixer.set_pan",
        MixerPanArgs,
        lambda a: f"{_ins(a['index'])} pan {a['pan'] * 100:+.0f}%",
        "Pan {n} inserts",
        _restore("mixer.set_pan", ("index",)),
    ),
    OpSpec(
        "mixer.mute",
        MixerOnArgs,
        lambda a: _onoff(a, "Mute", _ins(a["index"])),
        "Mute {n} inserts",
        _restore("mixer.mute", ("index",)),
    ),
    OpSpec(
        "mixer.solo",
        MixerOnArgs,
        lambda a: _onoff(a, "Solo", _ins(a["index"])),
        "Solo {n} inserts",
        _restore("mixer.solo", ("index",)),
    ),
    OpSpec(
        "mixer.set_name",
        MixerNameArgs,
        lambda a: f"Name {_ins(a['index'])} “{a['name']}”",
        "Name {n} mixer inserts",
        _restore("mixer.set_name", ("index",)),
    ),
    OpSpec(
        "mixer.set_color",
        MixerColorArgs,
        lambda a: f"Colour {_ins(a['index'])} {_hex(a['color'])}",
        "Colour {n} mixer inserts",
        _restore("mixer.set_color", ("index",)),
    ),
    OpSpec(
        "mixer.route",
        MixerRouteArgs,
        lambda a: (
            f"{'Route' if a.get('on', True) else 'Unroute'} {_ins(a['src'])} → {_ins(a['dst'])}"
        ),
        "Route {n} inserts",
        _restore("mixer.route", ("src", "dst")),
    ),
    OpSpec(
        "mixer.arm",
        MixerOnArgs,
        lambda a: _onoff(a, "Arm", _ins(a["index"])),
        "Arm {n} inserts",
        _restore("mixer.arm", ("index",)),
    ),
    OpSpec(
        "mixer.set_stereo_sep",
        MixerSepArgs,
        lambda a: (
            f"{_ins(a['index'])} "
            + ("mono" if a["sep"] <= -1 else f"stereo separation {a['sep'] * 100:+.0f}%")
        ),
        "Set stereo width on {n} inserts",
        _restore("mixer.set_stereo_sep", ("index",)),
    ),
    OpSpec(
        "mixer.plugin_param",
        PluginParamArgs,
        lambda a: (
            f"{_ins(a['index'])} slot {a['slot'] + 1} param {a['param']}"
            + (f" = {a['value']:g}" if a.get("value") is not None else "")
        ),
        "Set {n} plugin params",
        _plugin_inverse,
    ),
    # channels
    OpSpec("channels.list", NoArgs, lambda a: "List channels", "Read", write=False),
    OpSpec(
        "channels.set_name",
        ChannelNameArgs,
        lambda a: f"Name channel {a['index'] + 1} “{a['name']}”",
        "Rename {n} channels",
        _restore("channels.set_name", ("index",)),
    ),
    OpSpec(
        "channels.set_color",
        ChannelColorArgs,
        lambda a: f"Colour channel {a['index'] + 1} {_hex(a['color'])}",
        "Colour {n} channels",
        _restore("channels.set_color", ("index",)),
    ),
    OpSpec(
        "channels.set_volume",
        ChannelVolumeArgs,
        lambda a: f"Channel {a['index'] + 1} volume {a['value'] * 100:.0f}%",
        "Set {n} channel volumes",
        _restore("channels.set_volume", ("index",)),
    ),
    OpSpec(
        "channels.set_pan",
        ChannelPanArgs,
        lambda a: f"Channel {a['index'] + 1} pan {a['pan'] * 100:+.0f}%",
        "Pan {n} channels",
        _restore("channels.set_pan", ("index",)),
    ),
    OpSpec(
        "channels.route_to_mixer",
        ChannelRouteArgs,
        lambda a: f"Route channel {a['index'] + 1} → {_ins(a['mixer'])}",
        "Route {n} channels to the mixer",
        _restore("channels.route_to_mixer", ("index",)),
    ),
    OpSpec(
        "channels.select",
        ChannelArgs,
        lambda a: f"Select channel {a['index'] + 1}",
        "Select channel",
        _select_inverse("channels.select"),
    ),
    OpSpec(
        "channels.mute",
        ChannelOnArgs,
        lambda a: _onoff(a, "Mute", f"channel {a['index'] + 1}"),
        "Mute {n} channels",
        _restore("channels.mute", ("index",)),
    ),
    OpSpec(
        "channels.solo",
        ChannelOnArgs,
        lambda a: _onoff(a, "Solo", f"channel {a['index'] + 1}"),
        "Solo {n} channels",
        _restore("channels.solo", ("index",)),
    ),
    OpSpec(
        "channels.step_grid",
        StepGridArgs,
        lambda a: (
            f"Write {sum(a['bits'])} steps on channel {a['index'] + 1}"
            if a.get("bits") is not None
            else f"Read steps of channel {a['index'] + 1}"
        ),
        "Write {n} step grids",
        _grid_inverse,
    ),
    OpSpec(
        "channels.trigger_note",
        TriggerArgs,
        lambda a: f"Preview note {a['note']} on channel {a['index'] + 1}",
        "Preview notes",
        write=False,
    ),
    # patterns
    OpSpec("patterns.list", NoArgs, lambda a: "List patterns", "Read", write=False),
    OpSpec(
        "patterns.select",
        PatternArgs,
        lambda a: f"Select pattern {a['index']}",
        "Select pattern",
        _select_inverse("patterns.select"),
    ),
    OpSpec(
        "patterns.set_name",
        PatternNameArgs,
        lambda a: f"Name pattern {a['index']} “{a['name']}”",
        "Rename {n} patterns",
        _restore("patterns.set_name", ("index",)),
    ),
    OpSpec(
        "patterns.set_color",
        PatternColorArgs,
        lambda a: f"Colour pattern {a['index']} {_hex(a['color'])}",
        "Colour {n} patterns",
        _restore("patterns.set_color", ("index",)),
    ),
    OpSpec(
        "patterns.find_or_create_empty",
        NoArgs,
        lambda a: "Go to an empty pattern",
        "Empty pattern",
        _select_inverse("patterns.select"),
        undo_note="a pattern FL created stays (there's no API to delete patterns)",
    ),
    # playlist
    OpSpec(
        "playlist.set_name",
        PlaylistNameArgs,
        lambda a: f"Name playlist track {a['index']} “{a['name']}”",
        "Name {n} playlist tracks",
        _restore("playlist.set_name", ("index",)),
    ),
    OpSpec(
        "playlist.set_color",
        PlaylistColorArgs,
        lambda a: f"Colour playlist track {a['index']} {_hex(a['color'])}",
        "Colour {n} playlist tracks",
        _restore("playlist.set_color", ("index",)),
    ),
    OpSpec(
        "playlist.mute",
        PlaylistOnArgs,
        lambda a: _onoff(a, "Mute", f"playlist track {a['index']}"),
        "Mute {n} playlist tracks",
        _restore("playlist.mute", ("index",)),
    ),
    OpSpec(
        "playlist.solo",
        PlaylistOnArgs,
        lambda a: _onoff(a, "Solo", f"playlist track {a['index']}"),
        "Solo {n} playlist tracks",
        _restore("playlist.solo", ("index",)),
    ),
    OpSpec(
        "playlist.select",
        PlaylistArgs,
        lambda a: f"Select playlist track {a['index']}",
        "Select playlist track",
        write=False,
    ),
    # arrangement
    OpSpec(
        "arrangement.add_marker",
        MarkerArgs,
        lambda a: f"Marker “{a['name']}” at tick {a['ticks']}",
        "Add {n} markers",
        undo_note="markers can only be removed by FL's own undo (there's no delete API)",
    ),
    OpSpec(
        "arrangement.jump_to_marker",
        JumpMarkerArgs,
        lambda a: f"Jump to marker “{a.get('name') or a.get('ticks')}”",
        "Jump to marker",
        write=False,
    ),
    # ui
    OpSpec(
        "ui.show_window", WindowArgs, lambda a: f"Show {a['window']}", "Show window", write=False
    ),
    OpSpec("ui.focus", WindowArgs, lambda a: f"Focus {a['window']}", "Focus window", write=False),
    OpSpec("ui.set_hint", HintArgs, lambda a: f"Hint “{a['text']}”", "Hint", write=False),
    # general
    OpSpec(
        "general.save_undo", UndoNameArgs, lambda a: "Save undo point", "Undo point", write=False
    ),
    OpSpec("general.get_api_version", NoArgs, lambda a: "Read API version", "Read", write=False),
    OpSpec(
        "general.get_project_title", NoArgs, lambda a: "Read project title", "Read", write=False
    ),
    OpSpec(
        "general.safe_to_edit", NoArgs, lambda a: "Check FL is safe to edit", "Read", write=False
    ),
    OpSpec("general.undo", UndoArgs, lambda a: "FL undo", "FL undo", write=False),
    # plumbing
    OpSpec("project.snapshot", SnapshotArgs, lambda a: "Read project", "Read", write=False),
)

REGISTRY: dict[str, OpSpec] = {s.name: s for s in SPECS}
PLUMBING = frozenset({"hello", "plan.run"})  # handled by the bridge itself
# Studio ops the daemon calls directly (engine.raw): the live player's buffer and plugin
# windows. Not journaled, not in plans; the studio keeps its own undo.
LIVE_OPS = frozenset(
    {
        "live.prepare", "steps.write", "channels.show_editor", "mixer.peaks", "mixer.strips",
        "plugin.params", "plugin.set", "project.info", "project.save", "mixer.show_editor",
        "plugin.preset", "arrangement.loop", "channels.play_notes", "transport.metronome",
    }
)  # fmt: skip
LIVE_CALLS = frozenset(  # FL calls only those ops make
    {
        "channels.showCSForm", "mixer.getTrackPeaks", "plugins.getPluginName",
        "plugins.getParamValueString", "general.getChangedFlag", "transport.globalTransport",
        "arrangement.liveSelection", "arrangement.liveSelectionStart", "arrangement.selectionEnd",
        "arrangement.selectionStart", "mixer.focusEditor", "mixer.setTrackNumber",
        "plugins.nextPreset", "plugins.prevPreset",
    }
)  # fmt: skip


class UnknownOp(KeyError):
    pass


def spec(name: str) -> OpSpec:
    try:
        return REGISTRY[name]
    except KeyError:
        raise UnknownOp(name) from None


def step(name: str, /, **args: Any) -> Step:
    """Build a validated step: ``step("mixer.set_name", index=3, name="Drums")``."""
    return spec(name).validate(args)


def lane_a_ops() -> frozenset[str]:
    return frozenset(s.name for s in SPECS if s.capability.lane is Lane.A_LIVE)
