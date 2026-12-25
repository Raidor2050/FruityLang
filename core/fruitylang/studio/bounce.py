"""Turn clips of notes into clips of audio.

What a clip plays is rendered before the mixer: one recording for each mixer track it goes to,
played on that same track. So the effects, the fader and the automation there still work on it,
and it sounds as it did. The notes stay in the pattern list.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import TYPE_CHECKING, Any, cast

import numpy as np
import soundfile  # pyright: ignore[reportMissingTypeStubs]

from fruitylang.studio import model
from fruitylang.studio.edits import new_id
from fruitylang.studio.record import folder, free_name

if TYPE_CHECKING:
    from pathlib import Path

    from fruitylang.studio.service import Studio

RATE = 44100
QUIET = 1e-5
SAMPLES = (".wav", ".mp3", ".ogg", ".flac", ".aif", ".aiff")


def _plays(pat: model.Pattern) -> set[int]:
    rows = {int(k) for k, row in pat.rows.items() if any(row)}
    return rows | {int(k) for k, notes in pat.roll.items() if notes}


def is_audio(song: model.Project, pat: model.Pattern) -> bool:
    """One recording that starts with the pattern: there are no notes to turn into sound."""
    if any(pat.roll.values()):
        return False
    hits = [(int(k), [i for i, v in enumerate(r) if v]) for k, r in pat.rows.items() if any(r)]
    return bool(hits) and all(
        at == [0] and ch < len(song.rack) and song.rack[ch].sound.lower().endswith(SAMPLES)
        and (pat.bars > 1 or song.rack[ch].cut) for ch, at in hits
    )  # fmt: skip


def _only(song: model.Project, clip: model.Clip, channels: list[int]) -> model.Project:
    """That clip alone, at the start, on those channels, with nothing on the mixer."""
    q = song.model_copy(deep=True)
    q.clips = [clip.model_copy(update={"start": 0.0, "lane": 0, "mute": False})]
    q.automation, q.outside, q.sections, q.mixer = [], [], [], {}
    q.lanes = [model.Lane(name="Track 1")]
    for i, r in enumerate(q.rack):
        r.mute, r.solo = i not in channels, False
    return q


def _render(studio: Studio, song: model.Project, tempo: float) -> Any:
    return np.asarray(studio.here.render(song, tempo, RATE), dtype=np.float32)


def _level(x: Any) -> float:
    y = np.asarray(x, dtype=np.float64)
    return float(np.sqrt(np.mean(y * y))) if y.size else 0.0


def _trim(x: Any, least: int) -> Any:
    """Without the silence after the last sound, but as long as the clip."""
    loud = np.flatnonzero(np.abs(x).max(axis=1) > QUIET)
    return x[: max(least, int(loud[-1]) + 1 if len(loud) else 0)]


def _keep(name: str, x: Any, files: list[Path]) -> Path:
    folder().mkdir(parents=True, exist_ok=True)
    path = folder() / f"{name}.wav"
    if path.exists():
        path = folder() / f"{name} {new_id('b')}.wav"
    files.append(path)
    soundfile.write(path, x, RATE, subtype="FLOAT")
    return path


def _sampler(studio: Studio, song: model.Project, x: Any, files: list[Path]) -> float:
    """What a recording is multiplied by, so that a channel plays it as loud as it was."""
    path = _keep(f"level {new_id('b')}", x, files)
    bars = max(1, math.ceil(len(x) / RATE * float(song.tempo or 120) / 240))
    bars = min(bars, model.MAX_PATTERN)
    q = model.Project(tempo=song.tempo, lanes=[model.Lane(name="Track 1")])
    q.rack = [model.Instrument(name="level", sound=str(path), cut=True)]
    row = [100] + [0] * (bars * model.STEPS_PER_BAR - 1)
    q.patterns = [model.Pattern(id="p", name="level", color="#ffffff", bars=bars, rows={"0": row})]
    q.clips = [model.Clip(id="c", pattern="p", lane=0, start=0, bars=bars)]
    got = _level(_render(studio, q, float(song.tempo or 120))[: len(x)])
    path.unlink()
    files.remove(path)
    return _level(x) / got if got > QUIET else 1.0


def bounce(studio: Studio, body: dict[str, Any]) -> dict[str, Any]:
    """{"clips": [id, ...]}: each becomes audio where it is. `skipped`: those that were already."""
    want = [str(c) for c in cast("list[Any]", body.get("clips") or [])]
    if not want:
        raise ValueError("clips: which ones?")
    if not studio.here.able:
        raise ValueError("FruityLang's plugins need Windows")
    song = studio.project.model_copy(deep=True)
    rev = song.model_dump_json()
    by_id = {c.id: c for c in song.clips}
    if missing := [c for c in want if c not in by_id]:
        raise ValueError(f"there's no clip {missing[0]}")
    tempo = float(song.tempo or 120)
    done: list[str] = []
    skipped: list[str] = []
    files: list[Path] = []
    level = 0.0
    studio.player.stop()
    try:
        for cid in dict.fromkeys(want):
            clip = by_id[cid]
            pat = song.pattern(clip.pattern)
            if pat is None or is_audio(song, pat):
                skipped.append(cid)
                continue
            bars = math.ceil(clip.bars - 1e-6)
            if bars > model.MAX_PATTERN:
                raise ValueError(f"a clip can be up to {model.MAX_PATTERN} bars long for this")
            groups: dict[int, list[int]] = defaultdict(list)
            for ch in sorted(_plays(pat)):
                if ch < len(song.rack) and song.rack[ch].sound and not song.rack[ch].mute:
                    groups[song.rack[ch].insert or 0].append(ch)
            fresh = model.Pattern(
                id=new_id("p"), name=f"{pat.name} audio"[:60], color=pat.color, bars=bars,
                own=model.Own(tempo=tempo, key=song.key, asked=bool(song.key)),
            )  # fmt: skip
            for insert, channels in groups.items():
                x = _render(studio, _only(song, clip, channels), tempo)
                x = _trim(x, int(clip.bars * 240 / tempo * RATE))
                if _level(x) < QUIET:
                    continue
                label = song.rack[channels[0]].name if len(groups) > 1 else pat.name
                name = free_name(song, f"{label} audio"[:40])
                level = level or _sampler(studio, song, x, files)
                path = _keep(name, x * level, files)
                index = len(song.rack)
                song.rack.append(
                    model.Instrument(
                        name=name, sound=str(path), color=pat.color, insert=insert, cut=True
                    )
                )
                fresh.rows[str(index)] = [100] + [0] * (bars * model.STEPS_PER_BAR - 1)
            if not fresh.rows:
                raise ValueError(f'"{pat.name}" makes no sound there, so there is nothing to keep')
            song.patterns.append(fresh)
            clip.pattern, clip.offset = fresh.id, 0.0
            done.append(cid)
        if done:
            with studio.lock:
                if studio.project.model_dump_json() != rev:
                    raise ValueError("The song changed meanwhile. Try it again")
                studio.put(song.model_dump())
    except BaseException:
        for f in files:
            f.unlink(missing_ok=True)
        raise
    if done:
        studio.forget_library()
    return {"clips": done, "skipped": skipped}
