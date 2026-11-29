# The FruityLang language

A small, line-oriented language for laying out an FL Studio project. It's what `fruity run` executes,
and what the natural-language planner will write (M4). The grammar is
[`core/fruitylang/dsl/grammar.lark`](../core/fruitylang/dsl/grammar.lark), parsed with Lark LALR
(decision D11).

```fruity
session "Night Drive"
tempo 140
key F# minor
swing 54%

track drums   color tangerine  -> mixer 1..6
track 808     color berry      -> mixer 7
track chords  color blueberry  -> mixer 8
track lead    color lime       -> mixer 9

drums   use "trap/rolling-hats"  bars 2
chords  prog i VI III VII  rhythm half  voicing open  octave 4
808     follow chords  pattern "trap/808-bounce"
lead    motif from chords  density medium  range C5..C6

sections intro 8 | verse 16 | hook 8 | verse 16 | hook 8 | outro 8
mix     drums -3dB, chords pan wide, 808 mono
```

One statement per line. Keywords are case-insensitive. Comments start with `//` (`#` is taken by
`F#` and `#RRGGBB`).

## Statements

| Statement | Example | What happens in FL |
|---|---|---|
| `session "<name>"` | `session "Night Drive"` | Names the plan and its FL undo point (FL has no project-title setter) |
| `tempo <bpm>` | `tempo 142.5` | Sets the tempo (10–522) |
| `key <note> [mode]` | `key F# minor` | Recorded for the music engine (M3). Modes: major, minor, dorian, phrygian, lydian, mixolydian, locrian, aeolian, ionian |
| `swing <n>%` | `swing 54%` | Recorded for the music engine (M3). MPC convention: 50% is straight, 66% a triplet feel. Allowed: 50–75 |
| `track <name> [color <c>] [-> mixer <a>[..<b>]]` | `track drums color tangerine -> mixer 1..6` | Claims channels, colours and routes them, names the inserts and a playlist track. See *Tracks* |
| `<track> <clauses…>` | `chords prog i VI III VII rhythm half` | A part: shown on the plan as **pending** until the music engine lands (M3) |
| `sections <name> <bars> \| …` | `sections intro 8 \| verse 16` | One time marker per section, at its first bar. Repeated names get numbers: `verse 2` |
| `mix <track> <settings…>, …` | `mix drums -3dB, chords pan wide` | Sets each of the track's mixer inserts |

**Colours:** `tangerine`, `berry`, `blueberry`, `lime`, `mint`, `peach`, `juice`, or `#RRGGBB`. With no
colour, a track gets its role colour from its name when one fits: drum/kick/hat → tangerine,
808/bass/sub → berry, chord/keys/pad → blueberry, lead/melody/arp → lime, fx/riser → mint,
vox/vocal → peach.

**Part clauses:** `use "<template>"`, `pattern "<template>"`, `bars <1-64>`, `prog <numerals…>`
(`i`, `VI`, `bVII`, `V7`, `ii°`, `IVmaj7`, `Vsus4`…), `rhythm whole|half|quarter|8th|16th|32nd|dotted|triplet|syncopated`,
`voicing close|open|drop2|spread`, `octave <0-8>`, `follow <track>`, `motif from <track>`,
`density low|medium|high`, `range <pitch>..<pitch>` (C5 is middle C, as in FL).

**Mix settings:** `<n>dB` (−60…+5.6, the fader's range), `pan <-100…100>`, `pan left|right|center`,
`pan wide` (stereo separation +50%), `pan narrow` (−50%), `mono` (100% centred), `mute`, `solo`.
Level, pan and width need the track to be routed to the mixer. `mute` and `solo` on an unrouted
track act on its channels.

## Tracks claim existing channels

FL's scripting API can't create channels (decision D12), so a `track` binds to channels that are
already in the Channel rack:

1. A channel already named like the track (case-insensitive) is reused.
2. Otherwise the track takes the next unused channels in rack order.
3. A track routed to a range claims **one channel per insert**: `-> mixer 1..6` claims six.

A single-channel track renames its channel after the track. A multi-channel track, a kit, keeps
its channels' names and names each insert after its channel ("Kick", "Clap"…). Generic names
like "Sampler #2" become `drums 1`, `drums 2`… instead. Track *n* in the script also names and
colours playlist track *n*.

If there aren't enough channels, nothing runs, and the error says how many to add:

```
✗ not enough channels: `drums` needs 6, `808` needs 1, … and 4 are free (the project has 4)
  → Add 5 more in FL's Channel rack (FL's API can't create them), or route tracks to fewer mixer inserts.
```

`fruity run --dry-run` shows exactly which channels each track would claim (`--json` has a
`bindings` list).

## Errors

Every error points at the problem and, where it can, suggests a fix:

```
song.fruity:12:40: unexpected 'voiceing'
  chords prog i VI III VII  rhythm half  voiceing open  octave 4
                                         ^^^^^^^^
  Did you mean `voicing`?
```

`fruity check` reports every problem in one pass, not just the first. When FL is linked, it also
flags ops the connected FL's scripting API is too old for.

## Tools

| Command | Does |
|---|---|
| `fruity run song.fruity --dry-run` | Compile and bind against the project (or, offline, FakeFL's demo project). Shows the plan; sends nothing |
| `fruity run song.fruity [-v]` | Run the plan as one FL undo point. `-v` lists every step |
| `fruity check song.fruity` | Validate only |
| `fruity fmt song.fruity` / `--check` | Rewrite in the canonical layout (comments kept), or fail if it would change |
| `fruity undo` | Revert the last plan (see [architecture.md](architecture.md) §6) |

## What runs today (M2) and what's pending

Runs now: tempo, track channels (names, colours, routing), mixer insert names and colours,
playlist track names and colours, mix levels, pan, width, mute and solo, section markers.

Pending until M3 (shown on the plan, not run): every part statement. The music engine and
template library write the notes (piano roll injection, Lane B), and `key` and `swing` shape them.
