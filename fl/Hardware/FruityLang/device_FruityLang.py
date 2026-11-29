# name=FruityLang
# url=https://fruitylang.invalid/setup
"""FruityLang bridge: lets the FruityLang app control FL Studio over SysEx.

Runs inside FL Studio's embedded Python (~3.9). Stdlib only. Commands come
in as SysEx frames (see fruity_wire.py / docs/protocol.md) and are looked up
in a fixed registry of handlers. Nothing is ever eval'd or exec'd.

Install: put this file and fruity_wire.py in
    Documents/Image-Line/FL Studio/Settings/Hardware/FruityLang/
then pick "FruityLang" as the Controller type in Options > MIDI Settings.
"""

from __future__ import annotations

import time

import channels
import device
import general
import midi
import mixer
import patterns
import transport
import ui

try:
    import fruity_wire as wire
except ImportError:
    wire = None

SCRIPT_VERSION = "0.1.0"
PUSH_INTERVAL = 0.05  # state events at most 20 Hz
CONNECTED_HINT = "FruityLang connected"


class OpError(Exception):
    def __init__(self, code: str, message: str) -> None:
        Exception.__init__(self, message)
        self.code = code
        self.message = message


_HANDLERS = {}
_reasm = wire.Reassembler() if wire else None
_linked = False
_dirty = False
_last_push = 0.0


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


def _flag(args, key, default):
    value = args.get(key, default)
    if not isinstance(value, bool):
        raise OpError("bad_args", "'%s' must be true or false" % key)
    return value


# ── handlers ──────────────────────────────────────────────────────────────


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
    ui.setHintMsg(CONNECTED_HINT)
    return {
        "script": SCRIPT_VERSION,
        "proto": wire.PROTOCOL_VERSION,
        "api": general.getVersion(),
        "fl": ui.getVersion(4),
        "ops": sorted(_HANDLERS),
    }


@op("transport.play")
def _play(args):
    if not transport.isPlaying():
        transport.start()  # start() toggles play/pause
    return None


@op("transport.stop")
def _stop(args):
    transport.stop()
    return None


@op("transport.record")
def _record(args):
    on = _flag(args, "on", True)
    if bool(transport.isRecording()) != on:
        transport.record()  # toggles
    return None


@op("transport.set_tempo")
def _set_tempo(args):
    bpm = _num(args, "bpm", 10, 522)
    # No tempo setter in the API: drive the tempo REC event (stored as BPM * 1000).
    general.processRECEvent(
        midi.REC_Tempo, int(round(bpm * 1000)), midi.REC_Control | midi.REC_UpdateControl
    )
    return {"tempo": _tempo()}


@op("transport.set_position")
def _set_position(args):
    bar = _int(args, "bar", 1, 100000)
    beats_per_bar = _int(args, "beats_per_bar", 1, 32, 4)
    beat = _int(args, "beat", 1, beats_per_bar, 1)
    ppq = general.getRecPPQ()
    tick = _int(args, "tick", 0, ppq - 1, 0)
    if _flag(args, "song", True) and transport.getLoopMode() == 0:
        transport.setLoopMode()  # toggles pattern -> song
    ticks = ((bar - 1) * beats_per_bar + (beat - 1)) * ppq + tick
    transport.setSongPos(ticks, midi.SONGLENGTH_ABSTICKS)
    return {"ticks": ticks}


@op("transport.set_loop_mode")
def _set_loop_mode(args):
    mode = args.get("mode")
    if mode not in ("song", "pattern"):
        raise OpError("bad_args", "'mode' must be 'song' or 'pattern'")
    if (transport.getLoopMode() == 1) != (mode == "song"):
        transport.setLoopMode()
    return None


@op("transport.get_state")
def _get_state(args):
    return _state()


@op("ui.set_hint")
def _set_hint(args):
    text = args.get("text")
    if not isinstance(text, str) or len(text) > 200:
        raise OpError("bad_args", "'text' must be a string up to 200 characters")
    ui.setHintMsg(text)
    return None


def _tempo():
    value = mixer.getCurrentTempo()
    # FL's tempo range is 10-522 BPM, so anything >= 1000 is milli-BPM.
    return value / 1000.0 if value >= 1000 else float(value)


def _state():
    return {
        "playing": bool(transport.isPlaying()),
        "recording": bool(transport.isRecording()),
        "tempo": _tempo(),
        "ticks": transport.getSongPos(midi.SONGLENGTH_ABSTICKS),
        "ppq": general.getRecPPQ(),
        "loop": "song" if transport.getLoopMode() == 1 else "pattern",
        "pattern": patterns.patternNumber(),
        "channel": channels.selectedChannel(),
        "counts": {
            "channels": channels.channelCount(),
            "mixer": mixer.trackCount(),
            "patterns": patterns.patternCount(),
        },
    }


# ── plumbing ──────────────────────────────────────────────────────────────


def _send(msg_type, req_id, payload=None):
    for frame in wire.encode(msg_type, req_id, payload):
        device.midiOutSysex(frame)


def _dispatch(req_id, payload):
    if not isinstance(payload, dict) or not isinstance(payload.get("op"), str):
        _send(wire.T_ERROR, req_id, {"code": "bad_request", "message": "expected {op, args}"})
        return
    handler = _HANDLERS.get(payload["op"])
    if handler is None:
        _send(wire.T_ERROR, req_id, {"code": "unknown_op", "message": payload["op"]})
        return
    args = payload.get("args") or {}
    if not isinstance(args, dict):
        _send(wire.T_ERROR, req_id, {"code": "bad_args", "message": "'args' must be an object"})
        return
    try:
        result = handler(args)
    except OpError as e:
        _send(wire.T_ERROR, req_id, {"code": e.code, "message": e.message})
        return
    except Exception as e:  # never let one bad op take the script down
        _send(wire.T_ERROR, req_id, {"code": "fl_error", "message": "%s: %s" % (type(e).__name__, e)})
        return
    _send(wire.T_RESPONSE, req_id, {"result": result})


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
    try:
        message = _reasm.feed(bytes(data))
    except Exception as e:
        _send(wire.T_ERROR, 0, {"code": "bad_frame", "message": str(e)})
        return
    if message is None:
        return  # waiting for more chunks
    version, msg_type, req_id, payload = message
    if msg_type == wire.T_PING:
        _send(wire.T_PING, req_id)
        return
    if version != wire.PROTOCOL_VERSION:
        _send(wire.T_ERROR, req_id, {"code": "proto_mismatch", "message": "frame version %d" % version})
        return
    if msg_type == wire.T_REQUEST:
        _dispatch(req_id, payload)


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


def _mark_dirty():
    global _dirty
    _dirty = True


def OnRefresh(flags):
    _mark_dirty()


def OnDirtyMixerTrack(index):
    _mark_dirty()


def OnDirtyChannel(index, flag=0):  # stubs document one arg; tolerate a second
    _mark_dirty()


def OnProjectLoad(status):
    _mark_dirty()


def OnUpdateBeatIndicator(value):
    _mark_dirty()
