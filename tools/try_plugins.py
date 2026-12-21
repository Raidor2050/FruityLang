"""Load every plugin the way FL Studio does, and take a picture of its window.

python tools/try_plugins.py                    # all of them -> build/plugins/try/*.png
python tools/try_plugins.py langlibrary 760,45 # one, after clicking there
"""

from __future__ import annotations

import ctypes
import json
import os
import struct
import subprocess
import sys
import zlib
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import build_plugins as b
import numpy as np

HERE = b.OUT / "try"
MARK = b"LANGPICK:"


def host() -> Path:
    exe, src = HERE / "try.exe", b.ROOT / "plugins" / "test" / "try.cpp"
    if not exe.exists() or exe.stat().st_mtime < src.stat().st_mtime:
        env = b.tools()
        cl = next(
            Path(d) / "cl.exe"
            for d in (env.get("Path") or env["PATH"]).split(";")
            if (Path(d) / "cl.exe").is_file()
        )
        done = subprocess.run(
            [
                str(cl),
                "/nologo",
                "/O2",
                "/EHsc",
                "/std:c++20",
                "/DNOMINMAX",
                "/utf-8",
                str(src),
                f"/Fo{HERE}\\",
                f"/Fe{exe}",
                "/link",
                "user32.lib",
                "gdi32.lib",
            ],
            env=env,
            cwd=HERE,
            capture_output=True,
            text=True,
        )
        if done.returncode:
            raise SystemExit(done.stdout + done.stderr)
    return exe


def to_png(bmp: Path) -> None:
    raw = bmp.read_bytes()
    w, h = struct.unpack("<ii", raw[18:26])
    px = np.frombuffer(raw, np.uint8, w * h * 4, 54).reshape(h, w, 4)[::-1, :, 2::-1]
    rows = np.concatenate([np.zeros((h, 1), np.uint8), px.reshape(h, w * 3)], axis=1).tobytes()
    part = lambda n, d: struct.pack(">I", len(d)) + n + d + struct.pack(">I", zlib.crc32(n + d))  # noqa: E731
    bmp.with_suffix(".png").write_bytes(
        b"\x89PNG\r\n\x1a\n"
        + part(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
        + part(b"IDAT", zlib.compress(rows, 4))
        + part(b"IEND", b"")
    )


def main() -> int:
    HERE.mkdir(parents=True, exist_ok=True)
    dll = ctypes.CDLL(str(b.DLL))
    dll.lang_describe.restype = ctypes.c_char_p
    plugs = json.loads(dll.lang_describe().decode("utf-8"))["plugins"]
    raw, exe = b.DLL.read_bytes(), host()
    at = raw.index(MARK) + len(MARK)
    only, clicks = sys.argv[1:2], sys.argv[2:]

    def one(i: int) -> tuple[bool, str]:
        name = plugs[i]["id"]
        mine, pic = HERE / f"{name}.vst3", HERE / f"{name}.bmp"
        mine.write_bytes(raw[:at] + b"%02d" % i + raw[at + 2 :])
        done = subprocess.run(
            [str(exe), str(mine), str(pic), *clicks],
            capture_output=True,
            text=True,
            timeout=60,
            env={**os.environ, "FRUITYLANG_RECORDINGS": str(HERE)},
        )
        if pic.exists():
            to_png(pic)
        return done.returncode == 0, (
            done.stdout + done.stderr
        ).strip() or f"{name}: it crashed ({done.returncode:#x})"

    with ThreadPoolExecutor(3) as pool:
        said = list(
            pool.map(
                one, [i for i, p in enumerate(plugs) if not only or p["id"] in only[0].split(",")]
            )
        )
    for _, text in said:
        print(text)
    return 0 if all(ok for ok, _ in said) else 1


if __name__ == "__main__":
    sys.exit(main())
