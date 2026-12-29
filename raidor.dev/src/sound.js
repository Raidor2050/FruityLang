// Every sound on the page, made on the spot: no audio files. All of it is in G, so anything goes with anything.
let ctx, out, tap, data, muted = false, noise;
const G = [0, 2, 4, 7, 9]; // major pentatonic
export const note = (i) => 196 * 2 ** ((Math.floor(i / 5) * 12 + G[((i % 5) + 5) % 5]) / 12);
export const midi = (m) => 440 * 2 ** ((m - 69) / 12);

function wake() {
  if (!ctx) {
    ctx = new (window.AudioContext || window.webkitAudioContext)({ latencyHint: 'interactive' });
    const lim = ctx.createDynamicsCompressor(); lim.threshold.value = -14; lim.ratio.value = 6;
    out = ctx.createGain(); tap = ctx.createAnalyser(); tap.fftSize = 256; tap.smoothingTimeConstant = .6; data = new Uint8Array(tap.frequencyBinCount);
    const vol = ctx.createGain(); wake.vol = vol; vol.gain.value = muted ? 0 : .7;
    out.connect(tap); out.connect(lim).connect(vol).connect(ctx.destination);
    // a small room
    const len = ctx.sampleRate * 1.3, ir = ctx.createBuffer(2, len, ctx.sampleRate); for (let c = 0; c < 2; c++) { const d = ir.getChannelData(c); for (let i = 0; i < len; i++) d[i] = (Math.random() * 2 - 1) * (1 - i / len) ** 3.5; }
    const verb = ctx.createConvolver(), wet = ctx.createGain(); verb.buffer = ir; wet.gain.value = .16; out.connect(verb).connect(wet).connect(lim);
    noise = ctx.createBuffer(1, ctx.sampleRate, ctx.sampleRate); const n = noise.getChannelData(0); for (let i = 0; i < n.length; i++) n[i] = Math.random() * 2 - 1;
  }
  if (ctx.state === 'suspended') ctx.resume();
  return ctx;
}
export const setMuted = (m) => { muted = m; if (ctx) wake.vol.gain.setTargetAtTime(m ? 0 : .7, ctx.currentTime, .02); };
export const sleep = (hidden) => { if (!ctx) return; if (hidden) { stop(); ctx.suspend(); } };
const env = (t, peak, len) => { const g = ctx.createGain(); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(peak, t + .004); g.gain.exponentialRampToValueAtTime(.0001, t + len); g.connect(out); return g; };
const osc = (type, f, t, len, to, f2) => { const o = ctx.createOscillator(); o.type = type; o.frequency.setValueAtTime(f, t); if (f2) o.frequency.exponentialRampToValueAtTime(f2, t + len * .5); o.connect(to); o.start(t); o.stop(t + len); };
const hiss = (t, len, peak, type, f) => { const s = ctx.createBufferSource(), b = ctx.createBiquadFilter(); s.buffer = noise; b.type = type; b.frequency.value = f; s.connect(b).connect(env(t, peak, len)); s.start(t, Math.random() * .5, len); };

export function mallet(f, vel = 1, at) { wake(); const t = at ?? ctx.currentTime; osc('sine', f, t, 1.1, env(t, .34 * vel, 1.1)); osc('sine', f * 4, t, .18, env(t, .09 * vel, .18)); osc('triangle', f * 2, t, .4, env(t, .06 * vel, .4)); }
export function pop(i, back) { wake(); const t = ctx.currentTime, f = note(i) * (back ? .75 : 1.5); osc('sine', f * .6, t, .11, env(t, .4, .11), f * 1.5); hiss(t, .03, .14, 'highpass', 3000); }
export function thud(vel = 1) { wake(); const t = ctx.currentTime; for (let i = 0; i < 6; i++) { const a = t + i * .045 + Math.random() * .02; osc('triangle', 130 + Math.random() * 160, a, .09, env(a, .13 * vel, .09)); } }

// plucked strings (Karplus-Strong), each note worked out once and kept
const plucks = new Map();
export function pluck(m, vel = 1, delay = 0) {
  wake(); let b = plucks.get(m);
  if (!b) {
    const sr = ctx.sampleRate, n = Math.round(sr / midi(m)), len = Math.floor(sr * 2.2), d = new Float32Array(len); b = ctx.createBuffer(1, len, sr);
    let prev = 0; for (let i = 0; i < n; i++) d[i] = prev = prev * .45 + (Math.random() * 2 - 1) * .55;
    for (let i = n; i < len; i++) d[i] = (d[i - n] * .5 + d[Math.max(0, i - n - 1)] * .5) * .9965;
    for (let i = 0; i < 2000; i++) d[len - 1 - i] *= i / 2000; b.copyToChannel(d, 0); plucks.set(m, b);
  }
  const s = ctx.createBufferSource(), g = ctx.createGain(); s.buffer = b; g.gain.value = .5 * vel; s.connect(g).connect(out); s.start(ctx.currentTime + delay);
}

// the beat: four rows of eight, shared by the pads and everything that listens
export const STEPS = 8, beat = [[1, 0, 0, 1, 0, 0, 1, 0], [0, 0, 1, 0, 0, 0, 1, 0], [1, 1, 1, 1, 1, 1, 1, 1], [1, 0, 0, 1, 0, 1, 0, 0]].map(r => r.map(Boolean));
const tune = [0, 5, 3, 7, 4, 8, 5, 2], cbs = []; let timer, step = 0, next = 0, bar = 0, queue = [];
export let playing = false;
export const onPlaying = (f) => cbs.push(f);
export function hit(row, s, t) {
  wake(); t ??= ctx.currentTime;
  if (row === 0) osc('sine', 150, t, .32, env(t, .95, .32), 44);
  else if (row === 1) { hiss(t, .17, .42, 'bandpass', 1700); hiss(t + .012, .1, .25, 'highpass', 2500); }
  else if (row === 2) hiss(t, s % 2 ? .04 : .07, s % 2 ? .1 : .17, 'highpass', 7500);
  else { mallet(note(tune[s] + (bar % 4 === 3 ? 1 : 0)), .8, t); osc('triangle', note(tune[s] % 5) / 4, t, .3, env(t, .3, .3)); }
}
const LEN = 60 / 112 / 2;
function schedule() { while (next < ctx.currentTime + .14) { for (let r = 0; r < 4; r++) if (beat[r][step]) hit(r, step, next); queue.push([step, next]); step = (step + 1) % STEPS; if (!step) bar++; next += LEN * (step % 2 ? 1.14 : .86); } }
function stop() { if (!playing) return; playing = false; clearInterval(timer); queue = []; cbs.forEach(f => f(false)); }
export function toggleBeat() { if (playing) return stop(); wake(); playing = true; step = bar = 0; next = ctx.currentTime + .06; timer = setInterval(schedule, 30); schedule(); cbs.forEach(f => f(true)); }
/** The step sounding right now, or -1. */
export function current() { if (!playing) return -1; while (queue.length > 1 && queue[1][1] <= ctx.currentTime) queue.shift(); return queue[0] && queue[0][1] <= ctx.currentTime ? queue[0][0] : -1; }
/** Low, middle and high loudness of the page, 0 to 1. */
const lv = [0, 0, 0];
export function levels() { if (!ctx || ctx.state !== 'running') { lv.fill(0); return lv; } tap.getByteFrequencyData(data); const a = (f, t) => { let s = 0; for (let i = f; i < t; i++) s += data[i]; return s / (t - f) / 255; }; lv[0] = a(0, 3); lv[1] = a(3, 16); lv[2] = a(24, 90); return lv; }
