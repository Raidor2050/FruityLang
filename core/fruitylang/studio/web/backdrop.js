// The picture behind the Create tab, and how you change it.
//
// Say "show me the ocean", "purple and orange stars", "hexagons", "spin it slowly" (studio/looks.py
// makes a plan of the words), or press Look at the top right. A look is a place (stars, a city, the
// northern lights...), the shape of the tunnel the notes run along, up to six colours, how fast it
// moves and how bright it is. Everything moves with the music, and is remembered on this computer.
"use strict";

const BK_BASE = { scene: "tunnel", shape: "circle", colors: null, soft: false, speed: 1, glow: 1, spin: 0, still: false, parts: false };
const BK_SCENES = [["tunnel", "Tunnel"], ["stars", "Stars"], ["galaxy", "Galaxy"], ["aurora", "Aurora"], ["ocean", "Ocean"], ["grid", "Neon grid"], ["city", "City"], ["rain", "Rain"], ["snow", "Snow"], ["embers", "Embers"], ["fireflies", "Fireflies"], ["bloom", "Bloom"], ["lasers", "Lasers"], ["plain", "Black"]];
const BK_SHAPES = [["circle", "Circle"], ["square", "Square"], ["triangle", "Triangle"], ["diamond", "Diamond"], ["hexagon", "Hexagon"], ["octagon", "Octagon"], ["star", "Star"], ["heart", "Heart"], ["wave", "Wave"], ["spiral", "Spiral"]];
const BK_SETS = [["Fire", ["#ff3b1f", "#ff8a3d", "#ffd24a"]], ["Ice", ["#9be8ff", "#3fa8ff", "#e8fbff"]], ["Ocean", ["#0fb5c9", "#2f6bff", "#7af0dd"]], ["Forest", ["#2fae66", "#a6d96a", "#1c7a55"]], ["Neon", ["#ff2fd0", "#2fe6ff", "#a8ff3d"]], ["Sunset", ["#ff5f6d", "#ffb35c", "#a855f7"]], ["Candy", ["#ff7ac2", "#8fd3ff", "#fff08a"]], ["Midnight", ["#2747b8", "#5a4bff", "#8fb4ff"]], ["Toxic", ["#b7f34a", "#39ff6a", "#eaff5c"]], ["Royal", ["#6d28d9", "#ffcf4a", "#a855f7"]], ["Mono", ["#fbf5ea", "#9aa0a6", "#5f646b"]], ["Rainbow", ["#ff3b47", "#ff8a3d", "#ffe45c", "#3ddc84", "#3f8cff", "#a855f7"]]];
const BK_OWN = { stars: ["#fbf5ea", "#9bc8ff", "#ff8a3d"], galaxy: ["#ff8a3d", "#a855f7", "#8fb4ff"], aurora: ["#3ddc84", "#3fd8ff", "#a855f7"], ocean: ["#0fb5c9", "#2f6bff", "#7af0dd"], grid: ["#ff2f92", "#7a3cff", "#ffb347"], city: ["#ffb35c", "#3f8cff", "#ff2fd0"], rain: ["#8fb4ff", "#c9d2dc", "#3f8cff"], snow: ["#fbf5ea", "#c6e2ff", "#9be8ff"], embers: ["#ff8a3d", "#ff3b1f", "#ffd24a"], fireflies: ["#ffe45c", "#b7f34a", "#ffb347"], bloom: ["#ff7ac2", "#a855f7", "#ffb35c"], lasers: ["#ff2fd0", "#2fe6ff", "#a8ff3d"] };
const BK = { is: { ...BK_BASE }, from: null, t0: -1e9, t: 0, turn: 0, e: 0, at: 0, dots: null };
try { Object.assign(BK.is, JSON.parse(localStorage.crLook || "{}")); } catch { /* the look it starts with */ }

/** Colour `i` of the look; the scene's own, or `own`, when you chose none. */
const bkColor = (i, own) => { const c = BK.is.colors || BK_OWN[BK.is.scene]; return c ? c[i % c.length] : own; };
/** A part's own colour, or the look's when the notes were asked to match. */
const bkPart = (pt, i) => (BK.is.parts && BK.is.colors ? BK.is.colors[i % BK.is.colors.length] : pt.color);
const bkRings = () => (BK.is.scene === "tunnel" ? 1 : BK.is.scene === "plain" ? .3 : .55);

// ── the tunnel's shape ───────────────────────────────────────────────────
const BK_SIDES = { square: [4, Math.PI / 4], diamond: [4, 0], triangle: [3, Math.PI / 2], hexagon: [6, 0], octagon: [8, Math.PI / 8] };
/** How far out the wall is at an angle, for a wall one unit away. */
function bkWall(th, z) {
  const s = BK.is.shape; if (s === "circle" || s === "spiral") return 1; const side = BK_SIDES[s], turn = Math.PI * 2;
  if (side) { const w = turn / side[0], a = ((th - side[1]) % w + w) % w - w / 2; return Math.cos(w / 2) / Math.cos(a) * (side[0] === 3 ? 1.45 : 1.12); }
  if (s === "star") return .92 + .2 * Math.cos(5 * (th - Math.PI / 2));
  if (s === "wave") return 1 + .11 * Math.sin(3 * th + z * .55 + BK.t * 1.4) + .04 * Math.sin(5 * th - BK.t);
  if (s === "heart") { const x = Math.cos(th), y = Math.sin(th); return 1.18 * (.62 + .42 * Math.abs(x) - (y > 0 ? .26 * y * (1 - Math.abs(x)) : -.3 * y * y * (1 - Math.abs(x)))); }
  return 1;
}
/** How far the wall is turned at a depth. */
const bkTurn = (z) => BK.turn + (BK.is.shape === "spiral" ? (z - CR_NOW) * .085 : 0);

/** Once a frame: time, and how hard the music hits. */
function bkTick(ms) {
  const dt = Math.min(.1, (ms - (BK.at || ms)) / 1000); BK.at = ms; const run = still.matches || BK.is.still ? 0 : BK.is.speed;
  let hit = 0; for (const k in CR.flash) hit += CR.flash[k]; for (const k in CR.lv) hit += CR.lv[k] * .25; BK.e += (Math.min(1, hit * .45) - BK.e) * (hit * .45 > BK.e ? .5 : .08);
  BK.t += dt * run * (1 + BK.e * .8); BK.turn = (BK.turn + dt * BK.is.spin * run * .22) % (Math.PI * 2);
}

// ── the places ───────────────────────────────────────────────────────────
/** The same scattered points every time: four numbers from 0 to 1 each. */
function bkDots() { if (BK.dots) return BK.dots; let a = 7; const r = () => { a = (a * 16807) % 2147483647; return a / 2147483647; }; return (BK.dots = Array.from({ length: 420 }, () => [r(), r(), r(), r()])); }
const bkMod = (v) => ((v % 1) + 1) % 1;
function bkPaint(g, v) {
  const age = (performance.now() - BK.t0) / 900, k = still.matches ? 1 : Math.min(1, age); g.save();
  if (BK.from && k < 1 && BK_DRAW[BK.from]) BK_DRAW[BK.from](g, { ...v, al: (1 - k) * BK.is.glow });
  if (BK_DRAW[BK.is.scene]) BK_DRAW[BK.is.scene](g, { ...v, al: k * BK.is.glow }); g.restore();
}
const BK_DRAW = {
  stars(g, { P3, ink, al, a }) {
    const dots = bkDots(); for (let i = 0; i < 260; i++) {
      const [x, y, z, c] = dots[i], d = -1 - bkMod(z - BK.t * .05) * 30, X = (x - .5) * 16 * a, Y = (y - .5) * 16, [px, py, t] = P3(X, Y, d), [qx, qy] = P3(X, Y, d - .25 - BK.e * 1.6), f = Math.min(1, (31 + d) / 8) * al * (.35 + c * .65);
      g.beginPath(); g.moveTo(qx, qy); g.lineTo(px, py); g.strokeStyle = ink(bkColor(i % 7 ? 0 : 1 + i % 2, "#fbf5ea"), f); g.lineWidth = Math.max(.7, 3.2 * t * (.4 + c)); g.stroke();
    }
  },
  galaxy(g, { cx, cy, S, ink, al }) {
    const dots = bkDots(), R = S * 1.15; for (let i = 0; i < 420; i++) {
      const [q, w, h, c] = dots[i], r = Math.pow(q, .7), th = (i % 3) * 2.094 + r * 5.2 + (w - .5) * (.5 + (1 - r) * .8) + BK.t * .12 / (r + .25), x = cx + Math.cos(th) * r * R * 1.5, y = cy + Math.sin(th) * r * R * .52 + (h - .5) * S * .1 * (1 - r) + Math.cos(th) * r * R * .22;
      g.fillStyle = ink(bkColor(r < .28 ? 0 : 1 + (i % 2), "#fbf5ea"), al * (.25 + c * .6) * (1 - r * .55) * (1 + BK.e * .7)); const s = 1 + c * 1.9 * (1 + BK.e * .5); g.fillRect(x - s / 2, y - s / 2, s, s);
    }
    const core = g.createRadialGradient(cx, cy, 0, cx, cy, S * .42); core.addColorStop(0, ink(bkColor(0, "#ff8a3d"), al * (.3 + BK.e * .3))); core.addColorStop(1, ink(bkColor(0, "#ff8a3d"), 0)); g.fillStyle = core; g.fillRect(cx - S * .5, cy - S * .5, S, S);
  },
  aurora(g, { x0, W, H, ink, al }) {
    for (let j = 0; j < 4; j++) {
      const base = H * (.2 + j * .09), tall = H * (.34 + .1 * Math.sin(BK.t * .3 + j)) * (1 + BK.e * .35), at = (u) => base + Math.sin(u * 5 + BK.t * (.35 + j * .08) + j * 1.7) * H * .06 + Math.sin(u * 11 - BK.t * .5 + j) * H * .022;
      const c = bkColor(j, "#3ddc84"), f = g.createLinearGradient(0, base - H * .08, 0, base + tall); f.addColorStop(0, ink(c, 0)); f.addColorStop(.22, ink(c, al * (.2 + BK.e * .16))); f.addColorStop(1, ink(c, 0));
      g.beginPath(); g.moveTo(x0, at(0)); for (let i = 1; i <= 30; i++) g.lineTo(x0 + W * i / 30, at(i / 30)); for (let i = 30; i >= 0; i--) g.lineTo(x0 + W * i / 30, at(i / 30) + tall * (.8 + .2 * Math.sin(i * .42 + BK.t + j))); g.closePath(); g.fillStyle = f; g.fill();
      g.beginPath(); for (let i = 0; i <= 30; i++) g.lineTo(x0 + W * i / 30, at(i / 30) + tall * .16); g.strokeStyle = ink(c, al * .14); g.lineWidth = 9; g.stroke();
    }
    for (let i = 0; i < 70; i++) { const [x, y, z, c] = bkDots()[i]; g.fillStyle = ink("#fbf5ea", al * (.2 + .5 * c * (.6 + .4 * Math.sin(BK.t * (1 + z * 2) + i)))); g.fillRect(x0 + x * W, y * H * .8, 1.4, 1.4); }
  },
  ocean(g, { x0, W, H, ink, al }) {
    const hor = H * .46, moon = [x0 + W * .5, hor - H * .13]; const m = g.createRadialGradient(...moon, 0, ...moon, H * .34); m.addColorStop(0, ink(bkColor(2, "#7af0dd"), al * .34)); m.addColorStop(.18, ink(bkColor(2, "#7af0dd"), al * .13)); m.addColorStop(1, ink(bkColor(2, "#7af0dd"), 0)); g.fillStyle = m; g.fillRect(x0, 0, W, H);
    for (let j = 0; j < 26; j++) {
      const q = bkMod(j / 26 + BK.t * .014), d = q * q, y0 = hor + d * H * .62, amp = (3 + d * H * .055) * (1 + BK.e * 1.1); g.beginPath();
      for (let i = 0; i <= 44; i++) { const u = i / 44 - .5; g.lineTo(x0 + W * (i / 44), y0 + Math.sin(u * (26 - d * 16) + BK.t * 1.3 + j * 1.9) * amp * .6 + Math.sin(u * 7 - BK.t * .8 + j) * amp); }
      g.strokeStyle = ink(bkColor(j % 2, "#0fb5c9"), al * Math.min(1, q * 5) * (1 - q * .5) * .55); g.lineWidth = .8 + d * 2.4; g.stroke();
    }
    for (let j = 0; j < 16; j++) { const y = hor + 6 + j * j * 1.5, w = (10 + j * 6) * (1 + .5 * Math.sin(BK.t * 2.1 + j * 2.4)); g.fillStyle = ink(bkColor(2, "#7af0dd"), al * .3 * (1 - j / 16)); g.fillRect(moon[0] - w / 2 + Math.sin(BK.t + j) * 7, y, w, 2); }
  },
  grid(g, { x0, W, H, cx, ink, al }) {
    const hor = H * .52, r = H * .2 * (1 + BK.e * .06), sy = hor - r * .52, sun = g.createLinearGradient(0, sy - r, 0, hor); sun.addColorStop(0, ink(bkColor(2, "#ffb347"), al * .5)); sun.addColorStop(1, ink(bkColor(0, "#ff2f92"), al * .5));
    g.save(); g.beginPath(); g.rect(x0, 0, W, hor); for (let j = 0; j < 5; j++) g.rect(cx - r, hor - 9 - j * 15, r * 2, 3 + (4 - j) * .9); g.clip("evenodd"); g.beginPath(); g.arc(cx, sy, r, 0, Math.PI * 2); g.fillStyle = sun; g.fill(); g.restore();
    const glow = g.createLinearGradient(0, hor - 30, 0, hor + 60); glow.addColorStop(0, ink(bkColor(0, "#ff2f92"), 0)); glow.addColorStop(.33, ink(bkColor(0, "#ff2f92"), al * (.2 + BK.e * .25))); glow.addColorStop(1, ink(bkColor(0, "#ff2f92"), 0)); g.fillStyle = glow; g.fillRect(x0, hor - 30, W, 90);
    for (let j = 0; j < 18; j++) { const q = bkMod(j / 18 + BK.t * .06), y = hor + Math.pow(q, 2.6) * (H - hor); g.fillStyle = ink(bkColor(1, "#7a3cff"), al * Math.min(1, q * 3) * (.55 + BK.e * .4)); g.fillRect(x0, y, W, 1 + q * 1.6); }
    g.lineWidth = 1.2; for (let i = -16; i <= 16; i++) { g.beginPath(); g.moveTo(cx + i * W * .022, hor); g.lineTo(cx + i * W * .19, H); g.strokeStyle = ink(bkColor(1, "#7a3cff"), al * .4); g.stroke(); }
  },
  city(g, { x0, W, H, ink, al }) {
    const dots = bkDots(), low = H * .7; for (let layer = 0; layer < 2; layer++) {
      const n = 17 + layer * 5, shift = bkMod(BK.t * (.003 + layer * .003));
      for (let i = -1; i <= n; i++) {
        const [a, b, c, d] = dots[(i + 1 + layer * 40) % 400], x = x0 + (i + shift) / n * W, w = W / n * (.62 + a * .3), h = H * (.12 + b * .3) * (layer ? .8 : 1.2), y = low - h, col = bkColor(layer + (c > .7 ? 1 : 0), "#ffb35c");
        g.globalCompositeOperation = "source-over"; g.fillStyle = "#000"; g.fillRect(x, y, w, h + H * .02); g.globalCompositeOperation = "lighter"; const f = g.createLinearGradient(0, y, 0, low); f.addColorStop(0, ink(col, al * (.1 + layer * .05))); f.addColorStop(1, ink(col, al * .015)); g.fillStyle = f; g.fillRect(x, y, w, h); g.fillStyle = ink(col, al * .42); g.fillRect(x, y, w, 1.2);
        for (let k = 0; k < 11; k++) { const e = dots[(i * 13 + k * 7 + layer * 91 + 420) % 420], on = Math.sin(BK.t * .35 * (e[2] + .2) + e[3] * 20) > -.35; if (on) { g.fillStyle = ink(e[0] > .75 ? bkColor(2, "#ff2fd0") : bkColor(0, "#ffb35c"), al * (.35 + e[1] * .4 + BK.e * .3)); g.fillRect(x + w * (.12 + .76 * e[0]), y + 6 + (h - 10) * e[1], 2.2, 3.2); } }
      }
    }
    const sea = g.createLinearGradient(0, low, 0, H); sea.addColorStop(0, ink(bkColor(0, "#ffb35c"), al * (.17 + BK.e * .16))); sea.addColorStop(1, ink(bkColor(1, "#3f8cff"), 0)); g.fillStyle = sea; g.fillRect(x0, low, W, H - low);
  },
  rain(g, { x0, W, H, ink, al }) {
    const dots = bkDots(); for (let i = 0; i < 190; i++) { const [x, y, z, c] = dots[i], q = bkMod(y + BK.t * (.55 + z * .6)), len = 12 + z * 26, px = x0 + bkMod(x + q * .05) * W * 1.05, py = q * H * 1.1 - 40; g.beginPath(); g.moveTo(px, py); g.lineTo(px + len * .13, py + len); g.strokeStyle = ink(bkColor(i % 3, "#8fb4ff"), al * (.12 + z * .34)); g.lineWidth = .7 + z; g.stroke(); }
    for (let i = 0; i < 26; i++) { const [x, y, z] = dots[200 + i], q = bkMod(BK.t * (.5 + z * .4) + y), r = q * (16 + z * 26); g.beginPath(); g.ellipse(x0 + x * W, H * (.86 + z * .12), r, r * .26, 0, 0, Math.PI * 2); g.strokeStyle = ink(bkColor(0, "#8fb4ff"), al * (1 - q) * .5); g.lineWidth = 1; g.stroke(); }
    if (BK.e > .75) { g.fillStyle = ink(bkColor(1, "#c9d2dc"), al * (BK.e - .75) * .3); g.fillRect(x0, 0, W, H); }
  },
  snow(g, { x0, W, H, ink, al }) { const dots = bkDots(); for (let i = 0; i < 200; i++) { const [x, y, z, c] = dots[i], q = bkMod(y + BK.t * (.03 + z * .05)), px = x0 + bkMod(x + Math.sin(BK.t * (.3 + c * .4) + i) * .012 + BK.t * .004) * W, r = .8 + z * 2.6; g.beginPath(); g.arc(px, q * H, r, 0, Math.PI * 2); g.fillStyle = ink(bkColor(i % 3, "#fbf5ea"), al * (.2 + z * .5 + BK.e * .15)); g.fill(); } },
  embers(g, { x0, W, H, ink, al }) {
    const heat = g.createRadialGradient(x0 + W / 2, H * 1.12, 0, x0 + W / 2, H * 1.12, H * .85); heat.addColorStop(0, ink(bkColor(1, "#ff3b1f"), al * (.34 + BK.e * .34))); heat.addColorStop(1, ink(bkColor(1, "#ff3b1f"), 0)); g.fillStyle = heat; g.fillRect(x0, 0, W, H);
    const dots = bkDots(); for (let i = 0; i < 170; i++) { const [x, y, z, c] = dots[i], q = bkMod(y + BK.t * (.05 + z * .11)), px = x0 + (x + Math.sin(q * 7 + i + BK.t * .6) * .025) * W, s = (1 + c * 2.6) * (1 - q * .6); g.fillStyle = ink(bkColor(i % 3, "#ff8a3d"), al * (1 - q) * (.4 + c * .6) * (1 + BK.e)); g.fillRect(px, H * (1.02 - q * 1.02), s, s * (1 + z * 1.4)); }
  },
  fireflies(g, { x0, W, H, ink, al }) { const dots = bkDots(); for (let i = 0; i < 54; i++) { const [x, y, z, c] = dots[i], px = x0 + bkMod(x + Math.sin(BK.t * (.11 + z * .13) + i * 2) * .07) * W, py = bkMod(y + Math.cos(BK.t * (.13 + c * .1) + i) * .08) * H, on = Math.pow(.5 + .5 * Math.sin(BK.t * (.7 + c) + i * 1.7), 3) + BK.e * .4, r = 7 + z * 15, f = g.createRadialGradient(px, py, 0, px, py, r); f.addColorStop(0, ink(bkColor(i % 3, "#ffe45c"), al * Math.min(1, on))); f.addColorStop(.2, ink(bkColor(i % 3, "#ffe45c"), al * on * .3)); f.addColorStop(1, ink(bkColor(i % 3, "#ffe45c"), 0)); g.fillStyle = f; g.fillRect(px - r, py - r, r * 2, r * 2); } },
  bloom(g, { cx, cy, S, ink, al }) {
    for (let l = 3; l >= 0; l--) { const n = 6 + l * 3, r = S * (.34 + l * .27) * (1 + BK.e * .16 * (l + 1) / 2 + .03 * Math.sin(BK.t * .7 + l)), turn = BK.t * .09 * (l % 2 ? -1 : 1) + l; for (let i = 0; i < n; i++) { const th = turn + i / n * Math.PI * 2, w = Math.PI / n * 1.1, tip = [cx + Math.cos(th) * r, cy + Math.sin(th) * r], s1 = [cx + Math.cos(th - w) * r * .62, cy + Math.sin(th - w) * r * .62], s2 = [cx + Math.cos(th + w) * r * .62, cy + Math.sin(th + w) * r * .62]; g.beginPath(); g.moveTo(cx, cy); g.quadraticCurveTo(...s1, ...tip); g.quadraticCurveTo(...s2, cx, cy); g.fillStyle = ink(bkColor(l, "#ff7ac2"), al * .045 * (1 + BK.e)); g.fill(); g.strokeStyle = ink(bkColor(l, "#ff7ac2"), al * (.22 + BK.e * .3)); g.lineWidth = 1.2; g.stroke(); } }
  },
  lasers(g, { x0, W, H, ink, al }) {
    for (let i = 0; i < 16; i++) { const top = i % 2 === 0, ox = x0 + W * (.08 + .84 * (Math.floor(i / 2) / 7)), oy = top ? -6 : H + 6, th = Math.sin(BK.t * (.5 + (i % 5) * .09) + i * 1.3) * .75, len = H * 1.3, ex = ox + Math.sin(th) * len, ey = oy + (top ? 1 : -1) * Math.cos(th) * len, c = bkColor(i % 3, "#ff2fd0"), f = g.createLinearGradient(ox, oy, ex, ey), k = al * (.18 + BK.e * .75); f.addColorStop(0, ink(c, k)); f.addColorStop(1, ink(c, 0)); g.beginPath(); g.moveTo(ox, oy); g.lineTo(ex, ey); g.strokeStyle = f; g.lineWidth = 7; g.globalAlpha = .3; g.stroke(); g.globalAlpha = 1; g.lineWidth = 1.6; g.stroke(); }
  },
};

// ── changing it ──────────────────────────────────────────────────────────
const BK_NAMES = Object.fromEntries([...BK_SCENES, ...BK_SHAPES]);
function bkSet(change, quiet) {
  const was = BK.is.scene, now = BK.is; Object.assign(now, change); if (now.scene !== was) { BK.from = was; BK.t0 = performance.now(); }
  localStorage.crLook = JSON.stringify(now); const c = $("#create"); if (c) for (let i = 0; i < 3; i++) c.style.setProperty(`--bk${i}`, bkColor(i, ["#ff8a3d", "#fbf5ea", "#ffb347"][i]));
  if (!quiet && !still.matches) spring($("#cr-tunnel"), [{ transform: "scale(1.16)" }, { transform: "none" }], { ms: 1100 }); bkMark();
}
/** What was said about it (looks.py), done, and said back. */
function bkLook(plan, small) {
  const was = { ...BK.is }, back = ["The one before", () => { bkSet(was); crSay("As it was", ""); }];
  if (plan.reset) { bkSet({ ...BK_BASE }); return crSay("The background as it was made", small, [back]); }
  if (plan.random) { const any = (l) => l[Math.floor(Math.random() * l.length)], scenes = BK_SCENES.filter(([k]) => k !== BK.is.scene && k !== "plain"); plan = { scene: any(scenes)[0], shape: any(BK_SHAPES)[0], colors: any(BK_SETS)[1], spin: Math.random() < .4 }; }
  const to = {}, told = [];
  if (plan.scene) { to.scene = plan.scene; if (plan.scene !== "plain" && was.scene === "plain") to.glow = Math.max(1, was.glow); if (was.soft || !was.colors) to.colors = null; told.push(BK_NAMES[plan.scene]); }
  if (plan.shape) { to.shape = plan.shape; told.push(BK_NAMES[plan.shape]); }
  if (plan.colors && (!plan.soft || !was.colors || was.soft)) { to.colors = plan.colors; to.soft = !!plan.soft; if (!plan.soft) told.push(plan.colors.length > 1 ? "new colours" : "a new colour"); }
  if (plan.parts) to.parts = true;
  if (plan.speed) { to.speed = Math.max(.25, Math.min(4, was.speed * (plan.speed > 0 ? 1.7 : .55))); to.still = false; told.push(plan.speed > 0 ? "faster" : "slower"); }
  if (plan.glow && !plan.colors && !plan.scene) { to.glow = Math.max(.3, Math.min(2.2, was.glow * (plan.glow > 0 ? 1.4 : .65))); told.push(plan.glow > 0 ? "brighter" : "dimmer"); }
  if (plan.spin) { to.spin = was.spin && !plan.speed ? was.spin * -1 : 1; to.still = false; told.push("spinning"); }
  if (plan.still) { to.still = true; to.spin = 0; told.push("standing still"); }
  bkSet(to); return crSay(`Background: ${told.join(", ").toLowerCase() || "changed"}`, small, [["Another", () => crDo({ do: "look", plan: { random: true } })], back]);
}
function bkMark() { const p = $("#pop.bk-pop:not([hidden])"); if (!p) return; for (const b of $$("button[data-k]", p)) { const v = BK.is[b.dataset.k], on = b.dataset.k === "colors" ? JSON.stringify(v || null) === b.dataset.v : v === b.dataset.v; b.ariaPressed = on; b.classList.toggle("on", on); } }
/** The Look button's panel: everything that can be said, to press. */
function bkPanel(from) {
  const row = (name, some) => { const d = el("div", "bk-row"); d.append(el("small", "", name)); const list = el("div"); list.append(...some); d.append(list); return d; }, pick = (k, v, label, cls = "") => { const b = btn(label, `bk-b ${cls}`, () => bkSet({ [k]: v, ...(k === "scene" && BK.is.soft ? { colors: null } : {}), ...(k === "colors" ? { soft: false } : {}) })); b.dataset.k = k; b.dataset.v = k === "colors" ? JSON.stringify(v) : v; return b; };
  const sets = [["Its own", null], ...BK_SETS].map(([n, c]) => { const b = pick("colors", c, c ? "" : "Own", "bk-c"); b.ariaLabel = b.title = n; if (c) b.style.background = `linear-gradient(90deg, ${c.join(", ")})`; return b; }), own = el("input"); own.type = "color"; own.title = own.ariaLabel = "Your own colour"; own.value = (BK.is.colors || ["#ff8a3d"])[0]; own.className = "bk-own"; own.oninput = () => bkSet({ colors: [own.value], soft: false }, true);
  const dial = (name, k, lo, hi) => { const l = el("label", "bk-dial"), i = el("input"); i.type = "range"; i.min = lo; i.max = hi; i.step = .05; i.value = BK.is[k]; i.oninput = () => bkSet({ [k]: +i.value, ...(k === "glow" ? {} : { still: false }) }, true); l.append(el("span", "", name), i); return l; };
  const parts = btn("Notes match", "bk-b", () => { bkSet({ parts: !BK.is.parts }); parts.ariaPressed = BK.is.parts; parts.classList.toggle("on", BK.is.parts); }, "The parts take the background's colours instead of their own"); parts.ariaPressed = BK.is.parts; parts.classList.toggle("on", BK.is.parts);
  const low = el("div", "bk-low"); low.append(parts, btn("Surprise me", "bk-b", () => crDo({ do: "look", plan: { random: true } })), btn("Reset", "bk-b", () => { bkSet({ ...BK_BASE }); bkPanel(from); }));
  openPop(from, [row("Place", BK_SCENES.map(([v, n]) => pick("scene", v, n))), row("Shape", BK_SHAPES.map(([v, n]) => pick("shape", v, n))), row("Colours", [...sets, own]), dial("Speed", "speed", .25, 4), dial("Brightness", "glow", .3, 2.2), dial("Spin", "spin", -2, 2), low], "bk-pop"); bkMark();
}
function bkButton() { const b = btn("", "h3d-look", () => bkPanel(b), "The background: places, shapes and colours. Or say “show me the ocean”"); b.id = "cr-look"; b.innerHTML = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="8.5"/><circle cx="12" cy="12" r="4.2"/><path d="M12 3.5v4.3M12 16.2v4.3M3.5 12h4.3M16.2 12h4.3"/></svg><span>Look</span>'; return b; }
