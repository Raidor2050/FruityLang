"use strict";
// Quantize: pulls picked notes in the piano roll onto the grid (their right-click menu, or Ctrl+Q).

const QUANT = [["1/4", 4], ["1/8", 2], ["1/16", 1], ["1/32", .5], ["1/8T", 4 / 3], ["1/16T", 2 / 3]];

/** `notes` with the ones at `picked` (indexes) on a grid of `q` 16ths: [notes, where each picked one went, how many changed].
 *  Starts move; with `ends`, lengths land on the grid too. Nothing leaves the pattern (`len` 16ths long). */
function qtNotes(notes, picked, q, len, ends = false) {
  const on = new Set(picked), near = (t) => Math.round(t / q), at = (i) => +(i * q).toFixed(3), out = notes.map(n => [...n]), gone = new Map(); let moved = 0;
  for (const i of on) {
    const n = out[i], [a, long] = n; let k = near(a); if (a < len) k = Math.min(k, Math.ceil(len / q - .01) - 1);
    const b = ends ? at(Math.max(k + 1, near(a + long))) : 0, start = at(k), size = ends ? +(b - start).toFixed(3) : long;
    if (Math.abs(start - a) < .002 && Math.abs(size - long) < .002) continue;
    n[0] = start; n[1] = size; moved++;
  }
  for (let i = 0; i < out.length; i++) for (let j = 0; j < out.length; j++) {
    const a = out[i], b = out[j]; if (i === j || a[2] !== b[2] || !on.has(i) && !on.has(j) || gone.has(i) || gone.has(j)) continue;
    if (Math.abs(a[0] - b[0]) < .002) { if (Math.abs(notes[i][0] - notes[j][0]) < .002) continue; const [keep, drop] = on.has(i) ? [i, j] : [j, i]; out[keep][1] = Math.max(a[1], b[1]); out[keep][3] = Math.max(a[3], b[3]); gone.set(drop, keep); } // two of one key land together: one note
    else if (a[0] < b[0] && a[0] + a[1] > b[0] + .002 && notes[i][0] + notes[i][1] <= notes[j][0] + .002) a[1] = +(b[0] - a[0]).toFixed(3); // it would now cut into the next one
  }
  const land = (i) => { while (gone.has(i)) i = gone.get(i); return out[i]; };
  return [out.filter((_, i) => !gone.has(i)), picked.map(land), moved];
}

const qtSame = (a, b) => a.every((v, i) => v === b[i]);
/** Quantize what's picked on the open channel, or all of it when nothing is. */
function qtGo(q, ends = localStorage.quantEnds === "1") {
  const p = pat(sel); if (!p || R.ch === null) return;
  const all = notesOf(p, R.ch), chosen = [...R.sel], some = all.map((n, i) => ((!chosen.length || chosen.some(c => qtSame(c, n))) && n[0] < lnLen(p, R.ch) ? i : -1)).filter(i => i >= 0), name = (QUANT.find(g => g[1] === q) || ["the"])[0];
  if (!some.length) return toast("No notes to quantize");
  const [notes, put, moved] = qtNotes(all, some, q, lnLen(p, R.ch), ends);
  if (!moved) return toast(`Already on the ${name} grid`);
  if (!still.matches) {  // each one slides to its place
    const t = performance.now(); some.forEach((i, k) => { const a = all[i], b = put[k]; if (a[0] !== b[0]) PAL.born.set(b.slice(0, 3).join(), { t, x: KEYW + (a[0] - R.x) * R.step, y: 0, slide: true }); });
    if (PAL.born.size && !PAL.raf) PAL.raf = requestAnimationFrame(rollSettle);
  }
  PAL.calm = true; edit(() => { rollReady(p); p.roll[R.ch] = notes; R.sel = new Set(chosen.length ? put : []); PAL.sel = new Set(R.sel); });
  toast(`${moved} ${moved === 1 ? "note" : "notes"} quantized to ${name}`);
}
/** Right-click on picked notes. */
function qtMenu(e, chords) {
  const box = el("div", "fill quant"), n = R.sel.size, go = (q) => { $("#menu").hidden = true; qtGo(q); };
  const row = (some) => { const r = el("div", "fill-row"); for (const [t, q] of some) r.append(btn(t, q === R.snap ? "on" : "", () => go(q))); return r; };
  const ends = btn("Ends too", localStorage.quantEnds === "1" ? "on" : "", () => { const on = localStorage.quantEnds !== "1"; localStorage.quantEnds = on ? "1" : "0"; ends.classList.toggle("on", on); ends.ariaPressed = on; });
  ends.title = "Lengths land on the grid as well, not only the starts"; ends.ariaPressed = localStorage.quantEnds === "1"; const last = row(QUANT.slice(4)); last.append(ends);
  box.append(el("small", "", `Quantize ${n} ${n === 1 ? "note" : "notes"}`), row(QUANT.slice(0, 4)), last);
  openMenu(e, [box, ["Copy", () => nbCopy(R.ch)], ["Cut", () => nbCopy(R.ch, true)], ["Chords", chords]]);
}
if (typeof module !== "undefined") module.exports = { qtNotes };
