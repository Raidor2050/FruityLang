// Passthrough: a deck plays what another program plays right now, or everything on the PC, or a
// microphone. The last minute and a half stays on the deck, so it can be scratched, looped and
// gone back in. The sound comes through dj-live-worker.js; a microphone goes straight in here.
"use strict";
const LV = { programs: [], mics: [], on: [null, null], held: [], n: 0, open: false, dim: localStorage.djDim !== "0" }, BACK = 90;
const lvPc = { id: "pc", name: "Everything on this PC", kind: "pc" };
const lvFind = (id) => id === "pc" ? lvPc : LV.programs.find(s => s.id === id) || LV.mics.find(s => s.id === id);
/** Live, and with a beat of its own that the other deck can follow. */
const hasBeat = (d) => !!d.row && (!d.row.live || !!d.sure);
const waveLen = (d) => (d.row && d.row.live ? d.waveN : d.wave.length / 3);

async function djLiveOn(n, src) {
  const d = DK[n], o = LV.on[1 - n]; if (!src) return; if (d.row && !d.row.live && d.on) { toast(`Deck ${n + 1} is playing. Stop it first`); squash($(`#dj-info${n}`)); return; }
  if (LV.on[n]) djLiveOff(n, true); if (o && o.src.id === src.id) djLiveOff(1 - n, true); lvLetUp(src.id); await djSound(); const turn = ++d.loading, got = { src, turn }; djWait(n, true);
  try {
    if (src.kind === "mic") got.stream = await navigator.mediaDevices.getUserMedia({ audio: { ...(src.device ? { deviceId: { exact: src.device } } : {}), echoCancellation: false, noiseSuppression: false, autoGainControl: false, latency: { ideal: .01 } } });
  } catch (e) { djWait(n, false); return toast(e.name === "NotAllowedError" ? "Windows or FruityLang isn't allowed to use the microphone" : "That microphone can't be opened", true); }
  if (turn !== d.loading) { if (got.stream) got.stream.getTracks().forEach(t => t.stop()); return; } djWait(n, false); LV.on[n] = got;
  const id = `live:${src.id}:${++LV.n}`, x = DK[1 - n], tempo = x.row && hasBeat(x) ? bpmNow(x) : 120, row = { id, live: src.kind === "mic" ? "mic" : "app", title: src.name, artist: src.kind === "mic" ? "Microphone" : "Live", tempo, down: 0, camelot: "", key: "", cues: Array(8).fill(null), phrases: [], parts: {}, energy: 5, seconds: 0 };
  Object.assign(d, { id, row, wave: new Uint8Array(150 * 3 * 600), waveN: 0, came: 0, near: true, lag: 0, sure: false, grid: null, beats: null, voice: null, on: false, over: false, loop: null, away: null, semis: 0, stems: {}, est: 0, pos: 0, spin: 0, phrase: -1, cue: 0, v: 0, slip: false, sync: false, fxOn: false, burst: 0, over2: null }); lvGrid(d, tempo, 0);
  const main = new Int16Array((1 << 22) * 2), move = [main.buffer], load = { k: "load", d: n, id, main, beats: Float64Array.from(d.beats), parts: {}, cue: 0, auto: 1, live: row.live };
  if (src.kind === "mic") { const t = got.stream.getAudioTracks()[0]; t.onended = () => { toast(`${src.name} was unplugged`, true); djLiveOff(n); }; got.in = DJ.ctx.createMediaStreamSource(got.stream); got.in.connect(DJ.node, 0, n); }
  else {
    const line = new MessageChannel(), w = got.worker = new Worker("/studio/dj-live-worker.js"); load.port = line.port1; move.push(line.port1); w.onmessage = (e) => lvTold(n, got, e.data);
    w.postMessage({ port: line.port2, url: `ws://${location.host}/api/v1/dj/live?token=${encodeURIComponent(TOKEN)}&source=${encodeURIComponent(src.id)}&dim=${LV.dim ? 1 : 0}` }, [line.port2]);
  }
  djSend(load, move); djSend({ k: "set", d: n, v: { quant: DJ.quant, slip: false, lock: d.lock, semis: 0, pitch: 1 } }); djSend({ k: "sync", d: n, on: false }); djSend({ k: "slip", d: n, on: false }); djSend({ k: "fx", d: n, v: { kind: d.fx, on: false, beats: d.fxBeats } }); djSet(`${n}.tempo`, .5, "dream"); djSend({ k: "play", d: n, on: true });
  djLead(); djLanded(n); djCrate(); dmPlanSoon(); lvMarks();
  if (src.kind === "mic" && !localStorage.djMicTold) { localStorage.djMicTold = "1"; toast("Wear headphones with a microphone: speakers feed back into it"); }
}
/** The deck lets go. Something else still plays: the program stays down until the decks are quiet, or you say so. */
function djLiveOff(n, quiet) {
  const got = LV.on[n], d = DK[n]; if (!got) return; LV.on[n] = null; if (got.in) got.in.disconnect(); if (got.stream) got.stream.getTracks().forEach(t => { t.onended = null; t.stop(); });
  if (got.worker) { if (!quiet && LV.dim && got.src.kind !== "pc" && DK[1 - n].on) { got.worker.postMessage({ mute: 1 }); LV.held.push(got); lvHeld(); } else got.worker.postMessage({ close: 1 }); }
  d.loading++; djSend({ k: "eject", d: n }); Object.assign(d, { id: "", row: null, wave: null, beats: null, on: false, loop: null, sure: false, semis: 0, over2: null, sync: false, tied: false }); if (!quiet || !got.moving) { djLead(); djMarks(); djPads(n); djCrate(); } lvMarks();
}
function lvLetUp(id) { LV.held = LV.held.filter(h => { if (id && h.src.id !== id) return true; h.worker.postMessage({ close: 1 }); return false; }); lvHeld(); }
function lvHeld() {
  let b = $("#dj-held"); if (!LV.held.length) { if (b) b.remove(); return; } if (!b) { b = el("div"); b.id = "dj-held"; $("#dj-lanes").append(b); spring(b, [{ opacity: 0, transform: "translateY(-14px) scale(.9)" }, { opacity: 1, transform: "none" }], { ms: 620 }); }
  b.replaceChildren(el("span", "", `${LV.held.map(h => h.src.name).join(" and ")} ${LV.held.length > 1 ? "are" : "is"} still turned down`), btn("Turn it up", "dj-chip on", () => lvLetUp()));
}
function lvTold(n, got, m) {
  if (LV.on[n] !== got) { if (m.over !== undefined) { LV.held = LV.held.filter(h => h !== got); lvHeld(); } return; }
  if (m.over !== undefined) { toast(m.over || "The live sound stopped", !m.over); return djLiveOff(n, true); }
  const d = DK[n], r = d.row, had = r.camelot, fresh = !d.sure; Object.assign(r, { tempo: m.tempo, key: m.key, camelot: m.camelot }); d.sure = true; const at = m.bar * SR, per = 60 / m.tempo * SR, g = d.grid, off = g ? Math.abs(((at - g.at) / g.per + .5) % 1 + (at < g.at ? 1 : 0)) % 1 - .5 : 1;
  if (fresh || Math.abs(per / g.per - 1) > 2e-4 || Math.abs(off) * per > SR * .008) { lvGrid(d, m.tempo, at); djSend({ k: "beats", d: n, beats: Float64Array.from(d.beats) }); } if (fresh) { djLead(); djCrate(); toast(`${r.title}: ${m.tempo.toFixed(1)} BPM${m.camelot ? ", " + m.camelot : ""}. Press Sync on the other deck to follow it`); } if (fresh || had !== m.camelot) djInfo(n);
}
/** Lines for the beats, from a minute and a half back to a minute ahead. `at`: where a bar starts. */
function lvGrid(d, tempo, at) { const per = 60 / tempo * SR, a = at - Math.ceil((at - Math.max(0, (d.came || 0) - 95 * SR)) / (per * 4)) * per * 4, n = Math.ceil(((d.came || 0) + 75 * SR - a) / per) + 8, b = new Float64Array(n); for (let i = 0; i < n; i++) b[i] = a + i * per; d.beats = b; d.grid = { at, per }; }
setInterval(() => {
  for (const d of DK) if (d.row && d.row.live && d.beats && d.beats[d.beats.length - 1] < d.came + 40 * SR) { lvGrid(d, d.row.tempo, d.grid.at); djSend({ k: "beats", d: d.n, beats: Float64Array.from(d.beats) }); }
  if (LV.held.length && !DK.some(d => d.on)) lvLetUp();
}, 1500);
/** A new bit of its picture. */
function lvPic(m) { const d = DK[m.n]; if (d.id !== m.id || !d.wave) return; const at = m.at * 3; if (at + m.pic.length > d.wave.length) { const w = new Uint8Array(d.wave.length * 2); w.set(d.wave); d.wave = w; } d.wave.set(m.pic, at); d.waveN = m.at + m.pic.length / 3; }
function lvHeard(d, r) { const l = r.live, near = d.near; d.near = l.near; d.lag = l.lag; d.came = l.came; d.dry = l.dry; d.row.seconds = l.came / SR; if (near !== l.near) djInfo(d.n); }
const lvText = (d) => (!d.on ? "Paused" : d.near ? "LIVE" : `${d.lag < 10 ? d.lag.toFixed(1) : Math.round(d.lag)} s behind`);
/** The whole picture of a live deck is its last minute and a half; its right end is now. */
function lvOver(d, g, w, h, k) {
  const N = d.waveN, span = BACK * 150, base = h - 6, o = d.over2 && d.over2.w === w * k ? d.over2 : (d.over2 = { w: w * k, t: 0, cv: document.createElement("canvas") }), ms = performance.now();
  if (ms - o.t > 90) { o.t = ms; o.cv.width = Math.round(w * k); o.cv.height = Math.round(h * k); const q = o.cv.getContext("2d"), cols = d.n ? ["#1583b8", "#4fd8ff", "#eafcff"] : ["#d4541a", "#ffa04d", "#fff3df"], step = 2; q.scale(k, k); q.globalAlpha = .92; for (let b = 0; b < 3; b++) { q.fillStyle = cols[b]; for (let x = 0; x < w; x += step) { const a = Math.floor(N - span * (1 - x / w)); if (a < 0) continue; let v = 0; const z = a + span * step / w; for (let i = a; i < z && i < N; i += 2) v = Math.max(v, d.wave[i * 3 + b]); v *= base / 280; if (v > .3) q.fillRect(x, base - v, step - .5, v); } } }
  g.drawImage(o.cv, 0, 0, w, h); const X = (p) => (1 - (d.came - p) / SR / BACK) * w, x = djClamp(X(d.est), 0, w - 2); g.fillStyle = "#000"; g.globalAlpha = .5; g.fillRect(0, 0, x, base); g.globalAlpha = 1;
  for (const q of d.row.cues) if (q && X(q.at * SR) > 0) { const c = X(q.at * SR); g.fillStyle = q.color || kindOf(q.kind)[1]; g.beginPath(); g.moveTo(c - 4, 0); g.lineTo(c + 4, 0); g.lineTo(c, 6); g.fill(); }
  if (d.loop && d.loop.on) { g.fillStyle = "#a6f04f"; g.globalAlpha = .5; g.fillRect(X(d.loop.a), 0, Math.max(2, X(d.loop.b) - X(d.loop.a)), base); g.globalAlpha = 1; } g.fillStyle = d.near ? "#ff5d6e" : "#fbf5ea"; g.fillRect(x, 0, 2, h); g.beginPath(); g.arc(x + 1, h - 3, 4, 0, 7); g.fill();
}

// ── where from ───────────────────────────────────────────────────────────
async function lvLook() {
  const [a, b] = await Promise.all([api("GET", "/dj/sources", undefined, { quiet: true }).catch(() => ({ programs: [] })), navigator.mediaDevices ? navigator.mediaDevices.enumerateDevices().catch(() => []) : []]);
  LV.programs = a.programs.map(p => ({ ...p, kind: "app" })); const mics = b.filter(d => d.kind === "audioinput" && !["default", "communications"].includes(d.deviceId)); LV.mics = mics.length ? mics.map((d, i) => ({ id: "mic:" + (d.deviceId || i), device: d.deviceId, kind: "mic", name: (d.label || (mics.length > 1 ? `Microphone ${i + 1}` : "Microphone")).replace(/\s*\([0-9a-f]{4}:[0-9a-f]{4}\)$/i, "") })) : []; lvList();
}
const lvIcon = { pc: "M3 4h14v9H3zM7 16.500h6M10 13v3.500", app: "M3.500 5h13v10h-13zM3.500 8h13", mic: "M10 3a2.300 2.300 0 0 1 2.300 2.300v4a2.300 2.300 0 0 1-4.600 0v-4A2.300 2.300 0 0 1 10 3zM5.500 9.500a4.500 4.500 0 0 0 9 0M10 14v3" };
function lvList() {
  const box = $("#dj-src-list"); if (!box) return; const at = (id) => LV.on.findIndex(x => x && x.src.id === id), sig = JSON.stringify([LV.programs, LV.mics, LV.on.map(x => x && x.src.id)]); if (box.sig === sig) return; box.sig = sig; const top = box.scrollTop;
  const row = (s) => { const n = at(s.id), e = el("div", "dj-src" + (s.playing ? " playing" : "") + (n >= 0 ? " on" : "")); if (n >= 0) e.style.setProperty("--c", DCOL[n]); e.innerHTML = `<svg viewBox="0 0 20 20"><path d="${lvIcon[s.kind]}"/></svg><span></span><em aria-hidden="true"><i></i><i></i><i></i></em>`; $("span", e).textContent = s.name; e.draggable = true; e.ondragstart = (x) => { x.dataTransfer.setData("text/dj", "live:" + s.id); x.dataTransfer.effectAllowed = "copy"; };
    for (const d of DK) { const b = btn(String(d.n + 1), "lv-put" + (n === d.n ? " on" : ""), () => { squash(b); n === d.n ? djLiveOff(d.n) : djLiveOn(d.n, s).catch((x) => toast(x.message, true)); }); b.style.setProperty("--c", DCOL[d.n]); b.title = n === d.n ? `Take it off deck ${d.n + 1}` : `Play it on deck ${d.n + 1}`; b.ariaPressed = n === d.n; e.append(b); } return e; };
  const part = (t, rows, none) => [el("h4", "", t), ...(rows.length ? rows.map(row) : [el("p", "", none)])];
  box.replaceChildren(row(lvPc), ...part("Apps", LV.programs, "No app has made a sound yet. Play something in one and it shows up here."), ...part("Microphones", LV.mics, "No microphone is plugged in.")); box.scrollTop = top;
}
function lvMarks() { for (const b of $$(".dj-pass")) b.classList.toggle("on", LV.on.some(Boolean)); if (LV.open) lvList(); }
function lvPanel(at) {
  if (LV.open) return lvShut(); LV.open = true; const p = el("div"); p.id = "dj-src"; p.setAttribute("role", "dialog"); p.setAttribute("aria-label", "Live sound on a deck");
  p.innerHTML = `<header><b>Live sound on a deck</b><small>1 and 2 put it on that deck. Drag works too.</small></header><div id="dj-src-list"></div><label class="switch"><span>Only hear it through the deck<small>The app is turned down in Windows meanwhile, and back up when the deck lets go.</small></span><input type="checkbox"${LV.dim ? " checked" : ""}><i></i></label>`;
  $("input", p).onchange = (e) => { LV.dim = e.target.checked; localStorage.djDim = LV.dim ? "1" : "0"; for (const n of [0, 1]) { const x = LV.on[n]; if (x && x.worker) djLiveOn(n, x.src).catch(quietly); } };
  document.body.append(p); const r = at.getBoundingClientRect(); p.style.top = r.bottom + 8 + "px"; p.style.right = Math.max(10, innerWidth - r.right) + "px"; if (p.offsetLeft < 8) { p.style.right = "auto"; p.style.left = "8px"; } spring(p, [{ opacity: 0, transform: "translateY(-12px) scale(.94)" }, { opacity: 1, transform: "none" }], { ms: 560 }); at.ariaExpanded = "true"; LV.from = at;
  lvLook().catch(quietly); LV.timer = setInterval(() => lvLook().catch(quietly), 1600); LV.away = (e) => { if (e.type === "keydown" ? e.key === "Escape" : !p.contains(e.target) && !at.contains(e.target) && !e.target.closest("#toast, #dj-info0, #dj-info1, #dj-stage, #dj-lanes, #space canvas")) { lvShut(); if (e.type === "keydown") e.stopPropagation(); } }; addEventListener("pointerdown", LV.away, true); addEventListener("keydown", LV.away, true);
}
function lvShut() { LV.open = false; clearInterval(LV.timer); removeEventListener("pointerdown", LV.away, true); removeEventListener("keydown", LV.away, true); if (LV.from) LV.from.ariaExpanded = "false"; const p = $("#dj-src"); if (p) p.remove(); }
function lvButton(cls) { const b = btn("", "dj-pass " + cls, () => lvPanel(b), "Play the sound of an app, the whole PC or a microphone on a deck"); b.innerHTML = '<svg viewBox="0 0 20 20"><path d="M2.500 10h3l1.800-5 3 10 2-7 1.200 2h4"/></svg><span>Passthrough</span>'; return b; }
