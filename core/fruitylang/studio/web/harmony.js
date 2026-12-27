// The harmony panel beside the piano roll: chords that fit, scales, voicings and what could come
// next. Press a card to hear it, drag it into the roll to put it there. While it is over the roll
// its notes show where they would land: across for when, up and down for how high.
//
// Also here: how notes arrive in the piano roll, whoever put them there.
"use strict";

const PAL = { on: localStorage.harmony !== "0", tab: localStorage.harmonyTab || "next", voice: "close", turn: 0, len: 16, root: null, scale: "", run: "up", grid: 2, ghost: null, sig: "", born: new Map(), raf: 0, last: null };
const PAL_SCALES = {
  major: ["Major", [0, 2, 4, 5, 7, 9, 11]], minor: ["Minor", [0, 2, 3, 5, 7, 8, 10]], harmonic: ["Harmonic minor", [0, 2, 3, 5, 7, 8, 11]], melodic: ["Melodic minor", [0, 2, 3, 5, 7, 9, 11]],
  pentmajor: ["Major pentatonic", [0, 2, 4, 7, 9]], pentminor: ["Minor pentatonic", [0, 3, 5, 7, 10]], blues: ["Blues", [0, 3, 5, 6, 7, 10]], dorian: ["Dorian", [0, 2, 3, 5, 7, 9, 10]],
  phrygian: ["Phrygian", [0, 1, 3, 5, 7, 8, 10]], dominant: ["Phrygian dominant", [0, 1, 4, 5, 7, 8, 10]], lydian: ["Lydian", [0, 2, 4, 6, 7, 9, 11]], mixolydian: ["Mixolydian", [0, 2, 4, 5, 7, 9, 10]], locrian: ["Locrian", [0, 1, 3, 5, 6, 8, 10]],
};
/** Ways to play a scale: positions in it, one after another. */
const PAL_RUNS = {
  up: ["Up", (n) => [...Array(n + 1).keys()]], down: ["Down", (n) => [...Array(n + 1).keys()].reverse()], both: ["Up and down", (n) => [...Array(n + 1).keys(), ...[...Array(n - 1).keys()].map(i => n - 1 - i)]],
  thirds: ["Thirds", (n) => [...Array(n - 1).keys()].flatMap(i => [i, i + 2])], steps: ["Climb", (n) => [...Array(n - 1).keys()].flatMap(i => [i, i + 1, i + 2])], all: ["All at once", null],
};
/** Chords one after another, as steps of the key. Common ground, not any one song's. */
const PAL_ROWS = { major: [[0, 4, 5, 3], [0, 5, 3, 4], [5, 3, 0, 4], [1, 4, 0, 0], [0, 2, 3, 4], [3, 4, 2, 5]], minor: [[0, 5, 2, 6], [0, 3, 5, 4], [0, 6, 5, 4], [5, 6, 0, 0], [0, 3, 6, 2], [0, 5, 3, 4]] };
const PAL_LENS = [[4, "1/4"], [8, "1/2"], [16, "1 bar"], [32, "2 bars"]];

/** The key it works in: chosen here, else the song's, else C minor. */
function palKey() { const s = scaleNow(); return { root: PAL.root ?? (s ? s.root : 0), name: PAL.scale || (s ? (Object.keys(SCALES).find(k => SCALES[k] === s.in) || "minor") : "minor") }; }
const palIn = (k = palKey()) => PAL_SCALES[k.name][1];
/** The seven steps chords are built on. A five-note scale borrows its parent's. */
function palSteps(k = palKey()) { const s = palIn(k); return s.length === 7 ? s : k.name === "pentmajor" ? SCALES.major : SCALES.minor; }
/** The chord on a step of the key, `size` notes tall, as [root, type]. */
function palStep(i, size = 3, k = palKey()) {
  const s = palSteps(k), at = (n) => s[n % 7] + 12 * Math.floor(n / 7), base = at(i), have = Array.from({ length: size }, (_, n) => at(i + n * 2) - base).join(), hit = CHORD_ORDER.find(t => CHORDS[t][1].join() === have); return hit === undefined ? null : [(k.root + base) % 12, hit];
}
const PAL_ROMAN = ["I", "II", "III", "IV", "V", "VI", "VII"];
const palRoman = (i, type) => { const r = PAL_ROMAN[i]; return /^m(?!aj)|^dim/.test(type) ? r.toLowerCase() + (/^dim|b5/.test(type) ? "°" : "") : r + (type === "aug" ? "+" : ""); };
const palVoiced = (root, type, mid = 64, voice = PAL.voice, turn = PAL.turn) => { const c = { root, type, mid, voice, turn: Math.min(turn, CHORDS[type][1].length - 1) }; return { ...c, keys: chordKeys(c) }; };
/** The last chord in the pattern, and where the next one would start. */
function palEnd() {
  const p = pat(sel); if (!p || R.ch === null) return { at: 0, last: null }; const own = lnLen(p, R.ch), notes = notesOf(p, R.ch).filter(n => n[0] < own), groups = chordGroups(notes).map(chordFrom).filter(c => c.type !== null), end = notes.length ? Math.max(...notes.map(n => n[0] + n[1])) : 0; return { at: Math.ceil(end / 4 - .01) * 4, last: groups.at(-1) || null, groups };
}
/** What could follow, best first: how roots usually move, shared notes, and the key. */
function palNext(last) {
  const k = palKey(), s = palSteps(k).map(x => (x + k.root) % 12), move = { 5: 1.2, 7: .9, 9: .85, 8: .85, 2: .6, 10: .6, 3: .35, 4: .35, 1: .1, 11: .2, 6: -.6, 0: -.8 }, out = [];
  for (let root = 0; root < 12; root++) for (const type of ["", "m", "m7", "maj7", "7", "add9", "madd9", "m9", "maj9", "sus2", "sus4", "dim"]) {
    const want = pcs(CHORDS[type][1].map(t => root + t)), off = want.filter(n => !s.includes(n)).length; if (off > 1 || (last && root === last.root && type === last.type)) continue;
    out.push({ root, type, off, score: -off * 1.4 + (want.length === 3 ? .3 : .1) - (type.startsWith("sus") || type === "dim" ? .6 : 0) + (last ? move[(root - last.root + 12) % 12] + .25 * pcs(last.keys).filter(n => want.includes(n)).length : (root === k.root ? 1.4 : [5, 7, 8, 9].includes((root - k.root + 12) % 12) ? .6 : 0)) });
  }
  const seen = {}, some = (list, n, each) => list.filter(x => (seen[x.root] = (seen[x.root] || 0) + 1) <= each).slice(0, n); out.sort((a, b) => b.score - a.score); const fits = some(out.filter(x => !x.off), 8, 2); for (const r in seen) delete seen[r]; return [fits, some(out.filter(x => x.off), 4, 1)];
}

// ── what a card holds: notes from beat 0, around a middle note ───────────
/** Each card is {label, sub, notes(mid) → [[start, length, pitch]]}. Moving it up or down keeps it in its register. */
const palChord = (root, type, sub, len) => ({ kind: "chord", root, type, label: NOTE[root] + type, sub, notes: (mid = 64) => palVoiced(root, type, mid).keys.map(n => [0, len || PAL.len, n]) });
/** Several chords, each turned to stay close to the one before. */
function palRow(row, k = palKey()) {
  const chords = row.map(i => palStep(i, 3, k)).map(c => c || [k.root, "m"]);
  return { kind: "row", label: chords.map(([r, t]) => NOTE[r] + t).join("  "), sub: row.map((i, n) => palRoman(i, chords[n][1])).join(" "), notes: (mid = 64) => { let before = null; return chords.flatMap(([root, type], n) => { let best = palVoiced(root, type, mid); if (before) for (let turn = 0; turn < CHORDS[type][1].length; turn++) { const c = palVoiced(root, type, mean(before), PAL.voice, turn), far = (x) => Math.abs(mean(x.keys) - mean(before)) + x.keys.reduce((a, q) => a + Math.min(...before.map(b => Math.abs(b - q))), 0) / 3; if (!turn || far(c) < far(best)) best = c; } before = best.keys; return best.keys.map(q => [n * PAL.len, PAL.len, q]); }); } };
}
function palScale(name, run = PAL.run) {
  const k = palKey(), s = PAL_SCALES[name][1], order = PAL_RUNS[run][1], at = (i, low) => low + s[i % s.length] + 12 * Math.floor(i / s.length);
  return { kind: "scale", scale: name, label: PAL_SCALES[name][0], sub: s.map(x => NOTE[(k.root + x) % 12]).join(" "), notes: (mid = 66) => { let low = k.root + 12 * Math.round((mid - 6 - k.root) / 12); while (low < 0) low += 12; while (low > 108) low -= 12; return order ? order(s.length).map((i, n) => [n * PAL.grid, PAL.grid, at(i, low)]) : [...s, 12].map(x => [0, PAL.len, low + x]); } };
}

// ── the panel ────────────────────────────────────────────────────────────
function palWire() {
  const roll = $("#roll"), wrap = el("div"), box = el("aside"), cv = $("#piano"); wrap.id = "roll-in"; box.id = "harmony"; box.ariaLabel = "Harmony"; cv.replaceWith(wrap); wrap.append(cv, box);
  const b = btn("Harmony", "text", () => { PAL.on = !PAL.on; localStorage.harmony = PAL.on ? "1" : "0"; palShow(true); }, "Scales, chords and what could come next, to drag into the notes"); b.id = "harmony-btn"; $("#roll [data-hear]").before(b); palShow();
  new ResizeObserver(() => { if (shows("roll") && P && !(inCollage(view) && document.body.classList.contains("sliding"))) drawRoll(); }).observe(cv);  // in the collage it stretches along and is drawn when it has settled
}
function palShow(moved) { const box = $("#harmony"); $("#harmony-btn").classList.toggle("on", PAL.on); $("#harmony-btn").ariaPressed = PAL.on; $("#roll").classList.toggle("harmony", PAL.on); if (PAL.on) { PAL.sig = ""; palSync(); if (moved) [...box.querySelectorAll(".pal-card")].slice(0, 16).forEach((c, i) => spring(c, [{ opacity: 0, transform: "translateX(40px)" }, { opacity: 1, transform: "none" }], { ms: 460, delay: 60 + i * 20 })); } }
/** Redrawn when the notes, the key or a choice here changes. */
function palSync(again) {
  if (!PAL.on || !shows("roll") || !P) return; const k = palKey(), end = palEnd(), last = end.last, sig = JSON.stringify([PAL.tab, PAL.voice, PAL.turn, PAL.len, PAL.run, PAL.grid, k, songKey(), PAL.tab === "next" && last ? [last.root, last.type, end.at] : 0]); if (sig === PAL.sig && !again) return;
  const box = $("#harmony"), swap = PAL.sig && PAL.sig !== sig; PAL.sig = sig; const old = new Map([...box.querySelectorAll(".pal-card")].map(c => [c.dataset.id, c.getBoundingClientRect()])), at = $(".pal-list", box)?.scrollTop || 0, was = PAL.shown; PAL.shown = PAL.tab;
  const out = [], tabs = el("div", "seg pal-tabs"), list = el("div", "pal-list"); for (const [id, t] of [["next", "Suggested"], ["chords", "Chords"], ["scales", "Scales"]]) tabs.append(btn(t, id === PAL.tab ? "on" : "", () => { PAL.tab = localStorage.harmonyTab = id; palSync(); }));
  const key = el("div", "pal-key"), root = el("select"), scale = el("select"); root.ariaLabel = "Key"; scale.ariaLabel = "Scale"; NOTE.forEach((n, i) => root.append(new Option(n, i, false, i === k.root))); for (const [id, [t]] of Object.entries(PAL_SCALES)) scale.append(new Option(t, id, false, id === k.name));
  root.onchange = () => { PAL.root = +root.value; palSync(); }; scale.onchange = () => { PAL.scale = scale.value; palSync(); }; key.append(root, scale); if (PAL.root !== null || PAL.scale) key.append(btn("Song's key", "text", () => { PAL.root = null; PAL.scale = ""; palSync(); })); out.push(tabs, key);
  const pick = (items, now, set) => { const s = el("div", "seg pal-pick"); s.append(...items.map(([v, t, title]) => btn(t, v === now ? "on" : "", () => { set(v); palSync(); if (PAL.last) palHear(PAL.last); }, title))); return s; }, small = (t) => el("small", "", t);
  if (PAL.tab === "scales") { out.push(small("Played"), pick(Object.entries(PAL_RUNS).map(([id, [t]]) => [id, t]), PAL.run, (v) => (PAL.run = v)), pick([[4, "1/4"], [2, "1/8"], [1, "1/16"], [.5, "1/32"]], PAL.grid, (v) => (PAL.grid = v))); list.append(...Object.keys(PAL_SCALES).map(s => palCard(palScale(s), "wide"))); }
  else {
    out.push(small("Voicing"), pick(Object.entries(VOICES).map(([id, [t]]) => [id, t]), PAL.voice, (v) => (PAL.voice = v)), pick([[0, "Root"], [1, "1st"], [2, "2nd"], [3, "3rd"]], PAL.turn, (v) => (PAL.turn = v)), small("Length"), pick(PAL_LENS, PAL.len, (v) => (PAL.len = v)));
    if (PAL.tab === "chords") for (const [t, size] of [["In the key", 3], ["Sevenths", 4], ["Ninths", 5]]) { const row = el("div", "pal-grid"); for (let i = 0; i < 7; i++) { const c = palStep(i, size, k); if (c) row.append(palCard(palChord(c[0], c[1], palRoman(i, c[1])))); } if (row.children.length) list.append(small(t), row); }
    if (PAL.tab === "chords") { const row = el("div", "pal-grid"), s = palSteps(k); for (const i of [0, 3, 4]) for (const t of ["sus2", "sus4", "5"]) row.append(palCard(palChord((k.root + s[i]) % 12, t, CHORDS[t][0]))); list.append(small("Open and suspended"), row); }
    if (PAL.tab === "next") {
      const [fits, colour] = palNext(last), a = el("div", "pal-grid"), b = el("div", "pal-grid"), rows = PAL_ROWS[palSteps(k).includes(4) ? "major" : "minor"]; a.append(...fits.map(x => palCard(palChord(x.root, x.type, "")))); b.append(...colour.map(x => palCard(palChord(x.root, x.type, ""))));
      list.append(small(last ? `After ${NOTE[last.root]}${last.type}` : "To start with"), a, small("More colour"), b, small("Four chords at once"), ...rows.map(r => palCard(palRow(r, k), "wide")));
    }
  }
  out.push(list); box.replaceChildren(...out); list.scrollTop = was === PAL.tab ? at : 0; if (!swap || still.matches) return;
  [...list.querySelectorAll(".pal-card")].forEach((c, i) => { const o = old.get(c.dataset.id), r = c.getBoundingClientRect(); if (o && was === PAL.tab) { if (Math.abs(o.left - r.left) + Math.abs(o.top - r.top) > 2) spring(c, [{ transform: `translate(${o.left - r.left}px, ${o.top - r.top}px)` }, { transform: "none" }], { ms: 560 }); } else if (i < 24) spring(c, [{ opacity: 0, transform: "scale(.7)" }, { opacity: 1, transform: "none" }], { ms: 420, delay: i * 14 }); });
}
/** A card: its name over a small drawing of its notes. */
function palCard(x, cls = "") {
  const c = el("div", "pal-card " + cls), cv = el("canvas"), words = el("div"), plus = btn("", "pal-plus", (e) => { e.stopPropagation(); palAdd(x, c); }, "Add it at the end"); c.x = x; c.dataset.id = x.kind + x.label; c.tabIndex = 0; c.role = "button"; c.title = "Press to hear it, drag it into the notes"; c.ariaLabel = x.label; plus.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 3v10M3 8h10"/></svg>'; words.append(el("b", "", x.label), el("small", "", x.sub)); c.append(cv, words, plus);
  requestAnimationFrame(() => palMini(cv, x.notes(), x.kind)); c.onpointerdown = (e) => { if (!e.button && !e.target.closest("button")) palDrag(e, x, c); }; c.onkeydown = (e) => { if (e.key === "Enter") { e.preventDefault(); e.stopPropagation(); palAdd(x, c); } else if (e.key === " ") { e.preventDefault(); e.stopPropagation(); palHear(x); } }; c.ondblclick = (e) => { if (!e.target.closest("button")) palAdd(x, c); }; return c;
}
function palMini(cv, notes, kind) {
  const w = cv.clientWidth, h = cv.clientHeight; if (!w) return; const g = sizeCanvas(cv, w, h), all = notes.map(n => n[2]), lo = Math.min(...all), hi = Math.max(...all), end = Math.max(...notes.map(n => n[0] + n[1])), gap = Math.max(3.4, h / (hi - lo + 1));
  notes.forEach(([a, len, n]) => { const k = (n - lo) / Math.max(1, hi - lo); g.fillStyle = `hsl(${kind === "scale" ? 84 + k * 40 : 24 + k * 26} 100% ${60 + k * 10}%)`; g.beginPath(); g.roundRect(a / end * w, (hi - n) / (hi - lo + 1) * h, Math.max(2, len / end * w - 1.5), Math.min(5, gap - .8), 2); g.fill(); });
}
/** Heard on the channel that is being drawn. */
function palHear(x, notes = x.notes()) {
  PAL.last = x; const ch = CH.find(c => String(c.index) === R.ch), step = 15000 / (+$("#bpm").value || 130), last = x.kind === "chord" ? 1 : 12; PAL.timers?.forEach(clearTimeout); CHD.ch = ch; const by = new Map(); for (const n of notes) by.set(n[0], [...(by.get(n[0]) || []), n[2]]);
  PAL.timers = [...by].slice(0, last * 2).map(([at, keys]) => setTimeout(() => chordHear({ keys }, x.kind === "scale" ? .25 : .7), Math.min(at * step, x.kind === "row" ? at / PAL.len * 420 : 1e9)));
}

// ── from the panel into the notes ────────────────────────────────────────
/** Where the pointer is in the roll: the grid step and the note, or null. */
function palSpot(e) { const r = $("#piano").getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; if (x < KEYW || y < 0 || x > r.width || y > r.height - VELH) return null; const g = e.shiftKey ? R.snap : 4; return { at: Math.max(0, Math.round((R.x + (x - KEYW) / R.step - 1) / g) * g), mid: R.top - y / R.row }; }
function palDrag(e, x, card) {
  e.preventDefault(); card.focus({ preventScroll: true }); palHear(x); spring(card, [{ transform: "scale(.94)" }, { transform: "none" }], { ms: 420 }); const x0 = e.clientX, y0 = e.clientY; let fly = null, pos = [x0, y0], want = [x0, y0], raf = 0, tilt = 0, said = "";
  const step = () => { if (!fly) return; const dx = want[0] - pos[0]; pos = [pos[0] + dx * .34, pos[1] + (want[1] - pos[1]) * .34]; tilt += (Math.max(-14, Math.min(14, dx * .5)) - tilt) * .2; fly.style.transform = `translate(${pos[0]}px, ${pos[1]}px) translate(-50%, -50%) rotate(${tilt}deg) scale(${PAL.ghost ? .45 : 1})`; raf = requestAnimationFrame(step); };
  const mv = (ev) => {
    if (!fly) { if (Math.hypot(ev.clientX - x0, ev.clientY - y0) < 5) return; fly = card.cloneNode(true); fly.className += " flying"; const r = card.getBoundingClientRect(); fly.style.width = r.width + "px"; document.body.append(fly); palMini($("canvas", fly), x.notes(), x.kind); card.classList.add("taken"); document.body.classList.add("dragging"); step(); }
    want = [ev.clientX, ev.clientY]; const s = R.ch !== null && pat(sel) && palSpot(ev); fly.classList.toggle("over", !!s); if (!s) { if (PAL.ghost) { PAL.ghost = null; drawRoll(); } return; }
    const notes = x.notes(s.mid).map(n => [n[0] + s.at, n[1], n[2]]), sig = notes[0].join() + notes.at(-1)[2]; if (sig === said) return; if (said && notes[0][2] !== +said.split(",")[2] && x.kind === "chord") palHear(x, x.notes(s.mid)); said = sig; PAL.ghost = notes; drawRoll();
  };
  const up = (ev) => {
    removeEventListener("pointermove", mv); removeEventListener("pointerup", up); removeEventListener("pointercancel", up); cancelAnimationFrame(raf); card.classList.remove("taken"); document.body.classList.remove("dragging"); const put = PAL.ghost; PAL.ghost = null; if (!fly) return;
    if (put && ev.type === "pointerup") { fly.remove(); palPut(put, { x: pos[0], y: pos[1] }); } else { const r = card.getBoundingClientRect(), f = fly; f.animate([{}, { transform: `translate(${r.left + r.width / 2}px, ${r.top + r.height / 2}px) translate(-50%, -50%)` }], { duration: 280, easing: "cubic-bezier(.3, 0, .2, 1)" }).finished.then(() => f.remove()).catch(quietly); drawRoll(); } fly = null;
  }; addEventListener("pointermove", mv); addEventListener("pointerup", up); addEventListener("pointercancel", up);
}
/** At the end of what is there, near the last chord. */
function palAdd(x, card) { if (!pat(sel) || R.ch === null) return toast("Make a pattern and pick a channel first"); const { at, last } = palEnd(), notes = x.notes(last ? mean(last.keys) : 64).map(n => [n[0] + at, n[1], n[2]]), r = card.getBoundingClientRect(); palHear(x); palPut(notes, { x: r.left + r.width / 2, y: r.top + r.height / 2 }); }
/** Into the pattern, which grows when they don't fit. One undo takes it back. */
function palPut(notes, from) {
  const p = pat(sel), end = Math.max(...notes.map(n => n[0] + n[1])), need = [1, 2, 4, 8, 16].find(b => b * STEPS >= end) || 16, put = notes.filter(n => n[0] < 16 * STEPS).map(n => [n[0], n[1], n[2], 96]), grew = need > p.bars, own = lnOf(p, R.ch), past = own && end > own;
  edit(() => { const q = pat(sel); if (past) { nbWrite(q, R.ch, nbRead(q, R.ch).notes.filter(n => n[0] < own), false, q.bars * STEPS); delete q.lens[R.ch]; } if (grew) { const was = q.bars; q.bars = need; for (const m of [q.rows, q.notes || {}]) for (const k in m) if (m[k].length < need * STEPS) m[k] = [...m[k], ...Array(need * STEPS - m[k].length).fill(0)]; P.clips.forEach(c => { if (c.pattern === q.id && c.bars === was && !P.clips.some(o => o !== c && o.lane === c.lane && o.start < c.start + need && o.start + o.bars > c.start)) c.bars = need; }); } const have = rollReady(q), over = (a) => put.some(b => b[2] === a[2] && b[0] === a[0]); q.roll[R.ch] = [...have.filter(n => !over(n)), ...put]; R.sel = new Set(put); });
  if (grew) toast(`The pattern is ${need} bars now`); const w = $("#piano").clientWidth - KEYW; if ((end - R.x) * R.step > w) R.step = Math.max(9, Math.min(R.step, w / (pat(sel).bars * STEPS))); const rows = Math.floor(($("#piano").clientHeight - VELH) / R.row), hi = Math.max(...put.map(n => n[2])), lo = Math.min(...put.map(n => n[2])); if (hi > R.top - 1) R.top = Math.min(127, hi + 2); if (lo < R.top - rows + 2) R.top = Math.max(rows, lo + rows - 2);
  rollBorn(put, from); drawRoll(); palSync();
}
/** The shape under the pointer, before it is let go. */
function palGhost(g, block, X, Y) {
  if (!PAL.ghost) return; const t = performance.now() / 260; for (const [a, len, n] of PAL.ghost) { g.fillStyle = "#ff8a3d"; g.globalAlpha = .55 + .15 * Math.sin(t); block(X(a), Y(n), Math.max(4, len * R.step - 1), R.row - 2, 5); g.globalAlpha = 1; g.strokeStyle = "#ffd9a0"; g.lineWidth = 1.2; g.beginPath(); g.roundRect(X(a) + .5, Y(n) + .5, Math.max(3, len * R.step - 2), R.row - 3, 5); g.stroke(); if (len * R.step > 30) { g.fillStyle = "#000"; g.fillText(noteName(n), X(a) + 6, Y(n) + R.row / 2); } }
  const a = Math.min(...PAL.ghost.map(n => n[0])); g.fillStyle = "#ff8a3d55"; g.fillRect(X(a) - 1, 0, 2, 9999); if (!still.matches && !PAL.breath) PAL.breath = requestAnimationFrame(() => { PAL.breath = 0; if (PAL.ghost) drawRoll(); });
}

// ── how notes arrive ─────────────────────────────────────────────────────
/** These notes just came: they fly in from `from` (a point on the screen), or pop up in place. */
function rollBorn(notes, from) {
  if (still.matches || !notes.length) return; const now = performance.now(), r = $("#piano").getBoundingClientRect(), first = Math.min(...notes.map(n => n[0])); for (const n of notes) PAL.born.set(n.slice(0, 3).join(), { t: now + Math.min(320, (n[0] - first) * 11 + (from ? n[2] % 5 * 12 : 0)), x: from ? from.x - r.left : null, y: from ? from.y - r.top : null }); if (!PAL.raf) PAL.raf = requestAnimationFrame(rollSettle);
}
function rollSettle() { const now = performance.now(); for (const [k, b] of PAL.born) if (now - b.t > 700) PAL.born.delete(k); drawRoll(); PAL.raf = PAL.born.size ? requestAnimationFrame(rollSettle) : 0; }
/** Where a note is on its way: [x, y, scale, glow]; null once it has settled. */
function rollWay(n, x, y) {
  const b = PAL.born.get(n[0] + "," + n[1] + "," + n[2]); if (!b) return null; const t = (performance.now() - b.t) / (b.x === null ? 340 : 420); if (b.slide) { const e = 1 - (1 - Math.min(1, Math.max(0, t))) ** 3; return [b.x + (x - b.x) * e, y, 1, Math.max(0, 1 - t)]; } if (t <= 0) return b.x === null ? [x, y, 0, 0] : [b.x, b.y, .3, 1]; const k = Math.min(1, t), e = 1 - (1 - k) ** 3, pop = t < 1 ? .4 + .6 * e : 1 + Math.sin((t - 1) * 12) * Math.exp(-(t - 1) * 9) * .3, glow = Math.max(0, 1 - Math.max(0, t - .7));
  return b.x === null ? [x, y, 1 + Math.sin(Math.min(1, t) * Math.PI) * .35, glow] : [b.x + (x - b.x) * e, b.y + (y - b.y) * e - Math.sin(e * Math.PI) * 40, pop, glow];
}
/** Notes that went: a puff of light where each was. */
function rollGone(notes) { if (still.matches || !notes.length || !shows("roll")) return; const r = $("#piano").getBoundingClientRect(), c = hexOf(CH.find(x => String(x.index) === R.ch) || {}, pat(sel)) || "#ff8a3d"; for (const [a, len, n] of notes.slice(0, 40)) { const x = r.left + KEYW + (a + Math.min(len, 8) / 2 - R.x) * R.step, y = r.top + (R.top - n + .5) * R.row; if (x > r.left + KEYW && x < r.right && y > r.top && y < r.bottom - VELH) sparkle(x, y, c, notes.length > 12 ? 4 : 9, 2.2); } }
/** After any edit, undo or Claude's change: what came pops up, what went goes in a puff. */
function rollChanged() {
  const p = pat(sel), where = sel + "|" + R.ch, now = p && R.ch !== null ? notesOf(p, R.ch) : [], was = PAL.was, calm = PAL.calm; PAL.calm = false; PAL.was = { where, notes: now.map(n => n.slice(0, 3)) }; if (!was || was.where !== where || calm) return;
  const key = (n) => n.slice(0, 3).join(), a = new Set(was.notes.map(key)), b = new Set(now.map(key)), came = now.filter(n => !a.has(key(n)) && !PAL.born.has(key(n))), went = was.notes.filter(n => !b.has(key(n))); if (came.length && came.length < 80) rollBorn(came); if (went.length && went.length < 80 && !came.some(n => went.some(o => o[2] === n[2]))) rollGone(went);
}
/** A picked note swells for a moment. */
function rollPicked() { const now = [...R.sel], was = PAL.sel || new Set(); PAL.sel = new Set(now); const lit = now.filter(n => !was.has(n)); if (lit.length && lit.length < 60 && !R.band) rollBorn(lit.filter(n => !PAL.born.has(n.slice(0, 3).join()))); }
