"""The song screen: YouTube's results for a search, each with the song's key and tempo, and parts
of our own to start from it.

Where the facts come from:

- YouTube: its search through the user's own key, else its results page (facts.py).
- Wikidata (public domain): for many hits the genre and year, for some the key and tempo.
- GetSongBPM, with the user's own free key: the tempo, key and time of most songs. It asks for a
  link back, which stands under "Data sources".
- The user's own Claude, for what those don't have (facts.py).

Nothing is taken from the videos themselves: no audio is downloaded, recorded or listened to.
"Send to Playlist" writes original parts in the song's key and tempo, over the chords it loops,
never its melody.
"""

from __future__ import annotations

# pyright: reportUnknownMemberType=false, reportUnknownVariableType=false
# pyright: reportUnknownArgumentType=false, reportUnknownLambdaType=false
import contextlib
import html
import json
import logging
import re
import struct
import threading
import time
import urllib.parse
import urllib.request
import zlib
from collections import OrderedDict
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fruitylang import __version__

NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
WIKIDATA = "https://www.wikidata.org/w/api.php"
GETSONG = "https://api.getsong.co"
UA = {"User-Agent": f"FruityLang/{__version__} (song lookup)"}
PARTS = ("drums", "bass", "chords", "melody")
GM = {"kick": 36, "snare": 38, "clap": 39, "hat": 42, "openhat": 46, "tom": 45, "cymbal": 49}

log = logging.getLogger("fruitylang.studio")

_cache: dict[str, tuple[float, Any]] = {}
_lock = threading.Lock()


def _get(url: str, params: dict[str, Any] | None = None, timeout: float = 8.0) -> Any:
    """JSON from the web, kept for an hour: a song looked up twice asks once."""
    if params:
        url += "?" + urllib.parse.urlencode(params)
    with _lock:
        hit = _cache.get(url)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    with urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout) as r:
        body = r.read().decode("utf-8", "replace").lstrip("\ufeff \r\n\t")
    try:  # some add a line of their own after the answer
        data = json.JSONDecoder().raw_decode(body)[0]
    except json.JSONDecodeError as e:
        raise ValueError(f"{urllib.parse.urlsplit(url).netloc} gave no clear answer") from e
    with _lock:
        if len(_cache) > 400:
            _cache.clear()
        _cache[url] = (time.time(), data)
    return data


def text(url: str, headers: dict[str, str], timeout: float = 10.0) -> str:
    """A web page, kept for an hour."""
    with _lock:
        hit = _cache.get(url)
    if hit and time.time() - hit[0] < 3600:
        return hit[1]
    with urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=timeout) as r:
        page = r.read(6_000_000).decode("utf-8", "replace")
    with _lock:
        if len(_cache) > 400:
            _cache.clear()
        _cache[url] = (time.time(), page)
    return page


def key_name(text: str) -> str:
    """'Em', 'E minor', 'C-sharp minor', 'D♭ major', 'Bbm' -> 'E minor', 'C# minor', 'C# major'."""
    m = re.match(r"\s*([A-Ga-g])\s*(#|♯|b(?!a)|♭|-sharp|-flat| sharp| flat)?\s*(.*)$", text or "")
    if not m:
        return ""
    root = NOTES.index(m.group(1).upper())
    mark = (m.group(2) or "").strip(" -")
    root = (root + (1 if mark in ("#", "♯", "sharp") else -1 if mark else 0)) % 12
    rest = m.group(3).strip().lower()
    minor = rest.startswith("min") or (rest.startswith("m") and not rest.startswith("maj"))
    return f"{NOTES[root]} {'minor' if minor else 'major'}"


def camelot(key: str) -> str:
    """The wheel DJs mix by: 8A is A minor, 8B is C major."""
    m = re.match(r"(\w#?) (major|minor)$", key)
    if not m:
        return ""
    root = NOTES.index(m.group(1))
    if m.group(2) == "minor":
        root = (root + 3) % 12  # its relative major
    return f"{(root * 7 + 8 - 1) % 12 + 1}{'A' if m.group(2) == 'minor' else 'B'}"


def video_id(text: str) -> str:
    """The video in a YouTube link, or "" when it isn't one."""
    m = re.search(
        r"(?:youtube\.com/(?:watch\?(?:.*&)?v=|embed/|shorts/|live/)|youtu\.be/)([\w-]{11})", text
    )
    return m.group(1) if m else ""


def _plain(title: str) -> str:
    """A video's title without '(Official Video)' and the like."""
    tags = r"official|video|audio|lyric|visuali[sz]er|\bhd\b|\bhq\b|4k|remaster|\bm/?v\b|explicit"
    title = re.sub(rf"[\[(][^\])]*({tags})[^\])]*[\])]", "", title, flags=re.I)
    title = re.sub(r"\s*\|.*$", "", title) if "|" in title[4:] else title
    title = re.sub(
        r"\s+(official (music |lyric )?video|official audio|lyrics?)\s*$", "", title, flags=re.I
    )
    return re.sub(r"\s{2,}", " ", title).strip(" -|\"'“”")


def split_title(full: str, channel: str) -> tuple[str, str]:
    """(song, artist) out of a video's title and channel: 'The Weeknd - Blinding Lights (Official
    Video)' and 'Blinding Lights' on 'The Weeknd - Topic' are the same song."""
    left, dash, right = re.sub("\\s[\u2013\u2014]\\s", " - ", full).partition(" - ")
    who = re.sub(r"\s*(- Topic|VEVO|Official)$", "", channel, flags=re.I).strip()
    if not dash:
        return _plain(full) or full, who
    a, b = _plain(left), _plain(right)
    if norm(b) and norm(b) == norm(who):  # "Song - Artist"
        return a, b
    a = re.split(r"\s+(?:ft\.?|feat\.?)\s", a, maxsplit=1, flags=re.I)[0]
    b = re.sub(r"\s*[\[(]?\b(?:ft|feat)\b\.?.*$", "", b, flags=re.I).strip() or b
    return b or _plain(full), a


def blank(title: str, artist: str) -> dict[str, Any]:
    return {
        "title": title, "artist": artist, "year": "", "video": "", "tempo": None, "key": "",
        "time": "", "genres": [], "chords": [], "links": [],
    }  # fmt: skip


def chord_names(found: Any) -> list[str]:
    """The chords a song loops, as the composer reads them; [] when too few make sense."""
    from fruitylang.studio.genres import parse_chord

    if not isinstance(found, list):
        return []
    out: list[str] = []
    for c in found[:16]:
        name = re.sub(r"\s|/.*$", "", str(c)).replace("♯", "#").replace("♭", "b")
        name = re.sub(r"^([A-G][#b]?)(?:min|-)", r"\1m", name)
        for n in (name, *(m.group(0) for m in [re.match(r"[A-G][#b]?m?(?!a)", name)] if m)):
            try:
                parse_chord(n)
            except ValueError:
                continue
            out.append(n)
            break
    return out if len(out) >= max(2, len(found[:16]) / 2) else []


def move_chords(chords: list[str], orig: str, to: str) -> list[str]:
    """The same loop in another key. A major key and its relative minor share their chords."""

    def tonic(k: str) -> int:
        at = NOTES.index(k.split()[0])
        return (at + 3) % 12 if k.endswith("minor") else at

    step = (tonic(to) - tonic(orig)) % 12 if orig and to else 0
    out: list[str] = []
    for c in chords:
        m = re.match(r"([A-G])([#b]?)(.*)", c)
        if m:
            at = NOTES.index(m[1]) + {"#": 1, "b": -1}.get(m[2], 0)
            out.append(NOTES[(at + step) % 12] + m[3])
    return out


def norm(s: str) -> str:
    return re.sub(r"[^a-z0-9]", "", (s or "").lower())


# ── sources ──────────────────────────────────────────────────────────────────


def _labels(ids: set[str]) -> dict[str, str]:
    out: dict[str, str] = {}
    todo = sorted(ids)
    for i in range(0, len(todo), 50):
        got = _get(
            WIKIDATA,
            {
                "action": "wbgetentities",
                "ids": "|".join(todo[i : i + 50]),
                "props": "labels",
                "languages": "en",
                "format": "json",
            },
        )
        for qid, e in (got.get("entities") or {}).items():
            out[qid] = ((e.get("labels") or {}).get("en") or {}).get("value", "")
    return out


def wikidata(q: str, limit: int = 8) -> list[dict[str, Any]]:
    found = _get(
        WIKIDATA,
        {
            "action": "wbsearchentities",
            "search": q,
            "language": "en",
            "type": "item",
            "limit": 20,
            "format": "json",
        },
    )
    hits = [
        h
        for h in found.get("search") or []
        if re.search(r"\b(song|single)\b", h.get("description") or "")
    ]
    hits = hits[:limit]
    if not hits:
        return []
    ents = _get(
        WIKIDATA,
        {
            "action": "wbgetentities",
            "ids": "|".join(h["id"] for h in hits),
            "props": "claims",
            "format": "json",
        },
    )["entities"]

    def values(e: dict[str, Any], prop: str) -> list[Any]:
        return [
            c["mainsnak"].get("datavalue", {}).get("value")
            for c in e.get("claims", {}).get(prop, [])
        ]

    refs = {
        v["id"]
        for h in hits
        for p in ("P826", "P136", "P175")
        for v in values(ents.get(h["id"], {}), p)
        if isinstance(v, dict) and "id" in v
    }
    names = _labels(refs) if refs else {}
    out: list[dict[str, Any]] = []
    for h in hits:
        e, about = ents.get(h["id"], {}), h.get("description") or ""
        ids = lambda p, e=e: [v["id"] for v in values(e, p) if isinstance(v, dict) and "id" in v]  # noqa: E731
        bpm = [v.get("amount") for v in values(e, "P1725") if isinstance(v, dict)]
        tone = [names.get(i, "") for i in ids("P826")]
        year = re.search(r"\b(19|20)\d\d\b", about)
        by = re.search(r"\bby (.+)$", about)
        out.append(
            {
                "title": h.get("label") or q,
                "artist": ", ".join(n for n in (names.get(i, "") for i in ids("P175")) if n)
                or (by.group(1) if by else ""),
                "year": year.group(0) if year else "",
                "video": next((v for v in values(e, "P1651") if isinstance(v, str)), ""),
                "tempo": float(bpm[0]) if bpm and bpm[0] else None,
                "key": key_name(tone[0]) if tone and tone[0] else "",
                "genres": [n for n in (names.get(i, "") for i in ids("P136")) if n][:4],
                "links": [{"name": "Wikidata", "url": f"https://www.wikidata.org/wiki/{h['id']}"}],
            }
        )
    return out


def getsongbpm(q: str, key: str) -> list[dict[str, Any]]:
    found = _get(f"{GETSONG}/search/", {"api_key": key, "type": "song", "lookup": q})
    rows = found.get("search") if isinstance(found, dict) else None
    if not isinstance(rows, list):
        why = found.get("error") if isinstance(found, dict) else ""
        raise ValueError(str(why or "no answer"))
    out: list[dict[str, Any]] = []
    for i, s in enumerate(rows[:8]):
        if not isinstance(s, dict):
            continue
        sid = str(s.get("id") or s.get("song_id") or "")
        if i < 4 and sid and not s.get("tempo"):  # the search leaves out the numbers sometimes
            with contextlib.suppress(Exception):  # the rest of the list is still worth showing
                more = _get(f"{GETSONG}/song/", {"api_key": key, "id": sid}).get("song") or {}
                s = {**s, **more}
        artist = s.get("artist") or {}
        tempo = s.get("tempo")
        out.append(
            {
                "title": str(s.get("title") or s.get("song_title") or ""),
                "artist": str(artist.get("name") or ""),
                "year": "",
                "video": "",
                "tempo": float(tempo)
                if tempo and str(tempo).replace(".", "", 1).isdigit()
                else None,
                "key": key_name(str(s.get("key_of") or "")),
                "time": str(s.get("time_sig") or ""),
                "genres": [str(g) for g in artist.get("genres") or []][:4],
                "links": [
                    {
                        "name": "GetSongBPM",
                        "url": str(s.get("uri") or s.get("song_uri") or "https://getsongbpm.com"),
                    }
                ],
            }
        )
    return [r for r in out if r["title"]]


def youtube(q: str, key: str) -> list[dict[str, Any]]:
    found = _get(
        "https://www.googleapis.com/youtube/v3/search",
        {
            "part": "snippet",
            "type": "video",
            "videoCategoryId": "10",
            "maxResults": 20,
            "q": q,
            "key": key,
        },
    )
    out: list[dict[str, Any]] = []
    for item in found.get("items") or []:
        sn, vid = item.get("snippet") or {}, (item.get("id") or {}).get("videoId")
        if vid:
            full, channel = (html.unescape(str(sn.get(k) or "")) for k in ("title", "channelTitle"))
            title, artist = split_title(full, channel)
            out.append(
                {
                    **blank(title, artist),
                    "video": vid,
                    "full": full,
                    "channel": channel,
                    "age": str(sn.get("publishedAt") or "")[:4],
                }
            )
    return out


def oembed(vid: str) -> dict[str, Any]:
    o = _get(
        "https://www.youtube.com/oembed",
        {"url": f"https://www.youtube.com/watch?v={vid}", "format": "json"},
    )
    full, channel = html.unescape(str(o.get("title") or "")), str(o.get("author_name") or "")
    title, artist = split_title(full, channel)
    return {**blank(title, artist), "video": vid, "full": full, "channel": channel}


def _same(a: dict[str, Any], b: dict[str, Any]) -> bool:
    ta, tb = norm(a["title"]), norm(b["title"])
    if not ta or ta != tb:
        return False
    xa, xb = norm(a["artist"]), norm(b["artist"])
    return not xa or not xb or xa[:6] in xb or xb[:6] in xa


def _fold(into: dict[str, Any], more: dict[str, Any]) -> None:
    for k in ("artist", "year", "video", "tempo", "key", "time", "chords"):
        if not into.get(k) and more.get(k):
            into[k] = more[k]
    into["genres"] = into.get("genres") or more.get("genres") or []
    into["links"] = into["links"] + [
        x for x in more["links"] if x["name"] not in {y["name"] for y in into["links"]}
    ]


def _straighten(rows: list[dict[str, Any]]) -> None:
    """Some uploads are named "Song - Artist": the artist most of the results agree on tells."""
    names = [norm(r["artist"]) for r in rows if norm(r["artist"])]
    top = max(names, key=names.count, default="")
    if names.count(top) < 2:
        return
    for r in rows:
        if norm(r["title"]) == top and norm(r["artist"]) != top:
            r["title"], r["artist"] = r["artist"], r["title"]


def databases(title: str, getsong_key: str) -> dict[str, Any]:
    jobs: dict[str, Any] = {"Wikidata": lambda: wikidata(title)}
    if getsong_key:
        jobs["GetSongBPM"] = lambda: getsongbpm(title, getsong_key)
    return jobs


def listed(title: str, artist: str, config: dict[str, Any]) -> dict[str, Any]:
    """What the databases say about one song."""
    out = blank(title, artist)
    jobs = databases(title, str(config.get("getsongbpm_key") or ""))
    for name in sorted(jobs):  # GetSongBPM first: it has the most keys and tempos
        try:
            for more in jobs[name]():
                if _same(out, more):
                    _fold(out, {**more, "video": ""})
        except Exception as e:
            log.info("%s: %s", name, e)
    return out


def lookup(q: str, config: dict[str, Any]) -> dict[str, Any]:
    """What YouTube finds, each video with the key, tempo and genres the databases have for it.
    With the user's own YouTube key the official search answers, else YouTube's results page."""
    from fruitylang.studio import facts

    q = q.strip()[:200]
    if not q:
        raise ValueError("type a song, or paste a YouTube link")
    first: dict[str, Any] | None = None
    vid = video_id(q)
    if vid:
        try:
            first = oembed(vid)
        except Exception:  # the video still plays without its title
            first = {**blank("This video", ""), "video": vid}
        q = f"{first['artist']} {first['title']}".strip() if first["artist"] else q
    gkey, ykey = str(config.get("getsongbpm_key") or ""), str(config.get("youtube_key") or "")
    wanted = first["title"] if first else q
    jobs = databases(wanted, gkey)
    if not vid or (first and first["artist"]):
        jobs["YouTube"] = lambda: youtube(q, ykey) if ykey else facts.results(q)
    found: dict[str, list[dict[str, Any]]] = {}
    down: list[str] = []
    pool = ThreadPoolExecutor(len(jobs))
    try:
        running = {name: pool.submit(job) for name, job in jobs.items()}
        for name in sorted(running, key=lambda n: n != "YouTube"):
            try:  # the videos first; the databases get a moment more, facts.find asks them again
                found[name] = running[name].result(timeout=12 if name == "YouTube" else 0.6)
            except Exception as e:  # one source down, the others still answer
                log.info("%s: %s", name, e)
                down.append(name)
    finally:
        pool.shutdown(wait=False, cancel_futures=True)
    rows = [r for r in found.get("YouTube", []) if r["video"] != vid]
    rows = [first, *rows] if first else rows
    _straighten(rows)
    listed = [*found.get("GetSongBPM", []), *found.get("Wikidata", [])]
    if not rows:
        rows = [{**blank("", ""), **r} for r in listed]
    for r in rows:
        for more in listed:
            if more is not r and _same(r, more):
                _fold(r, {**more, "video": ""})
        had = facts.known(r["title"], r["artist"])
        if had:
            _fold(r, {**blank("", ""), **had})
        r["camelot"] = camelot(r.get("key") or "")
        r["genres"] = [g for g in r.get("genres") or [] if not re.search(r"film|video|song", g)]
        known = r["genres"] or r.get("tempo")
        r["genre"] = guess_genre(r["genres"], r.get("tempo")) if known else ""
    notes = (
        ["YouTube can't be reached. Check the internet connection."] if "YouTube" in down else []
    )
    return {
        "results": rows[:20],
        "notes": notes,
        "sources": {"getsongbpm": bool(gkey), "youtube": bool(ykey)},
    }


# ── from a song to parts of our own ─────────────────────────────────────────


def guess_genre(names: list[str], tempo: float | None) -> str:
    text = " ".join(names).lower()
    for genre, words in (
        ("drill", "drill"),
        ("phonk", "phonk"),
        ("trap", "trap"),
        ("jersey", "jersey club|baltimore club"),
        ("garage", "uk garage|speed garage|2-?step"),
        ("dubstep", "dubstep|brostep"),
        ("afrohouse", "afro.?house"),
        ("boombap", "boom bap|east coast|golden age"),
        ("dnb", "drum and bass|jungle|liquid"),
        ("techno", "techno"),
        ("trance", "trance"),
        ("synthwave", "synthwave|synth-?pop|synth pop|new wave|80s"),
        ("house", "house|dance-pop|edm|electro"),
        ("disco", "disco|funk|boogie"),
        ("futurebass", "future bass"),
        ("reggaeton", "reggaeton|latin"),
        ("afrobeats", "afrobeat|afro|dancehall"),
        ("amapiano", "amapiano"),
        ("rnb", "r&b|rnb|neo.?soul"),
        ("cinematic", "soundtrack|orchestral|cinematic|epic"),
        ("lofi", "lo-fi|lofi|chill|soul|jazz"),
        ("trap", "hip hop|hip-hop|rap"),
    ):
        if re.search(words, text):
            return genre
    t = tempo or 100
    return (
        "lofi"
        if t < 86
        else "boombap"
        if t < 96
        else "synthwave"
        if t < 118
        else "house"
        if t < 130
        else "trap"
        if t < 160
        else "dnb"
    )


def midi_file(
    tempo: float, tracks: list[tuple[str, bool, list[tuple[float, float, int, int]]]]
) -> bytes:
    """A type 1 MIDI file: one track per part, drums on channel 10."""
    ppq = 96

    def var(n: int) -> bytes:
        out = [n & 0x7F]
        while n > 0x7F:
            n >>= 7
            out.insert(0, (n & 0x7F) | 0x80)
        return bytes(out)

    def track(events: list[tuple[int, bytes]]) -> bytes:
        body, now = b"", 0
        for t, ev in sorted(events, key=lambda e: (e[0], e[1][0] & 0xF0 == 0x90)):
            body += var(t - now) + ev
            now = t
        body += b"\x00\xff\x2f\x00"
        return b"MTrk" + struct.pack(">I", len(body)) + body

    us = round(60_000_000 / max(20.0, min(400.0, tempo)))
    chunks = [track([(0, b"\xff\x51\x03" + us.to_bytes(3, "big"))])]
    for i, (name, drums, notes) in enumerate(tracks):
        ch = 9 if drums else min(i, 8)
        evs: list[tuple[int, bytes]] = [(0, b"\xff\x03" + var(len(name.encode())) + name.encode())]
        for start, length, note, vel in notes:
            a, b = round(start * ppq / 4), round((start + length) * ppq / 4)
            evs += [
                (a, bytes([0x90 | ch, note & 0x7F, max(1, min(127, vel))])),
                (max(a + 1, b), bytes([0x80 | ch, note & 0x7F, 0])),
            ]
        chunks.append(track(evs))
    return b"MThd" + struct.pack(">IHHH", 6, 1, len(chunks), ppq) + b"".join(chunks)


def _parts_of(song: Any, first: int, bars: int) -> dict[str, list[tuple[float, float, int, int]]]:
    """The notes of a composed song between two bars, by part: drums, bass, chords, melody."""
    from fruitylang.studio.model import ROOT, STEPS_PER_BAR
    from fruitylang.studio.roles import DRUMS, role

    names = {i: ins.name for i, ins in enumerate(song.rack)}
    out: dict[str, list[tuple[float, float, int, int]]] = {p: [] for p in PARTS}

    def part(ch: int) -> tuple[str, str]:
        r = role(names.get(ch, ""))
        if r in DRUMS:
            return "drums", r
        if r == "bass":
            return "bass", r
        return (
            "chords" if re.search(r"chord|pad|key|piano", names.get(ch, "").lower()) else "melody"
        ), r

    for clip in song.clips:
        pat = song.pattern(clip.pattern)
        if pat is None or clip.mute:
            continue
        for bar in range(
            max(first, int(clip.start)), min(first + bars, int(clip.start + clip.bars))
        ):
            inside = int(bar - clip.start + clip.offset) % pat.bars
            lo, at = inside * STEPS_PER_BAR, (bar - first) * STEPS_PER_BAR
            for key, row in pat.rows.items():
                kind, r = part(int(key))
                pitch = pat.notes.get(key, [])
                for s in range(lo, min(lo + STEPS_PER_BAR, len(row))):
                    if row[s] > 0:
                        note = (
                            GM.get(r, 56)
                            if kind == "drums"
                            else ((pitch[s] if s < len(pitch) else 0) or ROOT)
                        )
                        out[kind].append((at + s - lo, 1.0, note, row[s]))
            for key, notes in pat.roll.items():
                kind, _ = part(int(key))
                for s, ln, n, v in notes:
                    if lo <= s < lo + STEPS_PER_BAR:
                        out[kind].append((at + s - lo, ln, n, v))
    return out


def _write(body: dict[str, Any]) -> dict[str, Any]:
    """The parts Send to Playlist writes: drums, bass, chords and a melody of our own, in the key
    it asks for, at the song's tempo and over the chords it loops. Its melody is never used."""
    from fruitylang.studio import edits, genres, model

    title = str(body.get("title") or "Reference")[:60]
    artist = str(body.get("artist") or "")[:60]
    orig = key_name(str(body.get("key") or ""))
    to = key_name(str(body.get("to") or "")) or orig
    tempo = float(body["tempo"]) if body.get("tempo") else None
    listed = {k: body.get(k) or [] for k in ("genres", "parts")}
    for k, v in listed.items():
        if not isinstance(v, list):
            raise ValueError(f"'{k}' has to be a list")
    genre = str(body.get("genre") or "") or guess_genre(list(map(str, listed["genres"])), tempo)
    if genre not in genres.BY_ID:
        raise ValueError(f"no genre '{genre}'")
    parts = [p for p in PARTS if p in (listed["parts"] or PARTS)]
    if not parts:
        raise ValueError("pick at least one part")
    seed = zlib.crc32(f"{title}|{artist}".encode()) & 0xFFFF
    chords = move_chords(chord_names(body.get("chords")), orig, to)
    made = edits.apply(
        model.Project(),
        genres.compose(
            genre, key=to or None, tempo=tempo, chords=chords or None, seed=seed, name=title
        ),
    )
    end = int(max((c.start + c.bars for c in made.clips), default=8))
    bars = max(4, min(16, int(body.get("bars") or 8)))
    first = max(  # where the most parts play for the most bars
        range(0, max(1, end - bars + 1), 4),
        key=lambda b: sum(
            len({n[0] // 16 for n in part}) for part in _parts_of(made, b, bars).values()
        ),
    )
    notes = _parts_of(made, first, bars)
    loop = chords * (4 // len(chords) + 1) if chords and len(chords) < 4 else chords
    loop = [loop[(first + b) % len(loop)] for b in range(bars)] if loop else []
    return {
        "title": title, "artist": artist, "key": orig, "to": to, "tempo": tempo, "genre": genre,
        "bars": bars, "parts": parts, "notes": notes, "chords": loop,
        "pace": made.tempo or tempo or 120.0,
    }  # fmt: skip


LABEL = {"drums": "Drums", "bass": "Bass", "chords": "Chords", "melody": "Melody"}


_seen: OrderedDict[str, dict[str, Any]] = (
    OrderedDict()
)  # the last previews: turning the wheel back is free


def preview(body: dict[str, Any]) -> dict[str, Any]:
    """What Send to Playlist would write, part by part, without touching the song: for the small
    playlist on the song screen. Notes are (start, length, pitch, velocity), in sixteenths."""
    want = json.dumps(
        [
            body.get(k)
            for k in ("title", "artist", "key", "to", "tempo", "genre", "genres", "chords", "bars")
        ]
    )
    if want in _seen:
        _seen.move_to_end(want)
        return _seen[want]
    w = _write(body)
    _seen[want] = out = {
        "key": w["key"], "to": w["to"], "tempo": w["tempo"], "genre": w["genre"], "bars": w["bars"],
        "chords": w["chords"], "pace": w["pace"],
        "parts": [
            {"part": p, "name": LABEL[p], "notes": [list(n) for n in w["notes"][p]]}
            for p in PARTS
        ],
    }  # fmt: skip
    while len(_seen) > 60:
        _seen.popitem(last=False)
    return out


def sketch(studio: Any, body: dict[str, Any]) -> dict[str, Any]:
    """Send to Playlist: the parts of _write on free tracks of the open song, played by its own
    channels."""
    from fruitylang.studio import midi

    w = _write(body)
    title, artist, orig, to, tempo, genre = (
        w["title"], w["artist"], w["key"], w["to"], w["tempo"], w["genre"],
    )  # fmt: skip
    tracks = [(LABEL[p], p == "drums", w["notes"][p]) for p in w["parts"] if w["notes"][p]]
    data = midi_file(w["pace"], tracks)
    with studio.lock:
        song = studio.project
        used = (*song.clips, *song.automation, *song.outside)
        lane = max((c.lane for c in used), default=-1) + 1
        before = {p.id for p in song.patterns}
        out, report = midi.add_to(
            song,
            data,
            studio.rack(),
            name=title,
            start=int(body.get("start") or 0),
            lane=lane,
            grow=True,
        )
        source = {
            "title": title,
            "artist": artist,
            "key": orig,
            "to": to,
            "genre": genre,
            "tempo": f"{tempo:g}" if tempo else "",
            "video": str(body.get("video") or "")[:11],
            "chords": " ".join(chord_names(body.get("chords"))),
        }
        for p in out.patterns:
            if p.id not in before:
                p.source = {**source, "part": p.name}
        if body.get("use_tempo") and tempo:
            out.tempo = tempo
        if not out.key and to:
            out.key = to
        result = studio.put(out.model_dump())
    return {**result, **report, "genre": genre, "key": orig, "to": to, "tempo": tempo, "lane": lane}
