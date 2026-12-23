// Dream Mix: FruityLang reads both songs, finds where one can leave and the other arrive, and
// plays the mix with the same knobs you have. Take hold of any of them and it is yours again.
"use strict";
const DM = { plan: null, run: false, auto: false, way: "", held: new Set(), said: "", clash: 0, next: 0, picking: false };
const WAYS = { swap: "Bass swap", stems: "Stem by stem", drop: "Into the drop", echo: "Echo out" };
const ease = (x) => { x = djClamp(x, 0, 1); return x * x * (3 - 2 * x); };
const ramp = (u, a, b, from = 0, to = 1) => from + (to - from) * ease((u - a) / Math.max(1e-6, b - a));
const dmPair = () => { const a = DK[DJ.lead || 0].on ? DK[DJ.lead || 0] : DK.find(d => d.on); return a ? [a, DK[1 - a.n]] : [null, null]; };

/** Where the next song should land, how long the two run together, and by which way. */
function dmThink(soon) {
  const [a, b] = dmPair(); if (!a || !b || !a.row || !b.row || b.on && !DM.run) return null; const has = (d) => Object.keys(d.row.parts || {}).length > 1, k = keyGap(heardKey(a), heardKey(b)), t = tempoGap(bpmNow(a), b.row.tempo);
  const way = DM.way || (t > .1 ? "echo" : has(a) && has(b) && k < 3 ? "stems" : k >= 3 ? "drop" : "swap"), ps = b.row.phrases || [], first = ps.findIndex((p, i) => i && ["drop", "chorus"].includes(p.kind)), land = ps[first > 0 ? first : Math.min(1, ps.length - 1)] || { bar: 8 };
  let long = way === "echo" ? 0 : way === "drop" ? 4 : 32; const room = Math.max(0, land.bar); while (long > 4 && long > room) long /= 2; if (way !== "echo" && room < 4) long = 8; const enter = way === "echo" ? (ps[first > 0 ? first : 0] || { bar: 0 }).bar : Math.max(0, land.bar - long);
  const bar = djBar(a), end = Math.floor((a.beats.length - 1 - a.row.down) / 4), as = a.row.phrases || [], spots = [...as.map((p, i) => ({ bar: p.bar, next: p.kind, was: i ? as[i - 1].kind : "" })), { bar: end, next: "end", was: as.length ? as[as.length - 1].kind : "" }]; let best = null;
  for (let len = long; len >= (way === "echo" ? 0 : 4); len = len / 2) { for (const s of spots) { const go = s.bar - len, wait = go - bar; if (wait < .5) continue; const worth = ({ outro: 3, break: 2.2, end: 1.2, verse: 1.1, intro: .3, build: -.6, drop: -.2, chorus: .2 }[s.next] || 0) + (["drop", "chorus"].includes(s.was) ? 1.1 : 0) - wait / (soon ? 6 : 40) - (long - len) / 24; if (!best || worth > best.worth) best = { worth, go, at: s.bar, len }; } if (!len) break; }
  if (!best) { const go = Math.ceil(bar + .3); best = { go, at: Math.min(end, go + Math.max(4, Math.min(8, long))), len: Math.min(8, long || 0) }; }
  return { a: a.n, b: b.n, ids: a.id + b.id, way, len: best.len, go: best.go, enter: way === "echo" ? enter : Math.max(0, land.bar - best.len), k, t };
}
let planT = 0;
function dmPlanSoon() { clearTimeout(planT); planT = setTimeout(() => { if (DM.plan && !DM.run) { const p = dmThink(); if (p) dmArm(p); } if (DM.auto) dmPilot(); }, 400); }
function dmArm(p) {
  DM.plan = p; DM.held.clear(); const a = DK[p.a], b = DK[p.b]; if (p.way !== "echo" && !b.sync) DO.sync(b, true); if (p.way !== "echo" && p.k >= 2 && b.semis === 0) { const want = heardKey(a), c = camOf(b.row); for (const n of [-1, 1]) if (c && want && keyGap(want, { n: ((c.n - 1 + n * 7) % 12 + 12) % 12 + 1, a: c.a }) === 0) { DO.semis(b, n); break; } }
  djSend({ k: "seek", d: b.n, at: posAt(b, b.row.down + p.enter * 4) }); djSend({ k: "setcue", d: b.n, at: posAt(b, b.row.down + p.enter * 4) }); const side = p.a ? 1 : 0; if (Math.abs(djGet("x") - side) > .02 && !b.on) djGlide("x", side, 500); djSet(`${b.n}.fader`, 1, "dream"); dmShow(); dpMarks();
}
/** Dream Mix pressed: get ready; pressed again: now; while it mixes: leave it to me. */
function dmPress() {
  if (DM.run) return dmDrop("It's yours. Everything stays where it is"); const [a, b] = dmPair(); if (!a) { const d = DK.find(x => x.row); if (!d) return toast("Drag two songs onto the decks first"); return DO.play(d, true); }
  if (!b.row) { const r = djShown().find(x => djMatch(x) !== null && !DK.some(d => d.id === x.id)); if (!r) return toast("Add another song to the crate first"); toast(`${r.title} goes well with this`); djLoad(b.n, r.id).then(ok => ok && dmPress()); return; }
  if (!DM.plan) { const p = dmThink(); if (p) dmArm(p); return; } const p = DM.plan; if (p.way === "echo") p.go = Math.ceil(djBar(a) + .2); else { p.go = Math.ceil(djBar(a) + .15); } dmShow();
}
function dmStyle() { const all = Object.keys(WAYS), now = DM.plan ? DM.plan.way : DM.way || "swap"; if (DM.run) return; DM.way = all[(all.indexOf(now) + 1) % all.length]; toast(`Dream Mix: ${WAYS[DM.way].toLowerCase()}`); const p = dmThink(); if (p) dmArm(p); }
function dmDrop(text) { DM.plan = null; DM.run = false; DM.held.clear(); dmShow(); dpMarks(); if (text) toast(text); }
function dmGrabbed(name) { if (!DM.run || DM.held.has(name)) return; DM.held.add(name); for (const e of $$("#dj-stage .dreaming")) if (nameOf(e.part) === name) e.classList.remove("dreaming"); }
function dmTurn(name, v) { if (DM.held.has(name)) return; djSet(name, v, "dream"); const [d, k] = name.includes(".") ? name.split(".") : ["", name]; for (const e of DP.els[k + d] || []) e.classList.add("dreaming"); }
const glides = new Map();
function djGlide(name, to, ms = 700) { glides.set(name, { from: djGet(name), to, t: performance.now(), ms }); }
function dmStem(d, k, v) { if (!d.row.parts || !Object.keys(d.row.parts).length) return; const key = `s${d.n}${k}`; if (DM[key] === v) return; DM[key] = v; djSend({ k: "set", d: d.n, v: { [k]: v } }); const on = v > .5; if ((d.stems[k] !== false) !== on) { d.stems[k] = on; djInfo(d.n); djPads(d.n); } }

function dmTick(dt, ms) {
  for (const [name, g] of glides) { const u = (ms - g.t) / g.ms; djSet(name, g.from + (g.to - g.from) * ease(u), "dream"); if (u >= 1) glides.delete(name); }
  dmClash(ms); const p = DM.plan; if (!p) { if (DM.auto && ms > DM.next) { DM.next = ms + 1500; dmPilot(); } return; } const a = DK[p.a], b = DK[p.b]; if (a.id + b.id !== p.ids) return dmDrop(); const bar = djBar(a);
  if (!DM.run) {
    if (!a.on && !b.on) return dmDrop(); const wait = (p.go - bar) * 4; if (wait < -8 && !b.on) { const q = dmThink(); if (q) dmArm(q); return; } dmSay(wait > 0 ? `${WAYS[p.way]} in ${Math.ceil(wait)} ${Math.ceil(wait) === 1 ? "beat" : "beats"}` : WAYS[p.way], 0);
    if (wait <= .04) { DM.run = true; p.began = ms; if (p.way !== "swap" || DJ.mode !== "smooth") dpMode("smooth"); if (p.way === "echo") { p.rate = beatSecs(a) * 1000; djSend({ k: "fx", d: a.n, v: { kind: "echo", beats: .75, depth: .75, on: true } }); } else { if (p.way === "swap" || p.way === "drop") djSet(`${b.n}.low`, 0, "dream"); if (p.way === "drop") djSet(`${b.n}.filter`, .74, "dream"); if (p.way === "stems") { dmStem(b, "vocals", 0); dmStem(b, "drums", 0); dmStem(b, "bass", 0); } djSend({ k: "play", d: b.n, on: true }); } dpMarks(); }
    return;
  }
  const from = p.a ? 1 : 0, to = 1 - from, X = (v) => from + (to - from) * v;
  if (p.way === "echo") {                  // its last words ring on while the next one starts
    const u = (ms - p.began) / p.rate; dmSay("Echo out", u / 4); if (u >= 1 && !p.cut) { p.cut = true; djSend({ k: "play", d: a.n, on: false }); dmTurn("x", .5); djSend({ k: "play", d: b.n, on: true }); } if (u > 1) dmTurn("x", X(ramp(u, 2, 4, .5, 1))); if (u >= 4) dmDone(a, b); return;
  }
  const u = (djBar(b) - p.enter) / p.len; if (!b.on && ms - p.began > 600) return dmDrop("The mix stopped"); if (!a.on && u < .95 && ms - p.began > 600) { djGlide("x", to, 400); return dmDone(a, b); } const beat = 1 / (p.len * 4);
  if (p.way === "swap") { dmTurn("x", X(u < .5 ? ramp(u, 0, .3, 0, .5) : ramp(u, .62, 1, .5, 1))); dmTurn(`${b.n}.low`, ramp(u, .5 - beat, .5, 0, .5)); dmTurn(`${a.n}.low`, ramp(u, .5 - beat, .5, .5, 0)); dmTurn(`${b.n}.hi`, ramp(u, 0, .3, .3, .5)); dmTurn(`${a.n}.mid`, ramp(u, .6, .95, .5, .22)); dmTurn(`${a.n}.hi`, ramp(u, .7, 1, .5, .3)); dmSay(u < .5 ? "Coming in" : "The bass has moved over", u, [0, .5, 1]); }
  else if (p.way === "stems") { dmTurn("x", X(u < .5 ? ramp(u, 0, .12, 0, .5) : ramp(u, .8, 1, .5, 1))); dmStem(a, "drums", u < .5 ? 1 : 0); dmStem(b, "drums", u < .5 ? 0 : 1); dmStem(a, "bass", u < .5 ? 1 : 0); dmStem(b, "bass", u < .5 ? 0 : 1); dmStem(a, "vocals", u < .38 ? 1 : 0); dmStem(b, "vocals", u < .66 ? 0 : 1); if (u > .74) dmStem(a, "rest", ramp(u, .74, .98, 1, 0)); dmSay(u < .38 ? "Its music comes in" : u < .5 ? "Voices rest" : u < .66 ? "Drums and bass moved over" : "Its voice comes in", u, [0, .38, .5, .66, 1]); }
  else { dmTurn("x", X(ramp(u, 0, .5, 0, .42))); dmTurn(`${b.n}.filter`, ramp(u, 0, 1 - beat, .8, .62)); dmTurn(`${a.n}.filter`, ramp(u, .5, 1 - beat, .5, .78)); if (u >= 1 - beat * .06) { dmTurn("x", to); dmTurn(`${b.n}.low`, .5); dmTurn(`${b.n}.filter`, .5); } dmSay("Building to the drop", u, [0, 1]); }
  if (u >= 1) dmDone(a, b);
}
function dmDone(a, b) {
  const p = DM.plan; if (p && p.way === "echo") setTimeout(() => djSend({ k: "fx", d: a.n, v: { on: false } }), 200); else if (a.on) djSend({ k: "play", d: a.n, on: false }); DM.plan = null; DM.run = false; DV.warp = 1; b.burst = 1;
  for (const k of ["low", "mid", "hi", "filter"]) { if (!DM.held.has(`${a.n}.${k}`)) djGlide(`${a.n}.${k}`, .5, 900); if (!DM.held.has(`${b.n}.${k}`)) djGlide(`${b.n}.${k}`, .5, 900); } if (!DM.held.has("x")) djGlide("x", b.n, 300); DM.held.clear(); setTimeout(() => { for (const d of [a, b]) if (d.row && !DM.run) { for (const s of STEMS) { delete DM[`s${d.n}${s}`]; if (d === a) d.stems[s] = true; } if (d === a) djStems(d); } }, 700);
  $$("#dj-stage .dreaming").forEach(e => e.classList.remove("dreaming")); dmShow(); dpMarks(); DM.next = performance.now() + 2500; if (!DM.auto) toast(`${b.row.title} has the floor`);
}

// ── what it says ─────────────────────────────────────────────────────────
const dmWord = () => (DM.run ? "Take over" : DM.plan ? "Go now" : "Dream Mix");
function dmShow() {
  const b = $("#dj-plan"); if (!b) return; const p = DM.plan, was = b.hidden; b.hidden = !p; if (!p) { DM.said = ""; return; }
  if (was || !b.firstChild) { b.replaceChildren(el("b"), el("div", "dj-line"), btn("Another way", "text", dmStyle), btn("Stop", "text", () => dmDrop("Dream Mix is off"))); $(".dj-line", b).append(el("i")); spring(b, [{ opacity: 0, transform: "translate(-50%, 0) scale(.7, .5)" }, { opacity: 1, transform: "translate(-50%, 0)" }], { ms: 640 }); }
  DM.said = "";
}
function dmSay(text, u, marks) { const b = $("#dj-plan"); if (!b || b.hidden || !b.firstChild) return; const line = $(".dj-line", b); if (DM.said !== text) { DM.said = text; $("b", b).textContent = text; } line.style.setProperty("--u", djClamp(u, 0, 1)); const key = (marks || []).join(); if (line.dataset.k !== key) { line.dataset.k = key; $$("u", line).forEach(x => x.remove()); for (const m of marks || []) { const e = el("u"); e.style.left = m * 100 + "%"; line.append(e); } } }
/** Two people singing at once: say so, and offer to keep one of them quiet. */
function dmClash(ms) {
  if (ms - DM.clash < 400) return; DM.clash = ms; const [a, b] = DK, x = djGet("x"), both = a.on && b.on && x > .15 && x < .85 && a.stems.vocals !== false && b.stems.vocals !== false && singing(a, a.est, 4) > .15 && singing(b, b.est, 4) > .15; let w = $("#dj-clash"); if (!both) { if (w) w.remove(); return; } if (w) return;
  const quiet = DK[1 - (DJ.lead || 0)]; w = el("div"); w.id = "dj-clash"; w.append(el("span", "", "Two voices at once"), btn(`Rest deck ${quiet.n + 1}'s voice`, "text", () => { DO.stem(quiet, "vocals"); w.remove(); })); $("#dj-lanes").append(w); popIn(w);
}

// ── by itself ────────────────────────────────────────────────────────────
function dmAuto() { DM.auto = !DM.auto; dpMarks(); if (DM.auto) { toast("Autopilot: grab any knob whenever you like"); DM.next = 0; dmPilot(); } else { if (DM.plan && !DM.run) dmDrop(); toast("Autopilot is off"); } }
async function dmPilot() {
  if (!DM.auto || DM.picking || DM.run) return; DM.picking = true; try {
    const ready = () => djShown().filter(r => r.state === "ready" && !DK.some(d => d.id === r.id)), best = () => ready().map(r => [djMatch(r) ?? .5, r]).sort((x, y) => y[0] - x[0])[0]; if (!DK.some(d => d.on)) { let d = DK.find(x => x.row); if (!d) { const r = ready().sort((x, y) => (x.energy || 5) - (y.energy || 5))[0]; if (!r) { DM.auto = false; dpMarks(); return toast("Add some music first"); } await djLoad(0, r.id); d = DK[0]; } djSet("x", d.n, "dream"); djSet(`${d.n}.fader`, 1, "dream"); await djSound(); djSend({ k: "play", d: d.n, on: true }); return; }
    const [a, b] = dmPair(); if (!a) return; if (!b.row || DJ.played.has(b.id) && !b.on) { const r = best(); if (!r) { if (!DM.dry) { DM.dry = true; toast("The crate has nothing new. FruityLang can dream up the next track"); } return; } DM.dry = false; await djLoad(b.n, r[1].id, { quiet: true }); return; }
    if (!DM.plan && !b.on) { const p = dmThink(); if (p) dmArm(p); }
  } finally { DM.picking = false; }
}
function dmEnded(d) { const o = DK[1 - d.n]; if (o.row && !o.on) { djSet("x", o.n, "dream"); djSend({ k: "play", d: o.n, on: true }); } }

// ── keys ─────────────────────────────────────────────────────────────────
const DKEY = { a: [0, "cue"], s: [0, "play"], d: [0, "sync"], j: [1, "cue"], k: [1, "play"], l: [1, "sync"], z: [0, "pad", 0], x: [0, "pad", 1], c: [0, "pad", 2], v: [0, "pad", 3], n: [1, "pad", 0], m: [1, "pad", 1], ",": [1, "pad", 2], ".": [1, "pad", 3], "[": [0, "load"], "]": [1, "load"] };
function djKeys(e) {
  if (view !== "dj" || e.ctrlKey || e.metaKey || e.altKey || !DJ.built) return; const t = e.target; if (t && (/INPUT|TEXTAREA|SELECT/.test(t.tagName) || t.isContentEditable)) { if (e.key === "Escape" && t.id === "dj-find") t.blur(); return; } const down = e.type === "keydown", key = e.key.length === 1 ? e.key.toLowerCase() : e.key, eat = () => { e.preventDefault(); e.stopImmediatePropagation(); };
  if (key === "Shift") { DO.shift(null, down); return; } const m = DKEY[key]; if (m) { eat(); if (e.repeat) return; const d = DK[m[0]]; m[1] === "pad" ? DO.pad(d, m[2], down) : dpDo({ do: m[1], deck: d.n }, down); for (const el_ of DP.els[m[1] + d.n] || []) if (m[1] !== "pad" || el_.part.arg === m[2]) el_.firstChild.classList.toggle("down", down); return; }
  if (key === " ") { eat(); if (down && !e.repeat) { const d = DK[DJ.lead || 0].row ? DK[DJ.lead || 0] : DK.find(x => x.row); d ? DO.play(d, true) : toast("Drag a song onto a deck first"); } return; } if (!down) return;
  if (key === "Enter" && !(t && t.closest && t.closest("button"))) { eat(); if (!e.repeat) dmPress(); } else if (key === "Backspace") { eat(); if (!e.repeat) DO.again(null, true); } else if (key === "ArrowLeft" || key === "ArrowRight") { eat(); djSet("x", djGet("x") + (key === "ArrowLeft" ? -.05 : .05)); } else if (key === "ArrowUp" || key === "ArrowDown") { eat(); DO.browse(null, key === "ArrowUp" ? -1 : 1); }
}
addEventListener("keydown", djKeys, true); addEventListener("keyup", djKeys, true);
