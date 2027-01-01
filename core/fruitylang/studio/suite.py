"""FruityLang's own plugins: The LangLibrary, one synth per genre, and the effects.

They live in one DLL (plugins/src). FruityLang plays them with it directly, so they sound without
FL Studio, and puts a copy of it for each plugin where FL can load it: the same sounds and knobs
on both sides. A channel remembers a preset file (its `sound`) and the knobs moved since.
"""

from __future__ import annotations

import contextlib
import ctypes
import hashlib
import json
import logging
import re
import struct
import sys
import threading
import uuid
from functools import cache
from pathlib import Path
from typing import Any

from fruitylang.flp import events as E
from fruitylang.paths import fruity_home

log = logging.getLogger("fruitylang.suite")

NAME = "FruityLangSound" + {"win32": ".dll", "darwin": ".dylib"}.get(sys.platform, ".so")
MARK = b"LANGPICK:"
MAKER = "FruityLang"
INSTRUMENT, EFFECT = 8, 7  # what FL's wrapper calls a VST3 of each kind

Knobs = dict[str, float]


def dll_path() -> Path | None:
    here = Path(__file__).parent / "sound" / NAME
    made = Path(__file__).resolve().parents[3] / "build" / "plugins" / NAME
    return next((p for p in (here, made) if p.is_file()), None)


class TrackIn(ctypes.Structure):
    _fields_ = [
        ("play", ctypes.c_void_p), ("wave", ctypes.c_void_p), ("vol", ctypes.c_float),
        ("pan", ctypes.c_float), ("bus", ctypes.c_int), ("cut", ctypes.c_int),
        ("mute", ctypes.c_int), ("holds", ctypes.c_int),
    ]  # fmt: skip


class BusIn(ctypes.Structure):
    _fields_ = [
        ("fx", ctypes.POINTER(ctypes.c_void_p)), ("mix", ctypes.POINTER(ctypes.c_float)),
        ("many", ctypes.c_int), ("vol", ctypes.c_float), ("pan", ctypes.c_float),
        ("mute", ctypes.c_int),
    ]  # fmt: skip


class CurveIn(ctypes.Structure):
    """Automation: what moves (host.cpp `Curve`), where it rests, and (beat, value) pairs."""

    _fields_ = [
        ("kind", ctypes.c_int), ("index", ctypes.c_int), ("slot", ctypes.c_int),
        ("what", ctypes.c_void_p), ("rest", ctypes.c_float), ("many", ctypes.c_int),
        ("points", ctypes.POINTER(ctypes.c_double)),
    ]  # fmt: skip


@cache
def dll() -> Any:
    """The DLL, or None where there isn't one (not Windows, or it hasn't been built)."""
    path = dll_path()
    if path is None:
        return None
    try:
        d = ctypes.CDLL(str(path))
    except OSError as e:
        log.warning("the plugins don't load: %s", e)
        return None
    ptr, i, f, dbl = ctypes.c_void_p, ctypes.c_int, ctypes.c_float, ctypes.c_double
    floats = ctypes.POINTER(f)
    shapes: dict[str, tuple[Any, list[Any]]] = {
        "describe": (ctypes.c_char_p, []), "new": (ptr, [i, dbl]), "free": (None, [ptr]),
        "turn": (None, [ptr, i, f]), "knob": (f, [ptr, i]), "preset": (None, [ptr, i]),
        "run": (None, [ptr, floats, floats, i, dbl, dbl, i]),
        "note": (None, [ptr, i, f]), "hush": (None, [ptr]),
        "scope": (i, [ptr, floats, i, floats]), "live": (None, [ptr, ptr]),
        "works": (i, []), "loud": (None, [f]), "phrase": (None, [floats, i, dbl, dbl, i]),
        "wave": (ptr, [floats, floats, i, dbl]), "wave_free": (None, [ptr]),
        "rack": (None, [ctypes.POINTER(TrackIn), i, ctypes.POINTER(BusIn), i]),
        "song": (None, [ctypes.POINTER(dbl), i, dbl, dbl, dbl, i]), "play": (None, [dbl, i]),
        "now": (dbl, [floats, i, floats, i]), "hit": (None, [i, i, f]),
        "render": (None, [floats, floats, i]), "rate": (None, [dbl]),
        "scene": (ctypes.c_void_p, [ctypes.POINTER(ctypes.c_size_t)]),
        "curves": (None, [ctypes.POINTER(CurveIn), i]),
        "cut": (None, []), "measure": (None, [floats, floats, i, dbl, floats]),
        "finish": (None, [floats, floats, i, dbl, f, f, floats]),
        "stands": (ctypes.c_char_p, []), "stand": (ptr, [dbl]),
        "speakers": (i, [ctypes.c_char_p, i]), "speaker": (None, [ctypes.c_wchar_p]),
        "health": (None, [floats]), "metro": (None, [i]), "click": (None, [f]),
        "crew": (None, [i]), "lag": (i, []),
        "midi": (i, [i, ctypes.c_char_p, i]), "midi_to": (None, [i, i]),
        "midi_take": (i, [ctypes.POINTER(dbl), i]), "midi_decks": (i, [i]),
        "midi_send": (i, [i, ctypes.c_char_p, i]),
        "midi_own": (None, [i, i, ctypes.POINTER(i), i]), "level": (None, [i, i, i, f]),
        "tap": (ptr, [i, i]), "tap_state": (i, [ptr]), "tap_read": (i, [ptr, ptr, i]),
        "tap_close": (None, [ptr]), "tap_list": (i, [ctypes.c_char_p, i]),
        "tap_volume": (f, [i, f]),
        "mics": (i, [ctypes.c_char_p, i]), "mic": (None, [i, ctypes.c_wchar_p]),
        "mic_gain": (None, [f]), "mic_state": (None, [floats]),
        "mic_fake": (None, [floats, i, dbl]), "mic_trial": (None, [dbl, dbl, dbl, dbl, dbl, i]),
    }  # fmt: skip
    for name, (result, args) in shapes.items():
        fn = getattr(d, f"lang_{name}")
        fn.restype, fn.argtypes = result, args
    return d


def _floats(x: Any) -> Any:
    return x.ctypes.data_as(ctypes.POINTER(ctypes.c_float))


def measure(left: Any, right: Any, rate: float) -> tuple[float, float, float]:
    """How loud a sound is (LUFS, ITU-R BS.1770), its true peak (dBTP) and its range (LU)."""
    import numpy as np

    d, to = dll(), (ctypes.c_float * 4)()
    if d is None:
        return (-70.0, 0.0, 0.0)
    a, b = (np.ascontiguousarray(x, np.float32) for x in (left, right))
    d.lang_measure(_floats(a), _floats(b), len(a), float(rate), to)
    return (to[0], to[1], to[2])


def finish(sound: Any, rate: float, target: float, top: float) -> tuple[Any, list[float]]:
    """A finished song at `target` LUFS with its true peaks under `top` dB, and what it came to:
    loudness, true peak, range and the most it had to be held down."""
    import numpy as np

    d, to = dll(), (ctypes.c_float * 4)()
    a, b = (np.array(sound[:, c], np.float32) for c in (0, 1))
    d.lang_finish(_floats(a), _floats(b), len(a), float(rate), target, top, to)
    return np.stack([a, b], axis=1), list(to)


def _waves() -> dict[str, dict[str, str]]:
    """A small outline of each preset's sound, by plugin id and preset name (tools/draw_waves.py).
    Only for the page's sound picker: without it the page draws a calm one itself."""
    try:
        return json.loads((Path(__file__).parent / "waves.json").read_text("utf-8"))
    except (OSError, ValueError):
        return {}


@cache
def plugins() -> list[dict[str, Any]]:
    d = dll()
    found: list[dict[str, Any]] = (
        json.loads(d.lang_describe().decode("utf-8"))["plugins"] if d else []
    )
    waves = _waves() if found else {}
    return [{**p, "waves": waves.get(p["id"], {})} for p in found]


@cache
def scenes() -> str:
    """The moving pictures, as the page's graphics code (see plugins/src/scenes.txt)."""
    d = dll()
    if d is None:
        return ""
    size = ctypes.c_size_t()
    at = d.lang_scene(ctypes.byref(size))
    return ctypes.string_at(at, size.value).decode("utf-8")


@cache
def stands() -> list[list[Any]]:
    """The knobs of the effect that stands in for FL's own: [id, kind, lo, hi, at first]."""
    d = dll()
    return json.loads(d.lang_stands().decode("utf-8")) if d else []


def by_name(name: str) -> dict[str, Any] | None:
    n = name.casefold()
    return next((p for p in plugins() if n in (p["id"], p["name"].casefold())), None)


# ── files ─────────────────────────────────────────────────────────────────


def folder() -> Path:
    return fruity_home() / "Plugins"


def _safe(name: str) -> str:
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]', "-", name).strip(" .")


def vst_file(p: dict[str, Any]) -> Path:
    return folder() / f"{_safe(p['name'])}.vst3"


def preset_file(p: dict[str, Any], preset: int | None = None) -> Path:
    top = folder() / "Presets" / _safe(p["name"])
    if preset is None:
        return top / f"{_safe(p['name'])}.fst"
    s = p["presets"][preset]
    return top / _safe(s["group"]) / f"{_safe(s['name'])}.fst"


@cache
def _index() -> dict[tuple[str, ...], tuple[int, int]]:
    out: dict[tuple[str, ...], tuple[int, int]] = {}
    for i, p in enumerate(plugins()):
        own = preset_file(p)
        out[tuple(x.casefold() for x in own.parts[-2:])] = (i, 0)
        for n in range(len(p["presets"])):
            path = preset_file(p, n)
            out.setdefault(tuple(x.casefold() for x in path.parts[-3:]), (i, n))
    return out


def what(sound: str | Path) -> tuple[int, int] | None:
    """(plugin, preset) of a sound that is one of ours, wherever its folder is."""
    parts = [x.casefold() for x in re.split(r"[\\/]", str(sound))]
    if not parts[-1].endswith(".fst"):
        return None
    return _index().get(tuple(parts[-3:])) or _index().get(tuple(parts[-2:]))


def class_id(i: int) -> bytes:
    return b"FruityLangVST3\0" + bytes([i + 1])


def state_text(i: int, preset: int, knobs: Knobs) -> str:
    """The same words the plugin saves in a song."""
    p = plugins()[i]
    at = {**{k["id"]: k["def"] for k in p["params"][1:]}, **p["presets"][preset]["v"], **knobs}
    known = [k["id"] for k in p["params"][1:]]
    lines = [f"LANG1 {p['id']}", f"preset={preset}", *(f"{k}={at[k]:.6g}" for k in known)]
    return "\n".join(lines) + "\n"


def read_state(data: bytes) -> tuple[int, int, Knobs] | None:
    """(plugin, preset, knobs moved from it) out of what FL saved."""
    m = re.search(rb"LANG1 (\w+)\npreset=(\d+)\n((?:\w+=[-+.\deE]+\n)*)", data)
    if not m:
        return None
    i = next((n for n, p in enumerate(plugins()) if p["id"] == m[1].decode()), None)
    if i is None:
        return None
    p = plugins()[i]
    preset = min(int(m[2]), len(p["presets"]) - 1)
    base = {**{k["id"]: k["def"] for k in p["params"][1:]}, **p["presets"][preset]["v"]}
    now = {k: float(v) for k, v in (x.split("=") for x in m[3].decode().split())}
    return i, preset, {k: v for k, v in now.items() if k in base and abs(v - base[k]) > 2e-4}


def sound_of(state: list[Any] | tuple[int, int, Knobs]) -> str:
    return str(preset_file(plugins()[state[0]], state[1]))


def _part(kind: int, data: bytes) -> bytes:
    return struct.pack("<IQ", kind, len(data)) + data


LOOSE = (1000, 1001, 1002)  # bend, wheel, pedal: the knobs past a plugin's own (plugin.cpp)


def chunk(i: int, state: str) -> bytes:
    """A VST3's saved state as FL 21.2 saves it (read from a song FL saved): a header, then the
    plugin's state (3), the same for its controller (2), and the numbers of its knobs (4).
    Anything else and FL opens an empty Fruity Wrapper."""
    raw = state.encode()
    return vst3_state(raw, raw, [*range(len(plugins()[i]["params"])), *LOOSE])


def vst3_state(component: bytes, controller: bytes, ids: list[int]) -> bytes:
    """Any VST3's state the way FL keeps it: the component's, the controller's, and the ids of
    its knobs in the order FL numbers them."""
    head = struct.pack("<4I", 1, 1, 64, 0) + struct.pack("<I", 1) + bytes(60)
    knobs = struct.pack(f"<{len(ids) + 1}I", len(ids), *ids)
    return head + _part(3, component) + _part(2, controller) + _part(4, knobs)


def wrapper(name: str, path: str, cid: bytes, effect: bool, maker: str, state: bytes) -> bytes:
    """FL's wrapper around a VST3: which file, which class in it, and its state (chunk())."""
    flags = bytes.fromhex("00c80000000000000000a0790400000000000000000000000000")[:25]
    out = struct.pack("<I", 10)
    out += _part(1, struct.pack("<iiIII", -1, -1, 12, 0, 0)) + _part(2, flags)
    out += _part(30, struct.pack("<IIII", 1, 1, 0, 0))
    out += _part(31, struct.pack("<III", 0, 1, 0)) + _part(32, struct.pack("<III", 0, 1, 0))
    out += _part(50, struct.pack("<IIII", EFFECT if effect else INSTRUMENT, 0, 0, 0))
    out += _part(52, cid) + _part(54, name.encode()) + _part(55, path.encode())
    out += _part(56, maker.encode())
    return out + (_part(53, state) if state else b"")


def wrapped(i: int, state: str) -> bytes:
    """FL's wrapper around one of our plugins: which file, which class in it, and its state."""
    p = plugins()[i]
    st = chunk(i, state) if state else b""
    return wrapper(p["name"], str(vst_file(p)), class_id(i), p["kind"] == "effect", MAKER, st)


def fst(i: int, preset: int = 0, knobs: Knobs | None = None) -> bytes:
    """A preset file FL opens as a channel or an effect."""
    flags = struct.pack("<13I", 0, 0, 2, 0, 16, *[0] * 8)
    state = state_text(i, preset, knobs or {})
    events = [
        E.Event(199, b"21.0.3\0"), E.byte(28, 1), E.text(201, "Fruity Wrapper"),
        E.Event(212, flags), E.Event(213, wrapped(i, state)),
    ]  # fmt: skip
    return E.dump(E.File(48, 0, 96, events))


def file_for(sound: str, knobs: Knobs) -> Path:
    """The preset file FL should open for a channel or effect: with its own knobs, if it has any."""
    ours = what(sound)
    if ours is None:
        return Path(sound)
    i, preset = ours
    data = fst(i, preset, knobs)
    if not knobs:
        out = preset_file(plugins()[i], preset)
        if out.is_file():
            return out
    else:
        out = fruity_home() / "cache" / "suite" / f"{hashlib.sha1(data).hexdigest()[:20]}.fst"
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
    return out


Call = tuple[str, dict[str, Any]]


def moves(
    index: int, slot: int, was: tuple[str, Knobs], now: tuple[str, Knobs]
) -> list[Call] | None:
    """What to turn in FL so that a plugin there goes from one sound to the other. None: it's a
    different plugin, so FL has to load it."""
    if was == now:
        return []
    a, b = what(was[0]), what(now[0])
    if a is None or b is None or a[0] != b[0]:
        return None if was[0] != now[0] else []
    p = plugins()[b[0]]
    ids = {k["id"]: n for n, k in enumerate(p["params"])}
    turn: list[tuple[int, float]] = []
    base = {**{k["id"]: k["def"] for k in p["params"][1:]}, **p["presets"][b[1]]["v"]}
    if a[1] != b[1]:
        turn.append((0, b[1] / max(1, len(p["presets"]) - 1)))
        turn += [(ids[k], v) for k, v in now[1].items() if k in ids]
    else:
        for k in {*was[1], *now[1]} & set(base):
            v = now[1].get(k, base[k])
            if v is not None and v != was[1].get(k, base[k]):
                turn.append((ids[k], v))
    return [("plugin.set", {"index": index, "slot": slot, "param": n, "value": v}) for n, v in turn]


def _write(path: Path, data: bytes) -> bool:
    """Only when it's different: FL holds on to the plugins it has open."""
    if path.is_file() and path.stat().st_size == len(data) and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        path.write_bytes(data)
    except PermissionError:
        old = path.with_name(f"{path.name}.{uuid.uuid4().hex[:6]}.old")  # moved, FL keeps using it
        path.rename(old)
        path.write_bytes(data)
    return True


def guid(i: int) -> str:
    return "{" + str(uuid.UUID(bytes_le=class_id(i))).upper() + "}"


def _side(p: dict[str, Any]) -> str:
    return "Effects" if p["kind"] == "effect" else "Generators"


def _stamp(path: Path) -> int:
    """A file's time as FL's scan writes it: its local time as a Delphi date, the double's bits."""
    import datetime as dt

    ms = path.stat().st_mtime_ns // 1_000_000
    at = dt.datetime.fromtimestamp(ms // 1000).replace(microsecond=ms % 1000 * 1000)
    of_day = ((at.hour * 60 + at.minute) * 60 + at.second) * 1000 + ms % 1000
    days = (at.date() - dt.date(1899, 12, 30)).days + of_day / 86_400_000  # as Delphi adds them
    return struct.unpack("<q", struct.pack("<d", days))[0]


def card(i: int) -> str:
    """What FL's plugin scan writes about a plugin (FL 21.2, checked against its own scan)."""
    p, vst = plugins()[i], vst_file(plugins()[i])
    effect = p["kind"] == "effect"
    r, g, b = (p["look"].split()[0][n : n + 2] for n in (0, 2, 4))
    seen = (
        f"ps_file_date_0={_stamp(vst)}\nps_file_size_0={vst.stat().st_size}\n"
        if vst.is_file()
        else ""
    )
    lines = f"""fileversion=2
iconindex=48
color=${b}{g}{r}
tip=VST3 / 64 bit
ps_name={p["name"]}
ps_presetfilename=%FLPluginDBPath%\\Installed\\{_side(p)}\\VST3\\{_safe(p["name"])}.fst
ps_files=1
ps_file_name_0={p["name"]}
ps_file_filename_0={vst}
ps_file_plugclass_0={EFFECT if effect else INSTRUMENT}
ps_file_type_0={1 if effect else 2}
ps_file_bitsize_0=64
ps_file_arch_0=Intel
ps_file_guid_0={guid(i)}
{seen}ps_file_scanflags_0=1
ps_file_vendorname_0={MAKER}
ps_file_category_0={p.get("tag") or ("Effect" if effect else "Instrument|Synth")}
"""
    return lines.replace("\n", "\r\n")


def checked(db: Path) -> str:
    """FL's list of the plugins its scan has checked, with ours on it. FL opens a VST3 only when
    it is listed there: without it a song or preset shows an empty Fruity Wrapper. Every other
    line stays as FL wrote it."""
    path = db / "VerifiedIDs.nfo"
    ours = {
        f"VST3:64:{guid(i)}": f"{_side(p)}\\VST3\\{_safe(p['name'])}.NFO"
        for i, p in enumerate(plugins())
    }
    lines = path.read_text("utf-8", "replace").splitlines() if path.is_file() else []
    keep = [x for x in lines if x.split("=", 1)[0] not in ours and x.strip()]
    return "\r\n".join(keep + [f"{k}={v}" for k, v in ours.items()]) + "\r\n"


SEARCH = r"Software\Image-Line\Shared\Plugin search paths\List"


def searched() -> bool:
    """Put our folder on FL's list of plugin folders, so a later scan in FL keeps our plugins.
    True when it was added now."""
    if sys.platform != "win32":
        return False
    import winreg

    want = str(folder()).rstrip("\\").lower()
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SEARCH) as k:
            count = int(winreg.QueryValueEx(k, "Count")[0])
        for n in range(count):
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, f"{SEARCH}\\{n}") as k:
                if str(winreg.QueryValueEx(k, "path")[0]).rstrip("\\").lower() == want:
                    return False
    except OSError:
        return False  # FL has never written its list: its own first scan makes it
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, f"{SEARCH}\\{count}") as k:
        for name, value in (("custom", 1), ("plugclass", EFFECT), ("selected", 1)):
            winreg.SetValueEx(k, name, 0, winreg.REG_DWORD, value)
        winreg.SetValueEx(k, "path", 0, winreg.REG_SZ, str(folder()) + "\\")
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, SEARCH, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, "Count", 0, winreg.REG_DWORD, count + 1)
    return True


def install(fl_user_dir: Path | None) -> int:
    """Put every plugin where FL finds it: the .vst3, its presets, and its card in FL's plugin
    database. How many files were new."""
    path = dll_path()
    if path is None or sys.platform != "win32" or not plugins():
        return 0  # they are VST3 plugins on Windows only
    raw, new = path.read_bytes(), 0
    at = raw.index(MARK) + len(MARK)
    for old in folder().glob("*.old"):  # what FL had open last time
        with contextlib.suppress(OSError):
            old.unlink()
    for i, p in enumerate(plugins()):
        new += _write(vst_file(p), raw[:at] + b"%02d" % i + raw[at + 2 :])
        new += _write(preset_file(p), fst(i))
        for n in range(len(p["presets"])):
            new += _write(preset_file(p, n), fst(i, n))
        if fl_user_dir is not None:
            db = fl_user_dir / "Presets" / "Plugin database" / "Installed" / _side(p) / "VST3"
            for old in db.glob(f"{_safe(p['name'])}.*.old"):  # ours, moved aside while FL held it
                with contextlib.suppress(OSError):
                    old.unlink()
            new += _write(db / f"{_safe(p['name'])}.fst", fst(i))
            new += _write(db / f"{_safe(p['name'])}.nfo", card(i).encode())
    if fl_user_dir is not None:
        db = fl_user_dir / "Presets" / "Plugin database" / "Installed"
        new += _write(db / "VerifiedIDs.nfo", checked(db).encode())
        new += searched()
    return new


_installed = threading.Lock()


def install_quietly(into_fl: bool = True) -> None:
    """Our plugins' files in FruityLang's folder, and where FL finds them when it's linked."""
    from fruitylang.setup.install import find_fl_user_dir

    with _installed:
        try:
            new = install(find_fl_user_dir(None) if into_fl else None)
            if new:
                log.info("%d plugin files written", new)
            from fruitylang.studio import kits

            kits.make()
        except Exception:
            log.exception("the plugins couldn't be put in place")
