// The Mix/DJ crate's playlists: a row of names above the songs. Songs are dragged onto them, their
// order is kept, and everything is saved the moment it changes (djlists.py).
"use strict";
const djList = () => DJ.lists.find(l => l.id === DJ.list) || null;
/** The songs of the crate, without what lies on the open song's playlist: that has a name of its own above them. */
const HERE = "here", djSongs = () => DJ.rows.filter(r => r.kind !== "clip"), djClips = () => DJ.rows.filter(r => r.kind === "clip" && r.here).sort((a, b) => a.place - b.place);
const djSorted = () => !!djList() && DJ.sort === "order" && !DJ.find;   // the playlist as it was put together
const djMany = (n) => `${n} ${n === 1 ? "song" : "songs"}`;
function djOpen(id) {
  DJ.list = id; localStorage.djList = id; DJ.sort = id && id !== HERE ? "order" : id ? "place" : DJ.sort === "order" || DJ.sort === "place" ? "match" : DJ.sort; DJ.chosen = -1; DJ.sel.clear(); const b = $("#dj-rows"); if (b) b.scrollTop = 0; djCrate();
  djClipsReady();
}
/** Clips are made ready before a deck wants them, one after another. */
function djClipsReady() {
  if (DJ.list === HERE) for (const r of djClips().slice(0, 12)) if (r.state === "clip" && !r.busy) api("POST", `/dj/soon/${r.id}`, undefined, { quiet: true }).catch(quietly);   // ready before they are wanted
}
function djTook(lists) { DJ.lists = lists; if (DJ.list && DJ.list !== HERE && !djList()) djOpen(""); else if (djHere()) djCrateSoon(); }
/** A change to one playlist, shown at once. */
async function djListTo(id, body) { const r = await api("PATCH", `/dj/lists/${id}`, body), i = DJ.lists.findIndex(l => l.id === id); if (i >= 0) DJ.lists[i] = r; djCrate(); return r; }
async function djListNew(name, tracks = [], { open = true, write = true } = {}) {
  const r = await api("POST", "/dj/lists", { name, tracks }); if (!DJ.lists.some(l => l.id === r.id)) DJ.lists.push(r); if (open) djOpen(r.id); else djCrate();
  if (write) djNaming(r.id); return r;
}
async function djListAdd(id, ids) {
  const had = DJ.lists.find(l => l.id === id); if (!had || !ids.length) return; const was = had.tracks.length, r = await djListTo(id, { add: ids }), n = r.tracks.length - was;
  toast(n ? `Added ${djMany(n)} to ${r.name}` : `Already in ${r.name}`); const c = $(`#dj-tabs [data-list="${id}"]`); if (c) squash(c);
}
async function djListTake(ids) {
  const L = djList(); if (!L || !ids.length) return; const was = [...L.tracks]; await djListTo(L.id, { remove: ids }); DJ.sel.clear(); DJ.chosen = -1; djCrate();
  djSaid(`${djMany(ids.length)} out of ${L.name}`, () => djListTo(L.id, { tracks: was }));
}
async function djListDrop(L) {
  const r = await api("DELETE", `/dj/lists/${L.id}`); djTook(DJ.lists.filter(l => l.id !== L.id)); djCrate();
  djSaid(`${L.name} is deleted. Its songs are still in the crate`, async () => { const b = await api("POST", "/dj/lists", r); if (!DJ.lists.some(l => l.id === b.id)) DJ.lists.splice(r.at, 0, b); djOpen(b.id); });
}
/** What just happened, with a way back. */
function djSaid(text, back) {
  let b = $("#dj-said"); if (!b) { b = el("div"); b.id = "dj-said"; $("#dj-crate").append(b); } b.replaceChildren(el("span", "", text), btn("Undo", "text", () => { b.hidden = true; Promise.resolve(back()).catch(quietly); })); b.hidden = false; popIn(b); clearTimeout(DV.said); DV.said = setTimeout(() => (b.hidden = true), 8000);
}

// ── the names ────────────────────────────────────────────────────────────
function djTabs() {
  const box = $("#dj-tabs"); if (!box || $("input", box)) return; const songs = djSongs().length, clips = djClips().length, sig = JSON.stringify([DJ.list, songs, clips, DJ.lists.map(l => [l.id, l.name, l.tracks.length])]); if (box.sig === sig) return; box.sig = sig; const had = new Set([...box.children].map(e => e.dataset.list));
  const tab = (id, name, n) => { const b = btn("", "dj-tab" + (DJ.list === id ? " on" : ""), () => { if (DJ.list !== id) { djOpen(id); squash($(`#dj-tabs [data-list="${id}"]`)); } }, id === HERE ? "Every clip on your playlist: what you recorded and what you wrote. Put them on a deck and mix with them" : id ? "Click to open, double-click to rename, right-click for more" : "Every song in the crate"); b.append(el("b", "", name), el("i", "", String(n))); b.dataset.list = id; return b; };
  const all = tab("", "All songs", songs), here = tab(HERE, "This song", clips), more = btn("+", "dj-tab new", (e) => djListMenu(e.currentTarget), "A new playlist. Drop songs here to start one with them"); more.dataset.list = "+"; more.setAttribute("aria-label", "New playlist");
  box.replaceChildren(all, here, ...DJ.lists.map((l) => {
    const b = tab(l.id, l.name, l.tracks.length); b.draggable = true; b.ondblclick = () => djNaming(l.id); b.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); djTabMenu(l, e); };
    b.ondragstart = (e) => { e.dataTransfer.setData("text/djlist", l.id); e.dataTransfer.effectAllowed = "move"; }; djDrops(b, (ids) => djListAdd(l.id, ids), (other) => { if (other !== l.id) api("PATCH", `/dj/lists/${other}`, { place: DJ.lists.findIndex(x => x.id === l.id) }).catch(quietly); }); return b;
  }), more);
  djDrops(more, (ids) => djListNew("New playlist", ids, { open: false }));
  if (had.size) for (const b of box.children) if (!had.has(b.dataset.list)) popIn(b); const on = $(".dj-tab.on", box); if (on) on.scrollIntoView({ block: "nearest" });
}
/** Songs, or another playlist, let go over something. */
function djDrops(node, songs, list) {
  const mine = (e) => [...e.dataTransfer.types].some(t => t === "text/dj" || (list && t === "text/djlist"));
  node.addEventListener("dragover", (e) => { if (mine(e)) { e.preventDefault(); node.classList.add("take"); } }); node.addEventListener("dragleave", () => node.classList.remove("take"));
  node.addEventListener("drop", (e) => { node.classList.remove("take"); if (!mine(e)) return; e.preventDefault(); e.stopPropagation(); const l = e.dataTransfer.getData("text/djlist"); if (l) list(l); else Promise.resolve(songs(djCarried(e))).catch(quietly); });
}
const djCarried = (e) => { try { return JSON.parse(e.dataTransfer.getData("text/djs")); } catch { const id = e.dataTransfer.getData("text/dj"); return id ? [id] : []; } };
function djNaming(id) {
  const b = $(`#dj-tabs [data-list="${id}"]`), L = DJ.lists.find(l => l.id === id); if (!b || !L) return; const f = el("input"); f.value = L.name; f.maxLength = 80; f.setAttribute("aria-label", "Name of the playlist"); f.size = Math.max(8, L.name.length); b.replaceWith(f); f.focus(); f.select(); let over = false;
  const end = (keep) => { if (over) return; over = true; const name = f.value.trim(); f.remove(); $("#dj-tabs").sig = ""; if (keep && name && name !== L.name) djListTo(id, { name }).catch(quietly); djTabs(); };
  f.oninput = () => (f.size = Math.max(8, f.value.length)); f.onblur = () => end(true); f.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") end(true); if (e.key === "Escape") end(false); };
}
function djListMenu(at) {
  const set = DJ.set.map(s => s.id).filter(id => DJ.rows.some(r => r.id === id)), some = djPicked();
  djMenu(at, [["New playlist", () => djListNew("New playlist")], ...(some.length > 1 ? [[`From the ${some.length} songs picked`, () => djListNew("New playlist", some)]] : []), ...(set.length ? [[`From the set you've played (${djMany(set.length)})`, () => djListNew(`Set ${new Date().toLocaleDateString([], { day: "numeric", month: "long" })}`, set)]] : []), ["From a folder on this PC", djFolder]]);
}
function djTabMenu(L, e) {
  const next = L.tracks.map(id => DJ.rows.find(r => r.id === id)).filter(Boolean);
  djMenu(e, [["Rename", () => djNaming(L.id)], ["Make a copy", () => djListNew(L.name, L.tracks)], ...(next.length ? [["Play it with Autopilot", () => { djOpen(L.id); if (!DM.auto) dmAuto(); }], ["Save as a file (.m3u8)", async () => { const r = await api("POST", `/dj/lists/${L.id}/file`); toast(`Saved ${r.name}`); api("POST", "/reveal", { path: r.path }, { quiet: true }).catch(quietly); }]] : []), ["Delete the playlist", () => djListDrop(L)]]);
}
/** "Add to playlist" for some songs. */
function djWhere(ids, at) { djMenu(at, [...DJ.lists.map(l => [l.name, () => djListAdd(l.id, ids).catch(quietly), ids.every(i => l.tracks.includes(i)) ? "on" : ""]), ["New playlist", () => djListNew("New playlist", ids, { open: false }), "act"]]); }

// ── which songs are picked ───────────────────────────────────────────────
const djPicked = () => djShown().filter(r => DJ.sel.has(r.id)).map(r => r.id);
function djPick(i, e = {}) {
  const rows = djShown(), r = rows[i]; if (!r) return; if (e.shiftKey && DJ.chosen >= 0) { if (!e.ctrlKey) DJ.sel.clear(); for (let k = Math.min(i, DJ.chosen); k <= Math.max(i, DJ.chosen); k++) DJ.sel.add(rows[k].id); }
  else if (e.ctrlKey || e.metaKey) { DJ.sel.has(r.id) ? DJ.sel.delete(r.id) : DJ.sel.add(r.id); DJ.chosen = i; } else { DJ.sel.clear(); DJ.sel.add(r.id); DJ.chosen = i; djSoon(r.id); } djMarkRow();
}
/** Ctrl+A: every song shown. Delete: out of this playlist. */
function djListKeys(e) {
  if (!djHere() || !DJ.built || DJ.look !== "list" || e.target && /INPUT|TEXTAREA|SELECT/.test(e.target.tagName)) return; const eat = () => { e.preventDefault(); e.stopImmediatePropagation(); };
  if ((e.ctrlKey || e.metaKey) && !e.shiftKey && !e.altKey && e.key.toLowerCase() === "a") { eat(); djShown().forEach(r => DJ.sel.add(r.id)); djMarkRow(); } else if (e.key === "Delete" && !e.ctrlKey) { eat(); const ids = djPicked(); if (!ids.length || DJ.list === HERE) return; djList() ? djListTake(ids).catch(quietly) : djOut(ids); }
}
addEventListener("keydown", djListKeys, true);
/** Out of the crate altogether, once that is what was meant. */
function djOut(ids) {
  const free = ids.filter(id => !DK.some(d => d.id === id)); if (!free.length) return toast("It's on a deck");
  const go = async () => { for (const id of free) await api("DELETE", `/dj/track/${id}`); DJ.rows = DJ.rows.filter(x => !free.includes(x.id)); DJ.sel.clear(); DJ.chosen = -1; djCrate(); toast(`${djMany(free.length)} out of the crate. The ${free.length === 1 ? "file is" : "files are"} still there`); };
  free.length > 1 || DJ.lists.some(l => l.tracks.includes(free[0])) ? djAsk(`Take ${djMany(free.length)} out of the crate and every playlist? The files stay where they are`, [["Take out", () => go().catch(quietly)], ["Cancel", () => {}]]) : go().catch(quietly);
}
/** What comes after the song that plays: in a playlist the next one of it, else what mixes best. */
function djNext() {
  const lead = DK[DJ.lead || 0].row ? DK[DJ.lead || 0] : DK.find(d => d.row), free = djShown().filter(r => r.state === "ready" && r.there !== false && !DK.some(d => d.id === r.id));
  if (djSorted()) { const at = (r) => djList().tracks.indexOf(r.id), from = lead ? at(lead) : -1, left = free.filter(r => !DJ.played.has(r.id)); return left.find(r => at(r) > from) || left[0] || null; }
  if (!lead) return free.sort((a, b) => (a.energy || 5) - (b.energy || 5))[0] || null; return free.map(r => [djMatch(r) ?? .5, r]).sort((a, b) => b[0] - a[0]).map(x => x[1])[0] || null;
}
async function djFolder() { toast("Choose a folder in the box that opens"); const r = await api("POST", "/dj/folder"); if (!r.ids.length) return; await djFetchCrate(); if (r.list) djOpen(r.list.id); else djCrate(); toast(r.new ? `Listening to ${djMany(r.new)}` : "Those songs are in the crate already"); }
