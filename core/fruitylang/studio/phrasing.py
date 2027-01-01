# ruff: noqa: E501 -- lists of what people say
"""The many ways people ask for the same thing on the Create tab: "take the drums out", "no drums",
"ditch the drums" and "get rid of the drums" are one request.

`plain` takes the politeness off ("could you maybe add a clap please" -> "add a clap"); `order`
reads the rest, before wishes.py and create.py do, and says what is wanted as fields of a
`create.Command`, or None: then they read it. No guessing machine: the same words always do the same.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

from fruitylang.studio import patterns as re
from fruitylang.studio import spoken, writes

Wish = dict[str, Any]

_THE = r"(?:(?:the|my|that|this|those|these|our|all|of|them|a|an|some|any) )*"
_IT = r"(?:it|that|this|everything|it all|all of it|the (?:beat|loop|song|track|music|whole thing|volume))"
_AMT = r"(?: (?:a (?:tiny |little |wee )?(?:bit|little|touch|notch|hair|lot|smidge)|a (?:bit )?(?:more|less)|slightly|some|more|way|loads|much|please|in the mix|(?:in|on) (?:it|there)))*"
_BE = r"(?:s| is| are| sounds?| feels?| seems?)"
_TOO = r"(?:way too|much too|a bit too|a little too|far too|too|so|really|kinda|a bit|a little|pretty|just)"
_NUM = (r"(?:\d{2,3}|(?:(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|fifteen|"
        r"sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|eighty|ninety|hundred|oh|a|and)(?: |$))+)")  # fmt: skip

_KIND = r"(?:please|thanks|thank you|bro|bruh|man|dude|mate|okay|ok|for me|real quick|if you can|will you|would you|yeah|right|i think|i guess|you know|then)"
_POLITE = [
    r"^(?:(?:hey|yo|okay|ok|alright|right|so|um|uh|er|hmm|well|oh|please|maybe|actually|yeah|yes|cool|great|nice|good|perfect|awesome|flang|fruity ?lang|fruity) )+(?=\w+ \w)",
    r"^(?:can|could|would|will) (?:you|u) (?:please |maybe |just |kindly |also |possibly )*",
    r"^(?:i want|i need|i would like|id like|id love|i would love|we need|we want|i wanna have) (?:you|u) to (?:please |just )?",
    r"^(?:(?:do you think|is it possible) (?:you|we) (?:could|can)|how about (?:you|we)|why dont (?:you|we)|lets try and|lets just|go ahead and|go and|try and|try to|just go|see if you can|feel free to) ",
    r"^(?:please|maybe|perhaps) (?=\w)",
    r"^just (?=(?:add|make|give|put|bring|write|remove|delete|take|get|turn|change|swap|mute|start|do|try|use|set|speed|slow|a|an|some)\b)",
    r"^(?:come up with|think of|find me|get me|hook me up with|ill take|ill have|(?:can|could|may) i (?:get|have)|let me (?:get|have)) (?=(?:a|an|some|another|the)\b)",
]  # fmt: skip


def plain(t: str) -> str:
    """The same request without the words that only make it friendly."""
    out = t
    for _ in range(2):
        for p in _POLITE:
            out = re.sub(p, "", out)
    side = (
        out
        if re.search(r"\b(?:pan(?:ned)?|hard|(?:to|on|towards) the|more|far|the way) right$", out)
        else ""
    )
    out = side or re.sub(rf"(?<=\w)(?: {_KIND})+$", "", out)
    out = re.sub(r"^(pan (?:.+)) right$", r"\1 to the right", out) if side else out
    out = re.sub(
        r"^(?:id|i would|i) (?:like|love) (?=(?:a|an|some|to (?:have|hear|add))\b)", "i want ", out
    )
    out = re.sub(
        r"^(?:chuck|stick|slap|lay|pop|toss|whack|slide|sneak|layer) (?:in |down |on )?(?=(?:a|an|some|another)\b)",
        "add ",
        out,
    )
    out = re.sub(r"^drop (?:in |me |us )?(?=(?:a|an|some|another)\b)", "add ", out)
    # "louder than the snare": that it should be louder is what counts
    out = re.sub(
        rf"(\b(?:\w+er|(?:more|less) \w+)) than (?:(?:the|my|our) )?(?:{names()}|it (?:is|was)(?: now)?|before|now|everything(?: else)?|the rest)$",
        r"\1",
        out,
    )
    return out.strip() or t


def names() -> str:
    """Every word for a part, as a pattern."""
    return _names()


def undoes(t: str) -> bool:
    return _all(t, _UNDO)


# ── what is wrong with it, what is wanted of it ──────────────────────────

FEELS = {  # make it ... -> the chords' mood
    r"sad(der)?|more sad|depressing|gloomy|melanchol(y|ic)|moody|moodier|lonely": "sad",
    r"happ(y|ier)|cheerful|joyful|more fun|fun|playful|cute": "happy",
    r"emotional|heartfelt|touching|deeper feeling": "emotional",
    r"uplifting|hopeful|inspiring|triumphant": "uplifting",
    r"spook(y|ier)|scar(y|ier)|creep(y|ier)|eerie|haunt(ed|ing)|horror|evil|tense|suspenseful|mysterious|sinister": "tense",
    r"epic|cinematic|heroic|dramatic|like a movie": "epic",
    r"chill(er|ed)?|relax(ed|ing)|calm(er|ing)?|peaceful|laid back chords": "chill",
    r"dream(y|ier)|floaty|floating|magical|nostalgic": "dreamy",
    r"jazz(y|ier)?": "jazz", r"soul(ful)?|neo soul|r and b|rnb": "soul", r"gospel|churchy": "gospel",
    r"romantic|sexy|sensual|love song": "romantic", r"blues(y|ier)?": "blues",
    r"poppy|poppier|catchy|catchier": "pop",
}  # fmt: skip
_UNDO = (r"(?:(?:go|put it|take it|change it|set it|bring it|get it|put everything) )?back to (?:how|what|the way) it (?:was|sounded)(?: before)?|"
         r"take (?:that|it) back|(?:put|change) (?:it|that) back(?: (?:how|the way) it was)?|(?:like|the way) it was(?: before)?|"
         r"(oops|whoops|woops|revert|roll back|undo)( it| that| this| the last (one|thing|change))?|"
         r"(thats|that was|this is|its) (wrong|a mistake|not (it|right|what i (want|wanted|meant|said|asked for)))|"
         r"nah( .*)?|nope( .*)?|no no( no)?|no (not that|thats wrong|i didnt .*|go back|undo.*|dont)|(that was )?my bad|"
         r"i didnt (want|mean|ask for|say) (that|it|this)|go back( one| a step)?|(it was|it sounded) better before|"
         r"(before was|i liked it) better( before)?|i preferred it before|how it was( before)?|dont do that|wait (go back|no)")  # fmt: skip
_NICE = (r"(i|we) (really )?(like|love|dig) (it|that|this)( one| a lot| so much)?|(oh |ooh |wow )?(thats|this is|its|that is|sounds?) "
         r"(so |really |pretty |actually )?(sick|fire|dope|lit|nice|good|great|perfect|amazing|awesome|cool|beautiful|crazy|hard|a banger|better|lovely|the one|insane)|"
         r"(so )?(perfect|nice( one)?|great|awesome|amazing|dope|beautiful|lovely|love it|sick|cool|wow|good job|well done|exactly|hell yeah)|"
         r"(lets )?(keep|leave) (it|that|this|that one)( like that| how it is| in| as it is)?|(thats )?much better|were good")  # fmt: skip
_MISSING = (r"(it |this |that |its |the (beat|loop) )?(needs|is missing|missing|wants|could use) something( else| more| extra)?|"
            r"(add|give me|write|throw in|bring in|put in|play|make) (me )?(something|anything)( new| more| extra| cool| nice| fresh)?( to it| on it| in)?|"
            r"what(s| is) (missing|next)|what (else )?(does it need|should i add|can i add|else)( next)?|"
            r"(its |it (is|sounds|feels) |sounds |feels |this (sounds|feels) )?((way |a bit |a little |too |so |kinda |very |really )*)(empty|bare|naked|bland and empty|sparse)|"
            r"(make it |make this )?(fuller|more full|bigger sounding)|(fill|flesh) (it|this) (out|up)|fill (it|this)|build (it|this|on it|on this) up|build on (it|this)|"
            r"(add|give me|just )?( ?)(more( stuff| parts| sounds| instruments| elements)|one more( thing| part| sound| instrument)?)|keep (going|building|adding)|go on|whats next|next (part|sound|instrument|one)|add to (it|this)")  # fmt: skip
_DULL = (r"((its|thats|this is|it (is|sounds|feels|gets)|sounds|feels) )?((getting|a bit|a little|too|so|kinda|very|really|kind of|pretty) )*"
         r"(boring|repetitive|stale|plain|bland|generic|dull|the same|basic|samey)|"
         r"(mix|spice|switch|flip|change|shake) (it|this|that|things) (up|around)|make it (more )?(interesting|varied|different|unique|less boring)|"
         r"i (dont|do not) (really )?(like|love|want|dig) (it|that|this)( one)?|i hate (it|that|this)|(give me|try|make|do) (a )?(variation|different version|something else)( of (it|this|that))?|vary it")  # fmt: skip
_BUSY = (r"((its|thats|this is|it (is|sounds|feels)|sounds|feels) )?((a bit|a little|way|too|so|very|really) )*(busy|cluttered|crowded|messy|chaotic|much|full|hectic)|"
         r"(theres )?too much (going on|happening|stuff)|too many notes|(thin|clear) it out|declutter( it)?|give it (some )?(space|room)|let it breathe|make it (more )?(minimal|simple|basic|minimalist)")  # fmt: skip
_LIVELY = (r"(it |this |we )?(needs? |give (it|me) |add |bring |put )?(some |a bit |a lot |a little |way )*(more |some )?(of )?(energy|life|movement|action|drive|excitement)( to it| in it| into it)?|"
           r"(make it |make this )(way |a lot |a bit |much )?(more )?(energetic|hype|hyped|lively|livelier|exciting|intense|crazy|crazier|wild|wilder|active|upbeat)|"
           r"(hype|liven|amp|pump|turn) (it|this|things) up( a notch)?|go (harder|crazy|wild)")  # fmt: skip
_FACTS = (r"(what|which) (key|scale|tempo|bpm|speed)( (is|are) (it|this|we|that|the (song|loop|beat))( in| at)?)?|whats (the|its|my|our) (key|scale|tempo|bpm|speed)( .*)?|"
          r"how (fast|slow|long|many bars) (is|are) .*|what (have i|have we|do i|do we)( got)?( have)?( in)?( (the|this|my) (loop|beat|song))?( so far)?|"
          r"whats|whats (in|playing|in the|on)( (it|the|this|my|here|now))?( (loop|beat|song|right now))?|what (instruments|sounds|parts|drums) .*|(list|show me|tell me) (the |my )?(parts|instruments|sounds|tracks).*|"
          r"what (are|is) (the )?(parts|instruments|sounds|chords).*")  # fmt: skip
_HEAR = (r"(let me|can i|lemme|lets|i want to|i wanna) (hear|listen to) (it|that|this|what (i|we) (have|got|made)|(the|my) (loop|beat|track))( back| again| now| so far)?|"
         r"run (it|that)( back| again)?|(start|play)( it| that)? again from the (top|start|beginning)|from the (top|start|beginning)|(loop|roll|start|hit|spin) (it|that|this)( back| again| up)?|press play|hit play|keep playing|"
         r"play (it|that|this|(the|my) (loop|beat))( back| again| now| from the (top|start))*")  # fmt: skip
_HUSH = (r"(stop|cut|kill|pause|end|halt) (it|that|this|the (music|loop|playback|playing|sound|audio)|playing|everything)( now)?|silence|(be |keep )?quiet|shut (up|it)|hush|shh+|enough|stop stop( stop)?")  # fmt: skip
_BETTER = (r"make (it|this|the (beat|loop|song|mix)) (sound )?(a bit |a lot |much |way |really )?(good|better|nice|nicer|perfect|amazing|great|clean|cleaner|polished|professional|pro|expensive|finished)|"
           r"(fix|improve|clean up|sort out) (it|this|the (mix|sound|levels|balance))|the mix (is|sounds) (off|bad|wrong|muddy|messy)|(it |this )?(sounds|is) (bad|terrible|amateur|off|unbalanced|rough)|level (it|everything) out")  # fmt: skip
_WIPE = (r"(delete|remove|clear|erase|wipe|get rid of|trash|scrap|bin|lose|kill) (everything|it all|all of it|all|the (whole )?(loop|thing|lot)|all of them)|start (fresh|over|again|from zero|from nothing)|(lets )?start (fresh|over)|clean slate|begin again")  # fmt: skip
_OTHER_LOOP = r"(make |start |give me |open |create |lets (start|make|do) )?(a )?(new|another|fresh|blank|empty|different) (loop|one from scratch|canvas|idea)|start a new (one|loop|idea)|start something new|move on to (a new|another) (one|loop)"
_HUM = (r"(let me|ill|i want to|i wanna|im gonna|im going to|can i|lemme) (hum|whistle)( (it|this|that|something|one|a tune))?( (in|for you|to you|now))?|"
        r"(ive|i) (got|have) (a|an|this) (melody|tune|idea|riff)( in (my|mind)( head)?)?|(listen to|catch|get|write down) (this|this (tune|melody|idea))|hum( mode| it| something)?|humming")  # fmt: skip
_EXPORT = (r"(export|render|bounce|download)( (it|this|that|out|everything|the|my|to|as|a|an|loop|beat|song|track|file|project|audio|mp3|wav|midi|flac|ogg|stems|down|disk|computer))*|"
           r"save (it |this |the (song|loop|beat) )?(as|to) (an? )?(mp3|wav|audio|midi|flac|ogg)( file)?|(make|give me|turn it into) (an? )?(mp3|wav|midi)( file)?( of (it|this))?")  # fmt: skip
_BARER = (
    r"(strip|break) (it|this|everything) (back|down)|less is more|make it (sparser|emptier|calmer)"
)
_GO_KEY = r"(?:go |move |take it |bring it |put it |shift it |transpose |transpose it |pitch |pitch it |raise |raise it |lower |lower it |modulate )?"

# where in a bar a drum hits, in 16ths
_NTH = {"one": 0, "1": 0, "first": 0, "two": 4, "2": 4, "to": 4, "too": 4, "second": 4, "three": 8, "3": 8,
        "third": 8, "four": 12, "4": 12, "for": 12, "fourth": 12}  # fmt: skip
_N = r"(?:one|two|three|four|1|2|3|4|first|second|third|fourth|to|too|for)"
BEATS = rf"\b(?:on|to|at) (?:the |beats? )*({_N}(?:(?: and(?: the)?)? {_N})*)(?: beats?)?(?: of (?:the|every|each) bar)?$"
_EVERY = [
    (r"on every (single )?(beat|quarter)( note)?s?|every (single )?beat|(quarter|fourth) notes?|on (all|each) (four )?beats?|on the beat|four to a bar", "0,4,8,12"),
    (r"every (other|second) beat|on every (other|second) beat", "0,8"),
    (r"(on )?(the )?(off ?beats?|up ?beats?)|between the beats", "2,6,10,14"),
    (r"(on )?every (single )?(step|sixteenth)( note)?s?|sixteenths?( notes?)?|16ths?( notes?)?", "0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15"),
    (r"(on )?every eighth( note)?s?|eighths?( notes?)?|8ths?( notes?)?", "0,2,4,6,8,10,12,14"),
    (r"triplets?( notes?)?", "triplets"),
    (r"once (a|per|every) bar|every bar|on every bar|(on )?the (one|downbeat)|start of (the|every|each) bar", "0"),
]  # fmt: skip
_LOW = r"lows?|low end|bottom(?: end)?|low frequencies"
_HIGH = r"highs?|high end|treble|top(?: end)?|high frequencies"
_MORE = r"(?:boost|raise|turn up|bring up|add|give (?:it|me)|more|needs?|bump|increase)(?: up)?(?: (?:some|more|a|bit|little|of|the|a lot|in|extra))*"
_LESS = r"(?:cut|less|reduce|remove|take out|take off|roll off|kill|lower|turn down|drop|tame|too much|filter out|get rid of)(?: (?:some|more|a|bit|little|of|the|out|all))*"


def _amount(t: str) -> float:
    if re.search(r"\b(a (tiny |little |wee )?(bit|little|touch|notch|hair|smidge)|slightly)\b", t):
        return 0.5
    if re.search(
        r"\b(a lot|way|loads|much|lots|really|crank|max|full|double|twice|half|halve)\b", t
    ):
        return 2.0
    return 0.0


def _names() -> str:
    """Every name a part has, the longest first."""
    from fruitylang.studio import create

    found = {w for p in create.PARTS.values() for w in p.words} | set(create.DRUM_WORDS)
    return "|".join(
        re.escape(w) for w in sorted(found | {"synth", "synths"}, key=len, reverse=True)
    )


@lru_cache(maxsize=16)
def _x(group: str = "x") -> str:
    """A part, with "the" and one word about it: "the trap hats"."""
    return rf"{_THE}(?:(?!in\b|on\b|out\b|up\b|down\b|and\b|more\b)\w+ )?(?P<{group}>{_names()})"


def _where(t: str) -> str:
    """Where a drum is to hit: "on two and four" -> "4,12"."""
    m = re.search(BEATS, t)
    if m:
        at = sorted({_NTH[w] for w in m[1].split() if w in _NTH})
        return ",".join(str(a) for a in at)
    for words, steps in _EVERY:
        if re.search(rf"\b(?:{words})\b", t):
            return steps
    return ""


def _all(t: str, words: str) -> bool:
    return re.fullmatch(words, t) is not None


def about_it(t: str) -> Wish | None:
    """What is said about the loop as a whole, without a part's name."""
    if _all(t, _UNDO):
        return {"do": "undo"}
    if _all(
        t, r"(bring|put|let) (it all|everything|them all|all of (it|them))( back)?( in| on| up)?"
    ):
        return {"do": "unmute"}
    if _all(t, _WIPE):
        return {"do": "clear"}
    if _all(
        t,
        r"(take|get|pull) (that|it|this)( one| last one)? (out|off|away)( of there)?|(delete|remove) the last (one|thing|part|sound)|lose (it|that)|(remove|delete|scrap|ditch|bin) (that|it|this)( one)?",
    ):
        return {"do": "remove"}
    if _all(t, _NICE):
        return {"do": "nice"}
    if _all(t, _HUSH):
        return {"do": "stop"}
    if _all(t, _HEAR):
        return {"do": "play"}
    if _all(t, _FACTS):
        return {"do": "facts"}
    if _all(
        t,
        r"what (else )?can (you|i) (do|say|ask)( here| now)?|(show me |list )?(the |all )?commands|how does this work|how do i use (this|it)|im (stuck|lost)",
    ):
        return {"do": "help"}
    if _all(t, _MISSING):
        return {"do": "next"}
    if _all(t, _BUSY + "|" + _BARER):
        return {"do": "simpler"}
    if _all(t, _DULL):
        return {"do": "vary"}
    if _all(t, _LIVELY):
        return {"do": "busier", "part": "drums"}
    if _all(t, _BETTER):
        return {"do": "mix"}
    if _all(
        t,
        r"(duplicate|copy|clone|double up) (it|this|that|the (loop|section|part)|this (loop|section|part|one))",
    ):
        return {"do": "section"}
    if _all(t, _OTHER_LOOP):
        return {"do": "section", "hints": ("empty",)}
    if _all(t, _EXPORT):
        return {"do": "export"}
    if _all(t, _HUM):
        return {"do": "add", "part": "lead", "hums": True}
    if re.match(r"save (it|this|the song|that) as ", t):
        return {"do": "save"}
    if _all(
        t,
        r"(add|drop|throw|stick|put|place) (it|this|that) (to|in|into|on|onto) (the |my )?(song|arrangement|timeline)|(its|im|were|that one is) (done|finished|ready)( with (it|this|that))?",
    ):
        return {"do": "send" if "song" in t or "arrangement" in t or "timeline" in t else "done"}
    if _all(
        t,
        r"(extend|lengthen|stretch) (it|this|the (loop|beat))( out)?|(a )?longer|make (it|this|the (beat|loop)) (a (bit|little) |much )?longer|(make it )?twice as long",
    ):
        return {"do": "bars", "what": "longer"}
    if _all(
        t,
        r"(shorten|trim) (it|this|the (loop|beat))( down)?|make (it|this|the (beat|loop)) (a (bit|little) |much )?shorter|(make it )?half as long",
    ):
        return {"do": "bars", "what": "shorter"}
    if _all(
        t,
        r"(add |now |give me |then |make |do |put in )*(a |the )?(break|breakdown|break down)( section| part)?( here| now)?",
    ):
        return {"do": "section", "part": "breakdown"}
    if re.search(r"\bauto ?tune", t):
        return {
            "do": "ask",
            "what": "I can put a voice or a melody on the right notes. Say “tune my voice” or “tune the lead”",
        }
    return None


def _mood(t: str) -> Wish | None:
    m = re.fullmatch(
        r"(?:give me |i want |play me |play |make |make me |add |try |lets do |do )?something (?:a bit |a little |more |really |kind of |kinda )*(\w+(?: \w+)?)",
        t,
    )
    if m is not None:
        if m[1] in ("funky", "groovy", "bouncy"):
            return {"do": "add", "part": "bass", "hints": ("funky",)}
        mood = next((v for words, v in FEELS.items() if _all(m[1], words)), "")
        return {"do": "add", "part": "chords", "what": mood} if mood else None
    m = re.fullmatch(
        r"(?:make|turn|i want) (?:it|this|that|the (?:beat|loop|song|track|vibe))(?: to)?(?: (?:sound|feel|be|into|something|a bit|a little|a lot|way|much|more|really|kind of|kinda|super|so|very))* (.+)",
        t,
    )
    if m is None:
        return None
    for words, mood in FEELS.items():
        if _all(m[1], words):
            return {"do": "add", "part": "chords", "what": mood}
    if _all(
        m[1], r"bounc(e|y|ier)|groov(e|y|ier)|funk(y|ier)|danc(e|ey|eable)|swing(y|ier)?|shuffle"
    ):
        return {"do": "swing", "value": 0.24, "what": "set"}
    if _all(m[1], r"big(ger)?|huge|massive|fat(ter)?|thick(er)?|enormous"):
        return {"do": "layer"}
    return None


def speed(t: str) -> Wish | None:
    """The tempo, by number or by feel."""
    if writes.mood_of(t) in writes.FAMOUS:  # "one five six four" is chords
        return None
    from fruitylang.studio.create import number

    m = re.fullmatch(rf"(?:by )?({_NUM}) ?(?:bpm)? ?(faster|quicker|slower|up|down|more|less)", t) or re.fullmatch(
        rf"(?:speed|slow|bump|bring|take|drop|raise|lower|go|turn)(?: it| that| the (?:tempo|bpm|speed))?(?: (up|down))? (?:by )?({_NUM}) ?bpm(?: (up|down|faster|slower))?", t) or re.fullmatch(
        rf"(up|down|faster|slower|speed it up|slow it down|raise the tempo|lower the tempo) by ({_NUM}) ?(?:bpm)?", t)  # fmt: skip
    small = {
        "one": 1,
        "two": 2,
        "three": 3,
        "four": 4,
        "five": 5,
        "six": 6,
        "seven": 7,
        "eight": 8,
        "nine": 9,
        "ten": 10,
    }
    one = re.fullmatch(
        r"(?:go |speed it up |slow it down |up |down |bump it (?:up |down )?)?(?:by )?(\d|one|two|three|four|five|six|seven|eight|nine|ten) bpm(?: (faster|slower|up|down|more|less|quicker))?",
        t,
    )
    if m or one:
        down = re.search(r"\b(slower|slow|down|less|drop|lower)\b", t)
        n = number(t.split()) if m else float(small.get(one[1], 0) or int(one[1])) if one else 0.0
        to = re.search(r"\bto\b", t)
        if n and not to and (n < 60 or re.search(r"\bby\b|faster|slower|quicker", t)):
            return {"do": "slower" if down else "faster", "value": n}
    m = re.fullmatch(rf"(?:(?:make|take|bring|bump|push|set|put|drop|pull|turn|crank|slow|speed|lower|raise|change|try|go|lets go|lets try)(?: (?:it|this|that|things|the (?:tempo|speed|beat|song|bpm|loop)))?"
                     rf"(?: (?:up|down|back))*(?: (?:to|at|on))?|at|to|about|around|now)? ?(?:like |about |around )?({_NUM}) ?(?:bpm)?", t)  # fmt: skip
    if m:
        n = number(m[1].split())
        if 50 <= n <= 220:
            return {"do": "tempo", "value": n}
    if _all(
        t,
        r"(turn |bring |move |push |pull )?(the )?(tempo|bpm|speed) (up|down)( a (bit|little|touch|lot))?",
    ):
        return {
            "do": "slower" if "down" in t else "faster",
            "value": {0.5: 4.0, 2.0: 16.0}.get(_amount(t), 0.0),
        }
    if _all(t, r"(double|twice) the (tempo|speed|bpm)|(make it )?twice the (tempo|speed)"):
        return {"do": "tempo", "what": "x2"}
    if _all(
        t, r"(half|halve|cut) the (tempo|speed|bpm)( in half)?|(make it )?half the (tempo|speed)"
    ):
        return {"do": "tempo", "what": "x0.5"}
    if _all(
        t,
        r"(make |speed |slow |go |turn |bring |get )?(it |this |the (tempo|beat|song|loop|track) )?(up |down )?"
        r"(a (bit|little|touch|tad|lot|hair)|slightly|way|much|some)?( bit)? ?(faster|slower|quicker|up|down)?( (a (bit|little|touch|tad|lot|hair)|slightly))?",
    ) and re.search(r"\b(faster|slower|quicker|speed|slow)\b", t):
        down = re.search(r"\b(slower|slow)\b", t)
        by = {0.5: 4.0, 2.0: 16.0}.get(_amount(t), 0.0)
        return {"do": "slower" if down else "faster", "value": by}
    return None


def tone(t: str, part: str) -> Wish | None:
    """Lows, highs, and the everyday names of an effect."""
    from fruitylang.studio import dress

    amount = _amount(t) or 1.0
    if (
        re.fullmatch(r"(?:mute|silence|cut|bypass) (?:the |all the |all )?(.+)", t)
        and not part
        and dress.asked(t)[0] in dress.FX
    ):
        return {"do": "fx", "what": dress.asked(t)[0], "value": -9.0}
    m = re.search(
        r"\blike (?:its |theyre |were |it is |im )?(?:\w+ )?in(?:side)? (?:a |an |the )?(?:\w+ )?(cathedral|church|hall|room|stadium|arena|cave|tunnel|space|bathroom)\b",
        t,
    )
    if m or re.fullmatch(rf"make (?:it|{_x()}) (?:wet|wetter|echoey|spacious|distant and wet)", t):
        where = m[1] if m else ""
        sound = (
            "Halo: Cathedral"
            if where in ("cathedral", "church", "cave", "stadium", "arena")
            else "Halo: Warm Room"
            if where in ("room", "bathroom")
            else ""
        )
        return {"do": "fx", "part": part, "what": "reverb", "value": 1.0, "sound": sound}
    if re.fullmatch(
        rf"make (?:it|{_x()}) (?:sound |feel )?(?:more )?(?:old|older|vintage|retro|aged|worn|dusty|like an? (?:old )?(?:tape|cassette|record))",
        t,
    ):
        return {"do": "fx", "part": part, "what": "tape", "value": amount}
    on = rf"(?: (?:to|on|from|in|of|out of) {_x()}| (?:on|in|to|from|of) (?:it|this|that|everything))?"
    for words, what in ((rf"{_LESS} (?:{_HIGH})", "dark"), (rf"{_MORE} (?:{_HIGH}|air|sparkle|shine|presence|clarity)", "bright"),
                        (rf"{_LESS} (?:{_LOW}|mud|rumble|boom|boominess)", "thin"), (rf"{_MORE} (?:{_LOW}|weight)", "low"),
                        (rf"{_MORE} (?:warmth|body)", "warm"),
                        (r"(?:wash|drown) (?:it|this|that|everything) (?:out|in reverb)", "reverb")):  # fmt: skip
        if re.fullmatch(words + on + _AMT, t):
            return {
                "do": "fx",
                "part": part,
                "what": what,
                "value": 2.0 if what == "reverb" else amount,
            }
    hard = r"(?:hit|slap|knock|bang|smack|thump|punch|kick|pop|crack)s?(?: (?:way |much |a bit |a lot |really )?(?:hard|harder|more|through))*"
    m = re.fullmatch(
        rf"(?:make|let|have) (?:it|this|{_x()}) {hard}|(?:make it )?(?:go|hit) harder|(?:make {_x('y')} |make it )?(?:punchier|punchy|snappier|tighter and punchier)|(?:give it|add|needs?) (?:some |more |a bit of )*(?:punch|knock|impact|slap)",
        t,
    )
    if m:
        return {"do": "fx", "part": part or "drums", "what": "punch", "value": amount}
    if (
        part in ("kick", "snare", "clap", "drums")
        and re.search(r"\b(fat(ter)?|thick(er)?|big(ger)?|heav(y|ier)|beef(ier|y)?)\b", t)
        and not re.search(r"\b(add|give me|a|an|now)\b", t)
    ):
        return {"do": "fx", "part": part, "what": "punch", "value": amount}
    if re.fullmatch(
        rf"(?:spread|widen) {_x()}(?: out)?|make {_x('y')} (?:wide|wider|stereo|bigger and wider)",
        t,
    ):
        return {"do": "fx", "part": part, "what": "chorus", "value": amount}
    return None


def drum(t: str, part: str) -> Wish | None:
    """Where a drum hits: "kick on every beat", "clap on two and four", "triplet hats"."""
    from fruitylang.studio import create

    if part == "drums":  # "the kick on every beat"
        part = create.find_part(re.sub(r"\bbeats?\b", " ", t))
    if part not in create.PARTS or not create.PARTS[part].drum:
        return None
    if re.search(r"\b(remove|delete|mute|louder|quieter|reverb|delay|echo|pan|solo|bar|bars)\b", t):
        return None
    steps = _where(t)
    return {"do": "add", "part": part, "what": steps} if steps else None


def _of(word: str) -> str:
    from fruitylang.studio import create

    return create.find_part(word)


def swap(t: str) -> Wish | None:
    """ "Replace the piano with strings", "play the melody on a flute", "make the lead a pad"."""
    a, b = rf"(?:{_x('x')}|(?P<it>it|that|this))", _x("y")
    to = r"(?: (?:sound|instrument|instead))?"
    for form in (rf"(?:replace|swap|switch|trade|change)(?: out)? {a} (?:with|for|to|into|out for|by) (?P<all>{b}){to}",
                 rf"(?:turn|make|change) {a} (?:into|to|in) (?P<all>{b}){to}", rf"make {a} (?P<all>(?:a|an) {b}){to}",
                 rf"(?:make |i want |let )?{a} (?:to )?(?:sound like|to be|be) (?P<all>(?:a|an|the|some) {b}){to}",
                 rf"(?:play|put|have|do|try|hear|let me hear) {a} (?:on|with|as|played (?:on|by)|using) (?P<all>(?:a|an|the|some) {b}){to}",
                 rf"(?:use|try|give me) (?P<all>(?:a|an|the|some) {b}) (?:instead of|for|in place of) {a}"):  # fmt: skip
        m = re.fullmatch(form, t)
        if m is None:
            continue
        said, new = m["all"], _of(m["all"])
        old = _of(m["x"]) if m["x"] else ""
        if re.search(r"\bbeats?$", said) and re.search(r"\b(?:on|with|as) (?:the |every )", t):
            return None  # "a crash on the first beat": a place
        if old == new or not new:
            return None
        return {"do": "become", "part": old, "what": new, "said": said}
    return None


def thinned(t: str, part: str) -> Wish | None:
    """ "Remove every second kick"."""
    m = re.fullmatch(
        rf"(?:remove|delete|drop|mute|take out|lose|skip|cut|kill|get rid of|take away|leave out) every (?P<n>\w+) {_x()}(?: hits?| notes?)?(?: out)?",
        t,
    )
    nth = {
        "other": 2,
        "second": 2,
        "2nd": 2,
        "third": 3,
        "3rd": 3,
        "fourth": 4,
        "4th": 4,
        "eighth": 8,
        "8th": 8,
    }
    if not m or m["n"] not in nth:
        return None
    return {"do": "thin", "part": part, "value": float(nth[m["n"]])}


def loudness(t: str, part: str) -> Wish | None:
    x, up, down = (
        _x(),
        {"do": "louder", "part": part, "value": _amount(t)},
        {"do": "quieter", "part": part, "value": _amount(t)},
    )
    y = _x("y")
    if re.search(r"\b(?:half|halve|50 percent)\b.*\bvolume\b|\bhalf as loud\b", t):
        return down
    here = r"(?: (?:in|on) (?:it|there|here|this|the (?:mix|song|loop|beat)))*"
    if re.fullmatch(
        rf"(?:(?:theres|there is|its got|it has|ive got|weve got|got|thats|thats got) )?(?:way |far |just |a bit |a little )*too much {y}{here}",
        t,
    ):
        return {**down, "value": 0.0}
    if re.fullmatch(
        rf"(?:(?:theres|there is|thats) )?not enough {y}{here}|"
        rf"(?:(?:i|we|it) )?(?:want|need|needs) (?:a (?:little |tiny )?(?:bit|little|lot|touch) |way |much |some |even )*more {_x('z')}{here}",
        t,
    ):
        return up
    if re.search(r"\bdouble the volume\b|\btwice as loud\b", t):
        return up
    m = re.search(r"\bat ((?:\w+ )?\w+) percent\b", t)
    if m and part and not m[1][-1].isdigit():
        from fruitylang.studio.create import number

        n = number(m[1].split())
        return {"do": "level", "part": part, "value": min(100.0, n)} if n else None
    if re.fullmatch(
        rf"(?:i |we )?(?:cant|can barely|can hardly|could barely|couldnt|barely|can not|cannot)(?: really)? hear {x}(?: .*)?|(?:where is|wheres) {y}",
        t,
    ):
        return up
    if re.fullmatch(
        rf"{x}{_BE}? {_TOO}? ?(?:quiet|low|soft|buried|weak|far back|hidden|lost){_AMT}|{y} (?:gets?|is getting|is|are)? ?(?:lost|buried)",
        t,
    ):
        return up
    if re.fullmatch(
        rf"{x}{_BE}? {_TOO} ?(?:loud|much|strong|upfront|up front|overpowering|dominant|in your face|big){_AMT}|{y}{_BE} (?:overpowering|drowning)(?: .*)?",
        t,
    ):
        return down
    if re.search(r"\b(?:bring|put) .*\bback\b|\boctave\b", t):
        return None  # "bring the drums back": there again
    move = r"(?:bring|turn|pull|take|push|move|crank|pump|bump|lift|raise|boost|nudge|ease|dial|tone|knock|tuck)"
    if re.fullmatch(
        rf"{move} (?:{x}|{_IT}) (?:down|back|lower){_AMT}|(?:{move}|bring|tone|dial) (?:down|back) (?:{y}|{_IT}){_AMT}",
        t,
    ) or re.fullmatch(
        rf"(?:bury|tuck|soften|lower|calm|tame|dim)(?: in| away)? {x}{_AMT}|{y} (?:down|lower|back){_AMT}",
        t,
    ):
        return down
    if re.fullmatch(
        rf"{move} (?:{x}|{_IT}) (?:up|forward|to the front|higher in the mix){_AMT}|{move} up (?:{y}|{_IT}){_AMT}",
        t,
    ) or re.fullmatch(rf"(?:crank|boost|raise|lift|push|amplify) {x}{_AMT}|{y} up{_AMT}", t):
        return up
    return None


def presence(t: str, part: str) -> Wish | None:
    """There or not there: gone, silent, back, alone."""
    x = _x()
    but = re.fullmatch(
        rf"(?P<how>.*?)\b(?:everything|everybody|all|it all|the rest|everything else|all of it)(?: else)? (?:but|except|except for|apart from|besides|other than) {x}(?P<and>.*)",
        t,
    )
    if but:
        how, kinds = but["how"], _kinds(t[but.start("x") :])
        if re.search(r"\b(remove|delete|clear|get rid of|lose|scrap|take out|erase)\b", how):
            return {"do": "remove", "part": kinds[0], "parts": kinds, "hints": ("others",)}
        if re.search(r"\b(mute|silence|cut|turn off|kill|stop|quiet)\b", how):
            return {"do": "solo", "part": kinds[0], "parts": kinds}
        return {"do": "mute", "part": kinds[0], "parts": kinds}
    y, tail = (
        _x("y"),
        r"(?: (?:in|on|from) (?:it|there|this|the (?:loop|beat|song))| anymore| any more| please| for now)*",
    )
    if re.fullmatch(
        rf"(?:isolate|single out) {x}|(?:let me|lemme|can i|i want to|i wanna) hear (?:only |just )?{y}(?: alone| on its own| by itself| solo)?|(?:just|only) (?:play |hear )?(?!a |an |some )(?:the |my )?{_x('z')}",
        t,
    ):
        return {"do": "solo", "part": part}
    if re.fullmatch(
        rf"(?:turn|switch) {x} (?:back )?on|(?:turn|switch) (?:back )?on {y}|(?:bring|put|turn) {_x('z')} back(?: in| on| up)?{tail}|(?:bring|put) back(?: in)? {_x('w')}{tail}",
        t,
    ) or re.fullmatch(
        rf"{x} (?:back(?: in| on)?|again)|bring {y} in(?: again)?|(?:bring in|drop) {_x('z')} (?:again|back in)",
        t,
    ):
        return {"do": "unmute", "part": part}
    if re.fullmatch(
        rf"(?:cut|silence|hush|kill the sound of) {x}(?: out)?{tail}|(?:turn|switch|shut) (?:off {y}|{_x('z')} off){tail}|{_x('w')} off",
        t,
    ) or re.search(rf"\b(?:hear|play|listen to) .*\bwithout {x}$", t):
        return {"do": "mute", "part": part}
    if re.fullmatch(
        rf"(?:no|no more|without|ditch|scrap|bin|toss|axe|nix|trash|dump|yank|chuck|clear|erase|strip out|pull out|leave out|throw out|throw away) {x}{tail}",
        t,
    ) or re.fullmatch(
        rf"(?:take|get|pull|leave|strip|throw|keep) {x} (?:out|off|away)(?: of .*)?{tail}|(?:i |we )?(?:dont|do not) (?:want|need) {y}{tail}|{_x('z')} (?:out|gone)",
        t,
    ):
        return {"do": "remove", "part": part}
    return None


def _kinds(t: str) -> tuple[str, ...]:
    """Each part named: "the drums and the bass" -> drums, bass."""
    from fruitylang.studio import create

    found: list[str] = []
    for one in re.split(r"\b(?:and|plus|or)\b", t):
        kind = create.find_part(one)
        if kind and kind not in found:
            found.append(kind)
    return tuple(found) or ("",)


def taste(t: str, part: str) -> Wish | None:
    """ "I don't like the bass", "a different kick", "switch up the drums": the same part, anew."""
    x, y, z = _x(), _x("y"), _x("z")
    bad = r"(?:sucks?|(?:is|are|sounds?) (?:\w+ )?(?:bad|trash|whack|wack|ugly|terrible|awful|boring|off|wrong|mid|weird|horrible|annoying|not (?:it|good|right|working))|(?:isnt|arent|doesnt|dont) (?:it|good|right|work|working|fit))"
    hate = rf"(?:i |we )?(?:(?:dont|do not) (?:really )?(?:like|love|dig)|hate|cant stand) {x}(?: .*)?|{y} {bad}|not (?:that|this) {z}"
    if re.fullmatch(hate, t) or re.fullmatch(
            rf"(?:(?:change|switch|flip|swap|replace)(?: up| out)?|remake|rework|rewrite) (?:the |my |that |this )?(?:\w+ )?(?:{x})(?: up| around| out)?|"
            rf"(?:give me |try |lets try |play |make |use |i want |let me hear )?(?:a |an )?(?:different|new|other) (?:{y})(?: instead)?|(?:give me |try |i want |play )?another (?P<d>kick|snare|clap|hats?|drums|beat|groove|drum beat|bass|lead)", t):  # fmt: skip
        from fruitylang.studio import create

        if part == "drums":
            return {"do": "vary", "part": "drums"}
        if part in create.PARTS and create.PARTS[part].drum:
            return {"do": "sound", "part": part}
        return {"do": "vary", "part": part}
    if re.fullmatch(
        rf"make {x} (?:a bit |much |way |a lot )?(?:more )?(?:catchy|catchier|better|cooler|interesting|different|unique|memorable|nicer|less boring)",
        t,
    ):
        return {"do": "vary", "part": part}
    return None


def playing(t: str, part: str) -> Wish | None:
    """How a part is played: short, held, broken, strummed, with the kick, quicker."""
    from fruitylang.studio import create

    x, y = _x(), _x("y")
    tune = "" if part in ("", "drums") or create.PARTS[part].drum else part
    if re.fullmatch(
        rf"(?:{x} )?(?:follow|match|lock(?:ed)?(?: in)?(?: to| with)?|hit with|play with|copy)s? the kick(?: drum| pattern)?|(?:make|have|let|lock|get|sync) {y} (?:follow |match |copy |locked? |lock |play |hit |sync )?(?:in |up )?(?:to |with )?the kick(?: drum| pattern)?",
        t,
    ):
        first = create.find_part(t[: t.index("kick")])
        if first and first != "drums" and not create.PARTS[first].drum:
            return {"do": "lock", "part": first}
    if re.search(
        r"\b(kick|drums?) and (the )?(sub bass|bass|808|sub)\b.*\b(together|clash\w*|fight\w*|work|sit|glue|space)\b|\b(bass|808|sub) (and|is) .*\b(clash\w*|fight\w*)\b",
        t,
    ):
        return {"do": "fx", "part": "808" if "808" in t else "bass", "what": "pump", "value": 1.0}
    m = re.search(
        rf"\b(?:duck|side ?chain|pump) {x} (?:to|under|with|against|off|from|behind) (?:the )?(?:kick|drums?|beat)\b",
        t,
    )
    if m:
        return {"do": "fx", "part": create.find_part(m["x"]), "what": "pump", "value": 1.0}
    if part and re.fullmatch(
        rf"(?:make |let )?{x} (?:slides?|sliding|glides?|slide around)|(?:slide|glide) {y}|(?:add|with) (?:some )?(?:slides|glides)(?: (?:to|on) {_x('z')})?",
        t,
    ):
        return {"do": "sound", "part": part, "hints": ("sliding",)}
    if re.search(r"\bdrum breaks?\b", t):
        return {"do": "fill"}
    if re.search(r"\bghost (notes?|snares?|hits?)\b", t):
        return {"do": "busier", "part": part or "snare"}
    if re.search(
        r"\b(arpeggiate|broken chords?|break (up )?the chords?)\b|\b(turn|make) .*chords? (into|an|in) .*\barp",
        t,
    ):
        return {"do": "broken", "part": "chords" if part in ("", "arp") else part}
    if re.search(r"\bstrum(med)? (the|it|those|my|them)\b|\bstrum$|\bmake .*strum(med)?\b", t):
        return {"do": "strum", "part": "chords" if part in ("", "drums") else part}
    if re.fullmatch(
        r"(?:add |with |use |make (?:it|them|the chords) |put |play |give me )*(?:some |the |in )*(?:sevenths?|seventh chords|7ths?|7th chords|richer chords|extensions)(?: (?:to|on|in) .*)?|make the chords (?:richer|jazzier|more complex|fancier|lusher)|(?:richer|jazzier|fancier|lusher) chords",
        t,
    ):
        return {"do": "sevenths", "part": part if part in writes.CHORDAL else "chords"}
    whole = part == "drums" or re.search(
        r"\b(loop|beat|bars?|song|section|delay|echo|reverb|tail)\b", t
    )
    if not whole and (re.search(r"\b(staccato|stabby)\b|\b(short|shorter)( \w+)? notes?\b|\bnotes? (shorter|short)\b|\bshorten (the )?(\w+ )?notes?\b", t) or (
            tune and re.fullmatch(rf"(?:make {x} |{y} )(?:a bit |much |more |way )?(?:short|shorter|choppy|choppier|tighter|plucky|pluckier)", t))):  # fmt: skip
        return {"do": "short", "part": tune}
    if not whole and (re.search(r"\b(legato|sustain(ed)?)\b|\b(long|longer|held)( \w+)? notes?\b|\bnotes? (longer|long|ring|hold)\b|\blet (it|them|the \w+) ring( out)?\b|\bhold (the|them|it|those)\b", t) or (
            tune and re.fullmatch(rf"(?:make {x} |{y} )(?:a bit |much |more |way )?(?:long|longer|smoother and longer|flowing)", t))):  # fmt: skip
        return {"do": "long", "part": tune}
    if part and not re.search(r"\b(beat|groove|tempo|bpm|song|loop)\b", t):
        if re.search(r"\b(faster|quicker|twice as fast|double (time|speed)|speed up)\b", t):
            return {"do": "quick", "part": part}
        if (
            re.search(r"\b(slower|half (time|speed)|half as fast|twice as slow|slow down)\b", t)
            and part != "drums"
        ):
            return {"do": "slow", "part": part}
    if re.fullmatch(
        rf"(?:fewer|less busy) {x}|{y} (?:{_BE} )?{_TOO}? ?busy|less notes(?: on {_x('z')})?|fewer notes(?: .*)?|not so many {_x('w')}|(?:(?:theres|there are|its got) )?(?:way |far )?too many {_x('v')}",
        t,
    ):
        return {"do": "simpler", "part": part}
    if re.fullmatch(
        r"(?:more|extra|add more|add extra) (?:kicks|snares|claps|notes|hits|percs|toms)(?: .*)?", t
    ):
        return {"do": "busier", "part": part}
    if re.fullmatch(
        r"(?:make it |play it |a bit |more |make .* )?(?:laid back|lay back|behind the beat|lazy|lazier|drunk|dilla|off the grid|sloppier|sloppy)",
        t,
    ):
        return {"do": "human", "part": part if part != "drums" or "drum" in t else ""}
    if re.fullmatch(
        r"(?:give it |add |more |some |needs? |it needs |a bit (?:more |of )|a little |put )*(?:bounce|groove|funk)(?: to it| in it| into it)?",
        t,
    ):
        return {"do": "swing", "value": 0.24, "what": "set"}
    if re.fullmatch(
        rf"make {x} (?:groove|bounce|swing|groovy|bouncy|groovier|bouncier|funky|funkier)", t
    ):
        return {"do": "swing", "part": part, "value": 0.24, "what": "set"}
    if tune and re.fullmatch(
        rf"make {x} (?:a bit |much |way |a lot )?(?:bigger|fatter|thicker|fuller|huge|massive|big|fat|thick)|(?:fatten|beef|thicken)(?: up)? {y}(?: up)?",
        t,
    ):
        return {"do": "layer", "part": part}
    return None


def pitch(t: str, part: str) -> Wish | None:
    from fruitylang.studio import create

    if _all(
        t,
        r"(change|switch|move|modulate|shift) (the )?key|(a |try a |in a )?(different|another|new) key|(change|switch) (it )?to (a different|another) key|modulate",
    ):
        return {"do": "ask", "what": "Which key? Say “D minor”, or “up two semitones”"}
    m = re.fullmatch(
        rf"{_GO_KEY}(?:the )?(?:key )?(?:it )?(?:(up|down|higher|lower)(?: (?:a|one|another))? (?:key|step|semi ?tone|half step|notch in key)|(?:key (up|down)))",
        t,
    )
    if m or _all(t, r"(raise|lower) the key( a (bit|little|step))?"):
        down = re.search(r"\b(down|lower)\b", t)
        return {"do": "key", "what": "-1" if down else "+1", "value": -1.0 if down else 1.0}
    if _all(
        t,
        r"(pitch|transpose|tune|shift) (it |this |everything |the (song|loop|track|beat) )?(up|down)( a (bit|little))?",
    ):
        down = "down" in t.split()
        return {"do": "key", "what": "-2" if down else "+2", "value": -2.0 if down else 2.0}
    if (
        part in create.PARTS
        and create.PARTS[part].drum
        and re.search(r"\b(deeper|lower|higher|tighter)\b", t)
        and re.match(r"(make|a|the|deeper|tighter)\b", t)
    ):
        return {
            "do": "sound",
            "part": part,
            "hints": ("deep",)
            if re.search(r"deeper|lower", t)
            else ("bright",)
            if "higher" in t
            else ("tight",),
        }
    if (
        part
        and part != "drums"
        and re.fullmatch(
            rf"(?:pitch|shift|move) (?:{_x()} (up|down)|(?:up|down) {_x('y')})|(?:make )?{_x('z')} (?:higher|lower)(?: in pitch)?",
            t,
        )
    ):
        return {
            "do": "octave",
            "part": part,
            "value": -1.0 if re.search(r"\b(down|lower)\b", t) else 1.0,
        }
    if re.search(r"\boctave\b", t):  # "drop the bass an octave" takes nothing away
        down = re.search(r"\b(down|lower|drop|deeper|below|under)\b", t)
        return {"do": "octave", "part": part, "value": -1.0 if down else 1.0}
    return None


def style(t: str) -> Wish | None:
    """ "Do some drill", "let's make techno": a whole beat of it."""
    m = re.fullmatch(
        r"(?:make|turn|switch|change|flip|take|convert)(?: it| this| that)?(?: the (?:beat|genre|style|drums|vibe|groove))?(?: up)?(?: to| into| like)?(?: a| an| some| more)? (.+?)(?: (?:beat|style|vibe|groove|drums))?",
        t,
    )
    if (
        m
        and m[1] in spoken.GROOVES
        and re.search(r"\b(it|this|that|genre|style|vibe|groove|to|into)\b", t)
    ):
        return {
            "do": "add",
            "part": "drums",
            "parts": ("kick", "snare", "hats"),
            "groove": "/".join(spoken.GROOVES[m[1]]),
        }
    m = re.fullmatch(
        r"(?:make|write|build|start|give me|i want|cook up|lets make|lets do|lets write)(?: me| us)? (?:a|an|some) (?:really |very )?(\w+)(?: and \w+)? (?:beat|song|track|loop|tune|instrumental)",
        t,
    )
    if m and m[1] not in spoken.GROOVES and any(_all(m[1], words) for words in FEELS):
        return {"do": "whole", "what": ""}
    m = re.fullmatch(
        r"(?:do|make|lets do|lets make|lets try|start|play|build|write|cook up|cook|give me|i want|i want to make|try)(?: me| us)?(?: some| a| an| something)?(?: like)? (.+?)(?: (?:vibe|vibes|thing|type beat|type|style|music|instrumental))?",
        t,
    )
    if m and m[1] in spoken.GROOVES and not re.match(r"give me (?!a|some)", t):
        return {"do": "whole", "what": spoken.GROOVES[m[1]][0]}
    if _all(
        t,
        r"(lets )?(make|cook|cook up|start|build|write|do) (me |us )?(a |some |something )?(beat |music |song |track )?(from scratch|with me|right now)|lets (cook|make music|make a song|go|get started)|cook( something( up)?)?|do your thing|go crazy",
    ):
        return {"do": "whole", "what": ""}
    return None


def order(t: str, part: str) -> Wish | None:
    """The first of all these that the words ask for. `t`: after `plain`."""
    if re.search(r"\b(that (goes|go|sounds)( like)?|like this|goes like( this)?)$", t):
        return None  # a hum follows
    if (
        part
        and _all(
            t,
            rf"(?:play|turn|make|change|do|have) {_x()} (?:as|into|to|like|in)?(?: an?| some)? ?(?:arpeggios?|arps?|broken(?: chords?| up)?|arpeggiated|one note at a time)|arpeggiate {_x('y')}",
        )
        and re.search(r"\bchords?\b|\bpads?\b|\bkeys\b|\bpiano\b|\bguitar\b|\bstrings\b", t)
    ):
        found = re.search(r"\b(chords?|pads?|keys|piano|guitar|strings)\b", t)
        return {"do": "broken", "part": _of(found[0]) if found else "chords"}
    found = (about_it(t) or thinned(t, part) or speed(t) or pitch(t, part) or _mood(t) or swap(t) or tone(t, part)
             or playing(t, part) or drum(t, part))  # fmt: skip
    if found is None and part:
        found = loudness(t, part) or presence(t, part) or taste(t, part)
    elif found is None:
        found = loudness(t, "")
    found = found or style(t)
    if part in ("riser", "impact", "downer", "siren", "braam") and re.match(
        r"(?:add|give me|put|i want|i need|we need|a|an|throw|bring|build)\b", t
    ):
        found = {"do": "add", "part": part}  # "a riser before the drop" takes nothing away
    if found is None and _all(
        t,
        r"(add |do |make |i need |we need |give me )?(a |some )?(transition|build ?up sound|swell)s?",
    ):
        found = {"do": "add", "part": "riser"}
    if found is None and re.fullmatch(
        rf"(?:a |an |some )?{_x()} (?:on top|over (?:it|this|that|the top)|underneath|under it|with it)",
        t,
    ):
        found = {"do": "add", "part": part}
    if found is None and _all(
        t,
        r"(something|a (tune|line|counter ?melody|melody)) (on top|over (it|this|the top))( of it)?",
    ):
        found = {"do": "add", "part": "lead"}
    return found


# ── where a sentence must not be cut ─────────────────────────────────────


def held(words: list[str], first: int) -> bool:
    """The "and", "but" or "with" at `first` is inside a request, not between two: "on two and
    four", "everything but the drums and the bass", "replace the piano with strings"."""
    from fruitylang.studio import create

    word, before = words[first], " ".join(words[:first])
    after = " ".join(words[first + 1 : first + 4])
    rest = re.split(r"\b(?:then|and now|and then)\b", before)[-1]
    if word == "but":
        return re.search(r"\b(everything|everybody|all|the rest|else)$", before) is not None
    if word == "with":
        return (
            re.search(r"\bcome up$", before) is not None
            or re.search(
                r"\b(replace|swap|trade|switch|sync|lock|locked|match)\b(?!.*\bwith\b)(?!.*\b(and|then)\b)",
                rest,
            )
            is not None
            or (
                re.search(r"\bplay \w+ \w+$", rest) is not None
                and re.match(r"(the kick|an? )", after) is not None
            )
        )
    if word != "and":
        return False
    if re.search(
        r"\b(everything|all|the rest)( else)?( \w+){0,3} (but|except|except for|apart from|besides) (the |my )?\w+( \w+)?( and( the)? \w+)*$",
        rest,
    ):
        nxt = " ".join(words[first + 1 : first + 6])
        return not create.VERBS.search(re.split(r"\band\b", nxt)[0])
    if re.search(rf"\b(on|beats?|at)( the)?( beats?)?( (and |the )*{_N})+$", before) and re.match(
        rf"(the |on )?{_N}\b(?! (kick|snare|clap|hat))", after
    ):
        return True
    here = " ".join(words[max(0, first - 2) :])
    return (
        re.search(
            r"\b(kick|drums?) and (the )?(sub bass|bass|808|sub) (work|sit|glue|clash|fight|are|to|play)\b",
            here,
        )
        is not None
    )
