// Tap a channel's rhythm in with the spacebar: Tap picks the channel, the small button beside it
// the note. Instruments start on the song's root note.
"use strict";
const TAP = { k: null, at: null, notes: {} };
/** The song's root note, in the octave around C5. */
function tapRoot() { const s = scaleNow(); return s ? 60 + (s.root + 6) % 12 - 6 : ROOT; }
const tapNote = (ch) => TAP.notes[ch.index] ?? (isTune(ch) ? tapRoot() : ROOT);

/** The two buttons on a channel's row. */
function tapButtons(ch) {
  const k = String(ch.index), t = btn("Tap", "tap" + (TAP.k === k ? " on" : ""), () => tapPick(k), "Pick this channel, then tap the rhythm with the spacebar");
  const n = btn(noteName(tapNote(ch)), "tap-note" + (TAP.notes[ch.index] === undefined ? "" : " own"), () => openTapNote(ch, n), "The note Tap plays");
  t.ariaLabel = "Tap " + ch.name; t.ariaPressed = TAP.k === k; n.ariaLabel = "Tap note for " + ch.name; return [t, n];
}
function tapPick(k) {
  TAP.k = TAP.k === k ? null : k; TAP.at = null; document.activeElement?.blur?.();
  $$("#rows .tap").forEach(b => { const on = b.closest(".row").dataset.ch === TAP.k; b.classList.toggle("on", on); b.ariaPressed = on; });
  if (TAP.k !== null) toast("Tap the spacebar. The first tap is beat 1; Esc when you're done");
}
/** Which step a tap falls on: with the music when this pattern plays, else counted from the first tap. */
function tapStep(p, now = performance.now()) {
  const n = p.bars * STEPS, ms = 60000 / (P.tempo || 130) / 4;
  if (playing && R.now !== null) { TAP.at = null; return Math.floor(R.now + .5) % n; }
  if (TAP.at === null || now - TAP.at.last > Math.max(2000, n * ms)) TAP.at = { from: now, last: now };
  TAP.at.last = now; return Math.round((now - TAP.at.from) / ms) % n;
}
/** One tap of the spacebar. False when no channel is picked. */
function tapHit() {
  const ch = TAP.k !== null && shows("rack") && CH.find(c => String(c.index) === TAP.k), p = pat(sel); if (!ch || !p) return false;
  const k = TAP.k, i = tapStep(p), note = tapNote(ch); audition(ch, note); snapshot(); p.notes = p.notes || {}; p.roll = p.roll || {};
  if (p.roll[k]) { if (!p.roll[k].some(x => x[0] === i && x[2] === note)) p.roll[k].push([i, 1, note, 100]); queueSave(); renderRack(); }
  else {
    setStep(p, k, i, 100, isTune(ch) || TAP.notes[ch.index] !== undefined ? note : undefined); queueSave();
    const c = $(`.row[data-ch="${k}"] .cell[data-i="${i}"]`); if (c) { showCell(c, 100, (p.notes[k] || [])[i], c.clientWidth); hop(c, true); }
  }
  squash($(`.row[data-ch="${k}"] .tap`)); return true;
}
function openTapNote(ch, from) {
  const grid = el("div", "tap-keys"), acts = el("div", "key-acts"), show = () => { const now = tapNote(ch); from.textContent = noteName(now); from.classList.toggle("own", TAP.notes[ch.index] !== undefined); [...grid.children].forEach((b, i) => b.classList.toggle("on", i === now % 12)); };
  const set = (n) => { if (n === undefined) delete TAP.notes[ch.index]; else TAP.notes[ch.index] = Math.max(0, Math.min(127, n)); show(); audition(ch, tapNote(ch)); };
  NOTE.forEach((name, i) => grid.append(btn(name, inKey(i) ? "in" : "", () => set(tapNote(ch) - tapNote(ch) % 12 + i))));
  acts.append(btn("Octave down", "btn", () => set(tapNote(ch) - 12)), btn("Octave up", "btn", () => set(tapNote(ch) + 12)), btn(isTune(ch) ? "Song's root" : "As recorded", "btn", () => set(undefined)));
  openPop(from, [el("h3", "", `Tap note for ${ch.name}`), grid, acts], "tap-pop"); show();
}

// ── one more track, under the last one ───────────────────────────────────
function addTrackRow() {
  const row = el("div", "lane-add"), b = btn("", "", () => { edit(() => P.lanes.push({ name: `Track ${P.lanes.length + 1}`, mute: false })); const s = $("#stage"); s.scrollTo({ top: s.scrollHeight, behavior: "smooth" }); }, "Add an empty track");
  b.id = "add-track"; b.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 3v10M3 8h10"/></svg>'; b.append("Add track"); row.append(b); return row;
}
/** The song's key arrives a moment after its rows: the notes on the small buttons follow it. */
function tapLabels() { for (const ch of CH) { const b = $(`.row[data-ch="${ch.index}"] .tap-note`); if (b) b.textContent = noteName(tapNote(ch)); } }
