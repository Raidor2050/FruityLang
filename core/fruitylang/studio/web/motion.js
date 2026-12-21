// Things don't jump from one place to another: they fly there, leave light behind, and land.
"use strict";

const FLY = { cv: null, dots: [], raf: 0 };
/** Sparks on one canvas over everything. Each: x, y, vx, vy, color, life (ms). */
function sparkle(x, y, color, many = 14, push = 3.2) {
  if (still.matches) return;
  if (!FLY.cv) { FLY.cv = el("canvas", "fly-trail"); document.body.append(FLY.cv); }
  for (let i = 0; i < many; i++) { const a = Math.random() * 6.283, v = push * (.3 + Math.random()); FLY.dots.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - push * .3, color, t: performance.now(), life: 320 + Math.random() * 420, r: 1 + Math.random() * 2.2 }); }
  if (FLY.dots.length > 700) FLY.dots.splice(0, FLY.dots.length - 700); if (!FLY.raf) { const d = Math.min(1.5, devicePixelRatio || 1); FLY.cv.width = innerWidth * d; FLY.cv.height = innerHeight * d; FLY.cv.style.cssText = "width:100vw;height:100vh"; FLY.raf = requestAnimationFrame(sparkFrame); }
}
function sparkFrame(now) {
  const g = FLY.cv.getContext("2d"), d = FLY.cv.width / innerWidth; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, innerWidth, innerHeight); g.globalCompositeOperation = "lighter"; FLY.dots = FLY.dots.filter(p => now - p.t < p.life);
  for (const p of FLY.dots) { const k = 1 - (now - p.t) / p.life; p.x += p.vx; p.y += p.vy; p.vy += .07; p.vx *= .97; g.globalAlpha = k * k; g.fillStyle = p.color; g.beginPath(); g.arc(p.x, p.y, p.r * (.4 + k), 0, 7); g.fill(); }
  g.globalAlpha = 1; if (FLY.dots.length) FLY.raf = requestAnimationFrame(sparkFrame); else { FLY.raf = 0; FLY.cv.remove(); FLY.cv = null; }
}
const middle = (r) => ({ x: r.left + r.width / 2, y: r.top + r.height / 2 });
/** A picture of `what` ({from: rect, img, label, color}) flies in an arc into `to` (a node, or a function that finds it). */
async function flyInto(what, to, ms = 620) {
  const node = typeof to === "function" ? to() : to; if (!node || !what || !what.from || still.matches) return node; node.scrollIntoView?.({ block: "nearest", inline: "nearest" });
  const a = what.from, b = node.getBoundingClientRect(), f = el("div", "flown"), color = what.color || "#ff8a3d", A = middle(a), B = middle(b); if (!b.width || !a.width) return node;
  f.style.cssText = `left:${a.left}px;top:${a.top}px;width:${a.width}px;height:${a.height}px`; f.style.setProperty("--c", color); if (what.img) f.style.backgroundImage = `url("${what.img}")`; else f.style.background = color; if (what.label) f.append(el("b", "", what.label)); document.body.append(f);
  const lift = Math.min(170, 50 + Math.hypot(B.x - A.x, B.y - A.y) * .2), sx = Math.max(.06, Math.min(1, b.width / a.width)), sy = Math.max(.05, Math.min(1, b.height / a.height)), s = Math.min(sx, sy * 2.2), steps = [], ease = (k) => k * k * (3 - 2 * k), n = 24;
  for (let i = 0; i <= n; i++) { const k = ease(i / n); steps.push({ transform: `translate(${(B.x - A.x) * k}px, ${(B.y - A.y) * k - Math.sin(k * Math.PI) * lift}px) rotate(${Math.sin(k * Math.PI) * (B.x < A.x ? -7 : 7)}deg) scale(${1 + (s - 1) * k}, ${1 + (Math.min(s, sy * 1.4) - 1) * k})`, opacity: i === n ? .5 : 1 }); }
  const go = f.animate(steps, { duration: ms, easing: "linear", fill: "forwards" }), trail = () => { if (go.playState !== "running") return; const r = f.getBoundingClientRect(), m = middle(r); sparkle(m.x, m.y, color, 2, .9); requestAnimationFrame(trail); }; requestAnimationFrame(trail);
  await go.finished.catch(quietly); f.remove(); sparkle(B.x, B.y, color, 18); spring(node, [{ transform: "scale(1.035, .74)", filter: "brightness(2.1)" }, { transform: "none", filter: "none" }], { ms: 620 }); return node;
}
/** Where something is now, to fly from later (it may be gone by then). */
const flyFrom = (node, more = {}) => { const r = node && node.getBoundingClientRect(); return r && r.width ? { from: r, ...more } : null; };

// ── the playlist: whatever changed a clip, you see it go there ───────────
const MOVE = { bar: 0, lane: "", rows: [] };
/** Where the clips stand, just before they are drawn again (a dragged one where it was let go). */
function clipSpots() {
  const at = new Map(); if (still.matches || !P) return at; $$("#lanes > .lane").forEach((row, li) => { for (const c of $$(".clip, .auto", row)) if (c.dataset.id) at.set(c.dataset.id, { lane: li, left: parseFloat(c.style.left) || 0, wide: parseFloat(c.style.width) || 0, node: c, row }); }); return at;
}
function clipMotion(was) {
  const lane = getComputedStyle(document.documentElement).getPropertyValue("--lane"), zoomed = MOVE.bar !== barPx || MOVE.lane !== lane; MOVE.bar = barPx; MOVE.lane = lane; if (still.matches || !was.size || zoomed) return;
  const rows = $$("#lanes > .lane"), tall = rows[0] ? rows[0].offsetHeight : 0, fresh = []; let kept = 0, n = 0;
  rows.forEach((row, li) => { for (const c of $$(".clip, .auto", row)) { const o = was.get(c.dataset.id); if (!o) { fresh.push(c); continue; } kept++; was.delete(c.dataset.id); const x = o.left - (parseFloat(c.style.left) || 0), y = (o.lane - li) * tall, wide = parseFloat(c.style.width) || 1, s = o.wide / wide; if (Math.abs(x) < 1 && !y && Math.abs(s - 1) < .01) continue; if (n++ < 90) spring(c, [{ transform: `translate(${x}px, ${y}px) scaleX(${s})`, transformOrigin: "0 50%", zIndex: 3 }, { transform: "none", transformOrigin: "0 50%", zIndex: 3 }], { ms: 560, delay: Math.min(160, n * 5) }); } });
  if (!kept) return;  // another song altogether
  if (was.size <= 60) for (const o of was.values()) { const row = rows[o.lane], body = row && $(".lane-body", row); if (!body) continue; const g = o.node; g.classList.add("gone"); body.append(g); g.animate([{ transform: "none", opacity: 1, filter: "none" }, { transform: "scale(1.04, 1.12)", opacity: .9, filter: "brightness(2.6)", offset: .25 }, { transform: "scale(.9, .1)", opacity: 0, filter: "brightness(3)" }], { duration: 260, easing: "ease-in" }).finished.then(() => g.remove()).catch(quietly); }
  requestAnimationFrame(() => fresh.slice(0, 60).forEach((c, i) => { if (!c.getAnimations().length) spring(c, [{ transform: "scale(.3, .8)", transformOrigin: "0 50%", opacity: 0 }, { transform: "none", transformOrigin: "0 50%", opacity: 1 }], { ms: 520, delay: Math.min(300, i * 24) }); }));
}

// ── the rack: a row that goes folds away, the rest close up ──────────────
function rowSpots() { return still.matches ? [] : $$("#rack .row[data-ch]").map(r => ({ name: $(".name", r)?.textContent || "", node: r, tall: r.offsetHeight })); }
function rowMotion(was) {
  const now = $$("#rack .row[data-ch]"), names = now.map(r => $(".name", r)?.textContent || ""); if (still.matches || !was.length || now.length !== was.length - 1) return; const i = was.findIndex((o, k) => o.name !== names[k]), o = was[i < 0 ? was.length - 1 : i]; if (!o || was.slice(i + 1).some((x, k) => x.name !== names[i + k])) return;
  const g = o.node; g.classList.add("gone"); g.style.height = o.tall + "px"; now[i] ? now[i].before(g) : now.at(-1)?.after(g); g.animate([{ height: o.tall + "px", opacity: 1, transform: "none" }, { height: o.tall + "px", opacity: 0, transform: "translateX(-60px)", offset: .5 }, { height: "0px", opacity: 0, transform: "translateX(-60px)" }], { duration: 340, easing: "ease-in-out" }).finished.then(() => g.remove()).catch(quietly);
}

// ── every button answers, and a choice slides from the old one to the new ─
const CHOICES = ".seg, .chips, .grids, #roll-ch, #patterns, .side-tabs, .preset-list, .ly-seg, .pal-tabs, .layout-pics";
let pressAt = null;
addEventListener("pointerdown", (e) => { const b = e.target.closest?.("button, .chip"), box = b && b.closest(CHOICES), on = box && $(".on", box); pressAt = b ? { box, b, from: on && on !== b ? on.getBoundingClientRect() : null, text: b.textContent } : null; }, true);
addEventListener("click", (e) => {
  const b = e.target.closest?.("button, .chip"), was = pressAt; pressAt = null; if (!b || still.matches || b.matches(".cell, .plug, .pk, .ly-keys *")) return; if (!b.getAnimations().length) spring(b, [{ scale: .92 }, { scale: 1 }], { ms: 460 }); if (!was || !was.from || was.b !== b) return;
  requestAnimationFrame(() => requestAnimationFrame(() => {
    const box = was.box.isConnected ? was.box : null, on = b.isConnected && b.classList.contains("on") ? b : box && $$(".on", box).find(x => x.textContent === was.text); if (!on) return; const r = on.getBoundingClientRect(), f = was.from; if (!r.width || Math.abs(r.top - f.top) > 260) return; const ring = el("div", "slid"), look = getComputedStyle(on); ring.style.cssText = `left:${r.left}px;top:${r.top}px;width:${r.width}px;height:${r.height}px;border-radius:${look.borderRadius}`; document.body.append(ring);
    ring.animate([{ transform: `translate(${f.left - r.left}px, ${f.top - r.top}px) scale(${f.width / r.width}, ${f.height / r.height})`, transformOrigin: "0 0", opacity: 1 }, { transform: "none", transformOrigin: "0 0", opacity: .9, offset: .7 }, { transform: "none", transformOrigin: "0 0", opacity: 0 }], { duration: 420, easing: "cubic-bezier(.2, .9, .25, 1)" }).finished.then(() => ring.remove()).catch(quietly);
  }));
}, true);

