"""The Studio's window: a native app window, not a browser tab.

pywebview draws the interface with Windows' own WebView2; there is no address bar, no browser
menu, no browser shortcuts and no fallback to a browser.
"""

# pyright: basic
from __future__ import annotations

import json
import logging
import sys
import threading
from collections.abc import Callable
from typing import Any

from fruitylang import mac
from fruitylang.update import note_window

TITLE = "FruityLang Studio"
MICROPHONE, CAMERA, MIDI = 1, 2, 11  # WebView2's numbers for what a page may ask to use
log = logging.getLogger("fruitylang.studio")


def _message(text: str) -> None:
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(0, text, TITLE, 0x30)
    else:
        print(text)


def _dress(hwnd: int) -> None:
    """A black title bar, and the app's own icon."""
    if sys.platform != "win32":
        return
    import ctypes

    dwm, user = ctypes.windll.dwmapi, ctypes.windll.user32
    on, black = ctypes.c_int(1), ctypes.c_int(0)
    for attribute in (20, 19):  # dark mode: Windows 10 20H1 on, and before
        dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(on), 4)
    dwm.DwmSetWindowAttribute(hwnd, 35, ctypes.byref(black), 4)  # caption colour, Windows 11
    user.SetWindowPos(hwnd, 0, 0, 0, 0, 0, 0x27)  # redraw the frame


def _allow_recording(window: Any) -> None:
    """Let our own page, and only it, use the microphone, MIDI keyboards and the camera (the
    Create tab's head tracking, only once it is switched on there) without a browser prompt.
    Windows' own privacy switches still decide."""
    try:
        from Microsoft.Web.WebView2.Core import (  # pyright: ignore
            CoreWebView2PermissionState,
        )
        from System import Action  # pyright: ignore

        def asked(_sender: Any, e: Any) -> None:
            if str(e.Uri).startswith("http://127.0.0.1:") and int(e.PermissionKind) in (
                MICROPHONE,
                CAMERA,
                MIDI,
            ):
                e.State = CoreWebView2PermissionState.Allow
                e.Handled = True

        def hook() -> None:
            window.native.browser.webview.CoreWebView2.PermissionRequested += asked

        window.native.Invoke(Action(hook))
    except Exception as e:  # the page then asks, as in a browser
        log.warning("microphone permission: %s", e)


def run(address: Callable[[], str], splash: str, *, fake: bool = False) -> None:
    from fruitylang.cli import remote

    def url() -> str:
        """Where the Studio is, once its engine knows this window. One that is just ending, from the
        window before this, is waited for and followed by a new one."""
        for _ in range(3):
            at = address()
            if remote.window_opened(fake=fake):
                break
            remote.stop_daemon(fake=fake)
        return at

    keeper: list[Any] = []
    if sys.platform == "win32":
        import ctypes

        # its own taskbar button, not Python's
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("FruityLang.Studio")
    try:
        import webview
    except Exception as e:
        _message(f"The Studio's window can't start here: {e}")
        return

    def load() -> None:
        from fruitylang.cli.remote import RpcError
        from fruitylang.studio.keepalive import KeepAlive

        native = getattr(window, "native", None)
        if native is not None and sys.platform == "win32":
            _dress(int(native.Handle.ToInt64()))
        elif sys.platform == "darwin":
            mac.dress(window)
        try:
            window.load_url(url())
            keeper.append(KeepAlive(url, window.load_url, window.evaluate_js, fake=fake))
            keeper[0].start()
        except RpcError as e:
            text = json.dumps(f"{e.message} {e.hint or ''}")
            window.evaluate_js(f"document.getElementById('m').textContent = {text}")

    if mac.ON:
        mac.allow_recording()
    webview.settings["ALLOW_DOWNLOADS"] = False
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True
    window: Any = webview.create_window(
        TITLE, html=splash, width=1480, height=900, min_size=(1000, 620),
        background_color="#000000", text_select=False,
    )  # fmt: skip

    def fullscreen() -> bool:
        """For the page's button and F11. Says whether it is full screen now."""
        if mac.ON:
            to = not mac.is_fullscreen(window)
            window.toggle_fullscreen()
            return to
        window.toggle_fullscreen()
        return bool(getattr(window.native, "is_fullscreen", False))

    from fruitylang.studio.tube import Tube

    tube = Tube(window, _dress)

    def youtube(what: str) -> dict[str, Any]:
        """The song screen's Playlists, Liked and History, and signing in for them."""
        return tube.ask(str(what))

    window.expose(fullscreen, youtube)
    window.events.closed += tube.close
    said: list[bool] = []

    def closing() -> bool:
        """First what the page hasn't saved yet, from a thread of its own; then it closes."""
        if said or not keeper:
            return True
        said.append(True)

        def last() -> None:
            try:
                keeper[0].last_word()
            finally:
                window.destroy()

        threading.Thread(target=last, name="fruity-last-word", daemon=True).start()
        return False

    window.events.closing += closing
    note_window()
    if sys.platform == "win32":
        hooked: list[bool] = []

        def ready() -> None:
            if not hooked:
                hooked.append(True)
                _allow_recording(window)

        window.events.loaded += ready
    try:
        from fruitylang import keeping

        folder = keeping.web_folder()
        webview.start(load, debug=False, private_mode=False, storage_path=folder)
        for k in keeper:
            k.stop()
        remote.window_closed(fake=fake)
    except Exception as e:
        _message(
            f"The Studio's window can't start here: {e}"
            if mac.ON
            else "The Studio needs Microsoft's WebView2 runtime, which Windows normally has.\n"
            f"Get it from microsoft.com/edge/webview2, then start FruityLang again.\n\n{e}"
        )
