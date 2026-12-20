"use strict";
/* The tempo dial: turn the ring, scroll, type, tap it in, or click a genre's own tempo. A light
   runs round once a bar and the hub beats with it, so you see a tempo before you hear it. */
const DIAL = { lo: 40, hi: 220, gap: Math.PI * .42, val: 130, shown: 130, vel: 0, held: false, sent: 0, sendT: 0, taps: [], phase: 0, last: 0, beat: -1, was: 0 };

/* The click. Studies of switches and knobs agree that people like the ones that sound heavy: a low
   centre of gravity, little sharpness, and no energy at 4 to 8 kHz, which irritates. So it is mostly
   a sub: a sine that drops to about 55 Hz as it settles, rounded a little so its overtones carry it
   on small speakers, with a soft felt tap on top to place it. Eight takes, no two quite alike.
   Every tenth is deeper. A new one takes over from the last, so a fast spin purrs. */
const CLICK = { soft: [], deep: [], at: 0, n: 0 };
function clickTake(rate, deep) {
  const n = Math.round(rate * (deep ? .15 : .1)), d = new Float32Array(n), wob = () => 1 + (Math.random() - .5) * .05, base = (deep ? 46 : 56) * wob(), fall = (deep ? 105 : 120) * wob(), tap = 2 * Math.PI * (deep ? 420 : 560) * wob(), hush = 1 - Math.exp(-2 * Math.PI * 1100 / rate); let turn = 0, a = 0, b = 0, top = 0;
  for (let i = 0; i < n; i++) {
    const t = i / rate, on = t < .0022 ? .5 - .5 * Math.cos(Math.PI * t / .0022) : 1, out = Math.min(1, (n - i) / (rate * .02)); turn += 2 * Math.PI * (base + fall * Math.exp(-t / .011)) / rate;
    const sub = Math.tanh(2.2 * Math.sin(turn) * Math.exp(-t / (deep ? .04 : .026))); a += hush * ((Math.random() * 2 - 1) * Math.exp(-t / .0028) - a); b += hush * (a - b);
    d[i] = on * out * (sub + b * .75 + Math.sin(tap * t) * Math.exp(-t / .0045) * .3); top = Math.max(top, Math.abs(d[i]));
  }
  for (let i = 0; i < n; i++) d[i] /= top; return d;
}
function detent(v, after = 0, level = 1) {
  if (localStorage.clicks === "0") return; const c = ctx(); if (!CLICK.soft.length) for (const [list, deep] of [[CLICK.soft, false], [CLICK.deep, true]]) for (let i = 0; i < 8; i++) { const d = clickTake(c.sampleRate, deep), b = c.createBuffer(1, d.length, c.sampleRate); b.copyToChannel(d, 0); list.push(b); }
  const at = Math.max(c.currentTime + after, CLICK.at + .015); if (at > c.currentTime + .5) return;  // faster than this it would buzz
  const gap = at - CLICK.at; CLICK.at = at; if (CLICK.last) CLICK.last.gain.setTargetAtTime(0, at, .005); const s = c.createBufferSource(), g = c.createGain(), list = Math.round(v) % 10 === 0 ? CLICK.deep : CLICK.soft; CLICK.n = (CLICK.n + 1 + Math.floor(Math.random() * 6)) % 8; s.buffer = list[CLICK.n];
  s.playbackRate.value = .93 + .16 * Math.max(0, Math.min(1, (v - DIAL.lo) / (DIAL.hi - DIAL.lo))); g.gain.value = level * (gap < .04 ? .42 : .62) * (.94 + Math.random() * .12); CLICK.last = g; s.connect(g).connect(c.destination); s.start(at);
}
/** The detents between two tempos: one each under your hand, a run that slows down for a jump. */
function clicks(from, to) {
  const n = Math.abs(Math.round(to) - Math.round(from)), way = Math.sign(to - from); if (!n) return detent(to, 0, .45);
  if (n <= 3) { for (let i = 1; i <= n; i++) detent(from + way * i, (i - 1) * .018); return; }
  if (DIAL.held) return detent(to); const m = Math.min(16, n); for (let i = 1; i <= m; i++) detent(i === m ? to : from + way * n * i / m, .36 * (1 - Math.sqrt(1 - i / m)), i === m ? 1.15 : .55 + .4 * i / m);
}

const dialAngle = (v) => Math.PI / 2 + DIAL.gap / 2 + (Math.max(DIAL.lo, Math.min(DIAL.hi, v)) - DIAL.lo) / (DIAL.hi - DIAL.lo) * (2 * Math.PI - DIAL.gap);
const dialOpen = () => $("#pop").classList.contains("tempo-pop") && !$("#pop").hidden;
function dialSet(v, now) {
  const from = DIAL.val;   DIAL.val = Math.max(10, Math.min(522, Math.round(v * 10) / 10)); if (DIAL.val !== from) clicks(from, DIAL.val); const n = $("#dial-num"); if (n && document.activeElement !== n) n.value = +DIAL.val.toFixed(1);
  const go = () => { clearTimeout(DIAL.sendT); DIAL.sendT = 0; DIAL.sent = performance.now(); sendTempo(DIAL.val); }; $("#bpm").value = +DIAL.val.toFixed(1);
  clearTimeout(DIAL.sendT); if (now || performance.now() - DIAL.sent > 140) go(); else DIAL.sendT = setTimeout(go, 140);
  $$(".tempo-pop .tempos button").forEach(b => b.classList.toggle("on", +b.dataset.bpm === DIAL.val));
}
function dialTap() {
  const now = performance.now(); if (now - (DIAL.taps.at(-1) || 0) > 2000) DIAL.taps = []; DIAL.taps.push(now); if (DIAL.taps.length > 9) DIAL.taps.shift(); squash($("#dial-tap"));
  DIAL.phase = Math.round(DIAL.phase); const n = DIAL.taps.length - 1; $("#dial-tap").textContent = n < 2 ? "Keep tapping" : "Tap"; if (n >= 2) dialSet(Math.round(60000 * n / (now - DIAL.taps[0])));
}

async function openTempo() {
  if (dialOpen()) return closePop();
  DIAL.val = +$("#bpm").value || P.tempo || 120; DIAL.was = DIAL.val; DIAL.shown = still.matches ? DIAL.val : DIAL.lo; DIAL.vel = 0; DIAL.taps = [];
  const box = el("div", "bpm-dial"), cv = el("canvas"), hub = el("label", "dial-hub"), num = el("input"); num.id = "dial-num"; num.value = +DIAL.val.toFixed(1); num.inputMode = "decimal"; num.setAttribute("aria-label", "Beats per minute"); num.spellcheck = false;
  hub.append(num, el("span", "", "BPM")); const dots = el("div", "beats"); for (let i = 0; i < 4; i++) dots.append(el("i")); hub.append(dots); box.append(cv, hub); box.tabIndex = 0; box.setAttribute("role", "slider"); box.setAttribute("aria-label", "Tempo"); box.setAttribute("aria-valuemin", DIAL.lo); box.setAttribute("aria-valuemax", DIAL.hi);
  num.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter" && +num.value) { dialSet(+num.value, true); num.blur(); box.focus(); } if (e.key === "Escape") closePop(); if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); const v = DIAL.val + (e.key === "ArrowUp" ? 1 : -1); dialSet(v); num.value = DIAL.val; } }; num.onfocus = () => num.select(); num.onblur = () => { if (+num.value && +num.value !== DIAL.val) dialSet(+num.value, true); num.value = +DIAL.val.toFixed(1); };
  box.onkeydown = (e) => { const by = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1, PageUp: 10, PageDown: -10 }[e.key]; if (by) { e.preventDefault(); e.stopPropagation(); dialSet(DIAL.val + by * (e.shiftKey ? .1 : 1)); } else if (e.key.toLowerCase() === "t") { e.stopPropagation(); dialTap(); } };
  box.addEventListener("wheel", (e) => { e.preventDefault(); dialSet((e.shiftKey ? DIAL.val : Math.round(DIAL.val)) + ((e.deltaY || e.deltaX) < 0 ? 1 : -1) * (e.shiftKey ? .1 : 1)); }, { passive: false });
  const angle = (e) => { const r = cv.getBoundingClientRect(); return Math.atan2(e.clientY - r.top - r.height / 2, e.clientX - r.left - r.width / 2); };
  cv.onpointerdown = (e) => {
    if (e.button) return; e.preventDefault(); box.focus({ preventScroll: true }); let a0 = angle(e), moved = false, v = DIAL.val; cv.setPointerCapture(e.pointerId); DIAL.held = true; box.classList.add("held");
    cv.onpointermove = (ev) => { const a = angle(ev); let d = a - a0; if (d > Math.PI) d -= 2 * Math.PI; if (d < -Math.PI) d += 2 * Math.PI; if (!moved && Math.abs(d) < .03) return; moved = true; a0 = a; v = Math.max(DIAL.lo, Math.min(DIAL.hi, v + d / (2 * Math.PI - DIAL.gap) * (DIAL.hi - DIAL.lo) * (ev.shiftKey ? .1 : 1))); dialSet(ev.shiftKey ? v : Math.round(v)); };
    cv.onpointerup = cv.onpointercancel = (ev) => { cv.onpointermove = cv.onpointerup = cv.onpointercancel = null; DIAL.held = false; box.classList.remove("held"); if (moved) return dialSet(DIAL.val, true); let t = angle(ev) - Math.PI / 2 - DIAL.gap / 2; while (t < 0) t += 2 * Math.PI; const f = t / (2 * Math.PI - DIAL.gap); if (f <= 1) dialSet(Math.round(DIAL.lo + f * (DIAL.hi - DIAL.lo)), true); };
  };
  hub.title = "Hold and move up or down, Shift for fine. Click to type"; hub.onclick = (e) => e.preventDefault();
  hub.onpointerdown = (e) => {  // hold the number and move: up is faster, down is slower, a plain click types
    if (e.button) return; e.preventDefault(); const y0 = e.clientY; let y = y0, v = DIAL.val, moved = false; hub.setPointerCapture(e.pointerId);
    hub.onpointermove = (ev) => {
      if (!moved && Math.abs(ev.clientY - y0) < 3) return; if (!moved) { moved = true; y = ev.clientY; DIAL.held = true; num.blur(); box.focus({ preventScroll: true }); box.classList.add("held", "lift"); return; }
      v = Math.max(DIAL.lo, Math.min(DIAL.hi, v + (y - ev.clientY) / 2.5 * (ev.shiftKey ? .1 : 1))); y = ev.clientY; box.style.setProperty("--pull", Math.max(-1, Math.min(1, (y - y0) / 90)).toFixed(3)); const to = ev.shiftKey ? v : Math.round(v); if (to !== DIAL.val) dialSet(to);
    };
    hub.onpointerup = hub.onpointercancel = () => { hub.onpointermove = hub.onpointerup = hub.onpointercancel = null; DIAL.held = false; box.classList.remove("held", "lift"); box.style.setProperty("--pull", 0); if (moved) dialSet(DIAL.val, true); else num.focus(); };
  };
  const row = el("div", "key-acts"), tap = btn("Tap", "btn hot", null, "Tap along to a song (T)"); tap.id = "dial-tap"; tap.onpointerdown = (e) => { e.preventDefault(); dialTap(); }; tap.onclick = (e) => { if (!e.detail) dialTap(); };
  row.append(btn("Half", "btn", () => dialSet(DIAL.val / 2, true), "Half as fast"), tap, btn("Double", "btn", () => dialSet(DIAL.val * 2, true), "Twice as fast"), btn("Undo", "btn", () => dialSet(DIAL.was, true), `Back to ${+DIAL.was.toFixed(1)}`));
  const list = el("div", "tempos"); openPop($("#tempo"), [box, row, list], "tempo-pop"); box.focus({ preventScroll: true }); DIAL.last = performance.now(); DIAL.beat = -1; requestAnimationFrame(dialDraw);
  if (!GEN) try { GEN = await api("GET", "/templates"); } catch { return; }
  if (!dialOpen()) return; for (const g of [...GEN.genres].sort((a, b) => a.tempo - b.tempo)) { const b = btn("", +g.tempo === DIAL.val ? "on" : "", () => dialSet(+g.tempo, true), `${g.name} usually runs at ${g.tempo}`); b.dataset.bpm = g.tempo; b.append(el("b", "", g.tempo), el("span", "", g.name)); list.append(b); }
  $$("button", list).forEach((b, i) => spring(b, [{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], { delay: 60 + i * 16 }));
}

function dialDraw(now) {
  if (!dialOpen()) return; const cv = $(".bpm-dial canvas"), box = $(".bpm-dial"), D = DIAL, dt = Math.min(.05, (now - D.last) / 1000); D.last = now;
  if (!D.held && !D.sendT && now - D.sent > 900 && document.activeElement !== $("#dial-num")) { const v = +$("#bpm").value; if (v && v !== D.val) { D.val = v; $("#dial-num").value = v; } }
  if (still.matches) D.shown = D.val; else { D.vel += ((D.val - D.shown) * 190 - D.vel * 19) * dt; D.shown += D.vel * dt; }
  D.phase = playing ? bar * 4 + frac * 4 : D.phase + dt * D.val / 60; const beat = Math.floor(D.phase), f = D.phase - beat; box.setAttribute("aria-valuenow", D.val);
  if (beat !== D.beat) { D.beat = beat; $$(".beats i", box).forEach((x, i) => x.classList.toggle("on", i === beat % 4)); } box.style.setProperty("--hit", (still.matches ? 0 : Math.exp(-f * 5)).toFixed(3));
  const dpr = devicePixelRatio || 1, w = cv.clientWidth, g = cv.getContext("2d"); if (cv.width !== Math.round(w * dpr)) cv.width = cv.height = Math.round(w * dpr); g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, w, w);
  const c = w / 2, R = w * .43, crt = document.body.classList.contains("crt"), hot = crt ? "#8dffb5" : "#ff8a3d", cool = crt ? "#2f5f43" : "#3a342b", ink = crt ? "#eafff1" : "#fbf5ea", here = dialAngle(D.shown), hit = Math.exp(-f * 5); g.lineCap = "round";
  // ticks swell like a wave round the pointer
  for (let v = D.lo; v <= D.hi; v += 2) {
    const a = dialAngle(v), near = Math.exp(-(((v - D.shown) / 7) ** 2)), big = v % 20 === 0, on = v <= D.shown, len = (big ? 13 : 7) + near * (13 + (still.matches ? 0 : hit * 5)), x = Math.cos(a), y = Math.sin(a);
    g.strokeStyle = on ? hot : cool; g.globalAlpha = on ? .35 + .65 * Math.max(near, (v - D.lo) / (D.shown - D.lo + 1) * .7) : .9; g.lineWidth = big ? 2.4 : 1.6; g.beginPath(); g.moveTo(c + x * (R + near * 5), c + y * (R + near * 5)); g.lineTo(c + x * (R - len), c + y * (R - len)); g.stroke();
  }
  g.globalAlpha = 1; g.fillStyle = crt ? "#9fe0b6" : "#857d70"; g.font = "11px Bahnschrift, 'Segoe UI', sans-serif"; g.textAlign = "center"; g.textBaseline = "middle";
  for (let v = D.lo; v <= D.hi; v += 20) { const a = dialAngle(v); g.globalAlpha = 1 - .75 * Math.exp(-(((v - D.shown) / 9) ** 2)); g.fillText(v, c + Math.cos(a) * (R - 30), c + Math.sin(a) * (R - 30)); }
  g.globalAlpha = 1; const px = c + Math.cos(here) * (R - 25), py = c + Math.sin(here) * (R - 25); g.shadowColor = hot; g.shadowBlur = 18 + hit * 14; g.strokeStyle = ink; g.lineWidth = D.held ? 5 : 4; g.beginPath(); g.moveTo(px, py); g.lineTo(c + Math.cos(here) * (R + 9), c + Math.sin(here) * (R + 9)); g.stroke(); g.shadowBlur = 0;
  // the light: one lap a bar
  if (!still.matches) { const lap = (D.phase % 4) / 4 * 2 * Math.PI - Math.PI / 2, r = w * .272; for (let i = 0; i < 26; i++) { const a = lap - i * .045; g.globalAlpha = (1 - i / 26) ** 2 * .85; g.fillStyle = i ? hot : ink; g.beginPath(); g.arc(c + Math.cos(a) * r, c + Math.sin(a) * r, 3.6 - i * .1, 0, 7); g.fill(); } g.globalAlpha = 1; }
  requestAnimationFrame(dialDraw);
}
