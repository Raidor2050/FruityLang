# FruityLang

*Say what you want your track to be, and FruityLang sets up FL Studio for you, then gets out of the way.*

FruityLang is a companion app for **FL Studio 21** (Windows first, macOS second). It runs next to FL
and lets you control, lay out and arrange your project with natural language, a tiny DSL, a CLI and a
library of MIDI templates.

> **Status: Milestone 0 (ground truth).** Nothing runs inside FL yet. What exists today is the repo
> scaffold and the verified [FL API matrix](docs/fl-api-matrix.md). See [CHANGELOG.md](CHANGELOG.md).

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
uv run python -m fruitylang.ops.capabilities > ../docs/fl-api-matrix.md   # regenerate the matrix
```

---

Not affiliated with Image-Line. FL Studio is a trademark of Image-Line Software.
