// FL's own plugins, drawn the way FL lays them out: classic-looks.js says what goes where, this
// draws it. Every control is a real one: hosted.js turns the knob here, in the song and in FL.
"use strict";

const CL_SKIP = /^<?reserved|^<Reserved|Aftertouch$|^Not Used$|---$/;
const CL_SHORT = [[/ (time scale|level offset|time)$/i, ""], [/^Attack$/i, "ATT"], [/^Decay$/i, "DEC"], [/^Sustain$/i, "SUS"], [/^Release$/i, "REL"], [/ \(phase\)/i, ""], [/frequency/i, "freq"], [/resonance/i, "res"], [/ \/ /g, "/"], [/modulation/i, "mod"], [/envelope/i, "env"], [/feedback/i, "fdbk"], [/amount$/i, "amt"], [/panning/i, "pan"], [/volume/i, "vol"], [/tension/i, "tns"]];
const clShort = (n) => CL_SHORT.reduce((s, [a, b]) => s.replace(a, b), n.trim()).trim() || n;
const clLook = (f) => CL_LOOKS[f.plug] || (CL_NONE[f.plug] ? "slate #ffa62b" : "");

/** Text to pages of rows of sections (cached). */
const CL_READ = new Map();
function clRead(key, text) {
  if (CL_READ.has(key)) return CL_READ.get(key); const [first, ...lines] = text.split("\n"), [skin, c, c2] = first.split(" "), out = { skin, c, c2: c2 || c, all: [], pages: [] }; let rows = out.all;
  for (const line of lines) {
    if (line.startsWith("= ")) { const [name, from] = line.slice(2).split(/ @/), page = { name: name.trim(), rows: [], from }; out.pages.push(page); rows = page.rows; continue; }
    rows.push(line.split(" | ").map((part) => {
      if (part.startsWith("!")) return { title: "", wide: 2, items: part.split(" "), art: true };
      const m = /^([^:!]*?)(\*\d)?(\+)?: ?(.*)$/.exec(part) || [0, "", "", "", part], wide = m[2] ? +m[2][1] : 0; return { title: m[1].trim(), wide, down: !!m[3], items: m[4].trim().split(/ (?![^(]*\))/) };
    }));
  }
  if (!out.pages.length) out.pages.push({ name: "", rows: [] }); CL_READ.set(key, out); return out;
}

/** The places a list can stand in, from FL's words at eleven places along the knob. */
function clChoices(p, given) {
  if (given) { const t = given.split("/"); return t.map((n, i) => ({ t: n.replace(/_/g, " "), v: t.length > 1 ? i / (t.length - 1) : 0 })); }
  if (!p.words) return null; const runs = []; p.words.forEach((w, i) => { const last = runs.at(-1); if (last && last.t === w) last.b = i; else runs.push({ t: w, a: i, b: i }); });
  return runs.length > 1 && runs.length <= 9 && new Set(runs.map(r => r.t)).size === runs.length ? runs.map(r => ({ t: r.t, v: r.a === 0 ? 0 : r.b === 10 ? 1 : (r.a + r.b) / 20 })) : null;
}
function clControl(f, kind, i, label, given) {
  const p = f.params[i]; if (!p) return null; f.placed.add(i); const live = (v) => { hzTurn(f, p, v); f.moved = true; }, done = (v) => { hzTurn(f, p, v, true); f.moved = true; }, name = label ?? clShort(p.name), many = kind === "o" ? clChoices(p, given) : null;
  let n;
  if (kind === "t") {
    n = btn("", "cl-t", () => { p.value = p.value > .5 ? 0 : 1; show(); done(p.value); squash(n); }); n.append(el("i"), el("span", "", name)); const show = () => { n.classList.toggle("on", p.value > .5); n.ariaPressed = p.value > .5; };
    n.set = (v) => { p.value = v; show(); }; n.told = () => {}; show();
  } else if (many) {
    n = el("div", "cl-o"); n.append(el("small", "", name)); n.role = "radiogroup"; n.ariaLabel = p.name; const near = () => many.reduce((a, b) => (Math.abs(b.v - p.value) < Math.abs(a.v - p.value) ? b : a));
    const show = () => { const on = near(); for (const b of n.querySelectorAll("button")) { b.classList.toggle("on", b.c === on); b.ariaPressed = b.c === on; } };
    for (const c of many) { const b = btn("", "", () => { p.value = c.v; show(); done(c.v); }); b.c = c; b.append(el("i"), el("span", "", c.t)); n.append(b); }
    n.classList.toggle("long", many.length > 5); n.set = (v) => { p.value = v; show(); }; n.told = () => {}; show();
  } else {
    n = hzKnob(p, live, done); n.classList.add("cl-" + ({ K: "K", s: "s", n: "n", c: "c" }[kind] || "k")); const s = $("span", n); if (s) s.textContent = name;
    if (kind === "c") { const bar = el("em"); n.append(bar); n.classList.toggle("bare", !p.words); }
  }
  n.dataset.tip = p.name; if (kind !== "t" && !many) n.title = `${p.name}. ${n.title}`; else n.title = p.name; f.knobs.set(p.param, n); return n;
}
const clAt = (f, i, miss = 0) => (i >= 0 && f.params[i] ? f.params[i].value : miss);

// ── what is drawn ────────────────────────────────────────────────────────
/** A canvas that is drawn again when something it shows has moved (`still`), or all the time. */
function clCanvas(f, cls, draw, live) {
  const cv = el("canvas", "cl-art " + cls); let was = ""; f.draws.push((t, c, c2) => {
    const w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return; const key = live ? "" : `${w}x${h}${c}` + draw.length + f.params.map(p => p.value).join(); if (!live && key === was) return; was = key;
    const g = sizeCanvas(cv, w, h); g.clearRect(0, 0, w, h); draw(g, w, h, c, c2, t);
  }); return cv;
}
function clGrid(g, w, h, nx, ny) { g.strokeStyle = "#ffffff12"; g.lineWidth = 1; g.beginPath(); for (let i = 1; i < nx; i++) { const x = Math.round(i / nx * w) + .5; g.moveTo(x, 0); g.lineTo(x, h); } for (let i = 1; i < ny; i++) { const y = Math.round(i / ny * h) + .5; g.moveTo(0, y); g.lineTo(w, y); } g.stroke(); }
function clLine(g, pts, w, h, c, fill) {
  g.beginPath(); pts.forEach(([x, y], i) => (i ? g.lineTo(x, y) : g.moveTo(x, y))); g.strokeStyle = c; g.lineWidth = 2; g.lineJoin = "round"; g.stroke();
  if (fill) { g.lineTo(pts.at(-1)[0], h); g.lineTo(pts[0][0], h); g.closePath(); g.globalAlpha = .2; g.fillStyle = c; g.fill(); g.globalAlpha = 1; }
}
/** Drag on a canvas: `to(x, y, last)` in parts of it, y up. */
function clDrag(cv, to) {
  cv.classList.add("grab"); cv.onpointerdown = (e) => { e.preventDefault(); cv.setPointerCapture(e.pointerId); const r = cv.getBoundingClientRect(), go = (ev, last) => to(Math.max(0, Math.min(.9999, (ev.clientX - r.left) / r.width)), Math.max(0, Math.min(1, 1 - (ev.clientY - r.top) / r.height)), last, e.button === 2); go(e); cv.onpointermove = (ev) => go(ev); cv.onpointerup = cv.onpointercancel = (ev) => { go(ev, true); cv.onpointermove = cv.onpointerup = cv.onpointercancel = null; }; };
}
function clPut(f, i, v, last) { const p = f.params[i]; if (!p) return; const n = f.knobs.get(p.param); if (n) n.set(v); f.sent = f.sentTo === p ? f.sent : 0; f.sentTo = p; hzTurn(f, p, v, last); f.moved = true; if (n) n.told(v, p.words ? hzWords(p.words, v) : Math.round(v * 100) + "%"); }
/** Many values as bars to paint: the last one of a stroke is kept, and every one that was passed. */
function clPaint(f, list, cls, names) {
  const cv = clCanvas(f, "bars " + cls, (g, w, h, c) => { const n = list().length, b = w / n; clGrid(g, w, h, n, 4); list().forEach((i, k) => { const v = clAt(f, i), y = h - v * h; g.fillStyle = c; g.globalAlpha = .22; g.fillRect(k * b + 1, y, b - 2, h - y); g.globalAlpha = 1; g.fillRect(k * b + 1, Math.min(h - 3, y), b - 2, 3); if (names && b > 20) { g.fillStyle = "#ffffff70"; g.font = "9px system-ui"; g.textAlign = "center"; g.fillText(names[k] || k + 1, k * b + b / 2, h - 4); } }); });
  let seen = new Set(), was = -1; clDrag(cv, (x, y, last) => { const l = list(), k = Math.floor(x * l.length); if (was >= 0 && was !== k) clPut(f, l[was], clAt(f, l[was]), true); was = k; clPut(f, l[k], y, last); seen.add(k); if (last) { was = -1; seen = new Set(); } }); return cv;
}
const CL_ART = {
  wave: (f) => clCanvas(f, "wave", (g, w, h, c) => { clGrid(g, w, h, 8, 4); g.strokeStyle = c; for (const [lw, a] of [[5, .15], [1.5, 1]]) { g.lineWidth = lw; g.globalAlpha = a; g.beginPath(); for (let i = 0; i < 256; i++) { const x = i / 255 * w, y = h / 2 - f.wave[i * 2] * h * .48; i ? g.lineTo(x, y) : g.moveTo(x, y); } g.stroke(); } g.globalAlpha = 1; }, true),
  env: (f, a, d, s, r) => clCanvas(f, "env", (g, w, h, c) => { clGrid(g, w, h, 6, 3); const A = clAt(f, a), D = clAt(f, d), S = s < 0 ? 0 : clAt(f, s), R = clAt(f, r), u = w / 3.6, x1 = A * u + 2, x2 = x1 + D * u + 2, x3 = s < 0 ? x2 : x2 + u * .5, y = h - 3 - S * (h - 8), curve = (x0, y0, xe, ye) => Array.from({ length: 9 }, (_, i) => { const q = (i + 1) / 9; return [x0 + (xe - x0) * q, y0 + (ye - y0) * (1 - (1 - q) ** 2)]; }); clLine(g, [[1, h - 3], [x1, 5], ...curve(x1, 5, x2, y), [x3, y], ...curve(x3, y, x3 + R * u + 2, h - 3)], w, h, c, true); }),
  bars: (f, a, n) => clPaint(f, () => Array.from({ length: n }, (_, i) => a + i), "", null),
  steps: (f, a, n) => { const box = el("div", "cl-steps"); for (let i = 0; i < n; i++) { f.placed.add(a + i); const b = clControl(f, "t", a + i, `${i + 1}`); if (b) box.append(b); } return box; },
  matrix: (f, a, rows, cols) => { const box = el("div", "cl-matrix"); box.style.setProperty("--n", cols + 1); box.append(el("i")); for (let c = 0; c < cols; c++) box.append(el("b", "", `${c + 1}`)); for (let r = 0; r < rows; r++) { box.append(el("b", "", `${r + 1}`)); for (let c = 0; c < cols; c++) { const k = clControl(f, "k", a + r * cols + c, ""); if (k) box.append(k); } } return box; },
  clip: (f, a, b) => clCanvas(f, "clip", (g, w, h, c) => { clGrid(g, w, h, 4, 4); const push = .4 + clAt(f, a) * 5, thr = .15 + clAt(f, b, 1) * .85, pts = []; for (let i = 0; i <= 80; i++) { const x = i / 40 - 1, y = Math.max(-1, Math.min(1, thr * Math.tanh(x * push / thr))); pts.push([(x + 1) / 2 * w, h / 2 - y * h * .46]); } g.strokeStyle = "#ffffff28"; g.beginPath(); g.moveTo(0, h); g.lineTo(w, 0); g.stroke(); clLine(g, pts, w, h, c); }),
  comp: (f) => clCanvas(f, "comp", (g, w, h, c) => { clGrid(g, w, h, 4, 4); const at = { LOW: 11, MID: 24, HIGH: 37 }[f.page?.name] || 50, thr = .25 + clAt(f, at, .5) * .5, top = thr + (clAt(f, at + 1, .5)) * (1 - thr) * .5; clLine(g, [[0, h], [thr * w, h - thr * h], [w, h - top * h]], w, h, c, true); g.fillStyle = c; g.beginPath(); g.arc(thr * w, h - thr * h, 4, 0, 7); g.fill(); }),
  taps: (f, t, fb) => clCanvas(f, "taps", (g, w, h, c) => { clGrid(g, w, h, 8, 2); const gap = .04 + clAt(f, t) * .3, k = .2 + clAt(f, fb) * .75; for (let i = 0, v = 1; i * gap < 1 && v > .03; i++, v *= k) { g.fillStyle = c; g.globalAlpha = .35 + v * .65; g.fillRect(4 + i * gap * (w - 8), h - v * (h - 6), Math.max(2, w * .012), v * (h - 6)); } g.globalAlpha = 1; }),
  room: (f, s, d, t) => clCanvas(f, "room", (g, w, h, c) => { const k = .28 + clAt(f, s) * .62, bw = w * .42 * k + 14, bh = h * .4 * k + 8, x = w / 2, y = h / 2, q = .45; g.strokeStyle = c; g.lineWidth = 1.6; g.strokeRect(x - bw, y - bh, bw * 2, bh * 2); g.globalAlpha = .55; g.strokeRect(x - bw * q, y - bh * q, bw * 2 * q, bh * 2 * q); for (const [a, b] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) { g.beginPath(); g.moveTo(x + a * bw, y + b * bh); g.lineTo(x + a * bw * q, y + b * bh * q); g.stroke(); } const n = 4 + Math.round(clAt(f, d) * 26), last = clAt(f, t); g.fillStyle = c; for (let i = 0; i < n; i++) { const a = i * 2.4, r = Math.sqrt((i + 1) / n); g.globalAlpha = .15 + last * .75 * (1 - r * .6); g.beginPath(); g.arc(x + Math.cos(a) * bw * r * .92, y + Math.sin(a) * bh * r * .88, 1.6, 0, 7); g.fill(); } g.globalAlpha = 1; }),
  split: (f, a, b) => clCanvas(f, "split", (g, w, h) => { clGrid(g, w, h, 10, 4); const lo = .12 + clAt(f, a) * .42, hi = Math.max(lo + .06, .3 + clAt(f, b) * .62), s = .07, top = h * .3; for (const [c, x0, x1] of [["#ff5d6a", -1, lo], ["#ffd84d", lo, hi], ["#a6f04f", hi, 2]]) { const pts = []; for (let i = 0; i <= 90; i++) { const x = i / 90, up = 1 / (1 + Math.exp(-(x - x0) / s * 4)), dn = 1 / (1 + Math.exp((x - x1) / s * 4)); pts.push([x * w, h - up * dn * (h - top)]); } clLine(g, pts, w, h, c, true); } }),
  xy: (f, a, b) => { const cv = clCanvas(f, "xy", (g, w, h, c) => { clGrid(g, w, h, 4, 4); const x = clAt(f, a, .5) * w, y = h - clAt(f, b, .5) * h; g.strokeStyle = c + "66"; g.beginPath(); g.moveTo(x, 0); g.lineTo(x, h); g.moveTo(0, y); g.lineTo(w, y); g.stroke(); g.fillStyle = c; g.shadowColor = c; g.shadowBlur = 12; g.beginPath(); g.arc(x, y, 6, 0, 7); g.fill(); g.shadowBlur = 0; }); clDrag(cv, (x, y, last) => { clPut(f, a, x, last); clPut(f, b, y, last); }); return cv; },
  say: (f, i) => { const n = el("div", "cl-say"); f.draws.push(() => { const p = f.params[i], node = f.knobs.get(p.param), t = p.words ? hzWords(p.words, p.value) : node ? $("b", node)?.textContent || "" : ""; if (n.textContent !== t) n.textContent = t; }); return n; },
  disc: (f, pos, speed) => { let turn = 0, was = 0; const cv = clCanvas(f, "disc", (g, w, h, c, c2, t) => { const r = Math.min(w, h) * .47, x = w / 2, y = h / 2; turn += Math.min(.1, (t - was) / 1000) * (f.level > .01 ? 3.4 : .25); was = t; g.fillStyle = "#0b0c0e"; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); g.strokeStyle = "#ffffff14"; g.lineWidth = 1; for (let q = .42; q < .97; q += .055) { g.beginPath(); g.arc(x, y, r * q, 0, 7); g.stroke(); } for (const a of [0, Math.PI]) { g.fillStyle = "#ffffff12"; g.beginPath(); g.moveTo(x, y); g.arc(x, y, r * .97, turn + a, turn + a + .5); g.fill(); } g.fillStyle = c; g.beginPath(); g.arc(x, y, r * .3, 0, 7); g.fill(); g.strokeStyle = "#0008"; g.lineWidth = 3; g.beginPath(); g.moveTo(x, y); g.lineTo(x + Math.cos(turn) * r * .28, y + Math.sin(turn) * r * .28); g.stroke(); g.fillStyle = "#000"; g.beginPath(); g.arc(x, y, r * .03, 0, 7); g.fill(); }, true); clDrag(cv, (x, y, last) => clPut(f, pos, x, last)); return cv; },
  keys: (f, a) => { const box = el("div", "cl-notes"); "C C# D D# E F F# G G# A A# B".split(" ").forEach((n, i) => { const k = clControl(f, "t", a + i, n); if (k) { k.classList.toggle("black", n.length > 1); k.title = `${n}: lit is left out of the correction`; box.append(k); } }); return box; },
  pads: (f, n) => clPads(f, n, ["Side stick", "Closed hat", "Tambourine", "Kick", "Open hat", "Pedal hat", "Snare 2", "Snare", "Floor tom", "Low tom", "Mid tom", "High tom", "Ride bell", "Ride", "Crash 2", "Crash"], [37, 42, 54, 36, 46, 44, 40, 38, 41, 45, 47, 50, 53, 51, 57, 49], null),
  chans: (f, n) => clPads(f, n, "Bassdrum,Snare L,HH L,HH 2,Crash,Hi tom,Snare R,HH R,9,10,11,12,13,14,15,16".split(","), Array.from({ length: n }, (_, i) => 60 + i), (i) => { f.chan = i; clFill(f); }),
  slots: (f, a, b) => {
    const box = el("div", "cl-slots"); for (const [i, title] of [[a, "Time"], [b, "Volume"]]) {
      const p = f.params[i]; f.placed.add(i); const one = el("section"), grid = el("div"), art = clCanvas(f, "gb", (g, w, h, c, c2) => { clGrid(g, w, h, 16, 4); const k = Math.round(clAt(f, i) * 35), ink = i === a ? c2 : c, pts = []; for (let s = 0; s <= 128; s++) { const x = s / 128, v = k === 0 ? 1 : clSlot(k, x, i === a); pts.push([x * w, h - 4 - v * (h - 10)]); } clLine(g, pts, w, h, ink, true); });
      const cells = Array.from({ length: 36 }, (_, k) => { const c = btn(k ? `${k}` : "–", "", () => { clPut(f, i, k / 35, true); }, k ? `${title} slot ${k + 1}${p.words && k % 3.5 === 0 ? ": " + p.words[k / 3.5] : ""}` : `${title}: empty`); grid.append(c); return c; });
      f.draws.push(() => { const k = Math.round(clAt(f, i) * 35); cells.forEach((c, n) => c.classList.toggle("on", n === k)); }); f.knobs.set(p.param, { set: (v) => { p.value = v; }, told: () => {}, classList: { contains: () => false } }); one.append(el("h6", "", title), art, grid); box.append(one);
    } return box;
  },
  banks: (f) => {
    const all = new Map(), kinds = []; f.params.forEach((p, i) => { const m = /^Bank (\d+) - (.+?) - band (\d+)$/i.exec(p.name); if (!m) return; f.placed.add(i); const kind = m[2].trim(); if (!kinds.includes(kind)) kinds.push(kind); (all.get(kind + m[1]) || all.set(kind + m[1], []).get(kind + m[1])).push(i); });
    const nums = [...new Set([...all.keys()].map(k => +/\d+$/.exec(k)[0]))]; f.bank ??= nums[0]; f.kind ??= kinds[0]; const box = el("div", "cl-banks"), bar = el("div", "cl-tabs"), list = () => all.get(f.kind + f.bank) || [];
    const mark = () => { bar.replaceChildren(...kinds.map(k => btn(k.toUpperCase(), k === f.kind ? "on" : "", () => { f.kind = k; mark(); f.moved = true; })), el("i"), ...nums.map(n => btn(`${n || nums.length}`, n === f.bank ? "on" : "", () => { f.bank = n; mark(); }, `Bank ${n}`))); f.again = (f.again || 0) + 1; };
    box.append(clPaint(f, list, "tall", null), bar); mark(); return box;
  },
  eq: (f) => { const at = el("div", "cl-eq"); f.eqAt = at; return at; },
};
/** What a slot of Gross Beat does over a bar, roughly: FL doesn't say its shapes, so it is a sketch. */
function clSlot(k, x, time) { const beat = (x * [1, 2, 4, 8, 3, 6, 16][k % 7]) % 1; if (time) return k < 8 ? 1 - ((x * (1 + k % 4)) % 1) * .5 : k < 20 ? (beat < .5 ? 1 : .5 + beat * .4) : 1 - Math.abs(Math.sin(x * Math.PI * (k % 5 + 1))) * .6; return k < 12 ? (beat < .55 ? 1 : 0) : k < 24 ? Math.min(1, beat * 1.6) ** 1.5 : 1 - beat; }
function clPads(f, n, names, notes, pick) {
  const box = el("div", "cl-pads"), on = f.chan || 0; for (let i = 0; i < n; i++) { const b = btn("", pick && i === on ? "on" : "", null, names[i] || `Pad ${i + 1}`); b.style.setProperty("--h", `${(i * 47) % 360}`); b.append(el("b", "", pick ? `${i + 1}` : ""), el("span", "", names[i] || `${i + 1}`)); b.onpointerdown = () => { if (f.key) f.key(notes[i], 110); squash(b); if (pick && i !== (f.chan || 0)) setTimeout(() => pick(i), 60); }; b.onpointerup = b.onpointerleave = () => {}; box.append(b); } return box;
}

// ── the face ─────────────────────────────────────────────────────────────
function clSection(f, s) {
  const box = el("section", "cl-sec" + (s.down ? " down" : "") + (s.art ? " art" : "")), body = el("div"); let n = 0; if (s.title) box.append(el("h5", "", s.title));
  for (const item of s.items) {
    if (!item) continue; const a = /^!(\w+)(?:\(([^)]*)\))?$/.exec(item); if (a) { body.append(CL_ART[a[1]](f, ...(a[2] ? a[2].split(",").map(Number) : []))); n += 2; continue; }
    const m = /^([kKstnoc])(\d+)(?:-(\d+))?(?::([^(]*))?(?:\((.*)\))?$/.exec(item); if (!m) continue;
    for (let i = +m[2]; i <= +(m[3] || m[2]); i++) { const c = clControl(f, m[1], i, m[4] ? m[4].replace(/_/g, " ") : m[3] ? `${i - m[2] + 1}` : undefined, m[5]); if (c) { body.append(c); n += m[1] === "K" ? 1.6 : m[1] === "s" ? .75 : c.classList.contains("cl-o") ? 1.5 : m[1] === "t" ? .8 + (c.textContent.length > 5 ? c.textContent.length * .09 : 0) : 1; } }
  }
  box.style.flexGrow = Math.max(1.2, s.down ? 1.5 : n, s.wide * (s.art ? 2 : 1)); box.append(body); return [box, s.down ? 1.5 : Math.max(1.2, n)];
}
/** Every knob of a list, by the groups in its names; four of an envelope get their curve. */
function clAuto(f, list, cut) {
  const groups = new Map(); for (const i of list) { const rest = f.params[i].name.replace(cut, "").replace(/^[\s:-]+/, ""), m = /^(.*) - (.+)$/.exec(rest); const g = m ? m[1] : ""; (groups.get(g) || groups.set(g, []).get(g)).push([i, m ? m[2] : rest]); }
  if (groups.get("")?.length > 12) { const loose = groups.get(""), by = new Map(); for (const it of loose) { const w = it[1].split(/[\s:]/)[0]; (by.get(w) || by.set(w, []).get(w)).push(it); } groups.delete(""); for (const [w, l] of by) { const k = l.length > 1 ? w : "Main"; const to = groups.get(k) || groups.set(k, []).get(k); for (const [i, n] of l) to.push([i, l.length > 1 ? n.slice(w.length).replace(/^[\s:]+/, "") || n : n]); } }
  const out = []; for (const [name, l] of groups) {
    const box = el("section", "cl-sec"), body = el("div"), find = (w) => (l.find(([, n]) => new RegExp("^" + w, "i").test(n)) || [-1])[0], e = ["att|atk", "dec", "sus", "rel"].map(find); if (name) box.append(el("h5", "", name));
    if (e.every(x => x >= 0)) body.append(CL_ART.env(f, ...e));
    for (const [i, n] of l) { const w = f.params[i].words, two = /\b(on|enable|mute|solo|bypass|sync|retrig|loop|use envelope|invert|active|play)\b/i.test(n) && !/time|amount|level|speed/i.test(n) || (w && new Set(w).size === 2); const c = clControl(f, two ? "t" : e.includes(i) ? "s" : "k", i, clShort(n)); if (c) body.append(c); }
    box.style.flexGrow = Math.min(12, l.length); box.append(body); out.push(box);
  } return out;
}
const clTabs = (list, on, pick) => { const bar = el("div", "cl-tabs"); bar.append(...list.map((t, i) => btn(t, i === on ? "on" : "", () => pick(i)))); return bar; };
/** Draw the page that is open. */
function clFill(f) {
  const look = f.look, root = f.cl; f.draws = []; f.placed = new Set(); f.knobs.clear(); f.curve = f.eqAt = null; root.replaceChildren(); let most = 1, rows = 0; f.moved = true;
  const free = clMore(f), pages = free.length && look.pages.every(p => p.from === undefined || !/^\s*$/.test(p.from)) ? [...look.pages, { name: look.pages[0].name ? "MORE" : "MORE", rows: [], list: free }] : look.pages;
  if (pages.length > 1 && !pages[0].name) pages[0] = { ...pages[0], name: "PLUGIN" }; f.tab = Math.min(f.tab || 0, pages.length - 1); const page = f.page = pages[f.tab], add = (row) => { const line = el("div", "cl-row"); let n = 0; for (const s of row) { const [b, k] = clSection(f, s); line.append(b); n += k; } if (row.every(s => s.art)) line.classList.add("art"); most = Math.max(most, n); rows += row.some(s => s.down) ? 1.8 : row.every(s => s.art) ? 1.3 : 1; root.append(line); };
  if (pages.length > 1) root.append(clTabs(pages.map(p => p.name), f.tab, (i) => { f.tab = i; clFill(f); spring(root.lastElementChild, [{ opacity: 0, transform: "translateY(8px)" }, { opacity: 1, transform: "none" }], { ms: 320 }); }));
  look.all.forEach(add); page.rows.forEach(add); let flow = null;
  if (page.list) flow = clAuto(f, page.list, /^$/);
  else if (page.from === "@") {
    const kinds = ["Panning", "Volume", "Filter cutoff", "Filter resonance", "Pitch"]; f.ins ??= 1; const start = new RegExp(`^${kinds[f.ins]} (envelope|LFO) - `), list = f.params.map((p, i) => i).filter(i => start.test(f.params[i].name)); root.append(clTabs(["PAN", "VOL", "CUT", "RES", "PITCH"], f.ins, (i) => { f.ins = i; clFill(f); })); flow = clAuto(f, list, new RegExp(`^${kinds[f.ins]} `));
  } else if (page.from !== undefined) {
    const want = page.from.trim(), pre = want === "Ch.*" ? `Ch.${f.chan || 0}:` : want.replace(/\*$/, ""), list = f.params.map((p, i) => i).filter(i => !f.placed.has(i) && !CL_SKIP.test(f.params[i].name) && (want === "FX*" ? /^(Fx|Flang|Chor|Rev|Delay|LoFi|Phas)\d/.test(f.params[i].name) : f.params[i].name.startsWith(pre))); flow = clAuto(f, list, want === "FX*" ? /^$/ : new RegExp("^" + pre.replace(/[.*+?^${}()|[\]\\#]/g, "\\$&")));
  }
  if (flow) { const box = el("div", "cl-flow"); box.append(...flow); root.append(box); const n = box.querySelectorAll(".ly-knob").length; root.style.setProperty("--k", n > 28 ? "4.3cqw" : n > 14 ? "5.2cqw" : "6.6cqw"); }
  else {
    const high = 47 / Math.max(1, rows), big = root.querySelector(".cl-K") ? 1.5 : 1; root.style.setProperty("--k", `${Math.max(2.6, Math.min(7.2 / Math.sqrt(big), 80 / most, (high - 4.6) / big)).toFixed(2)}cqw`);
    for (const d of root.querySelectorAll(".cl-sec.down")) d.style.setProperty("--k", `${Math.max(2.4, Math.min(5.4, high * 1.8 / d.lastElementChild.childElementCount - 3)).toFixed(2)}cqw`);
  }
  root.classList.toggle("flowing", !!flow); root.classList.toggle("few", !flow && rows <= 2); if (CL_NONE[f.plug]) root.append(el("p", "cl-none", `FL lets no other program turn this one's controls. ${CL_NONE[f.plug]}`));
  if (f.eqAt) { hzCurveOn(f); if (f.curve) f.eqAt.append(f.curve); }
}
/** What the look leaves out goes on a page of its own: nothing is lost. */
function clMore(f) {
  if (f.rest) return f.rest; const all = new Set(), text = clLook(f), pre = []; for (const m of text.matchAll(/(?:^|[\s(])[kKstnoc](\d+)(?:-(\d+))?(?=[:\s]|$)/gm)) for (let i = +m[1]; i <= +(m[2] || m[1]); i++) all.add(i);
  for (const m of text.matchAll(/!steps\((\d+),(\d+)\)|!bars\((\d+),(\d+)\)/g)) for (let i = 0; i < +(m[2] || m[4]); i++) all.add(+(m[1] || m[3]) + i); for (const m of text.matchAll(/!matrix\((\d+),(\d+),(\d+)\)/g)) for (let i = 0; i < m[2] * m[3]; i++) all.add(+m[1] + i);
  for (const m of text.matchAll(/!keys\((\d+)\)/g)) for (let i = 0; i < 12; i++) all.add(+m[1] + i); for (const m of text.matchAll(/!(?:slots|xy|disc)\((\d+),(\d+)\)/g)) { all.add(+m[1]); all.add(+m[2]); }
  for (const m of text.matchAll(/^= .*? @(.+)$/gm)) pre.push(m[1].trim()); const ins = pre.includes("@");
  return (f.rest = f.params.map((p, i) => i).filter(i => { const n = f.params[i].name; return !all.has(i) && !CL_SKIP.test(n) && !(/^Bank \d+ - /.test(n) && /!banks/.test(text)) && !(ins && /^(Panning|Volume|Filter cutoff|Filter resonance|Pitch) (envelope|LFO) - /.test(n)) && !pre.some(x => (x === "FX*" ? /^(Fx|Flang|Chor|Rev|Delay|LoFi|Phas)\d/.test(n) : x === "Ch.*" ? /^Ch\.\d+:/.test(n) : x !== "@" && x && n.startsWith(x))); }));
}
/** Give a panel of FL's own plugin its own face, if we know how it is laid out. */
function clFace(f) {
  const text = clLook(f); if (!text) return false; f.look = clRead(f.plug, text); f.cl = el("div", `cl cl-${f.look.skin}`); f.cl.style.setProperty("--c", f.look.c); f.cl.style.setProperty("--c2", f.look.c2); f.el.classList.add("classic"); f.grid.hidden = true; f.find.hidden = true; f.grid.before(f.cl); f.rest = null; clFill(f); return true;
}
/** One tick of its pictures. */
function clDraw(f, t) { for (const d of f.draws) d(t, f.look.c, f.look.c2); if (f.curve) hzCurve(f, f.look.c); f.level *= .94; }
/** Plugins FL gives no knobs for: their place in the chain, and what they do to the sound. */
function clNone(f) { f.plug = String(f.name || "").toLowerCase(); if (!CL_NONE[f.plug]) return false; f.params = []; f.more = null; clFace(f); f.small.textContent = "FL lets no other program turn it"; f.foot.textContent = ""; return true; }
/** What changed in FL (a page of knobs a second) or in the song (all of them). */
async function clNews(f) {
  const ask = `/plugins/params?index=${f.index}&slot=${f.slot}&start=`, r = await api("GET", ask + (f.next || 0), undefined, { quiet: true }), v = (await api("GET", ask + "0&all=true&light=true", undefined, { quiet: true })).values || {}; f.next = r.more || 0;
  const all = f.params.filter(p => v[p.param] !== undefined && Math.abs(v[p.param] - p.value) > 1e-4).map(p => ({ param: p.param, value: v[p.param], text: p.words ? hzWords(p.words, v[p.param]) : Math.round(v[p.param] * 100) + "%" })); return [r, [...all, ...r.params.filter(q => !all.some(a => a.param === q.param))]];
}
