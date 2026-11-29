from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

REPO = Path(__file__).resolve().parents[2]


def _load_checker() -> ModuleType:
    spec = importlib.util.spec_from_file_location(
        "check_fl_side", REPO / "tools" / "check_fl_side.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules["check_fl_side"] = mod
    spec.loader.exec_module(mod)
    return mod


checker = _load_checker()


def _problems(tmp_path: Path, source: str) -> list[str]:
    f = tmp_path / "device_test.py"
    f.write_text(source, encoding="utf-8")
    return checker.check_file(f)


def test_clean_script_passes(tmp_path: Path) -> None:
    src = (
        "# name=FruityLang\nimport device\nimport midi\nimport time\n"
        "try:\n    import json\nexcept ImportError:\n    json = None\n"
        "def OnSysEx(event):\n    device.midiOutSysex(bytes([0xF0, 0xF7]))\n"
    )
    assert _problems(tmp_path, src) == []


def test_rejects_newer_syntax(tmp_path: Path) -> None:
    src = "def f(x):\n    match x:\n        case 1:\n            return 1\n"
    assert "not valid Python 3.9" in _problems(tmp_path, src)[0]


def test_rejects_third_party_and_unguarded_json(tmp_path: Path) -> None:
    probs = _problems(tmp_path, "import rtmidi\nimport json\nfrom os import path\n")
    assert len(probs) == 3
    assert "rtmidi" in probs[0] and "try/except" in probs[1] and "os" in probs[2]


def test_rejects_eval_exec(tmp_path: Path) -> None:
    probs = _problems(tmp_path, "exec('x=1')\neval('1')\n")
    assert len(probs) == 2


def test_repo_fl_dir_is_clean() -> None:
    assert checker.main([str(REPO / "fl")]) == 0
