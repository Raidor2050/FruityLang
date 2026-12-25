// The song the page plays: six genres, a small synth and one clock that everything moves to.
// The tunes are written for this page. Without sound the clock still runs, so the page dances.
"use strict";
const Song = (() => {
  const row = (s) => [...s].map(c => (c === "x" ? 1 : 0));
  // chords are semitones above the key's note; bass and lead are per 16th, a dot rests
  const G = {
    trance: { name: "Trance", bpm: 138, key: 57, c: "#ffd84a", words: "trance at 138 with a soaring lead", kick: "x...x...x...x...", clap: "....x.......x...", hat: "..x...x...x...x.", perc: "x.xxx.xxx.xxx.xx", chords: [[0, 3, 7, 12], [8, 12, 15, 20], [3, 7, 10, 15], [10, 14, 17, 22]], bass: ".000.000.000.000", lead: "0.7.3.7.c.7.3.7." },
    house: { name: "House", bpm: 124, key: 57, c: "#ff6fd8", words: "a warm house track with piano stabs", kick: "x...x...x...x...", clap: "....x.......x...", hat: "..x...x...x...x.", perc: "x..x....x..x..x.", chords: [[0, 3, 7, 10], [5, 8, 12, 15], [3, 7, 10, 14], [10, 14, 17, 20]], bass: "..0..0..0..0..7.", lead: "7..5..3...0..3.." },
    techno: { name: "Techno", bpm: 134, key: 50, c: "#a98bff", words: "hypnotic techno, dry and driving", kick: "x...x...x...x...", clap: "............x...", hat: "..x...x...x...x.", perc: "..x..x..x..x..xx", chords: [[0, 7, 13], [0, 7, 13], [0, 7, 15], [0, 7, 12]], bass: "0.00.00.0.00.01.", lead: "..0.....1....0.." },
    trap: { name: "Trap", bpm: 142, key: 53, c: "#ff8a3d", words: "dark trap, long 808, rolling hats", kick: "x......x..x.....", clap: "........x.......", hat: "x.x.x.xxx.x.xxxx", perc: "......x.......x.", chords: [[0, 7, 12, 15], [0, 7, 12, 15], [8, 12, 15, 20], [7, 11, 14, 19]], bass: "0......0..0.....", lead: "c...b...7..3...." },
    dnb: { name: "Drum and bass", bpm: 174, key: 52, c: "#a6f04f", words: "fast drum and bass, growling bass", kick: "x.........x.....", clap: "....x.......x...", hat: "x.x.x.x.x.x.x.x.", perc: ".......x.x.....x", chords: [[0, 3, 7, 14], [0, 3, 7, 14], [8, 12, 15, 19], [5, 8, 12, 19]], bass: "0..0..0...3..5..", lead: "7.......3...2..." },
    lofi: { name: "Lo-fi", bpm: 82, key: 55, c: "#ff6370", words: "dusty lo-fi with lazy sevenths", kick: "x.....x...x.....", clap: "....x.......x...", hat: "x.x.x.x.x.x.x.xx", perc: "...x......x.....", chords: [[0, 3, 7, 10, 14], [5, 8, 12, 15, 19], [10, 14, 17, 20], [3, 7, 10, 14]], bass: "0.....0...7.....", lead: "e...c..a....7..." },
  };
  for (const g of Object.values(G)) { for (const k of ["kick", "clap", "hat", "perc"]) g[k] = row(g[k]); for (const k of ["bass", "lead"]) g[k] = [...g[k]].map(c => (c === "." ? -1 : parseInt(c, 16))); }
  const DRUMS = [["kick", "Kick", "#ff8a3d"], ["clap", "Clap", "#ffd84a"], ["hat", "Hat", "#4ad8ff"], ["perc", "Perc", "#a98bff"]];

  let now = G.trance, ctx = null, on = false, bus, echo, noise, filter, wet, shape, zero = performance.now() / 1000, next = 0, seen = -1;
  const steps = {}, knob = { tone: .8, space: .4, drive: .25 }, lv = new Float32Array(16), hooks = [];
  const reset = () => { for (const [k] of DRUMS) steps[k] = [...now[k]]; }; reset();
  const clock = () => (on ? ctx.currentTime : performance.now() / 1000), len = () => 60 / now.bpm / 4;
  /** Where the song is, in 16ths since the start. */
  const at = () => Math.max(0, (clock() - zero) / len());
  const hz = (n) => 440 * 2 ** ((n - 69) / 12);

  // ── recording: the visitor's microphone, cut on the beat and looped with the song. It never leaves the page.
  const TAP = `registerProcessor("tap", class extends AudioWorkletProcessor { constructor() { super(); this.b = new Float32Array(1024); this.n = 0; } process(i) { const c = i[0][0]; if (c) { if (!this.n) this.f = currentFrame; this.b.set(c, this.n); this.n += c.length; if (this.n >= 1024) { this.port.postMessage({ f: this.f, d: this.b.slice() }); this.n = 0; } } return true; } });`;
  const MOST = 8, takes = []; let job = null, sung = null, ear = null, count = 0, tapped = false, changed = () => {};
  const mod = (a, n) => ((a % n) + n) % n;
  /** Longer or shorter at the same pitch, for when the song's tempo changes: overlapping pieces, each moved to where it fits best. */
  function stretch(x, n) {
    const out = new Float32Array(n), W = 2048, H = W / 2, len = x.length, at = (i) => x[mod(i, len)]; if (Math.abs(n / len - 1) < .001) { out.set(x.subarray(0, n)); return out; }
    for (let o = 0, p = 0; o < n; o += H) {
      const want = Math.round(o * len / n); let best = 0, top = -Infinity; if (o) for (let d = -640; d <= 640; d += 8) { let c = 0; for (let j = 0; j < H; j += 12) c += at(want + d + j) * at(p + H + j); if (c > top) { top = c; best = d; } }
      p = want + best; for (let j = 0; j < W; j++) out[(o + j) % n] += at(p + j) * (.5 - .5 * Math.cos(j / W * Math.PI * 2)) * (o + j < n || o + j - n < H ? 1 : 0);
    } return out;
  }
  function silence() { for (const t of takes) { if (t.src) { t.src.stop(); t.src = null; } } }
  function sing() {
    silence(); if (!on) return; const L = len();
    for (const t of takes) if (t.bpm !== now.bpm) { const d = stretch(t.data, Math.round(t.bars * 16 * L * ctx.sampleRate)); t.buf = ctx.createBuffer(1, d.length, ctx.sampleRate); t.buf.copyToChannel(d, 0); t.bpm = now.bpm; }
    const when = ctx.currentTime + .05; // only now: fitting a take to a new tempo takes a moment
    for (const t of takes) {
      const long = t.bars * 16 * L; t.src = ctx.createBufferSource(); t.src.buffer = t.buf; t.src.loop = true; t.src.loopEnd = Math.min(long, t.buf.duration); t.gain ||= ctx.createGain(); t.gain.gain.value = t.mute ? 0 : 1; t.src.connect(t.gain).connect(sung); t.src.start(when, mod((when - zero) / L - t.from, t.bars * 16) * L);
    }
  }
  /** Ask for the microphone, count in a bar and record. Throws what the browser says when it can't. */
  async function record() {
    if (job) return; const mine = job = { state: "asking", env: [] }; changed();
    let stream;
    try {
      if (!navigator.mediaDevices?.getUserMedia || !ctx.audioWorklet) throw new DOMException("", "NotSupportedError");
      stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: false, autoGainControl: false, channelCount: 1 } });
      if (!tapped) { const u = URL.createObjectURL(new Blob([TAP], { type: "text/javascript" })); await ctx.audioWorklet.addModule(u); URL.revokeObjectURL(u); tapped = true; }
      if (job !== mine || !on) { stream.getTracks().forEach(t => t.stop()); return; }
      const src = ctx.createMediaStreamSource(stream), tap = new AudioWorkletNode(ctx, "tap", { channelCount: 1, channelCountMode: "explicit" }), mute = ctx.createGain(); mute.gain.value = 0; src.connect(tap).connect(mute).connect(ctx.destination);
      const L = len(), sr = ctx.sampleRate, s = stream.getAudioTracks()[0].getSettings(), late = Math.min(.35, (ctx.outputLatency || ctx.baseLatency || 0) + (s.latency || .01)); // you hear the song late, and your voice gets here late
      Object.assign(mine, { state: "counting", from: Math.ceil((at() + 2) / 16) * 16 + 16, L, sr, bpm: now.bpm, buf: new Float32Array(Math.ceil(MOST * 16 * L * sr)), got: 0, end: MOST * 16 * L, level: 0, close() { tap.port.onmessage = null; src.disconnect(); tap.disconnect(); mute.disconnect(); stream.getTracks().forEach(t => t.stop()); } });
      const first = Math.round((zero + mine.from * L + late) * sr); stream.getAudioTracks()[0].onended = cancel;
      tap.port.onmessage = ({ data: { f, d } }) => {
        let top = 0; for (const v of d) top = Math.max(top, Math.abs(v)); mine.level = Math.max(top, mine.level * .8); const p = f - first; if (p + d.length <= 0) return; if (mine.state === "counting") { mine.state = "recording"; changed(); }
        for (let i = Math.max(0, -p); i < d.length && p + i < mine.buf.length; i++) { mine.buf[p + i] = d[i]; const e = Math.floor((p + i) / sr / L * 2); mine.env[e] = Math.max(mine.env[e] || 0, Math.abs(d[i])); }
        mine.got = p + d.length; if (mine.got >= Math.floor(mine.end * sr)) keep();
      };
      count = mine.from; changed();
    } catch (e) { stream?.getTracks().forEach(t => t.stop()); if (job === mine) { job = null; count = 0; changed(); throw e; } }
  }
  function keep() {
    const j = job; j.close(); job = null; count = 0; const b = j.end / (16 * j.L), bars = [1, 2, 4, 8].find(n => n >= b - .12) || MOST, n = Math.round(bars * 16 * j.L * j.sr), data = new Float32Array(n), used = Math.min(n, j.got, Math.ceil(j.end * j.sr)); data.set(j.buf.subarray(0, used));
    let top = 0; for (const v of data) top = Math.max(top, Math.abs(v)); if (top < .004) { changed("quiet"); return; }
    const up = Math.min(16, .8 / top), soft = Math.round(.006 * j.sr); for (let i = 0; i < used; i++) data[i] *= up * Math.min(1, i / soft, (used - i) / soft);
    const buf = ctx.createBuffer(1, n, j.sr); buf.copyToChannel(data, 0); const env = Array.from({ length: bars * 32 }, (_x, i) => Math.min(1, (j.env[i] || 0) * up)); takes.push({ id: ++made, bars, from: mod(j.from, 128), bpm: j.bpm, data, buf, env, mute: false }); sing(); changed("kept");
  }
  let made = 0;
  function cancel() { if (!job) return; job.close?.(); job = null; count = 0; changed(); }
  /** Stop where the singer stopped; the rest of the bar stays empty. Before the first bar there is nothing to keep. */
  function done() { if (!job) return; if (job.state !== "recording") { cancel(); return; } job.end = Math.min(job.end, Math.max(.2, (at() - job.from) * job.L)); job.state = "keeping"; }
  function drop(t) { const i = takes.indexOf(t); if (i < 0) return; t.src?.stop(); t.gain?.disconnect(); takes.splice(i, 1); changed("gone"); }
  function hush(t, v) { t.mute = v; t.gain?.gain.setTargetAtTime(v ? 0 : 1, ctx.currentTime, .015); changed("mute"); }
  const scope = new Float32Array(512);
  /** How loud the voice is now: the microphone while recording, the takes while they play. */
  function loud() { if (job) return Math.min(1, (job.level || 0) * 3); if (!on || !takes.length) return 0; ear.getFloatTimeDomainData(scope); let m = 0; for (const v of scope) m = Math.max(m, Math.abs(v)); return Math.min(1, m * 1.2); }

  function voice(type, f, t, d, v, o = {}) {
    const s = ctx.createOscillator(), g = ctx.createGain(), lp = ctx.createBiquadFilter(); s.type = type; s.frequency.setValueAtTime(f, t); if (o.to) s.frequency.exponentialRampToValueAtTime(o.to, t + (o.bend || .09)); s.detune.value = o.cents || 0;
    lp.type = "lowpass"; lp.frequency.setValueAtTime(o.cut || 9000, t); if (o.cut2) lp.frequency.exponentialRampToValueAtTime(o.cut2, t + d);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + (o.a || .004)); g.gain.exponentialRampToValueAtTime(.0008, t + d); s.connect(lp).connect(g); g.connect(bus); if (o.send) { const w = ctx.createGain(); w.gain.value = o.send; g.connect(w).connect(echo); } s.start(t); s.stop(t + d + .02);
  }
  function hiss(t, d, v, cut, type = "highpass") { const s = ctx.createBufferSource(), g = ctx.createGain(), f = ctx.createBiquadFilter(); s.buffer = noise; f.type = type; f.frequency.value = cut; g.gain.setValueAtTime(v, t); g.gain.exponentialRampToValueAtTime(.0008, t + d); s.connect(f).connect(g).connect(bus); s.start(t, Math.random() * .5, d + .02); }
  const stab = (s) => now === G.house && s % 3 === 0;
  function sound(i, t) {
    if (i >= count - 16 && i < count && i % 4 === 0) voice("square", i % 16 ? 1050 : 1580, t, .05, .16);
    const s = i % 16, ch = now.chords[Math.floor(i / 16) % 4], L = len();
    if (steps.kick[s]) voice("sine", 150, t, .34, .85, { to: 46, bend: .08 });
    if (steps.clap[s]) { hiss(t, .17, .34, 1500, "bandpass"); hiss(t + .012, .1, .2, 2300, "bandpass"); }
    if (steps.hat[s]) hiss(t, .045, .15, 8500);
    if (steps.perc[s]) voice("triangle", 640 + (s % 3) * 190, t, .07, .12, { to: 380 });
    if (now.bass[s] >= 0) voice("sawtooth", hz(now.key - 24 + (ch[0] > 6 ? ch[0] - 12 : ch[0]) + now.bass[s] % 12), t, L * 1.7, .3, { cut: 900, cut2: 130 });
    if (s === 0 || stab(s)) for (const n of ch) voice("sawtooth", hz(now.key + n), t, now === G.house ? L * 2.4 : L * 14, .055, { cut: 2600, cut2: 500, a: now === G.house ? .004 : .05, send: .4, cents: n * 2 - 8 });
    if (now.lead[s] >= 0) for (const c of [-9, 9]) voice("sawtooth", hz(now.key + 12 + now.lead[s]), t, L * 2.2, .06, { cut: 4200, cut2: 900, send: .5, cents: c });
  }
  function turn(k, v) {
    if (k) knob[k] = v; if (!ctx) return;
    filter.frequency.setTargetAtTime(120 * 150 ** knob.tone, ctx.currentTime, .03); filter.Q.value = 1 + (1 - knob.tone) * 6; wet.gain.setTargetAtTime(knob.space * 1.1, ctx.currentTime, .03);
    const n = 512, c = new Float32Array(n), a = 1 + knob.drive * 14; for (let i = 0; i < n; i++) { const x = i / (n - 1) * 2 - 1; c[i] = Math.tanh(x * a) / Math.tanh(a) * (1 - knob.drive * .35); } shape.curve = c;
  }
  function start() {
    if (!ctx) {
      ctx = new (window.AudioContext || window.webkitAudioContext)(); bus = ctx.createGain(); filter = ctx.createBiquadFilter(); shape = ctx.createWaveShaper(); const out = ctx.createDynamicsCompressor(), vol = ctx.createGain(); vol.gain.value = .5; bus.connect(shape).connect(filter).connect(out).connect(vol).connect(ctx.destination);
      echo = ctx.createDelay(1); const back = ctx.createGain(); wet = ctx.createGain(); back.gain.value = .42; echo.delayTime.value = .33; echo.connect(back).connect(echo); echo.connect(wet).connect(filter);
      sung = ctx.createGain(); sung.gain.value = 1.15; ear = ctx.createAnalyser(); ear.fftSize = 512; sung.connect(bus); sung.connect(ear); const air = ctx.createGain(); air.gain.value = .22; sung.connect(air).connect(echo);
      noise = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate); const d = noise.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; turn();
    }
    ctx.resume(); const was = at(); on = true; zero = ctx.currentTime - was * len() + .06; next = Math.ceil(at()) + 1; sing();
  }
  function stop() { cancel(); silence(); const was = at(); on = false; zero = performance.now() / 1000 - was * len(); if (ctx) ctx.suspend(); }
  function pick(id) { cancel(); now = G[id]; zero = clock(); seen = -1; next = on ? 1 : 0; reset(); sing(); }
  // ahead of time, so a busy page never makes the beat late
  setInterval(() => { if (!on) return; const t = () => zero + next * len(); while (t() < ctx.currentTime - .05) next++; while (t() < ctx.currentTime + .16) { sound(next, Math.max(ctx.currentTime, t())); next++; } }, 40);

  /** Once a frame: levels for everything that moves. 0 all, 1 kick, 2 clap, 3 hat, 4 perc, 5 bass, 6-8 chords, 9-11 lead. */
  function tick(dt) {
    const i = Math.floor(at()), fall = Math.exp(-dt * 6.5), slow = Math.exp(-dt * 1.6); for (let k = 0; k < 16; k++) lv[k] *= k > 5 && k < 9 ? slow : fall;
    if (i !== seen) {
      seen = i; const s = i % 16; DRUMS.forEach(([k], n) => { if (steps[k][s]) lv[n + 1] = [1, .9, .55, .6][n]; });
      if (now.bass[s] >= 0) lv[5] = .85; if (s === 0 || stab(s)) lv[6] = lv[7] = lv[8] = .8; if (now.lead[s] >= 0) { lv[9] = .75; lv[10] = .6; lv[11] = .7; }
      hooks.forEach(h => h(i, s));
    }
    lv[0] = Math.max(lv[1], lv[2] * .8, lv[5] * .7); lv[12] = lv[4] * .7; lv[13] = lv[6] * .7; lv[14] = lv[9] * .8; lv[15] = (lv[3] + lv[5]) / 2;
  }
  return { G, DRUMS, lv, knob, at, tick, pick, start, stop, turn, steps, onStep: (h) => hooks.push(h), takes, record, done, drop, hush, loud, onTake: (f) => { changed = f; }, get job() { return job; }, get now() { return now; }, get on() { return on; } };
})();
