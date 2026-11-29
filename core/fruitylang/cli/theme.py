"""Pulp tokens as a Rich theme for the slow-path CLI (doctor, setup, help).

Rich handles the fallbacks: truecolor where the terminal supports it, the
nearest 256/16 colour otherwise, and no colour at all when ``NO_COLOR`` is set.
The tokens and glyphs themselves live in ``tokens.py`` (stdlib only).
"""

from __future__ import annotations

from rich.theme import Theme

from fruitylang.cli.tokens import (
    ASCII_GLYPHS as ASCII_GLYPHS,
)
from fruitylang.cli.tokens import (
    ASCII_MODE as ASCII_MODE,
)
from fruitylang.cli.tokens import (
    GLYPH as GLYPH,
)
from fruitylang.cli.tokens import (
    TOKENS as TOKENS,
)
from fruitylang.cli.tokens import (
    UNICODE_GLYPHS as UNICODE_GLYPHS,
)
from fruitylang.cli.tokens import (
    choose_glyphs as choose_glyphs,
)
from fruitylang.cli.tokens import (
    safe as safe,
)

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
