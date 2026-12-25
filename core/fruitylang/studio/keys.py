"""Moving a song, or one sound, to another key. Drums stay put.

Notes keep their place in the scale (the third stays the third), so major to minor works too.
Samples are re-pitched without changing their length, into a new file.
"""

# pyright: basic
from __future__ import annotations

import io
import zlib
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
    from fruitylang.studio.bounce import is_audio

    new = spell(*tidy(new))
    out = song.model_copy(deep=True)
    move, shift = mover(now, new)
    drums = {i for i, n in names.items() if role(n) in DRUMS}
    pitched: set[int] = set()
    moved = [p for p in out.patterns if p.own.keyed != "own"]  # those keep their own key
    for p in moved:
        if not is_audio(song, p):
            p.own.key = p.own.key or spell(*tidy(now))
            p.own.shift = (p.own.shift + shift + 24) % 48 - 24
            p.own.turned = tidy(new)[1] if tidy(new)[1] != tidy(p.own.key)[1] else ""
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
        used = any(str(i) in p.rows for p in moved)
        if used and i not in pitched and i not in drums and ins.sound.lower().endswith(AUDIO):
            repitch(ins, (ins.pitch + shift + 12) % 24 - 12)
    out.original_key = song.original_key or spell(*tidy(now))
    out.key = new
    return out


def repitch(ins: model.Instrument, semitones: int, stretch: float | None = None) -> None:
    """Play this sample `semitones` away from the original recording, and `stretch` times as long
    (None: as long as it is now)."""
    source, stretch = ins.source or ins.sound, ins.stretch if stretch is None else stretch
    if not source.lower().endswith(AUDIO):
        raise ValueError("only samples can be re-pitched: move a synth's notes instead")
    stretch = 1.0 if abs(stretch - 1) < 5e-4 else stretch
    same = semitones == 0 and stretch == 1
    sound = source if same else str(shifted(Path(source), semitones, stretch))
    ins.source, ins.pitch, ins.stretch, ins.sound = source, semitones, stretch, sound


def shifted(path: Path, semitones: int, stretch: float = 1) -> Path:
    if not -24 <= semitones <= 24:
        raise ValueError("semitones go from -24 to 24")
    if not 0.25 <= stretch <= 4:
        raise ValueError("that is too far from its own tempo")
    long = "" if stretch == 1 else f" x{stretch:.4f} {zlib.crc32(str(path).encode()):08x}"
    dst = fruity_home() / "Samples" / "Pitched" / f"{path.stem} {semitones:+d}{long}.wav"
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
    soundfile.write(dst, remake(raw, semitones, stretch), rate, subtype="PCM_24")
    return dst


def pitch(x: Any, semitones: float) -> Any:
    return remake(x, semitones)


def remake(x: Any, semitones: float, stretch: float = 1) -> Any:
    """Another pitch and another length in one go: a phase vocoder makes it longer or shorter, and
    playing that back faster or slower moves the pitch. The channels turn together, so the picture
    between the speakers stays, and what surrounds a peak turns with the peak, so it stays solid.
    """
    import numpy as np

    up, size, hop = 2 ** (semitones / 12), 2048, 512
    ratio = up * stretch
    window = np.hanning(size + 1)[:-1].astype(np.float32)
    y = np.pad(np.asarray(x, np.float32), ((size, size * 2), (0, 0))).T
    frames = 1 + (y.shape[1] - size) // hop
    steps = np.arange(0, frames - 1, 1 / ratio)
    long = np.zeros((len(y), len(steps) * hop + size), np.float32)
    weight = np.zeros(long.shape[1], np.float32)
    bins = np.arange(size // 2 + 1)
    turn = (2 * np.pi * hop * bins / size).astype(np.float32)
    had: dict[int, Any] = {}

    def frame(k: int) -> Any:
        """Its spectrum in each channel, how loud each bin is in all, and the angle of the sum."""
        if k not in had:
            for old in [o for o in had if o < k - 1]:
                del had[old]
            spec = np.fft.rfft(y[:, k * hop : k * hop + size] * window, axis=1)
            had[k] = spec, np.abs(spec).sum(axis=0), np.angle(spec.sum(axis=0))
        return had[k]

    phase: Any = None
    for i, s in enumerate(steps):
        k = int(s)
        (spec, all_, angle), (_, all2, angle2) = frame(k), frame(k + 1)
        if phase is None or (k and all_.sum() > 2.5 * frame(k - 1)[1].sum()):
            phase = angle.copy()  # an attack: start clean, so drums and plucks stay sharp
        # the bins around a peak keep their places to it
        peak = np.flatnonzero((all_[1:-1] >= all_[:-2]) & (all_[1:-1] > all_[2:])) + 1
        if len(peak):
            near = peak[np.searchsorted((peak[1:] + peak[:-1]) / 2, bins)]
            now = phase[near] + angle - angle[near]
        else:
            now = phase
        louder = 1 + (s - k) * (np.minimum(all2 / (all_ + 1e-9), 4) - 1)
        spec = spec * (louder * np.exp(1j * (now - angle)))
        at = i * hop
        long[:, at : at + size] += np.fft.irfft(spec, axis=1) * window
        weight[at : at + size] += window**2
        jump = angle2 - angle - turn
        phase = now + turn + jump - 2 * np.pi * np.round(jump / (2 * np.pi))
    long /= np.maximum(weight, 0.1)
    want = np.arange(round(len(x) * stretch)) * up + size * ratio
    out = np.stack([np.interp(want, np.arange(long.shape[1]), c) for c in long], axis=1)
    top = float(np.abs(out).max(initial=0))
    return (out / top * 0.99 if top > 0.99 else out).astype(np.float32)
