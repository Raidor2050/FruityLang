// One string and one peel, all the way down the page: they become what each part is about.
"use strict";
document.documentElement.classList.add("js");
const cv = document.getElementById("scene"), g = cv.getContext("2d"), calm = matchMedia("(prefers-reduced-motion: reduce)").matches, parts = [...document.querySelectorAll("section")], T = Math.PI * 2;
let W = 0, H = 0, mx = 0, my = 0, mxs = 0, mys = 0, at = 0; const began = performance.now() - (calm ? 5000 : 0);
const size = () => { const d = Math.min(1.75, devicePixelRatio || 1); W = innerWidth; H = innerHeight; cv.width = W * d; cv.height = H * d; g.setTransform(d, 0, 0, d, 0, 0); }; size(); addEventListener("resize", size); addEventListener("pointermove", (e) => { mx = e.clientX / W * 2 - 1; my = e.clientY / H * 2 - 1; });
const clamp = (x, a = 0, b = 1) => Math.max(a, Math.min(b, x)), mid = (x) => x < .5 ? 4 * x ** 3 : 1 - (2 - 2 * x) ** 3 / 2, out = (x) => 1 - (1 - x) ** 3, noise = (x) => Math.sin(x * 1.7) * Math.sin(x * 2.9 + 1) * Math.sin(x * .73 + 2);

// ── the drum machine ─────────────────────────────────────────────────────
const DR = [["Kick", "#ff8a3d", "x...x...x...x..."], ["Hat", "#ffd166", "..x...x...x...x."], ["Clap", "#57d3ff", "....x.......x..."]].map(([n, c, s]) => ({ n, c, on: [...s].map(x => x === "x") }));
const M = { on: false, step: -1, next: 0, t: 0, ac: null }, grid = document.getElementById("grid"), play = document.getElementById("play"), cells = [];
DR.forEach((d, r) => d.on.forEach((on, s) => { const b = document.createElement("button"); b.type = "button"; b.style.setProperty("--c", d.c); b.ariaPressed = on; b.ariaLabel = `${d.n}, step ${s + 1}`; b.onclick = () => { d.on[s] = !d.on[s]; b.ariaPressed = d.on[s]; if (d.on[s] && !M.on) { audio(); hit(r, M.ac.currentTime); } }; grid.append(b); cells.push(b); }));
const audio = () => { M.ac ||= new AudioContext(); M.ac.resume(); };
function hit(r, t) {
  const c = M.ac, a = c.createGain(); a.connect(c.destination);
  if (r === 0) { const o = c.createOscillator(); o.frequency.setValueAtTime(150, t); o.frequency.exponentialRampToValueAtTime(46, t + .11); a.gain.setValueAtTime(.7, t); a.gain.exponentialRampToValueAtTime(.001, t + .32); o.connect(a); o.start(t); o.stop(t + .33); return; }
  const long = r === 1 ? .05 : .17, b = c.createBuffer(1, c.sampleRate * long, c.sampleRate), x = b.getChannelData(0), s = c.createBufferSource(), f = c.createBiquadFilter(); for (let i = 0; i < x.length; i++) x[i] = Math.random() * 2 - 1; s.buffer = b; f.type = r === 1 ? "highpass" : "bandpass"; f.frequency.value = r === 1 ? 8000 : 1500; a.gain.setValueAtTime(r === 1 ? .16 : .42, t); a.gain.exponentialRampToValueAtTime(.001, t + long); s.connect(f).connect(a); s.start(t);
}
const STEP = 60 / 118 / 4;
function feed() { while (M.on && M.t < M.ac.currentTime + .1) { DR.forEach((d, r) => { if (d.on[M.next % 16]) hit(r, M.t); }); M.next++; M.t += STEP; } }
play.onclick = () => { audio(); M.on = !M.on; play.textContent = M.on ? "Stop" : "Play"; play.ariaPressed = M.on; if (M.on) { M.next = 0; M.t = M.ac.currentTime + .06; M.t0 = M.t; M.timer = setInterval(feed, 25); } else { clearInterval(M.timer); cells.forEach(c => c.classList.remove("now")); } };
document.addEventListener("visibilitychange", () => { if (document.hidden && M.on) play.click(); });

// ── what the string becomes: [x, y] for u from -1 to 1, and where the peel is ──
const narrow = () => W < 860, midX = (p) => narrow() ? W / 2 : p.classList.contains("left") ? W * .775 : p.classList.contains("right") ? W * .225 : W / 2, midY = () => narrow() ? H * .25 : H / 2, span = () => narrow() ? W * .4 : W * .165;
const saw = (x) => 2 * (x / T - Math.floor(x / T + .5));
const SHAPES = {
  peel: { peel: (p) => [W / 2, p.id === "get" ? H * .21 : H * .3, Math.min(78, H * (p.id === "get" ? .082 : .1))], at(u, t, x, y, R) { const a = Math.PI / 2 + u * Math.PI, r = R + 13 + (Math.sin(a * 7 + t * 3.1) + Math.sin(a * 4 - t * 2.3)) * 2.2; return [x + Math.cos(a) * r, y + Math.sin(a) * r]; } },
  voice: { peel: (p) => [midX(p) - span() * 1.12, midY(), 17], at(u, t, x, y, R, p) { const e = Math.cos(u * Math.PI / 2), talk = Math.abs(noise(t * 1.3 + u * 2)) * 2.3 + .12; return [midX(p) + u * span(), midY() + e * talk * Math.sin(u * 46 + t * 9) * H * .17]; } },
  ring: { peel: (p) => [midX(p), midY(), Math.min(70, W * .13)], at(u, t, x, y, R) { const a = Math.PI / 2 + u * Math.PI, r = R + 14 + Math.sin(a * 8 + t * 2) * 2; return [x + Math.cos(a) * r, y + Math.sin(a) * r]; } },
  wave: { peel: (p) => [midX(p) + span() * 1.05, midY() - H * .2, 24], at(u, t, x, y, R, p) { const a = u * 9.4 + t * 1.4, k = (t * .22) % 3, s = [Math.sin(a), saw(a), Math.tanh(Math.sin(a) * 7) * .8], i = Math.floor(k), f = mid(clamp((k - i - .6) / .4)); return [midX(p) + u * span() * 1.12, midY() + (s[i] * (1 - f) + s[(i + 1) % 3] * f) * H * .13 * Math.min(1, (1 - Math.abs(u)) * 7)]; } },
  hills: { peel: (p) => [midX(p) + Math.sin(performance.now() / 5200) * span() * .5, midY() - H * .1, 44], at(u, t, x, y, R, p) { return [midX(p) + u * span() * 1.15, midY() + H * .13 + (Math.sin(u * 5 + t * .5) + Math.sin(u * 11 - t * .8) * .45) * H * .055]; } },
  take: { peel: (p) => [midX(p) + (performance.now() / 3800 % 1 * 2 - 1) * span(), midY() + H * .2, 12], at(u, t, x, y, R, p) { const k = Math.round((u + 1) * 44), v = Math.abs(noise(k * .62)) * 2 + .05, e = Math.min(1, (1 - Math.abs(u)) * 5); return [midX(p) + u * span(), midY() + (k % 2 ? 1 : -1) * v * e * H * .15]; } },
  decks: { peel: (p) => { const a = performance.now() / 1700; return [midX(p) + Math.sin(a) * span() * .96, midY() + Math.sin(a) * Math.cos(a) * H * .3, 20]; }, at(u, t, x, y, R, p) { const a = u * Math.PI; return [midX(p) + Math.sin(a) * span() * .96, midY() + Math.sin(a) * Math.cos(a) * (H * .3 + Math.sin(t * 2 + a * 3) * 5)]; } },
  spine: { peel: (p) => [W * .96, H * (.16 + .68 * clamp((scrollY + H - p.offsetTop) / (p.offsetHeight + H))), narrow() ? 8 : 15], at(u, t) { return [W * .96 + Math.sin(u * 8 + t * 1.6) * (narrow() ? 3 : 9), H / 2 + u * H * .54]; } },
};
const shapeOf = (p) => SHAPES[p.dataset.shape];
/** Where the page is, as a section number with its fraction: a part holds, then turns into the next. */
function where() { const y = scrollY + H / 2; for (let i = 0; i < parts.length; i++) { const p = parts[i], end = p.offsetTop + p.offsetHeight; if (y < end || i === parts.length - 1) { const k = clamp((y - p.offsetTop) / p.offsetHeight); return i + (i === parts.length - 1 ? 0 : clamp((k - .62) / .38) * .5) - (i ? clamp((.38 - k) / .38) * .5 : 0); } } return 0; }

function peelAt(x, y, r) { const s = g.createRadialGradient(x - r * .32, y - r * .44, r * .05, x, y, r * 1.02); s.addColorStop(0, "#ffd0a3"); s.addColorStop(.42, "#ff8a3d"); s.addColorStop(1, "#d95a12"); g.fillStyle = s; g.beginPath(); g.arc(x, y, r, 0, T); g.fill(); }
function draw(now) {
  const t = (now - began) / 1000; mxs += (mx - mxs) * .05; mys += (my - mys) * .05; const want = where(); at += (want - at) * (calm ? 1 : .11); if (Math.abs(want - at) < .0004) at = want;
  const i = Math.floor(at + 1e-6), f = mid(clamp(at - i)), A = parts[i], B = parts[Math.min(parts.length - 1, i + 1)], a = shapeOf(A), b = shapeOf(B), pa = a.peel(A), pb = b.peel(B); g.clearRect(0, 0, W, H);
  const sway = narrow() ? 0 : 12, X = pa[0] + (pb[0] - pa[0]) * f + mxs * sway, Y = pa[1] + (pb[1] - pa[1]) * f + mys * sway * .7 - Math.sin(f * Math.PI) * 30, full = at < .5 ? clamp((t - 1.5) / .1) * (1 - Math.exp(-6 * Math.max(0, t - 1.5)) * Math.cos(11 * Math.max(0, t - 1.5))) : 1;
  let beat = Math.max(0, 1 - (t * 1.97 % 1) * 3); const drums = Math.max(A.dataset.shape === "ring" ? 1 - f : 0, B.dataset.shape === "ring" ? f : 0); let pos = t / STEP / 1 % 16;
  if (M.on) { pos = Math.max(0, (M.ac.currentTime - M.t0) / STEP) % 16; beat = Math.max(0, 1 - (pos % 4) / 1.6); const s = Math.floor(pos); if (s !== M.step) { M.step = s; cells.forEach((c, n) => c.classList.toggle("now", n % 16 === s)); } }
  const R = (pa[2] + (pb[2] - pa[2]) * f) * full, r = R * (1 + beat * .05);
  if (R > 1) { const q = R * 4.4 + 40, s = g.createRadialGradient(X, Y, R * .5, X, Y, q); s.addColorStop(0, "rgba(255,122,40,.27)"); s.addColorStop(1, "rgba(255,122,40,0)"); g.fillStyle = s; g.fillRect(X - q, Y - q, 2 * q, 2 * q); }
  // the string: plucked first, then whatever this part is
  const open = at < .5 ? mid(clamp((t - .75) / .85)) : 1, pluck = Math.exp(-t * 1.5) * 64 * out(clamp((t - .12) / .18)), wide = out(clamp(t / .55)) * W * .42;
  for (let ghost = 3; ghost >= 0; ghost--) {
    const tt = t - ghost * .045; g.beginPath();
    for (let n = 0; n <= 260; n++) { const u = n / 130 - 1, p = a.at(u, tt, X, Y, R || pa[2], A), q = f > 0 ? b.at(u, tt, X, Y, R || pb[2], B) : p, k = clamp(f * 1.35 - (u + 1) * .175); let x = p[0] + (q[0] - p[0]) * k, y = p[1] + (q[1] - p[1]) * k; if (open < 1) { const lx = W / 2 + u * wide, ly = H * .3 + Math.cos(u * Math.PI / 2) * Math.sin(tt * 34) * pluck; x = lx + (x - lx) * open; y = ly + (y - ly) * open; } n ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.strokeStyle = `rgba(255,${190 - ghost * 22},${130 - ghost * 26},${ghost ? .15 : .92})`; g.lineWidth = ghost ? 1 : 2.2; g.lineJoin = "round"; g.stroke();
  }
  // the beat around it: at both ends of the page, and in the drum machine
  const ends = Math.max(A.dataset.shape === "peel" ? 1 - f : 0, B.dataset.shape === "peel" ? f : 0) * clamp((t - 1.9) / 1), ring = Math.max(ends, drums); if (ring > .02) DR.forEach((d, m) => { const rr = (R + 36 + m * (narrow() ? 17 : 25)) * (.7 + .3 * ring), turn = (m % 2 ? -1 : 1) * (1 - ring) * 1.2; d.on.forEach((on, s) => { const ang = s / 16 * T - Math.PI / 2 + turn, since = (pos - s + 16) % 16, h = on ? Math.max(0, 1 - since / 3) : 0, x = X + Math.cos(ang) * (rr + h * 5), y = Y + Math.sin(ang) * (rr + h * 5); g.globalAlpha = ring * (on ? .5 + h * .5 : .2); g.fillStyle = on ? d.c : "#8d877c"; g.beginPath(); g.arc(x, y, on ? 3 + h * 4 : 1.4, 0, T); g.fill(); }); }); g.globalAlpha = 1;
  if (at < .5) { const j = clamp((t - 1.52) / 1.2); if (j > 0 && j < 1) for (let n = 0; n < 34; n++) { const an = n * 2.39996, d = R + out(j) * (90 + n * 53 % 210); g.globalAlpha = (1 - j) ** 1.5; g.fillStyle = DR[n % 3].c; g.beginPath(); g.arc(X + Math.cos(an) * d, Y + Math.sin(an) * d + j * j * 60, 2.6 * (1.2 - j), 0, T); g.fill(); } g.globalAlpha = 1; }
  if (r > .5) peelAt(X, Y, r); if (!calm) requestAnimationFrame(draw);
}
requestAnimationFrame(draw); if (calm) for (const n of ["scroll", "resize"]) addEventListener(n, () => requestAnimationFrame(draw));

// ── words ────────────────────────────────────────────────────────────────
parts.forEach(p => { [...(p.querySelector(".copy, .last")?.children || [])].forEach((n, i) => n.style.setProperty("--n", i)); });
const eye = new IntersectionObserver((es) => es.forEach(e => { if (e.isIntersecting) e.target.classList.add("in"); }), { threshold: .22 }); setTimeout(() => { parts[0].classList.add("said", "in"); parts.slice(1).forEach(p => eye.observe(p)); }, calm ? 0 : 1750); setTimeout(() => parts.slice(1).forEach(p => { if (p.getBoundingClientRect().top < H) p.classList.add("in"); }), 2600);
const typed = document.getElementById("typed"), SAY = ["add a warm bass", "sad chords in D minor", "clap on two and four", "make it darker, mute the hats", "now on the main playlist", "why is my mix muddy?"];
if (!calm) (async () => { const nap = (ms) => new Promise(r => setTimeout(r, ms)); for (let i = 1; ; i++) { await nap(1900); while (typed.textContent) { typed.textContent = typed.textContent.slice(0, -1); await nap(18); } for (const c of SAY[i % SAY.length]) { typed.textContent += c; await nap(46); } } })();
fetch("https://api.github.com/repos/Raidor2050/FruityLang/releases/latest").then(r => r.ok ? r.json() : null).then(r => { if (!r) return; document.querySelectorAll(".version").forEach(n => (n.textContent = "Version " + r.tag_name.replace("v", ""))); const f = r.assets.find(a => a.name === "Install.FruityLang.exe"); if (f) document.getElementById("size").textContent = `${Math.round(f.size / 1e6)} MB`; }).catch(() => {});
