# Changelog

## [Unreleased]

### 0.43.0 · Pitch, and hearing yourself through the mixer (2 January 2027)

- **A new plugin: Pitch.** It puts a recorded voice on the right notes, in the key of your song: so gently that nobody notices, or snapped hard
  so that everybody does. You choose the key, the scale or the very notes, how fast it pulls and how much of the singer stays.
- **It does more than correct.** Shift a voice up or down, make it deeper or brighter without changing the notes, sing harmonies with yourself
  that follow the scale, double it, add vibrato, or turn it into a robot, a whisper, steps or a tape stop.
- **37 presets** in Pitch, from a light touch to a hard snap, harmonies and choirs, robots, and a guitar an octave down. That makes 42 plugins and
  1,461 presets in FruityLang. Another preset never changes the key and the notes you chose.
- **Hear yourself while you add effects.** Right-click a track in the mixer and choose **Hear my microphone here**. You hear yourself through that
  track, and every effect you put on it is heard at once. The track shows a light while it is on; click that for the microphone, the
  level and the delay, about 20 thousandths of a second with Pitch on the PC it was made on. Wear headphones: through speakers a microphone howls.
  FruityLang switches it off when it does, and also when the sound moves to other speakers.
- **The microphone is never on by itself.** It is off when FruityLang starts and when you open another song, it is not saved in the song, and
  it is never in an export. What you record stays dry, so you can change your mind about the effects later.
- **Say it in Create.** “Tune my voice”, “make my voice deeper”, “make me sound like a robot”, “add a harmony to my voice”, “sing it an octave down”,
  “take Pitch off my voice”. Pitch goes first on your recording's mixer track, set to the song's key. If you haven't recorded anything yet, it says so
  and offers to. “Let me hear myself” and “monitor my voice on track 3” open the microphone, “stop hearing myself” closes it.
- **Ask about it.** Create and its talking guide know the answers to “how do I correct my singing?”, “which key do I choose?”, “why does it howl?” and
  “why do I hear myself late?”, and when it is better not to correct at all.
- **Good to know:** Pitch corrects one voice at a time. Chords and whole mixes can be shifted, with the source set to Anything, but not corrected.
  Its sound was measured with made-up voices, and the microphone was tested without a real one: tell us how yours does.

### 0.42.0 · Make: answer a few questions, have a song (31 December 2026)

- **A new tab: Make.** An orange with a face asks what you want to make: a song, a beat, a dance track, something calm, film music, or a surprise.
  Pick a style, or say it your way, such as “a dark trap beat with bells, in D minor”.
- **Then it goes with you.** The question moves into a pill at the top and takes you from tab to tab: drums in the channel rack,
  chords, bass and tunes in the piano roll, your voice in Create, the whole song on the playlist, and the mix in the mixer.
- **For every part you choose:** let FruityLang make one up that fits what is there, and ask for another until you like it, or tap,
  play, hum or sing it yourself. Everything is an ordinary part of your song, so you can change it by hand at any moment.
- **The orange reacts.** It has a face for every answer, thinks while something is made, listens while you play, and nods along with the beat.
- **Leave whenever you like.** Close the pill and carry on alone. The Make tab remembers where you were. It is key 0, and on the start screen too.
- **Create hears you over the music.** What FruityLang and FL Studio play is taken out of the microphone before your words are read, so you can
  talk while the loop goes round, also through speakers. In our tests, with computer voices and music twice as loud as the voice, it got
  21 of 26 orders right instead of 5. (Windows 10 from version 2004 on. On a Mac the system's own echo cancelling does this.)
- **Create understands your words better.** A second, larger speech model looks at each phrase again before anything happens: 49 of 50
  test orders right instead of 38. It runs on your computer. Settings, or Create itself, offers it as **Get better ears**: a download of about 100 MB, once.
- **Fixed:** on a busy computer the very first play could give up too early and say that another program had taken the speakers.

### 0.41.1 · Shift does more on your controller (30 December 2026)

- **Press Shift twice on a DDJ-200** and the pads of that deck go on to what is next: cues, loops, jumps, stems, effects, shots, and
  round again. Each deck has its own. It also works on the DDJ-400, the DDJ-FLX2, layouts you made yourself, and Shift on the screen.
- **Shift with Sync matches the keys** of the two songs: that deck moves by as few semitones as it takes, and its tempo stays as it is.
  Do it again for the song's own key. If the other deck has a new song by then, it is matched to that one instead.
- **Fixed:** an effect or a roll held on a pad could go on for ever when the pads or Shift changed under your finger.

### 0.41.0 · Starts in a moment, and rests when you do (30 December 2026)

- **Starts much faster on Windows.** FruityLang used to be one large file that unpacked itself every time anything started: the window,
  each helper, each time Claude connected. Now the program is small and its parts lie unpacked in a folder beside it. On our test PC
  it answers in about half a second instead of five to ten, so Claude no longer gives up waiting for it. You download one file as before, and
  copies from before this version update from inside the app as always. That one update takes a little longer.
- **Lighter while a song plays.** Marking the beat made the whole page be worked out again for every picture. Now only the orange peel is.
- **It rests.** When nothing plays, the sound engine stops working, and after a minute it lets go of the speakers. It is back the moment you
  play something. A made song also takes less of the processor, because the cores no longer wait for each other when one is enough.
- **The start screen** stops painting the whole window once it has settled.
- **The page opens faster:** 118 files became three, and the window keeps them until they change.
- **Your sounds are listed at once.** FruityLang remembers what it found the last time, shows that, and looks for new files behind it. Settings open faster too.
- **MIDI keyboards** are listened to instead of being asked 160 times a second.
- **You can stop an export.** Press Stop while it runs, and nothing half finished is left in Exports.
- **The last edit is safe.** Closing the window straight after a change waits until the change is saved.
- **A file that isn't a song says so.** A wrong .flang file used to open as an empty song.
- **Caches have a limit.** What the window keeps to be faster is thrown away when it grows past 150 MB, and what helpers leave behind is swept up.
- **Fixed:** a few odd requests to the API were answered with a crash instead of a sentence.

### 0.40.0 · Create understands how you talk, hears your clips and reads your mixer (29 December 2026)

- **Say it in your own words.** Create has a small language model of its own now, made for FruityLang and trained from nothing on
  FruityLang's own phrase book. It is about 2 MB, runs on your computer in a few hundredths of a second, needs no internet and sends nothing anywhere.
  “I can barely hear the bass” makes the bass louder.
- **When it isn't sure, it asks.** It shows what you could have meant, and does nothing until you choose. Talk that isn't about the
  music is left alone. It is small and doesn't get everything: plain orders are safest, roundabout ones can be misread. It shows what
  it took your words as, with Not that and Undo beside it.
- **It learns how you talk.** Pick what you meant once and those words work from then on. It also notices what you often do after
  something and offers it, and how much louder or darker you like things. All of it stays on your computer. Settings lists it, and
  you can forget one thing or all of it.
- **Sounds made from your words.** “Make me a dark rough bass like a chainsaw” makes a new sound on FruityLang's own plugins: it tries
  dozens of settings, listens to each, and keeps the one that fits best, in a few seconds. Then ask for More, Another, or Keep it. Kept sounds
  have a name, work by voice, and stand under Yours in the plugin's presets.
- **Ask about any clip.** “What chords does the piano play”, “what key is this clip in”, “is the drum clip in time”, “analyze the main
  playlist”. It reads the notes of MIDI clips, and listens to recordings for their key, tempo, chords, loudness, noise and clipping.
  In a clip's right-click menu it is What's in it.
- **New parts follow your recordings.** Ask for a bass over an audio clip on the main playlist, and it plays the chords heard in that clip.
- **Read the mix.** It listens to every mixer track by itself and tells you what is too loud or too quiet, which sound covers which and at what height,
  whether it's muddy or harsh, and what the master does. Many answers come with a button that puts it right, and one Undo takes
  it back. Ask “what's wrong with my mix” or press Read the mix in the Mixer.
- **Fixed:** “pan the lead right” could be taken for “play it right”, and “pump the bass with the kick” pumped the kick as well. The
  list of how each sound sounds was missing from the installed app, so “a darker bass” went by names alone there.

### 0.39.0 · Closed means closed, and Claude finds FruityLang (29 December 2026)

- **Closing FruityLang ends all of it.** Until now only the window went, and the engine behind it stayed, so a song could go on
  playing and the computer kept working for it. Now the sound stops the moment the window closes, and the engine, exports, stem
  splitting, listening and mixing end with it. This also holds when the window crashes or is ended from the Task Manager. An export
  that isn't done when you close is stopped too.
- **Stopping a job really stops it.** In the installed app, cancelling a stem split or a request to Claude ended only its outer half,
  and the half that does the work could go on.
- **Claude Code is connected for you.** FruityLang looks for Claude Code on your computer and connects to it, in the installer and at
  the first start. Then ask Claude for a beat in any Claude Code session, and it works on the song you have open. Settings shows
  whether they are connected, with Connect and Disconnect.
- **If it can't connect them by itself,** press Copy a prompt for Claude and paste it into Claude. Claude then does it for you.
- **FruityLang opened by Claude with no window** closes by itself after ten minutes in which nobody asks it for anything.
- **On Windows and on the Mac**, all of this.
- **Fixed:** Mix/DJ couldn't put the song you're making on a deck when one of its sounds rings out longer than the others.

### 0.38.0 · FruityLang for the Mac (27 December 2026)

- **FruityLang runs on MacBooks.** Two downloads on the website: one for Macs with an M chip, one for Intel Macs, both for macOS 14
  or newer. Drag it to Applications and open it. It updates itself from Settings, as on Windows.
- **Made for the Mac, not wrapped.** The sound engine is compiled for each chip and plays through Core Audio. On an M chip its helper
  threads work to the same deadline as the speakers. MIDI keyboards and controllers are straight on Core MIDI. The app opens without
  unpacking itself first.
- **Cmd does what Ctrl does on a PC**, in every shortcut, click and drag, and the help says so.
- **The same songs.** The .flang files, plugins, genres, templates, Mix/DJ, the analyzer, the song screen and Create are the same
  program on both.
- **Not on the Mac yet:** plugins of other makers, FL Studio projects and the live link to FL Studio. Turning another app down while Passthrough plays it
  isn't possible either: a Mac mutes that app instead.
- **Smoother plugin pictures, also on Windows.** The Plugins tab draws them beside everything else, so it no longer holds its breath the
  first time you open it.
- **The app isn't signed by Apple yet,** so a Mac stops it the first time. System Settings, Privacy & Security, Open Anyway lets it in.

### 0.37.0 · A new song at every press, and the Temps tab (27 December 2026)

- **Press a genre and get a new song, another one every time.** It takes the groove from one of FruityLang's written songs and gives
  it other chords, another tune, another arpeggio, another layout and a name of its own. The strong notes land in the chords, and the
  bass follows them.
- **Sounds picked by hand.** Every genre has a shelf for its bass, chords, lead, pad, arpeggio and second voice: 910 picks from
  FruityLang's own plugins. Each was played in its genre and measured, so it sits at the right level in the mix. Two songs in a row
  hardly ever share a sound. The written songs are still there under each genre, to hear first and start from.
- **Adding a genre to your song** brings new parts each time too, in your key and over your chords.
- **Temps, a new tab in the side panel.** 35 templates to start from: songs, recording, recording sessions, ideas, covers and
  finishing. Each is drawn as the playlist it makes. Press one to see its tracks and sections, choose whose sounds it gets, and
  whether it comes empty or with music in it.
- **Everything is connected already.** Every instrument has its channel, pattern and mixer track with effects. Every microphone track
  has its own chain, so a take on Lead vocal goes to the lead vocal's effects by itself, and the same goes for doubles, harmonies,
  ad-libs, guitars and a whole drum kit.
- **First steps.** An open template lists what to do first. Press a step and you are there; it ticks itself off when it's done.
- **Write it once.** Play or hum into a template's empty pattern and it sounds in every section where that part belongs.
- **Your own templates.** Keep any song as a template under Yours, with or without its notes. Recordings stay out of it.
- **Fixed:** a MIDI file matched to a video could sit some bars off when the song says the same thing twice. That happens less now.

### 0.36.0 · The audio analyzer (27 December 2026)

- **Watch the notes appear while a song plays.** The song screen has a new first tab, Live. Play the video and its notes, chords
  and drums are written beside it as they sound, with the key and tempo. It is FruityLang's own listener and it runs on your computer.
- **The studio ear.** A one-time download of 28 MB (press Get the studio ear) adds a much bigger listener. It goes over what was
  heard and puts the quick notes right. On our own test songs, where every note is known, it was right far more often than the
  quick one. It is a lot of work for the computer: a fast one keeps up while the song plays, a slower one goes on when you pause.
- **Put on the Playlist.** What was heard, or only the last bars, goes onto free tracks: drums, bass, chords and melody, cleaned up,
  in time and in the key you picked. It stays a sketch by ear, so have a listen.
- **Humming uses it too.** Your tune is there at once, as before. With the studio ear it is then listened to again, and notes that
  were wrong are put right, unless you already changed them.
- **The analyzer button** is new on the Playlist, beside the scissors. It opens windows that show what plays in eight ways: notes,
  spectrum, spectrogram, hills, oscilloscope, stereo, loudness (LUFS and true peak) and tones. Open as many as you like, move and
  resize them, freeze them, and right-click the button for ready sets such as Mix check. They come back the way you left them.
- **Fixed:** looking up MIDI could show an error and no results when BitMidi's answer had a stray line in it.

### 0.35.0 · A big video, MIDI that is right, and a smoother app (27 December 2026)

- **The song screen has a big video**, like YouTube, with the name, key and tempo under it. Chords, lyrics, MIDI and key are
  beside it.
- **Only MIDI that matches the recording.** Anyone can call a file anything, so FruityLang now listens along while the video plays
  and compares the files with what it hears. The one that is the same music is shown, lined up with the video. When none is, none
  is shown. It no longer writes parts of its own there. Only which notes sounded is worked out, on your computer; the sound itself
  is never kept.
- **Any key, now and later.** Pick a key on the wheel or step it up and down, and every note moves by the same step, so it stays
  the same tune. Change it again any time with the key button at the top. A song belongs to its writers in every key.
- **No Claude needed.** Key and tempo are heard from the video, chords come from the matching MIDI file. Asking Claude is still
  there, as a small extra.
- **Your own song library.** Files that matched, with their key, tempo and chords, are kept on your computer, so a song is only
  checked once. Files come from your folders, from BitMidi and now from the Mutopia Project's free scores.
- **Audio output and input in Settings.** Choose where FruityLang plays and which microphone it uses. It switches while it plays.
- **Hums: hear it again and change its sound.** After you hum, a bar lets you hear the notes alone or with the song, step through
  sounds, pick any instrument or plugin, or switch to your own voice. Right-click a hum later for the same.
- **The ? button opens a window** with a short summary of FruityLang and every shortcut, with a search.
- **Smooth updates and menus.** The download bar glides instead of jumping. Settings opens at once, menus close softly, and
  changing views and the side panel draw much less at a time.
- **Fixed:** matching a song did nothing when its video was paused.

### 0.34.0 · Lengths and scrolling in the piano roll (27 December 2026)

- **Set the pattern's length in the piano roll.** Minus and plus for a bar at a time, or click the number for 1 to 64 bars. The sound
  you have open gets empty bars to write in, and the other sounds repeat. Switch New bars to Repeat if you want yours repeated too.
- **A length for every sound.** Next to it is the length of the open sound by itself, from one beat to 64 bars. Shorter than the
  pattern, it repeats until the pattern ends, so a three beat bass can run under a four bar melody. Longer, and the pattern grows
  with it. You can also pull the handle at the end of the ruler, or right-click a channel in the rack and choose Length.
- **Repeats stay alike.** They show fainter, in the piano roll and in the channel rack. Write, move or delete a note in any of them
  and it happens in all.
- **The piano roll scrolls sideways.** Swipe sideways on a touchpad, hold Shift and scroll, scroll over the ruler, hold the mouse
  wheel down and drag, or use the new scroll bar under the notes. Home goes to the beginning, End to the end.
- **The view stays where you put it.** While a pattern played, the piano roll went back to the play line four seconds after you
  scrolled. Now it stays until you press Play again. Zooming out always gets the whole pattern in view.
- **Clips grow with their pattern** on the playlist when they were just as long and the track is free there.

### 0.33.0 · A whole orchestra, and four new instruments (26 December 2026)

**Four new instruments and a subwoofer shelf, 205 new presets.** Nothing is sampled: every string, horn and drum is worked out
while you play, so it follows how hard, how long and how high.

- **Night Freight:** rolling sub basses for melodic techno. Hold one key and the line rolls by itself around the kick, in 13
  patterns, with the lowest octave always clean and in the middle. Basses that breathe, plain subs and warehouse rumbles too.
- **Jawbreaker:** dubstep basses with a mouth. Twelve kinds of growl that open, chew and bite, wobbles that change their rhythm
  like a sentence, screaming leads, stabs, subs and two drum kits.
- **Orchard:** an orchestra. Strings, brass, woodwinds, harp, timpani and bells, in sections and alone: long, short, plucked,
  trembling, swelling, struck. Turn up Players for a bigger section and Hall for a bigger room.
- **Third Act:** the sound of the big screen. Braams, impacts, war drums, ticking clocks, climbs of two, four and eight bars that
  stop dead on the drop, a sweep that never arrives, and three trailer kits.
- **Sub Bass** has a new shelf, Rumbles: twelve deep ones made to move a subwoofer.
- **Create knows them.** "Add a braam", "give me war drums", "add an orchestra", "a rolling sub bass", "a growl bass", "pizzicato
  strings", "a clarinet melody".

That makes 41 plugins and 1,424 presets.

**Fixed: the five biggest bugs of the last audit**

- **Create on the main playlist does what you said.** "Mute everything but the bass", "every second kick", "too much bass", "louder
  than the snare", "copy the first bar to the second", "drop the drums for four bars", "no swing", "up two semitones", "play the
  chords as an arpeggio", "make the bass follow the kick" and "back to how it was" now do just that. Before, some did nothing
  and some did something else.
- **Stems add up to the song.** Every part now leaves without what is on the master track and at one shared level, so together
  they are the mix. The master's effects are only in the finished song.
- **Exports ring out.** A file no longer stops three seconds after the last bar: it goes on until the echo and the reverb are gone,
  up to fifteen seconds.
- **Techno and Dubstep go quiet when you stop.** Two effects in them could repeat for ever.
- **The sustain pedal counts.** MIDI files you bring in and what you record keep the notes for as long as the pedal was down, drums
  between the steps stay where they were, and you are told when pitch bends were left out.
- All 26 genre songs with those effects were mixed again.

### 0.32.0 · A new song screen, and a play line in the piano roll (26 December 2026)

- **Add to the rack, from the Plugins tab:** when the channel rack is empty, the plugin gets a pattern of its own, named after the sound and already open.
- **The song screen is new.** The video is on the left; beside it are four tabs that follow it:
  - **Chords:** the chord that sounds now, large, with a piano and a guitar fingering, what it does in the key, and what
    comes next. A MIDI file of the song gives every chord in it, bar by bar; without one, Claude can look up the verse and
    the chorus. Click a chord to hear it, see them in the key you write in, or send them to the playlist.
  - **Lyrics:** the words light up line by line. Click a line to go there. With a matched MIDI file its chords stand above them.
  - **MIDI:** files of the song are looked for as soon as you open it.
  - **Key:** the wheel, the notes of the key, the chords that fit and what mixes well with it.
- **Under the video:** half or three-quarter speed in the same key, and a loop round the part you are learning.
- **Piano roll: a green arrow and play line.** A ruler over the notes shows where it plays from. Click it or drag the arrow to go
  there, while it plays or before. It works for the pattern by itself and in the song, and Stop brings it back there.


### 0.31.0 · Create talks, and shows what's next (26 December 2026)

**Your microphone, without the noise.** Recordings could have tiny gaps in them, many every second, which sounded like a
buzz: the computer threw samples away whenever its speakers' clock stumbled. The microphone is now read directly, so nothing
gets lost, also on a busy computer. This goes for Record, humming, singing in Create, loops and Kimbala.
- The room's hiss, fans and hum are turned down in your takes. "Raw take" gives you the take as it was recorded, and there is
  a switch for it.
- Studio settings: press the microphone's name in Record. A live level meter, input level, four ready-made settings (Voice, Loud
  room, Instrument, Untouched), or your own: noise, low cut, 16, 24 or 32 bit float, up to 96 kHz, and which input of a sound card.
- Studio sound: new takes can arrive with a finished vocal sound (Clean, Pop, Ballad, Rap, Tuned, Podcast) on their own mixer
  track, tuned to your song's key. The take itself stays untouched, so you can change or remove it later.
- "Check it" listens for six seconds and says in plain words what could be better.
- FruityLang no longer lets the browser turn your microphone's level up in Windows, which stayed up and made everything hiss.
- "Hear yourself" no longer runs when it's off.

**Create can talk with you.** Press Speak at the top right: it asks what you want to make, says what it did and suggests what
could come next. Ask what a minor seventh sounds like or what reverb does to a snare, and it explains and plays it, without
and with. Like an example? Put it in your loop. It uses a voice already in Windows, works offline, and goes quiet when you
click, type or press the microphone.

**What's next?** A small round button at the bottom right shows how far your song is. Press it to see what would finish it,
from missing parts to arranging, mixing and exporting. Many steps can be done with one press, and Ctrl+Z takes changes back.
When you pause, one hint may appear by itself. "Not now" puts it away for that song, and you can switch hints off.

**Hear it is a switch.** On the Plugins tab, switch it on and whichever preset you pick plays, a few bars round and round. The
arrow keys go through the presets. Press it again and it's quiet, also when you pick another preset.

**Fixed: StationWagon's glass pen could silence FruityLang.** On very high notes the sound broke, and everything stayed silent
until the next start. One broken sound can't take the others with it any more.

**The seven new plugins, polished.** 27 more presets at the end of their lists: organs, guitars, choirs, 808s, subs and more.
Pawyano, AlleyWoop and Oxy are better in tune, and presets are more evenly loud. The first note after a silence no longer
hears the last preset's knobs. VoiceNox has a "Live" switch to hear yourself sooner, and other programs are told its delay
exactly. The metronome and beat-synced effects stay on the beat behind late effects.

### 0.30.0 · Seven new instruments, and your kalimba (25 December 2026)

**Play your kalimba.** Open Kimbala and press "Play your kalimba": 42 songs, from Hot Cross Buns to Greensleeves, Canon and
Arirang, and six made for FruityLang. The notes rise from underneath to the tine they belong to, for 17 or 21 keys, melody
only or both thumbs. "Wait for me" stands still until the note is heard; "Keep time" tells how early or late you were. What
you played goes onto the piano roll, or the song as it is written. Without a kalimba, click the tines.

**Listen.** The other new button in Kimbala: play anything on a real kalimba, and it becomes notes on that sound's piano roll,
as played or on the grid, and in the song's tempo if you like. Chords too. It says when your kalimba is tuned high or low.

**Clips in the playlist's tempo and key, or their own.** Right-click a clip of notes or audio on the main playlist and choose
for each: the playlist's or the original. "Match the track above" gives it the tempo and key of the clip above it, and puts
its first beat on the beat. A clip that follows the playlist keeps following when the tempo changes. Audio is always made
anew from the original recording, so switching back and forth costs nothing. Pitching a sound is cleaner too.

**Seven new instruments and effects, 345 presets.**
- Kimbala: a kalimba with real tines, wood and buzz.
- VoiceNox: everything a singer needs in one window, from tuning and breaths to the last polish.
- Pawyano: Chiyo, a small white cat, sits down at the piano.
- Oxy: classics and modern sounds for a 49 key keyboard, eight knobs that always do something.
- AlleyWoop: a church choir, a full arena and a bouncing ball for a drum kit.
- StationWagon: pens, clicks and paper, all in tune.
- Dopamine: answer a few questions with pictures and get a sound, or build your own from wavetables, filters and envelopes.
  100 presets built on 43 studies of what people enjoy in sound; the Why page says what those do and don't show.

That makes 37 plugins and 1,192 presets.

### 0.29.0 · A good start (25 December 2026)

**A blank song asks how you want to start.** Put down a chord, pick a VST, hum a tune, record your voice, pick a genre, or tap
in a groove. There is a small drum machine right there to click a beat into, with eight kits. "Tap in a groove" goes step by
step: tap the kicks, then the hats, then the claps, press Space and play a chord, and you land on the playlist with all of it
in place. The computer's keys, the mouse and a MIDI keyboard all work.

**Your PC's files, in the right panel.** The new Files tab shows your folders. Every sound shows its waveform and every MIDI
file its notes. Click to hear one, click on its shape to hear it from there, use the arrow keys to go through a folder, then
drag it onto the playlist or press +. MIDI files are played on the sounds they would get in your song. Pin the folders you like.

**Notes into audio.** Right-click a clip and choose "Turn into audio". It keeps its place, its mixer tracks and their effects,
and the notes stay in the pattern list. Audio clips now always show their waveform, also those you drop in.

**Create knows music.** 320 facts on mixing, mastering, sound design, harmony, arrangement, drums, songwriting, the industry
and the history of music, classical included, with sources. Ask "why is my mix muddy", and it answers with a button that does
it. Now and then it has a tip about the song you're making.

**21 genres, 55 written songs.** New: UK garage, Jersey club, phonk, Afro house, R&B, disco, dubstep and cinematic. Every
older genre has a third song. All of them were balanced and measured part by part.

**Four new instruments, 847 presets.** Sub Bass (808s, glides and impacts around one neon waveform), CutieRuti (bright, majestic
morning sounds), Graveyard Shift (a night shift in the dark) and AppleHead (pop drums, bass and stabs). Every instrument says
which genres it suits, and every preset shows its waveform, in a list or in 3D. Click in an instrument and the arrow keys go
through its sounds.

**A welcome.** A string is plucked, bends into the peel, and you're in. It can be switched off in Settings. Its look is now in
small touches all over the app.

Also: "one five six four" is heard as chords and not as a tempo, a new clip no longer lands on an automation track, and sounds
the song uses load at once.

### 0.28.0 · Now on the main playlist (25 December 2026)

**Two screens, by voice.** Say "now on the main playlist" and the tunnel drops away while the whole song flies in: every
track, clip and section, bouncing into place. From then on what you say is about the song, without naming it: "move the drums
to bar 9", "mute the bass in the drop", "send the loop here". Clips travel to where they go. "Now on the loop" brings the
tunnel back. Two buttons at the top do the same, and the daemon's ears know which screen you are on.

**Complex orders.** Several things in one breath, with or without "and": "add a bass make it darker mute the hats". "It" and
"them" are what you just talked about. Parts share an order ("make the bass and the lead darker"), "everything quieter except
the drums", "sad chords in D minor at 140 BPM", "turn the bass up by 3 dB". Orders for later: "in two bars mute the drums",
"mute the drums for four bars". And words of your own: "when I say lights out, mute the drums and muffle the chords".

**Presets by voice.** "Use Reese for the bass", "a pluck from Kaleido", "show me the pad sounds", "next sound", "what sound
is the bass?", and a name heard a little wrong is forgiven. All 335 melodic presets were measured: how bright, how wide, how
fast they start, how long they ring and how well in tune, so "a dark wide pad" is chosen by how it sounds, and a sound that
is off the key comes last. "Tune everything" moves notes that are out of the key into it.

**The background is yours.** Fourteen places (stars, galaxy, northern lights, ocean, neon grid, city, rain, snow, embers,
fireflies, bloom, lasers...), ten shapes for the tunnel, and any colours: "purple and orange stars", "hexagons", "spin it
slowly", "surprise me with the background". Or press Look. It moves with the music and is remembered.

**More of the app by voice.** Open the mixer, the piano roll or the decks, metronome on, full screen, master volume to 70
percent, a new song.

"Go back to the loop" no longer undoes your last change, and "make the pad warm" changes the pad instead of writing a new one.

### 0.27.0 · Many hands (25 December 2026)

**Playlist**

- Pick several clips: Ctrl+drag a box, Ctrl+click, or Ctrl+A. Move, copy, paste, cut, stretch and delete them together, and move them with the arrow keys.
- Ctrl+B duplicates the clip, or everything you picked, to the right, as in FL Studio. A copy never lands on top of the next clip.
- Scissors (S) cut a clip in two where you click. Drag a clip's left edge to trim its start. Recordings can be cut and trimmed too.
- Tracks can be dragged into another order, coloured and deleted. Right-click the strip at a track's left.

**Piano roll**

- Shift+drag on a note duplicates it, as in FL Studio. Ctrl+B duplicates the picked notes to the right, and the pattern grows to fit them.
- Moving notes against either end keeps their shape: chords aren't squashed, and nothing is pushed past the end.

**Channel rack and mixer**

- Rename, duplicate, reorder and remove channels. Solo a sound right on its row, and choose its mixer track there.
- Drag a mixer effect to another place or another track. With Ctrl it's copied.
- A swing knob on the channel rack.

**Everywhere**

- A master volume knob at the bottom left. On Mix/DJ it works the decks.
- Ctrl+Z says what it undid, and never brings back another song. Mutes, volumes and the tempo show the right thing after it, also while the song plays.
- Two changes at the same moment are both kept: yours, and Claude's, a controller's or FL Studio's. A clip you're dragging or a name you're typing stays yours while it happens.
- Saved songs show when they were saved, can be searched, renamed and duplicated, and a deleted one can be brought back.
- Export only some bars, or only the loop.
- Right-click the metronome to choose how loud it clicks.
- Keys like Delete only touch clips when you can see the playlist, and clicking out of a menu no longer adds a clip or a step.
- In small windows every tab, side tab and shortcut can be reached. The shortcuts page includes everything new.

**Mix/DJ**

- The decks have their songs again after a restart, and the master and headphone levels stay as you left them.
- Type a song's exact BPM, or slide its beats until they sit on the drums: right-click it in the crate.
- Ctrl+Z brings back a hot cue you removed. No deck button is cut off any more.

### 0.26.1 · Only leaving (25 December 2026)

- Clicking out of something no longer writes a note in the piano roll: a menu, a pop-up, the chord box, a box you were typing in, or another window. The next click writes as usual.
- With several notes picked, a click beside them only lets them go.
- Clicking out onto the velocity strip no longer changes how hard notes play.

### 0.26.0 · Copy that (25 December 2026)

- Copy notes from one sound in the channel rack to another: point at a row and press Ctrl+C, point at another and press Ctrl+V. Or right-click a row, or use Copy notes and Paste notes at the top.
- In the piano roll, Ctrl+C, Ctrl+X and Ctrl+V copy, cut and paste the notes you picked, or all of them.
- What you copied goes to other patterns too. A pattern that's too short grows to fit.
- A mixer button on every channel opens the mixer at the track its sound plays through.
- In the collage view, the channel rack has room for the names again.

### 0.25.2 · Two players (24 December 2026)

- Mix/DJ and the playlist are independent. Each keeps its own place, and neither loses it when the other plays.
- On Mix/DJ, and on the decks in 3D, Play and Stop at the top work the decks. They used to start the playlist and stop your mix.
- They take turns: start a deck and the playlist waits where it was; start the playlist, from anywhere, and the decks wait where they were. An empty playlist no longer stops a mix.
- "With playlist" on Mix/DJ lets both sound at once.
- Keys pressed on Mix/DJ no longer change the song behind it, and a MIDI keyboard or the computer's keys don't play its instruments there.

### 0.25.1 · Updates that arrive (24 December 2026)

- Updating works on slower laptops. The new version gets minutes to start for the first time, while Windows and the antivirus read it, not seconds.
- A download that breaks off goes on where it was.
- A file the antivirus is still holding is waited for. A folder FruityLang may not write to is said plainly.
- An older engine that won't close after an update is closed, and so is a second window of the old version.
- If an update still can't go in, Settings keeps the reason on screen, with "Try again" and a link to the newest installer.
- Settings looks for the newest version every time you open it.

### 0.25.0 · Twenty-six songs (24 December 2026)

- **Every genre starts from a written song.** There are two for each of the 13 genres, all written for FruityLang: a hook
  and a second one that answers it, chords as a player would voice them, a bassline of its own, and drums for that style.
  They replace the old ones, which were put together from patterns by chance.
- **Hear it first.** In Sounds > Genres, the round button beside a song plays its best bars at once. Click the song to
  start from it, or click the genre to have one picked. Clicking again gives you the other.
- **FruityLang's own sounds all the way.** Every part has its preset picked for that song from FruityLang's plugins, and
  the drums come from its own kits.
- **More in the arrangement.** Pad, arpeggio, a second voice, risers and impacts have tracks of their own. They come in one
  after another, so the last drop is the biggest. The intro is short, so you get to the good part quickly.
- **Mixed by measuring.** Each part was measured and set where it belongs, and the songs come out about equally loud.
- **Adding a genre to your song** uses the written parts too, moved onto your own chords.
- The key can still be anything, and so can the tempo. `fruity new house --song "Velvet Rope"` starts from one by name.

### 0.24.0 · Passthrough (24 December 2026)

- **Any sound on a deck, live.** Passthrough, at the top right of Mix/DJ, lists what plays on your PC. Put one app on a
  deck, or everything at once, and scratch it, loop it, filter it, change its key, or jump back in it while it goes on.
  "Back to live" catches up. The last minute and a half stays on the deck.
- **A microphone on the other deck.** Each deck has its own source, so you can have an app on one and your voice on the
  other, with the same loops and effects.
- **It finds the beat and the key** of what plays after about 15 seconds. From then on a song on the other deck can sync to
  it.
- **You only hear it through the deck.** The app itself is turned down in Windows meanwhile and comes back at the volume
  it had, also if FruityLang was closed the hard way. Switch that off to hear both.
- **Songs from the crate take over.** Drop one on a live deck and it replaces the live sound.
- It works in the 3D decks too. Nothing is sent anywhere, and nothing is saved unless you record your set.
- Fixed: with the crate folded away in 3D, the whole view could slide sideways.

### 0.23.0 · Under the sky (24 December 2026)

- **Decks in 3D.** The 3D tab has a small switch: Playlist or Decks. Your controller floats in front of you, and every
  knob, fader, pad and jog wheel on it works. Both songs are ribbons of light across the sky that flow into the jog
  wheels. Drag one to scratch, or let it go near the beat and it lands on the grid.
- **Three places to play.** Night sea; Rave, a dark hall with a programmed light rig that knows the drop, the build and
  the break; and Zen, only stars that listen quietly. When one song hands over to the next on the beat, the world turns
  gently with it.
- **Sync, Key Sync and Grid** are beside the songs in 3D, and it says how far apart the beats are. Key Sync can be put on
  any controller too.
- **Two songs that hold together get a mark** on the line in the middle, in 3D and in Mix/DJ: blue when the beats match,
  orange when the keys do, one green when both do.
- **What is on your playlist is in the crate.** "This song" lists every MIDI clip and recording of the open song. Put one
  on a deck and it goes round in time, with a pad for each slice of it. Record something and it is there at once.
- **Play the 3D controller by touch.** On a touchscreen every finger holds its own control, so you can scratch with one hand
  and move a fader with the other.
- **Look around.** The playlist or the controller stands still as an object, and you see it from every side by moving your
  head or dragging.
- The crate stands on the right in 3D and takes songs dropped from your PC. The little arrow on its edge slides it away.
- Fixed: controls on the screen didn't light up when pressed on a real controller.

### 0.22.0 · Drop the needle (24 December 2026)

- **Songs are analysed about nine times faster, on your PC.** Beats, key, phrases and the waveform of a four-minute song
  take a bit over a second, and several songs are listened to at once. Nothing is sent anywhere. What was found is kept,
  so a song that comes back, or was moved or renamed, is known at once.
- **Playlists in the crate.** Make them from picked songs, a folder, an .m3u8 or the set you just played. Drag songs in
  and up and down, rename, copy, undo, save as .m3u8 for other DJ software, or let Autopilot play one.
- **Sync works like rekordbox.** Press it and the deck is on the beat of the master at once, at its tempo, and stays there.
  Press again and it lets go, and the tempo stays. A nudge is yours: only the tempo is kept until you press Sync again.
  Hold Sync, or press Master, to choose the master. Right-click for BPM sync and half or double time.
- **Jog wheels follow your hand.** The sound is twice as close behind it, and the picture is right there with it.
- **Jog wheel speed is in Settings.** 33 RPM as in rekordbox, or 45, with a finer speed from 25% to 300% and the strength
  of a nudge.
- **Songs land on a deck at once.** It plays while the rest is still being read.
- **A lighter Mix/DJ tab.** Waveforms and the crate cost a fraction of what they did, and with nothing playing the
  computer rests.
- **The line in the piano roll glides.** It moved once per step; now it moves with every picture on the screen, and the
  view turns its page when a pattern is longer than the screen.
- Fixed: some songs with a drifting tempo said they can't be read. They are listened to again by themselves.

### 0.21.0 · Say it your way (23 December 2026)

- **Create understands far more ways of saying things.** "Can you take the hats out", "no drums", "I can't hear the bass",
  "the hats are too much", "make it 140", "ten BPM faster", "it's boring", "oops": hundreds of everyday phrasings. Several
  that used to do the wrong thing are fixed: "take the drums out" added drums.
- **Say where a drum hits.** "Clap on two and four", "kick on every beat", "hats on the offbeat", "triplet hats".
- **Swap instruments.** "Replace the piano with strings", "play the melody on a flute": the same notes, a new sound.
- **What's missing?** It adds what the loop doesn't have yet: drums, a bass, chords, a melody, and so on.
- **How it's played.** Shorter or longer notes, arpeggiate or strum the chords, add sevenths, make the bass follow the kick.
- **Everything but.** "Mute everything but the drums", "remove everything except the bass".
- **Ask it things.** "What key is it in?", "what's in the loop?" And "export it", "change the genre to house", "make it
  sadder".
- **Hummed and sung notes always fall on the key.** Each goes to the nearest note of the song's key, in Create and in the
  Record tab. Notes sung right stay, and only a tune clearly in another key moves as a whole. A song without a key takes
  the one of its other parts, or of the tune. Dorian and phrygian songs are followed too.

### 0.20.0 · Say "main playlist" (23 December 2026)

- **The Create tab works on the main playlist too.** Say or type "main playlist" and what you ask for happens there:
  "on the main playlist, move the drums to bar 9". Without those words it stays with the loop and Create's own playlist.
- **Quantize and reposition clips.** "Quantize the main playlist", or to beats or 2 bars. Move clips to a bar, earlier or
  later, to another track, or before and after a section. What it lands on is kept: it takes a free track instead.
- **The whole arrangement by voice.** Copy, repeat, split, mute, solo, remove, make longer or shorter, swap and move
  sections, close the gaps, loop a stretch, play from anywhere.
- **New parts and notes for the main playlist alone.** "Add a pad to the drop on the main playlist". A pattern that
  Create uses too is copied before its notes change. Volume and effects belong to the sound, so those change in both.
- **You see which one changed.** A small map of the main playlist opens in Create and its clips slide to their new
  place, with Hear it, Show it and Undo. Click the map to play from there.
- **It asks when it isn't sure.** "Move the drums to bar 5" could be either, so it asks "On the main playlist?" first.
  Say "on the main playlist" right after a change to have it there instead.
- **Create's playlist by voice.** "Move the drop before the verse", "swap the intro and the drop", "play the drop four
  times", "remove the verse section".
- Send a loop to a place: "send this loop to the main playlist after the drop" makes room for it.

### 0.19.1 · On the grid (23 December 2026)

- **Quantize in the piano roll.** Pick notes, right-click them and choose a grid: 1/4, 1/8, 1/16, 1/32, or triplets
  (1/8T, 1/16T). The notes slide into place and stay picked, and one Ctrl+Z takes it back.
- **Ends too** puts the lengths on the grid as well, not only the starts.
- **Ctrl+Q** quantizes at once, on the grid that is lit at the top. With nothing picked it does every note of the sound.
- Notes never leave the pattern, and two of the same key that land together become one.
- Chords are one click further when notes are picked: right-click, then Chords. With nothing picked they open as before.

### 0.19.0 · Plug in and turn (23 December 2026)

- **Controllers set themselves up.** Plug in a MIDI controller and FruityLang knows it by name: Akai, Arturia, Novation,
  Korg, Behringer and Mackie-style ones have their knobs, faders and buttons ready. Knobs turn the sound you play, faders
  are the mixer, play plays. One it has never met works too: turn a knob and it takes the sound's next main knob.
- **Link anything to anything.** Press Link (Ctrl+L), click a knob and move one on your controller. Or move yours first,
  or click several and turn yours in the same order. Or right-click any knob, fader, mute, solo, effect or button.
  Plugin windows, the mixer, the channel rack, play, tempo, tabs and VST3 knobs can all be linked.
- **One control can move several things,** each with its own range, direction, curve and smoothing. Buttons can flip,
  hold or follow. Endless knobs and fine (14-bit) ones are found out by themselves.
- **No jumps.** When a knob isn't where the sound is, it glides to meet it. Pick up and Jump are there too.
- **Heard at once.** The sound follows your hand while the song plays, and one Ctrl+Z takes the whole move back.
- **Write automation.** Turn it on, play the song and move your knobs: every move is drawn into the playlist as a clip
  you can edit. The knobs of FruityLang's own instruments can be automated now, not only their effects.
- **The Controllers panel** (the round MIDI button at the top) draws your controller, moves with it and lists every
  link. Links work in every song, or only in this one.
- A MIDI keyboard plays the lit sound without turning on the computer's keys first.
- The built-in set-ups come from published control lists. If yours has a knob in another place, link it once and it
  stays.

### 0.18.0 · Mix/DJ (23 December 2026)

- **A new tab: Mix/DJ.** Two decks with their songs flowing across the screen, bass, mids and highs in their own light,
  beats meeting in the middle, and every phrase named: intro, verse, build, drop, chorus, break, outro, with a count of
  the beats until the next one. FruityLang listens to each song you add and finds its tempo, beats, key, phrases and
  eight cue points.
- **Made for the Pioneer DDJ-200.** Plug it in and every button, pad, fader and jog wheel works, lights included. The
  DDJ-400 and DDJ-FLX2 are there too. For any other controller, make a layout: touch a button or knob and it appears on
  the screen, then drag it into place and say what it does.
- **All a DJ needs.** Beat sync, key lock and keys in semitones, cues, loops, rolls, beat jumps, slip, quantize, EQ,
  filter, seven effects, sampler shots, scratching, headphone cue (one cable for both, or a second output), tempo range,
  recording to WAV, search, and a crate that puts the songs that mix best first.
- **Moon jog wheels.** The moon on a deck grows through the phrase and is full when it turns. When both moons are full
  together, that's the moment.
- **Dream Mix.** One press and FruityLang finds where one song can leave and the other arrive, then plays the mix with
  the knobs moving in front of you: a bass swap, stem by stem, into the drop, or an echo out. Take hold of any knob and
  it is yours again. Autopilot goes on by itself, song after song.
- **Dream up the next track.** FruityLang writes a new song that fits the one playing, in its key and tempo, and puts it
  on the free deck. Your own FruityLang songs go on the decks too, with drums, bass, tune and music on their own buttons.
- **Back 16 bars:** try a mix again as often as you like. **Sky:** your songs as stars, by key and tempo, with threads
  to the ones that go together. The crossfader can swap the bass or hand over stem by stem, and FruityLang tells you
  when two people sing at once.
- Keys: A S D and J K L for cue, play and sync, Enter for Dream Mix, Backspace for back 16 bars.

### 0.17.0 · Say it and it plays (23 December 2026)

- **Whole beats from one sentence.** "Make me a whole trap beat", "a lofi track in F minor", "surprise me": drums,
  chords, a bass and melodies that belong together, on FruityLang's own instruments, each on its own mixer track with
  its genre's mix and a finished master.
- **It writes tunes now.** "Give me a bassline", "a flute melody", "sad chords", "chords A minor F C G". They fit the
  loop's key and chords, and when you ask for other chords the rest of the loop moves with them. "Another melody" writes
  a new one. To hum it yourself, say "a bass that goes..." or "let me hum it", or press Hum it instead.
- **335 sounds in 25 kinds of part**, set to matching loudness: say what you want ("a sad guitar", "a darker bass") or a
  sound's own name ("a frozen lake").
- **Many more commands.** Effects ("more reverb on the lead", "distort the bass", "chop up the vocal"), mute, solo, pan,
  levels, key changes, swing, double time, reverse, harmonies, layers, rolls, fills, "mix it", "save it", undo and redo.
- **Play it in.** "Let me play the current VST" takes the plugin you have open on the Plugins page, with its knobs as you
  left them; "let me play the last instrument", "let me play a bass" or "let me play the drums" work too. Your PC
  keyboard plays it, your notes come round with the loop, and it gets its own channel and mixer track.
- **Sing into the loop.** "Let me record" takes your voice over the loop and puts it in at once. "Let me record and go
  silent" stops the music for two bars, or as many as you say, until you stop singing. Every take gets its own panel:
  a moving picture of your voice, volume, reverb, echo, pitch, mute, solo and sing again. Takes follow the tempo.
- **Send this loop** puts only the loop you hear on the playlist, and it stays in Create too.
- **More room for the visuals.** The line you speak to starts in the middle, beside a slow scroll of things to say. After
  your first command it moves down, and folds into a small pill while the music plays. Tab completes what you type, the
  up arrow brings back what you said before, and ? shows everything you can say.
- **Look up MIDI:** choose the key it goes to your playlist in (two semitones up to begin with). Beside the video it is
  lined up with the video first, so it plays in the video's own time and key.
- **The keyboard picture** takes a minute's rest after showing ten times in a minute.
- Fixed: Look up MIDI, and other parts, could say FruityLang isn't answering when its app file had been replaced by a
  newer one while it was open.
- Fixed: a part named "Chords" could be counted as one of the loop's drums.

### 0.16.2 · Play it, again, undo (23 December 2026)

- **Your take stays in reach.** After recording with I, a small bar has Play it, Again and Undo, as on the Record tab.
  Play it runs from the take's first bar to its last, with the song. Undo takes back only the take, even when you
  changed other things since. The bar stays until you close it.
- **No more asking every time.** The mixer question has a switch, "Ask every time". Turn it off and the next takes do
  what you chose last: stay on their sound's mixer track, or get a new one. You can still change it for each take.
- **The keyboard picture comes up from the bottom left** and fades back down as soon as the note ends.
- Fixed: the mixer question could not be seen while the prompt box was hidden.

### 0.16.1 · Play it in (23 December 2026)

- **I, on every playlist track**, records the sound that is lit in the channel rack straight onto that track. You get
  a count-in, the song plays along, and your notes grow on the track as you play. Space keeps the take, Esc throws it
  away.
- **Every take gets its own new pattern**, and then FruityLang asks which mixer track it should go to: the one it has,
  a new one, or any other. If the sound plays elsewhere in the song too, the take gets its own copy, so the rest of
  your mix stays as it was.
- **Click a sound in the channel rack and your PC keyboard plays it.** It stays lit, and the Record button above the
  rack records it. Right-click that button to choose the track.
- **Save your songs.** Ctrl+S, or Save in the Songs list at the top left, keeps a song in FruityLang\Songs. An orange
  dot beside its name means there are changes you haven't saved. Give it another name to keep both versions; the last
  version before each save stays in Songs\Backup.
- **It asks before a song makes room for another.** New blank song, a new genre song, opening another one: if there is
  something unsaved, you can save it, go on without, or cancel. A song you don't save is still kept in the Songs list.
- **The piano roll shows what you play.** Keys you press light up across it in the channel's colour, and so do the
  notes of a pattern while it plays.
- **The keyboard picture at the top left fades away** after a moment instead of covering the screen while you play.

### 0.16.0 · Finished songs (23 December 2026)

- **Songs come out finished.** Every genre now has a real mix: an EQ on each part, a bass that holds steady, room for
  the kick and a mastered end. Chords and leads used to sit 12 to 20 dB under the drums; now you hear them.
- **Finish the mix**, a button in the mixer, does the same for any song. It listens to every part, sets its volume,
  gives it an EQ and masters the whole. It is all ordinary knobs, and Undo takes it back.
- **Three new plugins.** Paring is an EQ, Grip a compressor, and Cold Press a mastering limiter that catches the peaks
  between the samples too.
- **Export at the highest quality.** Pick 44.1, 48 or 96 kHz (WAV in 32-bit float), and how loud: as mixed, for
  streaming (-14 LUFS) or loud (-9 LUFS), with peaks under -1 dB. It tells you what it came to.
- **Look up MIDI** on a song's page finds MIDI files of it, on BitMidi and on your PC, and shows their parts in the
  small playlist. Hear one with the YouTube video, and send it to the same four tracks: drums, bass, chords, melody.
- **Match to the video** listens to two places in the YouTube video and lines the MIDI up with it: where it starts,
  how fast it runs and in which key. "Song with the video" plays your playlist and the video together.
- **Real stems with AI.** Split your own copy of a song into drums, bass, vocals and the rest, on your PC. The splitter
  (HT-Demucs, 166 MB) is downloaded once, when you ask for it. YouTube doesn't let programs take or split a video's
  sound, so stems come from a file you have.
- **MIDI export is right in other programs too**: drums are on the drum channel, notes no longer cut each other off,
  muted channels stay out, and you can export a single pattern. Bringing a MIDI file into an empty song gives it
  drums and fitting sounds.
- Fixed: the preset arrows on a device in the mixer did nothing without FL.

### 0.15.0 · Its own studio (23 December 2026)

- **FruityLang no longer needs FL Studio.** Playlist, channel rack, piano roll, mixer, plugins, recording and export
  all run in FruityLang itself. FL can be open next to it, closed, or not on the PC at all: it can't interrupt,
  overwrite or empty your song any more.
- **Fixed: the playlist that vanished** when the window was minimised or another one came to the front. FL's copy
  of the song was being taken over yours. With the live link on, a copy with an empty playlist is now never taken.
- **Export makes the files itself**, while you go on working: MP3 (320 kbit/s), 24-bit WAV and FLAC, OGG, MIDI, and a
  file for every channel if you want. To go on in FL Studio, export an FL project or press "Open it in FL Studio".
- **A stronger sound engine.** It works on several processor cores at once. Samples stay clean at any pitch, notes
  land on the exact sample, playing from the middle picks up notes and recordings already sounding, and plugins
  that look ahead stay in time with the rest. It follows you to other speakers or headphones, or stays on the ones
  you pick in Settings.
- **MIDI keyboards go straight into the sound engine**, with pitch bend, mod wheel and pedal for VST3s. Just plug one
  in.
- **FL projects you bring in play here**: samples, VST3s with their settings, audio clips on the playlist, mixer
  levels and effects. For FL's own plugins FruityLang plays its nearest sound.
- **Its own drums and genre sounds.** Every kit is now a folder of samples in the sound browser (156 of them), and a
  song from a genre is played by that genre's own FruityLang plugin instead of FL's.
- **Mute any channel** in the rack, and the metronome clicks in FruityLang.
- Miss FL following along? Switch on "Live link with FL Studio" in Settings. New installs no longer add loopMIDI.

### 0.14.0 · Say it, hear it (22 December 2026)

- **Create listens while you talk.** Say "four on the floor drums and then a lead that goes..." and the drums are
  playing before you finish the sentence; hum the lead and it is in the loop. Live voice runs
  on your PC and nothing you say leaves it. Get it once in Settings, next to the updates (38 MB). Until then,
  Windows' own speech recognition listens as before.
- **Beats by name.** Four on the floor, trap, boom bap, breakbeat, dembow, house, techno, drill, half time, amapiano
  and more. In an empty song the beat brings its tempo too.
- **Several things in one breath, and nudges.** "A kick and a clap, then a bass that goes", "busier", "simpler",
  "a darker lead", "another sound", "the bass up an octave".
- **Create has its own playlist.** "Now the drop", "a breakdown", "new section": each is made from what you have, so a
  drop has everything and a breakdown no drums. Click a section to loop it, a square to take a part out of it or
  put it in. "Play it all" plays them in a row.
- **"Send it" puts everything on the playlist**, after what is already there: the drums on one track, each tune on
  its own, with the sections marked.

### 0.13.1 · Your plugins' real faces (22 December 2026)

- **FL's own plugins look like themselves.** Open one, press "Get its real face", and FruityLang learns it from
  the FL Studio on your PC: its real window, with every knob it can find working in place. From then on it opens
  like that without FL. It takes a few seconds to a minute per plugin, or about half an hour for all of them, and
  FL gets your song back at the end. The pictures stay on your PC. Until a face is learned you see a drawn one.
- **VST3 plugins show their own window inside FruityLang's box**, and it moves with the box.
- **Tuned FL effects.** More of FL's knobs now change the sound here too. Fixed: pitch and frequency shifters
  that could go the wrong way, crossed left and right channels, and gates that ignored the tempo.
- **The 3D tab is a room behind your screen.** Frames and rails run back from the edge of the picture. With head
  tracking on, moving closer opens the view up and moving back narrows it, over a wider range and sooner.
- **Everything in one folder, on any drive.** Temporary files, the unpacked program and the window's data now live
  in the FruityLang folder. Settings shows its size and can move it to another drive: songs and recordings keep
  working where they are. Leftovers of earlier versions in Windows' own temporary folder are cleared.
- **Fixed:** FL's "Save changes?" box could hold up a project FruityLang was opening for itself, and a request with
  something missing could end in an error instead of an answer.

### 0.13.0 · FruityLang first, FL in step (22 December 2026)

- **Make beats at full speed and FL follows live.** Steps, levels, mutes, names, colours, tempo, knobs, and
  an effect's mix and on/off now go straight into the open FL project, usually within a few hundredths of a
  second, with no file and no reload. FruityLang never waits for FL. Only new sounds and effects, clips,
  piano roll notes and automation still need FL to open a file, and that waits until you go to FL.
- **New sync button, top right.** Green: FL has everything. Orange: FL is behind, and hovering says what it
  lacks. Press it to bring FL up to date. If FL already has everything it opens nothing and just shows FL.
  From a terminal: `fruity sync`, or `fruity sync --check`.
- **An empty playlist plays nothing.** Play in FruityLang no longer starts whatever is on FL's playlist, and
  FL never plays an older version of your playlist than the one you see.
- **FL's own plugins are drawn in FruityLang.** Sytrus, the Fruity effects and the rest open with all their
  knobs, their values in words, and an equaliser curve you can drag, also when FL is closed. Turn a knob and
  you hear it here first; FL gets it at once, or when it opens the song. Knobs you turn in FL come back.
  FL's own window is still there, under the last tab.
- **Songs with FL's plugins play in FruityLang too.** FL's effects are played by FruityLang's own, measured
  against FL. FL's synths play as the nearest LangLibrary sound, so they won't sound identical: FL has the
  real one. Effects with no counterpart (Gross Beat and a few others) are left out here, and you're told which.
  Settings has a switch to play songs in FL instead.
- **Same loudness in both.** Faders, pans and velocities follow FL's own curves, so nothing jumps when the
  music moves from one to the other. Echoes and reverbs are cut cleanly at every handover.
- **Fixed: FL could freeze** when FruityLang read some Sytrus sounds. FL's script stopped, nothing synced, and
  FL wouldn't close.
- **Fixed: levels set in FruityLang could be lost** when FL was closed without saving.

### 0.12.1 · One plays, never both (22 December 2026)

- **FruityLang and FL Studio never play at the same time.** Whoever you told to play last has the music.
  Play in FruityLang and FL is stopped before the first note, whatever it was playing. Play in FL and
  FruityLang stops, and follows FL's playhead when FL has the same song open.
- **FL stays quiet when you play from FruityLang.** A song made of FruityLang's instruments, samples and
  effects now plays in the app even while FL has it open: at once, with your newest edits. Songs that
  use FL's own plugins or automation still sound from FL, and FruityLang is silent then. Hover the play
  button to see which of the two is playing.
- **The playheads stay together.** Move the start arrow, pause or stop in FruityLang and FL's playhead
  goes to the same place. Move, pause or stop it in FL and FruityLang follows.
- **FL always plays the newest version.** Press play in FL after editing in FruityLang and FL gets the
  changes first, then starts from the same bar. Going over to FL's window brings it up to date too.
- **Drum previews, plugin demos and recordings** no longer play on top of FL.
- **Fixed: changing the tempo in FruityLang** also changed it in FL when FL had another project open.
- If FL keeps the speakers to itself (some ASIO drivers do), FL plays the song instead.

### 0.12.0 · The playlist in 3D, behind the glass (22 December 2026)

- **New 3D tab: the song as a great wheel of light.** Each track is a ring with your clips on it, and
  their notes are blocks. The wheel turns as the song plays, and notes jump out towards you as they
  sound. A skyline along the top shows how full each bar is, so you see the drop coming.
- **It follows your head.** Switch on 3D at the top right and the camera moves the picture as you
  move, like looking through a window: lean to look around things, come closer to look in. It uses
  Windows' own face finder, on this computer; no picture is kept or sent. Without the camera the view
  leans with the mouse. Red/cyan glasses and side-by-side stereo are in the menu.
- **The background moves to the music.** Curtains of light follow what the speakers play, in the
  colours of the clips sounding now; kicks send waves over the ground and swell the orange behind
  it. Light pulses stay slow enough to be easy on the eyes, and Windows' reduced motion is respected.
- **It is still your playlist.** Drag clips along the song or onto another track, double-click to
  open one, right-click to mute, click a bar to start there. Scroll travels, Ctrl+scroll zooms, F
  fits the whole song. In PAT mode the pattern goes round, one ring for each sound.
- **Steadier head tracking in Create**, which now shares the 3D tab's.
- **Fixed: the bar counter stood still** if you pressed play before ever opening the Playlist tab.

### 0.11.0 · Create by talking, Beatmaker, and every plugin in FruityLang (22 December 2026)

- **New Create tab: a loop you build by talking.** Say "a sub bass that goes…" and hum it: it plays at
  once with a fitting LangLibrary sound. Then "add hats", "louder", "remove the bass", "tempo 140",
  "undo", and "done" sends it to the playlist on its own track. Speech uses Windows' own recogniser,
  on this computer and offline; you can always type instead.
- **The loop is a tunnel of light.** Each part is a lane along the wall in its colour, pulsing as it
  plays. The 3D switch at the top right makes the tunnel follow your head through the camera like a
  window, or lean with the mouse; red/cyan glasses and side-by-side stereo are in its menu. The camera
  starts only when you switch it on, and shows that it's on.
- **Beatmaker, a new FruityLang instrument for drums and basslines.** Twelve drum pads on the General
  MIDI notes and a gliding bass under them (808, Sub, Reese, Acid, Donk, Log drum), all made from
  scratch: 14 kits and 46 presets from Trap to Amapiano. The pads light as they play.
- **The LangLibrary is the home of the suite, in FL too.** It opens on Home, a moving picture of every
  FruityLang plugin. Pick an instrument and it plays inside The LangLibrary, and the project remembers
  which. Its knobs stay one fixed list, so FL's automation keeps pointing at the same knob.
- **Other makers' VST3 plugins play right in FruityLang**, in the rack and mixer, with their knobs and
  their own window, and go into FL with the song. Each new plugin is tried in a separate process
  first, so one that crashes never takes the app down.
- **FL's own plugins** (Sytrus, Gross Beat, the Fruity effects…) open as a knob panel in FruityLang,
  turned in FL live. The Plugins tab says which plugins play here and which play in FL.
- **Your computer's keys play the plugin on the Plugins stage**, like FL's typing keyboard, with a key
  map that lights up as you play. Right-click the keyboard button at the top left for Piano, Scale,
  Chords (triads, sevenths, ninths, with a voicing) or Drum pads. `[` `]` change octave, `-` `=`
  velocity; notes always stop when you switch view.

### 0.10.2 · FruityLang's instruments play in FL (22 December 2026)

- **Fixed: FruityLang's own instruments could be silent in FL Studio.** They read the notes FL sent
  from the wrong place, so every note arrived with no velocity. They now read FL's notes the way
  VST 3 lays them out.

### 0.10.1 · Your hummed recording plays in FL's projects too (22 December 2026)

- **A hum's recording plays in any project.** In a project whose sounds are all in FL, switching a
  hummed clip to your recording said "This project's sounds are in FL. Add one here first". Now the
  recording goes into FL's channel rack as a new channel, after FL's own, and plays.
- The plugin entries FruityLang puts aside when FL holds them open are cleaned up the next time.

### 0.10.0 · FruityLang's own plugins, genres that add, and a psychedelic mode (22 December 2026)

- **22 plugins of FruityLang's own.** The LangLibrary (117 sounds from heavenly pianos to deep sub
  basses), one synth for each genre, Take One for recording and Timepeel, which chops and bends time
  like a gate. 456 presets in all. They open and play right here, even with FL closed. In
  Plugins/VSTs they have a lit shelf of their own at the top, then FL Studio's, then the other VSTs.
  The LangLibrary opens on a home page of every FruityLang sound, each a moving picture: click one to
  play it on that channel, or put an effect on its mixer track. None of it needs FL.
- **FL Studio loads them too.** The app tells FL about its plugins the way FL's own plugin scan
  does, and saves their sounds the way FL saves them, so a FruityLang plugin opens in FL with its
  preset instead of an empty Fruity Wrapper. No scan in FL needed.
- **FruityLang and FL never play at once.** When FruityLang plays a song by itself and you press
  Play in FL, FruityLang stops and lets FL play.
- **A genre now adds to your song.** With music on the playlist, a genre in the side panel listens first:
  the key, a chord for every bar, which parts there are. Then it adds what it has and your song
  doesn't, in your key and over your chords, each on a new track. Your own parts stay as they are. A
  second genre only mutes the first one's beat and bass. "New song" above the list starts afresh.
- **Psychedelic mode.** Press CRT a second time: the screen ripples into visuals drawn from how people
  describe them. Form constants, the chrysanthemum, the flower of life and Metatron's cube, a
  seven-sided hyperbolic tiling. The interface breathes, panel edges drip, outlines leave tracers and
  it all moves with the music. Press again for CRT, and once more to switch the tube off.
- **Chords in the piano roll.** A panel of scales, chords, voicings and suggestions to drag in. Right-click
  selected notes for the chord manager.
- **Hum, then choose.** A hummed clip plays its notes or your recording, and splits onto a track of its own.
  The Record page has a Hum / sing button too (H): the playlist slides in and listens on the track you picked.
  The tune plays in the sound already on that track, or that of the nearest track with notes, so you
  can hum straight into any instrument you use.
- **The song screen opens on a home page**: search in the middle, YouTube below.
- **Everything moves.** Clips, rows, notes and choices land, slide and spring.
- **Faster with FL.** FruityLang and FL now follow [written rules](docs/fl-rules.md): about a quarter of
  the messages when nothing happens, ten faders in one message, and a key press no longer waits
  behind anything. The app puts FL's new script in place by itself; FL uses it from its next start.

### 0.9.8 · Tap a rhythm in, box select, one more track (22 December 2026)

- **Tap, on every channel of the rack.** Press it once to pick the channel, then tap the rhythm with the
  spacebar. The first tap is beat 1; while the pattern plays, taps land where the music is. Instruments
  play the root note of the song's key. The small button beside Tap picks another note. Esc when done.
- **Drag a box in the piano roll to select notes.** A click still adds a note; pull its right edge to
  make it longer. Hold Shift to add to what's selected.
- **Add track**, right under the last track in the playlist.
- **FL's warnings don't stop FruityLang any more.** When FL can't find a plugin or a file it shows a box and
  waits. FruityLang closes it, FL goes on without that plugin, and you get a line about it here. The
  "Save changes?" question is still yours to answer.

### 0.9.7 · Drum patterns, a pattern/song switch, and clearer playback (22 December 2026)

- **PAT / SONG, left of Play.** Like FL Studio's own switch: SONG plays the playlist, PAT goes round the
  pattern you have picked, and its clips light up. Click another pattern or clip and it follows. L
  switches too. Click the switch in FL and this one moves with it.
- **Drums, at the top of Arrange.** 78 patterns in 13 genres. The small button plays one first; a click
  puts it on the playlist, each drum on a new track of its own with its own mixer track. It starts at
  the orange arrow and runs for 4 bars, 8 bars or to the end, or fills the part that loops. Use each
  pattern's own sounds or the drums already in your song. Undo takes it all back.
- **Patterns sound complete.** Chords, held notes, swing and quick rolls are now played by FL Studio
  itself, from its own copy of the pattern. Before, a chord played only its top note this way. When you
  change that pattern while it plays, you hear the change at once as steps, and FL plays all of it
  again the next time. As in FL, empty bars at the end of a pattern are left out in PAT.
- **Previews of FL's own samples work.** FL keeps most of them in a form that nothing else reads, so they
  stayed silent in FruityLang. That also goes for changing a sample's key.
- **No more crackle or clicks in previews**: many sounds at once no longer go over full level, and a new
  preview fades the last one out.
- **One press on Play is enough again.** Since 0.9.6, when FL had to open the song first (after changing
  a melody, for example), it opened but didn't start until you pressed Play a second time.
- **The music carries on after a new sound or effect.** FL has to open the song again for those, which
  used to stop it. Play pressed right after adding one waits for it, about 2 seconds, instead of starting
  the old version and cutting it off.
- **Playing a song opens it in FL first** when FL has another project open. It used to play your beat on
  that project's sounds. Songs with audio clips made in FL now play with them.
- Notes that ring over the end of a pattern are written to FL up to that end, so FL no longer counts
  such a pattern as a bar longer. Songs are written again the first time you play or open them.
- The top bar always fits: Export and full screen were cut off in narrower windows.

### 0.9.6 · Your clips stay as long as you made them (22 December 2026)

- **Clips no longer change by themselves when FL Studio saves.** A note that rang over the end of its
  pattern made FL count one bar more, and empty bars at the end made it count less. FL then stretched or
  cut every clip of that pattern, and FruityLang copied it into your song. Clips now keep the length you
  gave them. Songs made with older versions are written again the first time you play or open them.
  If a song has overlapping clips you didn't make, this is why: earlier copies are in **Songs** and in
  `Projects`.
- **Stop works while a song is still opening in FL Studio.** The music used to start for a moment first.
- **Two plays at the same time** (yours and Claude's, for example) no longer run on top of each other
  and skip bars. The newest one plays.
- **The log says when each thing happened**, and leaves out windows that were simply closed.
- **Scripts get a clear answer** when they send the song screen or humming something that makes no
  sense, instead of "FruityLang hit a bug".

### 0.9.5 · Hum a tune, a song screen, collage, quicker plugins (21 December 2026)

- **H on a playlist track: hum or sing, and it becomes notes.** With nothing playing, a click runs and
  your first note is the first beat; over a playing song the notes land where you sang them. FruityLang
  tunes the take to itself, puts it in the song's key and on its beat, and the notes fly into a clip
  played by your lead (or by what already plays on that track). Your voice isn't kept, and no internet is
  used. Then: Hear it, Another sound, Hum again or Undo.
- **S on a playlist track: solo.** One track alone, Shift+click for several. In FL it is heard at once
  while the song plays.
- **Collage view**, chosen in Settings under View: the playlist on top, the channel rack and piano roll
  under it, and the mixer down the right, all on one screen, the way MAGIX docks its mixer and keyboard
  under the arranger. Click a pane to work in it: the keys and the prompt follow it.
- Drag the gaps between the panes to resize them; double-click a gap to put them back. The sizes are kept.
- Plugins/VSTs and Record still fill the screen; going back brings the collage back.
- **Playlist above the mixer**: the new button at the top right of the Mixer tab. Clips take the colour
  of the mixer track they sound through, and small dots show every track a clip uses. Click a track and
  its clips and notes light up while the rest step back; Esc lets go. Hover a clip to see its tracks.
- **Plugin windows are quicker**: only the part that changed travels (a turning knob is about 1/40 of the
  window), pictures come up to 60 times a second while you use one, the copy itself is quicker, and a
  plugin opens with one question less to FL.
- **A song screen**: the small arrow on the left edge slides it in. Search YouTube or paste a link and the
  video plays right there, over a background that moves with the music. The bar at the bottom has play,
  next, the time and the volume; pull it up or press its arrow to raise the video, drag it down to tuck
  it away.
- **Key, tempo and chords.** What is known comes up by itself. **Look it up** asks your own Claude for the
  rest, about half a minute, only when you press it. Or tap the tempo and find the key by ear.
- **The song in parts**: drums, bass, chords and melody as an animated sheet that follows the video, in the
  key you pick on the wheel. They are FruityLang's own, written over the song's key, tempo and chords,
  not copied from it.
- **A MIDI library**: a song you looked up or sent is kept with one MIDI file per part, so nothing is
  asked twice. Find it under Library, or in the MIDI folder.
- **Your YouTube**: sign in on Google's own page to see your playlists, liked songs and history.
- **Send to Playlist** writes the parts in your key and the song's tempo, on free tracks, played by your
  own sounds.
- Click a clip that came from a song and the bar shows the song again: its own key next to the key it was
  written in, and its parts. The piano roll marks the song's own key in amber beside the notes.
- A free GetSongBPM key adds keys and tempos, and a YouTube key makes the search use YouTube's official
  service: the sliders button on the song screen. Both are optional and stay on this computer.
- **Plugin windows and audio clips come up at once**: a plugin shows how it looked last time while FL
  opens it, and a recording's waveform is read once.
- The ask box is hidden at first in the collage and on the song screen; Ctrl+K or / brings it up.
- Fixed: pressing play and stop quickly could fail with a server error; play and stop now wait their turn.
- Fixed: the drum sounds in FL's own folders (909 Kick and the like) wouldn't preview or load.
- Fixed: in the collage, opening a pattern didn't redraw the piano roll.
- Audit: every API route was sent wrong input; two crashed instead of saying what was wrong
  (`/plugins/preset`, a channel preview with a bad note). Fixed, and a test now sends junk to all of them.

### 0.9.3 · Start where you want (20 December 2026)

- **Stop and metronome buttons** next to play. The metronome is FL's own, so it is always in time;
  M turns it on and off, and turning it on in FL shows here.
- **Play also pauses.** Press it again and the song carries on from where you left it. Stop goes back to
  the start arrow, and a second press goes back to bar 1.
- **An arrow on the ruler** shows where the playlist starts. Drag it, or drag anywhere on the bar numbers.
  The playlist scrolls along at its edges. While the song plays, it carries on from there without a break.
- **Shift and drag loops a part**, as in FL: on the bar numbers or on an empty piece of a track.
  Shift and click on the bar numbers lets go of the loop.
- The metronome needs FL's new script: restart FL Studio once after this update.

### 0.9.2 · FL keeps moving (2026-12-20)

- **FL Studio no longer freezes next to FruityLang.** Messages to FL went as MIDI SysEx. If one
  arrived while FL was answering another and handing back a buffer, three parts of FL could wait for
  each other for good. Requests now go through shared memory with one tiny MIDI message each.
  **Restart FL once after this update** so it loads the new script.
- **Plugin windows and audio clips in the Studio don't hold FL up.** FruityLang copies what Windows
  has already drawn, instead of making FL draw its plugin window again for every picture.
- **Adding sounds and effects opens the song in FL once, not every time.** FruityLang waits until
  you've stopped for a moment. What you change while FL is opening it isn't forgotten.
- **Drawing automation doesn't reopen the song.** FL gets it when you press play.
- **FL is asked to save far less often,** and never while you turn a plugin's knobs. What you change
  in FL still shows up here; notes and clips take a few seconds longer.
- A request FL was too busy for isn't carried out later by surprise.

### 0.9.1 · Battle tested (2026-12-20)

Five producers (Claude agents, each with a part to play: beats, club, live, mixing, remixing) worked
in five studios at once and reviewed each other's findings. This is what came out of it.

- **FruityLang no longer freezes after hours next to FL Studio.** When FL was slow to answer, the
  MIDI ports were reopened, and a message from FL at that very moment locked the whole engine: the
  window stayed open on "Reconnecting" for good. The MIDI library at fault is gone on Windows;
  FruityLang now talks to Windows directly.
- **If the engine ever stops all the same, the window starts it again** by itself within a minute,
  with your song and what you had just changed.
- **Changes in FL keep arriving after an undo.** Undoing to before FL last opened the song, or
  editing in the second it was being opened, made FruityLang watch the wrong project file. A song
  that is already out of step repairs itself.
- **The tempo dial sounds like a sub**: soft, deep and round under each step, deeper every ten.
- **Hold the number in the dial and move the mouse** up to go faster, down to go slower. Shift for
  tenths.
- **Add a channel shows the plugins' front panels**, instruments and VSTs, and so does adding an
  effect, with the ones a mix needs first.
- **Mute and solo on every mixer strip.** They go to FL, into the project file, and come back when
  you mute a track in FL.
- **Each genre has its own balance**: levels, room on the snare, echo and reverb on the lead. They
  used to share one.
- Arrangements keep to lengths a DJ can mix: 4, 8, 16, 24 or 32 bars, not 6, 10 or 12 (rap verses
  may be 12). Short, medium and long always land in their range, and club drops stay at least 16.
- Changing the tempo while a loop session runs restarts the loop at the new tempo.
- Scrolling a step's velocity can be undone by itself.
- "Keep what you just played" no longer hides behind a notice.
- A take where the microphone heard nothing is refused, not kept.
- While the computer's keys play notes, hold Shift for the shortcuts.
- The tempo box ignores what isn't a number, and shows the limit when you go past it (10 to 522).
- A MIDI file in 3/4, or one that changes tempo, says so when it's placed.
- Big songs stay quick when Claude or a script makes many edits at once.
- Every API error is a sentence, including the ones for malformed requests.
- Looking for updates no longer depends on GitHub's hourly limit.

### 0.9.0 · Arrangements, devices and a loop session (2026-12-20)

- **Every genre click makes a different arrangement.** The new Arrange page in the side panel has
  shuffle (any, short, medium or long), forms to copy, and sections you can drag, repeat, double,
  halve, shuffle, rename, remove or loop. A song can hold several arrangements, like FL's own:
  open, copy, new, rename, delete.
  - **Hear five new ones** loads five arrangements into FL together, so you jump between them
    instantly. Then press **Use** on the one you like.
  - Claude can arrange too, with a new `song_arrange` tool.
- **How released tracks are really arranged**, for all 13 genres. House, techno, trance, drum and
  bass, rap, dancehall and synth-pop are measured on over 1,300 released tracks whose sections were
  marked by hand: how many are built each way, section lengths in bars, and a track to listen to.
  Click one to arrange your song like it. Where nobody has measured a genre (drill, lo-fi,
  afrobeats, amapiano) it says so and shows what producers' guides say.
- **A tempo dial.** Click the BPM: turn it, scroll, type, tap it in (T), or pick a genre's tempo. A
  light goes round once a bar. It clicks like a good knob (Settings, Dial clicks, to turn it off).
- **VST windows, effects and audio clips open inside FruityLang**, live, and take the mouse. They
  slide in from the left and minimize to a tab in the side panel or into the bottom rack.
- **Devices**: a rack along the bottom (D) shows a sound's instrument and effects left to right,
  with knobs, on/off, presets, fold and add effect, plus the opened sounds you pick and play.
- **Play any sound with the computer's keyboard** in every view. The icon is top left.
- **Loop 4, 8, 16, 32 or 64 bars** on the playlist, or drag the loop on the ruler.
- **Loop session** on the Record tab: a loop of 1 to 16 bars where each go becomes a layer (keys,
  MIDI keyboard or microphone). The side panel becomes pads of the channel rack. Put it on the
  playlist when it's good.
- **The Record tab's mixer remembers.** The track you pick stays picked for the next take, the last
  take isn't moved along with it, and each strip says which sounds go there. A moment of FL being
  busy no longer empties the list.
- Fixed: mixer names read from a project saved in FL landed one track too low.
- Fixed: the top bar and side panel fit the smallest window again.
- No more command windows left open by background processes.

### 0.8.2 · What you change in FL changes here (2026-12-19)

- **FL Studio and FruityLang stay in step, both ways.** Rename a channel, move a fader, change the
  tempo, tick a step, draw a note, drag or mute a clip, bend an automation, add or remove a channel:
  it shows up in the Studio by itself, within a second or three. It also works while the song plays.
  - Names, levels and the tempo are read from FL live. For notes, clips and automation, FL saves
    FruityLang's own project file in a quiet moment and only the differences are brought in, so
    changes you made in the Studio meanwhile stay. Ctrl+Z in the Studio takes one back.
  - A project of your own is never saved for you. Bring it in once; after that, each time you save
    it in FL, the Studio follows.
  - Audio clips and automation that only FL has are shown on the playlist, striped.
  - When FL has another project open, the Studio offers to bring it in.
- Muted clips and tracks are muted in FL too, instead of being left out.
- Fixed: a sound added to a song with automation could take the automation's place in FL. Deleted
  automation now also goes away in FL.

### 0.8.1 · Right-click to mute (2026-12-19)

- **Right-click a clip** or automation on the playlist to mute it, and again to bring it back.
  **Hold** the right button for its menu. Claude can mute them too. Muting a track now silences its automation as well.
- `fruity update` no longer ends with an error after it has installed the update. Updating to this
  version from an older one with that command can still show it once; the update is in all the same.

### 0.8.0 · Record, and a smooth side panel (2026-12-19)

- **Record** is a sixth view with one big button. Sing or play, stop, and the take is on the
  playlist with its own mixer track. Space records and stops. Play it, record it again or undo it
  from the line under the button.
  - **Microphone**: takes are cut exactly on the beat, allowing for how late your speakers and
    microphone are. **Match timing** measures that once. Quiet takes are brought up, and it says
    when you're too loud. Kept as WAV files in `~/FruityLang/Samples/Recordings`.
  - **Instrument**: play any channel in FL with your computer's keys (FL's own layout), a MIDI
    keyboard or the mouse. It lands as notes you can edit, tidied to 1/16, 1/8 or as you played.
    If you weren't recording, **Keep what you just played** still has it.
  - **Metronome** and a **count-in** of one or two bars, with the song playing behind you.
  - **The song along the bottom**: click a track to record from that bar, or drag over bars to
    record exactly those. A take never covers a clip: it moves to the next free track.
  - **The mixer comes up from below** in place of the tracks: pick a strip and the sound goes
    there. It works for the instrument, the next take, or the take that just landed.
- **Full screen** beside Export, or F11.
- **The side panel** slides in and out in one smooth movement and the page follows it, without
  jumps or redraws halfway.
- The song's tempo is set in FL before recording. Patterns can be up to 256 bars long.

### 0.7.0 · Updates, an installer, and the tube (2026-12-19)

- **Updates** in Settings. FruityLang looks at its GitHub releases when it opens and every few
  hours, and offers a newer one. It downloads it, checks its fingerprint, makes sure it starts,
  swaps it in and reopens with your song. `fruity update` does the same; `fruity update
  <FruityLang.exe>` installs a build straight from a file. `tools/release.py` publishes one.
- **Installer.** The "Install FruityLang" folder has everything for a new PC. It finds FL Studio on
  any drive and Claude Code however it was installed, adds what's missing, and connects FL. Remove
  it from Windows' own app list.
- **Settings**: updates, start with Windows, where FL is, what's connected.
- **Hide the side panel** with the tab on its edge (or B).
- **CRT mode** is now a whole tube: a ripple from the middle turns the interface into small falling
  green code, with scanlines, a vignette and curved glass. Everything keeps its place and works.
  The rain lands on each panel, runs along its outline and drips off the bottom; a panel that opens
  or moves draws its outline again. Switching it off folds the picture into a dot, leaves black,
  and the plain interface flickers back on.
- **Plugins/VSTs** is a fifth view: a wall of every instrument and effect you have, each shown as its
  real front panel. Pick one and it goes on the stage with its presets; add it, or drag it. The
  pictures come from FL's own files and the makers' sites, and are saved once on your PC.
- **Add plugin**: drop in a .vst3, .dll, .fst or .zip, with a picture if you like. Any plugin's
  picture can be changed. VSTs that FL hasn't scanned yet are shown, with a button to FL's scanner.
- **Add channel** under the last channel: audio clips (filter by kicks, snares, 808s, loops...),
  instruments, VSTs, or a file from your PC. Changing a sound uses the same picker.
- **Fill every x steps**: right-click a channel, or the step to start from. Shift left and right too.
  A right-click on a step used to erase it; now a click does that.
- **More grid sizes**: 1 to 32 bars, and 1/2 to 1/64 notes.
- The Studio now remembers its view settings between runs.
- Fixed: the background service could fail to start if something was reading its address file.

### 0.6.0 · Whole songs, in FL's own playlist (2026-12-18)

- **Real FL projects.** FruityLang now writes `.flp` files itself (docs/flp-format.md), which gets
  round what FL's scripting API can't do: playlist clips, chords and long notes, adding
  instruments and effects, automation clips. **Open in FL** loads the song, and it plays from FL's
  own playlist.
- **Export** MP3, WAV, OGG and FLAC, rendered by FL. FL has to close while it renders; it asks
  first and reopens after.
- **Four views** with their own prompt: Playlist (for the whole song), Channel rack, Piano roll
  and Mixer. Ctrl+Tab flips between them (Windows keeps Alt+Tab for itself), or press 1 to 4.
- **13 genres** that write a whole song: drums, bass, chords, lead, a mix and an arrangement.
- **Snap to grid** in the playlist: a magnet (G) with bar, half bar, beat, half beat and step
  grids. Shift while dragging does the opposite, and one button snaps every clip.
- **Change any channel's sound** from the rack: arrows step through similar sounds or the synth's
  presets, the swap button opens a list to hear and pick from. `fruity load <sound> -c 2`.
- **Claude is only for the prompt.** Everything else works without Claude Code, and so do prompts
  like "make a trance song in A minor at 138". A missing Claude no longer reads as a setup problem,
  and tempo changes are kept while FL is closed.
- **Effects, VSTs and automation**: add, remove and turn any control of any plugin.
- **Key**: move the song to any key, or its relative, on a circle of fifths that rings the
  original in green. Notes move, tonal samples are re-pitched at the same length, drums stay.
- **Songs**: "recreate ..." looks for your own MIDI or recording and turns it into editable notes.
  Without one, Claude looks up key, tempo and chords and writes its own melody over them.
- **Free sounds**: CC0 pools that download when you use them.
- **CLI**: `ask, new, genres, open, export, songs, key, pitch, find, notes, plugins, params, edit,
  sounds, load`. API and MCP have the same.
- The Studio is its own window only: it never falls back to a browser.
- Claude always runs on your Claude subscription. API keys in the environment are ignored, and no
  cost is shown.
- FL script 0.6.0: plugin controls, mixer strips, project info and save.
- Fixed: a clip cut short at its end played its whole pattern in FL; it now stops where you cut it.
- Fixed: the rack follows when a song changes from outside the window; FL asking whether to save
  is now explained; a loopMIDI port that silently stops passing messages is found, with a Repair button
  (`fruity setup --repair`); undo can tell FL projects apart (FL scripts never see the project's
  name, so it's read from FL's window); a wrong name no longer reads as a bug.

### 0.5.0 · Say it, see it, hear it (2026-12-18)

- **Prompt** (Ctrl+K): a single box hovering over the playlist, with suggestions and commands.
  Progress streams in, changed clips light up, and "Take it back" reverses a whole request.
  Follow-ups keep the conversation. Simple commands run instantly, without Claude.
- **One exe, no commands**: the Studio window opens at once, starts the daemon and loopMIDI,
  installs the FL script, wires FL's settings, and replaces a daemon left from an older version.
- **Notes**: patterns hold a pitch per step, with a note editor. MIDI files become patterns and
  clips, matched to FL channels by name. Audio files dropped from Explorer load into FL.
- **Analysis**: key, energy per bar, live mixer levels, and what the song needs next.
- **API**: `studio/edit`, `studio/analysis`, `studio/midi`, `library/import`, `system/*`,
  `assistant/cancel|revert|forget`. MCP: `studio_edit`, `studio_analyze`.
- FL script 0.5.0: step pitches and live mixer levels.
- Claude runs with FruityLang's tools only (no files, shell or plugins), gets the song with the
  request, and is sent your words on stdin, not the command line.
- Fixed: channel mute, solo, volume and mixer insert from the Studio never reached FL; dragging a
  clip lost the drag after one step; previewing a synth left its note ringing; a damaged song file
  was silently overwritten.

### 0.4.0 · FruityLang Studio, API v1, Claude integration (2026-12-15)

**Added**
- **FruityLang Studio** (`fruity studio`; double-clicking `FruityLang.exe` opens it): an
  AMOLED-black window with an optional CRT filter.
  - Playlist: drag patterns onto lanes, move, resize, Alt-drag copy, Ctrl+D duplicate.
  - Step sequencer: click or drag to paint, right-click to erase, scroll to set velocity.
  - Sound library: FL's synths, about 4,000 channel presets and samples. Drag a sound onto
    the channel rack, or onto a channel to replace it.
  - Live in FL: plays through FL as you edit, with a live playhead; tempo, mute, volume,
    and opening a plugin's window in FL.
  - Undo/redo.
- **Live pattern player**: FL plays the arrangement through a double-buffered 2-bar
  "FruityLang Live" pattern (FL's API can't place playlist clips).
- **Samples and presets into FL**: a running FL opens channel presets passed to FL64.exe as
  new channels. Samples get a generated Sampler preset that points at the file.
- **API v1**: REST under `/api/v1` and a realtime WebSocket `/api/v1/live`. See docs/api.md.
- **Claude**:
  - `fruity mcp` is an MCP server with 14 tools over the open FL project; `.mcp.json` is added.
  - The Studio's "Ask Claude" bar runs your Claude Code session, limited to FruityLang's tools.
- `fruity connect [--watch]`: ports, daemon, wait for FL and link, in one command.
- FL script 0.3.0: `live.prepare`, `steps.write`, `channels.show_editor`; `channels.list` now
  reports `muted` and `volume`.

**Fixed**
- The daemon's WebSocket never worked: the `websockets` library was missing.
- The exe's daemon no longer opens a console window.

### 0.3.0 · Production-ready exe, automatic connection to FL 21 (2026-12-15)

**Added**
- **Zero-touch setup** (`fruity setup`, or the exe's first run): installs the script, adds the
  loopMIDI ports and starts loopMIDI, and writes FL 21's MIDI settings (backed up first). See D24.
- **Auto-connect**: start FL and FruityLang links by itself. If the loopMIDI ports vanish, the
  daemon starts loopMIDI again (at most every 30 s).
- `fruity autostart on|off|status`: start FruityLang at login.
- Doctor check "FL MIDI settings", with the exact fix.
- Exe: icon and version info (product, version, Image-Line disclaimer); `--start-daemon`;
  single-instance daemon; daemon log rotation (1 MB, one old copy).

**Fixed (found in real FL)**
- **FL hung on connect.** FL 21 pairs the script's input with the same-named output and gives
  that output the script's port if it has none, so replies looped into FL's own input and the
  6-frame hello reply deadlocked FL. Setup now parks that output on its own port (199).
  Script 0.2.2 gives the matching hint.
- `fruity setup` no longer fails just because FL is closed (setup needs it closed).

### M2.1 · Real FL, FL detection, standalone exe (2026-11-30)

First run against real FL Studio 21: Producer Edition v21.2.2 build 3914, **scripting API 30**,
loopMIDI 1.0.16 on Windows 10. Real FL turned up seven bugs FakeFL couldn't, all fixed:

**Fixed (found in real FL)**
- **FL's Python has no `__future__`**, so the script crashed on load. Removed from the FL-side
  files; the lint now forbids it and also unquoted `X | Y` annotations, which fail on 3.9.
- **Back-to-back multi-frame requests froze FL.** Every plan bigger than one frame did this.
  Frames are now paced 4 ms apart (D20); 128-step plans run in ~0.3 s.
- **A routing loop froze FL.** FL put both loopMIDI outputs on one port, so the script answered
  its own pongs forever. Pong is now type 6, the script ignores its own frames, and its hint names
  the port to fix (D21).
- **The playhead position read as 0 in song mode** (it's relative to song length). It's now read
  with `arrangement.currentTime`.
- **`fruity rec` opens FL's "What would you like to record?" dialog**, which blocks the script.
  The CLI now says how to stop FL asking.
- **One-file exe daemon lost its files** when the launching CLI exited (D23).
- **Windows console:**
  - `--json` crashed on cp1252 consoles (now ASCII-escaped)
  - `…` printed as `?`
  - the console prompt swallowed backslashes in paths and tripped on a piped BOM
- Also: "(already set)" no longer appears for play, stop and goto.

**Added**
- **FL detection** (`fruitylang.flproc`, D22): `status` says "FL Studio isn't running" instead of
  timing out. The daemon watches for FL and links up by itself when FL starts, even minimised,
  and drops the link when FL quits.
- **`dist/FruityLang.exe`** (`tools/build_exe.py`, D23):
  - double-click: a console that starts the daemon, waits for FL and gives a `fruity>` prompt
  - with arguments: the CLI
  - with `--daemon`: the daemon itself
- `fruity setup` finds FL's folder from FL's own registry entry
  (`HKCU\Software\Image-Line\Shared\Paths`). Its steps now include **Refresh device list**, which
  FL needs before it lists a newly installed script.
- The daemon answers unexpected errors in JSON, with details in `~/FruityLang/run/daemon.log`.

**Verified in real FL** (manual test plan, sections 1–2)
- Link, latency 0.9–1.0 ms, and doctor all ✓. Transport, tempo (REC event) and goto work.
- Every write op works on its own. A 33-step plan ran in 94 ms inside FL and showed correctly:
  names, colours, routing, −3 dB faders, stereo width, markers and playlist tracks.
- **Colours are 0xRRGGBB**: orange, purple and blue showed as intended (D18 settled).
- `fruity undo` used FL's undo, then fixed 20 values FL's undo missed. FL's undo did remove the
  markers.

**Tests:** 412 passing. New ones cover FL detection, the watcher, the launcher, frame pacing and
the routing loop.

**Known issues**
- A force-closed FL loses MIDI-settings changes. Close FL normally once after setup so it saves
  the routing.
- FL's undo history count sometimes doesn't grow after a plan, so `undo` falls back to
  FruityLang's own steps, and markers then stay.
- A one-file exe command takes ~1.3 s (unpacking each time); the source install takes ~0.3 s.

### M2 · Ops, DSL, daemon, journal and undo (2026-11-30)

Built on the architecture chosen by measurement before M2 ([docs/architecture.md](docs/architecture.md),
decisions D8–D14).

**Added**
- **Every v1 op** in `device_FruityLang.py` 0.2.0: transport, mixer (volume in dB by bisection,
  pan, mute, solo, name, colour, routing, arm, stereo separation, plugin params), channels (list,
  name, colour, volume, pan, routing, select, mute, solo, step grid with per-step pitch and
  velocity, note preview), patterns, playlist tracks, markers (add, jump by name or tick), UI
  windows, undo points, API version and project title.
  - Ops are **absolute**: no toggles on the wire. Every write skips FL when nothing would change
    and returns the value it replaced (`before`) (D13).
  - **`plan.run`** runs up to 128 steps in one callback under one FL undo point and stops at the
    first failure. **`project.snapshot`** gives the compiler the project's channels, mixer,
    playlist and undo position. **`general.undo`** is FL's own undo, refused if the history moved.
- **Op registry** (`ops/registry.py`): a pydantic argument model, `describe()`, plan-card label and
  inverse rule per op. Tests keep the registry, the script's handlers and the capability table
  identical, and check that every FL function the script calls is in the API matrix.
- **The FruityLang DSL** ([docs/dsl.md](docs/dsl.md)):
  - a Lark LALR grammar; parse errors carry a caret and "did you mean" (D11)
  - `check` reports every problem in one pass, and flags ops above the linked FL's API
  - `fmt` gives a canonical layout and keeps `//` comments (D15)
  - `bind` claims existing channels, because FL can't create them, and says exactly how many to
    add when there are too few (D12)
- **Executor**: batches of 64 steps, one FL undo point per plan, and automatic compensation when a
  step fails, so FL is never left half-changed (D10).
- **Journal** (SQLite, `~/FruityLang/journal.db`) and **undo**:
  - FL's own undo is used first, but only if nothing happened in FL since our plan
  - then every value still different from `before` is fixed
  - scoped to the current daemon session and FL project (D14, D17)
- **`fruityd`**, the daemon (FastAPI on 127.0.0.1, token auth): `/rpc` for the CLI, and `/ws`
  streaming state for the Deck. It owns the MIDI ports (D9), and the CLI starts it on demand.
  `--fake` runs a persistent FakeFL with a 10-channel demo project, so fake state now lasts between
  commands.
- **CLI**:
  - a stdlib-only fast path, ~240 ms here, down from 1.1 s (D8); Typer + Rich load only for help,
    doctor and setup
  - new commands: `run [--dry-run] [-v]`, `check`, `fmt [--check]`, `undo`, `history`,
    `mixer <n> vol|pan|mute|solo|name|color|route|mono|width|arm`,
    `ch [<name|n> color|rename|mute|solo|vol|pan|route|select|note]`, `op <name> key=value…`,
    `ops`, `daemon status|start|stop`
  - `doctor` measures latency inside the daemon
- **FakeFL** now models channels, the mixer (including a dB curve), patterns, 500 playlist tracks,
  markers, plugins, step grids and FL's undo history. FL-undo coverage is configurable (all, names,
  none), because FL 21's real behaviour is unverified.
- `examples/trap-starter.fruity` in canonical format, and `docs/dsl.md`. Protocol, architecture,
  decisions (D15–D19) and manual test plan section 2 (16 steps) are updated.

**Tests:** 396 passing (157 → 396). Coverage 92% overall: dsl 94–100%, ops 97–98%, bridge
95–99%, journal 100%, daemon engine 90%. New:
- the **golden test** (M2 acceptance): `trap-starter.fruity` compiles to the expected 63-step plan,
  and running it on FakeFL produces the expected project snapshot (`tests/golden/`)
- every write op is applied, inverted, and checked to be restored exactly; running the inverse
  again changes nothing
- undo under all three FL-undo coverages, after a user edit, across sessions and projects
- DSL errors with positions and suggestions, fmt idempotence, binding rules
- the daemon over HTTP and WebSocket, plus one test that drives a **real `fruityd` subprocess**
  through the fast CLI

**Found and fixed while testing**
- Undoing `goto` didn't restore pattern/song mode. `set_position` now returns and accepts the mode.
- Undoing a step-grid write didn't restore per-step velocity or pitch.
- `undo` could reach a plan from before a daemon restart, whose `before` values describe another
  state. Undo is now scoped (D17).
- A full fsync per journal commit doubled every command's time (D19).
- On Windows, a venv's `python.exe` is a launcher, so the daemon's pid never matched the pid we
  spawned. The CLI now matches the daemon's address card by start time.

**Not done / known issues**
- **Not run against real FL yet**: manual test plan sections 1 and 2.
- **Unverified FL behaviour**, each with a manual test:
  - colour format, 0xRRGGBB vs 0xBBGGRR (2.4, D18)
  - what FL's Ctrl+Z reverts after a script plan (2.7)
  - how long a 64-step batch blocks FL's UI (2.3)
  - marker jump-by-name (2.11)
- **CLI startup ~240 ms** on this machine, against the < 200 ms target (D8 breakdown; manual test
  2.16 records other machines).
- Part statements (`use`, `prog`, `follow`, `motif`…) are parsed and checked but **pending until
  M3**. `key` and `swing` are recorded for the music engine.
- Markers can't be removed except by FL's own undo (no delete API).
- `patterns.set_length` and playlist clips remain unsupported (API gaps; Lane B/C).

### M1 · Bridge (2026-11-29)

**Added**
- **Wire protocol** (`fruitylang.bridge.wire`, [docs/protocol.md](docs/protocol.md)). SysEx frames
  `F0 7D 46 4C …`, 8-to-7 packing, chunks of ≤ 240 bytes, 14-bit request ids, and reassembly. A
  built-in JSON codec takes over when FL's interpreter has no `json`. One py3.9-compatible file serves
  both the daemon and FL (decision D5).
- **`device_FruityLang.py`** with a fixed handler registry and no eval/exec:
  - ops: `hello`, `transport.play/stop/record/set_tempo/set_position/set_loop_mode/get_state`,
    `ui.set_hint`, each validating its args
  - `ready`/`bye` events, ping/pong, and state pushes throttled to ≤ 20 Hz
  - "FruityLang connected" in FL's hint bar on handshake
  - only our SysEx frames are handled, so other controllers keep working
- **`BridgeClient`**:
  - 2 s timeouts; read ops retried once, writes never re-sent
  - handshake with version negotiation; refuses ops the script doesn't know, or that this API
    version can't run (from the capability table)
  - heartbeat that marks the link stale after 3 missed beats
  - recovers from script reloads and FL restarts, and reopens ports after a timeout
- **`RtMidiTransport`**: loopMIDI ports on Windows (matched by name, ignoring Windows' index
  suffix), and virtual ports elsewhere.
- **FakeFL**: an in-memory FL that loads the *real* device script against stand-in FL modules. It
  offers only functions that exist in the stubs, so API gaps like the missing tempo setter show up
  (decision D6).
- **`fruity` CLI** (Typer + Rich, Pulp tokens):
  - commands: `status`, `play`, `stop`, `rec [--off]`, `tempo`, `goto <bar[.beat[.tick]]>`,
    `doctor`, `setup [--fl-dir] [--wait]`, `version`
  - `--json`, `--timeout`, and `--fake` (or `FRUITY_FAKE=1`) to use FakeFL
  - errors are one line plus one fix
  - ASCII fallback for consoles that can't print ✓ ● ✗ (found on this machine's cp1252 console)
- **`fruity setup`**: finds FL's user data folder (registry Documents path, OneDrive, `~/Documents`,
  or `FRUITY_FL_USER_DIR`) and installs both files into `Settings/Hardware/FruityLang/`. Changed files
  are backed up to `~/FruityLang/backups/<time>/` first. It then prints the MIDI Settings checklist
  and runs doctor.
- **`fruity doctor`** checks, each with an exact fix: MIDI library, ports, FL folder, script
  installed and current, handshake, script version, latency (target ≤ 50 ms), and capabilities.
- `docs/manual-test-plan.md` section 1: 17 real-FL steps. Section 0 is now folded into them.
- `tools/sync_fl.py`. The FL-side lint now allows sibling imports and `__future__`, and also lints
  `wire.py`.

**Tests:** 239 passing. Bridge coverage: wire 98%, client 97%, rtmidi transport 99%, FakeFL 96%.
Round trips cover:
- the handshake, each op and its validation
- chunked requests and state push and throttling
- capability gating at API 7, and protocol mismatch
- timeouts (writes not re-sent, reads retried), recovery after FL freezes, after a script reload,
  and after the heartbeat goes stale
- FL without `json`, a missing `fruity_wire.py`, and garbage frames
- the transport, through a stand-in rtmidi module

**Verified**
- FakeFL's `midi` constants match the stubs. This caught a wrong guess: `HW_Dirty_LEDs` is 256.
- Every fake FL function exists in the stubs, and the device callbacks' signatures match them.
- On this machine, doctor found FL's user folder on `G:\` through the registry (Documents is
  redirected). There is no loopMIDI port here yet, so the doctor run stops at "ports".

**Not done / known issues**
- **Not run against real FL yet.** That's `docs/manual-test-plan.md` section 1; it needs loopMIDI.
- **CLI startup is about 1.1 s, not < 200 ms** (decision D8, options listed there).
- `device.midiOutSysex` is typed `str` in the stubs, but the script passes `bytes`, as working
  scripts do. Confirmed by manual test 1.6.
- `mixer.getCurrentTempo()` units are unverified. The script accepts BPM or milli-BPM
  (manual test 0.8).
- `--fake` starts a fresh FakeFL for each command, so state doesn't persist between commands.
- On macOS, the M1 CLI needs IAC buses. Virtual ports die when the CLI exits (decision D7).
- `# url=` in the device script is a placeholder (`fruitylang.invalid`) until there's a public page.

### M0 · Ground truth (2026-11-29)

**Added**
- Repo scaffold following PROMPT.md §3: `core/` (uv project `fruitylang` with empty sub-packages),
  `fl/`, `app/`, `templates/`, `docs/`, `examples/`, `tools/`.
- Tooling: uv, ruff (repo-wide `ruff.toml`), pyright strict, pytest + coverage, and a GitHub Actions
  CI matrix (Windows, macOS, Linux).
- `fruitylang.ops.capabilities`: a machine-readable table with 51 rows: the 48 v1 ops from §4, plus the SysEx send, the optional safe-to-edit check and Lane B note writing. Each row has its lane,
  status (native / fallback / unsupported), min API version, the FL functions it uses and its strategy.
- `docs/fl-api-matrix.md`, generated from that table.
- `tests/test_capabilities.py`, which checks every FL function and callback named in the table
  against `fl-studio-api-stubs` 37.0.1 (it must exist, with a matching "since API version" tag).
  It also checks that every §4 op has a row and that the matrix doc isn't stale.
- `tools/check_fl_side.py`: a lint for FL-side code. It requires Python 3.9 grammar, allows only FL
  modules plus a small stdlib list, requires `json` to be imported behind `try/except ImportError`,
  and forbids `eval`/`exec`.
- `docs/decisions.md`, `docs/ideas.md`, `docs/manual-test-plan.md` (seeded).

**Verified** (against fl-studio-api-stubs 37.0.1)
- Of the 48 §4 ops, 43 have a native FL function, and all of them run at API ≤ 12. Only the optional
  `general.safe_to_edit` check needs more (API 29).
- 3 ops use a documented fallback:
  - tempo: REC event `REC_Tempo`
  - jump to marker: journal ticks + `setSongPos`, or relative `jumpToMarker`
  - project title: parse `ui.getProgTitle`
- 2 ops aren't in the API and go to other lanes: pattern length, and playlist clips (Lane C).
- `OnDirtyChannel` needs API 16, not 1; below that the bridge falls back to `OnRefresh`.

**Not verified yet**
- Which API version FL 21.2.x reports (neither the stubs nor the manual map FL releases to API
  versions). Recorded as step 0.1 of the manual test plan.
- Which stdlib modules FL's embedded interpreter ships (the device script will vendor a JSON codec).
- How `findFirstNextEmptyPat` behaves in real FL (its `x`/`y` args are undocumented).
