"""The installer's window: what was found, one button, what happened. Plain Tk, so it runs on a
PC that has nothing yet (the Studio's own window needs WebView2)."""

# pyright: basic
from __future__ import annotations

import contextlib
import ctypes
import queue
import subprocess
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog
from typing import Any

from fruitylang import __version__, update
from fruitylang.setup import installer, locate

BLACK, INK, DIM, LIFT = "#000000", "#fbf5ea", "#b0a899", "#1c1915"
PEEL, OK, BAD = "#ff8a3d", "#a6f04f", "#ff6370"
FACE = "Bahnschrift"


class Window:
    def __init__(self, plan: installer.Plan) -> None:
        with contextlib.suppress(OSError):
            ctypes.WinDLL("shcore").SetProcessDpiAwareness(1)
        ctypes.WinDLL("shell32").SetCurrentProcessExplicitAppUserModelID(
            ctypes.c_wchar_p("FruityLang.Installer")
        )
        self.plan = plan
        self.inbox: queue.Queue[Any] = queue.Queue()
        self.busy = False
        self.root = tk.Tk()
        self.z = self.root.winfo_fpixels("1i") / 96
        self.root.title("Install FruityLang")
        self.root.configure(bg=BLACK)
        self.root.resizable(False, False)
        w, h = self.px(620), self.px(600)
        x, y = (self.root.winfo_screenwidth() - w) // 2, (self.root.winfo_screenheight() - h) // 3
        self.root.geometry(f"{w}x{h}+{x}+{y}")
        box = tk.Frame(self.root, bg=BLACK)
        box.pack(fill="both", expand=True, padx=self.px(38), pady=self.px(28))
        self.label(box, "FruityLang", 30, INK).pack(anchor="w")
        tagline = "Make music by saying it, playing it or drawing it."
        self.label(box, tagline, 12, DIM).pack(anchor="w", pady=(0, self.px(20)))

        self.rows: dict[str, tuple[tk.Label, tk.Label]] = {}
        names = {
            "program": "FruityLang",
            "fl": "FL Studio",
            "claude": "Claude Code",
            "webview": "App window",
        }
        for rid, name in names.items():
            self.row(box, rid, name)
        self.change = self.link(self.rows["fl"][1].master, "Find it", self.pick_fl)
        self.change.pack(side="right", anchor="n")
        self.words = self.link(self.rows["claude"][1].master, "Copy a prompt", self.copy)

        self.options = tk.Frame(box, bg=BLACK)
        self.options.pack(anchor="w", fill="x", pady=(self.px(16), 0))
        self.claude = tk.BooleanVar(value=plan.claude)
        self.login = tk.BooleanVar(value=plan.login)
        self.links = tk.BooleanVar(value=plan.shortcuts)
        self.live = tk.BooleanVar(value=plan.fl)
        self.tick("Connect Claude Code, and get it if it isn't here", self.claude)
        self.tick("Link FL Studio live as well (adds loopMIDI, Windows asks first)", self.live)
        self.tick("Start with Windows, so it opens at once", self.login)
        self.tick("Add Start menu and desktop shortcuts", self.links)

        foot = tk.Frame(box, bg=BLACK)
        foot.pack(side="bottom", fill="x")
        self.go = tk.Button(
            foot,
            text="Install",
            command=self.start,
            font=(FACE, 15, "bold"),
            bg=PEEL,
            fg="#1d0d00",
            activebackground="#ff9b58",
            activeforeground="#1d0d00",
            disabledforeground="#5a3a20",
            bd=0,
            relief="flat",
            cursor="hand2",
            padx=self.px(32),
            pady=self.px(8),
        )
        self.go.pack(side="right")
        left = tk.Frame(foot, bg=BLACK)
        left.pack(side="left")
        self.where = self.label(left, "", 10, DIM)
        self.where.configure(wraplength=self.px(330), justify="left")
        self.where.pack(anchor="w")
        self.move = self.link(left, "Change folder", self.pick_folder)
        self.move.pack(anchor="w")
        self.show_where()

        self.root.after(30, self.dress)
        self.root.bind("<Return>", lambda _e: self.go.invoke())
        self.look()
        self.root.after(60, self.pump)

    # ── pieces ─────────────────────────────────────────────────────────────

    def px(self, n: float) -> int:
        return int(n * self.z)

    def label(self, parent: Any, text: str, size: int, color: str) -> tk.Label:
        return tk.Label(parent, text=text, font=(FACE, size), bg=BLACK, fg=color, anchor="w")

    def link(self, parent: Any, text: str, act: Any) -> tk.Label:
        a = self.label(parent, text, 11, PEEL)
        a.configure(cursor="hand2")
        a.bind("<Button-1>", lambda _e: act())
        return a

    def row(self, parent: Any, rid: str, name: str) -> None:
        f = tk.Frame(parent, bg=BLACK)
        f.pack(fill="x", pady=self.px(5))
        dot = self.label(f, "\u25cf", 10, DIM)
        dot.pack(side="left", anchor="n", pady=(self.px(3), 0), padx=(0, self.px(12)))
        title = self.label(f, name, 13, INK)
        title.configure(width=12)
        title.pack(side="left", anchor="n")
        text = self.label(f, "", 11, DIM)
        text.configure(wraplength=self.px(300), justify="left")
        text.pack(side="left", anchor="n", pady=(self.px(2), 0))
        self.rows[rid] = (dot, text)

    def tick(self, text: str, var: tk.BooleanVar) -> None:
        tk.Checkbutton(
            self.options,
            text=text,
            variable=var,
            font=(FACE, 11),
            bg=BLACK,
            fg=INK,
            selectcolor=LIFT,
            activebackground=BLACK,
            activeforeground=INK,
            bd=0,
            highlightthickness=0,
            cursor="hand2",
            anchor="w",
        ).pack(anchor="w", pady=self.px(1))

    def dress(self) -> None:
        """A dark title bar."""
        hwnd = ctypes.WinDLL("user32").GetParent(self.root.winfo_id())
        on = ctypes.c_int(1)
        for attribute in (20, 19):
            ctypes.WinDLL("dwmapi").DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(on), 4)

    def set(self, rid: str, kind: str, text: str) -> None:
        dot, label = self.rows["fl" if rid == "loopmidi" else rid]
        dot.configure(fg={"ok": OK, "fail": BAD, "note": PEEL}.get(kind, DIM))
        label.configure(text=text)

    def show_where(self) -> None:
        self.where.configure(text=f"Goes in {self.plan.folder}")

    # ── looking ────────────────────────────────────────────────────────────

    def look(self) -> None:
        for rid in self.rows:
            self.set(rid, "doing", "Looking")
        threading.Thread(target=lambda: self.inbox.put(installer.look()), daemon=True).start()

    def show_found(self, f: installer.Found) -> None:
        self.set("program", "ok", f"Version {__version__}, ready to install")
        if f.fl is None:
            self.set("fl", "note", "Not found, and not needed. Only for exports to it")
        elif f.fl_version not in (None, locate.SUPPORTED):
            self.set("fl", "note", f"Version {f.fl_version} at {f.fl}. Exports are made for 21")
        else:
            self.set("fl", "ok", str(f.fl))
        self.change.configure(text="Find it" if f.fl is None else "Change")
        self.set(
            "claude", "ok" if f.claude else "note",
            "Found. It will be connected" if f.claude else "To be installed, then connected",
        )  # fmt: skip
        web = "WebView2 found" if f.webview else "WebView2, to be installed"
        self.set("webview", "ok" if f.webview else "note", web)

    def copy(self) -> None:
        """What to tell Claude when it couldn't be connected from here."""
        from fruitylang.setup import claude_link

        self.root.clipboard_clear()
        self.root.clipboard_append(claude_link.words(self.plan.folder / f"{installer.APP}.exe"))
        self.words.configure(text="Copied")

    def pick_fl(self) -> None:
        path = filedialog.askopenfilename(
            title="Where is FL Studio?", filetypes=[("FL Studio", "FL64.exe FL.exe")]
        )
        if path:
            locate.choose_fl(path)
            self.look()

    def pick_folder(self) -> None:
        path = filedialog.askdirectory(title="Install FruityLang in")
        if path and not self.busy:
            p = Path(path)
            self.plan.folder = p if p.name == installer.APP else p / installer.APP
            self.show_where()

    # ── installing ─────────────────────────────────────────────────────────

    def start(self) -> None:
        self.plan.claude = self.claude.get()
        self.plan.fl = self.live.get()
        self.plan.login = self.login.get()
        self.plan.shortcuts = self.links.get()
        self.busy = True
        self.go.configure(state="disabled", text="Installing")
        for w in (self.options, self.change, self.move):
            w.pack_forget()
        threading.Thread(target=self.work, daemon=True).start()

    def work(self) -> None:
        good = False
        try:
            for step in installer.run(self.plan):
                good = good or (step.id == "program" and step.kind == "ok")
                self.inbox.put(step)
        except Exception as e:
            self.inbox.put(installer.Step("program", "fail", f"Something went wrong: {e}"))
            good = False
        self.inbox.put(good)

    def pump(self) -> None:
        while not self.inbox.empty():
            item = self.inbox.get()
            if isinstance(item, installer.Found):
                self.show_found(item)
            elif isinstance(item, installer.Step):
                self.set(item.id, item.kind, item.text)
                if item.id == "claude" and item.kind in ("note", "fail"):
                    self.words.pack(side="right", anchor="n")
            elif item:
                self.go.configure(state="normal", text="Open FruityLang", command=self.open)
            else:
                self.go.configure(state="normal", text="Try again", command=self.start)
        self.root.after(60, self.pump)

    def open(self) -> None:
        exe = self.plan.folder / f"{installer.APP}.exe"
        subprocess.Popen(
            [str(exe)],
            env=update.clean_env(),
            close_fds=True,
            cwd=str(exe.parent),
            creationflags=0x00000010 | 0x00000200,  # a console of its own, which it hides
        )
        self.root.destroy()


def show(plan: installer.Plan) -> int:
    Window(plan).root.mainloop()
    return 0
