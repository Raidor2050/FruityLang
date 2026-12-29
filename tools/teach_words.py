# ruff: noqa: E501
"""Trains Create's small language model from nothing, on this computer, into studio/words_net.npz.

The phrase book (tools/words/phrases.txt) says which free sentences mean which order. From it come
endless sentences: other words for the parts, two wishes in one breath, politeness, slips of the
finger, what dictation mishears. Every order is checked with Create's own parser first, so the
model only learns to say what Create can do. Only numpy is needed; the training (a transformer, its
gradients and Adam) is written out below.

    python tools/teach_words.py check          every order, against Create's parser
    python tools/teach_words.py show 30        some of what it is taught
    python tools/teach_words.py train 60       train for 60 minutes (goes on where it stopped)
    python tools/teach_words.py words          the words the rules know, for meaning.py
    python tools/teach_words.py exam           the sentences in core/tests/said.txt, for tuning
    python tools/teach_words.py fresh          throws out exam sentences (said2.txt) like the book's
"""

from __future__ import annotations

import json
import math
import os
import random
import re
import sys
import time
from pathlib import Path
from typing import Any

os.environ.setdefault("OPENBLAS_NUM_THREADS", "3")
import numpy as np

HERE = Path(__file__).resolve()
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT / "core"))

from fruitylang.studio import create, little  # noqa: E402

BOOK = HERE.parent / "words" / "phrases.txt"
WORK = ROOT / "build" / "words"
OUT = ROOT / "core" / "fruitylang" / "studio" / "words_net.npz"
TRAITS = ROOT / "core" / "fruitylang" / "studio" / "traits.txt"

# ── the parts, and what people call them ─────────────────────────────────

DRUMS = {
    "kick": "kick|kick|kick|kick drum|bass drum|kicks",
    "snare": "snare|snare|snare|snares|snare drum|backbeat",
    "clap": "clap|clap|claps|handclap|hand claps",
    "hats": "hats|hats|hats|hat|hi hats|hihats|high hats|closed hats",
    "open hat": "open hat|open hats|open hi hat",
    "percussion": "percussion|perc|percs|percussion bits",
    "shaker": "shaker|shakers|maracas",
    "rim": "rim|rimshot|rim shot|rims",
    "ride": "ride|ride cymbal|cymbal",
    "toms": "toms|tom|tom toms",
    "conga": "conga|congas|bongos|bongo",
}
TUNES = {
    "sub bass": "sub|sub bass|subs|sub bass",
    "808": "808|808|808s|eight oh eight",
    "bass": "bass|bass|bass|bassline|bass line|bass guitar",
    "log drum": "log drum|log drums|log bass",
    "lead": "lead|lead|melody|melody|tune|synth|lead synth|topline|hook|riff|main melody|synth lead",
    "pad": "pad|pad|pads|synth pad|atmosphere|background synth",
    "chords": "chords|chords|chords|chord|progression|chord progression",
    "stabs": "stabs|stab|chord stabs",
    "pluck": "pluck|plucks|plucky synth|plucked synth",
    "arp": "arp|arpeggio|arps|arpeggiator",
    "piano": "piano|piano|keys|keyboard|rhodes|electric piano|grand piano",
    "organ": "organ|organs|church organ|hammond",
    "bells": "bells|bell|chimes|music box|glockenspiel",
    "marimba": "marimba|mallets|kalimba|xylophone|vibraphone",
    "strings": "strings|strings|violins|violin|string section|cello",
    "guitar": "guitar|guitars|acoustic guitar|electric guitar",
    "harp": "harp|harps",
    "vocals": "vocals|vocal|voice|voices|singing|choir",
    "brass": "brass|horns|trumpets|trumpet|brass section|horn",
    "sax": "sax|saxophone",
    "flute": "flute|flutes|whistle",
}
RARE = {
    "drums": "drums|drums|drums|beat|drum kit|drum beat|whole kit|rhythm section|drum loop",
    "riser": "riser|risers|sweep",
    "siren": "siren|sirens|air horn",
}
GENRES = {
    "house": "house|house music|deep house", "techno": "techno", "trance": "trance",
    "trap": "trap|trap music", "drill": "drill|uk drill", "lofi": "lofi|lo fi|lofi hip hop|chillhop",
    "boom bap": "boom bap|old school hip hop|nineties hip hop|golden era hip hop",
    "dnb": "drum and bass|dnb|jungle|d and b", "future bass": "future bass",
    "synthwave": "synthwave|retrowave|eighties synth", "reggaeton": "reggaeton|dembow",
    "afrobeats": "afrobeats|afrobeat|afro", "amapiano": "amapiano|yanos",
    "phonk": "phonk|drift phonk", "garage": "garage|uk garage|two step garage",
    "dubstep": "dubstep|brostep", "disco": "disco|nu disco", "rnb": "rnb|r and b|slow jam",
    "jersey club": "jersey club|jersey", "cinematic": "cinematic|film score|movie score",
}  # fmt: skip
MOODS = {
    "sad": "sad|heartbroken|down|blue|melancholic|depressed|gloomy|tearful|lonely|miserable",
    "happy": "happy|cheerful|joyful|sunny|in a good mood|playful|bubbly|carefree|bright and happy",
    "uplifting": "uplifting|hopeful|inspiring|motivating|like everything will be fine|optimistic",
    "dark": "dark|sinister|menacing|brooding|ominous|shady",
    "scary": "scary|creepy|spooky|terrifying|haunted|like a horror movie|eerie",
    "dreamy": "dreamy|floating|like a dream|hazy|magical|weightless|heavenly",
    "epic": "epic|heroic|huge|triumphant|like a hero|majestic|larger than life|victorious",
    "jazzy": "jazzy|smoky jazz|like a jazz bar|sophisticated",
    "soulful": "soulful|full of soul|smooth and soulful",
    "romantic": "romantic|in love|for my girlfriend|for my wife|for a wedding|lovey|tender",
    "chill": "chill|relaxed|laid back|calm|peaceful|easy going|mellow|like a lazy afternoon",
    "bluesy": "bluesy|like the blues", "gospel": "gospel|like a church choir|holy",
    "spanish": "spanish|flamenco|like a night in spain",
}  # fmt: skip
KEYS = [
    f"{n}{s} {m}"
    for n in "abcdefg"
    for s in ("", "", " sharp", " flat")
    for m in ("minor", "major")
    if f"{n}{s}" not in ("e sharp", "b sharp", "c flat", "f flat")
]
FIXED = {  # what an order with "it" is called instead
    "make it notes shorter": "make the notes shorter",
    "make it notes longer": "make the notes longer",
    "give me another it": "another one",
    "move the {} up an octave": "",
}

BEFORE = """can you|could you|please|can you please|could you maybe|i think|maybe|okay|ok|now|and now|
alright|so|hey|yo|um|uh|well|honestly|actually|i feel like|to be honest|you know what|listen|look|bro|
dude|just|can we|could we|lets|try to|i need you to|i want you to|would you mind to|hmm|also|
do me a favour and|if you can|i was thinking|the thing is|for me|right now|then|next|
i played this to my friend and|when i listen to it|on my headphones|in the car|somehow|to my ears|
my producer says|everyone tells me|after listening again|not gonna lie|i swear""".replace("\n", "").split("|")  # fmt: skip
AFTER = """please|a bit|now|thanks|thank you|bro|man|if you can|for me|i think|you know|right|okay|
honestly|to me|in my opinion|somehow|again|in this loop|here|right now|mate|dude|if possible|
or something|or something like that|kind of|i guess|at the moment|tbh|lol""".replace("\n", "").split("|")  # fmt: skip
JOIN = ["and", "and", "and then", "then", "also", "but", "plus", "and also", "", "after that", "oh and", "while you are at it"]  # fmt: skip
MISHEARD = {
    "bass": "base|face|based", "kick": "cake|kik|quick|kicked", "hats": "hearts|has|hads|hat s",
    "snare": "snail|snair|snear|scare", "pad": "pat|path|pads", "lead": "leed|led|lid",
    "synth": "sinth|since|cinth", "chords": "cords|cards|courts", "clap": "clip|clam",
    "arp": "art|harp", "reverb": "reverse|river|re verb", "louder": "lauder|loud her",
    "drums": "drams|drum", "melody": "melodie|malady", "808": "eight or eight|eight oh eight",
    "pluck": "plug|plaque", "vocals": "vocal|focals", "darker": "darcker|dark her",
    "guitar": "gitar", "flute": "float", "brighter": "writer|britter", "echo": "eco",
}  # fmt: skip
CHAT = """the|a|my|your|his|her|we|they|he|she|you|went|go|going|said|says|tell|told|call|called|house keys|
dinner|lunch|breakfast|school|work|office|car|bus|train|tomorrow|yesterday|today|tonight|week|month|money|
bank|shop|store|buy|bought|sell|movie|film|book|phone|message|email|friend|brother|sister|mother|father|
baby|dog|cat|garden|kitchen|bathroom|door|window|table|chair|water|coffee|tea|bread|cheese|rain|snow|sun|
weather|cold outside|hot outside|morning|evening|party tomorrow|birthday|doctor|hospital|sick|tired|hungry|
happy birthday|football|game|team|won|lost|because|if|when|why|who|where|how much|how many|is|was|are|were|
have|had|has|will|would|should|must|not|never|always|very|really|and|but|or|with|without|about|after|
before|to|from|in|on|at|for|of|this|that|there|here|five|ten|minutes|hours|years|old|new|big|good|bad|
price|street|city|country|holiday|flight|hotel|ticket|computer|internet|password|homework|teacher|boss|
meeting|project|plan|problem|question|answer|think|know|see|look|hear|find|lose|want|need|love|hate|like""".replace("\n", "").split("|")  # fmt: skip

SOUND = [  # {W}: words about a sound, {T}: the part; the answer names what the words mean
    "make me a {W} {T} sound", "design a {W} {T}", "create a {W} {T} sound", "i want a {T} that sounds {W}",
    "a {T} that sounds {W}", "make the {T} sound {W}", "the {T} should sound {W}", "give the {T} a {W} sound",
    "craft a {W} {T}", "build me a {T} sound that is {W}", "new {T} sound {W}", "sound design a {W} {T}",
    "i need a {T} sound {W}", "make a {T} preset that is {W}", "a {W} {T} preset", "a {W} patch for the {T}",
    "can the {T} be more like {W}", "turn the {T} into something {W}", "i imagine a {T} {W}",
    "the {T} has to feel {W}", "invent a {T} sound {W}", "something {W} for the {T}", "a {W} {W2} {T} sound",
    "make me a {T} sound thats {W}", "generate a {W} {T}", "come up with a {W} sound for the {T}",
    "a {T} {W}", "synthesize a {W} {T}", "i want the {T} to sound {W}", "a unique {T} sound {W}",
]  # fmt: skip
TURN = [  # a sound that is there, turned further
    "make the sound more {W}", "make this sound more {W}", "more {W}", "even more {W}", "the sound should be more {W}",
    "a more {W} sound", "that sound but more {W}", "same sound but {W}", "same but more {W}", "keep the sound but make it {W}",
]  # fmt: skip


def traits() -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for line in TRAITS.read_text("utf-8").splitlines():
        if line and line[0] != "#":
            k, _, v = line.partition(":")
            out[k.strip()] = [x.strip() for x in v.split(",") if x.strip()]
    return out


# ── the phrase book ──────────────────────────────────────────────────────


def book() -> list[tuple[str, list[str]]]:
    out: list[tuple[str, list[str]]] = []
    for line in BOOK.read_text("utf-8").splitlines():
        if line.startswith("= "):
            out.append((line[2:].strip(), []))
        elif line.strip() and not line.startswith("#"):
            out[-1][1].append(line.rstrip())
    return out


def grown(rng: random.Random, t: str) -> str:
    """One of the ways through "(a|b|)"."""
    while "(" in t:
        t = re.sub(r"\(([^()]*)\)", lambda m: rng.choice(m[1].split("|")), t, count=1)
    return t


def called(rng: random.Random, names: dict[str, str], key: str) -> str:
    return rng.choice(names[key].split("|"))


ALL = {**DRUMS, **TUNES, **RARE}


def filled(rng: random.Random, order: str, say: str, it: float = 0.16) -> tuple[str, str]:
    """An order and a way to say it, both about the same part, number, key, genre or mood."""
    while "{O}" in say:  # another part, that the order isn't about
        say = say.replace("{O}", f"the {called(rng, ALL, rng.choice(list(ALL)))}", 1)
    m = re.search(r"\{(\w)\}", order)
    if not m:
        return order, say
    k = m[1]
    if k in "PXTBD":
        some = {"P": ALL, "X": ALL, "T": TUNES, "B": TUNES, "D": DRUMS}[k]
        weights = [3 if x in ("kick", "snare", "hats", "bass", "lead", "pad", "chords", "piano", "drums", "808") else 1 for x in some]  # fmt: skip
        part = rng.choices(list(some), weights)[0]
        adding = order.startswith("add {")
        if k in "PT" and not adding and rng.random() < it:
            word = rng.choice(["it", "it", "it", "this", "that"])
            order = order.replace(m[0], "it")
            return FIXED.get(order, order), say.replace(m[0], word)
        name = called(rng, some, part)
        if adding:
            word = (
                f"{rng.choice(['a', 'a', 'some', 'some', 'a nice', 'a little', ''])} {name}".strip()
            )
            return order.replace(m[0], part), say.replace(m[0], word)
        word = f"{rng.choices(['the', 'my', 'that', 'this', '', 'these', 'those'], [9, 2, 1.5, 1, 2, .4, .4])[0]} {name}".strip()  # fmt: skip
        bare = "another" in order
        return order.replace(m[0], part if bare else f"the {part}"), say.replace(m[0], word)
    if k == "G":
        g = rng.choice(list(GENRES))
        return order.replace(m[0], g), say.replace(m[0], called(rng, GENRES, g))
    if k == "M":
        g = rng.choice(list(MOODS))
        return order.replace(m[0], g), say.replace(m[0], called(rng, MOODS, g))
    if k == "K":
        g = rng.choice(KEYS)
        return order.replace(m[0], g), say.replace(m[0], g)
    n = str(rng.randint(60, 190))
    return order.replace(m[0], n), say.replace(m[0], n)


def slip(rng: random.Random, w: str) -> str:
    """A word typed in a hurry."""
    if len(w) < 4 or not w.isalpha():
        return w
    i = rng.randrange(1, len(w) - 1)
    how = rng.randrange(4)
    if how == 0:
        return w[:i] + w[i + 1] + w[i] + w[i + 2 :]
    if how == 1:
        return w[:i] + w[i + 1 :]
    if how == 2:
        return w[:i] + w[i] + w[i:]
    near = {"a": "s", "e": "r", "i": "o", "o": "p", "s": "d", "t": "r", "n": "m", "l": "k", "u": "y", "h": "g"}  # fmt: skip
    return w[:i] + near.get(w[i], w[i]) + w[i + 1 :]


class Corpus:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.book = [b for b in book() if b[0] != "none"]
        self.none = [w for b in book() if b[0] == "none" for w in b[1]]
        self.traits = traits()
        # an order about any part has more to teach than one that is always the same
        self.weight = [2.0 + 0.25 * len(w) + (2.0 if "{" in o else 0.0) for o, w in self.book]

    def one(self, it: float = 0.16) -> tuple[str, str]:
        rng = self.rng
        order, ways = rng.choices(self.book, self.weight)[0]
        if rng.random() < 0.09 or not ways:  # the order in its own plain words
            o, s = filled(rng, order, order, it)
            return o, s
        return filled(rng, order, grown(rng, rng.choice(ways)), it)

    def craft(self) -> tuple[str, str]:
        """A sound described: the traits its words mean, the first said first."""
        rng = self.rng
        part = rng.choice(list(TUNES))
        n = rng.choices([1, 2, 3], [3, 4, 2])[0]
        some = rng.sample(list(self.traits), n)
        said = [rng.choice(self.traits[t]) for t in some]
        plain = [s for s in said if not s.startswith("like ")]
        likes = [s for s in said if s.startswith("like ")]
        order = [some[said.index(s)] for s in plain + likes]
        words = (" and " if rng.random() < 0.5 else " ").join(plain)
        name = called(rng, TUNES, part)
        if rng.random() < 0.2:
            way = rng.choice(TURN)
            if not plain or (way.startswith(("more", "even")) and likes):
                way = "make it sound {W}"
            text = way.replace("{W}", " ".join([words, *likes]).strip())
            return "turn sound " + " ".join(order), text
        way = rng.choice([s for s in SOUND if "{W2}" not in s])
        if likes:  # a likeness comes at the end: "a dark bass like a chainsaw"
            tail = rng.choice([" ", " ", " that sounds "]) + " and ".join(likes)
            text = way.replace("{T}", name).replace("{W}", words)
            if not words:
                text = rng.choice(["a {T} sound", "make the {T} sound", "i want the {T} to sound", "a {T} that sounds",
                                   "the {T} should sound", "make me a {T}", "make me a {T} sound"]).replace("{T}", name)  # fmt: skip
                tail = " " + " and ".join(likes)
            text += tail
        else:
            text = way.replace("{T}", name).replace("{W}", words)
        return f"craft {part} sound " + " ".join(order), re.sub(r"\s+", " ", text)

    def chat(self) -> tuple[str, str]:
        rng = self.rng
        if rng.random() < 0.55:
            return "none", grown(rng, rng.choice(self.none))
        return "none", " ".join(rng.choice(CHAT) for _ in range(rng.randint(2, 11)))

    def sample(self) -> tuple[str, str]:
        rng, x = self.rng, self.rng.random()
        if x < 0.10:
            order, say = self.chat()
        elif x < 0.32:
            order, say = self.craft()
        else:
            order, say = self.one()
            n = rng.choices([0, 1, 2], [0.72, 0.23, 0.05])[0]
            for _ in range(n):
                o, s = self.one(it=0.3)
                if o in order:
                    continue
                order, say = f"{order} then {o}", f"{say} {rng.choice(JOIN)} {s}"
        if order != "none" or rng.random() < 0.3:
            if rng.random() < 0.3:
                say = f"{rng.choice(BEFORE)} {say}"
                if rng.random() < 0.2:
                    say = f"{rng.choice(BEFORE)} {say}"
            if rng.random() < 0.18:
                say = f"{say} {rng.choice(AFTER)}"
        words = say.split()
        if rng.random() < 0.25:
            words = [rng.choice(MISHEARD[w].split("|")) if w in MISHEARD and rng.random() < 0.3 else w for w in words]  # fmt: skip
        if rng.random() < 0.22:
            for _ in range(rng.randint(1, 2)):
                i = rng.randrange(len(words))
                words[i] = slip(rng, words[i])
        if len(words) > 4 and rng.random() < 0.12:
            words.pop(rng.randrange(len(words)))
        return " ".join(words), order


def answer(order: str, numbers: list[str]) -> list[str]:
    """An order as the model says it: numbers are copied from the request."""
    out = [
        f"<n{numbers.index(w) + 1}>" if w in numbers and w != "808" else w for w in order.split()
    ]
    return [*out, little.END]


# ── the model, with its gradients ────────────────────────────────────────

D, LAYERS, HEADS, FF = 144, 4, 6, 576
F = np.float32


def fresh(n_in: int, n_out: int, seed: int = 1) -> dict[str, Any]:
    r = np.random.default_rng(seed)

    def m(a: int, b: int, s: float) -> Any:
        return (r.standard_normal((a, b)) * s).astype(F)

    p = {"bits": m(little.BUCKETS, D, 0.12), "words": m(n_in, D, 0.05), "at": m(little.MOST, D, 0.03),
         "say": m(n_out + 1, D, 0.08), "then": m(little.LONGEST, D, 0.03), "head": m(D, n_out, 0.02),
         "end.g": np.ones(D, F), "end.b": np.zeros(D, F)}  # fmt: skip
    for i in range(LAYERS):
        p |= {f"{i}.qkv": m(D, 3 * D, D**-0.5), f"{i}.o": m(D, D, D**-0.5 / (2 * LAYERS) ** 0.5),
              f"{i}.up": m(D, FF, D**-0.5), f"{i}.ub": np.zeros(FF, F),
              f"{i}.down": m(FF, D, FF**-0.5 / (2 * LAYERS) ** 0.5)}  # fmt: skip
        for n in ("n1", "n2"):
            p |= {f"{i}.{n}.g": np.ones(D, F), f"{i}.{n}.b": np.zeros(D, F)}
    return p


def norm(x: Any, g: Any, b: Any) -> tuple[Any, Any]:
    c = x - x.mean(-1, keepdims=True)
    s = 1 / np.sqrt((c * c).mean(-1, keepdims=True) + 1e-5)
    y = c * s
    return y * g + b, (y, s)


def norm_back(dy: Any, kept: Any, g: Any, grads: Any, name: str) -> Any:
    y, s = kept
    grads[name + ".g"] = (dy * y).sum((0, 1))
    grads[name + ".b"] = dy.sum((0, 1))
    d = dy * g
    d = (d - y * (d * y).mean(-1, keepdims=True)) * s
    return d - d.mean(-1, keepdims=True)


def mul(a: Any, w: Any) -> Any:
    """a @ w as one product: numpy makes one for every sentence otherwise, many times slower."""
    return (a.reshape(-1, a.shape[-1]) @ w).reshape(*a.shape[:-1], w.shape[1])


def step(p: Any, batch: Any, rng: Any, drop: float, learn: bool = True) -> tuple[float, Any]:
    """The loss of a batch, and which way every number should move."""
    bags, share, known, has, n_in, tokens, goals, sized = batch
    b, lp, lo = known.shape[0], known.shape[1], tokens.shape[1]
    x_in = (
        (p["bits"][bags] * share[..., None]).sum(2)
        + p["words"][known] * has[..., None]
        + p["at"][:lp]
    )
    x = np.concatenate([x_in, p["say"][tokens] + p["then"][:lo]], 1).astype(F)
    n, h = lp + lo, HEADS
    see = np.zeros((b, 1, n, n), F)
    see[:, 0, :, :lp] = np.where(np.arange(lp)[None] < n_in[:, None], 0, -1e9)[:, None, :]
    see[:, 0, :lp, lp:] = -1e9
    see[:, 0, lp:, lp:] = np.triu(np.full((lo, lo), -1e9, F), 1)[None]
    kept: list[Any] = []

    def dropped(y: Any) -> tuple[Any, Any]:
        if not learn or not drop:
            return y, None
        k = (rng.random(y.shape, F) >= drop).astype(F) / (1 - drop)
        return y * k, k

    x, k0 = dropped(x)
    for i in range(LAYERS):
        y, c1 = norm(x, p[f"{i}.n1.g"], p[f"{i}.n1.b"])
        qkv = mul(y, p[f"{i}.qkv"]).reshape(b, n, 3, h, D // h).transpose(2, 0, 3, 1, 4)
        q, k, v = qkv
        a = q @ k.transpose(0, 1, 3, 2) / (D // h) ** 0.5 + see
        a = np.exp(a - a.max(-1, keepdims=True))
        a /= a.sum(-1, keepdims=True)
        z = (a @ v).transpose(0, 2, 1, 3).reshape(b, n, D)
        o, k1 = dropped(mul(z, p[f"{i}.o"]))
        x = x + o
        y2, c2 = norm(x, p[f"{i}.n2.g"], p[f"{i}.n2.b"])
        u = np.maximum(mul(y2, p[f"{i}.up"]) + p[f"{i}.ub"], 0)
        o, k2 = dropped(mul(u, p[f"{i}.down"]))
        x = x + o
        kept.append((y, c1, q, k, v, a, z, k1, y2, c2, u, k2))
    y, ce = norm(x[:, lp:], p["end.g"], p["end.b"])
    s = mul(y, p["head"])
    s = np.exp(s - s.max(-1, keepdims=True))
    s /= s.sum(-1, keepdims=True)
    at = np.arange(lo)[None] < sized[:, None]
    rows, cols = np.nonzero(at)
    many = len(rows)
    loss = float(-np.log(s[rows, cols, goals[rows, cols]] + 1e-9).mean())
    if not learn:
        return loss, s
    g: dict[str, Any] = {}
    soft = 0.04
    ds = s - soft / s.shape[-1]
    ds[rows, cols, goals[rows, cols]] -= 1 - soft
    ds *= at[..., None] / many
    ds = ds.astype(F)
    g["head"] = y.reshape(-1, D).T @ ds.reshape(-1, ds.shape[-1])
    dx = np.zeros_like(x)
    dx[:, lp:] = norm_back(mul(ds, p["head"].T), ce, p["end.g"], g, "end")
    for i in reversed(range(LAYERS)):
        y, c1, q, k, v, a, z, k1, y2, c2, u, k2 = kept[i]
        d = dx if k2 is None else dx * k2
        g[f"{i}.down"] = u.reshape(-1, FF).T @ d.reshape(-1, D)
        du = mul(d, p[f"{i}.down"].T) * (u > 0)
        g[f"{i}.up"], g[f"{i}.ub"] = y2.reshape(-1, D).T @ du.reshape(-1, FF), du.sum((0, 1))
        dx = dx + norm_back(mul(du, p[f"{i}.up"].T), c2, p[f"{i}.n2.g"], g, f"{i}.n2")
        d = dx if k1 is None else dx * k1
        g[f"{i}.o"] = z.reshape(-1, D).T @ d.reshape(-1, D)
        dz = mul(d, p[f"{i}.o"].T).reshape(b, n, h, D // h).transpose(0, 2, 1, 3)
        dv = a.transpose(0, 1, 3, 2) @ dz
        da = dz @ v.transpose(0, 1, 3, 2)
        da = a * (da - (a * da).sum(-1, keepdims=True)) / (D // h) ** 0.5
        dq, dk = da @ k, da.transpose(0, 1, 3, 2) @ q
        dy = np.stack([dq, dk, dv], 0).transpose(1, 3, 0, 2, 4).reshape(b, n, 3 * D)
        g[f"{i}.qkv"] = y.reshape(-1, D).T @ dy.reshape(-1, 3 * D)
        dx = dx + norm_back(mul(dy, p[f"{i}.qkv"].T), c1, p[f"{i}.n1.g"], g, f"{i}.n1")
    if k0 is not None:
        dx = dx * k0
    d_in, d_out = dx[:, :lp], dx[:, lp:]
    g["at"], g["then"] = np.zeros_like(p["at"]), np.zeros_like(p["then"])
    g["at"][:lp], g["then"][:lo] = d_in.sum(0), d_out.sum(0)

    def rows_of(ids: Any, d: Any) -> tuple[Any, Any]:
        """The rows that were used, and what each should change: only those are touched."""
        by = np.argsort(ids, kind="stable")
        ids = ids[by]
        first = np.flatnonzero(np.r_[True, ids[1:] != ids[:-1]])
        return ids[first], np.add.reduceat(d[by], first, axis=0)

    sel = share > 0
    who = np.nonzero(sel)
    g["bits"] = rows_of(bags[sel], d_in[who[0], who[1]] * share[sel][:, None])
    sel = has > 0
    g["words"] = rows_of(known[sel], d_in[sel])
    g["say"] = rows_of(tokens.reshape(-1), d_out.reshape(-1, D))
    return loss, g


class Adam:
    def __init__(self, p: Any) -> None:
        self.m = {k: np.zeros_like(v) for k, v in p.items()}
        self.v = {k: np.zeros_like(v) for k, v in p.items()}
        self.t = 0

    def turn(self, p: Any, g: Any, lr: float, decay: float = 0.02) -> None:
        self.t += 1
        size = sum(float((x[1] if isinstance(x, tuple) else x).ravel() @ (x[1] if isinstance(x, tuple) else x).ravel()) for x in g.values())  # fmt: skip
        clip = min(1.0, 1.0 / (size**0.5 + 1e-9))
        fix = lr * (1 - 0.98**self.t) ** 0.5 / (1 - 0.9**self.t)
        for k, x in g.items():
            at, d = x if isinstance(x, tuple) else (slice(None), x)
            d = d * clip
            m, v = self.m[k], self.v[k]
            m[at] = a = m[at] * 0.9 + d * 0.1
            v[at] = b = v[at] * 0.98 + d * d * 0.02
            if p[k].ndim > 1:
                p[k][at] *= 1 - lr * decay
            p[k][at] -= fix * a / (np.sqrt(b) + 1e-8)


# ── batches ──────────────────────────────────────────────────────────────


class Words:
    def __init__(self) -> None:
        c, seen, outs = Corpus(0), {}, set[str]()
        for _ in range(60000):
            say, order = c.sample()
            words, numbers = little.normal(say)
            for w in words:
                seen[w] = seen.get(w, 0) + 1
            outs.update(answer(order, numbers))
        self.known = sorted(w for w, n in seen.items() if n >= 6)
        self.out = sorted(outs)
        self.id = {w: i for i, w in enumerate(self.known)}
        self.oid = {w: i for i, w in enumerate(self.out)}

    def batch(self, rows: list[tuple[list[str], list[str]]], forget: Any = None) -> Any:
        b = len(rows)
        lp, lo = max(len(r[0]) for r in rows), max(len(r[1]) for r in rows)
        bags = np.zeros((b, lp, little.PIECES), np.int64)
        share = np.zeros((b, lp, little.PIECES), F)
        known, has = np.zeros((b, lp), np.int64), np.zeros((b, lp), F)
        tokens, goals = np.zeros((b, lo), np.int64), np.zeros((b, lo), np.int64)
        for i, (words, out) in enumerate(rows):
            for j, w in enumerate(words):
                ids = little.pieces(w)
                bags[i, j, : len(ids)], share[i, j, : len(ids)] = ids, 1 / len(ids)
                k = self.id.get(w)
                # now and then a word it knows is only its pieces, as a new word will be
                if k is not None and (forget is None or forget.random() > 0.12):
                    known[i, j], has[i, j] = k, 1
            ids2 = [self.oid[w] for w in out]
            goals[i, : len(ids2)] = ids2
            tokens[i, 0], tokens[i, 1 : len(ids2)] = len(self.out), ids2[:-1]
        n_in = np.array([len(r[0]) for r in rows])
        return bags, share, known, has, n_in, tokens, goals, np.array([len(r[1]) for r in rows])


def rows(c: Corpus, many: int, words: Words) -> list[tuple[list[str], list[str]]]:
    out: list[tuple[list[str], list[str]]] = []
    while len(out) < many:
        say, order = c.sample()
        got, numbers = little.normal(say)
        a = answer(order, numbers)
        if got and len(a) <= little.LONGEST and all(w in words.oid for w in a):
            out.append((got, a))
    return out


def keep(p: Any, words: Words) -> None:
    """Eight bits a number, with a scale for each row: a quarter of the size, the same answers."""
    said: dict[str, Any] = {}
    for k, v in p.items():
        if v.ndim > 1 and v.size > 5000:
            s = np.abs(v).max(1, keepdims=True) / 127 + 1e-12
            said[k + ".q"], said[k + ".s"] = np.round(v / s).astype(np.int8), s.astype(F)
        else:
            said[k] = v
    head = {"names": list(p), "in": words.known, "out": words.out, "layers": LAYERS, "heads": HEADS}
    np.savez_compressed(OUT, head=np.frombuffer(json.dumps(head).encode(), np.uint8), **said)


def check() -> int:
    """Every order, with every part it can be about, has to mean something to Create."""
    bad, seen, rng = 0, set[str](), random.Random(3)
    for order, ways in book():
        if order == "none":
            continue
        for _ in range(60 if "{" in order else 1):
            o, _s = filled(rng, order, ways[0] if ways else order)
            if o in seen:
                continue
            seen.add(o)
            got = [c for c, _ in create.parse_all(o) if c.do != "none"]
            if len(got) != 1:
                bad += 1
                print(f"{o}  ->  {[(c.do, c.part) for c in got]}")
    print(len(seen), "orders,", bad, "not understood")
    return bad


def train(minutes: float) -> None:
    WORK.mkdir(parents=True, exist_ok=True)
    if sys.platform == "win32":  # what you do on this computer goes first
        import ctypes

        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    words, end = Words(), time.time() + minutes * 60
    p, start = fresh(len(words.known), len(words.out)), 0
    opt = Adam(p)
    last = WORK / "last.npz"
    if last.is_file():
        with np.load(last) as z:
            had, said = json.loads(bytes(z["lists"]).decode())
            start = opt.t = int(z["t"])
            for k in p:  # the phrase book may have grown since: what was learned stays
                for to, name in ((p, k), (opt.m, "m." + k), (opt.v, "v." + k)):
                    old = z[name]
                    if k == "words":
                        there = {w: i for i, w in enumerate(had)}
                        at = [(i, there[w]) for i, w in enumerate(words.known) if w in there]
                        to[k][[a for a, _ in at]] = old[[b for _, b in at]]
                    elif k in ("say", "head"):
                        there = {w: i for i, w in enumerate(said)}
                        at = [(i, there[w]) for i, w in enumerate(words.out) if w in there]
                        if k == "say":
                            at.append((len(words.out), len(said)))
                            to[k][[a for a, _ in at]] = old[[b for _, b in at]]
                        else:
                            to[k][:, [a for a, _ in at]] = old[:, [b for _, b in at]]
                    else:
                        to[k] = old
    print(f"{len(words.known)} words in, {len(words.out)} out, {sum(v.size for v in p.values())/1e6:.2f} million numbers, from step {start}", flush=True)  # fmt: skip
    c, rng = Corpus(100 + start), np.random.default_rng(start)
    held = words.batch(rows(Corpus(7), 256, words))
    size, t, run, lines, saved = 64, start, 0.0, time.time(), start
    total = start + int(os.environ.get("STEPS", "18000"))
    top = float(os.environ.get("RATE", "0.002"))

    def store() -> None:
        lists = np.frombuffer(json.dumps([words.known, words.out]).encode(), np.uint8)
        np.savez(last, t=t, lists=lists, **p, **{"m." + k: v for k, v in opt.m.items()}, **{"v." + k: v for k, v in opt.v.items()})  # fmt: skip
        keep(p, words)

    while time.time() < end and t < total:
        pool = sorted(rows(c, size * 16, words), key=lambda r: (len(r[0]) + len(r[1]), len(r[1])))
        parts = [pool[i : i + size] for i in range(0, len(pool), size)]
        c.rng.shuffle(parts)
        for part in parts:
            t += 1
            done = min(1.0, (t - start) / (total - start))
            lr = (
                top
                * min(1, (t - start) / 400)
                * (0.02 + 0.98 * 0.5 * (1 + math.cos(math.pi * done)))
            )
            loss, g = step(p, words.batch(part, rng), rng, 0.08)
            opt.turn(p, g, lr)
            run = loss if not run else run * 0.98 + loss * 0.02
        if t % 400 < 16:
            s = step(p, held, rng, 0, learn=False)[1]
            at = np.arange(held[6].shape[1])[None] < held[7][:, None]
            right = float(((s.argmax(-1) == held[6]) | ~at).all(1).mean())
            print(f"step {t}  loss {run:.3f}  held out {right:.1%}  {(time.time() - lines) / 400:.2f} s a step", flush=True)  # fmt: skip
            lines = time.time()
        if t - saved >= 1500:
            store()
            saved = t
    store()
    print("kept at step", t, f"{OUT.stat().st_size / 1e6:.1f} MB")


def main() -> int:
    what = sys.argv[1] if len(sys.argv) > 1 else "check"
    much = float(sys.argv[2]) if len(sys.argv) > 2 else 60
    if what == "check":
        return 1 if check() else 0
    if what == "show":
        c = Corpus(5)
        for _ in range(int(much)):
            print("  =>  ".join(c.sample()))
    if what == "train":
        train(much)
    if what == "words":
        plain()
    if what == "exam":
        exam()
    if what == "fresh":
        fresh()
    return 0


def fresh() -> None:
    """An exam with sentences from the book is none: those that share most of their words, or a run
    of four, with something the book can say are taken out of said2.txt."""
    at = ROOT / "core" / "tests" / "said2.txt"
    c = Corpus(11)
    book = [c.sample()[0].split() for _ in range(60000)]
    runs = {tuple(s[i : i + 4]) for s in book for i in range(len(s) - 3)}
    small = set("a an the i im me my it its is are be to of in on at for and that this so some can we".split())  # fmt: skip # noqa: E501, SIM905
    bags = {frozenset(w for w in s if w not in small) for s in book}
    kept: list[str] = []
    for line in at.read_text("utf-8").splitlines():
        if "=>" not in line or line.startswith("#"):
            kept.append(line)
            continue
        said = line.split("=>")[0].split()
        run = next((said[i : i + 4] for i in range(len(said) - 3) if tuple(said[i : i + 4]) in runs), None)  # fmt: skip # noqa: E501
        mine = {w for w in said if w not in small}
        near = max((b for b in bags if b), key=lambda b: len(mine & b) / len(mine | b))
        much = len(mine & near) / (len(mine | near) or 1)
        if (run and sum(w not in small for w in run) > 1) or much > 0.6:
            print("out:", line.split("=>")[0], "|", run or sorted(near))
        else:
            kept.append(line)
    at.write_text("\n".join(kept) + "\n", "utf-8", newline="\n")
    print(sum("=>" in k and k[0] != "#" for k in kept), "left")


def plain_words() -> str:
    """The words Create's rules know, from the rules themselves and the phrases their tests have,
    into studio/plain_words.txt: a sentence with others in it is one for the model."""
    import ast

    out: set[str] = set()
    studio = OUT.parent
    rules = ("orders", "create", "phrasing", "wishes", "spoken", "writes", "mainsay", "looks", "voices", "saying",
             "reading", "mixread")  # fmt: skip
    tests = ROOT / "core" / "tests"
    files = [studio / f"{n}.py" for n in rules]
    files += [
        tests / f"test_{n}.py" for n in ("orders", "create", "phrasing", "making", "mainlist")
    ]
    for f in files:
        for n in ast.walk(ast.parse(f.read_text("utf-8"))):
            if (
                isinstance(n, ast.Constant)
                and isinstance(n.value, str)
                and "\n" not in n.value.strip()
            ):
                out.update(re.findall(r"[a-z]{2,}", re.sub(r"\\\\[a-z]", " ", n.value.lower())))
    return "\n".join(sorted(out)) + "\n"


def plain() -> None:
    out = plain_words()
    (OUT.parent / "plain_words.txt").write_text(out, "utf-8", newline="\n")
    print(len(out.split()), "words")


def exam() -> None:
    """The sentences people might say, which it was never taught."""
    right = n = 0
    for line in (ROOT / "core" / "tests" / "said.txt").read_text("utf-8").splitlines():
        if "=>" not in line:
            continue
        say, want = (x.strip() for x in line.split("=>"))
        got = little.meant(say)
        n += 1
        ok = same(got.text or "none", want)
        right += ok
        if not ok:
            print(f"{got.sure:.2f}  {say}  =>  {got.text or 'none'}   ({want})")
    print(f"{right} of {n}")


def same(a: str, b: str) -> bool:
    def means(s: str) -> Any:
        if s == "none":
            return []
        out: list[Any] = []
        for c, _ in create.parse_all(s):
            v = c.value
            out.append((c.do, c.part, c.what, v if c.do in ("tempo", "octave", "key") else (v > 0) - (v < 0) if c.do != "louder" and c.do != "quieter" else 0))  # fmt: skip
        return out

    return means(a) == means(b)


if __name__ == "__main__":
    raise SystemExit(main())
