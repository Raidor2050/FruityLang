"""Measures how released tracks are arranged, and writes `fruitylang/studio/measured.py`.

    python tools/measure_forms.py <raveform segments.json> <harmonixset/dataset folder>

Sources, both with every section marked by hand:

* Raveform: 1,423 club tracks from DJ mixes (Kim et al., TISMIR 2026), CC BY 4.0.
  https://mir-aidj.github.io/raveform/
* The Harmonix Set: 912 songs (Nieto et al., ISMIR 2019), MIT.
  https://github.com/urinieto/harmonixset

Tracks of a genre are grouped by the shape of their arrangement (how many drops, what comes
before the first one; how many choruses, what it opens with). A form's share is its group's. The
section order shown is the group's most common one, and lengths are the medians of the tracks
with exactly that order, to the nearest 4 or 8 bars. Which instruments play in a section isn't
in the data: the arranger chooses that.
"""

from __future__ import annotations

import bisect
import csv
import json
import re
import statistics
import sys
from collections import Counter, defaultdict
from itertools import pairwise
from pathlib import Path
from typing import Any

Track = tuple[str, list[tuple[str, float]]]  # title, [(section, bars)]
CLUB = {
    "house": ("house, deep house and tech house tracks", ("House", "Deep House", "Tech House")),
    "techno": ("techno tracks", ("Techno",)),
    "trance": ("trance tracks", ("Trance",)),
    "dnb": ("drum & bass tracks", ("Drum & Bass",)),
    "futurebass": ("festival dance tracks", ("Mainstage",)),
}
SONGS = {  # artist (and title) patterns: the Harmonix Set has no dates
    "boombap": (
        "rap hits from 1980 to 1995",
        r"Sir Mix|Beastie Boys|Young MC|E\.U\.|Eric B|Run.D\.M\.C|Vanilla Ice|Heavy D|Naughty by"
        r"|Bambaataa|Wreckx|Tribe Called|J\.J\. Fad|Shiznit|Kurtis Blow|Digital Under|Montell"
        r"|Tag Team|Rob Base|MC Hammer",
    ),
    "trap": (
        "rap hits from 2003 to 2012",
        r"Lil Wayne|Wiz Khalifa|Soulja Boy|Dem Franchize|Massive Attack|Cali Swag|New Boyz"
        r"|Trey Songz|Waka|T\.I\.|Young Jeezy|Plies|Drake|Young Money|Can't Tell Me|Yung Berg"
        r"|Ludacris|Look at Me Now|Fabolous|Lil Jon|Chingy|Snoop Dogg|50 Cent|Remy Ma|The Game"
        r"|Nelly|J\. Cole|Ja Rule|Ray J|Audio Push|Baby Bash|Heartless|Flashing Lights|Jeremih",
    ),
    "reggaeton": ("reggaeton and dancehall hits", r""),
    "synthwave": (
        "synth-pop songs",
        r"La Roux|Owl City,|Girls on Film|Policy of Truth|People Are People|M83|Human League"
        r"|Bananarama|Empire of the Sun",
    ),
}
CLOSE = {"futurebass", "trap", "synthwave"}  # the nearest thing measured, not the genre itself
NUMBER = ("No", "One", "Two", "Three", "Four", "Five", "Six")


def bars(track: dict[str, Any], a: float, b: float) -> float:
    total, tempos = 0.0, track["tempos"]
    for i, t in enumerate(tempos):
        start = t["start"] if i else -1e9
        end = tempos[i + 1]["start"] if i + 1 < len(tempos) else 1e9
        total += max(0.0, min(b, end) - max(a, start)) * t["bpm"] / 240
    return total


def joined(parts: list[tuple[str, float]], least: float) -> list[tuple[str, float]]:
    out: list[tuple[str, float]] = []
    for name, n in parts:
        if out and out[-1][0] == name:
            out[-1] = (name, out[-1][1] + n)
        else:
            out.append((name, n))
    return [p for p in out if p[1] >= least]


def club(tracks: list[dict[str, Any]], genres: tuple[str, ...]) -> list[Track]:
    same = {"altintro": "intro", "altoutro": "outro"}
    return [
        (
            re.sub(r"^\[[\d:]+\] |^[A-Z][\w ]+: |\s*\[[^]]*\]\s*$", "", t["title"]),
            joined(
                [
                    (same.get(s["name"], s["name"]), bars(t, s["start"], s["end"]))
                    for s in t["sections"]
                    if s["name"] != "end"
                ],
                1.5,
            ),
        )
        for t in tracks
        if t["genre"] in genres
    ]


def songs(folder: Path, genre: str, like: str) -> list[Track]:
    same = {
        "inst": "instrumental", "solo": "instrumental", "instchorus": "chorus",
        "chorusinst": "chorus", "altchorus": "chorus",
    }  # fmt: skip
    out: list[Track] = []
    had: set[tuple[str, str]] = set()
    with (folder / "metadata.csv").open(encoding="utf-8", errors="replace") as f:
        rows = list(csv.DictReader(f))
    for r in rows:
        line = f"{r['Artist']},{r['Title']}"
        if genre == "reggaeton":
            if r["Genre"] != "Reggaeton" or "Marley" in line:
                continue
        elif genre != "synthwave" and r["Genre"] != "Hip-Hop":
            continue
        key = (r["Artist"][:8].lower(), re.sub(r"\W", "", r["Title"].split("(")[0]).lower())
        if not re.search(like, line) or key in had or "homie" in line.lower():
            continue
        if genre == "synthwave" and "feat" in line:
            continue
        had.add(key)
        beats = (folder / "beats_and_downbeats" / f"{r['File']}.txt").read_text().splitlines()
        down = [float(x.split()[0]) for x in beats if x.split()[1] == "1"]
        cuts = [
            (float(a), re.sub(r"\d+$", "", b.strip()))
            for a, b in (
                x.split(None, 1)
                for x in (folder / "segments" / f"{r['File']}.txt").read_text().splitlines()
            )
        ]
        parts = [
            (same.get(n, n), bisect.bisect_left(down, b - 0.1) - bisect.bisect_left(down, a - 0.1))
            for (a, n), (b, _) in pairwise(cuts)
            if n not in ("silence", "end")
        ]
        artist = re.split(r" feat\.? ", r["Artist"])[0]
        out.append((f"{artist} - {r['Title'].split(' (')[0]}", joined(parts, 1)))
    return out


def shape(parts: list[tuple[str, float]]) -> str:
    """What the group is called."""
    names = [n for n, _ in parts]
    if "drop" in names:
        n = NUMBER[min(names.count("drop"), 6)]
        early = "breakdown" in names[: names.index("drop")]
        drops = f"{n} drop{'s' * (n != 'One')}"
        return f"Break first, {drops.lower()}" if early else drops
    n = NUMBER[min(names.count("chorus"), 6)]
    out = f"{n} chorus{'es' * (n != 'One')}"
    order = [x for x in names if x in ("verse", "chorus")]
    if order and order[0] == "chorus":
        out = f"Chorus first, {out.lower()}"
    return out + (" and a bridge" if "bridge" in names else "")


def layers(names: list[str], i: int, genre: str) -> str:
    """Ours, not measured: what plays in a section."""
    n, first = names[i], names[i] not in names[:i]
    into = i + 1 < len(names) and names[i + 1] in ("drop", "chorus")
    if n == "intro":
        return {"dnb": "tc>", "futurebass": "c>", "trap": "c>", "synthwave": "bc>"}.get(
            genre, "kt" if genre in CLUB else "cm~"
        )
    if n == "buildup":
        return "ktbcu>" if into else "ktb"
    if n == "breakdown":
        return ("c" if first else "cm") + (">u" if into else "~")
    if n in ("drop", "chorus"):
        return "Bbcf" if first and n == "drop" and names.count(n) > 1 else "Bbcmf"
    return {
        "cooldown": "ktbc", "outro": "kt" if genre in CLUB else "lc~", "bridge": "cm~",
        "verse": "Bbcf" if first else "Bbf", "prechorus": "lbcu", "postchorus": "Bbmf",
        "instrumental": "Bbcm",
    }.get(n, "tbc")  # fmt: skip


TITLE = {
    "breakdown": "Break", "buildup": "Build", "prechorus": "Pre-chorus",
    "postchorus": "Post-chorus", "instrumental": "Instrumental",
}  # fmt: skip


def rounded(n: float) -> int:
    step = 8 if n >= 14 else 4 if n >= 3 else 2
    return max(2, round(n / step) * step)


def measure(genre: str, what: str, by: str, tracks: list[Track]) -> dict[str, Any]:
    main = "drop" if by == "Raveform" else "chorus"
    tracks = [t for t in tracks if any(n == main for n, _ in t[1])]
    total = [sum(b for _, b in parts) for _, parts in tracks]
    first = [sum(b for _, b in parts[: [n for n, _ in parts].index(main)]) for _, parts in tracks]
    count = Counter(sum(n == main for n, _ in parts) for _, parts in tracks)
    often, times = count.most_common(1)[0]
    size = Counter(rounded(b) for _, parts in tracks for n, b in parts if n == main)
    groups: dict[str, list[Track]] = defaultdict(list)
    for t in tracks:
        groups[shape(t[1])].append(t)
    forms: list[dict[str, Any]] = []
    for name, some in sorted(groups.items(), key=lambda g: -len(g[1])):
        if len(some) < max(2, 0.03 * len(tracks)) or len(forms) == 6:
            break
        orders = Counter(tuple(n for n, _ in parts) for _, parts in some)
        middle = statistics.median(sum(b for _, b in parts) for _, parts in some)

        def far(order: tuple[str, ...], some: list[Track] = some, m: float = middle) -> float:
            return min(
                abs(sum(b for _, b in p) - m) for _, p in some if tuple(n for n, _ in p) == order
            )

        best = min(orders, key=lambda o: (-orders[o], far(o)))
        same = [t for t in some if tuple(n for n, _ in t[1]) == best]
        names = list(best)
        if names[-1] == "intro":  # the opening once more
            names[-1] = "outro"
        lengths = [rounded(statistics.median(t[1][i][1] for t in same)) for i in range(len(best))]
        near = min(
            [t for t in same if "*" not in t[0]],
            key=lambda t: sum(abs(b - n) for (_, b), n in zip(t[1], lengths, strict=True)),
        )
        form = "|".join(
            f"{TITLE.get(n, n.title())} {lengths[i]} {layers(names, i, genre)}"
            for i, n in enumerate(names)
        )
        share = round(100 * len(some) / len(tracks))
        forms.append({"name": name, "share": share, "like": near[0], "form": form})
    word = f"{main}s" if main == "drop" else "choruses"
    return {
        "what": what, "by": by, "tracks": len(tracks), "close": genre in CLOSE,
        "facts": [
            f"Half are longer than {round(statistics.median(total))} bars",
            f"The first {main} comes after {round(statistics.median(first))} bars",
            f"{round(100 * times / len(tracks))}% have {NUMBER[often].lower()} {word}",
            f"The usual {main} is {size.most_common(1)[0][0]} bars",
        ],
        "forms": forms,
    }  # fmt: skip


def main() -> None:
    raw = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    tracks = list(raw.values()) if isinstance(raw, dict) else raw
    folder = Path(sys.argv[2])
    out = {g: measure(g, w, "Raveform", club(tracks, gs)) for g, (w, gs) in CLUB.items()}
    for g, (what, like) in SONGS.items():
        out[g] = measure(g, what, "Harmonix Set", songs(folder, g, like))
    here = Path(__file__).resolve().parent.parent / "core/fruitylang/studio/measured.py"
    body = json.dumps(out, indent=4, ensure_ascii=False)
    body = re.sub(r"\btrue\b", "True", re.sub(r"\bfalse\b", "False", body))
    here.write_text(
        '"""How released tracks are arranged. Written by `tools/measure_forms.py`: see there.\n\n'
        "From Raveform (Kim et al., TISMIR 2026, CC BY 4.0, https://mir-aidj.github.io/raveform/)\n"
        "and the Harmonix Set (Nieto et al., ISMIR 2019, MIT,\n"
        'https://github.com/urinieto/harmonixset). Section lengths are rounded medians.\n"""\n\n'
        "# ruff: noqa: E501, RUF001\nfrom typing import Any\n\n"
        f"MEASURED: dict[str, dict[str, Any]] = {body}\n",
        encoding="utf-8", newline="\n",
    )  # fmt: skip
    for g, m in out.items():
        print(f"\n{g}: {m['tracks']} {m['what']} ({m['by']})\n  " + "; ".join(m["facts"]))
        for f in m["forms"]:
            n = sum(int(p.split()[-2]) for p in f["form"].split("|"))
            print(f"  {f['share']:>3}% {f['name']} [{n}] {f['form']}  like {f['like']}")


if __name__ == "__main__":
    main()
