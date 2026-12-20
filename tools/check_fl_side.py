"""Lint the code that runs inside FL Studio (everything under ``fl/``).

FL embeds a stripped-down Python (about 3.9) and we can't count on every
stdlib module being there. This check enforces:

1. The file parses as Python 3.9 grammar (no ``match``, no ``X | Y`` in
   runtime positions that would need newer syntax, and so on).
2. Imports come only from FL's own modules, sibling files, or a tiny stdlib allowlist.
   Modules that may be missing (``json``) must be imported inside
   ``try/except ImportError`` so the vendored fallback can take over.
3. No ``eval``/``exec``/``compile``/``__import__``: the bridge only runs
   whitelisted handlers.

Usage: ``python tools/check_fl_side.py [paths...]`` (defaults to ``fl/`` plus the
shared ``core/fruitylang/bridge/wire.py``).
Exit code 1 on any problem.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

FL_MODULES = frozenset(
    {
        "arrangement",
        "channels",
        "device",
        "enveditor",
        "flpianoroll",
        "general",
        "midi",
        "mixer",
        "patterns",
        "playlist",
        "plugins",
        "transport",
        "ui",
        "utils",
    }
)
STDLIB_ALWAYS = frozenset({"math", "sys", "time"})  # FL 21 has no __future__ (seen in real FL)
# must sit inside try/except ImportError. FL 21.2 has the last three built in, but not json
STDLIB_GUARDED = frozenset({"json", "_json", "mmap", "binascii"})
FORBIDDEN_CALLS = frozenset({"eval", "exec", "compile", "__import__"})
SUFFIXES = (".py", ".pyscript")


def _guarded_by_import_error(handlers: list[ast.ExceptHandler]) -> bool:
    for h in handlers:
        names = h.type.elts if isinstance(h.type, ast.Tuple) else [h.type]
        if any(isinstance(n, ast.Name) and n.id in {"ImportError", "Exception"} for n in names):
            return True
    return False


class _Checker(ast.NodeVisitor):
    def __init__(self, path: Path) -> None:
        self.path = path
        # FL puts a script's own folder on the import path, so siblings are fine.
        self.siblings = {f.stem for f in path.parent.glob("*.py") if f != path}
        self.problems: list[str] = []
        self._guard_depth = 0

    def _report(self, node: ast.AST, msg: str) -> None:
        self.problems.append(f"{self.path}:{getattr(node, 'lineno', 0)}: {msg}")

    def visit_Try(self, node: ast.Try) -> None:
        guarded = _guarded_by_import_error(node.handlers)
        self._guard_depth += guarded
        for stmt in node.body:
            self.visit(stmt)
        self._guard_depth -= guarded
        for part in (*node.handlers, *node.orelse, *node.finalbody):
            self.visit(part)

    def _check_module(self, node: ast.AST, name: str) -> None:
        top = name.split(".")[0]
        if top in FL_MODULES or top in STDLIB_ALWAYS or top in self.siblings:
            return
        if top in STDLIB_GUARDED:
            if not self._guard_depth:
                self._report(node, f"import {top!r} only inside try/except ImportError")
            return
        self._report(node, f"import {name!r} is not allowed in FL-side code")

    def visit_Import(self, node: ast.Import) -> None:
        for alias in node.names:
            self._check_module(node, alias.name)

    def visit_ImportFrom(self, node: ast.ImportFrom) -> None:
        if node.level:  # relative imports: FL doesn't load scripts as packages
            self._report(node, "relative imports are not allowed in FL-side code")
        elif node.module:
            self._check_module(node, node.module)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
        # FL's Python has no __future__, so annotations run at def time: `X | Y` (3.10+)
        # raises there. Quote such annotations.
        args = node.args
        for a in (*args.posonlyargs, *args.args, *args.kwonlyargs, args.vararg, args.kwarg):
            if a is not None:
                self._check_annotation(a.annotation)
        self._check_annotation(node.returns)
        self.generic_visit(node)

    def _check_annotation(self, ann: ast.expr | None) -> None:
        if ann is not None and any(
            isinstance(n, ast.BinOp) and isinstance(n.op, ast.BitOr) for n in ast.walk(ann)
        ):
            self._report(ann, "`X | Y` annotations fail on FL's Python 3.9; quote them")

    def visit_Call(self, node: ast.Call) -> None:
        if isinstance(node.func, ast.Name) and node.func.id in FORBIDDEN_CALLS:
            self._report(node, f"{node.func.id}() is forbidden in FL-side code")
        self.generic_visit(node)


def check_file(path: Path) -> list[str]:
    source = path.read_text(encoding="utf-8")
    try:
        tree = ast.parse(source, filename=str(path), feature_version=(3, 9))
    except SyntaxError as e:
        return [f"{path}:{e.lineno}: not valid Python 3.9: {e.msg}"]
    checker = _Checker(path)
    checker.visit(tree)
    return checker.problems


def iter_files(paths: list[Path]) -> list[Path]:
    files: list[Path] = []
    for p in paths:
        if p.is_dir():
            files += sorted(f for f in p.rglob("*") if f.suffix in SUFFIXES)
        elif p.suffix in SUFFIXES:
            files.append(p)
    return files


def main(argv: list[str]) -> int:
    root = Path(__file__).resolve().parents[1]
    defaults = [root / "fl", root / "core" / "fruitylang" / "bridge" / "wire.py"]
    files = iter_files([Path(a) for a in argv] or defaults)
    problems = [msg for f in files for msg in check_file(f)]
    for msg in problems:
        print(msg)
    print(f"checked {len(files)} FL-side file(s): {len(problems)} problem(s)")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
