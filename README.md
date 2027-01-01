# FruityLang

**[See it move and download it](https://raidor2050.github.io/FruityLang/)** · the page's source is in `site/`.

*Make music by saying it, playing it or drawing it.*

FruityLang is a music studio for Windows and the Mac: a playlist, channel rack, piano roll, mixer, recording, its own
plugins and a VST3 host, on its own sound engine, with natural language on top. FL Studio isn't needed. A song can
be exported as audio, stems, MIDI or an FL Studio 21 project, and FL can be linked live if you want both.

> **Status: 0.38.0.** See [CHANGELOG.md](CHANGELOG.md), the [API](docs/api.md), the
> [design](docs/ui-design.md), the [language](docs/dsl.md) and the [architecture](docs/architecture.md).

## Install

**On Windows**

Run **Install FruityLang.exe** (in the [latest release](https://github.com/Raidor2050/FruityLang/releases/latest)).
It finds Claude Code, or installs it for the prompt. Tick "Link FL Studio live" only if you want FL to follow
along: that adds [loopMIDI](https://www.tobias-erichsen.de/software/loopmidi.html) from its maker. No admin rights otherwise.
The app isn't code-signed: if Windows warns, choose **More info**, then **Run anyway**.

**On a Mac** (macOS 14 or newer): download the [app for M chips](https://github.com/Raidor2050/FruityLang/releases/latest/download/FruityLang-Mac-arm64.dmg)
or [for Intel](https://github.com/Raidor2050/FruityLang/releases/latest/download/FruityLang-Mac-x86_64.dmg), drag FruityLang to
Applications and open it there. It isn't signed by Apple, so the first time choose **Open Anyway** under System
Settings, Privacy & Security. Other makers' plugins and the live link to FL Studio are for Windows only so far.
`.github/workflows/mac.yml` builds it on GitHub's Macs and adds it to every release.

Updates come from this repo's releases, under **Settings** in the Studio. To publish one, write its
section in CHANGELOG.md and run `uv run python ../tools/release.py 0.9.8` in `core/`;
`--folder` only refreshes the local "Install FruityLang" folder.

## FruityLang Studio

Double-click `FruityLang.exe`. That's all. [Claude Code](https://claude.com/claude-code), signed in, is only
needed for natural language.

- **Prompt** (open by default, Ctrl+K hides it): "trap beat at 140 with a dark bassline", "make
  bars 5 to 8 a breakdown", "remix ... as trance in the same key". The playlist's prompt works on
  the whole song; the rack, piano roll and mixer each have their own. **Take it back** reverses
  the whole request. "tempo 128" or "change the key to F minor" run at once, without Claude.
- **Make**: an orange asks what you want to make, one question at a time, and builds it with you from tab to tab:
  drums, chords, bass, tunes, your voice, the whole song and the mix. Each part is made up for you, or tapped, played, hummed or sung by you.
- **Views** (Ctrl+Tab, or 1 to 9 and 0): Playlist, Channel rack, Piano roll (chords, quantize, long notes,
  velocity, stays in key), Mixer (effects, every plugin control, automation), Plugins/VSTs and Record.
- **PAT / SONG** (left of Play, or L): the playlist, or round and round the pattern you picked.
- **Mix/DJ**: two decks for your own songs, set up for the Pioneer DDJ-200 or any controller. Songs are
  analysed on your PC in about a second each, kept in playlists, and Sync and the jog wheels work as in rekordbox.
  Your own clips and recordings are in the crate too. Passthrough puts the live sound of any app, or a microphone, on a deck.
  The 3D tab shows the decks in 3D, with a night sea, a rave or only stars around them.
- **MIDI controllers**: plug one in and it is set up. Ctrl+L links any knob to any other, and Write automation
  draws what you turn into the playlist.
- **Record**: your microphone, or an instrument played with your keys or a MIDI keyboard. Pick a
  track at the bottom, press the button (Space), and it lands there with its own mixer track.
- **Pitch**: an effect that puts a recorded voice on the right notes, gently or hard, in the key of your song. It also shifts,
  deepens, doubles and whispers, and sings harmonies with you. In Create, say "tune my voice".
- **Hear yourself** (right-click a mixer track, Hear my microphone here): your voice through that track, with every effect as
  you add it. Use headphones. It is never on by itself, and never part of an export.
- **Hum a tune** (H on a playlist track): it becomes notes in the song's key (each one the nearest in it), on the beat, played by
  your lead. Over a playing song they land where you sang them. **S** solos a track.
- **Analyzer** (the wave button on the Playlist): windows with notes, spectrum, spectrogram, hills, oscilloscope,
  stereo, loudness and tones of what plays, as many as you like. The studio ear, fetched once, makes the notes exact.
- **Song screen** (the arrow on the left edge): watch a song from YouTube, see its notes appear live, with its key, tempo and
  chords beside it, and send drums, bass, chords and a melody of FruityLang's own over them to the
  playlist, in any key. Songs you look up are kept as MIDI files in a library.
- **Arrange** (side panel): a genre starts with the layout its song was written with. Shuffle (any,
  short, medium or long), pick a form to copy, and edit the sections: drag, repeat, double, halve,
  shuffle, rename, remove or loop them. A song can hold several arrangements like FL's own (open,
  copy, new, rename, delete). **Hear five new ones** makes five so you can jump
  between them while they play, then **Use** keeps one.
- **Drums** (top of Arrange): 78 patterns in 13 genres. Hear one, click it, and each drum lands on a
  new track with its own mixer track, from the start arrow on.
- **Windows and devices**: VST windows, effects and audio clips open inside FruityLang, live, and
  take the mouse. They slide in from the left and minimize to a tab in the side panel or into the
  rack along the bottom (D). The rack shows a sound's instrument and effects left to right, with
  knobs, on/off, presets, fold and add effect, and the sounds you opened to pick and play.
- **Play with the computer keyboard** in every view (icon top left).
- **Loop** 4, 8, 16, 32 or 64 bars on the playlist, or drag the loop on the ruler.
- **Create**: say or type what to make, your own way, and it plays in a loop at once. Say "main playlist" and it works
  on the song itself: move, quantize, copy, swap, mute, or add a part there.
- **Loop session** (Record tab): a loop of 1 to 16 bars where each go becomes a layer, from keys,
  a MIDI keyboard or the microphone. The side panel becomes pads of the channel rack. Put it on
  the playlist when it's good.
- **Temps** (side panel): 35 templates for songs, recording, sessions, ideas, covers and finishing, with channels, mixer tracks and
  effects connected, first steps that tick themselves off, and your own.
- **Sounds** (B): 21 genres that write a new song at every press, with written songs you can hear before you start from one, free sample pools, your own samples, synths
  and effects. Drag them in.
- **Add channel** under the rack: audio clips, instruments, VSTs or your own file, with filters.
- **Right-click a channel or step** to fill every 2, 4, 8... steps from there.
- **Right-click a clip** to mute it; hold the button for its menu.
- **Snap** (G): the magnet above the tracks, from 32 bars down to 1/64. Shift drags freely.
- **Swap sounds**: in the rack, the arrows try similar sounds and the swap button lists them.
- **Key** (Y): move the whole song to another key or its relative. The original key is ringed.
- **Export**: MP3, WAV, FLAC, OGG, a file for each channel, MIDI, or an FL Studio project. FruityLang makes them
  itself while you go on working. **Open it in FL Studio** writes a new project and opens it there.
- **Live link with FL Studio** (Settings, off by default): FL has your song too, follows what you do, and what you
  change in FL shows up here.

Good to know:

- FL Studio's own plugins only exist in FL. FruityLang plays the nearest sound of its own for them; the exported FL
  project has the real ones.
- FruityLang doesn't download songs. It works from a MIDI file or recording you have. Listening to
  a recording gets the tempo right and the notes roughly right: treat them as a draft.
- Plugin pictures belong to their makers, so none are in this repo: the Studio saves them once from
  image-line.com and cymatics.fm's shop to `~/FruityLang/Plugin images`. A new VST file goes into
  your own VST folder, and nothing there is ever replaced or removed.
- Only the prompt uses Claude Code. The rest of the Studio, the CLI and the API run without it.
- VST3 plugins on this PC play in FruityLang. In FL they load once FL has scanned them.

**Claude Code:** `claude mcp add fruitylang -- "<path>\FruityLang.exe" mcp` gives any Claude
session tools to read and change the open song (this repo's `.mcp.json` already does).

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

The first command starts `fruityd`, the background process that plays the song, in about 2 s.
After that, commands answer in a few hundred ms. `fruity daemon stop` stops it.

For the live link with FL Studio 21 on Windows (switch it on in Settings first):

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
uv run python ../tools/build_exe.py      # -> dist/FruityLang.exe (~58 MB, brings its parts)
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

How released tracks are arranged is measured from [Raveform](https://mir-aidj.github.io/raveform/)
(Kim et al., CC BY 4.0) and the [Harmonix Set](https://github.com/urinieto/harmonixset) (Nieto et al.,
MIT), by `tools/measure_forms.py`.

Not affiliated with Image-Line. FL Studio is a trademark of Image-Line Software.
