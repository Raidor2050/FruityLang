# Changelog

## [Unreleased]

### M0 · Ground truth (2026-11-29)

**Added**
- Repo scaffold following PROMPT.md §3: `core/` (uv project `fruitylang` with empty sub-packages),
  `fl/`, `app/`, `templates/`, `docs/`, `examples/`, `tools/`.
- Tooling: uv, ruff (repo-wide `ruff.toml`), pyright strict, pytest + coverage, and a GitHub Actions
  CI matrix (Windows, macOS, Linux).
- `fruitylang.ops.capabilities`: a machine-readable table with 51 rows: the 48 v1 ops from §4, plus the SysEx send, the optional safe-to-edit check and Lane B note writing. Each row has its lane,
  status (native / fallback / unsupported), min API version, the FL functions it uses and its strategy.
- `docs/fl-api-matrix.md`, generated from that table.
- `tests/test_capabilities.py`, which checks every FL function and callback named in the table
  against `fl-studio-api-stubs` 37.0.1 (it must exist, with a matching "since API version" tag).
  It also checks that every §4 op has a row and that the matrix doc isn't stale.
- `tools/check_fl_side.py`: a lint for FL-side code. It requires Python 3.9 grammar, allows only FL
  modules plus a small stdlib list, requires `json` to be imported behind `try/except ImportError`,
  and forbids `eval`/`exec`.
- `docs/decisions.md`, `docs/ideas.md`, `docs/manual-test-plan.md` (seeded).

**Verified** (against fl-studio-api-stubs 37.0.1)
- Of the 48 §4 ops, 43 have a native FL function, and all of them run at API ≤ 12. Only the optional
  `general.safe_to_edit` check needs more (API 29).
- 3 ops use a documented fallback:
  - tempo: REC event `REC_Tempo`
  - jump to marker: journal ticks + `setSongPos`, or relative `jumpToMarker`
  - project title: parse `ui.getProgTitle`
- 2 ops aren't in the API and go to other lanes: pattern length, and playlist clips (Lane C).
- `OnDirtyChannel` needs API 16, not 1; below that the bridge falls back to `OnRefresh`.

**Not verified yet**
- Which API version FL 21.2.x reports (neither the stubs nor the manual map FL releases to API
  versions). Recorded as step 0.1 of the manual test plan.
- Which stdlib modules FL's embedded interpreter ships (the device script will vendor a JSON codec).
- How `findFirstNextEmptyPat` behaves in real FL (its `x`/`y` args are undocumented).
