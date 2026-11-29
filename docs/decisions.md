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
