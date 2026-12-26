// FruityLang Studio: say it, see it land on the playlist, hear it in FL.
// Talks only to FruityLang API v1 (docs/api.md). The token arrives in the URL fragment.
"use strict";

const TOKEN = new URLSearchParams(location.hash.slice(1)).get("t") || "";
const $ = (s, el = document) => el.querySelector(s);
const $$ = (s, el = document) => [...el.querySelectorAll(s)];
const STEPS = 16, HEAD = 190, ROOT = 60;
const COLORS = ["#ff8a3d", "#4fd8ff", "#ff7ad9", "#ffd84d", "#a98bff", "#a6f04f", "#ff6370", "#4ff0b8"];
const NOTE = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const noteName = (n) => NOTE[n % 12] + Math.floor(n / 12);  // FL's naming: 60 = C5

let P = null;                 // the song
let CH = [];                  // FL's channels
let AN = { energy: [], findings: [], roles: {} };
let sel = null, selClip = null;
let mode = "song", playing = false, bar = 0, frac = 0, startBar = 0;
let barPx = 72, model = localStorage.model || "fast";
let LIB = null, libKind = "genres", view = "playlist", LIVE = null;
const undo = [], redo = [], myRevs = new Set();

// ── API ──────────────────────────────────────────────────────────────────
async function api(method, path, body, { quiet } = {}) {
  const raw = body instanceof Blob;
  let j;
  try {
    const r = await fetch("/api/v1" + path, {
      method, headers: { "X-Fruity-Token": TOKEN, ...(raw ? {} : { "Content-Type": "application/json" }) },
      body: body === undefined ? undefined : raw ? body : JSON.stringify(body),
    });
    j = await r.json();
  } catch { j = { ok: false, error: { message: "FruityLang isn't answering" } }; }
  if (j.ok) return j.result;
  const err = new Error((j.error && (j.error.message || j.error.code)) || j.detail || "That didn't work");
  if (!quiet) toast(err.message, true);
  throw err;
}
const quietly = () => {};  // for calls whose error is already on screen
let toastT;
function toast(msg, bad) {
  const t = $("#toast"); t.textContent = msg; t.className = "show" + (bad ? " bad" : "");
  clearTimeout(toastT); toastT = setTimeout(() => (t.className = ""), bad ? 5000 : 2400);
}
function el(tag, cls, text) { const e = document.createElement(tag); if (cls) e.className = cls; if (text !== undefined) e.textContent = text; return e; }
function btn(text, cls, onclick, title) { const b = el("button", cls, text); b.type = "button"; b.onclick = onclick; if (title) b.title = title; return b; }

// ── edits, undo, autosave ────────────────────────────────────────────────
let saveT = 0, dirty = false, asking = 0, BASE = "", OPENED = null, saving = null;  // BASE: the copy of the song P started from
const unsaved = () => dirty || asking > 0;  // the window asks before it starts a new engine
let wheelSpot = "", wheelStop;  // a scroll over one step is one change to undo
function snapshot(s = JSON.stringify(P)) { LN.due = s; undo.push(s); if (undo.length > 200) undo.shift(); redo.length = 0; }
function edit(fn) { snapshot(); fn(); lnTidy(); $("#song-name").textContent = P.name; renderAll(); queueSave(); }
function queueSave() { lnTidy(); dirty = true; clearTimeout(saveT); saveT = setTimeout(save, 120); }
/** One save at a time. Each says which copy it started from, so what somebody else changed meanwhile stays. */
async function save() {
  clearTimeout(saveT); while (saving) await saving; if (!dirty) return;
  dirty = false; asking++; let more = false;
  const go = async () => {
    try { const r = await api("PUT", `/studio?base=${encodeURIComponent(BASE)}`, P); if (r.other) { more = true; } else { myRevs.add(r.rev); BASE = r.base; more = !!r.merged; } }
    catch { dirty = true; /* shown; goes with the next one */ } finally { asking--; saving = null; }
  };
  await (saving = go()); analyzeSoon(); loadProject(); if (more) followSong();
}
function timeTravel(from, to) {
  if (!from.length) return toast(from === undo ? "Nothing to undo" : "Nothing to redo");
  const was = P, rack = JSON.stringify(P.rack), now = JSON.stringify(P); to.push(now); setSong(JSON.parse(from.pop()));
  const said = from === undo ? whatChanged(P, was) : whatChanged(was, P); if (said) toast(`${from === undo ? "Undone" : "Redone"}: ${said}`);
  if (P.tempo && P.tempo !== was.tempo) { setTempo(P.tempo); dirty = true; save().then(() => sendTempo(P.tempo)); }
  if (JSON.stringify(P.rack) !== rack) {  // the rows show it at once, the sounds follow
    CH.forEach(c => { const r = P.rack[c.index]; if (r) Object.assign(c, { name: r.name, muted: r.mute, solo: r.solo, volume: r.volume ?? .78, mixer: r.insert || 0 }); }); renderRack(); dirty = true; save().then(() => { loadChannels(); loadMixer(); });
  } else if (shows("mixer") || DECK.on) { dirty = true; save().then(loadMixer); } else queueSave();
}
function setSong(p) {
  P = p; LN.due = null; if (!pat(sel)) sel = P.patterns[0] ? P.patterns[0].id : null;
  keepPicks(); const typed = typing_();
  $("#loop").classList.toggle("on", P.loop); $("#song-name").textContent = P.name; if (P.tempo && (!playing || APART)) setTempo(P.tempo); renderAll(); typed?.();
}
const uid = (p) => p + Math.random().toString(36).slice(2, 8);
const pat = (id) => P.patterns.find(p => p.id === id);
const songLen = () => Math.ceil(Math.max(1, ...[...P.clips, ...P.automation].map(c => c.start + c.bars)));
const cssColor = (n) => "#" + (n >>> 0).toString(16).padStart(6, "0").slice(-6);

let anT;
function analyzeSoon(wait = 400) {
  clearTimeout(anT);
  anT = setTimeout(async () => {
    try { AN = await api("GET", "/studio/analysis", undefined, { quiet: true }); } catch { return; }
    renderKey(); drawEnergy(); renderSpace(); if (document.activeElement === $("#say") && !$("#say").value) renderList();
  }, wait);
}

// ── playlist ─────────────────────────────────────────────────────────────
function bars() { return Math.max(songLen() + 8, Math.ceil((innerWidth - HEAD) / barPx)); }
function renderNums() {
  if (!shows("playlist")) return; const n = bars(), nums = $("#nums"), every = barPx < 26 ? 4 : barPx < 44 ? 2 : 1; nums.replaceChildren();
  for (let b = 0; b < n; b += every) { const s = el("span", (b % 4 ? "" : "four") + (b === startBar ? " start" : ""), b + 1); s.style.left = b * barPx + "px"; nums.append(s); }
}
function renderPlaylist() {
  if (!shows("playlist")) return; const was = clipSpots();
  const n = bars(), w = n * barPx, root = document.documentElement.style;
  root.setProperty("--bar", barPx + "px"); const fine = snapOn && grid < 1 && grid * barPx >= 7; $("#stage").classList.toggle("fine", fine); root.setProperty("--grid", grid * barPx + "px");
  const stage = $("#stage");
  root.setProperty("--lane", Math.max(32, Math.min(64, Math.floor((stage.clientHeight - 32 - $("#ask").offsetHeight - 76) / P.lanes.length))) + "px");
  $("#ruler").style.width = w + "px";
  renderNums();
  const lanes = $("#lanes"); lanes.replaceChildren();
  P.lanes.forEach((lane, li) => {
    const row = el("div", "lane" + (laneOff(li) ? " muted" : "")), head = el("div", "lane-head"), body = el("div", "lane-body");
    const name = el("input"); name.value = lane.name; name.spellcheck = false; name.ariaLabel = "Track name";
    name.onchange = () => edit(() => (lane.name = name.value.trim() || `Track ${li + 1}`));
    head.append(laneGrab(li), ...laneButtons(li), name);
    body.style.width = w + "px"; body.dataset.lane = li;
    body.onpointerdown = (e) => laneDown(e, body, li); head.oncontextmenu = (e) => laneMenu(e, li);
    for (const c of P.clips) if (c.lane === li) body.append(clipEl(c));
    for (const a of P.automation) if (a.lane === li) body.append(autoEl(a));
    for (const o of P.outside || []) if (o.lane === li) body.append(outsideEl(o));
    row.append(head, body); lanes.append(row);
  });
  lanes.append(addTrackRow());
  if (!P.clips.length && !P.automation.length && !(P.outside || []).length) lanes.append(el("div", "ghost", "Pick a genre, describe a song below, or drop a sound, a recording or a MIDI file here"));
  const ph = el("div"), under = el("div"), line = el("div"); ph.id = "playhead"; under.id = "under"; line.id = "guide"; line.hidden = true; const cue = el("div"); cue.id = "cue-line"; lanes.append(ph, line, under, cue);
  drawEnergy(); movePlayhead(); renderMarks(); renderSpan(); clipMotion(was);
}
const barAt = (e, box) => Math.max(0, Math.floor((e.clientX - box.getBoundingClientRect().left) / barPx));

// ── snap: clips land on the grid; Shift drags free ───────────────────────
const GRIDS = [["1 bar", 1], ["2 bars", 2], ["4 bars", 4], ["8 bars", 8], ["16 bars", 16], ["32 bars", 32], ["1/2", 1 / 2], ["1/4", 1 / 4], ["1/8", 1 / 8], ["1/16", 1 / 16], ["1/32", 1 / 32], ["1/64", 1 / 64]], FREE = 1 / 128;
let grid = +localStorage.grid || 1, snapOn = localStorage.snap !== "off";
const gridOf = (e) => (snapOn !== !!(e && e.shiftKey) ? grid : FREE);
const toGrid = (v, g) => Math.max(0, Math.round(Math.round(v / g) * g * 1e6) / 1e6);
const spotAt = (e, box) => { const g = gridOf(e); return Math.max(0, Math.floor((e.clientX - box.getBoundingClientRect().left) / barPx / g + 1e-6) * g); };
function setGrid(size, on = true) {
  if (size) grid = size; snapOn = on; localStorage.grid = grid; localStorage.snap = on ? "on" : "off"; renderSnap(); renderPlaylist();
}
function renderSnap() {
  const m = $("#magnet"), name = (GRIDS.find(([, g]) => g === grid) || GRIDS[0])[0]; m.classList.toggle("on", snapOn); m.ariaPressed = snapOn;
  m.title = snapOn ? "Snap to grid is on (G). Hold Shift while dragging to move freely" : "Snap to grid is off (G). Hold Shift while dragging to snap"; $("#grid-size").textContent = snapOn ? name : "Off";
}
function openGrid() {
  const rows = [["Bars", GRIDS.filter(([, g]) => g >= 1)], ["Notes", GRIDS.filter(([, g]) => g < 1)]].flatMap(([title, some]) => { const row = el("div", "grids"); for (const [t, g] of some) row.append(btn(t.replace(/ bars?/, ""), snapOn && g === grid ? "on" : "", () => { closePop(); setGrid(g); })); return [el("small", "", title), row]; });
  const off = btn("Snap off", "btn big" + (snapOn ? "" : " done"), () => { closePop(); setGrid(0, false); });
  openPop($("#grid-size"), [el("h3", "", "Snap to grid"), ...rows, off, btn("Snap every clip now", "btn hot big", () => { closePop(); snapAll(); })], "grid-pop");
}
/** Pull every clip's start and end onto the grid. */
function snapAll() {
  const off = [...P.clips, ...P.automation].filter(c => toGrid(c.start, grid) !== c.start || toGrid(c.start + c.bars, grid) !== c.start + c.bars);
  if (!off.length) return toast("Every clip is on the grid already");
  edit(() => off.forEach(c => { const end = toGrid(c.start + c.bars, grid), bars0 = c.bars; c.start = toGrid(c.start, grid); c.bars = end > c.start ? end - c.start : Math.min(bars0, grid); if (c.points) c.points.forEach(p => (p[0] *= c.bars / bars0)); }));
  off.forEach(c => squash($(`[data-id="${c.id}"]`, $("#lanes")))); toast(off.length === 1 ? "1 clip snapped" : `${off.length} clips snapped`);
}
/** The line a dragged edge is about to land on. */
function guide(at) { const g = $("#guide"); if (g) { g.hidden = at === null; if (at !== null) g.style.left = HEAD + at * barPx + "px"; } }
function placeClip(pid, lane, start) {
  const p = pat(pid); if (!p) return;
  const id = uid("c"); selClip = id; sel = pid;
  edit(() => P.clips.push({ id, pattern: pid, lane, start, bars: p.bars })); landClips([id]);
}
/** On the playlist: a right-click does `tap`, holding the button opens the menu. */
let pressed = "";  // shared: muting redraws the clip before its menu event arrives
function rightClick(box, tap, menu) {
  let timer = 0;
  const done = () => { clearTimeout(timer); box.classList.remove("holding"); };
  box.addEventListener("pointerdown", (e) => {
    if (e.button !== 2) return; pressed = "down"; box.classList.add("holding");
    timer = setTimeout(() => { pressed = "held"; done(); menu(e); }, 330);
    // letting go anywhere ends it; only on the clip does it count
    addEventListener("pointerup", (u) => { done(); if (pressed === "down" && u.button === 2 && box.contains(document.elementFromPoint(u.clientX, u.clientY))) tap(); }, { once: true });
  });
  // the system's own menu event: the hand has been served already, the menu key and touch have not
  box.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); if (!pressed) menu(e); pressed = ""; };
}
function muteItem(c) {
  edit(() => (c.mute = !c.mute)); const b = $(`#lanes [data-id="${c.id}"]`); if (b) squash(b);
}
function clipEl(c) {
  const p = pat(c.pattern) || { name: "?", color: "#666666", bars: 1, rows: {}, notes: {} };
  const ins = together() ? clipInserts(p) : null, top = ins && ins.size ? (MIXSEL !== null && ins.has(MIXSEL) ? MIXSEL : [...ins].sort((a, b) => b[1] - a[1])[0][0]) : null;
  const box = el("div", "clip" + (isPicked(c.id) ? " sel" : "") + (c.mute ? " mute" : "") + (ins && MIXSEL !== null ? (ins.has(MIXSEL) ? " linked" : " unlinked") : "")); box.dataset.id = c.id; box.dataset.p = c.pattern; box.style.setProperty("--c", top === null ? p.color : insertHex(top));
  const place = () => { box.style.left = c.start * barPx + 1 + "px"; box.style.width = c.bars * barPx - 2 + "px"; };
  place(); box.title = "Drag to move, drag an edge to trim it, Alt-drag to copy, Ctrl+click to pick several, double-click to edit. Right-click mutes, hold it for the menu";
  const cv = el("canvas"), grip = el("div", "grip"); box.append(el("span", "", p.name), cv, el("div", "grip l"), grip);
  if (refSourceOf(p)) { box.append(el("i", "src")); box.title = `From "${p.source.title}", its own key ${p.source.key || "unknown"}. Click to see the song. ` + box.title; }
  if (ins && ins.size) {  // which mixer tracks it sounds through; hovering shows them on the mixer
    const dots = el("b", "ins"), names = [...ins.keys()].map(i => (MX.find(m => m.index === i) || {}).name || (i ? `Insert ${i}` : "Master"));
    for (const i of ins.keys()) { const d = el("i"); d.style.background = insertHex(i); dots.append(d); } box.append(dots); box.title = `Mixer: ${names.join(", ")}. ` + box.title;
    box.onpointerenter = () => $$(".strip").forEach(s => s.classList.toggle("hint", ins.has(+s.dataset.insert))); box.onpointerleave = () => $$(".strip.hint").forEach(s => s.classList.remove("hint"));
  }
  const swap = humSwitch(c); if (swap) box.append(swap);
  requestAnimationFrame(() => drawClip(cv, p, c));
  box.ondblclick = () => openPattern(c.pattern);
  rightClick(box, () => (isPicked(c.id) && pickedOnes().length > 1 ? muteItems(pickedOnes()) : muteItem(c)), (e) => openMenu(e, manyMenu(e, c) || [
    [c.mute ? "Unmute" : "Mute", () => muteItem(c)], ...humMenu(c), ...ftMenu([c]), ...auMenu([c]),
    ["Edit steps", () => { sel = c.pattern; goView("rack"); }],
    ["Edit notes", () => { sel = c.pattern; goView("roll"); }],
    ["Duplicate to the right", () => repeatItems([c])], ["Copy", () => copyItems([c])], ...((at) => (at === null ? [] : [["Split here", () => splitItems([c], at)]]))(cutSpot(e, c, box)),
    ["Make unique", () => edit(() => { const n = { ...structuredClone(p), id: uid("p"), name: freeName(p.name, P.patterns.map(x => x.name)) }; P.patterns.push(n); c.pattern = sel = n.id; })],
    ["Delete", () => removeItems([c]), "danger"],
  ]));
  box.onpointerdown = (e) => itemDown(e, c, box, { draw: () => drawClip(cv, p, c), click: () => { if (refSourceOf(p)) openSongBox(p.id); } });
  return box;
}
/** A clip that only FL has: audio, or FL's own automation. */
function outsideEl(o) {
  const b = el("div", "clip outside" + (o.mute ? " mute" : "") + (together() && MIXSEL !== null ? " unlinked" : "")); b.style.setProperty("--c", o.color || "#b0a899"); b.style.left = o.start * barPx + 1 + "px"; b.style.width = Math.max(4, o.bars * barPx - 2) + "px";
  b.append(el("span", "", o.name)); b.title = (o.automation ? "Automation" : "An audio clip") + (o.sound ? ", played as it lies in the FL Studio project it came with" : " from an FL Studio project. Change it there"); return b;
}
function sizeCanvas(cv, w, h) {
  const r = devicePixelRatio || 1, W = Math.floor(Math.max(1, Math.min(16000, w * r))), H = Math.floor(Math.max(1, h * r)), g = cv.getContext("2d");
  if (g.reset && cv.width === W && cv.height === H) g.reset(); else { cv.width = W; cv.height = H; }
  g.scale(cv.width / w, cv.height / h); return g;
}
function drawClip(cv, p, c) {
  const w = cv.clientWidth, h = cv.clientHeight; if (!w || !h || drawWave(cv, p, c)) return;
  const g = sizeCanvas(cv, w, h), n = STEPS * c.bars, len = p.bars * STEPS, sw = w / n;
  const mix = together(), ink = (k) => (isPicked(c.id) ? "#000" : mix ? insertHex(insertOf(k)) : p.color), dim = (k) => (mix && MIXSEL !== null && insertOf(k) !== MIXSEL ? .2 : 1);
  const drums = Object.keys(p.rows).filter(k => !(p.notes || {})[k]), tunes = [...Object.keys(p.rows).filter(k => (p.notes || {})[k]), ...Object.keys(p.roll || {})];
  const all = tunes.flatMap(k => notesOf(p, k).map(x => [...x.slice(0, 4), k])), lo = Math.min(...all.map(x => x[2])), hi = Math.max(...all.map(x => x[2]));
  const rh = h / Math.max(1, drums.length), off = (c.offset || 0) * STEPS;
  for (let i = 0; i < n; i++) drums.forEach((k, r) => { const v = p.rows[k][(i + off) % len]; if (v) { g.fillStyle = ink(k); g.globalAlpha = (.35 + .65 * v / 127) * dim(k); g.fillRect(i * sw, r * rh + 1, Math.max(1.2, sw - 1), Math.max(1.5, Math.min(rh - 2, 8))); } });
  for (let t0 = -off; t0 < n; t0 += len) for (const [st, ln, note, v, k] of all) {
    const x = (t0 + st) * sw; if (x < 0 || x >= w) continue; g.fillStyle = ink(k); g.globalAlpha = (.5 + .5 * v / 127) * dim(k);
    g.fillRect(x, hi > lo ? (1 - (note - lo) / (hi - lo)) * (h - 3) : h / 2, Math.max(1.5, ln * sw - .7), 2.5);
  }
}
function drawEnergy() {
  const cv = $("#energy"), w = cv.clientWidth, h = cv.clientHeight; if (!w) return;
  const g = sizeCanvas(cv, w, h), e = AN.energy || [];
  const grad = g.createLinearGradient(0, h, 0, 0); grad.addColorStop(0, "#ff8a3d08"); grad.addColorStop(1, "#ff8a3d"); g.fillStyle = grad;
  e.forEach((v, b) => g.fillRect(b * barPx, h - v * h * .8, barPx - 1, v * h * .8));
}
/** Where the music is comes in 25 times a second. In between, a clock of our own runs on at the
 *  song's tempo and leans gently towards what it hears, so the lines glide and never stutter.
 *  `at`: bars at the moment `t`; `n`: how often it was told, so that it settles quickly. */
const GLIDE = { at: 0, t: 0, n: 0, on: 0, last: 0 };
const glideRound = () => (mode === "song" ? 0 : (pat(sel) || {}).bars || 0);
function glideAt(now) { const at = GLIDE.at + Math.min(260, Math.max(0, now - GLIDE.t)) / 1000 / barLen(), round = glideRound(); return round ? at % round : at; }
function tock(e) {
  const now = performance.now(), told = e.bar + e.frac, round = glideRound(); let at = glideAt(now), off = told - at; if (round) off -= Math.round(off / round) * round;
  if (!GLIDE.n || Math.abs(off) > .14 || now - GLIDE.t > 400) { at = told; GLIDE.n = 1; GLIDE.last = 0; } else { GLIDE.n++; at += off * Math.max(.07, 1 / GLIDE.n); if (round) at = (at + round) % round; }
  GLIDE.at = at; GLIDE.t = now; glidePut(at); if (!GLIDE.on && playing) GLIDE.on = requestAnimationFrame(glide);
}
function glidePut(at) { if (at < GLIDE.last && GLIDE.last - at < .05) at = GLIDE.last; GLIDE.last = at; bar = Math.floor(at); frac = at - bar; }
function glide(now) {
  GLIDE.on = 0; if (!playing) { GLIDE.n = 0; return; } if (GLIDE.n && now - GLIDE.t < 400) { glidePut(glideAt(now)); const ph = $("#playhead"); if (ph && !ph.hidden) ph.style.transform = `translateX(${HEAD + (bar + frac) * barPx}px)`; onStep(); rollLine(); }
  GLIDE.on = requestAnimationFrame(glide);
}
/** Where the open pattern is, in steps, or null while it isn't heard. */
function patStep() { const p = pat(sel); if (!playing || !p) return null; return mode === "song" ? rqStepAt(bar + frac, p) : ((bar + frac) % p.bars) * STEPS; }
/** A pattern wider than the view turns its page as the line reaches the edge, unless a hand is on it. */
function rollFollow(cv) {
  const now = performance.now(), wide = (cv.clientWidth - KEYW) / R.step, p = pat(sel); if (R.now === null || R.ch === null || !p) { R.turn = null; return; }
  if (!R.turn && !R.held && !R.free && now - (R.moved || 0) > 4000 && (R.now < R.x - .5 || R.now > R.x + wide - 1)) { const to = Math.max(0, Math.min(R.now - 1, p.bars * STEPS - wide + 1)); if (Math.abs(to - R.x) > .5) R.turn = { from: R.x, to, t: now }; }
  if (R.turn) { const u = still.matches ? 1 : Math.min(1, (now - R.turn.t) / 340); R.x = R.turn.from + (R.turn.to - R.turn.from) * (1 - Math.pow(1 - u, 3)); if (u >= 1) R.turn = null; drawRoll(); }
}
/** The line over the piano roll moves by itself, every frame; the notes are drawn again only when others sound. */
function rollLine() {
  if (!shows("roll")) return; R.now = patStep(); rollFollow($("#piano")); rqPlace();
  const p = pat(sel); let sig = ""; if (R.now !== null && R.ch !== null && p) for (const n of notesOf(p, R.ch)) if (rollSounds(n)) sig += n[0] + "," + n[2] + ";"; if (sig !== R.sig) { R.sig = sig; drawRoll(); }
}
function movePlayhead() {
  const ph = $("#playhead"); settleMode(); if (!playing) R.free = false;
  const at = mode === "song";
  const still_ = !playing && at ? paused : null, b = playing ? bar : still_ ? still_.bar : at ? startBar : 0, f = playing ? frac : still_ ? still_.frac : 0;
  if (ph) { ph.hidden = !((playing || still_) && at); ph.classList.toggle("paused", !!still_); ph.style.transform = `translateX(${HEAD + (b + f) * barPx}px)`; }  // the playlist may not have been drawn yet
  $("#pos").textContent = `${b + 1}.${Math.floor(f * 4) + 1}`; placeCue(); rqPlace();
}

// ── pattern strip ────────────────────────────────────────────────────────
function renderStrip() {
  const box = $("#patterns"); box.replaceChildren();
  for (const p of P.patterns) {
    const c = el("div", "chip" + (p.id === sel ? " on" : ""), p.name); c.draggable = true; c.style.setProperty("--c", p.color);
    c.dataset.id = p.id; c.tabIndex = 0; c.title = "Click to edit, drag onto a track, right-click for more";
    c.onclick = () => { sel = p.id; selClip = null; view === "playlist" ? openPattern(p.id) : renderAll(); followPattern(); };
    c.onkeydown = (e) => { if (e.key === "Enter") c.click(); };
    c.ondragstart = (e) => { e.dataTransfer.setData("text/fl-pattern", p.id); e.dataTransfer.effectAllowed = "copy"; };
    c.ondblclick = () => rename(c, p);
    c.oncontextmenu = (e) => openMenu(e, [
      ["Rename", () => rename(c, p)],
      ["Next colour", () => edit(() => (p.color = COLORS[(COLORS.indexOf(p.color) + 1) % COLORS.length]))],
      ["Duplicate", () => newPattern(p)],
      ["Export", () => openExport(p)],
      ["Delete", () => edit(() => { P.patterns = P.patterns.filter(x => x !== p); P.clips = P.clips.filter(x => x.pattern !== p.id); if (sel === p.id) sel = P.patterns[0] ? P.patterns[0].id : null; }), "danger"],
    ]);
    box.append(c);
  }
}
function rename(chip, p) {
  const i = el("input"); i.value = p.name; chip.draggable = false; chip.replaceChildren(i); i.focus(); i.select();
  i.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Escape") i.value = p.name; if (e.key === "Enter" || e.key === "Escape") i.blur(); };
  i.onblur = () => { const v = i.value.trim(); if (v && v !== p.name) edit(() => (p.name = v)); else renderStrip(); };
}
function newPattern(copy) {
  const id = uid("p"), n = P.patterns.length, base = copy ? structuredClone(copy) : { bars: 1, rows: {}, notes: {}, roll: {} };
  sel = id; selClip = null;
  edit(() => P.patterns.push({ ...base, id, name: copy ? freeName(copy.name, P.patterns.map(x => x.name)) : P.patterns.some(x => x.name === `Pattern ${n + 1}`) ? freeName("Pattern", P.patterns.map(x => x.name)) : `Pattern ${n + 1}`, color: COLORS[n % COLORS.length] }));
  if (view === "playlist" && !inCollage("rack")) goView("rack"); const chip = $(`#patterns .chip[data-id="${id}"]`); chip?.scrollIntoView({ block: "nearest", inline: "nearest" }); popIn(chip);
}
/** The first sound of an empty rack starts in a pattern of its own, open and named after it. */
function firstPattern(ch) {
  const id = uid("p"), n = P.patterns.length, name = ch.name.slice(0, 24); sel = id; selClip = null;
  edit(() => P.patterns.push({ id, name: P.patterns.some(x => x.name === name) ? freeName(name, P.patterns.map(x => x.name)) : name, color: COLORS[n % COLORS.length], bars: 1, rows: {}, notes: {}, roll: {} }));
  popIn($(`#patterns .chip[data-id="${id}"]`));
}
/** Open a pattern where it is best edited: notes in the piano roll, drums in the rack. */
function openPattern(id) { sel = id; R.auto = ""; const p = pat(id); const to = p && Object.keys(p.roll || {}).length ? "roll" : "rack", calm = inCollage(to) && inCollage(view); goView(to); if (calm || to === view) renderAll(); }

// ── steps and notes ──────────────────────────────────────────────────────
let paint = null;
const isTune = (ch) => !["kick", "snare", "clap", "hat", "openhat", "tom", "cymbal", "perc"].includes((AN.roles || {})[ch.index]);
function renderRack() {
  const p = pat(sel); $$(".pat-name").forEach(b => { b.textContent = p ? p.name : ""; if (p) b.style.setProperty("--c", p.color); });
  if (!shows("rack")) return;
  const rows = $("#rows"), was = rowSpots(); rows.replaceChildren();
  $$("#bars button").forEach(b => b.classList.toggle("on", !!p && +b.dataset.bars === p.bars));
  const more = btn("", "add-row", () => openPicker(more), "An audio clip, an instrument or a VST"); more.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 3v10M3 8h10"/></svg>'; more.append("Add channel");
  if (!CH.length) { rows.append(el("div", "empty", "No channels yet. Add one, drag a sound in from the right, or pick a genre."), more); return; }
  if (!p) { rows.append(el("div", "empty", "Make a pattern to start."), more); return; }
  p.notes = p.notes || {}; p.roll = p.roll || {};
  const n = Math.min(p.bars, 64) * STEPS, size = rackCell(n);
  rows.style.setProperty("--cell", size + "px");
  for (const ch of CH) rows.append(rowEl(ch, p, n, size));
  rows.append(more); rowMotion(was); markPlayed();
}
function rowEl(ch, p, n, size) {
  const k = String(ch.index), ins = P.rack[ch.index], r = el("div", "row" + (ch.muted ? " off" : "")); r.dataset.ch = k; r.style.setProperty("--c", hexOf(ch, p));
  const head = el("div", "row-head");
  const led = btn("", "led", () => audition(ch), "Hear it"); led.dataset.insert = ch.mixer; led.ariaLabel = "Hear " + ch.name;
  const name = btn(ch.name, "name", () => openChannel(ch.index), "Open it here. Drop a sound here to swap it. Right-click for more");
  const mute = btn("M", "m" + (ch.muted ? " on" : ""), () => rackMute(ch), "Mute"), mix = mixButton(ch); insertHand(mix, ch); rackDrag(name, ch); mute.hidden = !!ch.away && !APART; mute.dataset.ml = `ch:${k}:mute`;
  const vol = el("input"); vol.type = "range"; vol.min = 0; vol.max = 1; vol.step = .01; vol.value = ch.volume ?? .78; vol.title = "Volume"; vol.ariaLabel = ch.name + " volume"; vol.style.setProperty("--p", vol.value);
  vol.dataset.ml = `ch:${k}:volume`; vol.oninput = () => { vol.style.setProperty("--p", vol.value); if (ins) { mlSay({ do: "level", to: vol.dataset.ml, v: +vol.value }); mlTouch(vol.dataset.ml, +vol.value); } };
  vol.onchange = () => { ch.volume = +vol.value; if (ins) edit(() => (P.rack[ch.index].volume = ch.volume)); else api("PATCH", `/channels/${k}`, { volume: ch.volume }).catch(quietly); };
  const prev = btn("‹", "step-sound", () => nextSound(ch, -1), "Previous sound like this"), next = btn("›", "step-sound", () => nextSound(ch, 1), "Next sound like this"), swap = btn("", "swap", () => openSwap(ch, swap), "Change the sound");
  swap.ariaLabel = "Change the sound of " + ch.name; swap.innerHTML = '<svg viewBox="0 0 16 16"><path d="M2 5h11M10 2l3 3-3 3M14 11H3M6 8l-3 3 3 3"/></svg>';
  head.addEventListener("pointerdown", (e) => { if (!e.button && !e.target.closest("input, .m")) rackPick(ch.index); }, true);
  head.append(led, name, ...tapButtons(ch), prev, next, swap, mute, soloButton(ch), mix, vol);
  head.oncontextmenu = (e) => openRowMenu(e); const openRowMenu = (e, from = 0) => openMenu(e, [fillTools(p, k, from), ...nbMenu(k), ...rackMenu(ch), [ch.solo ? "Solo off" : "Solo", () => rackSolo(ch)], ["Open its mixer track", () => openMixer(ch)], ["Send it to another mixer track", () => insertList(mix, ch)], ["Change the sound", () => openSwap(ch, swap)], ["Edit notes", () => { R.ch = k; R.auto = ""; goView("roll"); }], [`Length: ${lnOf(p, k) ? lnSays(lnOf(p, k)) : "same as the pattern"}`, () => requestAnimationFrame(() => lnMenu(e, k))],
    ...(ins && isSample(ins.source || ins.sound) ? [[`Pitch ${ins.pitch > 0 ? "+" : ""}${ins.pitch || 0}`, () => openPitch(ch, head)]] : []),
    ["Automate volume", () => automate({ on: "channel", index: ch.index, param: "volume" }, ch.name + " volume", ch.volume)],
    ["Automate filter", () => automate({ on: "channel", index: ch.index, param: "cutoff" }, ch.name + " filter", 1)],
    ["Clear this pattern's notes", () => edit(() => { delete p.rows[k]; delete p.notes[k]; delete p.roll[k]; }), "danger"], ...(ins ? [["Remove the channel", () => rackRemove(ch), "danger"]] : [])]);
  if (ins && ins.pitch) name.append(el("small", "", ` ${ins.pitch > 0 ? "+" : ""}${ins.pitch}`));
  const cells = el("div", "cells"); r.append(head, cells);
  if (p.roll[k]) {  // free notes: a miniature that opens the piano roll
    const cv = el("canvas", "mini-roll"); cv.style.width = n * size + "px"; cv.title = "Open in the piano roll"; cv.oncontextmenu = (e) => openRowMenu(e); cv.onclick = () => { R.ch = k; R.auto = ""; goView("roll"); };
    requestAnimationFrame(() => {
      const w = n * size, h = cv.clientHeight; if (!h) return; const g = sizeCanvas(cv, w, h), ns = p.roll[k] || [], lo = Math.min(...ns.map(x => x[2])), hi = Math.max(...ns.map(x => x[2])), own = lnOf(p, k) || n; g.fillStyle = hexOf(ch, p);
      for (const [st, ln, note, v] of ns) { g.globalAlpha = (.45 + .55 * v / 127) * (st < own ? 1 : .4); g.beginPath(); g.roundRect(st * size, hi > lo ? 3 + (1 - (note - lo) / (hi - lo)) * (h - 10) : h / 2 - 2, Math.max(3, ln * size - 1.5), 4, 2); g.fill(); }
    });
    cells.append(cv); return r;
  }
  const row = p.rows[k] || [], notes = p.notes[k] || [], own = lnOf(p, k);
  for (let i = 0; i < n; i++) { const c = el("div", "cell" + (i >> 2 & 1 ? " beat" : "")); c.dataset.i = i; if (own && i >= own) c.classList.add("rep"); c.append(el("i")); showCell(c, row[i], notes[i], size); cells.append(c); }
  const at = (e) => { const c = e.target.closest && e.target.closest(".cell"); return c && cells.contains(c) ? c : null; };
  cells.onpointerdown = (e) => {
    const c = at(e); if (!c) return; e.preventDefault(); if (e.button === 2 || LEAVE.now) return; snapshot();  // right-click: the menu below
    const on = !(p.rows[k] || [])[c.dataset.i];
    paint = { k, on }; setStep(p, k, +c.dataset.i, on ? 100 : 0); showCell(c, on ? 100 : 0, (p.notes[k] || [])[c.dataset.i], size); lnEcho(cells, p, k, +c.dataset.i, size); hop(c, on); if (on && !playing) audition(ch);
  };
  cells.onpointerover = (e) => {
    const c = at(e); if (!c || !paint || paint.k !== k) return;
    setStep(p, k, +c.dataset.i, paint.on ? 100 : 0); showCell(c, paint.on ? 100 : 0, (p.notes[k] || [])[c.dataset.i], size); lnEcho(cells, p, k, +c.dataset.i, size); hop(c, paint.on);
  };
  cells.oncontextmenu = (e) => { const c = at(e); openRowMenu(e, c ? +c.dataset.i : 0); };
  cells.addEventListener("wheel", (e) => {
    const c = at(e), v = c && (p.rows[k] || [])[c.dataset.i]; if (!v || e.ctrlKey || e.shiftKey) return; e.preventDefault();
    const nv = Math.max(1, Math.min(127, v + (e.deltaY < 0 ? 8 : -8))), spot = `${p.id}|${k}|${c.dataset.i}`; if (wheelSpot !== spot) snapshot(); wheelSpot = spot; clearTimeout(wheelStop); wheelStop = setTimeout(() => (wheelSpot = ""), 700);
    setStep(p, k, +c.dataset.i, nv); showCell(c, nv, (p.notes[k] || [])[c.dataset.i], size); lnEcho(cells, p, k, +c.dataset.i, size); queueSave(); toast(`Velocity ${nv}`);
  }, { passive: false });
  return r;
}
const hop = (c, on) => spring(c.firstChild, [{ transform: on ? "scale(.4)" : "scale(1.25)" }, { transform: "none" }], { ms: 480 });
function openPitch(ch, from) {
  const ins = P.rack[ch.index], read = el("b", "", String(ins.pitch || 0)), row = el("div", "key-acts");
  const set = async (v) => { if (v < -24 || v > 24) return; await save(); try { await api("POST", `/rack/${ch.index}/pitch`, { semitones: v }); } catch { return; } await pullSong(); await loadChannels(); read.textContent = (v > 0 ? "+" : "") + v; squash(read); const now = P.rack[ch.index]; hear(now.sound); };
  const at = () => P.rack[ch.index].pitch || 0;
  for (const [t, f] of [["-12", () => at() - 12], ["-1", () => at() - 1], ["+1", () => at() + 1], ["+12", () => at() + 12], ["Original", () => 0]]) row.append(btn(t, "btn", () => set(f())));
  openPop(from, [el("h3", "", ch.name), read, el("p", "", "semitones from the recording. Its length stays the same."), row], "pitch-pop");
}
function showCell(c, v, note, size) {
  const i = c.firstChild; c.classList.toggle("on", !!v); i.style.setProperty("--v", (v || 0) / 127);
  i.textContent = v && note && size >= 18 ? noteName(note) : "";
}
function setStep(p, k, i, v, note) {
  const n = p.bars * STEPS, row = (p.rows[k] = p.rows[k] || []); while (row.length < n) row.push(0);
  const own = lnOf(p, k), ns = p.notes[k] || []; if (note !== undefined) { p.notes[k] = ns; while (ns.length < n) ns.push(0); }
  for (let j = own ? i % own : i; j < n; j += own || n) { row[j] = v; if (note !== undefined) ns[j] = note; }  // in every round of a sound that repeats
  if (!row.some(Boolean)) { delete p.rows[k]; delete p.notes[k]; }
}
addEventListener("pointerup", () => { if (paint) { paint = null; queueSave(); renderPlaylist(); } });
// ── sounds ───────────────────────────────────────────────────────────────
/** Put a sound (a file or a synth's name) in the rack, or in place of a channel. Resolves to its channel. */
async function addSound(what, replace, from) {
  await save(); if (!from) toast("Adding the sound"); const own = P.rack.length || !CH.length, before = CH.length, file = /^free:|[\\/]/.test(what);
  if (own) {
    try { if (file) await api("POST", "/library/load", { path: what, replace }); else await api("POST", "/studio/edit", { edits: [{ do: "instrument", sound: what, ...(replace === undefined ? {} : { index: replace }) }] }); } catch { return null; }
    await pullSong(); await loadChannels(); const i = replace ?? P.rack.length - 1, ch = CH.find(c => c.index === i) || { index: i, name: P.rack[i].name, away: true };
    toast(PROJ.open && !lyOf((P.rack[i] || {}).sound) ? `${ch.name} is ready. Press Sync to FL to hear it there` : `${ch.name} is in the rack`); if (from) { if (!shows("rack")) goView("rack"); await nap(30); await flyInto(from, () => $(`.row[data-ch="${i}"]`)); } else spring($(`.row[data-ch="${i}"]`), [{ transform: "translateX(-40px)", opacity: 0 }, { transform: "none", opacity: 1 }]); return ch;
  }
  try { let path = what; if (!file) { const hit = (await api("GET", `/plugins?kind=instrument&limit=1&query=${encodeURIComponent(what)}`))[0]; path = hit.path; } await api("POST", "/library/load", { path, replace }); } catch { return null; }
  for (let t = 0; t < 40 && CH.length <= before; t++) { await new Promise(r => setTimeout(r, 250)); await loadChannels(); }
  if (CH.length <= before) { toast("FL didn't add the sound. Is a dialog open in FL?", true); return null; }
  const added = CH[CH.length - 1]; toast(`${added.name} is in FL`); return added;
}
async function soundOnTrack(what, lane, start) {
  const ch = await addSound(what); if (!ch) return;
  const id = uid("p"), cid = uid("c"), n = P.patterns.length; sel = id; selClip = cid;
  edit(() => {
    P.patterns.push({ id, name: ch.name.slice(0, 24), color: COLORS[n % COLORS.length], bars: 1, rows: { [ch.index]: [100, ...Array(15).fill(0)] }, notes: {}, roll: {} });
    P.clips.push({ id: cid, pattern: id, lane, start, bars: 1 });
  });
  landClips([cid]);
}
const freeLane = () => { const i = P.lanes.findIndex((_, li) => ![...P.clips, ...P.automation, ...(P.outside || [])].some(c => c.lane === li)); return i < 0 ? P.lanes.length : i; };
async function importFiles(files, lane = freeLane(), start = startBar, onto) {
  await save();
  for (const f of files) {
    if (/\.(mid|midi|rmi)$/i.test(f.name)) {
      let r; try { r = await api("POST", `/studio/midi?name=${encodeURIComponent(f.name.replace(/\.\w+$/, ""))}&start=${Math.floor(start)}&lane=${lane}`, f); } catch { continue; }
      await pullSong(r.clips); lane += r.parts.length;
      landClips(r.clips);
      say(`Placed ${r.parts.join(", ")} from ${f.name}.${(r.remarks || []).map(x => ` ${x}.`).join("")}`, [...(r.tempo ? [[`Use its tempo, ${r.tempo}`, () => sendTempo(r.tempo)]] : []), ["Change key", openKeys], ["Dismiss", dismiss]]);
    } else {
      const use = async () => {
        let r; LIB = null; try { r = await api("POST", `/library/import?name=${encodeURIComponent(f.name)}`, f); } catch { return; }
        await pullSong(); await loadChannels(); const i = r.index ?? CH.length - 1; if (onto || view !== "playlist") return;
        const id = uid("p"), cid = uid("c"); edit(() => { while (P.lanes.length <= lane) P.lanes.push({ name: `Track ${P.lanes.length + 1}`, mute: false }); P.patterns.push({ id, name: f.name.replace(/\.\w+$/, "").slice(0, 24), color: COLORS[P.patterns.length % COLORS.length], bars: 4, rows: { [i]: [100] }, notes: {}, roll: {} }); P.clips.push({ id: cid, pattern: id, lane, start, bars: 4 }); }); landClips([cid]);
      };
      if (f.size > 900000 && !onto) say(`${f.name}: write out its notes, or use the sound?`, [["Write out its notes", () => transcribe(f)], ["Use the sound", () => { dismiss(); use(); }], ["Dismiss", dismiss]]); else await use();
    }
  }
}

/** A recording becomes a new, editable song. */
async function transcribe(f) {
  dismiss(); job("working", "Listening to the song"); let r;
  try { r = await api("POST", `/studio/listen?name=${encodeURIComponent(f.name.replace(/\.\w+$/, ""))}`, f, { quiet: true }); } catch (e) { job("error", e.message); return; }
  await arrive(); job("done", "Written out"); say(`${r.name}: ${r.tempo} BPM in ${r.key}, ${r.bars} bars. Tempo, chords and bass are usually close; treat the lead as a sketch.`, [["Change key", openKeys], ["Open the notes", () => goView("roll")], ["Dismiss", dismiss]]);
}

// ── FL ───────────────────────────────────────────────────────────────────
/** Something was changed in FL Studio itself. The song comes by its own event; this is the rest. */
let flT = 0;
function fromFL(e) { if (e.text) toast(e.text); clearTimeout(flT); flT = setTimeout(() => { loadChannels(); if (shows("mixer") || DECK.on || (view === "record" && RC.mixing)) loadMixer(); }, 60); }
function offerProject(e) {
  job("ask", `FL has "${e.name}" open`); const b = $("#job button"); b.hidden = false; b.textContent = "Bring it in"; clearTimeout(jobT);
  b.onclick = () => { $("#job").className = ""; saveFirst(`bringing in "${e.name}"`).then(yes => yes && api("POST", "/project/load", { path: e.path }).then(() => pullSong()).then(loadChannels)).catch(quietly); }; jobT = setTimeout(() => ($("#job").className = ""), 12000);
}
async function loadChannels() {
  try { CH = await api("GET", "/rack", undefined, { quiet: true }); } catch { CH = []; }
  if (!P.tempo) try { setTempo((await api("GET", "/fl", undefined, { quiet: true })).state.tempo); } catch { /* FL is away */ }
  renderRack(); renderRoll(); if (view === "record") renderRecord(); refreshBoxes(); renderDeck(); renderPads(); analyzeSoon(0); loadProject();
}
function setTempo(t) { if (t && document.activeElement !== $("#bpm")) $("#bpm").value = +(+t).toFixed(2); loopTempo(); }
/** FL goes from 10 to 522. Something that isn't a number leaves the tempo as it was. */
const sendTempo = (v) => { const t = parseFloat(String(v).replace(",", ".")), bpm = isFinite(t) ? Math.max(10, Math.min(522, t)) : P.tempo || 120; return api("POST", "/transport/tempo", { bpm }).then(() => { P.tempo = bpm; setTempo(bpm); sgTempo(bpm); }).catch(quietly); };
let AI = true;  // is Claude Code there? Only the prompt asks
function showSystem(s) {
  AI = s.checks.find(c => c.id === "claude")?.ok ?? AI;
  const box = $("#sys"), todo = s.next, b = $("button", box), fl = s.checks.find(c => c.id === "fl" || c.id === "sound");
  box.className = todo ? "todo" : "ok"; $("span", box).textContent = todo ? todo.text : fl.text;
  box.title = s.checks.map(c => `${c.ok ? "Ready" : "Waiting"}: ${c.text}`).join("\n");
  b.hidden = !(todo && todo.action);
  if (todo && todo.action) { b.textContent = todo.label; b.onclick = () => { api("POST", "/system/" + todo.action).catch(quietly); b.hidden = true; $("span", box).textContent = todo.action === "open_fl" ? "Opening FL Studio" : todo.action === "repair_ports" ? "Repaired. Restart FL to link again" : "Opened in your browser"; }; }
}
/** Changes made elsewhere: one look at a time, and one more if something came in meanwhile. */
const follow = { on: false, again: false };
async function followSong() {
  if (follow.on) { follow.again = true; return; } follow.on = true;
  try { do { follow.again = false; await nap(80); await pullSong(); await loadChannels(); } while (follow.again); } catch { /* said already */ } finally { follow.on = false; }
}
async function pullSong(litClips = [], litPatterns = []) {
  let old, r;
  for (;;) {  // a hand on the song finishes first, and what it did is saved before the song is taken in
    await handsOff(); await save(); r = await api("GET", "/studio/look"); if (HELD) continue; if (!dirty && !saving) break;
    if (OPENED !== null && r.opened !== OPENED) { dirty = false; break; }
  }
  old = JSON.stringify(P); const p = r.song, other = OPENED !== null && r.opened !== OPENED; BASE = r.base; OPENED = r.opened;
  if (JSON.stringify(p) !== old) { if (other) { undo.length = redo.length = 0; } else if (old !== "null") snapshot(old); R.sel.clear(); setSong(p); }
  for (const id of litClips) $(`.clip[data-id="${id}"]`)?.classList.add("lit");
  for (const id of litPatterns) { $(`.chip[data-id="${id}"]`)?.classList.add("lit"); P.clips.filter(c => c.pattern === id).forEach(c => $(`.clip[data-id="${c.id}"]`)?.classList.add("lit")); }
  landClips(litClips); analyzeSoon(0); if (shows("mixer") || DECK.on || (view === "record" && RC.mixing)) loadMixer(); loadProject();
}

function connect() {
  const ws = new WebSocket(`ws://${location.host}/api/v1/live?token=${encodeURIComponent(TOKEN)}`);
  LIVE = ws;
  ws.onopen = () => { myRevs.clear(); if (OPENED !== null) followSong(); api("POST", "/system/start", undefined, { quiet: true }).then(showSystem).catch(quietly); loadChannels(); KEYS_TO.told = null; api("GET", "/keyboards", undefined, { quiet: true }).then(keyboardsAre).catch(quietly); };
  ws.onmessage = (m) => {
    const e = JSON.parse(m.data);
    if (e.event === "tick") { tock(e); movePlayhead(); onStep(); recTick(e); humTick(e); loopTick(e); nowPart(); crTick(e); }
    else if (e.event === "meter") { LY.levels = e.levels; meters(e.levels); crMeter(e); }
    else if (e.event === "speech") crHeard(e);
    else if (e.event === "ears") crEars(e);
    else if (e.event === "stems") tnStems(e);
    else if (e.event === "tryout" || (e.event === "player" && e.mode === "tryout")) tryEvent(e);
    else if (e.event === "player") { const was = playing; playing = e.playing; bar = e.bar; frac = 0; if (playing && !was) djMeet(); CR.staged = playing && !!e.staged; BY = playing ? e.by : null; WHY = playing && e.why || ""; leftOut(e.without); if (playing) { if (e.mode === "song") paused = null; hearMode(e.mode); } else if (e.rest !== undefined && e.mode === "song") restAt(e.rest); setPlaying(); if (!playing && HUM.on && HUM.sync) humDone(); }
    else if (e.event === "system") { showSystem(e); if (e.ready && !CH.length) loadChannels(); }
    else if (e.event === "assistant") onAssistant(e);
    else if (e.event === "update") takeUpdate(e);
    else if (e.event === "art") onArt();
    else if (e.event === "fl") { fromFL(e); }
    else if (e.event === "sync") showSync(e);
    else if (e.event === "mode") { if (!playing) hearMode(e.mode, true); }
    else if (e.event === "fl_project") offerProject(e);
    else if (e.event === "head") { if (!playing && mode === "song") { restAt(e.at); movePlayhead(); } }
    else if (e.event === "yield") { drumHush(); toast(e.text); }
    else if (e.event === "faces") skNews(e);
    else if (e.event === "dj") djEvent(e);
    else if (e.event === "midi") { e.rows = mlRows(e); e.rows = djMidi(e); if (e.rows.length) heardKeys(e); }
    else if (e.event === "keyboards") { keyboardsAre(e); djPorts(e); mlPorts(e); }
    else if (e.event === "job") { job(e.phase, e.text, e.files); if (e.phase === "done") loadChannels(); if (MIXING && e.phase !== "working") { mixEnds(); if (e.phase === "done") pullSong().then(loadMixer).catch(quietly); } }
    else if (e.event === "state" && e.data) { setTempo(e.data.tempo); showMetro(e.data.metronome); if (e.data.counts && !P.rack.length && e.data.counts.channels !== CH.length) loadChannels(); }
    else if (e.event === "project") setTimeout(() => { djClipsSoon(); if (!myRevs.has(e.rev)) followSong(); }, 80);  // let our own save's answer land first
    else if (e.event === "linked" || e.event === "fl_stopped") loadChannels();
  };
  ws.onclose = () => { showSystem({ next: { text: "Reconnecting to FruityLang" }, checks: [] }); setTimeout(connect, 1500); };
}

// ── the prompt ───────────────────────────────────────────────────────────
let busy = false, asked = JSON.parse(localStorage.asked || "[]");
function focusText() {
  const c = P.clips.find(x => x.id === selClip); if (!c) return null;
  const p = pat(c.pattern); if (!p) return null;
  const first = Math.floor(c.start) + 1, last = Math.ceil(c.start + c.bars), span = last > first ? `bars ${first} to ${last}` : `bar ${first}`;
  return { label: `${p.name}, ${span}`, color: p.color, full: `clip ${c.id} of pattern ${p.id} ("${p.name}"), ${span}, lane ${c.lane}` };
}
function renderFocus() {
  const f = focusText(), b = $("#focus"); b.hidden = !f || view !== "playlist";
  if (f) { b.textContent = f.label; b.style.setProperty("--c", f.color); }
  $("#say").placeholder = f && view === "playlist" ? "Change this clip" : ASK[view];
}
// What the list offers: with nothing typed, what the song needs next; while typing, Claude
// first, then any command that matches. Commands run at once and cost nothing.
const COMMANDS = () => [
  [playing ? "Stop" : "Play", "Space", () => (playing ? stop() : play())],
  ["New pattern", "N", () => newPattern()],
  ...VIEWS.map((v, i) => [VIEW_NAME[v], String(i + 1), () => goView(v)]),
  ...(!APART || PROJ.fl ? [["Open in FL Studio", "", openInFL]] : []), ["Export", "", openExport], ["Change key", "Y", openKeys], ["Change tempo", "T", openTempo], ["Save the song", "Ctrl+S", () => saveSong()], ["New blank song", "", () => startSong({})], ["Songs", "", openSongs], ["Genres", "", () => showBrowser("genres")],
  ["Import MIDI or sound", "", () => $("#file").click()],
  [P.loop ? "Loop off" : "Loop on", "", () => $("#loop").click()],
  ["Undo", "Ctrl Z", () => timeTravel(undo, redo)],
  ["Start a new conversation with Claude", "", () => api("POST", "/assistant/forget").then(() => toast("Claude starts fresh")).catch(quietly)],
  ["Keyboard shortcuts", "?", () => help(true)],
  ...CH.flatMap(c => [[`${c.muted ? "Unmute" : "Mute"} ${c.name}`, "", () => api("PATCH", `/channels/${c.index}`, { mute: !c.muted }).then(loadChannels).catch(quietly)],
    ...(APART ? [] : [[`Open ${c.name} in FL`, "", () => api("POST", `/channels/${c.index}/editor`).catch(quietly)]])]),
];
let items = [], at = 0;
function renderList() {
  const input = $("#say"), open = document.activeElement === input && !busy, q = input.value.trim(), list = $("#list");
  $("#go").classList.toggle("ready", !!q);
  if (open && q) {
    const words = q.toLowerCase().split(/\s+/), hits = COMMANDS().filter(([t]) => words.every(w => t.toLowerCase().includes(w))).slice(0, 5);
    items = AI ? [[q, "Ask Claude", () => ask(q)], ...hits] : [...hits, [q, "Run", () => ask(q)]];
  } else if (open) {
    const ideas = view !== "playlist" ? IDEAS[view].map(t => [t, "", () => ask(t)]) : AN.findings.slice(0, 3).map(f => [f.prompt, f.kind === "start" ? "Start here" : f.text, () => ask(f.prompt)]);
    if (view === "playlist" && AN.findings[0] && AN.findings[0].kind === "start")
      for (const t of ["Make a trance song in A minor at 138", "Dark trap with a sliding 808, 16 bars", "Remix a song I have into deep house, same key"]) ideas.push([t, "", () => ask(t)]);
    const recent = asked.slice(-3).reverse().filter(t => !ideas.some(i => i[0] === t)).map(t => [t, "Recent", () => { input.value = t; grow(); renderList(); }]);
    items = [...ideas, ...recent];
  } else items = [];
  at = q ? 0 : -1;
  list.hidden = $("#foot").hidden = !items.length; if (items.length) $("#answer").hidden = true;
  list.replaceChildren(...items.map(([text, hint, run], i) => {
    const b = btn("", "", () => choose(i)); b.role = "option"; b.append(el("span", "", text)); if (hint) b.append(el("small", "", hint));
    b.onpointermove = () => mark(i); return b;
  }));
  mark(at); showPanel();
}
function mark(i) { at = i; [...$("#list").children].forEach((b, n) => { b.classList.toggle("at", n === i); if (n === i) b.scrollIntoView({ block: "nearest" }); }); }
function choose(i) {
  const it = items[i]; if (!it) return; const input = $("#say"), recent = it[1] === "Recent";
  if (!recent) { input.value = ""; grow(); input.blur(); }
  it[2](); if (recent) input.focus();
}
function showPanel() { $("#panel").hidden = $("#answer").hidden && $("#list").hidden; }
function say(text, actions = [], { bad, note, working } = {}) {
  const box = $("#answer"), row = el("div"); box.className = bad ? "bad" : working ? "working" : "";
  for (const [label, fn] of actions) row.append(btn(label, "", fn));
  if (note) row.append(el("small", "", note));
  box.replaceChildren(el("p", "", text), ...(row.childNodes.length ? [row] : []));
  box.hidden = false; $("#list").hidden = $("#foot").hidden = true; showPanel();
}
function dismiss() { $("#answer").hidden = true; showPanel(); }
function setBusy(on) { busy = on; document.body.classList.toggle("busy", on); $("#go").ariaLabel = on ? "Stop" : "Send"; }
async function ask(prompt) {
  prompt = prompt.trim(); if (!prompt || busy) return;
  const input = $("#say"), f = focusText();
  asked = [...asked.filter(x => x !== prompt), prompt].slice(-50); localStorage.asked = JSON.stringify(asked);
  input.value = ""; grow(); setBusy(true); say(prompt, [], { working: true });
  await save();
  try {
    const r = await api("POST", "/assistant", { prompt, focus: view === "playlist" ? (f ? f.full : "") : workingOn(), section: SECTION[view], model }, { quiet: true });
    if (r.instant) { setBusy(false); finished(r); }
  } catch (e) { setBusy(false); say(e.message, [...(AI ? [] : [["Get Claude Code", () => api("POST", "/system/get_claude").catch(quietly)]]), ["Try again", () => ask(prompt)], ["Dismiss", dismiss]], { bad: true }); }
}
/** What the open view is about, for its own prompt. */
function workingOn() {
  const p = pat(sel), ch = CH.find(c => String(c.index) === R.ch), at = p ? `pattern ${p.id} ("${p.name}", ${p.bars} bars)` : "no pattern";
  if (view === "mixer") return fxAt ? `mixer insert ${fxAt[0]}, effect slot ${fxAt[1]}` : "the mixer";
  return view === "roll" && ch ? `${at}, channel ${ch.index} ("${ch.name}")${R.sel.size ? `, notes ${JSON.stringify([...R.sel])}` : ""}` : at;
}
const cap = (t) => t[0].toUpperCase() + t.slice(1);
function onAssistant(e) {
  if (e.phase === "start") { setBusy(true); say("Listening to the song", [], { working: true }); }
  else if (e.phase === "step") say(cap(e.text), [], { working: true });
  else if (e.phase === "done") { setBusy(false); finished(e); }
  else if (e.phase === "error") { setBusy(false); pullSong(); say(e.message, [["Try again", () => ask(asked[asked.length - 1])], ["Dismiss", dismiss]], { bad: true }); }
}
async function finished(r) {
  const n = r.changed.patterns.length + r.changed.clips.length + r.changed.removed;
  if (n) await pullSong(r.changed.clips, r.changed.patterns).catch(quietly);
  loadChannels();
  const acts = [...(r.can_revert ? [["Take it back", takeBack]] : []), ["Dismiss", dismiss]];
  if (n && !playing) acts.unshift(["Play", play]);
  say(r.text, acts);
}
async function takeBack() {
  try { const r = await api("POST", "/assistant/revert"); await pullSong(); loadChannels(); say(["Taken back.", ...(r.notes || [])].join(" "), [["Dismiss", dismiss]]); } catch { /* shown */ }
}
function grow() { const t = $("#say"); t.style.height = "auto"; t.style.height = t.scrollHeight + "px"; }

let lastStep = -1;
function onStep() {
  const s = Math.min(15, Math.floor(frac * STEPS)); if (s === lastStep) return; lastStep = s;
  $$(".cell.now").forEach(c => c.classList.remove("now"));
  if (!playing) return;
  if (s % 4 === 0) spring($("#play"), [{ transform: s ? "scale(1.07)" : "scale(1.16)" }, { transform: "none" }], { ms: 380 });
  const p = pat(sel); if (!p) return;
  const at = patStep(); if (at !== null) $$(`.cell[data-i="${Math.floor(at + 1e-6)}"]`).forEach(x => x.classList.add("now"));
}
function meters(levels) {
  $$("#deck .wire, .pad[data-insert]").forEach(l => l.style.setProperty("--lv", Math.min(1, levels[l.dataset.insert] || 0)));
  $$(shows("mixer") ? ".strip, .led" : view === "record" ? ".rmx" : ".led").forEach(l => l.style.setProperty("--lv", Math.min(1, levels[l.dataset.insert] || 0)));
}

// ── transport ────────────────────────────────────────────────────────────
let PLAY_ASKED = 0;  // when the playlist was last asked to play
async function play() { PLAY_ASKED = performance.now(); settleMode(true); heardPat = sel; if (mode === "pattern" && !pat(sel)) return toast("Make a pattern first (N)"); document.documentElement.style.setProperty("--beat", 60 / (+$("#bpm").value || 120) + "s"); await save(); api("POST", "/transport/play", { mode, ...(mode === "song" ? { start: paused ? paused.bar : startBar, into: paused ? paused.frac : 0 } : rqStart()), pattern: sel }).catch(quietly); }
function stop() { if (LS.on) return loopStop(); STOPPING = api("POST", "/transport/stop").catch(quietly); playing = false; rqStopped(); setPlaying(); }
/** The Play button: the decks' while they are in view, the playlist's everywhere else. */
function showPlay() {
  const decks = djHere() && (djOn() || !songOn()), on = decks ? djOn() : songOn(); document.body.classList.toggle("mixing", djHere()); $("#play").classList.toggle("on", on); if (decks) { $("#play").title = on ? "Pause the decks" : "Play the decks"; $("#stop").title = "Stop the decks, back to their cues"; return; }
  $("#stop").title = "Stop, back to the start arrow (Space). Again: back to bar 1"; $("#play").title = !on ? "Play or pause (Space)" : BY === "fl" ? `Playing in FL Studio${WHY ? `: ${WHY}` : ""}. Click to pause (Space)` : BY === "here" && !APART ? "Playing in FruityLang, FL Studio is quiet. Click to pause (Space)" : "Pause (Space)";
}
function setPlaying() {
  renderSpace();
  if (playing && DR.on) drumHush(); if (playing && LY.stage && LY.stage.demo) lyRest();
  const on = playing || TRY.playing || LS.on; showPlay(); document.body.classList.toggle("sounding", on); lastStep = -1; movePlayhead();
  if (!playing) { $$(".cell.now").forEach(c => c.classList.remove("now")); R.now = null; GLIDE.n = 0; if (shows("roll")) { rollLine(); drawRoll(); } meters({}); analyzeSoon(0); }
}

// ── menus, help ──────────────────────────────────────────────────────────
function openMenu(e, items) {
  e.preventDefault(); e.stopPropagation(); const m = $("#menu");
  m.replaceChildren(...items.map((it) => { if (it instanceof Node) return it; const [t, fn, cls] = it; return btn(t, cls, () => { m.hidden = true; fn(); }); }));
  m.hidden = false; m.style.left = Math.min(e.clientX, innerWidth - m.offsetWidth - 8) + "px"; m.style.top = Math.min(e.clientY, innerHeight - m.offsetHeight - 8) + "px";
  spring(m, [{ opacity: 0, transform: "scale(.8)" }, { opacity: 1, transform: "none" }], { ms: 420 });
}
const KEYS = [["Ctrl+S", "Save the song"], ["Drag a channel's name", "Move it up or down the rack. Right-click it to rename, copy or remove it"], ["Right-click the metronome", "How loud it clicks"], ["Ctrl+Z on Mix/DJ", "Bring back a hot cue you removed"], ["A S D, J K L on Mix/DJ", "Cue, play and sync, deck 1 and deck 2"], ["Enter on Mix/DJ", "Dream Mix into the other song"], ["F11", "Full screen"], ["Space on Record", "Record, then stop"], ["Z to M, Q to P", "Play the sound that is lit in the channel rack. Left and right arrows change octave on Record"], ["I on a track", "Record that sound onto it. Space keeps the take, Esc throws it away"], ["Ctrl+C, Ctrl+V", "Copy notes from the sound under the mouse to another one, in the channel rack or the piano roll"], ["Ctrl+L", "Link a knob, fader or pad of your MIDI controller"], ["Right-click any knob", "Link it to a controller, or automate it"], ["Ctrl+K", "Show or hide the prompt"], ["/", "Type in the prompt"], ["Ctrl+Tab", "Switch view: tap for the last one, hold Ctrl to choose"], ["1 to 9", "Playlist, channel rack, piano roll, mixer, plugins, record, create, Mix/DJ, 3D"], ["On 3D", "Scroll or arrows travel along the song, Ctrl+scroll zooms, F fits it all. Click a bar to start there"], ["D", "The sound's instrument and effects, along the bottom"], ["Keyboard icon", "Z to M and Q to P play the picked sound everywhere, and the plugin on the Plugins stage. [ ] octave, - = velocity. Right-click it: piano, scale, chords, drum pads"], ["Space", "Play or stop"], ["L", "Play the pattern or the song: the PAT and SONG switch, as in FL"], ["M", "Metronome"], ["Drag the orange arrow", "Choose where the playlist starts"], ["Shift+drag on the bars", "Loop that part, as in FL. Shift+click there lets go of it"], ["Y", "Change the key"], ["B", "Genres, sounds, synths, effects"], ["G", "Snap to grid on or off. Shift while dragging does the opposite"], ["N, Shift+N", "New pattern, copy pattern"],
  ["Ctrl+Z, Ctrl+Y", "Undo, redo (Claude's edits too)"], ["Tap, then Space", "Tap a channel's rhythm in, on the channel rack"], ["Drag in the piano roll", "Select notes. Click to add one"], ["Shift+scroll, or swipe sideways", "Move along the piano roll. The bar under the notes does it too, and Home and End"], ["The two lengths over the piano roll", "The pattern's, and the open sound's own: shorter than the pattern, it repeats"], ["Click above the piano roll", "The green arrow goes there, and it plays from there. Alt: off the grid"], ["Right-click in the piano roll", "Chords: types, voicings, what fits. Right-drag rubs notes out"], ["Right-click picked notes", "Quantize them. Ctrl+Q does it at once, on the grid that is lit"], ["Right-click a clip", "The playlist's tempo and key or its own, match the track above, turn it into audio, split it"], ["Ctrl+B", "Duplicate the picked clips or notes to the right, as in FL. Ctrl+D does the same"], ["Ctrl+drag on the playlist", "Pick several clips. Ctrl+click adds one, Ctrl+A picks all"], ["Ctrl+C, X, V on the playlist", "Copy, cut and paste clips, at the orange arrow"], ["Arrows on the playlist", "Move the picked clips. Shift for small steps"], ["S on the playlist", "Scissors: click a clip to cut it in two"], ["Delete", "Remove clips or notes"], ["Ctrl+scroll", "Zoom"], ["Scroll on a step", "Velocity"], ["Right-click a clip", "Mute it. Hold for its menu"], ["Right-click a channel or step", "Fill every x steps, shift, change the sound"], ["Shift+drag on a note", "Duplicate it, as in FL. Beside the notes it picks more of them"], ["Arrows", "Move notes, Shift for an octave"], ["C", "CRT mode"], ["Settings, View", "Collage: playlist, channel rack, piano roll and mixer on one screen. Drag the gaps between them"]];
function help(on) { const h = $("#help"); h.hidden = !on; if (on) h.replaceChildren(...KEYS.flatMap(([k, t]) => [el("b", "", k), el("span", "", t)])); }
function renderAll() { renderPlaylist(); renderStrip(); renderRack(); renderRoll(); if (shows("mixer")) renderMixer(); if (view === "record") renderRecord(); renderFocus(); renderKey(); refreshBoxes(); lySync(); renderDeck(); renderArrange(); renderPads(); renderSpace(); renderMaster(); renderSwing(); }

// ── drag and drop, one handler for the whole window ──────────────────────
function dropTarget(e) {
  const lane = e.target.closest(".lane-body"), row = e.target.closest(".row"), rack = e.target.closest("#rack, #roll"), mix = e.target.closest(".strip"), deck = e.target.closest("#deck"), t = [...e.dataTransfer.types];
  const kind = t.includes("Files") ? "files" : t.includes("text/fl-file") ? "file" : t.includes("text/fl-sound") ? "sound" : t.includes("text/fl-pattern") ? "pattern" : t.includes("text/fl-effect") ? "effect" : t.includes("text/fl-slot") ? "slot" : null;
  if (!kind) return null;
  if (kind === "file") return lane ? { kind, box: lane, lane: +lane.dataset.lane, start: spotAt(e, lane) } : e.target.closest("#stage, #lanes") ? { kind, box: null } : null;
  if (kind === "slot") { if (mix) return fxDrop(e, mix); fxLine(null); return null; }
  if (kind === "effect" && deck) return { kind, box: deck, deck: true };
  if (kind === "effect") return mix ? { kind, box: mix, insert: +mix.dataset.insert } : null;
  if (lane) return { kind, box: lane, lane: +lane.dataset.lane, start: spotAt(e, lane) };
  if (kind !== "pattern" && row) return { kind, box: row, ch: CH.find(c => String(c.index) === row.dataset.ch) };
  if (kind !== "pattern" && rack) return { kind, box: rack };
  return kind === "files" ? { kind, box: null } : null;
}
function wireDrops() {
  let hot = null, depth = 0;
  const heat = (box) => { if (hot !== box) { hot?.classList.remove("drop"); box?.classList.add("drop"); hot = box; } };
  const end = () => { heat(null); depth = 0; document.body.classList.remove("files", "moving"); };
  addEventListener("dragenter", (e) => { depth++; document.body.classList.add("moving"); if ([...e.dataTransfer.types].includes("Files")) document.body.classList.add("files"); });
  addEventListener("dragleave", () => { if (--depth <= 0) end(); });
  addEventListener("dragend", end);
  addEventListener("dragover", (e) => { const t = dropTarget(e); heat(t && t.box); if (t) { e.preventDefault(); e.dataTransfer.dropEffect = t.kind === "slot" && !e.ctrlKey ? "move" : "copy"; } });
  addEventListener("drop", (e) => {
    const t = dropTarget(e), files = [...e.dataTransfer.files], path = e.dataTransfer.getData("text/fl-sound"), pid = e.dataTransfer.getData("text/fl-pattern");
    end(); e.preventDefault(); if (view === "plugins" && files.length) return dropOnPlugins(e, files); if (!t) return;
    if (t.kind === "files") return importFiles(files, t.lane, t.start, t.ch);
    if (t.kind === "file") return flUse(e.dataTransfer.getData("text/fl-file"), t.lane, t.start);
    if (t.kind === "pattern") return placeClip(pid, t.lane, t.start);
    if (t.deck) { const fx = e.dataTransfer.getData("text/fl-effect"), d = deckNow(); if (d) Promise.resolve(d.ch && !d.insert ? ownInsert(d.ch) : d.insert).then(n => n !== null && addEffect(n, fx)); return; }
    if (t.kind === "slot") { const [insert, slot] = e.dataTransfer.getData("text/fl-slot").split(":").map(Number); fxLine(null); return fxMove({ insert, slot }, t, e.ctrlKey); }
    if (t.kind === "effect") return addEffect(t.insert, e.dataTransfer.getData("text/fl-effect"));
    if (t.ch) addSound(path, t.ch.index); else if (t.lane !== undefined) soundOnTrack(path, t.lane, t.start); else addSound(path);
  });
}

function wire() {
  $("#play").onclick = () => (djHere() && (djOn() || !songOn()) ? djTopPlay().catch(quietly) : TRY.playing || LS.on ? stop() : playing ? pause() : play()); wireCue();
  $("#loop").onclick = () => edit(() => (P.loop = !P.loop));
  wireSettings(); wirePlugins();
  $("#magnet").onclick = () => setGrid(0, !snapOn); $("#grid-size").onclick = openGrid; renderSnap();
  $("#help-btn").onclick = () => help(true); $("#help").onclick = () => help(false);
  $("#new-pattern").onclick = () => newPattern();
  $("#import").onclick = () => $("#file").click();
  $("#file").onchange = (e) => { importFiles([...e.target.files]); e.target.value = ""; };
  $$("#bars button").forEach(b => (b.onclick = () => lnPattern(+b.dataset.bars)));

  const input = $("#say");
  const pick = (m) => { model = localStorage.model = m; $$("#model button").forEach(b => b.classList.toggle("on", b.dataset.model === m)); };
  pick(model); $$("#model button").forEach(b => (b.onclick = () => pick(b.dataset.model)));
  $("#go").onpointerdown = (e) => e.preventDefault();
  $("#ask").onsubmit = (e) => { e.preventDefault(); if (busy) api("POST", "/assistant/cancel").catch(quietly); else if (input.value.trim()) choose(0); else input.focus(); };
  input.oninput = () => { grow(); renderList(); };
  input.onfocus = renderList; input.onblur = renderList;
  $("#panel").onpointerdown = (e) => { if (!e.target.closest("#answer")) e.preventDefault(); };  // keep the caret while clicking the list
  input.onkeydown = (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); if (!busy) choose(at); }
    else if (e.key === "Escape") { e.preventDefault(); input.value = ""; grow(); input.blur(); dismiss(); }
    else if ((e.key === "ArrowUp" || e.key === "ArrowDown") && items.length) { e.preventDefault(); mark((at + (e.key === "ArrowUp" ? (at < 0 ? 0 : -1) : 1) + items.length) % items.length); }
  };
  addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); togglePill(); } });
  $("#focus").onclick = () => { selClip = null; renderAll(); input.focus(); };

  const bpm = $("#bpm");
  bpm.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") { bpm.blur(); sendTempo(bpm.value); } if (e.key === "Escape") { bpm.blur(); setTempo(P.tempo); } };
  let wheelT; bpm.addEventListener("wheel", (e) => { e.preventDefault(); bpm.value = Math.round(+bpm.value + (e.deltaY < 0 ? 1 : -1)); clearTimeout(wheelT); wheelT = setTimeout(() => sendTempo(bpm.value), 150); }, { passive: false });
  $("#tempo").onpointerdown = (e) => {
    if (document.activeElement === bpm) return; e.preventDefault(); const y0 = e.clientY, v0 = +bpm.value; let moved = false;
    const mv = (ev) => { if (Math.abs(ev.clientY - y0) > 3) { moved = true; bpm.value = Math.round(v0 + (y0 - ev.clientY) / 2); } };
    const up = () => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); if (moved) sendTempo(bpm.value); else openTempo(); };
    addEventListener("pointermove", mv); addEventListener("pointerup", up);
  };

  $("#stage").addEventListener("wheel", (e) => {
    if (!e.ctrlKey) return; e.preventDefault(); const s = $("#stage"), x = e.clientX - HEAD, at = (s.scrollLeft + x) / barPx;
    barPx = Math.max(14, Math.min(320, Math.round(barPx * (e.deltaY < 0 ? 1.18 : 0.85)))); renderPlaylist(); s.scrollLeft = at * barPx - x;
  }, { passive: false });
  let rs; addEventListener("resize", () => { clearTimeout(rs); rs = setTimeout(() => { if (P) renderAll(); }, 100); });
  $("#menu").oncontextmenu = (e) => e.preventDefault();  // the button that held it open, let go
  addEventListener("pointerdown", (e) => { if (!e.target.closest("#menu")) $("#menu").hidden = true; }, true);
  document.addEventListener("contextmenu", (e) => { if (!e.target.closest("input, textarea")) e.preventDefault(); });
  addEventListener("beforeunload", () => { if (dirty) save(); });
  // tracks can always be scrolled clear of the prompt, however tall it gets
  new ResizeObserver(() => document.documentElement.style.setProperty("--float", $("#ask").offsetHeight + "px")).observe($("#ask"));
  wireDrops(); wireViews(); wireBoxes(); wireDeck(); wireArrange(); wireLoops(); wireDials();

  addEventListener("keydown", (e) => {
    if (!P || /INPUT|TEXTAREA/.test(e.target.tagName)) return;
    if (djHere() && (e.ctrlKey || e.metaKey) && !e.shiftKey && e.key.toLowerCase() === "z") { e.preventDefault(); if (!e.repeat) djUndo(); return; }
    if (djHere() && !djLets(e)) return;  // the decks have keys of their own
    if (nbKey(e) || rollKey(e) || playKey(e)) { e.preventDefault(); return; }
    if (e.key === " " && TAP.k !== null && shows("rack")) { e.preventDefault(); if (!e.repeat) tapHit(); return; }
    if (e.key === "Escape" && TAP.k !== null) { e.preventDefault(); tapPick(TAP.k); return; }
    const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey; let hit = true;
    if (ctrl && k === "z") e.shiftKey ? timeTravel(redo, undo) : timeTravel(undo, redo);
    else if (ctrl && k === "y") timeTravel(redo, undo);
    else if (ctrl || e.altKey) hit = false;
    else if (k === " ") { if (DR.on) drumHush(); else if (playing || TRY.playing) stop(); else play(); }
    else if (k === "m") setMetro(!METRO);
    else if (k === "l") setMode(mode === "song" ? "pattern" : "song");
    else if (/^Digit[1-9]$/.test(e.code) || "123456789".includes(k)) goView(VIEWS[+(/^Digit[1-9]$/.test(e.code) ? e.code[5] : k) - 1]);
    else if (k === "/") { if (document.body.classList.contains("nopill") || pillAsked()) togglePill(true); else input.focus(); }
    else if (k === "y") openKeys();
    else if (k === "t") openTempo();
    else if (k === "b") showBrowser(null, !document.body.classList.contains("browse"));
    else if (k === "g" && view === "playlist") { setGrid(0, !snapOn); squash($("#magnet")); toast(snapOn ? "Snap to grid on" : "Snap to grid off"); }
    else if (k === "d") setDeck(!DECK.on);
    else if (k === "n") newPattern(e.shiftKey && !typing ? pat(sel) : null);
    else if (k === "c") $("#crt-toggle").click();
    else if (k === "?") help($("#help").hidden);
    else if (k === "escape") { if (MIXSEL !== null) pickInsert(null); help(false); closePop(); $("#menu").hidden = true; if (selClip) { selClip = null; renderAll(); } }
    else if (k === "home") { startBar = 0; paused = null; $("#stage").scrollLeft = 0; renderPlaylist(); }
    else hit = false;
    if (hit) e.preventDefault();
  });
}
function resize(p, n) {
  const old = p.bars * STEPS, len = n * STEPS; p.bars = n;
  for (const k in p.roll || {}) { const ns = p.roll[k].filter(x => x[0] < len), out = [...ns]; for (let t = old; t < len; t += old) out.push(...ns.filter(x => x[0] + t < len).map(x => [x[0] + t, x[1], x[2], x[3]])); p.roll[k] = out; }
  for (const m of [p.rows, p.notes || {}]) for (const k in m) { const full = [...m[k], ...Array(old).fill(0)].slice(0, old); m[k] = Array.from({ length: len }, (_, i) => full[i % old]); }
}

async function boot() {
  wire();
  if (!TOKEN) { showSystem({ next: { text: "Open the Studio from FruityLang.exe" }, checks: [] }); return; }
  { const r = await api("GET", "/studio/look"); BASE = r.base; OPENED = r.opened; setSong(r.song); } loadTries(); showBrowser(null, localStorage.browse !== "0"); if (shows("mixer")) loadMixer();
  connect();
}
