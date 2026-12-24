// Collage: the playlist on top, the channel rack, piano roll and mixer under it, all at once
// (as MAGIX docks its keyboard and mixer under the arranger). Settings switches it on. The pane
// clicked last is the view the keys and the prompt work on; drag the gaps to resize.
"use strict";

const PANES = ["playlist", "rack", "roll", "mixer"], CL_DEFAULT = { top: .52, rack: .36, mixer: .27, split: .36 };
let COLLAGE = localStorage.layout === "collage", CL = { ...CL_DEFAULT }, MIXSPLIT = localStorage.mixSplit === "1", MIXSEL = null;
try { Object.assign(CL, JSON.parse(localStorage.collage || "{}")); } catch { /* the defaults */ }
const inCollage = (v) => COLLAGE && PANES.includes(v);
/** The Mixer tab split: the playlist above the mixer. */
const splitOn = () => MIXSPLIT && view === "mixer" && !inCollage(view);
/** Is this view on screen: the one chosen, or a pane beside it. */
const shows = (v) => v === view || (inCollage(v) && inCollage(view)) || (v === "playlist" && splitOn());
/** The playlist and the mixer side by side: clips take their mixer tracks' colours. */
const together = () => shows("mixer") && shows("playlist");
/** How wide a step is in the channel rack: in a pane, one bar of steps fits beside the names. */
function rackCell(n) {
  if (!inCollage(view)) return Math.max(18, Math.min(46, Math.floor((mainWide() - 520) / Math.min(n, 32))));
  return Math.max(14, Math.min(40, Math.floor((viewBox("rack").clientWidth - 236) / Math.min(n, 16))));
}
const clampTo = (x, lo, hi) => Math.max(lo, Math.min(hi, x));

function sizeCollage() {
  const s = document.documentElement.style; s.setProperty("--cl-top", (splitOn() ? CL.split : CL.top) * 100 + "%"); s.setProperty("--cl-rack", CL.rack * 100 + "%"); s.setProperty("--cl-mix", CL.mixer * 100 + "%");
}
/** Body classes for the view now; the panes come in one after another when it starts. */
/** The ask pill: shown in a single view unless put away, hidden in the collage unless asked for. */
function pillFor(v) { document.body.classList.toggle("nopill", inCollage(v) ? localStorage.pillCollage !== "on" : localStorage.pill === "off"); }
function syncCollage(animate) {
  const on = inCollage(view), was = document.body.classList.contains("collage"), split = splitOn(), wasSplit = document.body.classList.contains("mixsplit");
  if (on !== was) pillFor(view);
  document.body.classList.toggle("collage", on); document.body.classList.toggle("mixsplit", split); if (on || split) sizeCollage();
  PANES.forEach(v => viewBox(v).classList.toggle("pane", on || (split && (v === "playlist" || v === "mixer"))));
  const b = $("#mix-split"); b.classList.toggle("on", MIXSPLIT); b.ariaPressed = MIXSPLIT;
  if (split && !wasSplit && animate) spring($("#stage"), [{ opacity: 0, transform: "translateY(-26px) scale(.97)" }, { opacity: 1, transform: "none" }], { ms: 620 });
  if (on && !was && animate) PANES.forEach((v, i) => spring(viewBox(v), [{ opacity: 0, transform: "translateY(22px) scale(.96)" }, { opacity: 1, transform: "none" }], { ms: 620, delay: i * 70 }));
}
function setCollage(on) {
  if (on === COLLAGE) return; COLLAGE = on; localStorage.layout = on ? "collage" : "single";
  if (on && !PANES.includes(view)) goView("playlist");
  else { syncCollage(true); movePuck(); renderAll(); if (on) loadMixer(); else spring(viewBox(view), [{ opacity: 0, transform: "scale(.97)" }, { opacity: 1, transform: "none" }]); }
  toast(on ? "Collage: playlist, channel rack, piano roll and mixer at once. Drag the gaps to resize" : "One view at a time");
}
/** For Settings: two little pictures of the screen to pick from. */
function layoutPick() {
  const row = el("div", "layout-pick"), pics = el("div", "layout-pics");
  const one = '<svg viewBox="0 0 40 26"><rect x="1" y="1" width="38" height="24" rx="4"/></svg>';
  const four = '<svg viewBox="0 0 40 26"><rect x="1" y="1" width="38" height="11" rx="3"/><rect x="1" y="14" width="13" height="11" rx="3"/><rect x="16" y="14" width="11" height="11" rx="3"/><rect x="29" y="14" width="10" height="11" rx="3"/></svg>';
  for (const [on, text, pic] of [[false, "One at a time", one], [true, "Collage", four]]) {
    const b = btn("", on === COLLAGE ? "on" : "", () => { setCollage(on); $$("button", pics).forEach(x => x.classList.toggle("on", x === b)); squash(b); }, on ? "Playlist, channel rack, piano roll and mixer on one screen" : "One view fills the screen");
    b.innerHTML = pic; b.append(el("span", "", text)); pics.append(b);
  }
  row.append(el("span", "", "View"), pics); return row;
}
function dragGutter(e) {
  if (e.button) return; e.preventDefault(); const g = e.currentTarget, k = g.dataset.g, box = $("#main").getBoundingClientRect();
  g.classList.add("held"); document.body.classList.add("splitting", k === "top" ? "split-row" : "split-col");
  const mv = (ev) => {
    if (k === "top") CL[splitOn() ? "split" : "top"] = clampTo((ev.clientY - box.top) / box.height, .2, .78);
    else if (k === "rack") CL.rack = clampTo((ev.clientX - box.left) / box.width, .16, .8 - CL.mixer);
    else CL.mixer = clampTo((box.right - ev.clientX) / box.width, .12, .8 - CL.rack);
    sizeCollage();
  };
  const up = () => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); g.classList.remove("held"); document.body.classList.remove("splitting", "split-row", "split-col"); localStorage.collage = JSON.stringify(CL); renderAll(); };
  addEventListener("pointermove", mv); addEventListener("pointerup", up);
}
function toggleSplit() {
  MIXSPLIT = !MIXSPLIT; localStorage.mixSplit = MIXSPLIT ? "1" : ""; syncCollage(true); renderAll(); squash($("#mix-split"));
  if (MIXSPLIT) toast("Clips take the colour of their mixer track. Click a track to see its clips");
}
/** The colour of a mixer track, the same on its strip and on the playlist. */
function insertHex(i) {
  const m = MX.find(x => x.index === +i), h = m && (m.hex || (m.color ? cssColor(m.color) : ""));
  return +i === 0 ? "#ff8a3d" : h && bright(h) ? h : COLORS[(+i - 1) % COLORS.length];
}
const insertOf = (k) => { const c = CH.find(x => String(x.index) === String(k)); return c ? +(c.mixer || 0) : 0; };
const autoInsert = (a) => (a.target.on === "channel" ? insertOf(a.target.index) : a.target.index);
/** Which mixer tracks a pattern sounds through, and how much of it goes to each. */
function clipInserts(p) {
  const n = new Map(), add = (k, c) => { if (c) { const i = insertOf(k); n.set(i, (n.get(i) || 0) + c); } };
  for (const k in p.rows || {}) if (!(p.notes || {})[k]) add(k, p.rows[k].filter(Boolean).length);
  for (const k of new Set([...Object.keys(p.rows || {}).filter(k => (p.notes || {})[k]), ...Object.keys(p.roll || {})])) add(k, notesOf(p, k).length);
  return n;
}
/** A mixer track picked: its clips light up on the playlist, the others step back. */
function pickInsert(i) {
  if (MIXSEL === i) return; MIXSEL = i; $$(".strip").forEach(s => s.classList.toggle("picked", +s.dataset.insert === i));
  if (together()) renderPlaylist();
}
let mixSig = "";
/** The mixer's colours changed: the playlist beside it follows. */
function mixColours() { const s = MX.map(m => m.index + (m.hex || m.color || "")).join(); if (s !== mixSig) { mixSig = s; if (together()) renderPlaylist(); } }
function wireCollage() {
  const main = $("#main"); $("#mix-split").onclick = toggleSplit; $("#strips").addEventListener("pointerdown", (e) => { if (e.target.id === "strips") pickInsert(null); });
  for (const [k, t] of [["top", "Drag to share the height. Double-click: as it was"], ["rack", "Drag to widen the channel rack"], ["mixer", "Drag to widen the mixer"]]) {
    const g = el("i", "gutter"); g.dataset.g = k; g.title = t; g.onpointerdown = dragGutter;
    g.ondblclick = () => { CL = { ...CL_DEFAULT }; localStorage.collage = ""; document.body.classList.add("settling"); sizeCollage(); setTimeout(() => { document.body.classList.remove("settling"); renderAll(); }, 450); };
    main.append(g);
  }
  // A click in a pane makes it the view the keys and the prompt work on, without redrawing it.
  main.addEventListener("pointerdown", (e) => { const s = document.body.classList.contains("collage") && e.target.closest(".pane"); if (s) goView(s.id === "stage" ? "playlist" : s.id); }, true);
  syncCollage(false);
}
