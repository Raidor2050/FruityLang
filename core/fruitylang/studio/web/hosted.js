// Plugins that aren't ours, opened inside FruityLang as one knob panel in its own look.
//
//  - Another maker's VST3 plays right here (FruityLang hosts it, studio/foreign.py): its knobs are
//    heard at once, its own window can open beside the app, and what it is set to is kept in the
//    song and given to FL Studio (knob by knob when FL already has the song).
//  - FL's own plugins (Sytrus, Gross Beat, the Fruity effects...) only ever play inside FL: the
//    same panel shows their knobs, read from FL and turned in FL live, and says so.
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

/** A knob of either kind: the plugin's own words for its value, once it has said them. */
function hzKnob(q, live, done) {
  const k = { name: q.name, unit: "", kind: q.steps > 0 && q.steps <= 64 ? "int" : "lin", lo: 0, hi: q.steps > 0 && q.steps <= 64 ? q.steps : 1, text: q.text, at: q.value };
  k.say = (n) => (Math.abs(n - k.at) < 1e-4 && k.text ? k.text : q.steps > 0 && q.steps <= 64 ? `${Math.round(n * q.steps)}` : Math.round(n * 100) + "%");
  const node = lyKnob(k, q.value, () => q.def ?? q.value, live, done); node.dataset.id = q.id ?? q.param; node.k = k;
  node.told = (v, words) => { k.at = v; k.text = words; const b = $("b", node); if (b && words) b.textContent = words; node.ariaValueText = words || ""; };
  return node;
}

/** The panel. `f`: {at, fl: true for FL's own (index, slot, plugin), kept()} */
function hzFace(f) {
  const top = el("header"), name = el("div", "ly-name"), tools = el("div", "hz-tools"), find = el("input", "find"), main = el("div", "ly-main hz-main"), grid = el("div", "hz-grid"), foot = el("div", "hz-foot");
  f.el = el("div", "ly hz"); f.cv = el("canvas", "hz-scope"); f.wave = new Float32Array(512); f.level = 0; f.rev = -1; f.knobs = new Map();
  f.el.dataset.plays = f.fl ? "fl" : "here"; f.el.style.setProperty("--c", f.color || (f.fl ? "#7fd7ff" : "#a6f04f")); f.el.style.setProperty("--c2", "#fff");
  f.title = el("b", "", f.name || "Plugin"); f.small = el("small", "", f.fl ? "Plays in FL Studio" : "Plays here in FruityLang"); name.append(f.title, f.small);
  f.badge = el("span", "hz-badge", f.fl ? "FL Studio" : "Here"); f.badge.title = f.fl ? "FL's own plugin: its sound is made in FL. Its knobs are turned there as you move them" : "FruityLang plays it itself, FL or not. FL gets it with the song";
  find.placeholder = "Find a knob"; find.spellcheck = false; find.ariaLabel = "Find a knob"; find.oninput = () => { clearTimeout(f.findT); f.findT = setTimeout(() => hzFill(f), 150); }; find.onkeydown = (e) => e.stopPropagation(); f.find = find;
  tools.append(find); if (!f.fl) { f.open = btn("Its window", "hz-open", () => hzWindow(f, !f.window), "The plugin's own window, beside FruityLang"); tools.append(f.open); }
  top.append(name, f.badge, tools); main.append(grid); f.grid = grid; f.foot = foot; f.el.append(f.cv, top, main, foot);
  if (f.channel !== undefined && f.instrument) f.el.append(lyKeys(f));
  HZ.faces.add(f); if (!HZ.raf) HZ.raf = requestAnimationFrame(hzFrame); hzLoad(f); return f;
}
async function hzLoad(f) {
  let r; try { r = f.fl ? await hzFLParams(f, 0) : await api("GET", `/hosted?at=${encodeURIComponent(f.at)}`, undefined, { quiet: true }); } catch (e) { f.grid.replaceChildren(el("p", "hz-empty", f.fl ? (PROJ.open ? "FL doesn't offer any knobs for this one." : "It plays in FL Studio: open the song in FL to reach its knobs.") : e.message || "It can't be played here")); return; }
  if (f.gone) return; if (!f.fl) { f.params = r.params; f.title.textContent = r.name; f.small.textContent = `${r.vendor ? r.vendor + " · " : ""}Plays here in FruityLang${r.fl ? ", and in FL as you turn it" : ""}`; f.rev = r.rev; f.window = r.window; hzOpenShown(f); if (r.dead) hzDead(f); }
  f.foot.textContent = f.fl ? `${hzPlural(f.params.length, "knob")}${f.more ? " so far" : ""} · the sound is FL's` : `${hzPlural(f.params.length, "knob")} · VST3`; hzFill(f, true);
}
/** FL's own plugin: its knobs, a page at a time, from FL. */
async function hzFLParams(f, start) {
  const r = await api("GET", `/plugins/params?index=${f.index}&slot=${f.slot}&start=${start}`, undefined, { quiet: true });
  f.params = start ? [...f.params, ...r.params] : r.params; f.more = r.more; if (r.plugin && !f.name) f.title.textContent = r.plugin; return r;
}
function hzFill(f, first) {
  const q = f.find.value.trim().toLowerCase(), some = f.params.filter(p => !q || p.name.toLowerCase().includes(q)).slice(0, 96); f.knobs.clear();
  const nodes = some.map(p => { const id = f.fl ? p.param : p.id, n = hzKnob(p, (v) => hzTurn(f, p, v), (v) => hzTurn(f, p, v, true)); f.knobs.set(id, n); return n; });
  f.grid.replaceChildren(...nodes); if (!nodes.length) f.grid.append(el("p", "hz-empty", q ? "No knob by that name" : "It has no knobs to show"));
  if (f.fl && f.more) f.grid.append(btn("More knobs", "btn hz-more", async () => { try { await hzFLParams(f, f.more); } catch { return; } hzFill(f); }));
  if (first) nodes.slice(0, 24).forEach((n, i) => spring(n, [{ opacity: 0, transform: "translateY(14px) scale(.9)" }, { opacity: 1, transform: "none" }], { ms: 420, delay: i * 14 }));
}
/** A knob moves: heard at once (here, or in FL), kept in the song when it is let go. */
async function hzTurn(f, p, v, last) {
  const id = f.fl ? p.param : p.id, node = f.knobs.get(id), now = performance.now(); p.value = v;
  if (!last) {  // while it turns: the quickest way there, a few dozen times a second at most
    if (now - (f.sent || 0) < 30) return; f.sent = now;
    if (!f.fl && LIVE && LIVE.readyState === 1) return LIVE.send(JSON.stringify({ do: "knob", at: f.at, id: String(p.id), v }));
  }
  try {
    if (f.fl) { await api("POST", "/plugins/param", { index: f.index, slot: f.slot, param: p.param, value: v }, { quiet: true }); if (last) hzFLText(f, p); return; }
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
const hzOpenShown = (f) => { if (f.open) { f.open.classList.toggle("on", !!f.window); f.open.textContent = f.window ? "Close its window" : "Its window"; } };
/** While its window shows: what is turned there comes into the song, and into FL. */
async function hzWatch(f) {
  if (f.watching) return; f.watching = true; let calm = 0, seen = f.rev;
  while (!f.gone && f.el.isConnected) {
    await nap(500); let r; try { r = await api("GET", `/hosted/seen?at=${encodeURIComponent(f.at)}`, undefined, { quiet: true }); } catch { break; }
    if (r.dead) { hzDead(f); break; }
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
    if (!f.fl && !f.asking && t - (f.asked || 0) > 60) { f.asking = true; f.asked = t; hzListen(f).finally(() => (f.asking = false)); }
    const cv = f.cv, w = cv.clientWidth, h = cv.clientHeight; if (!w) continue; const g = sizeCanvas(cv, w, h), c = getComputedStyle(f.el).getPropertyValue("--c").trim() || "#a6f04f", mid = h * .62;
    g.fillStyle = "#000"; g.fillRect(0, 0, w, h); g.globalCompositeOperation = "lighter";
    for (const [width, alpha] of [[7, .08], [3, .22], [1.4, .9]]) {
      g.strokeStyle = c; g.globalAlpha = alpha; g.lineWidth = width; g.beginPath();
      for (let i = 0; i < 128; i++) { const v = f.fl ? Math.sin(i / 9 + t / 900) * .05 * Math.sin(i / 128 * Math.PI) : f.wave[i * 4] || 0, x = i / 127 * w, y = mid - v * h * .9; i ? g.lineTo(x, y) : g.moveTo(x, y); }
      g.stroke();
    }
    g.globalAlpha = .1 + f.level * .5; const glow = g.createRadialGradient(w / 2, mid, 0, w / 2, mid, w * .55); glow.addColorStop(0, c); glow.addColorStop(1, "transparent"); g.fillStyle = glow; g.fillRect(0, 0, w, h); g.globalAlpha = 1; g.globalCompositeOperation = "source-over";
    f.level *= .92;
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
/** FL's own plugin in a box: its knobs, turned in FL. An effect also gets its mix and bypass. */
function hzFL(b, a) {
  const i = b.kind === "ch" ? b.index : b.insert, slot = b.kind === "ch" ? -1 : b.slot, f = hzFace({ at: b.key, fl: true, index: i, slot, name: a.plugin || a.name });
  if (b.kind === "fx") {
    const m = MX.find(x => x.index === i), [mix, on] = ((m && m.mix) || {})[slot] || [1, true], row = el("div", "hz-fx");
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
