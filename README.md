# FruityLang

*Say what you want your track to be, and FruityLang sets up FL Studio for you, then gets out of the way.*

FruityLang is a companion app for **FL Studio 21** (Windows first, macOS second). It runs next to FL
and lets you control, lay out and arrange your project with natural language, a tiny DSL, a CLI and a
library of MIDI templates.

> **Status: 0.4.0.** FruityLang Studio (drag-and-drop arranging and beats, live in FL), the
> FruityLang API v1, and Claude integration (MCP plus natural language in the Studio), on top
> of the DSL, CLI and undo. See [CHANGELOG.md](CHANGELOG.md), the [API](docs/api.md), the
> [language](docs/dsl.md) and the [architecture](docs/architecture.md).

## FruityLang Studio

Double-click `FruityLang.exe` (or run `fruity studio`). With FL open:

- **Library** (left): FL's synths, channel presets and samples. Drag a sound onto the channel
  rack to add it to FL, or onto a channel to replace that channel's sound.
- **Channel rack** (bottom): the selected pattern's steps.
  - Click or drag to paint, right-click to erase, scroll a step to set its velocity.
  - The dot previews the sound; the name opens the plugin in FL.
- **Playlist** (top): drag patterns from the strip onto tracks.
  - Drag a clip to move it, drag its edge to resize, Alt-drag to copy, right-click to delete.
  - Ctrl+scroll zooms; click the ruler to set where playback starts.
- **Transport**: Space plays or stops, Tab switches Song/Pattern, and the tempo field responds
  to drag, scroll or typing. FL plays everything live while you edit.
- **Ask Claude** (top bar): describe a change, for example "trap beat at 140, add an open hat".
  Your Claude Code session makes it through FruityLang's tools.
- Other keys: Ctrl+Z/Y undo/redo, N new pattern (Shift+N duplicates it), C toggles the CRT filter.

FL 21's scripting API can't place clips in FL's own playlist, so the Studio's playlist is the
arrangement. FL plays it through one looping "FruityLang Live" pattern. VSTs load once FL
has scanned and starred them (Options ▸ Manage plugins); they then show under Synths.

**Claude Code:** `claude mcp add fruitylang -- "<path>\FruityLang.exe" mcp` gives any Claude
session tools to read and change the open FL project (this repo's `.mcp.json` already does).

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

1. Install [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) (no setup needed in it).
2. **Close FL Studio**, then double-click `FruityLang.exe` (or run `fruity setup`). On first run it:
   - installs the FL script,
   - adds the **FruityLang Out** / **FruityLang In** ports to loopMIDI and starts it (minimised),
   - writes FL's MIDI settings (old values are backed up to `~/FruityLang/backups/`).
3. Start FL. FruityLang links by itself; FL's hint bar says "FruityLang connected".
4. Optional: `fruity autostart on` starts FruityLang at login, so FL links whenever it opens.

If you'd rather set FL up by hand (**Options ▸ MIDI Settings ▸ Refresh device list**):
- Input **FruityLang Out**: enable it, Controller type **FruityLang**, port 1.
- Output **FruityLang In**: port 1.
- Output **FruityLang Out**: its **own unused port** (e.g. 199). With no port, FL 21 gives it
  the script's port and loops its own replies, which can hang FL.

`fruity doctor` checks every step and says what to fix.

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
