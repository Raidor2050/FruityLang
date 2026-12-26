/* Notes under your finger. The rows are only the notes of the song's key, so nothing sounds wrong;
   for drums they are the pieces of the kit. Tap to add or take away, drag to move, pull the end to
   make it longer, hold and slide up or down for how hard it is played. */
"use strict";
const PIECES = { b: ["Kick", "Rim", "Snare", "Clap", "Snap", "Low tom", "Hat", "Perc", "Shaker", "Tom", "Open hat", "Crash"], s: ["Kick", "Rim", "Snare", "Clap", "Snap", "808", "Hat", "Tom", "Shaker", "Perc", "Open hat", "Crash"] };
const piecesOf = (t) => PLUG[t.p]?.id === "beatmaker" ? PIECES.b : PIECES.s;
const DRUM_ROWS = [11, 10, 6, 8, 7, 9, 5, 1, 4, 3, 2, 0];
const KIND = [["#ff8a3d", [0, 5]], ["#4fd8ff", [1, 2, 3, 4]], ["#ffd84d", [6, 8, 10, 11]], ["#ff6370", [7, 9]]];
const drumColor = (k) => KIND.find(([, ks]) => ks.includes(k % 12))[0];

class Roll {
  constructor(track, box) {
    this.t = track; this.drums = track.role === "drums"; this.cv = el("canvas", { "aria-label": "Notes" }); this.g = this.cv.getContext("2d"); box.append(this.cv); this.gut = 46; this.bar = 0; this.view = 1; this.len = this.drums ? 1 : 2; this.y = null; this.pop = new WeakMap(); this.follow = true; this.vis = 0;
    this.watch = (now) => this.draw(now); Live.watchers.add(this.watch); this.size = new ResizeObserver(() => this.fit()); this.size.observe(box); this.cv.onpointerdown = (e) => this.down(e); this.cv.onpointermove = (e) => this.move(e); this.cv.onpointerup = this.cv.onpointercancel = (e) => this.up(e); this.cv.onwheel = (e) => { this.scroll(e.deltaY); }; this.fingers = new Map(); this.fit();
  }
  bye() { Live.watchers.delete(this.watch); this.size.disconnect(); }
  get part() { return Song.part(this.t); }
  get bars() { return this.part?.bars || (this.drums ? 2 : 4); }
  fit() { const r = this.cv.parentElement.getBoundingClientRect(), d = Math.min(devicePixelRatio || 1, 2.5); if (!r.width) return; this.w = r.width; this.h = r.height; this.cv.width = r.width * d; this.cv.height = r.height * d; this.d = d; this.rh = this.drums ? this.h / 12 : Math.max(24, Math.min(34, this.h / 13)); if (this.y == null) this.centre(); else this.scroll(0); }
  /** Rows, top to bottom, as keys. */
  rows() {
    if (this.drums) return DRUM_ROWS.map(k => 36 + k);
    const more = this.more || ""; if (this.kept?.root === S.root && this.kept.mode === S.mode && this.kept.more === more) return this.kept.keys;
    const extra = new Set(more.split(",").map(Number)), keys = []; for (let k = 108; k >= 21; k--) if (inScale(S, k) || extra.has(k)) keys.push(k); this.kept = { root: S.root, mode: S.mode, more, keys }; return keys;
  }
  /** A note outside the key gets a row of its own as soon as there is one. */
  check() { if (this.drums) return; const more = [...new Set((this.part?.notes || []).map(n => n[2]).filter(k => !inScale(S, k)))].sort((a, b) => a - b).join(); if (more === (this.more || "")) return; const mid = this.y == null ? 0 : this.keyAt(this.h / 2); this.more = more; if (mid) { this.y = this.rows().findIndex(k => k <= mid) * this.rh - this.h / 2; this.scroll(0); } }
  keyAt(y) { const r = this.rows(); return r[clamp(Math.floor((y + (this.drums ? 0 : this.y || 0)) / this.rh), 0, r.length - 1)]; }
  centre() { if (this.drums) { this.y = 0; return; } this.check(); const n = this.part?.notes || [], keys = n.map(x => x[2]), mid = keys.length ? (Math.max(...keys) + Math.min(...keys)) / 2 : this.t.role === "bass" ? 38 : 67; const i = this.rows().findIndex(k => k <= mid); this.y = i * this.rh - this.h / 2; this.scroll(0); }
  scroll(d) { if (this.drums) return; this.y = clamp((this.y || 0) + d, 0, Math.max(0, this.rows().length * this.rh - this.h)); }
  get cw() { return (this.w - this.gut) / (this.view * 16); }
  stepAt(x) { return (x - this.gut) / this.cw + this.bar * 16; }
  spot(n) { const i = this.rows().indexOf(n[2]); return { x: this.gut + (n[0] - this.bar * 16) * this.cw, y: i * this.rh - (this.drums ? 0 : this.y), w: (this.drums ? 1 : n[1]) * this.cw, h: this.rh, i }; }
  find(x, y) { const at = this.stepAt(x), k = this.keyAt(y); let best = null; for (const n of this.part?.notes || []) if (n[2] === k && at >= n[0] - .15 && at < n[0] + Math.max(this.drums ? 1 : n[1], 1)) best = n; return best; }

  draw(now) {
    const { g, w, h, d, gut, rh, cw } = this, rows = this.rows(), part = this.part, color = Stage.player(this.t)?.color || "#ff8a3d", first = this.bar * 16, steps = this.view * 16; if (!w) return;
    const m = Song.map.get(Live.shown), here = Live.on && m && (m.mode === "loop" ? m.scene === Song.now.id : true), long = this.bars * 16, at = here && m.mode === "loop" ? Live.beat * 4 % long : -1;
    if (this.follow && at >= 0 && !this.finger) { const page = Math.floor(at / 16 / this.view) * this.view; if (page !== this.bar && page < this.bars) { this.bar = page; this.onpage?.(); } }
    g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); const top = this.drums ? 0 : this.y, r0 = Math.max(0, Math.floor(top / rh)), r1 = Math.min(rows.length - 1, Math.ceil((top + h) / rh));
    const chord = this.drums ? null : this.chords?.[(at >= 0 ? Math.floor(at / 16) : this.bar) % (this.chords.length || 1)], inChord = (k) => chord && chord.tones.some(t => mod(chord.root + t, 12) === mod(k, 12));
    for (let i = r0; i <= r1; i++) { const y = i * rh - top, k = rows[i], home = !this.drums && mod(k - S.root, 12) === 0; g.fillStyle = home ? glass(color, .15) : inChord(k) ? glass(color, .07) : i % 2 ? "#110f0c" : "#0f0d0b"; g.fillRect(gut, y + 1, w - gut, rh - 2); }
    for (let s = 0; s <= steps; s++) { if (s % 4 && cw < 9) continue; g.fillStyle = s % 16 === 0 ? "#4a4338" : s % 4 === 0 ? "#2f2a23" : "#1b1814"; g.fillRect(gut + s * cw - .5, 0, 1, h); }
    for (let i = r0; i <= r1; i++) { const y = i * rh - top, k = rows[i], lit = this.lit === k; g.fillStyle = this.drums ? glass(drumColor(k), lit ? 1 : .2) : lit ? color : mod(k - S.root, 12) === 0 ? glass(color, .5) : "#1d1a16"; g.beginPath(); g.roundRect ? g.roundRect(1, y + 1.5, gut - 5, rh - 3, 7) : g.rect(1, y + 1.5, gut - 5, rh - 3); g.fill(); g.fillStyle = lit ? "#0b0906" : this.drums ? "#fff" : "#cfc6b6"; g.font = `600 ${this.drums ? 11 : 12}px "Sofia Sans", sans-serif`; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(this.drums ? piecesOf(this.t)[k % 12] : NOTES[mod(k, 12)] + (mod(k - S.root, 12) === 0 ? Math.floor(k / 12) - 1 : ""), (gut - 3) / 2, y + rh / 2 + .5, gut - 9); }
    g.save(); g.beginPath(); g.rect(gut, 0, w - gut, h); g.clip();
    for (const n of part?.notes || []) {
      if (n[0] + n[1] < first - .5 || n[0] >= first + steps) continue; const s = this.spot(n); if (s.i < 0 || s.y > h || s.y < -rh) continue;
      const since = at >= 0 ? at - n[0] : -1, on = since >= 0 && since < Math.max(1.2, this.drums ? 1.2 : n[1]), hit = on ? Math.exp(-since * .9) : 0, born = this.pop.get(n), age = born ? (now - born) / 1000 : 9, jelly = age < .7 ? 1 - Math.exp(-7 * age) * Math.cos(16 * age) : 1; const c = this.drums ? drumColor(n[2]) : color, soft = .42 + .58 * n[3] / 127, held = this.grab?.n === n;
      const x = s.x + 1.5, nw = Math.max(5, s.w - 3), y = s.y + 2, nh = rh - 4, grow = (held ? 1.12 : 1) * jelly * (1 + hit * .16); g.save(); g.translate(x + nw / 2, y + nh / 2); g.scale(this.drums ? grow : lerp(1, grow, Math.min(1, 26 / nw)), grow); g.globalAlpha = soft; g.fillStyle = hit > .05 ? shade(c, hit * .6) : c; if (hit > .3) { g.shadowColor = c; g.shadowBlur = 16 * hit; } const rr = Math.min(8, nh / 2, nw / 2); g.beginPath(); g.roundRect ? g.roundRect(-nw / 2, -nh / 2, nw, nh, rr) : g.rect(-nw / 2, -nh / 2, nw, nh); g.fill(); g.shadowBlur = 0; g.globalAlpha = soft * .4; g.fillStyle = "#fff"; g.beginPath(); g.roundRect ? g.roundRect(-nw / 2 + 2, -nh / 2 + 1.5, nw - 4, nh * .28, rr * .6) : 0; g.fill();
      if (held && this.grab.mode === "hard") { g.globalAlpha = 1; g.fillStyle = "#0b0906"; g.font = "700 12px 'Sofia Sans', sans-serif"; g.textAlign = "center"; g.textBaseline = "middle"; g.fillText(n[3], 0, 0); } g.restore();
    }
    if (at >= first && at < first + steps) { const x = gut + (at - first) * cw, gr = g.createLinearGradient(x - 36, 0, x, 0); gr.addColorStop(0, "rgba(255,255,255,0)"); gr.addColorStop(1, "rgba(255,255,255,.13)"); g.fillStyle = gr; g.fillRect(x - 36, 0, 36, h); g.fillStyle = "#fffaf0"; g.fillRect(x - 1, 0, 2, h); }
    g.restore();
  }

  preview(k, on = true, hard = 100) { if (on) { if (this.lit != null) Host.call("tap", this.t.slot, this.lit, 0); this.lit = k; Host.call("tap", this.t.slot, k, hard / 127); clearTimeout(this.off); this.off = setTimeout(() => this.preview(k, false), 260); } else { Host.call("tap", this.t.slot, k, 0); if (this.lit === k) this.lit = null; } }
  mark(what) { if (this.marked) return; this.marked = true; Song.change(what, () => {}, { join: "roll" + performance.now() }); }
  put(n) { Song.part(this.t, true).notes.push(n); this.pop.set(n, performance.now()); }
  xy(e) { const r = this.cv.getBoundingClientRect(); return [e.clientX - r.left, e.clientY - r.top]; }
  down(e) {
    this.cv.setPointerCapture(e.pointerId); const [x, y] = this.xy(e); this.fingers.set(e.pointerId, { x, y }); this.moved0 = false;
    if (this.fingers.size === 2) { if (this.grab?.fresh) { const p = this.part; p.notes.splice(p.notes.indexOf(this.grab.n), 1); this.done(); } clearTimeout(this.timer); this.grab = null; this.finger = "two"; return; }
    if (this.fingers.size > 2) return; this.finger = "one"; this.marked = false; const k = this.keyAt(y);
    if (x < this.gut) { this.preview(k); this.grab = { mode: "keys", y }; return; }
    const n = this.find(x, y), at = Math.floor(this.stepAt(x));
    if (this.drums) {
      this.mark("Beat"); if (n) { this.grab = { mode: "rub", n, x, y }; this.timer = setTimeout(() => { if (this.grab?.mode === "rub" && !this.moved0) { this.grab.mode = "hard"; this.grab.v = n[3]; buzz(15); } }, 380); }
      else { const v = at % 4 ? 88 : 108; this.put([at, 1, k, v]); this.preview(k, true, v); this.grab = { mode: "paint", k, last: at }; this.done(); buzz(7); }
      return;
    }
    if (n) { const s = this.spot(n), end = x > s.x + s.w - Math.min(16, s.w * .35) && s.w > 22; this.grab = { mode: end ? "long" : "wait", n, x, y, was: [...n], k }; this.preview(n[2], true, n[3]); this.timer = setTimeout(() => { if (this.grab?.mode === "wait" && !this.moved0) { this.grab.mode = "hard"; this.grab.v = n[3]; buzz(15); } }, 420); }
    else { this.mark("Note"); const fresh = [at, Math.min(this.len, this.bars * 16 - at), k, 96]; this.put(fresh); this.preview(k); this.grab = { mode: "long", n: fresh, x, y, was: [...fresh], fresh: true, k }; this.done(); buzz(7); }
  }
  move(e) {
    const f = this.fingers.get(e.pointerId); if (!f) return; const [x, y] = this.xy(e), dx = x - f.x, dy = y - f.y;
    if (this.finger === "two") { this.scroll(-dy / 2); this.slip = (this.slip || 0) + dx / 2; if (Math.abs(this.slip) > 60) { this.page(this.slip < 0 ? 1 : -1); this.slip = 0; } f.x = x; f.y = y; return; }
    const a = this.grab; if (!a) return; if (a.mode === "keys") { this.scroll(a.y - y); a.y = y; return; } if (Math.hypot(x - (a.x ?? x), y - (a.y ?? y)) > 7) this.moved0 = true;
    if (a.mode === "hard") { a.n[3] = Math.round(clamp(a.v - (y - a.y) * .7, 12, 127)); this.done(true); return; }
    const at = Math.floor(this.stepAt(x)), end = this.bars * 16;
    if (a.mode === "paint") { if (x < this.gut || at === a.last) return; const way = Math.sign(at - a.last), notes = this.part.notes; for (let i = a.last + way; i !== at + way; i += way) if (i >= 0 && i < end && !notes.some(n => n[2] === a.k && Math.floor(n[0]) === i)) this.put([i, 1, a.k, i % 4 ? 88 : 108]); a.last = at; this.done(true); buzz(4); return; }
    if (a.mode === "rub") { if (!this.moved0) return; clearTimeout(this.timer); this.take(a.n); a.mode = "wipe"; }
    if (a.mode === "wipe") { const n = this.find(x, y); if (n) this.take(n); return; }
    if (!this.moved0) return; clearTimeout(this.timer);
    if (a.mode === "wait") a.mode = "carry";
    if (a.mode === "long") { this.mark("Note"); const l = clamp(Math.round(this.stepAt(x) - a.n[0] + .3), 1, end - a.n[0]); if (l !== a.n[1]) { a.n[1] = l; this.len = l; this.done(true); } const k = this.keyAt(y); if (a.fresh && k !== a.n[2] && Math.abs(y - a.y) > this.rh * .8) { a.n[2] = k; this.preview(k); this.done(true); } }
    if (a.mode === "carry") { this.mark("Move"); const to = clamp(a.was[0] + Math.round((x - a.x) / this.cw), 0, end - .5), k = this.keyAt(y); if (to !== a.n[0] || k !== a.n[2]) { if (k !== a.n[2]) this.preview(k, true, a.n[3]), buzz(4); a.n[0] = to; a.n[2] = k; this.done(true); } }
  }
  rowY(k) { return this.rows().indexOf(k) * this.rh - (this.drums ? 0 : this.y) + 2; }
  take(n) { const p = this.part, i = p?.notes.indexOf(n); if (i >= 0) { this.mark("Erase"); const s = this.spot(n); p.notes.splice(i, 1); this.done(true); buzz(5); return s; } }
  up(e) {
    this.fingers.delete(e.pointerId); clearTimeout(this.timer); if (this.fingers.size) return; const a = this.grab; this.grab = null; this.finger = null; this.slip = 0; if (!a) return;
    if ((a.mode === "wait" || a.mode === "rub" || (a.mode === "long" && !a.fresh)) && !this.moved0 && e.type !== "pointercancel") this.take(a.n);
    this.done(); this.onchange?.();
  }
  /** Heard at once, but not on every hair the finger moves. */
  done(soon) { clearTimeout(this.wait); if (soon) this.wait = setTimeout(() => this.done(), 60); else { this.check(); Song.after(false); } }
  page(by) { this.bar = clamp(this.bar + by * this.view, 0, Math.max(0, this.bars - this.view)); this.follow = false; this.onpage?.(); }
}
