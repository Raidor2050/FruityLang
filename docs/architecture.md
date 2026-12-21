# Architecture (from M2 on)

This is the shape the code takes from M2 onwards. Each choice was tested before it was picked;
the measurements are below and the decisions are D8–D14 in [decisions.md](decisions.md).
How the app and FL take turns, and in which order, is in [the rules](fl-rules.md).

```
 fruity (CLI)                      fruityd (daemon, one per user)                 FL Studio
 ┌──────────────────┐  HTTP POST   ┌──────────────────────────────────────┐ SysEx ┌───────────────────┐
 │ fast path:       │  /rpc +token │ FastAPI: /rpc (CLI), /ws (Deck)      │       │ device_FruityLang │
 │ stdlib only      ├─────────────▶│  ├ Executor (one plan at a time)     ├──────▶│  op registry      │
 │ (status, play,   │◀─────────────┤  │   └ BridgeClient → plan.run      │◀──────┤  plan.run batch   │
 │  tempo, run …)   │              │  ├ DSL: parse → AST → bind → Plan    │       │  saveUndo / undo  │
 │ slow path: Typer │              │  ├ Journal (SQLite) + undo           │       └───────────────────┘
 │ + Rich (help,    │              │  └ ProjectMirror (state pushes)      │
 │  rare commands)  │              └──────────────────────────────────────┘
 └──────────────────┘   auto-starts the daemon; `--fake` starts it on FakeFL
```

## 1 · Process model: the daemon always owns the ports (D9)

The CLI never opens MIDI ports itself after M2. `fruityd` holds them, so:

- one process owns the bridge, the journal and the project mirror. The Deck (M5) and the CLI see the
  same state and the same history.
- macOS virtual ports stay alive, so IAC buses are no longer needed (fixes the D7 cost).
- `--fake` starts the daemon on FakeFL, so fake state now **persists between commands** (fixes a
  known M1 issue).

The daemon writes `~/FruityLang/run/daemon.json` (`port`, `token`, `pid`, `version`). The CLI reads it,
checks the pid, and starts the daemon if it's missing (one-time cost: about 2 s, mostly FastAPI's
first import). Requests carry the token in a header; the server binds to 127.0.0.1 only.

## 2 · CLI startup: a stdlib fast path (D8, now decided)

Measured on the dev machine (Windows 10, best of 5):

| What | Time |
|---|---|
| `python -c pass` | 107 ms |
| `import typer` | 393 ms |
| `import rich.console` | 328 ms |
| today's `fruity version` (Typer + Rich) | 1,100 ms |
| stdlib client: socket + json, one HTTP POST to a local server | **165–185 ms** |
| HTTP round trip to FastAPI on localhost (median / p95, 200 requests) | 1.5 / 2.1 ms |
| `import fastapi, uvicorn` (daemon start only) | 1,700 ms (cold) |

The `fruity` entry point becomes a tiny stdlib module (`fruitylang/cli/fast.py`). It handles the
hot commands itself (`status`, `play`, `stop`, `rec`, `tempo`, `goto`, `run`, `undo`, `history`,
and NL text from M4), prints with plain ANSI using the Pulp tokens, and hands anything else to the
Typer app (`help`, `doctor`, `setup`, `templates`, and other rare commands). **Rejected:** keeping
Typer for everything (1.1 s), or older Typer (850 ms, still 4× over).

**Built (M2):** the real `fruity status` / `fruity tempo 128` take about 240 ms on this machine.
That's slower than the 165–185 ms spike, which ran `python script.py` without uv's `fruity.exe`
launcher (which imports `runpy`). See D8 for the breakdown; the < 200 ms target isn't met here yet.

## 3 · Plans run as one batch in FL (D10)

Every plan, including a single command, is sent as one `plan.run` request holding up to 64 steps.
The script runs them in order inside one callback, under one `general.saveUndo` point, and returns
a result per step. Measured against FakeFL with a simulated MIDI link (ordered, fixed one-way
delay), for an 80-step plan:

| One-way MIDI delay | 80 single calls | 1 batch |
|---|---|---|
| 2 ms | 478 ms | 10 ms |
| 10 ms | 1,758 ms | 26 ms |
| 25 ms | 4,161 ms | 56 ms |

An 80-step batch is 4.2 KB of JSON (19 frames), far under the 26.6 KB message limit. Bigger plans
are split into several batches, and only the first saves an undo point. **Rejected:** one round
trip per op (40–75× slower, and FL would see dozens of separate edits).

The script stops at the first failed step and reports it, then the daemon compensates the steps
that already ran (see §5), so a plan never leaves FL half-applied.

## 4 · DSL: Lark LALR, with a bind phase against live state (D11, D12)

`examples/trap-starter.fruity` with a draft grammar, best of 50 parses:

| Parser | Build | Parse | On the typo `voiceing` |
|---|---|---|---|
| **LALR** (contextual lexer) | 63 ms | **1.6 ms** | caret at 12:40, expected set lists `VOICING` |
| Earley | 35 ms | 34 ms | same caret, same expected set |

LALR wins: 20× faster with the same error quality. The "expected" set feeds a `difflib` match, so
we get "did you mean `voicing`?" for free. The parse tree was checked for the tricky tokens (`F#`,
numerals `i VI III VII`, a track named `808`, `-3dB`, pitch ranges `C5..C6`).

Compilation has three phases:

1. **parse:** text to AST (`dsl/ast.py`, pure data with source spans). `fruity fmt` prints the AST
   back out.
2. **check:** AST to IR, plus validation: unknown templates, bad numerals and ranges. It needs no FL;
   `fruity check` adds the live capability table when the daemon is linked.
3. **bind:** IR plus a `ProjectSnapshot` to a `Plan` of concrete ops with real indexes.
   `--dry-run` binds against the live snapshot, or a fresh FakeFL one when offline, and prints the
   plan without running it.

**Why a bind phase:** the FL API can't create channels. The only "create" function is
`patterns.clonePattern`. So `track drums` can't add a channel; it has to **claim existing ones**. Binding is
where that's resolved: a track first matches a channel by name (case-insensitive), then claims the
next unclaimed channels in rack order. A track routed to `mixer 1..6` claims six channels, one per
insert. If the project has too few channels, bind fails with an exact fix ("`drums` needs 6
channels and 2 are free. Add 4 in the Channel rack, or route to fewer inserts"). Binding to a
snapshot also makes the golden test deterministic.

## 5 · Ops are absolute, and every write returns what it replaced (D13)

- **Typed ops:** one registry, `ops/registry.py`, maps each name to a pydantic args model, its
  capability row, `describe()` and an inverse rule. Tests keep three lists equal: the registry, the
  device script's handlers and the Lane-A capability rows. The same models produce the JSON schema
  the M4 planner uses.
- **Absolute only:** the protocol has no toggles. "Mute" means `mute(on=true)`; FL's toggling setters
  stay inside the script (read, then toggle if different, as in D2). Running an op twice is
  therefore harmless, which makes compensation safe to repeat.
- **Writes return `before`:** each write step reports the value it replaced, such as
  `{"before": {"name": "Sampler"}}`. The daemon turns these into compensating ops, so it needs no
  extra read round trip and has no race between reading and writing.

## 6 · Journal and undo (D14)

The journal is a SQLite database at `~/FruityLang/journal.db` (stdlib `sqlite3`, WAL mode), written
only by the daemon. Each entry stores the input text, DSL, plan, per-step results with `before`
values, the FL undo position after the run, files written and timestamps.

`fruity undo` reverts the last plan:

Only plans from the current daemon session and the currently open FL project can be undone (D17).

1. **FL undo first,** but only when FL's undo history (`general.getUndoHistoryCount/Last`) is still
   where we left it. This means the user has edited nothing since, so FL's undo can't swallow their
   work.
2. **Then verify and compensate:** send the inverse ops. Every write reads first and skips FL when
   the value already matches, so only the values still wrong get written. Whatever FL's undo did or didn't cover (tempo, routing,
   markers), the end state matches `before`, and nothing is written twice.
3. Files the plan wrote under `~/FruityLang/` are moved to `~/FruityLang/trash/`, never deleted
   (from M3, when plans start writing files).
4. Markers can't be deleted through the API, so only FL's own undo removes them. The undo report
   says so.

FakeFL models FL undo as configurable coverage (all, partial or none). Tests run undo under all
three settings, so we don't depend on how FL really behaves; manual tests 2.7–2.9 record it.

## 7 · Open risks and how each is caught

| Risk | Caught by |
|---|---|
| A 64-step batch stalls FL's UI thread | Manual test: time `plan.run` in FL. Lower the cap if it's over ~30 ms |
| `saveUndo` doesn't group script edits in FL 21 | Manual test. Compensation already gives a correct undo |
| Fast-path startup creeps over 200 ms | A CI timing check on `fruity status --fake` (warn only; CI machines vary) |
| The DSL grammar gets ambiguous under LALR | Lark reports conflicts at build time, and a test builds the grammar |
