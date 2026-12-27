"""Windows' own "choose a folder" box."""

# pyright: basic
from __future__ import annotations

import ctypes
import sys
import threading
import uuid

_busy = threading.Lock()


def folder(title: str) -> str:
    """Where the user points, or "" when they change their mind. Waits for them."""
    if sys.platform == "darwin":
        from fruitylang import mac

        if not _busy.acquire(blocking=False):
            raise ValueError("The box to choose a folder is open already")
        try:
            return mac.choose_folder(title)
        finally:
            _busy.release()
    if sys.platform != "win32":
        raise ValueError("Drop the songs into the crate instead")
    if not _busy.acquire(blocking=False):
        raise ValueError("The box to choose a folder is open already")
    try:
        got: list[str] = []
        t = threading.Thread(target=lambda: got.append(_ask(title)))  # COM wants a thread its way
        t.start()
        t.join()
        return got[0] if got else ""
    finally:
        _busy.release()


def _ask(title: str) -> str:
    ole, user = ctypes.oledll.ole32, ctypes.windll.user32
    user.GetForegroundWindow.restype = ctypes.c_void_p
    owner = user.GetForegroundWindow()
    ole.CoInitializeEx(None, 2)

    def call(at: ctypes.c_void_p, n: int, *args: object, kinds: tuple[object, ...]) -> int:
        table = ctypes.cast(at, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        return ctypes.WINFUNCTYPE(ctypes.c_long, ctypes.c_void_p, *kinds)(table[n])(at, *args)  # pyright: ignore

    def ident(text: str) -> ctypes.Array[ctypes.c_char]:
        return ctypes.create_string_buffer(uuid.UUID(text).bytes_le, 16)

    box, item, name = ctypes.c_void_p(), ctypes.c_void_p(), ctypes.c_void_p()
    try:
        ole.CoCreateInstance(
            ident("DC1C5A9C-E88A-4DDE-A5A1-60F82A20AEF7"), None, 1,
            ident("42F85136-DB7E-439C-85F1-E4075D135FC8"), ctypes.byref(box),
        )  # fmt: skip
        had = ctypes.c_uint32()
        call(box, 10, ctypes.byref(had), kinds=(ctypes.c_void_p,))
        # folders, real ones, that exist
        call(box, 9, had.value | 0x20 | 0x40 | 0x800, kinds=(ctypes.c_uint32,))
        call(box, 17, title, kinds=(ctypes.c_wchar_p,))
        if call(box, 3, owner, kinds=(ctypes.c_void_p,)) != 0:
            return ""
        if call(box, 20, ctypes.byref(item), kinds=(ctypes.c_void_p,)) != 0:
            return ""
        if call(item, 5, 0x80058000, ctypes.byref(name),
                kinds=(ctypes.c_uint32, ctypes.c_void_p)) != 0:  # fmt: skip
            return ""
        return ctypes.wstring_at(name.value) if name.value else ""
    finally:
        if name.value:
            ole.CoTaskMemFree(name)
        for o in (item, box):
            if o.value:
                call(o, 2, kinds=())
        ole.CoUninitialize()
