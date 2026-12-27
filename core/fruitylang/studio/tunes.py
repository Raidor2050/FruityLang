"""MIDI files of real songs: "Look up MIDI" on the song screen.

They come from the user's own folders, from BitMidi, an archive of MIDI files people made and
shared, and from the Mutopia Project, whose volunteers typeset music that belongs to everybody
(each piece's licence is kept with the row). Anyone can call a file anything, so none is shown
before it is checked: the few likeliest are compared with what the video sounds like (match.py),
and only one that is the same music, note for note in time, is kept and shown. When none is, there
is no MIDI. What was checked is written down in the MIDI library (``checked.json``), so a song is
listened to once. Nothing here comes from YouTube.

A file is read into what the screen needs to play it beside the video: every note with its time in
seconds and in sixteenths, sorted into drums, bass, chords and melody.
"""

from __future__ import annotations

import contextlib
import hashlib
import html
import itertools
import json
import logging
import math
import os
import re
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import OrderedDict
from pathlib import Path
from typing import Any

from fruitylang.paths import fruity_home
from fruitylang.studio import analysis, keys, midi, reference, songbook, stems
from fruitylang.studio.roles import role

ARCHIVE = "https://bitmidi.com"
SCORES = "https://www.mutopiaproject.org"
BIGGEST = 2_000_000
LONGEST = 40_000  # notes sent to the page
ACCURATE = 0.5  # how sure a match has to be: other songs reach about 0.1
TRIES = 5  # files compared for one song
KINDS = ("drums", "bass", "chords", "melody")
SMALL = {"the", "a", "of", "and", "by", "feat", "ft", "official", "video", "audio", "lyrics"}

_read: OrderedDict[str, dict[str, Any]] = OrderedDict()  # the last files read, by id
_lock = threading.Lock()
log = logging.getLogger("fruitylang.studio")


def _words(text: str) -> set[str]:
    return set(re.findall(r"[a-z0-9]+", text.lower().replace("'", ""))) - SMALL


def near(name: str, title: str, artist: str) -> float:
    """How much of the song's name is in the file's name, 0 to 1. The title counts most."""
    have, t, a = _words(name), _words(title), _words(artist)
    if not t:
        return 0.0
    share = len(t & have) / len(t)
    who = len(a & have) / len(a) if a else 0.0
    extra = len(have - t - a) / max(4, len(have))
    return round(max(0.0, 0.7 * share + 0.3 * who - 0.15 * extra), 3)


def _tidy(name: str) -> str:
    name = re.sub(r"\.(midi?|rmi)$", "", name, flags=re.I)
    return re.sub(r"[_\s]+", " ", name).strip(" -") or "MIDI"


def _archive(q: str) -> list[dict[str, Any]]:
    got: Any = reference._get(f"{ARCHIVE}/api/midi/search", {"q": q, "page": 0})  # pyright: ignore[reportPrivateUsage]
    rows: list[dict[str, Any]] = got["result"]["results"] if got else []
    return [
        {"id": f"b{int(r['id'])}", "name": _tidy(str(r.get("name") or "")),
         "plays": int(r.get("plays") or 0), "from": "BitMidi",
         "page": ARCHIVE + str(r.get("url") or "")}
        for r in rows if str(r.get("id") or "").isdigit()
    ]  # fmt: skip


def _scores(q: str) -> list[dict[str, Any]]:
    """Mutopia's answers: free sheet music, each with a MIDI file and a licence."""
    page = reference.text(
        f"{SCORES}/cgibin/make-table.cgi?" + urllib.parse.urlencode({"searchingfor": q}),
        {"User-Agent": "FruityLang"}, 6,
    )  # fmt: skip
    rows: list[dict[str, Any]] = []
    for part in page.split('result-table">')[1:13]:
        file = re.search(rf'href="{re.escape(SCORES)}(/ftp/[\w./+-]+\.mid)"', part)
        cells = [
            html.unescape(re.sub(r"<[^>]+>|\s+", " ", x)).strip()
            for x in re.findall(r"<td>(.*?)</td>", part, re.S)
        ]
        if not file or len(cells) < 2:
            continue
        who = re.sub(r"^by |\s*\(.*", "", cells[1])
        free = re.search(r"Public Domain|Creative Commons[^<]*", part)
        rows.append(
            {"id": "m" + hashlib.sha1(file[1].encode()).hexdigest()[:12], "from": "Mutopia",
             "name": f"{who} - {cells[0]}"[:90], "url": SCORES + file[1],
             "free": free[0].strip() if free else ""}
        )  # fmt: skip
    return rows


def search(studio: Any, title: str, artist: str = "", video: str = "") -> dict[str, Any]:
    """MIDI files that say they are this song, the likeliest first. `checked`: the one that was
    already found to be right for this video."""
    title, artist = title.strip()[:120], artist.strip()[:80]
    if not title:
        raise ValueError("which song?")
    found: dict[str, dict[str, Any]] = {}
    why = ""
    for path in _kept(title, artist):
        found[_name_id(path)] = {"id": _name_id(path), "name": path.stem, "from": "Your library",
                                 "path": str(path), "near": 1.0}  # fmt: skip
    made = stems.place(title, artist)
    if (made / "stems.json").is_file():
        found[stems.ident(made)] = {"id": stems.ident(made), "name": f"{made.name}, real stems",
                                    "from": "Your stems", "near": 1.1}  # fmt: skip
    audio: list[dict[str, str]] = []
    for hit in studio.find_song(f"{artist} {title}"):
        if hit["kind"] == "audio" and near(Path(hit["path"]).stem, title, artist) > 0.6:
            audio.append({"name": hit["name"], "path": hit["path"]})
        if hit["kind"] == "midi" and fruity_home() not in Path(hit["path"]).parents:
            path = Path(hit["path"])
            found[_name_id(path)] = {"id": _name_id(path), "name": path.stem,
                                     "from": "Your files", "path": str(path)}  # fmt: skip
    for q in dict.fromkeys((f"{artist} {title}".strip(), title)):
        try:
            for row in _archive(q):
                found.setdefault(row["id"], row)
        except (OSError, ValueError) as e:
            why = "BitMidi can't be reached right now" if isinstance(e, OSError) else str(e)
            break
        if sum(near(r["name"], title, artist) > 0.75 for r in found.values()) >= 3:
            break
    with contextlib.suppress(OSError, ValueError):  # the archive alone is enough
        for row in _scores(title):
            found.setdefault(row["id"], row)
    names = {r["name"].lower() for r in found.values() if r["from"] == "Your library"}
    rows = [
        {**r, "near": r.get("near") or near(r["name"], title, artist)}
        for r in found.values() if r["from"] != "BitMidi" or r["name"].lower() not in names
    ]  # fmt: skip
    top = max((r["near"] for r in rows), default=0.0)
    rows = [
        r for r in rows if r["near"] >= max(0.45, top - 0.3)
    ]  # with the real one there, others aren't it
    rows.sort(key=lambda r: (-r["near"], -int(r.get("plays") or 0)))
    return {"results": rows[:12], "why": "" if rows else why, "audio": audio[:6],
            "checked": checked(title, artist, video)}  # fmt: skip


# ── only what is right ─────────────────────────────────────────────────────


def _book() -> Path:
    return songbook.folder() / "checked.json"


def _checked() -> dict[str, Any]:
    try:
        data: Any = json.loads(_book().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}  # pyright: ignore[reportUnknownVariableType]


def checked(title: str, artist: str, video: str) -> dict[str, Any] | None:
    """The file that was found to be right for this video, while it is still there."""
    got: Any = _checked().get(video) if video else None
    if not isinstance(got, dict):
        return None
    if near(f"{got.get('artist')} {got.get('title')}", title, "") < 0.6:  # pyright: ignore[reportUnknownMemberType]
        return None
    path = songbook.folder() / str(got.get("file") or "")  # pyright: ignore[reportUnknownMemberType, reportUnknownArgumentType]
    if not path.is_file():
        return None
    return {**got, "id": _name_id(path), "path": str(path)}


def check(studio: Any, body: dict[str, Any]) -> dict[str, Any]:
    """{"title", "artist", "video", "tempo"?, "spots"}: compares the likeliest files with what was
    heard. {"found": true, "song", "row", "at", "shift", "sure"} for the best one that is right,
    else {"found": false, "tried"}."""
    from fruitylang.studio import match

    title, artist = str(body.get("title") or "")[:120], str(body.get("artist") or "")[:80]
    video = str(body.get("video") or "")[:11]
    spots: list[Any] = body.get("spots") or []
    rows = [r for r in search(studio, title, artist)["results"] if not r["id"].startswith("s:")]
    best: tuple[float, dict[str, Any], dict[str, Any]] | None = None
    tried = 0
    for row in rows[:TRIES]:
        try:
            read({**row, "title": title, "artist": artist}, keep=False)
            fit = match.match({"id": row["id"], "spots": spots, "tempo": body.get("tempo")})
        except ValueError as e:  # not there, or not a MIDI file: the next one
            log.info("midi check: %s", e)
            if not spots or "Listen" in str(e):
                raise
            continue
        tried += 1
        if fit["sure"] >= ACCURATE and (best is None or fit["sure"] > best[0]):
            best = (fit["sure"], row, fit)
        if fit["sure"] >= 0.8:
            break
    if best is None:
        return {"found": False, "tried": tried}
    _, row, fit = best
    song = got(row["id"])
    home = _home(title, artist)
    home.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", str(song["name"])).strip(" .") or row["id"]
    path = home / f"{safe}.mid"
    if not path.is_file():
        path.write_bytes(song["data"])
    row = {**row, "from": "Your library", "path": str(path)}
    if video:
        with _lock:
            book = _checked()
            book[video] = {
                "title": title, "artist": artist, "name": song["name"],
                "file": path.relative_to(songbook.folder()).as_posix(),
                "line": fit["at"], "shift": fit["shift"], "sure": fit["sure"],
                "key": song["key"], "tempo": song["tempo"], "at": int(time.time()),
            }  # fmt: skip
            tmp = _book().with_suffix(".tmp")
            tmp.write_text(json.dumps(book, ensure_ascii=False), encoding="utf-8")
            os.replace(tmp, _book())
    return {"found": True, "song": shown(song), "row": row, "at": fit["at"],
            "shift": fit["shift"], "sure": fit["sure"], "tried": tried}  # fmt: skip


def _name_id(path: Path) -> str:
    return "f" + hashlib.sha1(str(path).encode()).hexdigest()[:12]


def _home(title: str, artist: str) -> Path:
    return songbook.place(title, artist) / "Found"


def _kept(title: str, artist: str) -> list[Path]:
    with contextlib.suppress(OSError):
        return sorted(_home(title, artist).glob("*.mid"))
    return []


def _fetch(which: int | str) -> bytes:
    """A file of BitMidi's by its number, or of Mutopia's by its address."""
    who = "BitMidi" if isinstance(which, int) else "Mutopia"
    url = f"{ARCHIVE}/uploads/{which}.mid" if isinstance(which, int) else which
    ask = urllib.request.Request(url, headers={"User-Agent": "FruityLang"})
    try:
        with urllib.request.urlopen(ask, timeout=15) as r:
            data: bytes = r.read(BIGGEST + 1)
    except urllib.error.HTTPError as e:
        raise ValueError(f"{who} didn't give that file ({e.code}). Try another one") from None
    except OSError:
        raise ValueError(f"{who} can't be reached right now. Try again in a minute") from None
    if len(data) > BIGGEST:
        raise ValueError("that file is too big to be a song's MIDI")
    return data


def read(body: dict[str, Any], *, keep: bool = True) -> dict[str, Any]:
    """One file, read: from the archive (and kept, unless it is only being checked), or this PC."""
    ident = str(body.get("id") or "")
    with _lock:
        if ident in _read:
            _read.move_to_end(ident)
            return shown(_read[ident])
    if ident.startswith("s:"):
        song = stems.read(ident)
        with _lock:
            _read[ident] = song
        return shown(song)
    name = _tidy(str(body.get("name") or ""))[:90]
    score = str(body.get("url") or "") if ident.startswith("m") else ""
    if score and not re.fullmatch(rf"{re.escape(SCORES)}/ftp/[\w./+-]+\.mid", score):
        raise ValueError("that isn't one of Mutopia's files")
    if score or re.fullmatch(r"b\d{1,9}", ident):
        data = _fetch(score or int(ident[1:]))
        song = look(data)  # raises for anything that isn't a MIDI file, before it is kept
        if keep:
            home = _home(str(body.get("title") or name), str(body.get("artist") or ""))
            home.mkdir(parents=True, exist_ok=True)
            safe = re.sub(r'[<>:"/\\|?*\x00-\x1f]+', " ", name).strip(" .") or ident
            (home / f"{safe}.mid").write_bytes(data)
    else:
        path = Path(str(body.get("path") or ""))
        if path.suffix.lower() not in (".mid", ".midi", ".rmi") or not path.is_file():
            raise ValueError("that MIDI file isn't there any more")
        data, name = path.read_bytes(), name if body.get("name") else path.stem
        ident = _name_id(path)
        song = look(data)
    song |= {"id": ident, "name": name, "data": data}
    with _lock:
        _read[ident] = song
        while len(_read) > 12:
            _read.popitem(last=False)
    return shown(song)


def got(ident: str) -> dict[str, Any]:
    with _lock:
        if ident not in _read:
            raise ValueError("Pick the MIDI file again")
        return _read[ident]


def shown(song: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in song.items() if k not in ("data", "stems", "kinds")}


# ── what is in it ─────────────────────────────────────────────────────────


def clock(song: midi.Song) -> list[tuple[float, float]]:
    """The tempo map as (sixteenth, second) corners; straight lines between them, and the last
    one goes on at its own pace."""
    k = 4 / song.ppq
    changes = song.tempos or [(0, 120.0)]
    if changes[0][0] > 0:
        changes = [(0, 120.0), *changes]
    out: list[tuple[float, float]] = [(0.0, 0.0)]
    at, sec, bpm = 0, 0.0, changes[0][1]
    for tick, new in changes:
        if tick > at:
            sec += (tick - at) / song.ppq * 60 / bpm
            at = tick
            if abs(new - bpm) > 1e-6:
                out.append((at * k, sec))
        bpm = new
    out.append((at * k + 1600, sec + 400 * 60 / bpm))
    return out


def seconds(corners: list[tuple[float, float]], step: float) -> float:
    for (a, s), (b, t) in itertools.pairwise(corners):
        if step <= b:
            return s + (step - a) * (t - s) / ((b - a) or 1)
    (a, s), (b, t) = corners[-2:]
    return t + (step - b) * (t - s) / ((b - a) or 1)


def steps(corners: list[tuple[float, float]], sec: float) -> float:
    return seconds([(s, a) for a, s in corners], sec)


def main_tempo(corners: list[tuple[float, float]], end: float) -> float:
    """The tempo it is in for the longest time."""
    share: dict[float, float] = {}
    for (a, s), (b, t) in itertools.pairwise(corners):
        if s < end and t > s:
            bpm = round((b - a) * 15 / (t - s), 1)
            share[bpm] = share.get(bpm, 0) + min(t, end) - s
    best = max(share, key=lambda k: share[k], default=120.0)
    near = [(b - a) * 15 / (t - s) for (a, s), (b, t) in itertools.pairwise(corners)
            if t > s and round((b - a) * 15 / (t - s), 1) == best]  # fmt: skip
    return round(near[0] if near else best, 2)


def _kinds(parts: list[midi.Part], ppq: int) -> list[str]:
    """Which of the four lanes each part belongs to: its name first, then its instrument, then
    how it plays. One part, the singer's or else the busiest high one, is the melody."""
    kinds: list[str] = []
    score: list[float] = []
    for p in parts:
        name, n = p.name.lower(), len(p.notes)
        mean = sum(x.pitch for x in p.notes) / n
        starts = len({x.tick for x in p.notes})
        alone = starts / n  # 1: one note at a time
        what = role(p.name)
        if p.channel == midi.DRUM_CH:
            kind = "drums"
        elif what == "bass" or 32 <= p.program <= 39 or (mean < 45 and alone > 0.8):
            kind = "bass"
        else:
            kind = "chords"
        kinds.append(kind)
        sung = bool(re.search(r"melod|voc|vox|voice|sing|lead|solo", name))
        busy = min(1.0, starts / 200)
        long = max(x.tick for x in p.notes) / ppq
        fits = kind == "chords" and alone > 0.7 and long > 16
        score.append((2.0 if sung else 0.0) + busy + (mean - 60) / 40 if fits or sung else -9.0)
    best = max(range(len(parts)), key=lambda i: score[i])
    if score[best] > -9:
        kinds[best] = "melody"
        for i, p in enumerate(parts):  # doubled by a second voice, or named a lead as well
            if kinds[i] == "chords" and score[i] >= 2 and p.channel != midi.DRUM_CH:
                kinds[i] = "melody"
    return kinds


def look(data: bytes) -> dict[str, Any]:
    """A MIDI file's tempo, key, length and notes, in seconds and sixteenths."""
    song = midi.parse(data)
    if not song.parts:
        raise ValueError("there are no notes in that MIDI file")
    corners, k = clock(song), 4 / song.ppq
    parts: list[dict[str, Any]] = []
    weights = [0.0] * 12
    kinds = _kinds(song.parts, song.ppq)
    room, end = LONGEST, 0.0
    for p, kind in zip(song.parts, kinds, strict=True):
        notes: list[list[float]] = []
        for n in sorted(p.notes, key=lambda n: n.tick)[:room]:
            step, long = n.tick * k, max(0.2, n.length * k)
            on, off = seconds(corners, step), seconds(corners, step + long)
            notes.append([round(step, 3), round(long, 3), n.pitch, n.vel,
                          round(on, 4), round(off - on, 4)])  # fmt: skip
            end = max(end, off)
            if kind != "drums":
                weights[n.pitch % 12] += min(8.0, long)
        room -= len(notes)
        if notes:
            parts.append({"part": kind, "name": p.name or kind.title(), "notes": notes})
    key = analysis.find_key(weights)
    return {
        "tempo": main_tempo(corners, end),
        "key": f"{analysis.PITCHES[key[0]]} {key[1]}" if key else "",
        "seconds": round(end, 2),
        "count": sum(len(p["notes"]) for p in parts),
        "parts": parts,
        "chords": chart(parts),
        "clock": [[round(a, 3), round(b, 4)] for a, b in corners],
        "remarks": song.remarks,
        "kinds": kinds,
    }


SHAPES = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10),
          "maj7": (0, 4, 7, 11), "sus4": (0, 5, 7), "sus2": (0, 2, 7), "dim": (0, 3, 6),
          "5": (0, 7)}  # fmt: skip


def _named(tones: list[float], low: list[float]) -> str:
    """The chord these weights of the twelve notes make; "" when it is no chord."""
    size = math.sqrt(sum(x * x for x in tones))
    if size < 0.5 or sum(x > 0.12 * size for x in tones) < 2:
        return ""
    deep = max(low) or 1.0
    best, name = 0.0, ""
    for root in range(12):
        for kind, shape in SHAPES.items():
            fit = sum(tones[(root + t) % 12] for t in shape) / size / math.sqrt(len(shape))
            fit += 0.3 * low[root] / deep
            # a plain chord is the likelier one, and a bare fifth the last resort
            fit -= {"": 0.0, "m": 0.0, "5": 0.12, "dim": 0.08}.get(kind, 0.06)
            if fit > best:
                best, name = fit, analysis.PITCHES[root] + kind
    return name if best > 0.72 else ""


def chart(parts: list[dict[str, Any]], half: int = 8) -> list[list[Any]]:
    """The chords of a whole file as [[sixteenth, name], ...], looked at every half bar. A chord
    lasts until the next one; "" is where none is played."""
    tones: dict[int, list[float]] = {}
    lows: dict[int, list[float]] = {}
    for p in parts:
        if p["part"] == "drums":
            continue
        # the tune passes through notes that aren't in the chord
        weight = {"melody": 0.3, "bass": 0.8}.get(p["part"], 1.0)
        for step, long, pitch, *_ in p["notes"]:
            end, at = step + min(long, 64.0), int(step + 0.25) // half
            while at * half < end - 0.25:
                share = min(end, (at + 1) * half) - max(step, at * half)
                if share > 0:
                    tones.setdefault(at, [0.0] * 12)[int(pitch) % 12] += weight * share
                    if pitch < 55:
                        lows.setdefault(at, [0.0] * 12)[int(pitch) % 12] += share
                at += 1
    out: list[list[Any]] = []
    for at in range(max(tones, default=-1) + 1):
        name = _named(tones[at], lows.get(at, [0.0] * 12)) if at in tones else ""
        if at % 2 and not name and at in tones and out:
            continue  # a passing half bar: the chord before it goes on
        if not out or out[-1][1] != name:
            out.append([at * half, name])
    return out


# ── into the song ─────────────────────────────────────────────────────────


def send(studio: Any, body: dict[str, Any]) -> dict[str, Any]:
    """Every part of a file that was read, on free tracks of the open song. `at` lists where it
    lies on the video ([video second, MIDI second], ...). The clips keep it as "video second:
    sixteenth", so the two can be played together from the playlist as well. `parts` picks some of
    drums, bass, chords and melody."""
    song = got(str(body.get("id") or ""))
    only = {str(k) for k in body.get("parts") or KINDS}
    asked: list[list[float]] = body.get("at") or []
    line = [(float(x[0]), float(x[1])) for x in asked][:8]
    corners = [(float(a), float(b)) for a, b in song["clock"]]
    real = "stems" in song  # sound runs at its own speed, notes at any
    if real and not song["stems"]:
        raise ValueError("Those stems aren't there any more")
    tempo = round(max(20.0, min(400.0, float(song["tempo"]) * (1 if real else rate(line)))), 2)
    up = 0 if real else max(-12, min(12, int(body.get("shift") or 0)))
    key = ""
    if song["key"]:
        root, scale = keys.tidy(str(song["key"]))
        key = keys.spell(root + up, scale)
    title, artist = str(body.get("title") or song["name"])[:120], str(body.get("artist") or "")[:80]
    with studio.lock:
        now = studio.project
        lane = max((c.lane for c in (*now.clips, *now.automation, *now.outside)), default=-1) + 1
        before = {p.id for p in now.patterns}
        report: dict[str, Any]
        if real:
            out = now.model_copy(deep=True)
            clips = stems.put(out, song, lane, tempo)
            report = {"parts": [stems.NAMES[k] for k in song["stems"]], "clips": clips,
                      "remarks": []}  # fmt: skip
        else:
            out, report = midi.add_to(
                now, song["data"], studio.rack(), name=title, start=0, lane=lane, grow=True, up=up,
                own=bool(now.rack) or not studio.rack(),
                tracks=[k.title() for k in song["kinds"]], only={k.title() for k in only},
            )  # fmt: skip
        source = {
            "title": title, "artist": artist, "key": key, "to": key,
            "tempo": f"{tempo:g}", "video": str(body.get("video") or "")[:11],
            "midi": str(song["name"])[:90], "pace": f"{tempo:g}",
            "at": " ".join(f"{a:.3f}:{steps(corners, b):.3f}" for a, b in line),
        }  # fmt: skip
        for p in out.patterns:
            if p.id not in before:
                p.source = {**source, "part": p.name}
        if body.get("use_tempo", True) and not now.clips:
            out.tempo = tempo
        if not out.key and key:
            out.key = key
        result = studio.put(out.model_dump())
    return {**result, **report, "tempo": tempo, "used_tempo": out.tempo == tempo,
            "key": key, "lane": lane, "stems": real}  # fmt: skip


def rate(line: list[tuple[float, float]]) -> float:
    """MIDI seconds that go by in one second of the video."""
    if len(line) < 2 or line[-1][0] - line[0][0] < 1:
        return 1.0
    return max(0.25, min(4.0, (line[-1][1] - line[0][1]) / (line[-1][0] - line[0][0])))
