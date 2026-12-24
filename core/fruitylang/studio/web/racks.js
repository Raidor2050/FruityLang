"use strict";
// The channel rack put in order: rename, copy, move and remove sounds, solo them, and choose their
// mixer track right on the row. And the mixer's effects, dragged to another place or another track.

const rackOwn = (ch) => !!P.rack[ch.index];
/** Do something to the rack on the server, which moves every note, knob and link along. `now`: where a
 *  channel's number went, so what is picked stays picked. */
async function rackEdit(edits, now) {
  if (lanesBusy()) return false; [...BOXES.values()].filter(b => b.kind === "ch" && now && now(b.index) !== b.index).forEach(b => closeBox(b));
  await save(); try { await api("POST", "/studio/edit", { edits }); } catch { return false; }
  if (now) {
    const to = (i) => { const n = now(+i); return n === null ? null : n; }; if (R.ch !== null) { const n = to(R.ch); R.ch = n === null ? null : String(n); } if (TAP.k !== null) { const n = to(TAP.k); TAP.k = n === null ? null : String(n); }
    if (RC.ch !== null && RC.ch !== undefined && RC.ch >= 0) { const n = to(RC.ch); RC.ch = n === null ? null : n; }
    for (const p of P.patterns) { const was = CR.kinds[p.id]; if (was) CR.kinds[p.id] = Object.fromEntries(Object.entries(was).map(([k, v]) => [to(k), v]).filter(([k]) => k !== null)); } localStorage.crKinds = JSON.stringify(CR.kinds);
  }
  await pullSong().catch(quietly); await loadChannels(); loadMixer(); return true;
}
const rackRemove = async (ch) => { if (await rackEdit([{ do: "remove_channel", index: ch.index }], i => (i === ch.index ? null : i - (i > ch.index)))) toast(`${ch.name} is gone, with its notes. Ctrl+Z brings it back`); };
async function rackCopy(ch) { if (await rackEdit([{ do: "copy_channel", index: ch.index }], i => i + (i > ch.index))) { popIn($(`#rows .row[data-ch="${ch.index + 1}"]`)); toast(`${(P.rack[ch.index + 1] || {}).name} is below it: the same sound, nothing played yet`); } }
async function rackMove(from, to) {
  to = Math.max(0, Math.min(P.rack.length - 1, to)); if (to === from) return;
  if (await rackEdit([{ do: "move_channel", index: from, to }], i => (i === from ? to : from < to ? i - (i > from && i <= to) : i + (i >= to && i < from)))) spring($(`#rows .row[data-ch="${to}"]`), [{ filter: "brightness(1.9)" }, { filter: "none" }], { ms: 600 });
}
function rackRename(ch) {
  const b = $(`#rows .row[data-ch="${ch.index}"] .name`); if (!b) return; const i = el("input", "row-name"); i.value = ch.name; i.spellcheck = false; i.ariaLabel = "Channel name"; b.replaceWith(i); i.focus(); i.select(); let done = false;
  const end = (keep) => { if (done) return; done = true; const v = i.value.trim().slice(0, 120); if (keep && v && v !== ch.name) { ch.name = v; if (rackOwn(ch)) edit(() => (P.rack[ch.index].name = v)); else api("PATCH", `/channels/${ch.index}`, { name: v }).catch(quietly); save().then(loadChannels); } else renderRack(); };
  i.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") end(true); if (e.key === "Escape") end(false); }; i.onblur = () => end(true); i.onpointerdown = (e) => e.stopPropagation();
}
/** What the row's menu has for the sound itself. */
const rackMenu = (ch) => (rackOwn(ch) ? [["Rename", () => rackRename(ch)], ["Duplicate the channel", () => rackCopy(ch)], ...(ch.index ? [["Move up", () => rackMove(ch.index, ch.index - 1)]] : []), ...(ch.index < P.rack.length - 1 ? [["Move down", () => rackMove(ch.index, ch.index + 1)]] : [])] : []);
/** Drag a name up or down: the row goes with it. A plain click still opens the sound. */
function rackDrag(b, ch) {
  if (!rackOwn(ch) || P.rack.length < 2) return; b.title += ". Drag it up or down to move the row";
  b.addEventListener("pointerdown", (e) => {
    if (e.button) return; const rows = $$("#rows .row[data-ch]"), row = b.closest(".row"), at = rows.indexOf(row), y0 = e.clientY, tops = rows.map(r => r.offsetTop + r.offsetHeight / 2), h = row.offsetHeight; let to = at, moved = false;
    const mv = (ev) => { const y = ev.clientY - y0; if (!moved && Math.abs(y) < 7) return; if (!moved) { moved = true; row.classList.add("lifted"); } row.style.transform = `translateY(${y}px)`; const c = tops[at] + y; to = tops.reduce((n, t, i) => (i !== at && (i < at ? c < t : c > t) ? (i < at ? Math.min(n, i) : Math.max(n, i)) : n), at); rows.forEach((r, i) => { if (r !== row) r.style.transform = i > at && i <= to ? `translateY(${-h}px)` : i < at && i >= to ? `translateY(${h}px)` : ""; }); };
    const up = () => {
      removeEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); if (!moved) return; const eat = (c) => { c.stopPropagation(); c.preventDefault(); }; addEventListener("click", eat, true); setTimeout(() => removeEventListener("click", eat, true), 0);  // letting go isn't a click
      if (to === at) { rows.forEach(r => (r.style.transform = "")); row.classList.remove("lifted"); } else rackMove(+row.dataset.ch, +rows[to].dataset.ch).then(() => { if (row.isConnected) renderRack(); });
    };
    addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up);
  });
}
async function rackMute(ch) { const on = !ch.muted; await save(); try { await api("PATCH", `/channels/${ch.index}`, { mute: on }); } catch { return; } await pullSong().catch(quietly); loadChannels(); }
/** Hear one sound alone; with Shift, one more. Off again, the others are as they were. */
async function rackSolo(ch, also) { await save(); try { await api("PATCH", `/channels/${ch.index}`, { solo: !ch.solo, ...(also && rackOwn(ch) ? { also: true } : {}) }); } catch { return; } await pullSong().catch(quietly); loadChannels(); }
function soloButton(ch) {
  const b = btn("S", "m s" + (ch.solo ? " on" : ""), (e) => rackSolo(ch, e.shiftKey), ch.solo ? "Solo off: the others are as they were" : "Solo: hear only this. Shift+click to hear several"); b.ariaLabel = `Solo ${ch.name}`; b.ariaPressed = !!ch.solo; b.hidden = !!ch.away && !APART; return b;
}

// ── its mixer track, right there ─────────────────────────────────────────
async function setInsert(ch, n) {
  n = Math.max(0, Math.min(126, n)); if (n === +(ch.mixer || 0)) return; ch.mixer = n;
  if (rackOwn(ch)) { if (!await mixEdit([{ do: "instrument", index: ch.index, insert: n }])) return; } else { await save(); try { await api("PATCH", `/channels/${ch.index}`, { insert: n }); } catch { return; } }
  await loadChannels(); const m = MX.find(x => x.index === n); toast(n ? `${ch.name} goes to mixer track ${n}${m && m.name && !/^Insert /.test(m.name) ? `, ${m.name}` : ""}` : `${ch.name} goes straight to the master`);
}
/** Scroll or drag on the number, or right-click to choose by name. */
function insertHand(b, ch) {
  const num = b.querySelector("span"); let n = +(ch.mixer || 0), t = 0; const show = () => (num.textContent = n || "M"), step = (d) => { n = Math.max(0, Math.min(126, n + d)); show(); }; b.title += ". Scroll or drag up and down to choose another, right-click for the list";
  b.addEventListener("wheel", (e) => { if (e.ctrlKey) return; e.preventDefault(); e.stopPropagation(); step(e.deltaY < 0 ? 1 : -1); clearTimeout(t); t = setTimeout(() => setInsert(ch, n), 420); }, { passive: false });
  b.addEventListener("pointerdown", (e) => {
    if (e.button) return; const y0 = e.clientY, was = n; let moved = false; const mv = (ev) => { const d = Math.round((y0 - ev.clientY) / 9); if (d) moved = true; if (moved) { n = Math.max(0, Math.min(126, was + d)); show(); } };
    const up = () => { removeEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); if (!moved) return; b.onclick = null; setInsert(ch, n).then(() => { if (b.isConnected) renderRack(); }); }; addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up);
  });
  b.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); insertList(b, ch); };
}
async function insertList(from, ch) {
  if (!MX.length) await loadMixer(); const list = el("div", "pick-list ins-list"), now = +(ch.mixer || 0), go = (n) => { closePop(); setInsert(ch, n); }, used = new Set(CH.map(c => +(c.mixer || 0)));
  const row = (n, name) => { const b = btn("", n === now ? "on" : "", () => go(n)); b.style.setProperty("--c", insertHex(n)); b.append(el("i"), el("b", "", n || "M"), el("span", "", name)); return b; };
  list.append(row(0, "Straight to the master"), ...MX.filter(m => m.index && (used.has(m.index) || Object.keys(m.effects || {}).length || !/^Insert \d+$/.test(m.name))).map(m => row(m.index, m.name)));
  openPop(from, [el("h3", "", `${ch.name} goes to`), list, btn("A track of its own", "btn hot big", async () => { closePop(); const n = await ownInsert(ch); if (n) { await loadChannels(); toast(`${ch.name} has mixer track ${n} to itself`); } })], "picker"); list.querySelector(".on")?.scrollIntoView({ block: "center" });
}

// ── effects in another order ─────────────────────────────────────────────
async function fxMove(from, to, copy) {
  if (!copy && from.insert === to.insert && (to.slot === from.slot || to.slot === from.slot + 1)) return; const name = ((MX.find(m => m.index === from.insert) || {}).effects || {})[from.slot] || "The effect";
  [...BOXES.values()].filter(b => b.kind === "fx" && (b.key.startsWith(`fx:${from.insert}:`) || b.key.startsWith(`fx:${to.insert}:`))).forEach(b => closeBox(b)); fxAt = null;
  if (!await mixEdit([{ do: copy ? "copy_effect" : "move_effect", insert: from.insert, slot: from.slot, to_insert: to.insert, ...(to.slot === null ? {} : { to_slot: to.slot }) }])) return;
  if (from.insert !== to.insert || copy) toast(`${name} ${copy ? "copied" : "moved"} to ${(MX.find(m => m.index === to.insert) || {}).name || `track ${to.insert}`}`);
}
function fxHand(b, i, k) {
  b.draggable = true; b.dataset.slot = k; b.title += ". Drag it to another place or track, with Ctrl to copy it"; b.ondragstart = (e) => { e.stopPropagation(); e.dataTransfer.setData("text/fl-slot", `${i}:${k}`); e.dataTransfer.effectAllowed = "copyMove"; b.classList.add("lifted"); }; b.ondragend = () => { b.classList.remove("lifted"); fxLine(null); };
}
function fxLine(b, after) { $$(".fx.above, .fx.below").forEach(x => x.classList.remove("above", "below")); if (b) b.classList.add(after ? "below" : "above"); }
/** Where an effect being dragged would go: a track, and the slot it comes before (null: the end). */
function fxDrop(e, mix) { const b = e.target.closest(".fx"), after = b && e.clientY > b.getBoundingClientRect().top + b.offsetHeight / 2; fxLine(b, after); return { kind: "slot", box: mix, insert: +mix.dataset.insert, slot: b ? +b.dataset.slot + (after ? 1 : 0) : null }; }
