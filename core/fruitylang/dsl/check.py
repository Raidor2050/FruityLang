"""Validate a syntax tree into a ``Song``: the IR that ``bind`` turns into a plan.

``check`` needs no FL. It finds every problem it can in one pass (not just
the first), each with a position and, where possible, a suggestion.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from fruitylang.dsl import ast
from fruitylang.dsl.parser import KEYWORDS, DslError, suggest
from fruitylang.palette import ROLE_COLORS, parse_color, role_color

MIXER_INSERTS = (1, 125)
RHYTHMS = ("whole", "half", "quarter", "8th", "16th", "32nd", "dotted", "triplet", "syncopated")
VOICINGS = ("close", "open", "drop2", "spread")
DENSITIES = ("low", "medium", "high")
PAN_WIDE = 0.5  # stereo separation for `pan wide` (FL: -1 mono ... 1 fully separated)
NOTE_INDEX = {"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}
PITCH = re.compile(r"^([A-Ga-g])(#|b)?(-?\d)$")


def pitch_number(text: str) -> int:
    """'C5' -> 60 (FL's convention: C5 is middle C)."""
    m = PITCH.match(text)
    if not m:
        raise ValueError(text)
    letter, acc, octave = m.groups()
    shift = {"#": 1, "b": -1}.get(acc or "", 0)
    return 12 * int(octave) + NOTE_INDEX[letter.lower()] + shift


@dataclass(frozen=True)
class TrackSpec:
    name: str
    color: int | None
    color_name: str | None
    inserts: tuple[int, ...]  # mixer inserts this track routes to, one per channel
    order: int  # 1-based declaration order (also its playlist track)

    @property
    def channel_count(self) -> int:
        return max(len(self.inserts), 1)


@dataclass(frozen=True)
class PartSpec:
    track: str
    clauses: dict[str, Any]
    line: int

    def describe(self) -> str:
        c = self.clauses
        bits: list[str] = []
        if "use" in c:
            bits.append(f"template {c['use']}")
        if "prog" in c:
            bits.append("chords " + " ".join(c["prog"]))
        if "follow" in c:
            bits.append(f"follows {c['follow']}")
        if "pattern" in c:
            bits.append(f"pattern {c['pattern']}")
        if "motif" in c:
            bits.append(f"motif from {c['motif']}")
        for k in ("rhythm", "voicing", "density"):
            if k in c:
                bits.append(f"{k} {c[k]}")
        if "octave" in c:
            bits.append(f"octave {c['octave']}")
        if "range" in c:
            bits.append(f"range {c['range'][0]}..{c['range'][1]}")
        if "bars" in c:
            bits.append(f"{c['bars']} bars")
        return ", ".join(bits)


@dataclass(frozen=True)
class MixSpec:
    track: str
    kind: str  # gain | pan | width | mute | solo
    value: float | bool


@dataclass
class Song:
    session: str | None = None
    tempo: float | None = None
    key: tuple[str, str] | None = None
    swing: float | None = None  # MPC convention: 50 = straight; applied by the music engine
    tracks: list[TrackSpec] = field(default_factory=list[TrackSpec])
    parts: list[PartSpec] = field(default_factory=list[PartSpec])
    sections: list[tuple[str, int]] = field(default_factory=list[tuple[str, int]])
    mix: list[MixSpec] = field(default_factory=list[MixSpec])

    def track(self, name: str) -> TrackSpec | None:
        low = name.lower()
        return next((t for t in self.tracks if t.name.lower() == low), None)


@dataclass
class CheckResult:
    song: Song
    errors: list[DslError] = field(default_factory=list[DslError])
    warnings: list[DslError] = field(default_factory=list[DslError])

    @property
    def ok(self) -> bool:
        return not self.errors


class _Checker:
    def __init__(self, script: ast.Script, source: str) -> None:
        self.script = script
        self.lines = source.splitlines()
        self.song = Song()
        self.errors: list[DslError] = []
        self.warnings: list[DslError] = []
        self.seen: dict[str, ast.Span] = {}

    def err(
        self, span: ast.Span, message: str, hint: str | None = None, *, warn: bool = False
    ) -> None:
        src = self.lines[span.line - 1] if 0 < span.line <= len(self.lines) else ""
        width = (span.end_column - span.column) if span.end_column else 1
        e = DslError(message, span.line, span.column, hint, src, self.script.path, width)
        (self.warnings if warn else self.errors).append(e)

    def once(self, kind: str, span: ast.Span) -> None:
        if kind in self.seen:
            self.err(
                span, f"`{kind}` is set twice", f"The first is on line {self.seen[kind].line}."
            )
        self.seen[kind] = span

    def run(self) -> CheckResult:
        stmts = self.script.statements
        for s in stmts:  # tracks first, so parts and mix can refer to later declarations
            if isinstance(s, ast.Track):
                self.track(s)
        for s in stmts:
            match s:
                case ast.Session():
                    self.once("session", s.span)
                    self.song.session = s.name
                case ast.Tempo():
                    self.once("tempo", s.span)
                    if not 10 <= s.bpm <= 522:
                        self.err(s.span, f"tempo {s.bpm:g} is outside FL's 10-522 BPM")
                    self.song.tempo = float(s.bpm)
                case ast.Key():
                    self.once("key", s.span)
                    self.song.key = (s.tonic[0].upper() + s.tonic[1:], s.mode)
                case ast.Swing():
                    self.once("swing", s.span)
                    if not 50 <= s.percent <= 75:
                        self.err(
                            s.span,
                            f"swing {s.percent:g}% is outside 50-75%",
                            "50% is straight, 66% is a triplet feel.",
                        )
                    self.song.swing = float(s.percent)
                case ast.Part():
                    self.part(s)
                case ast.Sections():
                    self.once("sections", s.span)
                    self.sections(s)
                case ast.Mix():
                    self.mix(s)
                case _:
                    pass
        return CheckResult(self.song, self.errors, self.warnings)

    # ── tracks ───────────────────────────────────────────────────────────

    def track(self, t: ast.Track) -> None:
        if t.name.lower() in KEYWORDS:
            self.err(t.span, f"`{t.name}` is a keyword and can't name a track")
            return
        if self.song.track(t.name):
            self.err(t.span, f"track `{t.name}` is declared twice")
            return
        color_name = t.color or role_color(t.name)
        color = None
        if color_name is not None:
            color = parse_color(color_name)
            if color is None:
                guess = suggest(color_name, tuple(ROLE_COLORS))
                self.err(
                    t.color_span,
                    f"unknown colour `{color_name}`",
                    f"Did you mean `{guess}`?"
                    if guess
                    else f"Use a fruit colour ({', '.join(ROLE_COLORS)}) or #RRGGBB.",
                )
        inserts: tuple[int, ...] = ()
        if t.route is not None:
            lo, hi = t.route
            if lo > hi:
                self.err(t.route_span, f"mixer range {lo}..{hi} runs backwards", f"Try {hi}..{lo}.")
            elif lo < MIXER_INSERTS[0] or hi > MIXER_INSERTS[1]:
                self.err(t.route_span, f"mixer inserts are {MIXER_INSERTS[0]}-{MIXER_INSERTS[1]}")
            else:
                inserts = tuple(range(lo, hi + 1))
                for other in self.song.tracks:
                    shared = set(inserts) & set(other.inserts)
                    if shared:
                        self.err(
                            t.route_span,
                            f"mixer insert {min(shared)} is already used by `{other.name}`",
                        )
        self.song.tracks.append(
            TrackSpec(
                t.name, color, color_name if color else None, inserts, len(self.song.tracks) + 1
            )
        )

    def known_track(self, name: str, span: ast.Span) -> bool:
        if self.song.track(name):
            return True
        guess = suggest(name, [t.name for t in self.song.tracks])
        self.err(
            span,
            f"no track named `{name}`",
            f"Did you mean `{guess}`?" if guess else f"Declare it first: `track {name}`.",
        )
        return False

    # ── parts ────────────────────────────────────────────────────────────

    def part(self, p: ast.Part) -> None:
        if not self.known_track(p.track, p.span):
            return
        clauses: dict[str, Any] = {}
        for c in p.clauses:
            if c.kind in clauses:
                self.err(c.span, f"`{c.kind}` appears twice for `{p.track}`")
                continue
            clauses[c.kind] = c.value
            self.clause(p, c)
        if "use" in clauses or "pattern" in clauses:
            name = clauses.get("use") or clauses.get("pattern")
            self.err(
                p.span,
                f'`{p.track}` uses template "{name}": the template library arrives in M3',
                "The rest of the plan runs; this part is listed as pending.",
                warn=True,
            )
        self.song.parts.append(PartSpec(self.song.track(p.track).name, clauses, p.span.line))  # type: ignore[union-attr]

    def clause(self, p: ast.Part, c: ast.Clause) -> None:
        choices = {"rhythm": RHYTHMS, "voicing": VOICINGS, "density": DENSITIES}
        if c.kind in choices and c.value not in choices[c.kind]:
            guess = suggest(str(c.value), choices[c.kind])
            self.err(
                c.span,
                f"unknown {c.kind} `{c.value}`",
                f"Did you mean `{guess}`?" if guess else "Try " + ", ".join(choices[c.kind]) + ".",
            )
        elif c.kind == "octave" and not 0 <= int(c.value) <= 8:  # type: ignore[arg-type]
            self.err(c.span, "octave must be 0-8", "C5 is middle C, so chords sit around 4.")
        elif c.kind == "bars" and not 1 <= int(c.value) <= 64:  # type: ignore[arg-type]
            self.err(c.span, "bars must be 1-64")
        elif c.kind in ("follow", "motif"):
            if self.known_track(str(c.value), c.span) and str(c.value).lower() == p.track.lower():
                self.err(c.span, f"`{p.track}` can't follow itself")
        elif c.kind == "range":
            lo, hi = (str(x) for x in c.value)  # type: ignore[union-attr]
            if pitch_number(lo) >= pitch_number(hi):
                self.err(c.span, f"range {lo}..{hi} is empty", f"Try {hi}..{lo}.")

    # ── sections & mix ───────────────────────────────────────────────────

    def sections(self, s: ast.Sections) -> None:
        for item in s.items:
            if not 1 <= item.bars <= 999:
                self.err(item.span, f"section `{item.name}` must be 1-999 bars")
            self.song.sections.append((item.name, item.bars))

    def mix(self, m: ast.Mix) -> None:
        for item in m.items:
            if not self.known_track(item.track, item.span):
                continue
            track = self.song.track(item.track)
            assert track is not None
            for st in item.settings:
                span = st.span if st.span.line else item.span
                if st.kind in ("gain", "pan", "mono") and not track.inserts:
                    self.err(
                        span,
                        f"`{track.name}` isn't routed to the mixer, so it has no fader",
                        f"Add `-> mixer N` to `track {track.name}`.",
                    )
                    continue
                if st.kind == "gain":
                    value = float(st.value)  # type: ignore[arg-type]
                    if not -60 <= value <= 5.6:
                        self.err(span, f"{value:g} dB is outside the fader's -60..+5.6 dB")
                    self.song.mix.append(MixSpec(track.name, "gain", value))
                elif st.kind == "mono":
                    self.song.mix.append(MixSpec(track.name, "width", -1.0))
                elif st.kind == "pan":
                    self.pan(track, st, span)
                else:
                    self.song.mix.append(MixSpec(track.name, st.kind, True))

    def pan(self, track: TrackSpec, st: ast.MixSetting, span: ast.Span) -> None:
        words = {"left": -1.0, "right": 1.0, "center": 0.0, "centre": 0.0}
        if st.value == "wide":
            self.song.mix.append(MixSpec(track.name, "width", PAN_WIDE))
        elif st.value == "narrow":
            self.song.mix.append(MixSpec(track.name, "width", -PAN_WIDE))
        elif isinstance(st.value, str):
            self.song.mix.append(MixSpec(track.name, "pan", words[st.value]))
        else:
            value = float(st.value or 0)
            if not -100 <= value <= 100:
                self.err(span, "pan is -100 (left) to 100 (right)")
            self.song.mix.append(MixSpec(track.name, "pan", value / 100))


def check(script: ast.Script, source: str) -> CheckResult:
    return _Checker(script, source).run()
