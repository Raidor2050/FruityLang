# FruityLang API v1

`fruityd` (the daemon) plays the song, keeps FL Studio linked when that is switched on, and serves this API on `127.0.0.1` only.
Every route needs the daemon token from `~/FruityLang/run/daemon.json` (`port`, `token`):

- HTTP: header `X-Fruity-Token: <token>`
- WebSocket: `?token=<token>`

Replies are `{"ok": true, "result": ...}` or `{"ok": false, "error": {"code", "message", "hint"}}`.

```
GET   /api/v1/status                 link, FL version, tempo, position
GET   /api/v1/fl                     FL channels (index, name, color, mixer, muted, volume) + transport
POST  /api/v1/op                     {"op", "args"}: any op from `fruity ops`, journaled (undoable)
POST  /api/v1/undo                   undo FruityLang's last change
POST  /api/v1/transport/play         {"mode": "song"|"pattern", "start": bar, "pattern": id}
POST  /api/v1/transport/stop
POST  /api/v1/transport/tempo        {"bpm": 128}
PATCH /api/v1/channels/{i}           {"name","color","volume","pan","mute","solo","insert"} (undoable); "also": true with solo keeps the others soloed
POST  /api/v1/channels/{i}/editor    open the channel's plugin window in FL
POST  /api/v1/channels/{i}/preview   {"note": 60}: play a note on it
GET   /api/v1/studio                 the Studio arrangement (below)
GET   /api/v1/studio/look            {"song","base","opened"}: the song, the name of this copy, and how many songs were opened
PUT   /api/v1/studio                 replace it; FL updates live if playing; returns {"rev"}
PUT   /api/v1/studio?base=COPY       the same from a copy that may be old: what changed since is kept beside it ("merged"),
                                     and a song that isn't open any more is left alone ("other"). Answers the next "base"
GET   /api/v1/library                FL's synths, channel presets, samples, VSTs
POST  /api/v1/library/load           {"path"}: add a sound to FL's channel rack (new channel)
POST  /api/v1/create/say             {"text", "screen"?: "main", "about"?}: what was said, as commands ("then": the rest of the sentence)
POST  /api/v1/create/know            {"text", "screen"?, "pattern"?}: the answer to a question about music, with orders that do it
POST  /api/v1/create/talk            {"text", "pattern"?, ...}: what Create says back: an answer, a next step, and sounds that show it
GET   /api/v1/create/talk/sound      ?id=&take=: one of those sounds, as a WAV
POST  /api/v1/studio/next            {...what the page is showing}: how far the song is, and what to do next, in order
POST  /api/v1/create/tip             {"screen"?, "pattern"?, "skip"?}: what is worth tuning in the open song, with the change that does it
POST  /api/v1/create/ears            {"on"}: listen on the Create tab; words and commands come as "speech" events
GET   /api/v1/create/guide           everything that can be said, by kind
POST  /api/v1/create/sounds          {"part"?, "hints"?, "plugin"?}: the presets that fit, the best first
GET   /api/v1/create/words           the words you taught it; POST {"say", "do"} teaches, an empty "do" forgets
POST  /api/v1/create/write           {"part", "said"?, "hints"?, "sound"?, "channel"?, "pattern"?}: a tune that fits the loop
POST  /api/v1/create/whole           {"genre"?, "said"?, "pattern"?}: drums, chords, a bass and melodies at once
POST  /api/v1/create/key             {"to": "D minor" | "minor" | "+2" | "relative" | "original"}
POST  /api/v1/create/ready           {"from": channel | "sound", "knobs"? | "part"}: a channel to play by hand
POST  /api/v1/create/played          {"pattern", "channel", "notes": [[step, length, note, velocity]], "add"?, "grid"?}
POST  /api/v1/create/voice           WAV body, ?tempo&zero&bars&pattern&channel: your voice into the loop
GET   /api/v1/create/voices          every recorded voice, with its shape
POST  /api/v1/create/retime          {"tempo"}: recorded voices at another tempo, at their own pitch
POST  /api/v1/create/mix             balance what Create holds, and finish the master
POST  /api/v1/create/drums           {"pattern"?, "parts" | "groove": "house/Four on the floor"}
POST  /api/v1/create/change          {"pattern", "do": remove, louder, quieter, busier, simpler, sound, octave, mute, solo, fx, ..., "channels"}
POST  /api/v1/create/jam             Create's own playlist: {"do": new, find, part, times, name, move, remove, ...}
POST  /api/v1/create/send            {"start"?, "pattern"?}: one loop, or all of Create's sections onto the playlist
GET   /api/v1/make                   what the Make tab asks: kinds of songs, their styles, how one can feel
POST  /api/v1/make/begin             {"kind"?, "style"?, "said"?: "a dark trap beat with bells"}: an empty loop, and the parts to make
POST  /api/v1/make/part              {"pattern", "style", "part", "feel"?, "channel"?, "not"?}: one part that fits the loop, or another one
POST  /api/v1/make/arrange           {"pattern", "kind", "long": loop | short | full, "steps"?, "instead"?}: the loop as a whole song
GET   /api/v1/dj/sources             the programs a deck can play live
WS    /api/v1/dj/live                ?source=app:<pid>|pc&dim=0|1: that sound as it plays, 16-bit stereo, and its beat as JSON
GET   /api/v1/dj/crate               Mix/DJ: every song with its tempo, key, phrases and cues, layouts, what is being made
POST  /api/v1/dj/add                 {"paths"}: music files or folders into the crate; "dj" events say when each is ready
POST  /api/v1/dj/file?name=          a music file as the body
GET   /api/v1/dj/songs               songs saved in FruityLang; POST /dj/song {"path"?} puts one (or the open one) in the crate
POST  /api/v1/dj/dream               {"after"?, "genre"?, "tempo"?, "move"?}: a new song that mixes with that one
PATCH /api/v1/dj/track/{id}          {"cues", "key", "tempo", "first", "down", "phrases", "stars", ...}; GET reads, DELETE takes out
GET   /api/v1/dj/sound/{id}          16-bit stereo at 44.1 kHz, ?part=drums|bass|vocals; /dj/wave/{id} is its picture
POST  /api/v1/dj/split/{id}          {"fetch"?}: a song's drums, bass and voice apart
POST  /api/v1/dj/tape                {"do": "start", "rate"} then /dj/reel with sound, then {"do": "stop", "tracks"}
PUT   /api/v1/dj/layouts             {"chosen", "own"}: controller layouts; POST /dj/lights {"rows": [[status, note, value]]}
POST  /api/v1/assistant              {"prompt"}: natural language, run by your Claude Code session
WS    /api/v1/live                   realtime events (below)
WS    /api/v1/levels                 the computer's sound, 40 times a second: 16 bands, loudness, beat (18 bytes)
WS    /api/v1/analyzer               ?source=app|song|video|pc&notes=1: what plays, as 16-bit stereo at 44.1 kHz, with its notes, beat and key (below)
GET   /studio                        the Studio UI (static; token goes in the URL fragment #t=)
```

## Studio arrangement

```json
{
  "patterns": [{"id": "p1", "name": "Beat", "color": "#9dff5c", "bars": 1,
                "rows": {"0": [100,0,0,0, 100,0,0,0, 100,0,0,0, 100,0,0,0]}}],
  "lanes": [{"name": "Drums", "mute": false}],
  "clips": [{"id": "c1", "pattern": "p1", "lane": 0, "start": 0, "bars": 4}],
  "loop": true
}
```

`rows` keys are channel indexes (0-based, as text); values are velocities per step
(0 = off, 1-127 = on), 16 steps per bar. `start` and `bars` count bars from 0.
A pattern's `lens` (`{"0": 12}`) says how many 16ths a sound runs before it repeats. The repeats are
written out in `rows`, `notes` and `roll` as well, so nothing that plays a pattern has to know about it.

**How FL plays it**, with the live link on and FL set to play. FL 21's scripting API can't place playlist clips, so FL plays one 2-bar
pattern named "FruityLang Live" on loop (pattern mode), and the daemon rewrites the half that
isn't sounding with the next song bar. Each rewrite has a whole bar to land, so timing holds
at any tempo.

## Realtime events (`/api/v1/live`)

| event | when | fields |
|---|---|---|
| `hello` | on connect | `api`, `version` |
| `state` | FL's state changed | `data`: playing, tempo, ticks, pattern, counts |
| `linked` / `unlinked` | FL linked or quit | |
| `player` | play/stop, each new bar | `playing`, `mode`, `bar`, `length`, `pattern` |
| `tick` | ~30 times a second while playing | `bar`, `frac` (0-1 through the bar) |
| `project` | the arrangement changed (any client, Claude included) | `rev` |
| `mic` | hearing yourself went on or off, or its track, microphone, gain or state changed | as `GET /mixer/mic`; also `type`: `mic` |

## Claude (MCP)

`fruity mcp` serves the same abilities to a Claude session over MCP (stdio):

```
claude mcp add fruitylang -- "C:\path\to\FruityLang.exe" mcp
```

This repository's `.mcp.json` registers it for Claude Code sessions opened here. Tools:
`fl_status`, `fl_snapshot`, `fl_channels`, `fl_run_script`, `fl_op`, `fl_ops`, `fl_undo`,
`fl_history`, `studio_get`, `studio_set`, `studio_play`, `studio_stop`, `sounds_search`,
`sound_load`. Changes go through the journal, so `fl_undo` (or `fruity undo`) reverts them,
and an open Studio window updates live.

## Added in 0.43.0

| Route | What it does |
| --- | --- |
| `GET /mixer/mic` | Hearing yourself: the microphone through a mixer track's effects, to the speakers. `{"on", "track", "mic", "name", "gain", "state", "level", "ms", "why"}`. Cheap enough to ask ten times a second. With `?list=1` also `mics`: `[{"id", "name"}]`, the computer's usual one first. |
| `POST /mixer/mic` | `{"on"?, "track"?, "mic"?, "gain"?}`. `track` is the mixer's own number, 0 the master; while it is on, another track takes it over. `mic` is an `id` from `mics` or a name, also as a browser writes it; `""` is the computer's usual one. `gain` in dB, -40 to 24. Answers as `GET` does, with `mics`. |

`state` is `off`, `opening`, `on`, or what went wrong: `howl` (it began to howl), `moved` (the sound went to
other speakers), `none` (no microphone), `denied`
(the computer doesn't allow it) or `lost`. After any of those five `on` is false, the microphone is closed, and
`why` says in a sentence what to do. `why` is also there when FL Studio plays the song, when the track went away, and, while it is on,
when the chosen microphone isn't there and the usual one is used. `level` is the loudest since the last look, 0 to 1,
`ms` the time from the microphone to the speakers, and `mic` is `""` for the usual microphone.

It is never saved in a song and never in an export. It is off at the start, and goes off when another song is opened, when its
track goes, when FL Studio plays, and when the last window or page closes. The chosen microphone and its gain are
remembered.

## Added in 0.29.0

| Route | What it does |
| --- | --- |
| `GET /studio/start?genre=`, `POST /studio/start` | A blank song's first steps: a small kit and sounds for chords; then `{"genre", "tempo", "bars"?, "hits": {"kick": [[step, velocity]]}, "chords"?, "keys"?}` onto the playlist. |
| `POST /studio/bounce` | `{"clips": [id]}`: clips of notes become audio, on the same mixer tracks. Returns `clips` and `skipped` (already audio). |
| `POST /studio/fit` | `{"clips": [id], "tempo"?: "song" or "own", "key"?: "song" or "own", "above"?: true}`: clips in the playlist's tempo and key, in the ones they were made in, or as the clip on the track above. Returns `told`: what each is in now. |
| `GET /files?path=` | A folder of this PC: `folders`, `files` (sounds and MIDI only), `up`, and `places` to begin. |
| `GET /files/shape?path=` | What a file looks like: `peaks` of a sound, `notes` of a MIDI file, `seconds`. |
| `GET /files/audio?path=` | Hear it before it's used. A MIDI file is played on the sounds it would get. |
| `POST /files/use` | `{"path", "lane"?, "start"?}`: onto the playlist. A sound's clip is as long as the sound. |

## Added in 0.5.0

| Route | What it does |
| --- | --- |
| `POST /studio/edit` | `{"edits": [...]}`: small edits, all or none. Returns `changed` ids. |
| `GET /studio/analysis` | `key`, `energy` per bar, `peaks_db`, `findings` (`text` and a `prompt` that fixes it). |
| `POST /studio/midi?name=&start=&lane=` | Body: a `.mid` file. Returns `parts`, `clips`, `tempo`, `unplaced`. |
| `POST /library/import?name=&replace=` | Body: an audio file. Kept in `~/FruityLang/Samples`, added to FL, or put in place of channel `replace`. |
| `POST /assistant` | `{"prompt", "focus"?, "model"?: "fast" or "deep"}`. Returns at once; follow the events. |
| `POST /assistant/cancel`, `/revert`, `/forget` | Stop; take the last request back; new conversation. |
| `POST /system/start` | Keeps FL's side set up while a Studio is open. Returns `checks` and `next`. |
| `POST /system/open_fl`, `/get_loopmidi`, `/get_claude` | What the Studio's button does. |

Edits: `{"do": "pattern", "id", "name", "color", "bars", "rows", "notes"}`, `delete_pattern`,
`{"do": "clip", "id", "pattern", "lane", "start", "bars"}`, `delete_clip`, `clear_clips`,
`{"do": "lane", "index", "name", "mute", "solo", "color"}`, `{"do": "loop", "on"}`. Rows are velocities or text
(`x` 100, `X` 120, `o` 60, `.` rest). Notes are MIDI numbers or FL names (`C5` = 60). Short rows repeat.
For the rack: `{"do": "remove_channel", "index"}`, `copy_channel`, `{"do": "move_channel", "index", "to"}`: its notes
and links go along. For the mixer: `{"do": "move_effect", "insert", "slot", "to_insert", "to_slot"}` and
`copy_effect`. `{"do": "song", "swing": 0.3}`: every second 16th late.

```json
{"edits": [
  {"do": "pattern", "id": "b", "name": "Beat", "rows": {"0": "x...x...x...x...", "2": "..x."}},
  {"do": "clip", "pattern": "b", "lane": 0, "start": 0, "bars": 8}
]}
```

The analyzer's socket sends sound as binary messages and the rest as JSON: `{"from", "now", "notes"}` (they take the
place of the notes since `from`), the same with `"fine"` and `"to"` (the studio ear's, for that stretch), `{"far"}` (0 to 1, or -1)
while it goes over a part, and `{"tempo", "bar", "key"}`. Send `{"notes": false}` for sound alone, or `{"precise": [from, to]}` to
have a part gone over.

New live events: `hum` (`pattern`, `fixed`: how many notes the studio ear put right), `assistant` (`phase`: `start`, `step`, `done`, `error`), `meter` (`levels` per
mixer insert, while playing) and `system` (`checks`, `next`).

## Added in 0.6.0

| Route | What it does |
| --- | --- |
| `GET /templates` | Genres that write a whole song, the two written `songs` of each, and who made the free sounds. |
| `GET /templates/{name}/hear` | A few bars of one of those songs, as an ogg file. |
| `POST /project/new` | `{"genre"?, "key"?, "tempo"?, "chords"?, "name"?, "seed"?, "score"?}`: a new song, another one each time. `seed` gives the same one again; `score` is the name of one of the genre's written songs. |
| `GET /temps` | The templates by kind, with tracks and sections, and your own (`mine`). |
| `POST /temps/start` | `{"id", "genre"?, "full"?, "seed"?}`: a new song set up from a template. `genre`: whose sounds; `full`: with music in it. |
| `POST /temps/mine` | `{"name", "notes"?}`: the open song as a template of your own, without its recordings. `DELETE /temps/mine/{id}` throws one away. |
| `GET /project`, `/project/list` | Is this song open and current in FL; songs you can open. |
| `POST /project/save` | `{"name"?, "replace"?}`: saves the song as `~/FruityLang/Songs/<name>.flang`. Another name makes a file of its own; `exists` in the answer means another song is called that and nothing was written. `GET /project` has `song`: `{"path", "changed"}`. |
| `POST /project/load` | `{"path"}`: a saved or kept song or an `.flp`, which is read and never changed. |
| `POST /project/open` | Writes a new `.flp` and opens it in FL. |
| `POST /project/file` | `{"path", "do": "rename" \| "copy" \| "delete" \| "restore", "name"?}`: a saved song's file. A deleted one is kept in `Songs/Deleted`. |
| `POST /project/export` | `{"formats": ["mp3", "wav", "ogg", "flac", "mid", "flp"], "stems": false}`: files in `~/FruityLang/Exports`, made by FruityLang. The sound goes on until its echoes have died away. `"stems": true` adds a file for each channel, without the master's effects: together they are the song before mastering. `"pattern"`: the id of one pattern instead of the song. `"quality"`: `cd` (44.1 kHz, 24 bit), `video` (48 kHz) or `studio` (96 kHz, WAV in 32-bit float). `"loud"`: `mix` (as you hear it), `stream` (-14 LUFS) or `loud` (-9 LUFS), true peaks under -1 dB. `"by": "fl"` has FL render the audio instead: it closes for that, and without `"close": true` it refuses while FL is open. `"bars": [4, 8]`: only 8 bars, from bar 5. |
| `POST /project/export/cancel` | Stops the export that runs and removes what there is of it. Returns `stopped`. |
| `GET /keyboards` | `{"native", "names"}`: MIDI keyboards the sound engine listens to. Over the live socket, `{"do": "midi", "to": <channel>, "away": false}` says what they play, and `{"event": "midi", "to", "rows": [[ms ago, status, note, velocity]]}` tells what was played. |
| `GET /controllers`, `PUT /controllers` | `{"links": [...], "devices": {name: {"auto", "take"}}}`: MIDI controller links that work in every song. A link is `{"id", "dev", "kind": "cc"\|"note"\|"bend"\|"prog"\|"start", "ch", "n", "to", "lo", "hi", "curve", "smooth", "take", "turns", "press"}`. `to` is what it moves: `mix:1:volume`, `ch:0:pan`, `knob:ch:0:<id>`, `knob:fx:1:0:<id>`, `sel:1` (first main knob of the lit sound), `do:play`. Links of one song are `links` in the song itself. |
| Live socket | `{"do": "level", "to": "mix:3:volume", "v"}` is heard at once and not saved. `{"do": "midi-own", "ports": [{"still", "rows": [[status, number]]}]}` keeps linked controls from playing notes. `{"do": "light", "port", "rows"}` lights a controller's buttons. |
| `PATCH /settings` | Also takes `"live"` (the live link with FL Studio, off by default) and `"speaker"` (an `id` from `speakers`, or `""` for Windows' choice). |
| `GET /rack`, `GET /mixer` | Instruments; inserts with levels and effects. |
| `GET /plugins?query=&kind=` | Every effect and instrument FL can load. |
| `GET /plugins/all?refresh=` | Each plugin once, with its preset count and whether it is a VST, and the VSTs FL has not scanned. |
| `GET /plugins/art?name=&path=` | A plugin's picture. `POST` one (PNG, JPG, WebP, GIF) to choose your own, `DELETE` to go back. |
| `POST /plugins/add?name=&kind=` | Body: a .vst3, .dll, .fst or .zip called `name`. Put where FL looks; never replaces a file. |
| `GET /plugins/params?index=&slot=&find=` | A plugin's controls. `slot` -1 is a channel's synth. |
| `POST /plugins/param` | `{"index", "slot", "param", "value": 0..1}`. |
| `POST /studio/key` | `{"to": "F# minor", "+2", "relative" or "original"}`. |
| `POST /rack/{index}/pitch` | `{"semitones"}`: same length, new pitch. |
| `GET /songs/find?query=` | Your own MIDI and audio files for a song. |
| `GET /songs/lyrics?title=&artist=&seconds=` | The song's words from LRCLIB, to read along: `kind` (`timed`, `plain`, `instrumental` or empty), `lines` as `[second or null, words]`, and its `album`. Shown, never kept. |
| `GET /songs/midi?title=&artist=&video=` | MIDI files that say they are a song: `results` (from BitMidi, the Mutopia Project and this PC), `audio`, the user's own recordings of it, and `checked`, the file already found to be right for that YouTube video. |
| `POST /songs/midi/check` | `{"title", "artist", "video", "tempo"?, "spots": [{"heard", "t"}]}`: compares the likeliest files with what was heard and keeps the best one that is right: `found`, `song`, `row`, `at`, `shift`, `sure`. `found` is false when none is. |
| `POST /songs/midi/read` | `{"id", "name", "path"?, "title", "artist"}` from a result: its parts, notes, tempo, key and `chords` as `[sixteenth, name]`. A file from BitMidi is fetched here and kept. |
| `POST /songs/midi/hear` | `{"seconds"}`: listens to what the PC plays (not the microphone) and keeps numbers to match with, no sound. |
| `POST /songs/midi/match` | `{"id", "spots": [{"heard", "t"}]}`: where the file fits the video: `at`, `shift` (semitones) and `sure` (0 to 1). |
| `POST /songs/midi/send` | `{"id", "title", "artist", "at", "shift", "parts"?, "use_tempo"}`: the file on four tracks of the open song. Also puts stems there. |
| `GET /analyzer/ear` | The studio ear: `here`, `able`, `size`, `busy`, `part` (0 to 1) and `why`. `POST` fetches it, once (28 MB). |
| `POST /analyzer/keep` | `{"notes": [[start, end, pitch, velocity, part, sure]], "tempo"?, "bar"?, "key"?, "shift"?, "snap"?, "parts"?, "name"?, "fine"?}`, in seconds: what the analyzer heard, tidied up, on free tracks of the open song. |
| `GET /songs/stems` | How far the splitter is. `POST {"path", "title", "artist", "fetch"?}` splits a recording (`fetch` allows the 166 MB download), `DELETE` stops it. Progress: `stems` events. |
| `POST /songs/stems/file?name=` | A recording from the user's PC as the body, kept for splitting. |
| `GET /songs/lookup?q=` | YouTube's results for words or a link: `results` (title, artist, video, length, views, and the key, tempo and chords that are known). |
| `GET /songs/next?video=` | What YouTube plays after a video. |
| `GET /songs/facts?title=&artist=` | Key, tempo, time, year, genres and chords from what was kept or listed. Never asks Claude. `POST` with `key` or `tempo` keeps the user's own. |
| `POST /songs/look` | `{"title","artist"}`: the user's own Claude searches the web for what is missing, about half a minute. The answer is kept. |
| `POST /songs/preview` | The parts as notes, without touching the song. Takes what `/songs/sketch` takes. |
| `POST /songs/sketch` | Send to Playlist: `{"title","artist","key","to","tempo","chords","genre","parts":["drums","bass","chords","melody"],"bars","start","video","use_tempo"}`. Adds new patterns on free tracks of the open song, each with `source` (the song it came from). |
| `GET /songs/library` | The MIDI library, newest first. `POST` a song to keep it, `DELETE ?name=` to take it out. |
| `POST /songs/import` | `{"path"}`: MIDI or a recording, as editable notes. |
| `POST /studio/listen?name=&tempo=` | Body: a recording. The same, for a dropped file. |
| `POST /system/repair_ports` | Restarts loopMIDI when a port has stopped passing messages. |

`assistant` events carry no cost: requests run on the user's Claude subscription.
Each of these has a CLI command (`fruity --help`) and an MCP tool.

## Added in 0.8.0

| Route | What it does |
| --- | --- |
| `POST /record/ready` | `{"start": bar}`. Brings FL up to date and its tempo to the song's. Returns `backing` (`fl`, `studio` or `none`), `fl` (can FL sound this song's channels) and `tempo`. |
| `POST /record/audio?lane=&start=&bars=&insert=&clean=` | Body: a WAV that starts on its first beat. Makes a channel, a mixer track (the next free one without `insert`), a pattern and a clip. With `clean=true` the room's noise is taken out (`cleaned`: how many dB), and the take as it was is kept beside it; `noise` (dB, 15) and `low` (Hz, 45) say how much. `sound` puts a VoiceNox preset on the take's own mixer track. |
| `POST /record/raw` | `{"clip", "raw": true}`: a cleaned take as it was recorded; `false` brings the clean one back. |
| `POST /record/check` | Body: a WAV of a few seconds of the microphone, with a pause and some talking. `ok`, `say`, `tips`, `floor` and `peak` in dB, and `hum` (50, 60 or 0). Nothing is kept. |
| `POST /record/hum?lane=&start=&tempo=&zero=&free=` | Body: a WAV of a hummed or sung tune. Its notes, in the song's key and on its grid, become a clip on that track. `zero` is when bar `start` begins, in seconds of the recording; with `free=true` any beat, and the first note is the first beat. The WAV isn't kept. |
| `POST /record/notes` | `{"channel", "notes": [[step, length, note, velocity]], "lane", "start", "bars", "insert"?, "more"?}`: a pattern and a clip. `more` is `{channel: notes}` for what other channels played in the same take. |
| `POST /record/mixer` | `{"clip", "insert"}`: the mixer track that take goes to; 0 is a new one. When other patterns play the same sound, the take gets a copy of it (`copied` names it) and they stay as they were. |
| `POST /transport/play` | Also takes `"once": true`: stop at the end even if the song loops. With `"hold": true` it only gets ready, and `POST /transport/go` starts it on time. |
| `POST /system/mic_settings` | Opens Windows' microphone privacy page. |

Both return `clip`, `pattern`, `lane`, `name`, `channel` and `insert`. If the track has a clip there,
the next free one is used.

The live socket also listens: `{"do": "note", "index", "note", "velocity"}` plays a channel in FL,
and velocity 0 lets the key go. Keys still held when the socket closes are let go.

## Added in 0.9.1

| Route | What it does |
| --- | --- |
| `POST /studio/edit` | `{"do": "strip", "insert", "mute"?, "solo"?}`: while anything is soloed, the rest is silent (the master can't be). A clip's `pattern` can be a name when only one pattern is called that. |
| `GET /mixer` | Strips also say `muted` and `solo`. |
| `POST /record/audio` | A take with nothing in it is refused instead of kept. |
| `POST /library/import` | Refuses a file that isn't a sound. |
| `POST /studio/midi` | `remarks`: what the Studio couldn't keep (a tempo change, a time signature other than 4/4). |
| `POST /project/new` | `name` also works without a `genre`. |

Every refusal, a body of the wrong shape or an unknown address included, is now
`{"ok": false, "error": {"code", "message"}}` with the reason as a sentence. `POST /undo` takes back
what was done to FL (tempo, levels, scripts). Edits to the song are undone in the Studio (Ctrl+Z).

## Added in 0.10.0

| Route | What it does |
| --- | --- |
| `POST /studio/mix` | Finish the mix: measures every part, sets its volume, gives it an EQ, holds the bass and masters the song. Progress: `job` events. One undo. MCP: `song_mix`. |
| `POST /studio/genre` | `{"genre", "seed"?}`: listens to the open song (key, a chord a bar, tempo, which parts there are) and adds what the genre has and it doesn't, on new tracks. Nothing is replaced; another genre's beat and bass that nobody changed are muted. Answers with `added`, `found` (`key`, `chords`, `bars`), `clips`, `lanes`, `muted` and `tempo` as `[before, after]`. MCP: `song_genre`. |
| `GET /suite` | FruityLang's own plugins: `id`, `name`, `kind`, `params`, `presets`, `look`. They play in the app without FL. |
| `POST /suite/try`, `DELETE /suite/try` | `{"plugin", "preset", "knobs"?}`: hear one without putting it in the song, and stop. |
| `POST /suite/tines?rate=&step=` | The body is a kalimba recording (32-bit floats, one channel). Returns `notes` (`[start, length, note, velocity]` in seconds), `cents` (how it is tuned) and `step` (the player's own sixteenth). |
| `GET /suite/scope?at=` | 32-bit floats: left and right level, the beat, eight facts about the sound, then its last 512 samples. |
| `POST /record/hum/voice` | `{"clip", "split"?}`: a hummed clip plays its notes or its recording. With `split` the notes stay and the recording gets a track of its own. |
| `GET /fl/traffic` | `?seconds=`: what went to FL: messages a second, how long FL took for each kind, how long the slowest waited, and how many knob values never had to be sent. See [the rules](fl-rules.md). |

## Added in 0.9.7

| Route | What it does |
| --- | --- |
| `POST /transport/mode` | `{"mode": "song" \| "pattern"}`: FL's own song/pattern switch. A click on it in FL comes over the live socket as `{"event": "mode", "mode"}`. |
| `GET /studio/drums` | `?genre=&sounds=kit\|song`: the drum patterns of a genre (the song's own without one). Each has `id`, `name`, `bars` and `parts`: `name`, `color`, `volume`, `sound`, and `hits` as `[step, velocity]`. |
| `POST /studio/drums` | `{"id", "start"?: bar, "bars"?: 0 for the loop or the end of the song, "sounds"?: "kit" \| "song"}`: puts it on new tracks, one for each drum. Answers with the new `lanes`, `clips` and `patterns`. |
| `POST /transport/play` | With `"mode": "pattern"`, FL plays its own copy when the pattern has chords, held notes, swing or rolls; plain steps go to the live player, which follows edits. |
| `GET /library/audio` | Always answers with audio a browser can play, whatever way FL packed it. |

## Added in 0.9.0

| Route | What it does |
| --- | --- |
| `GET /studio/arrange` | `?genre=`: the open arrangement's sections; `real`, how released tracks of the genre are arranged (with how many, and by whom they were measured); `forms`, our own ideas. |
| `POST /studio/arrange` | `{"how": "shuffle", "form"?, "genre"?, "length"?: "short" \| "medium" \| "long"}`; `{"how": "new" \| "copy" \| "keep"}`; `{"how": "open" \| "rename" \| "delete", "id", "name"?}`; or with `"section"` (0-based): `{"how": "move" \| "repeat" \| "double" \| "halve" \| "remove" \| "rename" \| "shuffle", "section", "to"?, "name"?}`. A song holds several arrangements. |
| `GET /studio/tryouts` | State of "Hear five new ones". |
| `POST /studio/tryouts` | `{"form"?, "length"?, "seed"?}`: five arrangements loaded into FL together. |
| `POST /studio/tryouts/{i}/play` | `{"bar"?}`: jump to arrangement `i`. |
| `POST /studio/tryouts/{i}/use` | Keep arrangement `i`. |
| `DELETE /studio/tryouts` | Done: go back to the song as it was. |
| `POST /faces` | `{"channel"}` or `{"insert", "slot"}`: opens that window in FL, to be shown elsewhere. `GET /faces/{id}?seen=&front=` is its picture: width and height (4 bytes each, little end first), then BGRX pixels, with its mark in `X-Mark`; 204 when it still looks as `seen` says, 410 once closed. `DELETE /faces/{id}` closes it, `POST /faces/{id}/front` shows it in FL. |
| `POST /plugins/preset` | `{"index", "slot": -1 for a channel, "by": 1 \| -1}`: the next or previous preset. |
| `POST /transport/play` | Also takes `"loop"`: how many bars to repeat from the start bar. |
| `POST /transport/play` | Also takes `"into"`: how far into the first bar to start, 0 to 1, when FL plays its own playlist. |
| `POST /transport/seek` | `{"bar": 4.5}`: carry on from there while it plays, in the song or in the pattern that goes round. `"moved": false` means play from there instead. |
| `POST /transport/metronome` | `{"on": true}` or `false`: a click on every beat. `"loud"`: 0 to 1, how loud it is. |
| `GET /faces/{window}` | Also takes `band=1`: a third number, the first row, then only the rows that changed since `seen`. |
| `POST /faces` | Also takes `"name"`: the channel's or insert's name, so FL needn't be asked for it. |
| `POST /studio/edit` | `{"do": "loop", "on", "start", "bars"}` sets the playlist loop (4, 8, 16, 32 or 64 bars). |

The live socket also listens for `{"do": "mouse", "id", "what", "x", "y", "by"?}` (the mouse, sent to an open
plugin window) and `{"do": "notes", "notes": [[channel, note, velocity], ...]}` (several keys at
once; velocity 0 lets go).

## Added in 0.8.2

The live socket also sends `{"event": "fl", "what": ["Beat", "Playlist"], "text": "From FL: ..."}`
when something was changed in FL Studio itself (the song follows as a `project` event), and
`{"event": "fl_project", "name", "path"}` when FL has a project open that the Studio doesn't.
`GET /studio` lists what only FL's playlist has under `outside`. Clips and automation take `mute`.
