"""The user's own YouTube: playlists, liked songs and history on the song screen.

Signing in happens on Google's own page, in a window of its own; this never sees a password. The
sign-in stays in the app's own browser profile, as it would in any browser. What is shown is read
by that window from the user's own YouTube pages, when they open the tab, and goes nowhere else.
"""

# pyright: basic
from __future__ import annotations

import json
import logging
import re
import threading
import time
from collections.abc import Callable
from typing import Any

from fruitylang.studio import facts

log = logging.getLogger("fruitylang.studio")

QUIET = "https://www.youtube.com/robots.txt"  # YouTube's own address, without its whole page
SIGN_IN = (
    "https://accounts.google.com/ServiceLogin?service=youtube"
    "&continue=https%3A%2F%2Fwww.youtube.com%2Ffeed%2Fplaylists"
)
PAGES = {"playlists": "/feed/playlists", "history": "/feed/history", "liked": "/playlist?list=LL"}
READ = """
window.flang = null;
fetch(%s, { credentials: "include" }).then(r => r.text()).then(t => {
  const m = /ytInitialData\\s*=\\s*(\\{.*?\\});\\s*<\\/script>/s.exec(t);
  const out = [], kinds = %s;
  const walk = (o) => { if (Array.isArray(o)) o.forEach(walk); else if (o && typeof o === "object")
    for (const k in o) if (kinds.includes(k)) out.push({ [k]: o[k] }); else walk(o[k]); };
  if (m) walk(JSON.parse(m[1]));
  const signed = /"LOGGED_IN":\\s*true/.test(t);
  window.flang = JSON.stringify({ signed, rows: out.slice(0, 200) });
}).catch(e => { window.flang = JSON.stringify({ error: String(e) }); });
"""


class Tube:
    def __init__(self, main: Any, dress: Callable[[int], None] | None = None) -> None:
        self.main, self.dress = main, dress
        self.window: Any = None
        self.lock = threading.Lock()
        self.signing = self.over = False

    def ask(self, what: str) -> dict[str, Any]:
        """For the page: "playlists", "history", "liked", "list:ID", "signin" or "signout"."""
        try:
            if what == "signin":
                return self._sign_in()
            if what == "signout":
                return self._sign_out()
            page = PAGES.get(what)
            m = re.fullmatch(r"list:([\w-]{2,64})", what)
            if m:
                page = f"/playlist?list={m.group(1)}"
            if page is None:
                return {"error": "unknown page"}
            with self.lock:
                got = self._read(page)
        except Exception as e:
            log.warning("youtube: %s", e)
            return {"error": "YouTube didn't answer. Try again"}
        if got.get("error"):
            return {"error": "YouTube can't be reached. Check the internet connection"}
        lists = what == "playlists"
        rows = facts.read_playlists(got["rows"]) if lists else facts.read_rows(got["rows"])
        return {"signed": bool(got["signed"]), "rows": rows}

    # ── the window ────────────────────────────────────────────────────────

    def _open(self) -> Any:
        import webview

        if self.window is None:
            w: Any = webview.create_window(
                "Sign in to YouTube", QUIET, width=520, height=760, hidden=True,
                background_color="#0f0f0f",
            )  # fmt: skip
            w.events.closing += self._closing
            w.events.loaded += self._loaded
            self.window = w
            w.events.loaded.wait(15)
        return self.window

    def _closing(self) -> bool:
        """Its X puts it away; it goes for good with the app."""
        if self.over:
            return True
        self.signing = False
        threading.Thread(target=self._put_away, daemon=True).start()
        return False

    def _put_away(self) -> None:
        self.window.hide()
        self.window.load_url(QUIET)

    def _loaded(self) -> None:
        if not self.signing:
            return
        url = str(self.window.get_current_url() or "")
        if not url.startswith("https://www.youtube.com/") or url == QUIET:
            return
        if self.window.evaluate_js("!!(window.ytcfg && ytcfg.get && ytcfg.get('LOGGED_IN'))"):
            self.signing = False
            self._put_away()
            self.main.evaluate_js("window.refSigned && refSigned()")

    def _read(self, page: str) -> dict[str, Any]:
        w = self._open()
        if str(w.get_current_url() or "") != QUIET:
            w.events.loaded.clear()
            w.load_url(QUIET)
            w.events.loaded.wait(15)
        kinds = ["lockupViewModel", "videoRenderer", "playlistVideoRenderer"]
        w.evaluate_js(READ % (json.dumps(page), json.dumps(kinds)))
        end = time.monotonic() + 25
        while time.monotonic() < end:
            time.sleep(0.12)
            got = w.evaluate_js("window.flang")
            if got:
                return json.loads(got)
        raise TimeoutError(page)

    def _sign_in(self) -> dict[str, Any]:
        w = self._open()
        self.signing = True
        w.load_url(SIGN_IN)
        w.show()
        if self.dress is not None and getattr(w, "native", None) is not None:
            self.dress(int(w.native.Handle.ToInt64()))
        return {"opened": True}

    def _sign_out(self) -> dict[str, Any]:
        w = self._open()
        w.events.loaded.clear()
        w.load_url("https://www.youtube.com/logout")
        w.events.loaded.wait(15)
        self._put_away()
        return {"signed": False, "rows": []}

    def close(self) -> None:
        self.over = True
        if self.window is not None:
            self.window.destroy()
