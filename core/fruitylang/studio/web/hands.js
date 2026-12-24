"use strict";
// Nothing somebody is doing on the page gets lost when the song changes elsewhere, and undo says
// what it took back.

/** Is a button of the mouse, a finger or a pen down on the page? */
let HELD = false;
addEventListener("pointerdown", () => (HELD = true), true);
for (const w of ["pointerup", "pointercancel", "blur", "dragend"]) addEventListener(w, () => setTimeout(() => (HELD = false), 0));
const handsOff = async () => { for (let t = 0; HELD && t < 1500; t++) await new Promise(r => setTimeout(r, 40)); };

/** A name being typed on the playlist or the mixer, to go on with after everything is drawn anew. */
function typing_() {
  const a = document.activeElement; if (!a || a.tagName !== "INPUT" || a.type !== "text") return null;
  const box = a.closest("#lanes, #strips"); if (!box) return null; const n = $$("input", box).indexOf(a), v = a.value, at = [a.selectionStart, a.selectionEnd], keep = a.onchange; a.onchange = null;
  return () => { const i = $$("input", box)[n]; if (!i) { keep?.call(a); return; } const was = i.value; i.focus(); i.value = v; i.setSelectionRange(...at); i.addEventListener("blur", () => { if (i.isConnected && i.value !== was) i.onchange?.(); }, { once: true }); };
}

/** What makes `b` different from `a`, in a few words. */
function whatChanged(a, b) {
  const n = (k, one, many = one + "s") => `${k} ${k === 1 ? one : many}`, same = (x, y) => JSON.stringify(x) === JSON.stringify(y), ids = (l) => new Map(l.map(x => [x.id, x]));
  const out = [], both = (x, y, one) => {
    const A = ids(x), B = ids(y), came = y.filter(i => !A.has(i.id)).length, went = x.filter(i => !B.has(i.id)).length; if (came) out.push(`${n(came, one)} added`); if (went) out.push(`${n(went, one)} removed`);
    return y.filter(i => A.has(i.id) && !same(A.get(i.id), i)).map(i => [A.get(i.id), i]);
  };
  const clips = both(a.clips, b.clips, "clip"), how = (f) => clips.filter(([x, y]) => f(x, y)).length, size = how((x, y) => x.bars !== y.bars || x.offset !== y.offset), moved = how((x, y) => x.bars === y.bars && (x.start !== y.start || x.lane !== y.lane)), quiet = clips.filter(([x, y]) => x.mute !== y.mute);
  if (a.lanes.length !== b.lanes.length) out.unshift(b.lanes.length > a.lanes.length ? "track added" : "track removed"); else if (!same(a.lanes, b.lanes)) { const i = a.lanes.findIndex((l, i) => !same(l, b.lanes[i])), x = a.lanes[i], y = b.lanes[i]; out.unshift(x.name !== y.name ? (same(a.lanes.map(l => l.name).sort(), b.lanes.map(l => l.name).sort()) ? "tracks moved" : "track renamed") : x.mute !== y.mute ? `${y.name} ${y.mute ? "muted" : "unmuted"}` : x.solo !== y.solo ? `${y.name} ${y.solo ? "soloed" : "no longer soloed"}` : "track colour"); }
  if (size) out.push(`${n(size, "clip")} resized`); if (moved) out.push(`${n(moved, "clip")} moved`); if (quiet.length) out.push(`${n(quiet.length, "clip")} ${quiet[0][1].mute ? "muted" : "unmuted"}`);
  const pats = both(a.patterns, b.patterns, "pattern"); if (pats.length === 1) { const [x, y] = pats[0]; out.push(x.name !== y.name ? "pattern renamed" : x.bars !== y.bars ? `${y.name} is ${n(y.bars, "bar")}` : x.color !== y.color ? "pattern colour" : `notes in ${y.name}`); } else if (pats.length) out.push(`notes in ${pats.length} patterns`);
  if (both(a.automation, b.automation, "automation").length) out.push("automation");
  if (b.rack.length > a.rack.length) out.push(`${b.rack.at(-1).name} added`); else if (b.rack.length < a.rack.length) out.push(`${(a.rack.find((r, i) => !b.rack[i] || b.rack[i].name !== r.name) || a.rack.at(-1)).name} removed`);
  else { const i = a.rack.findIndex((r, i) => !same(r, b.rack[i])); if (i >= 0) { const x = a.rack[i], y = b.rack[i], some = a.rack.filter((r, k) => !same(r, b.rack[k])).length; out.push(some > 1 && x.solo === y.solo && x.name !== y.name ? "channels moved" : x.name !== y.name ? "channel renamed" : x.solo !== y.solo || some > 1 && x.mute !== y.mute ? "solo in the rack" : x.mute !== y.mute ? `${y.name} ${y.mute ? "muted" : "unmuted"}` : x.volume !== y.volume ? `${y.name}'s volume` : x.insert !== y.insert ? `${y.name}'s mixer track` : x.sound !== y.sound ? `${y.name}'s sound` : y.name); } }
  if (!same(a.mixer, b.mixer)) { const k = Object.keys({ ...a.mixer, ...b.mixer }).find(k => !same(a.mixer[k], b.mixer[k])), x = a.mixer[k] || {}, y = b.mixer[k] || {}, name = +k ? y.name || x.name || `mixer track ${k}` : "the master"; out.push(!same(x.effects || {}, y.effects || {}) ? `effects on ${name}` : x.volume !== y.volume ? `volume of ${name}` : x.pan !== y.pan ? `pan of ${name}` : name); }
  if (a.tempo !== b.tempo) out.push(`tempo ${b.tempo}`); if (a.key !== b.key) out.push(`key ${b.key || "none"}`); if (a.swing !== b.swing) out.push("swing"); if (a.name !== b.name) out.push("song name"); if (a.loop !== b.loop || !same(a.span, b.span)) out.push("loop"); if (!same(a.links, b.links)) out.push("controller links"); if (a.arrangement !== b.arrangement) out.push("arrangement");
  const rack = out.find(x => x === "channels moved" || (b.rack.length !== a.rack.length && / (added|removed)$/.test(x) && !/^\d/.test(x) && !x.startsWith("track "))); if (rack) out.splice(0, out.length, rack);  // the notes went along with it
  const s = out.slice(0, 2).join(", ") + (out.length > 2 ? " and more" : ""); return s ? s[0].toUpperCase() + s.slice(1) : "";
}
