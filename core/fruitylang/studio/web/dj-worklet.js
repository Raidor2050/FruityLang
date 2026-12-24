// The sound of the Mix/DJ tab: two decks, their mixer, effects, the headphones and the limiter, in
// one audio processor, so that both decks move on the same sample clock and stay locked.
//
// Positions are in samples of the song (44.1 kHz). A deck reads its song straight while it is
// scratched or turned, and in short overlapping pieces (WSOLA) when tempo and key go their own ways.
"use strict";
const SONG = 44100, Q = SONG / sampleRate;
const HOP = 1152, REACH = 560;            // key lock: half a piece, and how far it looks for a match
const WIN = new Float32Array(HOP); for (let i = 0; i < HOP; i++) WIN[i] = Math.sin(Math.PI / 2 * i / HOP) ** 2;
const FADE = Math.round(.006 * sampleRate);
const clamp = (x, a, b) => x < a ? a : x > b ? b : x;
const PARTS = ["drums", "bass", "vocals"];
// live sound is kept in a ring: the last minute and a half, to scratch, loop and go back in
const RING = 1 << 22, COL = SONG / 150;   // and how much of it one column of its picture shows

class Reader {                            // one way through a song: straight, or in pieces
  constructor(d) { this.d = d; this.pos = 0; this.j = 0; this.a = 0; this.b = 0; this.whole = true; this.fresh = true; }
  jump(pos) { this.pos = pos; this.fresh = true; }
  copy(o) { this.pos = o.pos; this.j = o.j; this.a = o.a; this.b = o.b; this.whole = o.whole; this.fresh = o.fresh; }
  /** Where the next piece starts so it carries on from this one: the best match near where it should. */
  match(want, from) {
    const x = this.d.main, n = this.d.len, M = this.d.mask; if (!x) return want;
    want = Math.round(want); from = Math.round(from); const size = 720;
    if (from < 0 || from + size >= n || want - REACH < 0 || want + REACH + size >= n) return want;
    let best = -1e9, at = 0;
    const look = (off, step) => { let s = 0, e = 1; for (let i = 0; i < size; i += step) { const p = ((from + i) & M) * 2, q = ((want + off + i) & M) * 2, v = x[q] + x[q + 1]; s += (x[p] + x[p + 1]) * v; e += v * v; } return s / Math.sqrt(e) * (1 - Math.abs(off) / REACH * .06); };
    for (let off = -REACH; off <= REACH; off += 7) { const s = look(off, 6); if (s > best) { best = s; at = off; } }
    const near = at; best = -1e9; for (let off = near - 6; off <= near + 6; off++) { const s = look(off, 3); if (s > best) { best = s; at = off; } }
    return want + at;
  }
  /** The next sample into d.l, d.r. `step`: how far the song moves, `tone`: how fast it is read. */
  next(step, tone, whole) {
    const d = this.d; if (whole !== this.whole) { this.whole = whole; this.fresh = true; }
    if (whole) { d.read(this.pos); this.pos += step; return; }
    if (this.fresh) { this.a = this.pos - HOP * tone; this.b = this.pos + HOP * (step - tone); this.b = this.match(this.b, this.pos); this.j = 0; this.fresh = false; }
    const w = WIN[this.j]; d.read(this.a + (HOP + this.j) * tone); const l = d.l, r = d.r; d.read(this.b + this.j * tone);
    d.l = l + (d.l - l) * w; d.r = r + (d.r - r) * w; this.pos += step;
    if (++this.j >= HOP) { this.a = this.b; this.b = this.match(this.pos + HOP * (step - tone), this.a + HOP * tone); this.j = 0; }
  }
}

class Biquad {
  constructor() { this.s = new Float64Array(4); this.c = [1, 0, 0, 0, 0]; }
  set(kind, f, q = Math.SQRT1_2) {
    const w = 2 * Math.PI * clamp(f, 10, sampleRate * .45) / sampleRate, c = Math.cos(w), a = Math.sin(w) / (2 * q), n = 1 + a;
    this.c = kind === "lp" ? [(1 - c) / 2 / n, (1 - c) / n, (1 - c) / 2 / n, -2 * c / n, (1 - a) / n] : kind === "hp" ? [(1 + c) / 2 / n, -(1 + c) / n, (1 + c) / 2 / n, -2 * c / n, (1 - a) / n] : [(1 - a) / n, -2 * c / n, 1, -2 * c / n, (1 - a) / n];
    return this;
  }
  run(x, ch) { const s = this.s, c = this.c, i = ch * 2, y = c[0] * x + s[i]; s[i] = c[1] * x - c[3] * y + s[i + 1]; s[i + 1] = c[2] * x - c[4] * y; return y; }
}

class Isolator {                          // three bands that add up to the sound again, and close fully
  constructor(lo = 240, hi = 2600) { const f = (k, x) => new Biquad().set(k, x); this.f = [f("lp", lo), f("lp", lo), f("hp", lo), f("hp", lo), f("lp", hi), f("lp", hi), f("hp", hi), f("hp", hi), f("ap", hi)]; this.o = [0, 0, 0]; }
  run(x, ch) { const f = this.f, l = f[1].run(f[0].run(x, ch), ch), r = f[3].run(f[2].run(x, ch), ch), o = this.o; o[0] = f[8].run(l, ch); o[1] = f[5].run(f[4].run(r, ch), ch); o[2] = f[7].run(f[6].run(r, ch), ch); return o; }
}

class Sweep {                             // one knob: left closes the top, right opens the bottom
  constructor() { this.v = 0; this.s = new Float64Array(4); this.o = [0, 0]; }
  run(l, r, want) {
    this.v += (want - this.v) * .0012; const v = this.v, m = Math.abs(v), o = this.o; if (m < .015) { o[0] = l; o[1] = r; return o; }
    const f = v < 0 ? 18000 * Math.pow(.0055, m) : 24 * Math.pow(330, m), g = Math.tan(Math.PI * Math.min(.47, f / sampleRate)), k = 1.35 - .75 * m, h = 1 / (1 + g * (g + k)), s = this.s, wet = Math.min(1, (m - .015) * 14);
    for (let c = 0; c < 2; c++) { const x = c ? r : l, i = c * 2, v3 = x - s[i + 1], v1 = h * (s[i] + g * v3), v2 = s[i + 1] + g * v1; s[i] = 2 * v1 - s[i]; s[i + 1] = 2 * v2 - s[i + 1]; const y = v < 0 ? v2 : x - k * v1 - v2; o[c] = x + (y - x) * wet; }
    return o;
  }
}

class Fx {                                // after the fader, so a tail rings on when the fader is down
  constructor() { const n = Math.round(sampleRate * 4); this.L = new Float32Array(n); this.R = new Float32Array(n); this.n = n; this.i = 0; this.kind = "echo"; this.beats = .5; this.depth = .5; this.on = false; this.wet = 0; this.lp = [0, 0]; this.o = [0, 0]; this.rev = null; this.ph = 0; this.grab = -1; this.hold = 0; this.had = [0, 0]; this.len = 1; }
  set(o) { if (o.kind && o.kind !== this.kind) { this.kind = o.kind; this.L.fill(0); this.R.fill(0); this.grab = -1; } if (o.beats) this.beats = o.beats; if (o.depth !== undefined) this.depth = o.depth; if (o.on !== undefined) { this.on = o.on; if (o.on) this.grab = -1; } }
  /** `per`: samples in a beat; `at`: where in the beats the song is. */
  run(l, r, per, at) {
    const o = this.o, n = this.n, i = this.i, L = this.L, R = this.R, k = this.kind, tail = k === "echo" || k === "space"; this.wet += ((this.on ? 1 : 0) - this.wet) * .003;
    this.i = i + 1 >= n ? 0 : i + 1; const inl = tail ? l * this.wet : l, inr = tail ? r * this.wet : r, d = this.depth;
    if (k === "space") return this.space(l, r, inl, inr, d);
    const want = clamp(per * this.beats, 32, n - 4);
    if (k === "echo") {
      this.len += (want - this.len) * .0008; if (Math.abs(want - this.len) > want * .5) this.len = want;
      const p = (i - this.len + n * 2) % n, a = p | 0, f = p - a, b = a + 1 >= n ? 0 : a + 1, el = L[a] + (L[b] - L[a]) * f, er = R[a] + (R[b] - R[a]) * f, fb = this.on ? .35 + d * .5 : .62;
      this.lp[0] += (el - this.lp[0]) * .42; this.lp[1] += (er - this.lp[1]) * .42; L[i] = inl + this.lp[1] * fb; R[i] = inr + this.lp[0] * fb; o[0] = l + el * (.35 + d * .6); o[1] = r + er * (.35 + d * .6); return o;
    }
    if (k === "roll") {                   // the last bit, again and again, gets shorter as it is turned up
      L[i] = l; R[i] = r; if (!this.on && this.wet < .01) { this.grab = -1; o[0] = l; o[1] = r; return o; }
      if (this.grab < 0) { this.grab = i; this.hold = 0; } const len = Math.max(64, Math.round(want * (d > .66 ? .25 : d > .33 ? .5 : 1)));
      const p = (this.grab - len + this.hold % len + n * 2) % n, e = Math.min(1, (this.hold % len) / 60, (len - this.hold % len) / 60); this.hold++;
      if (this.hold < n - len * 2) { o[0] = l + (L[p] * e - l) * this.wet; o[1] = r + (R[p] * e - r) * this.wet; } else { o[0] = l; o[1] = r; this.grab = -1; } return o;
    }
    if (k === "flanger") {
      this.ph += 1 / (per * this.beats * 8); if (this.ph > 1) this.ph--; L[i] = l + this.had[0] * d * .7; R[i] = r + this.had[1] * d * .7;
      for (let c = 0; c < 2; c++) { const t = (.0004 + .0052 * (.5 + .5 * Math.sin(2 * Math.PI * (this.ph + c * .12)))) * sampleRate, p = (i - t + n) % n, a = p | 0, f = p - a, B = c ? R : L, v = B[a] + (B[a + 1 >= n ? 0 : a + 1] - B[a]) * f; this.had[c] = v; o[c] = (c ? r : l) + v * .8 * this.wet; } return o;
    }
    if (k === "gate") { const x = at / this.beats, g = x - Math.floor(x) < 1 - .3 - d * .45 ? 1 : 0; this.lp[0] += (g - this.lp[0]) * .02; const m = 1 + (this.lp[0] - 1) * this.wet; o[0] = l * m; o[1] = r * m; return o; }
    if (k === "crush") { const hold = 1 + Math.floor(d * d * 26); if (++this.hold >= hold) { this.hold = 0; const q = Math.pow(2, 12 - d * 8); this.had[0] = Math.round(l * q) / q; this.had[1] = Math.round(r * q) / q; } o[0] = l + (this.had[0] - l) * this.wet; o[1] = r + (this.had[1] - r) * this.wet; return o; }
    o[0] = l; o[1] = r; return o;
  }
  space(l, r, inl, inr, d) {              // a hall: eight lines that feed each other
    if (!this.rev) { const len = [1557, 1789, 2143, 2473, 2861, 3253, 3697, 4177].map(x => Math.round(x * sampleRate / 44100)); this.rev = { len, b: len.map(n => new Float32Array(n)), i: len.map(() => 0), lp: new Float64Array(8) }; }
    const v = this.rev, fb = .8 + d * .17, x = []; let sum = 0; for (let k = 0; k < 8; k++) { const y = v.b[k][v.i[k]]; v.lp[k] += (y - v.lp[k]) * .45; x[k] = v.lp[k]; sum += x[k]; }
    let a = 0, b = 0; for (let k = 0; k < 8; k++) { v.b[k][v.i[k]] = (k & 1 ? inr : inl) * .5 + (x[k] - sum * .25) * fb; if (++v.i[k] >= v.len[k]) v.i[k] = 0; if (k & 1) b += x[k]; else a += x[k]; }
    this.o[0] = l + a * (.2 + d * .5); this.o[1] = r + b * (.2 + d * .5); return this.o;
  }
}

class Deck {
  constructor(n) {
    this.n = n; this.main = null; this.len = 0; this.parts = {}; this.beats = null; this.bi = 0; this.l = 0; this.r = 0; this.id = "";
    this.cur = new Reader(this); this.old = new Reader(this); this.fade = 0; this.oldStep = 0;
    this.playing = false; this.holding = false; this.motor = 0; this.pitch = 1; this.speed = this.tone = 1; this.lock = true; this.semis = 0; this.sync = false; this.beatOn = true; this.rate = 0; this.ratio = 1; this.snap = false; this.hv = 0; this.ht = 0; this.hs = 0; this.hm = 0; this.lean = 0; this.judge = false; this.quant = true; this.slip = false; this.away = null;
    this.ring = this.mic = this.near = false; this.mask = -1; this.hold = 0; this.behind = 0; this.dry = 0; this.heard = 0; this.pic = null; this.cue = 0; this.loop = null; this.touch = false; this.to = 0; this.v = 0; this.bend = 0; this.push = 0; this.free = 0; this.brake = .16;
    this.eq = new Isolator(); this.sweep = new Sweep(); this.fx = new Fx(); this.want = { gain: 1, fader: 1, lo: 1, mid: 1, hi: 1, filter: 0, drums: 1, bass: 1, vocals: 1, rest: 1, x: 1, xlo: 1, xv: 1, xd: 1, xr: 1, cue: 0 }; this.g = { ...this.want }; this.peak = [0, 0, 0, 0]; this.over = false;
  }
  load(m) {
    this.main = m.main; this.len = m.main ? m.main.length / 2 : 0; this.begin(m); this.parts = m.parts || {}; this.beats = m.beats; this.id = m.id; this.bi = 0; this.playing = this.holding = this.touch = false; this.motor = 0; this.loop = this.away = null; this.semis = 0; this.v = this.bend = this.push = this.free = this.hv = 0; this.beatOn = true; this.snap = false;
    this.cue = m.cue || 0; this.fade = 0; this.cur.jump(this.cue); this.over = false; this.want.auto = m.auto || 1; this.g.auto = this.want.auto; for (const k of ["drums", "bass", "vocals", "rest"]) this.want[k] = 1;
  }
  // ── live sound ──
  /** It comes in while it plays: from a program over `m.port`, or a microphone at this processor's own input. */
  begin(m) {
    if (this.port) { this.port.onmessage = null; this.port = null; } this.ring = !!m.live; this.mask = m.live ? RING - 1 : -1; this.mic = m.live === "mic"; this.near = this.ring; this.behind = this.dry = 0; this.fill = this.ring; this.heard = currentTime; if (!this.ring) return;
    this.len = 0; this.hold = (this.mic ? .003 : .09) * SONG; this.pic = { x: new Uint8Array(6000), n: 0, at: 0, k: 0, top: [0, 0, 0], pow: [0, 0, 0], ref: [.1, .1, .06], s: [0, 0, 0, 0] }; this.at0 = 0; this.last = [0, 0];
    if (m.port) { this.port = m.port; m.port.onmessage = (e) => this.take(new Int16Array(e.data)); }
  }
  take(x) {
    const M = this.mask, n = x.length >> 1, y = this.main; let w = this.len; for (let i = 0; i < n; i++, w++) { const k = (w & M) * 2; y[k] = x[i * 2]; y[k + 1] = x[i * 2 + 1]; this.draw((x[i * 2] + x[i * 2 + 1]) / 65536); }
    this.len = w; if (this.dry > 0 && this.dry < .4 && this.len > SONG) this.hold = Math.min(.4 * SONG, this.hold + (this.mic ? .004 : clamp(this.dry, .025, .08)) * SONG); this.dry = 0; this.heard = currentTime;   // it came late: from now on a little further behind
  }
  /** A microphone, at the speed of the sound card, into the ring at the speed of songs. */
  speak(ins, n) {
    const a = ins[0], b = ins[1] || a, x = this.said && this.said.length >= n * 4 ? this.said : (this.said = new Int16Array(n * 4)); let k = 0, t = this.at0;
    for (let i = 0; i < n; i++) { while (t < 1) { const l = this.last[0] + (a[i] - this.last[0]) * t, r = this.last[1] + (b[i] - this.last[1]) * t; x[k++] = clamp(l, -1, 1) * 32767; x[k++] = clamp(r, -1, 1) * 32767; t += 1 / Q; } t -= 1; this.last[0] = a[i]; this.last[1] = b[i]; }
    this.at0 = t; this.take(x.subarray(0, k));
  }
  draw(v) {                               // its picture, a column at a time: low, middle, high
    const p = this.pic, s = p.s; s[0] += (v - s[0]) * .03; s[1] += (s[0] - s[1]) * .03; s[2] += (v - s[2]) * .32; s[3] += (s[2] - s[3]) * .32; const o = s[1], h = v - s[3], m = s[3] - s[1], T = p.top, P = p.pow; let y = o < 0 ? -o : o; if (y > T[0]) T[0] = y; P[0] += o * o; y = m < 0 ? -m : m; if (y > T[1]) T[1] = y; P[1] += m * m; y = h < 0 ? -h : h; if (y > T[2]) T[2] = y; P[2] += h * h;
    if (++p.k < COL) return; p.k = 0; for (let q = 0; q < 3; q++) { const u = .6 * T[q] + .64 * Math.sqrt(P[q] / COL), f = p.ref; f[q] = Math.max(u, f[q] * .9997, .004); if (p.n * 3 + q < p.x.length) p.x[p.n * 3 + q] = Math.pow(u / f[q], .8) * [255, 219, 184][q]; T[q] = P[q] = 0; } p.n++;
  }
  /** Where "now" is: as close behind what comes in as can be without running dry. */
  now() { return this.len - this.hold - (this.semis && this.lock || Math.abs(this.speed - 1) > .015 && this.lock ? HOP * 2 * Math.max(1, this.tone) + REACH : 4); }
  toNow() { this.near = true; this.behind = 0; this.fill = this.now() < 0; this.jump(Math.max(0, this.now())); }
  /** The speed of live sound: with what comes in, slower and so further behind it, or catching up. */
  steer(n) {
    const lag = this.now() - this.cur.pos; this.lag = lag / SONG; if (this.touch || !this.playing) return this.pitch; if (this.loop && this.loop.on) return this.pitch;
    if (lag > RING - SONG * 8) { this.toNow(); return 1; } if (this.near && this.pitch < .9995) this.near = false; if (!this.near) { if (lag > 200 || this.pitch < .9995) return this.pitch; this.near = true; this.behind = 0; }
    if (lag > (this.len < SONG * 8 ? .06 : .3) * SONG) { this.toNow(); return 1; } if (this.fill) { if (lag < 0) { this.dry += this.dry ? n / sampleRate : 0; return 1; } this.fill = false; this.behind = 0; } else if (this.cur.pos + n * 2 + 4 > this.len) { this.dry = n / sampleRate; this.fill = true; return 1; } this.behind += (lag - this.behind) * .015; const e = this.behind / SONG; const most = Math.abs(e) > .04 ? .01 : .004; return 1 + (Math.abs(e) < .002 ? 0 : clamp(e * .5, -most, most));
  }
  read(p) {
    if (this.ring) return this.reread(p); const i = Math.floor(p), x = this.main; if (!x || i < 1 || i + 2 >= this.len) { this.l = this.r = 0; return; }
    const t = p - i, t2 = t * t, t3 = t2 * t, a = -.5 * t3 + t2 - .5 * t, b = 1.5 * t3 - 2.5 * t2 + 1, c = -1.5 * t3 + 2 * t2 + .5 * t, d = .5 * t3 - .5 * t2, k = (i - 1) * 2, g = this.g, rest = g.rest * g.xr;
    let l = (x[k] * a + x[k + 2] * b + x[k + 4] * c + x[k + 6] * d) * rest, r = (x[k + 1] * a + x[k + 3] * b + x[k + 5] * c + x[k + 7] * d) * rest;
    for (const n of PARTS) { const y = this.parts[n]; if (!y) continue; const m = g[n] * (n === "vocals" ? g.xv : n === "drums" ? g.xd : g.xlo2) - rest; if (m > -1e-4 && m < 1e-4) continue; l += (y[k] * a + y[k + 2] * b + y[k + 4] * c + y[k + 6] * d) * m; r += (y[k + 1] * a + y[k + 3] * b + y[k + 5] * c + y[k + 7] * d) * m; }
    this.l = l / 32768; this.r = r / 32768;
  }
  reread(p) {
    const i = Math.floor(p), x = this.main, M = this.mask; if (i < 1 || i + 2 >= this.len || i < this.len - RING + 4096) { this.l = this.r = 0; return; }
    const t = p - i, t2 = t * t, t3 = t2 * t, a = -.5 * t3 + t2 - .5 * t, b = 1.5 * t3 - 2.5 * t2 + 1, c = -1.5 * t3 + 2 * t2 + .5 * t, d = .5 * t3 - .5 * t2, k = ((i - 1) & M) * 2, k1 = (i & M) * 2, k2 = ((i + 1) & M) * 2, k3 = ((i + 2) & M) * 2, g = this.g.rest * this.g.xr / 32768;
    this.l = (x[k] * a + x[k1] * b + x[k2] * c + x[k3] * d) * g; this.r = (x[k + 1] * a + x[k1 + 1] * b + x[k2 + 1] * c + x[k3 + 1] * d) * g;
  }
  // ── beats ──
  index(p) { const b = this.beats; let i = clamp(this.bi, 0, b.length - 2); while (i > 0 && b[i] > p) i--; while (i < b.length - 2 && b[i + 1] <= p) i++; this.bi = i; return i; }
  beat(p = this.cur.pos) { const b = this.beats; if (!b || b.length < 2) return 0; const i = this.index(p); return i + (p - b[i]) / (b[i + 1] - b[i]); }
  at(beat) { const b = this.beats; if (!b || b.length < 2) return 0; const i = clamp(Math.floor(beat), 0, b.length - 2); return b[i] + (beat - i) * (b[i + 1] - b[i]); }
  per(p = this.cur.pos) { const b = this.beats; if (!b || b.length < 2) return SONG / 2; const i = this.index(p), a = Math.max(0, i - 4), z = Math.min(b.length - 1, i + 4); return (b[z] - b[a]) / (z - a); }  // samples of the song in a beat, around here
  // ── moves ──
  /** A turn under a hand. A wheel only speaks in steps; `reach` carries it on between two of them. */
  hand(by, ms) { const t = currentTime, gap = clamp(ms ? (ms - this.hm) / 1000 : t - this.ht, .001, .08), v = by / gap; this.hv = gap > .05 || v * this.hv < 0 ? v * .5 : this.hv + (v - this.hv) * Math.min(.6, gap / .016); this.ht = t; this.hm = ms; this.hs = Math.abs(by); this.to += by; }
  reach() { const t = currentTime - this.ht; if (!this.touch || t > .06) { this.lean *= .7; if (!this.touch) this.lean = 0; return; } this.lean = clamp(this.hv * t, -this.hs, this.hs) * (t > .03 ? (.06 - t) / .03 : 1); }
  jump(pos, soft = true) { if (soft && this.main && (this.playing || this.touch)) { this.old.copy(this.cur); this.oldStep = this.step || 0; this.oldWhole = this.whole; this.fade = FADE; } this.cur.jump(clamp(pos, this.ring ? Math.max(0, this.len - RING + SONG * 4) : 0, Math.max(0, this.len - 1))); this.over = false; }
  /** To a place, and still on the beat: only the whole beats change. */
  leap(pos) { if (!(this.quant && this.playing && this.beats)) return this.jump(pos); const now = this.beat(), f = now - Math.floor(now), t = Math.round(this.beat(pos)), near = Math.abs(this.at(t) - pos) < this.per(pos) * .3; this.bi = 0; const to = near ? this.at(t) : pos, per = this.per(to); this.jump(to + (f > .5 ? f - 1 : f) * per); }
  /** Beats of the other deck in one of its own, once it follows: 1, or 2 or a half for half time. */
  gear(other) { const m = this.per() / (other.per() / (other.ring && other.near ? 1 : other.speed || 1)); let r = m; if (this.rate) r *= this.rate; else { while (r > 1.42) r /= 2; while (r < .71) r *= 2; } this.ratio = r; return Math.pow(2, Math.round(Math.log2(m / r))); }
  /** How far it is from the other deck's beat, in beats of its own. */
  apart(other, g) { const by = Math.max(1, g), e = other.beat() / g - this.beat(); return e - Math.round(e * by) / by; }
  /** A hand moved it off the beat: the tempo stays with the other deck, the place is the hand's. */
  loose(other) { this.beatOn = false; if (other) other.beatOn = false; }
  line(other) {                           // onto the other deck's beat, by at most half of one
    this.snap = false; if (!(this.sync && this.beatOn && other && other.playing && other.beats && this.beats)) return; const g = this.gear(other), by = Math.max(1, g); let e = this.apart(other, g); if (this.cur.pos + e * this.per() < 0) e += 1 / by; if (this.playing) this.v = this.ratio; this.jump(Math.max(0, this.cur.pos + e * this.per()));
  }
}

class Tables extends AudioWorkletProcessor {
  constructor() {
    super(); this.d = [new Deck(0), new Deck(1)]; this.x = 0; this.mode = "smooth"; this.master = 1; this.mg = 1; this.phones = { mix: 0, level: .8, master: false, split: false }; this.lead = 0; this.beatSync = true; this.tick = 0; this.shots = []; this.shotGain = .8;
    this.lim = { i: 0, l: new Float32Array(128), r: new Float32Array(128), env: 0, g: 1 }; this.tape = null; this.vu = [0, 0]; this.cross();
    this.port.onmessage = (e) => { try { this.told(e.data); } catch (err) { this.port.postMessage({ bug: String(err && err.stack || err) }); } };
  }
  /** What the crossfader does to each deck, by the way it is set to work. */
  cross() {
    const t = (this.x + 1) / 2; for (const d of this.d) {
      const u = d.n ? 1 - t : t, w = d.want, open = clamp((1 - u) * 2, 0, 1), up = (a, b) => { const v = clamp((u - a) / (b - a), 0, 1); return 1 - v * v * (3 - 2 * v); }, has = !!d.parts.vocals || !!d.parts.drums; w.xlo = w.xv = w.xd = w.xr = w.xlo2 = 1;
      if (this.mode === "cut") w.x = u > .96 ? 0 : 1;
      else if (this.mode === "bass") { w.x = Math.sin(open * Math.PI / 2); w.xlo = up(.44, .56); }
      else if (this.mode === "stems") { if (has) { w.x = u > .985 ? 0 : 1; w.xv = up(.12, .4); w.xr = up(.3, .85); w.xd = up(.46, .56); w.xlo2 = up(.44, .54); if (!d.parts.bass) w.xlo2 = 1; } else { w.x = Math.sin(open * Math.PI / 2); w.xlo = up(.44, .54); } }
      else w.x = Math.pow(Math.cos(u * Math.PI / 2), .7) * (u > .995 ? 0 : 1);
    }
  }
  told(m) {
    const d = this.d[m.d], o = this.d[1 - m.d];
    switch (m.k) {
      case "load": d.load(m); this.cross(); break;
      case "now": if (d.ring) { d.loop = d.away = null; d.playing = true; d.holding = false; d.motor = 1; d.toNow(); } break;
      case "pour": if (m.id === d.id && d.main) d.main.set(m.at + m.x.length > d.main.length ? m.x.subarray(0, Math.max(0, d.main.length - m.at)) : m.x, Math.min(m.at, d.main.length)); break;
      case "eject": d.load({ main: null, parts: {}, beats: null, id: "" }); break;
      case "parts": if (m.id === d.id) { d.parts = m.parts; this.cross(); } break;
      case "beats": d.beats = m.beats; d.bi = 0; break;
      case "play": if (!d.main) break; if (m.on === undefined ? !d.playing || d.holding : m.on) { if (!d.playing || d.motor < .5) { if (this.beatSync) d.beatOn = true; if (this.lead !== d.n) d.line(o); else o.snap = o.playing; if (d.ring) d.toNow(); d.cur.fresh = true; } d.playing = true; d.motor = 1; d.v = 1; d.over = false; } else d.playing = false; d.holding = false; break;
      case "cue": this.cue(d, m.down); break;
      case "setcue": d.cue = m.at; break;
      case "seek": if (d.ring) d.near = m.at >= d.now(); d.jump(m.at); if (d.playing) d.snap = o.snap = true; d.loop = null; break;
      // like the button on a player: the tempo and the beat jump to the other deck's at once
      case "sync": d.sync = m.on; if (m.rate !== undefined) d.rate = m.rate; if (m.on) { d.judge = false; d.beatOn = this.beatSync; if (this.lead !== d.n && d.beats && o.beats) { d.gear(o); d.snap = true; } } else if (d.follows) { d.pitch = d.ratio; d.follows = false; } break;
      case "syncs": this.beatSync = m.beat; for (const x of this.d) { x.beatOn = m.beat; x.snap = m.beat; } break;
      case "leap": { if (d.slip && d.away === null) d.away = d.cur.pos; const was = d.playing; if (d.ring) d.near = false; d.leap(m.at); if (d.loop && (m.at < d.loop.a || m.at >= d.loop.b)) d.loop = null; if (m.play && !was) { d.playing = true; d.motor = 1; } if (d.playing) { if (this.lead !== d.n) d.snap = true; else o.snap = true; } break; }
      case "skip": { if (!d.beats) break; const to = d.at(clamp(d.beat() + m.beats, 0, d.beats.length - 1)); if (d.loop && d.loop.on) { const by = to - d.cur.pos; d.loop.a += by; d.loop.b += by; } if (d.ring) { if (to >= d.now()) { d.toNow(); break; } d.near = false; } d.jump(to); break; }
      case "loop": this.loop(d, m); break;
      case "slip": d.slip = m.on; if (!m.on) d.away = null; break;
      case "back": if (d.away !== null) { d.jump(d.away); d.away = null; d.loop = null; } break;
      case "touch": if (!d.main) break; if (m.on) { if (d.slip && d.away === null && d.playing) d.away = d.cur.pos; d.touch = true; d.to = d.cur.pos; d.hv = 0; d.ht = currentTime; d.hs = 0; d.v = d.playing && d.motor > 0 ? d.speed : 0; } else if (d.touch) { d.touch = false; d.hv = 0; if (d.ring && d.near) o.snap = true; else (this.lead === d.n ? o : d).judge = true; if (d.away !== null && d.slip) { d.jump(d.away); d.away = null; d.v = d.playing ? 1 : 0; } if (d.ring && d.near && d.playing && !(d.loop && d.loop.on)) d.toNow(); } break;
      case "turn": if (d.touch) d.hand(m.by, m.t); else if (d.playing) { if (d.ring && d.near) break; d.push = clamp(d.push + m.by * .000012 * (this.nudge || 1), -.12, .12); d.loose(this.lead === d.n ? o : null); } else if (d.main) { d.cur.pos = clamp(d.cur.pos + m.by * .25, 0, d.len - 1); d.free = 900; d.v = clamp(m.by / 600, -2, 2); } break;
      case "jog": this.nudge = m.nudge; break;
      case "bend": if (d.ring && d.near && m.by) break; d.bend = m.by; if (m.by) d.loose(this.lead === d.n ? o : null); break;
      case "set": for (const k in m.v) { if (k in d.want || k === "auto") d.want[k] = m.v[k]; else d[k] = m.v[k]; } break;
      case "fx": d.fx.set(m.v); break;
      case "x": this.x = m.v; this.cross(); break;
      case "mode": this.mode = m.v; this.cross(); break;
      case "lead": { const x = this.d[m.v]; if (x.follows) { x.pitch = x.ratio; x.follows = false; } this.lead = m.v; const y = this.d[1 - m.v]; if (y.sync) { y.beatOn = this.beatSync; y.snap = true; } break; }
      case "master": this.master = m.v; break;
      case "phones": Object.assign(this.phones, m.v); break;
      case "shot": this.shots.push({ x: m.x, i: 0, g: m.g || 1, every: m.stop }); if (this.shots.length > 12) this.shots.shift(); break;
      case "hush": this.shots = []; break;
      case "tape": this.tape = m.on ? { b: new Int16Array(32768), i: 0 } : null; break;
    }
  }
  cue(d, down) {
    if (!d.main) return; const snap = (p) => { if (!d.quant || !d.beats) return p; const t = d.at(Math.round(d.beat(p))); return Math.abs(t - p) < d.per(p) * .5 ? Math.max(0, t) : p; };
    if (down) { if (d.playing && !d.holding) { d.jump(d.cue); d.playing = false; d.motor = 0; } else if (!d.playing) { if (Math.abs(d.cur.pos - d.cue) > 60) { d.cue = snap(d.cur.pos); d.cur.jump(d.cue); } else { d.near = false; d.playing = d.holding = true; d.motor = 1; d.v = 1; if (this.lead !== d.n) d.line(this.d[1 - d.n]); } } }
    else if (d.holding) { d.holding = false; d.jump(d.cue); d.playing = false; d.motor = 0; }
  }
  loop(d, m) {
    if (!d.main) return; if (m.off) { if (d.loop) d.loop.on = false; if (d.away !== null) { d.jump(d.away); d.away = null; } if (d.ring && d.near) d.toNow(); return; }
    if (d.mic) this.count(d);
    if (m.again) { if (d.loop) { d.loop.on = !d.loop.on; if (d.loop.on && (d.cur.pos < d.loop.a || d.cur.pos > d.loop.b)) d.jump(d.loop.a); } return; }
    if (m.a !== undefined) { d.loop = { a: m.a, b: m.b, on: m.b > m.a + 200, beats: m.beats || 0 }; if (d.loop.on && (d.cur.pos > d.loop.b || d.cur.pos < d.loop.a) && m.go) d.leap(d.loop.a); return; }
    if (m.scale && d.loop && d.beats) { const n = (d.beat(d.loop.b) - d.beat(d.loop.a)) * m.scale; if (n < 1 / 33 || n > 128) return; d.bi = 0; d.loop.b = d.at(d.beat(d.loop.a) + n); d.loop.beats = n; if (d.cur.pos >= d.loop.b) { const w = d.loop.b - d.loop.a; d.jump(d.loop.a + (d.cur.pos - d.loop.a) % w); } return; }
    if (!d.beats) return; const n = m.beats, unit = Math.min(1, n), now = d.beat(), a = d.quant ? Math.floor(now / unit + (n >= 1 ? .35 : 0)) * unit : now; if (m.roll && d.away === null) d.away = d.cur.pos;
    d.loop = { a: d.at(a), b: d.at(a + n), on: true, beats: n };
  }
  /** A voice has no beat of its own: it takes the other deck's, so a loop of it fits. */
  count(d) { const o = this.d[1 - d.n]; if (!o.main || !o.beats || o.mic) return; const per = (o.beatLen || SONG / 2 / Q) * Q, from = d.cur.pos - ((o.beat() % 4 + 4) % 4 + 160) * per, b = new Float64Array(400); for (let i = 0; i < 400; i++) b[i] = from + i * per; d.beats = b; d.bi = 160; }
  /** How fast a deck moves now, in samples of the song for one that is heard. */
  pace(d, o) {
    let s = d.pitch; d.locked = d.follows = false; d.off = 0; if (d.ring) return d.steer(128);
    if (d.sync && o.beats && d.beats && o.main && !o.mic && (o.playing || this.lead === o.n) && this.lead !== d.n) {
      const scale = d.gear(o), tight = d.beatOn && !(d.loop && d.loop.on && d.loop.beats < 1) && !(o.loop && o.loop.on && o.loop.beats < 1); s = d.ratio; d.follows = true;
      if (o.playing && d.playing && !d.touch && !o.touch && d.motor >= 1) {
        let e = d.off = d.apart(o, scale); if (d.judge) { if (Math.abs(d.v - s) > .02 || Math.abs(o.v - o.speed) > .02) return s; d.judge = false; if (Math.abs(e) > .03) d.beatOn = false; return s; }
        if (tight && (d.snap || Math.abs(e) > .12)) { d.line(o); e = d.off = d.apart(o, scale); } d.snap = false;
        if (tight) { d.locked = Math.abs(e) < .02; s *= 1 + clamp(e * .5, -.012, .012); }   // a grid that breathes is followed too gently to hear
      }
    }
    return s;
  }
  process(ins, outs) {
    const [out, ear] = outs, L = out[0], R = out[1] || out[0], EL = ear && ear[0], ER = ear && (ear[1] || ear[0]), n = L.length, [A, B] = this.d, P = this.phones, lim = this.lim;
    for (const d of this.d) if (d.mic && ins[d.n] && ins[d.n][0]) d.speak(ins[d.n], ins[d.n][0].length);
    for (const d of this.d) {
      d.speed = this.pace(d, this.d[1 - d.n]); d.reach(); d.push *= Math.pow(.965, n / 128); const g = d.g, w = d.want; if (g.xlo2 === undefined) g.xlo2 = 1;
      if (w.auto === undefined) w.auto = g.auto = 1; d.tone = Math.pow(2, d.semis / 12);
    }
    for (let i = 0; i < n; i++) {
      let ml = 0, mr = 0, cl = 0, cr = 0;
      for (let q = 0; q < 2; q++) {
        const d = this.d[q], g = d.g, w = d.want, c = .0045; let l = 0, r = 0;
        g.drums += (w.drums - g.drums) * c; g.bass += (w.bass - g.bass) * c; g.vocals += (w.vocals - g.vocals) * c; g.rest += (w.rest - g.rest) * c; g.xv += (w.xv - g.xv) * c; g.xd += (w.xd - g.xd) * c; g.xr += (w.xr - g.xr) * c; g.xlo2 += (w.xlo2 - g.xlo2) * c;
        if (d.main) {
          let step, whole = false; const go = (d.speed + d.bend + d.push) * Q;
          if (d.touch) { const v = clamp((d.to + d.lean - d.cur.pos) / (.006 * sampleRate), -14, 14); d.v += (v / Q - d.v) * .016; step = d.v * Q; whole = true; }
          else if (d.playing) { if (d.motor < 1) d.motor = 1; const t = d.speed; if (Math.abs(d.v - t) > .015) { d.v += (t - d.v) * .0011; step = d.v * Q; whole = true; } else { d.v = t; step = go; whole = !(d.lock || d.semis) || Math.abs(step / Q - 1) < (d.ring && d.near ? .012 : 2e-5) && !d.semis; } }
          else if (d.motor > 0) { d.motor -= 1 / (Math.max(.004, d.brake) * sampleRate); if (d.motor < 0) d.motor = 0; step = d.speed * d.motor * Q; d.v = 0; whole = true; }
          else if (d.free > 0) { d.free--; d.v *= .996; step = d.v * Q; whole = true; } else { step = 0; whole = true; d.v = 0; }
          if (d.fill && d.near && !d.touch && d.playing) step = 0; d.step = step; d.whole = whole;
          const moving = step > 1e-4 || step < -1e-4; d.live = (d.live || 0) + ((moving ? 1 : 0) - (d.live || 0)) * .01;
          if (d.live > 1e-4) { d.cur.next(step, d.lock ? d.tone * Q : d.tone * step, whole); l = d.l; r = d.r; } else d.cur.pos += step;
          if (d.fade > 0) { const f = d.fade / FADE; d.old.next(d.oldStep, d.lock ? d.tone * Q : d.tone * d.oldStep, d.oldWhole); l += (d.l - l) * f; r += (d.r - r) * f; d.fade--; }
          l *= d.live; r *= d.live; if (d.away !== null && d.playing) d.away += d.speed * Q;
          const p = d.cur.pos, o = d.loop; if (o && o.on && p >= o.b && step > 0 && !d.touch) { d.jump(o.a + (p - o.b) % (o.b - o.a)); }
          else if (d.ring) { if (p >= d.len - 2) d.cur.pos = Math.max(0, d.len - 2); else if (p < d.len - RING + SONG * 2) d.cur.pos = d.len - RING + SONG * 3; } else if (p >= d.len - 2) { d.cur.pos = d.len - 2; if (d.playing) { d.playing = d.holding = false; d.motor = 0; d.over = true; } } else if (p < 0) d.cur.pos = 0;
        }
        g.lo += (w.lo * w.xlo - g.lo) * c; g.mid += (w.mid - g.mid) * c; g.hi += (w.hi - g.hi) * c; g.gain += (w.gain * (w.auto || 1) - g.gain) * c; g.fader += (w.fader * w.x - g.fader) * c; g.cue += (w.cue - g.cue) * c;
        const a = d.eq.run(l * g.gain, 0), lo = a[0] * g.lo, mi = a[1] * g.mid, hi = a[2] * g.hi; l = lo + mi + hi; const b = d.eq.run(r * g.gain, 1); r = b[0] * g.lo + b[1] * g.mid + b[2] * g.hi;
        const pk = d.peak; if (lo > pk[0]) pk[0] = lo; if (mi > pk[1]) pk[1] = mi; if (hi > pk[2]) pk[2] = hi; const f = d.sweep.run(l, r, w.filter); l = f[0]; r = f[1]; if (l > pk[3]) pk[3] = l; else if (-l > pk[3]) pk[3] = -l;
        cl += l * g.cue; cr += r * g.cue; const fx = d.fx; if (fx.on || fx.wet > 1e-4 || fx.kind === "echo" || fx.kind === "space") { const e = fx.run(l * g.fader, r * g.fader, d.beatLen || SONG / 2, d.beatNow || 0); ml += e[0]; mr += e[1]; } else { ml += l * g.fader; mr += r * g.fader; }
      }
      for (let s = this.shots.length - 1; s >= 0; s--) { const v = this.shots[s], k = v.i++; if (k * 2 + 1 >= v.x.length) { this.shots.splice(s, 1); continue; } const e = v.g * this.shotGain; ml += v.x[k * 2] * e; mr += v.x[k * 2 + 1] * e; }
      this.mg += (this.master - this.mg) * .003; ml *= this.mg; mr *= this.mg;
      // the limiter hears it 2.5 ms before you do, so nothing clips and nothing pumps
      const k = lim.i, dl = lim.l[k], dr = lim.r[k]; lim.l[k] = ml; lim.r[k] = mr; lim.i = (k + 1) & 127; const pk = Math.max(ml < 0 ? -ml : ml, mr < 0 ? -mr : mr); if (pk > lim.env) { lim.env = pk; lim.keep = 128; } else if (lim.keep > 0) lim.keep--; else lim.env += (pk - lim.env) * .00016;
      const need = lim.env > .965 ? .965 / lim.env : 1; lim.g += (need - lim.g) * (need < lim.g ? .055 : .0004); ml = clamp(dl * lim.g, -.99, .99); mr = clamp(dr * lim.g, -.99, .99);
      const v = this.vu; if (ml > v[0]) v[0] = ml; else if (-ml > v[0]) v[0] = -ml; if (mr > v[1]) v[1] = mr; else if (-mr > v[1]) v[1] = -mr;
      if (this.tape) { const t = this.tape; t.b[t.i++] = ml * 32767; t.b[t.i++] = mr * 32767; if (t.i >= t.b.length) { this.port.postMessage({ tape: t.b }, [t.b.buffer]); t.b = new Int16Array(32768); t.i = 0; } }
      const mm = P.master ? 1 : P.mix, h = P.level; cl = clamp((cl * (P.master ? .7 : 1 - P.mix) + ml * mm) * h, -.99, .99); cr = clamp((cr * (P.master ? .7 : 1 - P.mix) + mr * mm) * h, -.99, .99);
      if (P.split) { L[i] = (ml + mr) * .5; if (R !== L) R[i] = (cl + cr) * .5; } else { L[i] = ml; if (R !== L) R[i] = mr; } if (EL) { EL[i] = cl; if (ER !== EL) ER[i] = cr; }
    }
    for (const d of this.d) if (d.main && d.beats) { d.beatNow = d.beat(); d.beatLen = d.per() / (d.speed || 1) / Q; }
    if (++this.tick >= (A.touch || B.touch ? 2 : Math.max(1, Math.round(sampleRate / 128 / 90)))) { this.tick = 0; this.tell(); }
    return true;
  }
  tell() {
    const row = (d) => ({ id: d.id, pos: d.cur.pos, on: d.playing, hold: d.holding, speed: d.follows ? d.ratio : d.ring && d.near ? 1 : d.pitch, v: d.touch || !d.playing || !d.whole ? d.step || 0 : d.step || 0, beat: d.beatNow || 0, cue: d.cue, loop: d.loop && { ...d.loop }, away: d.away, touch: d.touch, locked: !!d.locked, tied: !!d.follows, beatOn: d.beatOn, off: d.off || 0, peak: d.peak, over: d.over, fx: d.fx.wet, live: d.ring ? { near: d.near, lag: d.lag || 0, came: d.len, dry: currentTime - d.heard } : null });
    this.port.postMessage({ t: currentTime, d: [row(this.d[0]), row(this.d[1])], vu: this.vu, lim: this.lim.g }); for (const d of this.d) { d.peak = [0, 0, 0, 0]; const p = d.ring && d.pic; if (p && p.n) { this.port.postMessage({ pic: p.x.slice(0, p.n * 3), n: d.n, at: p.at, id: d.id }); p.at += Math.min(p.n, 2000); p.n = 0; } } this.vu = [0, 0];
  }
}
registerProcessor("fruity-decks", Tables);
