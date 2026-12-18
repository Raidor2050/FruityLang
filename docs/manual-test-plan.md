# Manual test plan (real FL Studio 21)

Steps that FakeFL can't cover. Fill in the Result column with your FL build and the date.
Later milestones add steps.

## 0 · Ground-truth checks (open questions from M0)

These can run as part of section 1. Use FL's **View ▸ Script output** window.

| # | Step | Expected | Result |
|---|---|---|---|
| 0.1 | After the handshake (1.6), run `fruity --json status` and note `api` and `fl` | The API number and FL version. Record both here and in `docs/fl-api-matrix.md` | **API 30**, Producer Edition v21.2.2 build 3914 (2026-11-30) |
| 0.2 | In Script output, select FruityLang and run `import json` | Records whether `json` ships with FL's interpreter. FruityLang works either way | |
| 0.3 | In Script output, run `import sys; print(sys.version)` | Confirms the embedded Python version (expected ≈3.9) | No `__future__` module in FL 21.2 (script crashed until removed) |
| 0.4 | Run `patterns.findFirstNextEmptyPat(midi.FFNEP_FindFirst \| midi.FFNEP_DontPromptName)` | Selects or creates an empty pattern with no name prompt. Also covered by 2.12 | |
| 0.5 | Run `fruity tempo 142` | FL shows 142.000. Confirms the `REC_Tempo` fallback | |
| 0.6 | In the piano roll, run a script from Scripts that calls `flpianoroll.score.addNote` | One note appears, and Ctrl+Z removes it (needed in M3) | |
| 0.7 | Run `mixer.setTrackVolume(1, 0.8)`, then `print(mixer.getTrackVolume(1, 1))` | Prints about 0.0 (dB). Confirms the readback in decision D3 (needed in M2) | |
| 0.8 | Run `print(mixer.getCurrentTempo())` at 140 BPM | Records whether it returns `140.0` or `140000`. The script handles both | Read correctly as 130 / 142.5 BPM ✓ |

## 1 · Bridge (M1)

**Setup (Windows):** install [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) and
add two ports named exactly **FruityLang Out** and **FruityLang In**. Leave loopMIDI running.

| # | Step | Expected | Result |
|---|---|---|---|
| 1.1 | `cd core`, then `uv run fruity doctor` (FL closed) | ✓ MIDI library, ✓ ports, ✓ FL user data folder, ✗ device script missing → "Run `fruity setup`" | |
| 1.2 | `uv run fruity setup` | Both files show "installed" in `…\Settings\Hardware\FruityLang\`, followed by the 3-step MIDI Settings checklist | |
| 1.3 | Run `fruity setup` again | Both files show "unchanged" | |
| 1.4 | Start FL 21 and open Options ▸ MIDI Settings | "FruityLang" is listed under Controller type | |
| 1.5 | Input **FruityLang Out**: enable, Controller type FruityLang, port 42. Output **FruityLang In**: port 42 | No error in Script output | |
| 1.6 | `uv run fruity status` | FL's hint bar says **"FruityLang connected"**, and the terminal shows `● linked · API N · 140 BPM · bar 1.1 · stopped` | |
| 1.7 | `fruity play`, then `fruity play` again, then `fruity stop` | FL plays, **keeps playing** on the second command (no pause), then stops | |
| 1.8 | `fruity tempo 142.5` | FL shows 142.500. The status line agrees | |
| 1.9 | With FL in pattern mode, `fruity goto 17.2` | FL switches to song mode and the playhead sits at bar 17, beat 2 | |
| 1.10 | `fruity rec`, then `fruity rec --off` | The record button lights, then goes dark | FL opens "What would you like to record?", which blocks the script until closed. Tick "Don't ask" once |
| 1.11 | `fruity doctor` | All ✓. Latency ≤ 50 ms (note the measured value here) | ✓ 0.9–1.0 ms (2026-11-30) |
| 1.12 | With a real MIDI keyboard also connected, play notes | Notes still work. FruityLang ignores other devices' messages | |
| 1.13 | **Reload script** (MIDI Settings) or restart FL, then `fruity status` | Works without restarting anything else, and the hint bar shows "connected" again | |
| 1.14 | Close FL, then `fruity status` | Within about 4 s: "✗ FL isn't answering. Is FruityLang enabled in Options > MIDI Settings?" → "Run `fruity doctor`" | |
| 1.15 | Quit loopMIDI, then `fruity status` | "✗ MIDI port … not found", with the loopMIDI hint | |
| 1.16 | Edit one character in the installed `fruity_wire.py`, then run `fruity setup` | The file shows "updated", and the old copy is saved under `~/FruityLang/backups/<time>/` | |
| 1.17 | Delete the installed `fruity_wire.py` and reload the script in FL | FL's hint bar says "FruityLang: fruity_wire.py is missing…" | |

**macOS:** from M2 the daemon keeps its virtual ports open, so FL sees "FruityLang Out/In" as
long as `fruityd` runs (`fruity daemon status`). IAC buses with those names also work.

From M2 on, the CLI talks to FL through `fruityd`, which any command starts. If something looks
stale after you reinstall the script, run `fruity daemon stop` and try again.

**Found in real FL (2026-11-30):** after loopMIDI restarts, FL may put *both* outputs on the
same port. Park output **FruityLang Out** on its own unused port (e.g. 199); with no port FL 21 pairs it with the script and loops its own messages (the hint bar
says so from script 0.2.1). A force-closed FL loses MIDI-settings changes, so close it normally once.

## 2 · Ops, DSL, journal, undo (M2)

Use a scratch project: File ▸ New, then add channels in the Channel rack until there are 10
(the default kit plus six Samplers). Run `fruity setup` again first, because the script is now 0.2.0.

| # | Step | Expected | Result |
|---|---|---|---|
| 2.1 | `fruity doctor` | All ✓, script 0.2.0. Note the latency | |
| 2.2 | `fruity run examples/trap-starter.fruity --dry-run` | The plan card lists 63 steps with "bound to FL". Nothing changes in FL | |
| 2.3 | `fruity run examples/trap-starter.fruity` | Within ~1 s: tempo 140; channels 1-6 orange and routed to inserts 1-6; channels 7-9 renamed 808 / chords / lead; inserts named and coloured; playlist tracks 1-4 named; 6 markers (intro … outro); hint bar "FruityLang: Night Drive is set up". **Record the `ms` from `fruity --json run …`**, which is FL's time inside the batch (decision D10's risk) | |
| 2.4 | Look at channel 7's colour in FL | **Purple (#C86BFA)**. If it's orange-ish/blue-ish, FL wants 0xBBGGRR: report it, and the fix is one function | ✓ 0xRRGGBB: tangerine, berry and blueberry showed correctly |
| 2.5 | Insert 1's fader | Reads **-3.0 dB** (±0.1), set by bisection on FL's own dB readback (D3) | |
| 2.6 | Insert 7 / insert 8 stereo separation | 7 fully centred (mono); 8 at +50% separated | |
| 2.7 | Ctrl+Z **once** in FL | The whole plan reverts as one step. Record what stays (tempo? markers? routing?); this is what FakeFL's `undo_coverage` models | |
| 2.8 | Ctrl+Y (redo), then `fruity undo` | "Undid “Night Drive” with FL's undo". Everything is back to 2.2's state, plus a note on any values FruityLang fixed after FL's undo | ✓ with a 4-channel plan: FL's undo, then 20 values fixed; markers removed by FL |
| 2.9 | Run the plan again, rename a channel by hand in FL, then `fruity undo` | "FL's undo history moved…": your rename **stays**, and FruityLang's changes revert (markers stay) | |
| 2.10 | `fruity mixer 3 vol -6db`, `fruity mixer 3 pan -20`, `fruity ch kick color lime`, `fruity ch 2 rename "Clap 1"` | Each takes effect. `fruity history` lists them, and `fruity undo` reverts the newest | |
| 2.11 | `fruity op arrangement.jump_to_marker name=hook` | The playhead jumps to the first "hook" marker (relative-jump fallback) | |
| 2.12 | `fruity op patterns.find_or_create_empty` | Selects an empty pattern without a name prompt (was 0.4) | |
| 2.13 | `fruity op general.get_project_title` after saving the project as "M2 test" | `{"title": "M2 test", …}`. Record the raw window title | |
| 2.14 | Close the project without saving, open another, `fruity undo` | "Nothing to undo in this session": undo never reaches into another project | |
| 2.15 | `fruity --json op channels.step_grid index=0 bits=[1,0,0,0,1,0,0,0,1,0,0,0,1,0,0,0]` | Four-on-the-floor on channel 1; `fruity undo` clears it | |
| 2.16 | Time `fruity status` five times (PowerShell: `Measure-Command { fruity status }`) | Record it. Target < 200 ms; this dev machine measured ~240 ms (D8) | |
