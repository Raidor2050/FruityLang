"""Text for the terminal: status header, result lines, errors with one fix."""

from __future__ import annotations

from typing import Any

from rich.text import Text

from fruitylang.cli.theme import GLYPH, safe


def bar_beat(ticks: int, ppq: int, beats_per_bar: int = 4) -> str:
    """Absolute ticks -> "17.2" (bar.beat, both 1-based). Assumes 4/4 until M2 knows the meter."""
    ppq = max(ppq, 1)
    beats = ticks // ppq
    return f"{beats // beats_per_bar + 1}.{beats % beats_per_bar + 1}"


def fmt_bpm(bpm: float) -> str:
    return f"{bpm:.0f}" if abs(bpm - round(bpm)) < 0.0005 else f"{bpm:.3f}".rstrip("0")


def status_line(
    *, link: str, api: int | None, state: dict[str, Any] | None, fake: bool = False
) -> Text:
    """`● linked · API 33 · 140 BPM · bar 17.2 · playing`."""
    recording = bool(state and state.get("recording"))
    dot_style = "rec" if recording else ("live" if link == "linked" else "faint")
    t = Text()
    t.append(GLYPH["dot"] + " ", style=dot_style)
    t.append(link + (" (FakeFL)" if fake else ""), style="text")
    parts: list[str] = []
    if api is not None:
        parts.append(f"API {api}")
    if state:
        parts.append(f"{fmt_bpm(float(state.get('tempo', 0)))} BPM")
        parts.append(f"bar {bar_beat(int(state.get('ticks', 0)), int(state.get('ppq', 96)))}")
        if recording:
            parts.append("recording")
        elif state.get("playing"):
            parts.append("playing")
        else:
            parts.append("stopped")
    for part in parts:
        t.append(f" {GLYPH['sep']} ", style="faint")
        t.append(part, style="num")
    return t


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
