"""FL Studio capability table: the single source of truth for which v1 ops
FruityLang can run natively, at which MIDI scripting API version, and what we
do when FL can't.

Every FL function named here was checked against ``fl-studio-api-stubs``
(see ``STUBS_VERSION``). ``tests/test_capabilities.py`` re-checks each one
against the installed stubs package on every test run, so this table cannot
drift into naming functions that don't exist.

``docs/fl-api-matrix.md`` is generated from this module::

    uv run python -m fruitylang.ops.capabilities > ../docs/fl-api-matrix.md
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from enum import StrEnum

STUBS_VERSION = "37.0.1"
"""The ``fl-studio-api-stubs`` release this table was verified against."""


class Lane(StrEnum):
    A_LIVE = "A"  # device script over the SysEx bridge
    B_INJECT = "B"  # piano roll script reads request.json
    C_DRAG = "C"  # native OS file drag into FL
    D_SCAFFOLD = "D"  # PyFLP, experimental


class Status(StrEnum):
    NATIVE = "native"  # a direct FL function does the job
    FALLBACK = "fallback"  # no direct function; a documented workaround does
    UNSUPPORTED = "unsupported"  # nothing in the API; another lane handles it


@dataclass(frozen=True)
class FlCall:
    """One FL API function an op relies on.

    ``since`` is the API version the stubs give for the function itself.
    ``needs`` is higher when we rely on a parameter added later.
    """

    func: str  # "module.function", as in the stubs
    since: int
    needs: int | None = None

    @property
    def required(self) -> int:
        return self.needs if self.needs is not None else self.since


@dataclass(frozen=True)
class OpCapability:
    op: str  # "group.name"
    lane: Lane
    status: Status
    calls: tuple[FlCall, ...]
    how: str  # the strategy, one or two sentences
    upgrade: tuple[FlCall, ...] = field(default=())  # better path on newer APIs

    @property
    def min_api(self) -> int:
        return max((c.required for c in self.calls), default=1)

    def available(self, api_version: int) -> bool:
        return self.status is not Status.UNSUPPORTED and api_version >= self.min_api


def _c(func: str, since: int, needs: int | None = None) -> FlCall:
    return FlCall(func, since, needs)


COLOR_NOTE = (
    "The stubs disagree: setters say 0x--BBGGRR, but `utils.RGBToColor` builds 0xRRGGBB. "
    "We follow `utils`; manual test 2.4 checks it."
)

A, B, C = Lane.A_LIVE, Lane.B_INJECT, Lane.C_DRAG
N, F, U = Status.NATIVE, Status.FALLBACK, Status.UNSUPPORTED

# Ops that set an explicit on/off state use "read, then toggle if different",
# because several setters only gained a `value` parameter in later API
# versions, while the readers exist since v1.

CAPABILITIES: tuple[OpCapability, ...] = (
    # ── transport ────────────────────────────────────────────────────────
    OpCapability(
        "transport.play",
        A,
        N,
        (_c("transport.isPlaying", 1), _c("transport.start", 1)),
        "`start()` toggles play/pause, so only call it when `isPlaying()` is false.",
    ),
    OpCapability("transport.stop", A, N, (_c("transport.stop", 1),), "Direct call."),
    OpCapability(
        "transport.record",
        A,
        N,
        (_c("transport.isRecording", 1), _c("transport.record", 1)),
        "`record()` toggles; read `isRecording()` first.",
    ),
    OpCapability(
        "transport.set_position",
        A,
        N,
        (
            _c("general.getRecPPQ", 8),
            _c("arrangement.currentTime", 1),
            _c("transport.getSongPos", 1, needs=4),
            _c("transport.getLoopMode", 1),
            _c("transport.setLoopMode", 1),
            _c("transport.setSongPos", 1, needs=4),
        ),
        "Convert bar/beat/tick to absolute ticks with `getRecPPQ()` and the time "
        "signature, then `setSongPos(ticks, SONGLENGTH_ABSTICKS)` (mode arg since v4). "
        "Sets the pattern position when in pattern mode, so song-mode jumps switch loop mode first.",
    ),
    OpCapability(
        "transport.set_loop_mode",
        A,
        N,
        (_c("transport.getLoopMode", 1), _c("transport.setLoopMode", 1)),
        "`setLoopMode()` toggles pattern/song; read `getLoopMode()` first.",
    ),
    OpCapability(
        "transport.set_tempo",
        A,
        F,
        (_c("general.processRECEvent", 7), _c("mixer.getCurrentTempo", 1)),
        "No tempo setter in stubs 37.0.1. Send REC event `midi.REC_Tempo` with value "
        "`bpm * 1000` and flags `REC_Control | REC_UpdateControl`. Image-Line's manual lists "
        "a native tempo setter at a later API version (38); add it as an upgrade only after "
        "it appears in the stubs.",
    ),
    OpCapability(
        "transport.get_state",
        A,
        N,
        (
            _c("transport.isPlaying", 1),
            _c("transport.isRecording", 1),
            _c("general.getUseMetronome", 1),
            _c("transport.getSongPos", 1, needs=4),
            _c("arrangement.currentTime", 1),
            _c("transport.getLoopMode", 1),
            _c("mixer.getCurrentTempo", 1),
            _c("patterns.patternNumber", 1),
            _c("channels.selectedChannel", 5),
        ),
        "Read-only snapshot; also used for the throttled state push. In song mode the "
        "position comes from `arrangement.currentTime`: `getSongPos` is relative to song "
        "length and reads 0 in an empty song (seen in FL 21.2).",
    ),
    # ── mixer ────────────────────────────────────────────────────────────
    OpCapability(
        "mixer.set_volume",
        A,
        N,
        (_c("mixer.setTrackVolume", 1), _c("mixer.getTrackVolume", 1)),
        "The setter takes 0.0-1.0 (0.8 = 0 dB) and FL's curve is undocumented. Solve for "
        "the target dB by bisection, reading back with `getTrackVolume(i, mode=1)` (dB).",
    ),
    OpCapability(
        "mixer.set_pan",
        A,
        N,
        (
            _c("mixer.getTrackPan", 1),
            _c("mixer.setTrackPan", 1),
        ),
        "Pan is -1.0 to 1.0.",
    ),
    OpCapability(
        "mixer.mute",
        A,
        N,
        (_c("mixer.isTrackMuted", 2), _c("mixer.muteTrack", 2)),
        "`muteTrack(i, value)` sets state explicitly; read first so it can be undone.",
    ),
    OpCapability(
        "mixer.solo",
        A,
        N,
        (_c("mixer.isTrackSolo", 1), _c("mixer.soloTrack", 1)),
        "`soloTrack(i, value)`; read `isTrackSolo()` first so it can be undone.",
    ),
    OpCapability(
        "mixer.set_name",
        A,
        N,
        (
            _c("mixer.getTrackName", 1),
            _c("mixer.setTrackName", 1),
        ),
        "Direct call.",
    ),
    OpCapability(
        "mixer.set_color",
        A,
        N,
        (_c("mixer.getTrackColor", 1), _c("mixer.setTrackColor", 1)),
        COLOR_NOTE,
    ),
    OpCapability(
        "mixer.route",
        A,
        N,
        (
            _c("mixer.getRouteSendActive", 1),
            _c("mixer.setRouteTo", 1),
            _c("mixer.afterRoutingChanged", 1),
        ),
        "Bulk `setRouteTo(..., updateUI=False)`, then one `afterRoutingChanged()`.",
        upgrade=(_c("mixer.setRouteToLevel", 36),),
    ),
    OpCapability(
        "mixer.arm",
        A,
        N,
        (_c("mixer.isTrackArmed", 1), _c("mixer.armTrack", 1)),
        "`armTrack()` toggles; read `isTrackArmed()` first.",
    ),
    OpCapability(
        "mixer.set_stereo_sep",
        A,
        N,
        (_c("mixer.getTrackStereoSep", 12), _c("mixer.setTrackStereoSep", 12)),
        "-1.0 = 100% centred (mono), 1.0 = 100% separated. Used for `mono` / `pan wide`.",
    ),
    OpCapability(
        "mixer.plugin_param",
        A,
        N,
        (
            _c("plugins.isValid", 8),
            _c("plugins.getParamCount", 8),
            _c("plugins.getParamName", 8),
            _c("plugins.getParamValue", 8),
            _c("plugins.setParamValue", 8),
        ),
        "Mixer effects use `slotIndex`; values are 0.0-1.0. Only already-loaded plugins.",
    ),
    # ── channels ─────────────────────────────────────────────────────────
    OpCapability(
        "channels.list",
        A,
        N,
        (
            _c("channels.channelCount", 1),
            _c("channels.getChannelName", 1),
            _c("channels.getChannelColor", 1),
            _c("channels.getTargetFxTrack", 1),
        ),
        "Uses group-relative indexes (the API default), matching what the user sees.",
    ),
    OpCapability(
        "channels.set_name",
        A,
        N,
        (
            _c("channels.getChannelName", 1),
            _c("channels.setChannelName", 1),
        ),
        "Direct call.",
    ),
    OpCapability(
        "channels.set_color",
        A,
        N,
        (
            _c("channels.getChannelColor", 1),
            _c("channels.setChannelColor", 1),
        ),
        COLOR_NOTE,
    ),
    OpCapability(
        "channels.set_volume",
        A,
        N,
        (_c("channels.getChannelVolume", 1), _c("channels.setChannelVolume", 1)),
        "Normalised 0.0-1.0; default is `midi.ChannelDefaultVolume`.",
    ),
    OpCapability(
        "channels.set_pan",
        A,
        N,
        (
            _c("channels.getChannelPan", 1),
            _c("channels.setChannelPan", 1),
        ),
        "-1.0 to 1.0.",
    ),
    OpCapability(
        "channels.route_to_mixer",
        A,
        N,
        (
            _c("channels.getTargetFxTrack", 1),
            _c("channels.setTargetFxTrack", 1),
        ),
        "Direct call.",
    ),
    OpCapability(
        "channels.select",
        A,
        N,
        (_c("channels.selectedChannel", 5), _c("channels.selectOneChannel", 8)),
        "Selects exactly one channel.",
    ),
    OpCapability(
        "channels.mute",
        A,
        N,
        (_c("channels.isChannelMuted", 1), _c("channels.muteChannel", 1)),
        "Read, then toggle if different (portable across API versions).",
    ),
    OpCapability(
        "channels.solo",
        A,
        N,
        (_c("channels.isChannelSolo", 1), _c("channels.soloChannel", 1)),
        "`soloChannel()` only toggles; read `isChannelSolo()` first.",
    ),
    OpCapability(
        "channels.step_grid",
        A,
        N,
        (
            _c("channels.getGridBit", 1),
            _c("channels.setGridBit", 1),
            _c("channels.getCurrentStepParam", 1),
            _c("channels.setStepParameterByIndex", 1),
            _c("patterns.patternNumber", 1),
        ),
        "Bits via `setGridBit`; per-step pitch (param 0) and velocity (param 1) via "
        "`setStepParameterByIndex(ch, patNum, step, param, value)` (patNum 1-indexed).",
    ),
    OpCapability(
        "channels.trigger_note",
        A,
        N,
        (_c("channels.getChannelIndex", 1), _c("channels.midiNoteOn", 1)),
        "`midiNoteOn` takes a global index; convert with `getChannelIndex`. Velocity 0 = note off.",
    ),
    # ── patterns ─────────────────────────────────────────────────────────
    OpCapability(
        "patterns.list",
        A,
        N,
        (
            _c("patterns.patternCount", 1),
            _c("patterns.getPatternName", 1),
            _c("patterns.getPatternColor", 1),
            _c("patterns.getPatternLength", 1),
        ),
        "Read-only.",
    ),
    OpCapability(
        "patterns.select",
        A,
        N,
        (
            _c("patterns.patternCount", 1),
            _c("patterns.patternNumber", 1),
            _c("patterns.jumpToPattern", 1),
        ),
        "Jumping to a non-existent index creates it, so the handler validates the index.",
    ),
    OpCapability(
        "patterns.set_name",
        A,
        N,
        (
            _c("patterns.getPatternName", 1),
            _c("patterns.setPatternName", 1),
        ),
        "Direct call.",
    ),
    OpCapability(
        "patterns.set_color",
        A,
        N,
        (
            _c("patterns.getPatternColor", 1),
            _c("patterns.setPatternColor", 1),
        ),
        COLOR_NOTE,
    ),
    OpCapability(
        "patterns.set_length",
        A,
        U,
        (),
        "No length setter exists (only `getPatternLength`). Pattern length follows its "
        "content; Lane B writes notes that span the wanted bars.",
    ),
    OpCapability(
        "patterns.find_or_create_empty",
        A,
        N,
        (_c("patterns.patternNumber", 1), _c("patterns.findFirstNextEmptyPat", 1)),
        "`findFirstNextEmptyPat(FFNEP_FindFirst | FFNEP_DontPromptName)` selects the first "
        "empty pattern, creating one if needed. Real-FL behaviour is checked in the manual test plan.",
        upgrade=(_c("patterns.isPatternDefault", 23),),
    ),
    # ── playlist ─────────────────────────────────────────────────────────
    OpCapability(
        "playlist.set_name",
        A,
        N,
        (
            _c("playlist.trackCount", 1),
            _c("playlist.getTrackName", 1),
            _c("playlist.setTrackName", 1),
        ),
        "Direct call.",
    ),
    OpCapability(
        "playlist.set_color",
        A,
        N,
        (
            _c("playlist.getTrackColor", 1),
            _c("playlist.setTrackColor", 1),
        ),
        COLOR_NOTE,
    ),
    OpCapability(
        "playlist.mute",
        A,
        N,
        (_c("playlist.isTrackMuted", 1), _c("playlist.muteTrack", 1)),
        "`value` param only since v30, so read then toggle.",
    ),
    OpCapability(
        "playlist.solo",
        A,
        N,
        (_c("playlist.isTrackSolo", 1), _c("playlist.soloTrack", 1)),
        "Read then toggle; `inGroup` only since v30.",
    ),
    OpCapability("playlist.select", A, N, (_c("playlist.selectTrack", 12),), "Direct call."),
    OpCapability(
        "playlist.clips",
        C,
        U,
        (),
        "No API to place, move or list clips. Generated parts become drag-out tiles (Lane C).",
    ),
    # ── arrangement ──────────────────────────────────────────────────────
    OpCapability(
        "arrangement.add_marker",
        A,
        N,
        (_c("arrangement.addAutoTimeMarker", 1),),
        "`addAutoTimeMarker(abs_ticks, name)`.",
    ),
    OpCapability(
        "arrangement.jump_to_marker",
        A,
        F,
        (
            _c("transport.setSongPos", 1, needs=4),
            _c("transport.getSongPos", 1, needs=4),
            _c("arrangement.getMarkerName", 1),
            _c("arrangement.jumpToMarker", 1),
        ),
        "No marker-time getter, and `jumpToMarker` is relative only. For markers FruityLang "
        "created, the journal holds the tick, so we `setSongPos(ticks)`. Otherwise find its "
        "absolute index with `getMarkerName(i)`, go to 0 and step `jumpToMarker(+1)`.",
    ),
    # ── ui ───────────────────────────────────────────────────────────────
    OpCapability(
        "ui.show_window",
        A,
        N,
        (_c("ui.showWindow", 1),),
        "widMixer 0, widChannelRack 1, widPlaylist 2, widPianoRoll 3, widBrowser 4.",
    ),
    OpCapability(
        "ui.focus",
        A,
        N,
        (_c("ui.setFocused", 2),),
        "Focuses inside FL; doesn't raise the OS window.",
    ),
    OpCapability("ui.set_hint", A, N, (_c("ui.setHintMsg", 1),), "Direct call."),
    # ── general ──────────────────────────────────────────────────────────
    OpCapability(
        "general.save_undo",
        A,
        N,
        (_c("general.saveUndo", 1),),
        "`saveUndo(name, flags)` with UF_* flags, once per plan.",
    ),
    OpCapability(
        "general.get_api_version",
        A,
        N,
        (_c("general.getVersion", 1), _c("ui.getVersion", 1, needs=7)),
        "`general.getVersion()` is the API version; `ui.getVersion(4)` the FL version.",
    ),
    OpCapability(
        "general.get_project_title",
        A,
        F,
        (_c("ui.getProgTitle", 1),),
        "No project-title getter in stubs 37.0.1 (the manual lists one at a later version). "
        "Parse the FL window title from `ui.getProgTitle()`.",
    ),
    OpCapability(
        "general.safe_to_edit",
        A,
        N,
        (_c("general.safeToEdit", 29),),
        "Optional pre-check before edits; skipped below v29.",
    ),
    OpCapability(
        "general.undo",
        A,
        N,
        (
            _c("general.getUndoHistoryCount", 1),
            _c("general.getUndoHistoryLast", 1),
            _c("general.undoUp", 1),
        ),
        "FL's own undo, guarded: refused unless the undo history count and position are "
        "still what they were right after the plan, so the user's later edits are safe.",
    ),
    # ── bridge plumbing ──────────────────────────────────────────────────
    OpCapability(
        "plan.run",
        A,
        N,
        (
            _c("general.saveUndo", 1),
            _c("general.getUndoHistoryCount", 1),
            _c("general.getUndoHistoryLast", 1),
        ),
        "Runs up to 128 steps in one callback under one undo point and stops at the first "
        "failure. Each write returns the value it replaced (decisions D10, D13).",
    ),
    OpCapability(
        "project.snapshot",
        A,
        N,
        (
            _c("channels.channelCount", 1),
            _c("channels.getChannelName", 1),
            _c("channels.getChannelColor", 1),
            _c("channels.getTargetFxTrack", 1),
            _c("mixer.trackCount", 1),
            _c("mixer.getTrackName", 1),
            _c("mixer.getTrackColor", 1),
            _c("playlist.trackCount", 1),
            _c("playlist.getTrackName", 1),
            _c("patterns.patternCount", 1),
            _c("patterns.getPatternName", 1),
            _c("general.getUndoHistoryCount", 1),
        ),
        "Channel, mixer and playlist names, patterns and the undo position: what the DSL "
        "compiler binds a plan against (decision D12).",
    ),
    OpCapability(
        "bridge.send_sysex",
        A,
        N,
        (_c("device.midiOutSysex", 1),),
        "Every response and event goes out through this.",
    ),
    # ── Lane B: piano roll script (separate scripting API) ───────────────
    OpCapability(
        "pianoroll.write_notes",
        B,
        N,
        (),
        "`flpianoroll.score.addNote(Note)`, `score.clearNotes()`, `score.PPQ`. Only runs "
        "from the piano roll Scripts menu; not part of the MIDI API version numbering.",
    ),
)

BY_OP: dict[str, OpCapability] = {c.op: c for c in CAPABILITIES}

PIANO_ROLL_FUNCS: tuple[str, ...] = (
    "flpianoroll.score.addNote",
    "flpianoroll.score.clearNotes",
    "flpianoroll.score.PPQ",
    "flpianoroll.Note",
)

CALLBACKS: tuple[tuple[str, int], ...] = (
    ("OnInit", 1),
    ("OnDeInit", 1),
    ("OnSysEx", 1),
    ("OnIdle", 1),
    ("OnRefresh", 1),
    ("OnDirtyMixerTrack", 1),
    ("OnDirtyChannel", 16),
    ("OnUpdateBeatIndicator", 1),
    ("OnProjectLoad", 16),
)
"""Device-script callbacks the bridge uses, with their API version.

Below v16, channel changes are picked up from ``OnRefresh`` flags instead of
``OnDirtyChannel``, and project reloads are spotted by the handshake re-running.
"""


def to_markdown() -> str:
    mark = {Status.NATIVE: "✓", Status.FALLBACK: "⚠ fallback", Status.UNSUPPORTED: "✗"}
    out = [
        "# FL Studio API matrix",
        "",
        "<!-- Generated by `python -m fruitylang.ops.capabilities`. Edit capabilities.py, not this file. -->",
        "",
        f"Checked against **fl-studio-api-stubs {STUBS_VERSION}**. `tests/test_capabilities.py` "
        "checks again on every run that each function exists and that its version tag matches.",
        "",
        "**Legend:** ✓ native function · ⚠ fallback (documented workaround) · ✗ not in the API "
        "(another lane handles it). **Min API** is the MIDI scripting API version "
        "(`general.getVersion()`), not the FL Studio version. The bridge reports it at "
        "handshake, and ops above it are greyed out.",
        "",
        "## FL Studio 21 and API versions",
        "",
        "The stubs and the Image-Line manual tag functions by API version, but neither maps "
        "FL Studio releases to API numbers. FruityLang doesn't assume a mapping: it reads "
        "`general.getVersion()` at runtime. Every v1 op needs **API ≤ 12** (only the optional "
        "`safe_to_edit` pre-check needs 29), so all FL 21 builds should be covered. The real value on FL 21.2.x is the first thing "
        "`docs/manual-test-plan.md` records.",
        "",
        "## Ops",
        "",
        "| Op | Lane | Status | Min API | FL functions | Strategy |",
        "|---|---|---|---|---|---|",
    ]
    for c in CAPABILITIES:
        funcs = (
            ", ".join(
                f"`{x.func}` v{x.since}" + (f" (needs v{x.needs})" if x.needs else "")
                for x in c.calls
            )
            or "n/a"
        )
        if c.upgrade:
            funcs += "<br>upgrade: " + ", ".join(f"`{x.func}` v{x.since}" for x in c.upgrade)
        min_api = "n/a" if c.status is Status.UNSUPPORTED or not c.calls else str(c.min_api)
        out.append(
            f"| `{c.op}` | {c.lane.value} | {mark[c.status]} | {min_api} | {funcs} | {c.how.replace('|', chr(92) + '|')} |"
        )
    out += [
        "",
        "## Device-script callbacks",
        "",
        "| Callback | Since API |",
        "|---|---|",
        *[f"| `{name}` | {v} |" for name, v in CALLBACKS],
        "",
        "Below v16 the bridge falls back to `OnRefresh` flags for channel changes, and the "
        "handshake re-runs when the project reloads.",
        "",
        "## Piano roll scripting (Lane B)",
        "",
        "Checked in the stubs: " + ", ".join(f"`{f}`" for f in PIANO_ROLL_FUNCS) + ". "
        "Piano roll scripts have their own API and aren't covered by `general.getVersion()`. "
        "The manual test plan confirms they work on FL 21.2.",
        "",
        "## Known gaps and what we do instead",
        "",
        "- **Tempo:** no setter in the stubs; we send REC event `REC_Tempo` (= BPM * 1000).",
        "- **Pattern length:** no setter; the length follows the notes we write.",
        "- **Playlist clips:** can't be placed, moved or listed, so parts are drag-out tiles (Lane C).",
        "- **Plugins:** can't be loaded; we only control params of plugins already loaded.",
        "- **Samples into channels:** no API; samples are drag-out tiles (Lane C).",
        "- **Marker positions:** not readable; the journal records the ticks of markers we add.",
        "- **Project title:** no getter in the stubs; we parse `ui.getProgTitle()`.",
        "- **FL interpreter:** FL embeds a stripped-down Python (≈3.9) and the docs don't say "
        "which stdlib modules ship. The device script vendors a tiny JSON codec and uses "
        "`json` only if it imports.",
        "",
    ]
    return "\n".join(out)


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    sys.stdout.write(to_markdown())
