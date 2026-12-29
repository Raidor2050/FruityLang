"""Build the standalone FruityLang executable with PyInstaller.

    cd core
    uv run python ../tools/build_exe.py            # -> dist/FruityLang.exe

The program is small and has a folder of parts beside it, so it starts at once
(fruitylang/folder.py). What is published is one file that brings both: the
carrier (fruitylang/carrier.py). The program holds the Studio, the `fruity` CLI
(any arguments) and the daemon (`--daemon`). The FL-side scripts ship inside it,
so `FruityLang.exe setup` installs them without the source tree.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import sysconfig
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


def write_icns(path: Path) -> Path:
    """The same picture for a Mac: PNGs of 128 to 1024 px."""
    import struct

    parts = b"".join(
        name + struct.pack(">I", len(p) + 8) + p
        for name, size in ((b"ic07", 128), (b"ic08", 256), (b"ic09", 512), (b"ic10", 1024))
        for p in (_png(size),)
    )
    path.write_bytes(b"icns" + struct.pack(">I", len(parts) + 8) + parts)
    return path


ASKS = {
    "NSMicrophoneUsageDescription": "For recording your voice or an instrument, humming a tune, "
    "and saying what to make.",
    "NSCameraUsageDescription": "For looking around in the 3D view by moving your head. Nothing "
    "is recorded.",
    "NSAudioCaptureUsageDescription": "For the analyzer, matching a song by ear, and playing "
    "another app through the decks.",
}


def build_app(args: list[str], version: str) -> int:
    """FruityLang.app, a .dmg to install it from, and a .zip for updates."""
    import platform
    import plistlib

    shutil.rmtree(DIST, ignore_errors=True)
    if code := subprocess.run(args, cwd=CORE, check=False).returncode:
        return code
    app = DIST / "FruityLang.app"
    info = app / "Contents" / "Info.plist"
    plist = plistlib.loads(info.read_bytes())
    plist |= ASKS | {
        "CFBundleShortVersionString": version, "CFBundleVersion": version,
        "LSMinimumSystemVersion": "14.0", "NSHighResolutionCapable": True,
        "LSApplicationCategoryType": "public.app-category.music",
        "NSHumanReadableCopyright": "FruityLang. Not affiliated with Image-Line.",
        # its own pages come from this Mac, over http
        "NSAppTransportSecurity": {"NSAllowsLocalNetworking": True},
        "NSSupportsAutomaticGraphicsSwitching": True,
    }  # fmt: skip
    info.write_bytes(plistlib.dumps(plist))
    shutil.rmtree(DIST / "FruityLang", ignore_errors=True)

    def run(*cmd: str | Path) -> None:
        subprocess.run([str(c) for c in cmd], check=True)

    # signed by nobody: the Mac only runs programs on its own chip that are signed at all
    run("codesign", "--force", "--deep", "--sign", "-", app)
    run("codesign", "--verify", "--deep", "--strict", app)
    name = f"FruityLang-Mac-{platform.machine()}"
    run(
        "ditto",
        "-c",
        "-k",
        "--keepParent",
        "--zlibCompressionLevel",
        "9",
        app,
        DIST / f"{name}.zip",
    )
    room = WORK / "dmg"
    shutil.rmtree(room, ignore_errors=True)
    room.mkdir(parents=True)
    run("ditto", app, room / "FruityLang.app")
    (room / "Applications").symlink_to("/Applications")
    run("hdiutil", "create", "-volname", "FruityLang", "-srcfolder", room, "-ov", "-format", "ULFO",
        DIST / f"{name}.dmg")  # fmt: skip
    for f in sorted(DIST.glob(f"{name}.*")):
        print(f"built {f} ({f.stat().st_size / 1e6:.1f} MB)")
    return 0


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
    mac = sys.platform == "darwin"
    end = ".dylib" if mac else ".dll"
    sound = ROOT / "build" / "plugins" / f"FruityLangSound{end}"
    ears = sound.with_name(f"FruityLangEars{end}")
    if not (sound.is_file() and ears.is_file()):
        print("build the plugins first: python tools/build_plugins.py, and again with: ears")
        return 1
    speech = Path(sysconfig.get_paths()["purelib"]) / "sherpa_onnx" / "lib"
    args = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        *(
            # a Mac app is a folder: nothing to unpack, so it is there at once
            [
                "--windowed",
                "--osx-bundle-identifier",
                "app.fruitylang.studio",
                "--python-option",
                "X utf8_mode=1",
                "--icon",
                str(write_icns(WORK / "fruitylang.icns")),
            ]
            if mac
            else [
                "--contents-directory",
                f"FruityLang-{__version__}",
                "--console",
                "--icon",
                str(icon),
                "--version-file",
                str(version_file),
            ]
        ),
        "--name",
        "FruityLang",
        "--distpath",
        str(DIST if mac else WORK / "whole"),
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
        # what the Studio knows: sounds, songs, words, and the two small networks. All of it, so
        # nothing is forgotten when a file is added
        *[
            x
            for f in sorted((CORE / "fruitylang" / "studio").iterdir())
            if f.suffix in (".json", ".txt", ".npz")
            for x in ("--add-data", f"{f}{SEP}fruitylang/studio")
        ],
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
        "--add-data",
        f"{ROOT / 'docs' / 'third-party.md'}{SEP}fruitylang/licences",
        *[
            x
            for f in speech.parents[1].glob("sherpa_onnx-*.dist-info")
            for x in (
                "--add-data",
                f"{f}{SEP}fruitylang/licences/sherpa",
                "--collect-submodules",
                "sherpa_onnx",
            )
        ],
        *[
            x
            for f in sorted(Path(speech).glob("*"))
            if f.name.startswith(("_sherpa_onnx", "onnxruntime", "libonnxruntime"))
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
    if mac:
        return build_app(args, __version__)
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
    code = subprocess.run(args, cwd=CORE, check=False).returncode
    if code or (code := build_carrier(WORK / "whole" / "FruityLang", icon, version_file)):
        return code
    shutil.rmtree(WORK / "FruityLang", ignore_errors=True)
    print(f"built {made} ({made.stat().st_size / 1e6:.1f} MB)")
    return 0


def build_carrier(whole: Path, icon: Path, version_file: Path) -> int:
    """One file with the program and its parts in it, packed."""
    import tarfile

    payload = WORK / "FruityLang.tar.xz"
    parts = next(whole.glob("FruityLang-*"))
    with tarfile.open(payload, "w:xz", preset=6) as tar:
        tar.add(whole / "FruityLang.exe", "FruityLang.exe")
        for f in sorted(parts.rglob("*"), key=lambda f: (f.suffix, f.name)):
            if f.is_file():
                tar.add(f, f.relative_to(parts).as_posix())
    entry = WORK / "carrier_entry.py"
    entry.write_text(
        "import sys\n\nfrom fruitylang.carrier import main\n\nsys.exit(main())\n", encoding="utf-8"
    )
    leave = ("ssl", "_ssl", "_hashlib", "socket", "asyncio", "email", "http", "xml", "unittest",
             "multiprocessing", "numpy", "tkinter")  # fmt: skip
    cmd: list[str] = [
            sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--console",
            # it unpacks into FruityLang's own folder, which can be on another drive (keeping.py)
            "--runtime-tmpdir", r"%USERPROFILE%\FruityLang\cache\app",
            "--icon", str(icon), "--version-file", str(version_file), "--name", "FruityLang",
            "--distpath", str(DIST), "--workpath", str(WORK / "carrier"),
            "--specpath", str(WORK / "carrier"), "--paths", str(CORE),
            "--add-data", f"{payload}{SEP}fruitylang",
            *[x for name in leave for x in ("--exclude-module", name)],
            str(entry),
    ]  # fmt: skip
    return subprocess.run(cmd, cwd=CORE, check=False).returncode


if __name__ == "__main__":
    sys.exit(main())
