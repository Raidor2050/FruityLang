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

## D7 · In M1 the CLI talks to FL directly; the daemon comes in M2 (M1; replaced by D9)
§3 puts all logic in `fruityd`, with the CLI as a thin client. M1 has a single client, so the CLI
opens the bridge in-process using the same `BridgeClient` the daemon will host. **Why:** it keeps M1
small. The bridge, FakeFL and ops don't change when the daemon arrives. **Known cost:** on macOS,
virtual ports vanish when the CLI exits, so M1 on macOS needs IAC buses (see the manual test plan).

## D8 · CLI startup: a stdlib fast path in front of Typer (decided before M2)
`fruity version` takes about 1.1 s: about 110 ms for Python itself, 390 ms for Typer 0.29 (it now
pulls in pydantic), 330 ms for Rich, and the rest app imports. The exe shim adds almost nothing
(the same 1.1 s with `python -m`). A stdlib-only client (socket + json, one HTTP POST to the
daemon) measured 165–185 ms. **Decision:** `fruity` starts in a stdlib-only `cli/fast.py` that handles the
hot commands over HTTP and imports Typer + Rich only for help and rare commands.
**Rejected:** older Typer (850 ms), argparse in-process (still pays for the bridge and rtmidi
imports, and can't share state with the Deck). Measurements are in
[architecture.md](architecture.md) §2.
**Result in M2:** `fruity status` / `fruity tempo 128` take **~240 ms** on the dev machine
(226 ms in Windows Terminal), down from 1.1 s. The rest is outside our code: Python's own startup
(~106 ms), uv's `fruity.exe` launcher importing `runpy` (~32 ms), and `json` + `socket` (~45 ms).
This machine charges ~3 ms per imported module. Two tricks are in place: a bytes host
(`b"127.0.0.1"`) skips the `idna` codec, and the Windows ANSI setup skips `ctypes` in Windows
Terminal and VS Code. The < 200 ms target is **not met here**; manual test 2.16 records other
machines. The next lever, if needed, is a native launcher that skips `runpy`.

## D9 · The daemon always owns the MIDI ports (M2; replaces D7)
After M2 the CLI talks only to `fruityd`, and the CLI auto-starts it. **Why:** one owner for ports,
journal and state. The Deck and the CLI see the same history. macOS virtual ports stay alive (no IAC
buses), and `--fake` state persists between commands. **Cost:** about 2 s the first time, while
the daemon starts.

## D10 · Plans run as one batched `plan.run` request (M2)
Up to 64 steps per request, run in order in one FL callback under one `saveUndo` point. The script
stops at the first failure. **Why:** an 80-step plan took 10–56 ms batched, against 0.5–4.2 s as
single calls over a simulated 2–25 ms MIDI link, and FL sees one edit instead of dozens.
**Rejected:** a round trip per op. Measurements are in [architecture.md](architecture.md) §3.

## D11 · The DSL uses Lark LALR with the contextual lexer (M2)
Parsing `trap-starter.fruity` took 1.6 ms with LALR and 34 ms with Earley, with the same error
caret and expected-token set (which drives "did you mean"). **Why:** LALR is 20× faster, and Lark
reports grammar conflicts when it builds the parser instead of leaving ambiguity for runtime.

## D12 · Compile = parse → check → bind against a project snapshot (M2)
The FL API can't create channels (the only create function in stubs 37.0.1 is
`patterns.clonePattern`). So `track` statements **claim existing channels**: first by name, then
the next unclaimed ones in rack order, with one channel per mixer insert in the route range. Bind
fails with an exact fix when there are too few. **Why:** it's the only behaviour the API allows,
and binding to a snapshot makes `--dry-run` and the golden test deterministic.

## D13 · Ops are absolute, and writes return their `before` value (M2)
There are no toggles on the wire; the script does read-then-toggle inside (D2). Each write step
returns the value it replaced. **Why:** repeating an op is harmless, and undo gets its compensating
ops from the same round trip, with no race between reading and writing. One pydantic registry
drives validation, `describe()`, the inverse rule and (in M4) the planner's tool schema. A test
keeps it in step with the script's handlers and the capability table.

## D14 · Journal in SQLite; undo = guarded FL undo, then verify and compensate (M2)
The journal is `~/FruityLang/journal.db` (stdlib sqlite3, WAL), written only by the daemon. Undo
uses FL's own undo only if FL's undo history hasn't moved since our plan, so the user's later
edits are safe. It then sends the inverse ops with `only_if_differs`, so the end state matches the
`before` values whatever FL's undo covered. Files we wrote go to `~/FruityLang/trash/`. **Why:**
it's correct without knowing exactly what FL 21's undo records. FakeFL tests run it with full,
partial and no FL-undo coverage.

## D15 · DSL comments are `//` (M2)
`#` already means sharp (`F#`, `bVII`… `#` in numerals) and hex colours (`#FF9F43`). **Why:** one
comment syntax with no ambiguity. `fruity fmt` keeps full-line and trailing comments.

## D16 · `key`, `swing` and parts are recorded in M2, played in M3 (M2)
The music engine and templates arrive in M3. In M2, part statements are checked (track names,
clause values, numerals, ranges) and appear on the plan as **pending**, while the rest of the plan
runs. `swing` uses the MPC convention (50% = straight) and shapes generated notes, not FL's global
swing knob (`REC_MainShuffle` has an unverified value range). **Why:** the M2 golden test covers
everything Lane A can do today, and nothing pretends to work.

## D17 · Undo is scoped to the daemon session and the open project (M2)
Journal entries carry `<daemon instance>:<FL window title>`. `fruity undo` only considers entries
with the current value. **Why:** after a daemon restart, a different project, or FakeFL starting
fresh, old `before` values describe another state, and "undoing" them would overwrite unrelated
work. History still lists everything.

## D18 · Colours on the wire are 0xRRGGBB (M2, to verify)
The stubs' setters say `0x--BBGGRR`, while `utils.RGBToColor` builds `0xRRGGBB`. We follow
`utils`, because FL scripts are meant to use those helpers. Conversion lives only in
`palette.parse_color`, and manual test 2.4 settles it. If FL disagrees, one function changes.

## D19 · Journal commits don't fsync (M2)
SQLite runs in WAL mode with `synchronous=NORMAL`. **Why:** a full fsync per commit cost ~50–90 ms
on Windows, which more than doubled every command. WAL + NORMAL can lose only the very last entry
on a power cut, never corrupt the file. Losing the record of the last command in that case is
acceptable; FL's own undo still works.

## D20 · SysEx frames to FL are paced 4 ms apart (real FL, M2.1)
FL 21.2 froze ("Not Responding", UI thread blocked) when a 10-frame request arrived back to back
over loopMIDI. Single-frame commands were fine, so the issue only showed with whole plans. With a
2–5 ms gap, a 128-step plan (39 frames) ran in 294 ms. `RtMidiTransport` keeps at least 4 ms
between frames, using `perf_counter` because `monotonic` ticks every ~16 ms on Windows.
Single-frame commands never wait. The 64-step batch from D10 now costs about 80 ms of pacing.

## D21 · Pong has its own message type; the script ignores its own frames (real FL, M2.1)
When FL routes its output back to its own input (it re-assigned both loopMIDI outputs to the
same port after loopMIDI restarted), the shared ping/pong type made the script answer its own
pong forever, and FL hung. Pong is now type 6, and the client still accepts 5 from scripts before
0.2.1. The script drops any frame type only FL sends (response, event, error, pong) and shows a
hint naming the misrouted port. FakeFL's `loopback=True` reproduces it in a test.

## D22 · FruityLang watches for FL's process (M2.1)
`fruitylang.flproc` finds FL64.exe / FL.exe through the Windows Toolhelp API (`ps` on macOS),
stdlib only. The daemon checks every 2 s: when FL appears, even minimised, it links up by
itself; when FL quits, it drops the link so the next one is a fresh handshake. Timeouts become
"FL Studio isn't running" when there's no FL process. **Why:** users start FruityLang and FL in
either order.

## D23 · One standalone FruityLang.exe (PyInstaller one-file) (M2.1), replaced by D25 on Windows
`tools/build_exe.py` builds `dist/FruityLang.exe` (~20 MB):
- double-click: a console that starts the daemon, waits for FL and offers a `fruity>` prompt
- with arguments: the `fruity` CLI
- with `--daemon`: the daemon itself

The FL scripts and the DSL grammar ship inside the exe. A one-file child must not reuse its
parent's unpack folder, which disappears with the parent, so the daemon is started with
`PYINSTALLER_RESET_ENVIRONMENT=1`. **Cost:** each one-file run unpacks first, so a command takes
~1.3 s instead of ~0.3 s from the source install. A one-folder build or an installer (M6) brings
that back down.

## D24 · Zero-touch wiring through the registry (0.3.0)
`fruity setup` (and the exe's first run) writes the loopMIDI port list
(`HKCU\Software\Tobias Erichsen\loopMIDI\Ports`) and FL 21's MIDI settings
(`HKCU\Software\Image-Line\FL Studio 21\Devices\MIDI input|output\<name>`), after backing them up.
Both programs read these only at start-up, and FL rewrites them on a clean exit. So setup starts
loopMIDI itself and won't touch FL's settings while FL runs; it prints the manual steps instead.

**Output "FruityLang Out" is parked on its own port (199, or the next free one below), not "none".**
FL 21 pairs a script's input with the output of the same name. An output with no port gets the
script's port at start-up, so every reply loops straight back into FL's own input, and a
multi-frame reply (hello is 6 frames) hangs FL. Found in real-FL testing; a parked port stops it.

The daemon's watcher restarts loopMIDI (at most every 30 s) if the ports vanish, and
`fruity autostart on` adds an HKCU Run entry so FL links whenever it opens.

## D25 · A small program with its parts beside it, brought by one file (0.41.0)
The one-file exe of D23 grew to 110 MB unpacked, and unpacked itself for every window, helper and
Claude connection. Installed copies are now `FruityLang.exe` and `FruityLang-<version>\` beside it.
- **People still download one file.** The published `FruityLang.exe` is a carrier (`carrier.py`): a
  one-file program that only holds `FruityLang.tar.xz`. Named "Install …" it runs the installer.
- **Copies up to 0.40 need no change.** They swap the carrier in as they always did and start it
  with `--after-update`; it unpacks beside itself, swaps the real program in and starts that.
- **Newer copies** run `carrier --unfold FOLDER`, try the program that comes out, and swap it in.
- **Each version has its own parts folder.** An update never writes into the one in use, and
  `tidy` removes only older ones, when nothing holds them.
