"""Moving a song, or one sound, to another key. Drums stay put.

Notes keep their place in the scale (the third stays the third), so major to minor works too.
Samples are re-pitched without changing their length, into a new file.
"""

# pyright: basic
from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home
from fruitylang.studio import assets, genres, model
from fruitylang.studio.roles import DRUMS, role

AUDIO = (".wav", ".mp3", ".ogg", ".flac", ".aif", ".aiff")


def tidy(key: str) -> tuple[int, str]:
    root, scale = genres.parse_key(key)
    return root, scale or "major"


def spell(root: int, scale: str) -> str:
    return f"{genres.KEYS[root % 12]} {scale}"


def relative(key: str) -> str:
    """The key that shares its notes: C major <-> A minor."""
    root, scale = tidy(key)
    return spell(root + 3, "major") if scale != "major" else spell(root + 9, "minor")


def mover(old: str, new: str) -> Any:
    """A function taking a note in `old` to the same place in `new`, the shortest way."""
    (r0, s0), (r1, s1) = tidy(old), tidy(new)
    shift = (r1 - r0 + 5) % 12 - 5
    a, b = genres.SCALES[s0], genres.SCALES[s1]

    def move(note: int) -> int:
        octave, pc = divmod(note - r0, 12)
        if s0 != s1 and pc in a:
            pc = b[a.index(pc)]
        out = r0 + octave * 12 + pc + shift
        return out if 0 < out <= 127 else note

    return move, shift


def change(song: model.Project, new: str, now: str, names: dict[int, str]) -> model.Project:
    """The whole song in another key. `now` is its key; `names` maps channel to name."""
    new = spell(*tidy(new))
    out = song.model_copy(deep=True)
    move, shift = mover(now, new)
    drums = {i for i, n in names.items() if role(n) in DRUMS}
    pitched: set[int] = set()
    for p in out.patterns:
        for k, notes in p.notes.items():
            if int(k) not in drums:
                # 0 means the channel's root, C5: it has to move like any other note
                row = p.rows.get(k, [])
                p.notes[k] = [
                    move(n or model.ROOT) if n or (i < len(row) and row[i]) else 0
                    for i, n in enumerate(notes)
                ]
                pitched.add(int(k))
        for k, roll in p.roll.items():
            if int(k) not in drums:
                p.roll[k] = [(s, ln, move(n), v) for s, ln, n, v in roll]
                pitched.add(int(k))
    for i, ins in enumerate(out.rack):
        # a loop or vocal played as recorded: the recording itself has to move
        used = any(str(i) in p.rows for p in out.patterns)
        if used and i not in pitched and i not in drums and ins.sound.lower().endswith(AUDIO):
            repitch(ins, (ins.pitch + shift + 12) % 24 - 12)
    out.original_key = song.original_key or spell(*tidy(now))
    out.key = new
    return out


def repitch(ins: model.Instrument, semitones: int) -> None:
    """Play this sample `semitones` away from the original recording, same length."""
    source = ins.source or ins.sound
    if not source.lower().endswith(AUDIO):
        raise ValueError("only samples can be re-pitched: move a synth's notes instead")
    ins.source, ins.pitch = source, semitones
    ins.sound = source if semitones == 0 else str(shifted(Path(source), semitones))


def shifted(path: Path, semitones: int) -> Path:
    if not -24 <= semitones <= 24:
        raise ValueError("semitones go from -24 to 24")
    dst = fruity_home() / "Samples" / "Pitched" / f"{path.stem} {semitones:+d}.wav"
    if dst.is_file() and dst.stat().st_mtime >= path.stat().st_mtime:
        return dst
    import soundfile

    try:
        raw, rate = soundfile.read(io.BytesIO(assets.audio(path)), dtype="float32", always_2d=True)
    except OSError:
        raise ValueError(f"can't find {path.name}") from None
    except Exception:
        raise ValueError(f"can't read {path.name}") from None
    dst.parent.mkdir(parents=True, exist_ok=True)
    soundfile.write(dst, pitch(raw, semitones), rate, subtype="PCM_24")
    return dst


def pitch(x: Any, semitones: float) -> Any:
    """Phase vocoder: stretch by the ratio, then play it back faster or slower."""
    import numpy as np

    ratio, size, hop = 2 ** (semitones / 12), 2048, 512
    window = np.hanning(size + 1)[:-1].astype(np.float32)
    out = np.zeros_like(x)
    turn = 2 * np.pi * hop * np.arange(size // 2 + 1) / size
    for c in range(x.shape[1]):
        y = np.pad(x[:, c], (size, size * 2))
        frames = 1 + (len(y) - size) // hop
        at = np.arange(frames)[:, None] * hop + np.arange(size)[None, :]
        spec = np.fft.rfft(y[at] * window, axis=1)
        size_, angle = np.abs(spec), np.angle(spec)
        steps = np.arange(0, frames - 1, 1 / ratio)
        long = np.zeros(len(steps) * hop + size, np.float32)
        weight = np.zeros_like(long)
        phase, jump = angle[0].copy(), np.diff(angle, axis=0) - turn
        jump = turn + jump - 2 * np.pi * np.round(jump / (2 * np.pi))
        for i, s in enumerate(steps):
            k = int(s)
            mag = size_[k] + (s - k) * (size_[k + 1] - size_[k])
            if k and size_[k].sum() > 2.5 * size_[k - 1].sum():
                phase = angle[k].copy()  # an attack: start clean, so drums and plucks stay sharp
            long[i * hop : i * hop + size] += np.fft.irfft(mag * np.exp(1j * phase)) * window
            weight[i * hop : i * hop + size] += window**2
            phase = phase + jump[k]
        long /= np.maximum(weight, 0.1)
        want = (np.arange(len(x)) + size) * ratio
        out[:, c] = np.interp(want, np.arange(len(long)), long)
    top = float(np.abs(out).max(initial=0))
    return out / top * 0.99 if top > 0.99 else out
