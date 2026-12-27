"""VST3 plugins of other makers, played by FruityLang itself, and kept in step with FL Studio.

FruityLang's own host (plugins/src/foreign.cpp, in the same DLL as our plugins) loads any VST3
the way FL does, so a song with them plays without FL. Before one is loaded into the app it is
tried in a process of its own (rundll32 runs the DLL's lang_probeW): one that crashes or hangs
there never comes in. What it found (its kind, its knobs, whether its state comes back) is kept,
so that happens once per version of the file.

A channel or effect names such a plugin by its `sound`:
  - FL's own preset of it (an .fst in FL's plugin database), once FL has scanned it, or
  - the .vst3 itself (``...\\Name.vst3``, or ``...\\Name.vst3|<class id in hex>`` when the file
    holds several), for one FL hasn't scanned.
Its `knobs` are moves since its `state` (the plugin's whole state, base64: what lang_fsave
gives). When the song goes to FL the channel becomes FL's Fruity Wrapper with that state in FL's
own layout (suite.vst3_state), and knobs turned here are turned in FL too (plugin.set).

FL's own plugins (Sytrus, Gross Beat...) only run inside FL: FruityLang shows their knobs, read
from and sent to FL, and says so.
"""

from __future__ import annotations

import base64
import contextlib
import ctypes
import hashlib
import json
import logging
import os
import struct
import subprocess
import threading
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

from fruitylang.flp import events as E
from fruitylang.paths import fruity_home
from fruitylang.studio import stock, suite

log = logging.getLogger("fruitylang.foreign")

HEAD = 80  # bytes before the parts of a VST3's state (suite.vst3_state)
WRAPPER = 213  # FL's plugin state event: the wrapper's parts
TRIES = 60.0  # seconds a plugin gets to load and play in its trial
Call = tuple[str, dict[str, Any]]


@dataclass(frozen=True)
class Ref:
    """One plugin: the .vst3 (a file, or a bundle folder) and the class in it (None: the first)."""

    path: str
    cid: bytes | None = None


# ── which plugin a sound is ───────────────────────────────────────────────


def parts(data: bytes) -> list[tuple[int, bytes]]:
    """The parts of FL's wrapper (event 213): kind and bytes each, after a 4-byte version."""
    out: list[tuple[int, bytes]] = []
    at = 4
    while at + 12 <= len(data):
        kind, size = struct.unpack_from("<IQ", data, at)
        out.append((kind, data[at + 12 : at + 12 + size]))
        at += 12 + size
    return out


def join(version: bytes, some: list[tuple[int, bytes]]) -> bytes:
    return version + b"".join(struct.pack("<IQ", k, len(d)) + d for k, d in some)


@cache
def _fst(path: str, stamp: int) -> tuple[Ref, str, bool] | None:
    """(plugin, name, effect) of an FL preset that wraps a VST3; None for anything else."""
    del stamp  # in the key only: a new file is read again
    try:
        events = E.load(Path(path)).events
    except (OSError, ValueError, struct.error):
        return None
    data = next((e.data for e in events if e.id == WRAPPER), b"")
    got = dict(parts(data))
    file = got.get(55, b"").decode("utf-8", "replace").rstrip("\0")
    cid = got.get(52, b"")
    if not file.lower().endswith(".vst3") or len(cid) != 16:
        return None
    kind = struct.unpack_from("<I", got[50])[0] if len(got.get(50, b"")) >= 4 else 0
    name = got.get(54, b"").decode("utf-8", "replace").rstrip("\0") or Path(file).stem
    return Ref(file, cid), name, kind == suite.EFFECT


def saved(data: bytes) -> tuple[str, str] | None:
    """(sound, state) of the VST3 in FL's wrapper as a project holds it, None for anything else."""
    try:
        got = dict(parts(data))
        file, cid = got.get(55, b"").decode("utf-8", "replace").rstrip("\0"), got.get(52, b"")
        if not file.lower().endswith(".vst3") or len(cid) != 16:
            return None
        chunk = got.get(53, b"")
        inner = dict(parts(chunk[HEAD - 4 :])) if len(chunk) > HEAD else {}
    except (struct.error, ValueError):
        return None
    a, b = inner.get(3, b""), inner.get(2, b"")
    state = struct.pack("<I", len(a)) + a + struct.pack("<I", len(b)) + b if a else b""
    return f"{file}|{cid.hex()}", base64.b64encode(state).decode()


def what(sound: str | Path) -> Ref | None:
    """The VST3 a channel's or effect's sound is, when it's one of another maker's."""
    s = str(sound)
    low = s.lower()
    if "|" in s and low.rsplit("|", 1)[0].endswith(".vst3"):
        path, cid = s.rsplit("|", 1)
        with contextlib.suppress(ValueError):
            return Ref(path, bytes.fromhex(cid)) if len(cid) == 32 else Ref(path)
    if low.endswith(".vst3"):
        return Ref(s)
    if low.endswith(".fst") and suite.what(s) is None:
        try:
            stamp = Path(s).stat().st_mtime_ns
        except OSError:
            return None
        got = _fst(s, stamp)
        return got[0] if got else None
    return None


def binary(path: str) -> Path:
    """The file Windows loads: a bundle keeps it inside."""
    p = Path(path)
    return p / "Contents" / "x86_64-win" / p.name if p.is_dir() else p


def installed() -> dict[str, str]:
    """VST3s on this PC, by name: where installers put them, and where the user said to look."""
    if os.name != "nt":
        return {}
    from fruitylang.studio import assets

    common = Path(os.environ.get("COMMONPROGRAMFILES", r"C:\Program Files\Common Files"))
    roots = [common / "VST3", *assets.extra_vst_folders(), fruity_home() / "VST plugins"]
    out: dict[str, str] = {}
    for root in roots:
        for depth in ("", "*/", "*/*/"):
            with contextlib.suppress(OSError):
                for f in root.glob(depth + "*.vst3"):
                    if "Contents" not in f.parts and not f.stem.startswith("FL Studio VSTi"):
                        out.setdefault(f.stem, str(f))
    return out


# ── trying one in a process of its own ────────────────────────────────────

_lock = threading.Lock()
_busy: dict[str, threading.Event] = {}
_slots = threading.Semaphore(2)  # trials at once


def _cache_file() -> Path:
    return fruity_home() / "cache" / "vst3.json"


def _key(path: str) -> str:
    f = binary(path)
    try:
        st = f.stat()
    except OSError:
        return ""
    return f"{str(f).lower()}|{st.st_size}|{st.st_mtime_ns}"


@cache
def _read_cache(stamp: int) -> dict[str, Any]:
    del stamp
    try:
        return json.loads(_cache_file().read_text("utf-8"))
    except (OSError, ValueError):
        return {}


def _cached() -> dict[str, Any]:
    try:
        return _read_cache(_cache_file().stat().st_mtime_ns)
    except OSError:
        return {}


def _remember(key: str, found: dict[str, Any]) -> None:
    with _lock:
        now = {**_cached(), key: found}
        path = _cache_file()
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".part")
        tmp.write_text(json.dumps(now), "utf-8")
        tmp.replace(path)


def probe(path: str, *, wait: bool = True) -> dict[str, Any] | None:
    """What trying it found: {"classes": [{cid, ok, instrument, name, vendor, params, ...}],
    "why"?}. Without `wait`, None until it is known (it is being found out meanwhile)."""
    key = _key(path)
    if not key:
        return {"classes": [], "why": "the file isn't there"}
    got = _cached().get(key)
    if got is not None:
        return got
    with _lock:
        mine = key not in _busy
        done = _busy.setdefault(key, threading.Event())
    if mine:
        threading.Thread(target=_try, args=(path, key, done), daemon=True).start()
    if not wait:
        return None
    done.wait(TRIES + 10)
    return _cached().get(key)


def _try(path: str, key: str, done: threading.Event) -> None:
    dll = suite.dll_path()
    found: dict[str, Any]
    try:
        if dll is None:
            found = {"classes": [], "why": "FruityLang's sound engine isn't here"}
        elif os.name != "nt":
            found = {"classes": [], "why": "Other makers' plugins play on Windows so far"}
        else:
            out = (
                fruity_home()
                / "cache"
                / f"probe-{hashlib.sha1(key.encode()).hexdigest()[:12]}.json"
            )
            out.parent.mkdir(parents=True, exist_ok=True)
            out.unlink(missing_ok=True)
            run = Path(os.environ.get("SYSTEMROOT", r"C:\Windows")) / "System32" / "rundll32.exe"
            try:
                with _slots:
                    subprocess.run(
                        f'"{run}" "{dll}",lang_probe "{out}|{path}"',  # rundll32 reads it whole
                        timeout=TRIES,
                        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                        check=False,
                    )
                found = json.loads(out.read_text("utf-8"))
            except subprocess.TimeoutExpired:
                found = {"classes": [], "why": "it took too long to load"}
            except (OSError, ValueError):
                found = {"classes": [], "why": "it crashed while loading"}
            out.unlink(missing_ok=True)
        _remember(key, found)
    finally:
        with _lock:
            _busy.pop(key, None)
        done.set()


def info(ref: Ref, *, wait: bool = False) -> dict[str, Any] | None:
    """The class a Ref names, as its trial found it; None when it isn't known (yet) or failed."""
    got = probe(ref.path, wait=wait)
    if not got:
        return None
    want = ref.cid.hex().upper() if ref.cid else None
    for c in got.get("classes", []):
        if (want is None or c.get("cid") == want) and c.get("ok"):
            return c
    return None


def why(ref: Ref) -> str:
    got = probe(ref.path, wait=False)
    if got is None:
        return "FruityLang is trying it"
    bad = next((c.get("why") for c in got.get("classes", []) if c.get("why")), None)
    return str(got.get("why") or bad or "it can't be played here")


def plays(sound: str) -> bool:
    """Does FruityLang play this sound itself? Asked often: never waits for a trial."""
    ref = what(sound)
    return ref is not None and info(ref) is not None


def knobs_of(ref: Ref) -> list[dict[str, Any]]:
    """Its knobs as FL numbers them, the ones nobody turns left out."""
    c = info(ref) or {}
    return [
        p
        for p in c.get("params", [])
        if not (p["flags"] & 16) and not str(p["name"]).startswith("MIDI CC")
    ]


# ── the DLL's calls ───────────────────────────────────────────────────────


@cache
def _dll() -> Any:
    d = suite.dll()
    if d is None or not hasattr(d, "lang_finfo"):  # it is only in the one for Windows
        return None
    ptr, i, dbl, text = ctypes.c_void_p, ctypes.c_int, ctypes.c_double, ctypes.c_char_p
    shapes: dict[str, tuple[Any, list[Any]]] = {
        "open": (ptr, [ctypes.c_wchar_p, text, dbl, ctypes.c_char_p, i]),
        "finfo": (i, [ptr, ctypes.c_char_p, i]), "fparams": (i, [ptr, ctypes.c_char_p, i]),
        "fset": (None, [ptr, ctypes.c_uint, dbl]), "fget": (dbl, [ptr, ctypes.c_uint]),
        "ftext": (i, [ptr, ctypes.c_uint, dbl, ctypes.c_char_p, i]),
        "fsave": (i, [ptr, ctypes.c_char_p, i]), "fload": (i, [ptr, ctypes.c_char_p, i]),
        "fedit": (i, [ptr, i]), "fseen": (i, [ptr, ctypes.POINTER(i)]),
        "run": (None, [ptr, ctypes.POINTER(ctypes.c_float), ctypes.POINTER(ctypes.c_float), i,
                       dbl, dbl, i]),
    }  # fmt: skip
    for name, (result, args) in shapes.items():
        fn = getattr(d, f"lang_{name}")
        fn.restype, fn.argtypes = result, args
    return d


def _text(call: Any, *args: Any) -> str:
    n = call(*args, None, 0)
    if n < 0:
        return ""
    buf = ctypes.create_string_buffer(n + 1)
    call(*args, buf, n + 1)
    return buf.value.decode("utf-8", "replace")


def open_unit(ref: Ref, state: str = "", rate: float = 48000.0) -> Any:
    """A unit of the host playing it, its state put back; None when it can't be played here."""
    d = _dll()
    if d is None or info(ref) is None:  # never one that hasn't passed its trial
        return None
    why_ = ctypes.create_string_buffer(256)
    unit = d.lang_open(ref.path, ref.cid, rate, why_, 256)
    if not unit:
        log.info("%s doesn't play here: %s", ref.path, why_.value.decode("utf-8", "replace"))
        return None
    if state:
        load(unit, state)
    return unit


def about(unit: Any) -> dict[str, Any]:
    return json.loads(_text(_dll().lang_finfo, unit) or "{}")


def params(unit: Any) -> list[dict[str, Any]]:
    raw = _text(_dll().lang_fparams, unit)
    return json.loads(raw) if raw else []


def turn(unit: Any, param: int, value: float) -> None:
    _dll().lang_fset(unit, param, max(0.0, min(1.0, value)))


def value(unit: Any, param: int) -> float:
    return max(0.0, float(_dll().lang_fget(unit, param)))


def text(unit: Any, param: int, value: float) -> str:
    return _text(_dll().lang_ftext, unit, param, value)


def save(unit: Any) -> str:
    d = _dll()
    n = d.lang_fsave(unit, None, 0)
    if n < 0:
        return ""
    buf = ctypes.create_string_buffer(max(1, n))
    n = d.lang_fsave(unit, buf, n)
    return base64.b64encode(buf.raw[:n]).decode() if n >= 0 else ""


def load(unit: Any, state: str) -> bool:
    try:
        raw = base64.b64decode(state)
    except ValueError:
        return False
    return bool(_dll().lang_fload(unit, raw, len(raw)))


def edit(unit: Any, on: bool) -> bool:
    """Its own window, on the screen or not. True when it shows."""
    return bool(_dll().lang_fedit(unit, int(on)))


def dock(unit: Any, x: int, y: int, show: bool) -> tuple[int, int, int]:
    """(window, width, height): its own window, without a frame, there on the screen."""
    w, h = ctypes.c_int(), ctypes.c_int()
    d = _dll()
    d.lang_fdock.restype = ctypes.c_void_p
    d.lang_fdock.argtypes = (ctypes.c_void_p, *(ctypes.c_int,) * 3, *(ctypes.c_void_p,) * 2)
    win = d.lang_fdock(unit, x, y, int(show), ctypes.byref(w), ctypes.byref(h))
    return int(win or 0), w.value, h.value


def seen(unit: Any) -> tuple[int, bool, bool]:
    """(how often it moved, whether its window shows, whether it crashed)."""
    shows = ctypes.c_int()
    n = _dll().lang_fseen(unit, ctypes.byref(shows))
    return n & ((1 << 30) - 1), bool(shows.value), bool(n >> 30)


def settle(unit: Any) -> None:
    """One quiet block, so knobs that were turned reach the sound (and its saved state)."""
    import numpy as np

    left, right = np.zeros(64, np.float32), np.zeros(64, np.float32)
    f = ctypes.POINTER(ctypes.c_float)
    _dll().lang_run(unit, left.ctypes.data_as(f), right.ctypes.data_as(f), 64, 120.0, 0.0, 0)


# ── into FL ───────────────────────────────────────────────────────────────


def _fl_preset(ref: Ref) -> Path | None:
    """FL's own preset of this plugin, from its plugin database: FL loads a VST3 only once its
    scan has seen it."""
    from fruitylang.setup.install import find_fl_user_dir

    user = find_fl_user_dir(None)
    if user is None:
        return None
    db = user / "Presets" / "Plugin database" / "Installed"
    found: list[Path] = sorted(db.glob("*/VST3/*.fst")) if db.is_dir() else []
    for f in found:
        with contextlib.suppress(OSError):
            got = _fst(str(f), f.stat().st_mtime_ns)
            if got and (ref.cid is None or got[0].cid == ref.cid) and _same_file(got[0], ref):
                return f
    return None


def _same_file(a: Ref, b: Ref) -> bool:
    return Path(a.path).name.lower() == Path(b.path).name.lower()


def baked(ref: Ref, state: str, knobs: dict[str, float]) -> str:
    """The state with the knobs turned in it: what FL is given. Made by the host, in this process,
    from a plugin that passed its trial."""
    if not knobs:
        return state
    unit = open_unit(ref, state)
    if unit is None:
        return state
    try:
        for k, v in knobs.items():
            turn(unit, int(k), v)
        settle(unit)
        return save(unit) or state
    finally:
        suite.dll().lang_free(unit)


def file_for(sound: str, knobs: dict[str, float], state: str = "") -> Path:
    """The preset file FL should open for a channel or effect. Ours and FL's go to suite; a VST3
    of another maker gets FL's Fruity Wrapper with its own state in it."""
    ref = what(sound)
    if ref is None:
        return suite.file_for(sound, knobs)
    if not knobs and not state and sound.lower().endswith(".fst"):
        return Path(sound)
    c = info(ref, wait=True)
    flat = baked(ref, state, knobs) if c else state
    raw = base64.b64decode(flat) if flat else b""
    ids = [int(p["id"]) for p in (c or {}).get("params", [])]
    chunk = b""
    if len(raw) >= 8:
        na = struct.unpack_from("<I", raw)[0]
        nb = struct.unpack_from("<I", raw, 4 + na)[0]
        chunk = suite.vst3_state(raw[4 : 4 + na], raw[8 + na : 8 + na + nb], ids)
    fl = Path(sound) if sound.lower().endswith(".fst") else _fl_preset(ref)
    if fl is not None:
        file = E.load(fl)
        events: list[E.Event] = []
        for e in file.events:
            if e.id == WRAPPER and chunk:
                some = [(k, d) for k, d in parts(e.data) if k != 53] + [(53, chunk)]
                e = E.Event(WRAPPER, join(e.data[:4], some))
            events.append(e)
        data = E.dump(E.File(file.format, file.channels, file.ppq, events))
    else:  # FL hasn't scanned it: the same wrapper FL writes, which it opens once it has
        name = (c or {}).get("name") or Path(ref.path).stem
        effect = not (c or {}).get("instrument", True)
        cid = ref.cid or bytes.fromhex((c or {}).get("cid", "00" * 16))
        wrap = suite.wrapper(name, ref.path, cid, effect, (c or {}).get("vendor", ""), chunk)
        flags = struct.pack("<13I", 0, 0, 2, 0, 16, *[0] * 8)
        events = [
            E.Event(199, b"21.0.3\0"), E.byte(28, 1), E.text(201, "Fruity Wrapper"),
            E.Event(212, flags), E.Event(WRAPPER, wrap),
        ]  # fmt: skip
        data = E.dump(E.File(48, 0, 96, events))
    out = fruity_home() / "cache" / "vst3" / f"{hashlib.sha1(data).hexdigest()[:20]}.fst"
    if not out.is_file():
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(data)
    return out


# states FL was already given knob by knob, so it needn't open the song again for them
mirrored: set[str] = set()

Sound = tuple[str, dict[str, float], str]  # sound, knobs, state


def moves(index: int, slot: int, was: Sound, now: Sound) -> list[Call] | None:
    """What to turn in FL so that a plugin there goes from one sound to the other. None: FL has
    to load it again."""
    a, b = what(was[0]), what(now[0])
    if a is None and b is None:
        if was[0] != now[0] and stock.what(was[0]) and stock.what(now[0]):
            return stock.moves(index, slot, (was[0], was[1]), (now[0], now[1]))
        return suite.moves(index, slot, (was[0], was[1]), (now[0], now[1]))
    if was == now:
        return []
    if a != b or b is None:
        return None
    if was[2] != now[2] and now[2] not in mirrored:
        return None
    c = info(b)
    if c is None:
        return None
    by_id = {str(p["id"]): p for p in c.get("params", [])}
    out: list[Call] = []
    for k in {*was[1], *now[1]}:
        p = by_id.get(k)
        if p is None:
            continue
        v = now[1].get(k)
        if v is None:
            if now[2]:
                return None  # back to the state: only FL loading it again knows that value
            v = float(p["def"])
        if v != was[1].get(k):
            out.append(
                ("plugin.set", {"index": index, "slot": slot, "param": p["index"], "value": v})
            )
    return out


def fl_param(sound: str, knob: str) -> int | None:
    """FL's number for one of its knobs: its place in the plugin's own list."""
    ref = what(sound)
    c = info(ref) if ref else None
    return next(
        (int(p["index"]) for p in (c or {}).get("params", []) if str(p["id"]) == knob), None
    )
