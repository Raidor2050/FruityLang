"""The rules of the road between FruityLang and FL Studio, as the code uses them.

The reasons are in docs/fl-rules.md. Every op FL's script knows has a row here (a test checks
that), and `daemon/engine.py` sends everything by it:

* `lane`: who goes first when several want FL at once. FL does one thing at a time.
* `newest`: only the last value matters. While one is on its way, a newer one replaces the one
  that waits, so a turning knob never builds up a queue.
"""

from __future__ import annotations

from enum import IntEnum


class Lane(IntEnum):
    SOUND = 0  # a key, play and stop: heard by a person who is waiting for it
    HANDS = 1  # a fader or knob being moved, a name being changed
    PAGE = 2  # what a screen needs to show itself
    WATCH = 3  # looking for changes made in FL, saving: whenever nobody else wants to


NEWEST_EVERY = 1 / 60  # seconds between two messages with moved knobs
MANY = 64  # calls in one message
PATIENCE = 0.8  # seconds after which even the last lane gets its turn

# How often FL is looked at when it doesn't say anything itself.
CALM, BUSY, SWEEP = 1.0, 0.4, 3.0
GATHER = 0.06  # FL says it changed: wait this long, changes come in bunches
APART = 0.2  # and look no more often than this while they keep coming

SOUND = frozenset(
    {
        "channels.trigger_note", "channels.play_notes", "transport.play", "transport.stop",
        "transport.set_position", "steps.write", "arrangement.loop",
    }
)  # fmt: skip
# These don't queue at all: they neither read nor depend on what the others do.
AT_ONCE = frozenset(
    {"channels.trigger_note", "channels.play_notes", "transport.play", "transport.stop"}
)
HANDS = frozenset(
    {
        "patterns.write", "mixer.slot",
        "plugin.set", "plugin.preset", "mixer.set_volume", "mixer.set_pan", "mixer.mute",
        "mixer.solo", "mixer.set_name", "mixer.set_color", "mixer.route", "mixer.arm",
        "mixer.set_stereo_sep", "mixer.plugin_param", "channels.set_name", "channels.set_color",
        "channels.set_volume", "channels.set_pan", "channels.route_to_mixer", "channels.select",
        "channels.mute", "channels.solo", "channels.step_grid", "playlist.mute", "playlist.solo",
        "playlist.set_name", "playlist.set_color", "playlist.select", "patterns.set_name",
        "patterns.set_color", "patterns.select", "transport.set_tempo", "transport.record",
        "transport.set_loop_mode", "transport.metronome", "live.prepare", "plan.run",
        "general.undo", "general.save_undo", "arrangement.add_marker",
        "arrangement.jump_to_marker", "patterns.find_or_create_empty",
    }
)  # fmt: skip
WATCH = frozenset({"project.look", "project.info", "project.save", "project.snapshot"})
PAGE = frozenset(
    {
        "hello", "transport.get_state", "channels.list", "channels.show_editor", "mixer.peaks",
        "mixer.strips", "mixer.show_editor", "plugin.params", "patterns.list", "ui.show_window",
        "ui.focus", "ui.set_hint", "general.get_api_version", "general.get_project_title",
        "general.safe_to_edit",
    }
)  # fmt: skip

LANE = {
    **dict.fromkeys(SOUND, Lane.SOUND),
    **dict.fromkeys(HANDS, Lane.HANDS),
    **dict.fromkeys(PAGE, Lane.PAGE),
    **dict.fromkeys(WATCH, Lane.WATCH),
}


def lane(op: str) -> Lane:
    return LANE.get(op, Lane.PAGE)
