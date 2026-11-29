"""`fruity fmt`: print a script back in the canonical layout.

Keywords lower-case, one blank line between groups (header, tracks, parts,
arrangement), and columns aligned within the track and part groups.
Comments (`// ...`) are kept, full-line or trailing.
"""

from __future__ import annotations

from fruitylang.dsl import ast
from fruitylang.dsl.parser import parse


def _num(value: float) -> str:
    return f"{value:g}"


def _group(s: ast.Statement) -> str:
    match s:
        case ast.Session() | ast.Tempo() | ast.Key() | ast.Swing():
            return "header"
        case ast.Track():
            return "tracks"
        case ast.Part():
            return "parts"
        case _:
            return "arrange"


def _setting(s: ast.MixSetting) -> str:
    match s.kind:
        case "gain":
            return f"{float(s.value):+g}dB".replace("+0dB", "0dB")  # type: ignore[arg-type]
        case "pan":
            return f"pan {s.value if isinstance(s.value, str) else _num(float(s.value or 0))}"
        case _:
            return s.kind


def _clause(c: ast.Clause) -> str:
    match c.kind:
        case "use" | "pattern":
            return f'{c.kind} "{c.value}"'
        case "prog":
            return "prog " + " ".join(c.value)  # type: ignore[arg-type]
        case "motif":
            return f"motif from {c.value}"
        case "range":
            lo, hi = c.value  # type: ignore[misc]
            return f"range {lo}..{hi}"
        case _:
            return f"{c.kind} {c.value}"


def _comments(source: str) -> tuple[dict[int, list[str]], dict[int, str]]:
    """Full-line comments (keyed by the line they sit above) and trailing ones."""
    above: dict[int, list[str]] = {}
    trailing: dict[int, str] = {}
    pending: list[str] = []
    for n, raw in enumerate(source.splitlines(), 1):
        line = raw.strip()
        if line.startswith("//"):
            pending.append(line)
            continue
        if not line:
            continue
        cut = _comment_start(raw)
        if cut is not None:
            trailing[n] = raw[cut:].strip()
        if pending:
            above[n] = pending
            pending = []
    if pending:
        above[10**9] = pending  # comments at the end of the file
    return above, trailing


def _comment_start(line: str) -> int | None:
    in_string = False
    for i, ch in enumerate(line):
        if ch == '"':
            in_string = not in_string
        elif not in_string and line.startswith("//", i):
            return i
    return None


def format_script(script: ast.Script, source: str = "") -> str:
    above, trailing = _comments(source)
    stmts = list(script.statements)
    track_w = max((len(s.name) for s in stmts if isinstance(s, ast.Track)), default=0)
    color_w = max((len(s.color) for s in stmts if isinstance(s, ast.Track) and s.color), default=0)
    part_w = max((len(s.track) for s in stmts if isinstance(s, ast.Part)), default=0)
    head_w = max(part_w, len("mix"))

    out: list[str] = []
    last_group: str | None = None
    for s in stmts:
        group = _group(s)
        if last_group is not None and group != last_group:
            out.append("")
        last_group = group
        line_no = _line_of(s)
        out.extend(above.pop(line_no, []))
        text = _statement(s, track_w, color_w, head_w)
        if line_no in trailing:
            text = f"{text}  {trailing[line_no]}"
        out.append(text)
    for rest in above.values():
        out.extend(rest)
    return "\n".join(out).rstrip() + "\n"


def _line_of(s: ast.Statement) -> int:
    match s:
        case ast.Track():
            return s.span.line
        case ast.Sections() | ast.Mix():
            return s.span.line
        case _:
            return s.span.line


def _statement(s: ast.Statement, track_w: int, color_w: int, head_w: int) -> str:
    match s:
        case ast.Session():
            return f'session "{s.name}"'
        case ast.Tempo():
            return f"tempo {_num(s.bpm)}"
        case ast.Key():
            return f"key {s.tonic[0].upper()}{s.tonic[1:]} {s.mode}"
        case ast.Swing():
            return f"swing {_num(s.percent)}%"
        case ast.Track():
            parts = [f"track {s.name.ljust(track_w)}"]
            if s.color:
                parts.append(f"color {s.color.ljust(color_w)}")
            elif color_w and s.route:
                parts.append(" " * (len("color ") + color_w))
            if s.route:
                lo, hi = s.route
                parts.append(f"-> mixer {lo}" + (f"..{hi}" if hi != lo else ""))
            return "  ".join(parts).rstrip()
        case ast.Part():
            return "  ".join([s.track.ljust(head_w), *(_clause(c) for c in s.clauses)])
        case ast.Sections():
            return "sections " + " | ".join(f"{i.name} {i.bars}" for i in s.items)
        case ast.Mix():
            items = ", ".join(" ".join([i.track, *map(_setting, i.settings)]) for i in s.items)
            return f"{'mix'.ljust(head_w)}  {items}"
    raise AssertionError(s)


def fmt(source: str, path: str | None = None) -> str:
    return format_script(parse(source, path), source)
