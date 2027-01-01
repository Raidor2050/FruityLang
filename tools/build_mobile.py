"""FruityLang for Android: its sound core for this PC (to try it out), and the app itself.

    python tools/build_mobile.py pc     # -> build/mobile/pocket.dll, for tools/mobile_dev.py
    python tools/build_mobile.py apk    # -> build/mobile/FruityLang.apk (needs the Android tools)

The instruments and effects are the desktop's own (plugins/src); mobile/native is the band around
them. There is no Gradle: the Android tools are called one after another.
"""

from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC, NATIVE, OUT = ROOT / "plugins" / "src", ROOT / "mobile" / "native", ROOT / "build" / "mobile"
SHARED = ["engine", "defs", "synth", "beat", "dopamine", "fx", "mix", "voicenox", "pitch"]
WORDS = {1: "plugins.txt", 2: "kits.txt", 4: "beats.txt"}


def words() -> Path:
    """The lists of plugins, kits and pads as C++, so the library needs no file beside it."""
    OUT.mkdir(parents=True, exist_ok=True)
    out = ["#include <cstddef>"]
    for i, name in WORDS.items():
        data = (SRC / name).read_bytes().replace(b"\r\n", b"\n")
        out.append(f"static const unsigned char w{i}[] = {{{','.join(map(str, data))}}};")
    picks = "".join(f"if (id == {i}) return size = sizeof w{i}, (const char*)w{i}; " for i in WORDS)
    out.append(f'const char* resource(int id, size_t& size) {{ {picks}return size = 0, ""; }}')
    out.append("int which() { return 0; }\n")
    path, text = OUT / "words.cpp", "\n".join(out)
    if not path.is_file() or path.read_text("utf-8") != text:
        path.write_text(text, "utf-8")
    return path


def sources() -> list[Path]:
    return [*(SRC / f"{n}.cpp" for n in SHARED), NATIVE / "pocket.cpp", NATIVE / "api.cpp", words()]


def pc() -> Path:
    from build_plugins import CL, tools

    env, out = tools(), OUT / "pc"
    out.mkdir(parents=True, exist_ok=True)
    path = env.get("Path") or env.get("PATH", "")
    cl, link = (next(Path(d) / f"{t}.exe" for d in path.split(";") if (Path(d) / f"{t}.exe").is_file())
                for t in ("cl", "link"))  # fmt: skip

    def run(*cmd: str | Path) -> None:
        done = subprocess.run(
            [str(c) for c in cmd], env=env, cwd=out, capture_output=True, text=True, check=False
        )
        said = [x for x in (done.stdout + done.stderr).splitlines()
                if x.strip() and not x.endswith((".cpp", "code", ".exp"))]  # fmt: skip
        if said:
            print("\n".join(said))
        if done.returncode:
            raise SystemExit(f"{Path(str(cmd[0])).name} failed")

    def one(f: Path) -> Path:
        obj = out / f"{f.stem}.obj"
        heads = max(h.stat().st_mtime for d in (SRC, NATIVE) for h in d.glob("*.h"))
        if not obj.is_file() or obj.stat().st_mtime < max(heads, f.stat().st_mtime):
            run(cl, *CL.split(), f"/I{SRC}", f"/Fo{obj}", f)
        return obj

    with ThreadPoolExecutor(4) as pool:
        objs = list(pool.map(one, sources()))
    dll = OUT / "pocket.dll"
    libs = ("user32.lib", "ole32.lib", "shell32.lib")
    run(link, "/nologo", "/DLL", "/LTCG", f"/OUT:{dll}", *objs, *libs)
    return dll


if __name__ == "__main__":
    if sys.argv[1:] == ["apk"]:
        from build_apk import apk

        print(apk())
    else:
        print(pc())
