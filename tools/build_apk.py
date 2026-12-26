"""The Android app as one signed file: build/mobile/FruityLang.apk.

    python tools/build_apk.py            # for phones: signed with the app's own key
    python tools/build_apk.py --test     # signed with a throwaway key, and its page can be inspected

The tools (JDK 17, the Android SDK's build tools and platform, the NDK) are looked for in
FRUITY_ANDROID, or in build/android. The key is in FRUITY_SIGNING, or in FruityLang-signing beside
this repository: fruitylang.jks and password.txt. An update only installs over a version signed
with the same key, so it must never be lost, and never be put in here.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from build_mobile import NATIVE, OUT, SRC, sources

HOME = Path(os.environ.get("FRUITY_ANDROID") or ROOT / "build" / "android")
KEYS = Path(os.environ.get("FRUITY_SIGNING") or ROOT.parent / "FruityLang-signing")
APP, SHELL, WORK = ROOT / "mobile" / "app", ROOT / "mobile" / "android", OUT / "apk"
LEAST, NEWEST = 26, 36
ABIS = {"arm64-v8a": "aarch64", "x86_64": "x86_64"}
FLAGS = ["-O3", "-ffast-math", "-fno-finite-math-only", "-std=c++20", "-fPIC", "-fvisibility=hidden", "-ffunction-sections",
         "-fdata-sections", "-DNDEBUG", "-D_FORTIFY_SOURCE=2", "-fstack-protector-strong", "-w"]  # fmt: skip


def first(where: str) -> Path:
    found = sorted(HOME.glob(where))
    if not found:
        raise SystemExit(f"Missing Android tool: {HOME / where}")
    return found[-1]


def run(*cmd: str | Path, **k: object) -> str:
    env = {**os.environ, "JAVA_HOME": str(first("jdk*/bin/javac.exe").parents[1])}
    done = subprocess.run(
        [str(c) for c in cmd], capture_output=True, text=True, env=env, check=False, **k
    )  # type: ignore[call-overload]
    if done.returncode:
        raise SystemExit(
            f"{Path(str(cmd[0])).name} failed\n{done.stdout[-3000:]}{done.stderr[-6000:]}"
        )
    return done.stdout


def version() -> tuple[str, int]:
    v = re.search(r'VERSION = "(\d+)\.(\d+)\.(\d+)"', (APP / "start.js").read_text("utf-8"))
    assert v
    a, b, c = map(int, v.groups())
    return f"{a}.{b}.{c}", a * 10000 + b * 100 + c


def native(abi: str) -> Path:
    bin_ = first("*ndk*/toolchains/llvm/prebuilt/windows-x86_64/bin")
    cc, out = bin_ / "clang++.exe", WORK / abi
    out.mkdir(parents=True, exist_ok=True)
    base = [f"--target={ABIS[abi]}-linux-android{LEAST}", *FLAGS, f"-I{SRC}", f"-I{NATIVE}",
            f"-ffile-prefix-map={ROOT}=.", f"-ffile-prefix-map={ROOT.as_posix()}=."]  # fmt: skip
    if abi == "x86_64":
        base.append("-msse4.2")
    heads = max(h.stat().st_mtime for d in (SRC, NATIVE) for h in d.glob("*.h"))

    def one(f: Path) -> Path:
        obj = out / f"{f.stem}.o"
        if not obj.is_file() or obj.stat().st_mtime < max(heads, f.stat().st_mtime):
            run(cc, *base, "-c", f, "-o", obj)
        return obj

    with ThreadPoolExecutor(3) as pool:
        objs = list(pool.map(one, [*sources(), NATIVE / "phone.cpp"]))
    lib = out / "libfruitylang.so"
    run(cc, base[0], "-shared", "-o", lib, *objs, "-static-libstdc++", "-laaudio", "-llog", "-ldl", "-Wl,--gc-sections",
        "-Wl,-z,max-page-size=16384", "-Wl,--build-id=sha1", "-Wl,-soname,libfruitylang.so", "-Wl,--no-undefined")  # fmt: skip
    run(bin_ / "llvm-strip.exe", "--strip-unneeded", lib)
    return lib


def java(test: bool) -> Path:
    tools, android = first("build-tools*/*/aapt2.exe" if list(HOME.glob("build-tools*/*/aapt2.exe")) else "build-tools*/aapt2.exe").parent, first("platforms*/*/android.jar" if list(HOME.glob("platforms*/*/android.jar")) else "android-*/android.jar")  # fmt: skip
    name, code = version()
    run(tools / "aapt2.exe", "compile", "--dir", SHELL / "res", "-o", WORK / "res.zip")
    run(tools / "aapt2.exe", "link", "-o", WORK / "base.apk", "-I", android, "--manifest", SHELL / "AndroidManifest.xml",
        "--min-sdk-version", str(LEAST), "--target-sdk-version", str(NEWEST), "--version-code", str(code), "--version-name", name,
        "--java", WORK / "gen", *(["--debug-mode"] if test else []), WORK / "res.zip")  # fmt: skip
    classes = WORK / "classes"
    shutil.rmtree(classes, ignore_errors=True)
    classes.mkdir()
    jdk = first("jdk*/bin/javac.exe").parent
    files = [*SHELL.glob("java/**/*.java"), *(WORK / "gen").glob("**/*.java")]
    stubs = tools / "core-lambda-stubs.jar"
    run(jdk / "javac.exe", "-nowarn", "-Xlint:-options", "-encoding", "UTF-8", "-source", "8", "-target", "8", "-g:source,lines",
        "-bootclasspath", f"{android};{stubs}", "-d", classes, *files)  # fmt: skip
    run(jdk / "java.exe", "-cp", tools / "lib" / "d8.jar", "com.android.tools.r8.D8", "--debug" if test else "--release", "--min-api", str(LEAST),
        "--lib", android, "--output", WORK, *classes.glob("**/*.class"))  # fmt: skip
    return tools


def apk(test: bool = False) -> Path:
    shutil.rmtree(WORK / "gen", ignore_errors=True)
    WORK.mkdir(parents=True, exist_ok=True)
    tools = java(test)
    libs = {abi: native(abi) for abi in ABIS}
    raw = WORK / "raw.apk"
    shutil.copy(WORK / "base.apk", raw)
    with zipfile.ZipFile(raw, "a", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        z.write(WORK / "classes.dex", "classes.dex")
        for f in sorted(APP.iterdir()):
            z.write(f, f"assets/app/{f.name}", zipfile.ZIP_STORED if f.suffix == ".woff2" else None)
        for abi, lib in libs.items():  # not packed: the phone reads them where they are
            z.write(lib, f"lib/{abi}/{lib.name}", zipfile.ZIP_STORED)
    even, out = WORK / "even.apk", OUT / ("FruityLang-test.apk" if test else "FruityLang.apk")
    even.unlink(missing_ok=True)
    run(tools / "zipalign.exe", "-P", "16", "4", raw, even)
    jdk = first("jdk*/bin/java.exe")
    if test:
        key, word = WORK / "test.jks", "testtest"
        if not key.is_file():
            run(jdk.with_name("keytool.exe"), "-genkeypair", "-keystore", key, "-storepass", word, "-alias", "fruitylang",
                "-keyalg", "RSA", "-keysize", "2048", "-validity", "9999", "-dname", "CN=test")  # fmt: skip
        how = f"pass:{word}"
    else:
        key, how = KEYS / "fruitylang.jks", f"file:{KEYS / 'password.txt'}"
    run(jdk, "-jar", tools / "lib" / "apksigner.jar", "sign", "--ks", key, "--ks-pass", how, "--ks-key-alias", "fruitylang",
        "--min-sdk-version", str(LEAST), "--v4-signing-enabled", "false", "--out", out, even)  # fmt: skip
    print(
        run(jdk, "-jar", tools / "lib" / "apksigner.jar", "verify", "--verbose", out).splitlines()[
            0
        ]
    )
    return out


if __name__ == "__main__":
    made = apk("--test" in sys.argv)
    print(made, f"{made.stat().st_size / 1e6:.1f} MB, version {version()[0]}")
