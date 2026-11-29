"""Copy shared FL-side modules from core/ into fl/ (the files that ship into FL).

``core/fruitylang/bridge/wire.py`` is the source of truth; FL loads it as
``fruity_wire.py`` next to ``device_FruityLang.py``.
"""

from __future__ import annotations

import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COPIES = {
    ROOT / "core" / "fruitylang" / "bridge" / "wire.py": ROOT
    / "fl"
    / "Hardware"
    / "FruityLang"
    / "fruity_wire.py",
}

if __name__ == "__main__":
    for src, dst in COPIES.items():
        shutil.copyfile(src, dst)
        print(f"synced {dst.relative_to(ROOT)}")
