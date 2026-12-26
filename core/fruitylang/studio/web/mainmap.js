// The main playlist, from the Create tab.
//
// Say "main playlist" and what you say is about the song itself, not the loop: clips move, copy, go
// on the grid, sections change places (studio/mainsay.py has the words, studio/mainlist.py does it).
// A small map of the song opens over the line then, and shows the clips on their way to where they
// went. What you say without it stays with Create's own playlist, the strip under the map.
"use strict";

const MN = { last: [], ask: null, was: null, from: [], to: [], t0: 0, raf: 0, until: 0, cells: null, bars: 8, hot: new Set(), rows: [] };
const MN_ROW = 15, MN_SIDE = 104, MN_MS = 900, MN_ROWS = 9;
const mnPlaying = () => playing && mode === "song" && !CR.staged;
const mnSong = () => ({ clips: P.clips, automation: P.automation || [], outside: (P.outside || []).filter(o => o.sound) });

// ── what was said about it ───────────────────────────────────────────────
/** One command for the main playlist: do it, say it, and show it on the map. */
/** Where the song is, for "drop the drums for four bars": the next bar while it plays, or where the play line was put. */
const mnAt = () => (mode !== "song" ? undefined : playing ? Math.floor(bar) + 1 : paused ? Math.floor(paused.bar) : startBar || undefined);
async function mnDo(cmd, small) {
  const plan = cmd.plan || {};
  if (plan.ask) { MN.ask = { ...cmd, plan: { ...plan, ask: false } }; return crSay("On the main playlist?", small, [["Yes", () => mnYes(small)], ["No", () => { MN.ask = null; crSay("Then say it for the loop", "“Move” and “quantize” with bars are for the main playlist. Create's sections go by name: “move the drop before the verse”"); }]]); }
  if (plan.act === "instead") return mnInstead(small);
  if (plan.act === "?") return crSay("What should it do on the main playlist?", small, mnIdeas());
  if (plan.act === "stop") { if (playing) stop(); CR.staged = CR.playingMine = false; crFacts(); return crSay("Stopped", small); }
  let r; const before = mnShot();
  try { await save(); r = await api("POST", "/create/main", { plan, at: mnAt(), last: MN.last, selected: P.clips.filter(c => isPicked(c.id)).map(c => c.id) }, { quiet: true }); } catch (e) { return crFail(e, small); }
  if (plan.act === "play") { mnOpen(before, []); await mnPlay(r.bar); return crSay(r.said, small, [["Stop", () => crDo({ do: "stop" })], ["Show it", () => mnShow([], r.bar)]]); }
  if (plan.act === "show") return mnShow([], r.bar);
  if (!r.changed) { mnOpen(before, []); return crSay(r.said, small, mnIdeas()); }
  await crPulled(); if (r.clips.length) MN.last = r.clips; mnOpen(before, r.clips);
  crSay(`Main playlist · ${r.said}`, r.small || small, [...(mnPlaying() || !P.clips.length ? [] : [["Hear it", () => mnPlay(r.bar)]]), ["Show it", () => mnShow(r.clips, r.bar)], ["Undo", () => crDo({ do: "undo" })]]);
}
const mnIdeas = () => PM.on ? pmIdeas() : (P.clips.length ? ["Quantize the main playlist", "Move the drums to bar 9 on the main playlist", "Play the main playlist"] : ["Send this loop to the main playlist"]).map(t => [`“${t}”`, () => crTyped(t)]);
function mnYes(small = "") { const c = MN.ask; MN.ask = null; return c && crDo(c, small.replace(/^“|”$/g, "")); }
/** "On the main playlist", said after the loop was changed: there instead, and the loop as it was. */
async function mnInstead(small) {
  if (MN.ask) { const c = MN.ask; MN.ask = null; return mnDo(c, small); }
  const w = MN.was; MN.was = null; if (!w || !w.text) return crSay("What should it do on the main playlist?", small, mnIdeas());
  const said = `${w.text} on the main playlist`; let cmd; try { cmd = await api("POST", "/create/say", { text: said }, { quiet: true }); } catch (e) { return crFail(e, small); }
  if (cmd.do !== "main" || ["?", "instead"].includes((cmd.plan || {}).act)) return crSay("What should it do on the main playlist?", small, mnIdeas());
  let n = 3; while (undo.length > w.undo && n--) timeTravel(undo, redo); await save(); crParts(); crFacts(); return mnDo(cmd, `“${said}”`);
}
async function mnPlay(at) { if (crLooping() || CR.staged) stop(); CR.staged = CR.playingMine = false; mode = "song"; startBar = Math.floor(at || 0); paused = null; await play(); crFacts(); MN.until = performance.now() + 2500; mnRun(); pmRun(); }
function mnShow(ids, at) { mnClose(); goView("playlist"); if (ids[0]) selClip = ids[0]; renderPlaylist(); $("#stage").scrollTo({ left: Math.max(0, (at || 0) * barPx - 120) }); landClips(ids.slice(0, 40)); }

// ── the map ──────────────────────────────────────────────────────────────
/** Where every clip is now, by its id. */
function mnShot() {
  const out = new Map(), s = mnSong(), off = (P.lanes || []).some(l => l.solo), quiet = (i) => { const l = (P.lanes || [])[i] || {}; return l.mute || off && !l.solo; };
  for (const c of [...s.clips, ...s.automation, ...s.outside]) { const p = c.pattern && pat(c.pattern); out.set(c.id || `${c.name}@${c.start}`, { x: c.start, w: c.bars, y: c.lane, c: (p && p.color) || c.color || "#8d8577", on: c.mute || quiet(c.lane) ? .22 : 1, auto: !c.pattern && !!c.points }); }
  return out;
}
/** Open it, and let the clips go from where they were to where they are. */
function mnOpen(before, ids) {
  if (PM.on) return pmMove(before, ids);  // its own screen is open: it happens there
  let box = $("#cr-main"); if (!box) { box = el("section"); box.id = "cr-main"; box.setAttribute("aria-label", "The main playlist"); box.innerHTML = '<header><b>Main playlist</b><span></span></header><canvas></canvas>'; box.title = "Click to play from there, double-click to open it"; $("#cr-jam").before(box); mnTouch(box); }
  const after = mnShot(), fresh = !$("#create").classList.contains("mapped"), was = [...before.values()]; $("#create").classList.add("mapped"); MN.hot = new Set(ids);
  const from = new Map(); for (const [id, c] of after) { const b = before.get(id); if (b) from.set(id, b); else { const near = was.find(w => w.c === c.c && w.x <= c.x + .01 && w.x + w.w >= c.x + c.w - .01) || was.find(w => w.c === c.c); from.set(id, near ? { ...c, x: near.x, y: near.y, on: 0 } : { ...c, on: 0, y: c.y - .6 }); } }
  MN.cells = [...after].map(([id, to]) => ({ id, a: from.get(id), b: to })); for (const [id, b] of before) if (!after.has(id)) MN.cells.push({ id, a: b, b: { ...b, on: 0, y: b.y + .4 } });
  const rows = [...new Set(MN.cells.flatMap(c => [Math.floor(c.a.y + .7), Math.floor(c.b.y)]))].filter(y => y >= 0).sort((a, b) => a - b); MN.rows = rows.slice(0, MN_ROWS); MN.over = rows.length - MN.rows.length;
  MN.bars = Math.max(8, ...MN.cells.flatMap(c => [c.a.x + c.a.w, c.b.x + c.b.w])); $("span", box).textContent = P.clips.length ? `${songLen()} bars` : "Empty"; $("canvas", box).style.height = `${Math.max(1, MN.rows.length) * MN_ROW + 18}px`;
  if (fresh && !still.matches) spring(box, [{ opacity: 0, transform: "translateY(26px) scale(.97)" }, { opacity: 1, transform: "none" }], { ms: 560 }); MN.t0 = performance.now(); mnRun();
}
function mnClose() { $("#create").classList.remove("mapped"); cancelAnimationFrame(MN.raf); MN.raf = 0; const b = $("#cr-main"); if (b) b.remove(); }
function mnRun() { cancelAnimationFrame(MN.raf); const step = () => { MN.raf = 0; if (!CR.on || !$("#cr-main")) return; mnDraw(); if (performance.now() - MN.t0 < MN_MS + 700 || performance.now() < MN.until || mnPlaying()) MN.raf = requestAnimationFrame(step); }; MN.raf = requestAnimationFrame(step); }
const mnRowOf = (y) => { const i = Math.max(0, Math.floor(y)), at = MN.rows.indexOf(i), near = at < 0 ? MN.rows.findIndex(r => r > i) : at; return (near < 0 ? MN.rows.length : near) + (y - i); };
function mnDraw() {
  const cv = $("#cr-main canvas"); if (!cv || !MN.cells) return; const dpr = devicePixelRatio || 1, W = cv.clientWidth, H = cv.clientHeight; if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  const g = cv.getContext("2d"), ms = performance.now() - MN.t0, px = (W - MN_SIDE) / MN.bars, X = (b) => MN_SIDE + b * px, top = 16, t = still.matches ? 1 : Math.min(1, ms / MN_MS), e = 1 - Math.pow(1 - t, 4), glow = Math.max(0, 1 - Math.max(0, ms - MN_MS) / 700), mix = (a, b) => a + (b - a) * e;
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); g.font = "11px " + getComputedStyle(cv).fontFamily; g.textBaseline = "middle";
  const every = [1, 2, 4, 8, 16, 32, 64].find(n => n * px >= 34) || 128;
  for (let b = 0; b < MN.bars; b += every) { g.fillStyle = "#ffffff0d"; g.fillRect(Math.round(X(b)), top, 1, H - top); g.fillStyle = "#8d8577"; g.fillText(b + 1, X(b) + 3, 7); }
  MN.rows.forEach((y, i) => { const l = (P.lanes || [])[y] || {}; g.fillStyle = "#ffffff06"; if (i % 2) g.fillRect(0, top + i * MN_ROW, W, MN_ROW); g.fillStyle = l.mute ? "#5d564c" : "#b5ab9b"; g.save(); g.beginPath(); g.rect(0, 0, MN_SIDE - 8, H); g.clip(); g.fillText(l.name || `Track ${y + 1}`, 2, top + i * MN_ROW + MN_ROW / 2 + .5); g.restore(); });
  g.save(); g.beginPath(); g.rect(MN_SIDE, 0, W, H); g.clip();
  for (const { id, a, b } of [...MN.cells].sort((p, q) => MN.hot.has(p.id) - MN.hot.has(q.id))) {
    const x = X(mix(a.x, b.x)), w = Math.max(2, mix(a.w, b.w) * px - 1.5), y = top + (mnRowOf(a.y) + (mnRowOf(b.y) - mnRowOf(a.y)) * e) * MN_ROW + 1.5, on = mix(a.on, b.on), hot = MN.hot.has(id) ? glow : 0; if (on < .01) continue;
    g.globalAlpha = on * (b.auto ? .4 : .82 + hot * .18); g.fillStyle = b.c; g.shadowColor = b.c; g.shadowBlur = hot * 14; g.beginPath(); g.roundRect(x, y, w, MN_ROW - 3, 3); g.fill(); g.shadowBlur = 0;
    if (hot) { g.globalAlpha = hot; g.strokeStyle = "#fff"; g.lineWidth = 1; g.stroke(); }
  }
  g.globalAlpha = 1; if (mnPlaying()) { g.fillStyle = "#fff"; g.fillRect(X(bar + frac), top - 3, 1.5, H - top + 3); } g.restore();
}
function mnTouch(box) {
  const cv = $("canvas", box), at = (e) => { const r = cv.getBoundingClientRect(); return Math.max(0, Math.min(MN.bars - 1, Math.floor((e.clientX - r.left - MN_SIDE) / (r.width - MN_SIDE) * MN.bars))); }; let wait = 0;
  cv.onclick = (e) => { clearTimeout(wait); const b = at(e); wait = setTimeout(() => { if (P.clips.length) mnPlay(b); }, 230); }; cv.ondblclick = (e) => { clearTimeout(wait); mnShow([], at(e)); };
}
