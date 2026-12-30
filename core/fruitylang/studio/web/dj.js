// The Mix/DJ tab: two decks, the crate they are fed from, and everything a hand can do to them.
// The sound is dj-worklet.js, the pictures dj-view.js, controllers dj-pads.js, and the director
// that can plan and play a transition dj-dream.js. Shares app.js's and views.js's names.
"use strict";
const DJ = {
  built: false, on: false, ctx: null, node: null, rows: [], find: "", sort: !localStorage.djList ? "match" : localStorage.djList === "here" ? "place" : "order", look: "list", chosen: -1, shift: false, mode: "smooth", range: .08, zoom: 105, making: null, splitting: null, stemsAsk: null,
  c: {}, watch: {}, quant: true, phones: { mix: 0, level: .8, master: false, split: false }, tape: null, log: [], set: [], played: new Set(), vu: [0, 0], gone: [], layouts: null,
  lists: [], list: localStorage.djList || "", sel: new Set(), ver: 0, memo: null, fits: new Map(), hear: null, wait: null,
};
const deckOf = (n) => ({ n, id: "", row: null, wave: null, beats: null, voice: null, pos: 0, est: 0, v: 0, on: false, cue: 0, loop: null, speed: 1, locked: false, touch: false, peak: [0, 0, 0, 0], glow: [0, 0, 0, 0], sync: false, slip: false, lock: true, semis: 0, pads: "cue", fx: "echo", fxBeats: .5, fxOn: false, stems: {}, loading: 0, spin: 0, over: false, t: 0, busy: 0, burst: 0, phrase: -1 });
const DK = [deckOf(0), deckOf(1)], DCOL = ["#ff8a3d", "#4fd8ff"], SR = 44100;
const KIND = { intro: ["Intro", "#8b9cff"], verse: ["Groove", "#4ff0b8"], build: ["Build", "#ffd84d"], drop: ["Drop", "#ff5d6e"], chorus: ["Peak", "#ff7ad9"], break: ["Break", "#4fd8ff"], outro: ["Outro", "#a98bff"] };
const kindOf = (k) => KIND[k] || KIND.verse;
const djClamp = (x, a, b) => Math.max(a, Math.min(b, x));
const say2 = (s) => { s = Math.max(0, s); return `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`; };
const camOf = (r) => { const m = /^(\d+)([AB])$/.exec((r && r.camelot) || ""); return m ? { n: +m[1], a: m[2] === "A" } : null; };
const keyHue = (c) => (c ? (c.n * 30 + 340) % 360 : 40);
const keyColor = (r, l = 68) => { const c = camOf(r); return c ? `hsl(${keyHue(c)} ${c.a ? 82 : 96}% ${l}%)` : "#857d70"; };
/** The key a deck sounds in now, moved along the wheel by its key shift. */
const heardKey = (d) => { const c = camOf(d.row); if (!c) return null; const n = d.lock ? d.semis : Math.round(12 * Math.log2(d.speed || 1)) + d.semis; return { n: ((c.n - 1 + n * 7) % 12 + 12) % 12 + 1, a: c.a }; };
const camText = (c) => (c ? c.n + (c.a ? "A" : "B") : "");
/** 0: the same or next door, 1: close, 2: a lift, 3+: they rub. */
function keyGap(a, b) { if (!a || !b) return 1; const s = Math.min((a.n - b.n + 12) % 12, (b.n - a.n + 12) % 12); return a.a === b.a ? (s <= 1 ? 0 : s === 2 ? 1 : s === 5 ? 2 : 3) : s === 0 ? 0 : s === 1 ? 1 : 3; }
const tempoGap = (a, b) => { if (!a || !b) return 1; let r = b / a; while (r > 1.42) r /= 2; while (r < .71) r *= 2; return Math.abs(r - 1); };

// ── sound ────────────────────────────────────────────────────────────────
const djSend = (m, move) => { DV.felt = performance.now(); if (DJ.node) DJ.node.port.postMessage(m, move || []); };
async function djSound() {
  if (DJ.node) { if (DJ.ctx.state === "suspended") DJ.ctx.resume(); return; }
  if (DJ.starting) return DJ.starting;
  return (DJ.starting = (async () => {
    const how = { sampleRate: 44100, latencyHint: "interactive" }; if (localStorage.djSilent) how.sinkId = { type: "none" };
    let A; try { A = new AudioContext(how); } catch { A = new AudioContext(localStorage.djSilent ? { sinkId: { type: "none" } } : {}); }
    await A.audioWorklet.addModule("/studio/dj-worklet.js?" + Date.now());
    const node = new AudioWorkletNode(A, "fruity-decks", { numberOfInputs: 2, numberOfOutputs: 2, outputChannelCount: [2, 2] }); node.connect(A.destination, 0);
    node.port.onmessage = (e) => djHeard(e.data); node.onprocessorerror = () => { toast("The decks stopped. Open the tab again", true); DJ.node = DJ.starting = null; };
    DJ.ctx = A; DJ.node = node; if (!localStorage.djSilent && A.setSinkId) { if (localStorage.djSpeaker) A.setSinkId(localStorage.djSpeaker).catch(quietly); else { IO.made.add(A); ioFollow().catch(quietly); } }
    for (const k in DJ.c) djApply(k); djSend({ k: "mode", v: DJ.mode }); djJogSend(); djSend({ k: "syncs", beat: localStorage.djSyncs !== "bpm" }); djSend({ k: "phones", v: DJ.phones }); if (localStorage.djEar) djEar(localStorage.djEar).catch(quietly);
  })().catch((e) => { DJ.starting = null; toast("The decks couldn't start: " + e.message, true); throw e; }));
}
/** The headphones on a sound card of their own. "": none. */
async function djEar(id) {
  if (DJ.ear) { DJ.ear.pause(); DJ.ear.srcObject = null; DJ.ear = null; } localStorage.djEar = id || ""; if (!id || !DJ.node || localStorage.djSilent) return;
  const out = DJ.ctx.createMediaStreamDestination(); DJ.node.connect(out, 1); const a = new Audio(); a.srcObject = out.stream; if (a.setSinkId) await a.setSinkId(id); await a.play(); DJ.ear = a;
}
function djHeard(m) {
  if (m.pic) return lvPic(m); if (m.tape) return djReel(m.tape); if (m.bug) return console.error("decks:", m.bug); if (!m.d) return;
  const now = performance.now(), late = now - m.t * 1000; DJ.late = DJ.late === undefined || late < DJ.late || late - DJ.late > 150 ? late : DJ.late + .04; const told = m.t * 1000 + DJ.late; DJ.lim = m.lim; DJ.vu = m.vu.map((v, i) => Math.max(v, (DJ.vu[i] || 0) * .86));
  m.d.forEach((r, i) => {
    const d = DK[i]; if (r.id !== d.id) return; const was = d.on; d.pos = r.pos; d.v = r.v; d.t = told; d.on = r.on; d.hold = r.hold; d.speed = r.speed; d.cue = r.cue; d.loop = r.loop; d.locked = r.locked; d.off = r.off; d.away = r.away; d.touch = r.touch; if (r.live && d.row) lvHeard(d, r);
    if (d.tied !== r.tied || d.beatOn !== r.beatOn) { d.tied = r.tied; d.beatOn = r.beatOn; dpMarks(); } djShowTempo(d);
    r.peak.forEach((p, k) => (d.peak[k] = Math.max(p, d.peak[k] * .84))); if (was !== d.on) { djMark(i); djLead(); if (d.on) djStarted(d); } if (r.over && !d.over) djEnded(d); d.over = r.over;
  });
  djLights();
}
/** Which deck the other follows: the one that plays, or that has played longest. */
function djLead() {
  const [a, b] = DK; const had = DJ.lead, A = a.row && a.row.live && b.row, B = b.row && b.row.live && a.row; if (A || B) DJ.lead = A && a.sure ? 0 : B && b.sure ? 1 : A && !B ? 1 : B && !A ? 0 : DJ.lead || 0; else if (a.on && !b.on) DJ.lead = 0; else if (b.on && !a.on) DJ.lead = 1; else if (DJ.lead === undefined) DJ.lead = 0; if (had !== DJ.lead) djLeadTo(DJ.lead);
}
/** This deck is the sync master: the other one follows it. It goes on at the tempo it plays at. */
function djLeadTo(n) { DJ.lead = n; djSend({ k: "lead", v: n }); djMark(0); djMark(1); }
/** The tempo slider stands where the deck plays, also while it follows the other one. */
function djShowTempo(d) { const name = `${d.n}.tempo`, v = djClamp((d.speed - 1) / (2 * DJ.range) + .5, 0, 1); if (d.tied) d.free = false; else if (d.free !== false) return; else { d.free = true; DP.relax[d.n] = null; } if (Math.abs((DJ.c[name] ?? .5) - v) < .0004) return; DJ.c[name] = v; for (const f of DJ.watch[name] || []) f(v, "dream"); }
/** Sync, as on a Pioneer player: the tempo and the beat of the master, at once. */
function djSync(d, on, rate) {
  const o = DK[1 - d.n]; if (on && d.row && d.row.live) { if (d.row.live === "mic") return toast("A microphone has no beat to sync"); if (!o.row || o.row.live) return toast("Live sound keeps its own tempo. Put a song on the other deck and it follows"); if (!d.sure) return toast("Still finding its beat"); djLeadTo(d.n); toast(`Deck ${o.n + 1} follows it`); return djSync(o, true); } if (on && o.row && o.row.live === "mic") return toast("A microphone has no beat to follow"); if (on && DJ.lead !== o.n && o.row && !d.on) djLeadTo(o.n); d.sync = on; if (rate !== undefined) d.rate = rate; djSend({ k: "sync", d: d.n, on, rate: d.rate || 0 }); djMark(d.n); if (on && DJ.lead === d.n && o.row) toast(`Deck ${d.n + 1} is the master: deck ${o.n + 1} follows it when its Sync is on`);
}
function djSyncMenu(d, at) {
  const beat = localStorage.djSyncs !== "bpm", kind = (b) => { localStorage.djSyncs = b ? "beat" : "bpm"; djSend({ k: "syncs", beat: b }); }, rate = d.rate || 0;
  djMenu(at, [["Beat sync: the tempo and the beat", () => kind(true), beat ? "on" : ""], ["BPM sync: only the tempo", () => kind(false), beat ? "" : "on"], [`Make deck ${d.n + 1} the master`, () => DO.lead(d, true), DJ.lead === d.n ? "on" : ""], ...[[0, "Same, half or double, whichever is closest"], [1, "The master's tempo"], [2, "Twice the master's tempo"], [.5, "Half the master's tempo"]].map(([r, t]) => [t, () => djSync(d, true, r), rate === r ? "on" : ""])]);
}
function djStarted(d) {
  DJ.rest = null; djGive(); showPlay(); d.began = performance.now(); const r = d.row; if (!r || r.live || DJ.played.has(r.id)) return; const id = r.id;
  setTimeout(() => { if (d.on && d.id === id && !DJ.played.has(id)) { DJ.played.add(id); DJ.set.push({ id, title: r.title, artist: r.artist, energy: r.energy || 5, at: DJ.tape ? DJ.tape.seconds : 0, when: Date.now() }); api("PATCH", `/dj/track/${id}`, { played: true }, { quiet: true }).catch(quietly); djArc(); } }, 9000);
}

// ── the decks and the playlist ───────────────────────────────────────────
// Two players, each with its own place, tempo and keys. Whichever starts is heard, and the other
// waits where it is, unless both are wanted at once.
const djBoth = () => localStorage.djBoth === "1", djOn = () => DK.some(d => d.on), songOn = () => playing || TRY.playing || LS.on;
const djTaking = () => RC.phase !== "idle" || LS.on || HUM.on || KR.on;  // a take of yours is never cut short
/** A deck starts: the playlist waits at its place. */
function djGive() { if (djBoth() || djTaking()) return; if (DR.on) drumHush(); if (playing) pause(); else if (TRY.playing) stop(); }
/** The playlist starts: the decks wait at theirs. */
function djHush() { const on = DK.filter(d => d.on); if (djBoth() || !on.length) return; for (const d of on) djSend({ k: "play", d: d.n, on: false }); DJ.rest = on.map(d => d.n); }
/** The playlist sounds now, whoever started it. One asked for before the deck was gives way to it. */
function djMeet() { const asked = PLAY_ASKED; PLAY_ASKED = 0; if (djOn() && !djBoth()) asked && asked > performance.now() - 3000 && DK.some(d => d.on && d.began > asked) ? djGive() : djHush(); }
/** Play and Stop at the top belong to the decks while they are in view. */
async function djTopPlay() {
  if (djOn()) { DJ.rest = DK.filter(d => d.on).map(d => d.n); for (const n of DJ.rest) djSend({ k: "play", d: n, on: false }); return; }
  let go = (DJ.rest || []).map(n => DK[n]).filter(d => d.row); if (!go.length) go = [DK[DJ.lead || 0].row ? DK[DJ.lead || 0] : DK.find(d => d.row)].filter(Boolean); if (!go.length) return toast("Drag a song onto a deck first");
  await djSound(); for (const d of go.sort((a, b) => (b.n === DJ.lead) - (a.n === DJ.lead))) djSend({ k: "play", d: d.n, on: true });
}
function djTopStop() { squash($("#stop")); DJ.rest = null; for (const d of DK) if (d.on) { djSend({ k: "cue", d: d.n, down: true }); djSend({ k: "cue", d: d.n, down: false }); } if (songOn()) stop(); }
function djTogether() { localStorage.djBoth = djBoth() ? "" : "1"; djBothMark(); if (!djBoth() && djOn()) djGive(); toast(djBoth() ? "The playlist and the decks can play at once" : "The playlist waits while a deck plays"); }
function djBothMark() { const b = $("#dj-both"); if (b) { b.classList.toggle("on", djBoth()); b.ariaPressed = djBoth(); } }
/** Keys that still do what they do elsewhere. The others would change the song behind the decks. */
const djLets = (e) => !(e.ctrlKey || e.metaKey || e.altKey) && (/^(Digit[1-9])$/.test(e.code) || ["/", "?", "Escape", "b", "B"].includes(e.key));
function djEnded(d) { if (DM.auto) dmEnded(d); }

// ── a value anything can turn: the screen, a controller, the director ─────
const DEF = { hi: .5, mid: .5, low: .5, filter: .5, fader: 1, trim: .5, tempo: .5, phones: 0, x: .5, master: .8, phonesMix: 0, phonesLevel: .8, fxLevel: .5 };
// how loud things were stays from one time to the next
const DJ_KEEP = ["master", "phonesMix", "phonesLevel"]; try { const was = JSON.parse(localStorage.djLevels || "{}"); for (const k of DJ_KEEP) if (typeof was[k] === "number") DJ.c[k] = Math.max(0, Math.min(1, was[k])); } catch { /* as they come */ }
const eqGain = (v) => (v <= .5 ? Math.pow(v * 2, 1.7) : Math.pow(10, (v - .5) * 2 * 6 / 20));
function djSet(name, v, by = "hand") {
  v = djClamp(v, 0, 1); if (by !== "dream" && by !== "init") dmGrabbed(name); if (DJ.c[name] === v) return; if (name.endsWith(".tempo") && DK[+name[0]].tied) { if (!DJ.toldTempo || performance.now() - DJ.toldTempo > 20000) { DJ.toldTempo = performance.now(); toast(`It follows deck ${2 - +name[0]}. Press Sync to let it go`); } return; } DJ.c[name] = v; djApply(name); if (DJ_KEEP.includes(name)) localStorage.djLevels = JSON.stringify(Object.fromEntries(DJ_KEEP.map(k => [k, djGet(k)]))); for (const f of DJ.watch[name] || []) f(v, by);
}
const djGet = (name) => (DJ.c[name] === undefined ? DEF[name.split(".").pop()] ?? 0 : DJ.c[name]);
function djApply(name) {
  const [a, b] = name.split("."), v = DJ.c[name]; if (b === undefined) {
    if (a === "x") djSend({ k: "x", v: v * 2 - 1 }); else if (a === "master") djSend({ k: "master", v: Math.pow(v / .8, 2) }); else if (a === "phonesMix") djPhones({ mix: v }); else if (a === "phonesLevel") djPhones({ level: v }); else if (a === "fxLevel") for (const d of DK) djSend({ k: "fx", d: d.n, v: { depth: v } }); return;
  }
  const d = +a, set = (o) => djSend({ k: "set", d, v: o });
  if (b === "hi") set({ hi: eqGain(v) }); else if (b === "mid") set({ mid: eqGain(v) }); else if (b === "low") set({ lo: eqGain(v) }); else if (b === "trim") set({ gain: Math.pow(10, (v - .5) * 24 / 20) * (v < .02 ? 0 : 1) }); else if (b === "fader") set({ fader: Math.pow(v, 1.6) }); else if (b === "filter") set({ filter: Math.abs(v - .5) < .02 ? 0 : v * 2 - 1 }); else if (b === "phones") set({ cue: v > .5 ? 1 : 0 });
  else if (b === "tempo") { DK[d].pitch = 1 + (v - .5) * 2 * DJ.range; set({ pitch: DK[d].pitch }); djMark(d); }
}
function djPhones(o) { Object.assign(DJ.phones, o); djSend({ k: "phones", v: o }); }
function djWatch(name, f) { (DJ.watch[name] = DJ.watch[name] || []).push(f); f(djGet(name), "init"); }

// ── where a song is ──────────────────────────────────────────────────────
const posOf = (d) => d.est;               // samples of the song, as it is heard now
function beatAt(d, pos = d.est) { const b = d.beats; if (!b || b.length < 2) return 0; let lo = 0, hi = b.length - 2; while (lo < hi) { const m = (lo + hi + 1) >> 1; if (b[m] <= pos) lo = m; else hi = m - 1; } return lo + (pos - b[lo]) / (b[lo + 1] - b[lo]); }
function posAt(d, beat) { const b = d.beats; if (!b || b.length < 2) return 0; const i = djClamp(Math.floor(beat), 0, b.length - 2); return b[i] + (beat - i) * (b[i + 1] - b[i]); }
const djBar = (d, pos) => (beatAt(d, pos) - (d.row ? d.row.down : 0)) / 4;
/** The part of the song it is in: how far through, how many beats are left, and what comes. */
function partAt(d, pos = d.est) {
  const ps = d.row && d.row.phrases; if (!ps || !ps.length || !d.beats) return null; const bar = djBar(d, pos); let i = ps.length - 1; while (i > 0 && ps[i].bar > bar) i--;
  const p = ps[i], next = ps[i + 1] || null; return { i, p, bar, done: djClamp((bar - p.bar) / p.bars, 0, 1), left: Math.max(0, (p.bar + p.bars - bar) * 4), next };
}
/** While it follows, a deck has the master's tempo, or half or twice that: the same number on both. */
function bpmNow(d) { if (!d.row) return 0; const own = d.row.tempo * (d.speed || 1), o = d.tied && DK[1 - d.n]; if (!o || !o.row) return own; const to = o.row.tempo * (o.speed || 1); return to * Math.pow(2, Math.round(Math.log2(own / to))); }
const beatSecs = (d) => 60 / (bpmNow(d) || 120);
const snapBeat = (d, pos) => (DJ.quant && d.beats ? Math.max(0, posAt(d, Math.round(beatAt(d, pos)))) : pos);

// ── onto a deck ──────────────────────────────────────────────────────────
async function djBytes(path) { const r = await fetch("/api/v1" + path, { headers: { "X-Fruity-Token": TOKEN } }); if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error((j.error && j.error.message) || "That song can't be loaded"); } return r.arrayBuffer(); }
/** A song's sound as it comes in: the deck has it after the first seconds, the rest follows while it plays. */
function djPour(id) {
  const got = []; let size = 0, over = false, bad = null, wake = [], put = null, gone = 0; const told = () => { for (const f of wake.splice(0)) f(); };
  const move = () => { while (put && got.length) { if (!put.fine()) { got.length = 0; return false; } const x = got.shift(); djSend({ k: "pour", d: put.n, id, at: gone, x }, [x.buffer]); gone += x.length; } return true; };
  (async () => {
    const r = await fetch(`/api/v1/dj/sound/${id}`, { headers: { "X-Fruity-Token": TOKEN } }); if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error((j.error && j.error.message) || "That song can't be loaded"); }
    const from = r.body.getReader(); let some = new Uint8Array(1 << 19), k = 0; const full = () => { if (k) got.push(new Int16Array(some.buffer, 0, k >> 1).slice()); k = 0; };
    for (;;) { const { done, value } = await from.read(); if (done) break; let at = 0; while (at < value.length) { const n = Math.min(value.length - at, some.length - k); some.set(value.subarray(at, at + n), k); k += n; at += n; if (k === some.length) full(); } size += value.length; if (!move()) return from.cancel(); told(); }
    full(); move();
  })().catch((e) => (bad = e)).finally(() => { over = true; told(); });
  return { async until(bytes) { while (size < bytes + (1 << 19) && !over) await new Promise(f => wake.push(f)); if (bad) throw bad; }, async onto(n, fine) { put = { n, fine }; move(); while (!over) await new Promise(f => wake.push(f)); if (bad && fine()) throw bad; } };
}
const gridOf2 = (r) => Float64Array.from(r.beats && r.beats.length ? r.beats : Array.from({ length: Math.max(2, Math.floor((r.seconds - (r.first || 0)) * r.tempo / 60) + 1) }, (_, i) => (r.first || 0) + i * 60 / r.tempo), (s) => s * SR);
const autoGain = (r) => djClamp(Math.pow(10, (-11 - (r.loud ?? -11)) / 20), .2, 2.6);
async function djLoad(n, id, { quiet = false, cueAt = null } = {}) {
  if (String(id).startsWith("live:")) { djLiveOn(n, lvFind(id.slice(5))).catch((e) => toast(e.message, true)); return false; } const d = DK[n], r0 = DJ.rows.find(r => r.id === id); if (!r0) return false; if (r0.state === "error") { toast(r0.error); return false; }
  if (d.on && !d.row.live) { toast(`Deck ${n + 1} is playing. Stop it first`); squash($(`#dj-info${n}`)); return false; }
  if (r0.state !== "ready") { if (DJ.wait) djWait(DJ.wait.n, false); DJ.wait = { n, id }; djWait(n, true); toast(`${r0.kind === "clip" ? "Getting it ready" : "Listening to it first"}. It goes onto deck ${n + 1} in a moment`); api("POST", `/dj/first/${id}`, undefined, { quiet: true }).catch(quietly); return false; } if (DJ.wait && DJ.wait.n === n) DJ.wait = null;
  const turn = ++d.loading; await djSound(); djWait(n, true);
  try {
    const pour = djPour(id), [row, wave] = await Promise.all([api("GET", `/dj/track/${id}`, undefined, { quiet: true }), djBytes(`/dj/wave/${id}`)]), beats0 = gridOf2(row), first = Math.max(0, cueAt !== null ? cueAt : row.cues && row.cues[0] ? row.cues[0].at * SR : beats0[row.down] || 0); await pour.until((first / SR + 8) * SR * 4); if (turn !== d.loading) return false; if (LV.on[n]) { djLiveOff(n); d.loading = turn; }
    Object.assign(d, { id, row, wave: new Uint8Array(wave), beats: beats0, voice: null, on: false, over: false, loop: null, away: null, semis: 0, stems: {}, est: 0, pos: 0, spin: 0, phrase: -1, cue: 0, v: 0, slip: false, fxOn: false, burst: 0, over2: null });
    d.est = d.pos = d.cue = first; const main = new Int16Array((row.frames || Math.round(row.seconds * SR)) * 2); djSend({ k: "load", d: n, id, main, beats: Float64Array.from(d.beats), parts: {}, cue: d.cue, auto: autoGain(row) }, [main.buffer]); pour.onto(n, () => d.loading === turn && d.id === id).catch((e) => toast(e.message, true));
    if (DJ.lead === n && DK[1 - n].row) djLeadTo(1 - n); djSend({ k: "sync", d: n, on: d.sync, rate: d.rate || 0 }); djSend({ k: "set", d: n, v: { quant: DJ.quant, slip: false, lock: d.lock, semis: 0 } }); djSend({ k: "slip", d: n, on: false }); djSend({ k: "fx", d: n, v: { kind: d.fx, on: false, beats: d.fxBeats } }); djLead();
    djLanded(n); djKeepDecks(); djCrate(); dmPlanSoon(); setTimeout(() => { const x = DK.some(d => d.on) && djNext(); if (x) djSoon(x.id); }, 5000); if (Object.keys(row.parts || {}).length) djParts(d, turn).catch(quietly); return true;
  } catch (e) { toast(e.message, true); return false; } finally { if (turn === d.loading) djWait(n, false); }
}
async function djParts(d, turn = d.loading) {
  const parts = {}, move = []; const id = d.id; for (const k of Object.keys(d.row.parts)) { const x = new Int16Array(await djBytes(`/dj/sound/${id}?part=${k}`)); if (turn !== d.loading) return; if (k === "vocals") d.voice = djVoice(x); parts[k] = x; move.push(x.buffer); }
  djSend({ k: "parts", d: d.n, id, parts }, move); djInfo(d.n); dmPlanSoon();
}
/** Where there is singing: how loud the voice is, ten times a second. */
function djVoice(x) { const step = SR / 10 * 2, n = Math.floor(x.length / step), v = new Float32Array(n); let top = 1; for (let i = 0; i < n; i++) { let s = 0; for (let k = i * step; k < (i + 1) * step; k += 14) s += x[k] * x[k]; v[i] = Math.sqrt(s / (step / 14)); if (v[i] > top) top = v[i]; } for (let i = 0; i < n; i++) v[i] = v[i] / top > .1 ? v[i] / top : 0; return v; }
const singing = (d, pos = d.est, room = 0) => { if (!d.voice) return 0; const i = Math.floor(pos / SR * 10); let m = 0; for (let k = i; k <= i + room; k++) m = Math.max(m, d.voice[k] || 0); return m; };

// ── what buttons do ──────────────────────────────────────────────────────
const STEMS = ["vocals", "rest", "bass", "drums"], STEM_NAME = { vocals: "Vocals", rest: "Music", bass: "Bass", drums: "Drums" };
const FXS = { echo: "Echo", space: "Space", roll: "Roll", flanger: "Flanger", gate: "Gate", crush: "Crush" }, LOOPS = [1 / 8, 1 / 4, 1 / 2, 1, 2, 4, 8, 16], JUMPS = [-16, -8, -4, -1, 1, 4, 8, 16];
const djFrac = (n) => (n >= 1 ? String(n) : `1/${Math.round(1 / n)}`);
const PADS = { cue: "Hot cues", loop: "Loops", jump: "Jumps", stems: "Stems", fx: "Effects", shots: "Shots" };
const need = (d) => { if (d.row) return true; toast(`Deck ${d.n + 1} is empty. Drag a song onto it`); squash($("#dj-crate")); return false; };
const DO = {
  /** Held: the second job of the other buttons. Tapped twice with nothing between: the pads of its deck go on to what is next. */
  shift(d, down) {
    DJ.shift = down; $("#dj").classList.toggle("shift", down); if (!d || !down) return; const now = performance.now(), twice = d.tapped && now - d.tapped < 500; DK.forEach(x => (x.tapped = 0));
    if (twice) DO.modeNext(d); else d.tapped = now;
  },
  async play(d, down) { if (!down || !need(d)) return; await djSound(); if (d.hold) return djSend({ k: "play", d: d.n, on: true }); djSend({ k: "play", d: d.n }); },
  async cue(d, down) { if (!d.row) { if (down) need(d); return; } await djSound(); djSend({ k: "cue", d: d.n, down }); },
  start(d, down) { if (down && d.row && d.row.live) return djSend({ k: "now", d: d.n }); if (down && need(d)) djSend({ k: "seek", d: d.n, at: d.beats[d.row.down] || 0, line: true }); },
  /** On, on the beat again once a hand has moved it off, or off. Held for a second: this deck is the master. */
  sync(d, down) {
    clearTimeout(d.held); if (down && DJ.shift) { d.letGo = false; return DO.keySync(d, true); } if (!down) { if (d.letGo) { d.letGo = false; djSync(d, false); } return; } if (!need(d)) return; d.held = setTimeout(() => { d.letGo = false; DO.lead(d, true); }, 900);
    if (!d.sync || (DJ.lead !== d.n && d.beatOn === false && localStorage.djSyncs !== "bpm")) djSync(d, true); else d.letGo = true;
  },
  lead(d, down) { if (down && need(d) && DJ.lead !== d.n) { djLeadTo(d.n); toast(`Deck ${d.n + 1} is the master`); } },
  phones(d, down) { if (down) djSet(`${d.n}.phones`, djGet(`${d.n}.phones`) > .5 ? 0 : 1); },
  masterCue(d, down) { if (!down) return; djPhones({ master: !DJ.phones.master }); djMarks(); },
  dream(d, down) { if (down) dmPress(); },
  lock(d, down) { if (!down) return; d.lock = !d.lock; djSend({ k: "set", d: d.n, v: { lock: d.lock } }); djInfo(d.n); },
  slip(d, down) { if (!down) return; d.slip = !d.slip; djSend({ k: "slip", d: d.n, on: d.slip }); djInfo(d.n); },
  semis(d, by) { d.semis = djClamp(d.semis + by, -12, 12); djSend({ k: "set", d: d.n, v: { semis: d.semis } }); djInfo(d.n); djCrate(); },
  /** Its key moved to fit the other deck, by as little as it takes. */
  fit(d, down) { if (!down || !d.row) return; const o = DK[1 - d.n], want = heardKey(o); if (!camOf(d.row)) return toast(d.row.live ? "Its key isn't known yet" : "This song has no key"); if (!want) return toast(o.row ? "The other deck's key isn't known yet" : "Load a song on the other deck first"); let best = null; for (let n = -6; n <= 6; n++) { const c = camOf(d.row), k = { n: ((c.n - 1 + n * 7) % 12 + 12) % 12 + 1, a: c.a }, s = keyGap(want, k) * 10 + Math.abs(n); if (!best || s < best.s) best = { n, s }; } d.semis = best.n; if (!d.lock) DO.lock(d, true); djSend({ k: "set", d: d.n, v: { semis: d.semis } }); djInfo(d.n); djCrate(); toast(best.n ? `Moved ${best.n > 0 ? "up" : "down"} ${Math.abs(best.n)} ${Math.abs(best.n) === 1 ? "semitone" : "semitones"}: both in key now` : "They are in key already"); },
  /** Key Sync: both songs in keys that fit. Again: its own key, unless the other song changed since. */
  keySync(d, down) { if (!down || !need(d)) return; if (d.semis && d.keyed === d.id && keyGap(heardKey(d), heardKey(DK[1 - d.n])) === 0) { d.semis = 0; d.keyed = ""; djSend({ k: "set", d: d.n, v: { semis: 0 } }); djInfo(d.n); djCrate(); return toast(`Deck ${d.n + 1} is in its own key`); } DO.fit(d, true); d.keyed = d.id; },
  loopIn(d, down) { if (down && d.row) { d.inAt = snapBeat(d, d.est); toast("Loop in"); } },
  loopOut(d, down) { if (!down || !d.row) return; if (d.loop && d.loop.on) return djSend({ k: "loop", d: d.n, off: 1 }); if (d.inAt === undefined) return DO.beatLoop(d, 4); const b = snapBeat(d, d.est); if (b > d.inAt) djSend({ k: "loop", d: d.n, a: d.inAt, b, beats: Math.round(beatAt(d, b) - beatAt(d, d.inAt)), go: true }); },
  reloop(d, down) { if (down) djSend({ k: "loop", d: d.n, again: 1 }); },
  loopHalf(d, down) { if (down) djSend({ k: "loop", d: d.n, scale: .5 }); }, loopTwice(d, down) { if (down) djSend({ k: "loop", d: d.n, scale: 2 }); },
  beatLoop(d, n) { if (!need(d)) return; if (d.loop && d.loop.on && Math.abs(d.loop.beats - n) < .01) return djSend({ k: "loop", d: d.n, off: 1 }); djSend({ k: "loop", d: d.n, beats: n }); },
  jump(d, beats) { if (need(d)) djSend({ k: "skip", d: d.n, beats }); },
  stem(d, k) { if (!need(d)) return; if (d.row.live) return toast("Only songs from the crate can be taken apart"); if (!Object.keys(d.row.parts || {}).length) return djSplit(d.id); d.stems[k] = d.stems[k] === false; djStems(d); },
  onlyStem(d, k) { if (!need(d) || !Object.keys(d.row.parts || {}).length) return DO.stem(d, k); const only = STEMS.every(s => (d.stems[s] === false) === (s !== k)); for (const s of STEMS) d.stems[s] = only || s === k; djStems(d); },
  fx(d, down) { if (!down && down !== undefined) return; d.fxOn = !d.fxOn; djSend({ k: "fx", d: d.n, v: { kind: d.fx, beats: d.fxBeats, depth: djGet("fxLevel"), on: d.fxOn } }); djInfo(d.n); },
  fxHeld(d, kind, down, beats) { djSend({ k: "fx", d: d.n, v: { kind, on: down, beats: beats || d.fxBeats, depth: djGet("fxLevel") } }); d.fxOn = down; if (down) d.fx = kind; djInfo(d.n); },
  fxPick(d, by = 1) { const all = Object.keys(FXS); d.fx = all[(all.indexOf(d.fx) + by + all.length) % all.length]; djSend({ k: "fx", d: d.n, v: { kind: d.fx } }); djInfo(d.n); },
  fxBeats(d, by) { d.fxBeats = djClamp(d.fxBeats * (by > 0 ? 2 : .5), 1 / 16, 4); djSend({ k: "fx", d: d.n, v: { beats: d.fxBeats } }); djInfo(d.n); },
  mode(d, m) { d.pads = m; djPads(d.n); },
  modeNext(d) { const all = Object.keys(PADS); DO.mode(d, all[(all.indexOf(d.pads) + 1) % all.length]); toast(`Deck ${d.n + 1} pads: ${PADS[d.pads]}`); },
  pad(d, i, down) {
    // a pad that is let go ends what it began, also when the pads or Shift changed under the finger
    const from = (d.under = d.under || {}); if (down) from[i] = [d.pads, !!DJ.shift]; const [pads, shift] = from[i] || [d.pads, !!DJ.shift]; if (!down) delete from[i];
    if (pads === "shots") { if (down) djShot(i); return; } if (!d.row) { if (down) need(d); return; }
    if (pads === "cue") { if (down) shift ? DO.forget(d, i) : DO.hot(d, i); }
    else if (pads === "loop") { if ((LOOPS[i] >= 1) !== shift) { if (down) DO.beatLoop(d, LOOPS[i]); } else if (down) { djSend({ k: "loop", d: d.n, beats: LOOPS[i], roll: true }); } else djSend({ k: "loop", d: d.n, off: 1 }); }
    else if (pads === "jump") { if (down) DO.jump(d, JUMPS[i]); } else if (pads === "stems") { if (down) (i < 4 ? DO.stem : DO.onlyStem)(d, STEMS[i % 4]); }
    else if (pads === "fx") { const [k, b] = [["echo", .5], ["echo", .75], ["space", 1], ["roll", .5], ["roll", .25], ["gate", .25], ["flanger", 1], ["crush", 1]][i]; DO.fxHeld(d, k, down, b); }
  },
  async hot(d, i) {
    const cues = d.row.cues = d.row.cues || Array(8).fill(null), c = cues[i]; if (c) { await djSound(); djSend({ k: "leap", d: d.n, at: c.at * SR, play: true }); return; }
    const at = snapBeat(d, d.est), p = partAt(d, at); cues[i] = { at: at / SR, name: p ? kindOf(p.p.kind)[0] : `Cue ${i + 1}`, kind: p ? p.p.kind : "verse" }; djKeepCues(d); djPads(d.n); popIn($(`#dj [data-pad="${d.n}.${i}"]`));
  },
  forget(d, i) { if (!d.row.cues || !d.row.cues[i]) return; DJ.gone.push({ id: d.id, i, cue: d.row.cues[i] }); d.row.cues[i] = null; djKeepCues(d); djPads(d.n); toast("Hot cue removed. Ctrl+Z brings it back"); },
  browse(d, by) { const rows = djShown(); if (!rows.length) return; DJ.chosen = djClamp(DJ.chosen + by, 0, rows.length - 1); DJ.sel.clear(); DJ.sel.add(rows[DJ.chosen].id); djSoon(rows[DJ.chosen].id); djMarkRow(true); },
  load(d, down) { if (!down) return; const r = djShown()[DJ.chosen] || djNext(); if (r) djLoad(d.n, r.id); },
  loadFree(d, down) { if (down) DO.load(DK[DK[0].on && !DK[1].on ? 1 : DK[0].row && !DK[1].row ? 1 : 0], true); },
  again(d, down) { if (down) djAgain(16); }, tape(d, down) { if (down) djTape(); }, shotAt(d, i, down) { if (down) djShot(i); },
};
/** Ctrl+Z on Mix/DJ: the hot cue removed last, back on its pad. */
function djUndo() {
  const g = DJ.gone.pop(); if (!g) return toast("No hot cue to bring back"); const d = DK.find(x => x.id === g.id), row = d ? d.row : DJ.rows.find(r => r.id === g.id); if (!row) return djUndo();
  const cues = row.cues = row.cues || Array(8).fill(null), i = cues[g.i] ? cues.indexOf(null) : g.i; if (i < 0) return toast("All eight pads are taken"); cues[i] = g.cue;
  if (d) { djKeepCues(d); djPads(d.n); popIn($(`#dj [data-pad="${d.n}.${i}"]`)); } else api("PATCH", `/dj/track/${g.id}`, { cues }).catch(quietly); toast(`${g.cue.name || "The hot cue"} is back on pad ${i + 1}`);
}
/** The songs on the decks are there again after a restart, at their start and not playing. */
function djKeepDecks() { localStorage.djDecks = JSON.stringify(DK.map(d => (d.row && !d.row.live ? d.id : ""))); }
async function djComeBack() {
  if (DJ.cameBack) return; DJ.cameBack = true; let ids; try { ids = JSON.parse(localStorage.djDecks || "[]"); } catch { return; }
  for (const n of [0, 1]) { const r = ids[n] && DJ.rows.find(x => x.id === ids[n]); if (r && r.state === "ready" && r.there !== false && !DK[n].row) await djLoad(n, r.id, { quiet: true }).catch(quietly); }
}
function djStems(d) { const v = {}; for (const s of STEMS) v[s] = d.stems[s] === false ? 0 : 1; djSend({ k: "set", d: d.n, v }); djInfo(d.n); djPads(d.n); }
function djKeepCues(d) { if (d.row.live) return; const row = DJ.rows.find(r => r.id === d.id); if (row) row.cues = d.row.cues; api("PATCH", `/dj/track/${d.id}`, { cues: d.row.cues }).catch(quietly); }
/** Take the mix back so many bars, both decks together, and every knob to where it was then. */
function djAgain(bars) {
  const lead = DK[DJ.lead || 0]; if (!lead.on) return toast("Play something first"); const secs = bars * 4 * beatSecs(lead), then = performance.now() - secs * 1000;
  for (const d of DK) if (d.on) { const back = d.speed / (lead.speed || 1) * (d.row.tempo / lead.row.tempo) * bars * 4; djSend({ k: "skip", d: d.n, beats: -Math.round(back) }); }
  const old = DJ.log.findLast(x => x.t <= then) || DJ.log[0]; if (old) { for (const k in old.c) djSet(k, old.c[k], "dream"); DJ.log = DJ.log.filter(x => x.t <= then).map(x => ({ ...x, t: x.t + secs * 1000 })); }
  toast(`Back ${bars} bars. Try it again`); DJ.back = performance.now();
}
setInterval(() => { if (DJ.on && djHere() && DK.some(d => d.on)) { DJ.log.push({ t: performance.now(), c: { ...DJ.c } }); if (DJ.log.length > 900) DJ.log.splice(0, 200); } }, 250);

// ── shots: eight sounds made here, in time with what plays ────────────────
const SHOTS = ["Horn", "Siren", "Boom", "Riser", "Claps", "Zap", "Fall", "Bell"];
function djShot(i) {
  djSound().then(() => {
    const lead = DK[DJ.lead || 0], beat = lead.row ? beatSecs(lead) : .5, S = DJ.ctx.sampleRate, name = SHOTS[i], len = { Horn: 1.1, Siren: 2, Boom: 2.2, Riser: beat * 8, Claps: beat * 4, Zap: .45, Fall: beat * 4, Bell: 2 }[name], n = Math.floor(len * S), x = new Float32Array(n * 2); let ph = 0, lp = 0, bp = 0; const key = heardKey(lead), root = key ? [0, 7, 2, 9, 4, 11, 6, 1, 8, 3, 10, 5][(key.n + (key.a ? 1 : 4)) % 12] : 9, hz = 220 * Math.pow(2, ((root + 3) % 12) / 12);
    for (let k = 0; k < n; k++) {
      const t = k / S, u = k / n; let l = 0, r = 0;
      if (name === "Horn") { const e = Math.min(1, t * 60) * (1 - Math.max(0, u - .7) / .3), f = 466 * (1 - .06 * Math.exp(-t * 18)); for (const [m, a] of [[1, .5], [1.26, .4], [1.5, .32], [1.006, .3]]) { const p = t * f * m; l += (2 * (p % 1) - 1) * a; } l = Math.tanh(l * 1.6) * .42 * e; r = l; }
      else if (name === "Siren") { ph += (680 + 420 * Math.sin(2 * Math.PI * t * 1.5)) / S; const v = Math.sin(2 * Math.PI * ph); l = Math.tanh(v * 1.8) * .3 * Math.min(1, t * 30, (1 - u) * 8); r = l; }
      else if (name === "Boom") { ph += (34 + 120 * Math.exp(-t * 9)) / S; l = Math.sin(2 * Math.PI * ph) * .85 * Math.exp(-t * 1.9) + (Math.random() - .5) * .5 * Math.exp(-t * 60); r = l; }
      else if (name === "Riser" || name === "Fall") { const g = name === "Riser" ? u : 1 - u, f = 300 * Math.pow(26, g) / S * Math.PI * 2, w = Math.random() * 2 - 1; bp += Math.min(1.2, f) * (w - bp * .45 - lp); lp += Math.min(1.2, f) * bp; ph += hz * Math.pow(2, g * 2) / S; const v = bp * .3 + Math.sin(2 * Math.PI * ph) * .1, e = name === "Riser" ? u * u : Math.pow(1 - u, 1.6); l = v * e * .9; r = (bp * .3 - Math.sin(2 * Math.PI * ph * 1.004) * .1) * e * .9; if (name === "Riser" && u > .985) { l *= (1 - u) / .015; r *= (1 - u) / .015; } }
      else if (name === "Claps") { const div = u < .5 ? 1 : u < .75 ? .5 : .25, q = (t / beat % div) * beat; lp += .5 * ((Math.random() * 2 - 1) - lp); const e = (Math.exp(-q * 34) + (q < .024 ? Math.exp(-(q % .008) * 400) * .7 : 0)) * (.4 + u * .6); l = (Math.random() * 2 - 1 - lp) * e * .5; r = (Math.random() * 2 - 1 - lp) * e * .5; }
      else if (name === "Zap") { ph += (3600 * Math.exp(-t * 14) + 60) / S; l = Math.tanh(Math.sin(2 * Math.PI * ph) * 2) * .5 * Math.exp(-t * 7); r = l; }
      else { for (const [m, a, d] of [[1, .4, 1.6], [2.76, .22, 2.8], [5.4, .12, 4.5], [8.93, .06, 7]]) { l += Math.sin(2 * Math.PI * hz * 2 * m * t) * a * Math.exp(-t * d); } r = l; }
      x[k * 2] = l; x[k * 2 + 1] = r;
    }
    djSend({ k: "shot", x }, [x.buffer]); DJ.flash = { i, t: performance.now() }; for (const p of $$(`#dj .dj-pad.shots[data-i="${i}"]`)) squash(p);
  }).catch(quietly);
}

// ── the mix on tape ──────────────────────────────────────────────────────
async function djTape() {
  const b = $("#dj-tape"); if (!DJ.tape) { await djSound(); const r = await api("POST", "/dj/tape", { do: "start", rate: DJ.ctx.sampleRate }); DJ.tape = { path: r.path, seconds: 0, busy: Promise.resolve(), t0: performance.now() }; DJ.set = DJ.set.filter(s => DK.some(d => d.on && d.id === s.id)).map(s => ({ ...s, at: 0 })); djSend({ k: "tape", on: true }); b.classList.add("on"); toast("Recording the mix"); return; }
  const t = DJ.tape; djSend({ k: "tape", on: false }); DJ.tape = null; b.classList.remove("on"); await t.busy.catch(quietly);
  const r = await api("POST", "/dj/tape", { do: "stop", tracks: DJ.set.map(s => [s.at, s.artist ? `${s.artist} - ${s.title}` : s.title]) }); toast(`Saved ${r.name}`); DJ.lastTape = r; djTapeText();
}
function djReel(b) { const t = DJ.tape; if (!t) return; t.seconds += b.length / 2 / DJ.ctx.sampleRate; t.busy = t.busy.then(() => api("POST", "/dj/reel", new Blob([b]), { quiet: true })).catch(() => { if (DJ.tape) { DJ.tape = null; toast("The recording stopped: the disk may be full", true); } }); djTapeText(); }
function djTapeText() { const b = $("#dj-tape span"); if (b) b.textContent = DJ.tape ? say2(DJ.tape.seconds) : "Record"; }

// ── the crate ────────────────────────────────────────────────────────────
async function djFetchCrate() { const r = await api("GET", "/dj/crate", undefined, { quiet: true }); DJ.rows = r.tracks; DJ.lists = r.lists || []; if (DJ.list && DJ.list !== HERE && !djList()) { DJ.list = ""; DJ.sort = "match"; } djClipsReady(); DJ.ver++; DJ.stems = r.stems; if (r.making && r.making.text) DJ.making = r.making; if (!DJ.layouts) { DJ.layouts = r.layouts; } return r; }
/** A song that may go onto a deck in a moment: FruityLang reads it ahead. */
let soonT = 0, soonId = "";
function djSoon(id, now) { if (id === soonId && !now) return; soonId = id; clearTimeout(soonT); soonT = setTimeout(() => { if (!DK.some(d => d.id === id)) api("POST", `/dj/soon/${id}`, undefined, { quiet: true }).catch(quietly); }, now ? 0 : 160); }
let crateT = 0, clipT = 0;
/** The playlist changed while the crate is in view: what was just recorded is in it at once. */
const djClipsSoon = () => { if (!djHere() || !DJ.built) return; clearTimeout(clipT); clipT = setTimeout(() => djFetchCrate().then(() => { djCrate(); djMaking(); }).catch(quietly), 500); };
const djCrateSoon = () => { if (!crateT) crateT = setTimeout(() => { crateT = 0; if (djHere()) { djCrate(); djMaking(); } }, 160); };
function djEvent(e) {
  if (e.what === "lists") return djTook(e.lists);
  if (e.what === "same") { DJ.rows = DJ.rows.filter(r => r.id !== e.id); const i = DJ.rows.findIndex(r => r.id === e.now.id); if (i >= 0) DJ.rows[i] = e.now; if (DJ.wait && DJ.wait.id === e.id) DJ.wait.id = e.now.id; e = { what: "track", track: e.now }; }
  if (e.what === "track") { const i = DJ.rows.findIndex(r => r.id === e.track.id), fresh = i < 0; if (fresh) DJ.rows.push(e.track); else DJ.rows[i] = e.track; for (const d of DK) if (d.id === e.track.id) { const had = Object.keys(d.row.parts || {}).length; Object.assign(d.row, { parts: e.track.parts }); if (!had && Object.keys(e.track.parts || {}).length) djParts(d).catch(quietly); } if (DJ.on) { djCrateSoon(); for (const d of DK) if (d.id === e.track.id) djInfo(d.n); } if (DJ.wait && DJ.wait.id === e.track.id && !/^(waiting|clip)$/.test(e.track.state)) { const n = DJ.wait.n; DJ.wait = null; djWait(n, false); if (e.track.state === "ready") djLoad(n, e.track.id); } if (DJ.want === e.track.id && e.track.state === "ready") { DJ.want = null; const n = DK[0].on || DK[0].row && !DK[1].row ? 1 : 0; if (!DK[n].on) djLoad(n, e.track.id); } if (e.track.state === "error") toast(e.track.error, true); }
  else if (e.what === "making") { DJ.making = e.bad ? null : { text: e.text, done: e.done }; if (e.bad) toast(e.text, true); djMaking(); }
  else if (e.what === "made") { DJ.making = null; DJ.want = e.id; djMaking(); djFetchCrate().then(djCrate).catch(quietly); if (!djHere()) toast("Your next track is in the Mix/DJ crate"); }
  else if (e.what === "split") { DJ.splitting = e.phase === "working" || e.phase === "model" ? e : null; if (e.phase === "error") toast(e.text || "The song couldn't be taken apart", true); if (e.phase === "done") toast("Vocals, drums, bass and music are apart now"); djMaking(); }
}
/** How well a song goes on from the one that plays: 0 to 1. */
function djMatch(r) {
  const d = DK[DJ.lead || 0].row ? DK[DJ.lead || 0] : DK.find(x => x.row); if (!d || !d.row || r.state !== "ready" && r.state !== "clip" || r.id === d.id) return null;
  const k = keyGap(heardKey(d), camOf(r)), t = tempoGap(bpmNow(d), r.tempo), e = Math.abs((r.energy || 5) - (d.row.energy || 5) - .5); return djClamp(1 - [0, .12, .22, .42][k] - Math.min(.45, Math.max(0, t - .01) * 5) - e * .035 - (DJ.played.has(r.id) ? .3 : 0), 0, 1);
}
function djShown() {
  const d = DK[DJ.lead || 0].row ? DK[DJ.lead || 0] : DK.find(x => x.row), key = [DJ.ver, DJ.find, DJ.sort, DJ.list, d ? d.id + camText(heardKey(d)) + Math.round(bpmNow(d) * 4) : "", DK[0].id, DK[1].id, DJ.played.size].join("|"); if (DJ.memo && DJ.memo.key === key && DJ.memo.from === DJ.rows) return DJ.memo.out;
  const L = djList(), at = L && new Map(L.tracks.map((id, i) => [id, i])), f = DJ.find.toLowerCase().split(/\s+/).filter(Boolean), rows = (DJ.list === HERE ? djClips() : L ? DJ.rows : djSongs()).filter(r => (!L || at.has(r.id)) && (!f.length || f.every(w => `${r.title} ${r.artist} ${r.genre || ""} ${r.camelot} ${Math.round(r.tempo || 0)}`.toLowerCase().includes(w))));
  const fits = (DJ.fits = new Map(rows.map(r => [r.id, djMatch(r)]))), by = { place: (r) => r.place, order: (r) => (at ? at.get(r.id) : 0), match: (r) => -(fits.get(r.id) ?? (DK.some(x => x.id === r.id) ? 2 : -1)), tempo: (r) => r.tempo || 999, key: (r) => { const c = camOf(r); return c ? c.n * 2 + (c.a ? 0 : 1) : 99; }, energy: (r) => -(r.energy || 0), title: () => 0, added: (r) => -(r.added || 0) }[DJ.sort] || (() => 0);
  const out = rows.map(r => [by(r), r]).sort((a, b) => a[0] - b[0] || a[1].title.localeCompare(b[1].title)).map(x => x[1]); DJ.memo = { key, from: DJ.rows, out }; return out;
}
const DJ_FILE = /\.(wav|mp3|flac|ogg|opus|aiff?|m4a|aac|mp4|m3u8?)$/i;
/** Files onto the page: a few at a time, into the crate and the playlist that is open. `name`: they make a new playlist. */
async function djFiles(files, name) {
  const ok = [...files].filter(f => DJ_FILE.test(f.name)); if (!ok.length) return toast("Drop music files here: WAV, MP3, FLAC, OGG or M4A", true); let n = 0, k = 0, list = null; const into = name ? "" : DJ.list, ids = [];
  const one = async () => { while (k < ok.length) { const i = k++, f = ok[i]; try { let body = f, as = f.name; if (/\.(m4a|aac|mp4)$/i.test(as)) { body = djWav(await new OfflineAudioContext(2, 1, 44100).decodeAudioData(await f.arrayBuffer())); as = as.replace(/\.\w+$/, ".wav"); } const r = await api("POST", `/dj/file?name=${encodeURIComponent(as)}&into=${into}`, new Blob([body])); ids[i] = r.ids; if (r.list && !into) list = r.list; n++; if (n % 8 === 0) djFetchCrate().then(djCrateSoon).catch(quietly); } catch (e) { if (!/FruityLang|decks|on this PC/.test(e.message)) toast(`${f.name} can't be read`, true); } } };
  await Promise.all([one(), one(), one()]); if (!n) return; if (name) list = await djListNew(name, ids.flat().filter(Boolean), { open: false, write: false }); await djFetchCrate(); if (list) djOpen(list.id); else djCrate(); djMaking(); toast(n === 1 ? "Listening to it now" : `Listening to ${n} songs`);
}
/** What was dropped may be folders: every song in them, in order. */
async function djDropped(items) {
  const tops = items.map(i => i.webkitGetAsEntry && i.webkitGetAsEntry()).filter(Boolean), files = []; const walk = async (e) => { if (e.isFile) { if (DJ_FILE.test(e.name)) files.push(await new Promise((y, n) => e.file(y, n))); return; } const r = e.createReader(), all = []; for (;;) { const some = await new Promise((y, n) => r.readEntries(y, n)); if (!some.length) break; all.push(...some); } all.sort((a, b) => a.name.localeCompare(b.name, undefined, { numeric: true })); for (const x of all) await walk(x); };
  for (const e of tops) await walk(e); return djFiles(files, tops.length === 1 && tops[0].isDirectory ? tops[0].name : "");
}
function djWav(b) { const n = b.length, a = b.getChannelData(0), c = b.getChannelData(Math.min(1, b.numberOfChannels - 1)), v = new DataView(new ArrayBuffer(44 + n * 4)), s = (o, t) => [...t].forEach((x, i) => v.setUint8(o + i, x.charCodeAt(0))); s(0, "RIFF"); v.setUint32(4, 36 + n * 4, true); s(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 2, true); v.setUint32(24, b.sampleRate, true); v.setUint32(28, b.sampleRate * 4, true); v.setUint16(32, 4, true); v.setUint16(34, 16, true); s(36, "data"); v.setUint32(40, n * 4, true); for (let i = 0; i < n; i++) { v.setInt16(44 + i * 4, djClamp(a[i], -1, 1) * 32767, true); v.setInt16(46 + i * 4, djClamp(c[i], -1, 1) * 32767, true); } return v.buffer; }
async function djThisSong() { try { DJ.making = await api("POST", "/dj/song", {}); djMaking(); } catch { /* it said why */ } }
async function djDream(genre) { const d = DK[DJ.lead || 0].row ? DK[DJ.lead || 0] : DK.find(x => x.row); if (!d || d.row.live) return toast("Load a song from the crate first, and FruityLang writes what comes after it"); try { DJ.making = await api("POST", "/dj/dream", { after: d.id, genre: genre || "", tempo: Math.round(bpmNow(d) * 100) / 100 }); djMaking(); } catch { /* it said why */ } }
async function djSplit(id, fetch_) {
  const s = DJ.stems || {}; if (!s.able && s.able !== undefined) return toast("This build of FruityLang can't take songs apart", true); if (DJ.splitting) return toast("One song is being taken apart already");
  if (s.model === false && !fetch_) { return djAsk(`To take songs apart FruityLang needs its splitter once: ${Math.round((s.size || 165612636) / 1e6)} MB from huggingface.co`, [["Download it", () => djSplit(id, true)], ["Not now", () => {}]]); }
  try { await api("POST", `/dj/split/${id}`, { fetch: !!fetch_ }); DJ.splitting = { id, phase: "working", done: 0 }; if (DJ.stems) DJ.stems.model = true; djMaking(); } catch { /* it said why */ }
}
