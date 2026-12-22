# name=FruityLang
# url=https://fruitylang.invalid/setup
"""FruityLang bridge: lets the FruityLang app control FL Studio over SysEx.

Runs inside FL Studio's embedded Python (~3.9). Stdlib only. Commands come
in as SysEx frames (see fruity_wire.py / docs/protocol.md) and are looked up
in a fixed registry of handlers. Nothing is ever eval'd or exec'd.

Every op sets an absolute state (no toggles on the wire). Writes skip FL when
the value already matches, and return what they replaced as "before", which
the app uses to undo them. Plans arrive as one `plan.run` batch, run under a
single FL undo point.

Install: put this file and fruity_wire.py in
    Documents/Image-Line/FL Studio/Settings/Hardware/FruityLang/
then pick "FruityLang" as the Controller type in Options > MIDI Settings.
"""

import time

import arrangement
import channels
import device
import general
import midi
import mixer
import patterns
import playlist
import plugins
import transport
import ui

try:
    import fruity_wire as wire
except ImportError:
    wire = None

SCRIPT_VERSION = "0.13.0"
PUSH_INTERVAL = 0.05  # state events at most 20 Hz
CONNECTED_HINT = "FruityLang connected"
MAX_PLAN_STEPS = 128
VOLUME_STEPS = 24  # bisection iterations for dB targets
WINDOWS = {"mixer": 0, "channel_rack": 1, "playlist": 2, "piano_roll": 3, "browser": 4}


class OpError(Exception):
    def __init__(self, code: str, message: str) -> None:
        Exception.__init__(self, message)
        self.code = code
        self.message = message


_HANDLERS = {}
_reasm = wire.Reassembler() if wire else None
_box = None  # memory shared with the app, opened when it first writes there
_linked = False
_dirty = False
_last_push = 0.0
_loads = 1  # projects FL has finished loading since the script started
_rev = 1  # goes up when FL says something in the project changed
# what FL also reports, but the app has no use for: which insert is selected, which window is
# in front, the performance layout, lights, links to controllers
NOT_NEWS = 1 | 16 | 32 | 64 | 256 | 512


def op(name):
    def register(fn):
        _HANDLERS[name] = fn
        return fn

    return register


# ── argument helpers ──────────────────────────────────────────────────────


def _num(args, key, lo, hi, default=None):
    value = args.get(key, default)
    if value is None:
        raise OpError("bad_args", "missing '%s'" % key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise OpError("bad_args", "'%s' must be a number" % key)
    if value < lo or value > hi:
        raise OpError("bad_args", "'%s' must be between %s and %s" % (key, lo, hi))
    return value


def _int(args, key, lo, hi, default=None):
    value = _num(args, key, lo, hi, default)
    if int(value) != value:
        raise OpError("bad_args", "'%s' must be a whole number" % key)
    return int(value)


def _flag(args, key, default=None):
    value = args.get(key, default)
    if not isinstance(value, bool):
        raise OpError("bad_args", "'%s' must be true or false" % key)
    return value


def _text(args, key, limit=128):
    value = args.get(key)
    if not isinstance(value, str) or len(value) > limit:
        raise OpError("bad_args", "'%s' must be a string up to %d characters" % (key, limit))
    return value


def _color(args):
    return _int(args, "color", 0, 0xFFFFFF)


def _mixer_index(args, key="index"):
    return _int(args, key, 0, mixer.trackCount() - 1)


def _channel_index(args, key="index"):
    return _int(args, key, 0, channels.channelCount() - 1)


def _pattern_index(args, key="index"):
    return _int(args, key, 1, patterns.patternCount())


def _playlist_index(args, key="index"):
    return _int(args, key, 1, playlist.trackCount())


def _rgb(value):
    return int(value) & 0xFFFFFF  # FL may report alpha bits / a signed int


def _same(a, b, eps=1e-4):
    return abs(float(a) - float(b)) <= eps


# ── transport ─────────────────────────────────────────────────────────────


@op("hello")
def _hello(args):
    global _linked, _dirty
    proto = args.get("proto")
    if proto != wire.PROTOCOL_VERSION:
        raise OpError(
            "proto_mismatch",
            "app speaks protocol %s, script speaks %s" % (proto, wire.PROTOCOL_VERSION),
        )
    _linked = True
    _dirty = True
    ui.setHintMsg(LOOP_HINT if _loop_warned else CONNECTED_HINT)
    return {
        "box": 1,
        "script": SCRIPT_VERSION,
        "proto": wire.PROTOCOL_VERSION,
        "api": general.getVersion(),
        "fl": ui.getVersion(4),
        "ops": sorted(_HANDLERS),
    }


@op("transport.play")
def _play(args):
    before = bool(transport.isPlaying())
    if not before:
        transport.start()  # start() toggles play/pause
    return {"before": {"playing": before}}


@op("transport.stop")
def _stop(args):
    before = bool(transport.isPlaying())
    transport.stop()
    return {"before": {"playing": before}}


@op("transport.record")
def _record(args):
    on = _flag(args, "on", True)
    before = bool(transport.isRecording())
    if before != on:
        transport.record()  # toggles
    return {"before": {"on": before}}


@op("transport.set_tempo")
def _set_tempo(args):
    bpm = _num(args, "bpm", 10, 522)
    before = _tempo()
    if not _same(before, bpm, 0.0005):
        # No tempo setter in the API: drive the tempo REC event (stored as BPM * 1000).
        general.processRECEvent(
            midi.REC_Tempo, int(round(bpm * 1000)), midi.REC_Control | midi.REC_UpdateControl
        )
    return {"before": {"bpm": before}, "tempo": _tempo()}


@op("transport.set_position")
def _set_position(args):
    before = {
        "ticks": _position(),
        "mode": "song" if transport.getLoopMode() == 1 else "pattern",
    }
    if "ticks" in args:
        ticks = _int(args, "ticks", 0, 1 << 30)
    else:
        bar = _int(args, "bar", 1, 100000)
        beats_per_bar = _int(args, "beats_per_bar", 1, 32, 4)
        beat = _int(args, "beat", 1, beats_per_bar, 1)
        ppq = general.getRecPPQ()
        tick = _int(args, "tick", 0, ppq - 1, 0)
        ticks = ((bar - 1) * beats_per_bar + (beat - 1)) * ppq + tick
    mode = args.get("mode")
    if mode is None:
        mode = "song" if _flag(args, "song", True) else before["mode"]
    if mode not in ("song", "pattern"):
        raise OpError("bad_args", "'mode' must be 'song' or 'pattern'")
    if (transport.getLoopMode() == 1) != (mode == "song"):
        transport.setLoopMode()  # toggles; song-mode jumps need song mode first
    transport.setSongPos(ticks, midi.SONGLENGTH_ABSTICKS)
    return {"before": before, "ticks": ticks}


@op("transport.set_loop_mode")
def _set_loop_mode(args):
    mode = args.get("mode")
    if mode not in ("song", "pattern"):
        raise OpError("bad_args", "'mode' must be 'song' or 'pattern'")
    before = "song" if transport.getLoopMode() == 1 else "pattern"
    if before != mode:
        transport.setLoopMode()
    return {"before": {"mode": before}}


@op("transport.metronome")
def _metronome(args):
    """FL's own click, on or off. It can only be flipped, so look first."""
    want = _flag(args, "on")
    before = bool(general.getUseMetronome())
    if before != want:
        transport.globalTransport(midi.FPT_Metronome, 1)
    return {"before": {"on": before}, "on": want}


@op("transport.get_state")
def _get_state(args):
    """Where FL is. With `tracks`, their levels too, so both come in one message."""
    if args.get("tracks") is not None:
        return dict(_state(), peaks=_mixer_peaks(args))
    return _state()


# ── mixer ─────────────────────────────────────────────────────────────────


def _volume_to_db(index, target_db):
    """Find the fader value for a dB target by bisection, reading FL's own dB back."""
    lo, hi = 0.0, 1.0
    for _ in range(VOLUME_STEPS):
        mid = (lo + hi) / 2
        mixer.setTrackVolume(index, mid)
        if mixer.getTrackVolume(index, 1) < target_db:
            lo = mid
        else:
            hi = mid
    mixer.setTrackVolume(index, hi)
    return hi


@op("mixer.set_volume")
def _mixer_volume(args):
    i = _mixer_index(args)
    before = {"value": mixer.getTrackVolume(i), "db": _db(i)}
    if "value" in args:
        value = _num(args, "value", 0.0, 1.0)
        if not _same(before["value"], value):
            mixer.setTrackVolume(i, value)
    else:
        db = _num(args, "db", -200.0, 5.7)
        if not _same(before["db"], db, 0.05):
            _volume_to_db(i, db)
    return {"before": before, "db": _db(i)}


def _db(index):
    return max(mixer.getTrackVolume(index, 1), -200.0)  # silence reads as -inf


@op("mixer.set_pan")
def _mixer_pan(args):
    i = _mixer_index(args)
    pan = _num(args, "pan", -1.0, 1.0)
    before = mixer.getTrackPan(i)
    if not _same(before, pan):
        mixer.setTrackPan(i, pan)
    return {"before": {"pan": before}}


@op("mixer.mute")
def _mixer_mute(args):
    i = _mixer_index(args)
    on = _flag(args, "on", True)
    before = bool(mixer.isTrackMuted(i))
    if before != on:
        mixer.muteTrack(i, 1 if on else 0)
    return {"before": {"on": before}}


@op("mixer.solo")
def _mixer_solo(args):
    i = _mixer_index(args)
    on = _flag(args, "on", True)
    before = bool(mixer.isTrackSolo(i))
    if before != on:
        mixer.soloTrack(i, 1 if on else 0)
    return {"before": {"on": before}}


@op("mixer.set_name")
def _mixer_name(args):
    i = _mixer_index(args)
    name = _text(args, "name")
    before = mixer.getTrackName(i)
    if before != name:
        mixer.setTrackName(i, name)
    return {"before": {"name": before}}


@op("mixer.set_color")
def _mixer_color(args):
    i = _mixer_index(args)
    color = _color(args)
    before = _rgb(mixer.getTrackColor(i))
    if before != color:
        mixer.setTrackColor(i, color)
    return {"before": {"color": before}}


@op("mixer.route")
def _mixer_route(args):
    src = _mixer_index(args, "src")
    dst = _mixer_index(args, "dst")
    on = _flag(args, "on", True)
    if src == dst:
        raise OpError("bad_args", "a track can't route to itself")
    before = bool(mixer.getRouteSendActive(src, dst))
    if before != on:
        mixer.setRouteTo(src, dst, on)
        mixer.afterRoutingChanged()
    return {"before": {"on": before}}


@op("mixer.arm")
def _mixer_arm(args):
    i = _mixer_index(args)
    on = _flag(args, "on", True)
    before = bool(mixer.isTrackArmed(i))
    if before != on:
        mixer.armTrack(i)  # toggles
    return {"before": {"on": before}}


@op("mixer.set_stereo_sep")
def _mixer_sep(args):
    i = _mixer_index(args)
    sep = _num(args, "sep", -1.0, 1.0)  # -1 = mono (100% centred), 1 = 100% separated
    before = mixer.getTrackStereoSep(i)
    if not _same(before, sep):
        mixer.setTrackStereoSep(i, sep)
    return {"before": {"sep": before}}


@op("mixer.plugin_param")
def _plugin_param(args):
    i = _mixer_index(args)
    slot = _int(args, "slot", 0, 9)
    if not plugins.isValid(i, slot):
        raise OpError("bad_args", "no plugin in mixer track %d, slot %d" % (i, slot + 1))
    param = _int(args, "param", 0, plugins.getParamCount(i, slot) - 1)
    before = plugins.getParamValue(param, i, slot)
    out = {"name": plugins.getParamName(param, i, slot), "value": before}
    if "value" in args:
        value = _num(args, "value", 0.0, 1.0)
        if not _same(before, value):
            plugins.setParamValue(value, param, i, slot)
        out["before"] = {"value": before}
        out["value"] = plugins.getParamValue(param, i, slot)
    return out


# ── channels ──────────────────────────────────────────────────────────────


def _channel_info(i):
    return {
        "index": i,
        "name": channels.getChannelName(i),
        "color": _rgb(channels.getChannelColor(i)),
        "mixer": channels.getTargetFxTrack(i),
        "muted": bool(channels.isChannelMuted(i)),
        "volume": round(channels.getChannelVolume(i), 4),
    }


@op("channels.list")
def _channels_list(args):
    return [_channel_info(i) for i in range(channels.channelCount())]


@op("channels.set_name")
def _channel_name(args):
    i = _channel_index(args)
    name = _text(args, "name")
    before = channels.getChannelName(i)
    if before != name:
        channels.setChannelName(i, name)
    return {"before": {"name": before}}


@op("channels.set_color")
def _channel_color(args):
    i = _channel_index(args)
    color = _color(args)
    before = _rgb(channels.getChannelColor(i))
    if before != color:
        channels.setChannelColor(i, color)
    return {"before": {"color": before}}


@op("channels.set_volume")
def _channel_volume(args):
    i = _channel_index(args)
    value = _num(args, "value", 0.0, 1.0)
    before = channels.getChannelVolume(i)
    if not _same(before, value):
        channels.setChannelVolume(i, value)
    return {"before": {"value": before}}


@op("channels.set_pan")
def _channel_pan(args):
    i = _channel_index(args)
    pan = _num(args, "pan", -1.0, 1.0)
    before = channels.getChannelPan(i)
    if not _same(before, pan):
        channels.setChannelPan(i, pan)
    return {"before": {"pan": before}}


@op("channels.route_to_mixer")
def _channel_route(args):
    i = _channel_index(args)
    target = _int(args, "mixer", 0, mixer.trackCount() - 1)
    before = channels.getTargetFxTrack(i)
    if before != target:
        channels.setTargetFxTrack(i, target)
    return {"before": {"mixer": before}}


@op("channels.select")
def _channel_select(args):
    i = _channel_index(args)
    before = channels.selectedChannel()
    channels.selectOneChannel(i)
    return {"before": {"index": before}}


@op("channels.mute")
def _channel_mute(args):
    i = _channel_index(args)
    on = _flag(args, "on", True)
    before = bool(channels.isChannelMuted(i))
    if before != on:
        channels.muteChannel(i)  # toggles (the `value` arg is newer)
    return {"before": {"on": before}}


@op("channels.solo")
def _channel_solo(args):
    i = _channel_index(args)
    on = _flag(args, "on", True)
    before = bool(channels.isChannelSolo(i))
    if before != on:
        channels.soloChannel(i)  # toggles
    return {"before": {"on": before}}


@op("channels.step_grid")
def _step_grid(args):
    """Read (no `bits`) or write the step grid of the current pattern.

    `bits`: list of 0/1 per step. Optional `pitch` / `velocity`: lists of
    ints (None = leave). Returns the previous bits so the write can be undone.
    """
    i = _channel_index(args)
    length = _int(args, "length", 1, 512, 16)
    pattern = patterns.patternNumber()
    before = [1 if channels.getGridBit(i, s) else 0 for s in range(length)]
    bits = args.get("bits")
    if bits is None:
        return {"bits": before}
    if not isinstance(bits, list) or len(bits) > length:
        raise OpError("bad_args", "'bits' must be a list of up to 'length' 0/1 values")
    undo = {"bits": before}
    for key, param in (("pitch", 0), ("velocity", 1)):
        values = args.get(key)
        if values is None:
            continue
        if not isinstance(values, list):
            raise OpError("bad_args", "'%s' must be a list" % key)
        old = []
        for step, value in enumerate(values):
            if value is None:
                old.append(None)
                continue
            current = channels.getCurrentStepParam(i, step, param)
            old.append(current)
            if current != int(value):
                channels.setStepParameterByIndex(i, pattern, step, param, int(value))
        undo[key] = old
    for step, bit in enumerate(bits):
        if bool(bit) != bool(before[step]):
            channels.setGridBit(i, step, bool(bit))
    return {"before": undo}


@op("channels.trigger_note")
def _trigger_note(args):
    i = _channel_index(args)
    note = _int(args, "note", 0, 127)
    velocity = _int(args, "velocity", 0, 127, 100)
    channels.midiNoteOn(channels.getChannelIndex(i), note, velocity)
    return None


@op("channels.play_notes")
def _play_notes(args):
    """Several notes at the same moment: [[channel, note, velocity], ...]; velocity 0 lets go."""
    notes = args.get("notes")
    if not isinstance(notes, list) or len(notes) > 64:
        raise OpError("bad_args", "notes is a list of up to 64 [channel, note, velocity]")
    count = channels.channelCount()
    for i, note, velocity in notes:
        if 0 <= int(i) < count:
            at = channels.getChannelIndex(int(i))
            channels.midiNoteOn(at, max(0, min(127, int(note))), max(0, min(127, int(velocity))))
    return None


@op("channels.show_editor")
def _show_editor(args):
    i = _channel_index(args)
    channels.selectOneChannel(i)
    channels.showCSForm(i, 1)  # showEditor does nothing for a sampler
    return None


# ── studio (live player): not journaled, the app owns this pattern ─────────

LIVE_NAME = "FruityLang Live"


@op("live.prepare")
def _live_prepare(args):
    """Find or make the 'FruityLang Live' pattern, select it, pattern mode."""
    found = 0
    for n in range(1, patterns.patternCount() + 1):
        if patterns.getPatternName(n) == LIVE_NAME:
            found = n
            break
    if not found:
        patterns.findFirstNextEmptyPat(midi.FFNEP_FindFirst | midi.FFNEP_DontPromptName)
        found = patterns.patternNumber()
        patterns.setPatternName(found, LIVE_NAME)
    if patterns.patternNumber() != found:
        patterns.jumpToPattern(found)
    if transport.getLoopMode() != 0:
        transport.setLoopMode()
    return {"pattern": found}


@op("steps.write")
def _steps_write(args):
    """rows: [{index, bits, vel?, pitch?}] written from step `start` in the current pattern."""
    start = _int(args, "start", 0, 511, 0)
    rows = args.get("rows")
    if not isinstance(rows, list):
        raise OpError("bad_args", "'rows' must be a list")
    pattern = patterns.patternNumber()
    count = channels.channelCount()
    for row in rows:
        i = int(row.get("index", -1))
        if i < 0 or i >= count:
            continue
        vel = row.get("vel") or []
        pitch = row.get("pitch") or []
        for k, bit in enumerate(row.get("bits") or []):
            step = start + k
            on = bool(bit)
            if bool(channels.getGridBit(i, step)) != on:
                channels.setGridBit(i, step, on)
            if on and k < len(vel) and vel[k] is not None:
                channels.setStepParameterByIndex(i, pattern, step, 1, int(vel[k]))
            if on and k < len(pitch) and pitch[k] is not None:
                if channels.getCurrentStepParam(i, step, 0) != int(pitch[k]):
                    channels.setStepParameterByIndex(i, pattern, step, 0, int(pitch[k]))
    return None


@op("mixer.peaks")
def _mixer_peaks(args):
    """Live level (0..1+, louder side) of each insert in `tracks`."""
    tracks = args.get("tracks")
    if not isinstance(tracks, list) or len(tracks) > 64:
        raise OpError("bad_args", "'tracks' must be a list of up to 64 inserts")
    count = mixer.trackCount()
    out = []
    for t in tracks:
        t = int(t)
        if t < 0 or t >= count:
            out.append(0.0)
        else:
            out.append(round(max(mixer.getTrackPeaks(t, 0), mixer.getTrackPeaks(t, 1)), 3))
    return out


# ── plugins ───────────────────────────────────────────────────────────────


@op("mixer.strips")
def _mixer_strips(args):
    """Every insert worth showing up to `count`: levels, name, and the plugin in each slot."""
    count = min(_int(args, "count", 1, 127, 16), mixer.trackCount() - 1)
    out = []
    for i in range(count):
        effects = {}
        for slot in range(10):
            if plugins.isValid(i, slot):
                effects[str(slot)] = plugins.getPluginName(i, slot)
        out.append(
            {
                "index": i,
                "name": mixer.getTrackName(i),
                "color": _rgb(mixer.getTrackColor(i)),
                "volume": round(mixer.getTrackVolume(i), 4),
                "pan": round(mixer.getTrackPan(i), 3),
                "muted": bool(mixer.isTrackMuted(i)),
                "solo": bool(mixer.isTrackSolo(i)),
                "effects": effects,
            }
        )
    return out


def _plugin_at(args):
    """(index, slot): a mixer insert's slot, or with slot -1 a channel's own plugin."""
    slot = _int(args, "slot", -1, 9, -1)
    i = _channel_index(args) if slot < 0 else _mixer_index(args)
    if not plugins.isValid(i, slot):
        raise OpError("bad_args", "there's no plugin there")
    return i, slot


def _plain(text):
    """Text that can be sent: a plugin may hand out bytes that are no text at all."""
    return text.encode("utf-8", "ignore").decode("utf-8").replace("\0", "")


@op("plugin.params")
def _plugin_params(args):
    """Named controls of a plugin, `limit` from `start`, filtered by `find`."""
    i, slot = _plugin_at(args)
    find = _text(args, "find").lower() if args.get("find") else ""
    start = _int(args, "start", 0, 1 << 20, 0)
    limit = _int(args, "limit", 1, 64, 32)
    count = plugins.getParamCount(i, slot)
    # What a knob of FL's own plugins says is never asked: some of Sytrus's have no text, and
    # asking for one ends this script for good. FruityLang knows those. Every VST has 4240.
    texts = count >= 4000
    out, n = [], start
    stop = min(count, start + 600)  # a VST reports 4240 slots: look through a few at a time
    while n < stop and len(out) < limit:
        name = plugins.getParamName(n, i, slot)
        if name and find in name.lower() and not name.startswith("MIDI CC"):
            value = plugins.getParamValue(n, i, slot)
            value = round(value, 4) if 0.0 <= value <= 1.0 else 0.0  # Sytrus has some that aren't
            shown = ""
            if texts:
                try:
                    shown = str(plugins.getParamValueString(n, i, slot))
                except Exception:
                    pass
            out.append({"param": n, "name": _plain(name), "value": value, "text": _plain(shown)})
        n += 1
    more = n if n < count else None
    return {"plugin": plugins.getPluginName(i, slot), "count": count, "params": out, "more": more}


@op("plugin.set")
def _plugin_set(args):
    """Turn one control of any plugin: `value` 0..1."""
    i, slot = _plugin_at(args)
    param = _int(args, "param", 0, plugins.getParamCount(i, slot) - 1)
    value = _num(args, "value", 0.0, 1.0)
    before = plugins.getParamValue(param, i, slot)
    if not _same(before, value):
        plugins.setParamValue(value, param, i, slot)
    return {"before": {"value": before}, "value": plugins.getParamValue(param, i, slot)}


@op("mixer.slot")
def _mixer_slot(args):
    """How much of an effect is mixed in, and whether it's on."""
    i, slot = _plugin_at(args)
    at = mixer.getTrackPluginId(i, slot)
    how = midi.REC_UpdateValue | midi.REC_UpdateControl | midi.REC_SetChanged
    if args.get("mix") is not None:
        mix = max(0.0, min(1.0, float(args["mix"])))
        general.processRECEvent(at + midi.REC_Plug_MixLevel, int(round(mix * 12800)), how)
    if args.get("on") is not None:
        general.processRECEvent(at + midi.REC_Plug_Mute, 1 if args["on"] else 0, how)
    return {
        "mix": general.processRECEvent(at + midi.REC_Plug_MixLevel, 0, midi.REC_GetValue),
        "on": general.processRECEvent(at + midi.REC_Plug_Mute, 0, midi.REC_GetValue),
    }


@op("mixer.show_editor")
def _show_effect(args):
    """Open an effect's window, or bring it to the front."""
    i, slot = _plugin_at(args)
    if slot < 0:
        raise OpError("bad_args", "'slot' must be 0 or more")
    mixer.setTrackNumber(i, 0)
    mixer.focusEditor(i, slot)
    return {"plugin": plugins.getPluginName(i, slot)}


@op("plugin.preset")
def _plugin_preset(args):
    """The next preset of a plugin, or the one before (`by` -1)."""
    i, slot = _plugin_at(args)
    if _int(args, "by", -1, 1, 1) < 0:
        plugins.prevPreset(i, slot)
    else:
        plugins.nextPreset(i, slot)
    return None


@op("arrangement.loop")
def _loop_range(args):
    """Loop song ticks `start` to `end` in the playlist; without them, loop all of it."""
    start = _int(args, "start", 0, 1 << 30, 0)
    end = _int(args, "end", 0, 1 << 30, 0)
    arrangement.liveSelection(start, False)
    arrangement.liveSelection(max(start, end), True)
    return {
        "start": arrangement.selectionStart(),
        "end": arrangement.selectionEnd(),
        "live": arrangement.liveSelectionStart(),
    }


@op("project.info")
def _project_info(args):
    return {"title": ui.getProgTitle(), "changed": general.getChangedFlag(), "loads": _loads}


@op("project.look")
def _project_look(args):
    """Is there anything new? A few words when nothing changed since `seen`, else everything the
    app keeps in step."""
    out = {
        "rev": _rev,
        "title": ui.getProgTitle(),
        "changed": general.getChangedFlag(),
        "loads": _loads,
        "playing": bool(transport.isPlaying()),
        "loop": "song" if transport.getLoopMode() == 1 else "pattern",
        "tempo": _tempo(),
    }
    if _int(args, "seen", 0, 1 << 30, 0) != _rev:
        n = min(_int(args, "playlist", 0, 500, 16), playlist.trackCount())
        out["channels"] = _channels_list({})
        out["strips"] = _mixer_strips(args)
        out["patterns"] = _patterns_list({})
        out["playlist"] = [
            {"index": i, "name": playlist.getTrackName(i)} for i in range(1, n + 1)
        ]
    return out


@op("project.save")
def _project_save(args):
    """FL's own Save. The app only sends this for a project that already has a file."""
    transport.globalTransport(midi.FPT_Save, 1)
    return {"saved": True}


# ── patterns ──────────────────────────────────────────────────────────────


@op("patterns.write")
def _patterns_write(args):
    """The steps of the pattern FL is on, which has to be `index`, as they should be. `rows`:
    [{index, vel, pitch}], a velocity (0: no step) and a note for every step."""
    n = _pattern_index(args)
    rows = args.get("rows")
    if not isinstance(rows, list):
        raise OpError("bad_args", "'rows' must be a list")
    if patterns.patternNumber() != n:  # never into another pattern
        raise OpError("refused", "FL is on another pattern than %d" % n)
    for row in rows:
        i = _channel_index(row)
        vel, pitch = (row.get("vel") or [])[:512], row.get("pitch") or []
        for step, v in enumerate(vel):
            if bool(channels.getGridBit(i, step)) != (v > 0):
                channels.setGridBit(i, step, v > 0)
            if v > 0:
                note = int(pitch[step]) if step < len(pitch) else 60
                for what, value in ((1, int(v)), (0, note)):
                    if channels.getCurrentStepParam(i, step, what) != value:
                        channels.setStepParameterByIndex(i, n, step, what, value)
        if any(bool(channels.getGridBit(i, k)) != (v > 0) for k, v in enumerate(vel)):
            raise OpError("refused", "FL didn't take the steps of channel %d" % (i + 1))
    return None


@op("patterns.list")
def _patterns_list(args):
    return [
        {
            "index": n,
            "name": patterns.getPatternName(n),
            "color": _rgb(patterns.getPatternColor(n)),
            "length": patterns.getPatternLength(n),
        }
        for n in range(1, patterns.patternCount() + 1)
    ]


@op("patterns.select")
def _pattern_select(args):
    # jumping past the end creates patterns; `back`: it's where FL was, an empty one maybe
    n = _int(args, "index", 1, 999) if args.get("back") else _pattern_index(args)
    before = patterns.patternNumber()
    if before != n:
        patterns.jumpToPattern(n)
    return {"before": {"index": before}}


@op("patterns.set_name")
def _pattern_name(args):
    n = _pattern_index(args)
    name = _text(args, "name")
    before = patterns.getPatternName(n)
    if before != name:
        patterns.setPatternName(n, name)
    return {"before": {"name": before}}


@op("patterns.set_color")
def _pattern_color(args):
    n = _pattern_index(args)
    color = _color(args)
    before = _rgb(patterns.getPatternColor(n))
    if before != color:
        patterns.setPatternColor(n, color)
    return {"before": {"color": before}}


@op("patterns.find_or_create_empty")
def _pattern_empty(args):
    before = patterns.patternNumber()
    patterns.findFirstNextEmptyPat(midi.FFNEP_FindFirst | midi.FFNEP_DontPromptName)
    return {"before": {"index": before}, "index": patterns.patternNumber()}


# ── playlist ──────────────────────────────────────────────────────────────


@op("playlist.set_name")
def _playlist_name(args):
    i = _playlist_index(args)
    name = _text(args, "name")
    before = playlist.getTrackName(i)
    if before != name:
        playlist.setTrackName(i, name)
    return {"before": {"name": before}}


@op("playlist.set_color")
def _playlist_color(args):
    i = _playlist_index(args)
    color = _color(args)
    before = _rgb(playlist.getTrackColor(i))
    if before != color:
        playlist.setTrackColor(i, color)
    return {"before": {"color": before}}


@op("playlist.mute")
def _playlist_mute(args):
    i = _playlist_index(args)
    on = _flag(args, "on", True)
    before = bool(playlist.isTrackMuted(i))
    if before != on:
        playlist.muteTrack(i)  # toggles (`value` only since API 30)
    return {"before": {"on": before}}


@op("playlist.solo")
def _playlist_solo(args):
    i = _playlist_index(args)
    on = _flag(args, "on", True)
    before = bool(playlist.isTrackSolo(i))
    if before != on:
        playlist.soloTrack(i)  # toggles
    return {"before": {"on": before}}


@op("playlist.select")
def _playlist_select(args):
    i = _playlist_index(args)
    playlist.selectTrack(i)
    return None


# ── arrangement ───────────────────────────────────────────────────────────


@op("arrangement.add_marker")
def _add_marker(args):
    ticks = _int(args, "ticks", 0, 1 << 30)
    name = _text(args, "name", 64)
    arrangement.addAutoTimeMarker(ticks, name)
    return {"ticks": ticks}  # no marker delete exists: only FL's undo removes it


@op("arrangement.jump_to_marker")
def _jump_to_marker(args):
    if "ticks" in args:  # a marker FruityLang made: the app knows where it is
        ticks = _int(args, "ticks", 0, 1 << 30)
        transport.setSongPos(ticks, midi.SONGLENGTH_ABSTICKS)
        return {"ticks": ticks}
    name = _text(args, "name", 64)
    # No marker-time getter: find the marker's absolute index by name, then step to it
    # from the song start with relative jumps (markers are indexed in time order).
    for index in range(999):
        found = arrangement.getMarkerName(index)
        if found == "":
            break
        if found.lower() == name.lower():
            transport.setSongPos(0, midi.SONGLENGTH_ABSTICKS)
            for _ in range(index + 1):
                arrangement.jumpToMarker(1, False)
            return {"ticks": _position()}
    raise OpError("bad_args", "no marker named '%s'" % name)


# ── ui ────────────────────────────────────────────────────────────────────


def _window(args):
    name = args.get("window")
    if name not in WINDOWS:
        raise OpError("bad_args", "'window' must be one of %s" % ", ".join(sorted(WINDOWS)))
    return WINDOWS[name]


@op("ui.show_window")
def _show_window(args):
    ui.showWindow(_window(args))
    return None


@op("ui.focus")
def _focus(args):
    ui.setFocused(_window(args))
    return None


@op("ui.set_hint")
def _set_hint(args):
    ui.setHintMsg(_text(args, "text", 200))
    return None


# ── general ───────────────────────────────────────────────────────────────


@op("general.save_undo")
def _save_undo(args):
    general.saveUndo(_text(args, "name", 128), midi.UF_None)
    return _undo_state()


@op("general.get_api_version")
def _api_version(args):
    return {"api": general.getVersion(), "fl": ui.getVersion(4)}


@op("general.get_project_title")
def _project_title(args):
    # No title getter: FL's window title reads "<project> - FL Studio 21" (or just
    # "FL Studio 21" for an unsaved project).
    title = ui.getProgTitle()
    for sep in (" - FL Studio", " – FL Studio"):
        if sep in title:
            return {"title": title.split(sep)[0].strip(), "raw": title}
    return {"title": "", "raw": title}


@op("general.safe_to_edit")
def _safe_to_edit(args):
    return {"safe": bool(general.safeToEdit())}


@op("general.undo")
def _undo(args):
    """FL's own undo, guarded: refuse if the undo history moved since our plan."""
    steps = _int(args, "steps", 1, 64)
    expect = _int(args, "expect_count", 0, 1 << 30)
    now = _undo_state()
    if now["count"] != expect or now["last"] != 0:
        raise OpError("undo_moved", "FL's undo history changed since that plan")
    for _ in range(steps):
        general.undoUp()
    return _undo_state()


def _undo_state():
    return {"count": general.getUndoHistoryCount(), "last": general.getUndoHistoryLast()}


# ── plans and snapshots ───────────────────────────────────────────────────


@op("plan.run")
def _plan_run(args):
    """Run steps in order under one undo point; stop at the first failure."""
    steps = args.get("steps")
    if not isinstance(steps, list) or len(steps) > MAX_PLAN_STEPS:
        raise OpError("bad_args", "'steps' must be a list of up to %d ops" % MAX_PLAN_STEPS)
    undo_before = _undo_state()
    if args.get("undo_name"):
        general.saveUndo(_text(args, "undo_name", 128), midi.UF_None)
    results = []
    failed = None
    started = time.time()
    for index, step in enumerate(steps):
        name = step.get("op") if isinstance(step, dict) else None
        handler = _HANDLERS.get(name) if isinstance(name, str) else None
        if handler is None or name in ("plan.run", "hello"):
            failed = {"index": index, "code": "unknown_op", "message": str(name)}
            break
        step_args = step.get("args") or {}
        if not isinstance(step_args, dict):
            failed = {"index": index, "code": "bad_args", "message": "'args' must be an object"}
            break
        try:
            results.append(handler(step_args))
        except OpError as e:
            failed = {"index": index, "code": e.code, "message": e.message}
            break
        except Exception as e:  # report, don't crash the batch
            failed = {
                "index": index,
                "code": "fl_error",
                "message": "%s: %s" % (type(e).__name__, e),
            }
            break
    return {
        "results": results,
        "failed": failed,
        "undo": {"before": undo_before, "after": _undo_state()},
        "ms": int((time.time() - started) * 1000),
    }


@op("project.snapshot")
def _snapshot(args):
    """Everything the compiler needs to bind a plan to this project."""
    mixer_n = min(_int(args, "mixer", 0, 127, 32), mixer.trackCount())
    playlist_n = min(_int(args, "playlist", 0, 500, 16), playlist.trackCount())
    return {
        "state": _state(),
        "channels": [_channel_info(i) for i in range(channels.channelCount())],
        "mixer": [
            {"index": i, "name": mixer.getTrackName(i), "color": _rgb(mixer.getTrackColor(i))}
            for i in range(mixer_n)
        ],
        "playlist": [
            {"index": i, "name": playlist.getTrackName(i)} for i in range(1, playlist_n + 1)
        ],
        "patterns": _patterns_list({}),
        "undo": _undo_state(),
    }


def _position():
    """Playhead in absolute ticks.

    In song mode, transport.getSongPos() is relative to the song's length, so it reads 0
    in an empty song (seen in FL 21.2, API 30). arrangement.currentTime() doesn't.
    """
    if transport.getLoopMode() == 1:
        return arrangement.currentTime(False)
    return transport.getSongPos(midi.SONGLENGTH_ABSTICKS)


def _tempo():
    value = mixer.getCurrentTempo()
    # FL's tempo range is 10-522 BPM, so anything >= 1000 is milli-BPM.
    return value / 1000.0 if value >= 1000 else float(value)


def _state():
    return {
        "rev": _rev,
        "playing": bool(transport.isPlaying()),
        "recording": bool(transport.isRecording()),
        "metronome": bool(general.getUseMetronome()),
        "tempo": _tempo(),
        "ticks": _position(),
        "ppq": general.getRecPPQ(),
        "loop": "song" if transport.getLoopMode() == 1 else "pattern",
        "pattern": patterns.patternNumber(),
        "channel": channels.selectedChannel(),
        "counts": {
            "channels": channels.channelCount(),
            "mixer": mixer.trackCount(),
            "patterns": patterns.patternCount(),
            "playlist": playlist.trackCount(),
        },
    }


# ── plumbing ──────────────────────────────────────────────────────────────


def _send(msg_type, req_id, payload=None):
    for frame in wire.encode(msg_type, req_id, payload):
        device.midiOutSysex(frame)


def _run(payload):
    """Run a request: (message type, what to answer)."""
    if not isinstance(payload, dict) or not isinstance(payload.get("op"), str):
        return wire.T_ERROR, {"code": "bad_request", "message": "expected {op, args}"}
    handler = _HANDLERS.get(payload["op"])
    if handler is None:
        return wire.T_ERROR, {"code": "unknown_op", "message": payload["op"]}
    args = payload.get("args") or {}
    if not isinstance(args, dict):
        return wire.T_ERROR, {"code": "bad_args", "message": "'args' must be an object"}
    try:
        return wire.T_RESPONSE, {"result": handler(args)}
    except OpError as e:
        return wire.T_ERROR, {"code": e.code, "message": e.message}
    except Exception as e:  # never let one bad op take the script down
        return wire.T_ERROR, {"code": "fl_error", "message": "%s: %s" % (type(e).__name__, e)}


# ── FL callbacks ──────────────────────────────────────────────────────────


def OnInit():
    if wire is None:
        ui.setHintMsg("FruityLang: fruity_wire.py is missing. Run `fruity setup` again.")
        return
    try:
        _send(wire.T_EVENT, 0, {"event": "ready", "script": SCRIPT_VERSION})
    except Exception:
        pass  # output port not linked yet; the app's handshake will find us


def OnDeInit():
    if wire is None or not _linked:
        return
    try:
        _send(wire.T_EVENT, 0, {"event": "bye"})
    except Exception:
        pass


def OnSysEx(event):
    data = event.sysex
    if wire is None or data is None or not wire.is_ours(data):
        return  # someone else's controller: leave it alone
    event.handled = True
    if data[4] == wire.TO_APP:
        _loop_detected()
        return
    try:
        message = _reasm.feed(bytes(data))
    except Exception as e:
        _send(wire.T_ERROR, 0, {"code": "bad_frame", "message": str(e)})
        return
    if message is not None:
        _answer(message)


def OnMidiIn(event):
    """One short message per request; the request itself is in shared memory (fruity_wire.py)."""
    global _box
    if wire is None or event.status != wire.TO_FL:
        return  # someone else's controller: leave it alone
    event.handled = True
    slot, low = event.data1, event.data2
    if slot == wire.PING_SLOT:
        _signal(slot, low)
        return
    try:
        if _box is None:
            _box = wire.Box()
        message = _box.take(wire.TO_FL, slot, low)
    except Exception as e:
        _send(wire.T_ERROR, 0, {"code": "bad_frame", "message": str(e)})
        return
    if message is None:
        return  # withdrawn: the app stopped waiting while FL was busy
    _, req_id, payload = message
    kind, answer = _run(payload)
    try:
        fits = _box.put(wire.TO_APP, slot, kind, req_id, answer)
    except Exception as e:  # an answer that can't be written down is still an answer
        kind, answer = wire.T_ERROR, {"code": "fl_error", "message": type(e).__name__}
        fits = _box.put(wire.TO_APP, slot, kind, req_id, answer)
    if fits:
        _signal(slot, low)
    else:
        _send(kind, req_id, answer)


def _signal(slot, low):
    device.midiOutSysex(wire.done(slot, low))


def _answer(message):
    version, msg_type, req_id, payload = message
    if msg_type in wire.FROM_FL:
        _loop_detected()  # our own output came back in: a MIDI routing loop
        return
    if msg_type == wire.T_PING:
        _send(wire.T_PONG, req_id)
        return
    if version != wire.PROTOCOL_VERSION:
        _send(
            wire.T_ERROR,
            req_id,
            {"code": "proto_mismatch", "message": "frame version %d" % version},
        )
        return
    if msg_type == wire.T_REQUEST:
        kind, answer = _run(payload)
        _send(kind, req_id, answer)


_loop_warned = False
LOOP_HINT = (
    "FruityLang: FL sends to its own input. In MIDI Settings > Output, set "
    "'FruityLang Out' to its own unused port (e.g. 199), or close FL and run `fruity setup`."
)


def _loop_detected():
    global _loop_warned
    _loop_warned = True
    ui.setHintMsg(LOOP_HINT)  # every echo: the handshake mustn't hide it


def OnIdle():
    global _dirty, _last_push
    if not _linked or not _dirty:
        return
    now = time.time()
    if now - _last_push < PUSH_INTERVAL:
        return
    _dirty = False
    _last_push = now
    try:
        _send(wire.T_EVENT, 0, {"event": "state", "data": _state()})
    except Exception:
        pass


def _mark_dirty(news=False):
    global _dirty, _rev
    _dirty = True
    if news:
        _rev += 1


def OnRefresh(flags):
    _mark_dirty(bool(flags & ~NOT_NEWS))


def OnDirtyMixerTrack(index):
    _mark_dirty(True)


def OnDirtyChannel(index, flag=0):  # stubs document one arg; tolerate a second
    _mark_dirty(True)


def OnProjectLoad(status):
    global _loads
    if status >= 100:  # finished (100) or finished with errors (101)
        _loads += 1
    _mark_dirty(True)


def OnUpdateBeatIndicator(value):
    _mark_dirty()
