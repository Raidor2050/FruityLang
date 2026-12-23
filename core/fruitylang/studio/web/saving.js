// Saving a song, and asking before the open one makes room for another.
//
// The open song is always kept as it is, so closing FruityLang loses nothing. Saving is the
// version you chose to keep, in FruityLang\Songs. The dot beside the song's name says there is
// something you haven't saved.
"use strict";

const SV = { done: null };

function showSaved() { const s = PROJ.song || {}; $("#unsaved").hidden = !s.changed; $("#song").title = `Songs: open, save, rename, start new${s.changed ? ". This one has changes you haven't saved" : ""}`; }

/** Ctrl+S. A song without a name is asked for one; a name another song has is asked about. */
async function saveSong(name = "") {
  await save(); if (!name && !(PROJ.song || {}).path && P.name === "Untitled") return void saveAsk("", "Give your song a name");
  let r; try { r = await api("POST", "/project/save", { name }, { quiet: true }); } catch (e) { return void toast(e.message, true); }
  if (r.exists) return void saveAsk("", `There is already a song called "${r.exists}"`, r.name, true);
  await savedIt(r); toast(`Saved "${r.name}"`);
}
async function savedIt(r) { if (P.name !== r.name) await pullSong().catch(quietly); await loadProject(); spring($("#song .peel"), [{ transform: "scale(1.5) rotate(40deg)" }, { transform: "none" }], { ms: 600 }); }
/** The song's own row in the Songs list. */
function saveRow(name) {
  const row = el("div", "fx-acts"), s = PROJ.song || {}, b = btn(s.path && !s.changed ? "Saved" : "Save", "btn hot", async () => { const v = name.value.trim(); if (v && v !== P.name) edit(() => (P.name = v)); closePop(); await saveSong(P.name === "Untitled" ? "" : P.name); }, "Ctrl+S. Give it another name first to keep both versions");
  row.append(b, btn("Show the folder", "btn", () => { closePop(); api("POST", "/project/show", { path: s.path || PROJ.songs }).catch(quietly); }, "Where your songs are saved")); return row;
}

/** Before something replaces the open song. True: go on. */
async function saveFirst(what) {
  if (RC.phase !== "idle" || LS.on || HUM.on) { toast("Finish the recording first"); return false; }
  await save(); let s; try { s = (await api("GET", "/project", undefined, { quiet: true })).song; } catch { s = { changed: true }; }
  return !s || !s.changed || saveAsk(what);
}
/** The question itself. Gives true to go on (saved, or not wanted), false to stay. */
function saveAsk(what, title = "", was = P.name, taken = false) {
  SV.done?.(false); let free = !taken; const plain = !what;
  return new Promise(done => {
    const back = el("div"), box = el("div", "sv-box"), h = el("h2", "", title || `Save "${P.name}" first?`), p = el("p", "", taken ? "Save over it, or type another name." : plain ? "It is saved in FruityLang\\Songs." : `It has changes you haven't saved. Save them before ${what}?`), name = el("input"), row = el("div", "sv-acts"), from = document.activeElement; back.id = "ask-save"; box.role = "dialog"; box.ariaModal = "true"; box.ariaLabel = h.textContent;
    name.value = was; name.spellcheck = false; name.maxLength = 120; name.ariaLabel = "Song name";
    const end = (yes) => { SV.done = null; removeEventListener("keydown", keys, true); back.classList.add("out"); setTimeout(() => back.remove(), still.matches ? 0 : 180); from?.focus?.(); done(yes); };
    const go = async () => {
      const v = name.value.trim(); if (!v) { name.focus(); return void shakeIt(name); } yes.disabled = true; let r; try { r = await api("POST", "/project/save", { name: v, replace: !free }, { quiet: true }); } catch (e) { yes.disabled = false; p.textContent = e.message; return void shakeIt(box); }
      yes.disabled = false; if (r.exists) { free = false; h.textContent = `There is already a song called "${r.exists}"`; p.textContent = "Save over it, or type another name."; yes.textContent = "Save over it"; name.select(); return void shakeIt(box); }
      if (plain) savedIt(r); toast(`Saved "${r.name}"`); end(true);
    };
    const yes = btn(taken ? "Save over it" : "Save", "btn hot big", go), no = btn("Don't save", "btn big", () => end(true), "It is still kept for you, in the Songs list"), stay = btn("Cancel", "btn big", () => end(false));
    name.oninput = () => { if (!free) { free = true; yes.textContent = "Save"; } };
    const keys = (e) => { e.stopImmediatePropagation(); if (e.key === "Escape") { e.preventDefault(); end(false); } else if (e.key === "Enter" && e.target === name) { e.preventDefault(); go(); } else if (e.key === "Tab") { const all = [name, ...row.children], i = all.indexOf(document.activeElement); e.preventDefault(); all[(i + (e.shiftKey ? all.length - 1 : 1)) % all.length].focus(); } else if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") e.preventDefault(); };
    SV.done = end; letGo(); row.append(yes, ...(plain ? [] : [no]), stay); box.append(h, p, name, row); back.append(box); document.body.append(back); addEventListener("keydown", keys, true); back.onpointerdown = (e) => { if (e.target === back) end(false); };
    spring(box, [{ transform: "translateY(26px) scale(.92)", opacity: 0 }, { transform: "none", opacity: 1 }], { ms: 480 }); name.focus(); name.select();
  });
}
const shakeIt = (x) => x.animate([0, -7, 6, -4, 2, 0].map(d => ({ transform: `translateX(${d}px)` })), { duration: still.matches ? 0 : 320 });
addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && !e.altKey && e.key.toLowerCase() === "s" && P) { e.preventDefault(); e.stopImmediatePropagation(); if (e.repeat || SV.done) return; document.activeElement?.blur?.(); saveSong(); } }, true);
