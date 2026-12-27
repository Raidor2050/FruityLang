"""Running an ONNX model with the engine that already comes with live speech (sherpa-onnx brings
onnxruntime.dll), through its C interface. Entries keep their place in its table for good, so the
numbers below hold for every later version."""

# pyright: basic
from __future__ import annotations

import ctypes as C
import importlib.util
import sys
from pathlib import Path
from typing import Any

import numpy as np

VERSION = 17  # of the interface: ONNX Runtime 1.17 and later
MESSAGE, ENV, SESSION, RUN, OPTIONS, OPTIMIZE, THREADS = 2, 3, 7, 9, 10, 23, 24
NO_PATTERN, NO_ARENA = 17, 19
TENSOR, DATA, MEMORY = 49, 51, 69
FREE_STATUS, FREE_SESSION, FREE_VALUE = 93, 95, 96
FLOAT = 1
MAC = sys.platform == "darwin"


def dll() -> Path | None:
    spec = importlib.util.find_spec("sherpa_onnx")
    for at in (spec.submodule_search_locations or []) if spec else []:
        name = "libonnxruntime*.dylib" if MAC else "onnxruntime.dll"
        for path in sorted((Path(at) / "lib").glob(name)):
            return path
    return None


class _Base(C.Structure):
    _fields_ = [("api", C.CFUNCTYPE(C.c_void_p, C.c_uint32)), ("version", C.c_void_p)]


class Model:
    """A model file with one sound in and one out."""

    def __init__(self, path: Path, threads: int, optimize: int = 0) -> None:
        at = dll()
        if at is None:
            raise RuntimeError("this build can't run models")
        lib = C.CDLL(str(at))
        lib.OrtGetApiBase.restype = C.POINTER(_Base)
        table = lib.OrtGetApiBase().contents.api(VERSION)
        if not table:
            raise RuntimeError("the model engine is too old")
        self.table = C.cast(table, C.POINTER(C.c_void_p))
        self.env, self.session, options = C.c_void_p(), C.c_void_p(), C.c_void_p()
        self._do(ENV, C.c_int(3), C.c_char_p(b"fruitylang"), C.byref(self.env))
        self._do(OPTIONS, C.byref(options))
        # 0, as it is: working the stem model over first took 4.6 GB, for no more speed
        self._do(OPTIMIZE, options, C.c_int(optimize))
        self._do(THREADS, options, C.c_int(threads))
        for lighter in (NO_PATTERN, NO_ARENA):  # memory goes back as soon as it isn't needed
            self._do(lighter, options)
        file = C.c_char_p(str(path).encode()) if MAC else C.c_wchar_p(str(path))
        self._do(SESSION, self.env, file, options, C.byref(self.session))
        self.memory = C.c_void_p()
        self._do(MEMORY, C.c_int(1), C.c_int(0), C.byref(self.memory))

    def _call(self, entry: int, result: Any, *args: Any) -> Any:
        kind = C.CFUNCTYPE(result, *(type(a) if isinstance(a, C._SimpleCData) else C.c_void_p
                                     for a in args))  # fmt: skip
        return kind(self.table[entry])(*args)

    def _do(self, entry: int, *args: Any) -> None:
        bad = self._call(entry, C.c_void_p, *args)
        if bad:
            text = self._call(MESSAGE, C.c_char_p, C.c_void_p(bad)) or b""
            self._call(FREE_STATUS, None, C.c_void_p(bad))
            raise RuntimeError(text.decode("utf-8", "replace")[:300])

    def run(self, x: Any, name: bytes, out: bytes, shape: tuple[int, ...]) -> Any:
        x = np.ascontiguousarray(x, np.float32)
        dims = (C.c_int64 * x.ndim)(*x.shape)
        given, got = C.c_void_p(), C.c_void_p()
        self._do(TENSOR, self.memory, C.c_void_p(x.ctypes.data), C.c_size_t(x.nbytes), dims,
                 C.c_size_t(x.ndim), C.c_int(FLOAT), C.byref(given))  # fmt: skip
        try:
            names, outs = (C.c_char_p * 1)(name), (C.c_char_p * 1)(out)
            values = (C.c_void_p * 1)(given)
            self._do(RUN, self.session, C.c_void_p(None), names, values, C.c_size_t(1), outs,
                     C.c_size_t(1), C.byref(got))  # fmt: skip
            data = C.c_void_p()
            self._do(DATA, got, C.byref(data))
            n = int(np.prod(shape))
            return (
                np.ctypeslib.as_array(C.cast(data, C.POINTER(C.c_float)), (n,))
                .reshape(shape)
                .copy()
            )
        finally:
            for v in (given, got):
                if v:
                    self._call(FREE_VALUE, None, v)
