// The welcome at every start: a plucked string bends into a circle and becomes the peel, a beat
// turns around it, and there are five ways in. Left alone it carries on by itself; any key, or a
// click beside the buttons, goes straight in. The peel then flies to its place in the bar.
// Once per window: a page that loads again (after an update, or a new engine) doesn't repeat it.
"use strict";
const hiWanted = () => localStorage.welcome !== "0";
const hiBlank = () => !P || (!P.clips?.length && /^untitled/i.test(P.name || "Untitled"));
const hiHour = (h) => h < 5 ? ["Still up?", "The best ideas come late."] : h < 12 ? ["Good morning", "Let's make something before lunch."] : h < 18 ? ["Good afternoon", "What are we making today?"] : ["Good evening", "The night is young, and so is your song."];
// three rings of a bar: kick, off beats, a tune
const HI_RINGS = [["#ff8a3d", "x...x...x...x..."], ["#ffd166", "..x...x...x...xx"], ["#57d3ff", "x..x..x...x.x..."]];

function hiStart(root) {
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches, cv = el("canvas"), text = el("div", "hi-text"), name = el("div", "hi-name"), go = el("div", "hi-go"), [hello, line] = hiHour(new Date().getHours());
  name.ariaLabel = "FruityLang"; name.append(...[..."FruityLang"].map((c, i) => { const n = el("i", "", c); n.style.setProperty("--i", i); return n; }));
  text.append(name, el("p", "hi-day", `${hello}${hello.endsWith("?") ? "" : "."} ${line}`), go); root.replaceChildren(cv, text); root.classList.add("awake");
  const g = cv.getContext("2d"); let W = 0, H = 0, raf = 0, left = 0, over = false, mx = 0, my = 0;
  let near = false, last = 0;  // near: only the part of the window where something still moves, and less often
  const size = () => {
    const d = Math.min(1.5, devicePixelRatio || 1); W = innerWidth; H = innerHeight; const R = Math.min(74, H * .1), s = near ? Math.ceil(R * 9.8 + 40) : 0, x = near ? Math.round((W - s) / 2) : 0, y = near ? Math.round(H / 2 - Math.min(118, H * .16) - s / 2) : 0;
    cv.width = (s || W) * d; cv.height = (s || H) * d; cv.style.cssText = near ? `left:${x}px;top:${y}px;width:${s}px;height:${s}px` : ""; g.setTransform(d, 0, 0, d, -x * d, -y * d);
  }; size(); addEventListener("resize", size);
  const out = (x) => 1 - (1 - x) ** 3, mid = (x) => x < .5 ? 4 * x ** 3 : 1 - (2 - 2 * x) ** 3 / 2, part = (t, a, b) => Math.max(0, Math.min(1, (t - a) / (b - a)));
  const spring = (x) => x <= 0 ? 0 : 1 - Math.exp(-6 * x) * Math.cos(11 * x);
  const drops = Array.from({ length: 34 }, (_, i) => ({ a: i * 2.39996, v: 90 + (i * 53) % 210, r: 1.2 + (i * 7) % 5 / 1.7, c: HI_RINGS[i % 3][0] }));
  const from = performance.now() - (calm ? 4000 : 0);

  function draw(now) {
    if (near && !left && now - last < 30) { raf = requestAnimationFrame(draw); return; } last = now;
    const t = (now - from) / 1000, bye = left ? part((now - left) / 1000, 0, calm ? .01 : .62) : 0, R0 = Math.min(74, H * .1);
    if (near !== (t > 3.4 && !left)) { near = !near; size(); }
    g.clearRect(0, 0, W, H);
    const bend = mid(part(t, .75, 1.6)), full = spring(part(t, 1.5, 3) * 1.5), up = mid(part(t, 1.5, 2.3));
    let cx = W / 2 + mx * 10 * up, cy = H / 2 - up * Math.min(118, H * .16) + my * 8 * up, R = R0;
    const beat = Math.max(0, 1 - ((t * 2) % 1) * 3) * up * (1 - bye);  // 120 beats a minute
    if (bye) {
      const p = document.querySelector("#song .peel")?.getBoundingClientRect(), k = mid(bye);
      if (p && p.width) { cx += (p.left + p.width / 2 - cx) * k; cy += (p.top + p.height / 2 - cy) * k - Math.sin(Math.PI * k) * 40; R += (p.width / 2 - R) * k; }
    }
    // a glow under it all
    if (full > 0) { const r = R * (4.2 + beat * .5), s = g.createRadialGradient(cx, cy, R * .6, cx, cy, r); s.addColorStop(0, `rgba(255,122,40,${.26 * Math.min(1, full) * (1 - bye)})`); s.addColorStop(1, "rgba(255,122,40,0)"); g.fillStyle = s; g.fillRect(cx - r, cy - r, 2 * r, 2 * r); }
    // the string, and what it bends into
    const pluck = Math.exp(-t * 1.5) * 64 * out(part(t, .12, .3)), wide = out(part(t, 0, .55)) * W * .42;
    if (bye < 1 && t < 9e9) for (let ghost = 3; ghost >= 0; ghost--) {
      const tt = t - ghost * .035, soft = (1 - bye) * (ghost ? .16 : 1) * (bend < 1 ? 1 : .55); if (soft <= .01) continue;
      g.beginPath();
      for (let i = 0; i <= 220; i++) {
        const u = i / 110 - 1, wave = Math.cos(u * Math.PI / 2) * Math.sin(tt * 34) * pluck * (.7 + .3 * Math.cos(u * 9)) + Math.cos(u * Math.PI / 2) * Math.sin(u * 14 - tt * 9) * 9 * Math.exp(-tt * .8);
        const a = Math.PI / 2 + u * Math.PI, r = R + 9 + up * 5 + (Math.sin(a * 7 + tt * 3.1) + Math.sin(a * 4 - tt * 2.3)) * (1.6 + beat * 4.2) * bend;
        const lx = cx + u * wide, ly = cy + wave, x = lx + (cx + Math.cos(a) * r - lx) * bend, y = ly + (cy + Math.sin(a) * r - ly) * bend; i ? g.lineTo(x, y) : g.moveTo(x, y);
      }
      g.strokeStyle = `rgba(255,${190 - ghost * 22},${130 - ghost * 26},${soft})`; g.lineWidth = ghost ? 1 : 2.2; g.stroke();
    }
    // juice, when it turns into a fruit
    const j = part(t, 1.52, 2.7); if (j > 0 && j < 1) for (const d of drops) { const s = out(j) * d.v; g.globalAlpha = (1 - j) ** 1.5; g.fillStyle = d.c; g.beginPath(); g.arc(cx + Math.cos(d.a) * (R + s), cy + Math.sin(d.a) * (R + s) + j * j * 60, d.r * (1.2 - j), 0, 7); g.fill(); } g.globalAlpha = 1;
    // the beat around it
    const ring = out(part(t, 1.9, 2.9)) * (1 - Math.min(1, bye * 3)); if (ring > 0) {
      const hand = t / 2 % 1;
      HI_RINGS.forEach(([c, steps], n) => { const r = (R0 + 34 + n * 24) * (.7 + .3 * ring), turn = (n % 2 ? -1 : 1) * (1 - ring) * 1.2; for (let s = 0; s < 16; s++) {
        const a = s / 16 * 2 * Math.PI - Math.PI / 2 + turn, on = steps[s] === "x", since = (hand - s / 16 + 1) % 1, hit = on ? Math.max(0, 1 - since * 5) : 0, x = cx + Math.cos(a) * (r + hit * 5), y = cy + Math.sin(a) * (r + hit * 5);
        if (hit > .02) { g.globalAlpha = ring * hit * .28; g.fillStyle = c; g.beginPath(); g.arc(x, y, 6 + hit * 8, 0, 7); g.fill(); }
        g.globalAlpha = ring * (on ? .45 + hit * .55 : .16); g.fillStyle = on ? c : "#8d877c"; g.beginPath(); g.arc(x, y, on ? 2.6 + hit * 2.6 : 1.3, 0, 7); g.fill();
      } }); g.globalAlpha = 1;
    }
    // the peel
    if (full > 0) { const q = R * full * (1 + beat * .045), s = g.createRadialGradient(cx - q * .32, cy - q * .44, q * .05, cx, cy, q * 1.02); s.addColorStop(0, "#ffd0a3"); s.addColorStop(.42, "#ff8a3d"); s.addColorStop(1, "#d95a12"); g.fillStyle = s; g.beginPath(); g.arc(cx, cy, Math.max(0, q), 0, 7); g.fill(); }
    if (bye >= 1) return end();
    raf = requestAnimationFrame(draw);
  }
  const end = () => { if (over) return; over = true; cancelAnimationFrame(raf); removeEventListener("resize", size); removeEventListener("keydown", keys, true); clearTimeout(t1); clearTimeout(t2); clearTimeout(auto); root.remove(); };
  const leave = (then) => { if (left) return; left = performance.now(); root.classList.remove("counting"); root.classList.add("leaving"); setTimeout(end, 1500); if (then) then(); };  // 1500: a hidden window draws no frames
  const keys = (e) => { if (left || e.ctrlKey || e.metaKey || e.altKey || /^(Shift|Control|Alt|Meta|F\d+)$/.test(e.key)) return; if (e.key === "Tab") return stay(); e.stopImmediatePropagation(); if ((e.key === "Enter" || e.key === " ") && document.activeElement?.closest(".hi-go")) return; e.preventDefault(); leave(); };
  const stay = () => { clearTimeout(auto); root.classList.remove("counting"); };

  const ways = [["Carry on", "", () => { if (hiBlank()) bgOpen(); }], ["Make a song", "A few questions, step by step", () => goView("make")], ["Say it", "Tell Create what to make", () => goView("create")], ["Pick a genre", "A finished song to change", () => { showSide("sounds"); genNew = true; showBrowser("genres"); }], ["Your songs", "Open another one", () => openSongs()]];
  ways.forEach(([a, b, f], i) => { const n = btn("", i ? "" : "hot", (e) => { e.stopPropagation(); leave(f); }); n.style.setProperty("--i", i); n.append(el("span", "", a), el("small", "", b)); go.append(n); });
  const song = () => { const n = go.firstChild, blank = hiBlank(); n.firstChild.textContent = blank ? "Start" : "Carry on"; n.lastChild.textContent = blank ? "With an empty song" : P.name; };
  root.onclick = () => leave(); addEventListener("keydown", keys, true); song();
  let sx = null; root.onpointermove = (e) => { mx = e.clientX / W * 2 - 1; my = e.clientY / H * 2 - 1; if (sx === null) sx = e.clientX + e.clientY; else if (Math.abs(e.clientX + e.clientY - sx) > 24) stay(); };
  let auto = 0; const t1 = setTimeout(() => { song(); root.classList.add("said"); }, calm ? 30 : 1750), t2 = setTimeout(() => { song(); root.classList.add("ready", "counting"); auto = setTimeout(() => leave(), 9000); }, calm ? 60 : 2900);
  raf = requestAnimationFrame(draw);
}
{
  const root = document.getElementById("welcome");
  if (!hiWanted() || sessionStorage.welcomed) root.remove(); else { sessionStorage.welcomed = "1"; hiStart(root); }
}
