"use strict";
// Clips on the playlist: pick several, then move, copy, repeat, cut in two, trim or delete them together.
//
// `selClip` is the one that was touched last; the others picked with it are in PICK. A selClip from
// anywhere else (a new clip, a take) lets the others go by itself.

const PICK = new Set(), PB = { items: [], span: 0 }, CUT = { on: false };
const isPicked = (id) => id === selClip || (PICK.has(selClip) && PICK.has(id));
const clipsAll = () => [...P.clips, ...P.automation];
const pickedOnes = () => clipsAll().filter(x => isPicked(x.id));
const clipCount = (n) => (n === 1 ? "clip" : `${n} clips`);
const len16 = (v) => Math.round(v * 1e6) / 1e6;
function pickItems(ids, first = ids[0]) { PICK.clear(); ids.forEach(i => PICK.add(i)); selClip = ids.length ? first : null; }
/** After the song changed: what is gone isn't picked any more. */
function keepPicks() {
  const there = new Set(clipsAll().map(x => x.id)); for (const i of [...PICK]) if (!there.has(i)) PICK.delete(i);
  if (selClip && !there.has(selClip)) selClip = PICK.size ? [...PICK][0] : null;
}
/** Light what is picked, without drawing the playlist anew: a double-click still reaches its clip. */
function showPicks() {
  for (const b of $$("#lanes [data-id]")) { const on = isPicked(b.dataset.id); if (b.classList.contains("sel") === on) continue; b.classList.toggle("sel", on); const c = P.clips.find(x => x.id === b.dataset.id), p = c && pat(c.pattern); if (p) drawClip($("canvas", b), p, c); }
}
/** The clips a hand on one of them means: all that are picked, when it is one of those. */
const handful = (c) => (isPicked(c.id) ? pickedOnes() : [c]);

/** Every playlist item from `d` bars later and `dl` tracks lower. */
function moveItems(items, d, dl) {
  d = Math.max(d, -Math.min(...items.map(x => x.start))); dl = Math.max(-Math.min(...items.map(x => x.lane)), Math.min(P.lanes.length - 1 - Math.max(...items.map(x => x.lane)), dl)); return [d, dl];
}
/** How far the next copy of these goes: their own length, up to a whole bar when there are several. */
function spanOf(items) {
  const lo = Math.min(...items.map(x => x.start)), n = Math.max(...items.map(x => x.start + x.bars)) - lo; if (items.length === 1) return n;
  return n > 1 / 2 ? Math.ceil(n - 1e-6) : n > 1 / 4 ? 1 / 2 : 1 / 4;
}
/** The first place from `d` bars on, in steps, where none of them would lie on something. */
function freePlace(items, d, step, own = []) {
  const there = [...clipsAll().filter(x => !own.includes(x)), ...(P.outside || [])]; step = Math.max(step, 1 / 64);
  for (let n = 0; n < 5000; n++, d += step) if (!items.some(x => there.some(o => o.lane === x.lane && x.start + d < o.start + o.bars - 1e-6 && x.start + d + x.bars > o.start + 1e-6))) break; return len16(d);
}
function copyOf(x, d = 0) { const y = structuredClone(x); y.id = uid(x.points ? "a" : "c"); y.start = len16(x.start + d); return y; }
function putItems(items) { for (const x of items) (x.points ? P.automation : P.clips).push(x); }
/** Ctrl+B and Ctrl+D: the same once more, to the right. */
function repeatItems(items = pickedOnes()) {
  if (!items.length) return toast("Pick a clip first. Ctrl+drag picks several"); const span = spanOf(items), d = freePlace(items, span, span), more = items.map(x => copyOf(x, d));
  edit(() => { putItems(more); pickItems(more.map(x => x.id)); }); landClips(more.map(x => x.id)); seeItems(more);
  if (d > span + 1e-6) toast(`The place beside it is taken. The copy starts at bar ${Math.floor(Math.min(...more.map(x => x.start))) + 1}`);
}
function removeItems(items = pickedOnes()) {
  const gone = new Set(items.map(x => x.id)); if (!gone.size) return; PICK.clear(); selClip = null;
  edit(() => { P.clips = P.clips.filter(x => !gone.has(x.id)); P.automation = P.automation.filter(x => !gone.has(x.id)); }); if (gone.size > 1) toast(`${gone.size} clips deleted. Ctrl+Z brings them back`);
}
function muteItems(items) {
  const on = !items.every(x => x.mute); edit(() => items.forEach(x => (x.mute = on))); items.forEach(x => { const b = $(`#lanes [data-id="${x.id}"]`); if (b) squash(b); });
}
function copyItems(items = pickedOnes(), cut = false) {
  if (!items.length) return toast("Pick a clip first. Ctrl+drag picks several"); PB.items = structuredClone(items); PB.span = spanOf(items); const n = items.length; if (cut) { removeItems(items); }
  toast(`${n === 1 ? "The clip" : `${n} clips`} ${cut ? "cut" : "copied"}. Ctrl+V puts ${n === 1 ? "it" : "them"} at the start arrow`);
}
/** At the orange arrow, or after what is there already. */
function pasteItems() {
  if (!PB.items.length) return toast("Copy some clips first (Ctrl+C)"); const items = PB.items.filter(x => (x.points || pat(x.pattern))).map(x => ({ ...x, lane: Math.min(x.lane, P.lanes.length - 1) }));
  if (!items.length) return toast("Those clips belong to another song. Copy notes between songs in the channel rack instead", true);
  const lo = Math.min(...items.map(x => x.start)), d = freePlace(items, startBar - lo, Math.max(PB.span, 1)), more = items.map(x => copyOf(x, d));
  edit(() => { putItems(more); pickItems(more.map(x => x.id)); }); landClips(more.map(x => x.id)); seeItems(more); toast(`${more.length === 1 ? "The clip is" : `${more.length} clips are`} at bar ${Math.floor(lo + d) + 1}`);
}
/** Scroll there when it landed out of sight. */
function seeItems(items) {
  const s = $("#stage"), a = Math.min(...items.map(x => x.start)) * barPx, b = Math.max(...items.map(x => x.start + x.bars)) * barPx, wide = s.clientWidth - HEAD; if (b <= s.scrollLeft + wide && a >= s.scrollLeft) return;
  s.scrollTo({ left: Math.max(0, b - a > wide ? a - 40 : a < s.scrollLeft ? a - 40 : b - wide + 60), behavior: still.matches ? "auto" : "smooth" });
}

// ── one clip becomes two ─────────────────────────────────────────────────
/** Where a cut at the mouse lands: on the grid, or on a finer one when the clip has no line of it. */
function cutSpot(e, c, box = $(`#lanes [data-id="${c.id}"]`)) {
  const t = c.start + (e.clientX - box.getBoundingClientRect().left + 1) / barPx; let g = gridOf(e);
  for (; g > 1 / 256; g /= 2) { const at = len16(Math.round(t / g) * g); if (at > c.start + 1e-6 && at < c.start + c.bars - 1e-6) return at; } return null;
}
/** What an automation clip is worth at a beat. */
function autoAt(a, beat) {
  let was = a.points[0]; for (const p of a.points.slice(1)) { if (beat < p[0]) { const f = (beat - was[0]) / (p[0] - was[0]), t = p[2], u = t > 0 ? f ** (1 + t * 4) : t < 0 ? 1 - (1 - f) ** (1 - t * 4) : f; return was[1] + (p[1] - was[1]) * u; } was = p; } return was[1];
}
function splitItems(items, at) {
  const cut = items.filter(x => at > x.start + 1e-6 && at < x.start + x.bars - 1e-6), more = []; if (!cut.length) return toast("There is nothing to cut there");
  edit(() => cut.forEach(x => {
    const y = structuredClone(x), left = len16(at - x.start); y.id = uid(x.points ? "a" : "c"); y.start = at; y.bars = len16(x.bars - left);
    if (x.points) { const b = left * 4, v = autoAt(x, b); y.points = [[0, v, 0], ...x.points.filter(p => p[0] > b + 1e-6).map(p => [p[0] - b, p[1], p[2]])]; if (y.points.length < 2) y.points.push([y.bars * 4, v, 0]); x.points = [...x.points.filter(p => p[0] < b - 1e-6), [b, v, 0]]; }
    else y.offset = len16(((x.offset || 0) + left) % (pat(x.pattern)?.bars || 1));
    x.bars = left; more.push(y); (x.points ? P.automation : P.clips).push(y);
  }));
  pickItems(more.map(x => x.id)); showPicks(); for (const x of [...cut, ...more]) squash($(`#lanes [data-id="${x.id}"]`)); return more;
}
function setCut(on) {
  CUT.on = on; document.body.classList.toggle("cutting", on); const b = $("#cut-tool"); b.classList.toggle("on", on); b.ariaPressed = on; squash(b); if (!on) guide(null); toast(on ? "Click a clip to cut it in two. S or Esc puts the scissors away" : "Scissors away");
}

// ── a hand on a clip ─────────────────────────────────────────────────────
/** A press on a clip or on automation: move it with all that is picked, or pull one of its edges.
 *  `draw` paints its inside anew; `click` is for a press that moved nothing. */
function itemDown(e, c, box, { draw, click } = {}) {
  if (e.button !== 0) return; e.stopPropagation();
  if (CUT.on) { const at = cutSpot(e, c, box); guide(null); if (at !== null) splitItems(handful(c), at); return; }
  if (e.ctrlKey || e.metaKey) {  // one more, or one less
    const ids = new Set(pickedOnes().map(x => x.id)); ids.has(c.id) ? ids.delete(c.id) : ids.add(c.id); pickItems([...ids], ids.has(c.id) ? c.id : [...ids][0]); showPicks(); renderFocus(); return;
  }
  const p = c.points ? null : pat(c.pattern), edge = e.target.classList.contains("grip") ? (e.target.classList.contains("l") ? "l" : "r") : "", copy = e.altKey && !edge, before = JSON.stringify(P), laneH = box.parentElement.offsetHeight, x0 = e.clientX, y0 = e.clientY;
  if (!isPicked(c.id)) PICK.clear(); selClip = c.id; if (p) sel = c.pattern; showPicks();
  const all = pickedOnes().map(x => ({ x, node: $(`#lanes [data-id="${x.id}"]`), start: x.start, bars: x.bars, lane: x.lane, offset: x.offset || 0, points: x.points && structuredClone(x.points) })), me = all.find(o => o.x === c); let moved = false; box.classList.add("dragging");
  const place = (o) => { if (o.node) { o.node.style.left = o.x.start * barPx + 1 + "px"; o.node.style.width = Math.max(3, o.x.bars * barPx - 2) + "px"; } }, inside = (o) => { if (o.x === c) return draw?.(); const q = !o.points && pat(o.x.pattern); if (q && o.node) drawClip($("canvas", o.node), q, o.x); };
  const move = (ev) => {
    const g = gridOf(ev), far = (ev.clientX - x0) / barPx; if (!moved && Math.hypot(ev.clientX - x0, ev.clientY - y0) < 3) return;
    if (edge === "r") {
      const by = toGrid(me.start + me.bars + far, g) - me.start - me.bars;
      for (const o of all) { o.x.bars = len16(Math.max(Math.min(g, o.bars), 1 / 64, o.bars + by)); if (o.points) o.x.points.forEach((q, n) => (q[0] = o.points[n][0] * o.x.bars / o.bars)); place(o); inside(o); } guide(c.start + c.bars);
    } else if (edge === "l") {
      const by = toGrid(me.start + far, g) - me.start;
      for (const o of all) { if (o.points) continue; const q = pat(o.x.pattern) || { bars: 1 }, once = isRecording(q), d = Math.max(-o.start, once ? -o.offset : -1e9, Math.min(o.bars - Math.max(1 / 64, Math.min(g, o.bars)), by)); o.x.start = len16(o.start + d); o.x.bars = len16(o.bars - d); o.x.offset = len16((((o.offset + d) % q.bars) + q.bars) % q.bars); place(o); inside(o); } guide(c.start);
    } else {
      const [d, dl] = moveItems(all, Math.abs(far) * barPx < 3 ? 0 : toGrid(me.start + far, g) - me.start, Math.round((ev.clientY - y0) / laneH));
      for (const o of all) { o.x.start = len16(o.start + d); o.x.lane = o.lane + dl; place(o); if (o.node) o.node.style.transform = `translateY(${dl * laneH}px)` + (o.x === c && !o.points ? ` scale(1.04) rotate(${Math.max(-5, Math.min(5, ev.movementX / 3))}deg)` : ""); } guide(c.start);
    }
    moved = all.some(o => o.x.start !== o.start || o.x.bars !== o.bars || o.x.lane !== o.lane); document.body.classList.toggle("moving", moved && !edge);
  };
  const up = () => {
    for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); removeEventListener("pointermove", move); document.body.classList.remove("moving"); box.classList.remove("dragging"); guide(null);
    if (moved && copy) {  // the ones that stay keep their names, so the ones in the hand are the new ones
      const ids = []; for (const o of all) { const stay = { ...structuredClone(o.x), start: o.start, lane: o.lane }; o.x.id = uid(o.points ? "a" : "c"); ids.push(o.x.id); putItems([stay]); if (o.x === c) selClip = c.id; } pickItems(ids, c.id);
    }
    if (moved) { snapshot(before); queueSave(); renderAll(); all.forEach(o => squash($(`#lanes [data-id="${o.x.id}"]`))); return; }
    all.forEach(o => { if (o.node) o.node.style.transform = ""; place(o); }); PICK.clear(); showPicks(); followPattern(); renderStrip(); renderFocus(); click?.();  // the clip itself stays on the page, or a double-click would never reach it
  };
  addEventListener("pointermove", move); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up);
}
/** One long recording: nothing comes before where it begins. */
function isRecording(p) { const ks = Object.keys(p.rows || {}), i = ks.length === 1 && P.rack[+ks[0]]; return !!i && isTake(i.sound) && !Object.keys(p.roll || {}).length; }

/** Ctrl and drag beside the clips: a box around the ones to pick. With Shift, more of them. */
function pickBox(e) {
  e.preventDefault(); e.stopPropagation(); const lanes = $("#lanes"), rows = $$("#lanes > .lane"), kept = e.shiftKey ? pickedOnes().map(x => x.id) : [], band = el("div", "pick-band"), at = (ev) => { const r = lanes.getBoundingClientRect(); return [ev.clientX - r.left, ev.clientY - r.top]; }, [x0, y0] = at(e); let moved = false, last = e;
  const go = (ev) => {
    last = ev; const [x, y] = at(ev); if (!moved && Math.hypot(x - x0, y - y0) < 5) return; if (!moved) { moved = true; lanes.append(band); }
    const l = Math.max(HEAD, Math.min(x0, x)), r = Math.max(x0, x), t = Math.min(y0, y), b = Math.max(y0, y); Object.assign(band.style, { left: l + "px", top: t + "px", width: Math.max(0, r - l) + "px", height: b - t + "px" });
    const on = rows.map(q => q.offsetTop < b && q.offsetTop + q.offsetHeight > t), a = (l - HEAD) / barPx, z = (r - HEAD) / barPx, ids = clipsAll().filter(c => kept.includes(c.id) || on[c.lane] && c.start < z && c.start + c.bars > a).map(c => c.id); pickItems(ids); showPicks();
  };
  const run = () => { if (!band.isConnected && moved) return; const s = $("#stage"), r = s.getBoundingClientRect(), dx = last.clientX > r.right - 30 ? 12 : last.clientX < r.left + HEAD + 10 && moved ? -12 : 0, dy = last.clientY > r.bottom - 30 ? 9 : last.clientY < r.top + 40 && moved ? -9 : 0; if (moved && (dx || dy)) { s.scrollBy(dx, dy); go(last); } if (held) requestAnimationFrame(run); }; let held = true; run();
  const up = () => { held = false; for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); removeEventListener("pointermove", go); band.remove(); if (!moved && !kept.length) { pickItems([]); showPicks(); } renderFocus(); const n = pickedOnes().length; if (moved && n > 1) toast(`${n} clips picked. Drag, Ctrl+B, Ctrl+C or Delete`); };
  addEventListener("pointermove", go); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up);
}
/** A press on a track where no clip is. */
function laneDown(e, body, li) {
  if (e.target !== body || e.button) return; if (e.ctrlKey || e.metaKey) return pickBox(e);
  const leave = LEAVE.now || CUT.on, put = () => { if (leave) return; if (pickedOnes().length > 1) { pickItems([]); showPicks(); renderFocus(); return; } if (sel) placeClip(sel, li, spotAt(e, body)); }; if (e.shiftKey) dragLoop(e, put); else put();
}
/** What the menu of a clip says when several are picked. */
function manyMenu(e, c) {
  const items = pickedOnes(); if (items.length < 2 || !isPicked(c.id)) return null; const n = clipCount(items.length), off = items.every(x => x.mute), at = cutSpot(e, c);
  return [[`${off ? "Unmute" : "Mute"} ${n}`, () => muteItems(items)], ["Duplicate to the right", () => repeatItems(items)], [`Copy ${n}`, () => copyItems(items)], [`Cut ${n}`, () => copyItems(items, true)], ...ftMenu(items), ...auMenu(items), ...(at !== null ? [["Split all of them here", () => splitItems(items, at)]] : []), [`Delete ${n}`, () => removeItems(items), "danger"]];
}

// ── keys ─────────────────────────────────────────────────────────────────
let nudged = 0;
/** Keys for the clips, only while the playlist is what you see. Returns true when it used the key. */
function playKey(e) {
  if (!(view === "playlist" || (view === "mixer" && shows("playlist")))) return false; const k = e.key.toLowerCase(), ctrl = e.ctrlKey || e.metaKey, some = pickedOnes();
  if (ctrl && !e.altKey && !e.shiftKey) {
    if (k === "a") { pickItems(clipsAll().map(x => x.id)); showPicks(); renderFocus(); toast(some.length || PICK.size ? `${PICK.size} clips picked` : "No clips yet"); return true; }
    if (k === "b" || k === "d") { repeatItems(); return true; } if (k === "v") { if (!e.repeat) pasteItems(); return true; }
    if (k === "c" || k === "x") { if (String(getSelection())) return false; if (!e.repeat) copyItems(some, k === "x"); return true; } return false;
  }
  if (ctrl || e.altKey) return false; if (k === "s") { if (!e.repeat) setCut(!CUT.on); return true; } if (k === "escape" && CUT.on) { setCut(false); return true; }
  if (!some.length) return false; if (k === "delete" || k === "backspace") { removeItems(some); return true; } if (k === "escape") { if (["#pop", "#menu", "#help"].some(q => !$(q).hidden)) return false; pickItems([]); showPicks(); renderFocus(); return true; }
  const to = { arrowleft: [-1, 0], arrowright: [1, 0], arrowup: [0, -1], arrowdown: [0, 1] }[k]; if (!to) return false;
  const g = e.shiftKey ? (grid >= 1 ? 1 / 4 : 1 / 64) : snapOn ? grid : 1 / 4, [d, dl] = moveItems(some, to[0] * g, to[1]); if (!d && !dl) return true;
  if (performance.now() - nudged > 900) snapshot(); nudged = performance.now(); redo.length = 0; some.forEach(x => { x.start = len16(x.start + d); x.lane += dl; }); renderPlaylist(); renderFocus(); queueSave(); seeItems(some); return true;
}
addEventListener("pointermove", (e) => { if (!CUT.on) return; const b = e.target.closest?.("#lanes [data-id]"), c = b && clipsAll().find(x => x.id === b.dataset.id); guide(c ? cutSpot(e, c, b) : null); });
$("#cut-tool").onclick = () => setCut(!CUT.on);

// ── tracks ───────────────────────────────────────────────────────────────
const itemsAll = () => [...P.clips, ...P.automation, ...(P.outside || [])];
const lanesBusy = () => (HUM.on || KR.on || RC.phase !== "idle" ? (toast("Finish the recording first"), true) : false);
/** The left end of a track: its colour, and the handle to move it. */
function laneGrab(li) {
  const g = el("i", "lane-grab"), l = P.lanes[li]; if (l.color) g.style.setProperty("--lc", l.color); g.title = "Drag to move the track. Right-click for its colour and more";
  g.onpointerdown = (e) => {
    if (e.button) return; e.preventDefault(); e.stopPropagation(); if (lanesBusy()) return; const rows = $$("#lanes > .lane"), row = rows[li], h = row.offsetHeight, y0 = e.clientY; let to = li, moved = false; row.classList.add("lifted");
    const mv = (ev) => { const y = ev.clientY - y0; if (Math.abs(y) > 4) moved = true; if (!moved) return; to = Math.max(0, Math.min(rows.length - 1, li + Math.round(y / h))); row.style.transform = `translateY(${y}px)`; rows.forEach((r, i) => { if (r !== row) r.style.transform = i > li && i <= to ? `translateY(${-h}px)` : i < li && i >= to ? `translateY(${h}px)` : ""; }); };
    const up = () => { removeEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); if (to !== li) { rows.forEach(r => (r.style.transform = "")); $("#lanes").replaceChildren(); moveLane(li, to); } else { rows.forEach(r => (r.style.transform = "")); row.classList.remove("lifted"); if (!moved) laneMenu(e, li); } };
    addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up);
  };
  return g;
}
function laneOrder(order) { const now = new Map(order.map((was, i) => [was, i])); P.lanes = order.map(i => P.lanes[i]); for (const x of itemsAll()) x.lane = now.get(x.lane) ?? 0; }
function moveLane(a, b) { if (lanesBusy() || b < 0 || b >= P.lanes.length) return; edit(() => { const o = P.lanes.map((_, i) => i); o.splice(b, 0, ...o.splice(a, 1)); laneOrder(o); }); squash($$("#lanes > .lane")[b]); }
function addLane(at) { if (lanesBusy()) return; edit(() => { P.lanes.splice(at, 0, { name: `Track ${P.lanes.length + 1}`, mute: false }); for (const x of itemsAll()) if (x.lane >= at) x.lane++; }); $$("#lanes > .lane")[at]?.querySelector("input")?.select(); }
function removeLane(li) {
  if (lanesBusy()) return; if (P.lanes.length < 2) return toast("A song needs a track"); const name = P.lanes[li].name, n = itemsAll().filter(x => x.lane === li).length;
  edit(() => { const on = (x) => x.lane !== li; P.clips = P.clips.filter(on); P.automation = P.automation.filter(on); if (P.outside) P.outside = P.outside.filter(on); laneOrder(P.lanes.map((_, i) => i).filter(i => i !== li)); }); keepPicks(); toast(n ? `${name} and its ${clipCount(n)} are gone. Ctrl+Z brings them back` : `${name} is gone`);
}
function laneMenu(e, li) {
  const l = P.lanes[li], row = el("div", "lane-cols"); for (const c of ["", ...COLORS]) { const b = btn("", (l.color || "") === c ? "on" : "", () => { $("#menu").hidden = true; edit(() => (P.lanes[li].color = c)); }, c ? "This colour" : "No colour"); b.style.setProperty("--c", c || "#2c2822"); b.ariaLabel = b.title; row.append(b); }
  const n = itemsAll().filter(x => x.lane === li).map(x => x.id);
  openMenu(e, [row, ["Rename", () => { const i = $$("#lanes > .lane")[li].querySelector("input"); i.focus(); i.select(); }], ...(n.length ? [["Pick its clips", () => { pickItems(clipsAll().filter(x => x.lane === li).map(x => x.id)); showPicks(); renderFocus(); }]] : []), ...(li ? [["Move up", () => moveLane(li, li - 1)]] : []), ...(li < P.lanes.length - 1 ? [["Move down", () => moveLane(li, li + 1)]] : []), ["Add a track below", () => addLane(li + 1)], ["Delete the track", () => removeLane(li), "danger"]]);
}
/** "Beat 2", "Beat 3": a name nothing here has yet. */
function freeName(name, all) { const base = name.replace(/ \d+$/, ""), taken = new Set(all); let n = (+(name.match(/ (\d+)$/) || [])[1] || 1) + 1; while (taken.has(`${base} ${n}`)) n++; return `${base} ${n}`; }
