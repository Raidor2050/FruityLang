# FruityLang

*Say what you want your track to be, and FruityLang sets up FL Studio for you, then gets out of the way.*

FruityLang is a companion app for **FL Studio 21** (Windows first, macOS second). It runs next to FL
and lets you control, lay out and arrange your project with natural language, a tiny DSL, a CLI and a
library of MIDI templates.

> **Status: Milestone 2 (ops, DSL, undo).** FruityLang can lay out a project from a script
> (tempo, track channels, mixer routing, names and colours, levels, markers), control every v1
> op, and undo what it did. Writing notes arrives in M3. See [CHANGELOG.md](CHANGELOG.md), the
> [language](docs/dsl.md) and the [architecture](docs/architecture.md).

## Try it

```sh
cd core
uv sync
uv run fruity --fake status          # no FL needed: runs against the built-in FakeFL simulator
uv run fruity --fake run ../examples/trap-starter.fruity --dry-run
uv run fruity --fake run ../examples/trap-starter.fruity
uv run fruity --fake history
uv run fruity --fake undo
uv run fruity --fake mixer 3 vol -6db
```

The first command starts `fruityd`, the background process that owns the FL link, in about 2 s.
After that, commands answer in a few hundred ms. `fruity daemon stop` stops it.

With FL Studio 21 on Windows:

1. Install [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) and add two ports
   named **FruityLang Out** and **FruityLang In**. Keep loopMIDI running.
2. Run `fruity setup` (or `FruityLang.exe setup`). It installs the FL script and prints the
   MIDI Settings steps.
3. In FL: **Options ▸ MIDI Settings ▸ Refresh device list**.
   - Input **FruityLang Out**: enable it, Controller type **FruityLang**, port 1.
   - Output **FruityLang In**: port 1.
   - Output **FruityLang Out**: **no port**; if it has one, FL loops its own messages.
   - Then close FL normally once so it saves these settings.
4. Run `fruity status`. FL's hint bar says "FruityLang connected".

FruityLang notices FL starting or quitting by itself, even when FL is minimised.

### Standalone exe

```sh
cd core
uv run python ../tools/build_exe.py      # -> dist/FruityLang.exe (~20 MB)
```

Double-click `FruityLang.exe` for a console: it starts the background daemon, waits for FL, and
gives a `fruity>` prompt. Run it with arguments (`FruityLang.exe run song.fruity`) to use it as
the CLI.

If anything is off, `uv run fruity doctor` says what and how to fix it.

## Layout

| Path | What |
|---|---|
| `core/` | Python 3.11+ engine: daemon `fruityd`, `fruity` CLI, DSL, music engine (managed with uv) |
| `fl/` | Code that runs **inside** FL Studio (Python 3.9, stdlib only) |
| `app/` | Desktop app (Tauri 2 + Svelte 5); arrives in M5 |
| `templates/` | YAML template library |
| `docs/` | API matrix, protocol, DSL, design, decisions, manual test plan |
| `tools/` | Dev checks, such as the FL-side lint |

## Development

```sh
cd core
uv sync
uv run pytest                 # includes the API-matrix checks against fl-studio-api-stubs
uv run ruff check .. && uv run pyright
uv run python ../tools/check_fl_side.py
uv run python ../tools/sync_fl.py     # after editing fruitylang/bridge/wire.py
uv run python -m fruitylang.ops.capabilities > ../docs/fl-api-matrix.md   # regenerate the matrix
FRUITY_UPDATE_GOLDEN=1 uv run pytest tests/test_golden.py   # accept an intended plan/state change
```

---

Not affiliated with Image-Line. FL Studio is a trademark of Image-Line Software.
