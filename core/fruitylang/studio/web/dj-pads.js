// The controller on the table: drawn from a layout, the same one that says what its messages mean.
// The DDJ-200 is the one it starts with. Numbers are from the makers' published MIDI lists.
"use strict";
const DP = { els: {}, map: new Map(), hi: {}, lit: new Map(), moons: [], edit: null, names: [], decks: [], turns: [{ by: 0, t: 0 }, { by: 0, t: 0 }], pick: null, relax: [0, 0] };
const WIDE = 1000, TALL = 392;
const hx = (s, n) => s << 8 | n;

// ── the layouts that come with it ────────────────────────────────────────
function deckSide(d, x, more = {}) {
  const N = 0x90 + d, B = 0xB0 + d, P = 0x97 + d * 2; return [
    { do: "jog", as: "jog", deck: d, x: x + 56, y: 6, w: 252, h: 252, touch: [hx(N, 0x36)], turn: [hx(B, 0x22), hx(B, 0x23)], side: [hx(B, 0x21)], far: [hx(B, 0x29)] },
    { do: "sync", as: "button", deck: d, x: x + 324, y: 10, w: 56, h: 30, label: "Sync", m: hx(N, 0x58), light: 1, ...more.sync }, { do: "tempo", as: "tempo", deck: d, x: x + 332, y: 54, w: 40, h: 204, m: hx(B, 0x00) },
    { do: "shift", as: "button", deck: d, x: x + 2, y: 232, w: 56, h: 26, label: "Shift", m: hx(N, 0x3F) }, { do: "cue", as: "round", deck: d, x: x + 2, y: 270, w: 56, h: 56, label: "Cue", m: hx(N, 0x0C), light: 1, s: hx(N, 0x48), sdo: "start" }, { do: "play", as: "round", deck: d, x: x + 2, y: 332, w: 56, h: 56, label: "Play", m: hx(N, 0x0B), light: 1, s: hx(N, 0x47), sdo: "start" },
    { do: "modes", as: "modes", deck: d, x: x + 70, y: 266, w: 308, h: 22 }, ...Array.from({ length: 8 }, (_, i) => ({ do: "pad", arg: i, as: "pad", deck: d, x: x + 70 + (i % 4) * 78, y: 294 + (i > 3 ? 49 : 0), w: 74, h: 45, m: hx(P, i), s: hx(P + 1, i), light: 1 })),
  ];
}
const strip200 = (d, x) => { const B = 0xB0 + d, N = 0x90 + d; return [["hi", "High", 0x07], ["mid", "Mid", 0x0B], ["low", "Low", 0x0F]].map(([k, t, n], i) => ({ do: k, as: "knob", deck: d, x, y: 8 + i * 56, w: 42, h: 42, label: t, m: hx(B, n) })).concat({ do: "filter", as: "knob", deck: d, x, y: 176, w: 42, h: 42, label: "Filter", m: hx(0xB6, 0x17 + d), hot: 1 }, { do: "phones", as: "button", deck: d, x: x + 1, y: 234, w: 40, h: 22, label: "Ear", m: hx(N, 0x54), light: 1 }, { do: "fader", as: "fader", deck: d, x: x + 5, y: 262, w: 32, h: 84, m: hx(B, 0x13) }); };
const LAYOUTS = [
  { id: "ddj-200", name: "Pioneer DJ DDJ-200", match: "ddj-?200", hello: [[0x9F, 0, 0x7F], [0x9F, 1, 0x7F]], ticks: 128, parts: [...deckSide(0, 0), ...deckSide(1, 616), ...strip200(0, 416), ...strip200(1, 542),
    { do: "dream", as: "dream", x: 468, y: 92, w: 64, h: 64, label: "Dream Mix", m: hx(0x96, 0x59), s: hx(0x96, 0x5A), sdo: "dreamStyle", light: 1 }, { do: "masterCue", as: "button", x: 478, y: 234, w: 44, h: 22, label: "Master", m: hx(0x96, 0x63), light: 1 }, { do: "x", as: "cross", x: 412, y: 354, w: 176, h: 34, m: hx(0xB6, 0x1F) }] },
  { id: "ddj-400", name: "Pioneer DJ DDJ-400", match: "ddj-?400", hello: [[0x9F, 0, 0x7F], [0x9F, 1, 0x7F]], ticks: 720, parts: [...[0, 1].flatMap(d => { const x = d * 616, N = 0x90 + d; return [...deckSide(d, x, { sync: { h: 26 } }), { do: "loopIn", as: "button", deck: d, x: x + 2, y: 8, w: 48, h: 24, label: "In", m: hx(N, 0x10), light: 1 }, { do: "loopOut", as: "button", deck: d, x: x + 2, y: 38, w: 48, h: 24, label: "Out", m: hx(N, 0x11), light: 1 }, { do: "reloop", as: "button", deck: d, x: x + 2, y: 68, w: 48, h: 24, label: "Again", m: hx(N, 0x4D), s: hx(N, 0x50), light: 1 }, { do: "loopHalf", as: "button", deck: d, x: x + 2, y: 98, w: 22, h: 24, label: "−", m: hx(N, 0x51) }, { do: "loopTwice", as: "button", deck: d, x: x + 28, y: 98, w: 22, h: 24, label: "+", m: hx(N, 0x53) }, { do: "trim", as: "knob", deck: d, x: d ? 586 : 384, y: 8, w: 32, h: 32, label: "Trim", m: hx(0xB0 + d, 0x04) }]; }), ...strip200(0, 422), ...strip200(1, 536),
    ...[[0x60, "loop"], [0x20, "jump"], [0x30, "shots"], [0x10, "fx"], [0x50, "fx"], [0x40, "stems"]].flatMap(([base, mode]) => [0, 1].flatMap(d => Array.from({ length: 8 }, (_, i) => ({ do: "padIn", arg: [mode, i], as: "none", deck: d, m: hx(0x97 + d * 2, base + i) })))),
    { do: "browse", as: "none", m: hx(0xB6, 0x40), rel: 1 }, { do: "loadFree", as: "none", m: hx(0x96, 0x41) }, { do: "load", as: "button", deck: 0, x: 470, y: 8, w: 28, h: 24, label: "1", m: hx(0x96, 0x46) }, { do: "load", as: "button", deck: 1, x: 502, y: 8, w: 28, h: 24, label: "2", m: hx(0x96, 0x47) }, { do: "master", as: "knob", x: 482, y: 40, w: 36, h: 36, label: "Master", m: hx(0xB6, 0x08) },
    { do: "dream", as: "dream", x: 468, y: 96, w: 64, h: 64, label: "Dream Mix" }, { do: "phonesMix", as: "knob", x: 470, y: 186, w: 28, h: 28, label: "Mix", m: hx(0xB6, 0x0C) }, { do: "phonesLevel", as: "knob", x: 504, y: 186, w: 28, h: 28, label: "Level", m: hx(0xB6, 0x0D) }, { do: "masterCue", as: "button", x: 478, y: 234, w: 44, h: 22, label: "Master", m: hx(0x96, 0x63), light: 1 },
    { do: "fxAll", as: "none", m: hx(0x94, 0x47), light: 1 }, { do: "fxLevel", as: "knob", x: 484, y: 270, w: 32, h: 32, label: "Effect", m: hx(0xB4, 0x02) }, { do: "fxNext", as: "none", m: hx(0x94, 0x63) }, { do: "fxLess", as: "none", m: hx(0x94, 0x4A) }, { do: "fxMore", as: "none", m: hx(0x94, 0x4B) }, { do: "x", as: "cross", x: 412, y: 354, w: 176, h: 34, m: hx(0xB6, 0x1F) }] },
  { id: "ddj-flx2", name: "AlphaTheta DDJ-FLX2", match: "ddj-?flx2", hello: [[0x9F, 0, 0x7F], [0x9F, 1, 0x7F]], ticks: 128, parts: [...deckSide(0, 0), ...deckSide(1, 616), ...strip200(0, 416), ...strip200(1, 542),
    ...[[0x60, "loop"], [0x10, "fx"], [0x30, "shots"]].flatMap(([base, mode]) => [0, 1].flatMap(d => Array.from({ length: 8 }, (_, i) => ({ do: "padIn", arg: [mode, i], as: "none", deck: d, m: hx(0x97 + d * 2, base + i) })))),
    { do: "master", as: "knob", x: 482, y: 8, w: 36, h: 36, label: "Master", m: hx(0xB6, 0x08) }, { do: "dream", as: "dream", x: 468, y: 88, w: 64, h: 64, label: "Dream Mix", m: hx(0x96, 0x01), light: 1 }, { do: "phonesLevel", as: "knob", x: 484, y: 182, w: 32, h: 32, label: "Phones", m: hx(0xB6, 0x0D) }, { do: "masterCue", as: "button", x: 478, y: 234, w: 44, h: 22, label: "Master", m: hx(0x96, 0x63), light: 1 }, { do: "x", as: "cross", x: 412, y: 354, w: 176, h: 34, m: hx(0xB6, 0x1F) }] },
];
Object.assign(DO, {
  dreamStyle(d, down) { if (down) dmStyle(); }, fxAll(d, down) { if (down) { const x = DK[DJ.lead || 0]; DO.fx(x, true); } }, fxNext(d, down) { if (down) DK.forEach(x => DO.fxPick(x, 1)); }, fxLess(d, down) { if (down) DK.forEach(x => DO.fxBeats(x, -1)); }, fxMore(d, down) { if (down) DK.forEach(x => DO.fxBeats(x, 1)); },
  padIn(d, down, [mode, i]) { if (down && d.pads !== mode) DO.mode(d, mode); DO.pad(d, i, down); }, auto(d, down) { if (down) dmAuto(); }, quant(d, down) { if (down) dpQuant(); },
});
/** Everything a control can be, for the layout maker: [what, its name, needs a deck, turns or is pressed]. */
const CAN = [["play", "Play", 1], ["cue", "Cue", 1], ["sync", "Beat sync", 1], ["lead", "Sync master", 1], ["shift", "Shift", 1], ["pad", "Pad", 1], ["phones", "Headphones", 1], ["loopIn", "Loop in", 1], ["loopOut", "Loop out", 1], ["reloop", "Loop again", 1], ["loopHalf", "Loop half as long", 1], ["loopTwice", "Loop twice as long", 1], ["slip", "Slip", 1], ["lock", "Key lock", 1], ["fit", "Fit the key", 1], ["keySync", "Key Sync", 1], ["fx", "Effect on", 1], ["fxNext", "Next effect", 0], ["dream", "Dream Mix", 0], ["again", "Back 16 bars", 0], ["load", "Load", 1], ["loadFree", "Load on the free deck", 0], ["masterCue", "Master in the headphones", 0], ["tape", "Record", 0], ["auto", "Autopilot", 0], ["shotAt", "Shot", 0],
  ["jog", "Jog wheel", 1, 2], ["tempo", "Tempo", 1, 1], ["fader", "Volume", 1, 1], ["hi", "High", 1, 1], ["mid", "Mid", 1, 1], ["low", "Low", 1, 1], ["filter", "Filter", 1, 1], ["trim", "Trim", 1, 1], ["x", "Crossfader", 0, 1], ["master", "Master volume", 0, 1], ["phonesMix", "Headphones mix", 0, 1], ["phonesLevel", "Headphones volume", 0, 1], ["fxLevel", "Effect amount", 0, 1], ["browse", "Browse", 0, 1]];
const canOf = (k) => CAN.find(c => c[0] === k);
const dpAll = () => [...LAYOUTS, ...((DJ.layouts && DJ.layouts.own) || [])];
const dpNow = () => DP.edit || dpAll().find(l => l.id === (DJ.layouts || {}).chosen) || LAYOUTS[0];

// ── the table ────────────────────────────────────────────────────────────
function dpBuild() {
  const top = $("#dj-top"); top.innerHTML = `<button id="dj-which" title="Your controller"><i></i><span></span></button><span class="grow"></span><div class="seg" id="dj-xmode" title="What the crossfader does">${[["smooth", "Blend"], ["bass", "Bass swap"], ["stems", "Stems"], ["cut", "Cut"]].map(([k, t]) => `<button data-m="${k}">${t}</button>`).join("")}</div><button class="dj-chip" id="dj-quant" title="Everything lands on the beat">Quantize</button><button class="dj-chip" id="dj-auto" title="FruityLang picks the next songs and mixes them. Grab any knob whenever you like">Autopilot</button><button class="dj-chip" id="dj-both" title="Off: the playlist waits while a deck plays, and the decks wait while the playlist does. On: both sound at once">With playlist</button><button class="dj-chip" id="dj-ears" title="Speakers and headphones">Sound</button>`;
  $("#dj-xmode").onclick = (e) => { const b = e.target.closest("button"); if (b) dpMode(b.dataset.m); }; $("#dj-quant").onclick = () => dpQuant(); $("#dj-auto").onclick = () => dmAuto(); $("#dj-which").onclick = (e) => dpMenu(e.currentTarget); $("#dj-both").onclick = djTogether; djBothMark(); $("#dj-ears").onclick = (e) => dpSoundMenu(e.currentTarget); dpMode(localStorage.djMode || "smooth"); dpLay();
}
function dpReady() { DJ.ticks = +localStorage.djTicks || 0; DJ.range = (+localStorage.djRange || 8) / 100; dpLay(); dpHello(); dpWeb().catch(quietly); }
function dpMode(m) { DJ.mode = localStorage.djMode = m; djSend({ k: "mode", v: m }); $$("#dj-xmode button").forEach(b => b.classList.toggle("on", b.dataset.m === m)); const x = $("#dj-stage .dj-cross"); if (x) x.dataset.mode = m; }
function dpQuant() { DJ.quant = !DJ.quant; for (const d of DK) djSend({ k: "set", d: d.n, v: { quant: DJ.quant } }); dpMarks(); }
function dpFit() { const s = $("#dj-stage"), b = $("#dj-table"); if (!s || !b.clientWidth) return; const k = Math.min(b.clientWidth / WIDE, (b.clientHeight - 38) / TALL); s.style.setProperty("--u", k); DP.k = k; }
function dpLay() {
  const box = $("#dj-stage"); if (!box) return; const L = dpNow(); DP.els = {}; DP.moons = [null, null]; DJ.watch = {}; DP.map.clear(); box.replaceChildren(); box.classList.toggle("editing", !!DP.edit); $("#dj-which span").textContent = L.name;
  for (const p of L.parts) { dpKnow(p); if (p.as === "none") continue; const e = dpPart(p); box.append(e); (DP.els[p.do + (p.deck ?? "")] = DP.els[p.do + (p.deck ?? "")] || []).push(e); }
  dpFit(); dpMode(DJ.mode); djPads(0); djPads(1); dpMarks(); $("#dj-which").classList.toggle("here", dpHere(L)); if (DP.edit) dpEditor();
}
const dpHere = (L) => DP.names.some((n, i) => (L.match ? new RegExp(L.match, "i").test(n) : L.port && L.port === n));
function dpKnow(p) {
  const put = (code, what) => { if (code) DP.map.set(code, what); }; if (p.do === "shift" && p.deck === undefined) p.deck = p.x > 500 ? 1 : 0; if (p.do === "jog") { for (const c of p.touch || []) put(c, { p, how: "touch" }); for (const c of p.turn || []) put(c, { p, how: "turn" }); for (const c of p.side || []) put(c, { p, how: "side" }); for (const c of p.far || []) put(c, { p, how: "far" }); return; }
  put(p.m, { p, how: "main" }); put(p.s, { p, how: "shift" });
  // with Shift held, these controllers send another number for Sync: match the keys
  if (p.do === "sync" && !p.s && p.m && (p.m & 255) === 0x58 && !DP.map.has(p.m + 8)) put(p.m + 8, { p, how: "shift", as: "keySync" });
  if (p.m && (p.m >> 12) === 0xB && !p.rel && (p.m & 255) < 32) put(p.m + 32, { p, how: "fine" });
}
const dpPlace = (e, p) => { e.style.setProperty("--x", p.x); e.style.setProperty("--y", p.y); e.style.setProperty("--w", p.w); e.style.setProperty("--h", p.h); };
const nameOf = (p) => (canOf(p.do) && canOf(p.do)[3] === 1 && p.deck !== undefined ? `${p.deck}.${p.do}` : p.do);
function dpPart(p) {
  const e = el("div", `dj-part dj-${p.as}` + (p.hot ? " hot" : "")); dpPlace(e, p); e.piece = p; e.dataset.do = p.do; if (p.deck !== undefined) { e.dataset.deck = p.deck; e.style.setProperty("--c", DCOL[p.deck]); } const d = DK[p.deck ?? 0], what = (canOf(p.do) || [])[1] || p.label;
  if (p.as === "jog") { const cv = el("canvas"); e.append(cv); DP.moons[p.deck] = cv; dpJogHand(cv, p); cv.setAttribute("aria-label", `Deck ${p.deck + 1}: the moon is full when the phrase ends. Turn it to scratch`); }
  else if (p.as === "knob") { e.innerHTML = `<div class="ring"></div><div class="cap"><i></i></div><small>${p.label || what}</small>`; dpTurner(e, nameOf(p), 160); djWatch(nameOf(p), (v) => e.style.setProperty("--v", v)); e.title = what; }
  else if (p.as === "fader" || p.as === "tempo") { e.innerHTML = `<div class="slot"></div>${p.as === "fader" ? '<div class="vu"></div>' : '<div class="zero"></div>'}<div class="cap"></div>`; const up = p.as === "fader"; dpSlider(e, nameOf(p), false, up); djWatch(nameOf(p), (v) => e.style.setProperty("--v", up ? 1 - v : v)); e.title = what; }
  else if (p.as === "cross") { e.innerHTML = '<div class="slot"></div><div class="cap"></div>'; dpSlider(e, "x", true, false); djWatch("x", (v) => e.style.setProperty("--v", v)); e.title = "Crossfader. Double-click for the middle"; }
  else if (p.as === "modes") { for (const [k, t] of Object.entries(PADS)) { const b = btn({ cue: "Cues", loop: "Loops", jump: "Jumps", stems: "Stems", fx: "Effects", shots: "Shots" }[k], "", () => DO.mode(d, k), t); b.dataset.m = k; e.append(b); } }
  else {
    const b = el("button"); b.type = "button"; e.append(b); if (p.as === "pad") { b.append(el("b"), el("span")); b.dataset.pad = `${p.deck}.${p.arg}`; } else if (p.as === "dream") b.innerHTML = '<svg viewBox="0 0 40 40"><path d="M27.5 24.6A11.6 11.6 0 1 1 18 8.4a9.4 9.4 0 0 0 9.5 16.2Z"/><path class="st" d="m29 8 1.1 3 3 1.1-3 1.1L29 16.200l-1.100-3-3-1.100 3-1.100Z"/></svg><span></span>'; else b.textContent = p.label || what;
    b.title = p.as === "dream" ? "FruityLang plans the mix into the other song and plays it (Enter). Right-click for another way" : p.as === "pad" ? "" : what; if (p.do === "sync") b.title = "Beat sync. With Shift: match the keys"; if (p.do === "shift") b.title = "Hold it for the second job of a button. Press it twice: the next kind of pads"; const go = (down, ev) => { if (DP.edit) return; const shift = ev && ev.shiftKey && !DJ.shift; if (shift) DJ.shift = true; dpDo(p, down); if (shift) DJ.shift = false; b.classList.toggle("down", down); };
    b.onpointerdown = (ev) => { if (ev.button) return; b.setPointerCapture(ev.pointerId); go(true, ev); }; b.onpointerup = b.onpointercancel = (ev) => go(false, ev); b.onkeydown = (ev) => { if ((ev.key === "Enter" || ev.key === " ") && !ev.repeat) { ev.preventDefault(); ev.stopPropagation(); go(true, ev); } }; b.onkeyup = (ev) => { if (ev.key === "Enter" || ev.key === " ") go(false, ev); };
    b.oncontextmenu = (ev) => { ev.preventDefault(); ev.stopPropagation(); if (p.do === "dream") dmStyle(); else if (p.do === "sync") djSyncMenu(d, ev); else if (p.do === "pad" && d.pads === "cue" && d.row && d.row.cues[p.arg]) djMenu(ev, [["Remove this cue", () => DO.forget(d, p.arg)], ["Move it here", () => { d.row.cues[p.arg] = null; DO.hot(d, p.arg); }]]); };
  }
  if (DP.edit) dpHold(e, p); return e;
}
function dpDo(p, down) { const d = DK[p.deck ?? 0]; if (down && p.do !== "shift") DK.forEach(x => (x.tapped = 0)); if (p.do === "pad") return DO.pad(d, p.arg || 0, down); if (p.do === "shotAt") return DO.shotAt(d, p.arg || 0, down); const f = DO[p.do]; if (f) { const r = f(d, down, p.arg); if (r && r.catch) r.catch(quietly); } }
function dpTurner(e, name, span) {
  e.onpointerdown = (ev) => { if (ev.button || DP.edit) return; e.setPointerCapture(ev.pointerId); let y = ev.clientY, x = ev.clientX; e.classList.add("held"); e.onpointermove = (m) => { djSet(name, djGet(name) + ((y - m.clientY) + (m.clientX - x) * .6) / span / (m.shiftKey ? 5 : 1)); y = m.clientY; x = m.clientX; }; e.onpointerup = e.onpointercancel = () => { e.onpointermove = null; e.classList.remove("held"); const v = djGet(name); if (Math.abs(v - .5) < .025 && DEF[name.split(".").pop()] === .5) djSet(name, .5); }; };
  e.ondblclick = () => !DP.edit && djSet(name, DEF[name.split(".").pop()] ?? .5); e.onwheel = (ev) => { ev.preventDefault(); if (!DP.edit) djSet(name, djGet(name) + (ev.deltaY < 0 ? .03 : -.03)); };
}
function dpSlider(e, name, flat, up) {
  e.onpointerdown = (ev) => { if (ev.button || DP.edit) return; e.setPointerCapture(ev.pointerId); e.classList.add("held"); const r = e.getBoundingClientRect(), cap = $(".cap", e).getBoundingClientRect(), len = flat ? r.width - cap.width : r.height - cap.height, on = flat ? Math.abs(ev.clientX - cap.left - cap.width / 2) < cap.width : Math.abs(ev.clientY - cap.top - cap.height / 2) < cap.height; let off = on ? (flat ? ev.clientX - cap.left : ev.clientY - cap.top) : (flat ? cap.width : cap.height) / 2;
    const go = (m) => { const v = djClamp(((flat ? m.clientX - r.left : m.clientY - r.top) - off) / len, 0, 1); djSet(name, up ? 1 - v : v); }; if (!on) go(ev); e.onpointermove = go; e.onpointerup = e.onpointercancel = () => { e.onpointermove = null; e.classList.remove("held"); }; };
  e.ondblclick = () => !DP.edit && djSet(name, name === "x" || name.endsWith("tempo") ? .5 : 1); e.onwheel = (ev) => { ev.preventDefault(); if (!DP.edit) djSet(name, djGet(name) + (ev.deltaY < 0 ? 1 : -1) * (name.endsWith("tempo") ? -.004 : .04)); };
}
/** The jog wheel, as Settings has it. A turn is as much of the song as one turn of a record: 33 a minute, as in rekordbox. */
const JOG = { rpm: localStorage.djRpm === "45" ? 45 : 33, speed: djClamp(+localStorage.djJog || 1, .25, 3), nudge: djClamp(+localStorage.djNudge || 1, .25, 3) };
const djTurn = () => SR * 60 / (JOG.rpm === 45 ? 45 : 100 / 3) * JOG.speed;     // samples in one turn
function djJog(v) { Object.assign(JOG, v); localStorage.djRpm = JOG.rpm; localStorage.djJog = JOG.speed; localStorage.djNudge = JOG.nudge; djJogSend(); }
const djJogSend = () => djSend({ k: "jog", nudge: JOG.nudge * SR * 1.8 / djTurn() });     // a nudge is as strong at any speed
/** For Settings. */
function jogPick() {
  const box = el("div", "jog-pick"), seg = el("div", "jog-seg"), says = el("small"), picks = []; box.id = "jog-pick";
  const say = () => { says.textContent = `One turn moves ${(djTurn() / SR).toFixed(2)} s of the song${JOG.rpm === 33 && JOG.speed === 1 ? ", rekordbox's default" : ""}`; };
  for (const [rpm, text] of [[33, "33 RPM"], [45, "45 RPM"]]) {
    const b = btn(text, JOG.rpm === rpm ? "on" : "", () => { djJog({ rpm }); for (const x of picks) x.classList.toggle("on", x === b); squash(b); say(); }, rpm === 33 ? "As a record, and as in rekordbox" : "One turn moves less of the song"); picks.push(b); seg.append(b);
  }
  const slide = (name, key, tip) => {
    const r = el("label", "jog-row"), i = el("input"), n = el("small"); i.type = "range"; i.min = 25; i.max = 300; i.step = 5; i.title = tip; i.ariaLabel = `Jog wheel: ${name.toLowerCase()}`;
    const put = () => { i.value = Math.round(JOG[key] * 100); n.textContent = `${i.value}%`; i.style.setProperty("--p", .05 + (i.value - 25) / 275 * .9); say(); };
    i.oninput = () => { djJog({ [key]: Math.abs(i.value - 100) < 6 ? 1 : i.value / 100 }); put(); }; i.ondblclick = () => { djJog({ [key]: 1 }); put(); }; put(); r.append(el("span", "", name), i, n); return r;
  };
  const head = el("div", "jog-row"); head.append(el("span", "", "Jog wheel"), seg);
  box.append(head, slide("Speed", "speed", "How far the song moves under your hand. Double-click for 100%"), slide("Nudge", "nudge", "How much the edge of the wheel speeds a song up or slows it down. Double-click for 100%"), says); return box;
}
function djJogShow() { openSettings().then(() => { const j = $("#jog-pick"); if (j) { j.scrollIntoView({ block: "center" }); spring(j, [{ transform: "scale(.95)" }, { transform: "none" }]); } }).catch(quietly); }
function dpJogHand(cv, p) {
  const d = DK[p.deck]; cv.onpointerdown = (e) => { if (DP.edit || e.button) return; if (!d.row) return need(d); const r = cv.getBoundingClientRect(), cx = r.left + r.width / 2, cy = r.top + r.height / 2, ang = (m) => Math.atan2(m.clientY - cy, m.clientX - cx), out = Math.hypot(e.clientX - cx, e.clientY - cy) > r.width * .42; let a = ang(e); cv.setPointerCapture(e.pointerId); if (!out) djSend({ k: "touch", d: d.n, on: true }); cv.classList.add("held");
    cv[HAND] = (m) => { let b = ang(m), by = b - a; if (by > Math.PI) by -= 2 * Math.PI; if (by < -Math.PI) by += 2 * Math.PI; a = b; djSend({ k: "turn", d: d.n, by: by / (2 * Math.PI) * djTurn(), t: m.timeStamp }); }; cv.onpointerup = cv.onpointercancel = () => { if (!out) djSend({ k: "touch", d: d.n, on: false }); cv[HAND] = null; cv.classList.remove("held"); }; };
}
function dpMoonAt(n) { const cv = DP.moons[n], box = $("#dj"); if (!cv || !cv.isConnected) return null; if (!cv.at || cv.at.k !== DP.k || cv.at.w !== box.clientWidth || cv.at.h !== box.clientHeight) { const r = cv.getBoundingClientRect(), b = box.getBoundingClientRect(); if (!r.width) return null; cv.at = { x: r.left - b.left + r.width / 2, y: r.top - b.top + r.height / 2, r: r.width / 2, k: DP.k, w: box.clientWidth, h: box.clientHeight }; } return cv.at; }

// ── what the pads and lights say ─────────────────────────────────────────
function djPads(n) {
  const d = DK[n]; for (const e of $$(`#dj-stage .dj-modes[data-deck="${n}"] button`)) e.classList.toggle("on", e.dataset.m === d.pads);
  for (const b of $$(`#dj-stage [data-pad^="${n}."]`)) {
    const i = +b.dataset.pad.split(".")[1], [t, s] = [b.children[0], b.children[1]], box = b.parentElement; box.classList.toggle("shots", d.pads === "shots"); box.dataset.i = i; let name = "", sub = "", col = "", on = false;
    if (d.pads === "cue") { const c = d.row && d.row.cues && d.row.cues[i]; name = c ? c.name : ""; sub = c ? say2(c.at) : String(i + 1); col = c ? c.color || kindOf(c.kind)[1] : ""; on = !!c; }
    else if (d.pads === "loop") { name = djFrac(LOOPS[i]); sub = LOOPS[i] >= 1 ? (LOOPS[i] === 1 ? "beat" : "beats") : "roll"; col = "#a6f04f"; on = !!(d.loop && d.loop.on && Math.abs(d.loop.beats - LOOPS[i]) < .01); }
    else if (d.pads === "jump") { name = `${JUMPS[i] > 0 ? "+" : "−"}${Math.abs(JUMPS[i])}`; sub = Math.abs(JUMPS[i]) === 1 ? "beat" : "beats"; col = "#8b9cff"; }
    else if (d.pads === "stems") { const k = STEMS[i % 4], has = d.row && Object.keys(d.row.parts || {}).length; name = (has && d.row.parts[k]) || STEM_NAME[k]; sub = i < 4 ? (d.stems[k] === false ? "off" : "on") : "only"; col = { vocals: "#ff7ad9", rest: "#ffd84d", bass: "#ff8a3d", drums: "#4fd8ff" }[k]; on = i < 4 && !!has && d.stems[k] !== false; }
    else if (d.pads === "fx") { name = ["Echo", "Echo", "Space", "Roll", "Roll", "Gate", "Flanger", "Crush"][i]; sub = ["1/2", "3/4", "big", "1/2", "1/4", "1/4", "wide", "bits"][i]; col = "#a98bff"; }
    else { name = SHOTS[i]; sub = ""; col = "#ff8a3d"; }
    t.textContent = name; s.textContent = sub; box.classList.toggle("lit", on); box.style.setProperty("--p", col || "#4a443b"); b.title = d.pads === "cue" ? (on ? `Go to ${name}. Shift-click removes it` : "Keep this place") : "";
  }
}
function dpMarks() {
  if (!DJ.built) return; const on = (k, v) => (DP.els[k] || []).forEach(e => e.classList.toggle("on", !!v)); for (const d of DK) { on("play" + d.n, d.on); on("cue" + d.n, d.row && !d.on); on("sync" + d.n, d.sync); for (const e of DP.els["sync" + d.n] || []) e.classList.toggle("bpm", !!d.sync && !!d.tied && d.beatOn === false); on("phones" + d.n, djGet(`${d.n}.phones`) > .5); on("slip" + d.n, d.slip); on("lock" + d.n, d.lock); on("reloop" + d.n, d.loop && d.loop.on); on("loopOut" + d.n, d.loop && d.loop.on); on("fx" + d.n, d.fxOn); }
  on("masterCue", DJ.phones.master); on("dream", DM.plan); on("tape", DJ.tape); $("#dj-quant").classList.toggle("on", DJ.quant); $("#dj-auto").classList.toggle("on", !!DM.auto);
}

// ── the moons ────────────────────────────────────────────────────────────
let dpFace = null;                        // the moon's own face, drawn once
function dpMoonFace() {
  if (dpFace) return dpFace; const S = 420, cv = (dpFace = document.createElement("canvas")); cv.width = cv.height = S; const g = cv.getContext("2d"), c = S / 2; const base = g.createRadialGradient(c * .74, c * .66, 0, c, c, c); base.addColorStop(0, "#fffaf0"); base.addColorStop(.55, "#f3e6cf"); base.addColorStop(1, "#c9b591"); g.fillStyle = base; g.beginPath(); g.arc(c, c, c - 1, 0, 7); g.fill(); g.save(); g.clip(); let s = 7; const rnd = () => ((s = (s * 16807) % 2147483647) / 2147483647);
  for (let i = 0; i < 9; i++) { const a = rnd() * 7, q = rnd() * c * .7, x = c + Math.cos(a) * q, y = c + Math.sin(a) * q, r = 26 + rnd() * 58, f = g.createRadialGradient(x, y, 0, x, y, r); f.addColorStop(0, "#a58f6a55"); f.addColorStop(1, "#a58f6a00"); g.fillStyle = f; g.fillRect(x - r, y - r, r * 2, r * 2); }
  for (let i = 0; i < 30; i++) { const a = rnd() * 7, q = Math.sqrt(rnd()) * c * .94, x = c + Math.cos(a) * q, y = c + Math.sin(a) * q, r = 4 + rnd() * rnd() * 30; g.fillStyle = "#b39c7460"; g.beginPath(); g.arc(x, y, r, 0, 7); g.fill(); g.strokeStyle = "#fffaf090"; g.lineWidth = Math.max(1, r * .12); g.beginPath(); g.arc(x, y, r, .5, 2.6); g.stroke(); g.strokeStyle = "#8d774f66"; g.beginPath(); g.arc(x, y, r, 3.6, 5.8); g.stroke(); } g.restore(); return cv;
}
function dpFrame(ms, dt) {
  for (let n = 0; n < 2; n++) dpMoon(n, ms); const [a, b] = DK; for (const e of $$("#dj-stage .dj-fader")) { const d = DK[e.piece.deck]; if (d) e.style.setProperty("--l", d.on ? Math.min(1, d.glow[3] * 1.05).toFixed(3) : 0); }
  const dream = (DP.els.dream || [])[0]; if (dream) { const t = $("span", dream), s = dmWord(); if (t.textContent !== s) t.textContent = s; }
  // rings that go out when a phrase turns, and a thread between the moons while they grow together
  const g = $("#dj-waves").parentElement; DV.rings = DV.rings.filter(r => ms - r.t < 1300);
}
function dpMoon(n, ms) {
  const cv = DP.moons[n]; if (!cv) return; const d = DK[n], [w, h, k] = sizeOf(cv), g = cv.getContext("2d"), R = w / 2; g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h); if (R < 20) return; g.save(); g.translate(R, R); const p = d.row ? partAt(d) : null, col = p ? kindOf(p.p.kind)[1] : "#4a443b", done = p ? p.done : 0, beat = d.row ? beatAt(d) - d.row.down : 0, kick = d.on ? Math.exp(-(((beat % 1) + 1) % 1) * 5) : 0;
  const plate = g.createRadialGradient(0, -R * .2, R * .1, 0, 0, R); plate.addColorStop(0, "#2a251e"); plate.addColorStop(.8, "#15120e"); plate.addColorStop(1, "#0a0806"); g.fillStyle = plate; g.beginPath(); g.arc(0, 0, R - 2, 0, 7); g.fill(); g.strokeStyle = "#ffffff14"; g.lineWidth = 1; g.stroke();
  // the rim: one mark for every bar of this phrase, filled as they go by
  if (p) { const bars = p.p.bars, gap = Math.min(.05, .5 / bars), seg = Math.PI * 2 / bars; for (let i = 0; i < bars; i++) { const u = djClamp(p.bar - p.p.bar - i, 0, 1), a = -Math.PI / 2 + i * seg + gap, z = a + seg - gap * 2; g.lineWidth = R * .06; g.lineCap = "butt"; g.strokeStyle = "#3a342b"; g.beginPath(); g.arc(0, 0, R * .925, a, z); g.stroke(); if (u > 0) { g.strokeStyle = col; g.globalAlpha = i % 4 === 0 ? 1 : .8; g.beginPath(); g.arc(0, 0, R * .925, a, a + (z - a) * u); g.stroke(); g.globalAlpha = 1; } } }
  else { g.lineWidth = R * .06; g.strokeStyle = "#241f19"; g.beginPath(); g.arc(0, 0, R * .925, 0, 7); g.stroke(); }
  // four dots: the beat of the bar
  if (d.row) for (let i = 0; i < 4; i++) { const now = ((Math.floor(beat) % 4) + 4) % 4 === i, a = -Math.PI / 2 + (i - 1.5) * .16; g.fillStyle = now ? "#fbf5ea" : "#4a443b"; g.beginPath(); g.arc(Math.cos(a) * R * .83, Math.sin(a) * R * .83, R * (now ? .024 + kick * .016 : .018), 0, 7); g.fill(); }
  const M = R * .7 * (1 + kick * .012 * (d.on ? 1 : 0) + d.burst * .05), glow = g.createRadialGradient(0, 0, M * .9, 0, 0, M * 1.32); const a = d.row ? .1 + done * .5 + d.burst * .4 : 0; g.globalAlpha = Math.min(1, a); glow.addColorStop(0, col); glow.addColorStop(1, col + "00"); g.fillStyle = glow; g.beginPath(); g.arc(0, 0, M * 1.32, 0, 7); g.fill(); g.globalAlpha = 1;
  if (d.row) {
    g.save(); g.rotate(d.spin); g.globalAlpha = 1; g.drawImage(dpMoonFace(), -M, -M, M * 2, M * 2); g.restore();
    // its shadow: gone when the phrase is over
    const c = Math.cos(Math.PI * djClamp(done + d.burst * (1 - done) * .9, 0, 1)); g.fillStyle = "#0b0805"; g.globalAlpha = .9; g.beginPath(); g.arc(0, 0, M + .8, Math.PI / 2, Math.PI * 1.5); g.ellipse(0, 0, Math.abs(c) * (M + .8), M + .8, 0, -Math.PI / 2, Math.PI / 2, c < 0); g.fill(); g.globalAlpha = 1;
    // the notch that shows it turning
    g.save(); g.rotate(d.spin - Math.PI / 2); g.fillStyle = DCOL[n]; g.shadowColor = DCOL[n]; g.shadowBlur = 8; g.beginPath(); g.roundRect(M + 2, -2.5, R * .8 - M, 5, 2.5); g.fill(); g.restore();
    if (p && p.next || p && p.left < 40) { const left = Math.ceil(p.left), near = p.left <= 16; g.textAlign = "center"; g.fillStyle = "#fbf5ea"; g.shadowColor = "#000"; g.shadowBlur = 10; const size = near ? R * (.46 + kick * .03) : R * .3; g.font = `600 ${size}px Bahnschrift, 'Segoe UI', sans-serif`; g.fillText(left, 0, size * .28); g.font = `600 ${Math.max(9, R * .12)}px Bahnschrift, 'Segoe UI', sans-serif`; g.fillText(p.next ? `to ${kindOf(p.next.kind)[0].toLowerCase()}` : "to the end", 0, size * .28 + R * .17); g.shadowBlur = 0; }
  } else { g.fillStyle = "#1c1814"; g.beginPath(); g.arc(0, 0, M, 0, 7); g.fill(); g.strokeStyle = "#ffffff10"; for (let i = 1; i < 7; i++) { g.beginPath(); g.arc(0, 0, M * i / 7, 0, 7); g.stroke(); } g.fillStyle = "#857d70"; g.textAlign = "center"; g.font = `${Math.max(10, R * .13)}px Bahnschrift, 'Segoe UI', sans-serif`; g.fillText("Drop a song", 0, 4); }
  if (d.away !== null && d.away !== undefined && d.on) { g.strokeStyle = "#a98bff"; g.lineWidth = 2; g.setLineDash([3, 5]); g.beginPath(); g.arc(0, 0, M + 4, 0, 7); g.stroke(); g.setLineDash([]); } g.restore();
}

// ── a real controller ────────────────────────────────────────────────────
/** Messages from FruityLang's own MIDI ear, for the decks. Gives back what is for the keyboard. */
function djMidi(e) { if (!DJ.built) return e.rows; const rest = []; for (const row of e.rows) { const [ago, s, n, v] = row, port = s >> 8, deck = !!DP.decks[port]; if (deck || (djHere() && (DP.edit || DP.map.has(hx((s & 0xF0) === 0x80 ? s & 255 | 0x10 : s & 255, n))))) dpTold(s & 255, n, v, performance.now() - ago, port); else rest.push(row); } dpTurnNow(); return rest; }
/** All a wheel said since last time, in one go. */
function dpTurnNow() { for (let n = 0; n < 2; n++) { const x = DP.turns[n]; if (x.by) { djSend({ k: "turn", d: n, by: x.by, t: x.t }); x.by = 0; } } }
function djPorts(e) { const had = DP.names.join(); DP.names = e.names || []; DP.decks = e.decks || DP.names.map(n => /ddj|xdj|cdj|\bdj|traktor|mixtrack|inpulse/i.test(n)); if (DP.names.join() !== had) dpFound(); }
function dpFound() {
  const i = DP.decks.indexOf(true); if (i < 0) { if (DJ.built) $("#dj-which").classList.remove("here"); return; } const name = DP.names[i], known = dpAll().find(l => (l.match && new RegExp(l.match, "i").test(name)) || l.port === name);
  if (DP.said !== name) { DP.said = name; toast(known ? `${known.name} is connected${djHere() ? "" : ". Open Mix/DJ to play"}` : `${name} is connected. Make a layout for it in Mix/DJ`); }
  if (known && DJ.layouts && DJ.layouts.chosen !== known.id) { DJ.layouts.chosen = known.id; dpKeep(); } if (DJ.built) { dpLay(); dpHello(); }
}
const hold = {};
function dpTold(s, n, v, when) {
  if (DP.edit && dpLearn(s, n, v)) return; const kind = s & 0xF0, off = kind === 0x80, code = hx(off ? s | 0x10 : s, n), at = DP.map.get(code); if (!at) return; const { p, how } = at, d = DK[p.deck ?? 0], down = !off && v > 0;
  if (p.do === "jog") { const per = djTurn() / (DJ.ticks || dpNow().ticks || 128); if (how === "touch") { dpTurnNow(); djSend({ k: "touch", d: d.n, on: down }); return; } const by = v - 64; if (!by) return; if (DP.tune) { if (how === "turn") DP.tune.n += by; return; } if (how === "far") return djSend({ k: "skip", d: d.n, beats: by > 0 ? 1 : -1 }); const x = DP.turns[d.n]; x.by += by * per; x.t = when; return; }
  if (kind === 0xB0) { if (p.rel) { const by = v > 64 ? v - 128 : v; if (p.do === "browse") DO.browse(d, Math.sign(by)); return; } const name = nameOf(p); if (how === "fine") { const m = hold[code - 32]; if (m === undefined) return; v = (m * 128 + v) / 16383; } else { hold[code] = v; v = v / 127; } if (p.flip) v = 1 - v; if (canOf(p.do) && canOf(p.do)[3] === 1) dpTurned(name, v); else dpDo(p, v > .5); return; }
  if (how === "shift") { if (down) DK.forEach(x => (x.tapped = 0)); if (p.do === "pad") { const was = DJ.shift; DJ.shift = true; DO.pad(d, p.arg, down); DJ.shift = was; } else { const f = DO[at.as || p.sdo || p.do]; if (f) f(d, down, p.arg); } } else dpDo(p, down); if (down) dpBlink(p);
}
/** A tempo slider takes hold once it passes where the deck is, so the tempo never leaps. */
function dpTurned(name, v) {
  if (name.endsWith(".tempo")) { const d = DK[+name[0]], had = DP.relax[d.n]; if (d.tied) { DP.relax[d.n] = { v, on: false }; return; } if (d.on && (!had || !had.on)) { const now = djGet(name), was = had ? had.v : v; DP.relax[d.n] = { v, on: Math.abs(now - v) < .02 || (was - now) * (v - now) <= 0 }; if (!DP.relax[d.n].on) return; } else DP.relax[d.n] = { v, on: true }; }
  djSet(name, v, "midi");
}
function dpBlink(p) { for (const e of DP.els[p.do + (p.deck ?? "")] || []) if (e.piece === p) squash(e.firstChild || e); }
function dpHello() { const L = dpNow(); DP.lit.clear(); if (L.hello && DP.decks.includes(true)) dpSend(L.hello); }
function dpSend(rows) { if (!rows.length) return; if (KEYS_TO.native) return void api("POST", "/dj/lights", { rows }, { quiet: true }).catch(quietly); if (DP.web) for (const o of DP.web.outputs.values()) if (dpAll().some(l => l.match && new RegExp(l.match, "i").test(o.name)) || o.name === dpNow().port) for (const r of rows) try { o.send(r); } catch { /* it was pulled out */ } }
let litT = 0;
/** The lights of the controller, as the screen has them. Only what changed goes out. */
function djLights() {
  const now = performance.now(); if (now - litT < 55 || !DP.decks.includes(true)) return; litT = now; const rows = [], wink = Math.floor(now / 260) % 2; for (const p of dpNow().parts) {
    if (!p.light || !p.m) continue; const d = DK[p.deck ?? 0]; let on = 0; if (p.do === "play") on = d.on ? 1 : d.row ? wink : 0; else if (p.do === "cue") on = d.row && (!d.on || d.hold) ? 1 : 0; else if (p.do === "sync") on = d.sync && (d.tied && d.beatOn === false ? wink : 1); else if (p.do === "phones") on = djGet(`${d.n}.phones`) > .5; else if (p.do === "masterCue") on = DJ.phones.master; else if (p.do === "dream") on = DM.run ? wink : DM.plan ? 1 : 0; else if (p.do === "pad") on = d.pads === "cue" ? d.row && d.row.cues && d.row.cues[p.arg] : d.pads === "loop" ? d.loop && d.loop.on && Math.abs(d.loop.beats - LOOPS[p.arg]) < .01 : d.pads === "stems" ? p.arg < 4 && d.stems[STEMS[p.arg]] !== false && d.row : !!d.row; else if (/loop/.test(p.do)) on = d.loop && d.loop.on; else if (p.do === "fxAll") on = DK.some(x => x.fxOn);
    const v = on ? 0x7F : 0; if (DP.lit.get(p.m) !== v) { DP.lit.set(p.m, v); rows.push([p.m >> 8, p.m & 255, v]); }
  } if (rows.length) dpSend(rows);
}
async function dpWeb() {                  // without FruityLang's own MIDI ear, the page listens itself
  if (KEYS_TO.native || DP.web || !navigator.requestMIDIAccess) return; try { DP.web = await navigator.requestMIDIAccess(); } catch { return; }
  const hook = () => { const names = []; for (const i of DP.web.inputs.values()) { if (/fruitylang|loopmidi|through/i.test(i.name)) continue; const port = names.push(i.name) - 1; if (!i.djHeard) { i.djHeard = true; i.addEventListener("midimessage", (m) => { if (DJ.built) djMidi({ rows: [[0, m.data[0] | port << 8, m.data[1], m.data[2] || 0]] }); }); } } djPorts({ names }); }; DP.web.onstatechange = hook; hook();
}

// ── choosing, and making your own ─────────────────────────────────────────
function dpKeep() { api("PUT", "/dj/layouts", DJ.layouts).catch(quietly); }
function dpMenu(at) {
  const now = dpNow(), rows = dpAll().map(l => [l.name, () => { DJ.layouts.chosen = l.id; dpKeep(); dpLay(); dpHello(); }, l === now ? "on" : ""]); rows.push(["Make a new layout", () => dpEdit(null), "act"]); if (!LAYOUTS.includes(now)) rows.push([`Change ${now.name}`, () => dpEdit(now), "act"], [`Delete ${now.name}`, () => { DJ.layouts.own = DJ.layouts.own.filter(l => l !== now); DJ.layouts.chosen = "ddj-200"; dpKeep(); dpLay(); toast("Layout deleted"); }, "act"]); else rows.push([`Start one from the ${now.name.replace(/^\S+ (DJ )?/, "")}`, () => dpEdit({ ...structuredClone(now), id: "", name: `My ${now.name.replace(/^\S+ (DJ )?/, "")}` }), "act"]);
  rows.push([`Tempo range: ${Math.round(DJ.range * 100)}%`, () => djMenu(at, [6, 8, 10, 16, 50].map(r => [`${r}% up and down`, () => { DJ.range = r / 100; localStorage.djRange = r; for (const d of DK) djApply(`${d.n}.tempo`); }])), "act"], [`Jog wheel speed: ${JOG.rpm} RPM${JOG.speed === 1 ? "" : `, ${Math.round(JOG.speed * 100)}%`}`, djJogShow, "act"], ["Tune the jog wheel", () => dpTune(), "act"]); djMenu(at, rows);
}
async function dpSoundMenu(at) {
  await djSound().catch(quietly); let outs = []; try { outs = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audiooutput" && d.deviceId !== "communications"); } catch { /* none to choose */ } const ear = localStorage.djEar || "", P = DJ.phones;
  djMenu(at, [[P.split ? "One cable for both: on" : "One cable for both: mix left, headphones right", () => { djPhones({ split: !P.split }); toast(P.split ? "Left: the mix. Right: your headphones. Use a DJ splitter cable" : "The mix is on both sides again"); }, P.split ? "on" : ""], ["No headphones", () => djEar("").catch(quietly), !ear && !P.split ? "on" : ""], ...outs.map(o => [`Headphones on ${o.label || "another output"}`, () => djEar(o.deviceId).then(() => toast("Press Ear on a deck to hear it there")).catch(() => toast("That output can't be used", true)), ear === o.deviceId ? "on" : ""])]);
}
/** One slow turn of the wheel says how fine it is. */
function dpTune() { DP.tune = { n: 0 }; djAsk("Turn the top of the jog wheel exactly once round, slowly, then press Done", [["Done", () => { const n = Math.abs(DP.tune.n); DP.tune = null; if (n < 40) return toast("The wheel didn't say anything. Is the controller connected?"); DJ.ticks = n; localStorage.djTicks = n; toast("The jog wheel is tuned"); }], ["Cancel", () => (DP.tune = null)]]); }
function dpEdit(from) {
  const L = from ? structuredClone(from) : { id: "", name: "My controller", ticks: 128, parts: [...LAYOUTS[0].parts.filter(p => ["jog", "x"].includes(p.do)).map(p => ({ do: p.do, as: p.as, deck: p.deck, x: p.x, y: p.y, w: p.w, h: p.h }))] }; delete L.match; delete L.hello; DP.edit = L; DP.pick = null; DP.seen = {}; dpLay(); popIn($("#dj-edit"));
}
function dpEditor() {
  let b = $("#dj-edit"); if (!b) { b = el("div"); b.id = "dj-edit"; $("#dj").append(b); } const L = DP.edit, p = DP.pick; b.replaceChildren(); const name = el("input"); name.value = L.name; name.setAttribute("aria-label", "Name of the layout"); name.oninput = () => (L.name = name.value); b.append(name);
  if (!p) { b.append(el("p", "", DP.names.length ? "Touch anything on your controller and it appears on the table. Drag it where it belongs, then click it to say what it does." : "Plug your controller in, then touch its buttons and knobs: each one appears here. You can add pieces by hand too.")); const add = btn("Add a piece", "btn", () => djMenu(add, CAN.map(c => [c[1], () => dpAdd({ do: c[0] })]))); b.append(add); }
  else {
    const what = el("select"); for (const c of CAN) { const o = el("option", "", c[1]); o.value = c[0]; what.append(o); } what.value = p.do; what.onchange = () => { p.do = what.value; const c = canOf(p.do); p.as = c[3] === 2 ? "jog" : c[3] ? (p.as === "fader" && p.do !== "x" ? "fader" : p.do === "x" ? "cross" : p.do === "tempo" ? "tempo" : p.do === "fader" ? "fader" : "knob") : p.do === "pad" ? "pad" : p.do === "dream" ? "dream" : p.do === "play" || p.do === "cue" ? "round" : "button"; if (c[2] && p.deck === undefined) p.deck = p.x > 500 ? 1 : 0; if (!c[2]) delete p.deck; delete p.label; dpLay(); }; b.append(dpField("It is", what));
    if (canOf(p.do)[2]) { const s = el("div", "seg"); for (const n of [0, 1]) s.append(btn(`Deck ${n + 1}`, p.deck === n ? "on" : "", () => { p.deck = n; dpLay(); })); b.append(dpField("For", s)); } if (p.do === "pad" || p.do === "shotAt") { const n = el("input"); n.type = "number"; n.min = 1; n.max = 8; n.value = (p.arg || 0) + 1; n.onchange = () => { p.arg = djClamp(Math.round(+n.value || 1), 1, 8) - 1; dpLay(); }; b.append(dpField("Number", n)); }
    const says = p.do === "jog" ? [...(p.touch || []), ...(p.turn || [])] : p.m ? [p.m] : []; const learn = btn(DP.learn ? "Move it now" : says.length ? "Teach it again" : "Teach it", "btn" + (DP.learn ? " hot" : ""), () => { DP.learn = !DP.learn; dpEditor(); }); b.append(dpField("On your controller", learn)); if (says.length) b.append(el("small", "", says.map(c => c.toString(16).toUpperCase().padStart(4, "0").replace(/(..)(..)/, "$1 $2")).join(", ")));
    const size = el("div", "seg"); size.append(btn("Smaller", "", () => { p.w = Math.max(18, p.w * .87); p.h = Math.max(18, p.h * .87); dpLay(); }), btn("Bigger", "", () => { p.w = Math.min(400, p.w * 1.15); p.h = Math.min(380, p.h * 1.15); dpLay(); })); b.append(dpField("Size", size)); if (p.do === "tempo" || p.do === "fader") b.append(btn(p.flip ? "Turned round" : "Turn it round", "text", () => { p.flip = !p.flip; dpLay(); })); b.append(btn("Remove", "text", () => { L.parts = L.parts.filter(x => x !== p); DP.pick = null; dpLay(); }));
  }
  const end = el("div", "dj-ends"); end.append(btn("Save layout", "btn hot", () => { if (!L.id) L.id = "own-" + Date.now().toString(36); L.name = L.name.trim().slice(0, 60) || "My controller"; if (DP.decks.includes(true)) L.port = DP.names[DP.decks.indexOf(true)]; const own = DJ.layouts.own.filter(l => l.id !== L.id); own.push(L); DJ.layouts = { chosen: L.id, own }; DP.edit = null; dpKeep(); b.remove(); dpLay(); toast(`Saved ${L.name}`); }), btn("Cancel", "text", () => { DP.edit = null; b.remove(); dpLay(); })); b.append(end);
}
const dpField = (t, x) => { const f = el("label", "dj-field"); f.append(el("span", "", t), x); return f; };
function dpAdd(p) { const c = canOf(p.do), L = DP.edit; if (c[2] && p.deck === undefined) p.deck = 0; p.as = p.as || (c[3] === 2 ? "jog" : p.do === "x" ? "cross" : p.do === "tempo" ? "tempo" : p.do === "fader" ? "fader" : c[3] ? "knob" : p.do === "pad" ? "pad" : p.do === "dream" ? "dream" : "button"); const [w, h] = { jog: [252, 252], cross: [176, 34], tempo: [40, 204], fader: [32, 90], knob: [42, 42], pad: [74, 45], dream: [64, 64], button: [56, 28] }[p.as]; p.w = w; p.h = h; let spot = [440, 180]; out: for (let y = 6; y < TALL - h; y += 12) for (let x = 6; x < WIDE - w; x += 12) if (!L.parts.some(q => q.as !== "none" && x < q.x + q.w + 6 && x + w + 6 > q.x && y < q.y + q.h + 14 && y + h + 14 > q.y)) { spot = [x, y]; break out; } [p.x, p.y] = spot; L.parts.push(p); DP.pick = p; dpLay(); const e = [...$("#dj-stage").children].find(x => x.part === p); popIn(e); return p; }
function dpHold(e, p) { e.classList.toggle("picked", p === DP.pick); e.addEventListener("pointerdown", (ev) => { ev.preventDefault(); ev.stopPropagation(); DP.pick = p; DP.learn = false; $$("#dj-stage .picked").forEach(x => x.classList.remove("picked")); e.classList.add("picked"); dpEditor(); const x = ev.clientX, y = ev.clientY, ox = p.x, oy = p.y; e.setPointerCapture(ev.pointerId); const go = (m) => { p.x = djClamp(Math.round((ox + (m.clientX - x) / DP.k) / 4) * 4, 0, WIDE - p.w); p.y = djClamp(Math.round((oy + (m.clientY - y) / DP.k) / 4) * 4, 0, TALL - p.h); dpPlace(e, p); }; e.addEventListener("pointermove", go); e.addEventListener("pointerup", () => { e.removeEventListener("pointermove", go); squash(e); }, { once: true }); }, true); }
/** In the layout maker: what was touched becomes a piece, or is taught to the one that is chosen. */
function dpLearn(s, n, v) {
  const kind = s & 0xF0, off = kind === 0x80 || (kind === 0x90 && !v), code = hx(kind === 0x80 ? s | 0x10 : s, n); if (kind === 0xB0 && n >= 32 && n < 64 && DP.seen[code - 32]) return true; const known = DP.map.get(code), S = (DP.seen[code] = DP.seen[code] || { n: 0, near: 0 }); if (!off) { S.n++; if (kind === 0xB0 && Math.abs(v - 64) < 12 && v !== 64) S.near++; }
  if (off) return true; if (known && !DP.learn) { const e = [...$("#dj-stage").children].find(x => x.piece === known.p); if (e) { squash(e); if (kind === 0xB0 && canOf(known.p.do)[3] === 1) djSet(nameOf(known.p), v / 127, "init"); } return true; } const wheel = kind === 0xB0 && S.n > 5 && S.near / S.n > .85;
  if (DP.learn && DP.pick) { const p = DP.pick; if (p.do === "jog") { const list = kind === 0xB0 ? "turn" : "touch"; p[list] = [...new Set([...(p[list] || []), code])]; if ((p.touch || []).length && (p.turn || []).length) DP.learn = false; } else { p.m = code; DP.learn = false; } dpLay(); return true; }
  if (kind === 0xB0) { if (S.n < 6) return true; if (wheel) { const jog = DP.edit.parts.find(p => p.do === "jog" && !(p.turn || []).length); if (jog) { jog.turn = [code]; dpLay(); toast(`That's the jog wheel of deck ${jog.deck + 1}`); } return true; } dpAdd({ do: "fxLevel", as: "knob", m: code }); } else if (kind === 0x90) dpAdd({ do: "pad", arg: 0, deck: s & 1, m: code, light: 1 }); return true;
}
