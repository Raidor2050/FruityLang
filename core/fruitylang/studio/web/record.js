// The Record page: one big button. A voice or an instrument goes in, and comes out as a clip on
// the chosen track with its own mixer channel.
//
// Timing. One AudioContext is the clock for the click, the microphone and the keys. A beat is
// heard `out` seconds after it is scheduled, and the microphone's samples arrive `inLag` seconds
// after they were sung, so a take is cut that much later than its first beat. FL plays the song
// behind it; its position reports tell when its bar really sounded, and the grid follows FL.
"use strict";

const RC = {
  src: localStorage.recSrc === "keys" ? "keys" : "mic", phase: "idle", lane: null, start: 0, end: null, insert: null, ch: null,
  oct: +localStorage.recOct || 0, metro: localStorage.recMetro !== "off", count: +(localStorage.recCount ?? 1), tidy: +(localStorage.recTidy ?? 1), monitor: false,
  level: 0, hot: 0, ring: new Float32Array(120), ripples: [], held: new Map(), log: [], tape: null, wave: [], T: null, voices: new Map(), playing: new Set(),
  take: null, mixing: false, skew: 0, note: null, heard: null,
};
const MOST = 256;  // bars in one take
// FL Studio's own typing keyboard: two rows, an octave apart
const PIANO = { KeyZ: 0, KeyS: 1, KeyX: 2, KeyD: 3, KeyC: 4, KeyV: 5, KeyG: 6, KeyB: 7, KeyH: 8, KeyN: 9, KeyJ: 10, KeyM: 11, Comma: 12, KeyL: 13, Period: 14, Semicolon: 15, Slash: 16,
  KeyQ: 12, Digit2: 13, KeyW: 14, Digit3: 15, KeyE: 16, KeyR: 17, Digit5: 18, KeyT: 19, Digit6: 20, KeyY: 21, Digit7: 22, KeyU: 23, KeyI: 24, Digit9: 25, KeyO: 26, Digit0: 27, KeyP: 28 };
const CAPS = {}; for (const [code, n] of Object.entries(PIANO)) if (/^(Key|Digit)/.test(code)) CAPS[n] = code.replace(/Key|Digit/, "");
const lowNote = () => 48 + 12 * RC.oct, barLen = () => 240 / (+$("#bpm").value || 120);
const isTake = (p) => /[\\/]Samples[\\/]Recordings[\\/][^\\/]+$/i.test(p || "");
const inLoop = () => RC.phase === "loop";
const hidden = () => view !== "record" || document.hidden;

// ── the clock, the microphone, sounds ────────────────────────────────────
function ctx() {
  if (!RC.ctx) { RC.ctx = ioContext({ latencyHint: "interactive" }); RC.bus = RC.ctx.createGain(); RC.bus.gain.value = .5; roomFor(RC.bus).connect(RC.ctx.destination); }
  if (RC.ctx.state === "suspended") RC.ctx.resume().catch(quietly);
  return RC.ctx;
}
/** Many sounds at once can add up to more than full level, which crackles. This leaves everything below
 *  80% exactly as it is and bends only the peaks above, without any delay. What comes in is at half level. */
function roomFor(from) {
  const s = RC.ctx.createWaveShaper(), n = 4097, curve = new Float32Array(n); for (let i = 0; i < n; i++) { const x = (i / (n - 1) * 2 - 1) * 2, a = Math.abs(x); curve[i] = a <= .8 ? x : Math.sign(x) * (.8 + .19 * Math.tanh((a - .8) / .19)); } s.curve = curve; from.connect(s); return s;
}
/** The audio clock at a moment of the page's clock: smoother than reading currentTime. */
function ctxNow(ms = performance.now()) {
  const c = RC.ctx; if (!c) return 0;
  const s = c.currentTime - performance.now() / 1000;
  RC.skew = Math.abs(s - RC.skew) > .05 ? s : Math.max(s, RC.skew - 1e-5);
  return ms / 1000 + RC.skew;
}
const outLag = () => RC.ctx.outputLatency || RC.ctx.baseLatency || .01;
function inLag() {
  const saved = +localStorage["micWait:" + (RC.mic || "")];
  if (saved) return saved / 1000 - outLag();
  return RC.reel ? RC.reel.late : .013;
}
function openMic() {
  if (RC.reel && RC.stream.active) { if (RC.reel.want === micRate()) return Promise.resolve(true); closeMic(); }
  RC.opening = RC.opening || micOn().finally(() => { RC.opening = null; renderChips(); });
  return RC.opening;
}
async function micOn() {
  ctx();
  try {
    const stream = await navigator.mediaDevices.getUserMedia(micWish(micRate() ? { sampleRate: { ideal: micRate() } } : {}));
    if (view !== "record" && !HUM.on && !(view === "create" && CR.mic)) { stream.getTracks().forEach(t => t.stop()); return false; }  // left while it was opening
    RC.stream = stream; const t = stream.getAudioTracks()[0], want = micRate(), reel = await micTape(stream, onTape, window.MediaStreamTrackProcessor ? { rate: want, side: MS.side } : {}); reel.want = want;
    if (RC.stream !== stream) { reel.stop(); return false; }  // closed while it was opening
    RC.reel = reel; hearMe();
    ioFollow().catch(quietly); RC.mic = t.getSettings().deviceId || ""; RC.micName = t.label.replace(/\s*\([0-9a-f]{4}:[0-9a-f]{4}\)$/i, "").replace(/^(Default|Communications) - /, "") || "Microphone"; localStorage.micOk = "1";
    t.onended = () => { if (RC.phase === "rec") recStop(); closeMic(); RC.micName = ""; recNote("The microphone was unplugged"); renderChips(); };
    recNote(null); return true;
  } catch (e) {
    RC.micName = "";
    if (e.name === "NotFoundError") recNote("No microphone found. Plug one in, then press record");
    else if (e.name === "NotAllowedError") recNote("Windows is keeping the microphone from FruityLang", [["Open Windows settings", () => api("POST", "/system/mic_settings").catch(quietly)]]);
    else recNote(e.name === "NotReadableError" ? "Another program is using the microphone" : "The microphone didn't start", [["Try again", () => openMic().then(renderRecord)]]);
    return false;
  }
}
function closeMic() {
  if (RC.stream) RC.stream.getTracks().forEach(t => { t.onended = null; t.stop(); });
  if (RC.reel) RC.reel.stop(); RC.stream = RC.reel = null; hearMe(); RC.level = 0;
}
/** Your own sound in your headphones, only while it's asked for. */
function hearMe() {
  if (RC.ear) { RC.ear.disconnect(); RC.ear = null; } if (!RC.monitor || !RC.stream || hmLive()) return;  // the mixer's way of hearing yourself goes first (hearme.js)
  RC.ear = RC.ctx.createMediaStreamSource(RC.stream); RC.ear.connect(RC.ctx.destination);
}
function onTape(frame, data) {
  const by = view === "record" ? 10 ** (MS.gain / 20) : 1; let top = 0; for (let i = 0; i < data.length; i++) { const v = Math.abs(data[i] *= by); if (v > top) top = v; }
  RC.level = Math.max(top, RC.level * .82); if (top > .985) RC.hot = performance.now();
  RC.ring.copyWithin(1, 0); RC.ring[0] = Math.min(1, Math.sqrt(top));
  if (HUM.on) humTape(frame, data);
  if (CR.phase === "humming") crTape(frame, data); else if (CR.phase === "singing") sgTape(frame, data); else if (CR.pre && CR.phase === "waiting") CR.pre.push([frame, data]);
  if (RC.tape) { RC.tape.push([frame, data]); if (RC.T) RC.wave.push([frame / RC.reel.rate - heardAt() - inLag(), top]); }
}
async function decodeSound(path) {
  const r = await fetch("/api/v1/library/audio?path=" + encodeURIComponent(path), { cache: "no-store", headers: { "X-Fruity-Token": TOKEN } });
  if (!r.ok) throw new Error("gone"); return ctx().decodeAudioData(await r.arrayBuffer());
}
const bufs = new Map();
function loadBuf(path) {
  if (!bufs.has(path)) bufs.set(path, (async () => {
    return decodeSound(path);
  })().catch(() => { bufs.delete(path); return null; }));
  return bufs.get(path);
}
function sound(buf, at, { semis = 0, vel = 100, gain = .78, skip = 0, cut = null } = {}) {
  const c = RC.ctx, s = c.createBufferSource(), g = c.createGain();
  s.buffer = buf; s.playbackRate.value = 2 ** (semis / 12); g.gain.value = gain * (vel / 127) ** 1.4; s.connect(g).connect(RC.bus);
  if (cut !== null) { const old = RC.voices.get(cut); if (old) try { old.stop(at); } catch { /* ended */ } RC.voices.set(cut, s); }
  s.start(at, skip); RC.playing.add(s); s.onended = () => RC.playing.delete(s); return s;
}
function hush() { RC.playing.forEach(s => { try { s.stop(); } catch { /* ended */ } }); RC.voices.clear(); }
/** The song's own samples from bar `from`, for when FL isn't the one playing it. */
function songEvents(from, most = Infinity) {
  const out = [];
  for (const c of P.clips) {
    const p = pat(c.pattern); if (!p || c.mute || laneOff(c.lane)) continue;
    const len = p.bars * STEPS, off = (c.offset || 0) * STEPS, all = [];
    for (const [k, row] of Object.entries(p.rows)) row.forEach((v, i) => { if (v) all.push([k, i, ((p.notes || {})[k] || [])[i] || ROOT, v]); });
    for (const [k, ns] of Object.entries(p.roll || {})) ns.forEach(n => all.push([k, n[0], n[2], n[3]]));
    for (const [k, st, note, vel] of all) {
      const ins = P.rack[+k]; if (!ins || !isSample(ins.sound)) continue;
      for (let t = st - off; t < c.bars * STEPS; t += len) {
        const at = c.start + t / STEPS - from; if (t < 0 || at >= most - 1e-6 || (at < -1e-6 && !isTake(ins.sound))) continue;
        out.push({ at: Math.max(0, at), skip: Math.max(0, -at) * barLen(), path: ins.sound, semis: note - ROOT, vel, gain: ins.volume ?? .78, cut: ins.cut ? k : null });
      }
    }
  }
  return out.sort((a, b) => a.at - b.at);
}
/** Loads them, and gives back a function that plays them from a moment on the audio clock. */
async function playSamples(from, most) {
  ctx(); const ev = songEvents(from, most), paths = [...new Set(ev.map(e => e.path))], got = new Map();
  await Promise.all(paths.map(async p => got.set(p, await loadBuf(p))));
  return (zero) => { for (const e of ev) { const b = got.get(e.path); if (b && e.skip < b.duration) sound(b, zero + e.at * barLen(), e); } };
}
function click(at, strong) {
  const c = RC.ctx, o = c.createOscillator(), g = c.createGain(); o.type = "triangle"; o.frequency.value = strong ? 1760 : 1175;
  g.gain.setValueAtTime(Math.max(.0008, (strong ? .5 : .3) * metroGain()), at); g.gain.exponentialRampToValueAtTime(.0008, at + .055); o.connect(g).connect(RC.bus); o.start(at); o.stop(at + .07);
}

// ── keys: the computer's, a MIDI keyboard's, or the mouse ────────────────
const soundOf = (ch) => (P.rack[ch.index] || {}).sound;
const chan = () => CH.find(c => c.index === RC.ch) || CH.find(c => P.rack[c.index] ? !isSample(soundOf(c)) : isTune(c)) || CH[0];
function sendNote(ch, note, velocity) {
  const ins = P.rack[ch.index];
  if (!ch.away || LY.list.length) { if (LIVE && LIVE.readyState === 1) LIVE.send(JSON.stringify({ do: "note", index: ch.index, note, velocity, here: !!ch.away })); }
  else if (velocity && ins && isSample(ins.sound)) loadBuf(ins.sound).then(b => b && sound(b, 0, { semis: note - ROOT, vel: velocity, gain: ins.volume ?? .78, cut: ins.cut ? "k" + ch.index : null }));
  else if (velocity) view === "record" && RC.phase === "idle" && !loopMode() ? silent(ch) : toast(APART ? "FruityLang's sound engine is missing. Install FruityLang again" : `${ch.name} is a synth, so it sounds in FL Studio. Press Open in FL`);
}
const silent = (ch) => recNote(APART ? "FruityLang's sound engine is missing. Install FruityLang again" : `${ch.name} is a synth, so it sounds in FL Studio`, APART ? [] : [["Open in FL", () => openInFL().then(() => { recNote(null); renderRecord(); })]]);
const addOne = () => { RC.adding = CH.length; openPicker($("#rec-in")); };
function noteOn(note, velocity = 100, ms = performance.now(), heard = false) {  // heard: the engine played it already
  const ch = chan(); if (note < 0 || note > 127 || RC.held.has(note) || RC.phase === "landing") return;
  if (!ch && view !== "record") return toast("Add a sound to play");
  if (!ch) return recNote("Add an instrument to play", [["Add one", addOne]]);
  ctx(); clearTimeout(RC.lastT); for (const x of RUNG.filter(x => x.note === note)) { RUNG.splice(RUNG.indexOf(x), 1); noteEnd(x, ms); }  // struck again under the pedal
  const e = { note, vel: velocity, on: ctxNow(ms), off: null, ch: ch.index }; RC.held.set(note, e); rollLight(note, velocity, ch); RC.log.push(e); if (RC.log.length > 8000) RC.log.shift();
  if (heard) e.native = true; else sendNote(ch, note, velocity);
  const at = (note * 7) % 120; for (let d = -6; d <= 6; d++) { const i = (at + d + 120) % 120; RC.ring[i] = Math.max(RC.ring[i], velocity / 127 * Math.exp(-d * d / 9)); }
  RC.level = velocity / 127; $(`#rec-piano [data-n="${note}"]`)?.classList.add("down");
}
function noteOff(note, ms = performance.now()) {
  const e = RC.held.get(note); if (!e) return; RC.held.delete(note); rollLight(note, 0);
  $(`#rec-piano [data-n="${note}"]`)?.classList.remove("down"); if (RC.pedal) RUNG.push(e); else noteEnd(e, ms);
}
function noteEnd(e, ms) {
  e.off = Math.max(e.on + .01, ctxNow(ms));
  const ch = CH.find(c => c.index === e.ch); if (ch && !e.native && (!ch.away || LY.list.length)) sendNote(ch, e.note, 0); loopNote(e);
  if (RC.phase === "idle" && RC.log.length > 2) { clearTimeout(RC.lastT); RC.lastT = setTimeout(() => { if (RC.phase === "idle" && !RC.note) { RC.take = null; renderSay(); } }, 900); }
}
/** The sustain pedal: what is let go while it is down sounds, and is written, until it comes up. */
const RUNG = [];
function pedal(down, ms = performance.now()) { RC.pedal = down; if (!down) for (const e of RUNG.splice(0)) noteEnd(e, ms); }
function letGo() { const was = RC.pedal; RC.pedal = false; [...RC.held.keys()].forEach(n => noteOff(n)); pedal(false); RC.pedal = was; }
// Keyboards are heard by FruityLang's own engine: a key sounds before the page knows of it. The page
// says which channel they play, and hears after what was played, for its picture and the take
const KEYS_TO = { native: false, told: null };
const keysOn = () => (view === "record" ? RC.src === "keys" : typing);
// a real keyboard always plays the sound that is lit: it takes no shortcuts away, as the computer's keys do
const midiOn = () => (view === "record" ? RC.src === "keys" : !djHere() && (typing || (!!RC.keysName && !ML.learn)));
function heardKeys(e) {
  if (bgMidi(e.rows)) return;
  const now = performance.now(), want = midiOn();
  for (const [ago, s, n, v] of e.rows) { const kind = s & 240; if (kind === 144 && v) { if (want) noteOn(n, v, now - ago, e.to >= 0); } else if (kind === 128 || kind === 144) noteOff(n, now - ago); else if (kind === 176 && n === 64) pedal(v > 63, now - ago); }
}
function keyboardsAre(e) { pedal(false); KEYS_TO.native = e.native; if (!e.native) return; RC.keysName = e.names.join(", "); if (view === "record") renderPiano(); }
setInterval(() => {
  if (!KEYS_TO.native || !P || !LIVE || LIVE.readyState !== 1) return; const ch = midiOn() && !loopMode() ? chan() : null, to = ch ? ch.index : -1, away = !document.hasFocus(), told = `${to} ${away}`;
  if (KEYS_TO.told !== told) { KEYS_TO.told = told; LIVE.send(JSON.stringify({ do: "midi", to, away })); }
}, 200);
async function findKeyboards() {
  if (KEYS_TO.native || RC.midi || !navigator.requestMIDIAccess) return;
  try { RC.midi = await navigator.requestMIDIAccess(); } catch { return; }
  const hook = () => {
    RC.keysName = ""; const ports = [...RC.midi.inputs.values()].filter(i => !/fruitylang|loopmidi|through/i.test(i.name)); mlPorts({ names: ports.map(i => i.name), web: true });
    for (const i of RC.midi.inputs.values()) {
      if (/fruitylang|loopmidi|through/i.test(i.name)) continue;  // our own link to FL isn't a keyboard
      RC.keysName = i.name;
      i.onmidimessage = (m) => {
        if (!mlRows({ rows: [[Math.max(0, performance.now() - m.timeStamp), m.data[0] | ports.indexOf(i) << 8, m.data[1] || 0, m.data[2] || 0]] }).length) return;
        if (view === "record" ? RC.src !== "keys" : !typing) return;
        const [s, n, v] = m.data, kind = s & 240;
        if (kind === 144 && v) noteOn(n, v, m.timeStamp); else if (kind === 128 || kind === 144) noteOff(n, m.timeStamp); else if (kind === 176 && n === 64) pedal(v > 63, m.timeStamp);
      };
    }
    renderPiano();
  };
  RC.midi.onstatechange = hook; hook();
}

// ── recording ────────────────────────────────────────────────────────────
const heardAt = () => RC.T.zero + RC.T.out;                  // when the take's first beat is heard
const posNow = () => (ctxNow() - heardAt()) / RC.T.bar;       // bars into the take
async function recStart() {
  if (loopMode()) return LS.on ? toggleRec() : loopStart();
  if (RC.phase !== "idle") return;
  ctx(); closePop(); letGo(); clearTimeout(RC.lastT); RC.note = null; RC.take = null; RC.heard = null; RC.phase = "ready"; showMix(false); renderRecord(); squash($("#rec-go"));
  const run = (RC.run = {}), gone = () => run !== RC.run || RC.phase !== "ready"; let play = null, r;
  try {
    if (playing) stop(); hush();
    if (RC.src === "mic" && !(await openMic())) throw 0;
    const ch = chan(); if (RC.src === "keys" && !ch) { recNote("Add an instrument to record", [["Add one", addOne]]); throw 0; }
    await save(); if (gone()) return;
    r = await api("POST", "/record/ready", { start: RC.start }); if (gone()) return;
    if (RC.src === "keys" && !r.fl && !LY.list.length && !isSample(soundOf(ch))) { silent(ch); throw 0; }
    if (r.backing === "studio") play = await playSamples(RC.start);
    if (r.backing === "fl") { mode = "song"; await api("POST", "/transport/play", { mode, start: RC.start, once: true, hold: true }); }
    if (gone()) { if (r.backing === "fl") stop(); return; }
  } catch { if (run === RC.run) { RC.phase = "idle"; renderRecord(); } return; }
  if (r.tempo) setTempo(r.tempo);
  const c = RC.ctx, length = r.tempo ? 240 / r.tempo : barLen(), beat = length / 4, lead = Math.min(.5, +(localStorage.flLead ?? .08)), beats = RC.count * 4;
  const T = (RC.T = { bar: length, beat, out: outLag(), zero: c.currentTime + .12 + beats * beat + (beats ? 0 : lead), next: -beats, beats, fl: r.backing === "fl", seen: [], laid: 0 });
  RC.tape = RC.src === "mic" ? [] : null; RC.wave = []; RC.log = []; RC.phase = "count"; renderRecord();
  T.tick = setInterval(() => {  // a little ahead, so the click never waits for the page
    while (T.zero + T.next * beat < c.currentTime + .13) {
      const at = T.zero + T.next * beat, k = T.next++; if (at < c.currentTime - .02) continue;
      if (k < 0 || RC.metro && !(METRO && T.fl)) click(Math.max(at, c.currentTime), k % 4 === 0);  // FL clicks itself
      RC.ripples.push({ t: at + T.out, strong: k % 4 === 0 });
    }
  }, 25);
  if (T.fl) T.go = setTimeout(() => api("POST", "/transport/go").catch(quietly), Math.max(0, (heardAt() - lead - ctxNow()) * 1000));
  else if (play) play(T.zero);
}
/** FL says where it is: line the grid up with it, and start it better next time. */
function recTick(e) {
  const T = RC.T; if (!T || !T.fl || T.laid > 1 || (RC.phase !== "rec" && RC.phase !== "count")) return;
  T.seen.push(ctxNow() - (e.bar + e.frac - RC.start) * T.bar); if (T.seen.length < (T.laid ? 24 : 8)) return;
  const off = Math.min(...T.seen) - heardAt(); T.laid++; if (Math.abs(off) > .6) return;
  T.off = off; T.zero += off; localStorage.flLead = Math.max(0, Math.min(.5, +(localStorage.flLead ?? .08) + off * .8)).toFixed(4);
}
function endRun() { const T = RC.T; if (!T) return; clearInterval(T.tick); clearTimeout(T.go); if (T.fl) stop(); hush(); }
function recCancel() { RC.run = null; endRun(); RC.tape = null; RC.T = null; RC.wave = []; RC.log = []; RC.phase = "idle"; renderRecord(); }
async function recStop() {
  if (inLoop()) return toggleRec();
  if (RC.phase === "ready" || RC.phase === "count") return recCancel();
  if (RC.phase !== "rec") return;
  letGo(); const T = RC.T, size = RC.end ? RC.end - RC.start : 0, secs = Math.min(posNow(), size || MOST) * T.bar;
  endRun(); RC.phase = "landing"; renderRecord();
  const bars_ = size || Math.max(1, Math.ceil(secs / T.bar - .15)); let made = null;
  try {
    if (secs < .3) throw new Error("That was too short to keep");
    if (RC.src === "mic") {
      await new Promise(r => setTimeout(r, (T.out + inLag()) * 1000 + 90));  // the last samples are still on their way
      const wav = cutTape(heardAt() + inLag(), secs, { bits: MS.bits, up: MS.up }), q = new URLSearchParams({ lane: RC.lane, start: RC.start, bars: bars_, clean: !!(MS.noise || MS.low), noise: MS.noise, low: MS.low, sound: MS.sound }), ins = mixerFor().insert; if (ins) q.set("insert", ins);
      made = await api("POST", "/record/audio?" + q, wav, { quiet: true });
    } else {
      const notes = toNotes(RC.log, heardAt(), T.bar / STEPS, bars_ * STEPS); if (!notes.length) throw new Error("No notes were played");
      made = await api("POST", "/record/notes", { channel: chan().index, notes, lane: RC.lane, start: RC.start, bars: bars_, insert: RC.insert }, { quiet: true });
    }
  } catch (e) { recNote(e.message); }
  RC.tape = null; RC.T = null; RC.wave = []; RC.log = [];
  if (made) await landed(made, bars_);
  RC.phase = "idle"; renderRecord();
}
/** The take flies from the button to its place on the playlist. */
async function landed(made, size) {
  const from = $("#rec-go").getBoundingClientRect(), was = RC.lane; await pullSong().catch(quietly); loadChannels();
  RC.take = { ...made, start: RC.start, bars: size, end: RC.end }; sel = made.pattern; selClip = made.clip; RC.lane = made.lane; renderSong();
  const clip = $(`#rec-lanes [data-id="${made.clip}"]`);
  if (clip && view === "record") {
    clip.scrollIntoView({ block: "nearest" });
    if (!still.matches) {
      const to = clip.getBoundingClientRect(), f = el("i", "rec-fly"), at = (x, y, s) => `translate(${x - 20}px, ${y - 20}px) scale(${s})`, x0 = from.left + from.width / 2, x1 = to.left + to.width / 2, y0 = from.top + from.height / 2, y1 = to.top + to.height / 2;
      document.body.append(f); clip.style.opacity = 0;
      await f.animate([{ transform: at(x0, y0, 3) }, { transform: at((x0 + x1) / 2, y0 - 40, 1), offset: .45, easing: "cubic-bezier(.5,0,.9,.6)" }, { transform: at(x1, y1, .5) }], { duration: 460, easing: "cubic-bezier(.2,.6,.5,1)" }).finished.catch(quietly);
      f.remove(); clip.style.opacity = ""; spring(clip, [{ transform: "scale(1.06, .5)", filter: "brightness(2.4)" }, { transform: "none", filter: "none" }], { ms: 760 });
    }
  }
  if (made.lane !== was) toast(`Track ${was + 1} has a clip there, so it went on track ${made.lane + 1}`);
  RC.lane = nextLane(made.lane); if (RC.src === "keys") RC.insert = null; renderChips(); loadMixer();  // a mixer you picked for your voice stays picked
}
/** The take, starting exactly on its first beat: 24-bit, and quiet takes are brought up. `plain`: just as it came in. */
function cutTape(from, secs, { plain = false, bits = 24, up: raise = true } = {}) {
  const rate = RC.reel ? RC.reel.rate : RC.ctx.sampleRate, w = bits / 8, f0 = Math.round(from * rate), n = Math.round(secs * rate), out = new Float32Array(n); let top = 0;
  const [at, all] = tapeRun(RC.tape, f0); for (let i = Math.max(0, at - f0); i < n && f0 + i - at < all.length; i++) out[i] = all[f0 + i - at];
  for (const v of out) { const a = Math.abs(v); if (a > top) top = a; }
  if (top < .002 && !plain) throw new Error("The microphone heard nothing. Is it the right one, and switched on?");
  const up = plain || !raise ? 1 : Math.max(1, Math.min(4, .5 / top)), edge = Math.round(rate * .004);
  const v = new DataView(new ArrayBuffer(44 + n * w)), str = (o, s) => [...s].forEach((c, i) => v.setUint8(o + i, c.charCodeAt(0)));
  str(0, "RIFF"); v.setUint32(4, 36 + n * w, true); str(8, "WAVEfmt "); v.setUint32(16, 16, true); v.setUint16(20, bits === 32 ? 3 : 1, true); v.setUint16(22, 1, true);
  v.setUint32(24, rate, true); v.setUint32(28, rate * w, true); v.setUint16(32, w, true); v.setUint16(34, bits, true); str(36, "data"); v.setUint32(40, n * w, true);
  for (let i = 0, o = 44; i < n; i++, o += w) {
    const x = out[i] * up * Math.min(1, i / edge, (n - 1 - i) / edge); if (bits === 32) { v.setFloat32(o, x, true); continue; } const a = Math.max(-1, Math.min(1, x)); if (bits === 16) { v.setInt16(o, Math.round(a * 32766 + Math.random() - Math.random()), true); continue; } const s = Math.round(a * 8388607);
    v.setUint8(o, s & 255); v.setUint8(o + 1, (s >> 8) & 255); v.setUint8(o + 2, (s >> 16) & 255);
  }
  return new Blob([v.buffer], { type: "audio/wav" });
}
/** Keys as [step, length, note, velocity]. Starts are tidied to the grid; lengths stay as played. */
function toNotes(log, zero, step, most) {
  const q = RC.tidy, out = [];
  for (const e of log) {
    let a = (e.on - zero) / step; const b = ((e.off ?? ctxNow()) - zero) / step;
    if (a < -2 || b <= 0) continue;  // a touch early still counts as the first beat
    const len = Math.max(.25, b - a); a = Math.max(0, a); if (q) a = Math.round(a / q) * q;
    if (a < most) out.push([+a.toFixed(3), +Math.min(len, most - a).toFixed(3), e.note, Math.max(1, Math.round(e.vel))]);
  }
  return out.sort((x, y) => x[0] - y[0]);
}
/** Nothing was recording, but you played something good: keep it anyway. */
async function keepPlayed() {
  const ch = chan(), log = RC.log.filter(e => ch && e.ch === ch.index && e.off); if (!log.length || RC.phase !== "idle") return;
  let from = log.length - 1; while (from > 0 && log[from].on - log[from - 1].off < 2) from--;  // back to the last pause
  const some = log.slice(from), zero = some[0].on, size = Math.min(MOST, Math.max(1, Math.ceil((Math.max(...some.map(e => e.off)) - zero) / barLen() - .15)));
  RC.phase = "landing"; renderRecord(); await save();
  try { await landed(await api("POST", "/record/notes", { channel: ch.index, notes: toNotes(some, zero, barLen() / STEPS, size * STEPS), lane: RC.lane, start: RC.start, bars: size, insert: RC.insert }), size); RC.log = []; } catch { /* shown */ }
  RC.phase = "idle"; renderRecord();
}
function quiet() { if (playing) stop(); hush(); RC.heard = null; renderSay(); }
async function hearTake() {
  if (playing || RC.heard) return quiet();
  const t = RC.take; await save(); let r; try { r = await api("POST", "/record/ready", { start: t.start }); } catch { return; }
  startBar = t.start; mode = "song";
  if (r.backing === "fl") { api("POST", "/transport/play", { mode, start: t.start, once: true }).catch(quietly); return; }
  const go = await playSamples(t.start), zero = ctx().currentTime + .08; go(zero); RC.heard = { zero, bar: barLen(), start: t.start }; renderSay();
}
function undoTake() { const t = RC.take; if (!t) return; quiet(); RC.take = null; RC.lane = t.lane; RC.start = t.start; RC.end = t.end; timeTravel(undo, redo); renderRecord(); }
async function rawTake() {
  const t = RC.take; if (!t || t.busy) return; t.busy = true; quiet(); await save();
  try { const r = await api("POST", "/record/raw", { clip: t.clip, raw: !t.isRaw }); t.isRaw = r.raw; await pullSong([t.clip]); } catch { /* shown */ } t.busy = false; renderSay();
}
async function redoTake() { undoTake(); await save(); recStart(); }

/** A few seconds of the microphone, and what is wrong with it in plain words. Nothing of it is kept. */
async function checkMic() {
  if (RC.phase !== "idle" || checkMic.on || !(await openMic())) return; checkMic.on = true; closePop(); RC.take = null; const rate = RC.reel.rate, say = (t) => recNote(t, [["Stop", () => { checkMic.on = false; }]]); let r = null;
  try {
    RC.tape = []; say("Stay quiet for a moment"); for (let i = 0; i < 25 && checkMic.on; i++) await nap(100); if (checkMic.on) say("Now say something, as loud as you will sing"); for (let i = 0; i < 40 && checkMic.on; i++) await nap(100);
    if (checkMic.on && view === "record" && RC.tape && RC.tape.length) { say("Listening to it"); const a = RC.tape[0][0] / rate + .15; r = await api("POST", "/record/check", cutTape(a, RC.tape.at(-1)[0] / rate + MT_SIZE / rate - a, { plain: true }), { quiet: true }); }
  } catch (e) { r = { ok: false, say: e.message, tips: [] }; }
  const stopped = !checkMic.on; checkMic.on = false; if (RC.phase === "idle") RC.tape = null; if (stopped || !r) return recNote(null);
  recNote([r.say, ...(r.tips || [])].join(". "), [["Check again", checkMic], ["Good", () => recNote(null)]]); $("#rec-say").classList.add("check");
}

/** Click through the speakers, listen with the microphone: how late does it come back? */
async function matchTiming(b) {
  if (RC.phase !== "idle" || !(await openMic())) return;
  const c = ctx(), rate = RC.reel.rate, t0 = c.currentTime + .3, N = 8, gap = .35;
  b.textContent = "Listening"; b.disabled = true; RC.tape = []; for (let i = 0; i < N; i++) click(t0 + i * gap, true);
  await new Promise(r => setTimeout(r, (.3 + N * gap + .5) * 1000)); const tape = RC.tape || []; RC.tape = null; b.disabled = false;
  const lags = [];
  if (tape.length) {
    const [f0, all] = tapeRun(tape, t0 * rate);
    for (let i = 0; i < N; i++) {
      const a = Math.round((t0 + i * gap) * rate) - f0; if (a < 400) continue; const w = all.subarray(a, a + Math.round(gap * .9 * rate)); let top = 0, floor = 0;
      for (const v of w) top = Math.max(top, Math.abs(v)); for (let j = 1; j < 400; j++) floor = Math.max(floor, Math.abs(all[a - j]));
      if (top > .01 && top > floor * 3) lags.push(w.findIndex(v => Math.abs(v) > top * .3) / rate * 1000);
    }
  }
  lags.sort((x, y) => x - y); const mid = lags[lags.length >> 1];
  if (lags.filter(x => Math.abs(x - mid) < 8).length < 5) { b.textContent = "Match timing"; return toast("Couldn't hear the clicks. Turn your speakers up for a moment", true); }
  localStorage["micWait:" + RC.mic] = mid.toFixed(1); b.textContent = `Matched: ${Math.round(mid)} ms`; b.classList.add("done");
}

// ── what it looks like ───────────────────────────────────────────────────
const laneEmpty = (i) => !P.clips.some(c => c.lane === i) && !P.automation.some(a => a.lane === i);
const nextLane = (from = 0) => { for (let i = from; i < P.lanes.length; i++) if (laneEmpty(i)) return i; return P.lanes.length; };
const mixName = (n) => { const s = (P.mixer || {})[n]; return s && s.name ? `${s.name} (${n})` : `Mixer ${n}`; };
/** Where the take goes in the mixer: your choice, the track's earlier takes, or a new one. */
function mixerFor() {
  if (RC.src === "keys") { const ch = chan(), n = RC.insert ?? ((ch && (P.rack[ch.index] || {}).insert) || (ch && ch.mixer) || null); return { insert: n, text: n ? mixName(n) : "Master" }; }
  if (RC.insert) return { insert: RC.insert, text: mixName(RC.insert) };
  if (RC.insert === 0) return { insert: null, text: "New mixer track" };  // asked for
  for (const c of P.clips) if (c.lane === RC.lane) for (const k of Object.keys((pat(c.pattern) || { rows: {} }).rows)) { const i = P.rack[+k]; if (i && isTake(i.sound) && i.insert) return { insert: i.insert, text: mixName(i.insert) }; }
  const own = (P.lanes[RC.lane] || {}).insert; if (own) return { insert: own, text: mixName(own) };  // a template's track has its own
  return { insert: null, text: "New mixer track" };
}
function recNote(text, acts = []) { RC.note = text ? { text, acts } : null; renderSay(); }
function renderChips() {
  if (view !== "record" || !P) return; const ch = chan(), a = $("#rec-in");
  $$("#rec-src button").forEach(x => x.classList.toggle("on", x.dataset.src === RC.src));
  a.replaceChildren(el("span", "", RC.src === "mic" ? RC.micName || "Choose a microphone" : ch ? ch.name : "Add an instrument")); a.style.setProperty("--c", RC.src === "keys" && ch ? hexOf(ch, null) : "#ff6370");
  $("#rec-track").textContent = (P.lanes[RC.lane] || {}).name || `Track ${RC.lane + 1}`; $("#rec-mix").textContent = mixerFor().text;
  if (RC.src === "keys" && ch) instrumentFace(a, ch).catch(quietly);
}
async function instrumentFace(a, ch) {  // the plugin's own front panel, when it's a plugin
  const s = soundOf(ch); if (!s || isSample(s)) return; const now = soundNow(ch), p = (await allPlugins()).list.find(x => x.kind === "instrument" && now && x.name.toLowerCase() === String(now).toLowerCase()); if (!p || !p.art) return;
  const u = await artURL(p); if (chan() !== ch || $("img", a)) return; const i = el("img"); i.alt = ""; i.src = u; a.prepend(i);
}
function renderSay() {
  if (view !== "record") return; const box = $("#rec-say"), t = RC.take; box.replaceChildren(); box.className = RC.phase;
  const put = (...x) => { box.append(...x); };
  const played = RC.src === "keys" && RC.phase === "idle" && RC.log.filter(e => e.off).length > 2, keep = () => btn("Keep what you just played", "btn", keepPlayed, "You weren't recording, but it was heard");
  if (RC.note) return put(el("b", "", RC.note.text), ...RC.note.acts.map(([n, f]) => btn(n, "btn", f)), ...(played && !t ? [keep()] : []));
  if (inLoop()) return; if (RC.phase === "ready") return put(el("b", "", "Getting ready"));
  if (RC.phase === "landing") return put(el("b", "", "Putting it on the playlist"));
  if (RC.phase !== "idle") return put(el("b", "time", "0:00"), el("span", "", "Get ready"));
  if (t) return put(el("b", "", t.name), el("span", "", `${t.bars === 1 ? `bar ${t.start + 1}` : `bars ${t.start + 1} to ${t.start + t.bars}`}, track ${t.lane + 1}${t.insert ? `, mixer ${t.insert}` : ""}`), btn(playing || RC.heard ? "Stop" : "Play it", "btn", hearTake), ...(t.raw || t.isRaw ? [btn(t.isRaw ? "Cleaned take" : "Raw take", "btn", rawTake, t.isRaw ? "Without the room's noise again" : `${t.cleaned > 1 ? `The room is ${Math.round(t.cleaned)} dB quieter in it. ` : ""}This gives you the take as it was recorded`)] : []), btn("Again", "btn", redoTake, "Remove this take and record it again"), btn("Undo", "btn", undoTake, "Remove this take"));
  if (played) return put(keep());
  put(el("span", "", RC.src === "mic" ? "Space to record. Headphones keep the song out of your take" : "Space to record. Play with your computer keys, a MIDI keyboard or the mouse"));
}
function renderPiano() {
  const box = $("#rec-piano"); if (view !== "record") return; box.hidden = RC.src !== "keys"; if (box.hidden) return;
  const keys = el("div", "pk"), low = lowNote(), whites = 17; box.style.setProperty("--c", chan() ? hexOf(chan(), null) : "#ff8a3d"); keys.style.setProperty("--n", whites); let w = 0;
  for (let i = 0; i < 29; i++) {
    const black = NOTE[i % 12].includes("#"), k = el("i", black ? "black" : "", KB.mode === "piano" ? CAPS[i] || "" : ""); k.dataset.n = low + i; k.title = noteName(low + i);
    k.style.left = `${(black ? w - .31 : w) * 100 / whites}%`; if (!black) w++; if (RC.held.has(low + i)) k.classList.add("down"); keys.append(k);
  }
  const at = (e) => { const k = document.elementFromPoint(e.clientX, e.clientY); if (!k || !k.dataset.n || !k.closest(".pk")) return null; const r = k.getBoundingClientRect(); return [+k.dataset.n, Math.round(45 + 82 * Math.min(1, (e.clientY - r.top) / r.height))]; };
  let now = null; const lift = (e) => { if (now !== null) noteOff(now, e.timeStamp); now = null; };
  keys.onpointerdown = (e) => { const p = at(e); if (!p) return; keys.setPointerCapture(e.pointerId); now = p[0]; noteOn(p[0], p[1], e.timeStamp); };
  keys.onpointermove = (e) => { if (now === null) return; const p = at(e); if (p && p[0] !== now) { lift(e); now = p[0]; noteOn(p[0], p[1], e.timeStamp); } };
  keys.onpointerup = keys.onpointercancel = lift;
  const side = el("div", "pk-side"), oct = el("div", "seg"), tidy = el("div", "seg"); tidy.title = "Pulls the start of each note onto the grid";
  oct.append(btn("−", "", () => shiftKeys(-1), "An octave lower (left arrow)"), el("span", "", noteName(low)), btn("+", "", () => shiftKeys(1), "An octave higher (right arrow)"));
  for (const [t, q] of [["As played", 0], ["1/16", 1], ["1/8", 2]]) tidy.append(btn(t, RC.tidy === q ? "on" : "", () => { RC.tidy = q; localStorage.recTidy = q; renderPiano(); }));
  side.append(oct, el("small", "", RC.keysName || ""), tidy); box.replaceChildren(side, keys);
}
function shiftKeys(d) { if (Math.abs(RC.oct + d) > 3) return; letGo(); RC.oct += d; localStorage.recOct = RC.oct; renderPiano(); }

let recPx = 30;
/** Every bar of the song fits the width, down to 16 px a bar. */
function fitSong() {
  const box = $("#rec-lanes"), n = Math.max(songLen() + 4, RC.start + 8, (RC.end || 0) + 2, 16);
  recPx = Math.max(16, (box.clientWidth - HEAD) / n); box.style.setProperty("--bar", recPx + "px"); box.style.setProperty("--w", n * recPx + "px"); return n;
}
function renderSong() {
  if (view !== "record" || !P) return; if (RC.lane === null) RC.lane = nextLane();
  const box = $("#rec-lanes"), keep = box.scrollTop, n = fitSong();
  const rule = el("div", "rl rule"), nums = el("div", "rn"), every = recPx < 24 ? 4 : recPx < 40 ? 2 : 1; rule.append(el("u"), nums);
  for (let b = 0; b < n; b += every) { const s = el("span", b % 4 ? "" : "four", b + 1); s.style.left = `calc(var(--bar) * ${b})`; nums.append(s); }
  const lanes = [...P.lanes]; while (lanes.length <= RC.lane) lanes.push({ name: `Track ${lanes.length + 1}` });
  const rows = lanes.map((l, i) => {
    const row = el("div", "rl" + (i === RC.lane ? " armed" : "") + (laneOff(i, lanes) ? " muted" : "")), head = btn("", "rh", () => { if (RC.phase === "idle") { RC.lane = i; picked(); } }, "Record on this track"), body = el("div", "rb"); head.append(el("i"), el("span", "", l.name));
    for (const c of P.clips) {
      const p = c.lane === i && pat(c.pattern); if (!p) continue; const d = el("div", "rc"), cv = el("canvas"); d.dataset.id = c.id; d.style.cssText = `left:calc(var(--bar) * ${c.start});width:calc(var(--bar) * ${c.bars} - 1px);--c:${p.color}`;
      d.append(cv); if (c.bars * recPx > 46) d.append(el("span", "", p.name)); body.append(d); drawSoon(cv, p, c);
    }
    if (i === RC.lane) { const z = el("div"); z.id = "rec-zone"; z.append(el("canvas")); body.append(z); }
    body.onpointerdown = (e) => armFrom(e, i); row.append(head, body); return row;
  });
  const add = btn("Add track", "text rec-add", () => { if (RC.phase !== "idle") return; edit(() => P.lanes.push({ name: `Track ${P.lanes.length + 1}`, mute: false })); RC.lane = P.lanes.length - 1; picked(); $("#rec-zone").scrollIntoView({ block: "nearest" }); });
  const line = el("div"); line.id = "rec-line"; line.hidden = true; box.replaceChildren(rule, ...rows, add, line); box.scrollTop = keep; zone();
}
/** Click a track to record from that bar; drag to record exactly those bars. */
function armFrom(e, lane) {
  if (e.button || RC.phase !== "idle") return;
  const left = e.currentTarget.getBoundingClientRect().left, spot = (ev) => Math.max(0, Math.min(500, Math.floor((ev.clientX - left) / recPx))), a = spot(e);
  RC.lane = lane; RC.start = startBar = a; RC.end = null; picked();
  const mv = (ev) => { const b = spot(ev), s = Math.min(a, b), x = b === a ? null : Math.min(s + MOST, Math.max(a, b) + 1); if (s !== RC.start || x !== RC.end) { RC.start = startBar = s; RC.end = x; zone(); } };
  const up = () => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); }; addEventListener("pointermove", mv); addEventListener("pointerup", up);
}
function picked() { RC.take = null; renderSong(); renderChips(); renderSay(); spring($("#rec-zone"), [{ transform: "scale(.9, .6)" }, { transform: "none" }], { ms: 460 }); }
/** The red stretch a take will fill: open-ended, or the bars you dragged over. */
function zone(len) {
  const z = $("#rec-zone"); if (!z) return; const size = RC.end ? RC.end - RC.start : len === undefined ? 1 : Math.max(.05, len);
  z.style.left = `calc(var(--bar) * ${RC.start})`; z.style.width = `calc(var(--bar) * ${size})`; z.className = (len === undefined ? "" : "live") + (RC.end ? " set" : "");
}
function drawZone(len) {
  const z = $("#rec-zone"); if (!z) return; zone(len); const cv = z.firstChild, w = z.clientWidth, h = z.clientHeight, g = sizeCanvas(cv, w, h); g.fillStyle = "#ffe3dd";
  if (RC.src === "mic") {
    const tops = new Float32Array(Math.ceil(w / 2) + 1); for (const [t, v] of RC.wave) { const i = Math.floor(t / RC.T.bar * recPx / 2); if (i >= 0 && i < tops.length && v > tops[i]) tops[i] = v; }
    tops.forEach((v, i) => { if (v) { const t = Math.max(1, Math.sqrt(v) * (h - 4)); g.fillRect(i * 2, (h - t) / 2, 1.4, t); } });
  } else {
    const ns = RC.log.map(e => e.note), lo = Math.min(48, ...ns), hi = Math.max(72, ...ns), x = (t) => (t - heardAt()) / RC.T.bar * recPx;
    for (const e of RC.log) { const a = x(e.on); g.fillRect(a, (1 - (e.note - lo) / (hi - lo)) * (h - 5) + 1, Math.max(2, x(e.off ?? ctxNow()) - a - 1), 2.6); }
  }
}
function renderRecord() {
  if (view !== "record" || !P) return; const go = $("#rec-go"), on = RC.phase !== "idle", page = $("#record"); if (RC.lane === null) RC.lane = nextLane();
  if (RC.adding !== undefined && CH.length > RC.adding) { playWith(CH[CH.length - 1].index); RC.adding = undefined; RC.note = null; }
  page.dataset.phase = RC.phase; page.dataset.src = RC.src; go.ariaLabel = on ? "Stop" : "Record"; go.title = on ? "Stop (Space)" : "Record (Space)"; $("b", go).textContent = "";
  const m = $("#rec-metro"); m.classList.toggle("on", RC.metro); m.ariaPressed = RC.metro; m.style.setProperty("--beat", barLen() / 2 + "s");
  $$("#rec-count button").forEach(b => b.classList.toggle("on", +b.dataset.n === RC.count));
  renderSong(); renderChips(); renderSay(); renderPiano(); renderLoop(); loop();
}

// one picture a frame, only while the page is open
let looping = false, wasPlaying = false;
function loop() { if (!looping) { looping = true; requestAnimationFrame(frame); } }
function frame() {
  if (hidden()) { looping = false; return; } requestAnimationFrame(frame);
  const T = RC.T, now = RC.ctx ? ctxNow() : 0, face = $("#rec-go b"); let part = null;
  if (wasPlaying !== playing) { wasPlaying = playing; if (RC.take) renderSay(); }
  if (inLoop()) part = loopFrame(now);
  else if (T && (RC.phase === "count" || RC.phase === "rec")) {
    const at = (now - heardAt()) / T.bar;
    if (at < 0) {
      const show = T.beats ? String(Math.min(T.beats, Math.max(1, Math.ceil(-at * 4 - 1e-3)))) : "";
      if (face.textContent !== show) { face.textContent = show; spring(face, [{ transform: "scale(1.7)", opacity: .2 }, { transform: "none", opacity: 1 }], { ms: 380 }); }
      part = T.beats ? 1 + at * 4 / T.beats : 0;
    } else {
      if (RC.phase === "count") { RC.phase = "rec"; face.textContent = ""; $("#record").dataset.phase = "rec"; renderSay(); }
      const s = Math.floor(at * T.bar), clock = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")}`, loud = RC.src === "mic" && performance.now() - RC.hot < 1500 && RC.hot > 0;
      const where = loud ? "Too loud: move back or turn the mic down" : `bar ${RC.start + Math.floor(at) + 1}.${Math.floor(at % 1 * 4) + 1}${RC.end ? ` of ${RC.end}` : ""}`, t = $("#rec-say .time");
      if (t) { if (t.textContent !== clock) t.textContent = clock; const n = t.nextSibling; if (n.textContent !== where) n.textContent = where; n.classList.toggle("bad", loud); }
      part = RC.end ? at / (RC.end - RC.start) : at % 1; drawZone(at); lineAt(RC.start + at); if (at >= (RC.end ? RC.end - RC.start : MOST)) recStop();
    }
  } else if (RC.heard) { const at = RC.heard.start + (now - RC.heard.zero) / RC.heard.bar; if (at >= songLen()) quiet(); else lineAt(at); }
  else lineAt(playing && mode === "song" ? bar + frac : null);
  aura(part, now);
}
function lineAt(b) { const l = $("#rec-line"); if (!l) return; l.hidden = b === null; if (b !== null) l.style.transform = `translateX(${HEAD + b * recPx}px)`; }
/** Round the button: the last seconds of sound, ripples on the beat, and how far the bar is. */
function aura(part, now) {
  const cv = $("#rec-aura"), w = cv.clientWidth, h = cv.clientHeight; if (!w) return;
  const g = sizeCanvas(cv, w, h), r = $("#rec-go").offsetWidth / 2, t = performance.now() / 1000, room = Math.min(w, h) / 2 - r - 22, ch = RC.src === "keys" && chan(), live = RC.phase === "rec" || RC.phase === "count" || (inLoop() && LS.rec);
  const tint = live ? "#ff2a30" : ch ? hexOf(ch, null) : "#ff8a3d"; g.translate(w / 2, h / 2);
  if (RC.src === "keys" || !RC.stream) for (let i = 0; i < 120; i++) RC.ring[i] *= .94;
  g.strokeStyle = tint; RC.ripples = still.matches ? [] : RC.ripples.filter(p => now - p.t < .8);
  for (const p of RC.ripples) { const a = (now - p.t) / .8; if (a < 0) continue; g.globalAlpha = (1 - a) ** 2 * (p.strong ? .85 : .4); g.lineWidth = p.strong ? 3 : 1.6; g.beginPath(); g.arc(0, 0, r + 6 + a * room, 0, 7); g.stroke(); }
  g.lineCap = "round"; g.lineWidth = 3;
  for (let i = 0; i < 120; i++) {  // a voice runs down both sides from the top; notes flare where they sit
    const a = i / 60 * Math.PI - Math.PI / 2, v = RC.ring[RC.src === "mic" ? (i < 60 ? i : 119 - i) : i], calm = still.matches ? 0 : (Math.sin(t * 1.4 + i * .2094) + 1) * 1.6, x = Math.cos(a), y = Math.sin(a), far = r + 17 + calm + v * room * .8;
    g.globalAlpha = .22 + .7 * Math.min(1, v * 1.6); g.beginPath(); g.moveTo(x * (r + 15), y * (r + 15)); g.lineTo(x * far, y * far); g.stroke();
  }
  if (part !== null) { g.globalAlpha = 1; g.strokeStyle = "#fbf5ea"; g.beginPath(); g.arc(0, 0, r + 7, -Math.PI / 2, -Math.PI / 2 + Math.PI * 2 * Math.min(1, Math.max(0, part))); g.stroke(); }
  $("#rec-go").style.setProperty("--lv", Math.min(1, RC.level).toFixed(3)); if (RC.src === "keys") RC.level *= .9;
}

// ── choosing ─────────────────────────────────────────────────────────────
async function openInputs(b) {
  if (RC.phase !== "idle") return; const list = el("div", "pick-list");
  if (RC.src === "keys") {
    for (const c of CH) { const x = btn(c.name, chan() && c.index === chan().index ? "on" : "", () => { closePop(); playWith(c.index); RC.take = null; RC.note = null; renderRecord(); }); x.style.setProperty("--c", hexOf(c, null)); x.classList.add("dot"); list.append(x); }
    return openPop(b, [el("h3", "", "What do you want to play?"), ...(CH.length ? [list] : []), btn("Add an instrument", "btn hot big", addOne)], "picker rec-pop");
  }
  return micStudio(b);
}
/** The mixer comes up from below, in place of the tracks. Picking a strip sends the sound there. */
function showMix(on) {
  RC.mixing = on; $("#rec-under").classList.toggle("mix", on); $$("#rec-tabs button").forEach(b => b.classList.toggle("on", (b.dataset.under === "mix") === on)); $("#rec-mix").classList.toggle("on", on);
  if (!on) return; renderRecMix(); loadMixer(); $$("#rec-mixer > *").forEach((s, i) => { if (i < 16) spring(s, [{ transform: "translateY(90px) scale(.9)", opacity: 0 }, { transform: "none", opacity: 1 }], { delay: i * 22 }); });
}
/** The channel a strip is for: the instrument. A voice gets its own with every take. */
const mixWho = () => (RC.src === "keys" ? chan() && chan().index : undefined);
function mixNow() { return RC.src === "mic" || mixWho() !== undefined ? mixerFor().insert : null; }
/** What plays into a mixer track, by name. */
const feeds = (n) => (P.rack.length ? P.rack.filter(r => (r.insert || 0) === n) : CH.filter(c => c.mixer === n && c.kind !== "automation")).map(r => r.name);
function renderRecMix() {
  if (view !== "record" || !RC.mixing) return; const box = $("#rec-mixer"), keep = box.scrollLeft, now = mixNow(), plus = btn("", "rmx new" + (RC.src === "mic" && !now ? " on" : ""), () => assign(null));
  plus.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 3v10M3 8h10"/></svg>'; plus.append(el("b", "", "New track")); const out = [plus];
  for (const m of MX) {
    if (!m.index) continue; const i = String(m.index), s = el("div", "rmx" + (m.index === now ? " on" : "")), head = btn("", "", () => assign(m.index), `Send it to ${m.name}`), into = feeds(m.index), plain = /^Insert \d+$/.test(m.name) && !into.length, title = /^Insert \d+$/.test(m.name) && into.length ? into[0] : m.name; s.dataset.insert = i; s.style.setProperty("--c", m.hex || (m.color ? cssColor(m.color) : "#b0a899"));
    head.append(el("i"), el("b", "", plain ? "Empty" : title), el("small", "", i)); if (into.length) { if (into.length > 1 || into[0] !== title) head.append(el("em", "", into.length > 1 ? `${into.length} sounds` : into[0])); head.title = `${into.join(", ")} ${into.length > 1 ? "go" : "goes"} here. Click to send the next take here too`; } if (plain) s.classList.add("free"); s.append(head, fader(m, i)); out.push(s);
  }
  box.replaceChildren(...out); box.scrollLeft = keep;
}
async function assign(n) {
  if (RC.phase !== "idle") return; const who = mixWho();
  if (n === null && who !== undefined) { const used = new Set([0, ...P.rack.map(r => r.insert), ...CH.map(c => c.mixer), ...Object.entries(P.mixer || {}).filter(([, s]) => s.name).map(([k]) => +k)]); n = 1; while (used.has(n)) n++; }
  if (who === undefined) { RC.insert = n ?? 0; toast(n ? `Takes go to ${mixName(n)} until you pick another` : "Each take gets a mixer track of its own"); }
  else {
    const name = (P.rack[who] || CH.find(c => c.index === who) || {}).name || "";
    if (P.rack.length) { const own = (P.mixer[n] || {}).name; if (!(await mixEdit([{ do: "instrument", index: who, insert: n }, ...(own ? [] : [{ do: "strip", insert: n, name }])]))) return; }
    else try { await api("PATCH", `/channels/${who}`, { insert: n }); await loadChannels(); } catch { return; }
    RC.insert = null; toast(`${name} goes to mixer ${n}`);
  }
  renderChips(); renderSay(); renderRecMix(); squash($("#rec-mixer .on")); clearTimeout(RC.mixT); RC.mixT = setTimeout(() => showMix(false), 620);
}
function enterRecord() {
  if (RC.song !== P.name) { RC.song = P.name; RC.insert = null; }
  if (RC.lane !== null && RC.lane > P.lanes.length) RC.lane = null; renderRecord();
  if (RC.src === "mic") { if (localStorage.micOk) openMic(); } else findKeyboards();
}
async function leaveRecord() { letGo(); if (inLoop()) loopStop(); if (RC.phase === "rec") await recStop(); else if (RC.phase === "ready" || RC.phase === "count") recCancel(); hush(); RC.heard = null; if (view !== "record") closeMic(); }
function recordKey(e) {
  if (view !== "record" || !P || /INPUT|TEXTAREA/.test(e.target.tagName) || !$("#help").hidden) return false;
  if (loopKey(e)) return true;
  const down = e.type === "keydown";  // keys let go: kb.js, which knows what each played
  if (e.ctrlKey || e.metaKey || e.altKey) return false;
  if (e.code === "KeyH" && RC.src === "mic" && RC.phase === "idle") { if (down && !e.repeat) humFromRecord(); return true; }
  if (e.code === "Space") { if (down && !e.repeat) { if (RC.phase !== "idle") recStop(); else if (playing || RC.heard) quiet(); else recStart(); } return true; }
  if (e.code === "Escape" && RC.phase !== "idle" && RC.phase !== "landing") { if (down) { RC.phase === "rec" ? (recCancel(), toast("Take thrown away")) : recCancel(); } return true; }
  if (RC.src !== "keys") { if (down && e.code === "KeyR") { if (!e.repeat) RC.phase === "idle" ? recStart() : recStop(); return true; } return false; }
  if (down && (e.code === "ArrowLeft" || e.code === "ArrowRight")) { shiftKeys(e.code === "ArrowLeft" ? -1 : 1); return true; }
  return down && !e.shiftKey && kbDown(e, KB_CH);  // the layout chosen on the keyboard button
}

/** A recording drawn as the sound it is, on either playlist. */
const waves = new Map();
const WAVE_MEMO = new Map();  // path -> its wave, read once: a box opens with it drawn at once
function readWave(path) {
  if (!WAVE_MEMO.has(path)) { if (WAVE_MEMO.size > 60) WAVE_MEMO.clear(); WAVE_MEMO.set(path, readWaveNow(path).catch(e => { WAVE_MEMO.delete(path); throw e; })); }
  return WAVE_MEMO.get(path);
}
async function readWaveNow(path) {
  const r = await fetch("/api/v1/library/audio?path=" + encodeURIComponent(path), { cache: "no-store", headers: { "X-Fruity-Token": TOKEN } }); if (!r.ok) throw new Error("gone");
  const b = await new OfflineAudioContext(1, 1, 22050).decodeAudioData(await r.arrayBuffer()), d = b.getChannelData(0), n = Math.max(1, Math.min(6000, Math.ceil(b.duration * 40))), out = new Float32Array(n); let top = .05;
  for (let i = 0; i < d.length; i++) { const k = Math.min(n - 1, Math.floor(i / d.length * n)), v = Math.abs(d[i]); if (v > out[k]) out[k] = v; if (v > top) top = v; }
  return { out, top, secs: b.duration };
}
/** Audio clips show their sound: a take, a file that was dropped in, or notes turned into audio (one
 *  recording for each mixer track, drawn as one). */
function drawWave(cv, p, c) {
  if (Object.keys(p.roll || {}).length) return false; const all = Object.entries(p.rows || {}).filter(([, r]) => r.some(Boolean)).map(([k, r]) => [P.rack[+k], r]);
  if (!all.length || !all.every(([i, r]) => i && isSample(i.sound) && ((all.length === 1 && isTake(i.sound)) || (i.cut && r.every((v, n) => !v || !n))))) return false;
  Promise.all(all.map(([{ sound: path }]) => { if (!waves.has(path)) waves.set(path, readWave(path).catch(() => ({ out: new Float32Array(1), top: 1, secs: 1 }))); return waves.get(path); })).then(ss => {
    const w = cv.clientWidth, h = cv.clientHeight; if (!cv.isConnected || !w || !h) return; const g = sizeCanvas(cv, w, h), long = c.bars * barLen(), skip = (c.offset || 0) * barLen(), top = Math.max(...ss.map(s => s.top)), end = Math.max(...ss.map(s => s.secs)); g.fillStyle = cv.closest(".clip.sel") ? "#000" : p.color;
    for (let x = 0; x < w; x += 2) { const t = x / w * long + skip; if (t >= end) break; const v = Math.max(...ss.map(s => (t < s.secs ? s.out[Math.floor(t / s.secs * s.out.length)] : 0))), y = Math.max(1, Math.sqrt(v / top) * (h - 2)); g.fillRect(x, (h - y) / 2, 1.4, y); }
  });
  return true;
}
function wireRecord() {
  $("#rec-go").onclick = (e) => { e.currentTarget.blur(); RC.phase === "idle" ? (playing || RC.heard ? (quiet(), recStart()) : recStart()) : recStop(); };
  $$("#rec-src button").forEach(b => (b.onclick = () => {
    if (RC.phase !== "idle" || RC.src === b.dataset.src) return; letGo(); RC.src = localStorage.recSrc = b.dataset.src; RC.insert = null; RC.take = null; RC.note = null; RC.log = []; RC.ring.fill(0);
    if (RC.src === "keys") { closeMic(); findKeyboards(); } else openMic();
    renderRecord(); spring($("#rec-heart"), [{ transform: "scale(.9)" }, { transform: "none" }]); spring($("#rec-piano"), [{ transform: "translateY(50px) scale(.96)", opacity: 0 }, { transform: "none", opacity: 1 }]);
  }));
  $("#rec-metro").onclick = () => { RC.metro = !RC.metro; localStorage.recMetro = RC.metro ? "on" : "off"; $("#rec-metro").classList.toggle("on", RC.metro); $("#rec-metro").ariaPressed = RC.metro; if (RC.metro && RC.phase === "idle") { ctx(); click(RC.ctx.currentTime + .01, true); } };
  $$("#rec-count button").forEach(b => (b.onclick = () => { RC.count = +b.dataset.n; localStorage.recCount = RC.count; $$("#rec-count button").forEach(x => x.classList.toggle("on", x === b)); }));
  $("#rec-hum").onclick = (e) => { e.currentTarget.blur(); humFromRecord(); };
  $("#rec-in").onclick = (e) => openInputs(e.currentTarget); $("#rec-mix").onclick = () => showMix(!RC.mixing); $$("#rec-tabs button").forEach(b => (b.onclick = () => showMix(b.dataset.under === "mix"))); showMix(false);
  $("#rec-track").onclick = () => { showMix(false); const z = $("#rec-zone"); z.scrollIntoView({ block: "center", behavior: "smooth" }); spring(z, [{ transform: "scale(1.2, .7)" }, { transform: "none" }]); };
  for (const t of ["keydown", "keyup"]) addEventListener(t, (e) => { if (recordKey(e)) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  addEventListener("blur", letGo); document.addEventListener("visibilitychange", () => { if (!hidden()) loop(); });
  if (navigator.mediaDevices) navigator.mediaDevices.ondevicechange = () => { if (view === "record" && RC.src === "mic" && RC.phase === "idle" && localStorage.micOk && !RC.stream) openMic(); };
}
