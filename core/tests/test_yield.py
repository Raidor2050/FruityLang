"""FruityLang and FL never play at once: Play pressed in FL stops FruityLang's own player."""

from __future__ import annotations

import time
from types import SimpleNamespace
from typing import Any

from fruitylang.studio.mirror import Mirror


def test_play_in_fl_stops_our_own_player() -> None:
    stopped: list[int] = []
    player = SimpleNamespace(playing=True, alone=True, stop=lambda: stopped.append(1))
    w: Any = Mirror.__new__(Mirror)
    w.studio, w._news, w._short = SimpleNamespace(player=player), None, False
    w._wake = SimpleNamespace(set=lambda: None)
    w.heard("state", {"data": {"playing": True}})
    time.sleep(0.1)
    assert stopped == [1]
    player.alone = False  # FL plays it: nothing to stop
    w.heard("state", {"data": {"playing": True, "rev": 2}})
    time.sleep(0.1)
    assert stopped == [1]
