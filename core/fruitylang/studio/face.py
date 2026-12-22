"""Where a face is in a small grey picture: Windows' own face finder, on this computer.

The Create and 3D tabs move their picture with your head. The page takes a camera frame down to a
few thousand grey dots and asks here a few times a second; in between it follows the face itself.
Windows.Media.FaceAnalysis does the finding, reached through pythonnet, which the Studio's window
already brings. Nothing is downloaded, and no picture is kept, written or sent anywhere.
"""

# pyright: basic
from __future__ import annotations

import importlib
import logging
import sys
import threading
from typing import Any

log = logging.getLogger("fruitylang.face")

RUNTIME = (
    "System.Runtime.WindowsRuntime, Version=4.0.0.0, Culture=neutral, "
    "PublicKeyToken=b77a5c561934e089"
)
WINDOWS = ", Windows, ContentType=WindowsRuntime"
SMALLEST, LARGEST = 32, 640  # dots wide


class _Finder:
    """Windows' FaceDetector. Made once; one picture at a time."""

    def __init__(self) -> None:
        importlib.import_module("clr")
        self.net: Any = importlib.import_module("System")
        reflection: Any = importlib.import_module("System.Reflection")
        self.many: Any = importlib.import_module("System.Collections").IEnumerable
        reflection.Assembly.Load(RUNTIME)
        kind = self.net.Type.GetType
        detector = kind("Windows.Media.FaceAnalysis.FaceDetector" + WINDOWS)
        bitmap = kind("Windows.Graphics.Imaging.SoftwareBitmap" + WINDOWS)
        dots = kind("Windows.Graphics.Imaging.BitmapPixelFormat" + WINDOWS)
        buffer = kind("Windows.Security.Cryptography.CryptographicBuffer" + WINDOWS)
        face = kind("Windows.Media.FaceAnalysis.DetectedFace" + WINDOWS)
        if None in (detector, bitmap, dots, buffer, face):
            raise RuntimeError("this Windows has no face finder")
        if not detector.GetProperty("IsSupported").GetValue(None):
            raise RuntimeError("Windows' face finder isn't supported here")
        tasks = kind("System.WindowsRuntimeSystemExtensions, " + RUNTIME)
        self.as_task = next(
            m for m in tasks.GetMethods()
            if m.Name == "AsTask" and m.IsGenericMethod and m.GetParameters().Length == 1
            and m.GetParameters()[0].ParameterType.Name == "IAsyncOperation`1"
        )  # fmt: skip
        self.box = face.GetProperty("FaceBox")
        self.to_buffer = buffer.GetMethod("CreateFromByteArray")
        self.to_bitmap = next(
            m for m in bitmap.GetMethods()
            if m.Name == "CreateCopyFromBuffer" and m.GetParameters().Length == 4
        )  # fmt: skip
        self.grey = self.net.Enum.Parse(dots, "Gray8")
        self.detect = next(
            m for m in detector.GetMethods()
            if m.Name == "DetectFacesAsync" and m.GetParameters().Length == 1
        )  # fmt: skip
        self.found = self.detect.ReturnType.GetGenericArguments()[0]
        self.detector = self._wait(detector.GetMethod("CreateAsync").Invoke(None, None), detector)

    def _args(self, *a: Any) -> Any:
        return self.net.Array[self.net.Object](list(a))

    def _wait(self, operation: Any, kind: Any) -> Any:
        make = self.as_task.MakeGenericMethod(self.net.Array[self.net.Type]([kind]))
        task = make.Invoke(None, self._args(operation))
        if not task.Wait(3000):
            raise TimeoutError("Windows' face finder didn't answer")
        return task.GetType().GetProperty("Result").GetValue(task)

    def faces(self, grey: bytes, wide: int, high: int) -> list[tuple[int, int, int, int]]:
        net = self.net
        buffer = self.to_buffer.Invoke(None, self._args(net.Array[net.Byte](grey)))
        size = (net.Int32(wide), net.Int32(high))
        bitmap = self.to_bitmap.Invoke(None, self._args(buffer, self.grey, *size))
        try:
            looked = self.detect.Invoke(self.detector, self._args(bitmap))
            out = []
            for f in self.many(self._wait(looked, self.found)):
                box = self.box.GetValue(f)
                kind = box.GetType()
                x, y, w, h = (
                    int(kind.GetField(n).GetValue(box)) for n in ("X", "Y", "Width", "Height")
                )
                out.append((x, y, w, h))
            return out
        finally:
            bitmap.Dispose()


_lock = threading.Lock()
_finder: _Finder | None = None
_able: bool | None = None


def find(grey: bytes, wide: int) -> dict[str, Any]:
    """`grey`: one byte a dot, row by row. Faces come back as [x, y, width, height], each a part of
    the picture's width or height, the largest first. `able` is False where Windows can't look:
    the page then follows the colours of the face instead."""
    global _finder, _able
    if not SMALLEST <= wide <= LARGEST or not grey or len(grey) % wide:
        raise ValueError("that isn't a grey picture")
    high = len(grey) // wide
    if not SMALLEST <= high <= LARGEST:
        raise ValueError("that isn't a grey picture")
    with _lock:
        if _able is None:
            try:
                if sys.platform != "win32":
                    raise RuntimeError("only Windows has it")
                _finder, _able = _Finder(), True
            except Exception as e:
                log.info("no face finder: %s", e)
                _able = False
        if not _able or _finder is None:
            return {"able": False, "faces": []}
        try:
            boxes = _finder.faces(grey, wide, high)
        except Exception as e:
            log.warning("the face finder stopped: %s", e)
            _finder, _able = None, False
            return {"able": False, "faces": []}
    boxes.sort(key=lambda b: -b[2] * b[3])
    return {
        "able": True,
        "faces": [[x / wide, y / high, w / wide, h / high] for x, y, w, h in boxes],
    }
