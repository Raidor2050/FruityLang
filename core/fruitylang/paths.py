"""Where FruityLang keeps its files. Stdlib only, and light: the CLI fast path
imports it, so it avoids pathlib (each import costs a few ms at start-up).
"""

from __future__ import annotations

import os
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pathlib import Path

ENV_HOME = "FRUITY_HOME"


def home_dir() -> str:
    return os.environ.get(ENV_HOME) or os.path.join(os.path.expanduser("~"), "FruityLang")


def fruity_home() -> Path:
    """FruityLang's own folder (backups, exports, journal, daemon run files)."""
    from pathlib import Path

    return Path(home_dir())


def run_file_str(*, fake: bool) -> str:
    """The daemon's address card: port, token, pid. One per mode."""
    return os.path.join(home_dir(), "run", "daemon-fake.json" if fake else "daemon.json")


def daemon_log_str(*, fake: bool) -> str:
    return os.path.join(home_dir(), "run", "daemon-fake.log" if fake else "daemon.log")


def run_file(*, fake: bool) -> Path:
    from pathlib import Path

    return Path(run_file_str(fake=fake))


def journal_file() -> Path:
    return fruity_home() / "journal.db"
