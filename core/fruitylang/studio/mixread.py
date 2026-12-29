# ruff: noqa: E501 -- sentences
"""What the mixer is doing: every track of it heard by itself, and what they do to each other.

The eight busiest bars are played once for each mixer track that is in use, through its own effects
and fader, in another process and faster than they sound; then once more all together, through the
master. From that comes how loud each is against where its kind sits on a record, which one hides
which and at what height, what piles up in the lows, and what the master makes of it. `read` answers a
question about it, `fix` does what an answer offered. Undo takes that back.
"""

from __future__ import annotations

import contextlib
import json
import logging
import math
import threading
from collections import OrderedDict
from itertools import pairwise
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

from fruitylang.studio import create, dress, edits, mixing, model, nextsong, singing, songs, suite
from fruitylang.studio import patterns as re
from fruitylang.studio.here import gain
from fruitylang.studio.roles import DRUMS, role

if TYPE_CHECKING:
    from collections.abc import Callable

    from fruitylang.studio.service import Studio

log = logging.getLogger(__name__)
RATE = 44100
BARS = 8
EDGES = (30, 45, 60, 80, 105, 140, 185, 245, 325, 430, 570, 755, 1000, 1320, 1750, 2300, 3050, 4050, 5350, 7100, 9400, 12500, 16000)  # fmt: skip
PLACES = (("sub", 30, 60), ("bass", 60, 185), ("low mids", 185, 570), ("mids", 570, 2300), ("upper mids", 2300, 5350), ("highs", 5350, 16000))  # fmt: skip


def _card() -> tuple[dict[str, tuple[float, float]], dict[str, tuple[float, float]]]:
    """How much of a finished song's sound (as the ear weighs it) is in each of those, and how loud
    each kind of part is by itself, in LUFS: the middle of the songs FruityLang makes and mixes
    itself, and how far they go from it (tools/measure_mixes.py)."""
    sits = {k: (v, 2.5) for k, v in mixing.SITS.items()}
    sits |= {"voice": (-18.5, 3.0), "kit": (-16.5, 5.0), "effect": (-27.0, 6.0)}
    at = Path(__file__).with_name("mixes.json")
    if not at.is_file():
        return {}, sits
    card = json.loads(at.read_text("utf-8"))
    sits |= {k: (v[0], v[1]) for k, v in card["sits"].items()}
    return {k: (v[0], v[1]) for k, v in card["bands"].items()}, sits


USUAL, SITS = _card()
# what may sit behind the rest without anything being wrong
BACK = (
    "pad",
    "arp",
    "counter",
    "effect",
    "melody",
    "other",
    "hat",
    "openhat",
    "perc",
    "cymbal",
    "tom",
)

# ── what is asked ─────────────────────────────────────────────────────────

_IT = r"(?:(?:my|the|this|our|that) )?(?:whole )?"
_MIX = (r"(?:mixer|mix ?down|mix|mixing|balance|levels|faders|master(?: (?:track|bus|channel|fader|chain|level))?|mixer (?:tracks?|inserts?|channels?|levels?)|"
        r"volumes|loudness|headroom|low end|high end|top end|stereo (?:image|field|width)|frequenc(?:y|ies)|eq)")  # fmt: skip
_ON = r"(?:effects?|plugins?|fx|vsts?|eqs?|chain|processing|inserts?)"
FACETS = (
    ("effects", rf"^(?:what|which|whats|show(?: me)?|list)\b.*\b{_ON}\b.*\b(?:on|in|has|have|does|used?|are)\b|\beffects chain\b"),
    ("clash", r"\b(?:clash(?:es|ing)?|fight(?:s|ing)?|mask(?:s|ed|ing)?|cover(?:s|ed|ing)?|hid(?:es|ing|den)|buried|in the way|on top of each other|get lost|hear)\b"),
    ("loudest", r"\b(?:loudest|too loud|sticks? out|dominat\w+)\b"),
    ("quietest", r"\b(?:quietest|too quiet|too soft|too low)\b"),
    ("mud", r"\b(?:mud(?:dy)?|boomy|unclear|cloudy|low mids?|low end|bass heavy)\b"),
    ("harsh", r"\b(?:harsh|sharp|piercing|shrill|high end|top end|too bright)\b"),
    ("wide", r"\b(?:stereo|width|wide|narrow|mono)\b"),
    ("master", r"\b(?:master|clip(?:s|ping)?|headroom|limiter)\b"),
    ("loud", r"\b(?:loud|loudness|lufs)\b"),
)  # fmt: skip


def ask(s: str, looks: bool) -> dict[str, Any] | None:
    """A question about the mixer, or about the mix: which part of it."""
    if re.search(
        r"\b(?:how (?:do|can|should|would|to) (?:i|you|we)?|what (?:is|are|does) (?:a |an )?(?:mixer|eq|limiter|headroom|loudness)$|should (?:i|my|the|a|it)\b|can i|mixdown mean)\b",
        s,
    ):
        return None
    if re.fullmatch(
        r"(?:is|are|does|do) (?:anything|any parts?|any sounds?|something|some parts?|some sounds?) (?:clash\w*|fight\w*|mask\w*|hid\w+|covered|buried)(?: .*)?",
        s,
    ):
        return {"about": "mix", "ask": "clash"}
    if re.fullmatch(
        r"(?:whats|what is|what|whats sitting) on (?:the|my) master(?: (?:track|bus|channel))?", s
    ):
        return {"about": "mix", "ask": "effects", "master": True}
    if re.search(r"\b(?:make|turn|set|put|add|remove|mix it|give)\b", s):
        return None
    facet = next((k for k, p in FACETS if re.search(p, s)), "")
    about = re.search(rf"\b(?:{_MIX})\b", s) is not None
    part = create.part_said(s)[0]
    where = re.search(r"\b(?:mixer )?(?:insert|mixer (?:track|channel)) (\d+)\b", s)
    asks = (
        (looks and about)
        or re.search(rf"^(?:hows|how (?:is|does|are|do)|whats wrong (?:with|in)|what is wrong (?:with|in)|is|are|does|do) {_IT}(?:{_MIX})\b", s)
        or re.search(rf"\b(?:in|with|on|of|about) {_IT}(?:{_MIX})\b", s)
        or re.search(r"^(?:which|what|whats|who|whos) .*\b(?:loudest|quietest|too loud|too quiet|clash\w*|mask\w*|covering|covers|buried|in the way|sticks? out|fighting)\b", s)
        or (facet == "effects" and (part or about or where))
        or re.search(r"^(?:how loud|is (?:it|this|the song|my song|the bass|the kick) (?:too loud|clipping|loud enough))\b", s)
        or re.search(r"^why (?:cant|can t|cannot|dont|do) i (?:not )?(?:really |even )?hear\b", s)
        or (part and re.search(r"^(?:is|are) (?:the |my )?[a-z0-9 ]+? (?:too (?:loud|quiet|soft|low|high)|loud enough|buried|covered|hidden|in the way|sitting (?:right|well|ok))\b", s))
        or (part and re.search(r"^how loud (?:is|are) ", s))
        or (where and looks)
    )  # fmt: skip
    if not asks or re.search(r"^why (?:does|do|is|are) (?:my|the) mix\b", s):
        return None  # "why does my mix sound muddy" is answered by what Create knows, with a look at it
    out: dict[str, Any] = {"about": "mix", "ask": facet}
    if part and not (part == "drums" and "beat" in s):
        out["parts"] = [part]
    if where:
        out["insert"] = int(where[1])
    return out


# ── the other process: every track by itself ──────────────────────────────


def used(p: model.Project) -> dict[int, list[int]]:
    """The mixer tracks something plays into, with the channels that do. A recording that lies on the
    playlist itself counts from the end of the rack on."""
    h = nextsong.Song(p)
    out: dict[int, list[int]] = {}
    for ch in sorted(h.parts):
        if ch >= nextsong.OUTSIDE:
            o = p.outside[ch - nextsong.OUTSIDE]
            out.setdefault(o.insert, []).append(ch)
        elif ch < len(p.rack):
            out.setdefault(p.rack[ch].insert or 0, []).append(ch)
    return out


def stretch(p: model.Project, at: int, bars: int = BARS) -> model.Project:
    """Only those bars of the song, from the start."""
    one = p.model_copy(deep=True)
    one.clips, one.outside = [], []
    for c in p.clips:
        a, b = max(c.start, at), min(c.start + c.bars, at + bars)
        if b > a:
            n = next((x.bars for x in p.patterns if x.id == c.pattern), 1)
            one.clips.append(
                c.model_copy(
                    update={"start": a - at, "bars": b - a, "offset": (c.offset + a - c.start) % n}
                )
            )
    for o in p.outside:
        a, b = max(o.start, at), min(o.start + o.bars, at + bars)
        if b > a and o.sound:
            one.outside.append(
                o.model_copy(
                    update={"start": a - at, "bars": b - a, "offset": o.offset + a - o.start}
                )
            )
        else:  # the numbers of the others stay
            one.outside.append(o.model_copy(update={"start": 0.0, "mute": True}))
    one.automation, one.sections, one.span = [], [], None
    return one


def only(p: model.Project, insert: int, chans: list[int]) -> model.Project:
    one = p.model_copy(deep=True)
    for n, r in enumerate(one.rack):
        r.mute, r.solo = r.mute or n not in chans, False
        if n not in chans:  # nothing to load, nothing to work out
            r.sound, r.state, r.knobs = "", "", {}
    for n, o in enumerate(one.outside):
        o.mute = o.mute or nextsong.OUTSIDE + n not in chans
    one.mixer = {k: s for k, s in one.mixer.items() if k in ("0", str(insert))}
    if "0" in one.mixer and insert:
        one.mixer["0"] = one.mixer["0"].model_copy(
            update={"effects": {}, "volume": 0.8, "pan": 0.0}
        )
    elif "0" in one.mixer:  # straight into the master: without what is on it
        one.mixer["0"].effects = {}
    return one


def _bands(x: Any) -> Any:
    """How much there is at each height, twenty times a second, as the ear weighs it."""
    import numpy as np

    from fruitylang.studio import djlook

    size, hop = 4096, RATE // 20
    y = x.mean(axis=1)
    n = max(1, 1 + (len(y) - size) // hop)
    y = np.pad(y, (0, max(0, size - len(y))))
    win = np.hanning(size).astype(np.float32)
    hz = np.arange(size // 2 + 1) * RATE / size
    ear = djlook._ear(hz)  # pyright: ignore[reportPrivateUsage]
    out = np.zeros((n, len(EDGES) - 1), np.float32)
    at = [
        (np.searchsorted(hz, a), max(np.searchsorted(hz, a) + 1, np.searchsorted(hz, b)))
        for a, b in pairwise(EDGES)
    ]
    for i in range(n):
        p = np.abs(np.fft.rfft(y[i * hop : i * hop + size] * win)) ** 2 * ear
        out[i] = [p[a:b].sum() for a, b in at]
    return out / size


def hear(p: model.Project, tell: Callable[[float], object] = float) -> dict[str, Any]:
    """Everything `read` wants to know, as numbers. Only in a process of its own: it takes the
    speakers' engine."""
    import numpy as np

    from fruitylang.studio.here import Here

    here, tempo = Here(), float(p.tempo or 130)
    h = nextsong.Song(p)
    # as long as it takes to hear it, no longer: about ten to seventeen seconds
    bars = min(BARS if tempo > 112 else BARS // 2, max(1, h.end))
    at = h.fullest(bars)
    one, n = stretch(p, at, bars), int(bars * 240 / tempo * RATE)
    tracks = used(one)
    out: dict[str, Any] = {"bar": at, "bars": bars, "tracks": {}}
    heard: dict[int, Any] = {}
    todo = len(tracks) + 1
    for i, (insert, chans) in enumerate(sorted(tracks.items())):
        x = here.render(only(one, insert, chans), tempo, RATE, bare=True)[:n]
        lufs, peak, _ = suite.measure(x[:, 0], x[:, 1], RATE)
        b = _bands(x)
        mid, side = x.mean(axis=1), (x[:, 0] - x[:, 1]) / 2
        low = _low(x)
        out["tracks"][str(insert)] = {
            "chans": chans, "lufs": round(lufs, 1), "peak": round(peak, 1), "bands": _share(b),
            "wide": round(float((side**2).sum() / ((mid**2).sum() + 1e-9)), 3),
            "low_wide": round(low, 3),
        }  # fmt: skip
        if lufs > -60:
            heard[insert] = b
        tell((i + 1) / todo)
    whole = here.render(one, tempo, RATE)[:n]
    lufs, peak, span = suite.measure(whole[:, 0], whole[:, 1], RATE)
    out["master"] = {"lufs": round(lufs, 1), "peak": round(peak, 1), "range": round(span, 1), "bands": _share(_bands(whole)),
                     "wide": round(float((((whole[:, 0] - whole[:, 1]) / 2) ** 2).sum() / ((whole.mean(axis=1) ** 2).sum() + 1e-9)), 3)}  # fmt: skip
    out["hides"] = _hides(heard)
    total: Any = sum(heard.values()) if heard else None
    if total is not None:  # who fills each place
        out["fills"] = {
            name: {str(k): round(float(b[:, i:j].sum() / (total[:, i:j].sum() + 1e-12)), 3) for k, b in heard.items()}
            for name, i, j in _spots()
        }  # fmt: skip
    del np
    tell(1.0)
    return out


def _spots() -> list[tuple[str, int, int]]:
    return [(name, EDGES.index(a), EDGES.index(b)) for name, a, b in PLACES]


def _share(b: Any) -> dict[str, float]:
    total = float(b.sum()) or 1.0
    return {name: round(float(b[:, i:j].sum()) / total, 4) for name, i, j in _spots()}


def _low(x: Any) -> float:
    """How wide a track is under 120 Hz."""
    import numpy as np

    k = RATE // 240
    soft = np.cumsum(np.pad(x, ((k, 0), (0, 0))), axis=0)
    y = (soft[k:] - soft[:-k]) / k
    mid, side = y.mean(axis=1), (y[:, 0] - y[:, 1]) / 2
    return float((side**2).sum() / ((mid**2).sum() + 1e-9))


def _hides(heard: dict[int, Any]) -> list[dict[str, Any]]:
    """Which track is covered by which: how much of what one plays has another one, at the same
    height and the same moment, at least three times as strong."""
    import numpy as np

    out: list[dict[str, Any]] = []
    for a, x in heard.items():
        w = np.where(x > x.max() * 1e-4, x, 0) ** 0.4
        total = float(w.sum()) or 1.0
        for b, y in heard.items():
            if a == b or len(x) != len(y):
                continue
            over = w * (y > x * 3)
            much = float(over.sum()) / total
            if much > 0.3:
                col = over.sum(axis=0)
                top = int(np.argmax(np.convolve(col, np.ones(3), "same")))
                out.append(
                    {
                        "who": a,
                        "by": b,
                        "much": round(much, 2),
                        "from": EDGES[max(0, top - 1)],
                        "to": EDGES[min(len(EDGES) - 1, top + 2)],
                    }
                )
    return sorted(out, key=lambda r: -r["much"])


def work(job: dict[str, Any], say: Any) -> dict[str, Any]:
    def tell(much: float) -> None:
        say(done=much)

    return hear(model.Project.model_validate(job["song"]), tell)


# ── listening, when it is asked for ───────────────────────────────────────

_known: OrderedDict[str, dict[str, Any]] = OrderedDict()
_busy = threading.Lock()


def _mark(song: model.Project) -> str:
    return songs.mark(song)


def listen(studio: Studio) -> dict[str, Any]:
    """Start hearing the mixer through. Progress comes as ``job`` events."""
    files, song = studio.files, studio.project.model_copy(deep=True)
    if not used(song):
        raise ValueError(
            "Nothing plays into the mixer yet. Put something on the main playlist first"
        )
    if files.busy:
        raise ValueError("still busy with the last job")
    files.busy = "Listening"
    say, mark = files._say, _mark(song)  # pyright: ignore[reportPrivateUsage]

    def run() -> None:
        try:
            with _busy:
                got = studio.mixing.other(
                    {"song": song.model_dump(mode="json"), "read": True},
                    say,
                    "Listening to each mixer track",
                )
            _known[mark] = got["read"]
            while len(_known) > 6:
                _known.popitem(last=False)
            files.busy = ""
            say("done", text="Heard every mixer track", files=[])
        except Exception as e:
            log.exception("reading the mixer")
            files.busy = ""
            say("error", text=str(e)[:300])

    threading.Thread(target=run, name="fruity-mixread", daemon=True).start()
    return {"started": True}


# ── the answer ────────────────────────────────────────────────────────────


def _db(volume: float | None) -> str:
    g = gain(volume)
    return "all the way down" if g < 1e-4 else f"{20 * math.log10(g):+.1f} dB"


def _named(song: model.Project, insert: int, chans: list[int]) -> str:
    strip = song.mixer.get(str(insert))
    if insert and strip and strip.name:
        return strip.name
    return nextsong.names(_chan(song, c) for c in chans) or (
        "Master" if not insert else f"Mixer track {insert}"
    )


def _chan(song: model.Project, ch: int) -> str:
    return (
        song.outside[ch - nextsong.OUTSIDE].name if ch >= nextsong.OUTSIDE else song.rack[ch].name
    )


def _role(song: model.Project, chans: list[int]) -> str:
    kinds = mixing.roles_of(song)
    for c in chans:
        if c < len(song.rack) and singing.is_voice(song, c):
            return "voice"
    some = [kinds.get(c, role(_chan(song, c))) for c in chans]
    if (
        len(set(some)) == 1
        and some[0] not in DRUMS
        and re.search(r"(?i)\b(?:drums|kit|beat|break)\b", _chan(song, chans[0]))
    ):
        return "kit"
    if len(set(some)) == 1:
        return tune(_chan(song, chans[0])) or some[0] if some[0] in ("melody", "other") else some[0]
    return "kit" if set(some) <= DRUMS else "melody"


def tune(name: str) -> str:
    """Which kind of tune, by its name: a pad sits lower than a lead."""
    s = " ".join(create.words(name))
    if nextsong.EFFECTS.search(s):
        return "effect"
    if re.search(r"\b(?:counter|second voice|answer|harmony)\b", s):
        return "counter"
    kind = create.part_said(s)[0]
    return kind if kind in ("lead", "chords", "pad", "arp") else "chords" if kind == "keys" else ""


def _effects(song: model.Project, insert: int) -> list[str]:
    strip = song.mixer.get(str(insert))
    if not strip:
        return []
    some = [strip.effects[k] for k in sorted(strip.effects, key=int)]
    return [
        f"{fx.name}: {Path(fx.preset.replace(chr(92), '/')).stem}" + ("" if fx.on else " (off)")
        for fx in some
        if fx
    ]


def _hz(n: float) -> str:
    return f"{n / 1000:g} kHz" if n >= 1000 else f"{n:g} Hz"


class _Mix:
    """The mixer as it stands, and as it was heard."""

    def __init__(self, song: model.Project, heard: dict[str, Any]) -> None:
        self.song, self.heard = song, heard
        self.tracks: dict[int, dict[str, Any]] = {int(k): v for k, v in heard["tracks"].items()}
        self.names = {k: _named(song, k, t["chans"]) for k, t in self.tracks.items()}
        self.roles = {k: _role(song, t["chans"]) for k, t in self.tracks.items()}
        on = {k: t["lufs"] - self.sits(k)[0] for k, t in self.tracks.items() if t["lufs"] > -60}
        firm = sorted(v for k, v in on.items() if self.roles[k] not in ("effect", "melody", "other")) or sorted(on.values())  # fmt: skip
        mid = firm[len(firm) // 2] if firm else 0.0
        self.off = {k: round(v - mid, 1) for k, v in on.items()}  # dB against where its kind sits
        self.said: list[
            tuple[float, str, str, dict[str, Any] | None]
        ] = []  # weight, facet, words, what to do
        self._look()

    def sits(self, k: int) -> tuple[float, float]:
        """How loud its kind is on a finished song, and how much that differs from song to song."""
        return SITS.get(self.roles[k], (-24.0, 4.0))

    def far(self, k: int) -> bool:
        return abs(self.off.get(k, 0.0)) >= max(5.0, 2.2 * self.sits(k)[1])

    def level(self, k: int, by: float) -> dict[str, Any]:
        return {
            "label": f"{self.names[k]} {by:+.0f} dB",
            "fix": {"insert": k, "chans": self.tracks[k]["chans"], "db": by},
        }

    def turn(self, k: int, key: str, label: str, amount: float = 1) -> dict[str, Any]:
        return {
            "label": label,
            "fix": {"chans": self.tracks[k]["chans"], "fx": key, "amount": amount},
        }

    def add(self, weight: float, facet: str, words: str, do: dict[str, Any] | None = None) -> None:
        self.said.append((weight, facet, words, do))

    def _look(self) -> None:
        song, heard = self.song, self.heard
        n, m = self.names, heard["master"]
        if m["peak"] > -0.05 and not any(x.startswith(mixing.LIDS) for x in _effects(song, 0)):
            self.add(
                9,
                "master",
                f"The master goes over: it peaks at {m['peak']:+.1f} dB, and that cracks",
                {"label": "Add a limiter", "fix": {"lid": True}},
            )
        elif not any(x.startswith(mixing.LIDS) for x in _effects(song, 0)):
            self.add(
                3,
                "master",
                "Nothing on the master holds the loudest moments",
                {"label": "Add a limiter", "fix": {"lid": True}},
            )
        for k, by in sorted(self.off.items(), key=lambda x: -abs(x[1])):
            if len(self.off) > 2 and self.far(k):
                kind = {
                    "voice": "a voice",
                    "kit": "a drum kit",
                    "hat": "hats",
                    "perc": "percussion",
                    "cymbal": "a cymbal",
                    "openhat": "an open hat",
                    "melody": "a tune",
                    "counter": "a second voice",
                    "chords": "a chord part",
                    "arp": "an arp",
                    "effect": "an effect",
                    "other": "a sound like that",
                }.get(self.roles[k], f"a {self.roles[k]}")
                fix = max(-9.0, min(9.0, -round(by * 0.75)))
                self.add((3 if self.roles[k] in BACK else 5) + abs(by) / 6, "loudest" if by > 0 else "quietest",
                         f"{n[k]} is about {abs(by):.0f} dB {'louder' if by > 0 else 'quieter'} than {kind} usually sits", self.level(k, fix))  # fmt: skip
        for r in heard["hides"]:
            a, b = int(r["who"]), int(r["by"])
            if (
                self.roles[a] in ("hat", "openhat", "perc", "cymbal", "tom")
                and self.roles[b] in DRUMS
            ):
                continue
            back = self.roles[a] in BACK
            if r["much"] < (0.7 if back else 0.42) or any(
                x[1] == "clash" and n[a] in x[2] for x in self.said
            ):
                continue
            at = f"{_hz(r['from'])} to {_hz(r['to'])}"
            key, label = (
                ("thin", f"Cut lows on {n[b]}")
                if r["to"] <= 330 and self.roles[b] not in ("bass", "kick", "kit")
                else ("", "")
            )
            do = self.turn(b, key, label) if key else self.level(b, -3)
            self.add(
                4 + 4 * r["much"] + (0 if back else 1),
                "clash",
                f"{n[b]} covers {n[a]}: {r['much'] * 100:.0f}% of it is hidden, most of all from {at}",
                do,
            )
        for place, facet, word, key in (("low mids", "mud", "muddy", "thin"), ("sub", "mud", "boomy", "thin"), ("bass", "mud", "heavy in the bass", "thin"),
                                        ("upper mids", "harsh", "harsh", "soft"), ("highs", "harsh", "sharp", "dark")):  # fmt: skip
            if place not in USUAL:
                continue
            mid, far = USUAL[place]
            by = 10 * math.log10((m["bands"][place] + 1e-4) / (mid + 1e-4))
            if by > max(2.5, far * 1.6):
                fills = heard.get("fills", {}).get(place, {})
                who = sorted((int(k) for k in fills), key=lambda k: -fills[str(k)])
                most = who[0] if who else -1
                keep = (
                    place in ("sub", "bass")
                    and most in self.roles
                    and self.roles[most] in ("bass", "kick", "kit")
                )
                do = (
                    None
                    if most not in self.tracks
                    else self.level(most, -2)
                    if keep
                    else self.turn(
                        most, key, f"{'Cut lows' if key == 'thin' else 'Softer top'} on {n[most]}"
                    )
                )
                by_who = (
                    f". Most of it is {n[most]} ({fills[str(most)] * 100:.0f}%)"
                    if most in n
                    else ""
                )
                self.add(
                    4 + by / 3,
                    facet,
                    f"It's {word}: about {by:.0f} dB more in the {place} than usual{by_who}",
                    do,
                )
            elif by < -max(6.0, far * 2.6):
                self.add(
                    3 + abs(by) / 8,
                    "mud" if place in ("sub", "bass", "low mids") else "harsh",
                    f"There's little in the {place}: about {abs(by):.0f} dB less than usual",
                )
        for k, t in self.tracks.items():
            if self.roles[k] in ("bass", "kick") and t["low_wide"] > 0.12:
                self.add(
                    4.5,
                    "wide",
                    f"The lows of {n[k]} are wide. On big speakers lows in the middle hit harder",
                )
            if self.roles[k] == "bass" and any(
                re.search(r"(?i)halo|reverb|verb", x) for x in _effects(song, k)
            ):
                self.add(
                    4,
                    "mud",
                    f"There's reverb on {n[k]}, and low reverb turns to mud",
                    self.turn(k, "reverb", "Take it off", -9),
                )
        if m["wide"] < 0.004 and len(self.tracks) > 3:
            self.add(4, "wide", "Everything sits in the middle, nearly mono")
        flat = [c for c in self.tracks.get(0, {"chans": []})["chans"]]
        if len(flat) > 2:
            self.add(
                2.5,
                "master",
                f"{len(flat)} sounds go straight into the master, so they can't be treated one by one",
                {"label": "Mix it", "say": "mix it"},
            )
        self.said.sort(key=lambda x: -x[0])

    def rows(self) -> list[list[Any]]:
        """For each track: its name, how loud, against where it sits, its peak, and where it is."""
        out: list[list[Any]] = []
        for k in sorted(self.tracks):
            t = self.tracks[k]
            out.append(
                [
                    self.names[k],
                    f"{t['lufs']:.0f} LUFS" if t["lufs"] > -60 else "silent",
                    self.off.get(k, 0.0),
                    [t["bands"][p[0]] for p in PLACES],
                    k,
                ]
            )
        return out


def _of(song: model.Project, plan: dict[str, Any], tracks: dict[int, list[int]]) -> list[int]:
    """The mixer tracks that are asked about."""
    if "insert" in plan:
        return [int(plan["insert"])]
    from fruitylang.studio import mainlist

    parts = [str(p) for p in cast("list[Any]", plan.get("parts") or [])]
    if not parts:
        return []
    chans: set[int] = set()
    for pat in song.patterns:
        chans |= mainlist.channels_of(song, pat, parts)
    some = [k for k, c in tracks.items() if chans & set(c)]
    if not some:
        raise ValueError(f"{mainlist.called(parts)}: not in the mixer")
    return some


def read(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """See `reading.read`. With nothing heard yet it starts listening: {"wait": true}."""
    plan: dict[str, Any] = dict(body.get("plan") or {})
    facet = str(plan.get("ask") or "")
    with studio.lock:
        song = studio.project.model_copy(deep=True)
    tracks = used(song)
    if facet == "effects":
        return _chain(song, plan, tracks)
    heard = _known.get(_mark(song))
    if heard is None:
        if body.get("again"):
            raise ValueError("The song changed while I listened. Ask me again")
        return {
            **listen(studio),
            "wait": True,
            "big": "Listening to every mixer track",
            "small": "The busiest eight bars, each one by itself",
            "rows": [],
            "notes": [],
            "do": [],
            "clips": [],
        }
    m, mine = _Mix(song, heard), [k for k in _of(song, plan, tracks) if str(k) in heard["tracks"]]
    whole = heard["master"]
    where = f"{nextsong.bars(heard['bar'], heard['bar'] + heard['bars'])}  ·  {whole['lufs']:.0f} LUFS, peaks at {whole['peak']:.1f} dB"
    some = [
        x
        for x in m.said
        if not facet
        or x[1] == facet
        or (facet == "loud" and x[1] in ("master", "loudest", "quietest"))
    ]
    if mine:
        some = [x for x in m.said if any(m.names[k] in x[2] for k in mine)]
    big = some[0][2] if some else ""
    if mine:
        t, k = heard["tracks"][str(mine[0])], mine[0]
        strip = song.mixer.get(str(k))
        by = m.off.get(k, 0.0)
        sits = (
            "right where its kind usually sits"
            if abs(by) < 3
            else f"about {abs(by):.0f} dB {'louder' if by > 0 else 'quieter'} than its kind usually sits"
        )
        big = f"{m.names[k]}: {t['lufs']:.0f} LUFS, {sits}"
        where = f"Fader {_db(strip.volume if strip else None)}  ·  {', '.join(_effects(song, k)) or 'no effects'}"
        notes = [
            x[2] for x in some if x[1] not in ("loudest", "quietest")
        ]  # that is the first line
    else:
        notes = [x[2] for x in some[1:5]]
    if not big:
        loud = max(m.off, key=lambda k: m.tracks[k]["lufs"], default=None)
        quiet = min(m.off, key=lambda k: m.tracks[k]["lufs"], default=None)
        big = {
            "loudest": f"{m.names[loud]} is the loudest, and that's where it belongs" if loud is not None else "",
            "quietest": f"{m.names[quiet]} is the quietest, and that's where it belongs" if quiet is not None else "",
            "clash": "Nothing hides anything else much. Every part has its place",
            "mud": "The lows are clean, about as full as they usually are",
            "harsh": "The top is fine, neither sharp nor dull",
            "wide": "The width is fine",
            "master": f"The master is fine: {whole['lufs']:.0f} LUFS, peaks at {whole['peak']:.1f} dB",
            "loud": f"{whole['lufs']:.0f} LUFS, peaks at {whole['peak']:.1f} dB",
        }.get(facet) or "It's a balanced mix. I found nothing to fix"  # fmt: skip
    elif facet == "loud" and not mine:
        notes, big = [big, *notes], f"{whole['lufs']:.0f} LUFS, peaks at {whole['peak']:.1f} dB"
    do = [x[3] for x in some if x[3]]
    rows = m.rows()
    if mine:
        rows = [r for r in rows if r[4] in mine]
    return {
        "big": big,
        "small": where,
        "rows": rows,
        "mix": True,
        "notes": notes[:4],
        "do": do[:3],
        "clips": [],
    }


def _chain(
    song: model.Project, plan: dict[str, Any], tracks: dict[int, list[int]]
) -> dict[str, Any]:
    text_master = plan.get("master") or not (plan.get("parts") or "insert" in plan)
    some = _of(song, plan, tracks) or ([0] if text_master else [])
    rows = [
        [
            _named(song, k, tracks.get(k, [])) if k else "Master",
            ", ".join(_effects(song, k)) or "nothing",
        ]
        for k in some
    ]
    if not (plan.get("parts") or "insert" in plan or plan.get("master")):
        rows += [
            [_named(song, k, tracks[k]), ", ".join(_effects(song, k)) or "nothing"]
            for k in sorted(tracks)
            if k
        ]
    big = (
        f"{rows[0][0]}: {rows[0][1]}"
        if len(rows) == 1 or rows[0][1] != "nothing"
        else f"{sum(r[1] != 'nothing' for r in rows)} of {len(rows)} mixer tracks have effects"
    )
    strip = song.mixer.get(str(some[0])) if some else None
    return {
        "big": big,
        "small": f"Fader {_db(strip.volume if strip else None)}",
        "rows": rows if len(rows) > 1 else [],
        "notes": [],
        "do": [],
        "clips": [],
    }


def fix(studio: Studio, what: dict[str, Any]) -> dict[str, Any]:
    """Do what an answer offered: {"insert", "chans", "db"} | {"chans", "fx", "amount"} | {"lid": true}."""
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        chans = [
            int(c)
            for c in cast("list[Any]", what.get("chans") or [])
            if 0 <= int(c) < len(song.rack)
        ]
        if what.get("lid"):
            have = mixing._have(song, 0)  # pyright: ignore[reportPrivateUsage]
            put = mixing._onto(0, have, ["Cold Press: Finished"])  # pyright: ignore[reportPrivateUsage]
            if not put:
                raise ValueError("The master's ten slots are full")
            song, said = edits.apply(song, put), "A limiter is on the master"
        elif "db" in what:
            by, insert = max(-12.0, min(12.0, float(what["db"]))), int(what.get("insert") or 0)
            if insert:
                strip = song.mixer.setdefault(str(insert), model.Strip())
                strip.volume = _fader(gain(strip.volume) * 10 ** (by / 20), 3, math.expm1(2.4))
                strip.fresh = True
            else:
                for c in chans:
                    ins = song.rack[c]
                    ins.volume = _fader(mixing._gain(ins) * 10 ** (by / 20), 2.4, 1.0)  # pyright: ignore[reportPrivateUsage]
                    ins.fresh = True
            said = f"{_named(song, insert, chans)}: {by:+.0f} dB"
        elif what.get("fx") and chans:
            key, amount = str(what["fx"]), float(what.get("amount", 1))
            done = dress.turn(song, chans[0], key, amount)  # they share the track
            while done and amount <= -9 and dress.turn(song, chans[0], key, amount):
                pass
            if not done:
                raise ValueError("Nothing to change")
            said = f"{_chan(song, chans[0])}: {dress.label(key).lower()}" + (
                " gone" if amount < 0 else ""
            )
        else:
            raise ValueError("that isn't something to do")
        with contextlib.suppress(KeyError):
            song = model.Project.model_validate(song.model_dump())
        studio.put(song.model_dump())
    return {"said": said}


def _fader(g: float, bend: float, top: float) -> float:
    return round(max(0.0, min(1.0, math.log1p(g * top) / bend)), 4)
