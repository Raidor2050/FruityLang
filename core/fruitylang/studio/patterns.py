"""Python's `re`, for what is said on the Create tab: it keeps every pattern it has made.

Understanding a sentence tries a few thousand of them, several times a second while you talk, and
`re` itself only remembers 512.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Iterator
from functools import lru_cache
from re import Match

__all__ = [
    "Match",
    "compile",
    "escape",
    "findall",
    "finditer",
    "fullmatch",
    "match",
    "search",
    "split",
    "sub",
]
escape = lru_cache(maxsize=8192)(re.escape)


@lru_cache(maxsize=16384)
def compile(pattern: str, flags: int = 0) -> re.Pattern[str]:
    return re.compile(pattern, flags)


def search(pattern: str, text: str, flags: int = 0) -> Match[str] | None:
    return compile(pattern, flags).search(text)


def match(pattern: str, text: str, flags: int = 0) -> Match[str] | None:
    return compile(pattern, flags).match(text)


def fullmatch(pattern: str, text: str, flags: int = 0) -> Match[str] | None:
    return compile(pattern, flags).fullmatch(text)


def findall(pattern: str, text: str, flags: int = 0) -> list[str]:
    return compile(pattern, flags).findall(text)


def finditer(pattern: str, text: str) -> Iterator[Match[str]]:
    return compile(pattern).finditer(text)


def split(pattern: str, text: str, maxsplit: int = 0) -> list[str]:
    return compile(pattern).split(text, maxsplit)


def sub(pattern: str, by: str | Callable[[Match[str]], str], text: str, count: int = 0) -> str:
    return compile(pattern).sub(by, text, count)
