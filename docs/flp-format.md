# How FruityLang writes FL projects

FL's scripting API can't place playlist clips, write chords or add plugins. So FruityLang builds a
`.flp` file and has FL open it (`FL64.exe song.flp`; a running FL takes over the file).

**The file.** `FLhd` (format, channel count, PPQ), then `FLdt`: a run of events. The id gives the
size of the value: below 64 one byte, below 128 two, below 192 four, from 192 a length-prefixed
blob. `flp/events.py` reads and writes this byte for byte.

**The rule.** We never invent data we don't understand. The base project, instruments and effects
come from files FL itself made (its templates and presets), and only known events change:
patterns and notes, channel names, colours, levels and routing, mixer inserts, playlist clips and
tracks, automation points, tempo. Opening someone's project and building it again keeps the rest.

**Gotchas**

- Presets from before FL 12 hold ANSI text, projects UTF-16: convert when mixing them.
- A clip longer than its pattern doesn't repeat by itself, so clips are laid out tile by tile.
- A clip with -1.0, -1.0 as its span follows its pattern, and FL measures that by where the notes
  end, rounded up to a bar: a last note over the bar line adds a bar, empty bars at the end go. It
  happens when FL saves. Only a single clip of a whole pattern is written that way, and only when
  FL's length is ours; every other clip has its real span. Checked in FL 21.2.2. Since 0.9.7 a note
  is written up to its pattern's end at most, so only empty bars still make a difference.
- Pattern mode goes by the same measure. There is a length in the pattern (event 164), but FL 21.2.2
  took no notice of one we wrote.
- An automation clip is also a channel.
- A playlist clip's flags are 0x0040; a muted one has 0x3000 added. A playlist track's event (238)
  has its on/off switch in byte 12. Both were checked in FL 21.2.2.
- `FL64.exe /R /Ewav song.flp` renders, but only when FL isn't already open.
- Scripts see FL's title as "FL Studio 21" whatever is open; the project's name is only on FL's
  own window.

FruityLang only writes new files in `~/FruityLang/Projects`, numbered, and never over one of yours.

Sources: [FL Studio command line](https://forum.image-line.com/viewtopic.php?p=1209600), and
reading files saved by FL Studio 21.2. Free sound pools are CC0:
[Sonic Pi's samples](https://github.com/sonic-pi-net/sonic-pi) and
[VCSL](https://github.com/sgossner/VCSL).
