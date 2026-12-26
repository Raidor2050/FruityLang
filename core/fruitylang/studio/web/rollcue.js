// The green arrow and play line of the piano roll.
//
// The arrow stands in the ruler over the notes, the line under it. While the music plays they run
// along together; stopped, they stand where it starts next. Drag the arrow, or click the ruler, to
// go there. In PAT that is a place in the pattern; in SONG it is the place in the song where the
// pattern plays that step.
"use strict";
const RQ = { step: 0, pat: null, drag: null, song: null, mark: "", v: "" };  // song: { at, start }: where Play goes on in the song, as long as the orange arrow stays put
const rqLen = () => ((pat(sel) || {}).bars || 0) * STEPS;
const rqOff = (c, p) => (c.offset || 0) % p.bars;
/** Which step of the open pattern the song plays at bar `at`, or null. */
function rqStepAt(at, p = pat(sel)) {
  const c = p && P.clips.find(c => c.pattern === p.id && !c.mute && c.start <= at + 1e-6 && at < c.start + c.bars - 1e-6); return c ? ((at - c.start + rqOff(c, p)) % p.bars) * STEPS : null;
}
/** Where in the song that step is heard: in the clip that plays now, else the next one, else any. */
function rqSongAt(step, p = pat(sel)) {
  const now = playing ? bar + frac : cueAt(), b = step / STEPS, all = []; if (!p) return null;
  for (const c of P.clips) if (c.pattern === p.id && !c.mute) for (let at = c.start - rqOff(c, p) + b; at < c.start + c.bars - 1e-6; at += p.bars) if (at >= c.start - 1e-6) all.push([Math.max(0, at), c.start - 1e-6 <= now && now < c.start + c.bars - 1e-6 ? Math.abs(Math.floor((now - c.start + rqOff(c, p)) / p.bars) - Math.floor((at - c.start + rqOff(c, p)) / p.bars + 1e-6)) : at >= now ? 1e3 + at - now : 1e6 + at]);
  return all.length ? all.reduce((a, x) => (x[1] < a[1] ? x : a))[0] : null;
}
/** Where the arrow stands, in steps. */
function rqAt() {
  if (RQ.drag !== null) return RQ.drag; if (RQ.pat !== sel) { RQ.pat = sel; RQ.step = 0; }
  if (playing) { const at = patStep(); return at === null ? RQ.step : at; }
  const s = mode === "song" ? rqStepAt(cueAt()) : null; return Math.min(s === null ? RQ.step : s, Math.max(0, rqLen() - .01));
}
/** Go there: at once while it plays, else that is where Play starts. */
async function rqSeek(step) {
  const p = pat(sel); if (!p) return; step = Math.max(0, Math.min(rqLen() - .01, step)); RQ.pat = sel; RQ.step = step;
  if (mode === "pattern") { if (playing) { GLIDE.n = 0; const r = await api("POST", "/transport/seek", { bar: step / STEPS }, { quiet: true }).catch(() => ({})); if (!r.moved) play(); } return rqPlace(); }
  const at = rqSongAt(step, p); if (at === null) { rqPlace(); return; }
  if (playing) { GLIDE.n = 0; const r = await api("POST", "/transport/seek", { bar: at }, { quiet: true }).catch(() => ({})); if (!r.moved) { stop(); paused = { bar: Math.floor(at), frac: at % 1 }; play(); } }
  else { paused = Math.abs(at - startBar) > .001 ? { bar: Math.floor(at), frac: at % 1 } : null; renderNums(); movePlayhead(); }
  RQ.song = { at, start: startBar }; rqPlace();
}
/** Where the pattern starts when it plays by itself. */
function rqStart() { const b = RQ.pat === sel ? Math.min(RQ.step, Math.max(0, rqLen() - .01)) / STEPS : 0; return { start: Math.floor(b), into: b % 1 }; }
/** After a stop the song goes back to the green arrow's place, not to the orange one's. */
function rqStopped() {
  const s = RQ.song; if (!s) return; if (s.start !== startBar) { RQ.song = null; return; }
  if (mode === "song" && !paused && Math.abs(s.at - startBar) > .001) paused = { bar: Math.floor(s.at), frac: s.at % 1 };
}
/** The ruler's numbers, the arrow and the line, where they are now. */
function rqPlace() {
  if (!shows("roll")) return; const box = $("#roll-ruler"), cv = $("#piano"), cue = $("#roll-cue"), line = $("#roll-line"), p = pat(sel), on = !!p && R.ch !== null; if (!box || !cv.clientWidth) return;
  const wide = cv.clientWidth, off = cv.offsetLeft - box.offsetLeft, mark = [on, wide, off, R.x, R.step, p && p.bars, document.body.classList.contains("crt")].join(); if (mark !== RQ.mark) { RQ.mark = mark; rqRuler(on, wide, off); }
  const at = rqAt(), x = KEYW + (at - R.x) * R.step, seen = on && x >= KEYW - 1 && x <= wide, away = playing && RQ.drag === null && patStep() === null;
  cue.hidden = !seen; line.hidden = !seen || away; cue.classList.toggle("away", away); if (!seen) return;
  cue.style.transform = `translateX(${off + x}px)`; line.style.transform = `translate(${cv.offsetLeft + x}px, ${cv.offsetTop}px)`; const h = cv.clientHeight - VELH + "px"; if (line.style.height !== h) line.style.height = h;
  const v = `${Math.floor(at / STEPS) + 1}.${Math.floor(at % STEPS / 4) + 1}`; if (v !== RQ.v) { RQ.v = v; $("b", cue).textContent = v; cue.setAttribute("aria-valuetext", "Bar " + v); }
}
function rqRuler(on, wide, off) {
  const cv = $("#roll-ruler canvas"), w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return; const g = sizeCanvas(cv, w, h), len = rqLen(); g.clearRect(0, 0, w, h); if (!on) return;
  g.save(); g.beginPath(); g.rect(off + KEYW, 0, wide - KEYW, h); g.clip(); g.font = "12px Bahnschrift, 'Segoe UI'"; g.textBaseline = "middle";
  for (let t = Math.floor(R.x / 4) * 4; t <= len && (t - R.x) * R.step < wide; t += 4) {
    const x = off + KEYW + (t - R.x) * R.step, whole = t % STEPS === 0; if (whole ? 0 : R.step * 4 < 16) continue; g.fillStyle = whole ? "#4a453c" : "#2b2721"; g.fillRect(x, whole ? 6 : h - 7, 1, h);
    if (t < len && (whole || R.step * 4 > 44)) { g.fillStyle = whole ? "#d8d0c2" : "#7d766a"; g.fillText(whole ? t / STEPS + 1 : `${Math.floor(t / STEPS) + 1}.${t % STEPS / 4 + 1}`, x + 5, h / 2); }
  }
  g.restore();
}
function wireRollCue() {
  const box = $("#roll-ruler"), cue = $("#roll-cue"), cv = $("#piano");
  box.onpointerdown = (e) => {
    if (e.button || !pat(sel) || R.ch === null) return; const own = !!e.target.closest("#roll-cue"), left = () => cv.getBoundingClientRect().left + KEYW; if (!own && e.clientX < left()) return; e.preventDefault(); cue.focus({ preventScroll: true });
    const grab = own ? e.clientX - left() - (rqAt() - R.x) * R.step : 0; let x = e.clientX, free = e.altKey, held = true, moved = !own; R.held = true; R.turn = null; cue.classList.add("held"); document.body.classList.add("cueing");
    const put = () => { const t = R.x + (x - grab - left()) / R.step, u = free ? t : Math.round(t / R.snap) * R.snap; RQ.drag = Math.max(0, Math.min(rqLen() - (free ? .01 : R.snap), u)); rqPlace(); };
    const run = () => { if (!held) return; const r = cv.getBoundingClientRect(), by = x > r.right - 30 ? 1 : x < left() + 12 && R.x > 0 ? -1 : 0, end = Math.max(0, rqLen() - (r.width - KEYW) / R.step + 1); if (by && moved) { const to = Math.max(0, Math.min(end, R.x + by * 7 / R.step)); if (to !== R.x) { R.x = to; drawRoll(); put(); } } requestAnimationFrame(run); };
    const mv = (ev) => { x = ev.clientX; free = ev.altKey; if (!moved && Math.abs(x - e.clientX) < 3) return; moved = true; put(); };
    const up = () => { held = false; R.held = false; R.moved = performance.now(); removeEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); cue.classList.remove("held"); document.body.classList.remove("cueing"); const to = RQ.drag; RQ.drag = null; if (to !== null) { squash($("svg", cue)); rqSeek(to); } else rqPlace(); };
    addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up); if (!own) put(); run();
  };
  cue.onkeydown = (e) => { const by = { ArrowLeft: -R.snap, ArrowRight: R.snap }[e.key], to = e.key === "Home" ? 0 : by ? Math.max(0, Math.min(rqLen() - R.snap, Math.round((rqAt() + by) / R.snap) * R.snap)) : null; if (to === null) return; e.preventDefault(); e.stopPropagation(); rqSeek(to); };
}
