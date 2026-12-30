"""What people say while they make a beat, beyond the names of the parts (create.py): beats by
name ("four on the floor", "boom bap"), several things in one breath ("a kick and a clap, then a
bass that goes"), nudges ("busier", "darker", "an octave down") and the parts of a song ("now the
drop", "play it all", "send it"). No guessing machine: the same words always do the same."""

from __future__ import annotations

from fruitylang.studio import patterns as re

# said -> (genre, the beat's name in drums.PATTERNS). The longer name wins
GROOVES: dict[str, tuple[str, str]] = {
    "four on the floor": ("house", "Four on the floor"),
    "four to the floor": ("house", "Four on the floor"),
    "house": ("house", "Four on the floor"),
    "deep house": ("house", "Deep and loose"),
    "two step": ("garage", "Two step"),
    "garage": ("garage", "Two step"),
    "uk garage": ("garage", "Two step"),
    "jersey club": ("jersey", "Five kicks"),
    "jersey": ("jersey", "Five kicks"),
    "phonk": ("phonk", "Drift"),
    "afro house": ("afrohouse", "Hand drums"),
    "rnb": ("rnb", "Late night"),
    "swingbeat": ("rnb", "Swingbeat"),
    "disco": ("disco", "Mirror ball"),
    "cinematic": ("cinematic", "War drums"),
    "war drums": ("cinematic", "War drums"),
    "techno": ("techno", "Warehouse"),
    "hypnotic": ("techno", "Hypnotic"),
    "warehouse": ("techno", "Warehouse"),
    "broken beat": ("techno", "Broken"),
    "trance": ("trance", "Driving"),
    "trap": ("trap", "Rolling hats"),
    "rolling hats": ("trap", "Rolling hats"),
    "triplet": ("trap", "Triplet flow"),
    "drill": ("drill", "Sliding snare"),
    "boom bap": ("boombap", "Head nod"),
    "hip hop": ("boombap", "Head nod"),
    "old school": ("boombap", "Straight up"),
    "lo fi": ("lofi", "Dusty"),
    "lofi": ("lofi", "Dusty"),
    "chill": ("lofi", "Lazy kick"),
    "breakbeat": ("dnb", "Shuffled"),
    "drum and bass": ("dnb", "Two step"),
    "jungle": ("dnb", "Shuffled"),
    "stepper": ("dnb", "Stepper"),
    "future bass": ("futurebass", "Big drop"),
    "dubstep": ("dubstep", "Half step"),
    "half time": ("futurebass", "Half time"),
    "synthwave": ("synthwave", "Night drive"),
    "eighties": ("synthwave", "Big snare"),
    "rock": ("synthwave", "Big snare"),
    "dembow": ("reggaeton", "Dembow"),
    "reggaeton": ("reggaeton", "Dembow"),
    "latin": ("reggaeton", "Dembow and clave"),
    "afrobeats": ("afrobeats", "Syncopated"),
    "afrobeat": ("afrobeats", "Syncopated"),
    "afro": ("afrobeats", "Syncopated"),
    "clave": ("afrobeats", "Three two clave"),
    "amapiano": ("amapiano", "Log groove"),
}
# on their own these mean something else, or are a sound's name: only with a drum word beside them
SHY = {"half time", "house", "trance", "trap", "garage", "chill", "rock", "clave", "triplet",
       "latin", "stepper", "hypnotic", "warehouse", "drill", "eighties", "old school", "techno",
       "uk garage", "jersey", "jersey club", "phonk", "afro house", "rnb", "disco", "cinematic",
}  # fmt: skip

# a part of the song -> what it is made of: see jam.shape
SECTIONS: dict[str, str] = {
    "intro": "intro", "introduction": "intro", "verse": "verse", "chorus": "chorus",
    "hook section": "chorus", "drop": "drop", "breakdown": "breakdown", "break down": "breakdown",
    "bridge": "bridge", "outro": "outro", "ending": "outro",
    "build up": "build", "buildup": "build",
}  # fmt: skip

# speech engines write these otherwise, and people say them otherwise. Applied to plain words
SWAPS: list[tuple[str, str]] = [
    (r"\b(4|for|four|fore) (on|to|in|and) the (floor|flor|for|flaw)\b", "four on the floor"),
    (r"\bfour on (a )?floor\b", "four on the floor"),
    (r"\bboom ?(bap|bab|back|bat)\b", "boom bap"),
    (r"\bbreak beat\b", "breakbeat"),
    (
        r"\b(d and b|dnb|d n b|drum n bass|drum in bass|"
        r"drums and bass(?= (beat|loop|track|groove|pattern|break|rhythm|song)))\b",
        "drum and bass",
    ),
    (r"\bhalf ?time\b", "half time"),
    (r"\b(dem bow|dembo|them bow)\b", "dembow"),
    (r"\breggae ?ton\b", "reggaeton"),
    (r"\b(two|to|too|2) step\b", "two step"),
    (r"\bafro ?beats?\b", "afrobeats"),
    (r"\bafro ?house\b", "afro house"),
    (r"\b(r and b|r ?n ?b|r&b)\b", "rnb"),
    (r"\bdub step\b", "dubstep"),
    (r"\b(u ?k|you kay) garage\b", "uk garage"),
    (r"\bfonk\b", "phonk"),
    (r"\b(ama ?piano|i'?m a piano)\b", "amapiano"),
    (r"\b80s\b", "eighties"),
    (r"\bsynth ?wave\b", "synthwave"),
    (r"\b(high|hi|height|hide|hay|i) ?(hats?|heads?|hearts?|house)\b", "hats"),
    (r"^(ill|i will|and) do that$", "undo that"),
    (r"\b(cake|kik|kicked|quick|kit|kig)(?= (drum|and|on|in)\b|$)", "kick"),
    (r"\b(clapped|clamp|clab)\b", "clap"),
    (r"\b(sneer|snared|snail|snares)\b", "snare"),
    (r"\b(leed|leeds|led|lied)\b", "lead"),
    (r"\b(sin|sent|synt|scent|sins|cinth|since) (lead|pad|bass|line)\b", r"synth \2"),
    (r"\b(some|sub|sob|sup) (base|bass)\b", "sub bass"),
    (r"\b(cords?|chorts|accords|courts|quartz)\b", "chords"),
    (r"\bcourt(?= progression)", "chord"),
    (r"\b(loaf ?y|loafi|low ?fi|lo ?fi)\b", "lofi"),
    (r"\b(trap|house|drill|lofi|hip hop|techno|phonk|garage) (be|bee|bees|beet|bead)$", r"\1 beat"),
    (r"\b(quanti ?s(e|is|ed)?|quantis|quanti|quant is)\b", "quantize"),
    (r"^(add )?analog drums?\b", "add a log drum"),
    (r"\beight hundred (and )?eight\b", "808"),
    (r"\b(plug|pluck) (in|end|and) (a|an|our) (arc|art|harp|arp|ark)\b", "pluck and an arp"),
    (r"\b(arc|ark)(?= (louder|quieter|faster|slower|up|down|goes)\b|$)", "arp"),
    (r"\bpunchyer\b", "punchier"),
    (r"\bplucked\b", "pluck"),
    (r"\bmellow dee\b", "melody"),
    (r"\baddison\b", "add a sub"),
    (r"\b(base|based|bassed|vase)\b", "bass"),
    (r"\bplay ?(less|lists?)\b", "playlist"),
    (
        r"\b(main|mane|maine|men|may(?= in)|made) (in )?(playlist|place ?list|play is|plays)\b",
        "main playlist",
    ),
    (r"\b(play|played|playing) (at|it|them|that) all\b", "play it all"),
    (r"\bplaying all\b", "play it all"),
    (
        r"(?<!bring )(?<!put )(?<!throw )(?<!drop )(?<!it )(?<!chuck )(?<!pop )(?<!lay )"
        r"\bin (a|an|some)\b(?! (minor|major|flat|sharp|cathedral|church|hall|room|cave))",
        r"and \1",
    ),
    (r"\bwarm pet\b", "warm pad"),
]
_APART = re.compile(
    r"\b(?:and then|and now|and also|and after that|after that|then|and|also|plus|with|but)\b"
)
_KEEP = ("drum and bass", "clean and clear")


def mend(t: str) -> str:
    for find, put in SWAPS:
        t = re.sub(find, put, t)
    return t


def groove(t: str, drummy: bool) -> tuple[str, str] | None:
    """The beat that is named in plain text. `drummy`: a drum or a beat is asked for too."""
    for name in sorted(GROOVES, key=len, reverse=True):
        if re.search(rf"\b{name}\b", t) and (drummy or name not in SHY):
            return GROOVES[name]
    return None


def section(t: str) -> str:
    """The part of a song that is named, or ""."""
    for name in sorted(SECTIONS, key=len, reverse=True):
        if re.search(rf"\b{name}\b", t):
            return SECTIONS[name]
    return ""


def clauses(t: str) -> list[tuple[int, int]]:
    """Where each request of a sentence begins and ends, counted in words."""
    from fruitylang.studio import phrasing

    words = t.split()
    held: set[int] = set()  # an "and" that belongs to a name or a number
    for name in _KEEP:
        w = name.split()
        for i in range(len(words) - len(w) + 1):
            if words[i : i + len(w)] == w:
                held.update(range(i, i + len(w)))
    held.update(i for i in range(1, len(words)) if words[i - 1] == "hundred")
    at = [0]
    for i, _w in enumerate(words):
        at.append(at[-1] + len(words[i]) + 1)
    cuts: list[tuple[int, int]] = []
    for m in _APART.finditer(t):
        first, last = at.index(m.start()), at.index(m.start()) + len(m.group().split())
        if first not in held and not phrasing.held(words, first):
            cuts.append((first, last))
    out: list[tuple[int, int]] = []
    begin = 0
    for a, b in [*cuts, (len(words), len(words))]:
        if a > begin:
            out.append((begin, a))
        begin = max(begin, b)
    return out
