"""The room's noise out of a take, and telling what is wrong with a microphone."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile  # pyright: ignore[reportMissingTypeStubs]

from fruitylang.studio import cleaning

RATE = 48000


def voice(secs: float = 6, level: float = 0.15) -> tuple[Any, Any]:
    """Something sung with pauses, and when it sounds."""
    t = np.arange(int(RATE * secs)) / RATE
    f = 220 * 2 ** (0.3 / 12 * np.sin(2 * np.pi * 5 * t))
    x = sum(np.sin(2 * np.pi * np.cumsum(f) * k / RATE) / k**1.3 for k in range(1, 12))
    gate = np.clip(np.sin(2 * np.pi * t / 1.5) * 4, 0, 1)
    return level * x * gate, gate


def hiss(n: int, db: float) -> Any:
    return np.random.default_rng(3).normal(size=n) * 10 ** (db / 20)


def level(x: Any) -> float:
    return float(20 * np.log10(np.sqrt((np.asarray(x, np.float64) ** 2).mean()) + 1e-12))


@pytest.mark.parametrize("secs", [6, 130])
def test_the_room_goes_and_the_voice_stays(secs: float) -> None:
    v, gate = voice(secs)
    n = hiss(len(v), -48)
    y, less = cleaning.clean(v + n, RATE)
    still, sung = gate == 0, gate == 1
    assert len(y) == len(v) and less > 9
    assert level(y[still]) < level(n[still]) - 9
    assert abs(level(y[sung]) - level(v[sung])) < 0.5
    assert level(y[sung] - v[sung]) < level(n[sung])  # nothing worse than the room was


def test_what_has_no_noise_or_no_pause_is_left_alone() -> None:
    v, _ = voice()
    y, less = cleaning.clean(v, RATE)
    assert less == 0 and level(y - v) < level(v) - 40
    t = np.arange(RATE * 4) / RATE
    guitar = 0.2 * np.sin(2 * np.pi * 110 * t) + hiss(len(t), -40)
    y, less = cleaning.clean(guitar, RATE)
    assert less == 0 and level(y - guitar) < level(guitar) - 30


def test_a_microphone_is_told_what_is_wrong() -> None:
    v, _ = voice()
    good = cleaning.look(v + hiss(len(v), -70), RATE)
    assert good["ok"] and good["say"] == "It sounds good"
    t = np.arange(len(v)) / RATE
    hum = cleaning.look(v + hiss(len(v), -70) + 0.004 * np.sin(2 * np.pi * 50 * t), RATE)
    assert hum["hum"] == 50 and not hum["ok"]
    assert "loud" in " ".join(cleaning.look(np.clip(v * 9, -1, 1), RATE)["tips"])
    assert cleaning.look(np.zeros(RATE * 3), RATE)["say"] == "Nothing comes in"
    cut = v + hiss(len(v), -60)
    for i in range(5000, len(cut) - 600, 1024):
        cut[i : i + 256] = 0  # what a starved recording looks like
    assert "gaps" in cleaning.look(cut, RATE)["tips"][0]


def test_a_take_is_cleaned_and_the_raw_one_kept(tmp_path: Path, monkeypatch: Any) -> None:
    from fruitylang.studio import record

    monkeypatch.setattr(record, "folder", lambda: tmp_path)
    v, _ = voice()
    wav = io.BytesIO()
    soundfile.write(wav, v + hiss(len(v), -48), RATE, format="WAV", subtype="PCM_24")
    path = tmp_path / "Recording 1.wav"
    path.write_bytes(wav.getvalue())
    assert record.without_room(path) > 9
    assert record.raw_of(path).read_bytes() == wav.getvalue()
    assert soundfile.info(path).frames == len(v)
    assert record.raw_of(record.raw_of(path)) == record.raw_of(path)


def test_a_low_cut_alone_leaves_the_room_in(tmp_path: Path) -> None:
    from fruitylang.studio import record

    v, gate = voice()
    x = v + hiss(len(v), -48) + 0.05 * np.sin(2 * np.pi * 25 * np.arange(len(v)) / RATE)
    y, less = cleaning.clean(x, RATE, 0, 120)
    assert less == 0 and level(y[gate == 0]) == pytest.approx(-48, abs=1)
    path = tmp_path / "Recording 1.wav"
    soundfile.write(path, x * 2, RATE, subtype="FLOAT")
    record.without_room(path, 24, 80)
    assert soundfile.info(path).subtype == "FLOAT"


def test_a_take_gets_its_studio_sound(monkeypatch: Any) -> None:
    from fruitylang.studio import dress, model

    def found(name: str) -> Path:
        return Path(f"C:/x/VoiceNox/Studio/{name}")

    def plugin(_: Path) -> str:
        return "VoiceNox"

    monkeypatch.setattr(dress.catalog, "effect", found)
    monkeypatch.setattr(dress.catalog, "plugin_of", plugin)
    song, strip = model.Project(key="F minor"), model.Strip()
    assert dress.studio(song, strip, "Studio Pop")
    fx = strip.effects["0"]
    assert fx is not None and fx.knobs == {"key": 5 / 11, "scale": 2 / 6}
