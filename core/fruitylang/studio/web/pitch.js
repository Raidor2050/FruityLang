// Pitch's own face (see LY_OWN in suite.js). Its picture stands on the keys: the note you sing is a light above its
// key, and where it has been rises away from it. Left to right is pitch, down to up is time, one octave round and round.
// Live, from the sound itself (f.see.extra): note sung, note it should be, how far off, note that comes out, harmony one, harmony two, in, out.
"use strict";

const PX_NOTES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"], PX_IDS = PX_NOTES.map((_, i) => "n" + i), PX_KEEP = ["key", "scale", "ref", "live"], PX_LONG = 4.2, PX_MINE = 9;  // seconds from the keys to the top; which scale is "My notes"
/** As the engine lists them: [short, in full, its notes from the key up, a bit each]. */
const PX_SCALES = [["Any note", "The nearest note, whatever the key", 0xFFF], ["Major", "Only the notes of major", 0xAB5], ["Minor", "Only the notes of minor", 0x5AD], ["Major 5", "Major pentatonic: five notes that always fit", 0x295], ["Minor 5", "Minor pentatonic: five notes that always fit", 0x4A9], ["Harmonic", "Harmonic minor", 0x9AD], ["Blues", "The blues scale", 0x4E9], ["Dorian", "Dorian: minor with a brighter sixth", 0x6AD], ["Mixo", "Mixolydian: major with a lower seventh", 0x6B5], ["My notes", "The notes you switched on yourself, on the keys above", 0]];
const PX_SOURCES = ["One voice, sung or spoken", "For deep voices. It listens further down", "One note at a time: a guitar line, a flute, a bass", "Chords and whole songs. Pitch, formant and the effects work, but notes aren't corrected"];
const PX_APART = [null, 4, -3, 5, -5, 7, -7, 9, 12, -12, 24];  // about how far each harmony is, for the picture of the shape
const PX_STEPS = [[0], [0, 12], [0, 7], [0, 4, 7, 12], [12, 7, 4, 0], [0, 2], [0, 7, -5, 12, 4, -12, 9, 5]], PX_RATES = [2, 1.5, 1, .75, 2 / 3, .5, 1 / 3, .25];
const PX_ROWS = [["Tune", ["tune", "speed", "human", "flex", "vib", "glide"]], ["Key", ["key", "scale", "fine", "ref"]], ["My notes", PX_IDS], ["Voice", ["source", "shift", "formant", "mix", "out", "live"]], ["Harmony", ["harm", "harm2", "h_level", "h_wide", "twin"]], ["Vibrato", ["v_depth", "v_rate", "v_wait"]], ["Play", ["robot", "r_note", "whisper", "steps", "s_rate", "tape", "grit"]]];

// ── what the knobs say ───────────────────────────────────────────────────
const pxAt = (f, id) => (f.moving || {})[id] ?? lyNow(f, id), pxMany = (f, id) => f.p.params[f.p.at.get(id)].list.split(",").length, pxPick = (f, id) => Math.round(pxAt(f, id) * (pxMany(f, id) - 1));
const pxReal = (f, id) => { const k = f.p.params[f.p.at.get(id)], n = pxAt(f, id); return k.lo + (k.hi - k.lo) * n; }, pxCut = (v, lo = 0, hi = 1) => Math.max(lo, Math.min(hi, v));
/** A scale as twelve bits from C up, whatever its key. */
const pxTurned = (bits, key) => ((bits << key) | (bits >> (12 - key))) & 0xFFF;
const pxOwn = (f) => PX_NOTES.reduce((m, _, i) => m | (pxAt(f, "n" + i) > .5 ? 1 << i : 0), 0);
/** The notes that are allowed now, as twelve bits from C up. */
const pxAllowed = (f) => { const s = pxPick(f, "scale"); return s === PX_MINE ? pxOwn(f) : pxTurned(PX_SCALES[s][2], pxPick(f, "key")); };
const pxNotes = (bits) => Object.fromEntries(PX_NOTES.map((_, i) => ["n" + i, bits >> i & 1]));
const pxSpeed = (v) => (v < .35 ? "natural" : v < .8 ? "tight" : "hard");
const pxSt = (v, unit = " st") => { const r = Math.round(v * 10) / 10; return (r > 0 ? "+" : "") + (Number.isInteger(r) ? r : r.toFixed(1)) + unit; };
/** Several knobs as one change, so one undo takes them all back. */
function pxPut(f, all) {
  let any = false; f.touch = performance.now();
  for (const [id, v] of Object.entries(all)) {
    if (f.moving) delete f.moving[id]; if (!f.p.at.has(id) || Math.abs(lyNow(f, id) - v) < 1e-4) continue; any = true; lyTell(f, id, v);
    if (Math.abs(v - lyBase(f.p, f.preset, id)) < 1e-4) delete f.knobs[id]; else f.knobs[id] = +v.toFixed(5); if (f.varied) delete f.varied[id]; const k = f.live.get(id); if (k) k.set(v);
  }
  if (any) { lyName(f); f.kept({ knob: "pitch" }); } return any;
}
/** A scale. The first time it is "My notes", it begins with the ones that were allowed. */
function pxScale(f, s) { pxPut(f, { ...(s === PX_MINE && pxOwn(f) === 0xFFF ? pxNotes(pxAllowed(f)) : {}), scale: s / (PX_SCALES.length - 1) }); }
/** A key pressed: that note goes on or off, the others stay as they were. */
function pxNote(f, i) {
  const was = pxAllowed(f), now = was ^ (1 << i); if (!now) { toast("One note has to stay on"); return false; }
  return pxPut(f, { ...pxNotes(now), scale: PX_MINE / (PX_SCALES.length - 1) });
}
/** What belongs to the singer, not to the sound: another preset leaves it alone. All twelve notes go together.
 *  Still theirs (`was`) when the new sound happens to stand at the same value by itself. */
function pxMine(f, was) {
  const mine = {}, same = (id) => was && was[id] !== undefined && Math.abs(was[id] - lyNow(f, id)) < 1e-4; for (const id of PX_KEEP) if (f.knobs[id] !== undefined || same(id)) mine[id] = lyNow(f, id);
  if (PX_IDS.some(id => f.knobs[id] !== undefined) || PX_IDS.every(same) || (mine.scale !== undefined && pxPick(f, "scale") === PX_MINE)) for (const id of PX_IDS) mine[id] = lyNow(f, id);
  return mine;
}

// ── small parts ──────────────────────────────────────────────────────────
/** A knob with its value always in sight, and a shorter name when `short` has one. */
function pxKnob(f, id, short, word) { const n = lyMade(f, id), b = $("b", n), t = $(":scope > span", n); if (short && t) t.textContent = short; if (word && b) { b.dataset.word = word(lyNow(f, id)); f.px.words.push([id, b, word]); } return n; }
const pxRow = (cls, nodes) => { const r = el("div", "px-row " + cls); r.append(...nodes); return r; };
/** The names of a list knob side by side. */
function pxSeg(f, id, names, tips, label) {
  const seg = el("div", "px-seg"), last = names.length - 1; seg.role = "group"; seg.ariaLabel = label; const bs = names.map((t, i) => { const b = btn(t, "", () => { pxPut(f, { [id]: i / last }); squash(b); }, tips && tips[i]); return b; }); seg.append(...bs);
  seg.set = (v) => { const at = Math.round(v * last); bs.forEach((b, i) => { b.classList.toggle("on", i === at); b.ariaPressed = i === at; }); }; seg.set(lyNow(f, id)); f.live.set(id, seg); return seg;
}
/** A picture and its size, measured when it changes and not in every frame. `draw(g, w, h, dt)`; with `sees` only when what that says changed */
function pxCanvas(f, cls, draw, sees) {
  const cv = el("canvas", cls), size = { w: 0, h: 0 }; new ResizeObserver(([e]) => { size.w = e.contentRect.width; size.h = e.contentRect.height; one(0); }).observe(cv);
  let saw = null; const one = (dt) => { if (size.w < 2 || size.h < 2 || !cv.isConnected) return; if (sees && dt) { const now = sees(); if (now === saw) return; saw = now; } draw(sizeCanvas(cv, size.w, size.h), size.w, size.h, dt); }; f.px.draws.push(one); return cv;
}
/** A hand on a knob moves the picture at once, also when motion is off and frames are rare. */
const pxSoon = (f) => { if (still.matches) for (const d of f.px.draws) d(0); };
const pxInk = (f) => f.p.look.split(" ").map(q => "#" + q);

// ── Tune: the keys, and the light above them ─────────────────────────────
const PX_MID = [.5, 1, 1.5, 2, 2.5, 3.5, 4, 4.5, 5, 5.5, 6, 6.5, 7.5];  // where the middle of each key is, in white keys
/** A note, also one between two keys, as a place on an endless keyboard: seven white keys an octave. */
function pxAcross(note) { const i = Math.floor(note), s = ((i % 12) + 12) % 12; return Math.floor(i / 12) * 7 + PX_MID[s] + (PX_MID[s + 1] - PX_MID[s]) * (note - i); }
function pxTune(f) {
  const px = f.px, view = el("div", "px-view"), said = el("div", "px-said"), note = el("b"), line = el("small"), key = el("div", "px-keys"), tags = el("div", "px-tags"), bar = el("div", "px-scales"); Object.assign(px, { note, line, word: null, said: null, shown: "", picking: false });
  for (const [t, c] of [["sung", "--c3"], ["comes out", "--c"], ["harmony", "--c2"]]) { const i = el("i", "", t); i.style.setProperty("--dot", `var(${c})`); tags.append(i); } px.tags = tags;
  said.append(note, line); view.append(pxCanvas(f, "", (g, w, h, dt) => pxDraw(f, g, w, h, dt)), said, tags);
  key.role = "group"; key.ariaLabel = "The notes that are allowed"; key.dataset.arrows = ""; px.keys = PX_NOTES.map((t, i) => {
    const b = btn("", "px-key" + (t[1] ? " dark" : ""), () => { if (pxNote(f, i)) spring(b, [{ transform: "scaleY(.93)" }, { transform: "none" }], { ms: 420 }); else if (!still.matches) b.animate([{ translate: "-3px" }, { translate: "3px" }, { translate: "0" }], { duration: 180 }); }); b.append(el("span", "", t)); b.style.setProperty("--x", PX_MID[i]); b.tabIndex = i ? -1 : 0; return b;
  }); key.append(...px.keys);
  key.onkeydown = (e) => {  // arrows walk along the keys; Space would start the song, here it presses the key
    const i = px.keys.indexOf(document.activeElement), by = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key]; if (i < 0) return; if (by) { const to = px.keys[(i + by + 12) % 12]; px.keys.forEach(b => (b.tabIndex = b === to ? 0 : -1)); to.focus({ preventScroll: true }); } else if (e.key === " " || e.key === "Enter") { if (!e.repeat) px.keys[i].click(); } else return; e.preventDefault(); e.stopPropagation();
  }; key.addEventListener("focusin", (e) => { const at = e.target.closest(".px-key"); if (at) px.keys.forEach(b => (b.tabIndex = b === at ? 0 : -1)); });
  px.bar = bar; bar.role = "group"; bar.onkeydown = (e) => { if (e.key === "Escape" && px.picking) { e.stopPropagation(); pxBar(f, false, true); } }; pxBar(f, false);
  const row = pxRow("big", [pxKnob(f, "tune"), pxKnob(f, "speed", "", pxSpeed), pxKnob(f, "shift"), pxKnob(f, "formant"), pxKnob(f, "harm"), pxKnob(f, "mix")]), low = el("div", "px-stand"); low.append(view, key); pxLight(f); return [low, bar, row];
}
/** The row under the keys: the scales, or the twelve keys a song can be in while you pick one. */
function pxBar(f, picking, focus) {
  const px = f.px, bar = px.bar; px.picking = picking; px.shown = ""; bar.ariaLabel = picking ? "The key of the song" : "Key and scale";
  px.keyBtn = btn("", "px-what", () => pxBar(f, !px.picking, true), picking ? "Back to the scales" : "The key of the song"); px.keyBtn.ariaExpanded = picking;
  if (picking) { px.picks = PX_NOTES.map((t, i) => btn(t, "", () => { pxPut(f, { key: i / 11 }); pxBar(f, false, true); }, `The song is in ${t}`)); px.scales = []; }
  else { px.picks = []; px.scales = PX_SCALES.map(([t, tip], i) => { const b = btn(t, "", () => { pxScale(f, i); squash(b); }, tip); return b; }); }
  const song = btn("Song's key", "px-what", () => { const got = typeof vxSong === "function" && vxSong(); if (!got) return toast("This song has no key yet"); pxPut(f, { key: got[0] / 11, scale: got[1] / (PX_SCALES.length - 1) }); squash(song); }, "Take the key of the open song");
  bar.replaceChildren(song, px.keyBtn, ...px.picks, ...px.scales); if (!focus) return; [...px.picks, ...px.scales].forEach((b, i) => spring(b, [{ opacity: 0, translate: "0 .8cqw" }, { opacity: 1, translate: "0 0" }], { ms: 380, delay: i * 12 })); (picking ? px.picks[pxPick(f, "key")] : px.keyBtn).focus({ preventScroll: true }); pxLight(f);
}
/** Which keys and names are lit. Only when something changed. */
function pxLight(f) {
  const px = f.px, k = pxPick(f, "key"), s = pxPick(f, "scale"), bits = pxAllowed(f), any = pxPick(f, "source") === 3, now = `${k}/${s}/${bits}/${any}`; if (now === px.shown) return; px.shown = now; f.el.classList.toggle("px-any", any);
  px.keys.forEach((b, i) => { const on = !!(bits >> i & 1), root = i === k && s !== PX_MINE && s > 0; b.classList.toggle("in", on); b.classList.toggle("root", root); b.ariaPressed = on; b.ariaLabel = PX_NOTES[i].replace("#", " sharp"); b.title = `${PX_NOTES[i]}${root ? ", the key" : ""}: ${on ? "allowed. Press to leave it out" : "left out. Press to allow it"}`; });
  px.keyBtn.textContent = px.picking ? "Back" : `Key ${PX_NOTES[k]}`; for (const [all, at] of [[px.picks, k], [px.scales, s]]) all.forEach((b, i) => { b.classList.toggle("on", i === at); b.ariaPressed = i === at; });
}
/** The picture. Each line is drawn once for every octave it touched, so it leaves on the right and comes back on the left. */
function pxDraw(f, g, w, h, dt) {
  const px = f.px, x = f.see.extra, now = performance.now() / 1000, [c, c2, c3] = pxInk(f), any = pxPick(f, "source") === 3, one = w / 7, floor = h - one * .1, bits = pxAllowed(f), root = pxPick(f, "scale") > 0 && pxPick(f, "scale") !== PX_MINE ? pxPick(f, "key") : -1;
  const glide = (key, to, fast) => { const was = px[key] || 0; return (px[key] = !to ? 0 : was && Math.abs(to - was) < 3 && dt ? was + (to - was) * (1 - Math.exp(-dt * fast)) : to); }, real = (v) => (!any && v > 1 && v < 140 ? v : 0);  // between two readings it glides
  const sung = glide("sung", real(x[0]), 38), out = glide("out", real(x[3]), 46), h1 = glide("h1", real(x[4]), 46), h2 = glide("h2", real(x[5]), 46); if (dt) px.past.push([now, sung, out, h1, h2]); while (px.past.length && now - px.past[0][0] > PX_LONG) px.past.shift();
  // the allowed notes, beams of light standing on their keys
  const hit = out ? ((Math.round(out) % 12) + 12) % 12 : -1; for (let i = 0; i < 12; i++) {
    const want = i === hit ? 1 : 0, lit = (px.lit[i] += (want - px.lit[i]) * (dt ? 1 - Math.exp(-dt * (want ? 18 : 4)) : 1)), on = bits >> i & 1; if (!on && lit < .02) continue; const wide = one * (.3 + lit * .16), at = PX_MID[i] * one, ink = g.createLinearGradient(0, h, 0, 0); ink.addColorStop(0, lit > .3 ? c2 : c); ink.addColorStop(.25 + lit * .3, c + "66"); ink.addColorStop(1, c + "00");
    g.globalAlpha = (on ? (i === root ? .3 : .15) : 0) + lit * .5; g.fillStyle = ink; g.fillRect(at - wide / 2, 0, wide, h); const v = Math.round(lit * 25) / 25; if (px.keyLit[i] !== v) { px.keyLit[i] = v; px.keys[i].style.setProperty("--v", v); } }
  const up = (t) => floor - (now - t) / PX_LONG * h, path = (k) => {
    let lo = 99, hi = -99; for (const p of px.past) if (p[k]) { const o = Math.floor(pxAcross(p[k]) / 7); lo = Math.min(lo, o); hi = Math.max(hi, o); } g.beginPath();
    for (let o = lo; o <= Math.min(hi, lo + 4); o++) { let last = 0; for (const p of px.past) { const m = p[k]; if (!m) { last = 0; continue; } const X = (pxAcross(m) - o * 7) * one, Y = up(p[0]); if (X < -one * 3 || X > w + one * 3) { last = 0; continue; } if (last && Math.abs(m - last) < 4) g.lineTo(X, Y); else g.moveTo(X, Y); last = m; } } return hi > -99;
  }; g.lineJoin = g.lineCap = "round"; const fade = (ink) => { const q = g.createLinearGradient(0, h, 0, 0); q.addColorStop(0, ink); q.addColorStop(.55, ink + "aa"); q.addColorStop(1, ink + "00"); return q; };
  for (const [k, ink, wide, soft] of [[3, c2, .028, .42], [4, c2, .028, .34], [1, c3, .036, .95], [2, c, .07, 1]]) if (path(k)) { g.strokeStyle = fade(ink); g.globalAlpha = .17 * soft; g.lineWidth = Math.max(4, one * wide * 5); g.stroke(); g.globalAlpha = soft; g.lineWidth = Math.max(1.4, one * wide); g.stroke(); }
  // where each one is now: a thread from what you sing to what comes out
  const place = (m) => { const a = pxAcross(m); return (a - Math.floor(a / 7) * 7) * one; }; g.globalAlpha = 1;
  if (sung && out) { const a = place(sung), b = place(out); if (Math.abs(a - b) < one * 3) { g.strokeStyle = c2; g.globalAlpha = .6; g.lineWidth = 1.5; g.beginPath(); g.moveTo(a, floor); g.quadraticCurveTo((a + b) / 2, floor - Math.abs(a - b) * .5 - 4, b, floor); g.stroke(); } }
  for (const m of [h1, h2]) if (m) { g.globalAlpha = .55; g.fillStyle = c2; g.beginPath(); g.arc(place(m), floor, one * .05, 0, 7); g.fill(); }
  if (out) { const X = place(out), r = one * (.1 + .12 * pxCut(x[7])), glow = g.createRadialGradient(X, floor, 0, X, floor, r * 5); glow.addColorStop(0, c2 + "dd"); glow.addColorStop(.25, c + "77"); glow.addColorStop(1, c + "00"); g.globalAlpha = 1; g.fillStyle = glow; g.fillRect(X - r * 5, floor - r * 5, r * 10, r * 10 + 4); g.fillStyle = "#fff"; g.beginPath(); g.arc(X, floor, r * .7, 0, 7); g.fill(); }
  if (sung) { g.globalAlpha = 1; g.fillStyle = c3; g.beginPath(); g.arc(place(sung), floor, one * .065, 0, 7); g.fill(); }
  if (any) { g.strokeStyle = fade(c); g.globalAlpha = .9; g.lineWidth = Math.max(1.5, one * .025); g.beginPath(); for (let i = 0; i < 160; i++) { const X = w * i / 159, Y = h * .56 - f.see.wave[i * 3] * h * .36; i ? g.lineTo(X, Y) : g.moveTo(X, Y); } g.stroke(); }
  // and in words
  const right = real(x[1]), off = sung && right ? Math.round((sung - right) * 100) : 0, word = any ? "" : out ? noteName(Math.round(out)) : "", line = any ? "Notes aren't corrected with Anything" : !sung ? "Sing or play" : !right ? "" : Math.abs(off) < 8 ? "right on it" : off < 0 ? `${-off} cents low` : `${off} cents high`;
  if (word !== px.word) { px.word = word; px.note.textContent = word; if (word) spring(px.note, [{ scale: .72 }, { scale: 1 }], { ms: 460 }); } if (line !== px.said && now - (px.saidAt || 0) > .14) { px.said = line; px.saidAt = now; px.line.textContent = line; }
  const sings = pxPick(f, "harm") > 0 || pxPick(f, "harm2") > 0; if (px.sings !== sings) { px.sings = sings; px.tags.classList.toggle("more", sings); }
}

// ── Shape: pitch and formant under one finger ────────────────────────────
const pxBend = (st) => Math.sign(st) * Math.abs(st / 24) ** .75, pxBack = (x) => Math.sign(x) * Math.abs(x) ** (1 / .75) * 24;  // the middle has more room than the ends
/** The field's place as knobs: semitones snap, and the middle holds on a little, unless it is `free` (Shift). */
function pxField(x, y, free) { let st = pxCut(pxBack(x), -24, 24), fo = pxCut(y, -1, 1) * 12; if (free) { st = Math.round(st * 100) / 100; fo = Math.round(fo * 100) / 100; } else { st = Math.round(st); fo = Math.abs(fo) < .5 ? 0 : Math.round(fo * 10) / 10; } return { shift: (st + 24) / 48, formant: (fo + 12) / 24 }; }
function pxShape(f) {
  const px = f.px, pad = el("div", "px-pad"), said = el("div", "px-said"), high = el("b"), big = el("small"), side = el("div", "px-side"); Object.assign(px, { high, big, pad, padSaid: "", x: null }); said.append(high, big); pad.tabIndex = 0; pad.role = "slider"; pad.ariaLabel = "Pitch and formant"; pad.ariaValueMin = -24; pad.ariaValueMax = 24; pad.dataset.arrows = "";
  pad.title = "Drag: left and right is pitch, up and down is formant. Shift goes between the semitones. Arrow keys work too. Double-click puts it back"; pad.append(pxCanvas(f, "", (g, w, h, dt) => pxShapeDraw(f, g, w, h, dt)), said, ...["higher", "lower", "smaller", "bigger"].map(t => el("i", "px-to " + t, t)));
  const home = () => { pxPut(f, { shift: lyBase(f.p, f.preset, "shift"), formant: lyBase(f.p, f.preset, "formant") }); pxSoon(f); }, go = (v) => { for (const [id, n] of Object.entries(v)) if (Math.abs(pxAt(f, id) - n) > 1e-5) lyTurn(f, id, n); pxSoon(f); };
  pad.onpointerdown = (e) => {
    if (e.button) return; e.preventDefault(); pad.focus({ preventScroll: true }); pad.setPointerCapture(e.pointerId); pad.classList.add("held"); const r = pad.getBoundingClientRect(), at = (ev) => [(ev.clientX - r.left) / r.width * 2 - 1, 1 - (ev.clientY - r.top) / r.height * 2], [x0, y0] = at(e), x1 = pxBend(pxReal(f, "shift")) * .9, y1 = pxReal(f, "formant") / 12 * .8, near = Math.hypot((x0 - x1) * r.width, (y0 - y1) * r.height) < r.height * .24, dx = near ? x1 - x0 : 0, dy = near ? y1 - y0 : 0; let moved = !near;
    const mv = (ev) => { const [x, y] = at(ev); if (!moved && Math.hypot((x - x0) * r.width, (y - y0) * r.height) < 6) return; moved = true; go(pxField((x + dx) / .9, (y + dy) / .8, ev.shiftKey)); }, up = () => { pad.removeEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) pad.removeEventListener(k, up); pad.classList.remove("held"); if (moved) pxPut(f, { shift: pxAt(f, "shift"), formant: pxAt(f, "formant") }); };
    if (moved) go(pxField(x0 / .9, y0 / .8, e.shiftKey)); pad.addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) pad.addEventListener(k, up);
  }; pad.ondblclick = home;
  pad.onkeydown = (e) => {
    if (e.ctrlKey || e.metaKey || e.altKey) return; const fine = e.shiftKey, st = pxReal(f, "shift"), fo = pxReal(f, "formant"), by = { ArrowRight: 1, ArrowLeft: -1 }[e.key], rise = { ArrowUp: 1, ArrowDown: -1 }[e.key];
    if (by) pxPut(f, { shift: (pxCut(fine ? st + by * .1 : Math.round(st) + by, -24, 24) + 24) / 48 }); else if (rise) pxPut(f, { formant: (pxCut(fo + rise * (fine ? .1 : .5), -12, 12) + 12) / 24 }); else if (e.key === "Backspace" || e.key === "Delete") home(); else return; e.preventDefault(); e.stopPropagation(); pxSoon(f);
  };
  const about = el("p", "px-about"), src = pxSeg(f, "source", ["Voice", "Low voice", "Instrument", "Anything"], PX_SOURCES, "What is it"), show = src.set; about.ariaLive = "polite"; src.set = (v) => { show(v); about.textContent = PX_SOURCES[Math.round(v * 3)]; }; src.set(lyNow(f, "source"));
  const card = (t, ...nodes) => { const s = el("section", "px-card"); s.append(el("h4", "", t), ...nodes); return s; };
  side.append(card("What is it", src, about), card("Who sings along", pxRow("", [pxKnob(f, "harm", "One"), pxKnob(f, "harm2", "Two"), pxKnob(f, "twin")]), pxRow("", [pxKnob(f, "h_level", "Level"), pxKnob(f, "h_wide", "Width"), pxKnob(f, "mix")]))); const both = el("div", "px-two"); both.append(pad, side); return [both];
}
/** A ring made of the sound. Further right it has more waves, further up it is smaller; who sings along stands beside it. */
function pxShapeDraw(f, g, w, h, dt) {
  const px = f.px, [c, c2, c3] = pxInk(f), st = pxReal(f, "shift"), fo = pxReal(f, "formant"), X = (s) => w * (.5 + pxBend(pxCut(s, -24, 24)) * .45), Y = (v) => h * (.5 - v / 12 * .4), T = still.matches ? 0 : f.see.time, soft = dt ? 1 - Math.exp(-dt * 20) : 1;
  if (!px.x || still.matches) px.x = [st, fo, 0, 0]; else for (const i of [0, 1]) { px.x[2 + i] += (([st, fo][i] - px.x[i]) * 420 - px.x[2 + i] * 26) * Math.min(dt, .033); px.x[i] += px.x[2 + i] * Math.min(dt, .033); } px.loud += ((f.see.level || 0) - px.loud) * soft;
  for (let s = -24; s <= 24; s++) { const big = s % 12 === 0; g.globalAlpha = big ? .34 : .08; g.fillStyle = big ? c : "#fff"; g.fillRect(X(s) - .5, h * (big ? .06 : .1), 1, h * (big ? .88 : .8)); } g.globalAlpha = .34; g.fillStyle = c; g.fillRect(w * .05, h / 2 - .5, w * .9, 1); g.globalAlpha = .08; g.fillStyle = "#fff"; for (const v of [-12, -6, 6, 12]) g.fillRect(w * .05, Y(v) - .5, w * .9, 1);
  const wave = f.see.wave, ring = (cx, cy, r, ink, alpha, wide, lean = 0) => { const waves = 3 + Math.round((px.x[0] + 24) / 5); g.beginPath(); for (let i = 0; i <= 96; i++) { const a = i / 96 * 6.28318, u = Math.floor((1 - Math.abs(i / 48 - 1)) * 500), q = r * (1 + .05 * Math.sin(a * waves + T * 1.6 + lean) + pxCut(wave[u], -1, 1) * (.12 + .5 * px.loud)); g[i ? "lineTo" : "moveTo"](cx + Math.cos(a) * q, cy + Math.sin(a) * q); } g.closePath(); g.strokeStyle = ink; g.globalAlpha = alpha * .2; g.lineWidth = wide * 5; g.stroke(); g.globalAlpha = alpha; g.lineWidth = wide; g.stroke(); };
  const cx = X(px.x[0]), cy = Y(px.x[1]), r = h * .12 * (1 - px.x[1] / 12 * .42), wide = Math.max(1.5, h * .006), level = pxAt(f, "h_level"), apart = pxAt(f, "h_wide"); g.lineJoin = "round";
  g.globalAlpha = .7; g.strokeStyle = c3; g.lineWidth = wide * .7; g.setLineDash([wide * 2, wide * 3]); g.beginPath(); g.moveTo(w / 2, h / 2); g.lineTo(cx, cy); g.stroke(); g.setLineDash([]); g.globalAlpha = 1; g.fillStyle = c3; g.beginPath(); g.arc(w / 2, h / 2, wide * 2, 0, 7); g.fill();
  [["harm", 1], ["harm2", -1]].forEach(([id, sd]) => { const far = PX_APART[pxPick(f, id)]; if (!far) return; const to = X(px.x[0] + far), y = cy + sd * h * (.06 + .1 * apart); g.globalAlpha = .25; g.strokeStyle = c2; g.lineWidth = 1; g.beginPath(); g.moveTo(cx, cy); g.lineTo(to, y); g.stroke(); ring(to, y, r * (.35 + .35 * level), c2, .3 + .45 * level, wide * .7, sd); });
  const twin = pxAt(f, "twin"); if (twin > .01) for (const sd of [-1, 1]) ring(cx + sd * r * (.15 + .35 * twin), cy, r, c, .2 + .3 * twin, wide * .7, sd); const glow = g.createRadialGradient(cx, cy, 0, cx, cy, r * 1.5); glow.addColorStop(0, c + "66"); glow.addColorStop(1, c + "00"); g.globalAlpha = .6 + .4 * pxCut(px.loud * 2); g.fillStyle = glow; g.fillRect(cx - r * 2, cy - r * 2, r * 4, r * 4); ring(cx, cy, r, c, 1, wide * 1.4); g.globalAlpha = 1; g.fillStyle = "#fff"; g.beginPath(); g.arc(cx, cy, wide * 2, 0, 7); g.fill();
  const a = `Pitch ${pxSt(st)}`, b = `formant ${pxSt(fo)}`; if (px.padSaid !== a + b) { px.padSaid = a + b; px.high.textContent = a; px.big.textContent = b; px.pad.ariaValueNow = Math.round(st * 10) / 10; px.pad.ariaValueText = `${a}, ${b}`; }
}

// ── Play: what is fun ────────────────────────────────────────────────────
/** One big button that stops the tape for as long as it is held. Nothing of it is kept in the song, unless automation is being written. */
function pxTape(f) {
  const px = f.px, b = btn("", "px-tape", null, "Hold it: the sound slows down and stops. Let go and it is back in time"), word = el("b", "", "Tape stop"), how = el("small", "", "Hold it"); let held = false, raf = 0, v = 0, was = 0;
  const rest = () => { cancelAnimationFrame(raf); raf = 0; const base = lyNow(f, "tape"); if (f.moving) delete f.moving.tape; lyTell(f, "tape", base); const k = f.live.get("tape"); if (k) k.set(base); pxSoon(f); };
  const run = (t) => { const dt = pxCut((t - was) / 1000, 0, .05), base = lyNow(f, "tape"), to = held ? 1 : base; was = t; if (!b.isConnected || f.gone) return off(true); v = held ? Math.min(1, v + dt / .8) : Math.max(base, v - dt / .2); if (!held && v <= base + 1e-4) return rest(); raf = requestAnimationFrame(run); if (Math.abs(pxAt(f, "tape") - v) < 1e-5 && v === to) return; lyTurn(f, "tape", v); const k = f.live.get("tape"); if (k) k.set(v); pxSoon(f); };
  const on = () => { if (held) return; held = true; b.classList.add("held"); how.textContent = "Let go"; if (!raf) { v = lyNow(f, "tape"); was = performance.now(); raf = requestAnimationFrame(run); } addEventListener("blur", away); document.addEventListener("visibilitychange", away); };
  const off = (now) => { const mine = held || raf; held = false; b.classList.remove("held"); how.textContent = "Hold it"; removeEventListener("blur", away); document.removeEventListener("visibilitychange", away); if (now && mine) rest(); }, away = () => off(true);  // a hidden page has no frames to come back in
  b.onpointerdown = (e) => { if (e.button) return; b.setPointerCapture(e.pointerId); on(); }; b.onpointerup = b.onpointercancel = b.onlostpointercapture = () => off(); b.onblur = () => off(); b.oncontextmenu = (e) => { if (held) e.preventDefault(); };
  for (const kind of ["keydown", "keyup"]) b.addEventListener(kind, (e) => { if (e.key !== " " && e.key !== "Enter") return; e.preventDefault(); e.stopPropagation(); if (kind === "keyup") off(); else if (!e.repeat) on(); });
  px.turn = px.turn || 0; b.append(pxCanvas(f, "", (g, w, h, dt) => {
    const [c, c2, c3] = pxInk(f), at = pxAt(f, "tape"), R = Math.min(w, h) * .47; if (!still.matches) px.turn += dt * 3.2 * (1 - at) * (.35 + .65 * pxCut((f.see.level || 0) * 6)); g.translate(w / 2, h / 2);
    for (let i = 0; i < 7; i++) { g.globalAlpha = .1 + .05 * i; g.strokeStyle = at > .5 ? c3 : c; g.lineWidth = Math.max(1, R * .012); g.beginPath(); g.arc(0, 0, R * (.58 + i * .06), 0, 7); g.stroke(); } g.globalAlpha = 1; g.strokeStyle = "#ffffff14"; g.lineWidth = R * .05; g.beginPath(); g.arc(0, 0, R * .96, 0, 7); g.stroke(); g.strokeStyle = c3; g.lineCap = "round"; if (at > .003) { g.beginPath(); g.arc(0, 0, R * .96, -Math.PI / 2, -Math.PI / 2 + at * 6.2831); g.stroke(); }
    g.rotate(px.turn); g.fillStyle = at > .5 ? c3 : c; for (let i = 0; i < 3; i++) { g.rotate(6.28318 / 3); g.globalAlpha = .75; g.beginPath(); g.roundRect(-R * .035, -R * .95 * .96, R * .07, R * .36, R * .03); g.fill(); } g.globalAlpha = .5; g.strokeStyle = c2; g.lineWidth = Math.max(1, R * .02); g.beginPath(); g.arc(0, 0, R * .54, 0, 7); g.stroke();
  }), word, how); return b;
}
/** The steps as a row of lights, each as high as its note, the one that plays now lit. */
function pxStepsDraw(f, g, w, h) {
  const [c, c2] = pxInk(f), which = pxPick(f, "steps"), notes = pxStepNotes(f), dice = which === 6, many = 16, long = PX_RATES[pxPick(f, "s_rate")], n = Math.floor((f.see.beat || 0) / long), at = ((n % many) + many) % many, wide = w / many, Y = (v) => h * (.5 - v / 12 * .36); g.globalAlpha = .1; g.fillStyle = "#fff"; for (const v of [-12, 0, 12]) g.fillRect(0, Y(v) - .5, w, 1);
  for (let i = 0; i < many; i++) { const v = dice ? notes[(i * 5 + Math.floor(n / many) * 3) % notes.length] : notes[i % notes.length], on = which && i === at, tall = Math.max(4, h * .09); g.globalAlpha = which ? (on ? 1 : .42) : .16; g.fillStyle = on ? c2 : c; g.beginPath(); g.roundRect(i * wide + wide * .12, Y(v) - tall / 2, wide * .76, tall, tall / 2); g.fill(); if (on) { g.globalAlpha = .25; g.fillRect(i * wide, 0, wide, h); } }
  g.globalAlpha = 1;
}
/** The steps as they sound from the key's own note: in a minor key the third, and mostly the sixth, sit one lower. */
const pxStepNotes = (f) => { const bits = pxAllowed(f), key = pxPick(f, "key"), has = (n) => bits >> (key + n) % 12 & 1, minor = has(3) && !has(4); return PX_STEPS[pxPick(f, "steps")].map((v) => v - (minor && (v === 4 || (v === 9 && !has(9))) ? 1 : 0)); };
/** The vibrato as it will sound: still at first, then it swings. Two seconds from left to right. */
function pxVibDraw(f, g, w, h) {
  const [c, c2] = pxInk(f), deep = pxReal(f, "v_depth") / 200, rate = pxReal(f, "v_rate"), wait = 2 * pxAt(f, "v_wait") ** 3, secs = 2.2; g.globalAlpha = .1; g.fillStyle = "#fff"; g.fillRect(0, h / 2 - .5, w, 1); g.globalAlpha = .6; g.fillStyle = c2; g.fillRect(wait / secs * w, h * .2, 1, h * .6);
  g.beginPath(); for (let i = 0; i <= 200; i++) { const t = i / 200 * secs, y = h / 2 - Math.sin((t - wait) * rate * 6.28318) * pxCut((t - wait) / .25) * deep * h * .44; i ? g.lineTo(t / secs * w, y) : g.moveTo(0, y); } g.strokeStyle = c; g.lineJoin = g.lineCap = "round"; g.globalAlpha = .18; g.lineWidth = 6; g.stroke(); g.globalAlpha = 1; g.lineWidth = 1.8; g.stroke();
}
function pxPlay(f) {
  const all = el("div", "px-play"), card = (cls, t, ...nodes) => { const s = el("section", "px-card " + cls); s.append(el("h4", "", t), ...nodes); return s; }, picture = (cls, draw, label, sees) => { const cv = pxCanvas(f, cls, draw, sees); cv.role = "img"; cv.ariaLabel = label; return cv; };
  const tape = el("section", "px-card px-reel"); tape.append(pxTape(f), pxRow("", [pxKnob(f, "tape", "Stop"), pxKnob(f, "grit"), pxKnob(f, "glide")]));
  const steps = pxRow("px-line", [picture("px-pattern", (g, w, h) => pxStepsDraw(f, g, w, h), "The steps, one after the other", () => `${pxStepNotes(f)}/${pxPick(f, "s_rate")}/${Math.floor((f.see.beat || 0) / PX_RATES[pxPick(f, "s_rate")])}`), pxKnob(f, "s_rate", "Each step")]);
  all.append(tape, card("px-wide", "Steps", pxSeg(f, "steps", ["Off", "Octaves", "Fifths", "Climb", "Fall", "Trill", "Dice"], ["The pitch stays where it is", "Up an octave and back", "Up a fifth and back", "Up the key's notes to the octave, then again", "Down from the octave, then again", "To the next note of the key and back", "Another note of the key each time"], "Steps"), steps),
    card("", "Vibrato", picture("px-vib", (g, w, h) => pxVibDraw(f, g, w, h), "The vibrato, over two seconds", () => `${pxAt(f, "v_depth")}/${pxAt(f, "v_rate")}/${pxAt(f, "v_wait")}`), pxRow("", [pxKnob(f, "v_depth", "Depth"), pxKnob(f, "v_rate", "Rate"), pxKnob(f, "v_wait", "Delay")])),
    card("", "Robot and whisper", pxSeg(f, "robot", ["Off", "One note", "The key"], ["A voice, as you sang it", "Everything on one note, like a machine", "Three notes at once: the chord of your key, near the note below"], "Robot"), pxRow("", [pxKnob(f, "r_note", "Its note", (n) => noteName(Math.round(24 + n * 60))), pxKnob(f, "whisper")]))); return [all];
}
function pxAll(f) {
  const all = el("div", "ly-deep px-all"), had = new Set(["preset"]), card = (t, ids, i) => { const box = el("section"), row = el("div"); box.style.setProperty("--i", i); ids.forEach(id => had.add(id)); row.append(...ids.map(id => lyMade(f, id))); box.append(el("h4", "", t), row); all.append(box); }; PX_ROWS.forEach(([t, ids], i) => card(t, ids.filter(id => f.p.at.has(id)), i)); const left = f.p.params.map(k => k.id).filter(id => !had.has(id)); if (left.length) card("More", left, PX_ROWS.length); return [all];
}

LY_OWN.pitch = {
  tabs: [["tune", "Tune"], ["shape", "Shape"], ["play", "Play"], ["all", "Every knob"]],
  loose: ["tune", "speed", "vib", "human", "h_level", "h_wide", "twin", "v_rate"],  // what Vary may touch: never the tuning, the tape or a note
  page(f) {
    f.px = f.px || { past: [], lit: new Float32Array(12), loud: 0, knobs: f.knobs, mine: null }; Object.assign(f.px, { draws: [], words: [], keyLit: [], sings: null, keys: null });
    return f.page === "shape" ? pxShape(f) : f.page === "play" ? pxPlay(f) : f.page === "all" ? pxAll(f) : pxTune(f);
  },
  frame(f, dt) {
    const px = f.px; if (!px) return;
    // another sound was picked (that is when the knobs are new and it flashes; an undo brings its own back): the singer's own things stay
    if (f.knobs !== px.knobs) { const mine = px.mine; px.knobs = f.knobs; if (mine && f.flash > .88) pxPut(f, Object.fromEntries(Object.entries(mine).filter(([id]) => f.knobs[id] === undefined))); } px.mine = pxMine(f, px.mine);
    for (const [id, b, word] of px.words) { const t = word(pxAt(f, id)); if (b.dataset.word !== t) b.dataset.word = t; } if (px.keys) pxLight(f); for (const d of px.draws) d(dt);
  },
};
