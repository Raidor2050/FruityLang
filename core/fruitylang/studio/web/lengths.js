// How long things are in the piano roll: the pattern, and each sound in it by itself.
//
// A sound may be shorter than its pattern: then its first `lens[channel]` 16ths repeat until the
// pattern ends. The repeats are written out as real notes, so everything that plays or exports a
// pattern needs to know nothing of this; here they are kept the same as what they repeat.
// Also here: moving the piano roll sideways, and its scroll bar.
"use strict";
const LN = { hold: 0, due: null };  // hold: the length while a hand is on the notes, and only the first round is there

const lnNum = (v) => +v.toFixed(4);
const lnKey = (n) => [lnNum(n[0]), n[2] || 60].join("|");
/** `notes` of the first `size` 16ths, and their repeats up to `len`. The first round keeps its own arrays. */
function lnRepeat(notes, size, len) {
  const first = notes.filter(n => n[0] < size - .001), more = [];
  for (const n of first) n[1] = Math.min(n[1], lnNum(size - n[0]));
  for (let at = size; at < len; at += size) for (const n of first) { const t = lnNum(n[0] + at); if (t < len - .001) more.push([t, Math.min(n[1], lnNum(len - t)), n[2], n[3]]); }
  return [first, more];
}
/** Do these notes repeat every `size` 16ths? If something else changed them they may not: then they are as long as the pattern. */
function lnRound(notes, size, len) {
  const sign = (n) => [lnNum(n[0]), lnNum(n[1]), n[2] || 60, n[3]].join("|"), [first, more] = lnRepeat(notes.map(n => [...n]), size, len), all = new Set(notes.map(sign));
  return first.length + more.length === notes.length && [...first, ...more].every(n => all.has(sign(n)));
}
/** What the first round should hold after a change that may have been made in any of the repeats. */
function lnFold(was, now, size, len) {
  if (!now.some(n => n[0] >= size)) return now;  // only the first round was written
  const old = new Set(was.map(n => JSON.stringify(n))), here = new Set(now.map(n => JSON.stringify(n))), back = (n) => lnNum(n[0] % size) + "|" + (n[2] || 60);
  const gone = new Set(was.filter(n => n[0] >= size && n[0] < len && !here.has(JSON.stringify(n))).map(back)), out = now.filter(n => n[0] < size && !(gone.has(lnKey(n)) && old.has(JSON.stringify(n))));
  for (const n of now) if (n[0] >= size && !old.has(JSON.stringify(n)) && !out.some(o => lnKey(o) === back(n))) out.push([lnNum(n[0] % size), n[1], n[2], n[3]]);
  return out;
}
/** The next length up or down that music uses, in 16ths. */
function lnNext(size, by) {
  const all = [4, 8, 12, ...[1, 2, 3, 4, 6, 8, 12, 16, 24, 32, 48, 64].map(b => b * 16)];
  return by > 0 ? all.find(x => x > size) || size : all.findLast(x => x < size) || size;
}
if (typeof module !== "undefined") module.exports = { lnRepeat, lnRound, lnFold, lnNext };

const LN_MOST = 64;  // bars
const lnSays = (s) => (s % 16 === 0 ? `${s / 16} ${s === 16 ? "bar" : "bars"}` : s % 4 === 0 && s < 16 ? `${s / 4} ${s === 4 ? "beat" : "beats"}` : s % 4 === 0 ? `${lnSays(s - s % 16)} ${lnSays(s % 16)}` : `${s} steps`);
/** A sound's own length in 16ths, or 0 when it is as long as the pattern. */
function lnOf(p, k) {
  if (!p) return 0; if (LN.hold && p.id === sel && String(k) === R.ch) return LN.hold;
  const s = (p.lens || {})[k], len = p.bars * STEPS; return s && s < len && lnRound(nbRead(p, k).notes, s, len) ? s : 0;
}
const lnLen = (p, k) => lnOf(p, k) || p.bars * STEPS;
/** Write a sound's first round, and its repeats. Notes that are held in the hand stay the same ones. */
function lnPut(p, k, notes, size) {
  const len = p.bars * STEPS, steps = !(p.roll || {})[k] && !!(p.rows || {})[k], [first, more] = lnRepeat(notes, size, len), all = [...first, ...more];
  if (steps) { nbWrite(p, k, all, true, len); return; }
  p.roll = p.roll || {}; delete p.rows[k]; delete (p.notes || {})[k]; if (all.length) p.roll[k] = all; else delete p.roll[k];
}
/** After any change: sounds with a length of their own are the same in every round again. */
function lnTidy() {
  const before = LN.due; LN.due = null; if (!before || !P.patterns.some(p => p.lens && Object.keys(p.lens).length)) return;
  const was = new Map(JSON.parse(before).patterns.map(p => [p.id, p]));
  for (const p of P.patterns) for (const k of Object.keys(p.lens || {})) {
    const q = was.get(p.id), size = p.lens[k], len = p.bars * STEPS; if (size >= len) { delete p.lens[k]; continue; } if (!q || (q.lens || {})[k] !== size) continue;
    const a = nbRead(q, k).notes, b = (p.roll || {})[k] && !(p.rows || {})[k] ? p.roll[k] : nbRead(p, k).notes; if (p.bars === q.bars && JSON.stringify(a) === JSON.stringify(b)) continue;
    if (!lnRound(a, size, q.bars * STEPS)) { delete p.lens[k]; continue; }
    lnPut(p, k, lnFold(a, b, size, len), size);
  }
}

// ── setting them ─────────────────────────────────────────────────────────
const lnFill = () => localStorage.newBars === "repeat";
/** Clips that were just as long as the pattern grow with it, where the track is free. */
function lnClips(id, was, now) {
  let left = 0; if (now > was) for (const c of P.clips) if (c.pattern === id && c.bars === was && !c.offset) { if (P.clips.some(o => o !== c && o.lane === c.lane && o.start < c.start + now && o.start + o.bars > c.start)) left++; else c.bars = now; }
  return left;
}
/** The pattern, `n` bars long. New bars repeat what is there; the sound `k`, if named, gets empty ones unless you want repeats there too. */
function lnBars(p, n, k = null) {
  const was = p.bars * STEPS, len = n * STEPS, own = k !== null && !lnOf(p, k) && !lnFill() && len > was ? nbRead(p, k) : null;
  for (const c of Object.keys(p.lens || {})) if (p.lens[c] >= len || !lnOf(p, c)) delete p.lens[c];
  const kept = Object.entries(p.lens || {}).map(([c, size]) => [c, size, nbRead(p, c).notes.filter(x => x[0] < size)]);
  const old = p.bars; resize(p, n); for (const [c, size, notes] of kept) lnPut(p, c, notes, size);
  if (own) nbWrite(p, k, own.notes, own.steps, len);
  return lnClips(p.id, old, n);
}
function lnPattern(n) {
  const p = pat(sel); if (!p) return; n = Math.max(1, Math.min(LN_MOST, Math.round(n))); if (n === p.bars) return; const k = shows("roll") ? R.ch : null, was = p.bars, many = lnCount(p); let left = 0;
  edit(() => { R.sel.clear(); left = lnBars(p, n, k); }); lnFit(was < n);
  const lost = n < was ? many - lnCount(p) : 0, name = k !== null && !lnFill() && !lnOf(p, k) ? nbName(k) : "";
  toast(n < was ? `${lnSays(n * STEPS)} now${lost > 0 ? `. ${nbCount(lost)} past the end went. Ctrl+Z brings them back` : ""}` : `${lnSays(n * STEPS)} now. ${name ? `${name} has empty bars to write in, the other sounds repeat` : "What was there repeats"}${left ? ". On the playlist, drag its clip's right edge to hear them: the track is full there" : ""}`);
}
const lnCount = (p) => [...new Set([...Object.keys(p.rows || {}), ...Object.keys(p.roll || {})])].reduce((n, k) => n + nbRead(p, k).notes.filter(x => x[0] < lnLen(p, k)).length, 0);
/** One sound, `size` 16ths long. Shorter than the pattern it repeats; longer, and the pattern grows. */
function lnSound(k, size) {
  const p = pat(sel); if (!p || k === null || k === undefined) return; k = String(k); size = Math.max(1, Math.min(LN_MOST * STEPS, Math.round(size))); const old = lnLen(p, k), len = p.bars * STEPS; if (size === old) return; let lost = 0, grew = 0;
  edit(() => {
    R.sel.clear(); p.lens = p.lens || {}; const all = nbRead(p, k), first = all.notes.filter(n => n[0] < Math.min(old, size)), own = size > old && lnFill() ? lnRepeat(first.map(n => [...n]), old, size).flat() : first; const round = size < old ? new Set(lnRepeat(first.map(n => [...n]), size, old).flat().map(lnKey)) : null; lost = round ? all.notes.filter(n => n[0] < old && !round.has(lnKey(n))).length : 0;
    if (size > len) { grew = Math.ceil(size / STEPS); delete p.lens[k]; lnBars(p, grew); }
    if (size < p.bars * STEPS) { p.lens[k] = size; lnPut(p, k, own, size); } else { delete p.lens[k]; nbWrite(p, k, own, all.steps, p.bars * STEPS); }
  }); lnFit(size > old);
  toast(`${nbName(k)} ${lnOf(p, k) ? `repeats every ${lnSays(size)}` : `is ${lnSays(p.bars * STEPS)} long`}${grew ? ". The pattern grew with it, the other sounds repeat" : ""}${lost ? `. ${nbCount(lost)} past its end went. Ctrl+Z brings them back` : ""}`);
}
/** The menu under a length: usual ones, and what new bars hold. */
function lnMenu(e, k = null) {
  const p = pat(sel); if (!p) return; const now = k === null ? p.bars * STEPS : lnLen(p, k), own = k !== null && !!lnOf(p, k), go = (s) => { $("#menu").hidden = true; if (k === null) lnPattern(s / STEPS); else lnSound(k, s); };
  const box = el("div", "fill lengths"), row = (all, say) => { const r = el("div", "fill-row"); for (const s of all) r.append(btn(say(s), s === now ? "on" : "", () => go(s), lnSays(s))); return r; };
  box.append(el("small", "", k === null ? "Pattern, in bars" : `${nbName(k)}, in bars`), row([1, 2, 3, 4, 6, 8].map(b => b * 16), s => s / 16), row([12, 16, 24, 32, 48, 64].map(b => b * 16), s => s / 16));
  if (k !== null) box.append(el("small", "", "In beats"), row([1, 2, 3, 5, 6, 7].map(b => b * 4), s => s / 4));
  openMenu(e, [box, ...(own ? [["As long as the pattern", () => go(p.bars * STEPS)]] : [])]);
}
function lnRow() {
  const box = $("#roll-lens"), p = pat(sel), k = R.ch; if (!box) return; const sig = [p && p.id, p && p.bars, k, p && k !== null ? lnOf(p, k) : 0, k !== null && nbName(k), lnFill()].join("|"); if (box.sig === sig) return; box.sig = sig; box.replaceChildren(); if (!p) return;
  const one = (name, says, down, up, menu, title, c) => {
    const w = el("div", "ln"), t = el("span", "", name), v = btn(says, "ln-v", (e) => menu(e), title); if (c) t.style.setProperty("--c", c), t.classList.add("named"); v.ariaLabel = `${name} length: ${says}`;
    const less = btn("", "ln-s", down, "Shorter"), more = btn("", "ln-s", up, "Longer"); less.innerHTML = '<svg viewBox="0 0 16 16"><path d="M4 8h8"/></svg>'; more.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 4v8M4 8h8"/></svg>'; less.ariaLabel = `${name}: shorter`; more.ariaLabel = `${name}: longer`; w.append(t, less, v, more); return w;
  };
  box.append(one("Pattern length", lnSays(p.bars * STEPS), () => lnPattern(p.bars - 1), () => lnPattern(p.bars + 1), (e) => lnMenu(e), "Pick the pattern's length"));
  if (k === null) return; const own = lnOf(p, k), ch = CH.find(c => String(c.index) === k);
  box.append(one(nbName(k), own ? lnSays(own) : "Same as pattern", () => lnSound(k, lnNext(lnLen(p, k), -1)), () => lnSound(k, lnNext(lnLen(p, k), 1)), (e) => lnMenu(e, k), "This sound's own length. Shorter than the pattern, it repeats", hexOf(ch || {}, p)));
  const seg = el("div", "seg"); for (const [t, v, why] of [["Empty", "empty", "New bars are empty for this sound"], ["Repeat", "repeat", "New bars repeat what is there"]]) seg.append(btn(t, (v === "repeat") === lnFill() ? "on" : "", () => { localStorage.newBars = v; lnRow(); }, why)); const w = el("div", "ln new"); w.append(el("span", "", "New bars"), seg); box.append(w);
}

// ── sideways ─────────────────────────────────────────────────────────────
const lnWide = () => Math.max(1, ($("#piano").clientWidth - KEYW) / R.step);
const lnEnd = () => { const p = pat(sel), len = p ? p.bars * STEPS : 0; return lnWide() >= len - .01 ? 0 : len - lnWide() + 1; };
/** Move the view there. While it plays, it then stays where you put it until the next start. */
function rollTo(x, smooth = false) {
  x = Math.max(0, Math.min(lnEnd(), x)); R.free = playing; R.moved = performance.now(); R.turn = null; cancelAnimationFrame(LN.raf); if (!smooth || still.matches) { R.x = x; return drawRoll(); }
  const from = R.x, t0 = performance.now(), run = (t) => { const u = Math.min(1, (t - t0) / 320); R.x = from + (x - from) * (1 - Math.pow(1 - Math.max(0, u), 3)); drawRoll(); if (u < 1) LN.raf = requestAnimationFrame(run); }; LN.raf = requestAnimationFrame(run);
}
/** New bars come into view: a little of them, or all when they fit. */
function lnFit(grew) { const p = pat(sel), w = $("#piano").clientWidth - KEYW; if (!shows("roll") || !p || w < 1) return; if (grew && p.bars <= 8) R.step = Math.max(9, Math.min(R.step, w / (p.bars * STEPS))); R.x = Math.min(R.x, lnEnd()); drawRoll(); }
/** The scroll bar under the notes, and the end of the sound in the ruler. */
function lnPlace() {
  const bar = $("#roll-bar"), cv = $("#piano"), p = pat(sel); if (!bar || !cv.clientWidth) return; const len = p ? p.bars * STEPS + 1 : 1, wide = lnWide(), w = cv.clientWidth - KEYW, own = p && R.ch !== null ? lnOf(p, R.ch) : 0, end = LN.drag || own || (p ? p.bars * STEPS : 0), sig = [len, wide, w, R.x, cv.offsetLeft, end, own, R.ch].join(); if (LN.sig === sig) return; LN.sig = sig;
  bar.style.marginLeft = cv.offsetLeft + KEYW + "px"; bar.style.width = w + "px"; const all = !lnEnd(), size = all ? w : Math.max(36, w * wide / len); bar.classList.toggle("all", all); const b = $("i", bar); b.style.width = size + "px"; b.style.transform = `translateX(${lnEnd() ? R.x / lnEnd() * (w - size) : 0}px)`; bar.setAttribute("aria-valuenow", Math.round(lnEnd() ? R.x / lnEnd() * 100 : 0));
  const h = $("#roll-end"), x = KEYW + (end - R.x) * R.step; h.hidden = !p || R.ch === null || x < KEYW - 2 || x > cv.clientWidth + 1; h.classList.toggle("own", !!own || !!LN.drag); h.style.transform = `translateX(${cv.offsetLeft + Math.min(x, cv.clientWidth - 1)}px)`; $("b", h).textContent = lnSays(end || STEPS); h.style.setProperty("--c", hexOf(CH.find(c => String(c.index) === R.ch) || {}, p));
}
function wireLengths() {
  const bar = $("#roll-bar"), cv = $("#piano"), end = $("#roll-end"), ruler = $("#roll-ruler");
  bar.onpointerdown = (e) => {
    if (e.button) return; e.preventDefault(); const b = $("i", bar), r = bar.getBoundingClientRect(), t = b.getBoundingClientRect(), room = Math.max(1, r.width - t.width), grab = e.clientX >= t.left && e.clientX <= t.right ? e.clientX - t.left : t.width / 2, put = (ev) => rollTo((ev.clientX - r.left - grab) / room * lnEnd()); R.held = true; bar.classList.add("held"); put(e);
    const up = () => { R.held = false; bar.classList.remove("held"); removeEventListener("pointermove", put); for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); }; addEventListener("pointermove", put); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up);
  };
  bar.onkeydown = (e) => { const by = { ArrowLeft: -4, ArrowRight: 4, PageUp: -lnWide(), PageDown: lnWide() }[e.key], to = e.key === "Home" ? 0 : e.key === "End" ? lnEnd() : by ? R.x + by : null; if (to === null) return; e.preventDefault(); e.stopPropagation(); rollTo(to, true); };
  for (const x of [bar, ruler]) x.addEventListener("wheel", (e) => { if (e.ctrlKey) return; e.preventDefault(); rollTo(R.x + (Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY) / R.step); }, { passive: false });
  end.onpointerdown = (e) => {  // pull the end of the sound: on beats, with Alt on steps
    if (e.button || R.ch === null || !pat(sel)) return; e.preventDefault(); e.stopPropagation(); const left = cv.getBoundingClientRect().left + KEYW; let moved = false; R.held = true; end.classList.add("held");
    const mv = (ev) => { if (!moved && Math.abs(ev.clientX - e.clientX) < 4) return; moved = true; const g = ev.altKey ? 1 : 4, t = R.x + (ev.clientX - left) / R.step; LN.drag = Math.max(g, Math.min(LN_MOST * STEPS, Math.round(t / g) * g)); drawRoll(); };
    const up = () => { R.held = false; end.classList.remove("held"); removeEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); const to = LN.drag; LN.drag = 0; if (to) lnSound(R.ch, to); else if (!moved) requestAnimationFrame(() => lnMenu(e, R.ch)); drawRoll(); };
    addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up);
  };
}
/** The rack's other rounds show a changed step at once. */
function lnEcho(cells, p, k, i, size) { const own = lnOf(p, k); if (own) for (let j = i % own; j < cells.children.length; j += own) if (j !== i) showCell(cells.children[j], (p.rows[k] || [])[j], ((p.notes || {})[k] || [])[j], size); }
