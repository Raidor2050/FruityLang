"""Pulp design tokens for the terminal (mirrors app/src/lib/design/tokens.css).

Rich handles the fallbacks: truecolor where the terminal supports it, the
nearest 256/16 colour otherwise, and no colour at all when ``NO_COLOR`` is set.
"""

from __future__ import annotations

from rich.theme import Theme

TOKENS: dict[str, str] = {
    "bg": "#0E0F12",
    "surface-1": "#15171C",
    "text-1": "#EDEEF0",
    "text-2": "#A1A6B0",
    "text-3": "#6B717C",
    "juice": "#FF8A3D",
    "live": "#B6F36A",
    "rec": "#FF4D5E",
    "warn": "#FFC857",
    "role-drums": "#FF9F43",
    "role-bass": "#C86BFA",
    "role-chords": "#6B8CFF",
    "role-lead": "#9BE15D",
    "role-fx": "#4FD1C5",
    "role-vocal": "#FFB4A2",
}

THEME = Theme(
    {
        "text": TOKENS["text-1"],
        "muted": TOKENS["text-2"],
        "faint": TOKENS["text-3"],
        "accent": TOKENS["juice"],
        "live": TOKENS["live"],
        "rec": TOKENS["rec"],
        "warn": TOKENS["warn"],
        "ok": TOKENS["live"],
        "fail": TOKENS["rec"],
        "num": TOKENS["text-1"],
    }
)

UNICODE_GLYPHS = {
    "ok": "✓",
    "warn": "⚠",
    "fail": "✗",
    "skip": "·",
    "dot": "●",
    "hint": "→",
    "sep": "·",
}
ASCII_GLYPHS = {
    "ok": "+",
    "warn": "!",
    "fail": "x",
    "skip": "-",
    "dot": "*",
    "hint": "->",
    "sep": "|",
}

GLYPH: dict[str, str] = dict(UNICODE_GLYPHS)


def can_encode(encoding: str | None, text: str) -> bool:
    try:
        text.encode(encoding or "ascii")
    except (UnicodeEncodeError, LookupError):
        return False
    return True


def choose_glyphs(encoding: str | None) -> None:
    """Fall back to ASCII on terminals that can't show the symbols (e.g. cp1252 consoles)."""
    chosen = (
        UNICODE_GLYPHS if can_encode(encoding, "".join(UNICODE_GLYPHS.values())) else ASCII_GLYPHS
    )
    GLYPH.clear()
    GLYPH.update(chosen)
    ASCII_MODE[0] = chosen is ASCII_GLYPHS


ASCII_MODE = [False]
_ASCII_TEXT = str.maketrans(
    {"·": "|", "≤": "<=", "≥": ">=", "→": "->", "—": "-", "–": "-", "▸": ">"}  # noqa: RUF001
)


def safe(text: str) -> str:
    """Make message text printable in ASCII mode (unknown symbols become '?')."""
    if not ASCII_MODE[0]:
        return text
    return text.translate(_ASCII_TEXT).encode("ascii", "replace").decode("ascii")
