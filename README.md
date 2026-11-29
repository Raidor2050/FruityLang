# FruityLang

*Say what you want your track to be, and FruityLang sets up FL Studio for you, then gets out of the way.*

FruityLang is a companion app for **FL Studio 21** (Windows first, macOS second). It runs next to FL
and lets you control, lay out and arrange your project with natural language, a tiny DSL, a CLI and a
library of MIDI templates.

> **Status: Milestone 1 (bridge).** The CLI can link to FL Studio, report status, and drive the
> transport and tempo. See [CHANGELOG.md](CHANGELOG.md) and the [protocol](docs/protocol.md).

## Try it

```sh
cd core
uv sync
uv run fruity --fake status          # no FL needed: runs against the built-in FakeFL simulator
uv run fruity --fake tempo 142
```

With FL Studio 21 on Windows:

1. Install [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) and add two ports
   named **FruityLang Out** and **FruityLang In**.
2. Run `uv run fruity setup`. It installs the FL script and prints the three MIDI Settings steps.
3. Run `uv run fruity status`. FL's hint bar says "FruityLang connected".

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
```

---

Not affiliated with Image-Line. FL Studio is a trademark of Image-Line Software.
