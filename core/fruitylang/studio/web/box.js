// The box: a channel's VST, an effect or an audio clip, opened inside the Studio. A plugin shows
// FL's own window, live, and takes the mouse; a sound shows its wave. It slides in from the left.
// It can be put away as a tab in the side panel, or down into the row of open sounds, where a
// click picks what the computer's keys play.
"use strict";

const BOXES = new Map();  // "ch:3" or "fx:2:0" -> box
let typing = localStorage.typing === "on", boxZ = 12;
const ICON = {
  side: '<svg viewBox="0 0 16 16"><rect x="1.5" y="2.5" width="13" height="11" rx="2"/><path d="M10.5 2.5v11M4 8h3.5M6 6l2 2-2 2"/></svg>',
  down: '<svg viewBox="0 0 16 16"><rect x="1.5" y="2.5" width="13" height="11" rx="2"/><path d="M1.5 10.5h13M8 4.5v3.4M6 6.4l2 2 2-2"/></svg>',
  close: '<svg viewBox="0 0 16 16"><path d="M4 4l8 8M12 4l-8 8"/></svg>',
  prev: '<svg viewBox="0 0 16 16"><path d="M10 3.5 5.5 8l4.5 4.5"/></svg>', next: '<svg viewBox="0 0 16 16"><path d="M6 3.5 10.5 8 6 12.5"/></svg>',
  up: '<svg viewBox="0 0 16 16"><path d="M9.5 6.5 14 2M10 2h4v4M6.5 9.5 2 14M6 14H2v-4"/></svg>',
};
const icon = (name, title, act, cls = "") => { const b = btn("", "ib " + cls, act, title); b.innerHTML = ICON[name]; b.ariaLabel = title; return b; };
const chOf = (b) => CH.find(c => c.index === b.index);
const FACES = new Map();  // box key -> its last picture, this session
const faceKey = (b, a) => `face:${b.kind}:${(a.plugin || a.name || "").toLowerCase()}`;
/** The plugin as it looked last time, drawn here first: FL's own window takes its place when it comes. */
function ghostFace(b, a) {
  const img = FACES.get(b.key); let url = ""; if (!img) { try { url = localStorage[faceKey(b, a)] || ""; } catch { url = ""; } if (!url) return null; }
  b.ghost = true; b.pic.classList.add("ghost");
  if (img) { b.pic.width = img.width; b.pic.height = img.height; b.pic.getContext("2d").putImageData(img, 0, 0); }
  else { const im = new Image(); im.onload = () => { if (!b.ghost || b.id) return; b.pic.width = im.naturalWidth; b.pic.height = im.naturalHeight; b.pic.getContext("2d").drawImage(im, 0, 0); fitBox(b); }; im.src = url; }
  const w = el("div", "bx-ghost"); w.append(b.pic, el("span", "", "Opening in FL")); return w;
}
/** Keep a picture of it for next time (the newest dozen plugins). */
function keepFace(b) {
  const a = about(b); if (!a || !b.pic.width || b.ghost || b.page !== "window") return;
  try {
    const k = faceKey(b, a), keys = JSON.parse(localStorage.faceKeys || "[]").filter(x => x !== k); keys.unshift(k);
    for (const old of keys.splice(12)) localStorage.removeItem(old);
    localStorage[k] = b.pic.toDataURL("image/jpeg", .74); localStorage.faceKeys = JSON.stringify(keys);
  } catch { /* full: it's only a head start */ }
}

// ── what a box is about ──────────────────────────────────────────────────
function about(b) {
  if (b.kind === "ch") {
    const c = chOf(b), ins = P.rack[b.index]; if (!c && !ins) return null; const sound = ins ? ins.source || ins.sound : "";
    return { name: c ? c.name : ins.name, color: hexOf(c || { index: b.index, hex: ins.color }, null), sample: isSample(sound), path: sound, plays: ins ? ins.sound : "", away: !c || !!c.away, plugin: sound && !isSample(sound) ? sound.split(/[\\/]/).pop().replace(/\.fst$/i, "") : "" };
  }
  const m = MX.find(x => x.index === b.insert), name = (m && (m.effects || {})[b.slot]) || Object(((P.mixer || {})[b.insert] || {}).effects)[b.slot]?.name; if (!name) return null;
  return { name: String(name), on: m ? m.name : `Mixer ${b.insert}`, color: m ? m.hex || (m.color ? cssColor(m.color) : "#ff8a3d") : "#ff8a3d", plugin: String(name).split(":")[0], away: !PROJ.open };
}
const openChannel = (index) => openBox({ kind: "ch", index });
const openEffect = (insert, slot) => openBox({ kind: "fx", insert: +insert, slot: +slot });

function openBox(what) {
  const key = what.kind === "ch" ? `ch:${what.index}` : `fx:${what.insert}:${what.slot}`, old = BOXES.get(key);
  if (what.kind === "ch") playWith(what.index);
  if (old) { old.docked ? restore(old) : front(old); return old; }
  const b = { ...what, key, id: 0, mark: "", docked: "", page: "", pic: el("canvas", "face"), el: el("section", "box"), hot: 0, tries: 0 }, a = about(b); if (!a) return null;
  BOXES.set(key, b); build(b, a); $("#boxes").append(b.el); place(b); front(b);
  slideIn(b); if (b.page !== "suite") connectBox(b); renderDocks(); return b;
}
function slideIn(b) {
  const far = b.el.getBoundingClientRect().right + 40;
  spring(b.el, [{ transform: `translateX(${-far}px) rotate(-2.5deg)`, opacity: .4 }, { transform: "none", opacity: 1 }], { ms: 720 });
}
function front(b) { b.el.style.zIndex = ++boxZ > 18 ? (boxZ = 12, [...BOXES.values()].forEach(x => (x.el.style.zIndex = 12)), 13) : boxZ; $$(".box.front").forEach(x => x.classList.remove("front")); b.el.classList.add("front"); }
function place(b) {
  const open = [...BOXES.values()].filter(x => x !== b && !x.docked).length, w = b.el.offsetWidth, room = mainWide();
  b.el.style.left = Math.max(10, Math.min(room - w - 14, 26 + open * 30)) + "px"; b.el.style.top = 74 + open * 28 % 140 + "px"; fitBox(b);
}
/** Never larger than the room there is; the picture keeps its shape. */
function fitBox(b) {
  if (b.page === "suite") return void (b.el.style.width = Math.round(Math.max(420, Math.min(mainWide() - 60, (innerHeight - 210 - (DECK.on ? $("#deck").offsetHeight || 236 : 0)) * 1.6, 860))) + "px");
  const w = b.pic.width, h = b.pic.height; if (!(b.id || b.ghost) || b.page !== "window" || !w) { b.el.style.width = ""; return; }
  const dpr = devicePixelRatio || 1, roomW = mainWide() - 50, roomH = innerHeight - 190 - (DECK.on ? $("#deck").offsetHeight || 236 : 0), s = Math.min(1 / dpr, roomW / w, roomH / h), min = Math.max(w * s, 340);
  b.el.style.width = Math.round(min) + "px"; b.pic.style.width = Math.round(w * s) + "px"; b.pic.style.height = Math.round(h * s) + "px";
  const r = b.el.getBoundingClientRect(); if (!b.moved && r.right > mainWide() - 8) b.el.style.left = Math.max(10, mainWide() - r.width - 14) + "px";
}

function build(b, a) {
  const head = el("header"), name = el("div", "bx-name"), tabs = el("div", "seg"), body = el("div", "bx-body"); b.body = body; b.tabs = tabs; b.el.style.setProperty("--c", a.color); b.el.dataset.key = b.key;
  name.append(el("i"), el("b", "", a.name), el("small", "", b.kind === "fx" ? a.on : a.sample ? "Audio clip" : a.plugin === a.name ? "" : a.plugin));
  b.steps = el("div", "bx-steps"); b.steps.append(icon("prev", "Previous preset", () => preset(b, -1)), icon("next", "Next preset", () => preset(b, 1)));
  head.append(name, b.steps, tabs, icon("down", "Minimize into the rack below, to play it from there", () => dock(b, "bottom")), icon("side", "Minimize to a tab in the side panel", () => dock(b, "side")), icon("close", "Close (Esc)", () => closeBox(b)));
  b.el.replaceChildren(head, body); b.el.addEventListener("pointerdown", () => { front(b); if (b.kind === "ch") playWith(b.index); }, true);
  head.onpointerdown = (e) => {
    if (e.button || e.target.closest("button")) return; e.preventDefault(); const r = b.el.getBoundingClientRect(), dx = e.clientX - r.left, dy = e.clientY - r.top; b.el.classList.add("held");
    const mv = (ev) => { b.moved = true; b.el.style.left = Math.max(60 - r.width, Math.min(innerWidth - 60, ev.clientX - dx)) + "px"; b.el.style.top = Math.max(58, Math.min(innerHeight - 90, ev.clientY - dy)) + "px"; };
    const up = () => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); b.el.classList.remove("held"); }; addEventListener("pointermove", mv); addEventListener("pointerup", up);
  };
  head.ondblclick = (e) => { if (!e.target.closest("button")) dock(b, "bottom"); };
  wireFace(b); show(b, a.sample ? "wave" : lyBox(b) ? "suite" : "window");
}
/** Which side of it is showing: FL's window, the wave, or our own sliders. */
function show(b, page) {
  const a = about(b); if (!a) return closeBox(b); b.page = page; b.el.dataset.page = page;
  if (b.face && page !== "suite") { b.face.gone = true; b.face = null; }
  const pages = a.sample ? [["wave", "Wave"], ["window", "In FL"]] : lyBox(b) ? [["suite", "Plugin"], ...(a.away ? [] : [["window", "In FL"]])] : [["window", "Window"], ["knobs", "Controls"]];
  b.tabs.replaceChildren(...pages.map(([p, t]) => btn(t, p === page ? "on" : "", () => { if (b.page !== p) { show(b, p); spring(b.body, [{ opacity: 0, transform: "translateX(26px)" }, { opacity: 1, transform: "none" }], { ms: 420 }); } })));
  b.steps.hidden = page !== "window" || !b.id || a.sample;
  if (page === "suite") { b.face = lyOpen(b.key); if (!b.face) return show(b, "window"); b.body.replaceChildren(b.face.el); fitBox(b); return; }
  if (page === "wave") b.body.replaceChildren(...wavePage(b, a)); else if (page === "knobs") b.body.replaceChildren(knobPage(b, a)); else { b.body.replaceChildren(b.id ? b.pic : ghostFace(b, a) || waiting(b, a)); if (b.id) b.hot = performance.now() + 500; else if (b.tried || lyBox(b)) connectBox(b); }
  fitBox(b);
}
function waiting(b, a, text) {
  const w = el("div", "bx-wait"), art = el("img"); art.alt = ""; if (a.plugin) allPlugins().then(x => x.list.find(p => p.name.toLowerCase() === a.plugin.toLowerCase()) || { name: a.plugin }).then(artURL).then(u => (art.src = u)).catch(quietly); else art.hidden = true;
  w.append(art, el("p", "", text || "Opening its window")); if (text) w.append(btn(PROJ.open ? "Update FL" : "Open in FL", "btn hot", () => openInFL().then(() => connectBox(b)))); return w;
}

/** Does it hold one of our own plugins? Their window is ours to draw. */
const lyBox = (b) => { const it = P && lyItem(b.key); return !!(it && lyOf(it.sound || it.preset)); };

// ── FL's window, live ────────────────────────────────────────────────────
async function connectBox(b) {
  if (b.joining) return; const a = about(b); if (!a) return; b.tried = true;
  if (a.away) { b.id = 0; if (b.page === "window") b.body.replaceChildren(waiting(b, a, "This song isn't open in FL Studio, where its window lives.")); return; }
  b.joining = true; let r = null, why = "";
  try { r = await api("POST", "/faces", b.kind === "ch" ? { channel: b.index, name: (chOf(b) || {}).name || "" } : { insert: b.insert, slot: b.slot, name: (MX.find(m => m.index === b.insert) || {}).name || "" }, { quiet: true }); } catch (e) { why = e.message; }
  b.joining = false; if (BOXES.get(b.key) !== b) { if (r && !BOXES.has(b.key)) api("DELETE", `/faces/${r.id}`, undefined, { quiet: true }).catch(quietly); return; }
  if (!r) {
    b.id = 0; if (b.page !== "window") return;
    if (b.kind === "fx" && /no window/.test(why)) return show(b, "knobs");  // a few of FL's own effects won't open by themselves
    b.body.replaceChildren(waiting(b, a, why)); return;
  }
  const keep = b.ghost && b.pic.width === r.width && b.pic.height === r.height;  // same size: the old picture stays until the new one is in
  b.ghost = false; b.pic.classList.toggle("ghost", false); b.id = r.id; b.mark = ""; if (!keep) { b.pic.width = r.width; b.pic.height = r.height; } if (b.page === "window") { show(b, "window"); } watchFace(b);
}
async function watchFace(b) {
  if (b.watching) return; b.watching = true; const own = b.id; let image = null, misses = 0;
  while (BOXES.get(b.key) === b && b.id) {
    const seen = !document.hidden && (b.page === "window" || b.docked), t = performance.now(), live = t < b.hot; if (!seen) { await nap(300); continue; }
    let r; try { r = await fetch(`/api/v1/faces/${b.id}?band=1&seen=${b.mark}&front=${!b.docked && b.el.classList.contains("front")}`, { headers: { "X-Fruity-Token": TOKEN } }); } catch { if (++misses > 5) break; await nap(600); continue; }
    if (r.status === 410) { b.id = 0; break; }
    if (r.status === 200) {
      // Only the rows that changed come: a knob that turns is a few rows, not the whole window.
      const d = await r.arrayBuffer(), head = new Uint32Array(d, 0, 3), w = head[0], h = head[1], top = head[2], px = new Uint32Array(d, 12), rows = w ? px.length / w : 0;
      if (!image || image.width !== w || image.height !== h) { image = new ImageData(w, h); b.pic.width = w; b.pic.height = h; fitBox(b); }
      const out = new Uint32Array(image.data.buffer, top * w * 4, px.length); for (let i = 0; i < px.length; i++) { const v = px[i]; out[i] = 0xff000000 | (v & 0xff) << 16 | v & 0xff00 | v >> 16 & 0xff; }
      b.mark = r.headers.get("X-Mark") || ""; if (rows) b.pic.getContext("2d").putImageData(image, 0, 0, 0, top, w, rows); FACES.set(b.key, image); clearTimeout(b.thumbT); b.thumbT = setTimeout(() => thumb(b), 150);
    }
    await nap(b.docked ? 700 : Math.max(0, (live ? 16 : playing ? 60 : 200) - (performance.now() - t)));
  }
  b.watching = false;
  if (BOXES.get(b.key) === b && !b.id && own) {  // closed in FL, or FL opened the song again: ask once more
    if (about(b) && b.tries++ < 3) { await nap(700); connectBox(b); setTimeout(() => (b.tries = 0), 20000); } else closeBox(b);
  }
}
const nap = (ms) => new Promise(r => setTimeout(r, ms));
function wireFace(b) {
  const c = b.pic, at = (e) => { const r = c.getBoundingClientRect(); return { x: Math.round((e.clientX - r.left) * c.width / r.width), y: Math.round((e.clientY - r.top) * c.height / r.height) }; };
  const send = (what, e, by) => { if (b.id && LIVE && LIVE.readyState === 1) { LIVE.send(JSON.stringify({ do: "mouse", id: b.id, what, by, ...at(e) })); b.hot = performance.now() + 1500; } };
  let moved = 0, last = null, due = 0;
  c.onpointerdown = (e) => { e.preventDefault(); c.setPointerCapture(e.pointerId); send(e.button === 2 ? "rdown" : e.detail > 1 ? "double" : "down", e); };
  c.onpointermove = (e) => { last = e; if (due) return; due = requestAnimationFrame(() => { due = 0; if (e.buttons || performance.now() - moved > 40) { moved = performance.now(); send("move", last); } }); };
  c.onpointerup = (e) => { if (due) { cancelAnimationFrame(due); due = 0; send("move", e); } send(e.button === 2 ? "rup" : "up", e); };
  c.onpointercancel = (e) => send("up", e); c.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); };
  c.addEventListener("wheel", (e) => { e.preventDefault(); send("wheel", e, e.deltaY < 0 ? 120 : -120); }, { passive: false });
}
function preset(b, by) {
  const at = b.kind === "ch" ? { index: b.index, slot: -1 } : { index: b.insert, slot: b.slot }; b.hot = performance.now() + 2500;
  api("POST", "/plugins/preset", { ...at, by }).then(() => { if (b.kind === "ch" && !playing) setTimeout(() => audition(chOf(b)), 250); }).catch(quietly);
}

// ── our own sides of it ──────────────────────────────────────────────────
function wavePage(b, a) {
  const cv = el("canvas", "bx-wave"), acts = el("div", "bx-acts"), ins = P.rack[b.index], ch = chOf(b) || { index: b.index, name: a.name, away: true }; let wave = null, from = 0, at = null;
  const paint = () => {
    const w = cv.clientWidth, h = cv.clientHeight; if (!w || !wave) return; const g = sizeCanvas(cv, w, h), n = Math.floor(w / 3);
    for (let i = 0; i < n; i++) { const k = Math.floor(i / n * wave.out.length), k1 = Math.max(k + 1, Math.floor((i + 1) / n * wave.out.length)); let v = 0; for (let j = k; j < k1; j++) v = Math.max(v, wave.out[j]); const y = Math.max(2, Math.sqrt(v / wave.top) * (h - 14)), past = at !== null && i / n < at; g.globalAlpha = at === null ? .95 : past ? 1 : .4; g.fillStyle = a.color; g.beginPath(); g.roundRect(i * 3, (h - y) / 2, 2, y, 1); g.fill(); }
  };
  const hearIt = async (skip = 0) => {
    ctx(); const buf = await loadBuf(a.plays || a.path); if (!buf) return toast("That sound can't be played here", true); hush(); const v = sound(buf, 0, { gain: ins ? ins.volume ?? .78 : .78, skip: skip * buf.duration }); const t0 = RC.ctx.currentTime - skip * buf.duration; from = v; v.addEventListener("ended", () => { if (from === v) { from = 0; at = null; paint(); } });
    const run = () => { if (from !== v || !cv.isConnected) return; at = (RC.ctx.currentTime - t0) / buf.duration; paint(); requestAnimationFrame(run); }; run();
  };
  cv.title = "Click to hear it from there"; cv.onclick = (e) => { const r = cv.getBoundingClientRect(); hearIt(Math.min(.98, (e.clientX - r.left) / r.width)); };
  readWave(a.plays || a.path).then(w => { wave = w; paint(); info.textContent = `${w.secs.toFixed(2)} s`; }).catch(() => { info.textContent = "Its file can't be found"; });
  new ResizeObserver(paint).observe(cv);
  const info = el("small"), vol = el("input"); vol.type = "range"; vol.min = 0; vol.max = 1; vol.step = .01; vol.value = ins ? ins.volume ?? .78 : ch.volume ?? .78; vol.title = "Volume"; vol.ariaLabel = "Volume"; vol.style.setProperty("--p", vol.value); vol.oninput = () => vol.style.setProperty("--p", vol.value);
  vol.onchange = () => { if (ins) edit(() => (P.rack[b.index].volume = +vol.value)); else api("PATCH", `/channels/${b.index}`, { volume: +vol.value }).catch(quietly); };
  acts.append(btn("Hear it", "btn hot", () => hearIt()), btn(`Pitch ${ins && ins.pitch > 0 ? "+" : ""}${(ins && ins.pitch) || 0}`, "btn", (e) => openPitch(ch, e.currentTarget)), btn("Change", "btn", (e) => openSwap(ch, e.currentTarget)), vol, el("span", "grow"), info);
  if (!ins) acts.children[1].hidden = true; return [cv, acts];
}
function knobPage(b, a) {
  const box = el("div", "bx-knobs"), i = b.kind === "ch" ? b.index : b.insert, slot = b.kind === "ch" ? -1 : b.slot, find = el("input", "find"), list = el("div", "params"); find.placeholder = "Find a control"; find.spellcheck = false;
  if (b.kind === "fx") {
    const m = MX.find(x => x.index === i), [mix, on] = ((m && m.mix) || {})[slot] || [1, true], row = el("div", "fx-acts");
    row.append(btn(on ? "Bypass" : "Turn on", "btn", () => mixEdit([{ do: "effect", insert: i, slot, on: !on }]).then(() => show(b, "knobs"))), btn("Remove", "btn", () => { closeBox(b); mixEdit([{ do: "remove_effect", insert: i, slot }]); }));
    box.append(slider("Mix", mix, (v) => mixEdit([{ do: "effect", insert: i, slot, mix: v }])), row);
  }
  const look = async () => {
    let r; try { r = await api("GET", `/plugins/params?index=${i}&slot=${slot}&find=${encodeURIComponent(find.value)}`, undefined, { quiet: true }); } catch { list.replaceChildren(el("p", "empty", PROJ.open ? "FL doesn't offer any controls for this one." : "Press Open in FL to reach every knob.")); return; }
    list.replaceChildren(...r.params.map(q => slider(q.name, q.value, (v) => api("POST", "/plugins/param", { index: i, slot, param: q.param, value: v }).then(look).catch(quietly), q.text,
      b.kind === "fx" ? () => automate({ on: "effect", index: i, slot, param: q.param }, `${a.plugin} ${q.name}`, q.value) : null)));
  };
  let t; find.oninput = () => { clearTimeout(t); t = setTimeout(look, 200); }; look(); box.append(find, list); return box;
}

// ── putting it away ──────────────────────────────────────────────────────
function thumb(b) {
  const t = b.tab && $("canvas", b.tab); if (!t || !b.pic.width) return; const w = t.clientWidth, h = t.clientHeight; if (!w) return; const g = sizeCanvas(t, w, h), s = Math.max(w / b.pic.width, h / b.pic.height); g.imageSmoothingQuality = "high"; g.drawImage(b.pic, 0, 0, w / s, h / s, 0, 0, w, h);
}
async function dock(b, where) {
  if (b.docked) return; if (b.face) b.pic = b.face.cv; const from = b.el.getBoundingClientRect(); b.docked = where;
  if (where === "side" && !document.body.classList.contains("browse")) showBrowser(null, true);
  if (where === "bottom") { if (b.kind === "ch") { playWith(b.index); setTyping(true, true); } else DECK.at = b.insert; setDeck(true); renderDeck(); }
  renderDocks(); b.hot = 0; await new Promise(requestAnimationFrame); const to = b.tab && b.tab.getBoundingClientRect();
  if (to && !still.matches) {  // the box shrinks into its tab
    const x = to.left + to.width / 2 - from.left - from.width / 2, y = to.top + to.height / 2 - from.top - from.height / 2, s = Math.max(.08, Math.min(to.width / from.width, .4)); b.tab.style.opacity = 0;
    await b.el.animate([{ transform: "none", opacity: 1 }, { transform: `translate(${x * .25}px, ${y * .12 + 10}px) scale(.82, .9)`, opacity: 1, offset: .35 }, { transform: `translate(${x}px, ${y}px) scale(${s}, ${s * .8})`, opacity: .25 }], { duration: 430, easing: "cubic-bezier(.45, 0, .3, 1)" }).finished.catch(quietly);
    b.tab.style.opacity = ""; spring(b.tab, [{ transform: "scale(1.16, .7)" }, { transform: "none" }], { ms: 620 });
  }
  if (b.docked) b.el.hidden = true; thumb(b);
}
function restore(b) {
  const tab = b.tab && b.tab.getBoundingClientRect(); b.docked = ""; b.el.hidden = false; front(b); if (b.kind === "ch") playWith(b.index); renderDocks(); show(b, b.page); const to = b.el.getBoundingClientRect();
  if (tab) spring(b.el, [{ transform: `translate(${tab.left + tab.width / 2 - to.left - to.width / 2}px, ${tab.top - to.top - to.height / 2}px) scale(.16, .12)`, opacity: .3 }, { transform: "none", opacity: 1 }], { ms: 640 });
}
async function closeBox(b) {
  keepFace(b); if (b.face) b.face.gone = true; if (BOXES.get(b.key) === b) BOXES.delete(b.key); if (b.id) api("DELETE", `/faces/${b.id}`, undefined, { quiet: true }).catch(quietly); if (b.kind === "fx" && fxAt && +fxAt[0] === b.insert && fxAt[1] === b.slot) { fxAt = null; renderMixer(); }
  renderDocks(); if (!b.el.hidden && !still.matches) await b.el.animate([{ transform: "none", opacity: 1 }, { transform: `translateX(${-b.el.getBoundingClientRect().right - 40}px) rotate(-2deg)`, opacity: .5 }], { duration: 300, easing: "cubic-bezier(.6, 0, .9, .5)" }).finished.catch(quietly); b.el.remove();
}
/** The tabs in the side panel, and the row of open sounds at the bottom. */
function renderDocks() {
  for (const where of ["side", "bottom"]) {
    const box = $(where === "side" ? "#docked" : "#opened-list"), some = [...BOXES.values()].filter(b => b.docked === where); box.hidden = !some.length;
    box.replaceChildren(...some.map(b => {
      const a = about(b); if (!a) return el("i"); const t = el("div", "dock" + (b.kind === "ch" && b.index === playNow() ? " on" : "") + (b.kind === "fx" ? " fx-dock" : "")), pic = a.sample ? el("canvas", "wv") : el("canvas"); t.style.setProperty("--c", a.color); t.tabIndex = 0; t.dataset.ch = b.kind === "ch" ? b.index : "";
      const words = el("div"); words.append(el("b", "", a.name), el("small", "", b.kind === "fx" ? a.on : a.sample ? "Audio clip" : a.plugin)); t.append(pic, words, icon("up", "Open it again", (e) => { e.stopPropagation(); restore(b); }), icon("close", "Close", (e) => { e.stopPropagation(); closeBox(b); }));
      t.title = b.kind === "ch" && where === "bottom" ? "Click to play it with your keys. Double-click opens it" : "Click to open it again";
      t.onclick = () => { if (where === "side") return restore(b); if (b.kind === "fx") return deckTo(b.insert); playWith(b.index); setTyping(true, true); const c = chOf(b); if (c) audition(c); }; t.ondblclick = () => { if (b.docked) restore(b); }; t.onkeydown = (e) => { if (e.key === "Enter") t.click(); };
      b.tab = t; requestAnimationFrame(() => (a.sample ? drawDockWave(pic, a) : thumb(b))); return t;
    }));
  }
}
function drawDockWave(cv, a) {
  readWave(a.plays || a.path).then(s => { const w = cv.clientWidth, h = cv.clientHeight; if (!w) return; const g = sizeCanvas(cv, w, h); g.fillStyle = a.color; for (let x = 0; x < w; x += 2) { const y = Math.max(1, Math.sqrt(s.out[Math.floor(x / w * s.out.length)] / s.top) * (h - 6)); g.fillRect(x, (h - y) / 2, 1.3, y); } }).catch(quietly);
}
/** The song or FL changed: names, colours, and windows that belong to the project open before. */
function refreshBoxes() {
  for (const b of [...BOXES.values()]) {
    const a = about(b); if (!a) { if (b.kind === "ch" ? P.rack.length || CH.length : MX.length) closeBox(b); continue; }
    b.el.style.setProperty("--c", a.color); const n = $(".bx-name b", b.el); if (n.textContent !== a.name) n.textContent = a.name;
    if (!b.id && !a.away && !b.joining && b.tried && (b.page === "window" || b.docked)) connectBox(b);
  }
  renderDocks();
}

// ── the computer's keyboard as a piano, everywhere ───────────────────────
/** The channel the keys play. */
const playNow = () => { const c = chan(); return c ? c.index : -1; };
function playWith(index) {
  DECK.at = null; if (RC.ch === index) return renderDeck(); letGo(); RC.ch = index; RC.insert = null; markPlayed(); renderDeck(); if (view === "record" && RC.phase === "idle") { RC.log = []; renderChips(); renderPiano(); renderSay(); }
}
function markPlayed() {
  const now = playNow(), c = CH.find(x => x.index === now); $$(".row").forEach(r => r.classList.toggle("keys", typing && +r.dataset.ch === now)); $$(".dock").forEach(d => d.classList.toggle("on", d.dataset.ch !== "" && +d.dataset.ch === now)); $$(".pad").forEach(d => d.classList.toggle("on", +d.dataset.ch === now));
  const t = $("#typing"); t.style.setProperty("--c", c ? hexOf(c, null) : "#ff8a3d"); t.title = typing ? `Your keys play ${c ? c.name : "a sound"}. Click to turn it off` : "Play sounds with your computer's keys";
}
function setTyping(on, quiet_) {
  if (typing === on) { markPlayed(); return; } typing = on; localStorage.typing = on ? "on" : "off"; if (!on) letGo(); const t = $("#typing"); t.classList.toggle("on", on); t.ariaPressed = on; squash(t); markPlayed(); if (on) { ctx(); findKeyboards(); }
  const c = CH.find(x => x.index === playNow()); if (!quiet_) toast(on ? (c ? `Z to M and Q to P play ${c.name}. Hold Shift for shortcuts` : "Your keys play the sound you pick. Hold Shift for shortcuts") : "Keys are shortcuts again");
}
/** Keys that are notes don't reach the shortcuts while this is on, as in FL. */
function typingKey(e) {
  if (!typing || !P || view === "record" || /INPUT|TEXTAREA/.test(e.target.tagName) && e.target.type !== "range" || !$("#help").hidden) return false; const down = e.type === "keydown", n = PIANO[e.code];
  if (!down) { if (n === undefined) return false; noteOff(lowNote() + n, e.timeStamp); return true; }
  if (e.ctrlKey || e.metaKey || e.altKey) return false;
  if (e.code === "BracketLeft" || e.code === "BracketRight") { if (!e.repeat) { shiftKeys(e.code === "BracketLeft" ? -1 : 1); toast(`Keys start at ${noteName(lowNote())}`); } return true; }
  if (n === undefined || e.shiftKey) return false; if (!e.repeat) { noteOn(lowNote() + n, 100, e.timeStamp); squash($(".dock.on") || $(".row.keys .led")); } return true;
}
function wireBoxes() {
  const t = $("#typing"); t.onclick = () => { setTyping(!typing); t.blur(); }; t.classList.toggle("on", typing); t.ariaPressed = typing; markPlayed();
  for (const kind of ["keydown", "keyup"]) addEventListener(kind, (e) => { if (typingKey(e)) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
  addEventListener("keydown", (e) => { if (e.key !== "Escape" || /INPUT|TEXTAREA/.test(e.target.tagName) || !$("#pop").hidden || !$("#menu").hidden || !$("#help").hidden) return; const b = [...BOXES.values()].filter(x => !x.docked).sort((x, y) => y.el.style.zIndex - x.el.style.zIndex)[0]; if (b) { e.preventDefault(); e.stopImmediatePropagation(); closeBox(b); } }, true);
  addEventListener("resize", () => BOXES.forEach(b => !b.docked && fitBox(b)));
}
