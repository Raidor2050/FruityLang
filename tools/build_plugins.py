"""Build FruityLang's own plugins with Visual Studio's C++ compiler.

    python tools/build_plugins.py            # -> build/plugins/FruityLangSound.dll

One DLL holds all of them: FruityLang plays them with it, and installs a numbered copy of it for
each plugin as a .vst3 (see studio/suite.py). Nothing but the compiler is needed.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "plugins" / "src"
OUT = ROOT / "build" / "plugins"
DLL = OUT / "FruityLangSound.dll"
LIBS = [
    "user32",
    "gdi32",
    "ole32",
    "shell32",
    "d3d11",
    "dxgi",
    "d2d1",
    "dwrite",
    "d3dcompiler",
    "avrt",
    "winmm",
    "uuid",
    "advapi32",
]
CL = "/nologo /c /O2 /fp:fast /GL /MT /EHsc /std:c++20 /W3 /wd4244 /wd4305 /utf-8"
CL += " /DNDEBUG /D_CRT_SECURE_NO_WARNINGS /DNOMINMAX /DWIN32_LEAN_AND_MEAN"


def tools() -> dict[str, str]:
    """The compiler's environment, as its own batch file sets it up."""
    base = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files")) / "Microsoft Visual Studio"
    found = sorted(base.glob("20*/*/VC/Auxiliary/Build/vcvars64.bat"))
    if not found:
        raise SystemExit("Visual Studio with C++ is needed to build the plugins")
    said = subprocess.run(f'cmd /s /c ""{found[-1]}" >nul && set"', capture_output=True, text=True)
    return dict(line.split("=", 1) for line in said.stdout.splitlines() if "=" in line)


def build(sources: list[Path] | None = None, dll: Path = DLL) -> Path:
    env, out = tools(), dll.parent
    out.mkdir(parents=True, exist_ok=True)

    def run(*cmd: str | Path) -> None:
        done = subprocess.run(
            [str(c) for c in cmd], env=env, cwd=out, capture_output=True, text=True
        )
        said = [
            x
            for x in (done.stdout + done.stderr).splitlines()
            if x.strip() and not x.endswith((".cpp", "Generating code", "Finished generating code"))
        ]
        if said:
            print("\n".join(said))
        if done.returncode:
            raise SystemExit(f"{Path(str(cmd[0])).name} failed")

    files = sources or sorted(SRC.glob("*.cpp"))
    path = env.get("Path") or env.get("PATH", "")
    cl, link, rc = (
        next(Path(d) / f"{t}.exe" for d in path.split(";") if (Path(d) / f"{t}.exe").is_file())
        for t in ("cl", "link", "rc")
    )
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(lambda f: run(cl, *CL.split(), f"/Fo{out / f.stem}.obj", f), files))
    run(rc, "/nologo", f"/fo{out / 'files.res'}", SRC / "files.rc")
    if dll.exists():  # a running FruityLang may hold it: moved aside it can stay loaded
        for old in out.glob(f"{dll.stem}.old*.dll"):
            with contextlib.suppress(OSError):
                old.unlink()
        dll.replace(out / f"{dll.stem}.old{time.time_ns()}.dll")
    run(
        link,
        "/nologo",
        "/DLL",
        "/LTCG",
        "/OPT:REF",
        "/OPT:ICF",
        f"/OUT:{dll}",
        *(out / f"{f.stem}.obj" for f in files),
        out / "files.res",
        *(f"{x}.lib" for x in LIBS),
    )
    return dll


def build_ears() -> Path:
    """The listeners' own small library (plugins/ears), beside the other one."""
    env, src = tools(), ROOT / "plugins" / "ears" / "ears.cpp"
    out = OUT / "ears"
    out.mkdir(parents=True, exist_ok=True)
    dll = OUT / "FruityLangEars.dll"
    path = env.get("Path") or env.get("PATH", "")
    cl = next(Path(d) / "cl.exe" for d in path.split(";") if (Path(d) / "cl.exe").is_file())
    flags = [f for f in CL.split() if f != "/c"]
    done = subprocess.run(
        [str(cl), *flags, "/LD", str(src), f"/Fo{out}\\", "/link", "/LTCG", f"/OUT:{dll}"],
        env=env, cwd=out, capture_output=True, text=True,
    )  # fmt: skip
    if done.returncode:
        raise SystemExit(done.stdout + done.stderr)
    return dll


if __name__ == "__main__":
    if sys.argv[1:] == ["ears"]:
        print(build_ears())
        raise SystemExit
    made = build([Path(a).resolve() for a in sys.argv[1:]] or None)
    print(f"{made} ({made.stat().st_size / 1024:.0f} KB)")
