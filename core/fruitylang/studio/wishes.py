# ruff: noqa: E501 -- lists of what people say
"""What can be asked of a loop on the Create tab, beyond adding a part and nudging it
(create.py, spoken.py): effects by what people call them, keys and chords by name, whole beats,
muting and soloing, the feel, the length, and singing into it.

Each takes plain text (`create._plain`) and says what is wanted as fields of a `create.Command`,
or None. The same words always do the same.
"""

from __future__ import annotations

from typing import Any

from fruitylang.studio import dress, spoken, writes
from fruitylang.studio import patterns as re

Wish = dict[str, Any]

# a genre -> how a whole beat of it is asked for (the beats' own names are in spoken.GROOVES)
_ADDING = r"add|give me|make me|bring in|i want|i need|throw in|put in|create|now a|lets"
_ONE = {"a": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "sixteen": 16, "twelve": 12, "couple": 2}  # fmt: skip
_N = r"(\d+|" + "|".join(sorted(_ONE, key=len, reverse=True)) + r")"


def _has(t: str, pattern: str) -> bool:
    return re.search(rf"\b(?:{pattern})\b", t) is not None


def _count(t: str, unit: str) -> int:
    m = re.search(rf"\b{_N}(?: more| of)? {unit}\b", t)
    return 0 if m is None else int(m[1]) if m[1].isdigit() else _ONE[m[1]]


def count_bars(t: str) -> float:
    return float(_count(t, "bars?"))


def voice(t: str, tune: bool) -> Wish | None:
    """ "Let me record", "I want to sing", "record my voice for 4 bars and go silent"."""
    if _has(t, r"stop recording|dont record"):
        return {"do": "stop"}
    own = _has(t, r"(my|the|a|some) (own )?(voice|vocals?|singing|take)") and _has(
        t, r"record|sing|lay down"
    )
    ask = _has(t, r"(let me|lemme|i want to|i wanna|im going to|im gonna|ill|can i|time to|ready to|lets) "
                  r"(record|sing|rap|speak|talk|lay down)|record (me|this|my|a vocal|vocals|voice|now|it)|"
                  r"start recording|sing over (it|this)")  # fmt: skip
    alone = t in ("record", "sing", "rap", "recording")
    if not (own or ask or alone) or (tune and not _has(t, r"voice|vocals?|singing")):
        return None
    quiet = _has(t, r"silent|silence|quiet|mute (it|everything|all|the rest)|a ?cappella|acapella|"
                    r"without (the )?(beat|music|loop|anything)|(nothing|no music|no beat)( else)?|on my own")  # fmt: skip
    return {
        "do": "voice",
        "value": float(_count(t, "bars?")),
        "hints": ("silent",) if quiet else (),
    }


def by_hand(t: str, part: str) -> Wish | None:
    """ "Let me play in the current VST" (the one on the Plugins page), "let me play the last
    instrument", "I'll play a bass": notes from the PC's keyboard. `what`: "plugin", "last" or ""."""
    ask = _has(t, r"(let me|lemme|i want to|i wanna|i will|ill|im going to|im gonna|can i|let us) (just )?(play|jam|"
                  r"tap|perform)|play it (in )?(myself|by hand)|play in (the )?(notes|current|this|last)|"
                  r"(use|with|on|from) (my|the) (pc |computer |laptop )?keyboard|"
                  r"record (the |my |some )?(notes|keys|keyboard)|record (a |the |some )?midi")  # fmt: skip
    if re.fullmatch(r"(let me |ill |i want to )?use my (pc |computer )?keyboard", t):
        return {"do": "playin", "what": "last"}
    if not ask or _has(t, r"play (it|this|that|them) (all|back|again)|play (everything|all of it)|play the "
                          r"(\w+ )?(loop|song|beat|track|section|drop|verse|chorus|intro|outro|bridge|breakdown)$"):  # fmt: skip
        return None
    if _has(t, r"(vst|vsts|vst3|plugin|plug in|plugins)"):
        return {"do": "playin", "what": "plugin"}
    if _has(t, r"instrument|sound|(it|this|that|same|current|last) (one|again)?") and (
            not part or _has(t, r"current|last|same|this")):  # fmt: skip
        return {"do": "playin", "what": "last"}
    return {"do": "playin", "part": part} if part else {"do": "playin", "what": "last"}


def quiet_first(t: str) -> bool:
    """ "Go silent" said by itself, after "let me record"."""
    return bool(re.fullmatch(r"(please )?(go|be|stay|keep) (silent|quiet)( .*)?|go silent.*", t))


def song(t: str) -> Wish | None:
    """About all of it: mix it, save it, one loop to the playlist."""
    loop = r"(just |only )?(this|the|that|my) (loop|section|one|part|beat|pattern)"
    if _has(t, rf"(send|put|move|copy|drop|throw|add) {loop}( only| alone| just)? "
               r"(to|on|onto|in|into) (the |my )?(main )?(playlist|song|arrangement|timeline)|"
               rf"(send|export) (just|only) (this|the loop)|send {loop}"):  # fmt: skip
        return {"do": "send", "hints": ("only",)}
    if (
        _has(t, r"save( it| this| the song| my song| the project| my project)?$")
        and len(t.split()) < 6
    ):
        return {"do": "save"}
    if _has(t, r"mix (it|this|everything|all of it|the song|the beat)|finish the mix|master (it|this)|polish( it)?|"
               r"(sound|make it) (more )?(professional|finished|polished|radio ready|industry|studio quality)|"
               r"balance (it|everything|the levels|the mix)|fix the (mix|levels)"):  # fmt: skip
        return {"do": "mix"}
    if re.fullmatch(
        r"redo( it| that)?|undo the undo|put it back( how it was)?|actually keep it", t
    ):
        return {"do": "redo"}
    return None


def key(t: str, part: str) -> Wish | None:
    """ "Change the key to D minor", "up two semitones", "make it major"."""
    to = writes.named_key(t)
    if to and (_has(t, r"key|transpose|move it|change it|switch") or (not part and not _genre(t))):
        return {"do": "key", "what": to}
    if _has(t, r"relative (key|major|minor)"):
        return {"do": "key", "what": "relative"}
    if _has(t, r"original key"):
        return {"do": "key", "what": "original"}
    n = _count(t, r"(half steps?|semi ?tones?)") or 2 * _count(
        t, r"(whole steps?|tones?|whole tones?)"
    )
    if n:
        down = _has(t, r"down|lower|flat")
        return {"do": "transpose" if part else "key", "part": part, "value": float(-n if down else n),
                "what": f"{'-' if down else '+'}{n}"}  # fmt: skip
    m = re.search(
        r"\b(?:make|turn|change|switch) (?:it|this|the song|the key)(?: to| into)? (minor|major)\b",
        t,
    )
    if m:
        return {"do": "key", "what": m[1]}
    return None


def _genre(t: str) -> str:
    for name in sorted(spoken.GROOVES, key=len, reverse=True):
        if re.search(rf"\b{name}\b", t):
            return spoken.GROOVES[name][0]
    return ""


def whole(t: str, part: str) -> Wish | None:
    """ "Make me a whole trap beat", "a lofi track", "surprise me"."""
    if _has(
        t,
        r"surprise me|something random|random beat|anything you (like|want)|you (choose|pick|decide)",
    ):
        return {"do": "whole", "what": _genre(t)}
    if _has(t, r"remove|delete|play|send|mute|louder|quieter|save"):
        return None
    big = _has(
        t,
        r"(whole|full|complete|entire|finished) (\w+ ){0,3}(beat|track|song|loop|thing|instrumental|one)",
    )
    made = _genre(t) and _has(t, r"(track|instrumental|song|tune|banger|loop)") and _has(
        t, rf"{_ADDING}|make|write|start")  # fmt: skip
    short = (
        _genre(t) and _has(t, r"(track|instrumental|song|tune|banger|loop)$") and len(t.split()) < 6
    )
    if (big or made or short) and part in ("", "drums"):
        return {"do": "whole", "what": _genre(t)}
    return None


def effect(t: str, part: str) -> Wish | None:
    """ "More reverb on the lead", "distort the bass", "take off the delay", "make it darker"."""
    if _has(
        t,
        r"dry|no effects|without effects|(remove|take off|kill|clear|lose) (all )?(the )?effects|clean it up",
    ):
        return {"do": "dry", "part": part}
    if re.search(r"\bmake .*\b(sound )?(more )?lo ?fi$", t):
        return {"do": "fx", "part": part, "what": "tape", "value": 1.0}
    name, preset = dress.asked(t)
    if not name:
        return None
    words = dress.TONES[name][1] if name in dress.TONES else dress.FX[name].words
    m = re.search(rf"\b(?:{words})\b", t)
    if m is None:
        return None
    after = re.sub(r"\bthat (goes|sounds)\b.*", "", t[m.end() :]).split()
    before = t[: m.start()].split()
    if _is_part(m.group().split()[0]) and (
        before[-1:] in (["a"], ["an"], ["some"]) or (not after and _has(t, _ADDING + "|make"))
    ):
        return None  # "make a wobble": a bass, not an effect
    # "a distorted 808" asks for a sound: the word stands right before what it describes
    if after and before[-1:] != ["more"] and _is_part(after[0]) and (
        not before or before[-1] in ("a", "an", "some", "with", "now", "add", "me")
        or _has(t, _ADDING)
    ):  # fmt: skip
        return None
    if after and _is_part(after[0]) and not before and m.group().endswith(("er", "y", "ed")):
        return None
    off = _has(
        t,
        r"no( more)?|remove|without|take (off|out|away)|take (\w+ ){1,3}off|get rid of|"
        r"kill|turn off|lose|stop the",
    )
    less = (
        _has(t, r"less|reduce|a little less|not so much|too much|softer|lower")
        and "less" not in m.group()
    )
    lots = _has(
        t,
        r"lots?|a lot|loads|tons|heavy|heavily|drown|soaked?|much|really|very|extreme|way more|max",
    )
    value = -9.0 if off else -1.0 if less else 2.0 if lots else 0.5 if _has(
        t, r"a (little|bit|touch|hint|tiny)|slightly|subtle") else 1.0  # fmt: skip
    return {"do": "fx", "part": part, "what": name, "value": value, "sound": preset,
            "all": _has(t, r"everything|all of it|the whole (thing|loop)|all of them")}  # fmt: skip


def _is_part(word: str) -> bool:
    from fruitylang.studio import create

    return word in create.DRUM_WORDS or word == "sound" or any(
        word == w.split()[0] for p in create.PARTS.values() for w in p.words)  # fmt: skip


def stage(t: str, part: str) -> Wish | None:
    """Who is heard, and from where."""
    if _has(t, r"un ?solo|(bring|turn|put) (everything|it all|all of it|them all) back( on| in)?|"
               r"everything (back|again)|un ?mute (everything|all|it all)|all of them again"):  # fmt: skip
        return {"do": "unmute"}
    if _has(t, r"un ?mute|bring back|(turn|put) (the )?\w+( \w+)? back (on|in)") and part:
        return {"do": "unmute", "part": part}
    if part and not (
            _has(t, r"solo") and _has(t, _ADDING + r"|make|a|an|another|some|start with|build")) and (_has(t, r"solo|on (its|their) own|by itself|by themselves")
                 or (re.search(r"\b(just|only) (play |hear )?the\b|\bonly$|\b(hear|play) (just|only)\b", t)
                 and not _has(t, _ADDING))):  # fmt: skip
        return {"do": "solo", "part": part}
    if _has(t, r"mute|silence the|shut up the"):
        return {"do": "mute", "part": part}
    side = 0.0
    if _has(t, r"pan|(to|on) the (left|right)|hard (left|right)|(left|right) (side|speaker|ear)|cent(er|re)( it)?|"
               r"in the middle") and not _has(t, r"wide"):  # fmt: skip
        if _has(t, r"left"):
            side = -1.0 if _has(t, r"hard|all the way|fully") else -0.45
        elif _has(t, r"right"):
            side = 1.0 if _has(t, r"hard|all the way|fully") else 0.45
        elif not _has(t, r"cent(er|re)|middle"):
            return None
        return {"do": "pan", "part": part, "value": side, "what": "set"}
    m = re.search(r"\b(\d{1,3}) ?(?:percent|per cent)\b", t)
    if m:
        return {"do": "level", "part": part, "value": min(100.0, float(m[1]))}
    return None


def feel(t: str, part: str) -> Wish | None:
    """How it is played, and how long the loop is."""
    if _has(t, r"straight(er|en)?( it| feel)?|no swing|without swing|un ?swing") and not _has(
        t, r"straight up"
    ):
        return {"do": "swing", "part": part, "value": 0.0, "what": "set"}
    if _has(t, r"swing|swung|shuffle|swingier|groovier"):
        by = 0.12 if _has(t, r"a (little|bit|touch)|slight(ly)?|light") else 0.36 if _has(
            t, r"heavy|hard|lots|a lot|really|full") else 0.24  # fmt: skip
        return {
            "do": "swing",
            "part": part,
            "value": -0.1 if _has(t, r"less") else by,
            "what": "set",
        }
    if _has(t, r"humani[sz]ed?|more human|looser|loosen( it| up)?|less robotic|(too )?robotic|more natural|"
               r"more live|less stiff|(too )?stiff"):  # fmt: skip
        return {"do": "human", "part": part}
    if _has(
        t,
        r"quanti[sz]ed?|tighten( up| it)?|tighter timing|on the grid|(more )?in time|on beat|fix the timing",
    ):
        return {"do": "tight", "part": part}
    if _has(t, r"double (time|speed)|twice as fast|double the speed"):
        return {"do": "quick", "part": part}
    if _has(t, r"half (time|speed)|half as fast|twice as slow") and part != "drums" and not _has(
            t, r"beat|groove|rhythm"):  # fmt: skip
        return {"do": "slow", "part": part}
    if _has(t, r"revers(e|ed)|backwards?"):
        return {"do": "reverse", "part": part}
    if _has(t, r"harmon(y|ies|i[sz]e)|add a third|in thirds") and not (
            part in ("", "chords") and _has(t, _ADDING + r"|make|start with|build|now|some|a|with|another|then")):  # fmt: skip
        return {"do": "harmony", "part": part}
    if _has(t, r"layer|thicken|thicker|double (up )?the|stack|beef (it )?up") and not _has(
        t, r"double the loop"
    ):
        return {"do": "layer", "part": part}
    if _has(t, r"(hats?|snare|drum|kick) rolls?|roll the|with a roll|(add|some|a) rolls?"):
        return {
            "do": "roll",
            "part": part if part not in ("", "drums") else "hats" if "hat" in t else "snare",
        }
    if _has(t, r"(drum )?fills?") and not _has(t, r"fill (it|in|up)"):
        return {"do": "fill", "part": ""}
    return None


def length(t: str) -> Wish | None:
    if _has(
        t,
        r"(double|extend) the (loop|length|pattern)|twice as long|loop longer|longer loop|make it longer",
    ):
        return {"do": "bars", "what": "longer"}
    if _has(
        t,
        r"(halve|half) the (loop|length|pattern)|half as long|loop shorter|shorter loop|make it shorter",
    ):
        return {"do": "bars", "what": "shorter"}
    n = _count(t, "bars?")
    if n and _has(t, r"loop|make (it|this)|long|pattern|bars?$"):
        return {"do": "bars", "value": float(n)}
    return None


def another(t: str, part: str) -> Wish | None:
    """The same part, written anew."""
    if _has(t, r"section|scene|sound|part of the song|idea|drum kit"):
        return None
    tune = r"(melody|bassline|bass line|line|tune|notes|chords|progression|riff|hook|lead|version|one|thing)"
    if _has(t, rf"(another|different|new|other) (\w+ )?{tune}|something (else|different)|switch it up|re ?write|"
               rf"(change|swap) (the|up the|up) {tune}|try (another|something)|not that( one)?|"
               r"(give me|play) (another|a different)"):  # fmt: skip
        if part == "drums":
            return None
        return {"do": "vary", "part": part}
    return None


def wish(t: str, part: str, tune: bool) -> Wish | None:
    """The first of all these that the words ask for."""
    hums = _has(t, r"hum|ill (sing|play) (it|the|a)")
    if tune and _has(t, r"that goes") and _is_part(t.split(" that goes")[0].split()[-1]):
        return None  # "a wobble that goes": the hum follows, whatever else the word means
    return (
        song(t)
        or by_hand(t, part)
        or voice(t, tune)
        or (None if hums else whole(t, part))
        or key(t, part)
        or stage(t, part)
        or another(t, part)
        or effect(t, part)
        or feel(t, part)
        or length(t)
    )


# ── the list of what can be said, for the page ───────────────────────────

GUIDE: list[tuple[str, list[str]]] = [
    ("Whole beats", ["Make me a whole trap beat", "A full lofi loop in F minor", "Surprise me",
                     "A house track", "A complete amapiano beat"]),
    ("Drums", ["Four on the floor", "A boom bap beat", "Drill drums", "Add a clap and hats", "A drum fill",
               "Hat rolls", "Another snare sound", "Drums busier", "Clap on two and four", "Hats on the offbeat",
               "Take the drums out", "Switch up the drums"]),
    ("Tunes it writes", ["Give me a bassline", "A flute melody", "Sad chords", "A slow piano melody",
                         "An arpeggio going up and down", "Strings", "Offbeat bass", "Another melody", "What's missing?",
                         "I don't like the bass"]),
    ("Chords and key", ["Chords A minor F C G", "Jazzy chords", "One five six four", "Change the key to D minor",
                        "Up two semitones", "Make it major", "Make it sadder", "Add sevenths",
                        "What key is it in?"]),
    ("Play it on your keyboard", ["Let me play the last instrument", "Let me play the current VST", "Let me play a bass",
                                  "Let me play the drums"]),
    ("Hum or sing", ["A sub bass that goes…", "Let me hum the lead", "Let me record", "Let me record and go silent",
                     "Record my voice for 4 bars"]),
    ("Your recorded voice", ["Tune my voice", "Correct my singing gently", "Snap my voice to the notes", "Make my voice deeper",
                             "Make me sound like a robot", "Add a harmony to my voice", "Add an octave below my voice",
                             "Sing it an octave down", "Make my voice whisper", "Take Pitch off my voice"]),
    ("Hear yourself", ["Let me hear myself", "Monitor my voice on track 3", "Stop hearing myself"]),
    ("Sounds", ["A sad guitar", "A frozen lake", "Another sound", "A darker bass", "Layer the lead", "A riser",
                "A saxophone", "Kalimba", "Replace the piano with strings", "Play the melody on a flute"]),
    ("Effects", ["Reverb on the lead", "More echo", "Distort the bass", "Muffle the drums", "Sidechain the pads",
                 "Chop up the vocal", "Make it lofi", "Brighter", "No effects", "Boost the lows",
                 "Make the kick hit harder"]),
    ("Mix", ["Louder", "Mute the hats", "Solo the bass", "Bring everything back", "Pan the hats left",
             "Bass at 60 percent", "Mix it", "I can't hear the lead",
             "Mute everything but the drums"]),
    ("Feel", ["More swing", "Humanize it", "Double time", "Reverse the lead", "An octave down", "Tempo 140",
              "Make it 8 bars", "Ten BPM faster", "Shorter notes", "Arpeggiate the chords",
              "Make the bass follow the kick"]),
    ("The song", ["Now the drop", "New section", "Go back to the verse", "Play it all", "Send this loop to the main playlist",
                  "Send it", "Undo", "Save it"]),
    ("All in one breath", ["Add a bass, make it darker and mute the hats", "Make the bass and the lead wider",
                           "Everything quieter except the drums", "Mute the drums for four bars",
                           "In two bars bring the drums back", "Sad chords in D minor at 140 BPM",
                           "Turn the bass up by 3 dB"]),
    ("Presets", ["Show me the pad sounds", "Next sound", "Use Reese for the bass", "A pluck from Kaleido",
                 "What sound is the bass?", "A random sound for the lead", "Tune everything"]),
    ("The background", ["Show me the ocean", "Purple and orange stars", "Make the background blue", "Neon city",
                        "Northern lights", "Hexagons", "Spin the tunnel slowly", "Laser show", "Surprise me with the background",
                        "Normal background"]),
    ("The app", ["Now on the main playlist", "Now on the loop", "Open the mixer", "Metronome on", "Full screen",
                 "Master volume to 70 percent"]),
    ("New sounds from your words", ["Make me a dark rough bass sound like a chainsaw", "Make the pad sound like wind and glass",
                                    "Show my sounds"]),
    ("Ask what is there", ["What's wrong with my mix?", "Is anything clashing?", "Which part is the loudest?",
                           "What effects are on the bass?", "What chords does the piano play?", "Analyze the audio clip",
                           "What key is the clip in?", "Analyze the main playlist"]),
    ("Your own words", ["When I say lights out, mute the drums and muffle the chords", "What did I teach you?"]),
    ("Main playlist", ["Quantize the main playlist", "Move the drums to bar 9 on the main playlist",
                       "Swap the verse and the drop on the main playlist", "Play the main playlist",
                       "Add a pad to the drop on the main playlist", "Send this loop to the main playlist after the drop",
                       "Close the gaps on the main playlist", "Repeat the drop on the main playlist"]),
    ("Create playlist", ["Move the drop before the verse", "Swap the intro and the drop", "Play the drop four times"]),
]  # fmt: skip
