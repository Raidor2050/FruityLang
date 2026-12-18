"""Studio service: the project on disk, the live player and the sound library, in the daemon."""

from __future__ import annotations

import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.paths import fruity_home
from fruitylang.studio import assets, model
from fruitylang.studio.player import Player

if TYPE_CHECKING:
    from fruitylang.daemon.engine import Engine


class Studio:
    def __init__(self, engine: Engine, path: Path | None = None) -> None:
        self.engine = engine
        self.path = path or fruity_home() / "studio" / "current.json"
        self.project = model.load(self.path) if self.path.is_file() else model.starter()
        self._library: list[assets.Sound] | None = None
        self._lock = threading.RLock()
        self.rev = 0
        self.player = Player(engine.raw, lambda: self.project, self._emit)

    def _emit(self, event: dict[str, Any]) -> None:
        self.engine.emit("studio", event)

    # ── project ───────────────────────────────────────────────────────────

    def get(self) -> dict[str, Any]:
        return model.as_json(self.project)

    def put(self, doc: dict[str, Any]) -> dict[str, Any]:
        project = model.Project.model_validate(doc)
        with self._lock:
            self.project = project
            model.save(project, self.path)
            self.rev += 1
            rev = self.rev
        self.player.refresh()
        self._emit({"event": "project", "rev": rev})
        return {"saved": True, "length": project.length(), "rev": rev}

    # ── library ───────────────────────────────────────────────────────────

    def library(self, *, refresh: bool = False) -> list[dict[str, Any]]:
        if self._library is None or refresh:
            from fruitylang.setup.install import find_fl_user_dir

            self._library = assets.library(find_fl_user_dir(None))
        return [s.as_dict() for s in self._library]

    def load(self, path: str) -> dict[str, Any]:
        p = Path(path)
        if self._library is not None and str(p) not in {s.path for s in self._library}:
            raise ValueError("that sound isn't in the library")
        before = int(self.engine.raw("transport.get_state", {})["counts"]["channels"])
        assets.load_into_fl(p)
        return {"channels_before": before}
