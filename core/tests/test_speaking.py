# ruff: noqa: E501 -- what people say
"""Create when it talks: the theory is right, every example can be played, and the song is never touched."""

# pyright: basic

from __future__ import annotations

import io
import threading
import wave
from typing import Any

import numpy as np
import pytest

from fruitylang.studio import create, genres, knowledge, lessons, model, sounding, speaking, suite
from fruitylang.studio.saying import aloud, sentences

needs_sound = pytest.mark.skipif(not sounding.able(), reason="the plugins are not built here")


class Desk:
    """As much of the studio as a talk needs."""

    def __init__(self) -> None:
        self.project, self.lock, self.exporter = model.Project(), threading.RLock(), None
        self.song, self.rev, self.puts = "x", 0, 0

    def put(self, doc: dict[str, Any], **_: Any) -> dict[str, Any]:
        self.project = model.Project.model_validate(doc)
        self.puts += 1
        self.rev += 1
        return {}


class Chat:
    def __init__(self, screen: str = "loop") -> None:
        self.desk, self.mem, self.screen, self.pattern = Desk(), {}, screen, None

    def do(self, **body: Any) -> dict[str, Any]:
        r = speaking.talk(
            self.desk, {"mem": self.mem, "screen": self.screen, "pattern": self.pattern, **body}
        )  # type: ignore[arg-type]
        self.mem = r.get("mem", self.mem)
        if r.get("made"):
            self.pattern = r["made"]["pattern"]
        return r

    def say(self, text: str, **more: Any) -> dict[str, Any]:
        return self.do(do="say", text=text, **more)


def keys(x: lessons.Lesson, take: int = 0) -> list[int]:
    return [round(n[2]) for p in x.takes[take].parts for n in p.notes]


# ── theory, against numbers that are written here ────────────────────────

CHORDS = {
    "major": (0, 4, 7), "minor": (0, 3, 7), "dim": (0, 3, 6), "aug": (0, 4, 8), "sus2": (0, 2, 7), "sus4": (0, 5, 7), "power": (0, 7, 12),
    "major7": (0, 4, 7, 11), "minor7": (0, 3, 7, 10), "seventh": (0, 4, 7, 10), "halfdim": (0, 3, 6, 10), "dim7": (0, 3, 6, 9), "minmaj7": (0, 3, 7, 11),
    "major6": (0, 4, 7, 9), "minor6": (0, 3, 7, 9), "add9": (0, 4, 7, 14), "major9": (0, 4, 7, 11, 14), "minor9": (0, 3, 7, 10, 14), "ninth": (0, 4, 7, 10, 14),
    "minor11": (0, 3, 7, 10, 14, 17), "thirteenth": (0, 4, 10, 14, 21),
}  # fmt: skip
SCALES = {
    "major": (0, 2, 4, 5, 7, 9, 11), "minor": (0, 2, 3, 5, 7, 8, 10), "harmonic-minor": (0, 2, 3, 5, 7, 8, 11), "melodic-minor": (0, 2, 3, 5, 7, 9, 11),
    "dorian": (0, 2, 3, 5, 7, 9, 10), "phrygian": (0, 1, 3, 5, 7, 8, 10), "lydian": (0, 2, 4, 6, 7, 9, 11), "mixolydian": (0, 2, 4, 5, 7, 9, 10),
    "locrian": (0, 1, 3, 5, 6, 8, 10), "major-pentatonic": (0, 2, 4, 7, 9), "minor-pentatonic": (0, 3, 5, 7, 10), "blues": (0, 3, 5, 6, 7, 10),
    "whole-tone": (0, 2, 4, 6, 8, 10), "chromatic": tuple(range(12)), "phrygian-dominant": (0, 1, 4, 5, 7, 8, 10), "diminished": (0, 2, 3, 5, 6, 8, 9, 11),
}  # fmt: skip
INTERVALS = {
    "minor-second": 1, "major-second": 2, "minor-third": 3, "major-third": 4, "perfect-fourth": 5, "tritone": 6, "perfect-fifth": 7,
    "minor-sixth": 8, "major-sixth": 9, "minor-seventh": 10, "major-seventh": 11, "octave": 12,
}  # fmt: skip
LETTER = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def pitch(said: str) -> int:
    letter, *sign = said.split()
    return (
        LETTER[letter]
        + sum({"flat": -1, "sharp": 1, "double": 0}[s] for s in sign)
        * (2 if "double" in sign else 1)
    ) % 12


@pytest.mark.parametrize("root", ["C", "F#", "Bb", "E"])
def test_chords_and_scales_are_what_they_say(root: str) -> None:
    here = {x.id: x for x in lessons._chords(root) + lessons._scales(root)}
    assert {k for k in here if k.startswith("chord-")} == {f"chord-{c}" for c in CHORDS}
    assert {k for k in here if k.startswith("scale-")} == {f"scale-{s}" for s in SCALES}
    home = genres.note_class(root)
    for name, steps in CHORDS.items():
        x = here[f"chord-{name}"]
        got = sorted(set(keys(x)))
        assert got[0] % 12 == home and tuple(k - got[0] for k in got) == steps, name
    for name, steps in SCALES.items():
        first = [round(n[2]) for n in here[f"scale-{name}"].takes[0].parts[0].notes][: len(steps)]
        assert first[0] % 12 == home and tuple(k - first[0] for k in first) == steps, name


def test_the_notes_are_spelled_as_they_sound() -> None:
    assert [lessons.spelled(d, "F#") for d in ("1", "b3", "5", "b7")] == [
        "F sharp",
        "A",
        "C sharp",
        "E",
    ]
    assert [lessons.spelled(d, "Bb") for d in ("1", "3", "5", "7")] == ["B flat", "D", "F", "A"]
    assert lessons.spelled("bb7") == "B double flat" and lessons.spelled("b5") == "G flat"
    for root in ("C", "D", "Eb", "F#", "Ab", "B"):
        for some in (lessons.CHORDS, lessons.SCALES):
            for _, _, degrees, *_ in some:
                for d in degrees.split():
                    want = (genres.note_class(root) + lessons.semitones(d)) % 12
                    assert pitch(lessons.spelled(d, root)) == want, (root, d)


def test_intervals_have_their_distance() -> None:
    for name, far in INTERVALS.items():
        got = [round(n[2]) for n in lessons.get(f"interval-{name}").takes[0].parts[0].notes]
        assert got[1] - got[0] == far, name


def test_progressions_play_the_chords_they_name() -> None:
    for pid, _, some, key, *_ in lessons.PROGRESSIONS:
        x = lessons.get(f"prog-{pid}")
        assert x.key == key
        notes = [n for p in x.takes[0].parts for n in p.notes]
        beats = 2 if len(some) > 4 else 4
        for i, name in enumerate(some):
            now = {
                round(n[2]) % 12 for n in notes if i * beats - 0.2 <= n[0] < (i + 1) * beats - 0.2
            }
            c = genres.parse_chord(name)
            assert now == {(c.root + s) % 12 for s in c.tones}, (pid, name)


# ── the library ──────────────────────────────────────────────────────────


def test_every_example_is_whole() -> None:
    some = lessons.library()
    facts = {f.name for f in knowledge.facts()}
    assert len(some) >= 200
    for x in some.values():
        assert x.names and x.takes and x.say and (x.fact in facts or not x.fact), x.id
        assert len({t.label for t in x.takes}) == len(x.takes), x.id
        assert "\u2014" not in x.say + x.why and len(x.say) <= 340, x.id
        for _, say in x.do:
            assert all(c.do not in ("none", "ask") for c, _ in create.parse_all(say)), (x.id, say)
    assert set(lessons.by_fact()) <= facts
    for key in lessons.by_fact().values():
        assert lessons.get(key).takes


def test_every_name_finds_its_own_example() -> None:
    bad = [
        (x.id, n)
        for x in lessons.library().values()
        for n in x.names
        if getattr(lessons.find(n)[0], "id", "") != x.id
    ]
    assert bad == []


@needs_sound
def test_every_sound_and_every_knob_exists() -> None:
    plugs = [lessons.plugin(p["id"]) for p in suite.plugins() if p["id"] != "takeone"]
    every = [lessons.effect(e[0], s) for e in lessons.EFFECTS for s in lessons.SOURCES]
    for x in [*lessons.library().values(), *plugs, *every]:
        for t in x.takes:
            for p in t.parts:
                i, _ = sounding._find(p.sound)
                have = {k["id"]: k for k in suite.plugins()[i]["params"]}
                assert set(p.knobs) <= set(have), (x.id, p.sound)
                assert all(0 <= sounding.turned(have[k], v) <= 1 for k, v in p.knobs.items()), x.id
            for fx in (*t.fx, *(f for p in t.parts for f in p.fx)):
                found = next((p for p in suite.plugins() if p["name"] == fx.plugin), None)
                assert found and set(fx.knobs) <= {k["id"] for k in found["params"]}, (
                    x.id,
                    fx.plugin,
                )
                assert not fx.preset or fx.preset in {s["name"] for s in found["presets"]}, (
                    x.id,
                    fx.preset,
                )


def loud(data: bytes) -> tuple[float, float, float]:
    """Seconds, how loud it is (LUFS) and its peak in dB."""
    with wave.open(io.BytesIO(data)) as w:
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2).T / 32768
        secs = w.getnframes() / w.getframerate()
    lufs, peak = suite.measure(x[0].astype(np.float32), x[1].astype(np.float32), sounding.RATE)[:2]
    return secs, lufs, peak


@needs_sound
@pytest.mark.parametrize(
    "key",
    [
        "interval-perfect-fifth",
        "reverb@snare",
        "compression@drums",
        "swing",
        "plugin:voicenox",
        "plugin:paring",
    ],
)
def test_examples_are_heard_at_an_even_level(key: str) -> None:
    x = lessons.get(key)
    got = [loud(speaking.sound(key, i)) for i in range(len(x.takes))]
    assert all(0.8 < secs < 30 and -36 < lufs < -12 and peak <= -0.5 for secs, lufs, peak in got), (
        got
    )
    assert max(g[1] for g in got) - min(g[1] for g in got) < 1.5, got  # louder isn't better
    if len(x.takes) > 1:
        assert speaking.sound(key, 0) != speaking.sound(key, 1)


def test_no_such_example() -> None:
    for key, take in (
        ("nothing", 0),
        ("reverb@snare", 9),
        ("reverb@moon", 0),
        ("glitter@snare", 0),
        ("chord-minor=H", 0),
        ("", 0),
    ):
        with pytest.raises(ValueError):
            speaking.sound(key, take)


# ── what is asked ────────────────────────────────────────────────────────


@pytest.mark.parametrize(("said", "topic"), [
    ("what does a minor third sound like", "interval-minor-third"), ("what is a suspended chord", "chord-sus4"), ("play me a dorian scale", "scale-dorian"),
    ("what does reverb do to a snare", "reverb@snare"), ("difference between trap and boom bap hats", "hats-trap+hats-boombap"), ("play F#m7", "chord-minor7=F#"),
    ("how does distortion sound on an 808", "distortion@808"), ("what is sidechain", "sidechain"), ("play me a jazzy progression", "prog-ii-v-i"),
])  # fmt: skip
@needs_sound
def test_a_question_gets_an_example(said: str, topic: str) -> None:
    chat = Chat()
    r = chat.say(said)
    assert not r.get("pass") and chat.mem.get("topic") == topic, chat.mem
    assert r["text"] and any("play" in s for s in r["script"]) and r["plays"]
    assert chat.desk.puts == 0


@pytest.mark.parametrize("said", [
    "add drums", "a trap beat", "make the bass louder", "write chords in a minor", "mute the hats", "faster", "undo", "add reverb to the snare",
    "sidechain the bass", "play", "stop", "now on the main playlist", "give me a bassline", "change the key to D minor", "play the loop",
])  # fmt: skip
def test_orders_go_the_way_they_always_did(said: str) -> None:
    chat = Chat()
    r = chat.say(said)
    assert r.get("pass") and not r.get("instead") and chat.desk.puts == 0


@needs_sound
def test_it_follows_the_talk() -> None:
    chat = Chat()
    chat.say("what does a minor seventh chord sound like")
    why = chat.say("why?")
    assert why["text"] == lessons.get("chord-minor7").why
    other = chat.say("another example")
    assert other["plays"] and other["plays"][0]["play"] != "chord-minor7"
    assert chat.say("play it again")["plays"] == other["plays"]
    assert chat.say("what did you say")["repeat"]
    assert chat.say("speak slower")["rate"] == -1 and chat.say("you speak too slow")["rate"] == 1
    assert chat.desk.puts == 0
    assert chat.say("stop talking")["off"]


@needs_sound
def test_use_it_is_one_change_in_the_loop() -> None:
    chat = Chat("main")
    chat.say("play me a jazzy progression")
    r = chat.say("use it")
    assert chat.desk.puts == 1 and r["made"]["added"] and "main playlist is as it was" in r["text"]
    song = chat.desk.project
    assert not song.clips and song.key == "C major" and len(song.patterns) == 1
    notes = {n[2] % 12 for some in song.patterns[0].roll.values() for n in some}
    assert notes <= set(SCALES["major"])
    chat = Chat()
    chat.desk.project.key = (
        "F minor"  # an example in C major goes to A flat major: the same notes as F minor
    )
    chat.say("play me a jazzy progression")
    chat.say("yes")
    notes = {n[2] % 12 for some in chat.desk.project.patterns[0].roll.values() for n in some}
    assert chat.desk.puts == 1 and notes <= {(5 + s) % 12 for s in SCALES["minor"]}


def test_step_by_step() -> None:
    chat = Chat()
    first = chat.do(do="hello")
    assert "What would you like to make?" in first["text"] and first["acts"]
    r = chat.say("help me build a song")
    assert chat.mem["offer"]["say"] and "?" in r["text"]
    no = chat.say("no thanks")
    assert no["text"] != r["text"] and "?" in no["text"]
    yes = chat.say("yes")
    assert (
        yes["pass"]
        and yes["instead"]
        and create.parse_all(yes["text"])[0][0].do not in ("none", "ask")
    )
    assert chat.desk.puts == 0


def test_an_order_is_told_as_the_page_told_it() -> None:
    chat = Chat()
    r = chat.do(do="did", what=["fx"], said="Reverb on the snare")
    assert [s["say"] for s in r["script"]] == ["Reverb on the snare."] and "hint" not in r
    r = chat.do(do="did", what=["add"], said="Trap drums, 142 BPM")
    assert r["script"][0]["aloud"] == "Trap drums, 142 beats per minute." and r["hint"]
    bad = chat.do(do="did", what=["add"], said="That sound is gone", bad=True)
    assert [s["say"] for s in bad["script"]] == ["That sound is gone."] and "hint" not in bad
    assert chat.do(do="did", what=["play"], said="Playing")["script"] == []
    assert "hint" not in chat.do(do="did", what=["add"], said="Bass", guide=False)


def test_yes_is_only_for_the_screen_it_was_asked_on() -> None:
    chat = Chat()
    chat.say("help me")
    chat.screen = "main"
    r = chat.say("yes")
    assert not r.get("pass") and "Yes to what" in r["text"] and chat.desk.puts == 0


def test_a_new_order_ends_an_old_offer() -> None:
    chat = Chat()
    chat.say("play me a jazzy progression")
    assert chat.say("add drums")["pass"]
    assert "Yes to what" in chat.say("yes")["text"] and chat.desk.puts == 0


def test_what_it_doesnt_know_it_says(monkeypatch: pytest.MonkeyPatch) -> None:
    from fruitylang.setup import locate

    monkeypatch.setattr(locate, "claude_cli", lambda: None)
    r = Chat().say("who won the world cup in 1994", always=True)
    assert "won't guess" in r["text"] and not any("claude" in a for a in r["acts"])
    monkeypatch.setattr(locate, "claude_cli", lambda: "claude")
    r = Chat().say("who won the world cup in 1994", always=True)
    assert [a["claude"] for a in r["acts"]] == ["who won the world cup in 1994"]


@pytest.mark.parametrize(("said", "has"), [
    ("how do I export my song", "Export"), ("what is VoiceNox", "VoiceNox is"), ("how do I record my voice", "Record"), ("who are you", "a program"),
])  # fmt: skip
def test_it_knows_fruitylang(said: str, has: str) -> None:
    assert has in Chat().say(said, always=True)["text"]


def test_every_plugin_can_be_explained() -> None:
    for p in suite.plugins():
        r = Chat().say(f"what is {p['name']}", always=True)
        assert r["text"].startswith(f"{p['name']} is a"), p["name"]


# ── out loud ─────────────────────────────────────────────────────────────


@pytest.mark.parametrize(("text", "said"), [
    ("124 BPM", "124 beats per minute"), ("-6 dB", "minus 6 decibels"), ("cut at 200 Hz", "cut at 200 hertz"), ("F#m", "F sharp minor"),
    ("an 808", "an eight-oh-eight"), ("R&B", "R and B"), ("Bbmaj7", "B flat major seven"), ("5 kHz", "5 kilohertz"),
])  # fmt: skip
def test_read_as_people_say_it(text: str, said: str) -> None:
    assert aloud(text) == said


def test_sentences_are_short_enough_for_every_voice() -> None:
    for text in [f.text for f in knowledge.facts()] + [x.say for x in lessons.library().values()]:
        some = sentences(text)
        assert " ".join(some).split() == text.split() or len(some) > 1
        assert all(0 < len(s) <= 220 for s in some), some


def test_ducking_leaves_a_silent_daemon_alone(monkeypatch: pytest.MonkeyPatch) -> None:
    went: list[float] = []
    monkeypatch.setattr(speaking._duck, "to", went.append)
    monkeypatch.setenv("FRUITY_SOUND", "silent")
    Chat().do(do="duck", to=0.3)
    assert went == []
    monkeypatch.delenv("FRUITY_SOUND")
    monkeypatch.setattr(suite, "dll", lambda: object())
    Chat().do(do="duck", to=0.3)
    Chat().do(do="duck", to=9)
    assert went == [0.3, 1.0]


def test_the_music_comes_back_by_itself(monkeypatch: pytest.MonkeyPatch) -> None:
    duck, levels = speaking._Duck(), []
    monkeypatch.setattr(duck, "BACK", 0.05)
    monkeypatch.setattr(duck, "loud", levels.append)
    duck._go(0.0, 0)
    assert min(levels) == 0 and levels[-1] == 1 and len(levels) == 24
