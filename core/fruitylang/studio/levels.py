"""How loud the computer's own sound is, band by band, about forty times a second.

The song screen's background moves with the music. YouTube's player is a page of its own and
shares no sound with ours, so this measures what Windows is sending to the speakers (WASAPI
loopback of the default output). Only sixteen loudness numbers leave this file: no sound is kept,
written or sent anywhere, and no microphone is involved. It runs only while someone is watching.
"""

# pyright: basic
from __future__ import annotations

import ctypes as C
import logging
import sys
import threading
import time
from collections.abc import Callable
from ctypes import wintypes as W
from typing import Any

import numpy as np

log = logging.getLogger("fruityd.levels")

BANDS = 16
SIZE = 2048
EVERY = 1 / 40


class GUID(C.Structure):
    _fields_ = [("a", W.DWORD), ("b", W.WORD), ("c", W.WORD), ("d", C.c_ubyte * 8)]

    @classmethod
    def of(cls, text: str) -> GUID:
        import uuid

        return cls.from_buffer_copy(uuid.UUID(text).bytes_le)


class Format(C.Structure):
    _pack_ = 1
    _fields_ = [
        ("tag", W.WORD), ("channels", W.WORD), ("rate", W.DWORD), ("bytes", W.DWORD),
        ("align", W.WORD), ("bits", W.WORD), ("extra", W.WORD),
    ]  # fmt: skip


ENUMERATOR = "BCDE0395-E52F-467C-8E3D-C4579291692E"
I_ENUMERATOR = "A95664D2-9614-4F35-A746-DE8DB63617E6"
I_CLIENT = "1CB9AD4C-DBFA-4C32-B178-C2F568A703B2"
I_CAPTURE = "C8ADBD64-E71E-48A0-A4DE-185C395CD317"
LOOPBACK = 0x00020000
SILENT = 2


class Com:
    """A COM pointer: `call(slot, ...)` runs that entry of its method table."""

    def __init__(self, ptr: C.c_void_p) -> None:
        self.ptr = ptr

    def call(self, slot: int, *args: Any, types: tuple[Any, ...] = ()) -> int:
        table = C.cast(self.ptr, C.POINTER(C.POINTER(C.c_void_p))).contents
        kind = C.WINFUNCTYPE(C.c_long, C.c_void_p, *types)
        got = kind(table[slot] or 0)(self.ptr, *args)
        if got < 0:
            raise OSError(f"audio call {slot} failed: {got & 0xFFFFFFFF:08x}")
        return got

    def get(self, slot: int, *args: Any, types: tuple[Any, ...] = ()) -> Com:
        out = C.c_void_p()
        self.call(slot, *args, C.byref(out), types=(*types, C.c_void_p))
        return Com(out)

    def release(self) -> None:
        if self.ptr:
            self.call(2)
            self.ptr = C.c_void_p()


class Output:
    """What the default speakers are playing right now."""

    def __init__(self, stereo: bool = False) -> None:
        self.stereo = stereo
        ole = C.OleDLL("ole32")
        self._free = ole.CoTaskMemFree
        self._free.argtypes, self._free.restype = [C.c_void_p], None
        out = C.c_void_p()
        ole.CoCreateInstance(
            C.byref(GUID.of(ENUMERATOR)), None, 23, C.byref(GUID.of(I_ENUMERATOR)), C.byref(out)
        )
        self.devices = Com(out)
        device = self._default()
        self.id = self._name(device)
        self.client = device.get(
            3, C.byref(GUID.of(I_CLIENT)), 23, None, types=(C.c_void_p, W.DWORD, C.c_void_p)
        )
        device.release()
        form = C.c_void_p()
        self.client.call(8, C.byref(form), types=(C.c_void_p,))
        f = C.cast(form, C.POINTER(Format)).contents
        self.rate, self.channels, self.bits = int(f.rate), int(f.channels), int(f.bits)
        try:
            self.client.call(
                3, 0, LOOPBACK, 2_000_000, 0, form, None,
                types=(C.c_int, W.DWORD, C.c_longlong, C.c_longlong, C.c_void_p, C.c_void_p),
            )  # fmt: skip
        finally:
            self._free(form)
        self.capture = self.client.get(14, C.byref(GUID.of(I_CAPTURE)), types=(C.c_void_p,))
        self.client.call(10)

    def _default(self) -> Com:
        return self.devices.get(4, 0, 0, types=(C.c_int, C.c_int))

    def _name(self, device: Com) -> str:
        text = C.c_void_p()
        device.call(5, C.byref(text), types=(C.c_void_p,))
        try:
            return C.wstring_at(text.value or 0)
        finally:
            self._free(text)

    def moved(self) -> bool:
        """Has the user switched to other speakers or headphones?"""
        device = self._default()
        try:
            return self._name(device) != self.id
        finally:
            device.release()

    def read(self) -> list[Any]:
        """Everything played since the last call: mono, or with `stereo` two columns."""
        out: list[Any] = []
        while True:
            n = W.UINT()
            self.capture.call(5, C.byref(n), types=(C.c_void_p,))
            if not n.value:
                return out
            data, count, flags = C.c_void_p(), W.UINT(), W.DWORD()
            self.capture.call(
                3, C.byref(data), C.byref(count), C.byref(flags), None, None,
                types=(C.c_void_p,) * 5,
            )  # fmt: skip
            frames = int(count.value)
            if flags.value & SILENT or not data.value:
                out.append(np.zeros((frames, 2) if self.stereo else frames, np.float32))
            else:
                raw = C.string_at(data.value, frames * self.channels * self.bits // 8)
                x = (
                    np.frombuffer(raw, np.float32)
                    if self.bits == 32
                    else np.frombuffer(raw, np.int16).astype(np.float32) / 32768
                )
                x = x.reshape(-1, self.channels)
                out.append(x[:, [0, min(1, self.channels - 1)]] if self.stereo else x.mean(axis=1))
            self.capture.call(4, frames, types=(W.UINT,))

    def close(self) -> None:
        for step in (lambda: self.client.call(11), self.capture.release, self.client.release,
                     self.devices.release):  # fmt: skip
            try:
                step()
            except OSError as e:
                log.debug("closing the output: %s", e)


class Meter:
    """Samples in, sixteen band levels and a beat out. It turns itself up when the sound is low."""

    def __init__(self, rate: int) -> None:
        self.x = np.zeros(SIZE, np.float32)
        self.window = np.hanning(SIZE).astype(np.float32)
        edges = 40 * (14000 / 40) ** (np.arange(BANDS + 1) / BANDS) * SIZE / rate
        self.lo = np.maximum(1, np.floor(edges[:-1]).astype(int))
        self.hi = np.maximum(self.lo + 1, np.ceil(edges[1:]).astype(int))
        self.top = np.full(BANDS, 1e-3)
        self.low = 0.0
        self.ago = 1.0

    def feed(self, x: Any) -> None:
        if len(x) >= SIZE:
            self.x = np.asarray(x[-SIZE:], np.float32)
        elif len(x):
            self.x = np.concatenate([self.x[len(x) :], x]).astype(np.float32)

    def levels(self, dt: float = EVERY) -> bytes:
        """Sixteen bands from low to high, the loudness, and 255 when a beat lands (0-255)."""
        mag = np.abs(np.fft.rfft(self.x * self.window)) / SIZE * 4
        total = np.concatenate([[0.0], np.cumsum(mag**2)])
        band = np.sqrt((total[self.hi] - total[self.lo]) / (self.hi - self.lo))
        # each band is measured against its own recent best: quiet music moves as much as loud
        self.top = np.maximum(np.maximum(band, self.top * 0.998), 2e-4 + float(self.top.max()) / 60)
        now = np.clip(band / self.top, 0, 1) ** 0.8
        loud = float(np.sqrt(np.mean(self.x[-1024:] ** 2)))
        if loud < 1e-4:
            now = now * 0
        low = float(now[:3].mean())
        self.ago += dt
        beat = low - self.low > 0.16 and low > 0.45 and self.ago > 0.2
        self.low += (low - self.low) * (0.6 if low < self.low else 0.45)
        if beat:
            self.ago = 0.0
        level = min(1.0, float(now.mean()) * 1.3)
        return bytes([*(int(v * 255) for v in now), int(level * 255), 255 if beat else 0])


def output(stereo: bool = False) -> Any:
    if sys.platform == "darwin":
        from fruitylang import mac

        return mac.Output(stereo)
    return Output(stereo)


def _lights() -> Any:
    """What moves the pictures. A Mac would ask to record everything it plays: there it is our
    own sound."""
    if sys.platform == "darwin":
        from fruitylang import mac

        return mac.Own()
    return output()


def watch(send: Callable[[bytes], None], stop: threading.Event) -> bool:
    """Measure until told to stop. False: this computer has nothing to measure."""
    if sys.platform not in ("win32", "darwin"):
        return False
    pc = sys.platform == "win32"
    if pc:
        C.windll.ole32.CoInitializeEx(None, 0)
    out: Any = None
    try:
        ever, checked = False, time.monotonic()
        while not stop.is_set():
            try:
                out = _lights()
                meter, ever = Meter(out.rate), True
                while not stop.wait(EVERY):
                    for x in out.read():
                        meter.feed(x)
                    send(meter.levels())
                    if time.monotonic() - checked > 3:
                        checked = time.monotonic()
                        if out.moved():
                            break
            except OSError as e:  # unplugged, or taken by a program that wants it alone
                log.info("the sound can't be measured: %s", e)
                if not ever:
                    return False
                stop.wait(1.5)
            finally:
                if out is not None:
                    out.close()
                    out = None
        return True
    finally:
        if pc:
            C.windll.ole32.CoUninitialize()
