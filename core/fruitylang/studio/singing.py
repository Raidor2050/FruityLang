"""Your own voice in the loop of the Create tab.

You sing over the loop (or into silence) and what was sung becomes a part of it: cut out where the
voice begins and ends, laid on the loop's own bars, a tail that rings past the end carried round
to the start, as loud as a voice should be, and with a vocal chain of FruityLang's own effects.
The loop grows when you sing for longer. A take remembers its tempo: change the song's and it is
stretched along, without the voice changing its pitch.
"""

from __future__ import annotations

import io
import json
import math
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast

import numpy as np

from fruitylang.studio import cleaning, dress, model, record, suite

if TYPE_CHECKING:
    from fruitylang.studio.service import Studio

MOST = 16  # bars a take grows the loop to
SITS = -19.0  # LUFS of a voice while it sings
COLORS = ("#ff7ad9", "#4fd8ff", "#ffd84d", "#4ff0b8", "#a98bff", "#ff8a3d", "#8cb8ff", "#a6f04f")
NAME = "Voice"


def _load(data: bytes) -> tuple[Any, int]:
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    try:
        x, rate = soundfile.read(io.BytesIO(data), dtype="float32", always_2d=True)  # pyright: ignore
    except Exception:
        raise ValueError("that isn't a recording (send a WAV)") from None
    return np.asarray(x).mean(axis=1), int(rate)


def voiced(x: Any, rate: int) -> tuple[int, int]:
    """Where the voice begins and ends, in samples: louder than the room, not one stray click."""
    hop = max(1, rate // 100)
    n = len(x) // hop
    if n < 10:
        return 0, 0
    loud = np.sqrt((x[: n * hop].reshape(n, hop) ** 2).mean(axis=1) + 1e-12)
    top, room = float(np.percentile(loud, 98)), float(np.percentile(loud, 10))
    on = loud > max(top * 0.06, min(room * 3.0, top * 0.25), 6e-4)
    solid = np.convolve(on.astype(float), np.ones(6), "same") >= 4
    at = np.flatnonzero(solid)
    if not len(at):
        return 0, 0
    # a little before and after: consonants are quiet, and words fade
    return max(0, (int(at[0]) - 6) * hop), min(len(x), (int(at[-1]) + 26) * hop)


def laid(x: Any, rate: int, tempo: float, zero: float, loop: int, bars: int = 0) -> tuple[Any, int]:
    """A take on the loop's own time. `zero`: the second of it where a round of the loop began.
    Gives the sound of so many whole bars, and how many: the loop's, or more when it was sung for
    longer. `bars`: what was asked for; then it is exactly that long, from `zero`."""
    a, b = voiced(x, rate)
    if b - a < rate * 0.15:
        raise ValueError("No voice was heard. Sing a little louder, or closer to the microphone")
    bar = 240.0 / tempo
    first, last = (a / rate - zero) / bar, (b / rate - zero) / bar
    if bars:
        size, begin = bars, 0
        b = min(b, round((zero + bars * bar + 0.4) * rate))
    else:
        begin = math.floor(first / loop + 0.04) * loop  # a breath before the bar is part of it
        size = loop
        while size < min(MOST, last - begin - 0.3):
            size *= 2
    whole = round(size * bar * rate)
    piece = np.array(x[a:b], dtype=np.float32)
    edge = min(len(piece) // 2, rate // 80)
    piece[:edge] *= np.linspace(0, 1, edge)
    piece[-edge:] *= np.linspace(1, 0, edge)
    out = np.zeros(whole, dtype=np.float32)
    at = a - round((zero + begin * bar) * rate)
    np.add.at(out, (at + np.arange(len(piece))) % whole, piece)
    return out, size


def levelled(x: Any, rate: int) -> Any:
    """As loud as a voice should be, and never clipped."""
    y = x - float(x.mean())
    with_gain = 1.0
    try:
        with_gain = 10 ** ((SITS - suite.measure(y, y, rate)[0]) / 20)
    except Exception:  # no sound engine here: by its peak
        with_gain = 0.5 / max(1e-4, float(np.abs(y).max()))
    y = y * min(with_gain, 60.0)
    top = float(np.abs(y).max())
    if top > 0.9:  # only the highest peaks bend
        y = (
            np.tanh(y / 0.9 * 1.1) * 0.9 / math.tanh(1.1 * min(top / 0.9, 4))
            if top < 3
            else y * 0.9 / top
        )
    return y.astype(np.float32)


def _write(path: Path, x: Any, rate: int, **facts: Any) -> None:
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    path.parent.mkdir(parents=True, exist_ok=True)
    soundfile.write(path, x, rate, subtype="PCM_24")  # pyright: ignore
    path.with_suffix(".json").write_text(json.dumps(facts), encoding="utf-8")


def facts(sound: str) -> dict[str, Any]:
    """{"tempo", "bars", "take"?} of a voice of Create's, {} for any other sound."""
    if not sound.lower().endswith(".wav"):
        return {}
    try:
        got = json.loads(Path(sound).with_suffix(".json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    got = cast("dict[str, Any]", got) if isinstance(got, dict) else {}
    return got if got.get("tempo") and got.get("bars") else {}


def known(ins: model.Instrument) -> dict[str, Any]:
    """`facts` of a channel, whatever key its voice was moved to."""
    return facts(ins.source or ins.sound)


def is_voice(song: model.Project, ch: int) -> bool:
    return ch < len(song.rack) and bool(known(song.rack[ch]))


def put(pat: model.Pattern, ch: int, bars: int) -> None:
    """The take, once for as long as it is, over the whole loop."""
    row = [0] * pat.steps()
    again = bars * model.STEPS_PER_BAR if pat.bars % bars == 0 else pat.steps()
    for at in range(0, pat.steps(), again):
        row[at] = 100
    pat.rows[str(ch)] = row
    pat.roll.pop(str(ch), None)
    pat.notes.pop(str(ch), None)


def sing(
    studio: Studio,
    data: bytes,
    *,
    pattern: str | None,
    tempo: float,
    zero: float,
    bars: int = 0,
    channel: int | None = None,
) -> dict[str, Any]:
    """A take, sung over the loop or in silence, into it: a new part, or `channel`'s new take."""
    from fruitylang.studio import create

    if not (10 <= tempo <= 999 and math.isfinite(zero) and 0 <= bars <= MOST):
        raise ValueError("That tempo or start time can't be right")
    x, rate = _load(data)
    x, _ = cleaning.clean(x, rate)
    with studio.lock:
        song = studio.project.model_copy(deep=True)
        create.ours(song)
        pat = create.pattern_of(song, pattern, bars or 2)
        fresh = not pat.channels()
        y, size = laid(x, rate, tempo, zero, pat.bars if not (fresh and bars) else bars, bars)
        y = levelled(y, rate)
        while pat.bars < size:
            create.tile(pat, pat.bars * 2)
        name = record.free_name(song, NAME)
        path = record.folder() / f"{name}.wav"
        _write(path, y, rate, tempo=tempo, bars=size)
        if channel is None or not is_voice(song, channel):
            channel = len(song.rack)
            many = sum(1 for i in range(channel) if is_voice(song, i))
            color = COLORS[many % len(COLORS)]
            insert = record.free_insert(song, [])
            song.rack.append(model.Instrument(name=name, sound=str(path), color=color, insert=insert,  # noqa: E501
                                              cut=True))  # fmt: skip
            song.mixer[str(insert)] = model.Strip(name=name, color=color)
            dress.vocal(song, channel, create.genre_of(song))
        else:
            ins = song.rack[channel]
            ins.sound, ins.source, ins.pitch, ins.fresh = str(path), "", 0, True
        put(pat, channel, size)
        if song.tempo is None:
            song.tempo = tempo
        studio.put(song.model_dump())
        ins = song.rack[channel]
    studio.forget_library()
    return {"pattern": pat.id, "name": pat.name, "bars": pat.bars, "channel": channel,
            "label": ins.name, "color": ins.color, "sound": ins.sound, "part": "voice",
            "size": size, "shape": shape(y)}  # fmt: skip


def shape(x: Any, many: int = 180) -> list[float]:
    """How loud it is along its length, 0 to 1: what a panel draws."""
    n = max(1, len(x) // many)
    peaks = np.abs(x[: n * many]).reshape(-1, n).max(axis=1) if len(x) >= many else np.abs(x)
    top = float(peaks.max()) or 1.0
    return [round(float(v) / top, 3) for v in peaks]


def panels(song: model.Project) -> list[dict[str, Any]]:
    """Every voice in the song with the shape of its sound, for the page."""
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    out: list[dict[str, Any]] = []
    for ch, ins in enumerate(song.rack):
        its = known(ins)
        if not its:
            continue
        try:
            x, _ = soundfile.read(ins.sound, dtype="float32", always_2d=True)  # pyright: ignore
        except Exception:
            continue
        out.append({"channel": ch, "shape": shape(np.asarray(x).mean(axis=1)), **its})
    return out


def retimed(song: model.Project, tempo: float) -> int:
    """The takes at another tempo, each made from the recording as it was sung. How many moved."""
    import soundfile  # pyright: ignore[reportMissingTypeStubs]

    from fruitylang.studio import keys

    moved = 0
    for ins in song.rack:
        its = known(ins)
        if not its or abs(float(its["tempo"]) - tempo) < 0.01:
            continue
        take = Path(str(its.get("take") or ins.source or ins.sound))
        first = facts(str(take)) or its
        path = take
        if abs(float(first["tempo"]) - tempo) >= 0.01:
            try:
                x, rate = soundfile.read(take, dtype="float32", always_2d=True)  # pyright: ignore
            except Exception:
                continue
            x = np.asarray(x).mean(axis=1)
            speed = tempo / float(first["tempo"])
            n = round(int(first["bars"]) * 240.0 / tempo * rate)
            quick = cast("Any", np).interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x)
            tuned = keys.pitch(quick.astype(np.float32)[:, None], -12 * math.log2(speed))
            path = record.folder() / "Other tempos" / f"{take.stem} {tempo:g} BPM.wav"
            _write(path, tuned[:, 0], rate, tempo=tempo, bars=int(first["bars"]), take=str(take))
        up, ins.sound, ins.source, ins.pitch, ins.fresh = ins.pitch, str(path), "", 0, True
        if up:
            keys.repitch(ins, up)
        moved += 1
    return moved
