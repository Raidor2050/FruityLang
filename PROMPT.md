# FruityLang — Master Build Prompt for Claude Code

> Paste this whole file into Claude Code in an empty folder (or save it as `PROMPT.md` and say: *"Read PROMPT.md and start with Milestone 0."*).

---

## 0. Your role and how to work

You are the lead engineer and product designer for **FruityLang**, a companion app for **FL Studio 21** (21.2.x, Windows first, macOS second). It stays open alongside FL Studio and lets producers control, automate, lay out and arrange MIDI and audio using **natural language**, a tiny **DSL**, a **CLI**, and a **library of MIDI templates**.

Working rules:

1. **Verify before you build on an API.** Every FL Studio function named in this prompt must be checked against the `fl-studio-api-stubs` package (PyPI) and the official Image-Line MIDI scripting manual *before* use. Record what you verified, and for which API version, in `docs/fl-api-matrix.md`. If a function doesn't exist in FL 21's API version, design a fallback; do not invent functions.
2. **Capability detection, not assumptions.** At runtime the bridge reports `general.getVersion()`. Every command declares the minimum API version it needs; unsupported commands are hidden or greyed out with a short explanation.
3. **Work in milestones** (Section 11). At the end of each milestone: run the tests, update `CHANGELOG.md`, and summarise what works, what doesn't, and what you verified.
4. **No FL Studio on your machine?** Build against the `FakeFL` simulator (Section 5.6) so everything is testable headlessly. Real-FL testing steps go in `docs/manual-test-plan.md`.
5. Keep it **minimal**. Fewer features done beautifully beat many done roughly. When in doubt, cut.
6. FruityLang is an independent tool. Do not use Image-Line logos or brand assets; include "Not affiliated with Image-Line. FL Studio is a trademark of Image-Line Software." in About and README.

---

## 1. Product vision

**One sentence:** *Say what you want your track to be, and FruityLang sets up FL Studio for you, then gets out of the way.*

Target users: beginner to intermediate producers who know what they want to hear but lose momentum in menus; and advanced users who want keyboard-speed control and repeatable workflows.

Core jobs-to-be-done:

| Job | Example input |
|---|---|
| Control | "play from bar 17", "tempo 142", "mute the hats", "solo bass" |
| Set up / lay out | "set up a trap session in F# minor at 140", which names and colours channels, mixer tracks and playlist tracks, routes channels to mixer, and adds section markers |
| Generate MIDI | "dark 4-chord progression, i–VI–III–VII, half-note rhythm", "bouncy 808 line following the chords" |
| Drums | "afrobeats groove with shaker 16ths, swing 56%" written straight into the step sequencer |
| Arrange | "intro 8, verse 16, hook 8, verse 16, hook 8, outro 8" gives markers, a section map and per-section MIDI exports |
| Audio | "find 140 BPM vocal chops in my samples folder in F#m" lists matches with BPM/key estimates, audition, and drag them into FL |
| Mix basics | "pull drums down 3 dB", "pan the pads wide", "route all drums to bus 10" |
| Automate | Saved macros / `.fruity` scripts: "my session template", run with one keystroke |

Success criterion: a new user goes from **empty FL project to a playable 8-bar idea in under 2 minutes** without touching FL's menus except to drag in a file.

---

## 2. Hard technical reality (design around this)

Research findings you must respect:

- FL Studio's **MIDI Controller Scripting API** (Python, introduced in FL 20.7) is **event-driven**: FL calls callbacks in a device script (`OnInit`, `OnMidiMsg`, `OnSysEx`, `OnIdle`, `OnRefresh`, ...). Modules include `transport`, `mixer`, `channels`, `patterns`, `playlist`, `arrangement`, `ui`, `general`, `plugins`, `device`.
- FL's embedded interpreter is a **stripped-down Python (≈3.9)**. The FL-side code must be **stdlib-only and 3.9-compatible**. Do **not** assume every stdlib module exists (check `json`; vendor a tiny JSON encoder/decoder fallback if needed).
- **External control works through virtual MIDI ports + SysEx.** Prior art: **Flapi** (pip `flapi`) forwards API calls from external Python into FL over two virtual MIDI ports; on Windows it needs **loopMIDI**, while on macOS ports can be created automatically (IAC). Study Flapi's approach; build our own **whitelisted** protocol (we never `exec` arbitrary code inside FL).
- **Known API gaps (as of late 2026 forum threads):** no API to **place, move or enumerate Playlist clips** (pattern/audio/automation); reportedly no API to **create new patterns** from scratch (verify `patterns.findFirstNextEmptyPat`); **cannot load plugins/VSTs**, only control params of loaded ones; no direct sample-loading into channels.
- **Piano roll notes** can be written by **piano roll scripts** (`.pyscript`, module `flpianoroll`) that run **only when invoked from the Piano roll's Scripts menu** (or FL's "run last script" shortcut). User scripts live in `Documents\Image-Line\FL Studio\Settings\Piano roll scripts`.
- **Step sequencer** *is* writable from the MIDI API (`channels.setGridBit`, step parameters for pitch/velocity, verify the version). Drum grooves therefore go straight in, natively, live.
- **Project files:** PyFLP can parse/save `.flp`. Upstream PyFLP 2.2.x targets older formats; FL 21 should be compatible but **writing is risky**, so only ever write to *copies*, round-trip test, and label the feature *Experimental*.

### Resulting delivery strategy ("4 lanes", always pick the most native available)

| Lane | What it does | Mechanism |
|---|---|---|
| **A. Live control** | transport, tempo, mixer, channel/playlist-track names & colours, routing, markers, step-sequencer drums, plugin params, undo points | Device script over SysEx bridge |
| **B. Note injection** | chords/melody/bass into the open pattern's piano roll | Bridge selects channel + pattern and opens piano roll; app writes `request.json`; the `FruityLang Inject.pyscript` reads it. Trigger: user presses a shown shortcut, or (opt-in setting) the app sends FL's "run last script" keystroke to the FL window |
| **C. Drag-out** | MIDI & audio into the Playlist / Channel rack | Every generated part and every found sample is a **tile you can drag from FruityLang straight into FL** (native OS file drag). This is the reliable path for anything Playlist-based |
| **D. Project scaffold** *(experimental)* | generate a new starter `.flp` | PyFLP, writes a new file only, never overwrites |

The UI must make the lane invisible to the user. They ask; FruityLang does what it can natively and turns the rest into a one-gesture action ("Drag ▸ into Playlist").

---

## 3. Architecture

```
┌──────────────────────────┐    WebSocket (localhost, token)    ┌──────────────────────────────┐
│  FruityLang Deck (GUI)   │ ◀────────────────────────────────▶ │  fruityd  (Python daemon)    │
│  Tauri 2 + Svelte 5 + TS │                                    │  • intent router + LLM planner│
└──────────────────────────┘                                    │  • FruityLang DSL compiler    │
┌──────────────────────────┐    same WS / local IPC             │  • music engine + templates   │
│  `fruity` CLI (Typer)    │ ◀────────────────────────────────▶ │  • sample indexer             │
└──────────────────────────┘                                    │  • journal / undo             │
                                                                │  • bridge client (rtmidi)     │
                                                                └──────────────┬───────────────┘
                                                                   SysEx over virtual MIDI
                                                    "FruityLang Out" ▼        ▲ "FruityLang In"
                                                                ┌──────────────┴───────────────┐
                                                                │ FL Studio 21                  │
                                                                │  • device_FruityLang.py       │
                                                                │  • FruityLang Inject.pyscript │
                                                                └───────────────────────────────┘
```

- **One brain:** all logic lives in the Python daemon `fruityd`. GUI and CLI are thin clients. The CLI auto-starts the daemon if it's not running.
- The daemon ships inside the desktop app as a **Tauri sidecar** (PyInstaller one-file build) and is also installable standalone via `uv tool install fruitylang` / `pipx`.

### Repository layout

```
fruitylang/
├─ core/                       # Python 3.11+, managed by uv
│  ├─ fruitylang/
│  │  ├─ bridge/               # protocol, rtmidi transport, FakeFL simulator
│  │  ├─ ops/                  # typed operations (pydantic) + capability table
│  │  ├─ dsl/                  # Lark grammar, parser, compiler -> ops
│  │  ├─ nl/                   # intent router, LLM planner, prompt + tool schemas
│  │  ├─ music/                # theory: scales, chords, voicing, rhythm, humanize
│  │  ├─ templates/            # template loader + bundled library
│  │  ├─ samples/              # indexer, BPM/key estimation, search
│  │  ├─ arrange/              # section maps, per-section MIDI export
│  │  ├─ flp/                  # PyFLP scaffold (experimental)
│  │  ├─ journal/              # plan history, undo
│  │  ├─ daemon/               # FastAPI + WebSocket server
│  │  └─ cli/                  # Typer app, Rich renderers (shared tokens)
│  └─ tests/
├─ fl/                         # code that runs INSIDE FL (py3.9, stdlib only)
│  ├─ Hardware/FruityLang/device_FruityLang.py
│  └─ Piano roll scripts/FruityLang Inject.pyscript
├─ app/                        # Tauri 2 + Svelte 5 + TypeScript
│  ├─ src/lib/design/          # tokens.css, motion.ts, components
│  └─ src-tauri/
├─ templates/                  # YAML template library (source of truth)
├─ docs/                       # fl-api-matrix.md, protocol.md, dsl.md, design.md, manual-test-plan.md
└─ examples/                   # *.fruity scripts
```

---

## 4. The FL-side bridge (`device_FruityLang.py`)

Requirements:

- Header comments so it appears in **Options ▸ MIDI Settings ▸ Controller type** (`# name=FruityLang`, `# url=...`).
- Handles `OnSysEx` only for our manufacturer frame; ignores everything else so it can coexist with real controllers.
- **Command registry**: a dict of `op_name → handler(args) → result`. No `eval`/`exec`. Each handler validates its args.
- Keep handlers fast (FL's UI thread). Queue heavier multi-step work and drain it in `OnIdle`.
- Wrap each user-visible plan in an FL **undo point** (verify `general.saveUndo`) so Ctrl+Z in FL reverts a whole FruityLang action.
- **State push:** on `OnRefresh` / `OnDirtyMixerTrack` / `OnDirtyChannel` / transport changes, send throttled (≤20 Hz) state events: playing, recording, tempo, song position, pattern, selected channel, counts and names.
- `ui.setHintMsg("FruityLang connected")` on handshake. That's the user's first "it works" moment.
- Heartbeat: respond to `ping` within 50 ms; the daemon marks the link stale after 3 missed beats.

### Protocol (`docs/protocol.md`)

```
F0 7D 46 4C <ver> <type> <reqId:2> <chunk> <chunks> <payload…> F7
   │  └─"FL" magic
   └─ 0x7D = non-commercial/educational SysEx ID
type: 01 request · 02 response · 03 event · 04 error · 05 ping/pong
payload: UTF-8 JSON → 7-bit packed (8-to-7 encoding), chunked ≤ 240 bytes
```

- Request/response correlation by `reqId`; 2 s timeout; idempotent retries for read ops only.
- Version negotiation in the handshake; the daemon refuses to send ops the script version doesn't know.

### Ops v1 (verify each against the stubs; mark min API version)

- **transport:** play, stop, record, set_position(bar/beat/tick), set_loop_mode, set_tempo, get_state
- **mixer:** set_volume(dB), set_pan, mute, solo, set_name, set_color, route(src→dst), arm, set_stereo_sep, plugin_param get/set
- **channels:** list, set_name, set_color, set_volume, set_pan, route_to_mixer, select, mute, solo, step grid read/write (bits + per-step pitch/velocity), trigger note (preview)
- **patterns:** list, select/jump, set_name, set_color, set_length, find_or_create_empty (if the API supports it)
- **playlist:** track set_name, set_color, mute, solo, select (clips are *not* writable, so use Lane C)
- **arrangement:** add time markers (section names), jump to marker
- **ui:** show window (piano roll/channel rack/mixer/playlist), focus, set hint message
- **general:** save undo point, get API version, get project title

---

## 5. Core engine (`fruityd`)

### 5.1 Ops layer
Every action is a typed `Op` (pydantic v2) with: `name`, `args`, `lane`, `min_api`, `reversible`, `describe()` (human sentence for the plan card). A **Plan** is an ordered list of ops plus generated artifacts (MIDI files, injection payloads).

### 5.2 FruityLang DSL (`docs/dsl.md`)
A tiny, readable language that is both the LLM's target and a power-user script format. Grammar in **Lark**. Example `examples/trap-starter.fruity`:

```fruity
session "Night Drive"
tempo 140
key F# minor
swing 54%

track drums   color tangerine  -> mixer 1..6
track 808     color berry      -> mixer 7
track chords  color blueberry  -> mixer 8
track lead    color lime       -> mixer 9

drums  use "trap/rolling-hats" bars 2
chords prog i VI III VII  rhythm half  voicing open  octave 4
808    follow chords  pattern "trap/808-bounce"
lead   motif from chords  density medium  range C5..C6

sections intro 8 | verse 16 | hook 8 | verse 16 | hook 8 | outro 8
mix    drums -3dB, chords pan wide, 808 mono
```

Rules: line-oriented, case-insensitive keywords, helpful error messages with caret position and a suggestion ("did you mean `voicing`?"). `fruity fmt` formats files. `fruity check` validates against the live FL capability table.

### 5.3 Natural language pipeline
```
input ─▶ fast router (regex/grammar for direct commands, offline, <10 ms)
      └▶ LLM planner (only if router misses) ─▶ DSL/ops ─▶ validator ─▶ plan card ─▶ execute ─▶ journal
```
- **LLM planner:** Anthropic API with **tool use / structured output**. The model may only emit FruityLang DSL or op JSON matching our schemas, never Python. Model ID is configurable in settings; API key is stored in the OS keychain (`keyring`). Include current FL state (tempo, key, channel/mixer names) as compact context.
- **Offline mode:** everything except free-form NL works without a key (router + DSL + templates).
- **Plan preview, always:** show what will change before execution ("Rename 6 channels · Route to Mixer 1–6 · Write 2-bar groove · Add 6 markers"). `Enter` runs, `Tab` edits the generated DSL, `Esc` cancels. Small, safe, reversible plans can auto-run if the user enables "Trust quick commands".
- **Ambiguity:** ask one short clarifying chip-question in the UI rather than guess ("Which 'bass'? 808 · Sub · Synth bass").

### 5.4 Music engine
Pure-Python theory module (no music21 dependency): scales/modes, roman-numeral → chords in key, voice leading (minimise movement), voicings (close/open/drop-2/spread), rhythms (whole…16th, triplets, dotted), swing, humanize (timing ± ticks, velocity curves), bassline followers (root, root-fifth, octave bounce, 808 glides), motif generator (seeded, so "regenerate" is reproducible and "variation 2" is stable). Output: `mido` MIDI files at FL's PPQ (verify, default 96) **and** injection payloads.

### 5.5 Template library (`templates/`)
- Format: YAML, **relative to key** (scale degrees, not absolute pitches) so every template transposes. Fields: `id, name, category, genres, bpm_range, bars, time_sig, tags, parts[]` with steps/notes, velocity, length, swing.
- Ship ~40 **original** templates (write them yourself; never copy commercial loops or copyrighted melodies): drums (trap, boom-bap, house 4-on-floor, UK drill, afrobeats, dembow/reggaeton, DnB, lo-fi), chord progressions (common pop/minor/dark/soulful sets by numeral), basslines, arps, melodic motifs.
- Users can **import a folder of `.mid` files**: auto-detect key/BPM/length, convert to template YAML, tag, and preview.
- Each template renders a **mini piano-roll thumbnail** (SVG) for the Deck.

### 5.6 FakeFL simulator
An in-memory model of an FL project (channels, mixer, patterns, transport, markers, step grids) that speaks the exact SysEx protocol over a virtual or in-process port. All integration tests run against it. It must reproduce the real API gaps (e.g., playlist clip ops raise `Unsupported`).

### 5.7 Samples
Indexer for user-chosen folders: file metadata, duration, **BPM & key estimation** (librosa, cached in SQLite), tags from filenames ("kick", "vox", "Fm", "140"). Natural-language search ("dusty 90 bpm snares"). Audition plays through the system output (not FL). Results are drag-out tiles.

### 5.8 Journal & undo
Every executed plan is stored (input text, DSL, ops, results, timestamps). Undo order: FL undo point first, then compensating ops for anything outside FL's undo. `fruity history`, `fruity undo`, and "Run again" / "Save as macro" from any history item.

---

## 6. The `fruity` CLI

Built with **Typer + Rich**, styled with the same design tokens (truecolor, graceful 16-color fallback, respects `NO_COLOR`). Fast to start (<200 ms; lazy imports).

```
fruity "make a lofi beat at 84 in D minor"   # NL (default command)
fruity status                                # link, API version, tempo, key, position
fruity play | stop | rec | tempo 128 | goto 17
fruity mixer 3 vol -6db | pan -20 | mute | route 10
fruity ch kick color tangerine | rename "Kick 1"
fruity run examples/trap-starter.fruity [--dry-run]
fruity templates list --genre trap | show trap/rolling-hats | import ~/MIDI
fruity gen chords "i VI III VII" --key "F# minor" --out chords.mid
fruity arrange "intro8 verse16 hook8" --markers --export ./parts
fruity samples index ~/Samples | find "vocal chop 140 F#m"
fruity macro save "session-setup" | macro run session-setup
fruity history | undo
fruity setup     # guided bridge install + connection test
fruity doctor    # diagnoses ports, script install, API version, permissions
fruity repl      # interactive mode with completion + live status line
```

Output style: one-line status header (`● linked · API 29 · 140 BPM · F#m · bar 17.2`), plan rendered as a compact tree, results with ✓ / ⚠ / ✗ and a single next-step hint on failure. `--json` on every command for scripting.

---

## 7. Design language: **"Pulp"**

Research basis for the direction:
- **Keyboard-first command palette** (Linear, Raycast, Superhuman): the universal Cmd/Ctrl+K pattern, grouped results, fuzzy matching, nested flows where the first Esc backs out one level.
- **Teenage Engineering-style constraint:** a small set of controls and states, playful but strict; colour as meaning, not decoration.
- **2026 dark-UI practice:** dark-first soft charcoals (not pure black), **borders and luminance instead of shadows** for hierarchy, and **translucent "glass" only on floating navigation chrome, never on dense data**. Purposeful micro-motion, full reduce-motion support, contrast checked in both themes.
- **AI as copilot, not autopilot:** visible, editable plans and always-available undo build trust.

### 7.1 Principles
1. **Get out of the way.** FL Studio is the instrument; FruityLang is the roadie. Small footprint, dismissable, never steals focus unless summoned.
2. **One accent, many fruits.** UI chrome is neutral; colour is reserved for musical *roles* and state.
3. **Show the plan.** Nothing irreversible happens invisibly.
4. **Feel the tempo.** Motion is synced to the project BPM. The app breathes with the music.
5. **Keyboard first, mouse friendly, drag native.**

### 7.2 Tokens (`app/src/lib/design/tokens.css`, mirrored in `core/fruitylang/cli/theme.py`)

```css
:root {
  /* canvas & surfaces: soft charcoal, luminance steps */
  --bg:        #0E0F12;
  --surface-1: #15171C;
  --surface-2: #1C1F26;
  --surface-3: #252932;
  --border:    rgba(255,255,255,.07);
  --border-hi: rgba(255,255,255,.13);
  --glass:     rgba(21,23,28,.72);   /* palette only; backdrop-filter: blur(24px) saturate(140%) */

  /* text */
  --text-1: #EDEEF0;  --text-2: #A1A6B0;  --text-3: #6B717C;

  /* the one accent */
  --juice:      #FF8A3D;              /* primary actions, focus ring, playhead */
  --juice-soft: rgba(255,138,61,.14);

  /* state */
  --live:  #B6F36A;   /* connected / playing */
  --rec:   #FF4D5E;   /* recording / destructive */
  --warn:  #FFC857;

  /* musical role colours (also pushed to FL channel/mixer/playlist colours) */
  --role-drums:  #FF9F43;  /* tangerine  */
  --role-bass:   #C86BFA;  /* berry      */
  --role-chords: #6B8CFF;  /* blueberry  */
  --role-lead:   #9BE15D;  /* lime       */
  --role-fx:     #4FD1C5;  /* mint       */
  --role-vocal:  #FFB4A2;  /* peach      */

  /* type */
  --font-ui:   "Geist", "Inter", system-ui, sans-serif;
  --font-mono: "Geist Mono", "JetBrains Mono", ui-monospace, monospace;
  --fs-11: 11px; --fs-12: 12px; --fs-13: 13px; --fs-15: 15px; --fs-20: 20px; --fs-28: 28px;
  /* numbers (BPM, time, dB) always use font-variant-numeric: tabular-nums */

  /* space & shape: 4px grid */
  --s1: 4px; --s2: 8px; --s3: 12px; --s4: 16px; --s5: 24px; --s6: 32px;
  --r-sm: 6px; --r-md: 10px; --r-lg: 14px;

  /* motion */
  --ease-out: cubic-bezier(.2,.8,.2,1);
  --t-fast: 120ms; --t-base: 180ms; --t-slow: 280ms;
}
@media (prefers-reduced-motion: reduce) { :root { --t-fast: 0ms; --t-base: 0ms; --t-slow: 0ms; } }
```

Also ship a light theme generated from the dark one; verify WCAG AA contrast for all text tokens in both themes (write a test).

### 7.3 Surfaces (exactly three)

**1. The Palette** (global hotkey, default `Ctrl+Shift+Space`, configurable, check for clashes with FL shortcuts)
- Floating glass bar, 640 px wide, centred-top; appears in ≤100 ms; FL keeps playing.
- Single input that accepts NL, DSL lines, or commands. Live ghost-text completion. Results grouped: *Suggestions · Commands · Templates · Samples · History*.
- Typing shows a **plan card** that streams in; `Enter` run · `Tab` edit DSL · `Esc` back/close · `⌘/Ctrl+Z` undo last.

**2. The Deck** (compact window, ~420×680, optional always-on-top, snaps to screen edge)
- **Status strip** (top, 36 px): link dot (`--live` / grey / `--rec` when recording), BPM, key, bar.beat position, a tiny **beat pulse** (accent dot that pulses on each beat at project tempo).
- **Now**: the current/last plan with per-op ✓ and an "Undo" ghost button.
- **Parts**: generated tiles (MIDI/audio) with SVG mini piano-roll or waveform, role colour edge, "▶ audition" and **drag handle → FL**. Hover: "Drag into Playlist or Channel rack".
- **Arrange**: horizontal section strip (Intro · Verse · Hook…) as proportional blocks; click to jump FL's playhead to the marker; drag to resize/reorder → updates markers & per-section exports.
- **Library**: templates & samples browser, filter chips (genre, role, BPM, key), keyboard navigable.
- Tab bar at bottom: Now · Parts · Arrange · Library · ⚙. Icons from **Lucide**, 1.5 px stroke.

**3. The CLI**: same tokens and voice (Section 6).

### 7.4 Signature details (what makes it "stunning" without clutter)
- **Tempo-synced micro-motion:** the beat pulse, the playhead line in the arrange strip, and plan-step check-ins land on beat subdivisions when transport is playing.
- **Role colour threads:** the colour you see on a FruityLang tile is the exact colour FruityLang writes onto the FL channel, mixer track and playlist track, so the two apps visually "click" together.
- **Generated-part reveal:** notes draw into the mini piano roll left-to-right in 280 ms on generation.
- **Empty states** teach: "Try: *set up a house session in A minor at 124*" as clickable chips.
- Sound design for UI is **off by default** (it's a music app; never make noise over the user's mix).

### 7.5 Voice & copy
Short, friendly, producer vocabulary. "Laid down 2 bars of rolling hats on *Hat 1*." Errors say what happened + one fix: "FL isn't answering. Is *FruityLang* enabled in MIDI Settings? [Open setup]". No exclamation-mark spam, no emoji in UI chrome.

---

## 8. Onboarding & setup (`fruity setup` + first-run wizard)

1. Detect FL Studio 21 install and **user data folder** (default `Documents\Image-Line\FL Studio`; allow custom).
2. Install `device_FruityLang.py` → `Settings\Hardware\FruityLang\` and `FruityLang Inject.pyscript` → `Settings\Piano roll scripts\`. Back up any existing files first.
3. Virtual MIDI ports: **Windows:** detect loopMIDI or Windows MIDI Services loopback endpoints; if missing, explain and link the install, then verify ports named `FruityLang Out` / `FruityLang In`. **macOS:** create virtual ports via rtmidi or guide IAC setup.
4. Guide the user in FL: Options ▸ MIDI Settings, enable input port with Controller type **FruityLang**, set matching port numbers for input/output. Show an illustrated checklist; poll until handshake succeeds.
5. Success moment: FL's hint bar says "FruityLang connected", the Deck's link dot turns lime, and the wizard offers one starter command.
6. Optional: Anthropic API key (skip = offline mode), sample folders to index.

`fruity doctor` re-runs every check and prints exact fixes.

---

## 9. Non-functional requirements

- **Latency:** direct commands ≤ 50 ms round-trip on the bridge; palette open ≤ 100 ms; LLM plans stream the first op within ~1.5 s.
- **Safety:** never overwrite `.flp` files; never delete user samples; destructive ops (clear pattern, delete markers) require confirmation; all file writes go to `~/FruityLang/` or a user-chosen export folder.
- **Privacy:** no telemetry by default. Only the NL text + compact project state is sent to the LLM, and settings explain exactly what.
- **Resilience:** FL restarting, ports disappearing, or the device script reloading must auto-recover without restarting FruityLang.
- **Quality:** Python: ruff, pyright (strict on `core/`), pytest with ≥85% coverage on `music/`, `dsl/`, `ops/`, `bridge/`. FL-side script: a py3.9 syntax check in CI plus a "no forbidden imports" lint. App: svelte-check, Playwright smoke tests for Palette and Deck.
- **Packaging:** Windows MSI/NSIS via Tauri bundler (primary), macOS DMG (secondary). The daemon is built with PyInstaller as a sidecar. GitHub Actions CI for lint/test/build.

---

## 10. Tech stack (decided; change only with a written reason in `docs/decisions.md`)

| Area | Choice |
|---|---|
| Core | Python 3.11+, uv, pydantic v2, Typer, Rich, Lark, mido + python-rtmidi, FastAPI + uvicorn (WebSocket), anthropic SDK, keyring, SQLite, librosa (samples), pyflp (experimental) |
| FL side | Python 3.9-compatible, stdlib only, no third-party imports |
| Desktop | Tauri 2, Svelte 5, TypeScript, Vite; plain CSS with tokens (no heavy UI kit); Lucide icons; Tauri plugins: global-shortcut, window-state, a native **drag-out** plugin (verify current options) |
| Fonts | Geist Sans / Geist Mono (OFL), bundled locally |

---

## 11. Milestones & acceptance criteria

**M0 · Ground truth (no UI)**
- Scaffold the repo; set up uv, ruff, pyright, pytest, CI.
- Produce `docs/fl-api-matrix.md`: every op in §4 marked ✓ / ✗ / version-gated for FL 21, sourced from the stubs/manual.
- ✅ Done when the matrix exists and each Lane-A op has a verified function or a documented fallback.

**M1 · Bridge**
- Protocol, `device_FruityLang.py`, rtmidi transport, FakeFL simulator, `fruity status|play|stop|tempo|goto|doctor`.
- ✅ Round-trip tests pass against FakeFL; a manual test plan lists exact steps for real FL 21.

**M2 · Ops + DSL + CLI**
- All v1 ops, Lark grammar, compiler, `fruity run --dry-run`, `fruity fmt/check`, journal + undo.
- ✅ `examples/trap-starter.fruity` compiles to a plan; executing against FakeFL produces the expected project state snapshot (golden test).

**M3 · Music engine + templates**
- Theory module, generators, 40 original templates, MIDI import, MIDI export, Lane B injection script + request flow.
- ✅ Property tests: every template transposes to all 24 major/minor keys and stays in range; generated MIDI opens cleanly in a MIDI parser.

**M4 · Natural language**
- Fast router, LLM planner with strict tool schemas, clarification flow, offline fallback.
- ✅ An eval set of ≥60 NL prompts (`core/tests/nl_eval.yaml`) with expected DSL; ≥90% exact/semantic match; zero cases where non-whitelisted ops are produced.

**M5 · Deck + Palette (the design milestone)**
- Implement Pulp tokens, Palette, Deck tabs, drag-out tiles, arrange strip, beat pulse, setup wizard.
- ✅ Screenshots of every screen in dark and light saved to `docs/screens/`; contrast test passes; Palette opens ≤100 ms; reduce-motion respected.

**M6 · Samples, macros, polish, packaging**
- Sample indexer & search, macros, PyFLP scaffold (flagged experimental), installers, README with GIFs, troubleshooting guide.
- ✅ Fresh-machine install → connected → 8-bar idea in under 2 minutes (scripted walkthrough in `docs/manual-test-plan.md`).

---

## 12. Out of scope for v1
Loading VST plugins, placing playlist clips programmatically, audio rendering/mixdown automation, stem separation, mobile app, cloud sync, multi-user collaboration. Keep a `docs/ideas.md` for these; revisit when Image-Line's API expands (design ops so new playlist functions can slot into Lane A later).

---

## 13. Start now
1. Confirm you understood the 4-lane strategy and the API gaps in a short summary.
2. Ask me **at most 3** questions only if something blocks M0 (e.g., Windows vs macOS dev machine, whether I have an Anthropic API key).
3. Then begin **Milestone 0**.
