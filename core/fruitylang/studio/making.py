"""What Create does with a loop when it's asked: write a tune into it, make a whole beat, move its
key, and everything that is done to a part (create.py has the drums, the hum and the simple ones).
"""

from __future__ import annotations

import random
import re
import statistics
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import create, dress, genres, model, singing, voices, writes
from fruitylang.studio.writes import Note

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

# ── the harmony of a loop ────────────────────────────────────────────────


def tunes_in(song: model.Project, pat: model.Pattern, but: int | None = None) -> list[int]:
    """The channels of a loop that play notes: not its drums, nor a voice."""
    kit = create.drum_channels(song, pat)
    return [c for c in sorted(pat.channels() - kit) if c != but and c < len(song.rack)
            and not singing.is_voice(song, c)
            and not re.search(r"riser|impact|downlifter|siren", song.rack[c].name.lower())]  # fmt: skip  # noqa: E501


def _hints(body: dict[str, Any]) -> list[str]:
    return [str(h) for h in cast("list[Any]", body.get("hints") or [])]


def notes_of(pat: model.Pattern, ch: int) -> list[Note]:
    """A part's notes, from its steps or its roll."""
    key = str(ch)
    pitch = pat.notes.get(key, [])
    row = [(float(i), 1.0, (pitch[i] if i < len(pitch) else 0) or model.ROOT, v)
           for i, v in enumerate(pat.rows.get(key, [])) if v]  # fmt: skip
    return sorted(
        [*row, *((float(a), float(b), int(n), int(v)) for a, b, n, v in pat.roll.get(key, []))]
    )


def put_notes(pat: model.Pattern, ch: int, notes: list[Note], drum: bool) -> None:
    """Notes into a part: a drum's back into steps when they are on them."""
    key, steps = str(ch), pat.steps()
    notes = [n for n in notes if n[0] < steps]
    for grid in (pat.rows, pat.notes, pat.roll):
        grid.pop(key, None)
    if drum and all(n[0].is_integer() for n in notes):
        row = [0] * steps
        for at, _, _, vel in notes:
            row[int(at)] = max(row[int(at)], vel)
        pat.rows[key] = row
    else:
        pat.roll[key] = [(a, min(b, steps - a), n, v) for a, b, n, v in notes]


def harmony(song: model.Project, pat: model.Pattern, genre: genres.Genre, but: int | None = None
            ) -> tuple[int, str, list[genres.Chord], bool]:  # fmt: skip
    """The loop's key and its chord in each bar: (root, scale, chords, are there tunes)."""
    from fruitylang.studio import blend

    mine = tunes_in(song, pat, but)
    root, scale = genres.parse_key(song.key) if song.key else (-1, None)
    if not mine:
        return root, scale or genre.scale, [], False
    only = model.Pattern(
        id="here", bars=pat.bars, rows={str(c): pat.rows[str(c)] for c in mine if str(c) in pat.rows},  # noqa: E501
        notes={str(c): pat.notes[str(c)] for c in mine if str(c) in pat.notes},
        roll={str(c): pat.roll[str(c)] for c in mine if str(c) in pat.roll},
    )  # fmt: skip
    one = song.model_copy(update={
        "patterns": [only], "clips": [model.Clip(id="here", pattern="here", lane=0, start=0, bars=pat.bars)],  # noqa: E501
        "lanes": [model.Lane()], "outside": [], "automation": [], "jam": []})  # fmt: skip
    names = {str(i): r.name for i, r in enumerate(song.rack)}
    heard = blend.listen(one, names, genre)
    prog = [heard.prog[i % len(heard.prog)] for i in range(pat.bars)] if heard.prog else []
    return heard.root, heard.scale, prog, bool(prog)


def follow(notes: list[Note], old: list[genres.Chord], new: list[genres.Chord], root: int, scale: str  # noqa: E501
           ) -> list[Note]:  # fmt: skip
    """A tune onto other chords: what was a note of the old chord is the nearest of the new one,
    a bass keeps to its roots, and the rest stays in the key."""
    if not notes or not old:
        return notes
    low = statistics.median(n[2] for n in notes) < 48
    inside = {(root + s) % 12 for s in genres.SCALES[scale]}
    out: list[Note] = []
    for a, b, n, v in notes:
        bar = int(a // 16)
        was, now = old[bar % len(old)], new[bar % len(new)]
        if low:
            by = (now.root - was.root + 6) % 12 - 6
            n = n + by
            if (n - now.root) % 12 not in {t % 12 for t in now.tones} and n % 12 not in inside:
                n = min(
                    (n + d for d in (-1, 1, -2, 2) if (n + d) % 12 in inside),
                    key=lambda m: abs(m - n),
                )
        else:
            tones = {(now.root + t) % 12 for t in now.tones}
            if (n - was.root) % 12 in {t % 12 for t in was.tones} and n % 12 not in tones:
                n = min(
                    (n + d for d in range(-4, 5) if (n + d) % 12 in tones), key=lambda m: abs(m - n)
                )
            elif n % 12 not in inside | tones:
                n = min(
                    (n + d for d in (-1, 1, -2, 2) if (n + d) % 12 in inside),
                    key=lambda m: abs(m - n),
                )
        out.append((a, b, n, v))
    return out


# ── writing ──────────────────────────────────────────────────────────────


def write(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern"?, "part", "said"?: the words it was asked with, "hints"?, "sound"?, "channel"?:
    rewrite that part's notes, "seed"?}: a tune in the loop's key and over its chords, or over the
    ones that are named. The loop's other tunes move onto new chords with it."""
    part, seed = str(body.get("part", "")), body.get("seed")
    p = create.PARTS.get(part)
    if p is None or p.drum:
        raise ValueError("Say which part: a bass, chords, a lead, a pad")
    said = " ".join(create.words(str(body.get("said") or "")[:300]))
    rnd = random.Random(int(seed) if seed is not None else None)
    channel = body.get("channel")
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        create.ours(song)
        style = next((voices.STYLES[w] for w in said.split() if w in voices.STYLES), "")
        if not song.genre and style and not song.clips:
            song.genre = style
        genre = genres.BY_ID[create.genre_of(song)]
        pat = create.pattern_of(song, body.get("pattern"), 4)
        if channel is not None and not (
            0 <= int(channel) < len(song.rack) and int(channel) in pat.channels()
        ):
            channel = None
        asked = writes.named_key(said)
        if asked:
            set_key(song, asked)
        others = tunes_in(song, pat, None if channel is None else int(channel))
        root, scale, prog, has = harmony(
            song, pat, genre, None if channel is None else int(channel)
        )
        named = writes.named_chords(said) if part in writes.CHORDAL else []
        mood = writes.mood_of(said) if part in writes.CHORDAL else ""
        old = list(prog)
        if root < 0:
            root = rnd.randint(*genre.key_range)
        if named:
            prog = [genres.parse_chord(c) for c in named]
            if not has:
                root, scale = writes.key_of_chords(prog)
        elif mood or not has:
            keyed = bool(song.key) or has
            if not keyed and part not in writes.CHORDAL:
                mood = writes.mood_of(said)
            prog, root, scale = writes.progression(mood, root, scale, keyed, genre, rnd)
        if part in writes.SHOTS:
            prog = prog or [genres.diatonic(genres.SCALES[scale], 48 + root, 0, False)]
        elif not has or named or mood:
            create.tile(pat, min(create.MOST_BARS, max(pat.bars, _loops(len(prog)))))
            prog = [prog[i % len(prog)] for i in range(pat.bars)]
        if part in writes.SHOTS:
            prog = [prog[0]] * pat.bars
        if (named or mood) and has:
            for ch in others:
                put_notes(pat, ch, follow(notes_of(pat, ch), old, prog, root, scale), False)
        if not song.key or (named and not has):
            song.key = f"{genres.KEYS[root % 12]} {scale}"
        hints = _hints(body)
        if channel is None:
            channel = create.new_part(song, part, hints, str(body.get("sound") or ""))
        channel = int(channel)
        ins = song.rack[channel]
        group = next(
            (v.group for v in voices.choices(part) if v.full == voices.named(ins.sound)), ""
        )
        low = any(
            statistics.median(n[2] for n in notes_of(pat, c) or [(0, 0, 60, 0)]) < 48
            for c in others
        )
        plan = writes.Plan(
            genre, root, scale, prog, said, group in ("Arps", "Rolls", "Pulses"), not low
        )
        was = [(n[0], n[2]) for n in notes_of(pat, channel)]
        notes: list[Note] = []
        for _ in range(6):  # another one is another one
            notes = writes.tune(part, plan, rnd, p.middle)
            if [(n[0], n[2]) for n in notes] != was:
                break
        put_notes(pat, channel, notes, False)
        studio.put(song.model_dump())
    return {
        "pattern": pat.id, "name": pat.name, "bars": pat.bars, "channel": channel, "part": part,
        "label": ins.name, "color": ins.color or p.color, "sound": ins.sound, "notes": len(notes),
        "key": song.key, "chords": names_of(prog, root, scale),
    }  # fmt: skip


def _loops(n: int) -> int:
    return next(b for b in (1, 2, 4, 8, 16) if b >= min(n, 16))


def names_of(prog: list[genres.Chord], root: int, scale: str) -> list[str]:
    out = [genres.triad_name(c, root, scale) for c in prog]
    half = len(out) // 2
    while half and out[:half] == out[half:]:
        out, half = out[:half], half // 2
    return out


# what a whole beat of each genre has over its drums, in the order it's written
WHOLE: dict[str, tuple[str, ...]] = {
    "trap": ("chords", "808", "bell", "pluck"), "drill": ("keys", "808", "strings", "vocal"),
    "house": ("chords", "bass", "lead", "strings"), "trance": ("pad", "bass", "pluck", "lead"),
    "techno": ("stab", "bass", "arp", "pad"), "dnb": ("pad", "bass", "keys", "bell"),
    "lofi": ("chords", "bass", "guitar", "mallet"), "boombap": ("chords", "bass", "flute", "strings"),  # noqa: E501
    "futurebass": ("chords", "sub", "vocal", "bell"), "synthwave": ("pad", "bass", "lead", "arp"),
    "reggaeton": ("guitar", "bass", "lead", "mallet"),
    "afrobeats": ("keys", "bass", "guitar", "mallet"), "amapiano": ("keys", "log", "flute", "pad"),
    "garage": ("organ", "bass", "vocal", "strings"),
    "jersey": ("chords", "bass", "vocal", "bell"),
    "phonk": ("pad", "808", "bell", "keys"),
    "afrohouse": ("chords", "bass", "mallet", "pad"),
    "rnb": ("chords", "bass", "guitar", "vocal"),
    "disco": ("chords", "bass", "strings", "lead"),
    "dubstep": ("pad", "bass", "bell", "lead"),
    "cinematic": ("strings", "sub", "keys", "brass"),
}  # fmt: skip
HOW = {"chords": "", "keys": "chords", "guitar": "chords", "strings": "slow", "vocal": "simple"}
LINES = {("lofi", "guitar"), ("afrobeats", "guitar"), ("dnb", "keys"), ("drill", "strings")}


def whole(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern"?, "genre"?, "said"?, "seed"?}: drums, chords, a bass and melodies that belong
    together, mixed. Into the loop when it is empty, else into a new section."""
    from fruitylang.studio import drums

    seed = body.get("seed")
    rnd = random.Random(int(seed) if seed is not None else None)
    said = str(body.get("said") or "")
    genre = str(body.get("genre") or "")
    if genre not in genres.BY_ID:
        genre = studio.project.genre if studio.project.jam and studio.project.genre in genres.BY_ID \
            else rnd.choice(list(WHOLE))  # fmt: skip  # noqa: E501
    with studio.lock:
        pid = body.get("pattern")
        have = studio.project.pattern(str(pid or ""))
        fresh = have is None or not have.channels()
        beat = rnd.choice([name for name, _ in drums.PATTERNS[genre][:4]])
        out = create.add_groove(
            studio, {"pattern": pid if fresh else None, "groove": f"{genre}/{beat}"}
        )
        made = [dict(a) for a in out["added"]]
        asked = writes.named_key(" ".join(create.words(said)))
        mood = writes.mood_of(" ".join(create.words(said)))
        last: dict[str, Any] = {}
        for i, part in enumerate(WHOLE[genre][: 4 if rnd.random() < 0.6 else 3]):
            how = "melody" if (genre, part) in LINES else HOW.get(part, "")
            words = (
                f"{how} {mood if not i else ''} {'in ' + _spoken(asked) if asked and not i else ''}"
            )
            last = write(studio, {"pattern": out["pattern"], "part": part, "said": words,
                                  "seed": rnd.randrange(1 << 30)})  # fmt: skip
            made.append({"part": part, "channel": last["channel"], "name": last["label"],
                         "color": last["color"]})  # fmt: skip
    return {**out, "added": made, "bars": last["bars"], "key": last["key"], "chords": last["chords"],  # noqa: E501
            "genre": genre, "label": genres.BY_ID[genre].name}  # fmt: skip


def _spoken(key: str) -> str:
    return writes.spell_out(key).lower()


# ── played by hand ───────────────────────────────────────────────────────


KIT = ("kick", "snare", "clap", "hat", "open", "perc", "tom", "rim")


def ready(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """A channel to play into, on a mixer track of its own; the loop has it once something was
    played. {"pattern"?} and one of: "from": a channel, its very sound and effects once more;
    "sound", "name"?, "knobs"?: a plugin's preset as it is set; "part", "hints"?: a sound that
    fits, or for "drums" a kit: then "kit" has its channels."""
    part, sound = str(body.get("part") or ""), str(body.get("sound") or "")
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        create.ours(song)
        pat = create.pattern_of(song, body.get("pattern"), 2)
        if part == "drums" or (part in create.PARTS and create.PARTS[part].drum):
            return _kit(studio, song, pat)
        if body.get("from") is not None:
            ch = _twin(song, int(body["from"]))
            part = part or "lead"
        else:
            preset = voices.named(sound)
            group = voices.group_of(preset)
            part = part if part in create.PARTS else voices.PART_OF.get(group, "lead")
            ch = create.new_part(song, part, _hints(body))
            if sound:
                ins = song.rack[ch]
                ins.sound = sound
                ins.knobs = {str(k): float(v) for k, v in dict(body.get("knobs") or {}).items()}
                ins.volume = voices.level(part, sound) if preset else ins.volume
                name = str(body.get("name") or preset.split(": ")[-1] or "")[:40]
                if name:
                    ins.name = create.free_channel_name(song, name)
                    song.mixer[str(ins.insert)].name = ins.name
        studio.put(song.model_dump())
    ins = song.rack[ch]
    return {"pattern": pat.id, "name": pat.name, "bars": pat.bars, "channel": ch, "part": part,
            "label": ins.name, "color": ins.color, "sound": ins.sound, "insert": ins.insert}  # fmt: skip  # noqa: E501


def _twin(song: model.Project, ch: int) -> int:
    """The same instrument again: its sound, knobs and effects, on its own mixer track."""
    from fruitylang.studio.record import free_insert

    if not 0 <= ch < len(song.rack):
        raise ValueError("That instrument isn't there any more")
    old, insert = song.rack[ch], free_insert(song, [])
    ins = old.model_copy(deep=True)
    ins.name = create.free_channel_name(song, re.sub(r" \d+$", "", old.name))
    ins.insert, ins.mute, ins.fresh = insert, False, True
    strip = song.mixer.get(str(old.insert)) if old.insert else None
    strip = strip.model_copy(deep=True) if strip else model.Strip()
    strip.name, strip.color = ins.name, ins.color
    song.mixer[str(insert)] = strip
    song.rack.append(ins)
    return len(song.rack) - 1


def _kit(studio: Studio, song: model.Project, pat: model.Pattern) -> dict[str, Any]:
    """The loop's own drums, and the rest of a kit in the song's genre, on pads."""
    from fruitylang.studio import drums

    genre = create.genre_of(song)
    kit: list[dict[str, Any]] = []
    for drum in KIT:
        try:
            ch = drums.channel_for(song, drum, genre)
        except (FileNotFoundError, KeyError):
            continue
        if not any(song.mixer.get(str(song.rack[ch].insert), model.Strip()).effects.values()):
            dress.dress(song, ch, "", genre, drum)
        kit.append({"channel": ch, "name": song.rack[ch].name, "part": create.drum_kind(drum),
                    "label": drum.title(), "color": song.rack[ch].color})  # fmt: skip
    if not kit:
        raise ValueError("There are no drum sounds here")
    studio.put(song.model_dump())
    return {"pattern": pat.id, "name": pat.name, "bars": pat.bars, "channel": kit[0]["channel"],
            "part": "drums", "label": "Drums", "color": kit[0]["color"], "kit": kit}  # fmt: skip


def played(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern", "channel", "notes": [[step, length, note, velocity]], "drum"?,
    "add"?, "grid"?}: what
    was played on the keyboard, into the loop: round after round it is laid over the same bars.
    Each note goes two thirds of the way to the nearest 16th (`grid` 1: all of it, 0: none)."""
    asked = body.get("grid")
    grid = max(0.0, min(1.0, 0.67 if asked is None else float(asked)))
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        pat, ch = song.pattern(str(body.get("pattern", ""))), int(body.get("channel", -1))
        if pat is None or not 0 <= ch < len(song.rack):
            raise ValueError("That part isn't there any more")
        steps = pat.steps()
        new: dict[tuple[float, int], Note] = {}
        for row in list(body.get("notes") or [])[:4000]:
            at, size, note, vel = (float(x) for x in row[:4])
            at += (round(at) - at) * grid
            at = round(at % steps, 3)
            if at > steps - 0.2:  # a hair before the loop is its first beat
                at = 0.0
            new[(round(at * 4) / 4, int(note))] = (
                at, round(max(0.25, min(size, steps - at)), 3), max(0, min(127, int(note))),
                max(20, min(127, int(vel))))  # fmt: skip
        if not new:
            raise ValueError("Nothing was played")
        old = notes_of(pat, ch) if body.get("add") else []
        old = [n for n in old if (round(n[0] * 4) / 4, n[2]) not in new]
        drum = bool(body.get("drum")) or ch in create.drum_channels(song, pat)
        put_notes(pat, ch, sorted([*old, *new.values()]), drum)
        studio.put(song.model_dump())
    return {"pattern": pat.id, "channel": ch, "notes": len(new), "label": song.rack[ch].name}


# ── key ──────────────────────────────────────────────────────────────────


def set_key(song: model.Project, to: str) -> None:
    """The song into a key, its notes moved with it; a song without notes only takes the name."""
    from fruitylang.studio import keys

    names = {i: r.name for i, r in enumerate(song.rack)}
    if song.key and any(p.roll or p.notes for p in song.patterns):
        new = keys.change(song, to, song.key, names)
        for k in ("patterns", "rack", "key", "original_key"):
            setattr(song, k, getattr(new, k))
    else:
        song.key = keys.spell(*keys.tidy(to))


def key(studio: Studio, what: str) -> dict[str, Any]:
    """ "D minor", "+2", "minor", "relative", "original"."""
    from fruitylang.studio import keys

    with studio.lock:
        now = studio.key()
        if what in ("minor", "major"):
            root = keys.tidy(now)[0] if now else 9
            what = keys.spell(root, what)
        if not now and re.match(r"[A-G]", what):
            song = studio.project.model_copy(deep=True)
            song.key = keys.spell(*keys.tidy(what))
            studio.put(song.model_dump())
            return {"key": song.key}
        return {"key": studio.change_key(what)["key"]}


# ── what is done to a part ───────────────────────────────────────────────

ACTS = ("mute", "unmute", "solo", "pan", "level", "fx", "dry", "bars", "swing", "human", "tight",
        "quick", "slow", "reverse", "harmony", "layer", "roll", "fill", "transpose", "short",
        "long", "broken", "strum", "sevenths", "lock", "tune", "thin")  # fmt: skip


def act(studio: Studio, song: model.Project, pat: model.Pattern, chans: list[int], how: str,
        body: dict[str, Any]) -> int:  # fmt: skip
    """One of ACTS on some of the loop's parts. How many it changed."""
    value = float(body.get("value") or 0)
    what, kit = str(body.get("what") or ""), create.drum_channels(song, pat)
    steps, rnd = pat.steps(), random.Random()
    rack = [c for c in chans if c < len(song.rack)]
    played = [c for c in chans if not singing.is_voice(song, c)]
    did = 0
    if how == "bars":
        return _length(pat, what, int(value))
    if how in ("mute", "unmute", "solo"):
        mine = [c for c in pat.channels() if c < len(song.rack)]
        for c in mine:
            on = (how == "mute" and c in rack) or (how == "solo" and c not in rack)
            keep = (how == "mute" and c not in rack) or (how == "unmute" and c not in rack)
            if not keep and song.rack[c].mute != on:
                song.rack[c].mute, song.rack[c].fresh = on, True
                did += 1
        return did
    for c in rack:
        ins = song.rack[c]
        if how == "pan":
            ins.pan, ins.fresh, did = max(-1.0, min(1.0, value)), True, did + 1
        elif how == "level":
            ins.volume, ins.fresh, did = round(max(0.0, min(1.0, value / 100)), 3), True, did + 1
        elif how == "fx":
            did += dress.turn(song, c, what, value or 1.0, str(body.get("sound") or ""))
        elif how == "dry":
            did += dress.dry(song, c)
    if how in ("pan", "level", "fx", "dry"):
        return did
    if how == "layer":
        return _layer(song, pat, [c for c in played if c < len(song.rack)], kit, body)
    if how == "fill":
        return _fill(song, pat, kit)
    root, scale, prog, _ = harmony(song, pat, genres.BY_ID[create.genre_of(song)])
    kicks = [n[0] for c in kit if c < len(song.rack) and "kick" in song.rack[c].name.lower()
             for n in notes_of(pat, c)]  # fmt: skip
    kicks = kicks or [float(k) for k in cast("list[Any]", body.get("kicks") or [])]
    if how == "lock" and not kicks:
        raise ValueError("Add a kick first, then the bass can follow it")
    for c in played:
        notes, drum = notes_of(pat, c), c in kit
        if not notes:
            continue
        match how:
            case "swing":
                new = writes.swung(notes, max(0.0, min(0.5, value)))
            case "human":
                new = writes.human(notes, rnd, steps, 0.05 if drum else 0.11)
            case "tight":
                new = writes.on_grid(notes, steps)
            case "quick":
                new = writes.quicker(notes, steps)
            case "slow":
                new = writes.slower(notes, steps)
            case "reverse":
                new = writes.turned(notes, steps)
            case "roll":
                new = writes.roll_in(notes, steps, notes[0][2])
            case "transpose":
                new = notes if drum else [(a, b, n + int(value), v) for a, b, n, v in notes]
            case "thin":  # every second one goes, or every third
                nth, at = max(2, int(value or 2)), sorted({n[0] for n in notes})
                gone = set(at[nth - 1 :: nth])
                new = [n for n in notes if n[0] not in gone]
            case "tune":
                new = notes if drum else in_key(notes, max(0, root), scale)
            case "lock":
                new = notes if drum else writes.locked(notes, kicks, steps)
            case "short" | "long" | "broken" | "strum" | "sevenths" if drum:
                new = notes
            case "short":
                new = writes.shorter(notes)
            case "long":
                new = writes.longer(notes, steps)
            case "broken":
                new = writes.broken(notes)
            case "strum":
                new = writes.strummed(notes)
            case "sevenths":
                new = writes.sevenths(notes, prog, max(0, root), scale)
            case _:  # harmony
                new = notes if drum else [*notes, *writes.harmony(notes, max(0, root), scale)]
        if new != notes and all(0 <= n[2] <= 127 for n in new):
            put_notes(pat, c, new, drum)
            did += 1
    return did


def in_key(notes: list[Note], root: int, scale: str) -> list[Note]:
    """Each note that isn't in the key moves to the nearest one that is, towards where the tune
    came from when two are as near. Two that land on the same note at once become one."""
    steps = {(root + s) % 12 for s in genres.SCALES.get(scale, genres.SCALES["minor"])}
    out: list[Note] = []
    seen: set[tuple[float, int]] = set()
    last = notes[0][2] if notes else 0
    for a, b, n, v in notes:
        near = (
            [n]
            if n % 12 in steps
            else [m for d in (1, 2) for m in (n - d, n + d) if m % 12 in steps]
        )
        far = min((abs(m - n) for m in near), default=0)
        to = min((m for m in near if abs(m - n) == far), key=lambda m: abs(m - last), default=n)
        if (a, to) not in seen:
            seen.add((a, to))
            out.append((a, b, to, v))
        last = to
    return out


def become(song: model.Project, pat: model.Pattern, ch: int, part: str, hints: list[str], named: str
           ) -> int:  # fmt: skip
    """What a part plays, on another instrument, with a mix of its own: its new channel. A tune
    moves by octaves to where that instrument sounds best."""
    from fruitylang.studio import drums

    p, notes = create.PARTS.get(part), notes_of(pat, ch)
    if p is None or not notes:
        raise ValueError("There's nothing to play it with")
    drum = ch in create.drum_channels(song, pat)
    if drum != bool(p.drum):
        raise ValueError("A drum can take a drum's place, and an instrument an instrument's")
    if drum:
        genre = create.genre_of(song)
        new = drums.channel_for(song, p.drum, genre)
        dress.dress(song, new, "", genre, p.drum)
    else:
        new = create.new_part(song, part, hints, named)
        middle = statistics.median(n[2] for n in notes)
        by = 12 * round((p.middle - middle) / 12)
        notes = [(a, b, n + by if 12 <= n + by <= 112 else n, v) for a, b, n, v in notes]
    for grid in (pat.rows, pat.notes, pat.roll):
        grid.pop(str(ch), None)
    if drum:  # the loop may have that drum already: both play
        notes = sorted(
            [*notes, *(n for n in notes_of(pat, new) if n[0] not in {x[0] for x in notes})]
        )
    put_notes(pat, new, notes, drum)
    return new


def _length(pat: model.Pattern, what: str, bars: int) -> int:
    want = pat.bars * 2 if what == "longer" else pat.bars // 2 if what == "shorter" else bars
    want = max(1, min(16, want))
    if want == pat.bars:
        return 0
    if want > pat.bars:
        create.tile(pat, want)
        return 1
    steps = want * 16
    pat.bars = want
    for grid in (pat.rows, pat.notes):
        for k in grid:
            grid[k] = grid[k][:steps]
    for k, notes in pat.roll.items():
        pat.roll[k] = [(a, min(b, steps - a), n, v) for a, b, n, v in notes if a < steps]
    return 1


def _layer(song: model.Project, pat: model.Pattern, chans: list[int], kit: set[int], body: dict[str, Any]  # noqa: E501
           ) -> int:  # fmt: skip
    """The same notes on another sound beside it: an octave up for a tune, wide and softer."""
    kinds: dict[str, Any] = dict(body.get("kinds") or {})
    did = 0
    for c in [c for c in chans if c not in kit][:1]:
        part = str(kinds.get(str(c)) or "lead")
        part = part if part in create.PARTS and not create.PARTS[part].drum else "lead"
        low = part in dress.LOW
        other = {
            "lead": "pluck",
            "pluck": "bell",
            "chords": "pad",
            "keys": "strings",
            "pad": "strings",
            "strings": "pad",
        }.get(part, "bass" if low and part != "bass" else "sub" if low else "pad")
        new = create.new_part(song, other, _hints(body))
        song.rack[new].volume = round((song.rack[new].volume or 0.78) * 0.86, 3)
        up = 0 if low or other in ("pad", "strings") else 12
        put_notes(pat, new, [(a, b, n + up if n + up < 108 else n, max(30, v - 10))
                             for a, b, n, v in notes_of(pat, c)], False)  # fmt: skip
        did += 1
    return did


def _fill(song: model.Project, pat: model.Pattern, kit: set[int]) -> int:
    """The last half bar leads back round: the kick makes room and the snare rolls in."""
    if not kit:
        raise ValueError("Add some drums first, then a fill")
    names = {c: song.rack[c].name.lower() for c in kit if c < len(song.rack)}
    if pat.bars < 4:
        create.tile(pat, pat.bars * 2)
    steps = pat.steps()
    kick = [c for c, n in names.items() if "kick" in n]
    for c in kick:
        put_notes(pat, c, [n for n in notes_of(pat, c) if n[0] < steps - 8], True)
    snare = next((c for w in ("snare", "clap", "tom", "rim") for c, n in names.items() if w in n),
                 next(iter(names)))  # fmt: skip
    hits = [n for n in notes_of(pat, snare) if n[0] < steps - 8]
    places = (
        (8, 88),
        (6, 70),
        (5, 78),
        (4, 96),
        (3, 84),
        (2, 100),
        (1.5, 88),
        (1, 108),
        (0.5, 116),
    )
    hits += [(float(steps - back), 0.5, model.ROOT, vel) for back, vel in places]
    put_notes(pat, snare, sorted(hits), True)
    return 1
