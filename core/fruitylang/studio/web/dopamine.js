// Dopamine's own face (see LY_OWN in suite.js): Ask finds or builds a sound from a few answers, Play has the
// eight big knobs, Build opens the whole synth, Why says what the studies found and what nobody knows.
// Every knob still goes through lyTurn or dpSet, so it is heard, saved with the song and can be undone.
"use strict";

// ── what the presets are tagged with ─────────────────────────────────────
// Made from the engine's tags.json: {"Preset name": {traits, feel, energy, bright, move, length, job}}.
// A preset that is missing here is judged from its group and knobs instead (dpGuess).
/* TAGS START */
const DP_TAGS = {
  "Goosebumps": {traits: ["bloom", "sweet"], feel: ["dreamy", "warm"], energy: 3, bright: 3, move: 2, length: "long", job: ["chords", "air"]},
  "Slow Sunrise": {traits: ["bloom", "build"], feel: ["warm", "powerful"], energy: 3, bright: 3, move: 3, length: "long", job: ["chords", "moment"]},
  "Velvet Cloud": {traits: ["soft", "sweet"], feel: ["calm", "warm"], energy: 1, bright: 1, move: 1, length: "long", job: ["chords", "air"]},
  "Honey Light": {traits: ["sweet", "bloom"], feel: ["warm", "happy"], energy: 2, bright: 3, move: 2, length: "long", job: ["chords"]},
  "Wide Horizon": {traits: ["space", "bloom"], feel: ["dreamy", "calm"], energy: 2, bright: 3, move: 3, length: "long", job: ["air", "chords"]},
  "Held Breath": {traits: ["build", "edge"], feel: ["tense", "dreamy"], energy: 4, bright: 3, move: 4, length: "long", job: ["moment", "chords"]},
  "Everything at Once": {traits: ["bloom", "sweet"], feel: ["happy", "powerful"], energy: 4, bright: 4, move: 3, length: "long", job: ["chords", "moment"]},
  "Old Film Glow": {traits: ["home", "soft"], feel: ["nostalgic", "warm"], energy: 2, bright: 2, move: 2, length: "long", job: ["chords"]},
  "Northern Veil": {traits: ["space", "sweet"], feel: ["dreamy"], energy: 2, bright: 4, move: 4, length: "long", job: ["air"]},
  "Pillow Fort": {traits: ["close", "soft"], feel: ["calm", "warm"], energy: 1, bright: 2, move: 1, length: "long", job: ["chords"]},
  "Glass Garden": {traits: ["sweet", "shine"], feel: ["calm", "dreamy"], energy: 2, bright: 3, move: 3, length: "long", job: ["air", "chords"]},
  "Warm Rain": {traits: ["soft", "close"], feel: ["calm", "nostalgic"], energy: 1, bright: 2, move: 2, length: "long", job: ["air"]},
  "Tidal Heart": {traits: ["bloom", "bounce"], feel: ["powerful", "dreamy"], energy: 3, bright: 3, move: 4, length: "long", job: ["chords", "beat"]},
  "Last Train Home": {traits: ["bloom", "home"], feel: ["nostalgic", "calm"], energy: 2, bright: 2, move: 2, length: "long", job: ["chords", "air"]},
  "Sugar Pop": {traits: ["shine", "sweet"], feel: ["happy", "playful"], energy: 4, bright: 3, move: 3, length: "short", job: ["melody", "beat"]},
  "Bubble Wrap": {traits: ["bounce", "surprise"], feel: ["playful", "happy"], energy: 3, bright: 2, move: 4, length: "short", job: ["beat", "melody"]},
  "Raindrop Kiss": {traits: ["shine", "space"], feel: ["calm", "dreamy"], energy: 2, bright: 3, move: 2, length: "medium", job: ["melody"]},
  "Rubber Grin": {traits: ["bounce", "shine"], feel: ["playful"], energy: 4, bright: 3, move: 4, length: "short", job: ["melody", "beat"]},
  "Marble Run": {traits: ["surprise", "shine"], feel: ["playful", "happy"], energy: 3, bright: 4, move: 4, length: "short", job: ["melody", "beat"]},
  "Citrus Zest": {traits: ["edge", "shine"], feel: ["powerful", "playful"], energy: 5, bright: 5, move: 3, length: "short", job: ["melody"]},
  "Lucky Coin": {traits: ["shine", "surprise"], feel: ["happy", "playful"], energy: 4, bright: 4, move: 3, length: "medium", job: ["melody", "moment"]},
  "Skipping Stones": {traits: ["space", "bounce"], feel: ["calm", "playful"], energy: 2, bright: 2, move: 4, length: "medium", job: ["melody", "air"]},
  "Nylon Daydream": {traits: ["sweet", "home"], feel: ["warm", "calm"], energy: 2, bright: 3, move: 1, length: "medium", job: ["melody", "chords"]},
  "Hop Skip": {traits: ["bounce", "shine"], feel: ["happy"], energy: 4, bright: 3, move: 4, length: "short", job: ["beat", "melody"]},
  "Paper Lantern": {traits: ["shine", "sweet"], feel: ["warm", "dreamy"], energy: 2, bright: 2, move: 2, length: "medium", job: ["melody", "chords"]},
  "Neon Mallet": {traits: ["shine", "bounce"], feel: ["playful", "powerful"], energy: 4, bright: 4, move: 3, length: "short", job: ["melody", "beat"]},
  "Secret Handshake": {traits: ["surprise", "bounce"], feel: ["playful", "tense"], energy: 3, bright: 3, move: 4, length: "short", job: ["beat", "melody"]},
  "Confetti": {traits: ["bounce", "surprise"], feel: ["happy", "playful"], energy: 5, bright: 5, move: 5, length: "short", job: ["beat", "moment"]},
  "Sunroof Open": {traits: ["sweet", "shine"], feel: ["happy", "powerful"], energy: 5, bright: 5, move: 2, length: "long", job: ["melody", "chords"]},
  "Wind It Up": {traits: ["build", "edge"], feel: ["tense", "powerful"], energy: 4, bright: 4, move: 4, length: "long", job: ["melody", "moment"]},
  "Almost There": {traits: ["build", "bloom"], feel: ["happy", "dreamy"], energy: 3, bright: 3, move: 3, length: "long", job: ["melody"]},
  "Catch and Release": {traits: ["build", "space"], feel: ["tense", "dreamy"], energy: 3, bright: 3, move: 3, length: "long", job: ["melody"]},
  "Humming Wire": {traits: ["voice", "close"], feel: ["warm", "nostalgic"], energy: 2, bright: 2, move: 3, length: "long", job: ["melody"]},
  "Open Mouth": {traits: ["voice", "edge"], feel: ["playful", "powerful"], energy: 4, bright: 3, move: 4, length: "long", job: ["melody"]},
  "Whistle Home": {traits: ["voice", "home"], feel: ["nostalgic", "calm"], energy: 2, bright: 2, move: 3, length: "long", job: ["melody"]},
  "Bitten Lip": {traits: ["edge", "deep"], feel: ["powerful", "tense"], energy: 5, bright: 3, move: 2, length: "long", job: ["melody"]},
  "Hot Wire": {traits: ["edge", "shine"], feel: ["powerful", "playful"], energy: 5, bright: 4, move: 4, length: "long", job: ["melody", "moment"]},
  "Bright Idea": {traits: ["shine", "bounce"], feel: ["happy", "playful"], energy: 4, bright: 4, move: 3, length: "medium", job: ["melody"]},
  "Trampoline": {traits: ["bounce", "sweet"], feel: ["playful", "happy"], energy: 4, bright: 3, move: 5, length: "long", job: ["melody", "beat"]},
  "Plot Twist": {traits: ["surprise", "voice"], feel: ["tense", "playful"], energy: 3, bright: 4, move: 4, length: "long", job: ["melody", "beat"]},
  "Velvet Hammer": {traits: ["deep", "shine"], feel: ["warm", "powerful"], energy: 3, bright: 2, move: 1, length: "long", job: ["bass"]},
  "Floor Hug": {traits: ["deep", "soft"], feel: ["warm", "calm"], energy: 2, bright: 1, move: 1, length: "long", job: ["bass"]},
  "Warm Engine": {traits: ["deep", "edge"], feel: ["powerful", "warm"], energy: 3, bright: 2, move: 3, length: "long", job: ["bass"]},
  "Deep End": {traits: ["deep", "space"], feel: ["calm", "dreamy"], energy: 2, bright: 1, move: 2, length: "long", job: ["bass", "air"]},
  "Round Table": {traits: ["deep", "home"], feel: ["nostalgic", "warm"], energy: 2, bright: 2, move: 1, length: "medium", job: ["bass"]},
  "Jelly Bounce": {traits: ["bounce", "deep"], feel: ["playful", "happy"], energy: 4, bright: 2, move: 4, length: "short", job: ["bass", "beat"]},
  "Side to Side": {traits: ["bounce", "deep"], feel: ["playful", "powerful"], energy: 4, bright: 2, move: 5, length: "long", job: ["bass", "beat"]},
  "Slap Happy": {traits: ["bounce", "shine"], feel: ["happy", "playful"], energy: 4, bright: 3, move: 3, length: "short", job: ["bass", "beat"]},
  "Growl and Grin": {traits: ["edge", "bounce"], feel: ["powerful", "tense"], energy: 5, bright: 3, move: 5, length: "long", job: ["bass", "beat"]},
  "Chewed Wire": {traits: ["edge", "deep"], feel: ["powerful", "tense"], energy: 5, bright: 3, move: 3, length: "long", job: ["bass"]},
  "Pressure Rise": {traits: ["build", "deep"], feel: ["tense", "powerful"], energy: 4, bright: 2, move: 4, length: "long", job: ["bass", "moment"]},
  "Sunday Kitchen": {traits: ["home", "sweet"], feel: ["warm", "nostalgic"], energy: 2, bright: 3, move: 2, length: "medium", job: ["chords", "melody"]},
  "Faded Photo": {traits: ["home", "close"], feel: ["nostalgic", "dreamy"], energy: 2, bright: 2, move: 3, length: "medium", job: ["chords"]},
  "Front Room Organ": {traits: ["home", "sweet"], feel: ["warm", "happy"], energy: 3, bright: 3, move: 3, length: "long", job: ["chords"]},
  "Upright Memory": {traits: ["home", "shine"], feel: ["nostalgic", "calm"], energy: 2, bright: 2, move: 1, length: "medium", job: ["chords", "melody"]},
  "Honeycomb Keys": {traits: ["sweet", "shine"], feel: ["happy", "warm"], energy: 3, bright: 3, move: 2, length: "medium", job: ["chords"]},
  "Milk and Sugar": {traits: ["sweet", "home"], feel: ["happy", "calm"], energy: 3, bright: 2, move: 2, length: "medium", job: ["chords"]},
  "Soft Landing": {traits: ["soft", "sweet"], feel: ["calm", "warm"], energy: 1, bright: 1, move: 1, length: "medium", job: ["chords", "melody"]},
  "Cotton Keys": {traits: ["soft", "home"], feel: ["calm", "dreamy"], energy: 1, bright: 1, move: 2, length: "medium", job: ["chords", "air"]},
  "Under the Blanket": {traits: ["close", "soft"], feel: ["warm", "calm"], energy: 1, bright: 1, move: 1, length: "medium", job: ["melody", "chords"]},
  "Crystal Tines": {traits: ["shine", "sweet"], feel: ["dreamy", "happy"], energy: 3, bright: 4, move: 2, length: "medium", job: ["chords", "melody"]},
  "Rollerskates": {traits: ["bounce", "shine"], feel: ["happy", "playful"], energy: 4, bright: 3, move: 4, length: "short", job: ["beat", "chords"]},
  "Happy Feet": {traits: ["bounce", "sweet"], feel: ["happy", "playful"], energy: 3, bright: 3, move: 5, length: "short", job: ["beat", "melody"]},
  "Mirror Rain": {traits: ["bounce", "space"], feel: ["dreamy", "happy"], energy: 3, bright: 4, move: 5, length: "short", job: ["beat", "air"]},
  "Jumping Beans": {traits: ["bounce", "surprise"], feel: ["playful"], energy: 5, bright: 3, move: 5, length: "short", job: ["beat"]},
  "Night Drive": {traits: ["bounce", "home"], feel: ["nostalgic", "powerful"], energy: 4, bright: 3, move: 4, length: "short", job: ["beat", "bass"]},
  "Curious Machine": {traits: ["surprise", "bounce"], feel: ["playful", "tense"], energy: 3, bright: 4, move: 5, length: "short", job: ["beat"]},
  "Pinball": {traits: ["surprise", "shine"], feel: ["playful", "happy"], energy: 5, bright: 5, move: 5, length: "short", job: ["beat", "moment"]},
  "Hide and Seek": {traits: ["surprise", "voice"], feel: ["dreamy", "playful"], energy: 2, bright: 3, move: 5, length: "short", job: ["beat", "air"]},
  "Countdown": {traits: ["build", "bounce"], feel: ["tense", "powerful"], energy: 4, bright: 3, move: 5, length: "short", job: ["beat", "moment"]},
  "Frost Flower": {traits: ["shine", "sweet"], feel: ["dreamy", "calm"], energy: 2, bright: 4, move: 2, length: "medium", job: ["melody", "air"]},
  "Moonlit Box": {traits: ["shine", "home"], feel: ["nostalgic", "dreamy"], energy: 2, bright: 4, move: 2, length: "medium", job: ["melody"]},
  "Tiny Cathedral": {traits: ["shine", "space"], feel: ["calm", "dreamy"], energy: 2, bright: 3, move: 2, length: "long", job: ["melody", "moment"]},
  "Silver Spoon": {traits: ["shine", "surprise"], feel: ["happy", "playful"], energy: 3, bright: 5, move: 2, length: "medium", job: ["melody"]},
  "Lullaby Bells": {traits: ["sweet", "soft"], feel: ["calm", "warm"], energy: 1, bright: 2, move: 1, length: "medium", job: ["melody"]},
  "Ice in a Glass": {traits: ["close", "shine"], feel: ["playful", "calm"], energy: 2, bright: 5, move: 2, length: "short", job: ["melody", "beat"]},
  "Fingertip Chimes": {traits: ["close", "sweet"], feel: ["warm", "calm"], energy: 1, bright: 3, move: 2, length: "medium", job: ["melody"]},
  "Shooting Stars": {traits: ["surprise", "space"], feel: ["dreamy", "happy"], energy: 3, bright: 5, move: 4, length: "medium", job: ["moment", "melody"]},
  "Morning Voices": {traits: ["voice", "bloom"], feel: ["warm", "happy"], energy: 3, bright: 3, move: 2, length: "long", job: ["chords"]},
  "Rising Choir": {traits: ["bloom", "voice"], feel: ["powerful", "dreamy"], energy: 3, bright: 3, move: 3, length: "long", job: ["chords", "moment"]},
  "Paper Choir": {traits: ["voice", "home"], feel: ["nostalgic", "warm"], energy: 2, bright: 2, move: 2, length: "long", job: ["chords"]},
  "One Voice": {traits: ["voice", "close"], feel: ["warm", "nostalgic"], energy: 2, bright: 3, move: 3, length: "long", job: ["melody"]},
  "Light Through Glass": {traits: ["bloom", "sweet"], feel: ["dreamy", "calm"], energy: 2, bright: 4, move: 3, length: "long", job: ["air", "chords"]},
  "Swell of the Sea": {traits: ["bloom", "deep"], feel: ["powerful", "nostalgic"], energy: 4, bright: 2, move: 3, length: "long", job: ["chords", "moment"]},
  "Film Ending": {traits: ["bloom", "space"], feel: ["nostalgic", "powerful"], energy: 3, bright: 3, move: 2, length: "long", job: ["chords"]},
  "Silk Quartet": {traits: ["sweet", "home"], feel: ["warm", "calm"], energy: 2, bright: 3, move: 2, length: "long", job: ["chords", "melody"]},
  "Strings in a Barn": {traits: ["space", "bloom"], feel: ["powerful", "happy"], energy: 4, bright: 4, move: 2, length: "long", job: ["chords"]},
  "Golden Hour Brass": {traits: ["bloom", "edge"], feel: ["powerful", "warm"], energy: 5, bright: 3, move: 3, length: "long", job: ["chords", "moment"]},
  "Parade Coming": {traits: ["build", "bounce"], feel: ["happy", "tense"], energy: 4, bright: 3, move: 3, length: "long", job: ["melody", "moment"]},
  "Distant Horn": {traits: ["space", "home"], feel: ["nostalgic", "calm"], energy: 2, bright: 1, move: 1, length: "long", job: ["melody", "air"]},
  "Old Flute": {traits: ["home", "voice"], feel: ["nostalgic", "calm"], energy: 2, bright: 2, move: 3, length: "long", job: ["melody"]},
  "Floor Hum": {traits: ["deep", "soft"], feel: ["calm", "warm"], energy: 2, bright: 1, move: 1, length: "long", job: ["bass"]},
  "Soft Quake": {traits: ["deep", "build"], feel: ["powerful", "tense"], energy: 4, bright: 1, move: 2, length: "long", job: ["bass", "moment"]},
  "Resting Pulse": {traits: ["close", "deep"], feel: ["calm", "warm"], energy: 1, bright: 1, move: 3, length: "long", job: ["bass", "beat"]},
  "Long Grin 808": {traits: ["deep", "shine"], feel: ["powerful", "happy"], energy: 4, bright: 1, move: 1, length: "long", job: ["bass"]},
  "Knock Knock 808": {traits: ["deep", "bounce"], feel: ["powerful", "playful"], energy: 5, bright: 2, move: 1, length: "medium", job: ["bass", "beat"]},
  "Melted 808": {traits: ["deep", "edge"], feel: ["warm", "powerful"], energy: 4, bright: 2, move: 2, length: "long", job: ["bass"]},
  "Up We Go": {traits: ["build", "edge"], feel: ["tense", "powerful"], energy: 5, bright: 4, move: 5, length: "long", job: ["moment"]},
  "Deep Inhale": {traits: ["build", "voice"], feel: ["tense", "calm"], energy: 3, bright: 3, move: 3, length: "long", job: ["moment", "air"]},
  "Sparkle Drop": {traits: ["surprise", "shine"], feel: ["happy", "dreamy"], energy: 4, bright: 5, move: 5, length: "long", job: ["moment"]},
};
/* TAGS END */

// ── why: the studies, short. [who, year, how many, link] ─────────────────
const DP_WHY = [
  ["build", "The wait before the good part", 330, "In the seconds before a favourite moment the brain's reward system was already busy, and again at the moment itself. In club music the drop moved listeners more than the build-up.", "Eight people, with their own favourite music. In a newer study more tension did not mean a better peak.", [["Salimpoor and others", 2011, "8 people", "https://doi.org/10.1038/nn.2726"], ["Solberg and Dibben", 2019, "24 people", "https://eprints.whiterose.ac.uk/145911/1/Solberg%26Dibben2019.pdf"], ["Turrell and others", 2025, "34 people", "https://doi.org/10.1525/mp.2024.aa004"]]],
  ["bloom", "It swells and something new joins in", 20, "Chills gather around swells, new harmonies and changes of texture. A louder version of a swelling piece gave more chills, a brighter one fewer.", "A second piece showed no such effect. Many people never get chills.", [["Bannister", 2020, "40 people", "https://doi.org/10.1177/2059204320915654"], ["Bannister and Eerola", 2018, "24 people", "https://doi.org/10.3389/fpsyg.2018.02046"], ["de Fleurian and Pearce", 2021, "988 tracks", "https://doi.org/10.1177/20416695211024680"]]],
  ["surprise", "Mostly what you expect, then a wink", 280, "Chords pleased most when they surprised after a clear lead-up. Music that was neither too obvious nor too odd was liked best.", "This is about chords and tunes, not about the colour of a sound.", [["Cheung and others", 2019, "80,000 chords", "https://doi.org/10.1016/j.cub.2019.09.067"], ["Gold and others", 2019, "43 and 27 people", "https://doi.org/10.1523/JNEUROSCI.0428-19.2019"]]],
  ["bounce", "It makes you want to move", 45, "Drum beats with a medium amount of off-beat made people want to move most, and pleased them most. Too plain and too tangled both did worse.", "Ratings of drum loops, given online.", [["Witek and others", 2014, "66 people", "https://doi.org/10.1371/journal.pone.0094446"], ["Matthews and others", 2019, "201 people", "https://doi.org/10.1371/journal.pone.0204539"]]],
  ["deep", "Lows you feel", 260, "At a real concert, bass too low to notice made the crowd move 11.8 % more. Bass felt on the body made music more enjoyable.", "It needs speakers that move air. Moving more is not the same as enjoying more.", [["Cameron and others", 2022, "43 people", "https://doi.org/10.1016/j.cub.2022.09.035"], ["Hove and others", 2020, "22 and 18 people", "https://doi.org/10.1037/xge0000708"]]],
  ["sweet", "Clean, in tune, slowly shimmering", 50, "People tend to like sounds whose overtones line up, dislike fast beating, and like slow beating.", "Partly learned: it grows with years of playing music.", [["McDermott and others", 2010, "142 and 123 people", "https://doi.org/10.1016/j.cub.2010.04.019"], ["Marjieh and others", 2024, "4,272 people", "https://doi.org/10.1038/s41467-024-45812-z"]]],
  ["shine", "A clear touch and a natural ring", 190, "Notes with a sharp start that die away early were rated as more positive. Beeps that ring like a struck bell annoyed people less than flat ones.", "Ratings only. Less annoying is not the same as lovely.", [["McAdams and others", 2017, "40 people", "https://doi.org/10.3389/fpsyg.2017.00153"], ["Foley and others", 2022, "listening tests", "https://doi.org/10.1121/10.0010447"]]],
  ["edge", "A pinch of rough", 5, "A fast flutter in a sound, as in a scream, grabs attention at once. In two of three pieces, roughness rose together with felt chills.", "Rough alone warns of danger. It is spice, not the meal.", [["Arnal and others", 2015, "scans and listening tests", "https://doi.org/10.1016/j.cub.2015.06.043"], ["Bannister and Eerola", 2018, "24 people", "https://doi.org/10.3389/fpsyg.2018.02046"]]],
  ["voice", "Almost a voice", 350, "Tunes sung without words were remembered better than the same tunes on piano, banjo or marimba.", "They were liked less, though. Good for a hook, no promise of pleasure.", [["Weiss and others", 2012, "64 people", "https://doi.org/10.1177/0956797612442552"]]],
  ["close", "Small, soft and near", 300, "People who get tingles from quiet sounds named whispering (75 %) and crisp sounds (64 %) most, and found lower sounds work better.", "Only for people who get those tingles, and most of them said music gets in the way.", [["Barratt and Davis", 2015, "475 people", "https://doi.org/10.7717/peerj.851"], ["Barratt and others", 2017, "130 people", "https://doi.org/10.7717/peerj.3846"], ["Poerio and others", 2018, "two studies", "https://doi.org/10.1371/journal.pone.0196645"]]],
  ["home", "It feels like you know it", 30, "Nostalgia grew with memories and familiarity, and mixed joy with sadness. The more familiar music felt, the more it pleased.", "The memory is yours. A sound can only knock on the door.", [["Barrett and others", 2010, "226 people", "https://doi.org/10.1037/a0019006"], ["van den Bosch and others", 2013, "33 and 7 people", "https://doi.org/10.3389/fnhum.2013.00534"]]],
  ["space", "A place around it", 220, "The same orchestra moved listeners more with the sound of old shoebox-shaped halls, which are strong and send sound in from the sides.", "One piece of Beethoven, six halls.", [["Pätynen and Lokki", 2016, "two listening tests", "https://doi.org/10.1121/1.4944038"]]],
  ["soft", "Kind to the ears", 150, "The sounds people hated most, like a knife on glass, sit around 2,000 to 5,000 Hz. Flowing water and thunder were hated least.", "It shows what hurts, not what pleases.", [["Kumar and others", 2012, "13 people", "https://doi.org/10.1523/JNEUROSCI.1759-12.2012"]]],
].map(([id, name, hue, found, but, from]) => ({ id, name, hue, found, but, from }));
const dpWhy = (id) => DP_WHY.find(x => x.id === id);

// ── small helpers ────────────────────────────────────────────────────────
const dpClamp = (x, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, x)), dpMix = (a, b, t) => a + (b - a) * t, dpAny = (list) => list[Math.floor(Math.random() * list.length)], dpInk = (hue, a = 1, l = 66) => `hsl(${hue} 95% ${l}% / ${a})`;
const dpOf = (f) => f.dp || (f.dp = { q: 0, ans: {}, part: "waves", env: 0, lfo: 0, frame: 0, arm: 0, hold: 0, watch: [], anim: [] });
const dpKnob = (f, id) => f.p.params[f.p.at.get(id)], dpVal = (f, id) => (f.moving || {})[id] ?? lyNow(f, id);
const dpNames = (f, id) => { const k = dpKnob(f, id); return k.names || (k.names = k.list.split(",").map(x => x.trim())); }, dpAt = (f, id) => Math.round(dpVal(f, id) * (dpNames(f, id).length - 1)), dpName = (f, id) => dpNames(f, id)[dpAt(f, id)];
/** A knob's 0 to 1 as the real thing (seconds, Hz, …), and back. A list is by name. */
function dpReal(f, id) { const k = dpKnob(f, id), n = dpVal(f, id); return k.kind === "exp" ? k.lo * (k.hi / k.lo) ** n : k.kind === "cube" ? k.lo + (k.hi - k.lo) * n ** 3 : k.kind === "int" ? Math.round(k.lo + (k.hi - k.lo) * n) : k.lo + (k.hi - k.lo) * n; }
function dpTo(f, id, v) {
  const k = dpKnob(f, id); if (k.list) { const names = dpNames(f, id), i = names.indexOf(String(v)); return Math.max(0, i) / Math.max(1, names.length - 1); }
  return dpClamp(k.kind === "exp" ? Math.log(Math.max(1e-9, v) / k.lo) / Math.log(k.hi / k.lo) : k.kind === "cube" ? Math.cbrt(Math.max(0, (v - k.lo) / (k.hi - k.lo))) : (v - k.lo) / (k.hi - k.lo));
}
/** Many knobs at once, as one step to undo. */
function dpSet(f, sets, what = "several") {
  for (const [id, v] of Object.entries(sets)) { if (!f.p.at.has(id)) continue; delete (f.moving || {})[id]; if (Math.abs(v - lyBase(f.p, f.preset, id)) < 1e-4) delete f.knobs[id]; else f.knobs[id] = +v.toFixed(5); f.live.get(id)?.set(v); }
  f.touch = performance.now(); f.varied = null; lyName(f); f.kept({ knob: what });
}
/** Let it be heard: the demo on the stage, or one note in a song once the sound is there. */
function dpHear(f) {
  if (f.heard) return f.heard(); const d = dpOf(f), low = /Bass|Sub|808/.test(f.p.presets[f.preset].group), note = low ? 40 : 60; clearTimeout(d.note); if (d.on) f.key(d.on, 0);
  d.note = setTimeout(() => { d.on = note; f.key(note, 100); d.note = setTimeout(() => { f.key(note, 0); d.on = 0; }, 900); }, 320);
}
/** Pointer on a picture: `begin(x, y)` gives {move, end}, all 0 to 1. */
function dpDrag(node, begin) {
  node.style.touchAction = "none"; node.addEventListener("pointerdown", (e) => {
    if (e.button) return; e.preventDefault(); const r = node.getBoundingClientRect(), at = (ev) => [dpClamp((ev.clientX - r.left) / r.width), dpClamp((ev.clientY - r.top) / r.height)], go = begin(...at(e)); if (!go) return; node.setPointerCapture(e.pointerId); go.move(...at(e));
    const mv = (ev) => go.move(...at(ev)), up = () => { node.removeEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) node.removeEventListener(k, up); go.end(); }; node.addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) node.addEventListener(k, up);
  });
}
/** Fills a slider's track up to its handle. */
const dpTrack = (i) => i.style.setProperty("--p", (i.value - i.min) / (i.max - i.min));
/** Draw again only when one of these knobs moved, an undo came or the size changed. */
const dpWatch = (f, cv, ids, draw) => dpOf(f).watch.push({ cv, ids, draw, key: "" });
const dpAnim = (f, cv, draw) => dpOf(f).anim.push({ cv, draw });
const dpShort = (name) => name.replace(/^(A|B|LFO \d|Filter \d|Arp|(Volume|Envelope \d)(?= (Attack|Decay|Sustain|Release|Curve))) /, "");
/** A list knob as a menu. */
function dpPick(f, id, cls = "") {
  const k = dpKnob(f, id), box = el("label", "dp-pick " + cls), s = el("select"); dpNames(f, id).forEach((n, i) => s.append(new Option(n, i))); s.title = k.says || k.name; s.ariaLabel = k.name;
  s.onchange = () => { lyTurn(f, id, +s.value / Math.max(1, s.length - 1), true); spring(box, [{ scale: .92 }, { scale: 1 }]); }; s.addEventListener("wheel", (e) => e.stopPropagation()); s.addEventListener("keydown", (e) => e.stopPropagation()); box.set = (v) => { s.selectedIndex = Math.round(v * (s.length - 1)); }; box.set(lyNow(f, id)); box.append(el("span", "", dpShort(k.name)), s); f.live.set(id, box); return box;
}
const dpCtl = (f, id) => { if (dpKnob(f, id).list) return dpPick(f, id); const n = lyMade(f, id), t = $(":scope > span", n); if (t) t.textContent = dpShort(t.textContent); return n; }, dpRow = (f, ids, cls = "") => { const r = el("div", "dp-row " + cls); r.append(...ids.map(id => dpCtl(f, id))); return r; };
function dpSeg(items, on, take) { const seg = el("div", "ly-seg dp-seg"); items.forEach(([k, t, tip]) => { const b = btn(t, k === on ? "on" : "", () => { [...seg.children].forEach(x => { x.classList.toggle("on", x === b); x.ariaPressed = x === b; }); take(k); }, tip); b.ariaPressed = k === on; b.dataset.k = k; seg.append(b); }); return seg; }
const dpIn = (nodes, gap = 28) => queueMicrotask(() => nodes.forEach((n, i) => spring(n, [{ opacity: 0, transform: "translateY(3cqw) scale(.86)" }, { opacity: 1, transform: "none" }], { ms: 560, delay: i * gap })));

// ── the little living drawings on the cards ──────────────────────────────
function dpLine(g, w, h, fn, ink, wide = 2) { g.strokeStyle = ink; g.lineWidth = wide; g.lineJoin = g.lineCap = "round"; g.beginPath(); for (let i = 0; i <= 60; i++) g.lineTo(w * (.06 + .88 * i / 60), h * (.5 - .42 * fn(i / 60))); g.stroke(); }
function dpDot(g, x, y, r, hue, a = 1) { g.fillStyle = dpInk(hue, a * .22); g.beginPath(); g.arc(x, y, Math.max(0, r * 2.1), 0, 7); g.fill(); g.fillStyle = dpInk(hue, a, 72); g.beginPath(); g.arc(x, y, Math.max(0, r), 0, 7); g.fill(); }
const dpHash = (n) => { const x = Math.sin(n * 127.1 + 11.7) * 43758.5453; return x - Math.floor(x); }, dpRing = (g, x, y, r, ink, wide = 2) => { g.strokeStyle = ink; g.lineWidth = wide; g.beginPath(); g.arc(x, y, Math.max(0, r), 0, 7); g.stroke(); };
const dpSun = (g, w, h, t, c, up, rays) => { const x = w / 2, y = h * (1.02 - up * .55), r = h * .17; for (let i = 0; i < rays; i++) { const a = i / rays * 6.283 + t * .3, s = r * (1.5 + .2 * Math.sin(t * 3 + i)); g.strokeStyle = dpInk(c, .8); g.lineWidth = 2; g.beginPath(); g.moveTo(x + Math.cos(a) * s, y + Math.sin(a) * s); g.lineTo(x + Math.cos(a) * s * 1.4, y + Math.sin(a) * s * 1.4); g.stroke(); } dpDot(g, x, y, r, c, .35 + up * .65); };
const DP_ART = {
  melody: (g, w, h, t, c) => { const y = (x) => .5 * Math.sin(x * 7 + 1) + .3 * Math.sin(x * 15); dpLine(g, w, h, y, dpInk(c, .3)); for (let i = 0; i < 6; i++) { const x = (i + .5) / 6, d = Math.max(0, 1 - Math.abs(((t * .45) % 1.2) - x) * 7); dpDot(g, w * (.06 + .88 * x), h * (.5 - .42 * y(x)) - d * h * .1, h * (.045 + .04 * d), c, .45 + .55 * d); } },
  chords: (g, w, h, t, c) => { for (let i = 0; i < 3; i++) { const p = .5 + .5 * Math.sin(t * 1.6 - i * .7); g.fillStyle = dpInk(c + i * 22, .3 + .6 * p); g.beginPath(); g.roundRect(w * (.2 - p * .04), h * (.2 + i * .22), w * (.6 + p * .08), h * .14, h * .07); g.fill(); } },
  bass: (g, w, h, t, c) => { for (let i = 3; i >= 0; i--) dpLine(g, w, h, x => (.75 - i * .06) * Math.sin(x * 7 - t * 2 - i * .18) * Math.sin(x * 3.1416), dpInk(c, i ? .16 : 1), i ? h * .16 : h * .05); },
  beat: (g, w, h, t, c) => { for (let i = 0; i < 7; i++) { const v = Math.abs(Math.sin(t * 3.2 + i * [0, 1.9, .8, 2.4, 1.2, 2.9, .4][i])) ** 2, tall = h * (.12 + .62 * v); g.fillStyle = dpInk(c + i * 5, .4 + .6 * v); g.beginPath(); g.roundRect(w * (.14 + i * .105), h * .86 - tall, w * .075, tall, w * .02); g.fill(); } },
  air: (g, w, h, t, c) => { for (let i = 0; i < 6; i++) { const x = (dpHash(i) + t * .02 * (1 + dpHash(i + 9))) % 1.2 - .1; dpDot(g, w * x, h * (.25 + .5 * dpHash(i + 4) + .06 * Math.sin(t * .7 + i)), h * (.07 + .1 * dpHash(i + 2)), c + i * 9, .3); } },
  moment: (g, w, h, t, c) => { const p = (t * .4) % 1; for (let i = 0; i < 9; i++) { const x = i / 9; if (x > p) break; g.strokeStyle = dpInk(c, .3 + x * .7); g.lineWidth = 2 + x * 4; g.beginPath(); g.moveTo(w * (.12 + x * .62), h * (.8 - x * .5)); g.lineTo(w * (.12 + x * .62), h * .84); g.stroke(); } if (p > .86) dpRing(g, w * .78, h * .36, h * (p - .86) * 2.6, dpInk(c, 1 - (p - .86) * 7), 4); else dpDot(g, w * .78, h * .36, h * .03 * (1 + p), c, p); },
  happy: (g, w, h, t, c) => { const b = Math.abs(Math.sin(t * 2.6)), y = h * (.72 - .42 * b); g.save(); g.translate(w / 2, y); g.scale(1 + (b < .2 ? .25 - b : 0), 1 - (b < .2 ? .25 - b : 0)); dpDot(g, 0, 0, h * .15, c); g.restore(); g.fillStyle = dpInk(c, .3 * (1 - b) + .08); g.beginPath(); g.ellipse(w / 2, h * .9, w * .12 * (1.4 - b * .7), h * .025, 0, 0, 7); g.fill(); },
  calm: (g, w, h, t, c) => { for (let i = 0; i < 4; i++) dpLine(g, w, h, x => .55 - i * .36 + .07 * Math.sin(x * 6 + t * .7 + i), dpInk(c, .9 - i * .2), 2.5); },
  dreamy: (g, w, h, t, c) => { for (let i = 0; i < 14; i++) dpDot(g, w * dpHash(i + 20), h * dpHash(i + 41), h * .014 * (1.4 + Math.sin(t * 1.5 + i * 2)), c + 30, .7); const x = w * (.5 + .05 * Math.sin(t * .5)), y = h * .48; dpDot(g, x, y, h * .19, c, .9); g.fillStyle = "#000"; g.beginPath(); g.arc(x + h * .09, y - h * .04, h * .165, 0, 7); g.fill(); },
  warm: (g, w, h, t, c) => { const p = .5 + .5 * Math.sin(t * 1.3); for (let i = 5; i > 0; i--) { g.fillStyle = dpInk(c - i * 4, .13 + .03 * p, 55); g.beginPath(); g.arc(w / 2, h / 2, h * (.08 + i * (.065 + .008 * p)), 0, 7); g.fill(); } dpDot(g, w / 2, h / 2, h * .1, c + 10); },
  powerful: (g, w, h, t, c) => { for (let i = 0; i < 4; i++) { const p = (t * .8 + i / 4) % 1; dpRing(g, w / 2, h / 2, h * .5 * p, dpInk(c, 1 - p), 2 + 8 * (1 - p)); } dpDot(g, w / 2, h / 2, h * (.08 + .04 * (1 - (t * 3.2) % 1)), c); },
  tense: (g, w, h, t, c) => { const k = .5 + .5 * Math.sin(t * .9); dpLine(g, w, h, x => (.2 + k * .6 * x) * (Math.asin(Math.sin(x * (22 + 30 * x) + t * 5)) / 1.571), dpInk(c), 2.5); },
  playful: (g, w, h, t, c) => { for (let i = 0; i < 3; i++) { const b = Math.abs(Math.sin(t * (2.2 + i * .5) + i)); dpDot(g, w * (.3 + i * .2) + Math.sin(t + i) * w * .03, h * (.78 - .5 * b), h * (.1 - i * .015), c + i * 70); } },
  nostalgic: (g, w, h, t, c) => { for (const [x, r] of [[.36, .17], [.64, .13]]) { dpRing(g, w * x, h * .46, h * r, dpInk(c, .9), 3); for (let i = 0; i < 3; i++) { const a = t * 1.4 + i * 2.094; dpDot(g, w * x + Math.cos(a) * h * r * .55, h * .46 + Math.sin(a) * h * r * .55, h * .022, c); } } g.strokeStyle = dpInk(c, .45); g.lineWidth = 2; g.beginPath(); g.moveTo(w * .36, h * .63); g.quadraticCurveTo(w * .5, h * (.86 + .02 * Math.sin(t * 2)), w * .64, h * .59); g.stroke(); },
  dark: (g, w, h, t, c) => dpSun(g, w, h, t, c, .12, 0), mellow: (g, w, h, t, c) => dpSun(g, w, h, t, c, .45, 7), bright: (g, w, h, t, c) => dpSun(g, w, h, t, c, .95, 11),
  sparkling: (g, w, h, t, c) => { for (let i = 0; i < 12; i++) { const s = Math.max(0, Math.sin(t * 2.4 + i * 2.7)) ** 3 * h * .11, x = w * (.1 + .8 * dpHash(i + 3)), y = h * (.14 + .72 * dpHash(i + 60)); g.strokeStyle = dpInk(c + i * 5, .95, 80); g.lineWidth = 2; g.beginPath(); g.moveTo(x - s, y); g.lineTo(x + s, y); g.moveTo(x, y - s); g.lineTo(x, y + s); g.stroke(); } },
  short: (g, w, h, t, c) => { const p = (t * .9) % 1; dpLine(g, w, h, x => (x < p ? 1 : .25) * Math.exp(-x * 11) * Math.sin(x * 60), dpInk(c), 3); }, medium: (g, w, h, t, c) => { const p = (t * .55) % 1; dpLine(g, w, h, x => (x < p ? 1 : .25) * Math.exp(-x * 3.4) * Math.sin(x * 52), dpInk(c), 3); },
  long: (g, w, h, t, c) => dpLine(g, w, h, x => Math.min(1, x * 5, (1 - x) * 5) * .7 * Math.sin(x * 46 - t * 3), dpInk(c), 3),
  still: (g, w, h, t, c) => dpLine(g, w, h, x => .5 * Math.sin(x * 19), dpInk(c), 3), gently: (g, w, h, t, c) => dpLine(g, w, h, x => (.45 + .15 * Math.sin(t * .9)) * Math.sin(x * 19 + Math.sin(t * .6)), dpInk(c), 3),
  lively: (g, w, h, t, c) => dpLine(g, w, h, x => (.5 + .35 * Math.sin(t * 3 + x * 4)) * Math.sin(x * 19 + 2 * Math.sin(t * 2)), dpInk(c + 20 * Math.sin(t)), 3), wild: (g, w, h, t, c) => { for (let i = 0; i < 3; i++) dpLine(g, w, h, x => .8 * Math.sin(x * (9 + 9 * Math.sin(t * 1.7 + i)) + t * 5) * Math.cos(x * 13 - t * 4 + i), dpInk(c + i * 45, .85), 2.5); },
  lift: (g, w, h, t, c) => { for (let i = 0; i < 6; i++) { const p = (t * .3 + i / 6) % 1; dpDot(g, w * (.5 + (.12 + .3 * p) * Math.sin(i * 2.4 + p * 2)), h * (.95 - .9 * p), h * (.03 + .05 * p), c + i * 12, 1 - p * .8); } },
  dance: (g, w, h, t, c) => { const b = Math.exp(-((t * 2) % 1) * 4); for (const r of [.4, .27, .13]) dpRing(g, w / 2, h / 2, h * (r + b * .05), dpInk(c + r * 90, .5 + b * .5), 3 + b * 5); dpDot(g, w / 2, h / 2, h * (.05 + b * .05), c); },
  wink: (g, w, h, t, c) => { const n = Math.floor(t * .7), odd = Math.floor(dpHash(n) * 5), j = Math.max(0, Math.sin(((t * .7) % 1) * 3.1416)); for (let i = 0; i < 5; i++) dpDot(g, w * (.18 + i * .16), h * (.6 - (i === odd ? j * .36 : 0)), h * .065, i === odd ? c + 80 * j : c, i === odd ? 1 : .5); },
  near: (g, w, h, t, c) => { for (let i = 0; i < 4; i++) { const p = (t * .35 + i / 4) % 1; g.strokeStyle = dpInk(c, 1 - p); g.lineWidth = 2.5; g.beginPath(); g.arc(w * .3, h / 2, h * (.1 + p * .5), -.8, .8); g.stroke(); } dpDot(g, w * .3, h / 2, h * .06, c); },
  home: (g, w, h, t, c) => { const x = w / 2, y = h * .46, s = h * .27; g.strokeStyle = dpInk(c, .9); g.lineWidth = 3; g.lineJoin = "round"; g.beginPath(); g.moveTo(x - s * 1.15, y); g.lineTo(x, y - s); g.lineTo(x + s * 1.15, y); g.moveTo(x - s * .85, y); g.lineTo(x - s * .85, y + s * 1.2); g.lineTo(x + s * .85, y + s * 1.2); g.lineTo(x + s * .85, y); g.stroke(); g.fillStyle = dpInk(c + 15, .65 + .25 * Math.sin(t * 2.1) * Math.sin(t * 3.7), 70); g.beginPath(); g.roundRect(x - s * .28, y + s * .3, s * .56, s * .56, 3); g.fill(); },
  float: (g, w, h, t, c) => { for (let i = 0; i < 5; i++) { const k = 1 - i * .18; g.strokeStyle = dpInk(c + i * 8, .9 - i * .16); g.lineWidth = 2; g.strokeRect(w / 2 - w * .4 * k, h / 2 - h * .4 * k, w * .8 * k, h * .8 * k); } dpDot(g, w * (.5 + .16 * Math.sin(t * .8)), h * (.5 + .1 * Math.sin(t * 1.1)), h * .06, c); },
}; DP_ART.sparkle = DP_ART.sparkling;

// ── ask ──────────────────────────────────────────────────────────────────
// Each answer: what it means in the tags, its words, its drawing's colour, and how to say it as a reason.
const DP_ASK = [
  { id: "job", ask: "What is it for?", short: "For", opts: [["melody", "A melody", 330, "made for melodies"], ["chords", "Chords", 265, "made for chords"], ["bass", "The bass", 225, "made for bass"], ["beat", "Rhythm", 40, "made for rhythm"], ["air", "Background", 185, "made to sit behind"], ["moment", "A big moment", 12, "made for a big moment"]] },
  { id: "feel", ask: "How should it feel?", short: "Feels", opts: [["happy", "Happy", 48], ["calm", "Calm", 200], ["dreamy", "Dreamy", 265], ["warm", "Warm", 24], ["powerful", "Powerful", 350], ["tense", "Tense", 5], ["playful", "Playful", 130], ["nostalgic", "Nostalgic", 34]] },
  { id: "bright", ask: "How bright?", short: "Light", opts: [[1, "Dark", 250, "dark", "dark"], [2, "Mellow", 28, "mellow", "mellow"], [4, "Bright", 48, "bright", "bright"], [5, "Sparkling", 185, "sparkling", "sparkling"]] },
  { id: "length", ask: "How long should a note last?", short: "Notes", opts: [["short", "Short and snappy", 320, "short"], ["medium", "In between", 280, "not too long"], ["long", "Long and held", 210, "long"]] },
  { id: "move", ask: "How much should it move?", short: "Moves", opts: [[1, "Hardly", 220, "steady", "still"], [2, "Gently", 190, "moves gently", "gently"], [4, "A lot", 90, "lively", "lively"], [5, "Wildly", 330, "wild", "wild"]] },
  { id: "wish", ask: "What should it do to you?", short: "So it", opts: [["lift", "Lift me up", 20], ["dance", "Make me move", 45], ["wink", "Surprise me a little", 280], ["near", "Come close", 300], ["home", "Feel like home", 32], ["sparkle", "Sparkle", 185], ["float", "Let me float", 215]] },
];
const DP_WISH = { lift: ["bloom", "build"], dance: ["bounce", "deep"], wink: ["surprise", "edge"], near: ["close", "voice"], home: ["home", "sweet"], sparkle: ["shine", "sweet"], float: ["space", "soft"] };
const dpOpt = (q, v) => q.opts.find(o => o[0] === v);

/** What a preset is, for the answers to be held against. */
function dpTag(p, n) { const memo = p.dpTags || (p.dpTags = []); if (memo[n]) return memo[n]; const g = dpGuess(p, n), t = DP_TAGS[p.presets[n].name] || {}; for (const k of Object.keys(t)) if (t[k] !== undefined && t[k] !== null) g[k] = Array.isArray(g[k]) && !Array.isArray(t[k]) ? [t[k]] : t[k]; return (memo[n] = g); }
function dpGuess(p, n) {
  const group = p.presets[n].group, at = (id) => (p.at.has(id) ? lyBase(p, n, id) : 0), is = lyWave(p, n).is, slow = at("e_a") > .35, tail = at("e_s") > .4 || at("e_r") > .45 || at("e_d") > .5;
  const [job, trait, feel] = { Basses: [["bass"], "deep", "powerful"], Subs: [["bass"], "deep", "warm"], 808: [["bass", "beat"], "deep", "powerful"], Plucks: [["melody", "beat"], "shine", "playful"], Leads: [["melody"], "sweet", "happy"], Keys: [["chords", "melody"], "home", "warm"], Bells: [["melody"], "shine", "dreamy"], Arps: [["beat"], "bounce", "playful"], Pads: [["chords", "air"], "bloom", "dreamy"], Choir: [["chords", "air"], "voice", "calm"], Strings: [["chords", "melody"], "bloom", "warm"], "Brass and Winds": [["melody", "chords"], "bloom", "powerful"], Effects: [["moment", "air"], "build", "tense"] }[group] || [["melody"], "sweet", "happy"];
  const wires = [1, 2, 3, 4, 5, 6].reduce((s, i) => s + (at(`m${i}_src`) ? Math.abs(at(`m${i}_amt`) - .5) * 2 : 0), 0); return { traits: [trait], feel: [feel], job, energy: 1 + Math.round(dpClamp(is[3]) * 4), bright: 1 + Math.round(dpClamp(is[0]) * 4), move: 1 + Math.round(dpClamp(wires / 1.4) * 4), length: slow || (tail && is[2] > .6) ? "long" : is[2] < .3 ? "short" : "medium" };
}
/** How well it fits, and why in plain words. */
function dpMatch(p, n, ans) {
  const t = dpTag(p, n), why = []; let s = -n * .0004; const q = (id) => DP_ASK.find(x => x.id === id), say = (id, v) => { const o = dpOpt(q(id), v); if (o) why.push(o[3] || o[1].toLowerCase()); };
  if (ans.job) { const i = t.job.indexOf(ans.job); if (i >= 0) { s += i ? 2 : 3; say("job", ans.job); } } if (ans.feel) { const i = t.feel.indexOf(ans.feel); if (i >= 0) { s += i ? 2 : 2.6; say("feel", ans.feel); } s += ans.feel === "calm" ? (t.energy <= 2) * .4 : ans.feel === "powerful" ? (t.energy >= 4) * .4 : 0; }
  for (const [id, most] of [["bright", 1.8], ["move", 1.5]]) if (ans[id]) { const off = Math.abs(t[id] - ans[id]); s += most * Math.max(-.4, 1 - off / 2.5); if (off <= 1) say(id, ans[id]); }
  if (ans.length) { const ways = ["short", "medium", "long"], off = Math.abs(ways.indexOf(t.length) - ways.indexOf(ans.length)); s += [1.6, .4, -1][off]; if (!off) say("length", ans.length); }
  let lean = t.traits[0]; if (ans.wish) { const i = t.traits.findIndex(x => DP_WISH[ans.wish].includes(x)); if (i >= 0) { s += i ? 1.7 : 2.6; lean = t.traits[i]; } } const text = why.join(", "); return { n, s, lean, why: text ? text[0].toUpperCase() + text.slice(1) : "The nearest there is" };
}
function dpBest(f) { const all = f.p.presets.map((_, n) => dpMatch(f.p, n, dpOf(f).ans)), out = [], seen = {}; while (out.length < 6 && all.length) { let b = 0; all.forEach((x, i) => { if (x.s - (seen[f.p.presets[x.n].group] || 0) * .7 > all[b].s - (seen[f.p.presets[all[b].n].group] || 0) * .7) b = i; }); const [x] = all.splice(b, 1), g = f.p.presets[x.n].group; seen[g] = (seen[g] || 0) + 1; out.push(x); } return out; }

function dpGo(f, q) { dpOf(f).q = q; lyPage(f, true); $(".dp-card, .dp-find", f.main)?.focus({ preventScroll: true }); }
const dpNext = (d) => { for (let k = 0; k < DP_ASK.length; k++) if (!(DP_ASK[k].id in d.ans)) return k; return DP_ASK.length; };
function dpAskPage(f) {
  const d = dpOf(f), done = d.q >= DP_ASK.length, trail = el("div", "dp-trail");
  DP_ASK.forEach((q, i) => { const got = q.id in d.ans, o = got && dpOpt(q, d.ans[q.id]), b = btn("", "dp-step" + (i === d.q ? " on" : "") + (got ? " got" : ""), () => dpGo(f, i), got ? `${q.ask} Change your answer` : q.ask); b.append(el("small", "", q.short), el("b", "", got ? (o ? o[1] : "Anything") : "?")); if (o) b.style.setProperty("--h", o[2]); trail.append(b); });
  if (Object.keys(d.ans).length) trail.append(btn("Start again", "dp-plain", () => { d.ans = {}; dpGo(f, 0); })); return [trail, ...(done ? dpFinds(f) : dpQuestion(f, DP_ASK[d.q]))];
}
function dpQuestion(f, q) {
  const d = dpOf(f), head = el("div", "dp-head"), grid = el("div", "dp-cards"), n = q.opts.length; grid.style.setProperty("--n", n > 4 ? Math.ceil(n / 2) : n); const take = (v) => { d.ans[q.id] = v; dpGo(f, dpNext(d)); };
  head.append(el("h3", "", q.ask), btn("Doesn't matter", "dp-plain", () => take(null)), btn("Surprise me", "dp-plain lit", () => { for (const x of DP_ASK) if (!(x.id in d.ans)) d.ans[x.id] = dpAny(x.opts)[0]; dpGo(f, DP_ASK.length); }, "Answers the rest for you, by chance"));
  const cards = q.opts.map((o) => { const b = btn("", "dp-card" + (d.ans[q.id] === o[0] ? " on" : ""), () => { squash(b); setTimeout(() => take(o[0]), still.matches ? 0 : 130); }), cv = el("canvas"), draw = DP_ART[o[4] || o[0]]; b.style.setProperty("--h", o[2]); b.append(cv, el("b", "", o[1])); if (draw) dpAnim(f, cv, (g, w, h, t) => draw(g, w, h, t, o[2])); return b; });
  grid.append(...cards); dpIn(cards, 45); return [head, grid];
}
/** The best six, buttons that bend the picked one, and the way out when none is right. */
function dpFinds(f) {
  const d = dpOf(f), head = el("div", "dp-head"), grid = el("div", "dp-finds"), more = el("div", "dp-more"), said = el("small", "dp-said"); said.ariaLive = "polite";
  const cards = dpBest(f).map((x) => { const s = f.p.presets[x.n], w = dpWhy(x.lean), b = btn("", "dp-find", () => { lyPick(f, x.n); dpHear(f); said.textContent = ""; for (const c of cards) c.classList.toggle("on", c === b); squash(b); }, `Hear ${s.name}`), cv = el("canvas"), text = el("div"); b.style.setProperty("--h", w ? w.hue : 330); b.dataset.n = x.n; text.append(el("b", "", s.name), el("small", "", s.group)); b.append(text, cv, el("p", "", x.why), el("i", "", w ? w.name : "")); dpWatch(f, cv, ["preset"], () => { b.classList.toggle("on", f.preset === x.n && !d.own); b.ariaPressed = f.preset === x.n; lyDrawWave(cv, f.p, x.n); }); return b; });
  head.append(el("h3", "", "These fit best. Click one to hear it"), btn("None of these: build it for me", "dp-plain lit", () => { dpInvent(f); d.own = true; [...grid.children].forEach(b => b.classList.remove("on")); said.textContent = "A new sound, made from your answers. Press again for another one, or shape it below"; spring(said, [{ scale: .8, opacity: 0 }, { scale: 1, opacity: 1 }]); }, "Sets the knobs from your answers, a little different every time"));
  more.append(el("b", "", "Make it more"), ...Object.entries(DP_MORE).map(([name, [tip, fn]]) => { const b = btn(name, "dp-plain", () => { const sets = fn(f); if (!Object.keys(sets).length) { said.textContent = `It can't get more ${name.toLowerCase()}`; return; } dpSet(f, sets, name); dpHear(f); squash(b); said.textContent = "Moved " + Object.keys(sets).filter(id => !/_(src|to)$/.test(id)).map(id => (/^m\d+_amt$/.test(id) ? "how far " + dpName(f, id.replace("amt", "to")) + " wanders" : dpKnob(f, id).name)).join(", "); }, tip); return b; }));
  grid.addEventListener("click", () => (d.own = false), true); grid.append(...cards); dpIn(cards, 40); return [head, grid, more, said];
}
/** Steps for knobs, only those that really move. */
function dpBy(f, moves) { const out = {}; for (const [id, by] of Object.entries(moves)) { const was = lyNow(f, id), v = dpClamp(was + by); if (Math.abs(v - was) > .004) out[id] = v; } return out; }
const DP_MORE = {
  Bright: ["More light on top", (f) => dpBy(f, lyNow(f, "bright") < .97 ? { bright: .14 } : { f_cut: .07, high: .06 })], Dark: ["Less on top", (f) => dpBy(f, lyNow(f, "bright") > .03 ? { bright: -.14 } : { f_cut: -.07, high: -.06 })],
  Soft: ["A slower, gentler start", (f) => dpBy(f, { e_a: .07, snap: -.2, drive: -.12, f_res: -.1, warm: .12 })], Punchy: ["A quicker, harder start", (f) => dpBy(f, { e_a: -.12, snap: .16, bounce: .14, glue: .1 })],
  Wide: ["More room to the sides", (f) => dpBy(f, { width: .1, a_wide: .2, chorus: .12 })], Long: ["Rings on", (f) => dpBy(f, { e_d: .07, e_r: .09, rev: .07 })], Short: ["Stops sooner", (f) => dpBy(f, { e_d: -.08, e_s: -.25, e_r: -.09, rev: -.07 })],
  Moving: ["Its tone starts to wander", (f) => { for (let i = 1; i <= 10; i++) if (/^LFO/.test(dpName(f, `m${i}_src`)) && dpName(f, `m${i}_to`) === "A Position") return dpBy(f, { [`m${i}_amt`]: lyNow(f, `m${i}_amt`) < .5 ? -.08 : .08 }); return dpWire(f, "LFO 2", "A Position", .25); }],
  Deep: ["More weight underneath", (f) => dpBy(f, { sub: .16, low: .08, anchor: .2 })], Rough: ["More bite", (f) => dpBy(f, { drive: .14, f_drive: .1 })], Clean: ["Less dirt", (f) => dpBy(f, { drive: -.2, f_drive: -.2, crush: -.3, noise: -.1 })], Rising: ["Light that grows while you hold", (f) => dpBy(f, { chills: .22 })], Sweet: ["Small bells, no edge", (f) => dpBy(f, { sweet: .22 })],
};

// ── build it for me ──────────────────────────────────────────────────────
/** A fresh sound from the answers: everything back to its start, then rules with some luck, inside safe ranges. */
function dpInvent(f) {
  const ans = { ...dpOf(f).ans }, r = (a, b) => a + Math.random() * (b - a), v = {}, wires = [], add = (id, by, most = 9) => (v[id] = Math.min(most, (v[id] || 0) + by)), wire = (src, to, amt) => { if (wires.length < 10) wires.push([src, to, amt]); };
  for (const q of DP_ASK) if (ans[q.id] === undefined || ans[q.id] === null) ans[q.id] = dpAny(q.opts)[0]; const low = ans.job === "bass", smooth = ans.job === "air" || (ans.job === "chords" && ans.length !== "short");
  Object.assign(v, { a_level: .72, a_pos: r(.15, .75), life: .12, anchor: .8, f_type: "Low 24", f_key: .3 });
  if (ans.job === "melody") Object.assign(v, { a_table: dpAny(["Electric", "Reed", "Opening", "Glass", "Strings", "Vowels", "Aurora"]), a_uni: dpAny([1, 1, 3, 5]), a_det: r(.12, .24), vib: r(.05, .2), vib_fade: r(.3, .7), mode: Math.random() < .35 ? "Legato" : "Poly", glide: r(.02, .07) });
  if (ans.job === "chords") Object.assign(v, { a_table: dpAny(["Strings", "Choir", "Opening", "Stack", "Electric", "Aurora", "Organ"]), a_uni: dpAny([3, 5, 7]), a_det: r(.14, .3), b_table: dpAny(["Glass", "Choir", "Opening", "Prism"]), b_level: r(.15, .32), b_oct: 1, b_pos: r(.2, .7), a_level: .62 });
  if (low) Object.assign(v, { a_table: dpAny(["Growl", "Squelch", "Pulse", "Fold", "Classic", "Opening"]), a_oct: -1, mode: "Mono", a_rand: 0, sub: r(.4, .65), a_uni: 1, anchor: 1, f_type: dpAny(["Ladder", "Low 24"]), f_env: r(.12, .3), g_d: r(.15, .4), glide: .03 });
  if (ans.job === "beat") Object.assign(v, { a_table: dpAny(["Glass", "Pulse", "Stack", "Digital", "Bells", "Electric"]), arp: dpAny(["Up", "Up and down", "As played"]), arp_rate: dpAny(["1/16", "1/8", "1/16"]), arp_oct: dpAny([1, 2, 2]), arp_gate: r(.35, .55), arp_swing: r(0, .25), delay: r(.12, .24), d_time: "1/8 dot" });
  if (ans.job === "air") Object.assign(v, { a_table: dpAny(["Aurora", "Choir", "Prism", "Ripple", "Vowels"]), a_uni: 5, a_det: r(.2, .35), rev: r(.35, .55), rev_size: .85, noise: r(.02, .07), noise_type: dpAny(["Air", "Breath", "Pink"]), a_level: .6 });
  if (ans.job === "moment") { Object.assign(v, { a_table: dpAny(["Stack", "Opening", "Growl", "Sync", "Aurora"]), a_uni: 7, a_det: r(.25, .4), tension: r(.35, .55), noise: .08, noise_type: "White", rev: r(.25, .4) }); wire("Hold", "Filter 1 Cutoff", r(.25, .45)); wire("Hold", "Noise", .2); wire("Hold", "A Position", r(.2, .4)); }
  const step = Math.max(1, Math.min(5, ans.bright)); v.f_cut = [0, 650, 1700, 3800, 9000, 16000][step] * r(.85, 1.2) * (low ? .55 : 1); v.bright = .5; if (step >= 5) v.high = 2; if (step >= 4) Object.assign(v, { mid: -2, mid_f: 3000 });  // kind to the ears where they are keenest
  Object.assign(v, ans.length === "short" ? { e_a: .001, e_d: r(.16, .36), e_s: 0, e_r: r(.12, .22), e_c: .3 } : ans.length === "medium" ? { e_a: smooth ? .04 : .003, e_d: r(.7, 1.3), e_s: .3, e_r: r(.3, .55), e_c: .2 } : { e_a: smooth ? r(.25, .9) : .012, e_d: 1.4, e_s: .85, e_r: smooth ? r(1.4, 2.6) : .6 }); if (ans.job === "moment") Object.assign(v, { e_a: Math.max(v.e_a, .02), e_s: Math.max(v.e_s, .8) });
  if (ans.move === 2) { Object.assign(v, { l1_shape: "Drift", l1_rate: r(.12, .3) }); wire("LFO 1", "A Position", r(.12, .22)); }
  if (ans.move === 4) { Object.assign(v, { l1_shape: dpAny(["Sine", "Triangle", "Fall"]), l1_sync: dpAny(["1/2", "1/4", "1/8 dot"]), l1_smooth: .3, l2_shape: "Sine", l2_rate: r(.3, .9) }); wire("LFO 1", "A Position", r(.25, .4)); if (!low) wire("LFO 2", "Pan", .22); }
  if (ans.move >= 5) { Object.assign(v, { l1_shape: "Random", l1_sync: dpAny(["1/8", "1/16", "1/8 dot"]), l1_smooth: .15, l2_shape: dpAny(["Fall", "Triangle"]), l2_sync: "1/4", l2_smooth: .15 }); wire("LFO 1", "A Position", r(.4, .6)); wire("LFO 2", "Filter 1 Cutoff", r(.12, .24)); }
  ({ happy: () => { add("sweet", .22); add("bounce", .15); }, calm: () => { v.e_a = Math.max(v.e_a, .02); v.f_cut *= .8; add("warm", .25); }, dreamy: () => { add("rev", .2, .6); add("chorus", .25); add("shimmer", .16); }, warm: () => { add("warm", .45); Object.assign(v, { drive_type: "Tube" }); add("drive", .08); }, powerful: () => { add("drive", .14); add("polish", .25); v.a_uni = low ? 1 : Math.max(5, v.a_uni || 1); add("rush", .15); }, tense: () => { add("tension", .3, .6); Object.assign(v, { b_table: v.b_table || v.a_table, b_level: Math.max(.25, v.b_level || 0), b_pos: v.a_pos, b_fine: r(9, 16) }); }, playful: () => { add("bounce", .35); Object.assign(v, { p_amt: low ? 5 : -3, p_time: .035 }); }, nostalgic: () => { add("chorus", .3); v.noise = Math.max(v.noise || 0, .035); v.noise_type = "Tape"; v.life = .4; v.high = -3; v.crush = .04; } })[ans.feel]();
  ({ lift: () => { add("chills", .4); wire("Hold", "A Level", .15); }, dance: () => { add("pump", .3); add("bounce", .2); if (!low) add("sub", .22); }, wink: () => { wire("Random", "A Position", .22); if (!low) wire("Random", "Pan", .3); v.life = Math.max(v.life, .25); }, near: () => { v.rev = (v.rev || 0) * .4; add("snap", .14); v.snap_tone = .25; if (!v.noise) Object.assign(v, { noise: .05, noise_type: "Breath" }); add("polish", .15); }, home: () => { add("warm", .15); add("chorus", .12); v.life = Math.max(v.life, .3); }, sparkle: () => { add("sweet", .3); add("snap", .12); v.snap_tone = .8; }, float: () => { if (!low) { add("space", .3); v.width = .68; } else add("space", .12); } })[ans.wish]();
  if (low) { v.rev = Math.min(v.rev || 0, .1); v.chorus = Math.min(v.chorus || 0, .15); } if (v.a_uni > 1 && !v.b_level) v.a_level = .66;
  const sets = {}; for (const k of f.p.params.slice(1)) sets[k.id] = k.def; for (const [id, x] of Object.entries(v)) if (f.p.at.has(id)) sets[id] = dpTo(f, id, x); wires.forEach(([src, to, amt], i) => { sets[`m${i + 1}_src`] = dpTo(f, `m${i + 1}_src`, src); sets[`m${i + 1}_to`] = dpTo(f, `m${i + 1}_to`, to); sets[`m${i + 1}_amt`] = dpTo(f, `m${i + 1}_amt`, amt); });
  dpSet(f, sets, "built"); f.flash = 1; dpHear(f);
}

// ── the wires: a source moves a knob ─────────────────────────────────────
const DP_AIM = (() => { const m = {}; for (const [a, A] of [["a", "A"], ["b", "B"]]) Object.assign(m, { [a + "_pos"]: A + " Position", [a + "_amt"]: A + " Warp", [a + "_level"]: A + " Level", [a + "_semi"]: A + " Pitch", [a + "_fine"]: A + " Pitch", [a + "_det"]: A + " Detune", [a + "_pan"]: A + " Pan" }); return Object.assign(m, { p_amt: "Pitch", sub: "Sub", noise: "Noise", f_cut: "Filter 1 Cutoff", f_res: "Filter 1 Resonance", f2_cut: "Filter 2 Cutoff", f2_res: "Filter 2 Resonance", f_drive: "Filter Drive", f2_drive: "Filter Drive", volume: "Volume", l1_rate: "LFO 1 Speed", l2_rate: "LFO 2 Speed", l3_rate: "LFO 3 Speed", e_d: "Decay", drive: "Drive", polish: "Polish", chorus: "Chorus", phaser: "Phaser", delay: "Echo", rev: "Reverb", shimmer: "Shimmer", width: "Width" }); })();
const DP_WIRES = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10], DP_WIRE_IDS = DP_WIRES.flatMap(i => [`m${i}_src`, `m${i}_to`, `m${i}_amt`]), dpHue = (src) => (src * 47 + 285) % 360, dpBoth = (name) => /^(LFO|Random|Key|Bright)/.test(name);
/** The wires in use: [{i, src, name, to, amt}]. */
const dpWires = (f) => DP_WIRES.map(i => ({ i, src: dpAt(f, `m${i}_src`), name: dpName(f, `m${i}_src`), to: dpName(f, `m${i}_to`), amt: dpVal(f, `m${i}_amt`) * 2 - 1 })).filter(x => x.src && x.to !== "Off");
/** The knobs for one more wire; the same pair again gets stronger. {} when all ten are taken. */
function dpWire(f, src, to, amt) {
  const have = dpWires(f).find(x => x.name === src && x.to === to); if (have) return { [`m${have.i}_amt`]: dpClamp((have.amt + Math.sign(have.amt || 1) * .15 + 1) / 2) };
  const i = DP_WIRES.find(n => !dpAt(f, `m${n}_src`) || dpName(f, `m${n}_to`) === "Off"); if (!i) return {}; return { [`m${i}_src`]: dpTo(f, `m${i}_src`, src), [`m${i}_to`]: dpTo(f, `m${i}_to`, to), [`m${i}_amt`]: (amt + 1) / 2 };
}
function dpLink(f, src, id) {
  const to = DP_AIM[id], sets = dpWire(f, src, to, to.endsWith("Pitch") ? .05 : to === "Filter 1 Cutoff" || to === "Filter 2 Cutoff" ? .25 : .35); if (!Object.keys(sets).length) return toast("All ten wires are in use. Take one off in Wires first");
  dpSet(f, sets, "wire"); const n = f.live.get(id); if (n) spring($("svg", n) || n, [{ scale: 1.5 }, { scale: 1 }], { ms: 700 });
}
const dpUnwire = (f, i) => dpSet(f, { [`m${i}_src`]: 0, [`m${i}_to`]: 0, [`m${i}_amt`]: .5 }, "wire");
/** The sources to drag. Click one instead (or press Enter), then the knob it should move. */
function dpChips(f, body, seg) {
  const d = dpOf(f), box = el("div", "dp-chips"), names = dpNames(f, "m1_src"), short = { "Envelope 1": "Env 1", "Envelope 2": "Env 2", "Envelope 3": "Env 3", Velocity: "Touch", "Mod wheel": "Wheel" }; d.arm = 0;
  const arm = (i) => { d.arm = d.arm === i ? 0 : i; body.classList.toggle("dp-armed", !!d.arm); [...box.children].forEach(c => { c.classList.toggle("on", +c.dataset.i === d.arm); c.ariaPressed = +c.dataset.i === d.arm; }); }, aim = (n) => { const k = n && n.closest && n.closest(".ly-knob"); return k && body.contains(k) && DP_AIM[k.dataset.id] ? k : null; };
  for (let i = 1; i <= 11; i++) {
    const c = btn(short[names[i]] || names[i], "dp-chip", null, `${names[i]}: drag it onto a knob, or click it and then a knob`); c.dataset.i = i; c.ariaPressed = false; c.style.setProperty("--h", dpHue(i)); c.onclick = (e) => { if (!e.detail) arm(i); }; box.append(c);
    c.onpointerdown = (e) => {
      if (e.button) return; e.preventDefault(); c.focus({ preventScroll: true }); const x0 = e.clientX, y0 = e.clientY, id = e.pointerId; let ghost = null, over = null, tab = 0, tabOn = null; c.setPointerCapture(id);
      const mv = (ev) => { if (!ghost) { if (Math.hypot(ev.clientX - x0, ev.clientY - y0) < 6) return; ghost = c.cloneNode(true); ghost.className = "dp-chip dp-ghost"; ghost.style.fontSize = getComputedStyle(c).fontSize; ghost.style.width = c.offsetWidth + "px"; ghost.style.height = c.offsetHeight + "px"; document.body.append(ghost); body.classList.add("dp-armed"); } ghost.style.transform = `translate(${ev.clientX}px, ${ev.clientY}px) translate(-50%, -120%)`; const under = document.elementFromPoint(ev.clientX, ev.clientY), k = aim(under), t = under && under.closest && under.closest(".dp-parts button"); if (k !== over) { over?.classList.remove("dp-over"); over = k; over?.classList.add("dp-over"); } if (t !== tabOn) { clearTimeout(tab); tabOn = t; if (t && !t.classList.contains("on") && seg.contains(t)) tab = setTimeout(() => { t.click(); over = null; }, 380); } };
      const up = (ev) => { clearTimeout(tab); c.removeEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) c.removeEventListener(k, up); if (!ghost) { if (ev.type === "pointerup") arm(i); return; } ghost.remove(); body.classList.toggle("dp-armed", !!d.arm); over?.classList.remove("dp-over"); if (over && over.isConnected && ev.type === "pointerup") dpLink(f, names[i], over.dataset.id); }; c.addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) c.addEventListener(k, up);
    };
  }
  const land = (e, k) => { e.preventDefault(); e.stopPropagation(); dpLink(f, names[d.arm], k.dataset.id); arm(d.arm); }, last = (k) => dpWires(f).filter(x => x.to === DP_AIM[k.dataset.id]).at(-1);
  body.addEventListener("pointerdown", (e) => { const k = d.arm && !e.button && aim(e.target); if (k) land(e, k); }, true); body.addEventListener("contextmenu", (e) => { const k = aim(e.target), w = k && last(k); if (w) { e.preventDefault(); e.stopPropagation(); dpUnwire(f, w.i); } });
  body.addEventListener("keydown", (e) => { const k = aim(e.target); if (!k || e.target !== k) return; if (d.arm && (e.key === "Enter" || e.key === " ")) return land(e, k); const w = /^(Delete|Backspace)$/.test(e.key) && last(k); if (w) { e.preventDefault(); e.stopPropagation(); dpUnwire(f, w.i); } }, true); return box;
}
/** Rings around the knobs that something moves: how far, and in the colour of what moves it. */
function dpRings(f) {
  const all = dpWires(f); for (const [id, node] of f.live) { const svg = DP_AIM[id] && $("svg", node); if (!svg) continue; svg.querySelectorAll(".dp-ring").forEach(x => x.remove()); const at = dpVal(f, id), mine = all.filter(x => x.to === DP_AIM[id]); node.classList.toggle("dp-wired", mine.length > 0);
    mine.slice(0, 3).forEach((w, n) => { const far = w.amt * (/Cutoff/.test(w.to) ? .6 : /Pitch/.test(w.to) ? Math.sign(w.amt) * w.amt * .5 : 1), a = dpClamp(dpBoth(w.name) ? at - Math.abs(far) : Math.min(at, at + far)), b = dpClamp(dpBoth(w.name) ? at + Math.abs(far) : Math.max(at, at + far)), r = 28 + n * 4, k = r * Math.SQRT1_2, path = document.createElementNS("http://www.w3.org/2000/svg", "path"); path.setAttribute("class", "dp-ring"); path.setAttribute("pathLength", 100); path.setAttribute("d", `M${30 - k} ${30 + k}a${r} ${r} 0 1 1 ${2 * k} 0`); path.style.strokeDasharray = `0 ${a * 100} ${Math.max(.5, (b - a) * 100)} 300`; path.style.stroke = dpInk(dpHue(w.src)); svg.append(path); });
  }
}

// ── the wavetables, drawn from the same formulas as the engine (dopamine_tables.h) ──
const dpBump = (f, at, wide) => Math.exp(-(((f - at) / wide) ** 2)), DP_BENT = new Set([12, 15, 16, 17, 18, 22]), DP_FORM = [[320, 720, 2300], [450, 830, 2600], [760, 1180, 2650], [500, 1880, 2550], [290, 2250, 3050]], DP_LOUD = [[1, .35, .05], [1, .55, .1], [1, .75, .22], [1, .5, .3], [1, .4, .32]], DP_BARS = [[1, .15, 0, 0, 0, 0, 0, 0], [1, .3, .7, 0, 0, 0, 0, 0], [.9, .8, .5, .5, 0, .1, 0, .3], [.8, .9, .7, .7, .35, .5, 0, .5], [.9, 1, .9, .9, .7, .8, 0, .9]];
function dpVowel(hz, x, wide) { let at = x * 3.999; const i = Math.floor(at); at -= i; at = at * at * (3 - 2 * at); let o = 0; for (let k = 0; k < 3; k++) o += dpMix(DP_LOUD[i][k], DP_LOUD[i + 1][k], at) * dpBump(hz, dpMix(DP_FORM[i][k], DP_FORM[i + 1][k], at), wide * (90 + 50 * k)); return o; }
function dpCycle(t, x, p) {
  const T = Math.PI * 2, s = Math.sin(T * p); switch (t) {
    case 12: return Math.sin(T * p + 2.4 * x * s) + .22 * x * Math.sin(T * 14 * p) * (1 - .4 * x);
    case 15: return Math.sin(T * p + (.25 + 3.2 * x) * Math.sin(T * 5 * p)) + (.2 + .5 * x) * Math.sin(T * 3 * p + 2 * x * Math.sin(T * 11 * p));
    case 16: return Math.tanh(1.6 * Math.sin(T * p + 5.5 * x * s + 2.2 * x * x * Math.sin(T * 2 * p + 1)) + .6 * x * Math.sin(T * 3 * p + 3 * x * s));
    case 17: return Math.sin(1.5708 * (1 + 6.5 * x) * (s + .22 * x));
    case 18: { const q = p * (1 + 6 * x) % 1; return (1 - 2 * q) * (1 - .55 * p * Math.min(1, x * 5)); }
    default: { const n = 2 ** (5.5 - 4 * x), q = (Math.floor(p * n * 2) + .5) / (n * 2); return dpMix(s, Math.round(Math.sin(T * q) * n * .5) / (n * .5), Math.min(1, .3 + x * 2)); }
  }
}
/** One overtone of a table: how loud, and where it starts. */
function dpPartial(t, x, n) {
  const f = n, odd = n & 1, hz = f * 130, saw = (by) => (n % by ? 0 : by / n), rnd = (a, b) => dpHash(a * 7.9 + b * 104.7); let a = 0, ph = 0; switch (t) {
    case 0: { const w = [n === 1 ? 1 : 0, odd / (f * f) * (n % 4 === 1 ? 1 : -1) * .81, .55 / f, odd * .9 / f], at = x * 2.9999, i = Math.floor(at); a = dpMix(w[i], w[i + 1], at - i); break; }
    case 1: a = Math.sin(Math.PI * f * dpMix(.5, .035, x ** .7)) / f; ph = .25; break; case 2: a = 1 / f / Math.sqrt(1 + (f / 2 ** (.4 + x * 8)) ** 6); break;
    case 3: a = saw(1) * (1 - .45 * x) + saw(2) * dpClamp(x * 3) * .55 + saw(4) * dpClamp(x * 3 - 1) * .45 + saw(8) * dpClamp(x * 3 - 2) * .4; break; case 4: a = (saw(1) * (1 - .6 * x) + saw(3) * x * .7 + saw(6) * x * x * .5) / (1 + f * f * dpMix(.02, .0005, x)); break;
    case 5: a = (.05 + 1.6 * dpVowel(hz, x, 1)) / f ** .35 + (n === 1) * .25; ph = f * f * .0021; break; case 6: a = (.06 + dpVowel(hz, .2 + .45 * x, 1.9) + .16 * x * dpBump(hz, 3000, 900)) / f ** .55 + (n === 1) * .3; ph = rnd(n, 6); break;
    case 7: a = .1 * (n < 48) + 1.3 * dpBump(f, 2 + 20 * x * x + 3 * x, 1.1 + x) + .6 * dpBump(f, 7 + 30 * x, 1.6); ph = f * f * .004; break; case 8: a = f ** (-1.55 + .55 * x) * (1 + 1.1 * dpBump(Math.log2(f), 1.6 + .5 * x, .35) + .8 * dpBump(Math.log2(f), 3.3, .4) * x + .5 * Math.sin(f * 1.9)) * .7; ph = rnd(n, 8) * .35; break;
    case 9: a = 1 / (1 + (f / (1.3 + 13 * x * x)) ** 2.3) * (.6 + .9 * dpBump(f, 4 + 3 * x, 2.5)) / f ** .25; ph = f * f * .0015; break; case 10: a = (odd ? 1 : .06 + .8 * x) / f * (1 + 1.7 * dpBump(f, 5, 2) + 1.2 * dpBump(f, 11, 3) * x) / (1 + f * f * dpMix(.006, .0008, x)); break;
    case 11: { const at = x * 3.999, i = Math.floor(at); a = n <= 8 ? dpMix(DP_BARS[i][n - 1], DP_BARS[i + 1][n - 1], at - i) : n === 12 || n === 16 ? .28 * x * x : 0; break; }
    case 13: { const i = [1, 4, 9, 14, 20, 27].indexOf(n); if (i >= 0) a = i ? .62 * dpBump(i, .4 + 5 * x, 1.1) + .06 : 1; break; } case 14: { const i = [1, 3, 5, 8, 11, 16, 23, 31, 42].indexOf(n); if (i >= 0) { a = i ? .75 * dpBump(i, 1 + 6 * x, 1.7) + .05 : .8; ph = rnd(i, 14); } break; }
    case 19: { const c = 2 ** (.6 + x * 5.6); a = 1 / f / (1 + (f / c) ** 4) + 1.9 * dpBump(f, c, .5 + c * .09) / Math.sqrt(c); break; } case 20: a = f ** -.85 * (.5 + .5 * Math.cos(Math.PI * 2 * (f - 1) * dpMix(.5, .045, Math.sqrt(x)))); break;
    case 21: a = f ** -.8 * (.5 + .5 * Math.cos(Math.PI * 2 * (Math.log2(f) * .8 - x))) ** 1.6 + (n === 1) * .35; ph = f * f * .0011; break; case 23: { const at = x * 5, i = Math.floor(at); let u = at - i; u = u * u * (3 - 2 * u); a = f ** -1.05 * dpMix(rnd(n, 30 + i), rnd(n, 31 + i), u) ** 2 * 2 + (n === 1) * .5; ph = rnd(n, 23); break; }
    case 24: a = f ** -.75 * (.5 + .5 * Math.cos(Math.PI * 2 * ((n % 5) / 5 - x))) ** 3 / (1 + f * f * .0006) + (n === 1) * .6; break;
  } return [a, ph];
}
const DP_SHAPES = new Map(), DP_ROWS = 16, DP_COLS = 96;
/** Sixteen frames of 96 points of table `t` (its place in the list). */
function dpTable(t) {
  if (DP_SHAPES.has(t)) return DP_SHAPES.get(t); const all = []; for (let i = 0; i < DP_ROWS; i++) { const x = i / (DP_ROWS - 1), w = new Float32Array(DP_COLS + 1); if (DP_BENT.has(t)) for (let k = 0; k < DP_COLS; k++) w[k] = dpCycle(t, x, k / DP_COLS); else for (let n = 1; n <= 40; n++) { const [a, ph] = dpPartial(t, x, n); if (Math.abs(a) > 1e-4) for (let k = 0; k < DP_COLS; k++) w[k] += a * Math.sin(Math.PI * 2 * (n * k / DP_COLS + ph)); } let mean = 0, peak = 1e-6; for (let k = 0; k < DP_COLS; k++) mean += w[k] / DP_COLS; for (let k = 0; k < DP_COLS; k++) peak = Math.max(peak, Math.abs(w[k] -= mean)); for (let k = 0; k < DP_COLS; k++) w[k] /= peak; w[DP_COLS] = w[0]; all.push(w); }
  DP_SHAPES.set(t, all); return all;
}
const dpUser = (f, k) => Float32Array.from({ length: 32 }, (_, i) => dpVal(f, `u${k + 1}_${i + 1}`) * 2 - 1), dpIds = (k) => Array.from({ length: 32 }, (_, i) => `u${k + 1}_${i + 1}`);
function dpMine(f) {  // my table, as sixteen frames
  const own = [0, 1, 2, 3].map(k => dpUser(f, k)); return Array.from({ length: DP_ROWS }, (_, i) => { const at = i / (DP_ROWS - 1) * 3, a = Math.min(2, Math.floor(at)), t = at - a, w = new Float32Array(DP_COLS + 1); for (let k = 0; k <= DP_COLS; k++) { const p = k / DP_COLS * 32, j = Math.floor(p) % 32, u = p - Math.floor(p), read = (v) => dpMix(v[j], v[(j + 1) % 32], u); w[k] = dpMix(read(own[a]), read(own[a + 1]), t); } return w; });
}
/** The wave as the warp leaves it, for the picture. FM and Ring need the other oscillator, so they only shake it a little. */
function dpWarp(kind, x, read, p) {
  if (x < .005) return read(p); switch (kind) { case "Bend": return read(p ** (2 ** (x * 2.5))); case "Squeeze": return read(dpClamp((p - .5) * (1 + x * 5) + .5)); case "Sync": return read((p * (1 + x * 5)) % 1); case "Mirror": return dpMix(read(p), read(p < .5 ? 2 * p : 2 - 2 * p), x); case "Fold": return Math.sin(read(p) * (1 + x * 5) * 1.5708); case "Steps": { const n = 2 + (1 - x) * 30; return Math.round(read(p) * n) / n; } case "FM": return read((p + x * .25 * Math.sin(p * 12.566) + 1) % 1); case "Ring": return read(p) * dpMix(1, Math.sin(p * 12.566), x); default: return read(p); }
}
function dpStack(g, w, h, frames, pos, warp, amt, ink, glow) {
  const X = (p, z) => w * (.05 + .2 * z + .7 * p), Y = (v, z) => h * (.74 - .52 * z) - v * h * .17, path = (read, z, close) => { g.beginPath(); for (let k = 0; k <= DP_COLS; k += 1) g.lineTo(X(k / DP_COLS, z), Y(dpWarp(warp, amt, read, k / DP_COLS), z)); if (close) { g.lineTo(X(1, z), Y(-1.5, z)); g.lineTo(X(0, z), Y(-1.5, z)); g.closePath(); } }, of = (z) => { const at = z * (DP_ROWS - 1), i = Math.min(DP_ROWS - 2, Math.floor(at)), t = at - i, a = frames[i], b = frames[i + 1]; return (p) => { const q = dpClamp(p) * DP_COLS, j = Math.min(DP_COLS - 1, Math.floor(q)), u = q - j; return dpMix(dpMix(a[j], a[j + 1], u), dpMix(b[j], b[j + 1], u), t); }; };
  g.lineJoin = "round"; const front = () => { path(of(pos), pos, true); g.fillStyle = "#000c"; g.fill(); path(of(pos), pos); g.lineWidth = Math.max(5, h * .05); g.strokeStyle = ink(.16 + glow * .3); g.stroke(); g.lineWidth = Math.max(2, h * .014); g.strokeStyle = "#fff"; g.stroke(); }; let done = false;
  for (let i = DP_ROWS - 1; i >= 0; i--) { const z = i / (DP_ROWS - 1); if (!done && z < pos) { front(); done = true; } path(of(z), z, true); g.fillStyle = "#000b"; g.fill(); path(of(z), z); g.lineWidth = 1.2; g.strokeStyle = ink(.75 - z * .5); g.stroke(); } if (!done) front();
}

// ── what moves, now: close to the engine, only for the pictures ──────────
const DP_BEATS = { "4 bars": 16, "2 bars": 8, "1 bar": 4, "1/2": 2, "1/4 dot": 1.5, "1/4": 1, "1/8 dot": .75, "1/4 trip": 2 / 3, "1/8": .5, "1/8 trip": 1 / 3, "1/16": .25, "1/16 trip": 1 / 6, "1/32": .125 };
const dpTurns = (f, i) => { const sync = dpName(f, `l${i}_sync`); return DP_BEATS[sync] ? f.see.beat / DP_BEATS[sync] : f.see.time * dpReal(f, `l${i}_rate`); };
function dpShape(f, i, turns) {  // -1 to 1
  const p = turns - Math.floor(turns), n = Math.floor(turns), round = dpVal(f, `l${i}_smooth`); switch (dpName(f, `l${i}_shape`)) {
    case "Sine": return Math.sin(p * Math.PI * 2); case "Triangle": return 1 - 4 * Math.abs(((p + .75) % 1) - .5); case "Fall": return 1 - 2 * p; case "Rise": return 2 * p - 1; case "Square": return p < .5 ? 1 : -1; case "Random": return dpHash(n + i * 17) * 2 - 1; case "Drift": { const u = p * p * (3 - 2 * p); return dpMix(dpHash(n + i * 31), dpHash(n + 1 + i * 31), u) * 2 - 1; }
    default: { const at = p * 16, k = Math.floor(at), u = at - k, step = (m) => dpVal(f, `s${i}_${((m % 16) + 16) % 16 + 1}`) * 2 - 1, edge = round < .01 ? 0 : dpClamp((u - (1 - round)) / round); return dpMix(step(k), step(k + 1), edge * edge * (3 - 2 * edge)); }
  }
}
function dpSource(f, w) { const s = f.see, m = /^LFO (\d)/.exec(w.name); if (m) return dpShape(f, +m[1], dpTurns(f, +m[1])); if (/^Env/.test(w.name)) return dpClamp(s.level * 1.8); if (w.name === "Hold") return dpOf(f).hold; if (w.name === "Bright") return dpVal(f, "bright") * 2 - 1; const id = w.name.toLowerCase(); return /^(rush|warm|chills|tension|bounce|space|sweet)$/.test(id) ? dpVal(f, id) : 0; }
const dpMoving = (f, id, wires) => dpClamp(wires.reduce((v, w) => (w.to === DP_AIM[id] ? v + w.amt * dpSource(f, w) : v), dpVal(f, id)));

// ── build ────────────────────────────────────────────────────────────────
const DP_PARTS = [["waves", "Waves", "Two oscillators, and what goes under them"], ["filters", "Filters", "Two filters to bend"], ["motion", "Motion", "Envelopes and LFOs"], ["notes", "Notes", "Glide, chords, arp and touch"], ["wires", "Wires", "Everything that moves something"], ["fx", "Effects", "Dirt, echo, room and more"]];
function dpBuildPage(f) {
  const d = dpOf(f), bar = el("div", "dp-bar"), body = el("div", "dp-body"), seg = dpSeg(DP_PARTS, d.part, (k) => { d.part = k; d.draw = null; dpFill(f, body); }); seg.classList.add("dp-parts"); bar.append(seg, dpChips(f, body, seg)); dpFill(f, body); return [bar, body];
}
function dpFill(f, body) {
  const d = dpOf(f); d.watch = []; d.anim = []; f.live.clear(); body.dataset.part = d.part; d.body = body; const nodes = d.draw && d.part === "waves" ? dpWaveDesk(f) : { waves: dpWavesPart, filters: dpFilterPart, motion: dpMotionPart, notes: dpNotesPart, wires: dpWiresPart, fx: dpFxPart }[d.part](f); body.replaceChildren(...nodes); body.scrollTop = 0;
  d.watch.push({ ids: [...DP_WIRE_IDS, ...[...f.live.keys()].filter(id => DP_AIM[id])], draw: () => dpRings(f), key: "" }); dpIn([...body.children].flatMap(n => (n.classList.contains("dp-two") || n.classList.contains("dp-fx") ? [...n.children] : [n])), 34);
}
const dpBox = (title, ...nodes) => { const s = el("section", "dp-box"); if (title) s.append(el("h4", "", title)); s.append(...nodes); return s; }, dpTwo = (...nodes) => { const t = el("div", "dp-two"); t.append(...nodes); return t; };
function dpWavesPart(f) {
  const d = dpOf(f), osc = (o) => { const O = o.toUpperCase(), cv = el("canvas", "dp-stack"), top = el("div", "dp-top"), draw = btn("Draw your own", "dp-plain", () => { const t = dpAt(f, o + "_table"); d.draw = o; d.from = dpName(f, o + "_table") === "My table" ? d.from ?? 0 : t; if (dpName(f, o + "_table") !== "My table") dpSet(f, { [o + "_table"]: dpTo(f, o + "_table", "My table") }, "table"); dpFill(f, d.body); }, "Opens the four waves of My table"); top.append(el("h4", "", "Oscillator " + O), dpPick(f, o + "_table", "bare"), dpPick(f, o + "_warp"), draw);
    const hue = o === "a" ? 330 : 45; let mine = null, key = ""; cv.title = "Drag up or down to walk through the table"; dpAnim(f, cv, (g, w, h) => { const t = dpAt(f, o + "_table"); let frames; if (dpName(f, o + "_table") === "My table") { const now = [0, 1, 2, 3].flatMap(k => dpIds(k).map(id => dpVal(f, id))).join(); if (now !== key) { key = now; mine = dpMine(f); } frames = mine; } else frames = dpTable(t); const wires = d.wires; dpStack(g, w, h, frames, dpMoving(f, o + "_pos", wires), dpName(f, o + "_warp"), dpMoving(f, o + "_amt", wires), (a) => dpInk(hue, a * (.35 + .65 * Math.min(1, dpVal(f, o + "_level") * 2))), f.see.level); });
    dpDrag(cv, (x0, y0) => { const id = o + "_pos", was = lyNow(f, id); let v = was; return { move: (x, y) => { v = dpClamp(was + (y0 - y) * 1.6); f.live.get(id)?.set(v); lyTurn(f, id, v); }, end: () => lyTurn(f, id, v, true) }; });
    return dpBox("", top, cv, dpRow(f, ["pos", "amt", "level", "oct", "semi", "fine", "pan"].map(x => `${o}_${x}`)), dpRow(f, ["uni", "det", "blend", "wide", "phase", "rand"].map(x => `${o}_${x}`))); };
  return [dpTwo(osc("a"), osc("b")), dpTwo(dpBox("Sub", dpRow(f, ["sub", "sub_wave", "sub_oct", "sub_way"])), dpBox("Noise and touch", dpRow(f, ["noise", "noise_type", "noise_tone", "snap", "snap_tone"])))];
}

// ── drawing a wave ───────────────────────────────────────────────────────
/** Even it out: no hum, and as tall as it may be. */
function dpFit32(w) { const mean = w.reduce((a, b) => a + b, 0) / w.length, out = Float32Array.from(w, x => x - mean), peak = out.reduce((a, b) => Math.max(a, Math.abs(b)), 0); return peak < 1e-5 ? out : out.map(x => x / peak * .98); }
const dpPut = (waves) => { const sets = {}; for (const [k, w] of Object.entries(waves)) w.forEach((v, i) => (sets[`u${+k + 1}_${i + 1}`] = dpClamp((v + 1) / 2))); return sets; }, dpSum = (bars) => dpFit32(Float32Array.from({ length: 32 }, (_, i) => bars.reduce((s, a, n) => s + a * Math.sin(Math.PI * 2 * (n + 1) * (i + .5) / 32), 0)));
function dpOver(w) { const out = []; for (let n = 1; n <= 12; n++) { let s = 0, c = 0; w.forEach((v, i) => { const a = Math.PI * 2 * n * (i + .5) / 32; s += v * Math.sin(a); c += v * Math.cos(a); }); out.push(Math.hypot(s, c) / 16); } const top = Math.max(...out, 1e-6); return out.map(x => x / top); }
const DP_START = { Sine: (p) => Math.sin(p * Math.PI * 2), Triangle: (p) => 1 - 4 * Math.abs(((p + .75) % 1) - .5), Saw: (p) => 1 - 2 * p, Square: (p) => (p < .5 ? 1 : -1) };
function dpWaveDesk(f) {
  const d = dpOf(f), o = d.draw, cv = el("canvas", "dp-pad"), strip = el("div", "dp-frames"), tools = el("div", "dp-tools"), hands = el("div", "dp-hands"), said = el("small", "dp-said"), top = el("div", "dp-top"), step = el("input"), tall = el("input"), file = el("input"); said.ariaLive = "polite"; let bars = null;
  const put = (w, what) => dpSet(f, dpPut({ [d.frame]: w }), what), show = () => { [...strip.children].forEach((b, k) => { b.classList.toggle("on", k === d.frame); b.ariaPressed = k === d.frame; }); if (bars) bars = dpOver(dpUser(f, d.frame)); for (const w of d.watch) w.key = ""; };
  for (let k = 0; k < 4; k++) { const b = btn("", "dp-mini", () => { d.frame = k; show(); dpSet(f, { [o + "_pos"]: k / 3 }, "position"); squash(b); }, `Wave ${k + 1}. Position ${Math.round(k / 3 * 100)}% plays it`), c = el("canvas"); b.append(c, el("small", "", k + 1)); dpWatch(f, c, dpIds(k), (g, w, h) => { const v = dpUser(f, k); g.strokeStyle = dpInk(330); g.lineWidth = 2; g.beginPath(); for (let i = 0; i <= 32; i++) g.lineTo(w * i / 32, h * (.5 - .42 * v[i % 32])); g.stroke(); }); strip.append(b); }
  dpWatch(f, cv, dpIds(d.frame), (g, w, h) => {
    g.strokeStyle = "#ffffff1c"; g.lineWidth = 1; for (let i = 0; i <= 8; i++) { g.beginPath(); g.moveTo(w * i / 8, 0); g.lineTo(w * i / 8, h); g.stroke(); } g.beginPath(); g.moveTo(0, h / 2); g.lineTo(w, h / 2); g.stroke(); const v = dpUser(f, d.frame), y = (x) => h * (.5 - .46 * x);
    if (bars) return bars.forEach((a, n) => { const x = w * n / bars.length, tallest = h * .94 * a; g.fillStyle = dpInk(330 + n * 7, .25 + .75 * a); g.beginPath(); g.roundRect(x + 3, h - 2 - Math.max(3, tallest), w / bars.length - 6, Math.max(3, tallest), 5); g.fill(); g.fillStyle = "#fff9"; g.font = `${Math.round(h * .06)}px sans-serif`; g.fillText(n + 1, x + 6, h * .08); });
    const over = g.createLinearGradient(0, 0, w, 0); over.addColorStop(0, dpInk(330)); over.addColorStop(1, dpInk(45)); g.beginPath(); g.moveTo(0, h / 2); for (let i = 0; i <= 32; i++) g.lineTo(w * i / 32, y(v[i % 32])); g.lineTo(w, h / 2); g.globalAlpha = .18; g.fillStyle = over; g.fill(); g.globalAlpha = 1; g.beginPath(); for (let i = 0; i <= 32; i++) g.lineTo(w * i / 32, y(v[i % 32])); g.lineWidth = Math.max(3, h * .016); g.lineJoin = "round"; g.strokeStyle = over; g.stroke(); v.forEach((x, i) => { g.fillStyle = i === +step.value - 1 ? "#fff" : dpInk(330 + i * 2.4, 1, 80); g.beginPath(); g.arc(w * i / 32, y(x), i === +step.value - 1 ? 6 : 3.2, 0, 7); g.fill(); });
  }); d.watch.at(-1).ids = [0, 1, 2, 3].flatMap(dpIds);
  dpDrag(cv, () => {
    let last = null; const sets = {}; if (bars) return { move: (x, y) => { bars[Math.min(bars.length - 1, Math.floor(x * bars.length))] = dpClamp((1 - y) / .94); const w = dpSum(bars); Object.assign(sets, dpPut({ [d.frame]: w })); f.moving = { ...f.moving, ...sets }; for (const m of d.watch) m.key = ""; }, end: () => dpSet(f, sets, "wave") };
    return { move: (x, y) => { const i = Math.round(x * 32) % 32, v = dpClamp((.5 - y) / .46, -1, 1), from = last && Math.abs(last[0] - i) < 24 ? last : [i, v], many = Math.max(1, Math.abs(i - from[0])); for (let k = 0; k <= many; k++) { const j = Math.round(dpMix(from[0], i, k / many)), id = `u${d.frame + 1}_${j + 1}`, n = (dpMix(from[1], v, k / many) + 1) / 2; if (sets[id] !== n) { sets[id] = n; lyTurn(f, id, n); } } last = [i, v]; }, end: () => dpSet(f, sets, "wave") };
  });
  for (const [i, lo, hi, name] of [[step, 1, 32, "Point"], [tall, -100, 100, "Height"]]) { const l = el("label"); i.type = "range"; i.min = lo; i.max = hi; i.value = i === step ? 1 : Math.round(dpUser(f, d.frame)[0] * 100); dpTrack(i); i.addEventListener("wheel", (e) => e.stopPropagation()); l.append(name, i); hands.append(l); }
  step.oninput = () => { dpTrack(step); tall.value = Math.round(dpUser(f, d.frame)[step.value - 1] * 100); dpTrack(tall); for (const w of d.watch) w.key = ""; }; const point = (end) => lyTurn(f, `u${d.frame + 1}_${step.value}`, (tall.value / 100 + 1) / 2, end); tall.oninput = () => { dpTrack(tall); point(false); }; tall.onchange = () => point(true);
  const tool = (t, fn, tip, cls = "") => { const b = btn(t, "dp-plain " + cls, () => { fn(b); squash(b); }, tip); tools.append(b); return b; };
  for (const [name, fn] of Object.entries(DP_START)) tool(name, () => { put(Float32Array.from({ length: 32 }, (_, i) => fn((i + .5) / 32) * .98), "wave"); show(); }, `Start this wave from a ${name.toLowerCase()}`);
  tool("Overtones", (b) => { bars = bars ? null : dpOver(dpUser(f, d.frame)); b.classList.toggle("lit", !!bars); b.ariaPressed = !!bars; hands.hidden = !!bars; show(); }, "Twelve bars: how loud each overtone is. Click again to draw the wave itself");
  tool("Smoother", () => { const w = dpUser(f, d.frame); put(w.map((v, i) => (w[(i + 31) % 32] + 2 * v + w[(i + 1) % 32]) / 4), "wave"); show(); }, "Rounds the corners"); tool("Grow into it", () => { const w = dpOver(dpUser(f, 3)), all = {}; for (let k = 0; k < 4; k++) all[k] = dpSum(w.map((a, n) => a * dpClamp((k + 1) / 4 * 12.5 - n))); dpSet(f, dpPut(all), "waves"); show(); }, "Makes waves 1 to 4 a path from soft to all of wave 4");
  const names = dpNames(f, o + "_table"); if (d.from !== undefined && names[d.from] !== "My table") tool(`Copy ${names[d.from]}`, () => { const t = dpTable(d.from), all = {}; for (let k = 0; k < 4; k++) all[k] = dpFit32(Float32Array.from({ length: 32 }, (_, i) => t[k * 5][i * 3])); dpSet(f, dpPut(all), "waves"); show(); }, "Its waves at four places, to draw on");
  file.type = "file"; file.accept = "audio/*,.wav,.mp3,.flac,.ogg,.m4a,.aif,.aiff"; file.hidden = true; file.onchange = async () => { const it = file.files[0]; file.value = ""; if (!it) return; said.textContent = "Listening to " + it.name; try { const got = await dpFromAudio(it); if (!cv.isConnected) return; dpSet(f, dpPut(got.waves), "waves"); show(); dpHear(f); said.textContent = got.sure ? `Four single waves from ${it.name}, found at ${Math.round(got.hz)} Hz` : `No clear note in ${it.name}, so these are four slices of it`; } catch (e) { said.textContent = e.message && /quiet|short/.test(e.message) ? e.message : "That file could not be read as sound"; } };
  tool("From my audio file", () => file.click(), "Finds the note in it and takes four single waves. The file stays on this computer", "lit"); top.append(el("h4", "", "My table, for oscillator " + o.toUpperCase()), said, btn("Done", "dp-plain lit", () => { d.draw = null; dpFill(f, d.body); })); show(); const box = dpBox("", top, tools, strip, cv, hands, file); box.classList.add("dp-edit"); return [box];
}
/** Four single waves out of a sound file: its loudest stretch, the length of one swing there, and that swing as 32 points. */
async function dpFromAudio(file) {
  const buf = await new OfflineAudioContext(1, 1, 44100).decodeAudioData(await file.arrayBuffer()), rate = buf.sampleRate, long = Math.min(buf.length, rate * 60), x = new Float32Array(long); for (let c = 0; c < buf.numberOfChannels; c++) { const s = buf.getChannelData(c); for (let i = 0; i < long; i++) x[i] += s[i] / buf.numberOfChannels; }
  const WIN = 2048, MOST = Math.min(1100, Math.floor(rate / 40)); if (long < WIN + MOST * 2) throw new Error("That sound is too short to find a wave in"); const hop = 512, loud = []; for (let i = 0; i + hop <= long; i += hop) { let s = 0; for (let k = 0; k < hop; k++) s += x[i + k] ** 2; loud.push(Math.sqrt(s / hop)); } const top = loud.indexOf(Math.max(...loud)), peak = loud[top]; if (peak < 1e-4) throw new Error("That sound is too quiet to find a wave in");
  let a = top, b = top; while (a > 0 && loud[a - 1] > peak * .06) a--; while (b < loud.length - 1 && loud[b + 1] > peak * .06) b++; const from = a * hop, room = Math.max(0, Math.min(b * hop, long - WIN - MOST - 2) - from);
  const swing = (at) => {  // how alike the sound is to itself, one swing later
    const nd = new Float32Array(MOST + 2), least = Math.floor(rate / 1400); for (let lag = least; lag <= MOST; lag++) { let r = 0, m = 0; for (let k = 0; k < WIN; k += 2) { const p = x[at + k], q = x[at + k + lag]; r += p * q; m += p * p + q * q; } nd[lag] = m > 0 ? 2 * r / m : 0; } let best = 0; for (let k = least; k <= MOST; k++) best = Math.max(best, nd[k]);
    let k = least; while (k < MOST && nd[k] > 0) k++; while (k < MOST && !(nd[k] > best * .88 && nd[k] >= nd[k - 1] && nd[k] >= nd[k + 1])) k++; if (k >= MOST) return { sure: 0, lag: Math.round(rate / 220) }; const l = nd[k - 1], c = nd[k], r = nd[k + 1], bend = l - 2 * c + r; return { sure: c, lag: k + (bend ? .5 * (l - r) / bend : 0) };
  };
  const spots = [.06, .3, .58, .86].map(t => Math.max(0, Math.min(long - WIN - MOST - 2, Math.round(from + room * t)))), found = spots.map(swing), best = found.reduce((p, q) => (q.sure > p.sure ? q : p)); let first = null; const waves = {};
  spots.forEach((at, n) => {
    const lag = found[n].sure > .6 ? found[n].lag : best.lag; let s = at; for (let k = 1; k < lag && at + k + 1 < long; k++) if (x[at + k - 1] <= 0 && x[at + k] > 0) { s = at + k; break; } const w = new Float32Array(32); for (let i = 0; i < 32; i++) { const lo = s + lag * i / 32, hi = s + lag * (i + 1) / 32; let sum = 0, many = 0; for (let k = Math.floor(lo); k < hi || !many; k++) { sum += x[Math.min(long - 1, k)]; many++; } w[i] = sum / many; }
    let out = dpFit32(w); if (first) { let turn = 0, like = -1e9; for (let t = 0; t < 32; t++) { let s2 = 0; for (let i = 0; i < 32; i++) s2 += first[i] * out[(i + t) % 32]; if (s2 > like) { like = s2; turn = t; } } out = out.map((_, i, all) => all[(i + turn) % 32]); } else first = out; waves[n] = out;  // turned to line up, so walking through them is smooth
  }); return { waves, hz: rate / best.lag, sure: best.sure > .6 };
}

// ── filters ──────────────────────────────────────────────────────────────
/** How much of `hz` a filter lets through. Close to the engine's, for the picture. */
function dpPass(type, hz, cut, res) {
  const x = hz / cut, Q = .7 + res * res * 11, low = (q) => 1 / Math.sqrt((1 - x * x) ** 2 + (x / q) ** 2 + 1e-9), g = .45 + .5 * res; switch (type) {
    case "Low 12": return low(Q); case "Low 24": case "Ladder": return low(Q) * low(.7); case "High 12": return x * x * low(Q); case "High 24": return x ** 4 * low(Q) * low(.7); case "Band 12": return x / Q * low(Q) * (1 + res); case "Band 24": return (x / Q * low(Q)) ** 2 * (1 + res * 2); case "Notch": return Math.abs(1 - x * x) * low(Q); case "Peak": return 1 + x / Q * low(Q) * (1 + res * 6);
    case "Comb": return (1 - g * .6) / Math.sqrt(1 + g * g - 2 * g * Math.cos(Math.PI * 2 * x)); case "Hollow comb": return (1 - g * .6) / Math.sqrt(1 + g * g + 2 * g * Math.cos(Math.PI * 2 * x)); case "Vowel": { const at = dpClamp(Math.log(cut / 200) / Math.log(30)); return .04 + dpVowel(hz, at, 2.2 - res * 1.4); } case "Phaser": return [.35, .8, 1.7, 3.6].reduce((m, k) => m * Math.abs(1 - (x / k) ** 2) / Math.sqrt((1 - (x / k) ** 2) ** 2 + (x / k / (.6 + res * 2)) ** 2 + 1e-9), 1); default: return 1;
  }
}
function dpFilterPart(f) {
  const cv = el("canvas", "dp-curve"), d = dpOf(f), sets = ["f", "f2"], on = (k) => dpName(f, k + "_type") !== "Off"; cv.title = "Drag a dot: sideways for the cutoff, up for resonance";
  dpAnim(f, cv, (g, w, h) => {
    const Y = (m) => h * (.36 - Math.log10(Math.max(1e-4, m)) * 20 / 66), cut = sets.map(k => 20 * 1000 ** dpMoving(f, k + "_cut", d.wires)), res = sets.map(k => dpMoving(f, k + "_res", d.wires)), type = sets.map(k => dpName(f, k + "_type")), way = dpAt(f, "route"), bal = dpVal(f, "f_mix"); g.fillStyle = "#fff6"; g.font = `${Math.max(9, h * .055)}px sans-serif`; g.strokeStyle = "#ffffff16"; for (const [hz, t] of [[50, "50"], [200, "200"], [1000, "1k"], [5000, "5k"]]) { const x = w * Math.log10(hz / 20) / 3; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.stroke(); g.fillText(t, x + 4, h - 5); }
    const line = (fn, ink, wide, fill) => { g.beginPath(); for (let i = 0; i <= 180; i++) g.lineTo(w * i / 180, Y(fn(20 * 1000 ** (i / 180)))); g.strokeStyle = ink; g.lineWidth = wide; g.lineJoin = "round"; g.stroke(); if (fill) { g.lineTo(w, h); g.lineTo(0, h); g.fillStyle = fill; g.fill(); } }, one = (n) => (hz) => dpPass(type[n], hz, cut[n], res[n]);
    if (way < 2) line(way ? (hz) => one(0)(hz) * (1 - bal) + one(1)(hz) * bal : (hz) => one(0)(hz) * one(1)(hz), "#fff", 3, dpInk(330, .12)); sets.forEach((k, n) => { if (on(k)) line(one(n), dpInk(n ? 45 : 330, way < 2 ? .45 : 1), way < 2 ? 1.5 : 3); }); sets.forEach((k, n) => { if (on(k)) { dpDot(g, w * dpVal(f, k + "_cut"), h * (.92 - .84 * dpVal(f, k + "_res")), h * .035, n ? 45 : 330); g.fillStyle = "#000"; g.fillText(n + 1, w * dpVal(f, k + "_cut") - h * .015, h * (.94 - .84 * dpVal(f, k + "_res"))); } });
  });
  dpDrag(cv, (x, y) => { const live = sets.filter(on), far = (k) => Math.hypot((dpVal(f, k + "_cut") - x) * 2, .92 - .84 * dpVal(f, k + "_res") - y); if (!live.length) { dpSet(f, { f_type: dpTo(f, "f_type", "Low 24") }, "filter"); live.push("f"); } const k = live.reduce((a, b) => (far(b) < far(a) ? b : a)); let v = {}; return { move: (px, py) => { v = { [k + "_cut"]: px, [k + "_res"]: dpClamp((.92 - py) / .84) }; for (const [id, n] of Object.entries(v)) { f.live.get(id)?.set(n); lyTurn(f, id, n); } }, end: () => dpSet(f, v, "filter") }; });
  const box = dpBox("What gets through", cv); box.classList.add("dp-wide"); return [box, dpTwo(...sets.map((k, n) => dpBox("Filter " + (n + 1), dpRow(f, ["type", "cut", "res", "drive", "key", "env"].map(x => `${k}_${x}`))))), dpBox("Together", dpRow(f, ["route", "f_mix"]))];
}

// ── envelopes and LFOs ───────────────────────────────────────────────────
function dpMotionPart(f) {
  const d = dpOf(f), left = el("section", "dp-box"), right = el("section", "dp-box"), redo = () => dpFill(f, d.body);
  { const e = ["e", "g", "h"][d.env], ids = ["a", "d", "s", "r", "c"].map(x => `${e}_${x}`), cv = el("canvas", "dp-curve"), A = .27, D = .27, H = .14, R = .28, X0 = .02, place = () => { const [a, dd, s, r] = ids.map(id => dpVal(f, id)), xa = X0 + a * A, xd = xa + dd * D, xh = xd + H; return { a, dd, s, r, xa, xd, xh, xr: xh + r * R }; };
    left.append(dpSeg([[0, "Envelope 1", "How loud"], [1, "Envelope 2", "Opens the filters"], [2, "Envelope 3", "Free for anything"]], d.env, (k) => { d.env = k; redo(); }), cv, dpRow(f, ids)); cv.title = "Drag the dots: arrive, fall and rest, let go";
    dpWatch(f, cv, ids, (g, w, h) => { const p = place(), bend = 2 ** ((dpVal(f, ids[4]) * 2 - 1) * 2), y = (v) => h * (.92 - .82 * v), hue = dpHue(d.env + 1); g.beginPath(); g.moveTo(w * X0, y(0)); g.lineTo(w * p.xa, y(1)); for (let i = 1; i <= 20; i++) { const t = i / 20; g.lineTo(w * dpMix(p.xa, p.xd, t), y(p.s + (1 - p.s) * (1 - t) ** (bend * 1.6))); } g.lineTo(w * p.xh, y(p.s)); for (let i = 1; i <= 20; i++) { const t = i / 20; g.lineTo(w * dpMix(p.xh, p.xr, t), y(p.s * (1 - t) ** (bend * 1.6))); } g.strokeStyle = dpInk(hue); g.lineWidth = 3; g.lineJoin = "round"; g.stroke(); g.fillStyle = dpInk(hue, .13); g.fill(); for (const [x, v] of [[p.xa, 1], [p.xd, p.s], [p.xr, 0]]) dpDot(g, w * x, y(v), h * .034, hue); });
    dpDrag(cv, (x, y) => { const p = place(), hs = [[p.xa, 0.1], [p.xd, .92 - .82 * p.s], [p.xr, .92]], k = hs.map(([hx, hy]) => Math.hypot((hx - x) * 2, hy - y)).reduce((b, v, i, all) => (v < all[b] ? i : b), 0); let v = {}; return { move: (px, py) => { v = k === 0 ? { [ids[0]]: dpClamp((px - X0) / A) } : k === 1 ? { [ids[1]]: dpClamp((px - p.xa) / D), [ids[2]]: dpClamp((.92 - py) / .82) } : { [ids[3]]: dpClamp((px - p.xh) / R) }; for (const [id, n] of Object.entries(v)) { f.live.get(id)?.set(n); lyTurn(f, id, n); } }, end: () => dpSet(f, v, "envelope") }; }); }
  { const n = d.lfo + 1, cv = el("canvas", "dp-curve"), own = n < 3, hue = dpHue(3 + n); right.append(dpSeg([[0, "LFO 1"], [1, "LFO 2"], [2, "LFO 3"]], d.lfo, (k) => { d.lfo = k; redo(); }), cv, dpRow(f, ["shape", "sync", "mode", "rate", "fade", "smooth"].map(x => `l${n}_${x}`))); cv.title = own ? "Draw your own shape across it" : "LFO 3 has ready-made shapes only";
    dpAnim(f, cv, (g, w, h) => { const turn = dpTurns(f, n), from = /Random|Drift/.test(dpName(f, `l${n}_shape`)) ? Math.floor(turn) - 2 : 0, many = from ? 4 : 1, y = (v) => h * (.5 - .42 * v); g.fillStyle = "#ffffff0d"; if (own) for (let i = 0; i < 16; i += 2) g.fillRect(w * i / 16, 0, w / 16, h); g.beginPath(); for (let i = 0; i <= 240; i++) g.lineTo(w * i / 240, y(dpShape(f, n, from + Math.min(.9999, i / 240) * many))); g.strokeStyle = dpInk(hue); g.lineWidth = 3; g.lineJoin = "round"; g.stroke(); const p = from ? (turn - from) / many : turn - Math.floor(turn); dpDot(g, w * p, y(dpShape(f, n, turn)), h * .04, hue); });
    if (own) dpDrag(cv, () => { const sets = {}; let last = null; if (dpName(f, `l${n}_shape`) !== "Drawn") { for (let i = 0; i < 16; i++) sets[`s${n}_${i + 1}`] = (dpShape(f, n, (i + .5) / 16) + 1) / 2; sets[`l${n}_shape`] = dpTo(f, `l${n}_shape`, "Drawn"); for (const [id, v] of Object.entries(sets)) lyTurn(f, id, v); f.live.get(`l${n}_shape`)?.set(sets[`l${n}_shape`]); } return { move: (x, y) => { const i = Math.min(15, Math.floor(x * 16)), v = dpClamp((.5 - y) / .84 + .5), a = last === null ? i : last; for (let k = Math.min(a, i); k <= Math.max(a, i); k++) { sets[`s${n}_${k + 1}`] = v; lyTurn(f, `s${n}_${k + 1}`, v); } last = i; }, end: () => dpSet(f, sets, "shape") }; });
    if (own) { const hands = el("div", "dp-hands"), step = el("input"), tall = el("input"); for (const [i, lo, hi, name] of [[step, 1, 16, "Step"], [tall, -100, 100, "Height"]]) { const l = el("label"); i.type = "range"; i.min = lo; i.max = hi; i.addEventListener("wheel", (e) => e.stopPropagation()); l.append(name, i); hands.append(l); } step.value = 1; const see = () => { tall.value = Math.round(dpVal(f, `s${n}_${step.value}`) * 200 - 100); dpTrack(step); dpTrack(tall); }; see(); step.oninput = see; tall.oninput = () => { dpTrack(tall); lyTurn(f, `s${n}_${step.value}`, (tall.value / 100 + 1) / 2); }; tall.onchange = () => dpSet(f, { [`s${n}_${step.value}`]: (tall.value / 100 + 1) / 2, [`l${n}_shape`]: dpTo(f, `l${n}_shape`, "Drawn") }, "shape"); right.append(hands); } }
  return [dpTwo(left, right)];
}
const dpNotesPart = (f) => [dpTwo(dpBox("Voices", dpRow(f, ["mode", "chord", "glide", "vel", "life"])), dpBox("Pitch", dpRow(f, ["p_amt", "p_time", "vib", "vib_rate", "vib_fade"]))), dpBox("Arp", dpRow(f, ["arp", "arp_rate", "arp_oct", "arp_gate", "arp_swing"])), dpBox("The front knobs", dpRow(f, f.p.params.slice(1, 9).map(k => k.id)))];

// ── the wires as a list, and the effects ─────────────────────────────────
function dpWiresPart(f) {
  const list = el("div", "dp-wires"); for (const i of DP_WIRES) {
    const row = el("div", "dp-wire"), amt = el("input"), id = `m${i}_amt`, read = el("b"), k = dpKnob(f, id); amt.type = "range"; amt.min = -100; amt.max = 100; amt.ariaLabel = k.name; amt.title = "How far. Left of the middle moves it the other way. Double-click for none"; const show = (v) => { amt.value = Math.round(v * 200 - 100); dpTrack(amt); read.textContent = `${amt.value > 0 ? "+" : ""}${amt.value}%`; }; amt.set = show; show(lyNow(f, id)); f.live.set(id, amt);
    amt.oninput = () => { dpTrack(amt); read.textContent = `${amt.value > 0 ? "+" : ""}${amt.value}%`; lyTurn(f, id, (amt.value / 100 + 1) / 2); }; amt.onchange = () => lyTurn(f, id, (amt.value / 100 + 1) / 2, true); amt.ondblclick = () => { show(.5); lyTurn(f, id, .5, true); }; amt.addEventListener("wheel", (e) => e.stopPropagation());
    row.append(el("small", "", i), dpPick(f, `m${i}_src`, "bare"), el("span", "dp-to", "moves"), dpPick(f, `m${i}_to`, "bare"), amt, read, btn("×", "dp-off", () => { dpUnwire(f, i); squash(row); }, "Take this wire off")); list.append(row); dpOf(f).watch.push({ ids: [`m${i}_src`, `m${i}_to`], key: "", draw: () => { row.classList.toggle("off", !dpAt(f, `m${i}_src`) || !dpAt(f, `m${i}_to`)); row.style.setProperty("--h", dpHue(dpAt(f, `m${i}_src`))); } });
  } return [list];
}
const DP_FX = [["Dirt", "drive", ["drive", "drive_type", "crush"]], ["Polish", "polish", ["polish", "glue"]], ["Chorus", "chorus", ["chorus", "cho_rate"]], ["Phaser", "phaser", ["phaser", "pha_rate"]], ["Echo", "delay", ["delay", "d_time", "d_fb", "d_tone", "d_cross"]], ["Reverb", "rev", ["rev", "rev_size", "rev_tone", "shimmer"]], ["Pump", "pump", ["pump", "pump_rate"]], ["Tone", "", ["low", "mid", "mid_f", "high", "locut"]], ["Out", "", ["width", "anchor", "volume"]]];
function dpFxPart(f) { const wrap = el("div", "dp-fx"); DP_FX.forEach(([name, main, ids], i) => { const box = dpBox(name, dpRow(f, ids)); box.style.setProperty("--h", (i * 38 + 300) % 360); if (main) dpOf(f).watch.push({ ids: [main], key: "", draw: () => box.classList.toggle("lit", dpVal(f, main) > .005) }); else box.classList.add("lit"); wrap.append(box); }); return [wrap]; }

// ── why ──────────────────────────────────────────────────────────────────
function dpWhyPage(f) {
  const wrap = el("div", "dp-why"), top = el("section", "dp-honest"), link = (text, url) => { const a = el("a", "", text); a.href = url; a.target = "_blank"; a.rel = "noopener"; return a; }, p = (...bits) => { const n = el("p"); n.append(...bits); return n; };
  top.append(el("h3", "", "What is known, and what isn't"), p("Nobody has shown that a single synth sound releases dopamine. What was shown: dopamine rises while people hear music they love (", link("8 people, 2011", "https://doi.org/10.1038/nn.2726"), "), and a drug that raises or lowers dopamine raises or lowers how much they enjoy music (", link("27 people, 2019", "https://doi.org/10.1073/pnas.1811878116"), "). Another study points to the body's own opioids too (", link("15 people, 2017", "https://doi.org/10.1038/srep41952"), ")."), p("These sounds borrow ideas from that work and its neighbours. The step from a study to a preset is our own choice, and what gives you goosebumps depends on you, the song and the moment."));
  const cards = DP_WHY.map((w) => { const c = el("section", "dp-fact"), from = el("div", "dp-from"); c.style.setProperty("--h", w.hue); w.from.forEach(([who, year, many, url]) => from.append(link(`${who}, ${year}`, url), el("small", "", many))); const mine = f.p.presets.map((_, n) => n).filter(n => dpTag(f.p, n).traits.includes(w.id)).sort((a, b) => dpTag(f.p, a).traits.indexOf(w.id) - dpTag(f.p, b).traits.indexOf(w.id)); let at = 0; c.append(el("h4", "", w.name), el("p", "", w.found), el("p", "dp-but", w.but), from); if (mine.length) { const b = btn("Hear one", "dp-plain", () => { const n = mine[at++ % mine.length]; lyPick(f, n); dpHear(f); b.textContent = f.p.presets[n].name; squash(b); }, `Goes through the ${mine.length} sounds that lean on this`); c.append(b); } return c; });
  wrap.append(top, ...cards); dpIn([top, ...cards.slice(0, 9)], 30); return [wrap];
}

// ── the four pages, and every frame ──────────────────────────────────────
LY_OWN.dopamine = {
  tabs: [["ask", "Ask"], ["play", "Play"], ["build", "Build"], ["why", "Why"]],
  page(f) {
    const d = dpOf(f); d.watch = []; d.anim = []; d.wires = []; if (f.page === "ask") return dpAskPage(f); if (f.page === "build") return dpBuildPage(f); if (f.page === "why") return dpWhyPage(f);
    const row = el("div", "ly-row dp-big"); row.style.setProperty("--n", 8); row.append(...f.p.params.slice(1, 9).map(k => lyMade(f, k.id))); return [row];
  },
  frame(f, dt) {
    const d = dpOf(f), t = still.matches ? 2.2 : f.see.time; d.hold = f.see.level > .03 ? Math.min(1, d.hold + dt / 4) : 0; if (!d.watch.length && !d.anim.length) return; if (f.page === "build") d.wires = dpWires(f);
    for (const w of d.watch) { const W = w.cv ? w.cv.clientWidth : 1, H = w.cv ? w.cv.clientHeight : 1; if (!W || !H) continue; const key = `${f.preset}|${W}|${H}|` + w.ids.map(id => (id === "preset" ? "" : dpVal(f, id))).join(); if (key === w.key) continue; w.key = key; if (w.cv && w.draw.length) w.draw(sizeCanvas(w.cv, W, H), W, H); else w.draw(); }
    for (const a of d.anim) { const W = a.cv.clientWidth, H = a.cv.clientHeight; if (W && H && a.cv.isConnected) a.draw(sizeCanvas(a.cv, W, H), W, H, t); }
  },
};
