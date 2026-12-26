"""FruityLang for Android in a browser on this PC: the same page, the same sound core, no phone.

    python tools/mobile_dev.py [port] [--loud]

The core runs in real time and its sound goes nowhere, unless you say --loud.
"""

from __future__ import annotations

import base64
import ctypes as C
import json
import re
import sys
import threading
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP, OUT = ROOT / "mobile" / "app", ROOT / "build" / "mobile" / "files"
RATE, BLOCK = 48000, 480


class Core:
    def __init__(self, loud: bool) -> None:
        d = self.d = C.CDLL(str(ROOT / "build" / "mobile" / "pocket.dll"))
        for name in ("catalog", "knobs", "read", "text"):
            getattr(d, "pk_" + name).restype = C.c_char_p
        d.pk_progress.restype, d.pk_tap.restype = C.c_float, C.c_double
        d.pk_open.argtypes = [C.c_double, C.c_int]
        d.pk_timeline.argtypes = [C.c_char_p, C.c_int, C.c_double]
        d.pk_play.argtypes = [C.c_double]
        d.pk_sound.argtypes = [C.c_int, C.c_int, C.c_int, C.c_char_p]
        d.pk_mix.argtypes = [C.c_int, C.c_int, C.c_float]
        d.pk_set.argtypes = [C.c_int, C.c_float]
        d.pk_tap.argtypes = [C.c_int, C.c_int, C.c_float]
        d.pk_turn.argtypes = d.pk_text.argtypes = [C.c_int, C.c_int, C.c_int, C.c_float]
        d.pk_bounce.argtypes = [C.c_char_p, C.c_char_p, C.c_double, C.c_int, C.c_int]
        self.file, self.peak = "", 0.0
        d.pk_open(RATE, 2)
        threading.Thread(target=self.loud if loud else self.quiet, daemon=True).start()

    def quiet(self) -> None:
        l, r = (C.c_float * BLOCK)(), (C.c_float * BLOCK)()
        at = time.perf_counter()
        while True:
            self.d.pk_process(l, r, BLOCK)
            at += BLOCK / RATE
            time.sleep(max(0, at - time.perf_counter()))
            if at < time.perf_counter() - 0.5:
                at = time.perf_counter()

    def loud(self) -> None:
        import numpy as np
        import sounddevice as sd

        l, r = np.zeros(BLOCK, np.float32), np.zeros(BLOCK, np.float32)
        to = C.POINTER(C.c_float)
        with sd.OutputStream(RATE, BLOCK, channels=2, dtype="float32") as out:
            while True:
                self.d.pk_process(l.ctypes.data_as(to), r.ctypes.data_as(to), BLOCK)
                out.write(np.stack([l, r], 1).copy())

    def bounce(self, text: str, name: str, kind: str, tracks: str) -> None:
        OUT.mkdir(parents=True, exist_ok=True)
        ext = {"wav": "wav", "m4a": "wav", "stems": "zip"}[kind]
        self.file = ""
        self.d.pk_progress()

        def go() -> None:
            path = OUT / f"{name}.{ext}"
            if kind == "stems":
                for one in tracks.split(","):
                    slot, who = one.split(":")
                    self.d.pk_bounce(
                        text.encode(), str(OUT / f"{name} {who}.wav").encode(), 3, 24, int(slot)
                    )
            else:
                self.d.pk_bounce(text.encode(), str(path).encode(), 3, 24, -1)
            self.file = str(path)

        threading.Thread(target=go, daemon=True).start()

    def call(self, name: str, *a: object) -> str:
        if name == "many":
            for one in a:
                self.call(*one)  # type: ignore[misc]
            return ""
        if name == "frame":
            v = (C.c_float * 64)()
            return ",".join(f"{x:.5g}" for x in v[: self.d.pk_frame(v)])
        if name == "bounce":
            return self.bounce(*a) or ""  # type: ignore[arg-type,func-returns-value]
        if name == "progress":
            p = self.d.pk_progress()
            return f"{p:.3f}|{self.file if p >= 1 else ''}"
        if name == "give":
            OUT.mkdir(parents=True, exist_ok=True)
            path = OUT / re.sub(r'[\\/:*?"<>|]', " ", str(a[0]))
            path.write_bytes(base64.b64decode(str(a[2])))
            return str(path)
        if name in ("ready", "send", "keep", "open", "awake", "buzz"):
            return ""
        got = getattr(self.d, "pk_" + name)(*[x.encode() if isinstance(x, str) else x for x in a])
        return got.decode() if isinstance(got, bytes) else str(got)


class Page(SimpleHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    core: Core
    lock = threading.Lock()  # as on the phone: one caller at a time

    def __init__(self, *a, **k) -> None:
        super().__init__(*a, directory=str(APP), **k)

    def do_GET(self) -> None:
        test = ROOT / "build" / "mobile" / self.path[1:]
        if (
            self.path.startswith("/test-") and test.is_file()
        ):  # a check of its own, never in the app
            data = test.read_bytes()
            self.send_response(200)
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
        else:
            super().do_GET()

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        try:
            with self.lock:
                got, code = self.core.call(*body).encode(), 200
        except Exception as e:
            print(body[:4], repr(e), flush=True)
            got, code = repr(e).encode(), 500
        self.send_response(code)
        self.send_header("Content-Length", str(len(got)))
        self.end_headers()
        self.wfile.write(got)

    def end_headers(self) -> None:
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def log_message(self, *_: object) -> None:
        pass


if __name__ == "__main__":
    port = next((int(x) for x in sys.argv[1:] if x.isdigit()), 47990)
    Page.core = Core("--loud" in sys.argv)
    print(f"http://localhost:{port}", flush=True)
    ThreadingHTTPServer(("127.0.0.1", port), Page).serve_forever()
