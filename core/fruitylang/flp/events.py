"""FL's file format (.flp projects, .fst presets) as a flat list of events. Stdlib only.

A file is ``FLhd`` (format, channel count, PPQ) followed by ``FLdt``: a run of events. The event
id says how big its value is: below 64 one byte, below 128 two, below 192 four, and from 192 a
length-prefixed blob. Knowing nothing about an event, we can still copy it exactly, which is how
FruityLang builds projects: FL's own templates and presets supply everything we don't understand.
"""

from __future__ import annotations

import struct
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from pathlib import Path

PROJECT, CHANNEL_PRESET = 0, 0x20


@dataclass
class Event:
    id: int
    data: bytes

    @property
    def int(self) -> int:
        return int.from_bytes(self.data, "little")

    @property
    def text(self) -> str:
        """Text events are UTF-16 in FL 12+; a few old ones are ANSI."""
        if len(self.data) >= 2 and self.data[-2:] == b"\0\0" and len(self.data) % 2 == 0:
            return self.data.decode("utf-16-le", "replace").rstrip("\0")
        return self.data.decode(ANSI, "replace").rstrip("\0")


@dataclass
class File:
    format: int
    channels: int
    ppq: int
    events: list[Event]


ANSI = "mbcs" if sys.platform == "win32" else "latin-1"


def _read(body: bytes) -> Iterator[Event]:
    p = 0
    while p < len(body):
        eid = body[p]
        p += 1
        if eid < 64:
            n = 1
        elif eid < 128:
            n = 2
        elif eid < 192:
            n = 4
        else:
            n = shift = 0
            while True:
                b = body[p]
                p += 1
                n |= (b & 0x7F) << shift
                shift += 7
                if not b & 0x80:
                    break
        yield Event(eid, body[p : p + n])
        p += n


def parse(data: bytes) -> File:
    if data[:4] != b"FLhd" or len(data) < 22:
        raise ValueError("that isn't an FL Studio file")
    size, fmt, channels, ppq = struct.unpack("<IhHH", data[4:14])
    at = 8 + size
    if data[at : at + 4] != b"FLdt":
        raise ValueError("this FL Studio file is damaged")
    length = struct.unpack("<I", data[at + 4 : at + 8])[0]
    return File(fmt, channels, ppq, list(_read(data[at + 8 : at + 8 + length])))


def load(path: Path) -> File:
    return parse(path.read_bytes())


def _size(n: int) -> bytes:
    out = bytearray()
    while True:
        out.append((n & 0x7F) | (0x80 if n > 0x7F else 0))
        n >>= 7
        if not n:
            return bytes(out)


def encode(events: Iterable[Event]) -> bytes:
    out = bytearray()
    for e in events:
        want = 1 if e.id < 64 else 2 if e.id < 128 else 4 if e.id < 192 else None
        if want is not None and len(e.data) != want:
            raise ValueError(f"event {e.id} needs {want} bytes, not {len(e.data)}")
        out.append(e.id)
        if want is None:
            out += _size(len(e.data))
        out += e.data
    return bytes(out)


def dump(f: File) -> bytes:
    body = encode(f.events)
    head = struct.pack("<IhHH", 6, f.format, f.channels, f.ppq)
    return b"FLhd" + head + b"FLdt" + struct.pack("<I", len(body)) + body


def byte(eid: int, v: int) -> Event:
    return Event(eid, struct.pack("<B", v & 0xFF))


def word(eid: int, v: int) -> Event:
    return Event(eid, struct.pack("<H", v & 0xFFFF))


def dword(eid: int, v: int) -> Event:
    return Event(eid, struct.pack("<I", v & 0xFFFFFFFF))


def text(eid: int, v: str) -> Event:
    return Event(eid, v.encode("utf-16-le") + b"\0\0")
