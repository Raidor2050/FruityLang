// The analyzer: what plays, seen. One stream of sound comes from the daemon (studio/analyzer.py)
// for as long as something looks at it, with the notes FruityLang's own ear hears in it. Every
// picture of it is made here (wave-views.js). They show beside the video on the song screen, and
// in windows of their own: as many as you like, each with its own view and settings.
"use strict";

const WV_RATE = 44100, WV_N = 1 << 18;  // about six seconds of both sides
const WV = {
  sock: null, src: "", L: new Float32Array(WV_N), R: new Float32Array(WV_N), w: 0, now: 0, views: new Set(), raf: 0, last: 0, frame: 0,
  notes: [], drums: [], beat: null, key: "", over: "", heard: 0, hold: false, wins: [], z: 0, asked: null, again: 0, fft: new Map(), lufs: null,
};
const WV_SOURCES = { app: ["All of FruityLang", "What you hear from FruityLang, the video too"], song: ["Only my song", "The playlist and patterns, without the video"], video: ["Only the video", "The song screen's video and the decks"], pc: ["Everything on this PC", "Other programs too"] };

// ── the stream ────────────────────────────────────────────────────────────
const wvWant = () => { for (const v of WV.views) if (v.source) return v.source; return localStorage.wvSource || "app"; };
const wvEar = () => [...WV.views].some(v => WV_VIEWS[v.kind].ear);
/** Opens, changes or shuts the stream, to fit who looks. */
function wvStream() {
  if (!WV.views.size) { clearTimeout(WV.again); if (WV.sock) { const s = WV.sock; WV.sock = null; s.close(); } cancelAnimationFrame(WV.raf); WV.raf = 0; return; }
  const src = WV.force || wvWant(), ear = wvEar();
  if (WV.sock && WV.src === src) { if (WV.asked !== ear && WV.sock.readyState === 1) { WV.asked = ear; WV.sock.send(JSON.stringify({ notes: ear })); } }
  else {
    const old = WV.sock; WV.src = src; WV.asked = ear; wvForget();
    const s = WV.sock = new WebSocket(`ws://${location.host}/api/v1/analyzer?source=${src}&notes=${+ear}&token=${encodeURIComponent(TOKEN)}`); s.binaryType = "arraybuffer"; if (old) old.close();
    s.onopen = () => { if (WV.sock === s && WV.asked !== wvEar()) { WV.asked = wvEar(); s.send(JSON.stringify({ notes: WV.asked })); } };
    s.onmessage = (m) => { if (WV.sock !== s) return; if (typeof m.data === "string") wvTold(JSON.parse(m.data)); else wvSound(new Int16Array(m.data)); };
    s.onclose = () => { if (WV.sock !== s) return; WV.sock = null; if (WV.views.size && !WV.over) { clearTimeout(WV.again); WV.again = setTimeout(wvStream, 1500); } };
  }
  if (!WV.raf) { WV.last = performance.now(); WV.raf = requestAnimationFrame(wvFrame); }
}
function wvForget() { Object.assign(WV, { w: 0, now: 0, notes: [], drums: [], beat: null, key: "", over: "", heard: 0, fineTo: 0, slow: false, lufs: wvMeter() }); if (WV.farDone) { const f = WV.farDone; WV.farDone = WV.farTell = null; f(false); } WV.L.fill(0); WV.R.fill(0); for (const v of WV.views) v.mem = {}; }
function wvSound(d) {
  const n = d.length / 2, L = WV.L, R = WV.R; let top = 0;
  for (let i = 0, k = WV.w % WV_N; i < n; i++, k = k + 1 === WV_N ? 0 : k + 1) { const a = d[i * 2] / 32768, b = d[i * 2 + 1] / 32768; L[k] = a; R[k] = b; const m = a < 0 ? -a : a; if (m > top) top = m; }
  wvMeasure(WV.lufs, d, n); WV.w += n; if (top > .0006) WV.heard = WV.w;
}
function wvTold(m) {
  if (m.over) { WV.over = m.over; return; } if (m.source) { WV.fell = true; return; }
  if (m.tempo) { WV.beat = { tempo: m.tempo, bar: m.bar }; WV.key = m.key; for (const v of WV.views) if (v.told) v.told(); return; }
  if (m.far !== undefined) { WV.far = m.far; if (WV.farTell) WV.farTell(m.far); return; } if (m.slow) { WV.slow = true; return; } if (!m.notes) return; if (m.fine) return wvFine(m); const old = new Map(), keep = [], done = WV.fineTo || 0;
  for (const n of WV.notes) if (n.fine || n.a < m.from - .001) keep.push(n); else old.set(`${n.p}|${Math.round(n.a * 8)}`, n);
  for (const [a, b, p, v, part, sure] of m.notes) {
    if (part === "drums" || a < done) continue; const k = Math.round(a * 8), was = old.get(`${p}|${k}`) || old.get(`${p}|${k - 1}`) || old.get(`${p}|${k + 1}`);
    if (was) { was.a = a; was.b = b; was.v = v; was.part = part; was.sure = sure; keep.push(was); old.delete(`${p}|${k}`); } else keep.push({ a, b, p, v, part, sure, born: performance.now(), x: a, e: b });
  }
  WV.notes = keep.length > 6000 ? keep.slice(-5000) : keep; WV.ear = m.now;
  WV.drums = WV.drums.filter(d => d[0] < Math.max(done, m.from - .001)).concat(m.notes.filter(r => r[4] === "drums" && r[0] >= done)).slice(-6000);
}
/** What the studio ear made of a stretch: the quick notes in it slide into the exact ones, or go. */
function wvFine(m) {
  const inn = (a) => a >= m.from && a < m.to, near = WV.notes.filter(n => inn(n.a)), keep = WV.notes.filter(n => !inn(n.a)), now = performance.now(), used = new Set();
  for (const [a, b, p, v, part, sure] of m.notes) { if (part === "drums") continue; const was = near.filter(n => n.p === p && !used.has(n) && Math.abs(n.a - a) < .16).sort((x, y) => Math.abs(x.a - a) - Math.abs(y.a - a))[0]; if (was) { used.add(was); Object.assign(was, { a, b, v, part, sure, fine: true }); keep.push(was); } else keep.push({ a, b, p, v, part, sure, fine: true, born: now, x: a, e: b, see: 0 }); }
  WV.notes = keep.sort((x, y) => x.a - y.a).slice(-6000); WV.drums = WV.drums.filter(d => !inn(d[0])).concat(m.notes.filter(r => r[4] === "drums")).sort((x, y) => x[0] - y[0]).slice(-6000); if (!WV.fineTo || m.from > WV.fineTo + .1) WV.fineFrom = m.from; WV.fineTo = Math.max(WV.fineTo || 0, m.to); if (m.fine === 2 && WV.farDone) { const f = WV.farDone; WV.farDone = WV.farTell = null; f(true); }
}
/** The studio ear goes over a stretch, `tell` hears how far it is. False: it can't now. */
function wvPrecise(from, to, tell) { return new Promise((ok) => { if (!WV.sock || WV.sock.readyState !== 1) return ok(false); WV.farDone = ok; WV.farTell = (p) => { if (p < 0) { WV.farDone = WV.farTell = null; ok(false); } else tell(p); }; WV.sock.send(JSON.stringify({ precise: [from, to] })); }); }
const EAR = { here: false, able: false, size: 0, busy: false, part: 0, why: "" };
async function earLook() { try { Object.assign(EAR, await api("GET", "/analyzer/ear", undefined, { quiet: true })); } catch { /* as it was */ } earDraw(); }
function earDraw() { for (const b of $$(".ear-pill")) { b.hidden = EAR.here || !EAR.able; b.style.setProperty("--part", EAR.busy ? EAR.part : 0); b.textContent = EAR.busy ? `Studio ear ${Math.round(EAR.part * 100)}%` : `Get the studio ear, ${Math.round(EAR.size / 1048576)} MB`; } }
async function earWatch() { if (EAR.watching) return; EAR.watching = true; while (EAR.busy) { await new Promise(r => setTimeout(r, 400)); await earLook(); } EAR.watching = false; toast(EAR.here ? "The studio ear is here: it goes over what you play, and over what you hum" : EAR.why || "The download stopped. Try again", !EAR.here); }
/** The studio ear, fetched once. */
async function earGet() { if (EAR.here || EAR.busy) return; try { Object.assign(EAR, await api("POST", "/analyzer/ear", {})); } catch { return; } earDraw(); if (EAR.busy) earWatch(); }
/** A pill that fetches it, and says how far it is; nothing once it is here. */
function earPill() { const b = btn("", "ref-pill ear-pill", earGet, "A much bigger listener for studio-quality notes, from songs and from humming. It works on this computer, and is fetched once"); b.hidden = true; earLook().then(() => { if (EAR.busy) earWatch(); }); return b; }
/** A moment on the beat's grid; as it is while no beat is known. */
function wvSnap(t) { const b = WV.beat; if (!b) return t; const s = 15 / b.tempo; return b.bar + Math.round((t - b.bar) / s) * s; }

// ── measuring ─────────────────────────────────────────────────────────────
/** The spectrum of what just played, in dB per bin: worked out once per picture, whoever asks. */
function wvFft(size, side = 0) {
  const id = size * 4 + side; let f = WV.fft.get(id); if (!f) { const bits = Math.log2(size), rev = new Uint32Array(size), cos = new Float32Array(size / 2), sin = new Float32Array(size / 2), win = new Float32Array(size); let sum = 0; for (let i = 0; i < size; i++) { let r = 0; for (let b = 0; b < bits; b++) r |= ((i >> b) & 1) << (bits - 1 - b); rev[i] = r; win[i] = .5 - .5 * Math.cos(2 * Math.PI * i / size); sum += win[i]; } for (let i = 0; i < size / 2; i++) { cos[i] = Math.cos(2 * Math.PI * i / size); sin[i] = -Math.sin(2 * Math.PI * i / size); } f = { at: -1, size, rev, cos, sin, win, k: 2 / sum, re: new Float32Array(size), im: new Float32Array(size), db: new Float32Array(size / 2) }; WV.fft.set(id, f); }
  if (f.at === WV.frame) return f.db; f.at = WV.frame; const { re, im, rev, cos, sin, win, db } = f, L = WV.L, R = WV.R, end = Math.round(WV.now * WV_RATE), m = WV_N - 1;
  for (let i = 0; i < size; i++) { const s = end - size + rev[i], k = s & m, v = s < 0 ? 0 : side === 1 ? L[k] : side === 2 ? R[k] : side === 3 ? (L[k] - R[k]) / 2 : (L[k] + R[k]) / 2; re[i] = v * win[rev[i]]; im[i] = 0; }
  for (let half = 1, step = size / 2; half < size; half *= 2, step /= 2) for (let i = 0; i < size; i += half * 2) for (let j = 0, t = 0; j < half; j++, t += step) {
    const a = i + j, b = a + half, c = cos[t], s = sin[t], x = re[b] * c - im[b] * s, y = re[b] * s + im[b] * c; re[b] = re[a] - x; im[b] = im[a] - y; re[a] += x; im[a] += y;
  }
  const k = f.k * f.k; for (let i = 0; i < size / 2; i++) db[i] = 10 * Math.log10((re[i] * re[i] + im[i] * im[i]) * k + 1e-14); return db;
}
/** The loudest bin between two frequencies, or between the bins for low ones. */
function wvAt(db, size, lo, hi) { const a = lo * size / WV_RATE, b = hi * size / WV_RATE; if (b - a < 1.5) { const m = (a + b) / 2, i = Math.floor(m), f = m - i; return db[i] * (1 - f) + (db[i + 1] ?? -140) * f; } let top = -140; for (let i = Math.ceil(a); i <= b && i < db.length; i++) if (db[i] > top) top = db[i]; return top; }
/** Loudness as broadcasters and streaming services measure it (ITU-R BS.1770, EBU R 128). */
function wvMeter() {
  const q = (b0, b1, b2, a1, a2) => ({ b0, b1, b2, a1, a2, z: new Float64Array(4) }), K = (f, Q, g) => { const w = Math.tan(Math.PI * f / WV_RATE); if (g === null) { const d = 1 + w / Q + w * w; return q(1, -2, 1, 2 * (w * w - 1) / d, (1 - w / Q + w * w) / d); } const V = 10 ** (g / 20), B = V ** .4996667741545416, d = 1 + w / Q + w * w; return q((V + B * w / Q + w * w) / d, 2 * (w * w - V) / d, (V - B * w / Q + w * w) / d, 2 * (w * w - 1) / d, (1 - w / Q + w * w) / d); };
  return { f: [K(1681.974450955533, .7071752369554196, 3.999843853973347), K(38.13547087602444, .5003270373238773, null)], n: 0, sum: 0, blocks: [], gates: [], peak: [0, 0], hold: [0, 0], holdAt: [0, 0], rms: [0, 0], tp: 0, clip: 0, M: -Infinity, S: -Infinity, I: -Infinity, range: 0, past: [], x: [0, 0, 0, 0], cor: 0, bal: 0, xy: 0, xx: 0, yy: 0 };
}
function wvMeasure(m, d, n) {
  if (!m) return; const slow = Math.exp(-1 / (WV_RATE * .3)), fall = Math.exp(-1 / (WV_RATE * .35)); let [pl, pr] = m.peak, [rl, rr] = m.rms, { xy, xx, yy } = m;
  for (let i = 0; i < n; i++) {
    let sum = 0; const a = d[i * 2] / 32768, b = d[i * 2 + 1] / 32768;
    for (let c = 0; c < 2; c++) { let x = c ? b : a; for (const f of m.f) { const z = f.z, y = f.b0 * x + z[c * 2]; z[c * 2] = f.b1 * x - f.a1 * y + z[c * 2 + 1]; z[c * 2 + 1] = f.b2 * x - f.a2 * y; x = y; } sum += x * x; }
    m.sum += sum; const p = Math.abs(a), q = Math.abs(b); pl = p > pl ? p : pl * fall; pr = q > pr ? q : pr * fall; rl = rl * slow + a * a * (1 - slow); rr = rr * slow + b * b * (1 - slow); xy = xy * slow + a * b * (1 - slow); xx = xx * slow + a * a * (1 - slow); yy = yy * slow + b * b * (1 - slow);
    if (p > m.hold[0]) { m.hold[0] = p; m.holdAt[0] = WV.w; } if (q > m.hold[1]) { m.hold[1] = q; m.holdAt[1] = WV.w; }
    // between two samples the wave can go higher than either: looked at half way
    const x = m.x; if (p > .5) { const h = Math.abs(.5625 * (a + x[0]) - .0625 * (2 * x[1])); if (h > m.tp) m.tp = h; } if (q > .5) { const h = Math.abs(.5625 * (b + x[2]) - .0625 * (2 * x[3])); if (h > m.tp) m.tp = h; } if (p > m.tp) m.tp = p; if (q > m.tp) m.tp = q; if (p >= .9995 || q >= .9995) m.clip++; x[1] = x[0]; x[0] = a; x[3] = x[2]; x[2] = b;
    if (++m.n === 4410) {  // a tenth of a second
      m.blocks.push(m.sum / m.n); if (m.blocks.length > 30) m.blocks.shift(); m.n = m.sum = 0; const B = m.blocks, avg = (k) => { const s = B.slice(-k); return -.691 + 10 * Math.log10(s.reduce((u, v) => u + v, 0) / k + 1e-12); };
      m.M = B.length >= 4 ? avg(4) : -Infinity; m.S = avg(Math.min(30, B.length)); if (m.M > -70) { m.gates.push([10 ** ((m.M + .691) / 10), m.S]); if (m.gates.length > 36000) m.gates.shift(); } m.past.push(m.M); if (m.past.length > 1800) m.past.shift();
      if (m.gates.length % 5 === 1) { const G = m.gates.map(g => g[0]), one = G.reduce((u, v) => u + v, 0) / G.length, some = G.filter(v => v > one * .1); m.I = -.691 + 10 * Math.log10(some.reduce((u, v) => u + v, 0) / (some.length || 1) + 1e-12); const st = m.gates.map(g => g[1]).filter(v => v > m.I - 20).sort((u, v) => u - v); m.range = st.length > 20 ? st[Math.floor(st.length * .95)] - st[Math.floor(st.length * .1)] : 0; }
    }
  }
  m.peak = [pl, pr]; m.rms = [rl, rr]; Object.assign(m, { xy, xx, yy }); const e = Math.sqrt(xx * yy); m.cor = e > 1e-9 ? xy / e : 0; m.bal = xx + yy > 1e-9 ? (yy - xx) / (xx + yy) : 0;
}

// ── drawing ───────────────────────────────────────────────────────────────
function wvFrame(t) {
  WV.raf = WV.views.size ? requestAnimationFrame(wvFrame) : 0; const dt = Math.min(.1, (t - WV.last) / 1000); WV.last = t; if (document.hidden) return;
  const live = WV.w / WV_RATE, d = live - .035 - WV.now; WV.now += Math.abs(d) > .4 ? d : dt + (d - dt) * .08; if (WV.now > live) WV.now = live; WV.frame++;
  const quiet = (WV.w - WV.heard) / WV_RATE > 2.5 && live > 1;
  for (const v of WV.views) {
    const cv = v.cv, W = cv.clientWidth, H = cv.clientHeight; if (!W || !H) continue; const dpr = Math.min(1.5, devicePixelRatio || 1), w = Math.round(W * dpr), h = Math.round(H * dpr); if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; v.mem = {}; }
    if (v.hold) continue; const g = cv.getContext("2d"); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); g.globalAlpha = 1; g.globalCompositeOperation = "source-over"; g.font = "600 11px Bahnschrift, 'Segoe UI', sans-serif"; g.textBaseline = "alphabetic"; g.textAlign = "left";
    try { WV_VIEWS[v.kind].draw(g, W, H, v, dt, dpr); } catch (e) { console.error(e); v.hold = true; }
    const say = WV.over || (quiet ? (v.quiet ? v.quiet() : "Nothing plays right now") : ""); if (v.said !== say) { v.said = say; v.say.textContent = say; v.say.classList.toggle("on", !!say); }
  }
}
/** A view in `host`: a picture, and a row of its own settings. */
function wvView(host, kind, { source = "", quiet = null, set = {} } = {}) {
  const v = { kind, source, quiet, set, mem: {}, hold: false, host, cv: el("canvas", "wv-cv"), say: el("p", "wv-say"), row: el("div", "wv-row") }; host.append(v.cv, v.say, v.row);
  v.cv.onpointermove = (e) => { const b = v.cv.getBoundingClientRect(); v.at = [e.clientX - b.left, e.clientY - b.top]; }; v.cv.onpointerleave = () => { v.at = null; }; v.cv.setAttribute("role", "img");
  v.kindTo = (k) => { v.kind = k; v.mem = {}; v.cv.setAttribute("aria-label", WV_VIEWS[k].name); wvRow(v); wvStream(); if (!still.matches) spring(v.cv, [{ opacity: 0, scale: .97 }, { opacity: 1, scale: 1 }], { ms: 380 }); };
  v.off = () => { WV.views.delete(v); v.cv.remove(); v.say.remove(); v.row.remove(); wvStream(); }; WV.views.add(v); v.cv.setAttribute("aria-label", WV_VIEWS[kind].name); wvRow(v); wvStream(); return v;
}
/** What a view can be set to: small words that go to the next choice when clicked. */
const wvGet = (v, id) => v.set[`${v.kind}.${id}`] ?? WV_VIEWS[v.kind].set[id][1][0][0];
function wvRow(v) {
  const set = WV_VIEWS[v.kind].set || {}; v.row.replaceChildren(...Object.entries(set).map(([id, [title, some]]) => {
    const now = wvGet(v, id), i = Math.max(0, some.findIndex(s => s[0] === now)), b = btn(some[i][1], "", () => { v.set[`${v.kind}.${id}`] = some[(i + 1) % some.length][0]; v.mem = {}; wvRow(v); wvKeepWins(); }, `${title}: ${some.map(s => s[1]).join(", ")}`); b.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); openMenu(e, some.map(([k, name]) => [name, () => { v.set[`${v.kind}.${id}`] = k; v.mem = {}; wvRow(v); wvKeepWins(); }])); }; return b;
  }));
  if (WV_VIEWS[v.kind].reset) v.row.append(btn("Start again", "", () => { WV.lufs = wvMeter(); v.mem = {}; }, "Measure from now on"));
  if (v.kind === "notes" && !v.host.closest("#ri-live")) { const go = btn("Put on the Playlist", "", async () => { go.disabled = true; go.textContent = "Tidying up…"; try { const r = await wvKeep({ tell: (p) => { go.textContent = `Listening closely… ${Math.round(p * 100)}%`; } }); if (r) toast(`${r.notes} notes are on the Playlist, in ${Math.round(r.tempo * 10) / 10} BPM. Have a listen: what was hard to hear may be off`); } catch (e) { toast(e.message, true); } go.disabled = false; go.textContent = "Put on the Playlist"; }, "What was heard so far, tidied up: drums, bass, chords and melody on tracks of their own"); v.row.append(go, earPill()); }
}

// ── windows ───────────────────────────────────────────────────────────────
const wvSave = () => { localStorage.wvWins = JSON.stringify(WV.wins.map(w => ({ kind: w.v.kind, set: w.v.set, box: w.box }))); };
const wvKeepWins = () => { clearTimeout(WV.saving); WV.saving = setTimeout(wvSave, 300); };
const WV_SETS = { mix: ["Mix check", ["spectrum", "loud", "field"]], notes: ["Notes", ["notes", "tones"]], look: ["Wide view", ["heat", "spectrum", "scope"]], all: ["All of them", ["notes", "spectrum", "heat", "ridge", "scope", "field", "loud", "tones"]] };
/** The Wave button: the windows as they were, or away with them. */
function wvToggle(on = !WV.wins.length) {
  if (!on) { wvSave(); const last = localStorage.wvWins; for (const w of [...WV.wins]) wvShut(w, true); localStorage.wvWins = last; return wvLit(); }
  let was = []; try { was = JSON.parse(localStorage.wvWins || "[]").filter(w => WV_VIEWS[w.kind]); } catch { /* kept wrong: a new one */ }
  if (was.length) was.forEach((w, i) => wvOpen(w.kind, { box: w.box, set: w.set, delay: i * 60 })); else wvOpen(localStorage.wvLast in WV_VIEWS ? localStorage.wvLast : "spectrum");
}
const wvLit = () => { const b = $("#wave-btn"); if (b) { b.classList.toggle("on", !!WV.wins.length); b.setAttribute("aria-pressed", !!WV.wins.length); } };
const wvRoom = () => ({ x: 14, y: 68, w: innerWidth - 28, h: innerHeight - 68 - 60 });
function wvFit(b) { const w = Math.max(260, Math.min(b.w, innerWidth - 16)), h = Math.max(170, Math.min(b.h, innerHeight - 70)); return { w, h, x: Math.max(8, Math.min(innerWidth - w - 8, b.x)), y: Math.max(60, Math.min(innerHeight - h - 8, b.y)) }; }
function wvPut(w, b = w.box) { w.box = b; Object.assign(w.el.style, { left: `${b.x}px`, top: `${b.y}px`, width: `${b.w}px`, height: `${b.h}px` }); }
function wvFront(w) { WV.z = (WV.z + 1) % 90; w.el.style.zIndex = 20; for (const o of WV.wins) if (o !== w) o.el.style.zIndex = 19; WV.wins.splice(WV.wins.indexOf(w), 1); WV.wins.push(w); }
function wvOpen(kind = "spectrum", { box, set = {}, delay = 0, from } = {}) {
  const node = el("section", "wv-win"), head = el("header"), body = el("div", "wv-body"), n = WV.wins.length, R = wvRoom(); node.setAttribute("aria-label", `Analyzer: ${WV_VIEWS[kind].name}`);
  const w = { el: node, box: wvFit(box || { w: 520, h: 300, x: R.x + R.w - 540 - (n % 5) * 34, y: R.y + 14 + (n % 5) * 34 }) }; node.append(head, body, ...["n", "e", "s", "w", "ne", "se", "sw", "nw"].map(d => { const g = el("i", `wv-grip ${d}`); g.dataset.d = d; return g; })); document.body.append(node); wvPut(w);
  w.v = wvView(body, kind, { set: { ...set } }); w.head = head; WV.wins.push(w); wvHead(w); wvFront(w); wvLit(); wvKeepWins();
  node.addEventListener("pointerdown", () => wvFront(w), true); node.addEventListener("keydown", (e) => { if (e.key === "Escape") { e.stopPropagation(); wvShut(w); } });
  head.addEventListener("pointerdown", (e) => { if (!e.target.closest("button")) wvDrag(e, w, ""); }); head.ondblclick = (e) => { if (!e.target.closest("button")) wvBig(w); }; node.addEventListener("pointerdown", (e) => { if (e.target.dataset?.d) wvDrag(e, w, e.target.dataset.d); });
  if (!still.matches) { const at = (from || $("#wave-btn"))?.getBoundingClientRect(), b = w.box, dx = at ? at.left - b.x - b.w / 2 : 0, dy = at ? at.top - b.y - b.h / 2 : 20; spring(node, [{ opacity: 0, transform: `translate(${dx * .5}px, ${dy * .5}px) scale(.5)` }, { opacity: 1, transform: "none" }], { ms: 560, delay }); } return w;
}
function wvShut(w, all) {
  w.v.off(); WV.wins = WV.wins.filter(o => o !== w); wvLit(); if (!all) wvKeepWins(); if (still.matches) return w.el.remove();
  w.el.inert = true; w.el.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "scale(.94)" }], { duration: 170, easing: "ease-in", fill: "forwards" }).finished.then(() => w.el.remove(), () => w.el.remove());
}
function wvBig(w) { const to = w.was || wvRoom(); w.was = w.was ? null : w.box; wvGlide(w, wvFit(to)); }
function wvGlide(w, to) { const a = w.box; wvPut(w, to); if (!still.matches) spring(w.el, [{ transform: `translate(${a.x - to.x}px, ${a.y - to.y}px)`, width: `${a.w}px`, height: `${a.h}px` }, { transform: "none", width: `${to.w}px`, height: `${to.h}px` }], { ms: 520 }); wvKeepWins(); }
/** Side by side, all of them, as big as they go. */
function wvTile() {
  const n = WV.wins.length, R = wvRoom(), gap = 8, cols = Math.max(1, Math.min(n, Math.round(Math.sqrt(n * R.w / R.h / 1.7)))), rows = Math.ceil(n / cols);
  WV.wins.forEach((w, i) => { const row = Math.floor(i / cols), many = row === rows - 1 ? n - cols * (rows - 1) : cols, wide = (R.w - gap * (many - 1)) / many, tall = (R.h - gap * (rows - 1)) / rows; w.was = null; wvGlide(w, { x: R.x + (i % cols) * (wide + gap), y: R.y + row * (tall + gap), w: wide, h: tall }); });
}
function wvDrag(e, w, d) {
  if (e.button) return; e.preventDefault(); const x = e.clientX, y = e.clientY, b = { ...w.box }, others = WV.wins.filter(o => o !== w).map(o => o.box); w.el.classList.add("held"); w.was = null;
  const near = (v, some) => some.find(s => Math.abs(s - v) < 9) ?? v, xs = [8, innerWidth - 8, ...others.flatMap(o => [o.x - 8, o.x + o.w + 8, o.x, o.x + o.w])], ys = [60, innerHeight - 54, ...others.flatMap(o => [o.y - 8, o.y + o.h + 8, o.y, o.y + o.h])];
  const move = (m) => {
    const dx = m.clientX - x, dy = m.clientY - y, to = { ...b }; if (!d) { to.x = near(b.x + dx, xs); if (to.x === b.x + dx) to.x = near(b.x + dx + b.w, xs) - b.w; to.y = near(b.y + dy, ys); if (to.y === b.y + dy) to.y = near(b.y + dy + b.h, ys) - b.h; }
    if (d.includes("e")) to.w = Math.max(260, near(b.x + b.w + dx, xs) - b.x); if (d.includes("s")) to.h = Math.max(170, near(b.y + b.h + dy, ys) - b.y); if (d.includes("w")) { const l = Math.min(b.x + b.w - 260, near(b.x + dx, xs)); to.w = b.x + b.w - l; to.x = l; } if (d.includes("n")) { const t = Math.max(56, Math.min(b.y + b.h - 170, near(b.y + dy, ys))); to.h = b.y + b.h - t; to.y = t; }
    if (!d) { to.x = Math.max(60 - b.w, Math.min(innerWidth - 60, to.x)); to.y = Math.max(56, Math.min(innerHeight - 44, to.y)); } wvPut(w, to);
  };
  const up = () => { removeEventListener("pointermove", move); removeEventListener("pointerup", up); removeEventListener("pointercancel", up); w.el.classList.remove("held"); wvKeepWins(); }; addEventListener("pointermove", move); addEventListener("pointerup", up); addEventListener("pointercancel", up);
}
const wvSvg = (path) => `<svg viewBox="0 0 16 16">${path}</svg>`;
function wvHead(w) {
  const v = w.v, V = WV_VIEWS[v.kind], name = btn("", "wv-name", (e) => openMenu(e, Object.entries(WV_VIEWS).map(([k, o]) => [`${k === v.kind ? "✓ " : ""}${o.name}`, () => { v.kindTo(k); localStorage.wvLast = k; wvHead(w); wvKeepWins(); }])), V.what); name.innerHTML = wvSvg(V.icon); name.append(el("span", "", V.name), el("i"));
  const icon = (path, cls, fn, title) => { const b = btn("", cls, fn, title); b.innerHTML = wvSvg(path); b.ariaLabel = title; return b; };
  const hold = icon(v.hold ? '<path d="M5 3.5v9l7-4.5z"/>' : '<path d="M5.5 3.5v9M10.5 3.5v9"/>', v.hold ? "on" : "", () => { v.hold = !v.hold; wvHead(w); }, v.hold ? "Go on" : "Hold the picture");
  const more = icon('<path d="M8 3v10M3 8h10"/>', "", (e) => openMenu(e, [...Object.entries(WV_VIEWS).map(([k, o]) => [o.name, () => wvOpen(k, { from: more })]), ...Object.entries(WV_SETS).map(([, [title, some]]) => [`${title}: ${some.length} windows`, () => { for (const o of [...WV.wins]) wvShut(o, true); some.forEach((k, i) => wvOpen(k, { delay: i * 50 })); wvTile(); }]), ["Side by side", wvTile], ...Object.entries(WV_SOURCES).map(([k, [title]]) => [`${(localStorage.wvSource || "app") === k ? "✓ " : ""}Listen to: ${title}`, () => { localStorage.wvSource = k; wvStream(); }])]), "Another window, sets of them, and what to listen to");
  w.head.replaceChildren(name, el("span", "grow"), hold, more, icon('<path d="M3.5 6V3.5H6M12.5 10v2.5H10"/>', "", () => wvBig(w), "Big or as it was (double-click)"), icon('<path d="m4 4 8 8M12 4l-8 8"/>', "", () => wvShut(w), "Close (Esc)"));
}
addEventListener("resize", () => { for (const w of WV.wins) { const b = wvFit(w.box); wvPut(w, b); } });

// ── the notes, onto the playlist ──────────────────────────────────────────
/** Everything that was heard since `from` until now, tidied up, on tracks of their own. */
async function wvKeep({ from = 0, name = "Heard", key = WV.key, shift = 0, parts, tell = () => {} } = {}) {
  const to = WV.w / WV_RATE, since = WV.fineTo && WV.fineFrom <= from + .5 ? Math.max(from - .3, WV.fineTo) : Math.max(0, from - .3); await earLook();
  const fine = EAR.here && WV.notes.length + WV.drums.length > 2 && (to - since < .5 || await wvPrecise(since, to, tell)), inn = (a) => a >= from - .06 && a < to;
  const rows = [...WV.notes.filter(n => inn(n.a)).map(n => [n.a, n.b, n.p, n.v, n.part, n.sure]), ...WV.drums.filter(d => inn(d[0]))]; if (rows.length < 3) { toast("Nothing was heard yet. Let it play a little longer", true); return null; }
  const b = WV.beat, r = await api("POST", "/analyzer/keep", { notes: rows, tempo: b && b.tempo, bar: b && b.bar, key, shift, parts, name, fine: !!fine }); await pullSong(r.clips || []); return r;
}
{ const b = $("#wave-btn"); if (b) { b.onclick = () => wvToggle(); b.oncontextmenu = (e) => { e.preventDefault(); openMenu(e, [...Object.entries(WV_VIEWS).map(([k, o]) => [o.name, () => wvOpen(k)]), ...Object.values(WV_SETS).map(([title, some]) => [`${title}: ${some.length} windows`, () => { for (const o of [...WV.wins]) wvShut(o, true); some.forEach((k, i) => wvOpen(k, { delay: i * 50 })); wvTile(); }])]); }; } }
