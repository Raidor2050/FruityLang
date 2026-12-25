// The microphone's own samples, every one of them.
//
// They used to come by way of the speakers' clock (tape.js). Whenever that clock stuttered, because
// the song was heavy or its blocks were longer than the microphone's, the browser threw samples away
// and left holes of silence: a buzz over the voice. Here they are read from the microphone itself,
// and only placed on the audio clock, so a take still starts exactly on its beat.
"use strict";

const MT_SIZE = 1024, MT_SETTLE = 16;  // samples in a block, and how many of the microphone's own blocks until the clock is known

/** From one sample rate to another, as the samples come: sample k of what comes out is heard k / to seconds in. */
function mtRate(from, to) {
  if (from === to) return (x) => x;
  const cut = Math.min(1, to / from) * .95, half = Math.ceil(24 / cut), many = 2 * half, fine = 256, tab = new Float32Array(many * (fine + 1));
  for (let p = 0; p <= fine; p++) { let sum = 0; for (let i = 0; i < many; i++) { const d = i - half + 1 - p / fine, w = Math.abs(d) < half ? .42 + .5 * Math.cos(Math.PI * d / half) + .08 * Math.cos(2 * Math.PI * d / half) : 0, a = Math.PI * cut * d; sum += tab[p * many + i] = w * (a ? Math.sin(a) / a : 1); } for (let i = 0; i < many; i++) tab[p * many + i] /= sum; }
  let old = new Float32Array(half), at = half, k = 0, done = 0;  // `at`: where the next sample is read, in `old`
  return (x) => {
    const all = new Float32Array(old.length + x.length); all.set(old); all.set(x, old.length); const out = [];
    for (; at + half < all.length; at = half + ++k * from / to - done) { const i = Math.floor(at), f = (at - i) * fine, p = Math.floor(f), g = f - p, a = p * many, b = a + many, s = i - half + 1; let v = 0; for (let j = 0; j < many; j++) v += all[s + j] * (tab[a + j] + (tab[b + j] - tab[a + j]) * g); out.push(v); }
    const drop = Math.max(0, Math.floor(at) - half); old = all.slice(drop); at -= drop; done += drop; return Float32Array.from(out);
  };
}
/** Both sides together; when only one of them carries sound, that one, at its full level. */
function mtMono(side) {
  let l = 0, r = 0, g = side === "left" ? 1 : side === "right" ? 0 : .5;
  return (a) => {
    const n = a.numberOfFrames, x = new Float32Array(n); a.copyTo(x, { planeIndex: 0, format: "f32-planar" }); if (a.numberOfChannels < 2) return x;
    const y = new Float32Array(n); a.copyTo(y, { planeIndex: 1, format: "f32-planar" }); let p = 0, q = 0; for (let i = 0; i < n; i++) { p += x[i] * x[i]; q += y[i] * y[i]; } l = l * .98 + p; r = r * .98 + q;
    const from = g; g += Math.max(-.05, Math.min(.05, (side === "left" || side === "right" ? g : l > r * 400 ? 1 : r > l * 400 ? 0 : .5) - g));
    for (let i = 0; i < n; i++) { const w = from + (g - from) * i / n; x[i] = x[i] * w + y[i] * (1 - w); } return x;
  };
}
/** Gives `tell(frame, 1024 samples)` for as long as the microphone is on, at `rate`. The samples follow
 *  on from one another exactly; the frame says when the first of them was heard on the audio clock, as
 *  well as that is known by then. Comes back once it is known: {stop, late, lost}. */
async function micTape(stream, tell, { rate = 0, side = "" } = {}) {
  const track = stream.getAudioTracks()[0], to = rate || ctx().sampleRate; if (!window.MediaStreamTrackProcessor) return mtOld(stream, tell, rate);
  const rd = new MediaStreamTrackProcessor({ track, maxBufferSize: 1000 }).readable.getReader(), mono = mtMono(side), tape = { rate: to, own: 0, sides: 1, lost: 0, late: 0, stop() { on = false; rd.cancel().catch(quietly); } };
  let on = true, fit = null, own = 0, n = 0, seen = 0, own0 = 0, stamped = false, out = new Float32Array(MT_SIZE), m = 0, k = 0, next = 0, set; const skew = [], wait = [], ready = new Promise(r => { set = r; });
  const put = (x) => { for (let i = 0; i < x.length;) { const c = Math.min(MT_SIZE - m, x.length - i); out.set(x.subarray(i, i + c), m); m += c; i += c; if (m < MT_SIZE) break; tell(Math.round((own0 + (RC.ctx ? Math.max(...skew) : 0)) * to) + k, out); k += MT_SIZE; out = new Float32Array(MT_SIZE); m = 0; } };
  (async () => {
    for (;;) {
      const { value, done } = await rd.read(); if (done || !on) { if (value) value.close(); break; }
      const secs = value.numberOfFrames / value.sampleRate, ts = value.timestamp / 1e6, now = performance.now() / 1000, gap = seen ? ts - next : 0; next = ts + secs;
      if (!seen) stamped = Math.abs(now - ts) < 1;  // its samples carry the page's own time; else they are taken to be as old as they are long
      if (value.sampleRate !== own) { own = tape.own = value.sampleRate; tape.sides = value.numberOfChannels; fit = mtRate(own, to); n = k = m = 0; }
      if (gap > .03 && gap < 2) { const miss = Math.round(gap * own); tape.lost += gap; n += miss; put(fit(new Float32Array(miss))); }  // the microphone itself left something out: the rest stays in time
      const from = (stamped ? ts : now - secs) - n / own, off = from - own0; own0 = !n || Math.abs(off) > .05 ? from : stamped ? own0 + off * .05 : Math.min(from, own0 + 1e-5);
      if (RC.ctx) { skew.push(RC.ctx.currentTime - now); if (skew.length > 40) skew.shift(); } const x = mono(value); value.close(); n += x.length; put(fit(x));
      if (wait.length < 64) { wait.push(now - ts); tape.late = .003 + (stamped ? Math.max(0, secs - [...wait].sort((a, b) => a - b)[wait.length >> 1]) : 0); }
      if (++seen >= MT_SETTLE) set();
    }
  })().catch(quietly).finally(set);
  await Promise.race([ready, new Promise(r => setTimeout(r, 1200))]); return tape;
}
/** A tape as one run of samples and the frame it starts on. The clock may have stumbled along the way:
 *  what counts is what it said around `frame`, where the take starts. */
function tapeRun(tape, frame = 0) {
  if (!tape || !tape.length) return [0, new Float32Array(0)]; let j = tape.findIndex(([f]) => f + MT_SIZE > frame); if (j < 0) j = tape.length - 1;
  const near = tape.map(([f], i) => f - i * MT_SIZE).slice(Math.max(0, j - 8), j + 9).sort((a, b) => a - b), all = new Float32Array(tape.length * MT_SIZE); tape.forEach(([, d], i) => all.set(d, i * MT_SIZE)); return [near[near.length >> 1], all];
}
/** An older browser: through the audio clock, as before. */
async function mtOld(stream, tell, rate) {
  const c = rate ? new AudioContext({ sampleRate: rate }) : ctx(); if (!c.fruityTape) { await c.audioWorklet.addModule("/studio/tape.js"); c.fruityTape = true; } if (rate) await c.resume();
  const from = c.createMediaStreamSource(stream), node = new AudioWorkletNode(c, "tape", { channelCount: 1, channelCountMode: "explicit" }), mute = c.createGain(); mute.gain.value = 0; from.connect(node).connect(mute).connect(c.destination); node.port.onmessage = (m) => tell(...m.data);
  return { rate: c.sampleRate, own: c.sampleRate, sides: 1, lost: 0, late: c.baseLatency + .01, stop() { from.disconnect(); node.disconnect(); if (rate) c.close().catch(quietly); } };
}
/** How a microphone is asked for: as it is. The browser must never turn its level up in Windows, where
 *  it stays up and every later take hisses (autoGainControl does that). */
const micWish = (more = {}) => { const id = localStorage.mic; return { audio: { ...(id ? { deviceId: { ideal: id } } : {}), echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: { ideal: 1 }, latency: { ideal: .01 }, ...more } }; };
