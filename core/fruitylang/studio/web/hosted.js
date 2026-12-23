// Plugins that aren't ours, opened inside FruityLang as one knob panel in its own look.
//
//  - Another maker's VST3 plays right here (FruityLang hosts it, studio/foreign.py): its knobs are
//    heard at once, its own window can open beside the app, and what it is set to is kept in the
//    song and given to FL Studio (knob by knob when FL already has the song).
//  - FL's own plugins (Sytrus, Reeverb, the Fruity effects...) get the same panel, FL or not
//    (studio/natives.py): a knob is heard at once in what plays in their place here, kept in the
//    song, and turned in FL too. FL's own window is one tab further, "In FL".
"use strict";

const HZ = { faces: new Set(), raf: 0 };
const hzSoundOf = (at) => { const it = P && lyItem(at); return it ? String(it.sound || it.preset || "") : ""; };
/** Does this channel or slot hold another maker's VST3 that FruityLang plays? */
function hzHosts(at) {
  const s = hzSoundOf(at), low = s.toLowerCase(); if (!s || lyOf(s)) return false;
  if (/\.vst3(\|[0-9a-f]{32})?$/i.test(low)) return true;
  return !!(ALL_PLUGINS.list || []).find(p => p.path && p.path.toLowerCase() === low && p.plays === "here");
}
const hzBox = (b) => hzHosts(b.key);
const hzPlural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

/** Is it in the song, and one of FL's own? Then its knobs are the song's. */
const hzNative = (at) => { const s = hzSoundOf(at); return !!s && !lyOf(s) && !hzHosts(at) && /\.fst$/i.test(s); };
/** The plugin's own words, between the eleven places they were read at. */
function hzWords(said, v) {
  const x = Math.max(0, Math.min(1, v)) * (said.length - 1), i = Math.min(said.length - 2, Math.floor(x)), part = x - i, a = said[i], b = said[i + 1], num = /-?\d+(\.\d+)?/, p = num.exec(a), q = num.exec(b);
  if (!p || !q || a.includes(":") || a.replace(num, "#") !== b.replace(num, "#")) return part < .5 ? a : b;
  return a.replace(num, (+p[0] + (q[0] - p[0]) * part).toFixed(Math.min(2, (p[1] || ".").length - 1)));
}
/** One knob of FL's own plugin: heard here, kept in the song when it is let go, and turned in FL. */
async function hzSend(at, index, slot, param, v, last) {
  if (!P || !hzNative(at)) return api("POST", "/plugins/param", { index, slot, param, value: v }, { quiet: true });
  if (LIVE && LIVE.readyState === 1) LIVE.send(JSON.stringify({ do: "knob", at, id: String(param), v })); else if (!last) return;
  if (last) edit(() => { const it = lyItem(at); if (it) it.knobs = { ...(it.knobs || {}), [param]: +v.toFixed(5) }; });
}

/** A knob of either kind: the plugin's own words for its value, once it has said them. */
function hzKnob(q, live, done) {
  const k = { name: q.name, unit: "", kind: q.steps > 0 && q.steps <= 64 ? "int" : "lin", lo: 0, hi: q.steps > 0 && q.steps <= 64 ? q.steps : 1, text: q.text, at: q.value };
  k.say = (n) => q.words ? hzWords(q.words, n) : (Math.abs(n - k.at) < 1e-4 && k.text ? k.text : q.steps > 0 && q.steps <= 64 ? `${Math.round(n * q.steps)}` : Math.round(n * 100) + "%");
  const node = lyKnob(k, q.value, () => q.def ?? q.value, live, done); node.dataset.id = q.id ?? q.param; node.k = k;
  node.told = (v, words) => { k.at = v; k.text = words; const b = $("b", node); if (b && words && !node.classList.contains("held")) b.textContent = words; node.ariaValueText = words || ""; };
  return node;
}

/** The panel. `f`: {at, fl: true for FL's own (index, slot, plugin), kept()} */
function hzFace(f) {
  const top = el("header"), name = el("div", "ly-name"), tools = el("div", "hz-tools"), find = el("input", "find"), main = el("div", "ly-main hz-main"), grid = el("div", "hz-grid"), foot = el("div", "hz-foot");
  f.el = el("div", "ly hz"); f.cv = el("canvas", "hz-scope"); f.wave = new Float32Array(512); f.level = 0; f.rev = -1; f.knobs = new Map(); f.draws = [];
  f.el.dataset.plays = f.fl ? "fl" : "here"; f.el.dataset.at = f.at; f.el.style.setProperty("--c", f.color || "#a6f04f"); f.el.style.setProperty("--c2", "#fff");
  f.title = el("b", "", f.name || "Plugin"); f.small = el("small", "", f.fl ? APART ? "Plays here in FruityLang" : "Drawn and turned here, FL follows" : "Plays here in FruityLang"); name.append(f.title, f.small);
  f.badge = el("span", "hz-badge", "Here"); f.badge.title = "FruityLang plays it itself"; f.badge.hidden = !!f.fl;
  find.placeholder = "Find a knob"; find.spellcheck = false; find.ariaLabel = "Find a knob"; find.oninput = () => { clearTimeout(f.findT); f.findT = setTimeout(() => hzFill(f), 150); }; find.onkeydown = (e) => e.stopPropagation(); f.find = find;
  tools.append(find); if (!f.fl) { f.open = btn("Its window", "hz-open", async () => { if (f.dockEl) return dkShut(f); if (!await dkOpen(f)) hzWindow(f, !f.window); }, "The plugin's own window, or a panel with all of its knobs"); tools.append(f.open); }
  top.append(name, f.badge, tools); main.append(grid); f.grid = grid; f.foot = foot; f.el.append(f.cv, top, main, foot);
  if (f.channel !== undefined && f.instrument) f.el.append(lyKeys(f));
  HZ.faces.add(f); if (!HZ.raf) HZ.raf = requestAnimationFrame(hzFrame); hzLoad(f); return f;
}
async function hzLoad(f) {
  let r; try { r = f.fl ? await hzFLParams(f, 0) : await api("GET", `/hosted?at=${encodeURIComponent(f.at)}`, undefined, { quiet: true }); } catch (e) { if (f.fl && clNone(f)) return; f.grid.replaceChildren(el("p", "hz-empty", f.fl ? (e.message && !/^HTTP/.test(e.message) ? e.message : "Its knobs show here once FL Studio has had this song open") : e.message || "It can't be played here")); return; }
  if (f.gone) return; if (!f.fl) { f.params = r.params; f.title.textContent = r.name; f.small.textContent = `${r.vendor ? r.vendor + " · " : ""}Plays here in FruityLang${r.fl ? ", and in FL as you turn it" : ""}`; f.rev = r.rev; f.window = r.window; hzOpenShown(f); if (r.dead) hzDead(f); }
  if (f.fl) { if (await skFace(f)) f.shown = true; else if (!f.gone && clFace(f)) { f.shown = true; skOffer(f); } try { while (f.more && f.params.length < 64 && !f.gone) await hzFLParams(f, f.more); } catch { /* the rest is behind "More knobs" */ } if (f.gone) return; hzSays(f, r); hzKeep(f); if (f.look) return; }
  else f.foot.textContent = `${hzPlural(f.params.length, "knob")} · VST3`;
  hzFill(f, !f.shown); f.shown = true; if (!f.fl && !r.dead) dkOpen(f);
}
/** Which sound it has here, and whether FL has it yet. */
function hzSays(f, r) {
  f.said = r;
  const ours = r.here !== undefined, what_ = !ours ? "FL's" : r.same ? "Here" : r.here ? "Stand-in" : "Only in FL"; f.badge.hidden = false; f.badge.textContent = what_; f.el.dataset.plays = r.here ? "here" : "fl";
  f.small.textContent = !ours ? "FL has this one, it isn't in the song here" : r.same ? (APART ? "Plays here" : "Plays here, FL follows") : r.here ? `${r.here} plays in its place here, FL Studio plays its own` : "Only FL Studio can make its sound. Left out when FruityLang plays";
  f.badge.title = !ours ? "Its knobs are turned in FL as you move them" : r.same ? "FruityLang does what this plugin does by itself. FL plays its own" : r.here ? "The nearest sound FruityLang has. The finished song, played or exported by FL, has the plugin's own" : "Its knobs are kept in the song and turned in FL";
  f.foot.textContent = `${hzPlural(f.params.length, "knob")}${f.more ? " so far" : ""}${APART ? "" : r.fl || !ours ? " · in step with FL" : " · FL gets it when it opens the song"}`;
}
/** Turned in FL, undone, moved by another page: the knobs here go along. */
async function hzKeep(f) {
  if (f.keeping) return; f.keeping = true;
  while (!f.gone) {
    await nap(1000); if (f.gone || !f.el.isConnected && f.shown) break; if (document.hidden || f.el.offsetParent === null || $(".held", f.el) || performance.now() - (f.sent || 0) < 1200) continue;
    let r, all = [], from = 0; const many = f.params.length;
    try { if (f.look) { [r, all] = await clNews(f); } else do { r = await api("GET", `/plugins/params?index=${f.index}&slot=${f.slot}&start=${from}`, undefined, { quiet: true }); all = [...all, ...r.params]; from = r.more; } while (from && all.length < Math.min(many, 96)); } catch { continue; }
    if (f.gone || $(".held", f.el) || performance.now() - (f.sent || 0) < 1200) continue; hzSays(f, r);
    for (const q of all) { const p = f.params.find(x => x.param === q.param); if (!p || (p.value === q.value && p.text === q.text)) continue; p.value = q.value; p.text = q.text; const n = f.knobs.get(q.param); if (n) { n.set(q.value); n.told(q.value, q.text); } f.moved = true; }
  }
  f.keeping = false;
}
/** FL's own plugin: its knobs, a page at a time, from FL. */
async function hzFLParams(f, start) {
  const r = await api("GET", `/plugins/params?index=${f.index}&slot=${f.slot}&start=${start}&all=true`, undefined, { quiet: true }); f.plug = r.key || String(r.plugin || f.name || "").toLowerCase();
  f.params = start ? [...f.params, ...r.params] : r.params; f.more = r.more; if (r.plugin && !f.name) f.title.textContent = r.plugin; return r;
}
function hzFill(f, first) {
  const q = f.find.value.trim().toLowerCase(), some = f.params.filter(p => !q || p.name.toLowerCase().includes(q)).slice(0, 96); f.knobs.clear();
  const nodes = some.map(p => { const id = f.fl ? p.param : p.id, n = hzKnob(p, (v) => hzTurn(f, p, v), (v) => hzTurn(f, p, v, true)); f.knobs.set(id, n); return n; });
  f.grid.replaceChildren(...(q ? nodes : hzSections(some, nodes))); if (!nodes.length) f.grid.append(el("p", "hz-empty", q ? "No knob by that name" : "It has no knobs to show"));
  if (f.fl && f.more) f.grid.append(btn("More knobs", "btn hz-more", async () => { try { await hzFLParams(f, f.more); } catch { return; } hzFill(f); }));
  hzCurveOn(f); if (first) nodes.slice(0, 24).forEach((n, i) => spring(n, [{ opacity: 0, transform: "translateY(14px) scale(.9)" }, { opacity: 1, transform: "none" }], { ms: 420, delay: i * 14 }));
}
/** Knobs that belong together, under one word: "Band 1 level, Band 1 freq", "LFO - Speed". */
function hzSections(some, nodes) {
  const of = (n) => { const m = /^(.*\S) - \S/.exec(n) || /^((?:Bank|Band|LFO|Operator|OSC|Osc|Oscillator|Filter|Env|Envelope|Reverb|Feedback|Input|Output|Delay|Modulation|Diffusion|Comp|Limiter|Gate|Low|Mid|High|H|M|L)(?: \d+)?) \S/.exec(n); return m ? m[1] : ""; };
  const names = some.map(p => of(p.name)), many = new Map(), secs = new Map(); names.forEach(n => n && many.set(n, (many.get(n) || 0) + 1));
  nodes.forEach((n, i) => {
    const name = many.get(names[i]) > 2 ? names[i] : ""; if (!secs.has(name)) { const box = el("section"); if (name) box.append(el("h5", "", name)); secs.set(name, box); } secs.get(name).append(n);
    if (name) { const s = $("span", n), short = some[i].name.slice(name.length).replace(/^ (- )?/, ""); if (s && short) s.textContent = short[0].toUpperCase() + short.slice(1); n.title = `${some[i].name}. ${n.title}`; }
  });
  return [...secs.values()];
}
/** An equaliser is drawn as one: its curve, and a dot to drag for every band. */
const HZ_BANDS = [63, 250, 500, 1500, 3000, 5000, 8000];
function hzCurveOn(f) {
  if (f.curve || !f.fl || f.look && !f.eqAt || !f.params.some(p => p.name === "Band 7 level")) return;
  const cv = f.curve = el("canvas", "hz-curve"), by = (n, w) => f.params.find(p => p.name === `Band ${n} ${w}`); f.el.classList.add("hz-eq"); f.grid.before(cv); cv.title = "Drag a dot: sideways for the pitch, up for the level. Scroll for the width";
  f.bands = [1, 2, 3, 4, 5, 6, 7].map(n => ({ n, level: by(n, "level"), freq: by(n, "freq"), width: by(n, "width"), type: by(n, "type") })).filter(b => b.level);
  const near = (e) => { const r = cv.getBoundingClientRect(), x = (e.clientX - r.left) / r.width; return f.bands.reduce((a, b) => (Math.abs(hzAt(b) - x) < Math.abs(hzAt(a) - x) ? b : a)); };
  const put = (p, v, last) => { if (!p) return; v = Math.max(0, Math.min(1, v)); const n = f.knobs.get(p.param); if (n) n.set(v); f.sentTo = p; f.sent = 0; hzTurn(f, p, v, last); if (n) n.told(v, p.words ? hzWords(p.words, v) : Math.round(v * 100) + "%"); };
  cv.onpointerdown = (e) => {
    e.preventDefault(); cv.setPointerCapture(e.pointerId); const b = f.band = near(e), r = cv.getBoundingClientRect(), dx = hzAt(b) - (e.clientX - r.left) / r.width, dy = b.level.value - (1 - (e.clientY - r.top) / r.height); let moved = false; cv.classList.add("held");
    const to = (ev, last) => { if (!last && Math.hypot(ev.clientX - e.clientX, ev.clientY - e.clientY) > 2) moved = true; if (!moved) return; if (b.freq) put(b.freq, (ev.clientX - r.left) / r.width + dx, last); put(b.level, 1 - (ev.clientY - r.top) / r.height + dy, last); };
    cv.onpointermove = (ev) => to(ev); cv.onpointerup = cv.onpointercancel = (ev) => { to(ev, true); cv.onpointermove = null; cv.onpointerup = cv.onpointercancel = null; cv.classList.remove("held"); };
  };
  cv.ondblclick = (e) => put(near(e).level, .5, true); let w;
  cv.addEventListener("wheel", (e) => { e.preventDefault(); e.stopPropagation(); const b = near(e); if (!b.width) return; put(b.width, b.width.value + (e.deltaY < 0 ? .04 : -.04)); clearTimeout(w); w = setTimeout(() => put(b.width, b.width.value, true), 200); }, { passive: false });
}
/** Where a band stands from left (20 Hz) to right (20 kHz). */
const hzAt = (b) => (b.freq ? b.freq.value : Math.log(HZ_BANDS[b.n - 1] / 20) / Math.log(1000));
function hzCurve(f, c) {
  const cv = f.curve, w = cv.clientWidth, h = cv.clientHeight; if (!w) return; const g = sizeCanvas(cv, w, h), at = (x) => {
    let v = 0; for (const b of f.bands) {
      const o = (x - hzAt(b)) * 9.966, wide = b.width ? .25 + b.width.value * 3 : .8, gain = (b.level.value - .5) * 2, k = b.type ? Math.round(b.type.value * 7) : b.n === 1 ? 5 : b.n === 7 ? 7 : 6;
      v += k === 5 ? gain / (1 + Math.exp(o * 2.4 / wide)) : k === 7 ? gain / (1 + Math.exp(-o * 2.4 / wide)) : k === 1 ? -Math.max(0, o) * .7 : k === 3 ? Math.min(0, o) * .7 : k === 0 ? 0 : k === 2 ? -Math.min(2, o * o * .5) : k === 4 ? -2 * Math.exp(-o * o * 6 / wide) : gain * Math.exp(-o * o * 1.4 / (wide * wide));
    } return v; };
  const y = (v) => h / 2 - Math.max(-1.1, Math.min(1.1, v)) * h / 2 * .94; g.clearRect(0, 0, w, h); g.strokeStyle = "#ffffff14"; g.lineWidth = 1; g.beginPath(); for (const hz of [100, 1000, 10000]) { const x = Math.log(hz / 20) / Math.log(1000) * w; g.moveTo(x, 0); g.lineTo(x, h); } g.moveTo(0, h / 2); g.lineTo(w, h / 2); g.stroke();
  const line = new Path2D(); for (let i = 0; i <= 160; i++) { const x = i / 160; i ? line.lineTo(x * w, y(at(x))) : line.moveTo(0, y(at(0))); }
  const under = new Path2D(line); under.lineTo(w, h / 2); under.lineTo(0, h / 2); g.fillStyle = c; g.globalAlpha = .16; g.fill(under); g.strokeStyle = c; for (const [k, a] of [[7, .12], [2.2, 1]]) { g.lineWidth = k; g.globalAlpha = a; g.stroke(line); }
  for (const b of f.bands) { const on = f.band === b, x = hzAt(b) * w, z = y((b.level.value - .5) * 2); g.globalAlpha = 1; g.fillStyle = on ? "#fff" : c; g.beginPath(); g.arc(x, z, on ? 6 : 4.5, 0, 7); g.fill(); g.fillStyle = "#000"; g.font = "600 8px system-ui"; g.textAlign = "center"; g.fillText(b.n, x, z + 3); } g.globalAlpha = 1;
}
/** A knob moves: heard at once (here, or in FL), kept in the song when it is let go. */
async function hzTurn(f, p, v, last) {
  const id = f.fl ? p.param : p.id, node = f.knobs.get(id), now = performance.now(); p.value = v; mlTouch(`knob:${f.at}:${id}`, v);
  if (!last) {  // while it turns: the quickest way there, a few dozen times a second at most
    if (now - (f.sent || 0) < 30) return; f.sent = now;
    if (!f.fl && LIVE && LIVE.readyState === 1) return LIVE.send(JSON.stringify({ do: "knob", at: f.at, id: String(p.id), v }));
  }
  try {
    if (f.fl) { f.sent = now; await hzSend(f.at, f.index, f.slot, p.param, v, last); if (last && !p.words) setTimeout(() => hzFLText(f, p), 250); return; }
    const r = await api("POST", "/hosted/knob", { at: f.at, id: p.id, value: v }, { quiet: true }); p.text = r.text; if (node) node.told(v, r.text);
  } catch { return; }
  if (last && !f.fl) edit(() => { const it = lyItem(f.at); if (it) it.knobs = { ...(it.knobs || {}), [p.id]: +v.toFixed(5) }; });
}
async function hzFLText(f, p) {
  try { const r = await api("GET", `/plugins/params?index=${f.index}&slot=${f.slot}&start=${p.param}&find=${encodeURIComponent(p.name)}`, undefined, { quiet: true }); const q = r.params.find(x => x.param === p.param); if (q) { p.text = q.text; const n = f.knobs.get(p.param); if (n) n.told(q.value, q.text); } } catch { /* FL went away */ }
}

// ── its own window, and what it changes there ────────────────────────────
async function hzWindow(f, on) {
  try { const r = await api("POST", "/hosted/window", { at: f.at, on }); f.window = r.window; if (on && !r.window) toast("It has no window of its own", true); } catch { return; }
  hzOpenShown(f); if (f.window) hzWatch(f);
}
const hzOpenShown = (f) => { if (f.open && !f.dockEl) { f.open.classList.toggle("on", !!f.window); f.open.textContent = f.window ? "Close its window" : "Its window"; } };
/** While its window shows: what is turned there comes into the song, and into FL. */
async function hzWatch(f) {
  if (f.watching) return; f.watching = true; let calm = 0, seen = f.rev;
  while (!f.gone && f.el.isConnected) {
    await nap(500); let r; try { r = await api("GET", `/hosted/seen?at=${encodeURIComponent(f.at)}`, undefined, { quiet: true }); } catch { break; }
    if (r.dead) { if (f.dockEl) dkShut(f); hzDead(f); break; } if (f.dockEl && r.size) dkSize(f, r.size);
    if (r.rev !== seen) { seen = r.rev; calm = 0; continue; }
    if (seen !== f.rev && ++calm >= 2) { f.rev = seen; await hzTake(f); }
    if (!r.window) { f.window = false; hzOpenShown(f); if (seen === f.rev) break; }
  }
  f.watching = false;
}
async function hzTake(f) {
  let r; try { r = await api("POST", "/hosted/take", { at: f.at }, { quiet: true }); } catch { return; }
  edit(() => { const it = lyItem(f.at); if (it) { it.state = r.state; it.knobs = {}; } });
  try { const now = await api("GET", `/hosted?at=${encodeURIComponent(f.at)}`, undefined, { quiet: true }); f.params = now.params; for (const p of now.params) { const n = f.knobs.get(p.id); if (n) { n.set(p.value); n.told(p.value, p.text); } } } catch { /* gone */ }
}
function hzDead(f) { f.el.classList.add("dead"); f.small.textContent = "It crashed, so FruityLang stopped it. The rest plays on"; f.badge.textContent = "Stopped"; }

// ── the picture: the sound itself, glowing on black ─────────────────────
function hzFrame(t) {
  for (const f of HZ.faces) if (f.gone || !f.el.isConnected) HZ.faces.delete(f); if (!HZ.faces.size) { HZ.raf = 0; return; } HZ.raf = requestAnimationFrame(hzFrame); if (document.hidden) return;
  for (const f of HZ.faces) {
    if (t - (f.drawn || 0) < (still.matches ? 400 : 33)) continue; f.drawn = t;
    if (!f.asking && t - (f.asked || 0) > 60) { f.asking = true; f.asked = t; hzListen(f).finally(() => (f.asking = false)); }
    if (f.look) { (f.skin ? skDraw : clDraw)(f, t); continue; }
    const cv = f.cv, w = cv.clientWidth, h = cv.clientHeight; if (!w) continue; const g = sizeCanvas(cv, w, h), c = getComputedStyle(f.el).getPropertyValue("--c").trim() || "#a6f04f", mid = h * .62;
    g.fillStyle = "#000"; g.fillRect(0, 0, w, h); g.globalCompositeOperation = "lighter";
    for (const [width, alpha] of [[7, .08], [3, .22], [1.4, .9]]) {
      g.strokeStyle = c; g.globalAlpha = alpha; g.lineWidth = width; g.beginPath();
      for (let i = 0; i < 128; i++) { const v = (f.fl ? Math.sin(i / 9 + t / 900) * .02 * Math.sin(i / 128 * Math.PI) : 0) + (f.wave[i * 4] || 0), x = i / 127 * w, y = mid - v * h * .9; i ? g.lineTo(x, y) : g.moveTo(x, y); }
      g.stroke();
    }
    g.globalAlpha = .1 + f.level * .5; const glow = g.createRadialGradient(w / 2, mid, 0, w / 2, mid, w * .55); glow.addColorStop(0, c); glow.addColorStop(1, "transparent"); g.fillStyle = glow; g.fillRect(0, 0, w, h); g.globalAlpha = 1; g.globalCompositeOperation = "source-over";
    if (f.curve) hzCurve(f, c); f.level *= .92;
  }
}
async function hzListen(f) {
  let d; try { const r = await fetch(`/api/v1/suite/scope?at=${encodeURIComponent(f.at)}`, { headers: { "X-Fruity-Token": TOKEN } }); if (!r.ok) return; d = new Float32Array(await r.arrayBuffer()); } catch { return; }
  if (d.length < 523) return; f.level = Math.max(f.level, Math.min(1, (d[0] + d[1]) * .9)); f.wave.set(d.subarray(11, 523));
}

// ── in a box ─────────────────────────────────────────────────────────────
/** Another maker's VST3 in the song, in a box. */
function hzOpen(at) {
  const it = P && lyItem(at); if (!it) return null; const ch = at.startsWith("ch:") ? +at.slice(3) : undefined, plug = (ALL_PLUGINS.list || []).find(p => p.path && p.path.toLowerCase() === String(it.sound || it.preset).toLowerCase());
  return hzFace({ at, name: it.name, channel: ch, instrument: ch !== undefined, octave: 0, key: (note, v) => { if (ch !== undefined) sendNote(CH.find(c => c.index === ch) || { index: ch, name: it.name, away: true }, note, v); }, color: plug ? hue(plug.group || plug.name) : undefined });
}
/** ".../Generators/Sytrus/Pad/Choir.fst" is Sytrus. */
const hzMaker = (path) => { const m = /[\\/](?:Generators|Effects)[\\/]([^\\/]+)[\\/]/i.exec(path || ""); return m && !/^(VST3?|New|Fruity|CLAP)$/i.test(m[1]) ? m[1] : ""; };
/** FL's own plugin in a box. An effect also gets its mix and bypass, a synth its keys. */
function hzFL(b, a) {
  const i = b.kind === "ch" ? b.index : b.insert, slot = b.kind === "ch" ? -1 : b.slot, ch = b.kind === "ch", name = ch ? ((ALL_PLUGINS.list || []).find(p => p.path === a.path) || {}).name || hzMaker(a.path) || a.name : a.plugin || a.name;
  const f = hzFace({ at: b.key, fl: true, index: i, slot, name, color: hue(name), channel: ch ? i : undefined, instrument: ch, octave: 0, key: (note, v) => sendNote(CH.find(c => c.index === i) || { index: i, name: a.name, away: true }, note, v) });
  if (b.kind === "fx") {
    const m = MX.find(x => x.index === i), kept = lyItem(b.key), [mix, on] = kept ? [kept.mix ?? 1, kept.on !== false] : ((m && m.mix) || {})[slot] || [1, true], row = el("div", "hz-fx");
    row.append(slider("Mix", mix, (v) => mixEdit([{ do: "effect", insert: i, slot, mix: v }])), btn(on ? "Bypass" : "Turn on", "btn", () => mixEdit([{ do: "effect", insert: i, slot, on: !on }]).then(() => show(b, "knobs"))), btn("Remove", "btn", () => { closeBox(b); mixEdit([{ do: "remove_effect", insert: i, slot }]); }));
    f.el.append(row);
  }
  b.face = f; return f.el;
}

// ── a VST3 FL hasn't scanned: FruityLang tries it, then it can go in the song ──
async function hzUse(p, from) {
  toast(`Trying ${p.name}`); let r; try { r = await api("GET", `/hosted/probe?path=${encodeURIComponent(p.path)}`); } catch { return; }
  const ok = r.sounds.filter(s => s.ok); if (!ok.length) return toast(`${p.name} can't be played here: ${r.why || r.sounds.map(s => s.why).find(Boolean) || "it didn't load"}`, true);
  const s = ok[0], path = r.sounds.length > 1 ? `${p.path}|${s.cid}` : p.path; p.kind = s.kind; p.plays = "here";
  usePlugin({ ...p, kind: s.kind, path, name: s.name || p.name }, undefined, from);
}
