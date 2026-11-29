"""FruityLang SysEx wire format, shared by the daemon and the FL device script.

This file runs in two places: in ``fruityd`` (CPython 3.11+) and inside FL
Studio's embedded, stripped-down Python (~3.9). It must therefore stay
**py3.9-compatible and stdlib-only**, and it must not assume ``json`` exists
(a tiny fallback codec is included). ``tools/check_fl_side.py`` enforces this.

A copy lives at ``fl/Hardware/FruityLang/fruity_wire.py``; a test keeps the
two byte-identical. Edit this file, then run ``python tools/sync_fl.py``.

Frame::

    F0 7D 46 4C <ver> <type> <reqId hi> <reqId lo> <chunk> <chunks> <payload...> F7

* ``7D`` is the non-commercial SysEx ID; ``46 4C`` is "FL".
* ``reqId`` is 14-bit (two 7-bit bytes). ``chunk`` is 0-based, ``chunks`` is the count.
* ``payload`` is a slice of UTF-8 JSON, 8-to-7 packed, at most 240 bytes per frame.
"""

from __future__ import annotations

try:
    import json as _json
except ImportError:  # FL's interpreter may ship without it
    _json = None

PROTOCOL_VERSION = 1

SYSEX_START = 0xF0
SYSEX_END = 0xF7
HEADER = (0xF0, 0x7D, 0x46, 0x4C)

T_REQUEST = 0x01
T_RESPONSE = 0x02
T_EVENT = 0x03
T_ERROR = 0x04
T_PING = 0x05  # daemon -> FL is ping, FL -> daemon is pong

MAX_PACKED_PER_FRAME = 240
RAW_PER_FRAME = MAX_PACKED_PER_FRAME // 8 * 7  # 210 raw bytes pack to exactly 240
MAX_CHUNKS = 127
MAX_REQ_ID = 0x3FFF


class WireError(ValueError):
    pass


# ── 8-to-7 packing ─────────────────────────────────────────────────────────
# Each group of up to 7 raw bytes becomes 1 header byte holding their high
# bits (bit i = high bit of byte i), followed by the bytes with bit 7 cleared.


def pack7(data: bytes) -> bytes:
    out = bytearray()
    for start in range(0, len(data), 7):
        group = data[start : start + 7]
        msbs = 0
        for i, b in enumerate(group):
            if b & 0x80:
                msbs |= 1 << i
        out.append(msbs)
        for b in group:
            out.append(b & 0x7F)
    return bytes(out)


def unpack7(data: bytes) -> bytes:
    out = bytearray()
    for start in range(0, len(data), 8):
        group = data[start : start + 8]
        if len(group) < 2:
            raise WireError("truncated 7-bit group")
        msbs = group[0]
        for i, b in enumerate(group[1:]):
            if b & 0x80:
                raise WireError("payload byte has bit 7 set")
            out.append(b | (0x80 if msbs & (1 << i) else 0))
    return bytes(out)


# ── JSON (with a fallback for interpreters that lack the json module) ──────


def dumps(obj: object) -> str:
    if _json is not None:
        return _json.dumps(obj, separators=(",", ":"), ensure_ascii=False)
    return _dump(obj)


def loads(text: str) -> object:
    if _json is not None:
        return _json.loads(text)
    return _Parser(text).parse()


_ESCAPES = {
    '"': '\\"',
    "\\": "\\\\",
    "\n": "\\n",
    "\r": "\\r",
    "\t": "\\t",
    "\b": "\\b",
    "\f": "\\f",
}


def _dump_str(s: str) -> str:
    out: list[str] = []
    for ch in s:
        if ch in _ESCAPES:
            out.append(_ESCAPES[ch])
        elif ord(ch) < 0x20:
            out.append(f"\\u{ord(ch):04x}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _dump(obj: object) -> str:
    if obj is None:
        return "null"
    if obj is True:
        return "true"
    if obj is False:
        return "false"
    if isinstance(obj, int):
        return str(obj)
    if isinstance(obj, float):
        if obj != obj or obj in (float("inf"), float("-inf")):
            raise WireError("NaN/Infinity can't be encoded")
        return repr(obj)
    if isinstance(obj, str):
        return _dump_str(obj)
    if isinstance(obj, (list, tuple)):
        return "[" + ",".join(_dump(x) for x in obj) + "]"  # pyright: ignore[reportUnknownArgumentType, reportUnknownVariableType]
    if isinstance(obj, dict):
        items: list[str] = []
        for k, v in obj.items():  # pyright: ignore[reportUnknownVariableType]
            if not isinstance(k, str):
                raise WireError("object keys must be strings")
            items.append(_dump_str(k) + ":" + _dump(v))  # pyright: ignore[reportUnknownArgumentType]
        return "{" + ",".join(items) + "}"
    raise WireError(f"can't encode {type(obj).__name__}")


class _Parser:
    def __init__(self, text: str) -> None:
        self.s = text
        self.i = 0

    def parse(self) -> object:
        value = self._value()
        self._ws()
        if self.i != len(self.s):
            raise WireError("trailing data in JSON")
        return value

    def _ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n":
            self.i += 1

    def _value(self) -> object:
        self._ws()
        if self.i >= len(self.s):
            raise WireError("unexpected end of JSON")
        ch = self.s[self.i]
        if ch == "{":
            return self._object()
        if ch == "[":
            return self._array()
        if ch == '"':
            return self._string()
        for word, val in (("true", True), ("false", False), ("null", None)):
            if self.s.startswith(word, self.i):
                self.i += len(word)
                return val
        return self._number()

    def _object(self) -> dict[str, object]:
        self.i += 1
        out: dict[str, object] = {}
        self._ws()
        if self.s[self.i : self.i + 1] == "}":
            self.i += 1
            return out
        while True:
            self._ws()
            if self.s[self.i : self.i + 1] != '"':
                raise WireError("expected string key in JSON")
            key = self._string()
            self._ws()
            if self.s[self.i : self.i + 1] != ":":
                raise WireError("expected ':' in JSON")
            self.i += 1
            out[key] = self._value()
            self._ws()
            ch = self.s[self.i : self.i + 1]
            self.i += 1
            if ch == "}":
                return out
            if ch != ",":
                raise WireError("expected ',' or '}' in JSON")

    def _array(self) -> list[object]:
        self.i += 1
        out: list[object] = []
        self._ws()
        if self.s[self.i : self.i + 1] == "]":
            self.i += 1
            return out
        while True:
            out.append(self._value())
            self._ws()
            ch = self.s[self.i : self.i + 1]
            self.i += 1
            if ch == "]":
                return out
            if ch != ",":
                raise WireError("expected ',' or ']' in JSON")

    def _string(self) -> str:
        self.i += 1
        out: list[str] = []
        simple = {
            '"': '"',
            "\\": "\\",
            "/": "/",
            "b": "\b",
            "f": "\f",
            "n": "\n",
            "r": "\r",
            "t": "\t",
        }
        while True:
            if self.i >= len(self.s):
                raise WireError("unterminated string in JSON")
            ch = self.s[self.i]
            self.i += 1
            if ch == '"':
                return "".join(out)
            if ch != "\\":
                out.append(ch)
                continue
            esc = self.s[self.i : self.i + 1]
            self.i += 1
            if esc in simple:
                out.append(simple[esc])
            elif esc == "u":
                code = int(self.s[self.i : self.i + 4], 16)
                self.i += 4
                if 0xD800 <= code < 0xDC00 and self.s[self.i : self.i + 2] == "\\u":
                    low = int(self.s[self.i + 2 : self.i + 6], 16)
                    self.i += 6
                    code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00)
                out.append(chr(code))
            else:
                raise WireError("bad escape in JSON")

    def _number(self) -> int | float:
        start = self.i
        while self.i < len(self.s) and self.s[self.i] in "+-0123456789.eE":
            self.i += 1
        token = self.s[start : self.i]
        if not token:
            raise WireError("unexpected character in JSON")
        if any(c in token for c in ".eE"):
            return float(token)
        return int(token)


# ── Frames ─────────────────────────────────────────────────────────────────


def encode(msg_type: int, req_id: int, payload: object = None) -> list[bytes]:
    """Encode one message as one or more SysEx frames."""
    if not 0 <= req_id <= MAX_REQ_ID:
        raise WireError("reqId out of range")
    raw = b"" if payload is None else dumps(payload).encode("utf-8")
    slices = [raw[i : i + RAW_PER_FRAME] for i in range(0, len(raw), RAW_PER_FRAME)] or [b""]
    if len(slices) > MAX_CHUNKS:
        raise WireError(f"payload too large ({len(raw)} bytes)")
    frames: list[bytes] = []
    for n, part in enumerate(slices):
        head = bytes(
            [*HEADER, PROTOCOL_VERSION, msg_type, req_id >> 7, req_id & 0x7F, n, len(slices)]
        )
        frames.append(head + pack7(part) + bytes([SYSEX_END]))
    return frames


class Frame:
    __slots__ = ("chunk", "chunks", "data", "msg_type", "req_id", "version")

    def __init__(
        self, version: int, msg_type: int, req_id: int, chunk: int, chunks: int, data: bytes
    ) -> None:
        self.version = version
        self.msg_type = msg_type
        self.req_id = req_id
        self.chunk = chunk
        self.chunks = chunks
        self.data = data  # raw (unpacked) slice of the JSON payload


def is_ours(sysex: bytes) -> bool:
    return len(sysex) >= 4 and tuple(sysex[:4]) == HEADER


def decode_frame(sysex: bytes) -> Frame:
    if not is_ours(sysex):
        raise WireError("not a FruityLang frame")
    if len(sysex) < 11 or sysex[-1] != SYSEX_END:
        raise WireError("truncated frame")
    ver, msg_type, hi, lo, chunk, chunks = sysex[4:10]
    if chunks < 1 or chunk >= chunks:
        raise WireError("bad chunk header")
    return Frame(ver, msg_type, (hi << 7) | lo, chunk, chunks, unpack7(bytes(sysex[10:-1])))


class Reassembler:
    """Collects chunks per (type, reqId) and yields whole messages."""

    def __init__(self) -> None:
        self._parts: dict[tuple[int, int], list[bytes | None]] = {}

    def feed(self, sysex: bytes) -> tuple[int, int, int, object] | None:
        """Feed one frame. Returns (version, type, reqId, payload) once complete."""
        f = decode_frame(sysex)
        key = (f.msg_type, f.req_id)
        if f.chunks == 1:
            self._parts.pop(key, None)
            return f.version, f.msg_type, f.req_id, _payload(f.data)
        parts = self._parts.get(key)
        if parts is None or len(parts) != f.chunks or f.chunk == 0:
            parts = self._parts[key] = _empty_parts(f.chunks)
        parts[f.chunk] = f.data
        if any(p is None for p in parts):
            return None
        del self._parts[key]
        return f.version, f.msg_type, f.req_id, _payload(b"".join(p for p in parts if p))

    def pending(self) -> int:
        return len(self._parts)


def _empty_parts(n: int) -> list[bytes | None]:
    return [None] * n


def _payload(raw: bytes) -> object:
    if not raw:
        return None
    return loads(raw.decode("utf-8"))
