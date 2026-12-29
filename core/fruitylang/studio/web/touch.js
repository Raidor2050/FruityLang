// Small touches in the manner of the welcome screen: see touch.css.
"use strict";
{
  // the peel in the bar keeps the beat, with the string from the welcome around it
  const cv = el("canvas"); cv.id = "peel-string"; cv.width = cv.height = 88; $("#song").append(cv); const g = cv.getContext("2d"); let raf = 0; const peel = $("#song .peel");
  const frame = (now) => {
    if (!playing || document.hidden || still.matches) { raf = 0; document.body.classList.remove("beating"); peel.style.scale = ""; return; }
    raf = requestAnimationFrame(frame); const at = (GLIDE.n ? glideAt(now) : bar + frac) * 4, on = ((at % 1) + 1) % 1, hit = Math.max(0, 1 - on * 2.6), t = now / 1000, first = Math.floor(at + 1e-6) % 4 === 0;
    peel.style.scale = 1 + hit * .13;  // on the peel alone: a variable on the body has the whole page looked at again
    g.clearRect(0, 0, 88, 88); g.beginPath();
    for (let i = 0; i <= 60; i++) { const a = i / 30 * Math.PI, r = 28 + (Math.sin(a * 7 + t * 3.1) + Math.sin(a * 4 - t * 2.3)) * (.9 + hit * (first ? 3.4 : 1.9)), x = 44 + Math.cos(a) * r, y = 44 + Math.sin(a) * r; i ? g.lineTo(x, y) : g.moveTo(x, y); }
    g.strokeStyle = `rgba(255,190,130,${.32 + hit * .5})`; g.lineWidth = 2; g.stroke();
  };
  setInterval(() => { if (playing && !raf && !document.hidden && !still.matches) { document.body.classList.add("beating"); raf = requestAnimationFrame(frame); } }, 200);

  // what starts something answers with a ring and a little juice
  addEventListener("click", (e) => {
    const b = e.target.closest?.(".btn.hot, #play, .genre, .gs-go, .hi-go button"); if (!b || still.matches || !e.isTrusted) return;
    const r = b.getBoundingClientRect(), c = getComputedStyle(b).getPropertyValue("--c").trim() || "#ffbe82", x = e.clientX || r.left + r.width / 2, y = e.clientY || r.top + r.height / 2;
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path"); let d = "";
    for (let i = 0; i < 48; i++) { const a = i / 24 * Math.PI, q = 46 + Math.sin(a * 7) * 2.2 + Math.sin(a * 4) * 2; d += `${i ? "L" : "M"}${(50 + Math.cos(a) * q).toFixed(1)} ${(50 + Math.sin(a) * q).toFixed(1)}`; }
    p.setAttribute("d", d + "Z"); s.setAttribute("viewBox", "0 0 100 100"); s.setAttribute("class", "tc-ring"); s.style.cssText = `left:${x}px;top:${y}px;width:104px;height:104px;--c:${c}`; s.append(p); document.body.append(s); setTimeout(() => s.remove(), 650);
    sparkle(x, y, c, 9, 2.6);
  }, true);

  // the side panel's cards rise in when you change what it shows, not each time it is drawn again
  const rise = () => { let tries = 0; const go = () => { const all = [...document.querySelectorAll("#browser .genre, #browser .gen-song, #browser .realform")].filter(n => n.offsetParent).slice(0, 14); if (!all.length && tries++ < 8) return setTimeout(go, 50); all.forEach((n, i) => { n.style.setProperty("--n", i); n.classList.add("tc-new"); setTimeout(() => n.classList.remove("tc-new"), 1200); }); }; requestAnimationFrame(go); };
  addEventListener("click", (e) => { if (e.target.closest?.("#side-modes button, #kinds button, #side-toggle, #browser-toggle")) rise(); });
}
