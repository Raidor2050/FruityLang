"""Plain-ANSI output with the Pulp tokens, for the fast path (no Rich).

Truecolor when the terminal says so (COLORTERM, Windows Terminal), the
basic 16 colours otherwise, and none when NO_COLOR is set or output is piped.
"""

from __future__ import annotations

import os
import sys
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import TextIO

from fruitylang.cli.tokens import GLYPH, TOKENS, safe

STYLES = {
    "text": "text-1",
    "muted": "text-2",
    "faint": "text-3",
    "accent": "juice",
    "live": "live",
    "ok": "live",
    "rec": "rec",
    "fail": "rec",
    "warn": "warn",
}
BASIC = {"text-1": 97, "text-2": 37, "text-3": 90, "juice": 33, "live": 92, "rec": 91, "warn": 93}


def _enable_windows_vt(stream: TextIO) -> bool:
    if os.name != "nt":
        return True
    if any(v in os.environ for v in ("WT_SESSION", "TERM_PROGRAM", "ConEmuANSI", "ANSICON")):
        return True  # Windows Terminal, VS Code etc. already speak ANSI; skip ctypes (~16 ms)
    try:
        import ctypes

        kernel32 = ctypes.windll.kernel32  # type: ignore[attr-defined]
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_uint32()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


class Out:
    def __init__(self, stream: TextIO | None = None, *, color: bool | None = None) -> None:
        self.stream = stream or sys.stdout
        if color is None:
            color = (
                "NO_COLOR" not in os.environ
                and os.environ.get("TERM") != "dumb"
                and hasattr(self.stream, "isatty")
                and self.stream.isatty()
                and _enable_windows_vt(self.stream)
            )
        self.color = color
        self.truecolor = bool(
            os.environ.get("COLORTERM") in ("truecolor", "24bit") or os.environ.get("WT_SESSION")
        )

    def paint(self, text: str, style: str) -> str:
        if not self.color or style not in STYLES:
            return text
        token = TOKENS[STYLES[style]]
        if self.truecolor:
            r, g, b = int(token[1:3], 16), int(token[3:5], 16), int(token[5:7], 16)
            code = f"38;2;{r};{g};{b}"
        else:
            code = str(BASIC[STYLES[style]])
        return f"\x1b[{code}m{text}\x1b[0m"

    def line(self, *parts: tuple[str, str] | str) -> None:
        out: list[str] = []
        for p in parts:
            out.append(self.paint(safe(p[0]), p[1]) if isinstance(p, tuple) else safe(p))
        self._write("".join(out))

    def _write(self, text: str) -> None:
        try:
            self.stream.write(text + "\n")
        except UnicodeEncodeError:
            self.stream.write(text.encode("ascii", "replace").decode("ascii") + "\n")
        self.stream.flush()

    def result(self, kind: str, message: str) -> None:
        style = {"ok": "ok", "warn": "warn", "fail": "fail", "skip": "faint"}[kind]
        self.line((GLYPH[kind] + " ", style), (message, "text"))

    def hint(self, message: str) -> None:
        self.line("  ", (GLYPH["hint"] + " ", "accent"), (message, "muted"))

    def plain(self, message: str, style: str = "text") -> None:
        self.line((message, style))
