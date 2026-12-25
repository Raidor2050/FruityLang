// A string to pluck, from the app's welcome screen. It is plucked when the page opens, bends around the
// fruit, and then rests above the playlist in the colour of the part you're in. Cross it with the mouse
// or a finger and it moves; with the sound on it plays a note, higher to the right.
"use strict";
(() => {
  const cv = document.getElementById("string"), g = cv.getContext("2d"), hint = document.getElementById("pluck"), calm = matchMedia("(prefers-reduced-motion: reduce)").matches, parts = [...document.querySelectorAll("main > section")], nav = document.getElementById("line"), T = Math.PI * 2, N = 160;
  const y = new Float32Array(N + 1), v = new Float32Array(N + 1), RINGS = [["#ff8a3d", "x...x...x...x..."], ["#ffd166", "..x...x...x...xx"], ["#57d3ff", "x..x..x...x.x..."]], NOTES = [0, 3, 5, 7, 10], drops = [];
  let W, H, then = 0, bend = 0, last = null, ac = null, plucked = false, began = performance.now(), color = [255, 138, 61]; const mid = (x) => x < .5 ? 4 * x ** 3 : 1 - (2 - 2 * x) ** 3 / 2, clamp = (x) => Math.max(0, Math.min(1, x)), rgb = (h) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
  const size = () => { const d = Math.min(1.75, devicePixelRatio || 1); W = innerWidth; H = innerHeight; cv.width = W * d; cv.height = H * d; g.setTransform(d, 0, 0, d, 0, 0); }; size(); addEventListener("resize", size);
  const rest = () => nav.getBoundingClientRect().top - (W < 860 ? 11 : 24);
  function pull(x, by) { const c = x / W * N, wide = 9; for (let i = 1; i < N; i++) y[i] += by * Math.exp(-(((i - c) / wide) ** 2)); }
  function note(x, loud) {
    if (document.getElementById("sound").ariaPressed !== "true") return; ac ||= new AudioContext(); const k = Math.floor(x / W * 15), f = 220 * 2 ** ((NOTES[k % 5] + 12 * Math.floor(k / 5) - 12) / 12), t = ac.currentTime;
    for (const [m, l, long] of [[1, .13, 1.5], [2, .05, .7], [3, .025, .35]]) { const o = ac.createOscillator(), a = ac.createGain(); o.type = "triangle"; o.frequency.value = f * m; a.gain.setValueAtTime(l * loud, t); a.gain.exponentialRampToValueAtTime(.0004, t + long); o.connect(a).connect(ac.destination); o.start(t); o.stop(t + long); }
  }
  addEventListener("pointermove", (e) => {
    const at = { x: e.clientX, y: e.clientY }, was = last; last = at; if (!was || bend > .5) return; const s = rest(); if ((was.y - s) * (at.y - s) > 0 || Math.abs(at.y - was.y) > H * .6) return;
    const hard = clamp(Math.abs(at.y - was.y) / 46) * .75 + .25; pull(at.x, Math.sign(at.y - was.y) * 46 * hard); note(at.x, hard); if (!plucked) { plucked = true; hint.classList.remove("on"); }
    for (let i = 0; i < 9; i++) drops.push({ x: at.x, y: s, a: -Math.PI * Math.random(), v: 60 + 150 * Math.random() * hard, t: performance.now(), c: RINGS[i % 3][0] }); if (drops.length > 90) drops.splice(0, drops.length - 90);
  }, { passive: true });
  function draw(now) {
    const t = (now - began) / 1000, here = parts.findIndex((p, i) => i === parts.length - 1 || scrollY + H / 2 < parts[i + 1].offsetTop), top = clamp(1 - scrollY / (H * .55)), low = clamp((scrollY + H - parts.at(-1).offsetTop) / (H * .8)), want = Math.max(top, low) * mid(clamp((t - .9) / 1)); bend += (want - bend) * (calm ? 1 : 1 - Math.exp(-Math.min(.25, (now - (then || now)) / 1000) * 5.6)); then = now;
    const to = rgb(parts[here].dataset.c || "#ff8a3d"); color = color.map((c, i) => c + (to[i] - c) * .06); if (t < .5 && t > .1) for (let i = 1; i < N; i++) y[i] += Math.sin(i / N * Math.PI) * 5;
    for (let k = 0; k < 3; k++) { for (let i = 1; i < N; i++) v[i] = (v[i] + (y[i - 1] + y[i + 1] - 2 * y[i]) * .42 - y[i] * .012) * .986; for (let i = 1; i < N; i++) y[i] += v[i]; }
    const cx = W / 2, cy = H * (low > top ? (W < 860 ? .22 : .3) : W < 860 ? .34 : .43), R = Math.min(W * .4, H * (low > top ? .25 : .33)), s = rest(), k = mid(bend); g.clearRect(0, 0, W, H);
    for (let ghost = 2; ghost >= 0; ghost--) { g.beginPath(); for (let i = 0; i <= N; i++) { const u = i / N * 2 - 1, a = Math.PI / 2 + u * Math.PI, r = R + (Math.sin(a * 7 + t * 2.6 - ghost * .2) + Math.sin(a * 4 - t * 2)) * 3.4 + y[i] * .4, x0 = i / N * W, y0 = s + y[i] * (1 - ghost * .3) + Math.sin(i * .21 + t * 1.5) * 1.6, x = x0 + (cx + Math.cos(a) * r - x0) * k, yy = y0 + (cy + Math.sin(a) * r - y0) * k; i ? g.lineTo(x, yy) : g.moveTo(x, yy); } g.strokeStyle = `rgba(${color.map(Math.round)},${ghost ? .22 : .95})`; g.lineWidth = ghost ? 1 : 2.4; g.stroke(); }
    if (k > .4) RINGS.forEach(([c, row], m) => { const rr = R + 24 + m * 20; for (let i = 0; i < 16; i++) { const on = row[i] === "x", a = i / 16 * T - Math.PI / 2, h = on ? Math.max(0, 1 - ((t * 7.8 % 16) - i + 16) % 16 / 3) : 0; g.globalAlpha = (k - .4) / .6 * (on ? .4 + h * .6 : .16); g.fillStyle = on ? c : "#8d877c"; g.beginPath(); g.arc(cx + Math.cos(a) * (rr + h * 5), cy + Math.sin(a) * (rr + h * 5), on ? 2.6 + h * 3.6 : 1.3, 0, T); g.fill(); } }); g.globalAlpha = 1;
    for (const d of drops) { const q = (now - d.t) / 900; if (q >= 1) continue; g.globalAlpha = (1 - q) ** 1.5; g.fillStyle = d.c; g.beginPath(); g.arc(d.x + Math.cos(d.a) * d.v * q, d.y + Math.sin(d.a) * d.v * q + q * q * 90, 3 * (1.1 - q), 0, T); g.fill(); } g.globalAlpha = 1;
    if (!plucked) hint.classList.toggle("on", k < .1 && here === 1); requestAnimationFrame(draw);
  }
  requestAnimationFrame(draw);
})();
