# Decisions

Changes to the decided stack (PROMPT.md §10), and other non-obvious calls, each with a reason.

## D1 · The capability table is code; the matrix doc is generated (M0)
`core/fruitylang/ops/capabilities.py` is the source of truth, and `docs/fl-api-matrix.md` is
generated from it. A test checks every FL function in the table against the pinned
`fl-studio-api-stubs` package and fails if the doc is stale. **Why:** the same table drives runtime
capability gating (M1+), so the doc can't drift from what the code actually does.

## D2 · Explicit-state ops use "read, then toggle" (M0)
Several setters (`playlist.muteTrack`, `playlist.soloTrack`, `channels.soloChannel`, `armTrack`)
only toggle, or only gained a `value` parameter in later API versions. Their readers exist from v1.
**Why:** this keeps every core op runnable at API ≤ 12, with no per-version code paths.

## D3 · Volume in dB is solved by readback (M0)
`mixer.setTrackVolume` takes 0.0–1.0 (0.8 = 0 dB) and FL's curve is undocumented, but
`getTrackVolume(i, mode=1)` returns dB. The handler bisects toward the target dB instead of
hard-coding a curve. **Why:** it's correct on any FL version and costs only a few calls on the FL side.

## D4 · Ruff config lives at the repo root (M0)
`ruff.toml` at the root lints `core/` and `tools/`, and excludes `fl/` (py3.9, checked by
`tools/check_fl_side.py`).

## D5 · One wire codec, shared by the daemon and FL (M1)
`core/fruitylang/bridge/wire.py` is the only implementation of the frame format. It's written to run
in both CPython 3.11 and FL's ~3.9 interpreter (stdlib only, JSON fallback included). It ships into
FL as `fruity_wire.py` next to the device script. **Why:** two codecs would drift. The FL-side lint
covers it, ruff targets py39 for that one file, and a test keeps `fl/` byte-identical
(`python tools/sync_fl.py`). FL puts a script's own folder on the import path. Manual test 1.17 checks
what happens when the file is missing.

## D6 · FakeFL runs the real device script (M1)
FakeFL doesn't re-implement the protocol. It loads `device_FruityLang.py` against stand-in FL modules
that offer only functions present in the stubs (a test checks this). **Why:** every integration test
then exercises the exact file users install, and API gaps (no tempo setter) show up naturally.

## D7 · In M1 the CLI talks to FL directly; the daemon comes in M2 (M1)
§3 puts all logic in `fruityd`, with the CLI as a thin client. M1 has a single client, so the CLI
opens the bridge in-process using the same `BridgeClient` the daemon will host. **Why:** it keeps M1
small. The bridge, FakeFL and ops don't change when the daemon arrives. **Known cost:** on macOS,
virtual ports vanish when the CLI exits, so M1 on macOS needs IAC buses (see the manual test plan).

## D8 · CLI startup misses the <200 ms target (open)
`fruity version` takes about 1.1 s on the dev machine. That breaks down as about 120 ms for Python
itself, about 400 ms to import Typer 0.29 (which now pulls in pydantic and builds TypeAdapters at
parse time), and the rest Rich and the exe shim. Pinning Typer 0.15 only got it to about 850 ms.
**Options:** (a) an argparse fast path for hot commands, with Typer kept for help and rarer
commands; (b) once the daemon exists, a tiny stdlib-only client stub; (c) accept the cost and drop
the target. Not decided; see CHANGELOG.
