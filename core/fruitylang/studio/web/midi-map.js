// MIDI controllers: which ones FruityLang knows, and the sums behind a link. No page in here, so
// tests can run it by itself (tests/test_controllers.py). learn.js does the rest.
//
// The numbers are what each controller sends as it leaves the factory. `to` is what it does until
// someone links it to something else:
//   sel:1..8     the main knobs of the sound you play      sel:volume, sel:pan
//   bank:1..8:…  mixer tracks, eight at a time             mix:0:volume  the master
//   pick:1..8    choose a sound                            do:…          play, stop, record...
"use strict";

const mlRow = (t, label, nums, to, more = {}) => nums.map((n, i) => ({ t, kind: "cc", ch: -1, n, label: `${label} ${i + 1}`, to: to ? to(i + 1) : "", ...more }));
const mlOne = (t, label, n, to, more = {}) => ({ t, kind: "cc", ch: -1, n, label, to, ...more });
const mlRun8 = (from) => Array.from({ length: 8 }, (_, i) => from + i);
const ML_SEL = (i) => `sel:${i}`, ML_VOL = (i) => `bank:${i}:volume`, ML_PAN = (i) => `bank:${i}:pan`, ML_MUTE = (i) => `bank:${i}:mute`, ML_SOLO = (i) => `bank:${i}:solo`, ML_PICK = (i) => `pick:${i}`, ML_NOTE = { kind: "note" };
const ML_ARTURIA = [74, 71, 76, 77, 93, 18, 19, 16];
/** keys: it has some to play. rest: more of it than is listed here sets itself up as it is moved. lit: it shows what is on. */
const ML_KNOWN = [
  { name: "Akai MPK mini", match: /mpk\s*mini\s*(3|mk\s*3|mk\s*iii|iv|4|plus)/i, keys: true, lay: mlRow("knob", "Knob", mlRun8(70), ML_SEL) },
  { name: "Akai LPD8", match: /lpd\s*8/i, keys: true, rest: true, lay: mlRow("knob", "Knob", mlRun8(70), ML_SEL) },
  { name: "Akai MPD218", match: /mpd\s*218/i, keys: true, rest: true, lay: mlRow("knob", "Knob", [3, 9, 12, 13, 14, 15], ML_SEL) },
  { name: "Akai MIDImix", match: /midi\s*mix/i, lit: true, lay: [
    ...mlRow("knob", "Top knob", [16, 20, 24, 28, 46, 50, 54, 58], ML_SEL), ...mlRow("knob", "Middle knob", [17, 21, 25, 29, 47, 51, 55, 59]), ...mlRow("knob", "Low knob", [18, 22, 26, 30, 48, 52, 56, 60], ML_PAN),
    ...mlRow("button", "Mute", [1, 4, 7, 10, 13, 16, 19, 22], ML_MUTE, ML_NOTE), ...mlRow("button", "Rec arm", [3, 6, 9, 12, 15, 18, 21, 24], ML_PICK, ML_NOTE),
    ...mlRow("fader", "Fader", [19, 23, 27, 31, 49, 53, 57, 61], ML_VOL), mlOne("fader", "Master", 62, "mix:0:volume"), mlOne("button", "Bank left", 25, "do:bank-", ML_NOTE), mlOne("button", "Bank right", 26, "do:bank+", ML_NOTE)] },
  { name: "Akai APC mini", match: /apc\s*mini/i, lit: true, lay: [...mlRow("fader", "Fader", mlRun8(48), ML_VOL), mlOne("fader", "Master", 56, "mix:0:volume"), ...mlRow("button", "Track", mlRun8(100), ML_PICK, ML_NOTE), ...mlRow("button", "Scene", mlRun8(112), ML_MUTE, ML_NOTE)] },
  { name: "Novation Launch Control XL", match: /lcxl\s*3|launch\s*control\s*xl\s*3/i, lay: [...mlRow("knob", "Top knob", mlRun8(13), ML_SEL), ...mlRow("knob", "Middle knob", mlRun8(21)), ...mlRow("knob", "Low knob", mlRun8(29), ML_PAN), ...mlRow("fader", "Fader", mlRun8(5), ML_VOL), ...mlRow("button", "Top button", mlRun8(37), ML_PICK), ...mlRow("button", "Low button", mlRun8(45), ML_MUTE)] },
  { name: "Novation Launch Control XL", match: /launch\s*control\s*xl/i, lay: [...mlRow("knob", "Top knob", mlRun8(13), ML_SEL), ...mlRow("knob", "Middle knob", mlRun8(29)), ...mlRow("knob", "Low knob", mlRun8(49), ML_PAN), ...mlRow("fader", "Fader", mlRun8(77), ML_VOL),
    ...mlRow("button", "Focus", [41, 42, 43, 44, 57, 58, 59, 60], ML_PICK, ML_NOTE), ...mlRow("button", "Control", [73, 74, 75, 76, 89, 90, 91, 92], ML_MUTE, ML_NOTE), mlOne("button", "Up", 104, "do:prev"), mlOne("button", "Down", 105, "do:next"), mlOne("button", "Left", 106, "do:bank-"), mlOne("button", "Right", 107, "do:bank+")] },
  { name: "Novation Launchkey", match: /launchkey/i, keys: true, rest: true, lay: [...mlRow("knob", "Knob", mlRun8(21), ML_SEL), mlOne("button", "Play", 115, "do:play"), mlOne("button", "Record", 117, "do:record"), mlOne("button", "Track left", 103, "do:prev"), mlOne("button", "Track right", 102, "do:next")] },
  { name: "Arturia MiniLab 3", match: /minilab\s*3/i, keys: true, lay: [...mlRow("knob", "Knob", ML_ARTURIA, ML_SEL), ...mlRow("fader", "Fader", [82, 83, 85, 17], ML_VOL)] },
  { name: "Arturia MiniLab", match: /minilab/i, keys: true, rest: true, lay: [74, 71, 76, 77, 93, 73, 75].map((n, i) => mlOne("knob", `Knob ${i + 2}`, n, ML_SEL(i + 2))) },
  { name: "Arturia KeyLab", match: /keylab/i, keys: true, rest: true, lay: mlRow("knob", "Knob", ML_ARTURIA, ML_SEL) },
  { name: "Arturia BeatStep", match: /beatstep(?!\s*pro)/i, keys: true, lay: [...mlRow("knob", "Knob", [7, 74, 71, 76, 77, 93, 73, 75], ML_SEL), ...[114, 18, 19, 16, 17, 91, 79, 72].map((n, i) => mlOne("knob", `Knob ${i + 9}`, n, ML_VOL(i + 1)))] },
  { name: "Korg nanoKONTROL2", match: /nanokontrol\s*2/i, lit: true, lay: [...mlRow("knob", "Knob", mlRun8(16), ML_PAN), ...mlRow("button", "Solo", mlRun8(32), ML_SOLO), ...mlRow("button", "Mute", mlRun8(48), ML_MUTE), ...mlRow("button", "Rec", mlRun8(64), ML_PICK), ...mlRow("fader", "Fader", mlRun8(0), ML_VOL),
    mlOne("button", "Track left", 58, "do:bank-"), mlOne("button", "Track right", 59, "do:bank+"), mlOne("button", "Cycle", 46, "do:loop"), mlOne("button", "Marker left", 61, "do:prev"), mlOne("button", "Marker right", 62, "do:next"), mlOne("button", "Back", 43, "do:undo"), mlOne("button", "Forward", 44, "do:redo"), mlOne("button", "Stop", 42, "do:stop"), mlOne("button", "Play", 41, "do:play"), mlOne("button", "Record", 45, "do:record")] },
  { name: "Behringer X-Touch Mini", match: /x-?\s*touch\s*mini/i, lay: [...mlRow("knob", "Knob", mlRun8(1), ML_SEL), ...mlRow("button", "Top button", mlRun8(8), ML_PICK, ML_NOTE), ...mlRow("button", "Low button", mlRun8(16), ML_MUTE, ML_NOTE), mlOne("fader", "Fader", 9, "mix:0:volume")] },
  { name: "Komplete Kontrol", match: /komplete\s*kontrol/i, keys: true, lay: mlRow("knob", "Knob", mlRun8(14), ML_SEL) },
  { name: "Alesis VI", match: /\bvi\s*(49|61)\b/i, keys: true, rest: true, lay: mlRow("knob", "Knob", mlRun8(20), ML_SEL) },
  // a mixing desk that speaks Mackie Control, and the port many keyboards have for it
  { name: "Mackie Control", match: /mackie|\bmcu\b|\bhui\b|x-?\s*touch|platform\s*[mx]/i, lay: [
    ...mlRow("knob", "Knob", mlRun8(16), ML_PAN, { turns: "sign" }), ...mlRow("button", "Rec", mlRun8(0), ML_PICK, ML_NOTE), ...mlRow("button", "Solo", mlRun8(8), ML_SOLO, ML_NOTE), ...mlRow("button", "Mute", mlRun8(16), ML_MUTE, ML_NOTE),
    ...Array.from({ length: 8 }, (_, i) => ({ t: "fader", kind: "bend", ch: i, n: 0, label: `Fader ${i + 1}`, to: ML_VOL(i + 1) })), { t: "fader", kind: "bend", ch: 8, n: 0, label: "Master", to: "mix:0:volume" },
    mlOne("button", "Bank left", 46, "do:bank-", ML_NOTE), mlOne("button", "Bank right", 47, "do:bank+", ML_NOTE), mlOne("button", "Cycle", 86, "do:loop", ML_NOTE), mlOne("button", "Click", 89, "do:metro", ML_NOTE), mlOne("button", "Stop", 93, "do:stop", ML_NOTE), mlOne("button", "Play", 94, "do:play", ML_NOTE), mlOne("button", "Record", 95, "do:record", ML_NOTE)] },
];
/** The name without what Windows adds when the same one was plugged in elsewhere: "2- MPK mini 3". */
const mlDevName = (n) => String(n || "").replace(/^\d+\s*-\s*/, "").trim();
const mlKnow = (name) => (/\bmcu\b|mackie/i.test(name) ? ML_KNOWN.at(-1) : ML_KNOWN.find(k => k.match.test(name)) || null);

// ── what an unknown controller's control may be used for by itself ───────
/** Numbers with a meaning of their own on every instrument: wheels, pedals, banks, and "all notes off". */
const mlSpoken = (n) => n <= 2 || n === 4 || n === 5 || n === 6 || n === 11 || n === 38 || (n >= 64 && n <= 69) || n === 84 || n === 88 || (n >= 96 && n <= 101) || n >= 120;

// ── knobs that turn without end say steps, in one of three ways ───────────
/** Steps in one message, right is up. */
const mlCount = (v, how) => (how === "offset" ? v - 64 : how === "sign" ? (v & 64 ? -(v & 63) : v) : v < 64 ? v : v - 128);
/** How a control counts, by what it has sent so far: "" while that isn't sure yet.
    A plain knob never says the same number twice in a row; an endless one mostly does. */
function mlGuess(vals) {
  if (vals.length < 3) return ""; let same = 0; for (let i = 1; i < vals.length; i++) if (vals[i] === vals[i - 1]) same++;
  if (same >= 2 && !vals.every(v => v === 0 || v === 127)) {
    const low = vals.some(v => v >= 1 && v <= 12), high = vals.some(v => v >= 116), up = vals.some(v => v > 64 && v <= 76), down = vals.some(v => v < 64 && v >= 52), fits = vals.every(v => (v >= 1 && v <= 12) || v >= 116 || (v >= 52 && v <= 76 && v !== 64));
    if (fits) { if (high) return up || down ? "abs" : "twos"; if (low) return up ? "sign" : down ? "abs" : "twos"; return "offset"; }
  }
  return vals.length >= 4 && new Set(vals).size >= 3 ? "abs" : "";
}

// ── from the hand to the value ───────────────────────────────────────────
const mlClamp = (x) => Math.max(0, Math.min(1, x));
/** Where a control stands (0..1) as a value: bent, then between two limits. `lo` above `hi` turns it round. */
function mlShape(x, l = {}) { const c = l.curve || 0, lo = l.lo ?? 0, hi = l.hi ?? 1; x = mlClamp(x); return lo + (hi - lo) * (c > 0 ? x ** (1 + 3 * c) : c < 0 ? 1 - (1 - x) ** (1 - 3 * c) : x); }
/** And back: where the control would stand for this value. */
function mlBack(v, l = {}) { const c = l.curve || 0, lo = l.lo ?? 0, hi = l.hi ?? 1; if (hi === lo) return 0; const y = mlClamp((v - lo) / (hi - lo)); return c > 0 ? y ** (1 / (1 + 3 * c)) : c < 0 ? 1 - (1 - y) ** (1 / (1 - 3 * c)) : y; }
/** A knob that isn't where the value is. `r` remembers its last place and whether it has hold.
    jump: the value goes to the knob. pickup: nothing until they meet. scale: the value moves
    along at once, slower or faster, so that both reach the end together. null: nothing changes. */
function mlTake(r, x, at, how = "scale") {
  const was = r.x; r.x = x; if (how === "jump" || r.on) { r.on = true; return x; }
  if (Math.abs(x - at) < .012 || (was !== undefined && (was - at) * (x - at) <= 0)) { r.on = true; return x; }
  if (how === "pickup" || was === undefined || x === was) return null;
  const to = x > was ? (was >= 1 ? 1 : at + (x - was) * (1 - at) / (1 - was)) : was <= 0 ? 0 : at + (x - was) * at / was;
  if (Math.abs(x - to) < .012) r.on = true; return mlClamp(to);
}
/** A press of a button, by the value before and now. Some never say they were let go. */
const mlPress = (kind, v, was) => kind === "note" ? v > 0 : kind === "cc" ? v >= 64 && (was === undefined || was < 64 || (v === 127 && was === 127)) : true;

// ── a hand's movement as automation ──────────────────────────────────────
/** The fewest points that keep the shape: [[beat, value], ...] in order. */
function mlThin(pts, by = .008) {
  if (pts.length < 3) return pts.slice(); const [a, b] = [pts[0], pts.at(-1)]; let far = 0, k = 0;
  for (let i = 1; i < pts.length - 1; i++) { const f = b[0] > a[0] ? (pts[i][0] - a[0]) / (b[0] - a[0]) : 0, d = Math.abs(pts[i][1] - (a[1] + (b[1] - a[1]) * f)); if (d > far) { far = d; k = i; } }
  return far <= by ? [a, b] : [...mlThin(pts.slice(0, k + 1), by).slice(0, -1), ...mlThin(pts.slice(k), by)];
}
/** The value of drawn points ([beat, value, tension]) at a beat. */
function mlAt(points, beat) {
  if (beat <= points[0][0]) return points[0][1]; for (let i = 1; i < points.length; i++) { const [b, v, t] = points[i], [b0, v0] = points[i - 1]; if (beat <= b) { const f = b > b0 ? (beat - b0) / (b - b0) : 1; return v0 + (v - v0) * (t > 0 ? f ** (1 + t * 4) : t < 0 ? 1 - (1 - f) ** (1 - t * 4) : f); } } return points.at(-1)[1];
}
/** New movement written over a stretch of a clip: what was before and after it stays. */
function mlInto(points, fresh) {
  const from = fresh[0][0], to = fresh.at(-1)[0], before = points.filter(p => p[0] < from), after = points.filter(p => p[0] > to), eps = 1e-3;
  return [...before, ...(before.length ? [[Math.max(before.at(-1)[0], from - eps), mlAt(points, from - eps), 0]] : []), ...fresh.map(([b, v]) => [b, v, 0]), ...(after.length ? [[Math.min(after[0][0], to + eps), mlAt(points, to + eps), 0]] : []), ...after];
}

if (typeof module !== "undefined") module.exports = { ML_KNOWN, mlDevName, mlKnow, mlSpoken, mlCount, mlGuess, mlShape, mlBack, mlTake, mlPress, mlThin, mlAt, mlInto };
