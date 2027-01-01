"""Listening for what to make, on this computer.

Best is the live recogniser (hearing.py): the page sends its microphone's sound, words come back
while they are said, and `Phrase` acts on each request as soon as it is clear, not at the end of
the sentence. Its model is an update of its own, in Settings: fetched once, when it is asked for.
Until it is there, and where it can't be, Windows' own speech recognition listens:

System.Speech (the desktop recogniser every English Windows has) is reached through pythonnet,
which the Studio's window already brings. It hears a small fixed grammar built from the Create
vocabulary (create.py) best, and free speech as a fallback, both on this computer: nothing is
downloaded and nothing leaves it. While a tune is hummed the words are ignored, so the hum can't
be taken for a command. Where there is no recogniser the page has a line to type into instead.

A command that ends in "...that goes" or "...like this" is acted on as soon as it is heard, before
the phrase is over, so the hum can follow without a pause.
"""

from __future__ import annotations

import base64
import contextlib
import importlib
import logging
import queue
import sys
import threading
import time
from collections.abc import Callable
from typing import Any

import numpy as np

from fruitylang.studio import create, hearing, mainsay, meaning, orders, quiet

log = logging.getLogger("fruitylang.ears")

SPEECH = "System.Speech, Version=4.0.0.0, Culture=neutral, PublicKeyToken=31bf3856ad364e35"
SURE = {"commands": 0.42, "free": 0.6}  # how sure the recogniser must be, per grammar
LEAD = ("let's make a", "let's make", "let's add a", "let's add some", "let's add", "make a",
        "make", "add a", "add some", "add", "give me a", "give me some", "give me", "now a",
        "now some", "now", "I want a", "I want some", "bring in a", "bring in some", "and a",
        "and some")  # fmt: skip
AFTER = ("that goes", "that goes like", "like this", "that sounds like", "please", "like")
WORDS = ("done", "that's it", "that's all", "send it to the playlist", "finish", "undo",
         "scratch that", "take that back", "start over", "louder", "quieter", "softer",
         "turn it up", "turn it down", "faster", "slower", "speed it up", "slow it down", "stop",
         "pause", "play", "let's hear it", "again", "try again", "hum it again", "one more time",
         "help", "what can I say", "let me record", "let me record and go silent", "let me sing",
         "let me play", "let me play it", "surprise me", "sad chords", "happy chords", "dark chords",  # noqa: E501
         "jazzy chords", "another melody", "another bassline", "another sound", "more reverb",
         "less reverb", "more echo", "no effects", "brighter", "darker", "warmer", "more swing",
         "humanize it", "double time", "a drum fill", "hat rolls", "mix it", "send this loop",
         "bring everything back", "save it", "redo", "make it eight bars", "make it four bars",
         "play the main playlist", "show the main playlist", "quantize the main playlist",
         "take the drums out", "bring the drums back", "what's missing", "mix it up", "oops",
         "keep it", "make it sadder", "make it happier", "shorter notes", "longer notes",
         "switch up the drums", "clap on two and four", "hats on the offbeat", "add sevenths",
         "send it to the main playlist", "send this loop to the main playlist")  # fmt: skip


def _speech() -> Any:
    """System.Speech.Recognition, through pythonnet (Windows only)."""
    clr: Any = importlib.import_module("clr")
    clr.AddReference(SPEECH)
    return importlib.import_module("System.Speech.Recognition")


def grammar_phrases() -> dict[str, list[str]]:
    """The pieces of the command grammar (also what the tests check the parser against)."""
    hints = sorted(create.HINTS)
    return {"lead": list(LEAD), "hints": hints, "parts": create.spoken_parts(),
            "after": list(AFTER), "words": list(WORDS), "tempo": create.tempo_words()}  # fmt: skip


class Phrase:
    """Words as they come, into commands as soon as each is clear. All but the last request of a
    sentence are clear when the next begins; the last one when it leads into a hum ("...that
    goes"), when no word has come for `STILL` seconds, or when the phrase is over."""

    STILL = 0.55
    WHOLE = (
        "clear",
        "send",
        "done",
        "whole",
        "voice",
        "playin",
        "key",
        "mix",
        "save",
        "main",
        "sections",
        "become",
        "export",
        "next",
        "teach",
        "app",
        "look",
    )  # too big to act on half a sentence

    main: bool = False  # the main playlist's screen is open: what is said is about that

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.text, self.used, self.before = "", 0, ""
        self.since = 0.0  # when the words last changed
        self.did = 0
        self.about = ""  # who the last request was about, for the "it" that follows

    def hear(
        self, text: str, over: bool, now: float, since: float | None = None
    ) -> list[create.Command]:
        """`since`: when the words last changed, if someone else kept the time."""
        words = create.words(text)
        if words != create.words(self.text):
            self.text, self.since = text, now
        if since is not None:
            self.since = since
        out: list[create.Command] = []
        rest = words[min(self.used, len(words)) :]
        if rest:
            joined = rest[0] in ("and", "plus", "also") or self.before == "main"
            asked = create.parse_all(
                " ".join(rest), self.before if joined else "", self.main, self.about
            )
            if over and not (asked and asked[0][0].hums):  # all of it is there: what was meant?
                meant = meaning.understand(" ".join(rest), self.main, self.about, self.before if joined else "", True)  # fmt: skip  # noqa: E501
                if [c.text for c in meant] != [c.text for c, _ in asked]:
                    asked = [(c, len(rest)) for c in meant]
            still = now - self.since >= self.STILL
            for i, (cmd, end) in enumerate(asked):
                last = i == len(asked) - 1
                goes_on = cmd.do == "add" and cmd.lead_in and end == len(rest)
                goes_on = goes_on or self._next_begins(cmd, rest[end : end + 2])
                if last and not over and meaning.waits(cmd, " ".join(rest)):
                    break
                if last and not (over or goes_on or (still and cmd.do not in self.WHOLE)):
                    break
                if cmd.do in self.WHOLE and not over and last:
                    break
                more = " ".join(rest[end:])  # "mute the drums and the bass on the main...": wait
                if (
                    not (last or over or still)
                    and cmd.do in create.PASSED_ON
                    and mainsay.bare(more)
                ):
                    break
                if not (last or over or still) and orders.open_now(rest[:end], rest[end:]):
                    break  # "make the bass and the lead...": what should happen to them follows
                out.append(cmd)
                if cmd.do == "screen":
                    self.main = cmd.what == "main"
                if cmd.part and cmd.do != "main":
                    self.about = (
                        "drums" if cmd.part == "drums" else " ".join(cmd.parts or (cmd.part,))
                    )
                self.used, self.before = len(words) - len(rest) + end, cmd.do
                if cmd.as_dict().get("hum"):  # what follows is the tune, not words
                    break
        self.did += len(out)
        return out

    @staticmethod
    def _next_begins(cmd: create.Command, after: list[str]) -> bool:
        """ "Give me some drums and then...": this one is over, whatever comes. "And" alone says so
        only after drums: "the bass and the lead louder" isn't over."""
        if after[:1] == ["then"] or after == ["and", "then"] or after == ["and", "now"]:
            return True
        asked = bool(cmd.groove or create.VERBS.search(cmd.text))
        return after[:1] == ["and"] and cmd.do == "add" and cmd.part == "drums" and asked


class Twice:
    """The quick ears say when something was asked for, the sharp ones what it was."""

    LEAD = 3.0  # seconds before the first word that are listened to again
    LONG = 20.0  # and never more than this
    REST = 0.6  # what is kept of the silence that ended a phrase

    def __init__(self, sharp: Any) -> None:
        self.sharp = sharp
        self.scout = Phrase()
        self.tape: list[Any] = []
        self.of = self.text = ""  # the quick ears' words, and what they really were

    def add(self, sound: Any) -> None:
        self.tape.append(sound)
        self._keep(self.LONG if self.scout.text else self.LEAD)

    def _keep(self, most: float) -> None:
        many = sum(map(len, self.tape))
        while len(self.tape) > 1 and many - len(self.tape[0]) > most * hearing.RATE:
            many -= len(self.tape.pop(0))

    def reset(self) -> None:
        """The phrase is over. When there were no words in it, one may just be beginning."""
        self._keep(self.REST if self.text or not self.of else self.LEAD)
        self.scout.reset()
        self.of = self.text = ""

    def shown(self, text: str) -> str:
        """What to show meanwhile: what is sure, and the words since."""
        if not self.of:
            return text
        return " ".join([self.text, *text.split()[len(self.of.split()) :]])

    def hear(self, phrase: Phrase, text: str, over: bool, now: float) -> list[create.Command]:
        scout = self.scout
        scout.main, scout.about = phrase.main, phrase.about
        asked = scout.hear(text, over, now)
        if not text or not (asked or over):
            return []
        if asked and asked[-1].as_dict().get("hum"):  # the tune begins now: no time to look again
            phrase.did += len(asked)
            return asked
        if self.of != text:
            self.of, self.text = text, self.sharp.read(np.concatenate(self.tape))
        return phrase.hear(self.text, over, now, scout.since)


class Ears:
    """`heard(event)` gets {"event": "speech", "text", "final", "command"?, "early"?}."""

    def __init__(self, heard: Callable[[dict[str, Any]], None], *, fake: bool = False) -> None:
        self._heard = heard
        self._fake = fake
        self._lock = threading.Lock()
        self._engine: Any = None
        self._able: tuple[bool, str] | None = None
        self.on = False
        self.deaf = False  # a tune is being hummed: words are ignored
        self.phrase = Phrase()
        self._fired = 0.0  # when a command was acted on early: its phrase's end is skipped
        self._said = ""
        self.live = False  # the page sends sound, and the live recogniser hears it
        self.fetch = hearing.Fetch()
        self._sound: queue.Queue[Any] = queue.Queue(maxsize=100)  # ten seconds: more is dropped
        self._thread: threading.Thread | None = None
        self._hearing: hearing.Hearing | None = None
        self._raw: queue.Queue[Any] = queue.Queue(maxsize=100)  # as it came: (when, sound)
        self._twice: Twice | None = None
        self.quiet = False  # what plays is taken out here: the page leaves the sound as it is
        # the microphone plays as well (through.py): taking out what plays would take the voice
        self.aside = False

    # ── can it listen here ────────────────────────────────────────────────

    def able(self) -> tuple[bool, str]:
        if self.can_live():
            return True, ""
        if self._able is None:
            self._able = self._check()
        return self._able

    def _check(self) -> tuple[bool, str]:
        if self._fake:
            return False, "The simulator doesn't listen. Type what to make"
        if sys.platform != "win32":
            if hearing.able():
                return False, "Get live voice to talk (in Settings), or type what to make"
            return False, "Speech isn't in this build. Type what to make"
        try:
            self._recogniser()
        except Exception as e:
            log.info("speech: %s", e)
            return False, "Windows speech recognition isn't here. Type what to make"
        return True, ""

    def can_live(self) -> bool:
        return hearing.here() and hearing.able()

    def _recogniser(self) -> Any:
        found: list[Any] = list(_speech().SpeechRecognitionEngine.InstalledRecognizers())
        english = [r for r in found if str(r.Culture.Name).startswith("en")]
        if not (english or found):
            raise RuntimeError("no recogniser is installed")
        return (english or found)[0]

    def state(self) -> dict[str, Any]:
        ok, why = self.able()
        coming = self.fetch.busy
        live = self.live if self.on else self.can_live()
        by = "FruityLang's own ears, on this computer" if live else "Windows speech recognition"
        return {
            "able": ok or coming, "on": self.on, "deaf": self.deaf, "live": live,
            "why": why or self.fetch.why, "bad": self.fetch.why, "by": by if ok else "",
            "here": hearing.here(),
            "offer": sum(m[3] for m in hearing.missing()) if self.offer() else 0,
            "sharp": hearing.sharp_here(), "quiet": self.quiet,
            "fetching": round(self.fetch.part, 3) if coming else None,
        }  # fmt: skip

    # ── listening ─────────────────────────────────────────────────────────

    def _coming(self, _part: float) -> None:
        self._heard({"event": "ears", "state": self.state()})

    def _came(self, ok: bool) -> None:
        """The model is here: the page hears about it, and starts again with it if it listens."""
        self._heard({"event": "ears", "state": self.state(), "came": ok})

    def offer(self) -> bool:
        """Could a model of the live recogniser be fetched here, and isn't it yet?"""
        return bool(not self._fake and hearing.missing() and hearing.able())

    def get(self) -> dict[str, Any]:
        """Fetch the live recogniser's model, once, in the background."""
        if self.offer():
            self.fetch.start(self._came, self._coming)
        return self.state()

    def _start_live(self) -> None:
        with self._lock:
            if self.live and self._thread is not None:
                self.deaf = False
                return
            self.on = self.live = True
            self.deaf = False
            for q in (self._sound, self._raw):
                while not q.empty():
                    q.get_nowait()
            self.quiet = not self._fake and quiet.able()
            self._thread = threading.Thread(target=self._listen, name="fruity-ears", daemon=True)
            self._thread.start()
            if self.quiet:
                threading.Thread(target=self._clean, args=(self._thread,), name="fruity-quiet",
                                 daemon=True).start()  # fmt: skip
            if not self._fake and hearing.sharp_here():
                threading.Thread(target=self._sharpen, args=(self._thread,), name="fruity-sharp",
                                 daemon=True).start()  # fmt: skip

    def _sharpen(self, me: threading.Thread) -> None:
        """The better model takes a second or two to be read: the quick one listens meanwhile."""
        try:
            twice = Twice(hearing.Sharp())
        except Exception as e:
            log.warning("the second look didn't start: %s", e)
            return
        if self._thread is me:
            self._twice = twice

    def _clean(self, me: threading.Thread) -> None:
        """Takes what plays out of the microphone, on time, whatever the recogniser is busy with."""
        room: quiet.Quiet | None = None
        able = True
        try:
            while self._thread is me:
                if self.aside and room:
                    room.close()
                    room = None
                elif able and room is None and not self.aside:
                    try:
                        room = quiet.Quiet()
                    except Exception as e:
                        log.warning("what plays can't be heard: %s", e)
                        able = False
                try:
                    when, sound = self._raw.get(timeout=0.25)
                except queue.Empty:
                    if room:
                        room.keep(time.monotonic())
                    continue
                if room:
                    try:
                        sound = room.hear(sound, when)
                    except Exception:
                        log.exception("taking the music out")
                        room.close()
                        room, able = None, False
                if len(sound):
                    self._pass(sound)
        finally:
            if room:
                room.close()

    def _listen(self) -> None:
        """The live recogniser's thread: sound in, commands out."""
        me = threading.current_thread()
        try:
            hears = self._hearing or hearing.Hearing()
            hears.fresh()
            self._hearing = hears
        except Exception as e:
            log.warning("live speech didn't start: %s", e)
            with self._lock:
                self.on = self.live = False
                self._thread = None
            self._heard({"event": "ears", "state": self.state()})
            return
        phrase, was_deaf = self.phrase, False
        phrase.reset()
        while self.on and self.live and self._thread is me:
            try:
                sound = self._sound.get(timeout=0.5)
            except queue.Empty:
                continue
            if self.deaf:
                was_deaf = True
                continue
            twice = self._twice
            if was_deaf:  # what was hummed is no beginning of a sentence
                hears.fresh()
                phrase.reset()
                if twice:
                    twice.reset()
                was_deaf = False
            try:
                text, over = hears.feed(sound)
                if twice:
                    twice.add(sound)
                self.heard_live(phrase, text, over, time.monotonic(), twice)
            except Exception as e:
                log.warning("speech: %s", e)
                hears.fresh()
                phrase.reset()
                if twice:
                    twice.reset()

    def sound(self, pcm: str) -> None:
        """A tenth of a second from the page's microphone: base64 of 16-bit at 16 kHz."""
        if not (self.on and self.live) or len(pcm) > 90_000:
            return
        raw = base64.b64decode(pcm, validate=True)
        data = np.frombuffer(raw[: len(raw) // 2 * 2], dtype="<i2").astype(np.float32) / 32768
        if self.quiet:
            with contextlib.suppress(queue.Full):
                self._raw.put_nowait((time.monotonic(), data))
        else:
            self._pass(data)

    def _pass(self, sound: Any) -> None:
        try:
            self._sound.put_nowait(sound)
        except queue.Full:
            log.info("speech: the recogniser can't keep up")

    def heard_live(
        self, phrase: Phrase, text: str, over: bool, now: float, twice: Twice | None = None
    ) -> int:
        """The words so far: tell the page, and what they ask for. How many commands there were."""
        before = twice.scout.text if twice else phrase.text
        asked = twice.hear(phrase, text, over, now) if twice else phrase.hear(text, over, now)
        said = " ".join(create.words(twice.shown(text) if twice else text))
        # one stray syllable is more often the room than a word
        fresh = text != before and (" " in said or create.parse(said).do != "none")
        if fresh:
            self._heard({"event": "speech", "text": said, "final": False, "live": True})
        for cmd in asked:
            out = cmd.as_dict()
            if out.get("hum"):
                self.deaf = True  # until the page says the tune is over
            self._heard({"event": "speech", "text": cmd.text, "final": True, "live": True,
                         "early": not over, "command": out})  # fmt: skip
        if over:
            if " " in said and not phrase.did:
                self._heard({"event": "speech", "text": said, "final": True, "live": True,
                             "command": None})  # fmt: skip
            phrase.reset()
            if twice:
                twice.reset()
        return len(asked)

    def start(self) -> dict[str, Any]:
        if self.can_live():
            if self._engine is not None:
                self.stop()
            self._start_live()
            return self.state()
        ok, why = self.able()
        if not ok:
            if self.fetch.busy:
                return self.state()  # it listens as soon as the model is here
            raise ValueError(why)
        with self._lock:
            if self._engine is None:
                try:
                    self._engine = self._open()
                except Exception as e:
                    log.warning("speech didn't start: %s", e)
                    raise ValueError(
                        "Windows couldn't start listening. Is a microphone plugged in, and "
                        "allowed in Windows' privacy settings?"
                    ) from None
            self.on, self.deaf = True, False
        return self.state()

    def screen(self, main: bool) -> dict[str, Any]:
        """Which screen of Create is open: the main playlist's, or the loop's."""
        self.phrase.main = main
        return self.state()

    def stop(self) -> dict[str, Any]:
        with self._lock:
            engine, self._engine = self._engine, None
            self.on = self.live = self.quiet = False
            self._thread = self._twice = None
        if engine is not None:
            try:
                engine.RecognizeAsyncCancel()
                engine.SetInputToNull()
                engine.Dispose()
            except Exception as e:  # it is going anyway
                log.info("speech stop: %s", e)
        return self.state()

    def hum(self, on: bool) -> dict[str, Any]:
        """A tune is being hummed (on): words are ignored until it's over."""
        self.deaf = on
        if not on:
            self._fired = 0.0
        return self.state()

    def _open(self) -> Any:
        engine = self.build()
        engine.SetInputToDefaultAudioDevice()
        engine.RecognizeAsync(_speech().RecognizeMode.Multiple)
        return engine

    def build(self) -> Any:
        """The recogniser with its grammars, not yet listening to anything."""
        sr = _speech()
        Choices, GrammarBuilder = sr.Choices, sr.GrammarBuilder
        info = self._recogniser()
        engine: Any = sr.SpeechRecognitionEngine(info)
        culture = info.Culture
        bits = grammar_phrases()

        def one_of(words: list[str]) -> Any:
            g = GrammarBuilder(Choices(list(words)))
            g.Culture = culture
            return g

        def maybe(into: Any, words: list[str], most: int = 1) -> None:
            into.Append(one_of(words), 0, most)

        def article() -> list[str]:
            return ["a", "an", "some", "the"]

        add = GrammarBuilder()
        add.Culture = culture
        maybe(add, bits["lead"])
        maybe(add, bits["hints"], 2)
        add.Append(one_of(bits["parts"]))
        maybe(add, bits["after"])
        change = GrammarBuilder()
        change.Culture = culture
        change.Append(one_of(["remove", "delete", "drop", "mute", "louder", "quieter", "more",
                              "less", "redo", "turn up", "turn down"]))  # fmt: skip
        maybe(change, article())
        change.Append(one_of(bits["parts"]))
        tempo = GrammarBuilder()
        tempo.Culture = culture
        tempo.Append(one_of(["tempo", "set the tempo to", "bpm"]))
        tempo.Append(one_of(bits["tempo"]))
        every = GrammarBuilder(Choices([add, change, tempo, one_of(bits["words"])]))
        every.Culture = culture
        commands = sr.Grammar(every)
        commands.Name, commands.Priority, commands.Weight = "commands", 10, 1.0
        free = sr.DictationGrammar()
        free.Name, free.Priority, free.Weight = "free", 0, 0.4
        engine.LoadGrammar(commands)
        engine.LoadGrammar(free)
        engine.SpeechHypothesized += self._hypothesized
        engine.SpeechRecognized += self._recognized
        engine.SpeechRecognitionRejected += self._rejected
        return engine

    # ── what was heard (on the recogniser's own thread) ───────────────────

    def _hypothesized(self, _sender: Any, e: Any) -> None:
        try:
            self.heard_now(str(e.Result.Text), float(e.Result.Confidence), final=False)
        except Exception as ex:
            log.info("speech: %s", ex)

    def _recognized(self, _sender: Any, e: Any) -> None:
        try:
            r = e.Result
            self.heard_now(
                str(r.Text), float(r.Confidence), final=True, grammar=str(r.Grammar.Name)
            )
        except Exception as ex:
            log.info("speech: %s", ex)

    def _rejected(self, _sender: Any, _e: Any) -> None:
        if self._fired:
            self._fired = 0.0
            return
        if self.on and not self.deaf:
            self._heard({"event": "speech", "text": "", "final": True, "command": None})

    def heard_now(
        self, text: str, sure: float, *, final: bool, grammar: str = "commands"
    ) -> dict[str, Any] | None:
        """One thing heard: what the page is told, if anything (and the tests' way in)."""
        if not self.on or self.deaf or not text.strip():
            return None
        if not final:
            cmd = create.parse(text)
            early = cmd.do == "add" and cmd.lead_in and not self._fired and sure >= 0.3
            if early:
                self._fired = time.monotonic()
                out = {"event": "speech", "text": text, "final": True, "early": True,
                       "command": cmd.as_dict()}  # fmt: skip
            elif text != self._said:
                out = {"event": "speech", "text": text, "final": False}
            else:
                return None
            self._said = text
            self._heard(out)
            return out
        self._said = ""
        if self._fired:  # the end of a phrase already acted on
            self._fired = 0.0
            return None
        cmd = next(iter(meaning.understand(text, spoken=True)), create.Command("none", text=text))
        known = sure >= SURE.get(grammar, 0.6) and cmd.do != "none"
        out = {"event": "speech", "text": text, "final": True,
               "command": cmd.as_dict() if known else None}  # fmt: skip
        self._heard(out)
        return out
