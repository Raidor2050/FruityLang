// Kimbala's Listen button: you play your own kalimba, and what you play is written on the piano roll
// of this sound.
//
// The microphone's sound is kept here. While you play, its last seconds go to the daemon a few times
// a second (studio/tines.py) and the notes it hears light up; at the end the whole take is read once
// more, carefully, and becomes notes: in the open pattern when they fit there, or else in a new one.
"use strict";

const KL = { f: null, on: false, turn: 0, stream: null, node: null, from: null, parts: [], seen: [], t: 0, level: 0, busy: false, take: null, snap: localStorage.klSnap ?? "1" };
const KL_LONG = 290;  // seconds in one go

function klDress(f) {
  const bar = el("div", "kl"), b = btn("", "kl-go", () => (KL.on ? klDone() : klStart(f)), "Play your own kalimba: its notes go onto the piano roll"), say = el("span", "kl-say"), cv = el("canvas", "kl-notes");
  b.append(el("i"), el("b", "", "Listen")); f.kl = { bar, b, say, cv }; bar.append(b, btn("Play your kalimba", "kl-act kl-learn", () => klnOpen(f), "Pick a song and learn it: the notes rise to the tines, and your kalimba is listened to"), cv, say); f.el.append(bar); klSay(f, "");
}
function klSay(f, text, acts = []) { if (!f.kl) return; f.kl.say.replaceChildren(text, ...acts.map(([t, fn, on]) => btn(t, "kl-act" + (on ? " on" : ""), fn))); }
function klLook(f, state) { f.kl.bar.dataset.state = state; f.kl.b.querySelector("b").textContent = state === "on" ? "Done" : "Listen"; f.kl.b.ariaPressed = state === "on"; }

async function klStart(f) {
  if (KL.on || KL.busy) return; const turn = ++KL.turn, id = localStorage.mic, c = ctx(); let stream = null; klSay(f, "Opening the microphone…"); if (f.demo) lyDemo(false);
  try {
    stream = await navigator.mediaDevices.getUserMedia({ audio: { ...(id ? { deviceId: { ideal: id } } : {}), echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: { ideal: 1 } } });
    if (!RC.hasTape) { await c.audioWorklet.addModule("/studio/tape.js"); RC.hasTape = true; } if (turn !== KL.turn || f.gone) throw new DOMException("left", "AbortError");
    const mute = c.createGain(); mute.gain.value = 0; KL.from = c.createMediaStreamSource(stream); KL.node = new AudioWorkletNode(c, "tape", { channelCount: 1, channelCountMode: "explicit" }); KL.from.connect(KL.node).connect(mute).connect(c.destination);
    Object.assign(KL, { f, on: true, stream, parts: [], seen: [], take: null, rate: c.sampleRate, t: performance.now(), at0: patStep(), asked: 0 }); KL.node.port.onmessage = (m) => klTape(m.data[1]); stream.getAudioTracks()[0].onended = () => klDone();
    klLook(f, "on"); klSay(f, playing ? "Listening. Play along, with headphones on" : "Listening. Your first note starts the pattern"); spring(f.kl.b, [{ scale: .9 }, { scale: 1 }]); klLoop();
  } catch (e) {
    if (stream) stream.getTracks().forEach(t => t.stop()); if (e.name === "AbortError") return;
    klSay(f, e.name === "NotFoundError" ? "No microphone found. Plug one in and try again" : e.name === "NotAllowedError" ? "Windows is keeping the microphone from FruityLang" : e.name === "NotReadableError" ? "Another program is using the microphone" : "The microphone didn't start", e.name === "NotAllowedError" ? [["Open Windows settings", () => api("POST", "/system/mic_settings").catch(quietly)]] : []);
  }
}
function klShut() { KL.turn++; KL.on = false; if (KL.stream) KL.stream.getTracks().forEach(t => { t.onended = null; t.stop(); }); try { KL.from.disconnect(); KL.node.disconnect(); } catch { /* already */ } KL.stream = KL.from = KL.node = null; }
function klTape(data) {
  if (!KL.on) return; KL.parts.push(data); let top = 0; for (const v of data) top = Math.max(top, Math.abs(v)); KL.level = Math.max(top, KL.level * .85);
  if (KL.parts.length * data.length / KL.rate > KL_LONG) return klDone(); if (performance.now() - KL.asked > 420 && !KL.busy) { KL.asked = performance.now(); klPeek(); }
}
/** Some of the tape as one run of samples: its last seconds, or all of it. */
function klCut(secs = Infinity) { const size = 1024, many = Math.min(KL.parts.length, Math.ceil(secs * KL.rate / size)), out = new Float32Array(many * size); KL.parts.slice(KL.parts.length - many).forEach((p, i) => out.set(p, i * size)); return [out, (KL.parts.length - many) * size / KL.rate]; }
const klAsk = (x, step = 0) => api("POST", `/suite/tines?rate=${KL.rate}&step=${step}`, new Blob([x.buffer]), { quiet: true });
async function klPeek() {
  KL.busy = true; const turn = KL.turn, [x, from] = klCut(3);
  try { const got = await klAsk(x); if (turn === KL.turn) for (const [t, len, n, v] of got.notes) { if (from && t < .25) continue; const was = KL.seen.find(s => s.n === n && Math.abs(s.t - t - from) < .07); if (was) was.len = Math.max(was.len, len); else { KL.seen.push({ t: t + from, len, n, v, born: performance.now() }); if (KL.f) KL.f.flash = Math.max(KL.f.flash || 0, v / 127); } } } catch { /* the end reads it all again */ }
  KL.busy = false;
}
async function klDone() {
  if (!KL.on) return; const f = KL.f, [x] = klCut(), beat0 = KL.at0; klShut(); klLook(f, "busy"); klSay(f, "Writing down what you played…");
  while (KL.busy) await new Promise(r => setTimeout(r, 40)); KL.busy = true; const step = barLen() / STEPS;
  try {
    const got = await klAsk(x, step); KL.busy = false;
    if (!got.notes.length) { klLook(f, "idle"); return klSay(f, KL.level < .01 ? "It was too quiet to hear. Hold the kalimba closer to the microphone" : "No notes in there. Try again, a little closer to the microphone"); }
    KL.take = { f, got, step, beat0, own: beat0 === null && Math.abs(got.step / step - 1) > .02, at: null }; await klPut();
  } catch (e) { KL.busy = false; klLook(f, "idle"); klSay(f, e.message || "That didn't work"); }
}
/** Which channel this window writes to; on the stage of the Plugins view the sound joins the song first. */
const KL_TO = {
  async ch(f) { if (f.at.startsWith("ch:")) return +f.at.slice(3); const c = await addSound(`${f.p.name}: ${f.p.presets[f.preset].name}`), it = c && P.rack[c.index]; if (!it) return null; if (Object.keys(f.knobs).length) it.knobs = { ...f.knobs }; return c.index; },
};
function klNotes(T) {
  const own = T.own ? T.got.step : T.step, snap = +KL.snap, zero = T.flat ? 0 : T.beat0 === null ? T.got.notes[0][0] : inLag(), from = T.beat0 || 0, out = [];
  for (const [t, len, n, v] of T.got.notes) { let a = (t - zero) / own + from; if (snap) a = Math.round(a / snap) * snap; a = Math.max(0, a); const l = Math.max(.25, len / own); if (!out.some(o => o[2] === n && Math.abs(o[0] - a) < .2)) out.push([+a.toFixed(3), +l.toFixed(3), n, v]); }
  return out.sort((a, b) => a[0] - b[0] || a[2] - b[2]);
}
async function klPut() {
  const T = KL.take, f = T.f; if (T.ch === undefined) T.ch = await KL_TO.ch(f); if (T.ch === null || !P.rack[T.ch]) { klLook(f, "idle"); return klSay(f, "Add Kimbala to the song first, then listen"); }
  const k = String(T.ch), notes = klNotes(T), last = Math.max(...notes.map(n => n[0])), need = Math.max(1, Math.min(256, Math.ceil((last + 1) / STEPS)));
  if (T.pid && pat(T.pid)) edit(() => { const p = pat(T.pid); p.bars = Math.max(T.bars, need); p.roll[k] = klFit(notes, p.bars); });  // another grid for the same take
  else edit(() => {
    let p = pat(sel); const empty = (q) => !Object.keys(q.rows || {}).some(c => (q.rows[c] || []).some?.(Boolean)) && !Object.values(q.roll || {}).some(r => r.length);
    if (!p || p.audio || notesOf(p, T.ch).length || (need > p.bars && !empty(p))) { p = { id: uid("p"), name: klName(), color: (P.rack[T.ch].color) || COLORS[P.patterns.length % COLORS.length], bars: need, rows: {}, notes: {}, roll: {} }; P.patterns.push(p); }
    T.pid = p.id; T.bars = p.bars; p.bars = Math.max(p.bars, need); p.roll = p.roll || {}; if (p.rows) delete p.rows[k]; p.roll[k] = klFit(notes, p.bars); sel = p.id; R.ch = k; R.sel.clear();
  });
  T.count = notes.length; klLook(f, "idle"); klTold();
}
const klFit = (notes, bars) => notes.filter(n => n[0] < bars * STEPS).map(n => [n[0], Math.min(n[1], bars * STEPS - n[0]), n[2], n[3]]);
function klName() { let i = 1; while (P.patterns.some(p => p.name === `Kimbala ${i}`)) i++; return `Kimbala ${i}`; }
function klTold() {
  const T = KL.take, f = T.f, off = T.got.cents, grid = (v, t) => [t, () => { KL.snap = localStorage.klSnap = v; klPut(); }, KL.snap === v];
  klSay(f, `${T.count} ${T.count === 1 ? "note" : "notes"}${Math.abs(off) > 9 ? `. Your kalimba is ${Math.abs(off)} cents ${off > 0 ? "high" : "low"}` : ""}`, [["Piano roll", () => { sel = T.pid; R.ch = String(T.ch); R.auto = ""; goView("roll"); }], grid("0", "As played"), grid("1", "1/16"), grid("2", "1/8"),
    ...(Math.abs(T.got.step / T.step - 1) > .02 && T.beat0 === null ? [["Fit the song's tempo", () => { T.own = !T.own; klPut(); }, T.own]] : [])]);
}
function klLoop() {
  const f = KL.f; if (!KL.on || !f) return; if (f.gone || !f.el.isConnected) { klShut(); klLook(f, "idle"); return; } requestAnimationFrame(klLoop); const cv = f.kl.cv, w = cv.clientWidth, h = cv.clientHeight; if (!w) return;
  const g = sizeCanvas(cv, w, h), ink = f.p.look.split(" "), now = KL.parts.length * 1024 / KL.rate, wide = 5, ns = KL.seen.map(s => s.n), lo = Math.min(57, ...ns), hi = Math.max(84, ...ns); g.clearRect(0, 0, w, h); f.kl.b.style.setProperty("--l", Math.min(1, Math.sqrt(KL.level) * 1.5).toFixed(3));
  for (const s of KL.seen) { const x = w - (now - s.t) / wide * w; if (x + s.len / wide * w < 0) continue; const y = h - (s.n - lo + .5) / (hi - lo + 1) * h, age = Math.min(1, (performance.now() - s.born) / 420), pop = still.matches ? 1 : 1 + 1.4 * (1 - age) ** 3; g.globalAlpha = .45 + .55 * s.v / 127; g.fillStyle = "#" + (age < 1 ? ink[1] : ink[0]); g.beginPath(); g.roundRect(x, y - 2.5 * pop, Math.max(5, Math.min(s.len, now - s.t) / wide * w), 5 * pop, 3); g.fill(); } g.globalAlpha = 1;
}
LY_OWN.kimbala = { dress: klDress };
