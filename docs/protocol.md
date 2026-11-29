# FruityLang bridge protocol (v1)

The daemon and `device_FruityLang.py` talk over two virtual MIDI ports using SysEx.

| Port | Direction | In FL's MIDI Settings |
|---|---|---|
| **FruityLang Out** | daemon → FL | Input, Controller type **FruityLang**, port *N* |
| **FruityLang In** | FL → daemon | Output, same port *N* |

On Windows the ports come from loopMIDI (WinMM can't create virtual ports). On macOS and Linux the
daemon creates them as virtual ports if they don't already exist.

The codec lives in [`core/fruitylang/bridge/wire.py`](../core/fruitylang/bridge/wire.py). It's
py3.9-compatible and stdlib-only, and ships into FL as `fruity_wire.py`. `tools/sync_fl.py` keeps the
copy in step, and a test fails if they differ.

## Frame

```
F0 7D 46 4C <ver> <type> <reqId hi> <reqId lo> <chunk> <chunks> <payload…> F7
   │  └──┴─ "FL" magic
   └─ 0x7D: non-commercial / educational SysEx ID
```

| Field | Size | Meaning |
|---|---|---|
| `ver` | 1 | Protocol version, currently `1` |
| `type` | 1 | `01` request · `02` response · `03` event · `04` error · `05` ping (daemon→FL) / pong (FL→daemon) |
| `reqId` | 2 | 14-bit id (two 7-bit bytes). Events use `0`. Ids cycle 1…16383 |
| `chunk`, `chunks` | 1 + 1 | 0-based index and total count (1…127) |
| `payload` | ≤ 240 | A slice of the UTF-8 JSON message, **8-to-7 packed** |

**8-to-7 packing:** each group of up to 7 raw bytes becomes one header byte holding their high bits
(bit *i* = high bit of byte *i*), followed by the 7 bytes with bit 7 cleared. 210 raw bytes pack to
exactly 240, so a frame is at most 251 bytes and a message at most 127 × 210 = 26,670 bytes of JSON.

Each chunk is packed on its own. Receivers collect chunks per `(type, reqId)`. MIDI keeps order, so
a new chunk 0 for the same key throws away any stale partial.

A frame without our 4-byte header isn't ours. The device script leaves it unhandled, so FruityLang
can share FL with real controllers.

## Messages

| Type | Payload |
|---|---|
| request | `{"op": "transport.set_tempo", "args": {"bpm": 142}}` |
| response | `{"result": <any>}` |
| error | `{"code": "bad_args", "message": "'bpm' must be between 10 and 522"}` |
| event | `{"event": "state", "data": {…}}` · `{"event": "ready", "script": "0.1.0"}` · `{"event": "bye"}` |
| ping / pong | empty |

Error codes: `bad_request`, `bad_args`, `unknown_op`, `proto_mismatch`, `bad_frame`, `fl_error`
(an exception inside FL, reported as type and message).

## Handshake and versioning

1. On `OnInit` the script sends a `ready` event. This may be lost if FL hasn't linked the output port yet.
2. The daemon sends `hello` with `{"proto": 1, "client": "<version>"}`.
3. The script replies `{"script", "proto", "api", "fl", "ops": [...]}`, sets FL's hint bar to
   **"FruityLang connected"**, and starts pushing state.
4. The daemon refuses, without sending anything, any op that isn't in `ops`, or that the
   [capability table](fl-api-matrix.md) says the reported `api` can't run.

A `ready` or `bye` event, or a heartbeat that comes back after going stale, makes the next request
re-handshake first. That's how FL restarts and script reloads recover without restarting FruityLang.

## Timing

- **Timeout:** 2 s per request.
- **Retries:** read-only ops (`hello`, `transport.get_state`) are retried once. Writes are never
  re-sent, because FL may already have applied them. A timeout also reopens the MIDI ports.
- **Heartbeat:** a ping every 1 s. The link is *stale* after 3 missed pongs.
- **State push:** after `OnRefresh`, `OnDirtyMixerTrack`, `OnDirtyChannel`, `OnUpdateBeatIndicator`
  or `OnProjectLoad`, the script marks state dirty. `OnIdle` sends at most one `state` event per 50 ms
  (20 Hz).

## State event (`transport.get_state` returns the same shape)

```json
{"playing": false, "recording": false, "tempo": 140.0, "ticks": 6240, "ppq": 96,
 "loop": "song", "pattern": 1, "channel": 0,
 "counts": {"channels": 4, "mixer": 127, "patterns": 1}}
```

## Ops in script 0.1.0 (M1)

| Op | Args | Notes |
|---|---|---|
| `hello` | `proto`, `client` | Handshake |
| `transport.play` | none | No-op if already playing (`start()` toggles) |
| `transport.stop` | none | |
| `transport.record` | `on` (bool, default true) | Sets the state explicitly |
| `transport.set_tempo` | `bpm` 10–522 | REC event `REC_Tempo` = BPM × 1000 (there's no setter) |
| `transport.set_position` | `bar` ≥ 1, `beat` (1…`beats_per_bar`), `tick` (< PPQ), `beats_per_bar` (default 4), `song` (default true) | Switches to song mode first when `song` is true |
| `transport.set_loop_mode` | `mode`: `"song"` or `"pattern"` | |
| `transport.get_state` | none | See above |
| `ui.set_hint` | `text` ≤ 200 chars | |

The remaining v1 ops in the [matrix](fl-api-matrix.md) arrive in M2.
