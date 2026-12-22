"""Real stems, with a stand-in for the model: everything around it is the real thing."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from fruitylang.studio import ort, stems


def test_pieces_go_back_together_without_a_seam() -> None:
    x = np.random.default_rng(0).normal(size=(2, stems.RATE * 9)).astype(np.float32) * 0.1
    done: list[float] = []
    out = stems.split(x, lambda p: np.stack([p[0] * k for k in (1, 0.5, 0, -0.5)]), done.append)
    assert out.shape == (4, *x.shape) and done[-1] <= 1
    assert abs(out.sum(0) - x).max() < 2e-3


@pytest.mark.parametrize("had", [48000, 96000, 22050])
def test_resampling_keeps_a_tone_a_tone(had: int) -> None:
    t = np.arange(had) / had
    x = np.sin(2 * np.pi * 440 * t)[None].repeat(2, 0).astype(np.float32)
    y = stems.resample(x, had, 44100)
    want = np.sin(2 * np.pi * 440 * np.arange(y.shape[1]) / 44100)
    assert y.shape[1] == 44100 and abs(y[0, 200:-200] - want[200:-200]).max() < 1e-3


def test_the_job_writes_what_there_is_and_leaves_out_what_there_is_not(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import soundfile

    class Drums:  # hears drums and nothing else
        def __init__(self, *_: Any) -> None: ...

        def run(self, x: Any, *_: Any) -> Any:
            return np.stack([x[0], x[0] * 0, x[0] * 0, x[0] * 0])[None]

    monkeypatch.setattr(ort, "Model", Drums)
    t = np.arange(44100 * 8) / 44100
    x = np.sin(2 * np.pi * 55 * t) * np.exp(-(t % 0.5) * 20) * 0.8
    soundfile.write(tmp_path / "in.wav", np.stack([x, x], 1), 44100)
    job = tmp_path / "job.json"
    job.write_text(
        json.dumps({"sound": str(tmp_path / "in.wav"), "into": str(tmp_path / "o"), "model": "x"})
    )
    assert stems.work(job) == 0
    row = json.loads((tmp_path / "o" / "stems.json").read_text())
    assert row["files"] == {"drums": "Drums.wav"} and abs(row["tempo"] - 120) < 0.5
    assert row["notes"]["drums"] and not row["notes"]["vocals"]
    assert {f.name for f in (tmp_path / "o").glob("*.wav")} == {"Drums.wav"}
