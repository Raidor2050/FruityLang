"""Rich text for the slow path (doctor, setup): result lines and hints.

The fast path has its own plain-ANSI versions in ``cli/ansi.py``.
"""

from __future__ import annotations

from rich.text import Text

from fruitylang.cli.theme import GLYPH, safe


def result(kind: str, message: str) -> Text:
    style = {"ok": "ok", "warn": "warn", "fail": "fail", "skip": "faint"}[kind]
    t = Text()
    t.append(GLYPH[kind] + " ", style=style)
    t.append(safe(message), style="text")
    return t


def hint(message: str) -> Text:
    t = Text("  ")
    t.append(GLYPH["hint"] + " ", style="accent")
    t.append(safe(message), style="muted")
    return t
