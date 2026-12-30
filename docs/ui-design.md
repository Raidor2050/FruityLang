# Studio design

What the Studio looks like, why, and what the research behind it said.

## The idea

Four views of one song, one prompt that follows you. Say what you want, and the answer lands as
music you can drag. There is no chat transcript to scroll.

| Part | Rule |
| --- | --- |
| Prompt | A single pill, bottom centre, open by default (Ctrl+K). In the playlist it directs the whole song; in the rack, piano roll and mixer it works on that part. |
| Views | Playlist, Channel rack, Piano roll, Mixer. Ctrl+Tab flips to the last one, hold it to choose. |
| Reply | Two short sentences, with **Take it back**. Never the place where the result lives. |
| Sounds | One column: genres, free pools, samples, synths, effects. Everything in it can be dragged. |
| Motion | One spring for everything, so things land rather than stop. Nothing moves without a reason, and reduced motion is respected. |
| Colour | True black and warm white. Colour belongs to the music. Tangerine marks what you can act on, green means original or linked. |
| Type | Bahnschrift, on every Windows 10/11 PC: nothing to download. |
| CRT | Scanlines and a slight glow as glass over the whole window. C turns it off. |

## What the research said, and what we did with it

- **Chat suits creative work badly**: it is linear and wordy, and makes it hard to go back or try
  something else ([PromptCanvas](https://arxiv.org/html/2506.03741v1)). So the result goes on the
  canvas, not in a conversation.
- **People don't want long back-and-forth with a creation tool.** Adobe found this with Express
  and moved to short commands ([Adobe Design](https://adobe.design/ideas/behind-the-design-adobe-express-ai-assistant)).
  So Claude acts on a request instead of asking questions first.
- **Direct manipulation keeps the flow; prompting breaks it**
  ([Adobe Design](https://adobe.design/ideas/you-can-t-describe-your-way-to-great-design)).
  So anything Claude makes can be dragged, painted and undone by hand, and simple commands
  ("tempo 128", "mute kick") run at once without Claude.
- **Ground the assistant in fresh state, make edits atomic and reversible, explain them plainly**:
  the design of [DAWZY](https://arxiv.org/html/2512.03289), a language assistant for REAPER that
  users rated above neutral for usability and control. So each request carries the current song,
  edits apply all or nothing, and one click takes a whole request back.
- **Constraint is a feature**: Teenage Engineering describes as little design as possible, with
  simple geometry and few colours ([Designwanted](https://designwanted.com/teenage-engineering-creating-design-perspective)).
- **A command prompt belongs inside the instrument**: Orca opens one with Ctrl+K
  ([Orca](https://github.com/hundredrabbits/Orca)).

These came from search summaries of the sources, not a full read of each paper. We have run no
user study of our own.

## Make: the questions, and the orange that asks them (0.42.0)

What the research said about guiding people, and what became of it:
- **Doing teaches, reading doesn't.** Walkthroughs that react to what you do are finished far more often than tours of tooltips. So each answer
  makes something you hear at once, on the tab where it lives, and nothing has to be clicked "next".
- **One question per page, back keeps the answers, always a way out.** (The government design systems of the UK and the US agree on this.)
  The dots go back to any step, × puts the pill away for good, and the Make tab goes on from there.
- **People want to steer music made for them part by part.** One part at a time, with "another one", and moods in plain words, felt more like
  their own song than a whole one at a press. Hence drums, chords, bass, tunes in turn, and always the choice to play it yourself.
- **A character is a state machine, not a film.** Simple shapes, a few numbers (eyes, mouth, tilt, leaf) that swim from any mood to any other on
  springs, idle life (breathing, blinking, looking around), and one clear reaction to each answer. `web/orb.js`, about 0.04 ms a frame.
- The pill has a strip of its own at the top: everything under it moves down, so it never covers what you need. While it is there the
  "next idea" button is away: two voices giving advice at once is one too many.

## Tried and dropped

A full-width prompt in 60 px type with a line that rippled on every hit. It looked distinctive
and got in the way: the prompt took a third of the window from the playlist.
