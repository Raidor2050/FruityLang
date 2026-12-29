"""On a Mac: does the built app run, how fast is the sound engine, how smooth is the window?

uv run python ../tools/mac_check.py    -> build/seen (pictures and numbers)
"""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
SEEN = ROOT / "build" / "seen"
TABS = "JSON.stringify([...document.querySelectorAll('#views button')].map(b => b.dataset.view))"
FRAMES = """(async () => { const t = [], end = performance.now() + 2500;
  await new Promise(done => { const f = (n) => { t.push(n); n < end ? requestAnimationFrame(f) : done(); }; requestAnimationFrame(f); });
  const d = t.slice(1).map((x, i) => x - t[i]).sort((a, b) => a - b);
  window.__got = JSON.stringify({fps: Math.round(1000 / d[d.length >> 1]), worst: Math.round(d[Math.floor(d.length * .99)])}); })(); 1"""  # noqa: E501
KNOWS = """JSON.stringify({agent: navigator.userAgent, secure: isSecureContext, mic: !!(navigator.mediaDevices || {}).getUserMedia,
  worklet: !!window.AudioWorkletNode, gl: !!document.createElement("canvas").getContext("webgl2"),
  blur: CSS.supports("backdrop-filter", "blur(2px)") || CSS.supports("-webkit-backdrop-filter", "blur(2px)"),
  speech: !!window.speechSynthesis, bad: window.__bad, view: document.body.dataset.view, scripts: document.scripts.length,
  cmd: new KeyboardEvent("keydown", {key: "z", metaKey: true}).ctrlKey})"""  # noqa: E501
BAD = """window.__bad = window.__bad || []; addEventListener("error", e => __bad.push(String(e.message) + " " + e.filename + ":" + e.lineno));
  addEventListener("unhandledrejection", e => __bad.push("promise: " + String(e.reason && e.reason.stack || e.reason).slice(0, 300))); 1"""  # noqa: E501


def picture(name: str) -> None:
    subprocess.run(["screencapture", "-x", str(SEEN / f"{name}.png")], check=False)


def busy(word: str) -> float:
    said = subprocess.run(["ps", "-axo", "pcpu=,command="], capture_output=True, text=True).stdout
    return round(sum(float(x.split()[0]) for x in said.splitlines() if word in x), 1)


def engine() -> dict[str, Any]:
    """Seconds of music made in a second, the way an export does it, and as the speakers ask."""
    from fruitylang.studio import edits, genres, suite
    from fruitylang.studio.here import Here
    from fruitylang.studio.model import Project

    out: dict[str, Any] = {"cores": os.cpu_count()}
    for genre in ("lofi", "house", "trance"):
        here, d = Here(), suite.dll()
        p = edits.apply(Project(), genres.compose(genre, seed=1))
        for hands in (0, 1):
            d.lang_crew(hands)
            t0 = time.perf_counter()
            x = here.render(p, float(p.tempo or 120))
            took = time.perf_counter() - t0
            x = x.reshape(-1, 2) if x.ndim == 1 else x
            n = max(x.shape)
            loud = float(abs(x).max())
            out[f"{genre}, {'one core' if hands else 'all cores'}"] = (
                f"{n / 48000 / took:.0f}x real time, peak {loud:.2f}"
            )
    d.lang_loud(0.0)  # through the speakers, silently: do they open, and does time go by right?
    here = Here()
    here.load(p)
    here.song(p, None, None, True, float(p.tempo or 120))
    here.play(0.0)
    time.sleep(1)
    b0, t0 = here.now()[0], time.perf_counter()
    time.sleep(6)
    beats, went = here.now()[0] - b0, time.perf_counter() - t0
    from fruitylang import mac

    ear = mac.Own()
    here.now()
    out["own sound heard"] = sum(len(x) for x in ear.read())
    out["speakers open"] = bool(d.lang_works())
    out["beats played, and due"] = round(beats, 2), round(went * float(p.tempo or 120) / 60, 2)
    out["share of its time used, and ms to the speakers"] = [round(x, 3) for x in here.health()]
    here.stop()
    names = suite.dll()
    import ctypes

    buf = ctypes.create_string_buffer(4096)
    names.lang_speakers(buf, len(buf))
    out["speakers"] = buf.value.decode()
    names.lang_midi(1, buf, len(buf))
    out["keyboards"] = buf.value.decode()
    names.lang_tap_list(buf, len(buf))
    out["programs"] = buf.value.decode()
    from fruitylang.studio import djlook, hearing, ort

    out["quick ears"] = djlook._ears() is not None
    out["model engine"], out["live speech"] = str(ort.dll()), hearing.able()
    try:
        import sherpa_onnx  # pyright: ignore

        out["speech engine"] = str(sherpa_onnx.__file__)
    except Exception as e:
        out["speech engine"] = repr(e)
        import sysconfig

        at = Path(sysconfig.get_paths()["purelib"])
        out["its files"] = [
            str(f.relative_to(at)) for f in at.glob("sherpa*/**/*") if "lib" in f.name
        ]
    return out


CLAUDE = """#!/usr/bin/python3
import json, os, sys
at = os.path.expanduser("~/.claude.json"); a = sys.argv[1:]; its = {}
if a[:2] == ["mcp", "add"]:
    c = a[a.index("--") + 1:]; its = {a[4]: {"command": c[0], "args": c[1:]}}
json.dump({"mcpServers": its}, open(at, "w"))
"""


def pretend_claude() -> None:
    """GitHub's Macs have no Claude Code: one that only keeps what it is connected to, where the
    real one lives. The app has to find it from the Finder's short PATH."""
    at = Path.home() / ".local" / "bin" / "claude"
    if not at.exists():
        at.parent.mkdir(parents=True, exist_ok=True)
        at.write_text(CLAUDE, "utf-8")
        at.chmod(0o755)


def met_claude(app: Path) -> Any:
    try:
        its = json.loads((Path.home() / ".claude.json").read_text("utf-8"))["mcpServers"]
        cmd = its["fruitylang"]
        said = subprocess.run(
            [cmd["command"], *cmd["args"]], capture_output=True, text=True, timeout=30,
            input='{"jsonrpc":"2.0","id":1,"method":"initialize","params":{}}\n',
        ).stdout  # fmt: skip
        return {"told": cmd, "answers": '"serverInfo"' in said}
    except Exception as e:
        return repr(e)


def alive() -> list[str]:
    said = subprocess.run(["pgrep", "-lf", "FruityLang.app"], capture_output=True, text=True)
    return said.stdout.splitlines()


def closing(app: Path) -> dict[str, Any]:
    """The window quits, and is ended the hard way: nothing of FruityLang may stay either time."""
    out: dict[str, Any] = {}
    for how in ("quit", "killed"):
        if not alive():
            subprocess.run(["open", str(app)], check=False)
            time.sleep(12)
        before = len(alive())
        card = Path.home() / "FruityLang" / "run" / "window.json"
        pid = str(json.loads(card.read_text("utf-8"))["pid"])
        if how == "quit":
            script = 'tell application "FruityLang" to quit'
            with contextlib.suppress(subprocess.TimeoutExpired):
                subprocess.run(["osascript", "-e", script], check=False, timeout=10)
        subprocess.run(["kill", "-9" if how == "killed" else "-15", pid], check=False)
        t0 = time.perf_counter()
        while alive() and time.perf_counter() - t0 < 20:
            time.sleep(0.2)
        took = round(time.perf_counter() - t0, 1)
        out[how] = {"before": before, "left": alive(), "seconds": took}
    return out


def packed() -> dict[str, Any]:
    pretend_claude()
    app = ROOT / "dist" / "FruityLang.app"
    exe = app / "Contents" / "MacOS" / "FruityLang"
    t0 = time.perf_counter()
    said = subprocess.run([exe, "version"], capture_output=True, text=True)
    out: dict[str, Any] = {"version": said.stdout.strip(), "says": said.stderr[-1500:]}
    out["seconds to answer"] = round(time.perf_counter() - t0, 2)
    t0 = time.perf_counter()
    subprocess.run([exe, "version"], capture_output=True)
    out["again"] = round(time.perf_counter() - t0, 2)
    subprocess.run(["open", str(app)], check=False)
    for n in (8, 20):
        time.sleep(n)
        picture(f"app-{n}")
    out["running"] = subprocess.run(
        ["pgrep", "-lf", "FruityLang.app"], capture_output=True, text=True
    ).stdout
    out["busy, doing nothing"] = busy("FruityLang.app"), busy("WebKit")
    try:  # the packed app's own answers: can it run models, and hear?
        import urllib.request

        card = json.loads((Path.home() / "FruityLang" / "run" / "daemon.json").read_text("utf-8"))
        for path in ("analyzer/ear", "create"):
            ask = urllib.request.Request(f"http://127.0.0.1:{card['port']}/api/v1/{path}",
                                         headers={"X-Fruity-Token": card["token"]})  # fmt: skip
            with urllib.request.urlopen(ask, timeout=20) as r:
                out[path] = r.read()[:500].decode()
    except Exception as e:
        out["asked"] = repr(e)
    log = Path.home() / "FruityLang" / "run" / "daemon.log"
    out["log"] = log.read_text("utf-8")[-3000:] if log.is_file() else "none"
    out["claude"] = met_claude(app)
    out["left after closing"] = closing(app)
    subprocess.run(["pkill", "-f", "FruityLang.app"], check=False)
    # an update, as an installed copy does it: the app puts a newer one in its own place
    room = Path.home() / "FruityLang-try"
    room.mkdir(exist_ok=True)
    mine = room / "FruityLang.app"
    subprocess.run(["ditto", str(app), str(mine)], check=True)
    zipped = str(next((ROOT / "dist").glob("*.zip")))
    run = mine / "Contents" / "MacOS" / "FruityLang"
    swapped = subprocess.run([run, "update", zipped],
                             capture_output=True, text=True)  # fmt: skip
    out["update"] = (swapped.stdout + swapped.stderr)[-600:]
    after = subprocess.run([run, "version"],
                           capture_output=True, text=True)  # fmt: skip
    out["after it"] = after.stdout.strip(), sorted(f.name for f in room.iterdir())
    time.sleep(2)
    return out


def window() -> None:
    """Runs in a process of its own: the Studio from the source, asked from inside."""
    import webview

    real, seen = webview.start, dict[str, Any]()

    def look() -> None:
        try:
            time.sleep(14)
            w = webview.windows[0]
            w.evaluate_js(BAD)
            seen["page"] = json.loads(w.evaluate_js(KNOWS))
            picture("studio")
            for v in json.loads(w.evaluate_js(TABS)):
                w.evaluate_js(f"goView('{v}'); 1")
                time.sleep(2)
                picture(f"view-{v}")
                w.evaluate_js(FRAMES)
                time.sleep(3.2)
                seen[v] = w.evaluate_js("window.__got"), busy("WebKit")
            w.evaluate_js("goView('plugins'); 1")
            time.sleep(1)
            w.evaluate_js(FRAMES)
            time.sleep(3.2)
            seen["plugins again"] = w.evaluate_js("window.__got")
            picture("view-plugins-again")
            seen["after"] = json.loads(w.evaluate_js(KNOWS))
        except Exception as e:
            seen["stopped"] = repr(e)
        (SEEN / "window.json").write_text(json.dumps(seen, indent=1), "utf-8")
        os._exit(0)

    def start(*a: Any, **k: Any) -> None:
        threading.Thread(target=look, daemon=True).start()
        real(*a, **k)

    webview.start = start
    from fruitylang.launcher import run_cli

    run_cli(["studio"])
    print("the window ended by itself")


def main() -> None:
    SEEN.mkdir(parents=True, exist_ok=True)
    if sys.argv[1:] == ["window"]:
        return window()
    failed = False
    for name, do in (("engine", engine), ("app", packed)):
        try:
            got = do()
        except Exception as e:
            got, failed = {"failed": repr(e)}, True
        (SEEN / f"{name}.json").write_text(json.dumps(got, indent=1), "utf-8")
        print(name, json.dumps(got, indent=1, ensure_ascii=False))
    try:
        subprocess.run([sys.executable, __file__, "window"], timeout=150, check=False)
    except subprocess.TimeoutExpired:
        print("the window took too long")
    subprocess.run([sys.executable, "-m", "fruitylang.launcher", "daemon", "stop"], check=False)
    f = SEEN / "window.json"
    print("window", f.read_text("utf-8") if f.is_file() else "nothing")
    from fruitylang import __version__

    said = json.loads((SEEN / "app.json").read_text("utf-8"))
    crashed = [x.name for x in (Path.home() / "Library/Logs/DiagnosticReports").glob("*.ips")
               if x.name.lower().startswith(("fruity", "python"))]  # fmt: skip
    print("crash reports:", crashed)
    if crashed:
        raise SystemExit("something crashed")
    left = said.get("left after closing", {})
    if not left or any(x["left"] or not x["before"] for x in left.values()):
        raise SystemExit("something stays when it is closed")
    if not said.get("claude", {}).get("answers"):
        raise SystemExit("Claude Code wasn't connected")
    if failed or said.get("version") != __version__:
        raise SystemExit("the app doesn't run")


if __name__ == "__main__":
    main()
