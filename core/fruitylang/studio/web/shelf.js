"use strict";
// The songs you saved: when, a search, and what can be done with each.

function whenSaid(t) {
  if (!t) return ""; const d = new Date(t * 1000), now = new Date(), day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime(), ago = Math.round((day(now) - day(d)) / 864e5), time = d.toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
  return ago <= 0 ? `Today, ${time}` : ago === 1 ? `Yesterday, ${time}` : ago < 7 ? `${d.toLocaleDateString([], { weekday: "long" })}, ${time}` : d.toLocaleDateString([], { day: "numeric", month: "short", ...(d.getFullYear() === now.getFullYear() ? {} : { year: "numeric" }) });
}
async function openSongs() {
  const name = el("input", "rename"); name.value = P.name; name.spellcheck = false; name.ariaLabel = "Song name";
  name.onkeydown = (e) => { if (e.key === "Enter") name.blur(); if (e.key === "Escape") closePop(); }; name.onchange = () => { const v = name.value.trim(); if (v) edit(() => (P.name = v)); };
  const list = el("div", "pick-list songs"), row = el("div", "fx-acts"), find = el("input", "find"); row.append(btn("New blank song", "btn", () => startSong({})), btn("Start from a genre", "btn hot", () => { closePop(); showSide("sounds"); genNew = true; showBrowser("genres"); }));
  find.placeholder = "Search your songs"; find.spellcheck = false; find.ariaLabel = find.placeholder; find.hidden = true; let r = null;
  openPop($("#song"), [name, saveRow(name), row, find, list], "songs-pop"); const get = async () => { try { r = await api("GET", "/project/list"); } catch { return; } find.hidden = r.songs.length + r.kept.length + r.projects.length < 8; draw(); };
  const load = async (s) => { closePop(); if (!await saveFirst(`opening "${s.name}"`)) return; try { await api("POST", "/project/load", { path: s.path }); } catch { return; } arrive(); };
  const act = async (s, what, to) => { try { const out = await api("POST", "/project/file", { path: s.path, do: what, ...(to ? { name: to } : {}) }); if (out.path && PROJ.song && PROJ.song.path === s.path) { await pullSong().catch(quietly); loadProject(); } await get(); return out; } catch { return null; } };
  const drop = async (s) => { const out = await act(s, "delete"); if (!out) return; const back = el("div", "song-back"); back.append(el("span", "", `"${s.name}" is deleted`), btn("Bring it back", "text", async () => { back.remove(); await act({ path: out.path }, "restore"); })); list.before(back); popIn(back); setTimeout(() => back.remove(), 12000); };
  const renaming = (line, s) => {
    const i = el("input", "rename"); i.value = s.name; i.spellcheck = false; i.ariaLabel = "New name"; line.replaceChildren(i); i.focus(); i.select(); let done = false; const end = async (keep) => { if (done) return; done = true; const v = i.value.trim(); if (keep && v && v !== s.name) { if (!await act(s, "rename", v)) draw(); } else draw(); };
    i.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") end(true); if (e.key === "Escape") end(false); }; i.onblur = () => end(true);
  };
  const line = (s, own) => {
    const x = el("div", "song-line"), b = btn("", "song-open", () => load(s), s.path); b.append(el("span", "", s.name), ...(s.when ? [el("small", "", whenSaid(s.when))] : [])); x.append(b); if (!own) return x;
    const menu = (e) => openMenu(e, [["Open", () => load(s)], ["Rename", () => renaming(x, s)], ["Duplicate", async () => { const out = await act(s, "copy"); if (out) toast(`${out.name} is there too`); }], ["Show the file", () => api("POST", "/project/show", { path: s.path }).catch(quietly)], ["Delete", () => drop(s), "danger"]]);
    const more = btn("", "song-more", (e) => { e.stopPropagation(); menu(e); }, "Rename, duplicate or delete it"); more.innerHTML = '<svg viewBox="0 0 16 16"><circle cx="3.5" cy="8" r="1.4"/><circle cx="8" cy="8" r="1.4"/><circle cx="12.5" cy="8" r="1.4"/></svg>'; more.ariaLabel = `${s.name}: more`; x.append(more); x.oncontextmenu = menu; return x;
  };
  const draw = () => {
    const q = find.value.trim().toLowerCase().split(/\s+/).filter(Boolean), fits = (s) => q.every(w => s.name.toLowerCase().includes(w)), out = []; const add = (t, xs, own) => { xs = xs.filter(fits); if (xs.length) out.push(el("p", "", t), ...xs.map(s => line(s, own))); };
    add("Your songs", r.songs, true); add("Not saved, but kept for you", r.kept); add("FL Studio projects, brought in as a copy", r.projects); if (!out.length && q.length) out.push(el("p", "", "No song by that name")); list.replaceChildren(...out);
  };
  find.oninput = draw; find.onkeydown = (e) => { if (e.key === "Enter") $(".song-open", list)?.click(); if (e.key === "Escape") closePop(); }; get();
}
