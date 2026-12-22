"""The live ears of the Create tab: their model is fetched once, checked, and never half there."""

# pyright: basic

from __future__ import annotations

import base64
import hashlib
import io
import threading
import zipfile
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from fruitylang.studio import ears, hearing


@pytest.fixture
def shelf(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> bytes:
    """A release page with a small model on it."""
    box = io.BytesIO()
    with zipfile.ZipFile(box, "w") as z:
        for name in (*hearing.FILES, "ABOUT.txt", "../other.txt"):
            z.writestr(name, name)
    data = box.getvalue()
    monkeypatch.setattr(hearing, "fruity_home", lambda: tmp_path)
    monkeypatch.setattr(hearing, "SIZE", len(data))
    monkeypatch.setattr(hearing, "SUM", hashlib.sha256(data).hexdigest())
    monkeypatch.setattr(hearing.urllib.request, "urlopen", lambda *_a, **_k: io.BytesIO(data))
    return data


def _fetch() -> tuple[bool, hearing.Fetch]:
    done, came = threading.Event(), []
    f = hearing.Fetch()

    def then(ok: bool) -> None:
        came.append(ok)
        done.set()

    f.start(then, lambda _p: None)
    assert done.wait(10)
    return came[0], f


def test_the_model_is_fetched_checked_and_unpacked(shelf: bytes, tmp_path: Path) -> None:
    assert not hearing.here()
    ok, f = _fetch()
    assert ok and hearing.here() and not f.busy
    assert not (tmp_path / "other.txt").exists() and not list(tmp_path.rglob("other.txt"))
    assert [p.name for p in (tmp_path / "hearing").iterdir()] == [
        hearing.MODEL
    ]  # nothing left over


def test_live_voice_is_offered_until_it_is_here(
    shelf: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hearing, "able", lambda: True)
    told: list[dict[str, Any]] = []
    done = threading.Event()

    def heard(e: dict[str, Any]) -> None:
        told.append(e)
        if "came" in e:
            done.set()

    e = ears.Ears(heard)
    e._able = (True, "")  # Windows' own is there meanwhile
    assert e.state()["offer"] == len(shelf) and not e.state()["here"]
    e.get()
    assert done.wait(10) and told[-1]["came"]
    now = e.state()
    assert now["here"] and now["live"] and not now["offer"] and now["fetching"] is None
    assert not ears.Ears(heard, fake=True).offer()


def test_a_wrong_file_is_never_used(
    shelf: bytes, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(hearing, "SUM", "0" * 64)
    ok, f = _fetch()
    assert not ok and not hearing.here() and "internet" in f.why
    assert not list((tmp_path / "hearing").iterdir())


def test_words_the_model_leans_towards_are_in_its_own_letters() -> None:
    some = hearing.leaning()
    assert "FOUR ON THE FLOOR" in some and "SUB BASS" in some and "PLAY IT ALL" in some
    assert all(c.isalpha() or c in " '" for s in some for c in s)


class _Said:
    """A recogniser that hears a word for each piece of sound."""

    def __init__(self) -> None:
        self.words = ["give", "me", "some", "drums", "and", "a", "bass", "that", "goes", "la"]
        self.n = 0

    def fresh(self) -> None:
        self.n = 0

    def feed(self, _sound: Any) -> tuple[str, bool]:
        self.n += 1
        return " ".join(self.words[: self.n]), False


def test_the_microphones_sound_becomes_commands_until_the_hum(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(ears.Ears, "can_live", lambda _s: True)
    told: list[dict[str, Any]] = []
    hum = threading.Event()

    def heard(e: dict[str, Any]) -> None:
        told.append(e)
        if (e.get("command") or {}).get("hum"):
            hum.set()

    e = ears.Ears(heard, fake=True)
    e._hearing = _Said()  # type: ignore[assignment]
    assert e.start()["live"]
    pcm = base64.b64encode(np.zeros(1600, "<i2").tobytes()).decode()
    for _ in range(11):
        e.sound(pcm)
    assert hum.wait(5)
    did = [x["command"] for x in told if x.get("command")]
    assert [(c["do"], c["part"]) for c in did] == [("add", "drums"), ("add", "bass")]
    assert e.deaf  # "la la" is the tune
    e.stop()
    assert not e.on and not e.live
