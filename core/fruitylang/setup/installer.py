"""Install FruityLang on a PC, and remove it again. Per user, so it needs no admin rights.

``Install FruityLang.exe`` brings the program and its parts (carrier.py); this copies both. It
finds what is missing (WebView2 and Claude Code; for a live link with FL Studio also loopMIDI), adds
it from the makers' own installers, and leaves shortcuts, the `fruity` command and an entry in
Windows' app list.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fruitylang import __version__, carrier, folder, update
from fruitylang.setup import autoconfig, autostart, install, locate

APP = "FruityLang"
LOOPMIDI_FILE = "loopMIDISetup.exe"
LOOPMIDI_ZIP = (
    "https://www.tobias-erichsen.de/wp-content/uploads/2020/01/loopMIDISetup_1_0_16_27.zip"
)
WEBVIEW_URL = "https://go.microsoft.com/fwlink/p/?LinkId=2124703"
WEBVIEW_ID = "{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
CLAUDE_INSTALL = "irm https://claude.ai/install.ps1 | iex"
UNINSTALL_KEY = rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{APP}"
_NO_WINDOW = 0x08000000


@dataclass(frozen=True)
class Found:
    """What this PC already has."""

    fl: Path | None
    fl_version: int | None
    fl_user: Path | None
    loopmidi: bool
    claude: str | None
    webview: bool


@dataclass
class Plan:
    folder: Path
    claude: bool = True
    fl: bool = False  # the live link with FL Studio. Settings adds it later as well
    login: bool = False
    shortcuts: bool = True
    source: Path | None = None  # the exe to copy; this one by default


@dataclass(frozen=True)
class Step:
    id: str
    kind: str  # "doing" | "ok" | "note" | "fail"
    text: str


def default_folder() -> Path:
    local = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    return Path(local) / "Programs" / APP


# ── looking around ─────────────────────────────────────────────────────────


def webview_installed() -> bool:
    if sys.platform != "win32":
        return True
    import winreg

    tail = rf"Microsoft\EdgeUpdate\Clients\{WEBVIEW_ID}"
    for hive, base in (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node"),
        (winreg.HKEY_LOCAL_MACHINE, "SOFTWARE"),
        (winreg.HKEY_CURRENT_USER, "Software"),
    ):
        try:
            with winreg.OpenKey(hive, rf"{base}\{tail}") as k:
                if str(winreg.QueryValueEx(k, "pv")[0]) not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def look() -> Found:
    fl = locate.fl_exe()
    return Found(
        fl=fl,
        fl_version=locate.fl_version(fl) if fl else None,
        fl_user=install.find_fl_user_dir(),
        loopmidi=autoconfig.loopmidi_exe() is not None,
        claude=locate.claude_cli(),
        webview=webview_installed(),
    )


# ── helpers ────────────────────────────────────────────────────────────────


def _powershell(script: str, *, timeout: float = 600, **env: str) -> tuple[int, str]:
    """Run PowerShell. Paths travel in environment variables, never inside the script text."""
    r = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=timeout,
        env={**os.environ, **env},
        stdin=subprocess.DEVNULL,
        creationflags=_NO_WINDOW,
    )
    return r.returncode, (r.stdout + r.stderr).strip()


def signed_by(path: Path, who: str) -> bool:
    """Windows says the signature is good, and it belongs to `who`."""
    code, out = _powershell(
        "$s = Get-AuthenticodeSignature -LiteralPath $env:FL_FILE;"
        "if ($s.Status -eq 'Valid') { $s.SignerCertificate.GetNameInfo('SimpleName', $false) }",
        FL_FILE=str(path),
    )
    return code == 0 and out.strip() == who


def _run_as_admin(path: Path, *args: str) -> int:
    """Windows asks the person first (UAC). 1223 = they said no."""
    _, out = _powershell(
        "try { $p = Start-Process -FilePath $env:FL_FILE -ArgumentList $env:FL_ARGS -Verb RunAs"
        " -Wait -PassThru; $p.ExitCode } catch { 1223 }",
        FL_FILE=str(path),
        FL_ARGS=" ".join(args),
    )
    last = out.splitlines()[-1].strip() if out else "1"
    return int(last) if last.lstrip("-").isdigit() else 1


def _download(url: str, dest: Path) -> Path:
    request = urllib.request.Request(url, headers={"User-Agent": "FruityLang"})
    with urllib.request.urlopen(request, timeout=60) as r, open(dest, "wb") as f:
        shutil.copyfileobj(r, f)
    return dest


def _beside(name: str) -> Path | None:
    """A file shipped in the install folder, next to the installer."""
    here = Path(os.environ.get(carrier.FROM) or sys.executable).resolve().parent
    return next((p for p in (here / name, here / "files" / name) if p.is_file()), None)


def _claude(cli: str, *args: str) -> str:
    with contextlib.suppress(OSError, subprocess.TimeoutExpired):
        return subprocess.run(
            [cli, *args],
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
            stdin=subprocess.DEVNULL,
            creationflags=_NO_WINDOW if os.name == "nt" else 0,
        ).stdout
    return ""


# ── parts that may be missing ──────────────────────────────────────────────


def add_loopmidi(work: Path) -> Step:
    setup = _beside(LOOPMIDI_FILE)
    if setup is None:
        with zipfile.ZipFile(_download(LOOPMIDI_ZIP, work / "loopMIDI.zip")) as z:
            name = next(n for n in z.namelist() if n.lower().endswith(LOOPMIDI_FILE.lower()))
            setup = work / LOOPMIDI_FILE
            setup.write_bytes(z.read(name))
    if not signed_by(setup, "Tobias Erichsen"):
        return Step("loopmidi", "fail", "loopMIDI's installer isn't signed by its maker: skipped")
    code = _run_as_admin(setup, "/quiet", "/norestart")
    if autoconfig.loopmidi_exe() is not None:
        return Step("loopmidi", "ok", "loopMIDI installed")
    if code == 1223:
        return Step("loopmidi", "note", "loopMIDI was skipped. FruityLang will offer it again")
    return Step("loopmidi", "fail", f"loopMIDI didn't install (code {code})")


def add_webview(work: Path) -> Step:
    setup = _download(WEBVIEW_URL, work / "MicrosoftEdgeWebview2Setup.exe")
    if not signed_by(setup, "Microsoft Corporation"):
        return Step("webview", "fail", "WebView2's installer isn't signed by Microsoft: skipped")
    subprocess.run([str(setup), "/silent", "/install"], check=False, timeout=900)
    ok = webview_installed()
    return Step("webview", "ok" if ok else "fail", f"WebView2 {'' if ok else 'not '}installed")


def add_claude() -> Step:
    _powershell(CLAUDE_INSTALL, timeout=900)
    if locate.claude_cli() is None:
        return Step(
            "claude", "note", "Claude Code didn't install. Get it at claude.com/claude-code"
        )
    return Step("claude", "ok", "Claude Code installed. Run `claude` once to sign in")


def connect_claude(exe: Path) -> Step:
    """Any Claude Code session can then make music in FruityLang."""
    from fruitylang.setup import claude_link

    try:
        claude_link.connect(exe)
    except ValueError as e:
        return Step("claude", "note", f"{e}")
    return Step("claude", "ok", "Connected. Ask Claude Code for a beat")


# ── our own files ──────────────────────────────────────────────────────────


def stop_running(folder: Path) -> None:
    """Close a FruityLang that runs from `folder`, so its exe can be replaced."""
    from fruitylang.cli import remote

    with contextlib.suppress(Exception):
        card = remote.daemon_info(fake=False)
        where = Path(str((card or {}).get("python", ""))).parent
        if card and where.resolve() == folder.resolve():  # one may be written the short way
            remote.stop_daemon(fake=False)
    with contextlib.suppress(OSError, ValueError, KeyError):
        pid = int(json.loads(update.window_file().read_text(encoding="utf-8"))["pid"])
        if update.is_ours(pid, folder):
            subprocess.run(
                ["taskkill", "/PID", str(pid), "/F"],
                capture_output=True,
                check=False,
                creationflags=_NO_WINDOW,
            )
            time.sleep(0.5)


def _copy(parts: Path, half: Path) -> None:
    shutil.copytree(parts, half)


def copy_program(source: Path, to: Path) -> Path:
    to.mkdir(parents=True, exist_ok=True)
    exe = to / f"{APP}.exe"
    if source.resolve() != exe.resolve():
        stop_running(to)
        parts = folder.parts_of(source)
        if parts is not None:
            folder.put_parts(to, __version__, lambda half: _copy(parts, half))
        new = folder.free_name(exe)
        shutil.copyfile(source, new)
        if exe.exists():
            folder.swap(exe, new)
        else:
            os.replace(new, exe)
        folder.tidy(exe)
    shim = to / "bin" / "fruity.cmd"
    shim.parent.mkdir(exist_ok=True)
    shim.write_text(f'@"%~dp0..\\{APP}.exe" %*\r\n', encoding="ascii", newline="")
    return exe


_LINKS = (
    "$w = New-Object -ComObject WScript.Shell;"
    "foreach ($d in 'Programs', 'Desktop') {"
    " $p = Join-Path ([Environment]::GetFolderPath($d)) 'FruityLang.lnk';"
)


def add_shortcuts(exe: Path) -> None:
    _powershell(
        _LINKS + " $s = $w.CreateShortcut($p); $s.TargetPath = $env:FL_FILE;"
        " $s.WorkingDirectory = Split-Path $env:FL_FILE; $s.WindowStyle = 7;"
        " $s.Description = 'FruityLang Studio'; $s.Save() }",
        FL_FILE=str(exe),
    )


def drop_shortcuts(exe: Path) -> None:
    """Only the ones that start this copy."""
    _powershell(
        _LINKS + " if ((Test-Path -LiteralPath $p) -and"
        " ($w.CreateShortcut($p).TargetPath -eq $env:FL_FILE)) { Remove-Item -LiteralPath $p } }",
        FL_FILE=str(exe),
    )


def edit_path(old: str, folder: str, *, add: bool) -> str:
    """The user's PATH with `folder` at its end, or without it. The rest stays as it was."""
    parts = old.split(";")
    if any(p.rstrip("\\").lower() == folder.lower() for p in parts):
        if add:
            return old
        return ";".join(p for p in parts if p.rstrip("\\").lower() != folder.lower())
    if not add:
        return old
    return f"{old.rstrip(';')};{folder}" if old.strip(";") else folder


def set_path(folder: Path, *, add: bool) -> None:
    import ctypes
    import winreg

    access = winreg.KEY_READ | winreg.KEY_SET_VALUE
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, "Environment", 0, access) as k:
        try:
            old, kind = winreg.QueryValueEx(k, "Path")
        except FileNotFoundError:
            old, kind = "", winreg.REG_EXPAND_SZ
        new = edit_path(str(old), str(folder), add=add)
        if new == old:
            return
        winreg.SetValueEx(k, "Path", 0, kind, new)
    done = ctypes.c_ulong()  # tell open programs; don't wait for a stuck one
    ctypes.WinDLL("user32").SendMessageTimeoutW(
        0xFFFF, 0x1A, 0, "Environment", 2, 1000, ctypes.byref(done)
    )


def _weight(parts: Path | None) -> int:
    return sum(f.stat().st_size for f in parts.rglob("*") if f.is_file()) if parts else 0


def register(exe: Path) -> None:
    """Windows' list of installed apps."""
    import winreg

    values: dict[str, Any] = {
        "DisplayName": APP,
        "DisplayVersion": __version__,
        "DisplayIcon": str(exe),
        "Publisher": APP,
        "InstallLocation": str(exe.parent),
        "UninstallString": f'"{exe}" --uninstall',
        "QuietUninstallString": f'"{exe}" --uninstall --quiet',
        "EstimatedSize": (exe.stat().st_size + _weight(folder.parts_of(exe))) // 1024,
        "NoModify": 1,
        "NoRepair": 1,
    }
    with winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY, 0, winreg.KEY_SET_VALUE) as k:
        for name, v in values.items():
            kind = winreg.REG_DWORD if isinstance(v, int) else winreg.REG_SZ
            winreg.SetValueEx(k, name, 0, kind, v)


# ── FL ─────────────────────────────────────────────────────────────────────


def connect_fl(found: Found) -> Step:
    if found.fl is None:
        return Step("fl", "note", "FL Studio isn't here yet. Install FL Studio 21, then open both")
    if found.fl_version not in (None, locate.SUPPORTED):
        text = f"This is FL Studio {found.fl_version}. FruityLang is made for FL Studio 21"
        return Step("fl", "note", text)
    if found.fl_user is None:
        return Step("fl", "note", "Open FL Studio once. FruityLang connects it by itself after")
    install.install(found.fl_user)
    ports = autoconfig.ensure_ports_live(restart_if_missing=True)
    try:
        autoconfig.configure_fl(fl_running=autoconfig.fl_running())
    except autoconfig.FlIsRunning:
        return Step("fl", "note", "Close FL Studio once so FruityLang can connect it")
    if ports in ("not_installed", "missing"):
        return Step("fl", "note", "FL Studio is set up. It links once loopMIDI is running")
    return Step("fl", "ok", "FL Studio connected")


# ── the whole thing ────────────────────────────────────────────────────────


def run(plan: Plan) -> Iterator[Step]:
    """Every step in order. Only a failed copy stops it: the rest can be added later."""
    yield Step("program", "doing", "Copying FruityLang")
    try:
        exe = copy_program(plan.source or Path(sys.executable), plan.folder)
    except (OSError, ValueError) as e:
        yield Step("program", "fail", f"Couldn't write to {plan.folder}: {e}")
        return
    register(exe)
    set_path(exe.parent / "bin", add=True)
    if plan.shortcuts:
        add_shortcuts(exe)
    if plan.login:
        autostart.enable(exe)
    yield Step("program", "ok", f"FruityLang {__version__} is in {plan.folder}")

    found = look()
    with tempfile.TemporaryDirectory(prefix="fruitylang-", ignore_cleanup_errors=True) as tmp:
        work = Path(tmp)
        asks = "Installing loopMIDI. Say yes when Windows asks"
        parts: list[tuple[str, bool, str, Callable[[], Step]]] = [
            ("webview", found.webview, "Getting WebView2", lambda: add_webview(work)),
            ("loopmidi", found.loopmidi or not plan.fl, asks, lambda: add_loopmidi(work)),
            ("claude", bool(found.claude) or not plan.claude, "Installing Claude Code", add_claude),
        ]
        for pid, have, doing, add in parts:
            if have:
                continue
            yield Step(pid, "doing", doing)
            try:
                yield add()
            except Exception as e:  # no internet, a changed page: the Studio asks again later
                yield Step(pid, "fail", f"Couldn't install it now ({type(e).__name__}): skipped")
    if plan.claude:
        yield Step("claude", "doing", "Connecting Claude Code")
        yield connect_claude(exe)
    else:  # asked not to: the app doesn't do it at its first start either
        locate.save_config(claude_linked=str(exe))
    if not plan.fl:
        return
    locate.save_config(fl="live")
    yield Step("fl", "doing", "Connecting FL Studio")
    try:
        yield connect_fl(look())
    except Exception as e:
        yield Step("fl", "fail", f"FL Studio isn't connected yet: {e}")


def remove(at: Path) -> Iterator[Step]:
    """Take FruityLang off this PC. Songs and projects in ~/FruityLang stay."""
    import winreg

    exe = at / f"{APP}.exe"
    yield Step("program", "doing", "Removing FruityLang")
    stop_running(at)
    drop_shortcuts(exe)
    set_path(at / "bin", add=False)
    if str(exe).lower() in (autostart.enabled() or "").lower():
        autostart.disable()
    cli = locate.claude_cli()
    if cli is not None and str(exe).lower() in _claude(cli, "mcp", "get", "fruitylang").lower():
        _claude(cli, "mcp", "remove", "--scope", "user", "fruitylang")
    fl_user = install.find_fl_user_dir()
    if fl_user is not None:
        target = install.hardware_target(fl_user)
        for name in install.installed_state(fl_user):
            with contextlib.suppress(OSError):
                (target / name).unlink()
        shutil.rmtree(target / "__pycache__", ignore_errors=True)
        with contextlib.suppress(OSError):
            target.rmdir()  # only if nothing else is in it
    with contextlib.suppress(OSError):
        winreg.DeleteKey(winreg.HKEY_CURRENT_USER, UNINSTALL_KEY)
    _delete_after_exit(at)
    yield Step("program", "ok", "FruityLang is removed. Your songs are still in your user folder")


def _delete_after_exit(at: Path) -> None:
    """A running exe can't delete itself: a hidden helper does once we're gone. Our files only."""
    script = (
        "$d = $env:FL_DIR; Get-Process FruityLang* -EA SilentlyContinue | Where-Object"
        " { $_.Id -ne $env:FL_ME -and $_.Path -and (Split-Path $_.Path) -eq $d }"
        " | Stop-Process -Force -EA SilentlyContinue;"  # helpers, such as Claude's
        " foreach ($i in 1..40) { Start-Sleep -Milliseconds 500;"
        " Remove-Item -Force -EA SilentlyContinue -LiteralPath (Join-Path $d 'bin\\fruity.cmd');"
        " foreach ($f in Get-ChildItem -LiteralPath $d -Filter 'FruityLang*.exe')"
        " { Remove-Item -Force -EA SilentlyContinue -LiteralPath $f.FullName };"
        " foreach ($f in Get-ChildItem -LiteralPath $d -Directory | Where-Object"
        " { $_.Name -match '^FruityLang-\\d+(\\.\\d+)+(\\.part|\\.gone)?$' })"
        " { Remove-Item -Recurse -Force -EA SilentlyContinue -LiteralPath $f.FullName };"
        " if (-not (Get-ChildItem -LiteralPath $d -Filter 'FruityLang*')) { break } };"
        "foreach ($x in (Join-Path $d 'bin'), $d) {"
        " if ((Test-Path -LiteralPath $x) -and -not (Get-ChildItem -LiteralPath $x -Force))"
        " { Remove-Item -LiteralPath $x } }"
    )
    subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script],
        env={**os.environ, "FL_DIR": str(at.resolve()), "FL_ME": str(os.getpid())},
        close_fds=True,
        cwd=tempfile.gettempdir(),
        creationflags=_NO_WINDOW | 0x00000200,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )


def main(argv: list[str]) -> int:
    """``--install`` or ``--uninstall``, with --quiet, --dir D, --no-claude, --fl (the live link
    with FL Studio, through loopMIDI), --login (start with Windows), --no-shortcuts."""
    if sys.platform != "win32":
        print("The installer is for Windows")
        return 1
    at = default_folder()
    if "--dir" in argv[:-1]:
        at = Path(argv[argv.index("--dir") + 1]).resolve()
    elif argv[:1] == ["--uninstall"] and update.frozen():
        at = Path(sys.executable).resolve().parent
    quiet = "--quiet" in argv
    if argv[:1] == ["--uninstall"]:
        if not (at / f"{APP}.exe").is_file():
            print("FruityLang isn't installed there")
            return 1
        if not quiet and not _box("Remove FruityLang from this PC?\n\nYour songs stay.", 0x24):
            return 0
        text = ""
        for step in remove(at):
            text = step.text
            print(text, flush=True)
        if not quiet:
            _box(text, 0x40)
        return 0
    plan = Plan(
        at,
        claude="--no-claude" not in argv,
        fl="--fl" in argv,
        login="--login" in argv,
        shortcuts="--no-shortcuts" not in argv,
    )
    if quiet:
        bad = False
        for step in run(plan):
            print(f"[{step.kind}] {step.text}", flush=True)
            bad = bad or (step.id == "program" and step.kind == "fail")
        return int(bad)
    from fruitylang.setup import installer_ui

    return installer_ui.show(plan)


def _box(text: str, kind: int) -> bool:
    import ctypes

    return ctypes.WinDLL("user32").MessageBoxW(0, text, APP, kind) == 6  # 6 = Yes
