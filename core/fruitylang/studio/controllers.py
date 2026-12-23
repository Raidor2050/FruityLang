"""What a MIDI controller's knobs, faders and buttons do in FruityLang.

The page does the work (studio/web/learn.js): it hears every message, knows every control on the
screen, and what each one is linked to. Here is where that is kept. A link for every song is in
`controllers.json`; a link for one song is in the song itself (`Project.links`), and wins.
"""

from __future__ import annotations

import contextlib
import json
import threading
from typing import Any, Literal

from pydantic import BaseModel, Field

from fruitylang.paths import fruity_home
from fruitylang.studio import model

LOCK = threading.Lock()


class Device(BaseModel):
    """One controller, by the name Windows gives it."""

    auto: bool = True  # FruityLang sets it up by itself; links made by hand still win
    take: Literal["scale", "pickup", "jump"] = "scale"


class Kept(BaseModel):
    links: list[model.Link] = Field(default_factory=list[model.Link], max_length=2000)
    devices: dict[str, Device] = Field(default_factory=dict)


def read() -> Kept:
    with contextlib.suppress(OSError, ValueError):
        at = fruity_home() / "controllers.json"
        return Kept.model_validate_json(at.read_text(encoding="utf-8"))
    return Kept()


def write(body: dict[str, Any]) -> Kept:
    kept = Kept.model_validate(body)
    at = fruity_home() / "controllers.json"
    with LOCK:
        at.parent.mkdir(parents=True, exist_ok=True)
        tmp = at.with_name("controllers.json.tmp")
        tmp.write_text(json.dumps(kept.model_dump(), indent=1), encoding="utf-8")
        tmp.replace(at)
    return kept
