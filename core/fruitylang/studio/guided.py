"""Make: a song by answering a few questions, one at a time (studio/web/make.js).

The page asks; here is what an answer means: the styles that suit what you want to make, the parts
such a song needs and in which order, a part that fits what is there already (making.py), and at
the end the whole song on the playlist (jam.py). Everything goes into one loop, the same kind that
Create works on, so whatever can be done there can be done with it too.
"""

from __future__ import annotations

import math
import random
import re
from typing import TYPE_CHECKING, Any

from fruitylang.studio import create, genres, jam, making, meaning, model, voices, writes
from fruitylang.studio.edits import new_id

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

# what can be made -> its name, what that is, and the styles that suit it, the likeliest first
KINDS: dict[str, tuple[str, str, tuple[str, ...]]] = {
    "song": ("A song", "to sing on",
             ("synthwave", "rnb", "futurebass", "disco", "afrobeats", "reggaeton")),
    "beat": ("A beat", "to rap on", ("trap", "boombap", "drill", "lofi", "phonk", "jersey")),
    "dance": ("A dance track", "for the club",
              ("house", "techno", "trance", "dnb", "garage", "amapiano", "afrohouse", "dubstep")),
    "calm": ("Something calm", "to relax to", ("lofi", "cinematic", "afrohouse", "rnb")),
    "film": ("Film music", "for a scene", ("cinematic", "synthwave", "dnb", "trance")),
}  # fmt: skip
# how it can feel -> its name, and the word writes.py knows it by
FEELS: dict[str, str] = {
    "happy": "Happy", "sad": "Sad", "dark": "Dark", "dreamy": "Dreamy", "epic": "Epic",
    "chill": "Chill", "romantic": "Romantic", "tense": "Tense",
}  # fmt: skip
SINGS = ("song", "beat")  # these have room for a voice
FORMS: dict[str, dict[str, tuple[str, ...]]] = {
    "song": {"short": ("intro", "verse", "chorus", "outro"),
             "full": ("intro", "verse", "chorus", "verse", "chorus", "bridge", "chorus", "outro")},
    "dance": {"short": ("intro", "build", "drop", "outro"),
              "full": ("intro", "build", "drop", "breakdown", "build", "drop", "outro")},
    "film": {"short": ("intro", "build", "chorus", "outro"),
             "full": ("intro", "verse", "build", "chorus", "breakdown", "build", "chorus",
                      "outro")},
}  # fmt: skip
LASTS = {"short": 60.0, "full": 165.0}  # seconds it should come near
BIG = ("verse", "chorus", "drop")  # these play longer when there is time
LOW = ("sub", "808", "bass", "log")
RESTS = {  # what waits in a section, beyond what jam.shape takes out: the first tune, or the second
    "intro": ("tune", "voice"), "verse": ("tune",), "build": ("more", "voice"),
    "breakdown": ("more",), "bridge": ("tune",),
}  # fmt: skip
SAID = {  # words for what is made, beyond a style's own
    "song": r"\b(songs?|sing|singing|pop|ballad)\b", "beat": r"\b(beats?|rap|rapping|instrumental)\b",  # noqa: E501
    "dance": r"\b(club|dance|dancing|party|festival|rave|edm)\b",
    "calm": r"\b(calm|calming|relax|relaxing|sleep|study|ambient|meditation|peaceful)\b",
    "film": r"\b(film|movie|scene|trailer|soundtrack|score|game)\b",
}  # fmt: skip


def choices() -> dict[str, Any]:
    """What the page can offer as answers."""
    return {
        "kinds": [{"id": k, "name": name, "about": about, "styles": list(styles)}
                  for k, (name, about, styles) in KINDS.items()],
        "styles": {g: {"name": genres.BY_ID[g].name, "about": genres.BY_ID[g].about,
                       "tempo": genres.BY_ID[g].tempo} for g in making.WHOLE},
        "feels": [{"id": k, "name": v} for k, v in FEELS.items()],
    }  # fmt: skip


def _style(t: str) -> str:
    """The style that is named, by its own name or by a word that goes with it."""
    names = {g: re.sub(r"[^a-z0-9 ]+", " ", genres.BY_ID[g].name.lower()) for g in making.WHOLE}
    said = [(len(n), g) for g, n in names.items() if re.search(rf"\b({re.escape(n)}|{g})\b", t)]
    if said:
        return max(said)[1]
    if re.search(r"\b(hip hop|boom bap)\b", t):
        return "boombap"
    return next((voices.STYLES[w] for w in t.split() if voices.STYLES.get(w) in making.WHOLE), "")


def _kind(t: str, style: str) -> str:
    said = next((k for k, words in SAID.items() if re.search(words, t)), "")
    if said:
        return said
    return next((k for k, (_, _, styles) in KINDS.items() if style in styles[:6]), "song")


def parts_for(style: str, named: set[str]) -> list[str]:
    """What a song in this style is made of, with the parts that were asked for by name."""
    chords, low, tune, more = making.WHOLE[style]
    for part in sorted(named):
        p = create.PARTS.get(part)
        if p is None or p.drum or part in (chords, low, tune, more) or part in writes.SHOTS:
            continue
        if part in LOW:
            low = part
        elif part in ("chords", "pad", "stab", "organ"):
            chords = part
        elif tune in named:
            more = part
        else:
            tune = part
    return ["drums", *dict.fromkeys((chords, low, tune, more))]


def _step(part: str) -> dict[str, Any]:
    if part == "drums":
        return {"part": part, "name": "Drums", "role": "drums", "by": ["tap"]}
    role = "low" if part in LOW else "tune"
    return {"part": part, "name": create.PARTS[part].label, "role": role, "by": ["play", "hum"]}


def begin(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"kind"?, "style"?, "said"?: in one's own words}: an empty loop for it in the song that is
    open, and the parts to make. A song with nothing in it takes the style's tempo too."""
    said = " ".join(create.words(str(body.get("said") or "")[:300]))
    style, kind = str(body.get("style") or ""), str(body.get("kind") or "")
    if style not in making.WHOLE:
        style = _style(said)
    if not style:
        kind = kind if kind in KINDS else (_kind(said, "") if said else random.choice(list(KINDS)))
        style = random.choice(KINDS[kind][2][:4])
    kind = kind if kind in KINDS else _kind(said, style)
    feel = writes.mood_of(said)
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        empty = not song.clips and not any(p.channels() for p in song.patterns)
        create.ours(song)
        if empty:
            song.genre, song.key = style, ""
            song.tempo = float(genres.BY_ID[style].tempo)
            if (
                re.search(r"\bbpm\b|\btempo\b", said)
                and 40 <= (n := create.number(said.split())) <= 300
            ):
                song.tempo = n
        asked = writes.named_key(said)
        if asked and not song.key:
            making.set_key(song, asked)
        pat = create.pattern_of(song, None, 4)
        studio.put(song.model_dump())
    steps = [_step(p) for p in parts_for(style, meaning.parts(said) if said else set())]
    for s in steps[1:]:
        s["role"] = "chords" if s is steps[1] else s["role"]
    return {
        "pattern": pat.id, "bars": pat.bars, "kind": kind, "style": style, "feel": feel,
        "label": genres.BY_ID[style].name, "what": KINDS[kind][0], "tempo": song.tempo,
        "key": song.key, "fresh": empty, "steps": steps, "sings": kind in SINGS,
    }  # fmt: skip


def part(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern", "part", "style", "feel"?, "channel"?: another one instead of that, "not"?: the
    beat to leave out, "seed"?}: a part that fits the loop, made up."""
    style, name = str(body.get("style") or ""), str(body.get("part") or "")
    if style not in making.WHOLE:
        raise ValueError("Pick a style first")
    pid = str(body.get("pattern") or "")
    if studio.project.pattern(pid) is None:
        raise ValueError("That loop isn't in the song any more")
    if name == "drums":
        out = create.add_groove(
            studio, {"pattern": pid, "groove": f"{style}/*", "not": body.get("not")}
        )
        return {"pattern": pid, "part": name, "bars": out["bars"], "beat": out["groove"],
                "channels": [a["channel"] for a in out["added"]], "label": out["groove"]}  # fmt: skip  # noqa: E501
    how = "melody" if (style, name) in making.LINES else making.HOW.get(name, "")
    feel = str(body.get("feel") or "")
    said = f"{how} {feel if feel in FEELS or feel in writes.MOODS else ''}"
    out = making.write(studio, {"pattern": pid, "part": name, "said": said, "seed": body.get("seed"),  # noqa: E501
                                "channel": body.get("channel")})  # fmt: skip
    return {**out, "channels": [out["channel"]]}


def _roles(
    song: model.Project, pat: model.Pattern, steps: list[dict[str, Any]]
) -> dict[str, list[int]]:
    """Which channels are the first tune, the second one and the voice."""
    out: dict[str, list[int]] = {"tune": [], "more": [], "voice": []}
    tunes: list[list[Any]] = [
        s["channels"] for s in steps if s.get("id") == "tune" and s.get("channels")
    ]
    for n, channels in enumerate(tunes):
        out["more" if n else "tune"] += [int(c) for c in channels]
    for ch in pat.channels():
        sound = song.rack[ch].sound if ch < len(song.rack) else ""
        if re.search(r"[\\/](Recordings|Pitched)[\\/]", sound):
            out["voice"].append(ch)
    return out


def _long(form: tuple[str, ...], bars: int, bar: float, goal: float) -> list[int]:
    """How often the loop plays in each section, to come near so many seconds."""
    times = [max(1, math.ceil(jam.LONG / bars)) for _ in form]
    if sum(times) * bars * bar > goal * 1.4:
        times = [max(1, t // 2) for t in times]
    for i, kind in enumerate(form):
        if kind in BIG and (sum(times) + times[i]) * bars * bar <= goal * 1.15:
            times[i] *= 2
    return times


def arrange(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"pattern", "kind", "long": "loop" | "short" | "full", "steps"?: whose "tune"s come and go,
    "instead"?: clips it laid down before}: the loop as a whole song. The loop itself stays."""
    pid, long = str(body.get("pattern") or ""), str(body.get("long") or "full")
    kind = str(body.get("kind") or "")
    if long not in ("loop", *LASTS):
        raise ValueError("long is loop, short or full")
    forms = FORMS.get({"calm": "film", "beat": "song"}.get(kind, kind), FORMS["song"])
    before = studio.project
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        pat = song.pattern(pid)
        if pat is None or not pat.channels():
            raise ValueError("Make a part first")
        old = [c for c in song.clips if c.id in set(body.get("instead") or [])]
        if old:
            a, b = min(c.start for c in old), max(c.start + c.bars for c in old)
            gone = {c.id for c in old}
            song.clips = [c for c in song.clips if c.id not in gone]
            song.sections = [s for s in song.sections if not a <= s.start < b]
            jam._forget(song, [c.pattern for c in old])  # pyright: ignore[reportPrivateUsage]
        others, song.jam = [j for j in song.jam if j.pattern != pid], []
        roles = _roles(song, pat, body.get("steps") or [])
        form, laid = forms.get(long, ("verse",)), list[model.Jam]()
        for one in form:
            made = jam._new(song, {"from": pid, "kind": one})  # pyright: ignore[reportPrivateUsage]
            made.times = 1
            laid.append(made)
            now = song.pattern(made.pattern)
            assert now is not None
            for ch in [c for role in RESTS.get(one, ()) for c in roles.get(role, ())]:
                if len(now.channels()) > 1:
                    jam._drop(now, ch)  # pyright: ignore[reportPrivateUsage]
        song.jam = laid  # a new one is put next to the loop it comes from
        bar = 240 / (song.tempo or 120)
        many = (
            [max(1, 8 // pat.bars)] if long == "loop" else _long(form, pat.bars, bar, LASTS[long])
        )
        if long == "loop":  # the very loop, nothing taken out
            only = song.pattern(song.jam[0].pattern)
            assert only is not None
            for ch in pat.channels():
                jam.copy_part(pat, only, ch)
            song.jam[0].name = "A"
        for j, n in zip(song.jam, many, strict=True):
            j.times = min(jam.MOST, n)
        try:
            studio.put(song.model_dump())
            out = jam.send(studio, {})
        except ValueError:
            studio.put(before.model_dump())
            raise
        song = studio.project.model_copy(deep=True)
        song.jam = [*others, model.Jam(id=new_id("j"), name="A", pattern=pid, times=1)]
        for i, j in enumerate(song.jam):
            j.name = j.name if [x.name for x in song.jam].count(j.name) == 1 else f"Loop {i + 1}"
        studio.put(song.model_dump())
    return {**out, "seconds": round(out["bars"] * 240 / (song.tempo or 120)), "form": list(form)}
