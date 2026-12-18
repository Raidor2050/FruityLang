// FruityLang Studio: arrange with drag and drop, build beats on the step grid, FL plays it live.
// Talks only to FruityLang API v1 (docs/api.md). The token arrives in the URL fragment.
"use strict";

const TOKEN = new URLSearchParams(location.hash.slice(1)).get("t") || "";
const $ = (s, el = document) => el.querySelector(s);
const STEPS = 16;
const COLORS = ["#9dff5c", "#5ce1ff", "#ff7ad9", "#ffd25c", "#b48cff", "#ff8a5c", "#5cffc3", "#ff5c7a"];

let P = null;            // studio project
let CH = [];             // FL channels
let sel = null;          // selected pattern id
let selClip = null;      // selected clip id
let mode = "song";
let playing = false, bar = 0, frac = 0, startBar = 0;
let LIB = [], libKind = "instrument";
let barPx = 96;
const undo = [], redo = [];

// ── API ──────────────────────────────────────────────────────────────────
async function api(method, path, body) {
  const r = await fetch("/api/v1" + path, {
    method, headers: { "X-Fruity-Token": TOKEN, "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const j = await r.json().catch(() => ({ ok: false, error: { message: r.statusText } }));
  if (!j.ok) { toast((j.error && (j.error.message || j.error.code)) || "Something went wrong", true); throw j; }
  return j.result;
}
let toastT;
function toast(msg, bad) {
  const t = $("#toast"); t.textContent = msg; t.className = "show" + (bad ? " bad" : "");
  clearTimeout(toastT); toastT = setTimeout(() => (t.className = ""), 2600);
}

// ── edits, undo, autosave ────────────────────────────────────────────────
let saveT;
function edit(fn, { render = true } = {}) {
  undo.push(JSON.stringify(P)); if (undo.length > 200) undo.shift(); redo.length = 0;
  fn(); if (render) renderAll(); queueSave();
}
const myRevs = new Set();
function queueSave() { clearTimeout(saveT); saveT = setTimeout(() => api("PUT", "/studio", P).then(r => myRevs.add(r.rev)).catch(() => {}), 120); }
function history(from, to) {
  if (!from.length) return; to.push(JSON.stringify(P)); P = JSON.parse(from.pop());
  if (!P.patterns.find(p => p.id === sel)) sel = P.patterns[0] && P.patterns[0].id;
  renderAll(); queueSave();
}
const uid = (p) => p + Math.random().toString(36).slice(2, 8);
const pat = (id) => P.patterns.find(p => p.id === id);
const songLen = () => Math.max(1, ...P.clips.map(c => c.start + c.bars));

// ── playlist ─────────────────────────────────────────────────────────────
function renderPlaylist() {
  const bars = Math.max(songLen() + 8, 32), w = bars * barPx;
  document.documentElement.style.setProperty("--bar", barPx + "px");
  const ruler = $("#ruler"); ruler.style.width = w + "px"; ruler.innerHTML = "";
  for (let b = 0; b < bars; b++) {
    const s = document.createElement("span"); s.style.left = b * barPx + "px"; s.textContent = b + 1;
    if (b === startBar) s.style.color = "var(--accent2)";
    ruler.appendChild(s);
  }
  ruler.onclick = (e) => { startBar = Math.floor((e.clientX - ruler.getBoundingClientRect().left) / barPx); renderPlaylist(); };
  const lanes = $("#lanes"); lanes.innerHTML = "";
  P.lanes.forEach((lane, li) => {
    const row = document.createElement("div"); row.className = "lane";
    const head = document.createElement("div"); head.className = "lane-head";
    const m = btn("M", "m" + (lane.mute ? " on" : ""), () => edit(() => (lane.mute = !lane.mute)));
    m.title = "Mute track";
    const name = document.createElement("input"); name.value = lane.name; name.spellcheck = false;
    name.onchange = () => edit(() => (lane.name = name.value || `Track ${li + 1}`));
    head.append(m, name);
    const body = document.createElement("div"); body.className = "lane-body"; body.style.width = w + "px";
    body.dataset.lane = li;
    body.ondragover = (e) => { if (e.dataTransfer.types.includes("text/fl-pattern")) { e.preventDefault(); body.classList.add("drop"); } };
    body.ondragleave = () => body.classList.remove("drop");
    body.ondrop = (e) => {
      body.classList.remove("drop"); const pid = e.dataTransfer.getData("text/fl-pattern"); if (!pid) return;
      e.preventDefault(); placeClip(pid, li, barAt(e, body));
    };
    body.onpointerdown = (e) => { if (e.target === body && e.button === 0 && sel) placeClip(sel, li, barAt(e, body)); };
    for (const c of P.clips.filter(c => c.lane === li)) body.appendChild(clipEl(c));
    row.append(head, body); lanes.appendChild(row);
  });
  const ph = document.createElement("div"); ph.id = "playhead"; lanes.appendChild(ph);
  movePlayhead();
}
const barAt = (e, el) => Math.max(0, Math.floor((e.clientX - el.getBoundingClientRect().left) / barPx));
function placeClip(pid, lane, start) {
  const p = pat(pid); if (!p) return;
  const id = uid("c");
  edit(() => P.clips.push({ id, pattern: pid, lane, start, bars: p.bars }));
  selClip = id;
}
function clipEl(c) {
  const p = pat(c.pattern) || { name: "?", color: "#444", bars: 1, rows: {} };
  const el = document.createElement("div"); el.className = "clip" + (c.id === selClip ? " sel" : "");
  el.style.left = c.start * barPx + 1 + "px"; el.style.width = c.bars * barPx - 2 + "px"; el.style.background = p.color;
  el.textContent = p.name; el.title = "Drag to move · edge to resize · Alt-drag copies · right-click deletes";
  const cv = document.createElement("canvas"); el.appendChild(cv); requestAnimationFrame(() => miniGrid(cv, p, c.bars));
  const grip = document.createElement("div"); grip.className = "grip"; el.appendChild(grip);
  el.oncontextmenu = (e) => { e.preventDefault(); edit(() => (P.clips = P.clips.filter(x => x.id !== c.id))); };
  el.ondblclick = () => { sel = c.pattern; renderAll(); };
  el.onpointerdown = (e) => {
    if (e.button !== 0) return; e.stopPropagation(); selClip = c.id; sel = c.pattern;
    const resize = e.target === grip, x0 = e.clientX, y0 = e.clientY, s0 = c.start, b0 = c.bars, l0 = c.lane;
    let moved = false, target = c;
    const snap = JSON.stringify(P);
    if (e.altKey && !resize) { target = { ...c, id: uid("c") }; P.clips.push(target); }
    el.setPointerCapture(e.pointerId);
    el.onpointermove = (ev) => {
      const db = Math.round((ev.clientX - x0) / barPx), dl = Math.round((ev.clientY - y0) / 34);
      if (resize) target.bars = Math.max(1, b0 + db);
      else { target.start = Math.max(0, s0 + db); target.lane = Math.min(P.lanes.length - 1, Math.max(0, l0 + dl)); }
      moved = moved || db !== 0 || dl !== 0; renderPlaylist();
    };
    el.onpointerup = () => {
      el.onpointermove = el.onpointerup = null;
      if (moved || target !== c) { undo.push(snap); redo.length = 0; queueSave(); }
      renderAll();
    };
  };
  return el;
}
function miniGrid(cv, p, bars) {
  const w = cv.width = cv.clientWidth || 1, h = cv.height = 10, ctx = cv.getContext("2d");
  const n = STEPS * bars, rows = Object.values(p.rows); ctx.fillStyle = "#000";
  for (let i = 0; i < n; i++) {
    const src = i % (p.bars * STEPS);
    if (rows.some(r => r[src])) ctx.fillRect(Math.floor(i * w / n), 0, Math.max(1, w / n - 1), h);
  }
}
function movePlayhead() {
  const ph = $("#playhead"); if (!ph) return;
  ph.style.display = playing && mode === "song" ? "block" : "none";
  ph.style.left = `calc(var(--head) + ${(bar + frac) * barPx}px)`;
  $("#pos").textContent = `${(playing ? bar : startBar) + 1} / ${mode === "song" ? songLen() : (pat(sel) || { bars: 1 }).bars}`;
}

// ── pattern strip ────────────────────────────────────────────────────────
function renderStrip() {
  const box = $("#patterns"); box.innerHTML = "";
  for (const p of P.patterns) {
    const c = document.createElement("div"); c.className = "chip" + (p.id === sel ? " on" : ""); c.draggable = true;
    c.innerHTML = `<i style="background:${p.color}"></i>`; c.append(p.name);
    c.title = "Click to edit · drag onto the playlist · double-click to rename · right-click: colour / delete";
    c.onclick = () => { sel = p.id; renderAll(); if (playing && mode === "pattern") play(); };
    c.ondragstart = (e) => { e.dataTransfer.setData("text/fl-pattern", p.id); e.dataTransfer.effectAllowed = "copy"; };
    c.ondblclick = () => {
      const i = document.createElement("input"); i.value = p.name; c.replaceChildren(i); i.focus(); i.select();
      const done = () => edit(() => (p.name = i.value.trim() || p.name));
      i.onkeydown = (e) => { if (e.key === "Enter") i.blur(); if (e.key === "Escape") { i.value = p.name; i.blur(); } };
      i.onblur = done;
    };
    c.oncontextmenu = (e) => {
      e.preventDefault();
      if (e.shiftKey || !confirm(`Delete pattern "${p.name}"? (Cancel to change its colour)`)) {
        edit(() => (p.color = COLORS[(COLORS.indexOf(p.color) + 1) % COLORS.length])); return;
      }
      edit(() => { P.patterns = P.patterns.filter(x => x !== p); P.clips = P.clips.filter(x => x.pattern !== p.id); });
      if (sel === p.id) sel = P.patterns[0] && P.patterns[0].id; renderAll();
    };
    box.appendChild(c);
  }
  const p = pat(sel);
  document.querySelectorAll(".bars-pick button").forEach(b => b.classList.toggle("on", !!p && +b.dataset.bars === p.bars));
}
function newPattern(copyOf) {
  const id = uid("p"), n = P.patterns.length;
  const base = copyOf ? JSON.parse(JSON.stringify(copyOf)) : { bars: 1, rows: {} };
  edit(() => P.patterns.push({ ...base, id, name: copyOf ? copyOf.name + " copy" : `Pattern ${n + 1}`, color: COLORS[n % COLORS.length] }));
  sel = id; renderAll();
}

// ── channel rack / step sequencer ────────────────────────────────────────
let paint = null; // {on, vel} while dragging across cells
function renderRack() {
  const rows = $("#rows"); rows.innerHTML = "";
  const p = pat(sel);
  if (!CH.length) { rows.innerHTML = `<div class="empty">No channels yet. Drag a sound from the left.</div>`; return; }
  if (!p) { rows.innerHTML = `<div class="empty">Make a pattern with <b>+ Pattern</b>.</div>`; return; }
  const n = p.bars * STEPS;
  for (const ch of CH) {
    const r = document.createElement("div"); r.className = "row"; r.dataset.ch = ch.index;
    const led = btn("", "led", () => api("POST", `/channels/${ch.index}/preview`, { note: 60 }).catch(() => {}));
    led.title = "Preview";
    const name = btn(ch.name, "name", () => api("POST", `/channels/${ch.index}/editor`).catch(() => {}));
    name.style.setProperty("--c", "#" + (ch.color >>> 0).toString(16).padStart(6, "0").slice(-6));
    name.title = "Open the plugin in FL · drop a sound here to replace it";
    const mute = btn("M", "mute" + (ch.muted ? " on" : ""), async () => {
      await api("PATCH", `/channels/${ch.index}`, { mute: !ch.muted }); ch.muted = !ch.muted; renderRack();
    });
    const vol = document.createElement("input"); vol.type = "range"; vol.min = 0; vol.max = 1; vol.step = 0.01;
    vol.value = ch.volume ?? 0.78; vol.title = "Volume";
    vol.onchange = () => api("PATCH", `/channels/${ch.index}`, { volume: +vol.value }).then(() => (ch.volume = +vol.value)).catch(() => {});
    const cells = document.createElement("div"); cells.className = "cells";
    const row = p.rows[ch.index] || [];
    for (let i = 0; i < n; i++) {
      if (i && i % STEPS === 0) { const g = document.createElement("div"); g.className = "gap"; cells.appendChild(g); }
      const v = row[i] || 0, cell = document.createElement("div");
      cell.className = "cell" + (v ? " on" : "") + (Math.floor(i / 4) % 2 ? " beat" : "");
      if (v) cell.style.opacity = 0.35 + 0.65 * (v / 127);
      cell.dataset.i = i;
      cell.onpointerdown = (e) => {
        e.preventDefault(); const on = e.button === 2 ? false : !v;
        undo.push(JSON.stringify(P)); redo.length = 0;
        paint = { ch: ch.index, on }; setCell(p, ch.index, i, on ? 100 : 0);
      };
      cell.onpointerenter = () => { if (paint && paint.ch === ch.index) setCell(p, ch.index, i, paint.on ? 100 : 0); };
      cell.onwheel = (e) => {
        if (!v) return; e.preventDefault();
        setCell(p, ch.index, i, Math.max(1, Math.min(127, v + (e.deltaY < 0 ? 8 : -8))));
      };
      cell.oncontextmenu = (e) => e.preventDefault();
      cells.appendChild(cell);
    }
    r.append(led, name, mute, vol, cells);
    r.ondragover = (e) => { if (e.dataTransfer.types.includes("text/fl-sound")) { e.preventDefault(); e.stopPropagation(); r.classList.add("dropto"); } };
    r.ondragleave = () => r.classList.remove("dropto");
    r.ondrop = (e) => { r.classList.remove("dropto"); const s = e.dataTransfer.getData("text/fl-sound"); if (s) { e.preventDefault(); e.stopPropagation(); $("#rack").classList.remove("drop"); loadSound(s, ch); } };
    rows.appendChild(r);
  }
}
window.addEventListener("pointerup", () => { if (paint) { paint = null; queueSave(); renderPlaylist(); } });
function setCell(p, ch, i, v) {
  const row = (p.rows[ch] = p.rows[ch] || []);
  while (row.length < p.bars * STEPS) row.push(0);
  row[i] = v;
  if (!row.some(Boolean)) delete p.rows[ch];
  renderRack(); queueSave();
}

// ── sound library ────────────────────────────────────────────────────────
async function loadLibrary() {
  try { LIB = await api("GET", "/library"); } catch { LIB = []; }
  renderLibrary();
}
function renderLibrary() {
  const q = $("#lib-search").value.toLowerCase().trim(), list = $("#lib-list"); list.innerHTML = "";
  const items = LIB.filter(s => s.kind === libKind && (!q || (s.name + " " + s.group).toLowerCase().includes(q))).slice(0, 500);
  $("#lib-tip").textContent = libKind === "vst"
    ? "FL loads VSTs it has scanned: in FL open Options ▸ Manage plugins ▸ Find plugins, then star the plugin. It then shows under Synths."
    : "Drag a sound onto the channel rack, or double-click it.";
  let group = null;
  for (const s of items) {
    if (s.group !== group) { group = s.group; const g = document.createElement("div"); g.className = "group"; g.textContent = group; list.appendChild(g); }
    const it = document.createElement("div"); it.className = "item" + (s.loadable ? "" : " off"); it.textContent = s.name;
    it.title = s.path;
    if (s.loadable) {
      it.draggable = true;
      it.ondragstart = (e) => { e.dataTransfer.setData("text/fl-sound", s.path); e.dataTransfer.effectAllowed = "copy"; };
      it.ondblclick = () => loadSound(s.path);
    }
    list.appendChild(it);
  }
  if (!items.length) list.innerHTML = `<div class="empty">Nothing here${q ? " for “" + q + "”" : ""}.</div>`;
}
async function loadSound(path, replace) {
  const before = CH.length;
  toast("Loading into FL…");
  try { await api("POST", "/library/load", { path }); } catch { return; }
  for (let t = 0; t < 40; t++) {            // FL adds the channel within a second or two
    await new Promise(r => setTimeout(r, 250));
    await loadChannels();
    if (CH.length > before) break;
  }
  if (CH.length <= before) { toast("FL didn't add the channel. Is FL open?", true); return; }
  const added = CH[CH.length - 1];
  if (replace) {                             // move the old channel's steps to the new one
    edit(() => P.patterns.forEach(p => { if (p.rows[replace.index]) { p.rows[added.index] = p.rows[replace.index]; delete p.rows[replace.index]; } }));
    await api("PATCH", `/channels/${replace.index}`, { mute: true }).catch(() => {});
    if (replace.mixer > 0) await api("PATCH", `/channels/${added.index}`, { insert: replace.mixer }).catch(() => {});
    await loadChannels();
    toast(`${added.name} replaces ${replace.name}`);
  } else toast(`${added.name} added`);
}

// ── FL state ─────────────────────────────────────────────────────────────
async function loadChannels() {
  try { const fl = await api("GET", "/fl"); CH = fl.channels; setTempo(fl.state.tempo); link(true); }
  catch { link(false); }
  renderRack();
}
function link(ok, text) {
  const l = $("#link"); l.className = "link " + (ok ? "ok" : "wait");
  $("em", l).textContent = text || (ok ? "FL linked" : "waiting for FL");
}
function setTempo(t) { if (t && document.activeElement !== $("#bpm")) $("#bpm").value = (+t).toFixed(1).replace(/\.0$/, ""); }

function liveSocket() {
  const ws = new WebSocket(`ws://${location.host}/api/v1/live?token=${encodeURIComponent(TOKEN)}`);
  ws.onmessage = (m) => {
    const e = JSON.parse(m.data);
    if (e.event === "tick") { bar = e.bar; frac = e.frac; movePlayhead(); markStep(); }
    else if (e.event === "player") { playing = e.playing; bar = e.bar; frac = 0; setPlaying(); }
    else if (e.event === "state" && e.data) {
      setTempo(e.data.tempo);
      if (e.data.counts && e.data.counts.channels !== CH.length) loadChannels();
    } else if (e.event === "project" && !myRevs.has(e.rev)) {  // changed elsewhere (Claude, another window)
      api("GET", "/studio").then(p => { P = p; if (!pat(sel)) sel = P.patterns[0] && P.patterns[0].id; renderAll(); });
    } else if (e.event === "linked") { link(true); loadChannels(); }
    else if (e.event === "unlinked" || e.event === "fl_quit") link(false);
  };
  ws.onclose = () => { link(false, "reconnecting"); setTimeout(liveSocket, 1500); };
}
function markStep() {
  document.querySelectorAll(".cell.now").forEach(c => c.classList.remove("now"));
  if (!playing) return;
  const p = pat(sel); if (!p) return;
  let i;
  if (mode === "pattern") i = (bar % p.bars) * STEPS + Math.floor(frac * STEPS);
  else {
    const c = P.clips.find(c => c.pattern === sel && c.start <= bar && bar < c.start + c.bars);
    if (!c) return; i = ((bar - c.start) % p.bars) * STEPS + Math.floor(frac * STEPS);
  }
  document.querySelectorAll(`.cell[data-i="${i}"]`).forEach(c => c.classList.add("now"));
}

// ── transport ────────────────────────────────────────────────────────────
async function play() {
  await api("POST", "/transport/play", { mode, start: mode === "song" ? startBar : 0, pattern: sel }).catch(() => {});
}
async function stop() { await api("POST", "/transport/stop").catch(() => {}); playing = false; setPlaying(); }
function setPlaying() { $("#play").classList.toggle("on", playing); movePlayhead(); markStep(); }
function setMode(m) {
  mode = m; document.querySelectorAll("#mode button").forEach(b => b.classList.toggle("on", b.dataset.mode === m));
  if (playing) play();
  movePlayhead();
}

// ── helpers & wiring ─────────────────────────────────────────────────────
function btn(text, cls, onclick) { const b = document.createElement("button"); b.className = cls; b.textContent = text; b.onclick = onclick; return b; }
function renderAll() { renderPlaylist(); renderStrip(); renderRack(); }

function wire() {
  $("#play").onclick = () => (playing ? stop() : play());
  $("#stop").onclick = stop;
  document.querySelectorAll("#mode button").forEach(b => (b.onclick = () => setMode(b.dataset.mode)));
  $("#new-pattern").onclick = () => newPattern();
  document.querySelectorAll(".bars-pick button").forEach(b => (b.onclick = () => {
    const p = pat(sel); if (p) edit(() => { p.bars = +b.dataset.bars; });
  }));
  $("#loop").onclick = () => { edit(() => (P.loop = !P.loop), { render: false }); $("#loop").classList.toggle("on", P.loop); };
  const crt = (on) => { document.body.classList.toggle("crt", on); $("#crt-toggle").classList.toggle("on", on); localStorage.crt = on ? "1" : "0"; };
  crt(localStorage.crt !== "0");
  $("#crt-toggle").onclick = () => crt(!document.body.classList.contains("crt"));
  document.querySelectorAll("#lib-tabs button").forEach(b => (b.onclick = () => {
    libKind = b.dataset.kind; document.querySelectorAll("#lib-tabs button").forEach(x => x.classList.toggle("on", x === b)); renderLibrary();
  }));
  $("#lib-search").oninput = renderLibrary;

  $("#ask").onsubmit = async (e) => {
    e.preventDefault();
    const box = $("#ask"), input = $("#ask-in"), prompt = input.value.trim();
    if (!prompt || box.classList.contains("busy")) return;
    box.classList.add("busy"); input.disabled = true; toast("Claude is working on your project…");
    try {
      const r = await api("POST", "/assistant", { prompt });
      P = await api("GET", "/studio");
      if (!pat(sel)) sel = P.patterns[0] && P.patterns[0].id;
      renderAll(); await loadChannels();
      input.value = "";
      const t = $("#toast"); t.textContent = r.reply || "Done."; t.className = "show long";
      clearTimeout(toastT); toastT = setTimeout(() => (t.className = ""), 9000);
    } catch { /* toast already shown */ }
    box.classList.remove("busy"); input.disabled = false; input.focus();
  };

  const bpm = $("#bpm");
  const sendTempo = (v) => api("POST", "/transport/tempo", { bpm: Math.max(10, Math.min(522, v)) }).catch(() => {});
  bpm.onkeydown = (e) => { if (e.key === "Enter") { sendTempo(+bpm.value); bpm.blur(); } e.stopPropagation(); };
  bpm.onwheel = (e) => { e.preventDefault(); bpm.value = Math.round(+bpm.value + (e.deltaY < 0 ? 1 : -1)); sendTempo(+bpm.value); };
  bpm.onpointerdown = (e) => {
    if (document.activeElement === bpm) return;
    e.preventDefault(); const y0 = e.clientY, v0 = +bpm.value; let moved = false;
    const mv = (ev) => { moved = true; bpm.value = Math.round(v0 + (y0 - ev.clientY) / 2); };
    const up = () => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); if (moved) sendTempo(+bpm.value); else bpm.focus(); };
    addEventListener("pointermove", mv); addEventListener("pointerup", up);
  };

  const rack = $("#rack");
  rack.ondragover = (e) => { if (e.dataTransfer.types.includes("text/fl-sound")) { e.preventDefault(); rack.classList.add("drop"); } };
  rack.ondragleave = (e) => { if (!rack.contains(e.relatedTarget)) rack.classList.remove("drop"); };
  rack.ondrop = (e) => { rack.classList.remove("drop"); const s = e.dataTransfer.getData("text/fl-sound"); if (s) { e.preventDefault(); loadSound(s); } };

  $("#playlist").addEventListener("wheel", (e) => {
    if (!e.ctrlKey) return; e.preventDefault();
    barPx = Math.max(32, Math.min(320, Math.round(barPx * (e.deltaY < 0 ? 1.15 : 0.87)))); renderPlaylist();
  }, { passive: false });

  addEventListener("keydown", (e) => {
    if (e.target.tagName === "INPUT") return;
    const k = e.key.toLowerCase();
    if (k === " ") { e.preventDefault(); if (playing) stop(); else { if (e.shiftKey) setMode("pattern"); play(); } }
    else if (k === "tab") { e.preventDefault(); setMode(mode === "song" ? "pattern" : "song"); }
    else if ((e.ctrlKey || e.metaKey) && k === "z") { e.preventDefault(); e.shiftKey ? history(redo, undo) : history(undo, redo); }
    else if ((e.ctrlKey || e.metaKey) && k === "y") { e.preventDefault(); history(redo, undo); }
    else if ((e.ctrlKey || e.metaKey) && k === "d" && selClip) {
      e.preventDefault(); const c = P.clips.find(x => x.id === selClip);
      if (c) { const id = uid("c"); edit(() => P.clips.push({ ...c, id, start: c.start + c.bars })); selClip = id; renderPlaylist(); }
    }
    else if ((k === "delete" || k === "backspace") && selClip) edit(() => (P.clips = P.clips.filter(x => x.id !== selClip)));
    else if (k === "n") newPattern(e.shiftKey ? pat(sel) : null);
    else if (k === "c") $("#crt-toggle").click();
    else if (k === "home") { startBar = 0; renderPlaylist(); }
  });
  document.addEventListener("contextmenu", (e) => { if (!e.target.closest("input")) e.preventDefault(); });
}

async function boot() {
  wire();
  if (!TOKEN) { link(false, "no token: open with `fruity studio`"); return; }
  try { P = await api("GET", "/studio"); } catch { return; }
  sel = P.patterns[0] && P.patterns[0].id;
  $("#loop").classList.toggle("on", P.loop);
  renderAll();
  await loadChannels();
  liveSocket();
  loadLibrary();
}
boot();
