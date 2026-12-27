"""Build the standalone FruityLang executable with PyInstaller.

    cd core
    uv run python ../tools/build_exe.py            # -> dist/FruityLang.exe

One file holds the console (double-click), the `fruity` CLI (any arguments)
and the daemon (`--daemon`, started by the CLI). The FL-side scripts ship
inside it, so `FruityLang.exe setup` installs them without the source tree.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "core"
# FRUITY_DIST: another folder, so a FruityLang.exe that is open isn't replaced under itself
DIST = Path(os.environ.get("FRUITY_DIST") or ROOT / "dist")
WORK = ROOT / "build" / "pyinstaller"
SEP = ";" if sys.platform == "win32" else ":"


def _png(size: int) -> bytes:
    """A Pulp 'juice' disc with a lime dot (the link light), drawn without any image library."""
    import struct
    import zlib

    juice, lime = (0xFF, 0x8A, 0x3D), (0xB6, 0xF3, 0x6A)
    c, r = (size - 1) / 2, size * 0.46
    rows = bytearray()
    for y in range(size):
        rows.append(0)
        for x in range(size):
            d = ((x - c) ** 2 + (y - c) ** 2) ** 0.5
            dot = ((x - size * 0.68) ** 2 + (y - size * 0.32) ** 2) ** 0.5
            if dot < size * 0.12:
                rows += bytes((*lime, 255))
            elif d < r:
                alpha = 255 if d < r - 1 else int(255 * (r - d))
                rows += bytes((*juice, max(alpha, 0)))
            else:
                rows += b"\0\0\0\0"

    def chunk(kind: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
        )

    ihdr = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(bytes(rows)))
        + chunk(b"IEND", b"")
    )


def write_icon(path: Path) -> Path:
    """Windows .ico holding PNG frames (16-256 px)."""
    import struct

    sizes = (16, 32, 48, 256)
    images = [_png(s) for s in sizes]
    header = struct.pack("<HHH", 0, 1, len(sizes))
    offset = 6 + 16 * len(sizes)
    entries = b""
    for s, img in zip(sizes, images, strict=True):
        dim = 0 if s == 256 else s
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(img), offset)
        offset += len(img)
    path.write_bytes(header + entries + b"".join(images))
    return path


NOTICE = (
    "MIT licence. Not affiliated with Image-Line. FL Studio is a trademark of Image-Line Software."
)


def write_version_file(path: Path, version: str) -> Path:
    nums = [*version.split("."), "0", "0", "0"][:4]
    tup = ", ".join(str(int(n)) for n in nums)
    path.write_text(
        f"""VSVersionInfo(
  ffi=FixedFileInfo(filevers=({tup}), prodvers=({tup}), mask=0x3f, flags=0x0, OS=0x40004,
                    fileType=0x1, subtype=0x0, date=(0, 0)),
  kids=[
    StringFileInfo([StringTable('040904B0', [
      StringStruct('ProductName', 'FruityLang'),
      StringStruct('FileDescription', 'FruityLang: natural-language companion for FL Studio'),
      StringStruct('FileVersion', '{version}'),
      StringStruct('ProductVersion', '{version}'),
      StringStruct('OriginalFilename', 'FruityLang.exe'),
      StringStruct('LegalCopyright', '{NOTICE}'),
    ])]),
    VarFileInfo([VarStruct('Translation', [1033, 1200])])
  ]
)
""",
        encoding="utf-8",
    )
    return path


def main() -> int:
    entry = WORK / "fruitylang_entry.py"
    WORK.mkdir(parents=True, exist_ok=True)
    entry.write_text("from fruitylang.launcher import main\n\nmain()\n", encoding="utf-8")
    sys.path.insert(0, str(CORE))
    from fruitylang import __version__

    icon = write_icon(WORK / "fruitylang.ico")
    version_file = write_version_file(WORK / "version_info.txt", __version__)
    fl_dir = ROOT / "fl" / "Hardware" / "FruityLang"
    sound = ROOT / "build" / "plugins" / "FruityLangSound.dll"
    ears = sound.with_name("FruityLangEars.dll")
    if not (sound.is_file() and ears.is_file()):
        print("build the plugins first: python tools/build_plugins.py, and again with: ears")
        return 1
    speech = CORE / ".venv" / "Lib" / "site-packages" / "sherpa_onnx" / "lib"
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        # it unpacks into FruityLang's own folder, which can be on another drive (keeping.py)
        "--runtime-tmpdir",
        r"%USERPROFILE%\FruityLang\cache\app",
        "--console",
        "--name",
        "FruityLang",
        "--icon",
        str(icon),
        "--version-file",
        str(version_file),
        "--distpath",
        str(DIST),
        "--workpath",
        str(WORK),
        "--specpath",
        str(WORK),
        "--paths",
        str(CORE),
        # FL-side files, where fl_files.hardware_dir() looks first in a packaged build
        "--add-data",
        f"{fl_dir / 'device_FruityLang.py'}{SEP}fruitylang/_fl",
        "--add-data",
        f"{fl_dir / 'fruity_wire.py'}{SEP}fruitylang/_fl",
        "--add-data",
        f"{CORE / 'fruitylang' / 'dsl' / 'grammar.lark'}{SEP}fruitylang/dsl",
        # the Studio UI (served by the daemon at /studio)
        "--add-data",
        f"{CORE / 'fruitylang' / 'studio' / 'web'}{SEP}fruitylang/studio/web",
        "--add-data",
        f"{CORE / 'fruitylang' / 'studio' / 'pools.json'}{SEP}fruitylang/studio",
        "--add-data",
        f"{CORE / 'fruitylang' / 'studio' / 'art.json'}{SEP}fruitylang/studio",
        "--add-data",
        f"{CORE / 'fruitylang' / 'studio' / 'stock.json'}{SEP}fruitylang/studio",
        "--add-data",
        f"{CORE / 'fruitylang' / 'studio' / 'loud.json'}{SEP}fruitylang/studio",
        "--add-data",
        f"{CORE / 'fruitylang' / 'studio' / 'waves.json'}{SEP}fruitylang/studio",
        "--add-data",
        f"{CORE / 'fruitylang' / 'studio' / 'knowledge.txt'}{SEP}fruitylang/studio",
        "--add-data",  # the songs the genres start with, and how they sound
        f"{CORE / 'fruitylang' / 'studio' / 'scores.txt'}{SEP}fruitylang/studio",
        "--add-data",  # the sounds picked for each genre, and the templates
        f"{CORE / 'fruitylang' / 'studio' / 'shelves.txt'}{SEP}fruitylang/studio",
        "--add-data",
        f"{CORE / 'fruitylang' / 'studio' / 'temps.txt'}{SEP}fruitylang/studio",
        "--add-data",  # the analyzer's quick ear
        f"{CORE / 'fruitylang' / 'studio' / 'notes_net.npz'}{SEP}fruitylang/studio",
        "--add-data",
        f"{CORE / 'fruitylang' / 'studio' / 'hear'}{SEP}fruitylang/studio/hear",
        # FruityLang's own plugins, played in the app (tools/build_plugins.py makes it)
        "--add-binary",
        f"{sound}{SEP}fruitylang/studio/sound",
        "--add-binary",  # what listens to songs for the Mix/DJ tab (build_plugins.py ears)
        f"{ears}{SEP}fruitylang/studio/sound",
        "--collect-all",
        "soundfile",
        # live speech: its two files side by side, or Windows' own, older onnxruntime is taken.
        # The rest of the package is for C programs
        "--collect-submodules",
        "sherpa_onnx",
        "--add-data",
        f"{ROOT / 'docs' / 'third-party.md'}{SEP}fruitylang/licences",
        "--add-data",
        f"{next(speech.parents[1].glob('sherpa_onnx-*.dist-info'))}{SEP}fruitylang/licences/sherpa",
        *[
            x
            for f in sorted(Path(speech).glob("*"))
            if f.name.startswith(("_sherpa_onnx", "onnxruntime"))
            for x in ("--add-binary", f"{f}{SEP}sherpa_onnx/lib")
        ],
        # lazily imported modules PyInstaller can't see
        "--collect-submodules",
        "fruitylang",
        "--collect-submodules",
        "uvicorn",
        "--collect-submodules",
        "websockets",
        "--collect-all",
        "webview",
        "--collect-data",
        "lark",
        *([] if sys.platform == "win32" else ["--hidden-import", "rtmidi"]),
        # dev-only packages that would only add weight
        "--exclude-module",
        "pytest",
        "--exclude-module",
        "pyright",
        "--exclude-module",
        "build_lib",
        str(entry),
    ]
    made = DIST / "FruityLang.exe"
    if sys.platform == "win32" and made.exists():
        # it may be running: Windows lets a running exe be renamed, just not replaced
        for n in range(9):
            aside = DIST / f"FruityLang.old{n or ''}.exe"
            try:
                aside.unlink(missing_ok=True)
                made.rename(aside)
                break
            except OSError:
                continue
    print("building FruityLang.exe ...", flush=True)
    result = subprocess.run(args, cwd=CORE, check=False)
    if result.returncode:
        return result.returncode
    exe = DIST / ("FruityLang.exe" if sys.platform == "win32" else "FruityLang")
    shutil.rmtree(WORK / "FruityLang", ignore_errors=True)
    print(f"built {exe} ({exe.stat().st_size / 1e6:.1f} MB)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
