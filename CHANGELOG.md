# Changelog

## [Unreleased]

### M1 · Bridge (2026-11-29)

**Added**
- **Wire protocol** (`fruitylang.bridge.wire`, [docs/protocol.md](docs/protocol.md)). SysEx frames
  `F0 7D 46 4C …`, 8-to-7 packing, chunks of ≤ 240 bytes, 14-bit request ids, and reassembly. A
  built-in JSON codec takes over when FL's interpreter has no `json`. One py3.9-compatible file serves
  both the daemon and FL (decision D5).
- **`device_FruityLang.py`** with a fixed handler registry and no eval/exec:
  - ops: `hello`, `transport.play/stop/record/set_tempo/set_position/set_loop_mode/get_state`,
    `ui.set_hint`, each validating its args
  - `ready`/`bye` events, ping/pong, and state pushes throttled to ≤ 20 Hz
  - "FruityLang connected" in FL's hint bar on handshake
  - only our SysEx frames are handled, so other controllers keep working
- **`BridgeClient`**:
  - 2 s timeouts; read ops retried once, writes never re-sent
  - handshake with version negotiation; refuses ops the script doesn't know, or that this API
    version can't run (from the capability table)
  - heartbeat that marks the link stale after 3 missed beats
  - recovers from script reloads and FL restarts, and reopens ports after a timeout
- **`RtMidiTransport`**: loopMIDI ports on Windows (matched by name, ignoring Windows' index
  suffix), and virtual ports elsewhere.
- **FakeFL**: an in-memory FL that loads the *real* device script against stand-in FL modules. It
  offers only functions that exist in the stubs, so API gaps like the missing tempo setter show up
  (decision D6).
- **`fruity` CLI** (Typer + Rich, Pulp tokens):
  - commands: `status`, `play`, `stop`, `rec [--off]`, `tempo`, `goto <bar[.beat[.tick]]>`,
    `doctor`, `setup [--fl-dir] [--wait]`, `version`
  - `--json`, `--timeout`, and `--fake` (or `FRUITY_FAKE=1`) to use FakeFL
  - errors are one line plus one fix
  - ASCII fallback for consoles that can't print ✓ ● ✗ (found on this machine's cp1252 console)
- **`fruity setup`**: finds FL's user data folder (registry Documents path, OneDrive, `~/Documents`,
  or `FRUITY_FL_USER_DIR`) and installs both files into `Settings/Hardware/FruityLang/`. Changed files
  are backed up to `~/FruityLang/backups/<time>/` first. It then prints the MIDI Settings checklist
  and runs doctor.
- **`fruity doctor`** checks, each with an exact fix: MIDI library, ports, FL folder, script
  installed and current, handshake, script version, latency (target ≤ 50 ms), and capabilities.
- `docs/manual-test-plan.md` section 1: 17 real-FL steps. Section 0 is now folded into them.
- `tools/sync_fl.py`. The FL-side lint now allows sibling imports and `__future__`, and also lints
  `wire.py`.

**Tests:** 239 passing. Bridge coverage: wire 98%, client 97%, rtmidi transport 99%, FakeFL 96%.
Round trips cover:
- the handshake, each op and its validation
- chunked requests and state push and throttling
- capability gating at API 7, and protocol mismatch
- timeouts (writes not re-sent, reads retried), recovery after FL freezes, after a script reload,
  and after the heartbeat goes stale
- FL without `json`, a missing `fruity_wire.py`, and garbage frames
- the transport, through a stand-in rtmidi module

**Verified**
- FakeFL's `midi` constants match the stubs. This caught a wrong guess: `HW_Dirty_LEDs` is 256.
- Every fake FL function exists in the stubs, and the device callbacks' signatures match them.
- On this machine, doctor found FL's user folder on `G:\` through the registry (Documents is
  redirected). There is no loopMIDI port here yet, so the doctor run stops at "ports".

**Not done / known issues**
- **Not run against real FL yet.** That's `docs/manual-test-plan.md` section 1; it needs loopMIDI.
- **CLI startup is about 1.1 s, not < 200 ms** (decision D8, options listed there).
- `device.midiOutSysex` is typed `str` in the stubs, but the script passes `bytes`, as working
  scripts do. Confirmed by manual test 1.6.
- `mixer.getCurrentTempo()` units are unverified. The script accepts BPM or milli-BPM
  (manual test 0.8).
- `--fake` starts a fresh FakeFL for each command, so state doesn't persist between commands.
- On macOS, the M1 CLI needs IAC buses. Virtual ports die when the CLI exits (decision D7).
- `# url=` in the device script is a placeholder (`fruitylang.invalid`) until there's a public page.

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
