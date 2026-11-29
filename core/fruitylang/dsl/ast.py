"""The FruityLang syntax tree: plain data with source spans.

``fmt`` prints it back out; ``check`` validates it into a ``Song`` (the IR).
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Span:
    line: int
    column: int  # 1-based
    end_column: int | None = None


NO_SPAN = Span(0, 0)


@dataclass(frozen=True)
class Session:
    name: str
    span: Span = NO_SPAN


@dataclass(frozen=True)
class Tempo:
    bpm: float
    span: Span = NO_SPAN


@dataclass(frozen=True)
class Key:
    tonic: str
    mode: str = "major"
    span: Span = NO_SPAN


@dataclass(frozen=True)
class Swing:
    percent: float
    span: Span = NO_SPAN


@dataclass(frozen=True)
class Track:
    name: str
    color: str | None = None
    color_span: Span = NO_SPAN
    route: tuple[int, int] | None = None  # inclusive mixer insert range
    route_span: Span = NO_SPAN
    span: Span = NO_SPAN


@dataclass(frozen=True)
class Section:
    name: str
    bars: int
    span: Span = NO_SPAN


@dataclass(frozen=True)
class Sections:
    items: tuple[Section, ...]
    span: Span = NO_SPAN


@dataclass(frozen=True)
class MixSetting:
    kind: str  # gain | pan | mono | mute | solo
    value: str | float | None = None
    span: Span = NO_SPAN


@dataclass(frozen=True)
class MixItem:
    track: str
    settings: tuple[MixSetting, ...]
    span: Span = NO_SPAN


@dataclass(frozen=True)
class Mix:
    items: tuple[MixItem, ...]
    span: Span = NO_SPAN


@dataclass(frozen=True)
class Clause:
    kind: str  # use | bars | prog | rhythm | voicing | octave | follow | pattern | motif ...
    value: str | int | tuple[str, ...]
    span: Span = NO_SPAN


@dataclass(frozen=True)
class Part:
    track: str
    clauses: tuple[Clause, ...]
    span: Span = NO_SPAN


Statement = Session | Tempo | Key | Swing | Track | Sections | Mix | Part


@dataclass(frozen=True)
class Script:
    statements: tuple[Statement, ...] = field(default=())
    path: str | None = None
