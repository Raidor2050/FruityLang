"use strict";
// Copy notes from one sound in the channel rack to another: right-click a row, the two buttons at the
// top, or Ctrl+C, Ctrl+X and Ctrl+V. The piano roll copies the notes you picked, or all of them. They
// stay copied, so they can go to several sounds, to another pattern, or to another song.
//
// And the button on each row that opens the mixer track its sound goes through.

/** What was copied: `notes` as [start, length, pitch, velocity]; `steps` when they were plain steps, pitch 0 then being "as recorded". */
const NB = { notes: [], steps: false, from: "" };

const nbCount = (n) => `${n} ${n === 1 ? "note" : "notes"}`;
/** A channel's notes in a pattern, and whether they are plain steps. */
function nbRead(p, k) {
  const roll = (p.roll || {})[k], out = (roll || []).map(n => [...n]);
  (p.rows[k] || []).forEach((v, i) => { if (v) out.push([i, 1, ((p.notes || {})[k] || [])[i] || (roll ? 60 : 0), v]); });
  return { notes: out, steps: !roll };
}
/** How many bars a pattern of `bars` needs to hold notes that end at `end` 16ths: doubled, so what loops in it still does. */
function nbBars(bars, end, most = 64) { let n = bars; while (n * 16 < end - .01 && n * 2 <= most) n *= 2; return n; }
/** `there` with `more` laid over it; the same key at the same moment stays one note. */
function nbOver(there, more) {
  const same = (a, b) => Math.abs(a[0] - b[0]) < .002 && a[2] === b[2];
  return [...there, ...more.filter(n => !there.some(o => same(o, n))).map(n => [...n])];
}
/** Write `notes` as a channel's own in a pattern of `len` 16ths, as steps when they can be. */
function nbWrite(p, k, notes, steps, len) {
  for (const part of ["rows", "notes", "roll"]) { p[part] = p[part] || {}; delete p[part][k]; }
  const fit = notes.filter(n => n[0] < len).map(n => [n[0], Math.min(n[1], +(len - n[0]).toFixed(3)), n[2], n[3]]); if (!fit.length) return 0;
  if (steps && new Set(fit.map(n => n[0])).size === fit.length) {
    const row = Array(len).fill(0), keys = Array(len).fill(0); for (const n of fit) { row[n[0]] = n[3]; keys[n[0]] = n[2]; }
    p.rows[k] = row; if (keys.some(Boolean)) p.notes[k] = keys;
  } else p.roll[k] = fit.map(n => [n[0], n[1], n[2] || 60, n[3]]).sort((a, b) => a[0] - b[0] || a[2] - b[2]);
  return fit.length;
}
if (typeof module !== "undefined") module.exports = { nbRead, nbBars, nbOver, nbWrite };

const nbName = (k) => (CH.find(c => String(c.index) === String(k)) || {}).name || "this sound";
/** The channel that copy and paste mean: the piano roll's, the row under the mouse, else the lit one. */
function nbWho() {
  if (view === "roll") return R.ch; const over = $("#rows .row:hover"), k = over ? over.dataset.ch : String(playNow());
  return CH.some(c => String(c.index) === k) ? k : null;
}
function nbCopy(k = nbWho(), cut = false) {
  const p = pat(sel); if (!p || k === null) return toast("Pick a sound in the channel rack first");
  const all = nbRead(p, k), own = lnLen(p, k); all.notes = all.notes.filter(n => n[0] < own); const some = view === "roll" && k === R.ch ? all.notes.filter(n => [...R.sel].some(s => n[0] === s[0] && n[1] === s[1] && (n[2] || ROOT) === s[2] && n[3] === s[3])) : [], picked = some.length > 0;
  if (!all.notes.length) return toast(`${nbName(k)} has no notes in this pattern`);
  NB.notes = picked ? some : all.notes; NB.steps = all.steps; NB.from = p.id + "|" + k; nbMark();
  if (cut) { const left = all.notes.filter(n => !NB.notes.includes(n)); edit(() => { R.sel.clear(); nbWrite(p, k, left, all.steps, p.bars * STEPS); }); }
  nbGlow(k); toast(`${cut ? "Cut" : "Copied"} ${nbCount(NB.notes.length)} from ${nbName(k)}. Point at another sound and press Ctrl+V`);
}
/** Onto a channel: in place of its notes, or with them. */
function nbPaste(k = nbWho(), keep = view === "roll") {
  if (!NB.notes.length) return toast("Copy some notes first: point at a sound and press Ctrl+C"); const p = pat(sel); if (!p) return toast("Make a pattern first (N)"); if (k === null) return toast("Pick a sound in the channel rack first");
  const there = nbRead(p, k), old = p.bars; let add = NB.notes.map(n => [...n]);
  if (keep && add.every(n => there.notes.some(o => o[0] === n[0] && (o[2] || ROOT) === (n[2] || ROOT)))) {  // on top of themselves nobody would see them: right after, then
    const a = Math.min(...add.map(n => n[0])), b = Math.max(...add.map(n => n[0] + n[1])), by = Math.ceil((b - a) / 4) * 4; add = add.map(n => [n[0] + by, n[1], n[2], n[3]]);
  }
  const bars = nbBars(old, Math.max(...add.map(n => n[0] + Math.min(1, n[1])))); let put = 0;
  edit(() => {
    if (p.lens && add.some(n => n[0] >= lnLen(p, k))) delete p.lens[k]; if (bars !== old) lnBars(p, bars);
    const base = keep ? nbRead(p, k) : { notes: [], steps: true }, steps = NB.steps && base.steps, plain = (ns) => (steps ? ns : ns.map(n => [n[0], n[1], n[2] || ROOT, n[3]])), now = plain(base.notes), all = nbOver(now, plain(add));
    nbWrite(p, k, all, steps, bars * STEPS); put = add.filter(n => n[0] < bars * STEPS).length;
    if (view === "roll" && k === R.ch) { rollReady(p); const mine = plain(add).map(n => n[2] || ROOT); R.sel = new Set(p.roll[k].filter(n => add.some((o, i) => o[0] === n[0] && mine[i] === n[2]))); rollBorn([...R.sel]); }
  });
  nbGlow(k); toast(`${nbCount(put)} pasted to ${nbName(k)}` + (bars !== old ? `. The pattern is ${bars} bars now, to fit them` : there.notes.length && !keep ? ", in place of what was there. Ctrl+Z brings it back" : ""));
}
/** The right-click menu's lines for a channel. */
function nbMenu(k) {
  const p = pat(sel), has = p && nbRead(p, k).notes.length, out = []; if (has) out.push(["Copy notes", () => nbCopy(k)]); if (!NB.notes.length) return out;
  return [...out, [has ? "Paste, replacing its notes" : "Paste notes", () => nbPaste(k, false)], ...(has ? [["Paste, keeping its notes", () => nbPaste(k, true)]] : [])];
}
function nbGlow(k) { const r = $(`#rows .row[data-ch="${k}"] .cells`); if (r) spring(r, [{ filter: "brightness(2.4)", transform: "scaleY(.86)" }, { filter: "none", transform: "none" }], { ms: 520 }); }
function nbMark() {
  const c = P && CH.find(x => x.index === playNow()); $("#nb-copy").disabled = !c; $("#nb-paste").disabled = !c || !NB.notes.length;
  $("#nb-copy").title = `Copy the notes of ${c ? c.name : "the lit sound"} (Ctrl+C)`; $("#nb-paste").title = NB.notes.length ? `Put the ${nbCount(NB.notes.length)} you copied on ${c ? c.name : "the lit sound"} (Ctrl+V)` : "Copy some notes first";
}
/** Ctrl+C, Ctrl+X and Ctrl+V in the rack and the piano roll. */
function nbKey(e) {
  const k = e.key.toLowerCase(); if (!(e.ctrlKey || e.metaKey) || e.altKey || e.shiftKey || !"cxv".includes(k) || k.length !== 1 || (view !== "rack" && view !== "roll")) return false;
  if (k !== "v" && String(getSelection())) return false;  // words marked on the page: those are copied
  if (!e.repeat) k === "v" ? nbPaste() : nbCopy(undefined, k === "x"); return true;
}

// ── a sound's own mixer track ────────────────────────────────────────────
function mixButton(ch) {
  const n = +(ch.mixer || 0), b = btn("", "to-mix", () => openMixer(ch), n ? `Open its mixer track, ${n}` : "Open the mixer: it goes straight to the master");
  b.innerHTML = '<svg viewBox="0 0 16 16"><path d="M4 2.5v11M8 2.5v11M12 2.5v11"/><path class="cap" d="M2.6 10h2.8M6.6 5h2.8M10.6 8.5h2.8"/></svg>'; b.append(el("span", "", n || "M")); b.ariaLabel = `Open the mixer track of ${ch.name}`; return b;
}
/** The mixer, with this sound's track picked and in the middle. */
async function openMixer(ch) {
  const n = +(ch.mixer || 0); await save(); goView("mixer"); await loadMixer(); pickInsert(n); const s = $(`#strips .strip[data-insert="${n}"]`); if (!s) return toast(`${ch.name} goes to mixer track ${n}`);
  const box = $("#strips"); box.scrollTo({ left: s.offsetLeft - box.offsetLeft - (box.clientWidth - s.offsetWidth) / 2, behavior: still.matches ? "auto" : "smooth" });
  spring(s, [{ transform: "translateY(16px) scale(.95)", filter: "brightness(1.9)" }, { transform: "none", filter: "none" }], { ms: 700 }); toast(n ? `${ch.name} plays through this track` : `${ch.name} goes straight to the master`);
}
$("#nb-copy").onclick = () => nbCopy(String(playNow())); $("#nb-paste").onclick = () => nbPaste(String(playNow()), false);
