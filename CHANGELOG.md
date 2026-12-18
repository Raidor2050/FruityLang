# Changelog

## [Unreleased]

### 0.4.0 · FruityLang Studio, API v1, Claude integration (2026-12-15)

**Added**
- **FruityLang Studio** (`fruity studio`; double-clicking `FruityLang.exe` opens it): an
  AMOLED-black window with an optional CRT filter.
  - Playlist: drag patterns onto lanes, move, resize, Alt-drag copy, Ctrl+D duplicate.
  - Step sequencer: click or drag to paint, right-click to erase, scroll to set velocity.
  - Sound library: FL's synths, about 4,000 channel presets and samples. Drag a sound onto
    the channel rack, or onto a channel to replace it.
  - Live in FL: plays through FL as you edit, with a live playhead; tempo, mute, volume,
    and opening a plugin's window in FL.
  - Undo/redo.
- **Live pattern player**: FL plays the arrangement through a double-buffered 2-bar
  "FruityLang Live" pattern (FL's API can't place playlist clips).
- **Samples and presets into FL**: a running FL opens channel presets passed to FL64.exe as
  new channels. Samples get a generated Sampler preset that points at the file.
- **API v1**: REST under `/api/v1` and a realtime WebSocket `/api/v1/live`. See docs/api.md.
- **Claude**:
  - `fruity mcp` is an MCP server with 14 tools over the open FL project; `.mcp.json` is added.
  - The Studio's "Ask Claude" bar runs your Claude Code session, limited to FruityLang's tools.
- `fruity connect [--watch]`: ports, daemon, wait for FL and link, in one command.
- FL script 0.3.0: `live.prepare`, `steps.write`, `channels.show_editor`; `channels.list` now
  reports `muted` and `volume`.

**Fixed**
- The daemon's WebSocket never worked: the `websockets` library was missing.
- The exe's daemon no longer opens a console window.

### 0.3.0 · Production-ready exe, automatic connection to FL 21 (2026-12-15)

**Added**
- **Zero-touch setup** (`fruity setup`, or the exe's first run): installs the script, adds the
  loopMIDI ports and starts loopMIDI, and writes FL 21's MIDI settings (backed up first). See D24.
- **Auto-connect**: start FL and FruityLang links by itself. If the loopMIDI ports vanish, the
  daemon starts loopMIDI again (at most every 30 s).
- `fruity autostart on|off|status`: start FruityLang at login.
- Doctor check "FL MIDI settings", with the exact fix.
- Exe: icon and version info (product, version, Image-Line disclaimer); `--start-daemon`;
  single-instance daemon; daemon log rotation (1 MB, one old copy).

**Fixed (found in real FL)**
- **FL hung on connect.** FL 21 pairs the script's input with the same-named output and gives
  that output the script's port if it has none, so replies looped into FL's own input and the
  6-frame hello reply deadlocked FL. Setup now parks that output on its own port (199).
  Script 0.2.2 gives the matching hint.
- `fruity setup` no longer fails just because FL is closed (setup needs it closed).

### M2.1 · Real FL, FL detection, standalone exe (2026-11-30)

First run against real FL Studio 21: Producer Edition v21.2.2 build 3914, **scripting API 30**,
loopMIDI 1.0.16 on Windows 10. Real FL turned up seven bugs FakeFL couldn't, all fixed:

**Fixed (found in real FL)**
- **FL's Python has no `__future__`**, so the script crashed on load. Removed from the FL-side
  files; the lint now forbids it and also unquoted `X | Y` annotations, which fail on 3.9.
- **Back-to-back multi-frame requests froze FL.** Every plan bigger than one frame did this.
  Frames are now paced 4 ms apart (D20); 128-step plans run in ~0.3 s.
- **A routing loop froze FL.** FL put both loopMIDI outputs on one port, so the script answered
  its own pongs forever. Pong is now type 6, the script ignores its own frames, and its hint names
  the port to fix (D21).
- **The playhead position read as 0 in song mode** (it's relative to song length). It's now read
  with `arrangement.currentTime`.
- **`fruity rec` opens FL's "What would you like to record?" dialog**, which blocks the script.
  The CLI now says how to stop FL asking.
- **One-file exe daemon lost its files** when the launching CLI exited (D23).
- **Windows console:**
  - `--json` crashed on cp1252 consoles (now ASCII-escaped)
  - `…` printed as `?`
  - the console prompt swallowed backslashes in paths and tripped on a piped BOM
- Also: "(already set)" no longer appears for play, stop and goto.

**Added**
- **FL detection** (`fruitylang.flproc`, D22): `status` says "FL Studio isn't running" instead of
  timing out. The daemon watches for FL and links up by itself when FL starts, even minimised,
  and drops the link when FL quits.
- **`dist/FruityLang.exe`** (`tools/build_exe.py`, D23):
  - double-click: a console that starts the daemon, waits for FL and gives a `fruity>` prompt
  - with arguments: the CLI
  - with `--daemon`: the daemon itself
- `fruity setup` finds FL's folder from FL's own registry entry
  (`HKCU\Software\Image-Line\Shared\Paths`). Its steps now include **Refresh device list**, which
  FL needs before it lists a newly installed script.
- The daemon answers unexpected errors in JSON, with details in `~/FruityLang/run/daemon.log`.

**Verified in real FL** (manual test plan, sections 1–2)
- Link, latency 0.9–1.0 ms, and doctor all ✓. Transport, tempo (REC event) and goto work.
- Every write op works on its own. A 33-step plan ran in 94 ms inside FL and showed correctly:
  names, colours, routing, −3 dB faders, stereo width, markers and playlist tracks.
- **Colours are 0xRRGGBB**: orange, purple and blue showed as intended (D18 settled).
- `fruity undo` used FL's undo, then fixed 20 values FL's undo missed. FL's undo did remove the
  markers.

**Tests:** 412 passing. New ones cover FL detection, the watcher, the launcher, frame pacing and
the routing loop.

**Known issues**
- A force-closed FL loses MIDI-settings changes. Close FL normally once after setup so it saves
  the routing.
- FL's undo history count sometimes doesn't grow after a plan, so `undo` falls back to
  FruityLang's own steps, and markers then stay.
- A one-file exe command takes ~1.3 s (unpacking each time); the source install takes ~0.3 s.

### M2 · Ops, DSL, daemon, journal and undo (2026-11-30)

Built on the architecture chosen by measurement before M2 ([docs/architecture.md](docs/architecture.md),
decisions D8–D14).

**Added**
- **Every v1 op** in `device_FruityLang.py` 0.2.0: transport, mixer (volume in dB by bisection,
  pan, mute, solo, name, colour, routing, arm, stereo separation, plugin params), channels (list,
  name, colour, volume, pan, routing, select, mute, solo, step grid with per-step pitch and
  velocity, note preview), patterns, playlist tracks, markers (add, jump by name or tick), UI
  windows, undo points, API version and project title.
  - Ops are **absolute**: no toggles on the wire. Every write skips FL when nothing would change
    and returns the value it replaced (`before`) (D13).
  - **`plan.run`** runs up to 128 steps in one callback under one FL undo point and stops at the
    first failure. **`project.snapshot`** gives the compiler the project's channels, mixer,
    playlist and undo position. **`general.undo`** is FL's own undo, refused if the history moved.
- **Op registry** (`ops/registry.py`): a pydantic argument model, `describe()`, plan-card label and
  inverse rule per op. Tests keep the registry, the script's handlers and the capability table
  identical, and check that every FL function the script calls is in the API matrix.
- **The FruityLang DSL** ([docs/dsl.md](docs/dsl.md)):
  - a Lark LALR grammar; parse errors carry a caret and "did you mean" (D11)
  - `check` reports every problem in one pass, and flags ops above the linked FL's API
  - `fmt` gives a canonical layout and keeps `//` comments (D15)
  - `bind` claims existing channels, because FL can't create them, and says exactly how many to
    add when there are too few (D12)
- **Executor**: batches of 64 steps, one FL undo point per plan, and automatic compensation when a
  step fails, so FL is never left half-changed (D10).
- **Journal** (SQLite, `~/FruityLang/journal.db`) and **undo**:
  - FL's own undo is used first, but only if nothing happened in FL since our plan
  - then every value still different from `before` is fixed
  - scoped to the current daemon session and FL project (D14, D17)
- **`fruityd`**, the daemon (FastAPI on 127.0.0.1, token auth): `/rpc` for the CLI, and `/ws`
  streaming state for the Deck. It owns the MIDI ports (D9), and the CLI starts it on demand.
  `--fake` runs a persistent FakeFL with a 10-channel demo project, so fake state now lasts between
  commands.
- **CLI**:
  - a stdlib-only fast path, ~240 ms here, down from 1.1 s (D8); Typer + Rich load only for help,
    doctor and setup
  - new commands: `run [--dry-run] [-v]`, `check`, `fmt [--check]`, `undo`, `history`,
    `mixer <n> vol|pan|mute|solo|name|color|route|mono|width|arm`,
    `ch [<name|n> color|rename|mute|solo|vol|pan|route|select|note]`, `op <name> key=value…`,
    `ops`, `daemon status|start|stop`
  - `doctor` measures latency inside the daemon
- **FakeFL** now models channels, the mixer (including a dB curve), patterns, 500 playlist tracks,
  markers, plugins, step grids and FL's undo history. FL-undo coverage is configurable (all, names,
  none), because FL 21's real behaviour is unverified.
- `examples/trap-starter.fruity` in canonical format, and `docs/dsl.md`. Protocol, architecture,
  decisions (D15–D19) and manual test plan section 2 (16 steps) are updated.

**Tests:** 396 passing (157 → 396). Coverage 92% overall: dsl 94–100%, ops 97–98%, bridge
95–99%, journal 100%, daemon engine 90%. New:
- the **golden test** (M2 acceptance): `trap-starter.fruity` compiles to the expected 63-step plan,
  and running it on FakeFL produces the expected project snapshot (`tests/golden/`)
- every write op is applied, inverted, and checked to be restored exactly; running the inverse
  again changes nothing
- undo under all three FL-undo coverages, after a user edit, across sessions and projects
- DSL errors with positions and suggestions, fmt idempotence, binding rules
- the daemon over HTTP and WebSocket, plus one test that drives a **real `fruityd` subprocess**
  through the fast CLI

**Found and fixed while testing**
- Undoing `goto` didn't restore pattern/song mode. `set_position` now returns and accepts the mode.
- Undoing a step-grid write didn't restore per-step velocity or pitch.
- `undo` could reach a plan from before a daemon restart, whose `before` values describe another
  state. Undo is now scoped (D17).
- A full fsync per journal commit doubled every command's time (D19).
- On Windows, a venv's `python.exe` is a launcher, so the daemon's pid never matched the pid we
  spawned. The CLI now matches the daemon's address card by start time.

**Not done / known issues**
- **Not run against real FL yet**: manual test plan sections 1 and 2.
- **Unverified FL behaviour**, each with a manual test:
  - colour format, 0xRRGGBB vs 0xBBGGRR (2.4, D18)
  - what FL's Ctrl+Z reverts after a script plan (2.7)
  - how long a 64-step batch blocks FL's UI (2.3)
  - marker jump-by-name (2.11)
- **CLI startup ~240 ms** on this machine, against the < 200 ms target (D8 breakdown; manual test
  2.16 records other machines).
- Part statements (`use`, `prog`, `follow`, `motif`…) are parsed and checked but **pending until
  M3**. `key` and `swing` are recorded for the music engine.
- Markers can't be removed except by FL's own undo (no delete API).
- `patterns.set_length` and playlist clips remain unsupported (API gaps; Lane B/C).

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
