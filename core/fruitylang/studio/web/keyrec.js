// I on a playlist track: play the sound that is lit in the channel rack, with the computer's keys, a
// MIDI keyboard or the mouse, straight onto that track.
//
// The Record page's own machinery keeps the time (record.js): a count-in, then the song from the
// start marker, or from the bar you were hearing. What you play grows on the track as you play it.
// Every take is a new pattern. It is on the playlist before anything is asked, so nothing gets
// lost; then you say which mixer track it goes to.
"use strict";

const KR = { on: false, lane: 0, was: null, raf: 0, el: null, said: "" };

/** A sound picked in the rack is the one the keys play, from now on. */
function rackPick(index) {
  const fresh = !typing; playWith(index); if (fresh) setTyping(true, true); markPlayed();
  if (fresh) { const c = CH.find(x => x.index === index); toast(`Your keys play ${c ? c.name : "it"} now. Hold Shift for shortcuts, or switch it off at the top left`); }
}
/** Where a take from the rack goes: the track that already has this sound, if it has room there, else an empty one. */
function rackLane() {
  const k = String(playNow()), at = krFrom(), has = (c) => { const p = pat(c.pattern); return p && ((p.roll[k] || []).length || (p.rows[k] || []).some(Boolean)); };
  if (KR.pick !== undefined && KR.pick < P.lanes.length) return KR.pick;
  for (const c of P.clips) if (has(c) && !P.clips.some(o => o.lane === c.lane && o.start < at + 1 && o.start + o.bars > at)) return c.lane; return nextLane();
}
const krFrom = () => (playing && mode === "song" ? bar : startBar);
const keyRecToggle = (li) => (KR.on ? (KR.lane === li ? keyRecDone() : keyRecCancel()) : keyRec(li));

async function keyRec(li) {
  if (KR.on || RC.phase !== "idle" || LS.on || HUM.on) return toast("Finish the recording first"); if (TRY.playing) stop(); const ch = chan();
  if (!ch) { goView("rack"); return toast("Add a sound to the channel rack first, then record it"); }
  if (!LY.list.length && !isSample(soundOf(ch))) return toast("FruityLang's sound engine is missing. Install FruityLang again");
  const here = krFrom(), now = playing && mode === "song"; startBar = here; const at = now ? here : humSpot(li); dismiss(); closePop(); TAP.k = null; if (!typing) setTyping(true, true);
  while (P.lanes.length <= li) edit(() => P.lanes.push({ name: `Track ${P.lanes.length + 1}` }));
  KR.was = { src: RC.src, lane: RC.lane, start: RC.start, end: RC.end, insert: RC.insert }; KR.on = true; KR.lane = li; Object.assign(RC, { src: "keys", lane: li, start: at, end: null, insert: null });
  krMark(); KR.raf = requestAnimationFrame(krFrame); await recStart(); if (KR.on && RC.phase === "idle") { krEnd(); toast("The recording couldn't start. Try again", true); }
}
/** The Record page gets its own choices back. */
function krEnd() { cancelAnimationFrame(KR.raf); KR.on = false; KR.el?.remove(); KR.el = null; Object.assign(RC, KR.was || {}); krMark(); }
function keyRecCancel() { if (!KR.on) return; if (RC.phase === "landing") return; letGo(); recCancel(); krEnd(); }
async function keyRecDone() {
  if (!KR.on || RC.phase === "landing") return; if (RC.phase !== "rec") return keyRecCancel();
  kbLetGo(); letGo(); const T = RC.T, zero = heardAt(), step = T.bar / STEPS, log = RC.log, li = KR.lane, start = RC.start; endRun(); RC.phase = "landing"; let made = null, bad = "";
  const by = {}; for (const c of new Set(log.map(e => e.ch))) { const ns = toNotes(log.filter(e => e.ch === c), zero, step, MOST * STEPS); if (ns.length) by[c] = ns; }
  const all = Object.values(by).flat(), size = Math.min(MOST, Math.max(1, Math.ceil(Math.max(0, ...all.map(n => n[0] + n[1])) / STEPS - .15)));  // the silence after your last note stays out
  for (const c of Object.keys(by)) by[c] = by[c].filter(n => n[0] < size * STEPS).map(n => [n[0], Math.min(n[1], size * STEPS - n[0]), n[2], n[3]]);
  try {
    if (!all.length) throw new Error("No notes were played, so nothing was kept"); const main = Object.keys(by).sort((a, b) => by[b].length - by[a].length)[0], { [main]: notes, ...more } = by;
    made = await api("POST", "/record/notes", { channel: +main, notes, more, lane: li, start, bars: size }, { quiet: true });
  } catch (e) { bad = e.message; }
  Object.assign(RC, { T: null, log: [], wave: [], tape: null, phase: "idle" }); krEnd(); if (!made) return toast(bad);
  await pullSong().catch(quietly); loadChannels(); sel = made.pattern; selClip = made.clip; startBar = start; renderAll();
  const clip = $(`#lanes .clip[data-id="${made.clip}"]`); if (clip) { clip.scrollIntoView({ block: "nearest", inline: "nearest" }); spring(clip, [{ transform: "scale(1.05, .6)", filter: "brightness(2.4)" }, { transform: "none", filter: "none" }], { ms: 700 }); }
  krAsk(made, all.length, li);
}

// ── which mixer track ────────────────────────────────────────────────────
function krAsk(made, n, wanted) {
  const p = pat(made.pattern), lane = P.lanes[made.lane]?.name || `Track ${made.lane + 1}`, now = made.insert || 0, moved = made.lane !== wanted ? ` ${P.lanes[wanted]?.name || "That track"} had a clip there, so it went on ${lane}.` : "";
  const hearIt = ["Hear it", () => { if (playing) stop(); paused = null; startBar = made.start; mode = "song"; renderNums(); play(); }], again = ["Again", () => { dismiss(); timeTravel(undo, redo); save().then(() => { startBar = made.start; keyRec(wanted); }); }], back = ["Undo", () => { dismiss(); timeTravel(undo, redo); }];
  const did = `${n} ${n === 1 ? "note is" : "notes are"} on ${lane}, in a new pattern called "${p ? p.name : made.name}".${moved}`; if (!P.rack.length) return say(did, [hearIt, again, back, ["Dismiss", dismiss]]);
  say(`${did}\nWhich mixer track should this recording go to?`, [[now ? `Keep ${mixName(now)}` : "Keep the master", dismiss], ["A new mixer track", () => krRoute(made, 0)], ["Choose one", (e) => krMixers(e.currentTarget, made, now)], hearIt, again, back]);
}
async function krMixers(from, made, now) {
  if (!MX.length) await loadMixer(0);
  const list = el("div", "kr-mix"); for (const m of MX) {
    if (!m.index) continue; const into = feeds(m.index), plain = /^Insert \d+$/.test(m.name) && !into.length; if (plain) continue;
    const b = btn("", m.index === now ? "on" : "", () => { closePop(); krRoute(made, m.index); }, into.join(", ") || m.name); b.style.setProperty("--c", insertHex(m.index)); b.append(el("i"), el("b", "", /^Insert \d+$/.test(m.name) && into.length ? into[0] : m.name), el("small", "", String(m.index))); list.append(b);
  }
  openPop(from, [el("h3", "", "Mixer track for this recording"), btn("A new mixer track", "btn", () => { closePop(); krRoute(made, 0); }), list], "kr-pop");
}
async function krRoute(made, insert) {
  try {
    await save(); const r = await api("POST", "/record/mixer", { clip: made.clip, insert }, { quiet: true }); await pullSong().catch(quietly); loadChannels(); loadMixer(); dismiss();
    toast(`This recording goes to ${mixName(r.insert)}${r.copied ? `. ${r.copied} plays elsewhere too, so the take got its own copy of the sound` : ""}`);
  } catch (e) { toast(e.message, true); }
}

// ── on the screen ────────────────────────────────────────────────────────
function krMark() {
  $$("#lanes > .lane .i").forEach((b, i) => { b.classList.toggle("on", KR.on && KR.lane === i); b.ariaPressed = KR.on && KR.lane === i; }); document.body.classList.toggle("keyrec", KR.on); krButton();
}
/** The rack's own button: what it records, and where to. */
function krButton() {
  const b = $("#rack-rec"); if (!b || !P) return; const c = CH.find(x => x.index === playNow()), li = KR.on ? KR.lane : c ? rackLane() : 0, where = P.lanes[li]?.name || `Track ${li + 1}`; b.hidden = !c; if (!c) return;
  const text = KR.on ? `Stop, ${KR.said}` : `Record ${c.name} onto ${where}`; if (b.lastChild.textContent !== text) b.lastChild.textContent = text; b.classList.toggle("on", KR.on); b.style.setProperty("--c", hexOf(c, null));
}
function krTracks(from) {
  const pick = (i) => { KR.pick = i; closePop(); krButton(); }, list = el("div", "kr-mix"); P.lanes.forEach((l, i) => { const b = btn("", i === rackLane() ? "on" : "", () => pick(i)); b.append(el("b", "", l.name), el("small", "", String(i + 1))); list.append(b); });
  openPop(from, [el("h3", "", "Record onto"), btn("The best free track", "btn", () => pick(undefined)), list], "kr-pop");
}
/** The take, growing on its track: a count first, then every note as it is played. */
function krFrame() {
  if (!KR.on) return; KR.raf = requestAnimationFrame(krFrame); const T = RC.T, body = $(`#lanes .lane-body[data-lane="${KR.lane}"]`), at = T ? posNow() : -9; let text = "get ready";
  if (T && RC.phase === "count") { if (at >= -.02) RC.phase = "rec"; else text = String(Math.min(RC.count * 4 || 4, Math.ceil(-at * 4))); }
  if (RC.phase === "rec") { const b = Math.max(0, at); text = `${Math.floor(b) + 1}.${Math.floor(b % 1 * 4) + 1}`; if (at >= MOST) return void keyRecDone(); }
  if (KR.said !== text) { KR.said = text; krButton(); }
  if (!body || !shows("playlist")) return; let box = KR.el; if (!box) { box = KR.el = el("div", "kr-take"); box.append(el("canvas"), el("b"), el("small")); } if (box.parentElement !== body) body.append(box);
  const ch = chan(), rec = RC.phase === "rec", wide = Math.max(.12, rec ? at : 0) * barPx; box.style.left = RC.start * barPx + "px"; box.style.width = wide + "px"; box.style.setProperty("--c", ch ? hexOf(ch, null) : "#ff6370"); box.classList.toggle("count", !rec);
  const [cv, big, small] = box.children, how = rec ? `Recording ${ch ? ch.name : ""}. Space keeps it, Esc throws it away` : `${ch ? ch.name : ""}: play after the count`; if (big.textContent !== (rec ? "" : text)) big.textContent = rec ? "" : text; if (small.textContent !== how) small.textContent = how;
  if (!rec) return; const w = Math.min(wide, 6000), h = body.clientHeight - 6, g = sizeCanvas(cv, w, h), zero = heardAt(), ns = RC.log.filter(e => (e.off ?? 1e9) > zero); if (!ns.length) return;
  const lo = Math.min(...ns.map(e => e.note)) - 2, hi = Math.max(...ns.map(e => e.note)) + 2; for (const e of ns) { const x = Math.max(0, (e.on - zero) / T.bar) * barPx, x2 = ((e.off ?? ctxNow()) - zero) / T.bar * barPx; g.fillStyle = e.off ? "#000c" : "#fff"; g.fillRect(x, 3 + (1 - (e.note - lo) / (hi - lo)) * (h - 9), Math.max(3, x2 - x - 1), 3); }
}

/** Space keeps the take, Esc throws it away, wherever you are. */
addEventListener("keydown", (e) => {
  if (!KR.on || e.code !== "Space" && e.code !== "Escape" || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName) && e.target.type !== "range" || e.target.isContentEditable) return;
  e.preventDefault(); e.stopImmediatePropagation(); if (e.repeat) return; if (e.code === "Space") keyRecDone(); else { keyRecCancel(); toast("Take thrown away"); }
}, true);
document.addEventListener("click", (e) => { if (KR.on && e.target.closest("#play, #stop")) { e.preventDefault(); e.stopImmediatePropagation(); keyRecDone(); } }, true);
new MutationObserver(() => { if (KR.on && ["record", "create", "space", "plugins"].includes(view)) keyRecDone(); }).observe(document.body, { attributes: true, attributeFilter: ["data-view"] });
{ const b = $("#rack-rec"); b.onclick = () => { b.blur(); if (KR.on) keyRecDone(); else keyRec(rackLane()); }; b.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); if (!KR.on) krTracks(b); }; }
