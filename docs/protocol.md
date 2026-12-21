# FruityLang bridge protocol (v1)

The daemon (`fruityd`) and `device_FruityLang.py` talk over two virtual MIDI ports using SysEx.
The CLI and the Deck talk only to the daemon, over HTTP on 127.0.0.1 (see the end of this page).

| Port | Direction | In FL's MIDI Settings |
|---|---|---|
| **FruityLang Out** | daemon → FL | Input, Controller type **FruityLang**, port *N* |
| **FruityLang In** | FL → daemon | Output, same port *N* |

On Windows the ports come from loopMIDI (WinMM can't create virtual ports). On macOS and Linux the
daemon creates them as virtual ports if they don't already exist.

The codec lives in [`core/fruitylang/bridge/wire.py`](../core/fruitylang/bridge/wire.py). It's
py3.9-compatible and stdlib-only, and ships into FL as `fruity_wire.py`. `tools/sync_fl.py` keeps the
copy in step, and a test fails if they differ.


## The box (script 0.8.0 and later, Windows)

Requests and answers are JSON in named shared memory: 16 slots each way, 64 KB per slot. One short
MIDI message, `AE slot n`, tells FL that a request is in a slot; `F0 7D 46 4C 7E slot n F7` tells the
app that the answer is. `n` is the low 7 bits of the request's id, and slot `7F` is a ping. A request
that timed out is withdrawn, so FL never runs it late.

FL doesn't get SysEx this way, on purpose. FL hands SysEx buffers back to Windows from its main
thread. If another SysEx arrives while the script is sending something, the driver's thread waits for
the script, the script for the main thread, and the main thread for the driver: FL stands still for
good. The frames below are still used for events, for scripts from before 0.8.0 and where there is no
named shared memory.

## Frame

```
F0 7D 46 4C <ver> <type> <reqId hi> <reqId lo> <chunk> <chunks> <payload…> F7
   │  └──┴─ "FL" magic
   └─ 0x7D: non-commercial / educational SysEx ID
```

| Field | Size | Meaning |
|---|---|---|
| `ver` | 1 | Protocol version, currently `1` |
| `type` | 1 | `01` request · `02` response · `03` event · `04` error · `05` ping (daemon→FL) · `06` pong (FL→daemon; scripts before 0.2.1 answered with `05`) |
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
(an exception inside FL, reported as type and message), `undo_moved` (see `general.undo`).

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
- **Order and frequency:** see [the rules](fl-rules.md).
- **Changes in FL:** the script counts them in `rev`, which is in every `state` event. `project.look`
  with `seen` set to the last `rev` answers in a few words when nothing changed, otherwise with the
  channels, inserts, patterns and playlist tracks. `transport.get_state` with `tracks` also brings
  those inserts' levels (`peaks`).
- **Heartbeat:** a ping every 1 s, unless FL answered something in that second. The link is *stale* after 3 missed pongs.
- **Pacing:** the daemon leaves at least 4 ms between frames it sends. FL 21.2 freezes on
  back-to-back multi-frame requests (decision D20).
- **Loops:** the script ignores frame types only FL sends (`02 03 04 06`). If they arrive, FL's
  output is routed back into its own input, and the hint bar says which port to fix (D21).
- **State push:** after `OnRefresh`, `OnDirtyMixerTrack`, `OnDirtyChannel`, `OnUpdateBeatIndicator`
  or `OnProjectLoad`, the script marks state dirty. `OnIdle` sends at most one `state` event per 50 ms
  (20 Hz).

## State event (`transport.get_state` returns the same shape)

```json
{"playing": false, "recording": false, "tempo": 140.0, "ticks": 6240, "ppq": 96,
 "loop": "song", "pattern": 1, "channel": 0,
 "counts": {"channels": 4, "mixer": 127, "patterns": 1, "playlist": 500}}
```

## Ops in script 0.2.0 (M2)

Every op sets an **absolute** state; there are no toggles on the wire. FL's toggling setters are
handled inside the script by reading first (decision D2). Every write:

- **skips FL** when the value already matches, so repeating an op is harmless;
- **returns `{"before": {...}}`**, the value it replaced, which the app turns into the undo step
  (decision D13).

The full list, with argument models, is `fruity ops` (from
[`ops/registry.py`](../core/fruitylang/ops/registry.py)). A test keeps the registry, the script's
handlers and the [capability table](fl-api-matrix.md) identical.

| Group | Ops |
|---|---|
| transport | `play`, `stop`, `record {on}`, `set_tempo {bpm}`, `set_position {bar, beat, tick, beats_per_bar \| ticks, song \| mode}`, `set_loop_mode {mode}`, `get_state` |
| mixer | `set_volume {index, db \| value}`, `set_pan {index, pan}`, `mute`/`solo`/`arm {index, on}`, `set_name`, `set_color`, `route {src, dst, on}`, `set_stereo_sep {index, sep}`, `plugin_param {index, slot, param, value?}` |
| channels | `list`, `set_name`, `set_color`, `set_volume`, `set_pan`, `route_to_mixer {index, mixer}`, `select`, `mute`, `solo`, `step_grid {index, length, bits?, pitch?, velocity?}`, `trigger_note {index, note, velocity}` |
| patterns | `list`, `select`, `set_name`, `set_color`, `find_or_create_empty` |
| playlist | `set_name`, `set_color`, `mute`, `solo`, `select` |
| arrangement | `add_marker {ticks, name}`, `jump_to_marker {name \| ticks}` |
| ui | `show_window {window}`, `focus {window}`, `set_hint {text}` |
| general | `save_undo {name}`, `get_api_version`, `get_project_title`, `safe_to_edit`, `undo {steps, expect_count}` |
| project | `snapshot {mixer, playlist}`: channels, mixer and playlist names, patterns, undo position |
| plan | `run {steps, undo_name?}`: see below |

Indexes: channels are 0-based group indexes (as the API uses them); mixer 0 is Master; patterns
and playlist tracks are 1-based. Colours are `0xRRGGBB` integers, following `utils.RGBToColor`.
The stubs disagree about this; manual test 2.4 settles it.

### `plan.run`

```json
{"op": "plan.run", "args": {"undo_name": "FruityLang: Night Drive",
  "steps": [{"op": "transport.set_tempo", "args": {"bpm": 140}}, …]}}
```

Runs up to 128 steps in order, inside one FL callback, after one `general.saveUndo(undo_name)`.
It stops at the first failing step and replies:

```json
{"results": [ … one per step that ran … ],
 "failed": null | {"index": 3, "code": "bad_args", "message": "…"},
 "undo": {"before": {"count": 12, "last": 0}, "after": {"count": 13, "last": 0}},
 "ms": 4}
```

The app sends at most 64 steps per batch (decision D10). Only the first batch saves an undo point.
If a step fails, the app reverts the steps that already ran, using their `before` values.

### `general.undo`

`{"steps": n, "expect_count": c}` calls `general.undoUp()` *n* times, but only if FL's undo history
still has *c* entries and sits at the newest one. Otherwise it fails with `undo_moved`, so it never
undoes something the user did in FL afterwards (decision D14).

## CLI ↔ daemon

`fruityd` listens on 127.0.0.1 at a random free port and writes its address card to
`~/FruityLang/run/daemon.json` (`daemon-fake.json` for `--fake`): `port`, `token`, `pid`,
`version`. The CLI starts the daemon when the card is missing or the daemon doesn't answer.

- `POST /rpc` with header `X-Fruity-Token` and body `{"method": "...", "params": {...}}` returns
  `{"ok": true, "result": {...}}` or `{"ok": false, "error": {"code", "message", "hint"}}`.
  Methods: `ping`, `status`, `probe`, `snapshot`, `op`, `run`, `check`, `undo`, `history`, `ops`,
  `shutdown`.
- `WS /ws?token=…` streams the bridge's events (`state`, `ready`, `bye`) for the Deck.
