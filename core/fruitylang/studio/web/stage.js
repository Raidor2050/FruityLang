// The Create tab's manners. The line you speak or type into begins in the middle of the screen,
// beside a slow scroll of things you could say. The first command sends the scroll away and the line
// down; when the music plays and you leave the mouse alone, all of it folds into a small pill at the
// bottom and the tunnel has the screen. It opens when you come near, type, or something needs you.
"use strict";

const ST = { at: "", idleT: 0, first: false, guide: null, said: [], back: -1, list: [], restore: "" };
const ST_REST = 5200;
try { ST.said = JSON.parse(localStorage.crSaid || "[]"); } catch { ST.said = []; }

/** Three things to say next, that suit what the loop has. */
function crIdeas() {
  const m = P ? crModel() : null, parts = m ? m.parts : [], kinds = new Set(parts.map(pt => crKindOf(pt.ch))), say = (t) => [`“${t}”`, () => crTyped(t)], drums = parts.some(pt => pt.drum && !pt.voice), low = ["bass", "sub", "808", "log"].some(k => kinds.has(k)), chords = ["chords", "pad", "keys", "guitar"].some(k => kinds.has(k)), tune = ["lead", "bell", "pluck", "flute", "mallet"].some(k => kinds.has(k));
  if (!parts.length) return [say("Make me a whole trap beat"), say("Give me some drums"), say("Let me play the current VST")];
  const out = []; if (!drums) out.push(say("Add drums")); if (!chords) out.push(say("Sad chords")); if (!low) out.push(say("Give me a bassline")); if (!tune) out.push(say("A bell melody")); if (!VT.list.length) out.push(say("Let me record")); if (parts.length > 2) out.push(say("Now the drop"), say("Send this loop")); return out.slice(0, 3);
}

function stBuild() {
  const box = $("#create"), t = $("#cr-text"); $("#cr-ask").onclick = () => stWishes(!box.classList.contains("wishing"));
  t.onkeydown = (e) => {
    e.stopPropagation(); stWake(); const tail = stEnds(t.value);
    if (e.key === "Escape") { if (t.value) { t.value = ""; stGhost(); } else t.blur(); } else if ((e.key === "Tab" || e.key === "ArrowRight" && t.selectionStart === t.value.length) && tail) { e.preventDefault(); t.value += tail; stGhost(); }
    else if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); if (ST.back < 0) ST.restore = t.value; ST.back = Math.max(-1, Math.min(ST.said.length - 1, ST.back + (e.key === "ArrowUp" ? 1 : -1))); t.value = ST.back < 0 ? ST.restore : ST.said[ST.back]; stGhost(); }
  };
  t.oninput = () => { ST.back = -1; stGhost(); stWake(); }; t.onfocus = t.onblur = () => stWake();
  box.addEventListener("pointermove", (e) => { const r = box.getBoundingClientRect(); if (ST.at === "pill" ? (e.clientY > r.bottom - 150 || e.target.closest("#cr-takes, .h3d")) : Math.hypot(e.movementX, e.movementY) > 1) stWake(); });
  $("#cr-line").addEventListener("pointerdown", (e) => { if (ST.at === "pill" && !e.target.closest("button")) { stWake(); setTimeout(() => t.focus(), 60); } });
  api("GET", "/create/guide", undefined, { quiet: true }).then(g => { ST.guide = g; ST.list = g.flatMap(x => x.say); stFill(); }).catch(quietly);
}
function stEnter() { const m = crModel(); ST.first = !!(m && m.parts.length); stWishes(!ST.first); ST.at = ""; stGo(ST.first ? "open" : "center"); stWake(); }
/** The first thing you ask for: the suggestions have done their work. */
function stFirst() { if (!ST.first) { ST.first = true; stGo("open"); } stWishes(false); stWake(); }
function stGo(to) { if (ST.at === to) return; ST.at = to; const box = $("#create"); if (box) box.dataset.stage = to; }
const stBusy = () => CR.phase !== "idle" && CR.phase !== "placing" || $("#create").classList.contains("wishing") || $("#cr-text").value || document.activeElement === $("#cr-text") || !$("#menu").hidden || $("#create").matches(":has(#cr-deck > :not(#cr-say):hover, .vo-card:hover, .rot.held)");
function stWake() {
  clearTimeout(ST.idleT); if (!CR.on) return; if (ST.first) stGo("open");
  ST.idleT = setTimeout(function rest() { if (!CR.on) return; if (!ST.first || stBusy() || $("#cr-say").classList.contains("bad")) { ST.idleT = setTimeout(rest, 1500); return; } stGo("pill"); }, ST_REST);
}
/** Words as they are heard: on the pill too, without opening it. */
function stHeard(text) { const t = $("#cr-text"); if (t) t.placeholder = text || "Say or type what to make"; clearTimeout(ST.heardT); ST.heardT = setTimeout(() => { if (t) t.placeholder = "Say or type what to make"; }, 2600); }

// ── what you could say ───────────────────────────────────────────────────
function stFill() {
  const box = $("#cr-wish > div"); if (!box || !ST.guide) return; const one = (copy) => { const n = el("div"); if (copy) n.ariaHidden = "true"; for (const g of ST.guide) { n.append(el("small", "", g.name)); for (const s of g.say) { const b = btn(s, "", () => { if (/…$/.test(s)) crTyped(s.replace("…", "")); else crTyped(s); }); if (copy) b.tabIndex = -1; n.append(b); } } return n; };
  box.replaceChildren(one(), ...(still.matches ? [] : [one(true)]));
}
function stWishes(on) { const box = $("#create"); if (!box) return; box.classList.toggle("wishing", !!on); $("#cr-ask").ariaExpanded = !!on; $("#cr-wish").inert = !on; if (on) stWake(); }

// ── the line: what it could become, and what you said before ─────────────
/** The rest of the phrase that begins like this, "" when none does. */
function stEnds(v) { if (v.trim().length < 2) return ""; const low = v.toLowerCase(), hit = [...ST.said, ...ST.list].find(s => s.length > v.length && s.toLowerCase().startsWith(low)); return hit ? hit.slice(v.length).replace("…", "") : ""; }
function stGhost() { const g = $("#cr-ghost"), v = $("#cr-text").value, tail = stEnds(v); g.replaceChildren(el("i", "", tail ? v : ""), document.createTextNode(tail)); }
function stKeep(v) { ST.said = [v, ...ST.said.filter(s => s !== v)].slice(0, 40); ST.back = -1; localStorage.crSaid = JSON.stringify(ST.said); }
