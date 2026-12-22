# The rules between FruityLang and FL Studio

How the two programs talk, who decides what, and in which order. The code follows this page:
[`bridge/rules.py`](../core/fruitylang/bridge/rules.py) is the table everything goes by, and
[`tests/test_fl_rules.py`](../core/tests/test_fl_rules.py) fails when a rule is broken.

## What things cost

Everything below follows from these. Measured on the dev machine (Windows 10, FL Studio 21.2).

| What | Takes |
|---|---|
| One question to FL and its answer, through the app's own web address | 6 ms, 19 ms at worst |
| Going through every program on the computer to see if FL runs | 12 ms |
| Reading the title of FL's window | 2 ms |
| Writing a pattern's steps into FL, whichever pattern it shows | about 20 ms |
| All 597 knobs of a Sytrus | 0.14 s |
| FL opening a project file | about 2 s, and FL stands still |
| FL saving a project | 0.1 s and up, more with heavy plugins |

FL does one thing at a time, on the thread that also draws its windows. So a message costs little,
many messages cost a lot, and a file costs most.

## Who decides

| What | Decided by | The other one |
|---|---|---|
| Notes, patterns, clips, arrangement, sounds, effects | FruityLang's song | FL is told live what it can be, and gets the rest in a project file; what's changed by hand in FL is read back from the file FL saves |
| Levels, pan, mute, names, colours, tempo, plugin knobs | Whoever touched it last | Follows at once |
| Where the music is, while FL plays | FL | FruityLang shows FL's place |
| Where the music is, while FruityLang plays | FruityLang | FL is stopped, and stays quiet |
| Where the next play starts | Whoever moved its playhead last | The other playhead goes there too |
| What's selected, which windows are open | Each for itself | Isn't told |
| The user's own project files | The user | Never written to. FruityLang only writes new files, in its own folder |

## The rules

**1. One road.** Everything goes through `Engine`: `raw` for one thing, `many` for several, `latest`
for a value that moves. Nothing else talks to FL, and every op has a row in `rules.py`.

**2. Who is waited for goes first.** Four lanes: *sound* (keys, play, stop), *hands* (faders, knobs,
names), *page* (what a screen shows), *watch* (looking for changes, saving). The lowest lane goes
first. Keys, play and stop don't queue at all. Whoever has waited 0.8 s goes before everyone, so no
lane is shut out.

**3. Together what belongs together.** More than one change is one message (`many`, up to 64). One that
fails doesn't stop the others. FL's place and its levels also come in one answer.

**4. Of a value that moves, only the newest.** A knob being turned sends at most 60 messages a second.
A newer value takes the place of the one that waits; it never queues up. What waits is sent before a
save or an undo.

**5. FL says when something changed.** FL's script counts changes (`rev`) and says so within 50 ms.
The app then looks once, and FL answers with everything, or in a few words when nothing changed. FL
doesn't announce every kind of change, so the app also looks once a second when it's calm (every
0.4 s when there's something to save) and reads everything every 3 s.

**6. Don't ask for what's known.** An answer that came in the last second proves FL is there, so there's
no separate ping. FL's process is found once and then only checked. Its project's name is read from
its window, without asking FL.

**7. Told live first, a file last.** ([`hand.py`](../core/fruitylang/studio/hand.py)) What FL's scripts
can set goes to FL at once, on a thread of its own, so the page never waits: steps, levels, mutes, names,
colours, tempo, knobs, how much of an effect is mixed in and whether it's on. Steps take about 20 ms, a file
2 s. Each write is read back. When everything that changed was told, the two are in step and no file is made.
A file is for what FL's scripts can't do: another sound or effect, notes in the piano roll, clips,
automation. Those wait until FL needs them: play is pressed there, the user goes over to FL's window, or
presses the sync button. Several changes in quick succession are one file. What FL only has in memory
counts for as long as it has the project open; the next file always holds all of it.

**7a. Ours coming back isn't theirs.** What was sent is remembered, so FL saving it isn't mistaken for
something the user did in FL, even when the song has moved on since.

**7b. FL's script must live.** It never asks one of FL's own plugins what a knob says: for some knobs of
Sytrus that ends the script, and FL can't even be closed then. FruityLang knows those texts itself.

**8. Everything happens here first.** Every plugin is drawn here, FL's own too; a knob is heard here first
and turned in FL a moment later, or once FL opens the song (`natives.py`). FL plays only what it alone can:
songs that began as an FL project, clips only FL has, a channel only FL has, sounds being tried in FL, and
recordings (it keeps time), or everything when that's chosen in Settings. FL's synths play here as the
nearest sound of The LangLibrary. An FL effect without a counterpart is left out here, and the app says so.

**8b. Nothing here, nothing there.** Play with an empty playlist starts nothing, and stops FL if it plays.
FL never plays a version of the playlist other than the one here: it gets the song first, or it isn't
played there.

**8c. No tails.** Our echoes and reverbs are cut in 12 ms when FL takes over. When we take over, FL is
stopped twice and gets up to 0.4 s to fall silent before our first note.

**8a. One of the two plays, never both** ([`turns.py`](../core/fruitylang/studio/turns.py)). Whoever was
told to play last has the turn. Play here stops FL before the first note. Play in FL stops FruityLang,
which follows FL from there when FL has this song. If the song here is newer, FL gets it first and starts
from the same bar. What FL says is asked once more before anything is stopped: it may be a moment old.

**9. The page never waits.** It shows a change at once and FL follows. The playhead moves by itself between
FL's answers.

**10. A write is never sent twice.** FL may have done it already. A question may be asked once more. What
FL didn't get in time is taken back, so it isn't done late. After "bye" the app says nothing for 5 s.

**11. Leave the user's hands alone.** While a mouse button is held, or a plugin window is being used,
nothing is saved and nothing is brought to the front.

**12. An older script still works.** The app updates before FL restarts. What's new in the script is
asked for, and without it the app does it the old way.

## What it brought

The same song and the same simulated FL, version 0.9.8 against 0.10.0:

| | 0.9.8 | 0.10.0 |
|---|---|---|
| Messages a second, nothing going on | 8.2 | 2.0 |
| Messages a second, playing with meters | 43.6 | 25.2 |
| Ten faders at once | 10 messages | 1 message |
| A key while the road is busy: usual, worst | 12.8 ms, 58.6 ms | 0.4 ms, 8.9 ms |

`GET /api/v1/fl/traffic` shows the last minute on the computer it runs on: messages a second, how long
FL took for each kind, how long the slowest waited, and how many knob values never had to be sent.

## Adding something

1. Can the app do it without FL? Then do that.
2. Is it in FL's scripting? Add the op to the script, a row in `rules.py`, and what an older script
   does instead.
3. Otherwise it goes in the project file. Say in the pull request what makes FL open it.
4. A handler in FL's script does its work within 10 ms. Longer lists are asked for in parts.
