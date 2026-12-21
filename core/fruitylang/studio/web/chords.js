// The chord manager: right-click notes in the piano roll. It names the chord, offers others that
// fit the song's key and the notes around it, spreads its notes in different ways, and swaps it in.
"use strict";
const CHD = { list: [], i: 0, ch: null, hide: [] };
const CHORDS = {
  "": ["Major", [0, 4, 7]], m: ["Minor", [0, 3, 7]], 7: ["7", [0, 4, 7, 10]], maj7: ["Major 7", [0, 4, 7, 11]], m7: ["Minor 7", [0, 3, 7, 10]],
  add9: ["Add 9", [0, 4, 7, 14]], madd9: ["Minor add 9", [0, 3, 7, 14]], maj9: ["Major 9", [0, 4, 7, 11, 14]], m9: ["Minor 9", [0, 3, 7, 10, 14]], 9: ["9", [0, 4, 7, 10, 14]],
  m11: ["Minor 11", [0, 3, 7, 10, 14, 17]], 6: ["6", [0, 4, 7, 9]], m6: ["Minor 6", [0, 3, 7, 9]], sus2: ["Sus 2", [0, 2, 7]], sus4: ["Sus 4", [0, 5, 7]], "7sus4": ["7 sus 4", [0, 5, 7, 10]],
  dim: ["Diminished", [0, 3, 6]], m7b5: ["Half dim", [0, 3, 6, 10]], dim7: ["Dim 7", [0, 3, 6, 9]], aug: ["Augmented", [0, 4, 8]], 5: ["Power", [0, 7]],
};
/** The order they are offered in (an object puts "7" before "m"). */
const CHORD_ORDER = ["", "m", "7", "maj7", "m7", "add9", "madd9", "9", "maj9", "m9", "m11", "6", "m6", "sus2", "sus4", "7sus4", "dim", "m7b5", "dim7", "aug", "5"];
/** Ways to spread a chord's notes. Each takes them low to high and gives them back moved by octaves. */
const VOICES = {
  close: ["Close", (t) => t], open: ["Open", (t) => t.map((n, i) => (i === 1 ? n + 12 : n))],
  drop2: ["Drop 2", (t) => t.map((n, i) => (i === t.length - 2 ? n - 12 : n))], wide: ["Wide", (t) => t.map((n, i) => (i === 0 || i === 2 ? n - 12 : n))],
  shell: ["Shell", (t) => (t.length > 3 ? t.filter(n => n % 12 !== 7) : [t[0], t[1] + 12, ...t.slice(3)])], big: ["Big", (t) => [t[0] - 12, ...t, t[0] + 12]],
};
const pcs = (list) => [...new Set(list.map(n => n % 12))];
const mean = (list) => list.reduce((a, b) => a + b, 0) / (list.length || 1);
const chordName = (c) => (c.type === null ? pcs(c.keys).map(n => NOTE[n]).join(" ") : NOTE[c.root] + c.type + (c.keys.length && Math.min(...c.keys) % 12 !== c.root ? "/" + NOTE[Math.min(...c.keys) % 12] : ""));

/** The chord these pitches make, as [root, type], or null. The lowest note wins a tie. */
function chordOf(keys) {
  const have = pcs(keys), low = Math.min(...keys) % 12; let best = null;
  if (have.length < 2) return null;
  for (let root = 0; root < 12; root++) for (const [type, [, tones]] of Object.entries(CHORDS)) {
    const want = pcs(tones.map(t => root + t)), miss = want.filter(n => !have.includes(n)), over = have.filter(n => !want.includes(n)).length;
    if (over || miss.length > 1 || (miss.length && (have.length < 3 || miss[0] !== (root + 7) % 12))) continue;  // only the fifth may be left out
    const score = (root === low ? 1 : 0) - miss.length * 2 - want.length * .01 - (type.endsWith("6") ? .5 : 0); if (!best || score > best.score) best = { score, root, type };
  }
  return best && [best.root, best.type];
}
/** The pitches of a chord spread one way, kept in the register it was in. */
function chordKeys(c, voice = c.voice, turn = c.turn) {
  const tones = CHORDS[c.type][1], n = tones.length; let t = tones.map(x => c.root + x);
  if (turn) { t = tones.map(x => c.root + x % 12).sort((a, b) => a - b); t = [...t.slice(turn % n), ...t.slice(0, turn % n).map(x => x + 12)]; }
  t = VOICES[voice][1](t).sort((a, b) => a - b); const by = 12 * Math.round((c.mid - mean(t)) / 12);
  t = t.map(x => x + by); while (Math.min(...t) < 0) t = t.map(x => x + 12); while (Math.max(...t) > 127) t = t.map(x => x - 12);
  return [...new Set(t)];
}
/** Notes that start together are one chord. */
function chordGroups(notes) {
  const out = []; for (const n of [...notes].sort((a, b) => a[0] - b[0] || a[2] - b[2])) { const g = out[out.length - 1]; if (g && n[0] - g[0][0] < .75) g.push(n); else out.push([n]); }
  return out;
}
const chordHit = (g) => ({ at: Math.min(...g.map(n => n[0])), len: Math.max(...g.map(n => n[1])), vel: Math.round(mean(g.map(n => n[3]))) });
const chordSame = (a, b) => pcs(a.map(n => n[2])).length > 1 && a.map(n => n[2]).sort().join() === b.map(n => n[2]).sort().join();
/** The same chord struck again and again is one chord with several hits. */
function chordRuns(groups) { const out = []; for (const g of groups) { const c = out[out.length - 1]; if (c && chordSame(c.group, g)) { c.hits.push(chordHit(g)); c.from.push(...g.map(n => [...n])); } else out.push(chordFrom(g)); } return out; }
const chordEnd = (c) => { const h = c.hits[c.hits.length - 1]; return h.at + h.len; };
function chordFrom(g) {
  const keys = g.map(n => n[2]), found = chordOf(keys), hit = chordHit(g), c = { group: g, hits: [hit], from: g.map(n => [...n]), at: hit.at, keys, mid: mean(keys), root: keys[0] % 12, type: null, voice: null, turn: 0, changed: false };
  if (!found) return c;
  [c.root, c.type] = found; const now = [...new Set(keys)].sort((a, b) => a - b).join();
  for (const v of Object.keys(VOICES)) for (let i = 0; i < CHORDS[c.type][1].length; i++) if (c.voice === null && chordKeys(c, v, i).join() === now) { c.voice = v; c.turn = i; }
  return c;
}

/** Chords that could stand here: how they sit in the key, what comes before and after, what else plays. */
function chordIdeas(i) {
  const s = scaleNow(), here = CHD.list[i], [prev, next] = chordNear(i), p = pat(sel), other = Array(12).fill(0); let total = 0;
  for (const c of CH) { const k = String(c.index); if (k === R.ch || !isTune(c)) continue; for (const n of notesOf(p, k)) { const by = Math.min(n[0] + n[1], chordEnd(here)) - Math.max(n[0], here.at); if (by > 0) { other[n[2] % 12] += by; total += by; } } }
  const move = { 5: 1.2, 7: .9, 9: .8, 8: .8, 2: .6, 10: .6, 1: .1, 11: .2, 3: .3, 4: .3, 6: -.6, 0: -.5 }, go = (a, b) => move[(b - a + 12) % 12], out = [];
  for (let root = 0; root < 12; root++) for (const type of ["", "m", "maj7", "m7", "7", "add9", "m9", "maj9", "sus2", "sus4", "dim"]) {
    const want = pcs(CHORDS[type][1].map(t => root + t)), off = s ? want.filter(n => !inKey(n, s)).length : 0;
    if (off > 2 || (root === here.root && type === here.type)) continue;
    let score = -off * 1.5 + (want.length === 3 ? .25 : 0) - (type.startsWith("sus") || type === "dim" ? .7 : 0) + (s && root === s.root ? .3 : 0);
    if (prev) score += go(prev.root, root) + .25 * pcs(prev.keys).filter(n => want.includes(n)).length;
    if (next) score += go(root, next.root) + .15 * pcs(next.keys).filter(n => want.includes(n)).length;
    if (total) for (let n = 0; n < 12; n++) if (other[n]) score += 1.6 * other[n] / total * (want.includes(n) ? 1 : want.some(w => (w - n + 12) % 12 === 1 || (n - w + 12) % 12 === 1) ? -1 : 0);
    out.push({ root, type, off, score });
  }
  out.sort((a, b) => b.score - a.score); const some = (list, n, each) => { const seen = {}, got = []; for (const x of list) { if (got.length < n && (seen[x.root] = (seen[x.root] || 0) + 1) <= each) got.push(x); } return got; };
  return [some(out.filter(x => !x.off), 8, 2), some(out.filter(x => x.off), 5, 1)];
}
/** The chords beside this one: in the panel, else in the pattern. */
function chordNear(i) {
  const here = CHD.list[i], all = chordGroups(notesOf(pat(sel), R.ch)).map(chordFrom).filter(c => c.type !== null);
  return [CHD.list[i - 1] || all.filter(c => c.at < here.at - .5).pop() || null, CHD.list[i + 1] || all.find(c => c.at > here.hits[here.hits.length - 1].at + .5) || null];
}

const chordOpen = () => CHD.list.length > 0 && !$("#pop").hidden && $("#pop").classList.contains("chord-pop");
function chordDone() { CHD.list = []; CHD.hide = []; CHD.timers?.forEach(clearTimeout); drawRoll(); }
/** Right-click in the piano roll: what's picked, the chord under the pointer, or a new one there. */
function openChords(e, s, under, only = false) {
  const p = pat(sel), notes = notesOf(p, R.ch), same = (a, b) => a.every((v, i) => v === b[i]), len = p.bars * STEPS;
  let mine = R.sel.size && (!under || [...R.sel].some(n => same(n, under))) ? [...R.sel] : [];
  if (!mine.length) { const at = under || notes.filter(n => s.t >= n[0] && s.t < n[0] + n[1]).sort((a, b) => b[0] - a[0])[0]; if (at) {
    const all = chordGroups(notes), i = all.findIndex(g => g.some(n => same(n, at))); let a = i, b = i; if (!only) { while (a > 0 && chordSame(all[a - 1], all[i])) a--; while (b < all.length - 1 && chordSame(all[b + 1], all[i])) b++; }
    mine = all.slice(a, b + 1).flat(); CHD.again = () => openChords(e, s, under, !only); CHD.only = only;
  } } else CHD.again = null;
  CHD.ch = CH.find(c => String(c.index) === R.ch); CHD.i = 0; CHD.fresh = !mine.length;
  if (mine.length) { CHD.list = chordRuns(chordGroups(mine)).slice(0, 32); R.sel = new Set(notesOf(p, R.ch).filter(n => mine.some(m => same(m, n)))); }
  else {
    const at = Math.floor(s.t / 4) * 4, key = scaleNow(), to = Math.min(len, ...notes.filter(n => n[0] > at).map(n => n[0])); if (at >= len) return;
    let n = s.n; if (key) for (const d of [0, -1, 1]) if (inKey(s.n + d, key)) { n = s.n + d; break; }
    const type = !key ? "" : ["", "m", "dim"].find(t => CHORDS[t][1].every(x => inKey(n + x, key))) ?? "5";
    const c = { hits: [{ at, len: Math.max(1, Math.min(16, to - at)), vel: 96 }], from: [], at, keys: [], mid: n + 4, root: n % 12, type, voice: "close", turn: 0, changed: true }; c.keys = chordKeys(c); CHD.list = [c];
  }
  CHD.hide = CHD.list.flatMap(c => c.from); const box = $("#piano").getBoundingClientRect(), x0 = box.left + KEYW + (Math.min(...CHD.list.map(c => c.at)) - R.x) * R.step, x1 = box.left + KEYW + (Math.max(...CHD.list.map(chordEnd)) - R.x) * R.step;
  openPop({ getBoundingClientRect: () => ({ left: e.clientX, width: 0, top: e.clientY, bottom: e.clientY }) }, chordFace(), "chord-pop");
  const pop = $("#pop"), w = pop.offsetWidth, right = Math.max(e.clientX, Math.min(x1, innerWidth)) + 14, left = Math.min(e.clientX, x0) - w - 14;  // beside the notes, not on them
  pop.style.left = Math.max(10, right + w < innerWidth - 8 ? right : left > 8 ? left : e.clientX < innerWidth / 2 ? innerWidth - w - 10 : 10) + "px"; pop.style.top = Math.max(10, Math.min(innerHeight - pop.offsetHeight - 10, e.clientY - 120)) + "px"; pop.style.transformOrigin = "center"; pop.focus?.(); drawRoll();
}
function chordSet(change, all = false) {
  for (const c of all ? CHD.list : [CHD.list[CHD.i]]) {
    if (c.type === null && change.type === undefined) { const s = scaleNow(); c.type = ["", "m", "dim"].find(t => !s || CHORDS[t][1].every(x => inKey(c.root + x, s))) ?? "5"; }
    Object.assign(c, change); c.voice = c.voice || "close"; c.turn = Math.min(c.turn, CHORDS[c.type][1].length - 1); c.changed = true; c.keys = chordKeys(c);
  }
  chordShow(); chordHear(CHD.list[CHD.i]);
}
/** Each chord turned so its notes move as little as possible from the one before. */
function chordSmooth() {
  const far = (a, b) => mean(a.map(x => Math.min(...b.map(y => Math.abs(x - y))))) + mean(b.map(x => Math.min(...a.map(y => Math.abs(x - y)))));
  CHD.list.forEach((c, i) => {
    const before = CHD.list[i - 1] || (CHD.list.length === 1 ? chordNear(i)[0] : null); if (!before || c.type === null) return; let best = null;
    for (let turn = 0; turn < CHORDS[c.type][1].length; turn++) for (const by of [-12, 0, 12]) { const x = { ...c, voice: c.voice || "close", turn, mid: mean(before.keys) + by }, keys = chordKeys(x), d = far(keys, before.keys); if (!best || d < best.d - 1e-6) best = { d, turn, mid: x.mid, keys }; }
    Object.assign(c, { voice: c.voice || "close", turn: best.turn, mid: best.mid, keys: best.keys, changed: true });
  });
  chordShow(); chordHearAll();
}
function chordHear(c, len = .7) {
  const ch = CHD.ch; if (!c || !c.keys.length) return; if (ch && (!ch.away || LY.list.length)) { for (const n of c.keys) audition(ch, n); return; }
  refAudio = refAudio || new AudioContext(); refAudio.resume(); const out = refAudio.createGain(); out.gain.value = .9; out.connect(refAudio.destination);
  for (const n of c.keys) refVoice("chords", [0, 1, n, 96], refAudio.currentTime + .01, len, out); setTimeout(() => out.disconnect(), (len + 1) * 1000);
}
function chordHearAll() {
  const step = 15000 / (P.tempo || 130), t0 = CHD.list[0].at; CHD.timers?.forEach(clearTimeout);
  CHD.timers = CHD.list.flatMap((c, i) => c.hits.map(h => setTimeout(() => { if (!chordOpen()) return; $$(".chd-strip button").forEach((b, k) => b.classList.toggle("now", k === i)); chordHear(c, Math.max(.2, h.len * step / 1000)); }, (h.at - t0) * step)));
}
/** Swap the notes in the piano roll. One undo takes it back. */
function chordPut() {
  const some = CHD.list.filter(c => c.changed); if (!some.length) return closePop(); const fresh = CHD.fresh;
  edit(() => {
    const p = pat(sel); let notes = rollReady(p); const gone = some.flatMap(c => c.from), put = some.flatMap(c => c.hits.flatMap(h => c.keys.map(n => [h.at, h.len, n, h.vel])));
    notes = notes.filter(n => !gone.some(g => g.every((v, i) => v === n[i]))); notes.push(...put); p.roll[R.ch] = notes; R.sel = new Set(put);
  });
  const what = some.map(chordName).slice(0, 4).join(" "); closePop(); rollBorn([...R.sel]); toast(`${fresh ? "Added" : "Replaced with"} ${what}${some.length > 4 ? " and more" : ""}`);
}
function chordRemove() {
  const gone = CHD.hide; edit(() => { const p = pat(sel), notes = rollReady(p).filter(n => !gone.some(g => g.every((v, i) => v === n[i]))); if (notes.length) p.roll[R.ch] = notes; else delete p.roll[R.ch]; R.sel.clear(); }); closePop();
}
function chordShow() { const pop = $("#pop"), at = pop.scrollTop; pop.replaceChildren(...chordFace()); pop.scrollTop = at; drawRoll(); }
function chordFace() {
  const c = CHD.list[CHD.i], many = CHD.list.length > 1, key = scaleNow(), row = (cls, title, items) => { const r = el("div", cls); r.append(...items); return title ? [el("small", "", title), r] : [r]; };
  const head = el("div", "chd-head"), name = el("b", "", chordName(c)), sub = el("span", "", c.type === null ? (c.keys.length > 1 ? "No common chord name" : "One note: pick a type to build on it") : [...c.keys].sort((a, b) => a - b).map(noteName).join("  "));
  const words = el("div"); words.append(name, sub); head.append(words, btn("Hear it", "btn", () => chordHear(c))); const out = [head];
  if (many) { const strip = el("div", "chd-strip"); strip.append(...CHD.list.map((x, i) => btn(chordName(x), (i === CHD.i ? "on" : "") + (x.changed ? " new" : ""), () => { CHD.i = i; chordShow(); chordHear(x); }))); out.push(strip); }
  const [fits, colour] = chordIdeas(CHD.i), idea = (x) => btn(NOTE[x.root] + x.type, "", () => chordSet({ root: x.root, type: x.type, voice: c.voice || "close", turn: 0 }), x.off ? `${x.off} note${x.off > 1 ? "s" : ""} from outside the key` : "Every note is in the key");
  out.push(...row("chd-ideas", key ? `Fits here, in ${songKey()}` : "Fits here", fits.map(idea))); if (colour.length && key) out.push(...row("chd-ideas odd", "More colour, a note or two outside the key", colour.map(idea)));
  out.push(...row("chd-roots", "Root", NOTE.map((n, i) => btn(n, (i === c.root ? "on " : "") + (inKey(i) ? "in" : ""), () => chordSet({ root: i })))));
  out.push(...row("chd-types", "Type", CHORD_ORDER.map(t => btn(CHORDS[t][0], t === c.type ? "on" : "", () => chordSet({ type: t })))));
  out.push(...row("chd-types", "Voicing", Object.entries(VOICES).map(([v, [title]]) => btn(title, v === c.voice ? "on" : "", () => chordSet({ voice: v })))));
  const turns = c.type === null ? 0 : CHORDS[c.type][1].length, more = [...Array(turns).keys()].map(i => btn(["Root lowest", "1st", "2nd", "3rd", "4th", "5th"][i], c.voice && i === c.turn ? "on" : "", () => chordSet({ turn: i })));
  if (turns) out.push(...row("chd-types", "Inversion and octave", [...more, btn("Lower", "", () => chordSet({ mid: c.mid - 12 }), "An octave down"), btn("Higher", "", () => chordSet({ mid: c.mid + 12 }), "An octave up")]));
  const acts = el("div", "key-acts"), smooth = btn("Smooth joins", "btn", chordSmooth, "Turn the chords so their notes move as little as possible"); if (many) acts.append(btn("Voicing on all", "btn", () => chordSet({ voice: c.voice || "close", turn: c.turn }, true), "Use this voicing for every chord you picked"), smooth, btn("Hear all", "btn", chordHearAll)); else if (chordNear(CHD.i)[0]) acts.append(smooth);
  if (CHD.again && !many && (c.hits.length > 1 || CHD.only)) acts.append(btn(CHD.only ? "Its repeats too" : `Only this one, not all ${c.hits.length}`, "btn", CHD.again));
  const done = el("div", "key-acts"), put = btn(CHD.fresh ? "Add to the piano roll" : "Replace in the piano roll", "btn hot", chordPut); put.disabled = !CHD.list.some(x => x.changed); done.append(put); if (!CHD.fresh) done.append(btn("Delete", "btn chd-del", chordRemove));
  if (acts.children.length) out.push(acts); out.push(done); return out;
}
/** Keys while the panel is open. */
function chordKey(e) {
  if (!chordOpen()) return false;
  if (e.key === "Enter") chordPut(); else if (e.key === "Escape") closePop(); else if (e.key === "Delete" || e.key === "Backspace") { if (CHD.fresh) closePop(); else chordRemove(); } else if (e.key === " ") chordHearAll();
  else if ((e.key === "ArrowLeft" || e.key === "ArrowRight") && CHD.list.length > 1) { CHD.i = (CHD.i + (e.key === "ArrowLeft" ? -1 : 1) + CHD.list.length) % CHD.list.length; chordShow(); chordHear(CHD.list[CHD.i]); } else return false;
  return true;
}
/** The chords being tried, drawn over the roll where they'd go. */
function drawChords(g, block, X, Y) {
  if (!chordOpen()) return; g.textBaseline = "middle";
  CHD.list.forEach((c, i) => { for (const h of c.hits) for (const n of c.keys) { g.globalAlpha = i === CHD.i ? 1 : .6; g.fillStyle = c.changed ? "#ff8a3d" : "#fbf5ea"; block(X(h.at), Y(n), Math.max(4, h.len * R.step - 1), R.row - 2, 5); if (h.len * R.step > 30) { g.fillStyle = "#000"; g.fillText(noteName(n), X(h.at) + 6, Y(n) + R.row / 2); } } }); g.globalAlpha = 1;
}
