"""Live speech for the Create tab: words come while they are said, a third of a second behind.

A small streaming recogniser (sherpa-onnx, a Zipformer trained on read English) runs on this
computer, on one thread, and is leaned towards the words people make beats with. Its model is
43 MB, so it isn't inside FruityLang: it is fetched once from FruityLang's own release page into
the FruityLang folder, checked against the sum below, and used from there. The sound comes from
the page, and what FruityLang plays is taken out of it first (quiet.py).

It is quick, but it often mishears. So a second, much better one (`Sharp`, NVIDIA's Parakeet with
110 million weights) listens again to a phrase as soon as something is asked for in it, and what
it hears is what counts. It is fetched the same way.
Nothing that is said leaves this computer, and none of it is kept.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import logging
import math
import shutil
import threading
import urllib.request
import zipfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

import numpy as np

from fruitylang.paths import fruity_home

log = logging.getLogger("fruitylang.hearing")

RATE = 16000
MODEL = "hearing-en-1"
SOURCE = f"https://github.com/Raidor2050/FruityLang/releases/download/v0.14.0/{MODEL}.zip"
SUM = "b80e8c4ea1c41cce9981efa137a0cb772c4a6f9451b35f984ea477ec86859bc6"  # sha256 of the zip
SIZE = 38_312_946  # its bytes
SHARP = "hearing-en-2"  # the second look
SHARP_SOURCE = f"https://github.com/Raidor2050/FruityLang/releases/download/v0.42.0/{SHARP}.zip"
SHARP_SUM = "146d8886c397b9cd00b21b7e37c533c65e8476ab8931709e95cff2dd537ead39"
SHARP_SIZE = 104_604_482
SHARP_LEAN = 2.0
FILES = ("encoder.onnx", "decoder.onnx", "joiner.onnx", "tokens.txt")
LEAN = 2.2  # how much likelier the words of beat making are made
SETTLE = 1.2  # seconds of quiet a new stream starts with
AIR = 0.0008  # how loud the quiet of a room is
PAUSE = 0.7  # seconds of silence that end a phrase


def folder(name: str = "") -> Path:
    return fruity_home() / "hearing" / (name or MODEL)


def here(at: Path | None = None) -> bool:
    at = at or folder()
    return all((at / f).is_file() for f in FILES)


def sharp_here() -> bool:
    return here(folder(SHARP))


def missing() -> list[tuple[str, str, str, int]]:
    """What there is to fetch: name, where, sum, bytes."""
    some = [(MODEL, SOURCE, SUM, SIZE), (SHARP, SHARP_SOURCE, SHARP_SUM, SHARP_SIZE)]
    return [m for m in some if m[2] and not here(folder(m[0]))]


def able() -> bool:
    """Is the engine itself in this build (the model may still have to be fetched)?"""
    try:
        importlib.import_module("sherpa_onnx")
    except Exception as e:
        log.info("no live speech: %s", e)
        return False
    return True


def grab(source: str, size: int, sum_: str, into: Path, tell: Callable[[float], None]) -> None:
    """One known file from the web: refused unless it is exactly the file it should be."""
    seen, told, got = hashlib.sha256(), 0.0, 0
    ask = urllib.request.Request(source, headers={"User-Agent": "FruityLang"})
    with urllib.request.urlopen(ask, timeout=20) as r, into.open("wb") as f:
        while block := r.read(1 << 17):
            got += len(block)
            if got > size:
                raise ValueError("bigger than it should be")
            seen.update(block)
            f.write(block)
            if got / size - told >= 0.02:
                told = got / size
                tell(told)
    if seen.hexdigest() != sum_:
        raise ValueError("not the file it should be")


class Fetch:
    """What is missing, in the background: `part` from 0 to 1."""

    def __init__(self) -> None:
        self.part = 0.0
        self.busy = False
        self.why = ""
        self._lock = threading.Lock()

    def start(self, then: Callable[[bool], None], tell: Callable[[float], None]) -> None:
        with self._lock:
            if self.busy:
                return
            self.busy, self.part, self.why = True, 0.0, ""
        threading.Thread(
            target=self._go, args=(then, tell), name="fruity-hear", daemon=True
        ).start()

    def _go(self, then: Callable[[bool], None], tell: Callable[[float], None]) -> None:
        ok = False
        try:
            self._get(tell)
            ok = True
        except Exception as e:
            log.warning("the speech model didn't come: %s", e)
            self.why = "The download stopped. Check the internet, then try again"
        finally:
            self.busy = False
            then(ok)

    def _get(self, tell: Callable[[float], None]) -> None:
        some = missing()
        every, had = sum(m[3] for m in some), 0
        for name, source, sum_, size in some:

            def far(done: float, had: int = had, size: int = size) -> None:
                self.part = (had + done * size) / every
                tell(self.part)

            self._one(folder(name), source, size, sum_, far)
            had += size

    @staticmethod
    def _one(into: Path, source: str, size: int, sum_: str, far: Callable[[float], None]) -> None:
        into.parent.mkdir(parents=True, exist_ok=True)
        part = into.with_suffix(".part")
        try:
            grab(source, size, sum_, part, far)
            fresh = into.with_suffix(".new")
            shutil.rmtree(fresh, ignore_errors=True)
            fresh.mkdir()
            with zipfile.ZipFile(part) as z:
                for name in (*FILES, "ABOUT.txt"):  # only what is known, by name
                    (fresh / name).write_bytes(z.read(name))
            shutil.rmtree(into, ignore_errors=True)
            fresh.rename(into)
        finally:
            with contextlib.suppress(OSError):
                part.unlink()


def vocabulary(tokens: Path, into: Path) -> Path:
    """The model's word pieces with a score each (commoner ones are first in its list), which
    is what the engine needs to spell the words it is leaned towards."""
    lines: list[str] = []
    for line in tokens.read_text(encoding="utf-8").splitlines():
        piece, _, at = line.rpartition(" ")
        if piece.startswith("<") or piece.startswith("#"):
            continue
        lines.append(f"{piece}\t{-math.log(int(at) + 1) - 2:.4f}")
    into.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return into


def leaning() -> list[str]:
    """The words and phrases of beat making, as the model spells them: capitals, no digits."""
    from fruitylang.studio import create, spoken
    from fruitylang.studio.ears import WORDS

    say: list[str] = [*create.spoken_parts(), *create.HINTS, *spoken.GROOVES, *spoken.SECTIONS]
    say += [*WORDS, "tempo", "b p m", "busier", "simpler", "darker", "brighter", "an octave down",
            "an octave up", "play it all", "send it", "new section", "hi hats", "that goes",
            "four on the floor drums", "a bass line that goes", "a lead that goes", "add a",
            "louder", "quieter", "remove the"]  # fmt: skip
    out: list[str] = []
    for s in say:
        s = " ".join("".join(c if c.isalpha() or c == "'" else " " for c in s).split()).upper()
        if len(s) > 2 and s not in out:
            out.append(s)
    return out


class Hearing:
    """The recogniser with one stream of sound going into it. Not for more than one thread."""

    def __init__(self, at: Path | None = None) -> None:
        at = at or folder()
        engine: Any = importlib.import_module("sherpa_onnx")
        vocab = vocabulary(at / "tokens.txt", at / "pieces.vocab")
        words = at / "leaning.txt"
        words.write_text("\n".join(leaning()) + "\n", encoding="utf-8", newline="\n")
        self._r: Any = engine.OnlineRecognizer.from_transducer(
            tokens=str(at / "tokens.txt"), encoder=str(at / "encoder.onnx"),
            decoder=str(at / "decoder.onnx"), joiner=str(at / "joiner.onnx"),
            num_threads=1, sample_rate=RATE, decoding_method="modified_beam_search",
            max_active_paths=8, blank_penalty=1.0, modeling_unit="bpe", bpe_vocab=str(vocab),
            hotwords_file=str(words), hotwords_score=LEAN, enable_endpoint_detection=True,
            rule1_min_trailing_silence=6.0, rule2_min_trailing_silence=PAUSE,
            rule3_min_utterance_length=18.0,
        )  # fmt: skip
        self._s: Any = None
        self.fresh()

    def feed(self, sound: np.ndarray[Any, Any]) -> tuple[str, bool]:
        """Sound at 16 kHz, -1 to 1: the words of this phrase so far, and whether it's over.
        Perfect silence, which no room has, makes it imagine words: it gets a little air."""
        air = self._room.normal(0, AIR, len(sound)).astype(np.float32)
        self._s.accept_waveform(RATE, sound + air)
        while self._r.is_ready(self._s):
            self._r.decode_stream(self._s)
        text = str(self._r.get_result(self._s)).strip().lower()
        over = bool(self._r.is_endpoint(self._s))
        if over:
            self._r.reset(self._s)
        return text, over

    def fresh(self) -> None:
        """A new stream. It loses the first syllable it hears unless it has heard a room first,
        so it gets a second of a very quiet one."""
        self._s = self._r.create_stream()
        self._room = np.random.default_rng(1)
        self.feed(np.zeros(int(RATE * SETTLE), np.float32))

    def hear(self, sound: np.ndarray[Any, Any], step: float = 0.1) -> Iterable[tuple[str, bool]]:
        n = int(RATE * step)
        for i in range(0, len(sound), n):
            yield self.feed(sound[i : i + n])


class Sharp:
    """The second look: a whole phrase at once, in about a third of a second. Not for more than
    one thread."""

    def __init__(self, at: Path | None = None) -> None:
        at = at or folder(SHARP)
        engine: Any = importlib.import_module("sherpa_onnx")
        vocab = vocabulary(at / "tokens.txt", at / "pieces.vocab")
        words = at / "leaning.txt"
        words.write_text("\n".join(leaning()).lower() + "\n", encoding="utf-8", newline="\n")
        self._r: Any = engine.OfflineRecognizer.from_transducer(
            str(at / "encoder.onnx"), str(at / "decoder.onnx"), str(at / "joiner.onnx"),
            str(at / "tokens.txt"), num_threads=2, sample_rate=RATE, model_type="nemo_transducer",
            decoding_method="modified_beam_search", max_active_paths=4, modeling_unit="bpe",
            bpe_vocab=str(vocab), hotwords_file=str(words), hotwords_score=SHARP_LEAN,
        )  # fmt: skip

    def read(self, sound: np.ndarray[Any, Any]) -> str:
        """The words of a phrase, 16 kHz, -1 to 1."""
        top = float(np.abs(sound).max()) if len(sound) else 0.0
        if top < 0.004:
            return ""
        room = np.random.default_rng(1).normal(0, AIR, len(sound) + RATE // 2).astype(np.float32)
        room[RATE // 4 : RATE // 4 + len(sound)] += sound * min(20.0, 0.5 / top)
        s = self._r.create_stream()
        s.accept_waveform(RATE, room)
        self._r.decode_stream(s)
        return " ".join(str(s.result.text).lower().replace(".", " ").split())
