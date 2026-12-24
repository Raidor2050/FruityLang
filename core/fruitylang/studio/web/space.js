// The 3D tab: the playlist as a place behind the glass.
//
// The song is a great wheel of light. Each track is a ring of it, stepped like the seats of a
// stadium; the clips are panels on the rings and their notes are blocks standing on the panels.
// The wheel turns as the song plays, so what sounds is always what is nearest to you, and it jumps
// out through the glass as it does. Along the wheel's top runs a skyline: how much energy each bar
// has, so a drop is a mountain you see coming. Behind it stands the website's orange, a sun made
// of blocks, in a light that moves with what the speakers play.
//
// The window is real glass: everything is drawn from where your eyes are (head.js), so you can
// look around things. It is still the playlist: clips are picked, dragged, muted and opened here.
// One instanced WebGL2 draw for all of it, with nothing fetched. When you look around (look.js) the
// wheel unrolls into one thing that stands still: a step for each track, and the line walks over it.
"use strict";

const SP = {
  on: false, built: false, gl: null, raf: 0, at: 0, t0: performance.now(), dirty: true, model: null, win: [0, 0], born: new Map(), known: null, waves: new Map(),
  now: 0, cam: 0, off: 0, offT: 0, ang: +localStorage.spZoom || .16, fold: 0, live: 0, hits: 0,
  mouse: { x: .5, y: .5 }, eye: { x: 0, y: 0, z: 3 }, hover: null, hot: 0, hold: null,
  w: new Float32Array(16), aim: new Float32Array(16), kick: 0, rings: [], heard: 0, sock: null, step: -1, tintA: [1, .54, .24], tintB: [.3, .6, 1],
  dpr: 0, slow: 0, frames: 0, was: 0, stirred: 0, hinted: localStorage.spHint === "1",
};
const SP_D = 3, SP_UP = .42, SP_R = 3.7, SP_Z = -.36, SP_LOW = -.97, SP_TALL = 1.4, SP_DEEP = 1.5, SP_IPD = .3, SP_F = 14, SP_MOST = 40000, SP_EDGE = 1.6;
const SP_ROOM = 9, SP_BAY = .85;  // how many frames the room has, and how far apart they are
const SP_HOST = { what: "the song", say: (...a) => spSay(...a), alive: () => SP.on };
const spO = (n) => { const dz = Math.min(.34, 2 / n), dy = Math.min(.1, .8 / n); return { dz, dy, h: Math.min(.36, dy + dz * .75), front: dz * n / 2 - .1, low: -.42 }; };  // the steps it stands on
const spRgb = (h) => { const n = parseInt((/^#[0-9a-f]{6}$/i.test(h || "") ? h : "#ff8a3d").slice(1), 16); return [(n >> 16 & 255) / 255, (n >> 8 & 255) / 255, (n & 255) / 255]; };
const spRnd = (i, k = 0) => { const x = Math.sin(i * 127.1 + k * 311.7 + 1.7) * 43758.5453; return x - Math.floor(x); };

// ── the page ─────────────────────────────────────────────────────────────
function spBuild() {
  if (SP.built) return; SP.built = true; const box = $("#space");
  box.innerHTML = `<canvas id="sp-view" tabindex="0" aria-label="The playlist in 3D. Arrows move along the song, Space plays"></canvas><canvas id="sp-names" aria-hidden="true"></canvas>
    <div id="sp-top"><b id="sp-title"></b><span id="sp-facts"></span></div><div id="sp-say" aria-live="polite"><small></small><b></b><div class="sp-acts"></div></div>`;
  box.append(headUi(SP_HOST)); $("#sp-top").prepend(sdSwitch(), lkButton()); const cv = $("#sp-view"); sdHands(cv);
  cv.addEventListener("pointermove", (e) => { const r = cv.getBoundingClientRect(); if (e.pointerType !== "touch") SP.mouse = { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height }; SP.stirred = performance.now(); if (SD.on) sdMove(e); else if (!SP.hold && !LK.held) spHover(e); });
  cv.onpointerleave = () => { SP.mouse = { x: .5, y: .5 }; if (!SP.hold) { SP.hover = null; cv.style.cursor = ""; } };
  cv.addEventListener("pointerdown", (e) => { SP.last = e; SP.stirred = performance.now(); SD.on ? sdDown(e) : spDown(e); });
  cv.ondblclick = (e) => { if (SD.on) return sdTwice(e); const at = spPick(e), c = at && at.clip; if (c && c.pattern) return openPattern(c.pattern); if (LK.on && !at) return lkStraight(); if (at && mode === "song" && sel) { const g = gridOf(e); placeClip(sel, at.lane, Math.max(0, Math.floor(at.bar / g + 1e-6) * g)); } };
  rightClick(cv, () => { if (SD.on) return sdMenu(SP.last); const c = SP.press; if (c && c.id) edit(() => (c.mute = !c.mute)); }, (e) => (SD.on ? sdMenu(e) : spMenu(e)));
  cv.addEventListener("wheel", (e) => {
    e.preventDefault(); SP.stirred = performance.now(); if (SD.on) return sdWheel(e); if (LK.on) { if (e.ctrlKey) SP.wide = Math.max(1, Math.min(32, (SP.wide || 1) * (e.deltaY < 0 ? 1.25 : .8))); else LK.far = Math.max(.3, Math.min(2.2, LK.far * (e.deltaY < 0 ? .9 : 1.11))); return; } if (e.ctrlKey) { SP.ang = Math.max(.03, Math.min(.42, SP.ang * (e.deltaY < 0 ? 1.12 : .89))); localStorage.spZoom = SP.ang; SP.dirty = true; return; }
    spTravel((Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY) / 100 * .16 / SP.ang);
  }, { passive: false });
  cv.addEventListener("webglcontextlost", (e) => { e.preventDefault(); SP.gl = null; }); cv.addEventListener("webglcontextrestored", () => { SP.vao = null; });
}
function enterSpace() {
  spBuild(); SP.on = true; SP.dirty = true; SP.fold = still.matches ? 1 : 0; SP.at = 0; SP.known = null; SP.off = 0; SP.cam = SP.now = spNow(); LK.mix = LK.on ? 1 : 0; spFacts(); headMark(); sdMark();
  if (!SP.gl && !spStart()) return spSay("This computer's graphics can't show the 3D playlist", "It needs WebGL 2", [["Back to the playlist", () => goView("playlist")]], true);
  if (!SP.raf) SP.raf = requestAnimationFrame(spFrame); if (SD.want && !SD.on) return sdEnter(); spListen(true);
  if (mode === "song" && !P.clips.length && !P.automation.length) spSay("Nothing on the playlist yet", "", [["Make a loop by talking", () => goView("create")], ["Pick a genre", () => showBrowser("genres")]]);
  else if (!SP.hinted) spSay("Scroll to travel, drag a clip to move it", "Double-click opens one. The 3D button follows your head"); else spSay("");
}
function leaveSpace() { SP.on = false; sdLeave(); SP.hover = SP.hold = null; if (CRH.on && CRH.host === SP_HOST) crHead(false); spListen(false); }
function spFacts() {
  if (!SP.built || !P) return; $("#sp-title").textContent = mode === "song" ? P.name : (pat(sel) || {}).name || "Pattern";
  const n = mode === "song" ? P.clips.length : 0; $("#sp-facts").textContent = [P.key || "", `${Math.round(+$("#bpm").value || P.tempo || 120)} BPM`, mode === "song" ? `${songLen()} bars` : "The pattern, round and round", n ? `${n} ${n === 1 ? "clip" : "clips"}` : ""].filter(Boolean).join("  ·  ");
}
let spSayT;
function spSay(big, small = "", acts = [], bad = false) {
  const s = $("#sp-say"); if (!s) return; $("small", s).textContent = small; $("b", s).textContent = big; s.classList.toggle("bad", bad); $(".sp-acts", s).replaceChildren(...acts.map(([t, fn]) => btn(t, "text", () => { spSay(""); fn(); })));
  s.classList.toggle("show", !!big); clearTimeout(spSayT); if (big && !acts.length) spSayT = setTimeout(() => s.classList.remove("show"), 5200); if (big && !still.matches) spring($("b", s), [{ opacity: 0, transform: "translateY(8px) scale(.96)" }, { opacity: 1, transform: "none" }], { ms: 480 });
}

// ── where the song is ────────────────────────────────────────────────────
const spNow = () => (playing ? bar + frac : mode !== "song" ? 0 : paused ? paused.bar + paused.frac : startBar);
/** Look somewhere else along the song. While it plays the view comes back by itself. */
function spTravel(by) {
  const end = mode === "song" ? songLen() + 2 : 1e6; SP.off = Math.max(-SP.now, Math.min(end - SP.now, SP.off + by)); SP.offT = SP.stirred = performance.now(); if (!SP.hinted) { SP.hinted = true; localStorage.spHint = "1"; $("#sp-say").classList.remove("show"); }
}
function spMove(ms, dt) {
  const to = spNow(), round = mode !== "song" && pat(sel) ? pat(sel).bars : 0, len = barLen();
  if (playing) { SP.now += dt / len; let e = to - SP.now; if (round) e -= round * Math.round(e / round); if (Math.abs(e) > .6) SP.now += e; else SP.now += e * Math.min(1, dt * 7); }
  else { const e = to - SP.now; SP.now = Math.abs(e) < .002 ? to : SP.now + e * Math.min(1, dt * 9); }
  if (LK.on) return spStand(round, dt); SP.oa = 0; if (playing && ms - SP.offT > 2600 && !SP.hold) SP.off *= Math.exp(-dt * 3.2);
  const aim = SP.now + SP.off, gap = aim - SP.cam; SP.cam = Math.abs(gap) > 60 ? aim : playing && !SP.off && Math.abs(gap) < .1 ? aim : SP.cam + gap * Math.min(1, dt * 10);
}

/** Standing still: the whole song fits. Stretched, it shows a part, and turns its page like a book. */
function spStand(round, dt) {
  const all = round || Math.max(4, songLen()), half = SP.half = all / 2 / (SP.wide || 1), ang = SP_EDGE / SP_R / half, page = half * 2, at = round ? ((SP.now % round) + round) % round : SP.now, base = round ? SP.now - at : 0, aim = base + Math.max(half, Math.min(Math.max(half, all - half), Math.floor((at + 1e-4) / page) * page + half + SP.off));
  SP.oa = SP.oa ? SP.oa + (ang - SP.oa) * Math.min(1, dt * 7) : ang; const gap = aim - SP.cam; SP.cam = round || Math.abs(gap) < .001 ? aim : SP.cam + gap * Math.min(1, dt * 7);
}
const spAng = () => (LK.on && SP.oa ? SP.oa : SP.ang);

// ── the song as blocks ───────────────────────────────────────────────────
/** What stands on the wheel: the playlist, or, while the pattern plays, each of its channels. */
function spScene() {
  if (mode !== "song" && pat(sel)) {
    const p = pat(sel), keys = [...new Set([...Object.keys(p.rows || {}), ...Object.keys(p.roll || {})])].filter(k => notesOf(p, k).length).sort((a, b) => a - b), from = Math.floor(SP.win[0] / p.bars) * p.bars, span = Math.ceil((SP.win[1] - from) / p.bars) * p.bars;
    const lanes = (keys.length ? keys : ["0"]).map(k => ({ name: (P.rack[k] || CH.find(c => String(c.index) === k) || {}).name || p.name, color: (P.rack[k] || {}).color || (CH[k] && hexOf(CH[k], p)) }));
    return { lanes, clips: keys.map((k, i) => ({ pattern: p.id, lane: i, start: Math.max(0, from), bars: span + Math.min(0, from), only: k, color: lanes[i].color && bright(lanes[i].color) ? lanes[i].color : COLORS[i % COLORS.length], quiet: true })) };
  }
  const used = Math.max(-1, ...[...P.clips, ...P.automation, ...(P.outside || [])].map(c => c.lane)); return { lanes: P.lanes.length ? P.lanes.slice(0, Math.max(4, used + 2)) : [{ name: "" }], clips: P.clips, autos: P.automation, outside: P.outside || [] };
}
function spMake() {
  const reach = Math.min(200, 2 / spAng()) + 10; SP.win = [SP.cam - reach, SP.cam + reach]; const [lo, hi] = SP.win, sc = SP.model = spScene(), out = [], T = spT(), fresh = SP.known, ids = new Set(); SP.notes = [];
  const put = (b, len, lane, kind, y, h, o, v, col, flag = 0, born = -99, band = 0) => { if (out.length < SP_MOST * SP_F) out.push(b, len, lane, kind, y, h, o, v, col[0], col[1], col[2], flag, born, band); };
  const panel = (c, col, flag, born) => {  // glass, in pieces a bar long so it bends, with a bright top edge
    const end = c.start + c.bars; for (let b = Math.max(c.start, Math.floor(lo)); b < Math.min(end, hi);) { const to = Math.min(end, Math.floor(b + 1.0001)), first = b === c.start ? .018 : 0, last = to >= end ? .018 : 0; put(b + first, to - b - first - last, c.lane, 1, .47, .84, 0, 0, col, flag, born); put(b + first, to - b - first - last, c.lane, 1, .9, .035, .012, 1, col, flag, born); b = to; }
  };
  const bornOf = (c) => { const id = c.id; if (!id) return -99; ids.add(id); if (fresh && !fresh.has(id) && !SP.born.has(id)) SP.born.set(id, T + Math.min(.6, SP.born.size * .02)); return SP.born.get(id) ?? -99; };
  for (const c of sc.clips) {
    const born = bornOf(c); if (c.start > hi || c.start + c.bars < lo) continue; const p = pat(c.pattern); if (!p) continue;
    const col = spRgb(c.color || p.color), off = c.mute || (!c.only && laneOff(c.lane)), flag = off ? -1 : c.id && isPicked(c.id) ? 1 : 0, len = p.bars * STEPS, skip = (c.offset || 0) * STEPS, n = c.bars * STEPS; panel(c, col, flag, born);
    if (spWave(p, c, col, flag, born, put, lo, hi)) continue;
    const keys = c.only ? [c.only] : [...new Set([...Object.keys(p.rows || {}), ...Object.keys(p.roll || {})])], drums = keys.filter(k => (p.rows || {})[k] && !(p.notes || {})[k] && !(p.roll || {})[k]), all = keys.flatMap(k => notesOf(p, k).map(x => [x[0], x[1], x[2], x[3], drums.indexOf(k), +k])), tune = all.filter(x => x[4] < 0), down = Math.min(...tune.map(x => x[2])), up = Math.max(...tune.map(x => x[2]));
    const from = Math.max(0, Math.floor(((lo - c.start) * STEPS + skip) / len)), more = drums.length;
    for (let t0 = from * len - skip; t0 < Math.min(n, (hi - c.start) * STEPS); t0 += len) for (const [st, ln, note, v, d, ch] of all) {
      const s = t0 + st; if (s < 0 || s >= n) continue; const L = Math.min(ln, n - s), vel = v / 127, b = c.start + s / STEPS;
      const y = d >= 0 ? .82 - (d + .5) * .72 / Math.max(1, more) : up > down ? .16 + (note - down) / (up - down) * .6 : .47, h = d >= 0 ? Math.min(.36, .62 / more) * (.6 + .4 * vel) : Math.max(.09, Math.min(.24, .8 / (up - down + 1)));
      put(b, Math.max(.35, d >= 0 ? .8 : L * .92) / STEPS, c.lane, 0, y, h, .012, vel, col, flag, born, ch % 16); if (!off) SP.notes.push([b, note, vel, d >= 0 ? (P.rack[ch] || {}).name || "" : "", c.lane]);
    }
  }
  for (const a of sc.autos || []) {
    const born = bornOf(a); if (a.start > hi || a.start + a.bars < lo) continue; const col = spRgb("#b0a899"), flag = laneOff(a.lane) || a.mute ? -1 : isPicked(a.id) ? 1 : 0, pts = a.points || []; panel(a, col, flag, born); if (!pts.length) continue;
    for (let b = Math.max(a.start, lo); b < Math.min(a.start + a.bars, hi); b += .125) { const x = b - a.start; let i = pts.findIndex(q => q[0] > x); if (i < 0) i = pts.length; const p0 = pts[Math.max(0, i - 1)], p1 = pts[Math.min(pts.length - 1, i)], k = p1[0] > p0[0] ? Math.max(0, Math.min(1, (x - p0[0]) / (p1[0] - p0[0]))) : 0, v = Math.max(0, Math.min(1, p0[1] + (p1[1] - p0[1]) * k)); put(b, .11, a.lane, 0, .12 + v * .7, .06, .012, .6, [1, .95, .85], flag, born); }
  }
  for (const o of sc.outside || []) if (o.start < hi && o.start + o.bars > lo) panel(o, spRgb(o.color || "#b0a899"), o.mute ? -1 : 0, -99);
  if (mode === "song") {  // the skyline: how full each bar is
    const e = AN.energy || [], last = Math.min(hi, e.length); for (let b = Math.max(0, Math.floor(lo)); b < last; b++) for (let q = 0; q < 6; q++) { const x = q / 6, a = e[b] || 0, z = e[b + 1] ?? a, k = x < .7 ? a : a + (z - a) * (x - .7) / .3, v = k * (.72 + .28 * spRnd(b * 6 + q)); put(b + x + .012, 1 / 6 - .024, -1.6, 2, 0, .03 + v * v * .6, 0, v, spHeat(v), 0, -99, Math.floor(spRnd(b * 6 + q, 3) * 6)); }
    if (startBar || !playing) for (let i = 0; i < sc.lanes.length; i++) put(startBar, 0, i, 3, .5, 1, 0, 0, [1, .54, .24], 2);
  }
  for (let i = 0; i < sc.lanes.length; i++) put(0, 0, i, 3, .5, 1, 0, 1, [.98, .96, .92], 0);  // now
  const every = spAng() < .05 ? 4 : 1; for (let b = Math.max(0, Math.ceil(lo / every) * every); b < hi; b += every) put(b, .02, sc.lanes.length - 1, 1, -.1, b % 4 ? .07 : .15, 0, 1, b % 4 ? [.3, .28, .25] : [.75, .68, .6]);
  SP.known = ids; for (const id of SP.born.keys()) if (!ids.has(id)) SP.born.delete(id); SP.notes.sort((a, b) => a[0] - b[0]); SP.dirty = false; return new Float32Array(out);
}
/** Quiet bars are violet, loud ones hot. */
const spHeat = (v) => { const a = [.3, .24, .72], b = [.95, .3, .5], c = [1, .74, .3], k = v < .5 ? v * 2 : v * 2 - 1, [p, q] = v < .5 ? [a, b] : [b, c]; return p.map((x, i) => x + (q[i] - x) * k); };
/** A recording: its loudness, standing up from the middle of the panel. */
function spWave(p, c, col, flag, born, put, lo, hi) {
  const ks = Object.keys(p.rows || {}), ins = ks.length === 1 && P.rack[+ks[0]]; if (!ins || !isTake(ins.sound) || Object.keys(p.roll || {}).length) return false;
  const s = SP.waves.get(ins.sound); if (s === undefined) { SP.waves.set(ins.sound, null); if (!waves.has(ins.sound)) waves.set(ins.sound, readWave(ins.sound).catch(() => ({ out: new Float32Array(1), top: 1, secs: 1 }))); waves.get(ins.sound).then(w => { SP.waves.set(ins.sound, w); SP.dirty = true; }); }
  if (s) for (let b = Math.max(c.start, Math.floor(lo)); b < Math.min(c.start + c.bars, hi); b += 1 / 32) { const t = (b - c.start + (c.offset || 0)) * barLen(); if (t >= s.secs) break; const v = Math.sqrt(s.out[Math.floor(t / s.secs * s.out.length)] / s.top); put(b, 1 / 44, c.lane, 0, .46, .05 + v * .7, .012, .3 + v * .6, col, flag, born, 5); }
  return true;
}
/** What never changes: the orange, the ground and the dust. */
function spStill() {
  const out = [], mix3 = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t), put = (x, y, z, kind, size, seed, a, b, col, band = 0) => out.push(x, y, z, kind, size, seed, a, b, ...col, 0, -99, band);
  const n = 2300, leaf = 110; for (let i = 0; i < n; i++) { const y = 1 - (i + .5) / n * 2, r = Math.sqrt(1 - y * y), a = i * 2.399963, x = Math.cos(a) * r, z = Math.sin(a) * r, seg = Math.abs(Math.sin(Math.atan2(z, x) * 5)); put(x, y, z, 4, .031 + spRnd(i) * .022, spRnd(i, 3), 0, 0, mix3([.88, .34, .06], [1, .69, .4], seg * .55 + spRnd(i, 2) * .45), i % 10); }
  for (let i = 0; i < leaf; i++) { const t = i / leaf, a = spRnd(i) * 2 - 1, w = Math.sin(t * Math.PI) * .17; put(t * .62, 1 + Math.sin(t * 2.4) * .2, a * w, 4, .022, 0, 0, 0, mix3([.3, .6, .13], [.72, 1, .38], spRnd(i, 1)), 12); }
  for (let r = 0; r < 20; r++) for (let k = 0; k < 104; k++) put(r, k / 104 * Math.PI * 2 + (r % 2) * .03, 0, 5, 0, spRnd(r * 104 + k), 0, 0, mix3([.62, .3, .12], [.34, .3, .62], Math.min(1, r / 14)), Math.floor(Math.abs(k / 52 - 1) * 15.9));
  for (let i = 0; i < 520; i++) put(spRnd(i, 1), spRnd(i, 2), spRnd(i, 3), 6, .0022 + spRnd(i, 4) ** 4 * .006, spRnd(i, 5), 0, 0, mix3([1, .7, .45], [.6, .8, 1], spRnd(i, 6)), 10 + i % 6);
  // the room behind the glass: frames that get smaller, and rails that run to the back. They start
  // exactly at the edge of the picture, so wherever your eyes go, it stays a window into a room
  for (let i = 0; i < SP_ROOM; i++) { const z = -i * SP_BAY, c = mix3([.62, .4, .24], [.3, .32, .7], i / SP_ROOM); for (const [x, y, axis] of [[0, 1, 0], [0, -1, 0], [1, 0, 1], [-1, 0, 1]]) put(x, y, z, 7, i ? .0035 : .006, 0, axis, i / SP_ROOM, c, i); }
  for (const [x, y] of [[-1, 1], [1, 1], [-1, -1], [1, -1], [-.5, 1], [0, 1], [.5, 1], [-1, .5], [-1, 0], [-1, -.5], [1, .5], [1, 0], [1, -.5]]) for (let i = 0; i < SP_ROOM - 1; i++) put(x, y, -(i + .5) * SP_BAY, 7, .0028, 0, 2, i / SP_ROOM, mix3([.55, .34, .2], [.28, .3, .66], i / SP_ROOM), i);
  for (let i = -1; i < 40; i++) put(i, 0, 0, 8, 0, 0, 0, 0, i < 0 ? [.075, .068, .062] : [.1, .092, .084]);  // the steps, for looking around
  return new Float32Array(out);
}

// ── drawing ──────────────────────────────────────────────────────────────
const SP_VS = `#version 300 es
precision highp float;
layout(location=0) in vec3 c; layout(location=1) in vec3 n; layout(location=2) in vec4 a; layout(location=3) in vec4 b; layout(location=4) in vec4 k; layout(location=5) in vec2 e;
uniform float T, now, cam, ang, N, fold, play, asp, kick, calm; uniform vec3 eye; uniform vec4 geo, hov; uniform vec2 deep; uniform float W[16]; uniform float ring[4]; uniform vec4 step_, part; ${LK_GLSL}
out vec3 col, nn; out float glow;
vec3 wheel(float bar, float lane, float y, float o){  // geo: radius, front, lowest, how tall; deep: step back a lane, unused
  float up = N - 1. - lane, s = (bar - cam) * ang, th = clamp(s, -3., 3.), r = geo.x - up * deep.x + o, dy = geo.w / N;
  vec3 round_ = vec3(r * sin(th), geo.z + (up + y) * dy, r * cos(th) - geo.x + geo.y), flat_ = vec3(s * geo.x, mix(.86, -.86, (lane + 1. - y) / N), o - .02);
  float q = min(up, N); vec3 still_ = vec3(s * geo.x, part.x + q * step_.y + .012 + y * step_.z, part.y - (q + .72) * step_.x + min(o, .06) + max(o - .06, 0.) * .5);  // look around: a step for each track
  return mix(mix(flat_, round_, fold), still_, look);
}
vec3 turn(vec3 v, float th){ float q = cos(th), w = sin(th); return vec3(v.x * q + v.z * w, v.y, v.z * q - v.x * w); }
void main(){
  vec3 p; col = k.rgb; glow = 0.; nn = n; float dim = 1.; int band = int(e.y);
  if (a.w < 3.5) {
    float bar = a.x, at_ = bar, y = b.x, h = b.y, o = b.z, th;
    if (a.w > 2.5) { bar = b.w > .5 ? (part.w > 0. ? cam - part.z + mod(now - cam + part.z, part.w) : now) : a.x; at_ = bar; float u = bar + c.x * .0032 / ang; p = wheel(u, a.z, .5 + c.y * .5, .02 + c.z * .006); glow = b.w > .5 ? .55 + kick * .5 : .7; dim = b.w > .5 ? 1. : .9; th = (bar - cam) * ang; }
    else if (a.w > 1.5) {  // the skyline
      float u = bar + a.y * (c.x * .5 + .5), near = exp(-pow((bar - now) * 1.6, 2.)) * play, tall = h * (1. + near * (.25 + W[band] * .5)); th = (bar - cam) * ang; p = wheel(u, a.z, 0., c.z * .05); p.y += (c.y * .5 + .5) * tall; float up_ = c.y * .5 + .5; col *= .1 + up_ * up_ * (.55 + .5 * b.w); glow = near * .7 * up_ + up_ * up_ * .16;
    } else {
      float u = bar + a.y * (c.x * .5 + .5), d = now - bar, live = play * step(0., k.a), v = b.w; th = (bar - cam) * ang; float on = 0.;
      float hovered = hov.w * step(hov.x - .001, bar) * step(bar, hov.y - .001) * (1. - step(.4, abs(a.z - hov.z)));
      if (a.w < .5) {  // a note: it comes out through the glass while it sounds
        on = live * step(-.004, d) * (d < a.y ? 1. - .4 * d / max(a.y, .001) : .6 * exp(-(d - a.y) * 13.)) * (.45 + .55 * v); float soon = live * smoothstep(-.5, 0., d) * step(d, 0.) * .25;
        o += on * .6 * calm + c.z * (.03 + on * .02) + .035; h *= 1. + on * .5; col = mix(col * (.62 + .55 * v + soon) * (d > 0. && play > .5 ? .8 : 1.), vec3(1., .97, .92), on * .5); glow = .06 + on * 1.25 + soon * .4;
      } else {  // the panel it stands on, or its bright edge
        on = live * step(0., d) * step(d, a.y); o += c.z * .008; col *= v > .5 ? .95 + on * .5 : .2 + on * .16; glow = v > .5 ? .22 + on * .5 : .02 + on * .05;
      }
      if (k.a < -.5) { col = vec3(dot(col, vec3(.3, .59, .11))) * .45; glow = 0.; } if (k.a > .5) { col = col * 1.5 + .05; glow += .22; } col *= 1. + hovered * .7; glow += hovered * .1; o += hovered * .05;
      float g = clamp((T - e.x) / .8, 0., 1.), land = 1. - pow(1. - g, 3.) * cos(g * 7.); h *= mix(1., smoothstep(1.95, 1.3, abs(th)), fold); p = wheel(u, a.z, y + c.y * h * .5, o); p.y += (1. - land) * .7;  // turning away, it thins to a line
      dim *= smoothstep(0., .3, g);
    }
    float far = abs(th); dim *= smoothstep(2.15, .95, far * mix(.8, 1., fold)); nn = turn(n, th * fold * (1. - look)); if (far > 2.3 || look > .5 && (at_ < cam - part.z - .002 || at_ > cam + part.z - (a.w > 1.5 ? -.01 : .002))) p = vec3(0., -99., 0.);
  } else if (a.w < 4.5) {  // the orange
    float spin = T * .09, l = W[band], wave = .5 + .5 * sin(a.y * 5. + a.x * 3. + T * 1.1 + b.y * 2.), r = .72 * (1. + kick * .07 * calm + l * .1 * b.y + wave * .02); vec3 q = turn(a.xyz, spin); vec3 s = c * b.x * (.8 + wave * .4 + l * .8);
    p = vec3(0., 1.02 - (1. - fold) * 1.4, -geo.x + geo.y - .7 - look * 2.6) + q * r + turn(s, spin); nn = turn(n, spin); col *= .85 + a.y * .3; glow = l * .4 * b.y + kick * .16 + .1; dim = fold;
  } else if (a.w < 5.5) {  // the ground: rings of blocks, a wave runs out on every kick
    float r = mix(geo.x + .12, 2.15, look) + a.x * .36, ph = a.y - cam * ang, tide = W[band] * .3 * smoothstep(0., 6., a.x) * exp(-a.x * .05); for (int i = 0; i < 4; i++) { float age = ring[i], w = (a.x * .36 - age * 5.2); tide += exp(-w * w * 5.) * exp(-age * 1.5) * .3 * calm * smoothstep(-.2, 3.2, a.x * .36); }
    vec2 dir = vec2(sin(ph), cos(ph)); vec3 at_ = vec3(dir.x * r, mix(-1.2, -.72, look), dir.y * r + (geo.y - geo.x) * (1. - look)); p = at_ + turn(c * vec3(r * .0235, .0015 + tide * .22, .0045 + tide * .015), ph); p.y += tide * .22; nn = turn(n, ph); col *= .55 + tide * 2.; glow = .12 + tide * 1.1; dim = fold * smoothstep(20., mix(6., 2., look), a.x) * mix(smoothstep(-.05, -.6, at_.z), 1., look);
  } else if (a.w > 7.5) {  // the steps a song stands on when you look around it
    float up = a.x, on = step(up, N - .5) * step(.001, look); if (up < 0.) { p = vec3(0., -.62, part.y - (N + 1.) * step_.x * .5) + c * vec3(1.72, .06, (N + 1.) * step_.x * .5 + .1); on = step(.001, look); } else { float top = part.x + up * step_.y; p = vec3(0., (top - .56) * .5, part.y - (up + .5) * step_.x) + c * vec3(1.6, max(.001, (top + .56) * .5), step_.x * .5 - .004); }
    glow = c.y > .5 && c.z > .5 ? .5 + kick * .3 : 0.; col *= .9 + glow * .5; glow *= .22; dim = look; p.y -= (1. - look) * .6; if (on < .5) p = vec3(0., -99., 0.);
  } else if (a.w > 6.5) {  // the room
    vec3 half_ = b.z < .5 ? vec3(asp, b.x, b.x) : b.z < 1.5 ? vec3(b.x, 1., b.x) : vec3(b.x, b.x, .425); p = vec3(a.x * asp, a.y, a.z) + c * half_; nn = vec3(0., 0., 1.);
    float beat = 0.; for (int i = 0; i < 4; i++) { float age = ring[i], w = -a.z - age * 6.5; beat += exp(-w * w * 3.) * exp(-age * 1.2); } glow = .3 + beat * 1.3 * calm + W[band] * .25; col *= .5 + beat * .6; if (b.w < .01) glow *= .5; dim = fold * (1. - b.w * .45) * (1. - look); if (look > .95) p = vec3(0., -99., 0.);
  } else {  // dust, on both sides of the glass
    vec3 q = a.xyz; q.x = fract(q.x - cam * ang * .12 - T * .004 * (1. + b.y)); q.y = fract(q.y + T * .006 * (.4 + b.y) * calm); p = vec3((q.x - .5) * 2.6 * asp, q.y * 2.6 - 1.2, mix(1.1, -7., q.z)); p.x *= 1. + max(0., -p.z) * .3; float l = W[band]; p += c * b.x * (1. + l); glow = .35 + l * l * 1.3; col *= .45 + l * .7; dim = fold * smoothstep(0., .08, q.x) * smoothstep(1., .92, q.x) * smoothstep(0., .1, q.y) * smoothstep(1., .85, q.y);
  }
  p = spin * (p - pivot) + stand; float w = eye.z - p.z; col *= dim * exp(-max(0., w - 3.6) * .13); glow *= dim; if (w < .25) w = -1.;
  vec2 s = eye.xy * w + (p.xy - eye.xy) * eye.z; gl_Position = vec4(s.x / asp, s.y, w * 1.0202 - .2525, w);
}`;
const SP_FS = `#version 300 es
precision highp float; in vec3 col, nn; in float glow; out vec4 o;
void main(){ float d = max(dot(normalize(nn), normalize(vec3(-.35, .75, .6))), 0.); o = vec4(col * (.3 + d * .8) + col * glow, clamp(glow, 0., 1.)); }`;
const SP_QUAD = `#version 300 es
out vec2 u; void main(){ u = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); gl_Position = vec4(u * 2. - 1., 1, 1); }`;
// the light behind it all: curtains as tall as each band is loud, far away, in the colours that sound
const SP_SKY = `#version 300 es
precision highp float; in vec2 u; out vec4 o; uniform float T, asp, kick, fold; uniform vec3 eye, A, B; uniform vec2 round_; uniform float W[16];
float h(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + 1.), f.x), f.y); }
float band(float x){ x = clamp(x, 0., .999) * 15.; int i = int(x); return mix(W[i], W[i + 1], smoothstep(0., 1., fract(x))); }
void main(){
  vec2 s = (u * 2. - 1.) * vec2(asp, 1.), p = eye.xy + (s - eye.xy) * (eye.z + 11.) / eye.z; p.x = abs(mod(p.x + round_.x * 7. + 18., 36.) - 18.) - 0.; p.x = p.x > 9. ? 18. - p.x : p.x; p.y -= round_.y * 7.; float lo = (W[0] + W[1] + W[2]) / 3.;  // on a wall 11 behind the glass
  float f = n(vec2(p.x * .55 + T * .05, T * .07)) - .5, g = n(vec2(p.x * 1.7 - T * .09, p.y * .25 + T * .05)) - .5, x = abs(p.x + f * 2.2) / 9., v = band(x), y = p.y + 1.6 + g * 1.6;
  float tall = .8 + v * 6.5, sail = smoothstep(tall, 0., y) * smoothstep(-1.5, .6, y) * (.16 + v * .8) * (.6 + .4 * n(vec2(p.x * 5. + f * 6., T * .2))); vec2 q = p - vec2(0., 2.1); float halo = exp(-length(q) * .62) * (.2 + lo * .35 + kick * .12);
  vec3 c = mix(B, A, smoothstep(-.6, .6, p.x / 9. + f)) * sail * .75 + vec3(1., .46, .16) * halo; o = vec4(c * fold * (1. - .35 * dot(u - .5, u - .5) * 4.) + (h(u * 917. + fract(T)) - .5) / 200., sail * .1);
}`;
const SP_BLUR = `#version 300 es
precision mediump float; in vec2 u; uniform sampler2D t; uniform vec2 d; uniform float first; out vec4 o;
vec3 s(vec2 p){ vec4 c = texture(t, p); return first > .5 ? max(c.rgb - .2, 0.) * (.3 + c.a * 1.1) : c.rgb; }
void main(){ o = vec4(s(u) * .227 + (s(u + d * 1.385) + s(u - d * 1.385)) * .316 + (s(u + d * 3.231) + s(u - d * 3.231)) * .07, 1); }`;
// red and cyan by Dubois' least squares, which ghosts far less than plain red and cyan
const SP_POST = `#version 300 es
precision highp float; in vec2 u; uniform sampler2D t, b; uniform float eyeIs; out vec4 o;
void main(){ vec2 q = u - .5; float s = .0009; vec3 c = vec3(texture(t, u + q * s).r, texture(t, u).g, texture(t, u - q * s).b) + texture(b, u).rgb * 1.1; c *= 1. - dot(q, q) * .4; c = 1. - exp(-c * 1.75);
  if (eyeIs < -.5) c = vec3(dot(c, vec3(.437, .449, .164)), dot(c, vec3(-.062, -.062, -.024)), dot(c, vec3(-.048, -.05, -.017))); else if (eyeIs > .5) c = vec3(dot(c, vec3(-.011, -.032, -.007)), dot(c, vec3(.377, .761, .009)), dot(c, vec3(-.026, -.093, 1.234))); o = vec4(max(c, 0.), 1); }`;

const spT = () => (performance.now() - SP.t0) / 1000;
function spStart() {
  const gl = $("#sp-view").getContext("webgl2", { antialias: false, alpha: false, depth: false, powerPreference: "high-performance" }); if (!gl) return false; SP.gl = gl;
  const make = SP.make = (vs, fs) => { const p = gl.createProgram(); for (const [t, s] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(x)); gl.attachShader(p, x); } gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p)); const u = {}; for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const nm = gl.getActiveUniform(p, i).name.replace("[0]", ""); u[nm] = gl.getUniformLocation(p, nm); } return { p, u }; };
  try { SP.main = make(SP_VS, SP_FS); SP.sky = make(SP_QUAD, SP_SKY); SP.blur = make(SP_QUAD, SP_BLUR); SP.post = make(SP_QUAD, SP_POST); } catch (e) { console.error(e); SP.gl = null; return false; }
  const v = []; for (const ax of [0, 1, 2]) for (const s of [-1, 1]) { const n = [0, 0, 0]; n[ax] = s; for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) { const p = []; p[ax] = s; p[(ax + 1) % 3] = a * s; p[(ax + 2) % 3] = b; v.push(...p, ...n); } }
  const cube = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, cube); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(v), gl.STATIC_DRAW);
  const vao = (data) => { const o = { v: gl.createVertexArray(), b: gl.createBuffer(), n: data.length / SP_F }; gl.bindVertexArray(o.v); gl.bindBuffer(gl.ARRAY_BUFFER, cube); for (const i of [0, 1]) { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, 3, gl.FLOAT, false, 24, i * 12); } gl.bindBuffer(gl.ARRAY_BUFFER, o.b); gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW); [[4, 0], [4, 4], [4, 8], [2, 12]].forEach(([n, at], i) => { gl.enableVertexAttribArray(2 + i); gl.vertexAttribPointer(2 + i, n, gl.FLOAT, false, SP_F * 4, at * 4); gl.vertexAttribDivisor(2 + i, 1); }); return o; };
  SP.set = vao(spStill()); SP.song = vao(new Float32Array(SP_F)); SP.none = gl.createVertexArray(); SP.fbo = null; SP.dirty = true; return true;
}
function spSize(w, h) {
  const gl = SP.gl, f = SP.fbo; if (f && f.w === w && f.h === h) return f;
  if (f) { for (const x of [f.out, f.a, f.b]) { gl.deleteTexture(x.t); gl.deleteFramebuffer(x.f); } gl.deleteFramebuffer(f.ms); f.rb.forEach(r => gl.deleteRenderbuffer(r)); }
  const tex = (tw, th) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, tw, th, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); for (const [k, x] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, x); const o = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, o); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); return { t, f: o, w: tw, h: th }; };
  const ms = gl.createFramebuffer(), n = Math.min(4, gl.getParameter(gl.MAX_SAMPLES)), rb = [gl.RGBA8, gl.DEPTH_COMPONENT24].map((k, i) => { const r = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, r); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, k, w, h); gl.bindFramebuffer(gl.FRAMEBUFFER, ms); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, i ? gl.DEPTH_ATTACHMENT : gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, r); return r; });
  const q = [Math.max(1, w >> 2), Math.max(1, h >> 2)]; return (SP.fbo = { ms, rb, w, h, out: tex(w, h), a: tex(...q), b: tex(...q) });
}
/** One eye's picture, into its part of the window. */
function spDraw(eye, x0, W, H, eyeIs) {
  const gl = SP.gl, f = spSize(W, H), asp = W / H, n = SP.model.lanes.length, M = SP.main.u, S = SP.sky.u, T = spT(), hv = SP.hover, rings = SP.rings.map(t => T - t); while (rings.length < 4) rings.push(99);
  gl.bindFramebuffer(gl.FRAMEBUFFER, f.ms); gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.disable(gl.DEPTH_TEST); gl.bindVertexArray(SP.none);
  gl.useProgram(SP.sky.p); gl.uniform1f(S.T, T % 4000); gl.uniform1f(S.asp, asp); gl.uniform1f(S.kick, SP.kick); gl.uniform1f(S.fold, SP.fold); gl.uniform3f(S.eye, eye.x, eye.y, eye.z); gl.uniform3fv(S.A, SP.tintA); gl.uniform3fv(S.B, SP.tintB); gl.uniform1fv(S.W, SP.w); gl.uniform2f(S.round_, LK.yaw, LK.pitch); gl.drawArrays(gl.TRIANGLES, 0, 3);
  gl.enable(gl.DEPTH_TEST); gl.useProgram(SP.main.p); const u = (k, v) => gl.uniform1f(M[k], v), fold = SP.fold < 1 ? 1 - Math.pow(1 - SP.fold, 3) : 1;
  u("T", T); u("now", SP.now); u("cam", SP.cam); u("ang", spAng()); u("N", n); u("fold", fold); u("play", SP.live); u("asp", asp); u("kick", SP.kick); u("calm", still.matches ? .25 : 1); gl.uniform3f(M.eye, eye.x, eye.y, eye.z); gl.uniform4f(M.geo, SP_R, SP_Z, SP_LOW, SP_TALL); gl.uniform2f(M.deep, spDeep(n), 0); gl.uniform4f(M.hov, hv ? hv.start : 0, hv ? hv.start + hv.bars : 0, hv ? hv.lane : 0, hv ? 1 : 0); gl.uniform1fv(M.W, SP.w); gl.uniform1fv(M.ring, rings); lkSend(gl, M); { const o = spO(n), round = mode !== "song" && pat(sel) ? pat(sel).bars : 0; gl.uniform4f(M.step_, o.dz, o.dy, o.h, 0); gl.uniform4f(M.part, o.low, o.front, SP.half || 1e6, LK.on && round ? round : 0); }
  for (const o of [SP.song, SP.set]) { gl.bindVertexArray(o.v); gl.drawArraysInstanced(gl.TRIANGLES, 0, 36, o.n); }
  spGlow(f, x0, W, H, eyeIs);
}
/** What was drawn, with the light around what shines, onto the page. */
function spGlow(f, x0, W, H, eyeIs) {
  const gl = SP.gl; gl.bindVertexArray(SP.none); gl.bindFramebuffer(gl.READ_FRAMEBUFFER, f.ms); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, f.out.f); gl.blitFramebuffer(0, 0, W, H, 0, 0, W, H, gl.COLOR_BUFFER_BIT, gl.NEAREST); gl.disable(gl.DEPTH_TEST);
  const B = SP.blur.u, pass = (src, dst, x, y, first) => { gl.bindFramebuffer(gl.FRAMEBUFFER, dst.f); gl.viewport(0, 0, dst.w, dst.h); gl.bindTexture(gl.TEXTURE_2D, src.t); gl.uniform2f(B.d, x / dst.w, y / dst.h); gl.uniform1f(B.first, first); gl.drawArrays(gl.TRIANGLES, 0, 3); };
  gl.useProgram(SP.blur.p); gl.activeTexture(gl.TEXTURE0); gl.uniform1i(B.t, 0); pass(f.out, f.a, 1, 0, 1); pass(f.a, f.b, 0, 1, 0); pass(f.b, f.a, 2.4, 0, 0); pass(f.a, f.b, 0, 2.4, 0); pass(f.b, f.a, 5, 0, 0); pass(f.a, f.b, 0, 5, 0);
  gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(x0, 0, W, H); gl.useProgram(SP.post.p); gl.bindTexture(gl.TEXTURE_2D, f.out.t); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, f.b.t); gl.uniform1i(SP.post.u.t, 0); gl.uniform1i(SP.post.u.b, 1); gl.uniform1f(SP.post.u.eyeIs, eyeIs);
  if (eyeIs > .5) { gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); } gl.drawArrays(gl.TRIANGLES, 0, 3); gl.disable(gl.BLEND); gl.activeTexture(gl.TEXTURE0);
}
function spFrame(ms) {
  if (!SP.on) { SP.raf = 0; return; } SP.raf = requestAnimationFrame(spFrame); const cv = $("#sp-view"); if (!P || !SP.gl && !(SP.on && spStart()) || document.hidden || !cv.clientWidth) return; if (SD.on) return sdFrame(ms);
  const idle = !playing && !CRH.on && ms - SP.stirred > 1500 && SP.fold >= 1 && ms - SP.heard > 1500 && (LK.on || Math.abs(SP.off + SP.now - SP.cam) < .001) && Math.abs(LK.mix - LK.on) < .001 && Math.abs(LK.run) < .01 && !LK.home; if (idle && ms - SP.at < 40) return;  // nobody is looking around: half the work
  const real = (ms - (SP.at || ms)) / 1000, dt = Math.min(.1, real); SP.at = ms; SP.live += ((playing ? 1 : 0) - SP.live) * Math.min(1, dt * 12); if (SP.fold < 1) SP.fold = Math.min(1, SP.fold + dt / 1.15);
  spMove(ms, dt); spFeel(ms, dt); if (SP.dirty || SP.cam - Math.min(200, 2 / spAng() + 2) < SP.win[0] || SP.cam + Math.min(200, 2 / spAng() + 2) > SP.win[1]) { const d = spMake(), gl = SP.gl; gl.bindBuffer(gl.ARRAY_BUFFER, SP.song.b); gl.bufferData(gl.ARRAY_BUFFER, d, gl.DYNAMIC_DRAW); SP.song.n = d.length / SP_F; }
  const W = cv.clientWidth, H = cv.clientHeight; if (!SP.dpr) SP.dpr = Math.min(1.5, devicePixelRatio || 1); const pw = Math.round(W * SP.dpr), ph = Math.round(H * SP.dpr); if (cv.width !== pw || cv.height !== ph) { cv.width = pw; cv.height = ph; }
  const e = headEye(ms, SP_D, W / H, SP.mouse, 1.5), eye = SP.eye = lkStep(dt, e, SP_UP, [0, -.12, -.1], Math.max(3.7, 5.7 / (W / H)), .42, .02), half = SP_IPD / 2, two = CRH.stereo;
  if (two === "sbs") for (const s of [-1, 1]) spDraw({ ...eye, x: eye.x + s * half }, s < 0 ? 0 : pw >> 1, pw >> 1, ph, 0); else if (two === "anaglyph") for (const s of [-1, 1]) spDraw({ ...eye, x: eye.x + s * half }, 0, pw, ph, s); else spDraw(eye, 0, pw, ph, 0);
  spNames(W, H, eye, two);
  // a slow graphics card gets fewer dots, not fewer pictures
  if (!idle && ++SP.frames > 50 && real < .2) { SP.slow = SP.slow * .95 + real * .05; if (SP.slow > .026 && SP.dpr > .6) { SP.dpr = Math.max(.6, SP.dpr * .82); SP.slow = 0; SP.frames = 0; } }
}

// ── the music in it ──────────────────────────────────────────────────────
/** How loud the computer's sound is, band by band (studio/levels.py), while this tab is open. */
function spListen(on) {
  if (!on) { if (SP.sock) SP.sock.close(); SP.sock = null; return; } if (SP.sock || !TOKEN) return;
  const s = SP.sock = new WebSocket(`ws://${location.host}/api/v1/levels?token=${encodeURIComponent(TOKEN)}`); s.binaryType = "arraybuffer"; s.onclose = () => { if (SP.sock === s) SP.sock = null; };
  s.onmessage = (m) => { if (typeof m.data === "string") return; const b = new Uint8Array(m.data); for (let i = 0; i < 16; i++) SP.aim[i] = b[i] / 255; if (b[16]) SP.heard = performance.now(); if (b[17]) spKick(1); };
}
/** A wave runs out over the ground. Light swells at most about three times a second (WCAG 2.3.1). */
function spKick(v) { const T = spT(), last = SP.rings.at(-1) ?? -9; if (T - last < .3) return; SP.kick = Math.max(SP.kick, v); SP.rings.push(T); if (SP.rings.length > 4) SP.rings.shift(); }
function spFeel(ms, dt) {
  const deaf = ms - SP.heard > 1500, a = SP.aim, w = SP.w;
  if (deaf) {  // nothing measured (the sound is off, or elsewhere): the notes themselves move it
    for (let i = 0; i < 16; i++) a[i] = playing ? a[i] * Math.exp(-dt * 3.4) : .1 + .05 * Math.sin(ms / 1700 + i * .7);
    if (playing) for (const [b, note, v, drum] of spPassed()) { const kick = /kick|bd|808/i.test(drum), at = drum ? (kick ? 1 : /hat|cym|shak|ride/i.test(drum) ? 13 : 7) : Math.max(1, Math.min(13, Math.round((note - 28) / 5))); for (let i = -1; i <= 1; i++) if (a[at + i] !== undefined) a[at + i] = Math.max(a[at + i], Math.min(1, v * (i ? .7 : 1))); if (kick) spKick(.8); }
  } SP.hits = SP.now;
  for (let i = 0; i < 16; i++) { const d = a[i] - w[i]; w[i] += d * Math.min(1, dt * (d > 0 ? 16 : 5)); } SP.kick *= Math.exp(-dt * 5.5);
  if (!SP.model) return; let A = [0, 0, 0], B = [0, 0, 0], na = 0, nb = 0; const n = SP.model.lanes.length;  // the light takes the colours of the clips that sound
  for (const c of SP.model.clips) if (!c.mute && c.start <= SP.cam && SP.cam < c.start + c.bars && (c.only || !laneOff(c.lane))) { const q = spRgb(c.color || (pat(c.pattern) || {}).color); if (c.lane < n / 2) { A = A.map((v, i) => v + q[i]); na++; } else { B = B.map((v, i) => v + q[i]); nb++; } }
  const to = (s, k, rest) => (k ? s.map(v => v / k) : rest), ease = Math.min(1, dt * 1.6), ta = to(A, na, to(B, nb, [1, .54, .24])), tb = to(B, nb, [.35, .3, .75]); for (let i = 0; i < 3; i++) { SP.tintA[i] += (ta[i] - SP.tintA[i]) * ease; SP.tintB[i] += (tb[i] - SP.tintB[i]) * ease; }
}
/** The notes that began since the last picture. */
function spPassed() {
  const from = SP.hits, to = SP.now, all = SP.notes || []; if (to <= from || to - from > .5) return []; let a = 0, b = all.length; while (a < b) { const m = (a + b) >> 1; all[m][0] <= from ? (a = m + 1) : (b = m); }
  const out = []; for (; a < all.length && all[a][0] <= to; a++) out.push(all[a]); return out;
}

// ── names, and what is under the mouse ───────────────────────────────────
const spDeep = (n) => Math.min(.3, SP_DEEP / n);
/** The same wheel, and the same steps, as in the shader. */
function spSpot(b, lane, y, o = 0) {
  const n = SP.model.lanes.length, up = n - 1 - lane, th = Math.max(-3, Math.min(3, (b - SP.cam) * spAng())), r = SP_R - up * spDeep(n) + o; if (LK.mix > .5) { const q = spO(n), k = Math.min(up, n); return [th * SP_R, q.low + k * q.dy + .012 + y * q.h, q.front - (k + .72) * q.dz + Math.min(o, .06), 0]; } return [r * Math.sin(th), SP_LOW + (up + y) * SP_TALL / n, r * Math.cos(th) - SP_R + SP_Z, th];
}
function spSee(p, eye, x0, W, H) { p = lkSee(p); const t = eye.z / (eye.z - p[2]); return [x0 + W / 2 + (eye.x + (p[0] - eye.x) * t) * H / 2, H / 2 - (eye.y + (p[1] - eye.y) * t) * H / 2, t]; }
/** Which track and bar the pointer is on, and the clip there. `lane`: only look along that one. */
function spPick(e, near) {
  if (!SP.model || SP.fold < 1 || CRH.stereo === "sbs") return null; if (LK.mix > .5) return spPickStill(e, near); const cv = $("#sp-view"), r = cv.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top, W = r.width, H = r.height, n = SP.model.lanes.length, eye = SP.eye; let best = null, gap = 1e9;
  for (let li = n - 1; li >= 0; li--) {  // the front ring first: it stands before the others
    let a = -1.25 / SP.ang, b = 1.25 / SP.ang; for (let i = 0; i < 26; i++) { const m = (a + b) / 2; spSee(spSpot(SP.cam + m, li, .5), eye, 0, W, H)[0] < mx ? (a = m) : (b = m); } if (Math.min(a + 1.25 / SP.ang, 1.25 / SP.ang - b) < .001) continue;
    const at = SP.cam + a, top = spSee(spSpot(at, li, 1), eye, 0, W, H)[1], low = spSee(spSpot(at, li, 0), eye, 0, W, H)[1], d = Math.max(top - my, my - low, 0); if (d < gap) { gap = d; best = { lane: li, bar: Math.max(0, at) }; } if (!d) break;
  }
  if (!best || (!near && gap > 2)) return null; const all = [...SP.model.clips, ...(SP.model.autos || [])]; best.clip = all.findLast(c => c.lane === best.lane && c.start <= best.bar && best.bar < c.start + c.bars); return best;
}
/** The same, when it stands still: the line from your eye meets a track's front, or the step it stands on. */
function spPickStill(e, near) {
  const r = $("#sp-view").getBoundingClientRect(), H = r.height, [o, d] = lkRay((((e.clientX - r.left) / r.width) * 2 - 1) * r.width / H, 1 - (e.clientY - r.top) / H * 2, SP.eye), n = SP.model.lanes.length, q = spO(n); let best = null, way = 1e9, gap = near ? 1e9 : .004;
  for (let lane = 0; lane < n; lane++) {
    const up = n - 1 - lane, y0 = q.low + up * q.dy, zf = q.front - (up + .72) * q.dz; const t1 = Math.abs(d[2]) > 1e-6 ? (zf - o[2]) / d[2] : -1, y1 = o[1] + d[1] * t1, t2 = Math.abs(d[1]) > 1e-6 ? (y0 - o[1]) / d[1] : -1, z2 = o[2] + d[2] * t2;
    for (const [t, off] of [[t1, Math.max(y0 - y1, y1 - y0 - q.h, 0)], [t2, Math.max(q.front - (up + 1) * q.dz - z2, z2 - q.front + up * q.dz, 0)]]) { if (t <= 0) continue; const x = o[0] + d[0] * t; if (!near && Math.abs(x) > SP_EDGE) continue; if (off < gap - 1e-6 || Math.abs(off - gap) < 1e-6 && t < way || !near && off <= .004 && t < way) { if (near) gap = off; way = t; best = { lane, bar: Math.max(0, SP.cam + Math.max(-SP_EDGE, Math.min(SP_EDGE, x)) / SP_R / spAng()) }; } }
  }
  if (!best) return null; const round = mode !== "song" && pat(sel) ? pat(sel).bars : 0; if (round) best.bar %= round; best.clip = [...SP.model.clips, ...(SP.model.autos || [])].findLast(c => c.lane === best.lane && c.start <= best.bar && best.bar < c.start + c.bars); return best;
}
function spHover(e) { const at = spPick(e), c = at && at.clip && at.clip.id ? at.clip : null; SP.hover = c; $("#sp-view").style.cursor = c ? "grab" : ""; $("#sp-view").title = c ? "Drag to move, double-click to edit. Right-click mutes, hold it for the menu" : ""; }
function spDown(e) {
  const at = spPick(e), c = at && at.clip && at.clip.id ? at.clip : null, cv = $("#sp-view"); SP.press = c; if (e.button) return; cv.focus({ preventScroll: true }); const x0 = e.clientX, y0 = e.clientY; let moved = false;
  if (!c && LK.on) return lkDrag(e, () => { if (selClip) { selClip = null; renderAll(); } else if (at && mode === "song") { startAt(Math.floor(at.bar)); SP.dirty = true; } });
  if (!c) {  // the air: drag to turn the wheel; a click puts the start arrow there
    SP.hold = {}; let last = x0; const mv = (ev) => { if (!moved && Math.abs(ev.clientX - x0) < 4) return; moved = true; cv.style.cursor = "grabbing"; spTravel((last - ev.clientX) / (cv.clientHeight / 2) / (SP_R * SP.ang)); last = ev.clientX; };
    return spHeld(mv, () => { SP.hold = null; cv.style.cursor = ""; if (selClip) { selClip = null; renderAll(); } else if (!moved && at && mode === "song") { SP.off = 0; startAt(Math.floor(at.bar)); SP.dirty = true; } });
  }
  const before = JSON.stringify(P), from = { start: c.start, lane: c.lane }; sel = c.pattern || sel; selClip = c.id; SP.hold = c; SP.dirty = true; cv.style.cursor = "grabbing";
  spHeld((ev) => {
    if (!moved && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 4) return; const to = spPick(ev, true); if (!to) return; moved = true; const g = gridOf(ev), far = to.bar - at.bar;
    const start = Math.abs(far) < .04 ? from.start : toGrid(from.start + far, g), lane = Math.max(0, Math.min(P.lanes.length - 1, from.lane + to.lane - at.lane)); if (start === c.start && lane === c.lane) return; c.start = start; c.lane = lane; SP.dirty = true; SP.hover = c;
  }, () => { SP.hold = null; cv.style.cursor = "grab"; if (c.start !== from.start || c.lane !== from.lane) { snapshot(before); queueSave(); } renderAll(); });
}
function spHeld(move, end) {
  const up = () => { removeEventListener("pointermove", move); for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); end(); }; addEventListener("pointermove", move); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up);
}
function spMenu(e) {
  const c = SP.press; if (!c || !c.id) return openMenu(e, [LK.on ? ["Set it straight", () => lkStraight()] : ["Back to now", () => { SP.off = 0; }], ["Fit the whole song", spFit], ...(sel && mode === "song" ? [[`Place ${pat(sel).name} here`, () => { const at = spPick(e); if (at) placeClip(sel, at.lane, Math.floor(at.bar)); }]] : [])]);
  openMenu(e, [[c.mute ? "Unmute" : "Mute", () => edit(() => (c.mute = !c.mute))], ...(c.pattern ? [["Edit steps", () => { sel = c.pattern; goView("rack"); }], ["Edit notes", () => { sel = c.pattern; goView("roll"); }], ["Duplicate", () => repeatItems([c])], ["Delete", () => removeItems([c]), "danger"]] : [])]);
}
function spFit() { if (LK.on) { SP.wide = 1; LK.far = 1; return; } SP.ang = Math.max(.03, Math.min(.42, 2.3 / Math.max(4, songLen()))); localStorage.spZoom = SP.ang; SP.off = songLen() / 2 - SP.now; SP.offT = performance.now(); SP.dirty = true; }
/** Track names, clip names and bar numbers: flat text, put where the wheel is. */
function spNames(W, H, eye, two) {
  const cv = $("#sp-names"), r = Math.min(2, devicePixelRatio || 1), g = cv.getContext("2d"); if (cv.width !== Math.round(W * r) || cv.height !== Math.round(H * r)) { cv.width = Math.round(W * r); cv.height = Math.round(H * r); }
  g.setTransform(r, 0, 0, r, 0, 0); g.clearRect(0, 0, W, H); if (SP.fold < .9) return; const A = spAng(), side = LK.mix > .5 ? SP.half : 1 / A, show = Math.min(1, (SP.fold - .9) * 10) * Math.max(0, Math.abs(LK.mix - .5) * 2.5 - .25), font = "Bahnschrift, 'DIN Alternate', 'Segoe UI', sans-serif", half = SP_IPD / 2; g.textBaseline = "middle";
  const eyes = two === "sbs" ? [[-half, 0, W / 2, null], [half, W / 2, W / 2, null]] : two === "anaglyph" ? [[-half, 0, W, "255,0,0"], [half, 0, W, "0,255,255"]] : [[0, 0, W, null]]; g.globalCompositeOperation = two === "anaglyph" ? "lighter" : "source-over";
  for (const [dx, x0, w, tint] of eyes) {
    const e2 = { ...eye, x: eye.x + dx }, ink = (rgb, a) => `rgba(${tint || rgb},${a * show})`, n = SP.model.lanes.length; g.save(); g.beginPath(); g.rect(x0, 0, w, H); g.clip();
    for (const c of [...SP.model.clips, ...(SP.model.outside || [])]) {
      if (c.quiet || c.start >= SP.cam + side || c.start + c.bars <= SP.cam - side) continue; const from = Math.max(c.start, SP.cam - side * .95); let a = spSee(spSpot(from + .06, c.lane, .77, .06), e2, x0, w, H), b = spSee(spSpot(Math.min(c.start + c.bars, SP.cam + side), c.lane, .77, .06), e2, x0, w, H), size = Math.min(15, (LK.mix > .5 ? spO(n).h : SP_TALL / n) * H / 2 * a[2] * .27); if (b[0] < a[0]) [a, b] = [b, a]; if (size < 7 || b[0] - a[0] < 26) continue;
      const th = Math.abs((from - SP.cam) * A), live = playing && !c.mute && c.start <= SP.now && SP.now < c.start + c.bars; g.font = `600 ${size.toFixed(1)}px ${font}`; g.fillStyle = "#000"; g.fillStyle = ink(c.mute ? "150,140,130" : "251,245,234", (c === SP.hover || c.id === selClip ? 1 : live ? .92 : .6) * Math.max(0, 1.25 - th)); g.save(); g.beginPath(); g.rect(a[0], a[1] - size, b[0] - a[0] - 4, size * 2); g.clip(); g.shadowColor = tint ? "transparent" : "#000"; g.shadowBlur = 5; g.fillText(c.name || (pat(c.pattern) || {}).name || "", a[0], a[1]); g.restore();
    }
    const every = A > .2 ? 1 : A > .1 ? 2 : A > .05 ? 4 : A > .012 ? 8 : 16; g.textAlign = "center"; for (let b = Math.max(0, Math.ceil((SP.cam - side * (LK.mix > .5 ? 1 : 1.1) - .001) / every) * every); b < SP.cam + side * (LK.mix > .5 ? .999 : 1.1); b += every) { const q = mode === "song" ? b : b % pat(sel).bars, a = spSee(spSpot(b, n - 1, -.34), e2, x0, w, H), th = Math.abs((b - SP.cam) * A); g.font = `${b % 4 ? 400 : 600} ${(11.5 * a[2] * 1.15).toFixed(1)}px ${font}`; g.fillStyle = ink(q === startBar && mode === "song" ? "255,138,61" : "176,168,153", (b % 4 ? .5 : .85) * Math.max(0, 1.2 - th)); g.fillText(q + 1, a[0], a[1]); }
    g.textAlign = "left"; const row = (LK.mix > .5 ? spO(n).dz * 1.4 : SP_TALL / n) * H / 2 * .8; if (row > (LK.mix > .5 ? 24 : 13) && two !== "sbs") for (let i = 0; i < n; i++) { const a = spSee(LK.mix > .5 ? spSpot(SP.cam - (SP_EDGE + .03) / SP_R / A, i, .2) : spSpot(SP.cam - 1.12 / A, i, .5), e2, x0, w, H), off = mode === "song" && laneOff(i), size = Math.min(13, row * .42); g.font = `500 ${size.toFixed(1)}px ${font}`; g.fillStyle = ink("251,245,234", off ? .28 : .7); g.shadowColor = tint ? "transparent" : "#000"; g.shadowBlur = 8; g.textAlign = LK.mix > .5 && LK.spin[0] < 0 ? "left" : "right"; g.fillText(String(SP.model.lanes[i].name || "").slice(0, 22), LK.mix > .5 ? a[0] : Math.max(x0 + 120, a[0] - 10), a[1]); g.shadowBlur = 0; g.textAlign = "left"; }
    g.restore();
  }
  g.globalCompositeOperation = "source-over";
}
/** Anything about the song changed (app.js renders): stand it up again. */
function renderSpace() { if (!SP.on || SD.on) return; SP.dirty = true; spFacts(); if (P.clips.length && $("#sp-say .sp-acts button")) spSay(""); }
document.addEventListener("visibilitychange", () => { if (SP.on && !SD.on) spListen(!document.hidden); });
// Arrows travel along the song, Home goes back to the start: only on this tab, not while typing.
addEventListener("keydown", (e) => {
  if (view !== "space" || SD.on || /INPUT|TEXTAREA/.test(e.target.tagName) || e.ctrlKey || e.altKey || e.metaKey) return; const step = { ArrowLeft: -1, ArrowRight: 1, PageUp: -8, PageDown: 8 }[e.key]; if (LK.on && /^Arrow/.test(e.key)) { e.preventDefault(); LK.home = false; if (step) LK.run += step * 1.1; else LK.by.pitch += e.key === "ArrowUp" ? .16 : -.16; SP.stirred = performance.now(); return; } if (step) { e.preventDefault(); spTravel(step); } else if (e.key === "f" || e.key === "F") { e.preventDefault(); spFit(); } else if (e.key === "Home") SP.off = 0;
});
