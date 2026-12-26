/* The fruit band. Every track is somebody: they hop on the beat, squash when they land, sing with
   their own sound, look at your finger, and fall asleep when they are muted. Nothing here is a
   picture or a video: it is drawn as it happens, so it is always on the music. */
"use strict";
const calm = matchMedia("(prefers-reduced-motion: reduce)");
const TAU = Math.PI * 2, lerp = (a, b, t) => a + (b - a) * t, clamp = (v, a = 0, b = 1) => v < a ? a : v > b ? b : v;
const hex = (c) => [1, 3, 5].map(i => parseInt(c.slice(i, i + 2), 16));
const shade = (c, by) => { const [r, g, b] = hex(c), t = by < 0 ? 0 : 255, k = Math.abs(by); return `rgb(${lerp(r, t, k) | 0},${lerp(g, t, k) | 0},${lerp(b, t, k) | 0})`; };
const glass = (c, a) => { const [r, g, b] = hex(c); return `rgba(${r},${g},${b},${a})`; };

/** Who plays what: a fruit and a colour for every part. */
const FRUIT = {
  orange: { color: "#ff8a3d", r: () => 1, leaf: 1, pores: 1 },
  pear: { color: "#a6f04f", r: (a) => 1 + .17 * Math.sin(a) - .2 * Math.max(0, -Math.sin(a)) ** 1.6 + .05 * Math.cos(2 * a), leaf: 1, face: .16, tall: 1.12 },
  grapes: { color: "#a98bff", r: () => .98, leaf: 1, balls: 1 },
  strawberry: { color: "#ff5f8f", r: (a) => { const s = Math.sin(a); return 1.02 + (s > 0 ? .16 * s ** 3 - .1 * Math.sin(2 * a) ** 2 : -.1 * s * s); }, crown: 1, seeds: 1, face: -.06, tall: 1.06 },
  melon: { color: "#4ff0b8", r: () => 1, wide: 1.2, tall: .9, stripes: 1, leaf: 1 },
  lemon: { color: "#ffd84a", r: (a) => 1 + .2 * Math.abs(Math.cos(a)) ** 9 - .04, wide: 1.04, tall: .9, leaf: 1, pores: 1 },
  blueberry: { color: "#4fb8ff", r: () => 1, star: 1 },
  cherry: { color: "#ff4a5a", r: (a) => 1 - .13 * Math.max(0, -Math.sin(a)) ** 12, stem: 1 },
  peach: { color: "#ffb08a", r: (a) => 1 - .1 * Math.max(0, -Math.sin(a)) ** 14, leaf: 1, crease: 1 },
  plum: { color: "#d36bff", r: (a) => 1 + .03 * Math.cos(2 * a), leaf: 1, crease: 1 },
  kiwi: { color: "#c9e265", r: () => 1, wide: 1.1, tall: .92, seeds: 1 },
  coconut: { color: "#d8a878", r: () => 1, hair: 1 },
};
const PARTS = {
  drums: { fruit: "orange", name: "Drums", beat: 1, hop: 1 }, bass: { fruit: "pear", name: "Bass", beat: 2, hop: .75 },
  chords: { fruit: "grapes", name: "Chords", beat: 2, hop: .7 }, pad: { fruit: "melon", name: "Pad", beat: 4, hop: .35 },
  lead: { fruit: "strawberry", name: "Melody", beat: 1, hop: .9 }, arp: { fruit: "lemon", name: "Sparkle", beat: 1, hop: 1.1 },
  counter: { fruit: "blueberry", name: "Second voice", beat: 2, hop: .8 },
};
const SPARE = ["cherry", "peach", "plum", "kiwi", "coconut"];

class Player {
  constructor(track) {
    this.t = track; this.x = 0; this.y = 0; this.home = { x: 0, y: 0, s: 1 };
    this.up = 0; this.vup = 0; this.air = false;             // height above the floor
    this.sq = 0; this.vsq = 0; this.lean = 0; this.vlean = 0; this.leaf = 0; this.vleaf = 0;
    this.size = 0; this.vsize = 0; this.open = 0; this.lid = 0; this.blink = 2 + Math.random() * 3; this.glow = 0;
    this.eye = { x: 0, y: 0 }; this.wide = 0; this.arm = 0; this.varm = 0; this.swing = 1; this.spin = 0; this.vspin = 0; this.dizzy = 0;
    this.seen = -1; this.joy = 0; this.note = 0; this.held = false; this.balls = new Float32Array(10); this.zz = 0; this.bubble = null; this.nod = 0;
  }
  get fruit() { return FRUIT[this.t.fruit] || FRUIT.orange; }
  get color() { return this.fruit.color; }
  /** Fall in from above the stage. */
  drop(delay = 0, from = 700) { this.up = from + delay * 900; this.vup = 0; this.air = true; this.wide = 1; this.size = .9; this.late = delay; }
  hit(vel, key) {
    this.vsq += (this.t.role === "drums" && key % 12 === 0 ? 8 : 4.5) * vel; this.glow = Math.min(1.3, this.glow + .5 * vel); this.note = key;
    this.varm += this.swing * 16 * vel; this.swing = -this.swing; this.balls[key % 10] = 1; this.joy = Math.min(1, this.joy + .12);
  }
  poke() { this.vsq += 7; this.wide = 1; this.blinkNow = .12; }
  whirl() { this.vspin = 26; this.dizzy = 1; this.vup = 420; this.air = true; this.vsq -= 5; }
}

const Stage = {
  cv: null, g: null, w: 0, h: 0, players: [], bits: [], rings: [], cam: { x: 0, y: 0, z: 1, vx: 0, vy: 0, vz: 0 }, aim: null, floor: 0, top: 70, bottom: 190,
  beat: 0, was: 0, playing: false, finger: null, last: 0, sky: 0, quakes: 0, plus: { x: 0, y: 0, r: 30, s: 0, pop: 0 }, low: false, slow: 0, busy: false, nth: 0,  // busy: a file is being made, which needs the processor more

  start(cv) {
    this.cv = cv; this.g = cv.getContext("2d");
    new ResizeObserver(() => this.fit()).observe(cv); this.fit();
    const tick = (now) => { requestAnimationFrame(tick); if (document.hidden || (this.busy && ++this.nth % 4)) return; this.frame(now); };
    requestAnimationFrame(tick);
  },
  fit() {
    const r = this.cv.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, this.low ? 1.25 : 2);
    this.w = r.width; this.h = r.height; this.d = d; this.cv.width = r.width * d; this.cv.height = r.height * d; this.place();
  },
  /** Where everybody stands: two rows, the back one smaller, as on a real stage. */
  place(now = false) {
    const n = this.players.length, side = this.side && !this.aim, w = side ? this.side : this.w, low = this.w > this.h && this.h < 620, bottom = this.h - (side ? 24 : low ? this.bottom - 84 : this.bottom), tall = bottom - this.top, wide = w > this.h;
    const front = n <= 3 ? n : wide ? Math.ceil(n * .55) : Math.min(4, Math.ceil(n / 2)), back = n - front;
    const base = Math.min(wide ? tall * .27 : 74, w / (Math.max(front, 2) * 2.4), tall * .2);
    const near = this.strip && !this.aim, gap = near ? base * 2.05 / tall : 0;  // closer together when there is little room
    const order = [...this.players].sort((a, b) => (RANK[a.t.role] ?? 9) - (RANK[b.t.role] ?? 9));
    const rows = back > 5 ? [[front, .9, 1], [Math.ceil(back / 2), .55, .8], [Math.floor(back / 2), .28, .66]] : [[front, back ? .82 : .7, 1], [back, .42, .82]];
    if (near) rows.forEach((r, i) => { r[1] = rows[0][1] - gap * i; });
    let at = 0;
    for (const [many, y, s] of rows) {
      const row = order.slice(at, at += many), mid = [];
      row.forEach((p, i) => i % 2 ? mid.push(p) : mid.unshift(p));  // the first one stands in the middle
      mid.forEach((p, i) => { p.home = { x: w * (i + .5) / many * (many < 3 ? .7 : .92) + w * (many < 3 ? .15 : .04), y: this.top + tall * y + (i % 2 ? 10 : 0) * (many > 2), s: base * s }; if (now || !p.x) p.x = p.home.x, p.y = p.home.y; });
    }
    this.floor = this.top + tall * .72; this.plus.x = n ? this.w - 38 : this.w / 2; this.plus.y = n ? bottom + 12 : this.top + tall * .6;
  },
  player(track) { return this.players.find(p => p.t === track || p.t.slot === track?.slot); },
  /** The band is these tracks now. New ones fall in, and who has left is gone. */
  bring(tracks, show = false) {
    const old = this.players;
    this.players = tracks.map((t, i) => { const was = !show && old.find(p => p.t.slot === t.slot); if (was) { was.t = t; return was; } const p = new Player(t); if (calm.matches) p.size = 1; else p.drop(show ? i * .22 : 0, this.h || 700); return p; });
    this.place(show); if (this.aim && !this.players.includes(this.aim)) this.aim = null;
  },
  at(x, y) {
    const c = this.cam, wx = (x - this.w / 2) / c.z + this.w / 2 + c.x, wy = (y - this.h / 2) / c.z + this.h / 2 + c.y;
    let best = null, near = 1.25;
    for (const p of this.players) { const s = p.home.s * p.size, d = Math.hypot(wx - p.x, (wy - (p.y - p.up - s * .95)) * .85) / s; if (d < near) near = d, best = p; }
    return best;
  },
  splash(x, y, color, many, speed = 260) {
    if (calm.matches || this.low) many >>= 1;
    for (let i = 0; i < many && this.bits.length < 120; i++) { const a = -Math.PI * (.1 + .8 * Math.random()), v = speed * (.4 + Math.random()); this.bits.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v, r: 1.5 + Math.random() * 3.5, life: 1, color }); }
  },

  frame(now) {
    const raw = (now - this.last) / 1000, dt = Math.min(.15, raw || .016), many = Math.max(1, Math.ceil(dt / .018)), bit = dt / many; this.last = now;
    if (raw > .028 && raw < .3) { if (++this.slow === 240 && !this.low) this.low = true, this.fit(); } else this.slow = Math.max(0, this.slow - .5);  // a phone that can't keep up gets fewer pixels
    if (typeof Live !== "undefined") Live.frame(now);
    if (this.hidden) return;
    const { g, w, h, d } = this, c = this.cam, a = this.aim;
    // the camera goes to whoever is being changed
    let to = { x: 0, y: 0, z: 1 };
    if (a) { const strip = this.side ? h * .8 : this.strip || 200, z = clamp(strip * .36 / a.home.s, .8, 1.9); to = { x: a.home.x - w / 2 + (this.side ? (w / 2 - this.side / 2) / z : 0), y: (a.home.y - a.home.s) - h / 2 + (h / 2 - this.top * .55 - strip * .56) / z, z }; }
    else if (this.strip && this.players.length) {  // a sheet is up: all of them in what is left of the stage
      const ys = this.players.map(p => p.home.y), s = Math.max(...this.players.map(p => p.home.s)), y0 = Math.min(...ys) - s * 2.7, y1 = Math.max(...ys) + s * .3, wide = this.side, room = (wide ? h : this.strip) - 14, z = Math.min(this.players.length < 5 ? .8 : 1.1, room / (y1 - y0), 9);
      to = { x: wide ? (wide - w) / 2 + (w / 2 - wide / 2) / z : 0, y: (y0 + y1) / 2 - h / 2 + (h / 2 - 8 - room / 2) / z, z };
    }
    for (let i = 0; i < many; i++) for (const k of ["x", "y", "z"]) { const v = "v" + k; c[v] += ((to[k] - c[k]) * 150 - c[v] * 21) * bit; c[k] += c[v] * bit; }
    g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h);
    const beats = Math.floor(this.beat) !== Math.floor(this.was) && this.playing; if (beats) this.quakes = 1;
    this.quakes *= Math.exp(-dt * 7); this.sky += dt;
    g.save(); g.translate(w / 2, h / 2); g.scale(c.z, c.z); g.translate(-w / 2 - c.x, -h / 2 - c.y);
    this.ground(g, dt);
    const all = [...this.players].sort((p, q) => p.y - q.y);
    for (const p of all) for (let i = 0; i < many; i++) this.step(p, bit, beats && !i);
    if (!this.low) for (const p of all) this.beam(g, p);
    for (const p of all) this.draw(g, p, now / 1000);
    this.drops(g, dt);
    if (!a && !this.strip) this.spot(g, dt);
    g.restore(); this.was = this.beat;
  },
  ground(g, dt) {
    const { w } = this, y = this.floor;
    let gr = g.createRadialGradient(w / 2, y, 10, w / 2, y, w * .75); gr.addColorStop(0, `rgba(255,166,96,${.085 + this.quakes * .07})`); gr.addColorStop(.55, "rgba(255,138,61,.028)"); gr.addColorStop(1, "rgba(255,138,61,0)");
    g.save(); g.translate(0, y * .62); g.scale(1, .38); g.fillStyle = gr; g.fillRect(-w, y - w, w * 3, w * 2); g.restore();
    for (const r of this.rings) { r.t += dt * 1.6; g.globalAlpha = Math.max(0, 1 - r.t) * .5; g.strokeStyle = r.color; g.lineWidth = 3 * (1 - r.t) + .5; g.beginPath(); g.ellipse(r.x, r.y, r.s * (1 + r.t * 2.4), r.s * (1 + r.t * 2.4) * .26, 0, 0, TAU); g.stroke(); }
    this.rings = this.rings.filter(r => r.t < 1); g.globalAlpha = 1;
  },
  beam(g, p) {
    if (p.glow < .03 || p.t.mute) return;
    const s = p.home.s, x = p.x, top = -80, gr = g.createLinearGradient(0, top, 0, p.y); gr.addColorStop(0, glass(p.color, .16 * p.glow)); gr.addColorStop(1, glass(p.color, .015 * p.glow));
    g.globalCompositeOperation = "lighter"; g.fillStyle = gr; g.beginPath(); g.moveTo(x - s * .2, top); g.lineTo(x + s * .2, top); g.lineTo(x + s * 1.35, p.y); g.lineTo(x - s * 1.35, p.y); g.fill(); g.globalCompositeOperation = "source-over";
  },
  drops(g, dt) {
    for (const b of this.bits) { b.vy += 900 * dt; b.x += b.vx * dt; b.y += b.vy * dt; b.life -= dt * 1.5; g.globalAlpha = clamp(b.life); g.fillStyle = b.color; g.beginPath(); g.ellipse(b.x, b.y, b.r, b.r * (1 + Math.min(1.4, Math.abs(b.vy) / 300)), Math.atan2(b.vy, b.vx) - Math.PI / 2, 0, TAU); g.fill(); }
    this.bits = this.bits.filter(b => b.life > 0); g.globalAlpha = 1;
  },
  /** A seed in the ground: whoever you add grows out of it. */
  spot(g, dt) {
    const p = this.plus; p.pop += ((this.players.length < 12 && !this.empty ? 1 : 0) - p.pop) * Math.min(1, dt * 6); if (p.pop < .02) return;
    const r = 25 * p.pop * (1 + this.quakes * .06); g.save(); g.translate(p.x, p.y - r); g.fillStyle = "#1d1915"; g.beginPath(); g.arc(0, 0, r, 0, TAU); g.fill();
    g.strokeStyle = "#ff8a3d"; g.lineWidth = 3.4; g.lineCap = "round"; g.beginPath(); g.moveTo(-r * .36, 0); g.lineTo(r * .36, 0); g.moveTo(0, -r * .36); g.lineTo(0, r * .36); g.stroke(); if (!this.players.length) { g.fillStyle = "#b9b09f"; g.font = '600 16px "Sofia Sans", sans-serif'; g.textAlign = "center"; g.fillText("Bring somebody on stage", 0, 58); } g.restore();
  },

  step(p, dt, beats) {
    const part = PARTS[p.t.role] || PARTS.lead, off = p.t.mute || p.silent, level = off ? 0 : clamp(p.level * 3.2), G = 2500, s = p.home.s;
    if (p.late > 0) p.late -= dt;
    p.joy = Math.max(0, p.joy - dt * .35);
    // to its place, and its size is its volume
    const k = 1 - Math.exp(-dt * 7); if (!p.held) { p.x += (p.home.x + (p.t.pan || 0) * s * .5 - p.x) * k; p.y += (p.home.y - p.y) * k; }
    const want = (.66 + .52 * (p.t.vol ?? .6)) * (off ? .86 : 1); p.vsize += ((want - p.size) * 210 - p.vsize * 15) * dt; p.size += p.vsize * dt;
    // on the beat it jumps: down first, then up, and flat when it lands
    if (beats && !off && !p.air && !p.held && !calm.matches && Math.floor(this.beat) % part.beat === 0 && level > .02) {
      const long = Math.min(.62, 60 / (this.tempo || 120) * part.beat * .56); p.vup = G * long / 2 * part.hop * (.65 + .35 * Math.min(1, level + p.joy)); p.air = true; p.vsq -= 3.5;
    }
    if (p.air && !p.held) {
      p.vup -= G * dt; p.up += p.vup * dt;
      if (p.up <= 0) {
        const hard = Math.min(1.7, -p.vup / 900); p.up = 0; p.vsq += 6 + hard * 9; p.vleaf += 9 * hard; p.varm -= 10 * hard;
        if (hard > .62) { this.splash(p.x, p.y, p.color, 5 + hard * 7 | 0, 190 * hard); this.rings.push({ x: p.x, y: p.y, s: s * .7, t: 0, color: p.color }); if (hard > .95 && window.buzz) buzz(14); }
        if (hard > 1.2) p.vup = 300, p.wide = .6; else p.vup = 0, p.air = false;
      }
    }
    if (p.kicked) { p.kicked = false; if (!this.low) this.rings.push({ x: p.x, y: p.y, s: s * .8, t: 0, color: p.color }); }
    const stretch = p.held ? -.22 : p.air ? -Math.min(.3, Math.abs(p.vup) / 3000) : 0;
    p.vsq += ((stretch - p.sq) * 330 - p.vsq * 12.5) * dt; p.sq = clamp(p.sq + p.vsq * dt, -.5, .75);
    // a sway that takes a bar, and what is loose comes along late
    const sway = this.playing && !off ? Math.sin(this.beat * Math.PI / part.beat + (p.t.slot || 0)) * .075 : Math.sin(this.sky * 1.1 + (p.t.slot || 0) * 2) * .02;
    p.vlean += ((sway + (p.pull || 0) - p.lean) * 120 - p.vlean * 10) * dt; p.lean += p.vlean * dt;
    p.vleaf += ((-p.vlean * .16 + p.sq * .5 - p.leaf) * 170 - p.vleaf * 6.5) * dt; p.leaf = clamp(p.leaf + p.vleaf * dt, -1.3, 1.3);
    p.varm += (((p.air || p.held ? 1.15 : level * .5 + .06) - p.arm) * 130 - p.varm * 11) * dt; p.arm = clamp(p.arm + p.varm * dt, -.4, 1.5);
    p.vspin *= Math.exp(-dt * 2.2); p.spin += p.vspin * dt; if (Math.abs(p.vspin) < 3) p.vspin = 0, p.spin += (Math.round(p.spin / TAU) * TAU - p.spin) * Math.min(1, dt * 9);
    p.dizzy = Math.max(0, p.dizzy - dt * .7);
    // the face
    const sing = off || p.air && !level ? (p.wide > .3 ? .75 : 0) : level; p.open += (Math.max(sing, p.wide * .55) - p.open) * (sing > p.open ? .55 : .24);
    p.wide = p.held ? 1 : Math.max(0, p.wide - dt * 1.6); p.glow *= Math.exp(-dt * 5.5);
    p.blink -= dt; if (p.blink < -.13) p.blink = 1.6 + Math.random() * 3.6; const shut = off ? 1 : p.blink < 0 ? 1 : 0; p.lid += (shut - p.lid) * Math.min(1, dt * (off ? 5 : 26));
    let lx = Math.sin(this.sky * .7 + (p.t.slot || 0) * 1.7) * .35, ly = this.playing && !off ? -clamp((p.note - 60) / 30, -.6, .7) : Math.cos(this.sky * .5 + (p.t.slot || 0)) * .15;
    if (this.finger) { const f = this.finger, dx = f.x - p.x, dy = f.y - (p.y - s), far = Math.hypot(dx, dy) || 1; lx = dx / far; ly = dy / far; }
    p.eye.x += (lx - p.eye.x) * Math.min(1, dt * 9); p.eye.y += (ly - p.eye.y) * Math.min(1, dt * 9);
    for (let i = 0; i < 10; i++) p.balls[i] *= Math.exp(-dt * 8);
    p.zz = off ? (p.zz + dt * .45) % 1 : 0;
  },

  draw(g, p, t) {
    const F = p.fruit, off = p.t.mute || p.silent, s = p.home.s * p.size, col = p.color, sx = 1 + p.sq * .52, sy = 1 / sx, wd = (F.wide || 1) * s, tl = (F.tall || 1) * s;
    const flat = Math.max(.25, 1 - p.up / (s * 5));
    g.fillStyle = `rgba(0,0,0,${.75 * flat})`; g.beginPath(); g.ellipse(p.x, p.y + s * .05, wd * .95 * flat * sx, s * .2 * flat, 0, 0, TAU); g.fill();
    if (p.glow > .04 && !off) { const r = s * 2.1, gr = g.createRadialGradient(p.x, p.y - s - p.up, s * .4, p.x, p.y - s - p.up, r); gr.addColorStop(0, glass(col, .34 * p.glow)); gr.addColorStop(1, glass(col, 0)); g.globalCompositeOperation = "lighter"; g.fillStyle = gr; g.fillRect(p.x - r, p.y - s - p.up - r, r * 2, r * 2); g.globalCompositeOperation = "source-over"; }
    g.save(); g.translate(p.x, p.y - p.up); g.rotate(p.lean);
    if (off) g.globalAlpha = .55;
    // feet stay near the floor while the body is already on its way
    const foot = Math.min(s * .16, p.up * .3), dark = shade(col, -.45);
    g.fillStyle = dark; for (const e of [-1, 1]) { g.beginPath(); g.ellipse(e * s * .36 * sx, foot - s * .03, s * .21, s * .12, e * .12 + (p.air ? e * .5 : 0), 0, TAU); g.fill(); }
    g.translate(0, -tl * sy * .98 - s * .06);
    this.arm(g, p, -1, s, wd * sx, dark); this.arm(g, p, 1, s, wd * sx, dark);
    g.save(); g.rotate(p.spin); g.scale(sx, sy);
    this.hat(g, p, F, s, tl, true);
    F.balls ? this.cluster(g, p, s, col) : this.body(g, p, F, s, wd, tl, col);
    this.hat(g, p, F, s, tl, false);
    g.translate(0, (F.face || 0) * s); this.face(g, p, s, off, t);
    g.restore(); g.restore();
    if (off) { g.fillStyle = "#c3baaa"; g.textAlign = "center"; for (const d of [0, .5]) { const z = (p.zz + d) % 1; g.globalAlpha = Math.sin(z * Math.PI) * .8; g.font = `700 ${s * (.2 + z * .24)}px Anybody, sans-serif`; g.fillText("z", p.x + s * (.7 + z * .5 + Math.sin(z * 7) * .1), p.y - s * (1.5 + z * 1.1)); } g.globalAlpha = 1; }
  },
  body(g, p, F, s, wd, tl, col) {
    const path = new Path2D(), N = 44, wob = p.level * .05, tt = this.sky * 9;
    const at = (i) => { const a = i / N * TAU, r = F.r(a) * (1 + Math.sin(a * 5 + tt) * wob); return [Math.cos(a) * wd * r, Math.sin(a) * tl * r]; };
    let [ax, ay] = at(0), [bx, by] = at(1); path.moveTo((ax + bx) / 2, (ay + by) / 2);
    for (let i = 1; i <= N; i++) { const [cx, cy] = at(i), [nx, ny] = at((i + 1) % N); path.quadraticCurveTo(cx, cy, (cx + nx) / 2, (cy + ny) / 2); }
    let gr = g.createRadialGradient(-wd * .38, -tl * .46, s * .08, 0, 0, s * 1.32); gr.addColorStop(0, shade(col, .52)); gr.addColorStop(.34, shade(col, .08)); gr.addColorStop(.72, shade(col, -.2)); gr.addColorStop(1, shade(col, -.62));
    g.fillStyle = gr; g.fill(path); g.save(); g.clip(path);
    if (F.stripes) { g.strokeStyle = "rgba(0,60,40,.26)"; g.lineWidth = s * .11; for (let i = -2; i <= 2; i++) { g.beginPath(); g.ellipse(0, 0, Math.abs(i) * wd * .42 + 1, tl * 1.05, 0, i < 0 ? Math.PI / 2 : -Math.PI / 2, i < 0 ? Math.PI * 1.5 : Math.PI / 2); g.stroke(); } }
    if (F.pores || F.seeds) { g.fillStyle = F.seeds ? "rgba(255,244,190,.75)" : "rgba(120,45,0,.16)"; for (let i = 0; i < 26; i++) { const a = i * 2.39996, r = Math.sqrt(i / 26) * .95; if (F.seeds && r < .5) continue; g.beginPath(); g.ellipse(Math.cos(a) * r * wd, Math.sin(a) * r * tl, s * (F.seeds ? .028 : .022), s * (F.seeds ? .05 : .022), 0, 0, TAU); g.fill(); } }
    if (F.crease) { g.strokeStyle = "rgba(60,0,20,.22)"; g.lineWidth = s * .05; g.beginPath(); g.arc(wd * 1.15, -tl * .1, s * 1.05, Math.PI * .72, Math.PI * 1.25); g.stroke(); }
    if (F.hair) { g.strokeStyle = "rgba(50,25,5,.35)"; g.lineWidth = s * .025; for (let i = 0; i < 22; i++) { const a = i / 22 * TAU; g.beginPath(); g.moveTo(Math.cos(a) * s * .8, Math.sin(a) * s * .8); g.lineTo(Math.cos(a + .1) * s, Math.sin(a + .1) * s); g.stroke(); } }
    // light from behind, on the lower right
    gr = g.createRadialGradient(-wd * .25, -tl * .3, s * .9, -wd * .1, -tl * .12, s * 1.28); gr.addColorStop(0, "rgba(255,255,255,0)"); gr.addColorStop(1, glass(col, .55 + p.glow * .35)); g.globalCompositeOperation = "lighter"; g.fillStyle = gr; g.fillRect(-s * 2, -s * 2, s * 4, s * 4); g.globalCompositeOperation = "source-over"; g.restore();
    g.fillStyle = "rgba(255,255,255,.6)"; g.beginPath(); g.ellipse(-wd * .43, -tl * .56, s * .2, s * .1, -.62, 0, TAU); g.fill(); g.beginPath(); g.arc(-wd * .66, -tl * .3, s * .045, 0, TAU); g.fill();
  },
  cluster(g, p, s, col) {
    const rows = [[0, .62], [-.36, .3], [.36, .3], [-.68, -.12], [.68, -.12], [-.44, -.5], [.44, -.5], [0, -.66], [0, .02]];
    rows.forEach(([x, y], i) => {
      const j = p.balls[i] || 0, r = s * (i === 8 ? .66 : .42) * (1 + j * .24), X = x * s, Y = y * s - j * s * .12, gr = g.createRadialGradient(X - r * .35, Y - r * .4, r * .08, X, Y, r * 1.05);
      gr.addColorStop(0, shade(col, .5 + j * .3)); gr.addColorStop(.45, shade(col, j * .25)); gr.addColorStop(1, shade(col, -.58)); g.fillStyle = gr; g.beginPath(); g.arc(X, Y, r, 0, TAU); g.fill();
      if (i < 8) { g.fillStyle = "rgba(255,255,255,.5)"; g.beginPath(); g.ellipse(X - r * .36, Y - r * .46, r * .2, r * .11, -.6, 0, TAU); g.fill(); }
    });
  },
  hat(g, p, F, s, tl, behind) {
    const top = -tl * (F.balls ? 1 : F.r(-Math.PI / 2) * .97);
    if (behind) {
      if (F.leaf || F.stem || F.balls) { g.strokeStyle = "#6d4a24"; g.lineWidth = s * .09; g.lineCap = "round"; g.beginPath(); g.moveTo(0, top + s * .12); g.quadraticCurveTo(p.leaf * s * .1, top - s * .12, p.leaf * s * .3 + (F.stem ? s * .2 : 0), top - s * (F.stem ? .5 : .24)); g.stroke(); }
      return;
    }
    if (F.leaf) { g.save(); g.translate(p.leaf * s * .16, top - s * .1); g.rotate(-.5 + p.leaf * .9); const gr = g.createLinearGradient(0, 0, s * .6, 0); gr.addColorStop(0, "#3f8f2a"); gr.addColorStop(1, "#b6f36a"); g.fillStyle = gr; g.beginPath(); g.moveTo(0, 0); g.quadraticCurveTo(s * .22, -s * .3, s * .62, -s * .06); g.quadraticCurveTo(s * .3, s * .16, 0, 0); g.fill(); g.strokeStyle = "rgba(20,60,10,.5)"; g.lineWidth = s * .02; g.beginPath(); g.moveTo(s * .06, -s * .01); g.lineTo(s * .5, -s * .06); g.stroke(); g.restore(); }
    if (F.crown) { g.fillStyle = "#5cc93a"; for (let i = -2; i <= 2; i++) { g.save(); g.translate(i * s * .05, top + s * .1); g.rotate(i * .62 + p.leaf * (.25 + Math.abs(i) * .15)); g.beginPath(); g.moveTo(-s * .12, 0); g.quadraticCurveTo(0, -s * .52, s * .02, -s * .5 + Math.abs(i) * s * .05); g.quadraticCurveTo(s * .13, -s * .2, s * .12, 0); g.fill(); g.restore(); } }
    if (F.star) { g.fillStyle = shade(p.color, -.42); g.beginPath(); for (let i = 0; i < 10; i++) { const a = i / 10 * TAU - Math.PI / 2, r = s * (i % 2 ? .13 : .27); g.lineTo(Math.cos(a) * r + p.leaf * s * .05, top + s * .08 + Math.sin(a) * r * .42); } g.fill(); }
  },
  arm(g, p, e, s, wd, dark) {
    const lift = clamp(p.arm + (e * p.swing > 0 ? .16 : 0), -.4, 1.6), a = Math.PI / 2 - lift * 1.9, L = s * .62, x0 = e * wd * .86, y0 = s * .16, x1 = x0 + e * Math.cos(a - .5) * L * .75 + e * s * .1, y1 = y0 + Math.sin(a) * L * .55 + s * .08, x2 = x0 + e * (Math.abs(Math.cos(a)) * L + s * .16), y2 = y0 + Math.sin(a) * L;
    g.strokeStyle = dark; g.lineWidth = s * .1; g.lineCap = "round"; g.beginPath(); g.moveTo(x0, y0); g.quadraticCurveTo(x1, y1, x2, y2); g.stroke();
    if (p.t.role === "drums" && !p.t.mute) { g.strokeStyle = "#ffe6c7"; g.lineWidth = s * .055; g.beginPath(); g.moveTo(x2 + e * s * .06, y2 + s * .1); g.lineTo(x2 - e * s * .16, y2 - s * .52); g.stroke(); }
    if (p.t.role === "lead" && e > 0 && !p.t.mute) { g.strokeStyle = "#3a352d"; g.lineWidth = s * .1; g.beginPath(); g.moveTo(x2, y2); g.lineTo(x2 - s * .17, y2 - s * .3); g.stroke(); g.fillStyle = "#d8d2c6"; g.beginPath(); g.arc(x2 - s * .2, y2 - s * .36, s * .12, 0, TAU); g.fill(); }
    g.fillStyle = shade(p.color, -.12); g.beginPath(); g.arc(x2, y2, s * .115, 0, TAU); g.fill();
  },
  face(g, p, s, off, t) {
    const big = 1 + p.wide * .24, ew = s * .19 * big, eh = s * .235 * big, gap = s * .27, y = -s * .1, open = p.open;
    for (const e of [-1, 1]) {
      const x = e * gap;
      if (p.dizzy > .15) { g.strokeStyle = "#fff"; g.lineWidth = s * .045; g.beginPath(); for (let i = 0; i < 22; i++) { const a = i * .55 + t * 14, r = i / 22 * ew; g.lineTo(x + Math.cos(a) * r, y + Math.sin(a) * r); } g.stroke(); continue; }
      const lid = clamp(p.lid + (open > .75 ? .12 : 0));
      if (lid > .86) { g.strokeStyle = "rgba(30,10,0,.8)"; g.lineWidth = s * .05; g.lineCap = "round"; g.beginPath(); g.arc(x, y - eh * .3, ew * .85, Math.PI * .18, Math.PI * .82); g.stroke(); }
      else {
        g.save(); g.beginPath(); g.ellipse(x, y, ew, eh, 0, 0, TAU); g.clip(); g.fillStyle = "#fffdf8"; g.fillRect(x - ew, y - eh, ew * 2, eh * 2);
        const px = x + p.eye.x * ew * .42, py = y + p.eye.y * eh * .4, pr = ew * (.62 - p.wide * .16); g.fillStyle = "#1a0f08"; g.beginPath(); g.arc(px, py, pr, 0, TAU); g.fill(); g.fillStyle = "#fff"; g.beginPath(); g.arc(px - pr * .34, py - pr * .4, pr * .34, 0, TAU); g.arc(px + pr * .36, py + pr * .34, pr * .14, 0, TAU); g.fill();
        g.fillStyle = shade(p.color, -.18); g.fillRect(x - ew, y - eh, ew * 2, eh * 2 * lid); g.restore();
      }
      if (!off) { const b = -p.wide * .1 - open * .07; g.strokeStyle = shade(p.color, -.62); g.lineWidth = s * .055; g.lineCap = "round"; g.beginPath(); g.moveTo(x - ew * .8, y - eh * 1.32 + b * s + (e > 0 ? -.02 : .02) * s); g.quadraticCurveTo(x, y - eh * 1.62 + b * s, x + ew * .8, y - eh * 1.32 + b * s + (e > 0 ? .02 : -.02) * s); g.stroke(); }
    }
    if (!off) { g.fillStyle = "rgba(255,70,60,.2)"; for (const e of [-1, 1]) { g.beginPath(); g.ellipse(e * s * .52, s * .17, s * .12, s * .075, 0, 0, TAU); g.fill(); } }
    const my = s * .25, mw = s * (.2 + (1 - open) * .07 - p.wide * .06), mh = s * .36 * open;
    if (off) { g.fillStyle = "rgba(40,10,5,.75)"; g.beginPath(); g.ellipse(0, my, s * .06, s * (.045 + .025 * Math.sin(t * 2)), 0, 0, TAU); g.fill(); }
    else if (open < .07) { g.strokeStyle = "rgba(40,12,4,.88)"; g.lineWidth = s * .055; g.lineCap = "round"; g.beginPath(); g.moveTo(-mw, my - s * .03); g.quadraticCurveTo(0, my + s * .15, mw, my - s * .03); g.stroke(); }
    else { g.save(); g.beginPath(); g.moveTo(-mw, my - s * .04); g.quadraticCurveTo(0, my - s * .08 * (1 - p.wide), mw, my - s * .04); g.bezierCurveTo(mw * 1.02, my + mh * 1.25, -mw * 1.02, my + mh * 1.25, -mw, my - s * .04); g.closePath(); g.fillStyle = "#3a0a0c"; g.fill(); g.clip(); g.fillStyle = "#ff6f6f"; g.beginPath(); g.ellipse(0, my + mh * 1.02, mw * .72, mh * .5, 0, 0, TAU); g.fill(); g.fillStyle = "#fff"; g.fillRect(-mw * .62, my - s * .08, mw * 1.24, s * .06 + mh * .06); g.restore(); }
  },
};
const RANK = { drums: 0, lead: 1, bass: 2, counter: 3, chords: 4, pad: 5, arp: 6 };
/** One of them by itself on a small canvas: a list, a fader, a button. It dances: the way the same
    player does on the stage when it is there (`as`), or else to a tempo of its own. */
function portrait(cv, track, { size = 44, mood, as = null, tempo = 0 } = {}) {
  const d = Math.min(devicePixelRatio || 1, 2), g = cv.getContext("2d"), p = new Player(track); cv.width = cv.height = size * d; cv.style.width = cv.style.height = size + "px";
  p.size = 1; p.home.s = size * .275; p.x = size / 2; p.y = size * .94; p.level = 0; p.open = mood === "sing" ? .6 : 0; p.eye.x = .2; p.lid = track.mute ? 1 : 0;
  const face = { cv, g, d, p, size, as, tempo, off: Math.random() * 4 }; Faces.draw(face); if (!calm.matches && (as || tempo)) Faces.add(face); return cv;
}
const Faces = {
  all: new Set(), seen: null, odd: false,
  add(f) {
    if (!this.seen) { this.seen = new IntersectionObserver(es => { for (const e of es) e.target.shown = e.isIntersecting; }); requestAnimationFrame(t => this.tick(t)); }
    f.cv.shown = true; this.seen.observe(f.cv); this.all.add(f); f.born = performance.now();
  },
  draw(f, t = 0) { const { g, d, size } = f; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, size, size); Stage.draw(g, f.p, t); },
  tick(now) {
    requestAnimationFrame(t => this.tick(t)); if (document.hidden) return;
    this.odd = !this.odd; if (Stage.low && this.odd) return;
    for (const f of this.all) {
      if (!f.cv.isConnected) { if (now - f.born > 1500) this.all.delete(f), this.seen.unobserve(f.cv); continue; }
      if (f.cv.shown) this.move(f, now), this.draw(f, now / 1000);
    }
  },
  move(f, now) {
    const p = f.p, s = p.home.s, on = f.as && !Stage.hidden ? Stage.player(f.as) : null;
    if (on) {
      const k = s / (on.home.s || 1); p.t = on.t; p.silent = on.silent; p.up = Math.min(s * .3, on.up * k); p.glow = 0;
      for (const x of ["sq", "lean", "leaf", "arm", "open", "lid", "wide", "spin", "dizzy", "zz"]) p[x] = on[x];
      p.eye.x = on.eye.x; p.eye.y = on.eye.y; return;
    }
    const beat = now / 60000 * (f.tempo || 100) + f.off, at = beat % 1, hop = Math.sin(Math.PI * Math.min(1, at / .7)), land = at > .7 ? Math.sin((at - .7) / .3 * Math.PI) : 0, side = Math.floor(beat) % 2 ? 1 : -1;
    p.up = hop * s * .24; p.sq = land * .3 - hop * .1; p.lean = Math.sin(beat * Math.PI) * .09; p.leaf = -Math.cos(beat * Math.PI) * .3 + land * .4; p.arm = .1 + hop * .8; p.open = .25 + .5 * Math.max(0, Math.sin(beat * Math.PI * 2 + 1));
    p.eye.x = Math.sin(now / 1400 + f.off) * .5; p.eye.y = side * .1; const wink = (now / 1000 + f.off * 3) % 3.4; p.lid = wink < .13 ? 1 : 0;
  },
};
/** Bits of peel, when something is finished. */
function party(from, many = 34) {
  if (calm.matches) return; const r = from.getBoundingClientRect(), box = el("div", { class: "party" }), colors = Object.values(FRUIT).map(f => f.color);
  for (let i = 0; i < many; i++) {
    const n = el("i", { style: `background:${pick(colors)};left:${r.left + r.width * Math.random()}px;top:${r.top + 10}px;width:${6 + Math.random() * 8}px;height:${5 + Math.random() * 6}px` }), x = (Math.random() - .5) * 260, up = 160 + Math.random() * 260, turn = (Math.random() - .5) * 1400; box.append(n);
    n.animate([{ transform: "none", opacity: 1, easing: "cubic-bezier(.1,.7,.4,1)" }, { transform: `translate(${x * .7}px,${-up}px) rotate(${turn * .5}deg)`, opacity: 1, offset: .38, easing: "cubic-bezier(.5,0,.9,.5)" }, { transform: `translate(${x}px,${innerHeight * .6}px) rotate(${turn}deg)`, opacity: .9 }], { duration: 1500 + Math.random() * 900, delay: Math.random() * 160, fill: "both" });
  }
  document.body.append(box); setTimeout(() => box.remove(), 2700);
}
/** What just came on the screen arrives one after the other. */
function arrive(kids, { x = 0, y = 16, gap = 32, most = 14 } = {}) {
  if (calm.matches) return;
  [...kids].slice(0, most).forEach((n, i) => n.animate([{ opacity: 0, transform: `translate(${x}px,${y}px) scale(.96)` }, { opacity: 1, transform: `translate(${-x * .08}px,${-y * .12}px) scale(1.012)`, offset: .62 }, { opacity: 1, transform: "none" }], { duration: 400, delay: i * gap, easing: "ease-out", fill: "backwards" }));
}
