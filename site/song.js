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

  function voice(type, f, t, d, v, o = {}) {
    const s = ctx.createOscillator(), g = ctx.createGain(), lp = ctx.createBiquadFilter(); s.type = type; s.frequency.setValueAtTime(f, t); if (o.to) s.frequency.exponentialRampToValueAtTime(o.to, t + (o.bend || .09)); s.detune.value = o.cents || 0;
    lp.type = "lowpass"; lp.frequency.setValueAtTime(o.cut || 9000, t); if (o.cut2) lp.frequency.exponentialRampToValueAtTime(o.cut2, t + d);
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(v, t + (o.a || .004)); g.gain.exponentialRampToValueAtTime(.0008, t + d); s.connect(lp).connect(g); g.connect(bus); if (o.send) { const w = ctx.createGain(); w.gain.value = o.send; g.connect(w).connect(echo); } s.start(t); s.stop(t + d + .02);
  }
  function hiss(t, d, v, cut, type = "highpass") { const s = ctx.createBufferSource(), g = ctx.createGain(), f = ctx.createBiquadFilter(); s.buffer = noise; f.type = type; f.frequency.value = cut; g.gain.setValueAtTime(v, t); g.gain.exponentialRampToValueAtTime(.0008, t + d); s.connect(f).connect(g).connect(bus); s.start(t, Math.random() * .5, d + .02); }
  const stab = (s) => now === G.house && s % 3 === 0;
  function sound(i, t) {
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
      noise = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate); const d = noise.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; turn();
    }
    ctx.resume(); const was = at(); on = true; zero = ctx.currentTime - was * len() + .06; next = Math.ceil(at()) + 1;
  }
  function stop() { const was = at(); on = false; zero = performance.now() / 1000 - was * len(); if (ctx) ctx.suspend(); }
  function pick(id) { now = G[id]; zero = clock(); seen = -1; next = on ? 1 : 0; reset(); }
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
  return { G, DRUMS, lv, knob, at, tick, pick, start, stop, turn, steps, onStep: (h) => hooks.push(h), get now() { return now; }, get on() { return on; } };
})();
