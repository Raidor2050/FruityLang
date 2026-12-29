"""Create's own small language model: free speech in, Create's orders out.

"The kick gets drowned out by the synths" -> "make the kick louder". It is a small transformer that
knows nothing but music making: it was trained from nothing on phrases written for FruityLang
(tools/teach_words.py, tools/words/phrases.txt), it is a few megabytes, and it runs here, in this
program, in some thousandths of a second. Nothing said is sent anywhere.

It never does anything itself. What it says is an order in plain words, which `create.parse_all`
has to understand like any other; orders.py decides when it is asked.
"""

from __future__ import annotations

import json
import re
import threading
import zlib
from dataclasses import dataclass
from functools import cache, lru_cache
from pathlib import Path
from typing import Any

BUCKETS = 6144  # word pieces share this many places: a word never seen still looks like others
PIECES = 14  # at most, of one word
MOST = 26  # words of a request that are read
LONGEST = 26  # words of an answer
END, THEN = "<end>", "then"
_SMALL = {"cannot": "cant", "gonna": "going to", "wanna": "want to", "gotta": "have to",
          "lemme": "let me", "gimme": "give me", "u": "you", "ur": "your", "pls": "please",
          "plz": "please", "thats": "that is", "its": "it is", "whats": "what is", "im": "i am",
          "ive": "i have", "theres": "there is", "isnt": "is not", "arent": "are not",
          "doesnt": "does not", "dont": "do not", "didnt": "did not", "wont": "will not",
          "aint": "is not", "lets": "let us", "youre": "you are", "theyre": "they are",
          "wouldnt": "would not", "shouldnt": "should not", "couldnt": "could not"}  # fmt: skip


def normal(text: str) -> tuple[list[str], list[str]]:
    """The words the model reads, and the numbers in them, which it only copies."""
    t = text.lower().replace("\u2019", "'").replace("'", "")
    t = re.sub(r"\b8 ?0 ?8s?\b", " eightoheight ", t)
    t = re.sub(r"\bhi[- ]?hats?\b|\bhigh[- ]?hats?\b", " hats ", t)
    t = re.sub(r"([a-z])\1{2,}", r"\1\1", t)  # pleeease
    t = re.sub(r"\b([a-g]) ?#", r"\1 sharp", t)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    numbers: list[str] = []
    words: list[str] = []
    for w in t.split():
        if w.isdigit():
            if len(numbers) < 3:
                numbers.append(w)
                words.append(f"<n{len(numbers)}>")
            continue
        words += _SMALL.get(w, w).split()
    return words[:MOST], numbers


@lru_cache(maxsize=20000)
def pieces(word: str) -> tuple[int, ...]:
    """A word as the bits it is made of. "velvety" shares most of its own with "velvet"."""
    if word.startswith("<"):
        return (zlib.crc32(word.encode()) % BUCKETS,)
    w = f"^{word}$"
    bits = [w[i : i + n] for n in (3, 4) for i in range(len(w) - n + 1)] or [w]
    return tuple(zlib.crc32(b.encode()) % BUCKETS for b in bits[: PIECES - 1])


@dataclass(frozen=True)
class Meant:
    text: str  # orders in plain words, with "then" between them; "" when it isn't about the music
    sure: float  # 0 to 1: the least sure of its words


class Little:
    """The trained model. Layers as tools/teach_words.py trains them."""

    def __init__(self, path: Path) -> None:
        import numpy as np

        self.np = np
        with np.load(path) as z:
            head = json.loads(bytes(z["head"]).decode("utf-8"))
            self.w: dict[str, Any] = {}
            for name in head["names"]:
                if name + ".q" in z:  # eight bits a number, and a scale for each row
                    self.w[name] = z[name + ".q"].astype(np.float32) * z[name + ".s"]
                else:
                    self.w[name] = z[name].astype(np.float32)
        self.words: dict[str, int] = {w: i for i, w in enumerate(head["in"])}
        self.out: list[str] = head["out"]
        self.layers, self.heads = int(head["layers"]), int(head["heads"])

    def bag(self, word: str) -> Any:
        """A word as numbers: what it is, if it is known, and what it is made of."""
        w = self.w
        x = w["bits"][list(pieces(word))].mean(axis=0)
        i = self.words.get(word)
        return x if i is None else x + w["words"][i]

    def _norm(self, x: Any, name: str) -> Any:
        np = self.np
        x = x - x.mean(axis=-1, keepdims=True)
        x = x / np.sqrt((x * x).mean(axis=-1, keepdims=True) + 1e-5)
        return x * self.w[name + ".g"] + self.w[name + ".b"]

    def _pass(self, x: Any, kept: list[Any], causal: bool) -> Any:
        """(tokens, width) through all layers; `kept` has the keys and values so far."""
        np, w, h = self.np, self.w, self.heads
        n, d = x.shape
        for i in range(self.layers):
            y = self._norm(x, f"{i}.n1")
            q, k, v = np.split(y @ w[f"{i}.qkv"], 3, axis=-1)
            q, k, v = (a.reshape(n, h, d // h).transpose(1, 0, 2) for a in (q, k, v))
            if kept[i] is not None:
                k, v = np.concatenate([kept[i][0], k], 1), np.concatenate([kept[i][1], v], 1)
            kept[i] = (k, v)
            a = q @ k.transpose(0, 2, 1) / (d // h) ** 0.5
            if causal and n > 1:
                a[:, np.triu(np.ones((n, k.shape[1]), bool), k.shape[1] - n + 1)] = -1e9
            a = np.exp(a - a.max(axis=-1, keepdims=True))
            a /= a.sum(axis=-1, keepdims=True)
            x = x + (a @ v).transpose(1, 0, 2).reshape(n, d) @ w[f"{i}.o"]
            y = self._norm(x, f"{i}.n2")
            x = x + np.maximum(y @ w[f"{i}.up"] + w[f"{i}.ub"], 0) @ w[f"{i}.down"]
        return x

    def read(self, words: list[str]) -> tuple[Any, list[Any]]:
        """What the request looks like from inside, and what the answer is built on."""
        np = self.np
        x = np.stack([self.bag(t) for t in words]) + self.w["at"][: len(words)]
        kept: list[Any] = [None] * self.layers
        return self._pass(x, kept, False), kept

    def like(self, text: str) -> Any:
        """A request as one direction: requests that mean the same point the same way."""
        words, _ = normal(text)
        if not words:
            return None
        x = self.read(words)[0].mean(axis=0)
        return x / (self.np.linalg.norm(x) + 1e-9)

    def options(self, text: str, many: int = 3) -> list[Meant]:
        """The likeliest meanings, the best first. How sure it is: the chance of all of it."""
        np = self.np
        words, numbers = normal(text)
        if not words:
            return []
        _, kept = self.read(words)
        # (log chance, what was said, the token to go on from, keys and values)
        open_: list[tuple[float, list[str], int, list[Any]]] = [(0.0, [], len(self.out), kept)]
        done: list[tuple[float, list[str]]] = []
        for step in range(LONGEST):
            more: list[tuple[float, list[str], int, list[Any]]] = []
            for so, said, now, had in open_:
                had = list(had)
                x = self.w["say"][now][None] + self.w["then"][step][None]
                y = self._norm(self._pass(x, had, False), "end")[0] @ self.w["head"]
                y = y - y.max()
                y -= np.log(np.exp(y).sum())
                for k in np.argpartition(-y, many)[:many]:
                    if y[k] > -6:
                        more.append((so + float(y[k]), [*said, self.out[k]], int(k), had))
            more.sort(key=lambda m: -m[0])
            open_ = []
            for m in more[:many]:
                if m[1][-1] == END:
                    done.append((m[0], m[1][:-1]))
                else:
                    open_.append(m)
            best = max((d[0] for d in done), default=-99.0)
            open_ = [m for m in open_ if m[0] > best - 4]
            if not open_ or len(done) >= many:
                break
        out: list[Meant] = []
        for so, said in sorted(done, key=lambda d: -d[0]):
            for i, n in enumerate(numbers):
                said = [n if w == f"<n{i + 1}>" else w for w in said]
            if not any(w.startswith("<") for w in said):  # a number nobody said
                order = " ".join(said)
                out.append(Meant("" if order == "none" else order, float(np.exp(so))))
        return out


FILE = Path(__file__).with_name("words_net.npz")
_one = threading.Lock()


@cache
def _load() -> Little | None:
    return Little(FILE) if FILE.is_file() else None


def model() -> Little | None:
    """The model, read once; None when this copy has none."""
    with _one:
        return _load()


@lru_cache(maxsize=512)
def options(text: str) -> tuple[Meant, ...]:
    """What a request may mean, in Create's own orders, the likeliest first."""
    m = model()
    return tuple(m.options(text)) if m else ()


def meant(text: str) -> Meant:
    return next(iter(options(text)), Meant("", 0.0))
