// Kimbala's songbook: tunes to learn on a real kalimba. Old tunes that belong to everybody, laid out
// here for the seventeen tines of a kalimba in C, and a few made for FruityLang.
//
// A note is a letter: small ones are the low octave, capitals the one above, C' and up the highest.
// / is half a beat, // a quarter, a dot makes it half as long again, each - adds a beat, r rests.
// Under it: the note the other thumb plays at the start of each bar (two with a comma: half each).
"use strict";

const KT_SONGS = [
  // name, where from, beats in a bar, beats a minute, how hard (1 to 3), tune, bass
  ["Hot Cross Buns", "England, before 1800", 4, 88, 1, "E D C- | E D C- | C/ C/ C/ C/ D/ D/ D/ D/ | E D C-", "c g,c | c g,c | c g | c g,c"],
  ["Twinkle, Twinkle", "France, 1761", 4, 92, 1, "C C G G | A A G- | F F E E | D D C- | G G F F | E E D- | G G F F | E E D- | C C G G | A A G- | F F E E | D D C-", "c c | f c | f c | g c | c f | c g | c f | c g | c c | f c | f c | g c"],
  ["Mary Had a Little Lamb", "Boston, 1830", 4, 104, 1, "E D C D | E E E- | D D D- | E G G- | E D C D | E E E E | D D E D | C---", "c | c | g | c | c | c | g | c"],
  ["Ode to Joy", "Beethoven, 1824", 4, 108, 1, "E E F G | G F E D | C C D E | E. D/ D- | E E F G | G F E D | C C D E | D. C/ C- | D D E C | D E/ F/ E C | D E/ F/ E D | C D g- | E E F G | G F E D | C C D E | D. C/ C-", "c | g | c | g | c | g | c | g c | g | g | g | a g | c | g | c | g c"],
  ["Frère Jacques", "France, about 1780", 4, 100, 1, "C D E C | C D E C | E F G- | E F G- | G/ A/ G/ F/ E C | G/ A/ G/ F/ E C | C g C- | C g C-", "c | c | c | c | c | c | c | c"],
  ["London Bridge", "England, 1744", 4, 104, 1, "G. A/ G F | E F G- | D E F- | E F G- | G. A/ G F | E F G- | D- G- | E C-- ", "c | c | g | c | c | c | g | c"],
  ["Au Clair de la Lune", "France, 1700s", 4, 96, 1, "C C C D | E- D- | C E D D | C--- | C C C D | E- D- | C E D D | C--- | D D D D | a- a- | D C b a | g--- | C C C D | E- D- | C E D D | C---", "c | c g | c g | c | c | c g | c g | c | g | f | g | g | c | c g | c g | c"],
  ["Row, Row, Row Your Boat", "America, 1852", 3, 132, 1, "C-- | C-- | C- D | E-- | E- D | E- F | G-- | G-- | C' C' C' | G G G | E E E | C C C | G- F | E- D | C-- | C--", "c | c | c | c | c | c | c | c | c | g | c | c | g | g | c | c"],
  ["This Old Man", "England, 1870s", 4, 112, 1, "G E G- | G E G- | A G F E | D E F- | E/ F/ G C C | C/ C/ C/ D/ E/ F/ G | G D D F | E D C-", "c | c | f | g | c | c | g | g c"],
  ["Lavender's Blue", "England, 1670s", 3, 112, 1, "C G G | G F/ E/ D/ C/ | C A A | A-- | C G G | G F/ E/ D/ C/ | F E D | C--", "c | c | f | f | c | c | g | c"],
  ["Skip to My Lou", "America, 1840s", 4, 116, 1, "E C E/ E/ G | E C E- | D b D/ D/ F | D b D- | E C E/ E/ G | E C E- | D E/ F/ E D | C C C-", "c | c | g | g | c | c | g | c"],
  ["Yankee Doodle", "America, 1750s", 4, 120, 2, "C C D E | C E D g | C C D E | C- b g | C C D E | F E D C | b g a b | C- C-", "c | c g | c | c g | c | f | g | c"],
  ["Old MacDonald", "England, 1706", 4, 116, 1, "C C C g | a a g- | E E D D | C--- | C C C g | a a g- | E E D D | C---", "c | f c | c g | c | c | f c | c g | c"],
  ["Jingle Bells", "James Pierpont, 1857", 4, 126, 1, "E E E- | E E E- | E G C. D/ | E--- | F F F. F/ | F E E E/ E/ | E D D E | D- G- | E E E- | E E E- | E G C. D/ | E--- | F F F. F/ | F E E E/ E/ | G G F D | C---", "c | c | c | c | f | c | g | g | c | c | c | c | f | c | g | c"],
  ["Silent Night", "Franz Gruber, 1818", 3, 84, 2, "G. A/ G | E-- | G. A/ G | E-- | D'- D' | B-- | C'- C' | G-- | A- A | C'. B/ A | G. A/ G | E-- | A- A | C'. B/ A | G. A/ G | E-- | D'- D' | r-- | B- D' | C'-- | E'-- | C' G E | G. F/ D | C-- | C--", "c | c | c | c | g | g | c | c | f | f | c | c | f | f | c | c | g | g | g | c | c | c | g | c | c"],
  ["We Wish You a Merry Christmas", "England, 1500s", 3, 138, 2, "r- G | C' C'/ D'/ C'/ B/ | A A A | D' D'/ E'/ D'/ C'/ | B G G | E' E'/ E'/ D'/ C'/ | A G G/ G/ | A D' B | C'-- ", "g | c | f | g | g | c | f | g | c"],
  ["Good King Wenceslas", "Finland, 1582", 4, 116, 1, "C C C D | C C g- | a g a b | C- C- | C C C D | C C g- | a g a b | C- C- | G F E D | E D C- | a g a b | C- C- | g g a b | C C D- | G F E D | C- F- | C---", "c | c g | f | c | c | c g | f | c | c | c | f | c | g | c g | c | f | c"],
  ["Joy to the World", "Lowell Mason, 1848", 4, 104, 2, "C'- B. A/ | G-- F | E- D- | C-- G | A-- A | B-- B | C'-- C' | C'/ B/ A/ G/ G. F/ | E- r C' | C'/ B/ A/ G/ G. F/ | E E E E/ F/ | G- r F/ E/ | D D D D/ E/ | F- r E/ D/ | C C'- A | G. F/ E F | E- D- | C---", "c | c | g | c | f | g | c | c | c | c | c | c | g | g | c | c | g | c"],
  ["Auld Lang Syne", "Scotland, 1700s", 4, 92, 2, "r-- g | C. C/ C E | D. C/ D E | C. C/ E G | A-- A | G. E/ E C | D. C/ D E | C. a/ a g | C-- A | G. E/ E C | D. C/ D A | G. E/ E G | A-- C' | G. E/ E C | D. C/ D E | C. a/ a g | C---", "g | c | g | c | f | c | g | f g | c | c | g | c | f | c | g | f g | c"],
  ["Amazing Grace", "William Walker, 1835", 3, 84, 1, "r- g | C- E/ C/ | E- D | C- a | g- g | C- E/ C/ | E- D | G-- | G- E | G. E/ E/ C/ | E- D | C- a | g- g | C- E/ C/ | E- D | C--", "g | c | c | f | c | c | c | g | g | c | c | f | c | c | g | c"],
  ["When the Saints Go Marching In", "America, 1800s", 4, 126, 1, "r C E F | G--- | r C E F | G--- | r C E F | G- E- | C- E- | D--- | r E E D | C-- C | E- G G | F--- | r E/ F/ G- | E- C- | D- D- | C---", "c | c | c | c | c | c | c | g | g | c | c | f | f | c | g | c"],
  ["Oh! Susanna", "Stephen Foster, 1848", 4, 120, 2, "r-- C/ D/ | E G G. A/ | G E C. D/ | E E D C | D-- C/ D/ | E G G. A/ | G E C. D/ | E E D D | C-- r | F- F- | A A- A | G G E C | D-- C/ D/ | E G G. A/ | G E C. D/ | E E D D | C---", "g | c | c | c | g | c | c | g | c | f | f | c | g | c | c | g | c"],
  ["Aura Lee", "George Poulton, 1861", 4, 88, 1, "g C b C | D a D- | C b a b | C--- | g C b C | D a D- | C b a b | C--- | E E E- | E E E- | E D C D | E--- | E E F E | D a D C | b E D b | C---", "c | f | g | c | c | f | g | c | c | c | f | c | c | f | g | c"],
  ["My Bonnie", "Scotland, 1881", 3, 120, 2, "r- g | E D C | D C a | g e- | r- g | E D C | C b C | D-- | r- g | E D C | D C a | g e- | r- g | a D C | b a b | C--", "g | c | f | c | c | c | g | g | g | c | f | c | c | f | g | c"],
  ["Scarborough Fair", "England, 1600s", 3, 112, 2, "D- D | A- A | E. F/ E | D-- | r A C' | D'- C' | A B G | A-- | r- D' | D'- D' | C'- A | A G F | E C- | D- A | G- F | E D C | D--", "d | a | c | d | d | d | g | a | a | d | c | f | c | d | c | c | d"],
  ["Greensleeves", "England, 1580", 3, 116, 3, "r- a | C- D | E. F/ E | D- b | g. a/ b | C- a | a. g/ a | b- g | e- a | C- D | E. F/ E | D- b | g. a/ b | C. b/ a | g. f/ g | a-- | a-- | G-- | G. F/ E | D- b | g. a/ b | C- a | a. g/ a | b- g | e-- | G-- | G. F/ E | D- b | g. a/ b | C. b/ a | g. f/ g | a-- | a--", "a | a | c | g | g | a | f | e | e | a | c | g | g | a | e | a | a | c | c | g | g | a | f | e | e | c | c | g | g | a | e | a | a"],
  ["Brahms' Lullaby", "Brahms, 1868", 3, 84, 2, "r- E/ E/ | G- E/ E/ | G- E/ G/ | C' B. A/ | A G D/ E/ | F D D/ E/ | F- D/ F/ | B/ A/ G B | C'- C/ C/ | C'- A/ F/ | G- E/ C/ | F G A | G- C/ C/ | C'- A/ F/ | G- E/ C/ | F/ E/ D- | C--", "c | c | c | c | g | g | g | g | c | f | c | f | c | f | c | g | c"],
  ["Largo, New World", "Dvořák, 1893", 4, 60, 1, "E/. G// G- E/. D// | C- D/. E// G/. E// | D--- | E/. G// G- E/. D// | C- D/. E// D/. C// | C--- | A/. C'// C'- B/ G/ | A- A/ C'/ B/ G/ | A--- | E/. G// G- E/. D// | C- D/ E/ D/ C/ | C---", "c | f | g | c | f | c | f | f | f | c | g | c"],
  ["Morning Mood", "Edvard Grieg, 1875", 3, 112, 2, "G E D | C D E | G E D | C D/ E/ D/ E/ | G E G | A E A | G E D | C-- | G E D | C D E | G E D | C D/ E/ D/ E/ | G E G | A E A | G E D | C--", "c | c | c | c | c | a | c | c | c | c | c | c | c | a | c | c"],
  ["Minuet", "Christian Petzold, 1725", 3, 120, 3, "G C/ D/ E/ F/ | G C C | A F/ G/ A/ B/ | C' C C | F G/ F/ E/ D/ | E F/ E/ D/ C/ | b C/ D/ E/ C/ | D-- | G C/ D/ E/ F/ | G C C | A F/ G/ A/ B/ | C' C C | F G/ F/ E/ D/ | E F/ E/ D/ C/ | D E/ D/ C/ b/ | C--", "c | c | f | c | g | c | g | g | c | c | f | c | g | c | g | c"],
  ["Canon", "Johann Pachelbel, 1680s", 4, 84, 3, "E'- D'- | C'- B- | A- G- | A- B- | E' C'/ D'/ E' C'/ D'/ | E'/ E/ F/ G/ A/ B/ C'/ D'/ | C' E/ F/ G E/ F/ | G/ A/ G/ F/ G/ E/ F/ G/ | F A/ G/ F E/ D/ | E/ D/ C/ D/ E/ F/ G/ A/ | F A/ G/ A B/ C'/ | G/ A/ B/ C'/ D'/ E'/ D'/ B/ | C'---", "c g | a e | f c | f g | c g | a e | f c | f g | f c | a e | f c | f g | c"],
  ["Simple Gifts", "Joseph Brackett, 1848", 4, 108, 2, "r-- g | C C/ D/ E C/ E/ | G G/ F/ E D/ C/ | D D D D | D/ E/ D/ b/ g g | C C/ D/ E C/ E/ | G F/ E/ D D/ E/ | F F E E | C- C- | G- E- | D/ E/ D/ C/ D E | F G E/ D/ C | D D/ E/ D g | C- C D | E F/ E/ D D | E E/ D/ C C | C---", "g | c | c | g | g | c | g | f c | c | c | g | f c | g | c | g | c | c"],
  ["Drunken Sailor", "Sea shanty, 1830s", 4, 120, 2, "A A/ A/ A A/ A/ | A D F A | G G/ G/ G G/ G/ | G C E G | A A/ A/ A A/ A/ | A B C' D' | C' A G E | D- D- | A-- A | A D F A | G-- G | G C E G | A-- A | A B C' D' | C' A G E | D- D-", "d | d | c | c | d | d | a | d | d | d | c | c | d | d | a | d"],
  ["Red River Valley", "Canada, 1890s", 4, 112, 1, "r- g C | E E E D | E D C- | r- g C | E C E G | F E D- | r- G F | E E D C | D E G F | r- a a | g b C D | E D C- | C---", "g | c | c | c | c | g | g | c | g | f | g | c | c"],
  ["Happy Birthday", "Patty and Mildred Hill, 1893", 3, 104, 1, "r- g/. g// | a g C | b- g/. g// | a g D | C- g/. g// | G E C | b a F/. F// | E C D | C--", "g | c | g | g | c | c | f | c g | c"],
  ["Sakura", "Japan, 1800s", 4, 76, 1, "a a b- | a a b- | a b C b | a b/ a/ f- | e c e f | e e/ c/ b- | a b C b | a b/ a/ f- | e c e f | e e/ c/ b- | a a b- | a a b- | e f b/ a/ f | e---", "e | e | e | f | c | e | e | f | c | e | e | e | e | e"],
  ["Arirang", "Korea, 1800s", 3, 92, 2, "G. A/ G/ A/ | C'. D'/ C'/ D'/ | E' D'/ E'/ C'/ A/ | G. A/ G/ A/ | C'. D'/ C'/ A/ | G/ E/ D/ E/ C | C-- | G- G | G- E | G A C' | D'- C'/ D'/ | E' D'/ C'/ A/ G/ | A. G/ A/ C'/ | G/ E/ D/ E/ C | C--", "c | c | a | g | f | c g | c | c | c | f | g | c | f | c | c"],
  ["First Light", "Made for FruityLang", 4, 84, 2, "E/ G/ C'/ G/ E/ G/ B/ G/ | A/ C/ E/ A/ G/ E/ C | F/ A/ C'/ A/ F/ A/ E'/ C'/ | D'- B/ A/ G | E/ G/ C'/ G/ E/ G/ B/ G/ | A/ C/ E/ A/ C'/ B/ A | F/ A/ C'/ E'/ D'/ B/ G/ D/ | C---", "c e | a c | f a | g | c e | a e | f g | c"],
  ["Rain on Tin", "Made for FruityLang", 4, 112, 3, "A/ E'/ A/ C'/ A/ E'/ D'/ C'/ | A/ E'/ A/ C'/ B/ D'/ G/ B/ | F/ C'/ F/ A/ F/ C'/ B/ A/ | G/ B/ E/ G/ E/ G/ B/ D'/ | A/ E'/ A/ C'/ A/ E'/ D'/ C'/ | A/ E'/ A/ C'/ B/ D'/ G/ B/ | F/ A/ C'/ E'/ G/ B/ D'/ B/ | A---", "a a | a g | f f | e e | a a | a g | f g | a"],
  ["Lanterns", "Made for FruityLang", 3, 92, 1, "E G C' | B- G | A F C | E-- | E G C' | D'- B | A B/ A/ G | C'-- | D' C' A | G- E | F A C' | B-- | E G C' | A- F | E D/ E/ D | C--", "c | e | f | c | c | g | f | c | f | c | f | g | c | f | g | c"],
  ["Two Thumbs", "Made for FruityLang", 4, 96, 1, "C E C E | D F D F | E G E G | F A G- | C E C E | D F D F | E D C D | C---", "c c | d d | e e | f g | c c | d d | c g | c"],
  ["Slow River", "Made for FruityLang", 3, 72, 1, "G-- | E- D | C- E | D-- | A-- | G- E | D- E | C-- | A- C' | B- G | A- F | E-- | F- A | G- E | D- D | C--", "c | a | f | g | f | c | g | a | f | e | f | c | f | c | g | c"],
];

const KT_NOTE = { c: 60, d: 62, e: 64, f: 65, g: 67, a: 69, b: 71 };
/** One line of the book as notes: [beat, length, note, is it the bass]. */
function klnNotes(song, bass = true) {
  const [, , per, , , tune, low] = song, out = [], bars = tune.split("|").map(b => b.trim()), under = low.split("|").map(b => b.trim());
  bars.forEach((bar, i) => {
    let at = i * per; for (const w of bar.split(/\s+/)) { const m = /^([a-gA-Gr])('?)(.*)$/.exec(w); let len = 1; for (const ch of m[3]) len = ch === "/" ? len / 2 : ch === "." ? len * 1.5 : len + 1; if (m[1] !== "r") out.push([at, len, KT_NOTE[m[1].toLowerCase()] + (m[1] < "a" ? 12 : 0) + (m[2] ? 12 : 0), false]); at += len; }
    if (bass && under[i]) { const two = under[i].split(/[\s,]+/), gap = per / two.length; two.forEach((n, k) => { const t = i * per + (per === 3 && k ? 2 : k * Math.max(1, gap)), v = KT_NOTE[n]; if (!out.some(o => Math.abs(o[0] - t) < .01 && Math.abs(o[2] - v) < 1)) out.push([t, Math.min(gap, per), v, true]); }); }
  });
  return out.sort((a, b) => a[0] - b[0] || b[2] - a[2]);
}
const klnBeats = (song) => song[5].split("|").length * song[2];
