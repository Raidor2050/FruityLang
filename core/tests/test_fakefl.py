"""FakeFL must behave like FL where it matters: same constants, same gaps."""

from __future__ import annotations

import ast
import importlib
import importlib.util
from pathlib import Path

from fruitylang.bridge import wire
from fruitylang.bridge.fakefl import MIDI_CONSTANTS, FakeFL, wait_until
from fruitylang.fl_files import DEVICE_SCRIPT, hardware_dir


def test_midi_constants_match_stubs() -> None:
    midi = importlib.import_module("midi")
    for name, value in MIDI_CONSTANTS.items():
        if name.startswith("REC_Plug_"):  # FL's own midi.py has them, the stubs don't
            assert value & 0xFFFFFF00 == 0x20001F00
        else:
            assert getattr(midi, name) == value, name


def test_fake_modules_only_offer_real_functions() -> None:
    """Every fake API function must exist in the stubs (so FakeFL can't hide a gap)."""
    fl = FakeFL()
    for name, module in fl._build_modules().items():  # pyright: ignore[reportPrivateUsage]
        if name == "midi":
            continue
        stub = importlib.import_module(name)
        for attr, value in vars(module).items():
            if callable(value) and not attr.startswith("__"):
                assert hasattr(stub, attr), f"{name}.{attr} isn't in the FL API"


def test_tempo_setter_gap_is_reproduced() -> None:
    fl = FakeFL()
    mods = fl._build_modules()  # pyright: ignore[reportPrivateUsage]
    for name in ("setCurrentTempo", "setTempo"):
        assert not hasattr(mods["mixer"], name)
        assert not hasattr(mods["transport"], name)


def test_device_callbacks_match_stub_signatures() -> None:
    stub_cb = (
        Path(next(iter(importlib.util.find_spec("build_lib").submodule_search_locations)))  # type: ignore[union-attr]
        / "midi_controller_scripting"
        / "callbacks"
        / "__init__.py"
    )
    stub_args = {
        n.name: len(n.args.args)
        for n in ast.parse(stub_cb.read_text(encoding="utf-8")).body
        if isinstance(n, ast.FunctionDef)
    }
    script = ast.parse((hardware_dir() / DEVICE_SCRIPT).read_text(encoding="utf-8"))
    callbacks = [
        n for n in script.body if isinstance(n, ast.FunctionDef) and n.name.startswith("On")
    ]
    assert {c.name for c in callbacks} >= {"OnInit", "OnSysEx", "OnIdle", "OnRefresh"}
    for fn in callbacks:
        assert fn.name in stub_args, f"{fn.name} isn't an FL callback"
        required = len(fn.args.args) - len(fn.args.defaults)
        assert required <= stub_args[fn.name] <= len(fn.args.args), fn.name


def test_ignores_other_controllers_sysex(fake: FakeFL) -> None:
    fake.start()
    universal_inquiry = bytes([0xF0, 0x7E, 0x7F, 0x06, 0x01, 0xF7])
    fake.receive(universal_inquiry)
    assert wait_until(lambda: universal_inquiry in fake.unhandled)


def test_ready_event_on_init(fake: FakeFL) -> None:
    fake.start()
    r = wire.Reassembler()
    events = [r.feed(f) for f in fake.sent]
    assert any(e and e[1] == wire.T_EVENT and e[3]["event"] == "ready" for e in events)  # type: ignore[index]


def test_script_loads_without_json_module() -> None:
    fl = FakeFL(has_json=False)
    fl.start()
    try:
        wire_mod = fl.script.wire
        assert wire_mod._json is None
        assert wire_mod.loads(wire_mod.dumps({"a": [1, 2.5, "x"]})) == {"a": [1, 2.5, "x"]}
    finally:
        fl.stop()


def test_missing_wire_module_shows_hint() -> None:
    fl = FakeFL(missing_wire=True)
    fl.start()
    try:
        assert fl.project.hint.startswith("FruityLang: fruity_wire.py is missing")
        fl.receive(wire.encode(wire.T_PING, 1)[0])
        assert wait_until(lambda: len(fl.unhandled) == 1)  # script stays inert
        assert fl.sent == []
    finally:
        fl.stop()
