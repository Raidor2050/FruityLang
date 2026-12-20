"""MIDI ports on Windows, straight through WinMM, with the few names of python-rtmidi we use.

Why not python-rtmidi here: it closes an input port while holding both its own lock and Python's.
If a SysEx arrives in that moment, the driver's thread waits for the first and the close waits for
the driver, and every thread of the program stands still for good. FruityLang reopens its ports
whenever FL is slow to answer, and FL talks all the time, so after some hours that did happen.

Here nothing runs inside the driver's callback. Windows posts each message to a thread of ours
(CALLBACK_THREAD), and that thread alone opens, reads and closes the port. ctypes lets go of
Python's lock during every call.
"""

from __future__ import annotations

import contextlib
import ctypes
import sys
import threading
import time
from collections.abc import Callable, Sequence
from ctypes import wintypes as w
from typing import Any

TITLE = "Windows' own (WinMM)"
BUFFERS, SIZE = 64, 1024
MM_MIM_DATA, MM_MIM_LONGDATA, MM_MIM_LONGERROR = 0x3C3, 0x3C4, 0x3C6
CALLBACK_THREAD, STILL_PLAYING, DONE = 0x20000, 65, 1
QUIT = 0x8000 + 7  # WM_APP + 7
Event = tuple[bytes, float]


class MidiError(OSError):
    pass


class _Header(ctypes.Structure):
    _fields_ = [
        ("data", ctypes.c_void_p), ("size", w.DWORD), ("used", w.DWORD),
        ("user", ctypes.c_size_t), ("flags", w.DWORD), ("next", ctypes.c_void_p),
        ("reserved", ctypes.c_size_t), ("offset", w.DWORD), ("more", ctypes.c_size_t * 8),
    ]  # fmt: skip


class _InCaps(ctypes.Structure):
    _fields_ = [("mid", w.WORD), ("pid", w.WORD), ("version", w.DWORD),
                ("name", w.WCHAR * 32), ("support", w.DWORD)]  # fmt: skip


class _OutCaps(ctypes.Structure):
    _fields_ = [("mid", w.WORD), ("pid", w.WORD), ("version", w.DWORD), ("name", w.WCHAR * 32),
                ("tech", w.WORD), ("voices", w.WORD), ("notes", w.WORD), ("mask", w.WORD),
                ("support", w.DWORD)]  # fmt: skip


def _load() -> tuple[Any, Any, Any]:
    if sys.platform != "win32":
        raise ImportError("WinMM is part of Windows")
    mm, user, kernel = (ctypes.WinDLL(n) for n in ("winmm", "user32", "kernel32"))
    h, p, size = ctypes.c_void_p, ctypes.POINTER(_Header), w.UINT
    for side in ("In", "Out"):
        getattr(mm, f"midi{side}Open").argtypes = [
            ctypes.POINTER(h), w.UINT, ctypes.c_size_t, ctypes.c_size_t, w.DWORD]  # fmt: skip
        for name in ("PrepareHeader", "UnprepareHeader"):
            getattr(mm, f"midi{side}{name}").argtypes = [h, p, size]
        for name in ("Reset", "Close"):
            getattr(mm, f"midi{side}{name}").argtypes = [h]
        getattr(mm, f"midi{side}GetDevCapsW").argtypes = [ctypes.c_size_t, h, w.UINT]
    mm.midiInAddBuffer.argtypes = mm.midiOutLongMsg.argtypes = [h, p, size]
    mm.midiInStart.argtypes = mm.midiInStop.argtypes = [h]
    mm.midiOutShortMsg.argtypes = [h, w.DWORD]
    user.GetMessageW.argtypes = [ctypes.POINTER(w.MSG), w.HWND, w.UINT, w.UINT]
    user.PeekMessageW.argtypes = [*user.GetMessageW.argtypes, w.UINT]
    user.PostThreadMessageW.argtypes = [w.DWORD, w.UINT, ctypes.c_size_t, ctypes.c_ssize_t]
    return mm, user, kernel


_mm, _user, _kernel = _load()
_SIZE = ctypes.sizeof(_Header)


def _ok(code: int, what: str) -> None:
    if code:
        raise MidiError(f"Windows couldn't {what} (error {code})")


def _names(side: str, caps: type[ctypes.Structure]) -> list[str]:
    out: list[str] = []
    for i in range(getattr(_mm, f"midi{side}GetNumDevs")()):
        c: Any = caps()
        code = getattr(_mm, f"midi{side}GetDevCapsW")(i, ctypes.byref(c), ctypes.sizeof(c))
        out.append("" if code else str(c.name))
    return out


class MidiOut:
    def __init__(self) -> None:
        self._handle: Any = None
        self._left: list[Any] = []  # still being sent when we gave up waiting: must stay alive

    def get_ports(self) -> list[str]:
        return _names("Out", _OutCaps)

    def open_port(self, index: int) -> None:
        handle = ctypes.c_void_p()
        _ok(_mm.midiOutOpen(ctypes.byref(handle), index, 0, 0, 0), "open the MIDI output")
        self._handle = handle

    def send_message(self, message: Sequence[int], wait: float = 2.0) -> None:
        if self._handle is None:
            raise MidiError("the MIDI output is closed")
        raw = bytes(message)
        if raw[:1] != b"\xf0":
            _ok(_mm.midiOutShortMsg(self._handle, int.from_bytes(raw[:3], "little")), "send")
            return
        data = ctypes.create_string_buffer(raw, len(raw))
        head = _Header(data=ctypes.addressof(data), size=len(raw), used=len(raw))
        ref = ctypes.byref(head)
        _ok(_mm.midiOutPrepareHeader(self._handle, ref, _SIZE), "prepare a message")
        code = _mm.midiOutLongMsg(self._handle, ref, _SIZE)
        until = time.perf_counter() + wait
        while _mm.midiOutUnprepareHeader(self._handle, ref, _SIZE) == STILL_PLAYING:
            if time.perf_counter() > until:
                self._left.append((head, data))
                raise MidiError("the MIDI port takes nothing in")
            time.sleep(0.0005)
        _ok(code, "send a message")

    def close_port(self) -> None:
        handle, self._handle = self._handle, None
        if handle is None:
            return
        if self._left:
            _mm.midiOutReset(handle)
        _mm.midiOutClose(handle)
        self._left = []

    delete = close_port


class MidiIn:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._id = 0
        self._call: Callable[[Event, Any], None] | None = None
        self._data: Any = None
        self._ignore = (True, True, True)

    def get_ports(self) -> list[str]:
        return _names("In", _InCaps)

    def ignore_types(
        self, sysex: bool = True, timing: bool = True, active_sense: bool = True
    ) -> None:
        self._ignore = (sysex, timing, active_sense)

    def set_callback(self, call: Callable[[Event, Any], None], data: Any = None) -> None:
        self._call, self._data = call, data

    def open_port(self, index: int) -> None:
        self.close_port()
        opened, went_wrong = threading.Event(), list[Exception]()
        t = threading.Thread(
            target=self._run, args=(index, opened, went_wrong), name="fruity-midi-in", daemon=True
        )
        t.start()
        if not opened.wait(5):
            raise MidiError("the MIDI input didn't open")
        if went_wrong:
            raise went_wrong[0]
        self._thread = t

    def close_port(self) -> None:
        t, self._thread = self._thread, None
        if t is None:
            return
        _user.PostThreadMessageW(self._id, QUIT, 0, 0)
        if t is not threading.current_thread():
            t.join(2)  # if the driver never lets go, that thread is lost, not the program

    delete = close_port

    # ── the port's own thread ─────────────────────────────────────────────

    def _run(self, index: int, opened: threading.Event, went_wrong: list[Exception]) -> None:
        msg, handle = w.MSG(), ctypes.c_void_p()
        me = self._id = _kernel.GetCurrentThreadId()
        _user.PeekMessageW(ctypes.byref(msg), None, 0, 0, 0)  # this makes the thread's queue
        try:
            _ok(
                _mm.midiInOpen(ctypes.byref(handle), index, me, 0, CALLBACK_THREAD),
                "open the MIDI input",
            )
        except MidiError as e:
            went_wrong.append(e)
            opened.set()
            return
        store = [ctypes.create_string_buffer(SIZE) for _ in range(BUFFERS)]
        heads: dict[int, _Header] = {}
        for b in store:
            head = _Header(data=ctypes.addressof(b), size=SIZE)
            heads[ctypes.addressof(head)] = head
            _mm.midiInPrepareHeader(handle, ctypes.byref(head), _SIZE)
            _mm.midiInAddBuffer(handle, ctypes.byref(head), _SIZE)
        _mm.midiInStart(handle)
        opened.set()
        try:
            self._pump(handle, msg, heads)
        finally:
            _mm.midiInStop(handle)
            _mm.midiInReset(handle)
            for head in heads.values():
                _mm.midiInUnprepareHeader(handle, ctypes.byref(head), _SIZE)
            _mm.midiInClose(handle)

    def _pump(self, handle: Any, msg: w.MSG, heads: dict[int, _Header]) -> None:
        part, last = bytearray(), time.perf_counter()
        while _user.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
            whole = b""
            if msg.message == QUIT:
                return
            if msg.message in (MM_MIM_LONGDATA, MM_MIM_LONGERROR):
                head = heads.get(int(msg.lParam))
                if head is None:
                    continue
                got = ctypes.string_at(head.data, head.used) if head.used else b""
                head.used = 0
                _mm.midiInAddBuffer(handle, ctypes.byref(head), _SIZE)
                if got[:1] == b"\xf0" or msg.message == MM_MIM_LONGERROR:
                    part.clear()  # a new one: what was left of the last never ended
                if msg.message == MM_MIM_LONGDATA and (part or got[:1] == b"\xf0"):
                    part += got
                if part.endswith(b"\xf7"):
                    whole = bytes(part)
                    part.clear()
                if self._ignore[0]:
                    continue
            elif msg.message == MM_MIM_DATA:
                whole = _short(int(msg.lParam), self._ignore)
            if whole and self._call is not None:
                now = time.perf_counter()
                with contextlib.suppress(Exception):  # ours to report; the port goes on
                    self._call((whole, now - last), self._data)
                last = now


def _short(packed: int, ignore: tuple[bool, bool, bool]) -> bytes:
    raw = (packed & 0xFFFFFF).to_bytes(3, "little")
    status = raw[0]
    if (status in (0xF1, 0xF8) and ignore[1]) or (status == 0xFE and ignore[2]):
        return b""
    if status >= 0xF0:
        return raw[: {0xF1: 2, 0xF2: 3, 0xF3: 2}.get(status, 1)]
    return raw[:2] if 0xC0 <= status < 0xE0 else raw
