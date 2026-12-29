"""Songs you save yourself: ~/FruityLang/Songs/<name>.flang.

The open song is always written to studio/current.json too, so nothing is lost when FruityLang
closes. Saving is the version you chose to keep: this module knows which file the open song belongs
to, and whether it has changed since. A file is only written over when it is this song's own, or
when you said so, and the version before stays in Songs/Backup.
"""

from __future__ import annotations

import contextlib
import hashlib
import json
import re
import shutil
from pathlib import Path
from typing import TYPE_CHECKING, Any

from fruitylang.paths import fruity_home
from fruitylang.studio import model
from fruitylang.studio.files import safe_name

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

KIND = ".flang"
WINDOWS = re.compile(r"(con|prn|aux|nul|com\d|lpt\d)(\..*)?", re.IGNORECASE)  # not file names there


def folder() -> Path:
    return fruity_home() / "Songs"


def kept() -> Path:
    """Where FruityLang puts a song aside that was replaced without being saved."""
    return fruity_home() / "studio" / "songs"


def file_for(name: str) -> Path:
    stem = safe_name(name)
    return folder() / f"{'Song ' if WINDOWS.fullmatch(stem) else ''}{stem}{KIND}"


def read(path: Path) -> model.Project:
    """A saved song. Unlike the open one, a damaged file is said to be damaged and left alone."""
    try:
        doc: Any = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(doc, dict) or not isinstance(doc.get("patterns"), list):  # type: ignore
            raise TypeError
        return model.Project.model_validate(doc)
    except TypeError:
        raise ValueError(f"{path.name} isn't a FruityLang song") from None
    except FileNotFoundError:
        raise ValueError(f"{path.name} isn't there any more") from None
    except ValueError:
        raise ValueError(f"{path.name} is damaged. It may have a copy in Songs/Backup") from None


def music(p: model.Project) -> bool:
    """Is there anything in it to lose?"""
    return bool(p.clips or p.automation or p.outside) or any(
        any(any(r) for r in x.rows.values()) or any(x.roll.values()) for x in p.patterns
    )


def mark(p: model.Project) -> str:
    """What the song is. How it stands with FL, and what was selected, are not part of it."""
    doc = p.model_dump(exclude={"version", "linked", "built", "base", "span"})
    if not doc["swing"]:  # newer than the marks of songs saved before it: only when it's used
        doc.pop("swing")
    for holder in (doc, *doc["arrangements"]):
        for lane in holder["lanes"]:
            if not lane["color"]:
                lane.pop("color")
    for ins in doc["rack"]:
        if not ins["solo"]:
            ins.pop("solo")
        if not ins["held"]:
            ins.pop("held")
    for ins in doc["rack"]:
        ins.pop("stretch")  # newer than 0.29, and it is in the sound's own file
    for pat in doc["patterns"]:
        pat.pop("own")
    for item in [*doc["rack"], *doc["mixer"].values()]:
        item.pop("fresh", None)
        item.pop("late", None)
    for strip in doc["mixer"].values():
        for fx in strip["effects"].values():
            if fx:
                fx.pop("fresh", None)
                fx.pop("late", None)
    return hashlib.sha1(json.dumps(doc, sort_keys=True).encode()).hexdigest()


class Songs:
    def __init__(self, studio: Studio) -> None:
        self.studio = studio
        self._card = studio.path.with_name("saved.json")
        self.path, self._mark = "", ""
        with contextlib.suppress(OSError, ValueError, KeyError, TypeError):
            card = json.loads(self._card.read_text(encoding="utf-8"))
            self.path, self._mark = str(card["path"]), str(card["mark"])
        self._seen: tuple[int, str] = (-1, "")

    def _now(self) -> str:
        s = self.studio
        if self._seen[0] != s.rev:
            with s.lock:
                self._seen = (s.rev, mark(s.project))
        return self._seen[1]

    def belongs(self, path: Path | None, *, same: bool) -> None:
        """The open song is that file's now. `same`: and has nothing the file lacks."""
        self.path = str(path or "")
        self._seen = (-1, "")
        self._mark = self._now() if same else ""
        self._card.parent.mkdir(parents=True, exist_ok=True)
        self._card.write_text(json.dumps({"path": self.path, "mark": self._mark}), "utf-8")

    def changed(self) -> bool:
        """Would opening another song lose something you didn't save?"""
        if not music(self.studio.project):
            return False
        gone = bool(self.path) and not Path(self.path).is_file()
        return gone or self._now() != self._mark

    def state(self) -> dict[str, Any]:
        return {"path": self.path, "changed": self.changed()}

    def save(self, name: str = "", *, replace: bool = False) -> dict[str, Any]:
        """Save the open song. Under another name it becomes a file of its own, and the first one
        stays. ``exists``: another song has that name, so nothing was written (see `replace`)."""
        s = self.studio
        with s.lock:
            name = " ".join(name.split())[:120] or s.project.name
            path = file_for(name)
            own = bool(self.path) and Path(self.path) == path
            if path.exists() and not own and not replace:
                return {"saved": False, "exists": path.stem, "name": name}
            if s.project.name != name:
                s.adopt(s.project.model_copy(update={"name": name}))
            if path.is_file():
                back = folder() / "Backup"
                back.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, back / path.name)
            model.save(s.project, path)
            self.belongs(path, same=True)
        s.emit({"event": "saved", "name": name})
        return {"saved": True, "name": name, "path": str(path)}

    def rows(self, where: Path, kind: str, most: int) -> list[dict[str, Any]]:
        found: list[tuple[float, Path]] = []
        for p in where.glob(f"*{kind}"):
            with contextlib.suppress(OSError):
                found.append((p.stat().st_mtime, p))
        found.sort(reverse=True)
        return [{"name": p.stem, "path": str(p), "when": round(at)} for at, p in found[:most]]

    def file(self, path: str, do: str, name: str = "") -> dict[str, Any]:
        """Rename, copy or delete a saved song. A deleted one waits in Songs/Deleted: "restore"
        puts it back."""
        p, home = Path(path).resolve(), folder().resolve()
        gone = home / "Deleted"
        at = gone if do == "restore" else home
        if p.suffix.lower() != KIND or p.parent != at:
            raise ValueError("that isn't one of the songs you saved")
        if not p.is_file():
            raise ValueError(f"{p.name} isn't there any more")
        mine = bool(self.path) and Path(self.path).resolve() == p

        def free(where: Path, stem: str) -> Path:
            to, n = where / f"{stem}{KIND}", 2
            while to.exists():
                to, n = where / f"{stem} {n}{KIND}", n + 1
            return to

        if do == "rename":
            if not (name := " ".join(name.split())[:120]):
                raise ValueError("Give it a name")
            to = file_for(name).resolve()
            if to != p and to.exists() and not to.samefile(p):
                raise ValueError(f'There is already a song called "{to.stem}"')
            changed = self.changed() if mine else False
            song = read(p)
            song.name = name
            back = home / "Backup"
            back.mkdir(parents=True, exist_ok=True)
            shutil.copy2(p, back / p.name)
            model.save(song, p)
            p.replace(to)
            if mine:
                with self.studio.lock:
                    self.studio.adopt(self.studio.project.model_copy(update={"name": name}))
                    self.belongs(to, same=not changed)
        elif do == "copy":
            to = free(home, re.sub(r" copy( \d+)?$", "", p.stem) + " copy")
            song = read(p)
            song.name = to.stem
            model.save(song, to)
        elif do in ("delete", "restore"):
            gone.mkdir(parents=True, exist_ok=True)
            to = free(gone if do == "delete" else home, p.stem)
            p.replace(to)
            if mine:  # it's still open, as a song that isn't saved
                self.belongs(None, same=False)
        else:
            raise ValueError("rename, copy, delete or restore")
        return {"path": str(to), "name": to.stem}
