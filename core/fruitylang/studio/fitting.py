"""Clips and the song they lie in: whose tempo and whose key a clip plays in.

Right-click a clip: the playlist's tempo or its own, the playlist's key or its own, or everything
as the clip on the track above it. Notes are moved and spread out; a recording is made anew from
the file it came from (`keys.remake`), so going back and forth never wears it down. A clip whose
pattern is used elsewhere too gets a pattern of its own first: the others stay as they are.
"""

# pyright: basic
from __future__ import annotations

import math
import re
from collections import defaultdict
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import genres, keys, model
from fruitylang.studio.arrange import free
from fruitylang.studio.bounce import is_audio
from fruitylang.studio.edits import new_id
from fruitylang.studio.roles import DRUMS, role

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

SURE = 0.12  # less, and a recording has no key anyone could name
BAR = model.STEPS_PER_BAR


# ── what a clip is made in ────────────────────────────────────────────────


def _sampler(song: model.Project, pat: model.Pattern) -> int:
    return next(int(k) for k, r in pat.rows.items() if any(r))


def _file(song: model.Project, pat: model.Pattern) -> str:
    ins = song.rack[_sampler(song, pat)]
    return ins.source or ins.sound


def _tones(song: model.Project, pat: model.Pattern) -> list[int]:
    """The channels of a pattern that play notes, not drums."""
    out = []
    for ch in sorted(pat.channels()):
        name = song.rack[ch].name if ch < len(song.rack) else ""
        if role(name) not in DRUMS:
            out.append(ch)
    return out


def _weights(song: model.Project, pat: model.Pattern) -> list[float]:
    w = [0.0] * 12
    for ch in _tones(song, pat):
        k = str(ch)
        pitch = pat.notes.get(k, [])
        if any(pitch):
            for i, v in enumerate(pat.rows.get(k, [])):
                if v:
                    w[((pitch[i] if i < len(pitch) else 0) or model.ROOT) % 12] += 1
        for _, length, note, _ in pat.roll.get(k, []):
            w[note % 12] += min(4.0, length)
    return w


def scale(key: str) -> set[int]:
    root, name = keys.tidy(key)
    return {(root + n) % 12 for n in genres.SCALES[name]}


def _in(weights: list[float], key: str) -> bool:
    """Do these notes belong to that key?"""
    return sum(weights[n] for n in scale(key)) >= 0.86 * (sum(weights) or 1)


def _key_of_notes(song: model.Project, pat: model.Pattern) -> str:
    from fruitylang.studio import analysis

    w = _weights(song, pat)
    if not any(w):
        return ""
    if song.key and _in(w, song.key):
        return keys.spell(*keys.tidy(song.key))
    found = analysis.find_key(w)
    return keys.spell(*found) if found else song.key


def _named(name: str) -> tuple[float, str]:
    """What the name of a file says: "Loop 128bpm F#m.wav"."""
    bpm = re.search(r"(?<!\d)(\d{2,3}(?:\.\d+)?)[ _-]?bpm", name, re.I)
    key = re.search(
        r"(?:^|[ _\-(\[])([A-G][#b♯♭]?)[ _-]?(maj(?:or)?|min(?:or)?|m)(?=$|[ _\-)\].])", name
    )
    tempo = float(bpm[1]) if bpm and 40 <= float(bpm[1]) <= 240 else 0.0
    if not key:
        return tempo, ""
    minor = key[2] == "m" or key[2].lower().startswith("min")
    try:
        root, _ = keys.tidy(key[1].replace("♯", "#").replace("♭", "b") + " major")
    except ValueError:
        return tempo, ""
    return tempo, keys.spell(root, "minor" if minor else "major")


def hear(path: str, tempo: float) -> dict[str, Any]:
    """A recording's own tempo, first beat and key; `tempo` is the song's, for a short loop whose
    length alone says how fast it is."""
    import numpy as np
    import soundfile

    from fruitylang.studio import djlook

    name = Path(path).stem
    says, key = _named(name)
    try:
        seconds = float(soundfile.info(path).duration)
    except Exception:
        raise ValueError(f"{Path(path).name} can't be read") from None
    out: dict[str, Any] = {"tempo": says, "key": key, "first": 0.0}
    if seconds >= 6:
        try:
            one = djlook.half(djlook.sound(Path(path)))
        except ValueError:  # next to silent: there is nothing to hear a beat or a key in
            return out
        if not key:
            heard, sure = djlook.key_of(one)
            out["key"] = heard if sure >= SURE else ""
        # it wants some seconds to be sure of the beat: a short one gets silence after it
        short = max(0, 14 * djlook.LOW - len(one))
        grid = djlook.grid(np.pad(one, (0, short)), says or None)
        out["tempo"] = says or float(grid["tempo"])
        beats = grid["beats"]
        out["first"] = float(beats[0]) if len(beats) else 0.0
    elif not says and seconds > 0.9:
        fits = [n * 60 / seconds for n in (2, 4, 8, 16)]
        near = min(fits, key=lambda t: abs(math.log2(t / tempo)))
        out["tempo"] = near if 0.72 < near / tempo < 1.4 else 0.0
    return out


def fold(own: float, song: float) -> float:
    """Half or double time is the same beat: the reading nearest to the song's."""
    while own and own < song / 1.42:
        own *= 2
    while own > song * 1.42:
        own /= 2
    return own


def _seconds(path: str) -> float:
    import soundfile

    return float(soundfile.info(path).duration)


def learn(song: model.Project, pat: model.Pattern) -> None:
    """Find out, once, what a pattern was made in."""
    own, now = pat.own, float(song.tempo or 120)
    if is_audio(song, pat):
        if not own.asked and not (own.tempo and own.key):
            got = hear(_file(song, pat), now)
            own.tempo, own.key = own.tempo or got["tempo"], own.key or got["key"]
            own.first = own.first or got["first"]
        own.asked = True
        if role(song.rack[_sampler(song, pat)].name) in DRUMS:
            own.key = ""
        if own.tempo and not (own.paced and own.beat):
            own.beat = now / fold(own.tempo, now)
        own.shift = song.rack[_sampler(song, pat)].pitch
    else:
        own.tempo, own.beat = own.tempo or now, own.beat or 1.0
        own.key = own.key or _key_of_notes(song, pat)


# ── moving it ─────────────────────────────────────────────────────────────


def steps_between(old: str, new: str) -> int:
    """How far to move notes in `old` so they belong in `new`, the shortest way. C major into
    A minor stays where it is: they are the same notes."""
    (r0, _), (r1, _) = keys.tidy(old), keys.tidy(new)
    a, b = scale(old), scale(new)
    return max(
        range(-5, 7),
        key=lambda d: (len({(n + d) % 12 for n in a} & b), (r0 + d - r1) % 12 == 0, -abs(d), d),
    )


def _spread(pat: model.Pattern, by: float) -> None:
    """Every note `by` times as far along, and as long."""
    roll = {k: list(v) for k, v in pat.roll.items()}
    for k, row in pat.rows.items():
        pitch = pat.notes.get(k, [])
        hits = [
            (float(i), 1.0, (pitch[i] if i < len(pitch) else 0) or model.ROOT, min(127, v))
            for i, v in enumerate(row[: pat.steps()]) if v > 0
        ]  # fmt: skip
        if hits:
            roll[k] = sorted([*roll.get(k, []), *hits])

    def at(v: float) -> float:
        near = round(v * 4) / 4  # back on the grid it came from
        return near if abs(v - near) < 0.02 else round(v, 4)

    pat.rows, pat.notes = {}, {}
    pat.roll = {
        k: [(at(s * by), max(0.05, at(n * by)), note, v) for s, n, note, v in some]
        for k, some in roll.items()
    }


def _unroll(pat: model.Pattern, bars: float) -> None:
    """A pattern that repeats inside its clip, written out: at another tempo it no longer fills
    whole bars, so it could not repeat by itself."""
    times = math.ceil(bars / pat.bars - 1e-6)
    if times < 2:
        return
    long, n = pat.steps(), pat.bars * times
    if n > model.MAX_PATTERN:
        raise ValueError("That clip repeats too often to play in its own tempo. Split it first")
    pat.rows = {k: (r + [0] * long)[:long] * times for k, r in pat.rows.items()}
    pat.notes = {k: (r + [0] * long)[:long] * times for k, r in pat.notes.items()}
    pat.roll = {
        k: [(s + t * long, d, note, v) for t in range(times) for s, d, note, v in some if s < long]
        for k, some in pat.roll.items()
    }
    pat.bars = n


def _want(pat: model.Pattern, now: float, audio: bool) -> float:
    """How many of the song's bars one of its own should take."""
    own = pat.own
    if own.paced == "song" or not own.paced or not own.tempo:
        return 1.0
    mine = fold(own.tempo, now) if audio else own.tempo
    if own.paced == "own":
        return now / mine
    return now / fold(own.to, now)


def pace(song: model.Project, pat: model.Pattern) -> None:
    """Play it at the tempo picked for it, whatever the song's is now."""
    own, now, audio = pat.own, float(song.tempo or 120), is_audio(song, pat)
    if not own.paced:
        return
    want, by = _want(pat, now, audio), 1.0
    clips = [c for a in _playlists(song) for c in a if c.pattern == pat.id]
    if audio:
        ins = song.rack[_sampler(song, pat)]
        mine = fold(own.tempo, now)
        # a bar of its own is `beat` bars now, and lasts that many of the song's bars in seconds
        by = want / (own.beat or 1.0)
        keys.repitch(ins, ins.pitch, want * mine / now)
        bars = _seconds(ins.source or ins.sound) * mine / 240
        near = round(bars)
        tight = want == 1 and near and abs(bars - near) < 0.03 * near
        pat.bars = min(model.MAX_PATTERN, max(1, near if tight else math.ceil(bars * want - 0.02)))
        pat.rows = {k: [r[0]] + [0] * (pat.steps() - 1) for k, r in pat.rows.items() if any(r)}
    elif abs(want / (own.beat or 1.0) - 1) > 1e-6:
        by = want / (own.beat or 1.0)
        if clips:
            _unroll(pat, max(c.offset + c.bars for c in clips))
        if any(s * by >= model.MAX_PATTERN * BAR for r in pat.roll.values() for s, *_ in r):
            raise ValueError("That clip would be too long in its own tempo. Split it first")
        _spread(pat, by)
        pat.bars = min(model.MAX_PATTERN, max(1, math.ceil(pat.bars * by - 0.02)))
    own.beat = want
    for c in clips:
        full = own.room[1] if own.room and abs(own.room[0] - c.bars) < 1e-6 else c.bars
        c.offset = round(c.offset * by, 4)
        full = full * by
        if audio and abs(full - round(full)) < 0.03 * full and want == 1:
            full = float(round(full)) or full
        near = min(
            (x.start for a in _playlists(song) if c in a for x in a
             if x.lane == c.lane and x.id != c.id and x.start > c.start + 1e-6),
            default=float(model.MAX_BARS),
        )  # fmt: skip
        c.bars = round(min(full, near - c.start), 4)
        own.room = (c.bars, full) if c.bars < full - 1e-3 else None


def _playlists(song: model.Project) -> list[list[model.Clip]]:
    return [song.clips, *(a.clips for a in song.arrangements)]


def tune(song: model.Project, pat: model.Pattern, shift: int) -> None:
    """Play it `shift` semitones from the key it was made in."""
    own = pat.own
    if is_audio(song, pat):
        ins = song.rack[_sampler(song, pat)]
        shift = shift - 12 if shift > 12 else shift + 12 if shift < -12 else shift
        keys.repitch(ins, shift)
        own.shift = shift
        return
    by = shift - own.shift
    back = None
    if own.turned and own.keyed == "own":  # the song's key change gave it another scale
        root = keys.tidy(own.key)[0]
        back = keys.mover(keys.spell(root, own.turned), own.key)[0]
        own.turned = ""

    def move(note: int) -> int:
        note += by
        note = back(note) if back else note
        return note + 12 if note < 1 else note - 12 if note > 127 else note

    for ch in _tones(song, pat):
        k = str(ch)
        row, pitch = pat.rows.get(k, []), pat.notes.get(k, [])
        if any(pitch):
            pat.notes[k] = [
                move(n or model.ROOT) if n or (i < len(row) and row[i]) else 0
                for i, n in enumerate(pitch)
            ]
        elif any(row) and ch < len(song.rack) and not _loop(song.rack[ch]):
            pat.notes[k] = [move(model.ROOT) if v else 0 for v in row]
        if k in pat.roll:
            pat.roll[k] = [(s, n, move(note), v) for s, n, note, v in pat.roll[k]]
    own.shift = shift


def _loop(ins: model.Instrument) -> bool:
    """A sample that plays for a while: moved as a note it would lose its beat."""
    if not ins.sound.lower().endswith(keys.AUDIO):
        return False
    try:
        return _seconds(ins.sound) > 1.6
    except Exception:
        return True


def _keyed(song: model.Project, pat: model.Pattern, to: str) -> None:
    own = pat.own
    if own.keyed == "own":
        return tune(song, pat, 0)
    now = own.key
    if own.turned:
        now = keys.spell(keys.tidy(own.key)[0], own.turned)
    tune(song, pat, steps_between(now, to))


# ── the track above ───────────────────────────────────────────────────────


def above(song: model.Project, clip: model.Clip) -> model.Clip:
    """What it should match: the clip on the nearest track above that plays at the same time, or
    the one nearest in time on that track."""
    end = clip.start + clip.bars

    def far(c: model.Clip) -> tuple[int, float]:
        both = min(end, c.start + c.bars) - max(clip.start, c.start)
        return (0, -both) if both > 0 else (1, -both)

    for lane in range(clip.lane - 1, -1, -1):
        row = [c for c in song.clips if c.lane == lane and song.pattern(c.pattern)]
        if row:
            return min(row, key=far)
    raise ValueError("There's no clip on a track above this one")


def sounds(song: model.Project, pat: model.Pattern) -> tuple[float, str]:
    """The tempo and key a clip is heard in: (0 for the song's own, "" for no key)."""
    own, now = pat.own, float(song.tempo or 120)
    tempo = now / (own.beat or 1.0)
    if abs(tempo / now - 1) < 0.002:
        tempo = 0.0
    if not own.key:
        return tempo, ""
    root, name = keys.tidy(own.key)
    return tempo, keys.spell(root + own.shift, own.turned or name)


def _line_up(song: model.Project, clip: model.Clip, pat: model.Pattern, on: model.Clip) -> None:
    """A recording's first beat onto a beat of what it was matched to: at most half a beat."""
    own, now = pat.own, float(song.tempo or 120)
    if not is_audio(song, pat) or not own.beat or not own.first:
        return
    over = song.pattern(on.pattern)
    stretch = song.rack[_sampler(song, pat)].stretch
    beat = (over.own.beat if over and over.own.beat else 1.0) / 4
    begins = on.start - on.offset
    if over and is_audio(song, over):
        begins += over.own.first * song.rack[_sampler(song, over)].stretch * now / 240
    mine = clip.start - clip.offset + own.first * stretch * now / 240
    off = (mine - begins + beat / 2) % beat - beat / 2
    if abs(off) < 1e-4:
        return
    if clip.start - off >= 0:
        clip.start = round(clip.start - off, 4)
    elif clip.offset + off >= 0:
        clip.offset = round(clip.offset + off, 4)


# ── the menu ──────────────────────────────────────────────────────────────


def _alone(song: model.Project, pat: model.Pattern, clips: list[model.Clip]) -> model.Pattern:
    """That pattern for these clips only, and a recording on a channel nothing else plays."""
    mine = {c.id for c in clips}
    users = [c for a in _playlists(song) for c in a if c.pattern == pat.id and c.id not in mine]
    if users or any(j.pattern == pat.id for j in song.jam):
        pat = pat.model_copy(deep=True)
        pat.id = new_id("p")
        pat.name = free(pat.name, {p.name for p in song.patterns})
        song.patterns.append(pat)
        for c in clips:
            c.pattern = pat.id
    if is_audio(song, pat):
        ch = _sampler(song, pat)
        if any(ch in p.channels() for p in song.patterns if p.id != pat.id):
            ins = song.rack[ch].model_copy(deep=True)
            ins.name, ins.fresh = free(ins.name, {r.name for r in song.rack}), True
            song.rack.append(ins)
            pat.rows = {str(len(song.rack) - 1): pat.rows[str(ch)]}
    return pat


def fit(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"clips": [id, ...], "tempo"?: "song" | "own", "key"?: "song" | "own", "above"?: true}."""
    want = [str(c) for c in cast("list[Any]", body.get("clips") or [])]
    tempo, key, match = body.get("tempo"), body.get("key"), bool(body.get("above"))
    if not want:
        raise ValueError("clips: which ones?")
    if tempo not in (None, "song", "own") or key not in (None, "song", "own"):
        raise ValueError('tempo and key are "song" or "own"')
    if not (tempo or key or match):
        raise ValueError("what should it match: tempo, key or the track above?")
    song = studio.project.model_copy(deep=True)
    rev = song.model_dump_json()
    if not song.rack:
        raise ValueError("This song's sounds are in FL Studio: change its clips there")
    by_id = {c.id: c for c in song.clips}
    if missing := [c for c in want if c not in by_id]:
        raise ValueError(f"there's no clip {missing[0]}")
    groups: dict[str, list[model.Clip]] = defaultdict(list)
    for cid in dict.fromkeys(want):
        clip = by_id[cid]
        groups[clip.pattern if not match else cid].append(clip)
    said: list[dict[str, Any]] = []
    for clips in sorted(groups.values(), key=lambda g: g[0].lane):
        old = song.pattern(clips[0].pattern)
        if old is None:
            continue
        pat = _alone(song, old, clips)
        learn(song, pat)
        own, audio = pat.own, is_audio(song, pat)
        told: dict[str, Any] = {"name": pat.name}
        to_key = song.key or studio.key()
        t, k = tempo, key
        over: model.Clip | None = None
        if match:
            over = above(song, clips[0])
            up = song.pattern(over.pattern)
            assert up is not None
            learn(song, up)
            own.to, heard = sounds(song, up)
            t, k = "above" if own.to else "song", "above" if heard else "song"
            to_key = heard or to_key
            told["above"] = up.name
        if t:
            if not own.tempo:
                told["no_tempo"] = True
            else:
                own.paced = cast("Any", t)
                pace(song, pat)
        if k:
            if not own.key:
                told["no_key"] = True
            elif k == "own" or to_key:
                own.keyed = cast("Any", k)
                _keyed(song, pat, to_key)
        if over is not None:
            _line_up(song, clips[0], pat, over)
        now, sounding = sounds(song, pat)
        told |= {
            "tempo": round(now or float(song.tempo or 120), 2), "key": sounding, "audio": audio,
            "own_tempo": round(
                fold(own.tempo, float(song.tempo or 120)) if audio else own.tempo, 2
            ),
            "own_key": own.key,
        }  # fmt: skip
        said.append(told)
    if len(said) == 1 and not match:
        one = said[0]
        if tempo and not key and one.get("no_tempo"):
            raise ValueError(f"{one['name']} is too short to have a tempo of its own")
        if key and not tempo and one.get("no_key"):
            raise ValueError(f"No clear key was heard in {one['name']}")
    with studio.lock:
        if studio.project.model_dump_json() != rev:
            raise ValueError("The song changed meanwhile. Try it again")
        studio.put(song.model_dump())
    return {"clips": want, "told": said}


# ── when the song itself changes ──────────────────────────────────────────


def born(old: model.Project, new: model.Project) -> None:
    """The song gets another tempo: notes that never had one of their own were made in the old."""
    was = {p.id: p.own.tempo for p in old.patterns if p.own.tempo}
    for p in new.patterns:  # an open page that hasn't heard of it yet sends the song without it
        if not p.own.tempo and p.id in was and not is_audio(new, p):
            p.own.tempo, p.own.beat = was[p.id], 1.0
    if not old.tempo or old.tempo == new.tempo:
        return
    had = {p.id for p in old.patterns}
    for p in new.patterns:
        if p.id in had and not p.own.tempo and not is_audio(new, p):
            p.own.tempo, p.own.beat = float(old.tempo), 1.0


def follow(song: model.Project) -> bool:
    """After a new tempo: clips with a tempo picked for them keep to it. True: something changed."""
    some = [
        p for p in song.patterns if p.own.paced and (p.own.paced != "song" or is_audio(song, p))
    ]
    for p in some:
        pace(song, p)
    return bool(some)
