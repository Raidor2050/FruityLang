"""Text to syntax tree, with errors that point at the problem and suggest a fix."""

from __future__ import annotations

import difflib
from collections.abc import Callable
from dataclasses import dataclass
from functools import cache
from importlib.resources import files
from typing import Any

from lark import Lark, Token, Transformer, Tree, UnexpectedCharacters, UnexpectedInput
from lark import UnexpectedToken as LarkUnexpectedToken

from fruitylang.dsl import ast

KEYWORDS: tuple[str, ...] = (
    "session", "tempo", "key", "swing", "track", "color", "mixer", "sections", "mix",
    "pan", "mono", "mute", "solo", "use", "bars", "prog", "rhythm", "voicing", "octave",
    "follow", "pattern", "motif", "from", "density", "range",
)  # fmt: skip

# Lark's names for anonymous terminals -> what a person would type.
_TERMINAL_TEXT = {
    "_NL": "a new line",
    "NAME": "a name",
    "STRING": 'a "quoted" text',
    "INT": "a whole number",
    "NUMBER": "a number",
    "SIGNED_NUMBER": "a number",
    "NOTE": "a note like F#",
    "MODE": "a mode like minor",
    "NUMERAL": "a numeral like VI",
    "PITCH": "a pitch like C5",
    "DB": "a level like -3dB",
    "PAN_WORD": "wide, left or right",
    "HEX": "a colour like #FF8A3D",
    "PERCENT": "%",
    "MINUSMORETHAN": "->",
    "__ANON_0": "->",
    "VBAR": "|",
    "COMMA": ",",
    "__ANON_1": "..",
}


@dataclass
class DslError(Exception):
    """A problem in a FruityLang script, with where it is and how to fix it."""

    message: str
    line: int = 0
    column: int = 0
    hint: str | None = None
    source_line: str = ""
    path: str | None = None
    width: int = 1

    def __post_init__(self) -> None:
        Exception.__init__(self, self.message)

    def render(self) -> str:
        where = f"{self.path or '<input>'}:{self.line}:{self.column}"
        out = [f"{where}: {self.message}"]
        if self.source_line:
            out.append("  " + self.source_line.rstrip())
            out.append("  " + " " * max(self.column - 1, 0) + "^" * max(self.width, 1))
        if self.hint:
            out.append(f"  {self.hint}")
        return "\n".join(out)

    def as_dict(self) -> dict[str, Any]:
        return {
            "message": self.message,
            "line": self.line,
            "column": self.column,
            "hint": self.hint,
            "path": self.path,
            "rendered": self.render(),
        }


@cache
def _parser() -> Lark:
    grammar = files("fruitylang.dsl").joinpath("grammar.lark").read_text(encoding="utf-8")
    return Lark(
        grammar,
        parser="lalr",
        lexer="contextual",
        propagate_positions=True,
        maybe_placeholders=False,
    )


def suggest(word: str, choices: list[str] | tuple[str, ...]) -> str | None:
    found = difflib.get_close_matches(word.lower(), [c.lower() for c in choices], n=1, cutoff=0.7)
    return found[0] if found else None


def _span(meta: Any) -> ast.Span:
    if getattr(meta, "empty", True):
        return ast.NO_SPAN
    return ast.Span(meta.line, meta.column, getattr(meta, "end_column", None))


def _tok_span(tok: Token) -> ast.Span:
    return ast.Span(tok.line or 0, tok.column or 0, tok.end_column)


def _num(text: str) -> float:
    value = float(text)
    return int(value) if value.is_integer() else value


class _ToAst(Transformer[Token, Any]):
    """Lark tree -> ast dataclasses. Methods are named after grammar rules."""

    def __default_token__(self, token: Token) -> Token:
        return token

    def _meta(self, tree: Tree[Token]) -> ast.Span:
        return _span(tree.meta)

    def start(self, items: list[Any]) -> tuple[Any, ...]:
        return tuple(items)

    def session(self, items: list[Token]) -> ast.Session:
        return ast.Session(items[0][1:-1], _tok_span(items[0]))

    def tempo(self, items: list[Token]) -> ast.Tempo:
        return ast.Tempo(_num(items[0]), _tok_span(items[0]))

    def key(self, items: list[Token]) -> ast.Key:
        mode = str(items[1]).lower() if len(items) > 1 else "major"
        return ast.Key(str(items[0]), mode, _tok_span(items[0]))

    def swing(self, items: list[Token]) -> ast.Swing:
        return ast.Swing(_num(items[0]), _tok_span(items[0]))

    def color(self, items: list[Token]) -> tuple[str, str, ast.Span]:
        return ("color", str(items[0]), _tok_span(items[0]))

    def route(self, items: list[Token]) -> tuple[str, tuple[int, int], ast.Span]:
        lo = int(items[0])
        hi = int(items[1]) if len(items) > 1 else lo
        return ("route", (lo, hi), _tok_span(items[0]))

    def track(self, items: list[Any]) -> ast.Track:
        name: Token = items[0]
        color = route = None
        color_span = route_span = ast.NO_SPAN
        for kind, value, span in items[1:]:
            if kind == "color":
                color, color_span = value, span
            else:
                route, route_span = value, span
        return ast.Track(str(name), color, color_span, route, route_span, _tok_span(name))

    def section(self, items: list[Token]) -> ast.Section:
        return ast.Section(str(items[0]), int(items[1]), _tok_span(items[0]))

    def sections(self, items: list[ast.Section]) -> ast.Sections:
        return ast.Sections(tuple(items), items[0].span)

    def gain(self, items: list[Token]) -> ast.MixSetting:
        return ast.MixSetting("gain", float(str(items[0])[:-2]), _tok_span(items[0]))

    def pan(self, items: list[Token]) -> ast.MixSetting:
        tok = items[0]
        value: str | float = str(tok).lower() if tok.type == "PAN_WORD" else float(tok)
        return ast.MixSetting("pan", value, _tok_span(tok))

    def mono(self, items: list[Token]) -> ast.MixSetting:
        return ast.MixSetting("mono")

    def mute(self, items: list[Token]) -> ast.MixSetting:
        return ast.MixSetting("mute")

    def solo(self, items: list[Token]) -> ast.MixSetting:
        return ast.MixSetting("solo")

    def mix_item(self, items: list[Any]) -> ast.MixItem:
        return ast.MixItem(str(items[0]), tuple(items[1:]), _tok_span(items[0]))

    def mix(self, items: list[ast.MixItem]) -> ast.Mix:
        return ast.Mix(tuple(items), items[0].span)

    def part(self, items: list[Any]) -> ast.Part:
        return ast.Part(str(items[0]), tuple(items[1:]), _tok_span(items[0]))

    def _clause(
        self, kind: str, items: list[Token], convert: Callable[[Token], str | int] = str
    ) -> ast.Clause:
        return ast.Clause(kind, convert(items[0]), _tok_span(items[0]))

    def use(self, items: list[Token]) -> ast.Clause:
        return self._clause("use", items, lambda t: str(t)[1:-1])

    def pattern(self, items: list[Token]) -> ast.Clause:
        return self._clause("pattern", items, lambda t: str(t)[1:-1])

    def bars(self, items: list[Token]) -> ast.Clause:
        return self._clause("bars", items, int)

    def octave(self, items: list[Token]) -> ast.Clause:
        return self._clause("octave", items, int)

    def rhythm(self, items: list[Token]) -> ast.Clause:
        return self._clause("rhythm", items, lambda t: str(t).lower())

    def voicing(self, items: list[Token]) -> ast.Clause:
        return self._clause("voicing", items, lambda t: str(t).lower())

    def density(self, items: list[Token]) -> ast.Clause:
        return self._clause("density", items, lambda t: str(t).lower())

    def follow(self, items: list[Token]) -> ast.Clause:
        return self._clause("follow", items)

    def motif(self, items: list[Token]) -> ast.Clause:
        return self._clause("motif", items)

    def prog(self, items: list[Token]) -> ast.Clause:
        return ast.Clause("prog", tuple(str(t) for t in items), _tok_span(items[0]))

    def range(self, items: list[Token]) -> ast.Clause:
        return ast.Clause("range", (str(items[0]), str(items[1])), _tok_span(items[0]))


def parse(text: str, path: str | None = None) -> ast.Script:
    """Parse a script. Raises ``DslError`` with a caret position and a suggestion."""
    source = text if text.endswith("\n") else text + "\n"
    try:
        tree: Tree[Token] = _parser().parse(source)  # pyright: ignore[reportUnknownMemberType]
    except UnexpectedInput as e:
        raise _friendly(e, source, path) from None
    statements = _ToAst().transform(tree)
    return ast.Script(tuple(statements), path)


def _friendly(e: UnexpectedInput, source: str, path: str | None) -> DslError:
    lines = source.splitlines()
    line = e.line if e.line > 0 else len(lines)
    column = e.column if e.column > 0 else 1
    src = lines[line - 1] if 0 < line <= len(lines) else ""
    expected: set[str] = set()
    word = ""
    token: Token | None = getattr(e, "token", None)
    if isinstance(e, LarkUnexpectedToken):
        expected = set(e.expected)
        word = str(token)
    elif isinstance(e, UnexpectedCharacters):
        expected = set(e.allowed or ())
        rest = src[column - 1 :]
        word = rest.split()[0] if rest.split() else rest[:1]
    keywords = sorted(t.lower() for t in expected if t.lower() in KEYWORDS)
    others = sorted(
        {_TERMINAL_TEXT.get(t, t.lower()) for t in expected if t.lower() not in KEYWORDS}
    )
    hint = None
    guess = suggest(word, keywords or KEYWORDS) if word.strip() else None
    if guess and guess != word.lower():
        hint = f"Did you mean `{guess}`?"
    elif keywords:
        hint = "Expected " + ", ".join(f"`{k}`" for k in keywords[:8]) + "."
    elif others:
        hint = "Expected " + " or ".join(others[:3]) + "."
    shown = word.strip() or "end of line"
    if word in ("\n", "") or (token is not None and token.type == "$END"):
        shown = "end of line"
    return DslError(
        f"unexpected {shown!r}" if shown != "end of line" else "unexpected end of line",
        line,
        column,
        hint,
        src,
        path,
        width=max(len(word.strip()), 1),
    )
