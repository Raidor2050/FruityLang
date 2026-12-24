// The 3D tab's other room: the decks. Your controller floats over a night sea, stands in a
// dark hall full of lamps, or drifts among the stars, built from the same layout as on the Mix/DJ tab, and everything on it works. Both songs
// sweep across the sky as ribbons of light, bent around you: what comes is on the right, now is the
// line in the middle, and one grid of beats runs through both. When the lines meet they are
// together. Low, middle and high float at depths of their own, northern lights rise from them, and
// at the line the sound falls into the wheel that plays it. A hand can move a song, and it drops
// onto the grid. The world is the song that has the floor: its key colours the sky, its bands raise
// the curtains or aim the lamps, its moon fills as the phrase ends. When the next song takes over
// that moon sets, the stars wheel a little, and another one rises in the new song's colours. Seen
// through the same glass as the playlist (space.js), from your eyes (head.js).
"use strict";

const SD = {
  hands: new Map(), on: false, ready: false, want: localStorage.spWhat === "decks", rise: 0, at: 0, slow: 0, frames: 0, dpr: 0, eye: { x: 0, y: .35, z: 3 }, shift: 0, folded: localStorage.sdFold === "1",
  C: null, parts: [], key: "", hover: null, held: null, pace: +localStorage.sdZoom || .55, scene: ["rave", "zen"].includes(localStorage.sdScene) ? localStorage.sdScene : "sea", past: [], lamps: new Map(), jet: 0, joy: .1, cue: 0, gone: 0, pulse: 0, rays: [], tex: [null, null], rings: [], lo: 0, mid: 0, hi: 0, kick: 0, heat: .3, beat: [0, 0], close: 0, press: new Map(), knob: new Map(),
  side: 0, hits: new Map(), main: -1, wins: 0, pal: null, from: null, to: null, turn: 0, turnFrom: 0, turned: -1e9, wish: 0, moon: 0, told: "", drop: -1,
};
const SD_EYE = .08, SD_SEA = -1.02, SD_TILT = .8, SD_ROWS = 460, SD_CUTS = 9, SD_RATE = 75, SD_OVER = 7600;

// ── the page ─────────────────────────────────────────────────────────────
function sdBuild() {
  if (SD.ready) return; SD.ready = true; const box = $("#space"), hud = el("div"); hud.id = "sd-hud";
  hud.innerHTML = [0, 1].map(n => `<div class="sd-song" data-deck="${n}" style="--c:${DCOL[n]}"><i>${n + 1}</i><div><b></b><span></span><small></small><p><button class="dj-chip" data-do="sync" title="The tempo and the beat of the other deck, at once. Press again to let go, hold for a second to make this deck the master">Sync</button><button class="dj-chip" data-do="keySync" title="Moves this song's key, by as little as it takes, so that both fit. Press again for its own key">Key Sync</button></p></div></div>`).join("");
  const mid = el("div"); mid.id = "sd-grid"; const say = el("span"), grid = btn("Grid", "dj-chip", () => { dpQuant(); toast(DJ.quant ? "Grid on: tracks, cues and loops land on the beat" : "Grid off: everything goes exactly where you put it"); }, "Tracks you let go of, cues and loops land on the beat"); grid.id = "sd-quant"; mid.append(say, grid); hud.insertBefore(mid, hud.lastChild);
  for (const b of $$("[data-do]", hud)) { const d = DK[+b.closest(".sd-song").dataset.deck], go = (down) => { if (down === !!b.down) return; b.down = down; dpDo({ do: b.dataset.do, deck: d.n }, down); if (down) squash(b); }; b.onpointerdown = (e) => { if (!e.button) { b.setPointerCapture(e.pointerId); go(true); } }; b.onpointerup = b.onpointercancel = () => go(false); b.onclick = (e) => { if (!e.detail) { go(true); go(false); } }; if (b.dataset.do === "sync") b.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); djSyncMenu(d, e); }; }
  const side = el("div"); side.id = "sd-side"; const fold = btn("", "", () => { SD.folded = !SD.folded; localStorage.sdFold = SD.folded ? "1" : "0"; sdFold(); spring($("svg", fold), [{ transform: `translateX(${SD.folded ? 9 : -9}px) scale(1.35, .8)` }, { transform: "none" }], { ms: 800 }); }); fold.id = "sd-fold"; fold.innerHTML = '<svg viewBox="0 0 12 12"><path d="m4.500 2.500 3.500 3.500-3.500 3.500"/></svg>'; box.append(hud, side, fold); const scene = el("div", "seg"); scene.id = "sd-scene"; for (const [k, t] of [["sea", "Night sea"], ["rave", "Rave"], ["zen", "Zen"]]) { const b = btn(t, SD.scene === k ? "on" : "", () => { if (SD.scene === k) return; SD.scene = localStorage.sdScene = k; SD.felt = performance.now(); DV.felt = SD.felt; SP.stirred = SD.felt; $$("button", scene).forEach(x => x.classList.toggle("on", x === b)); spring($("#sp-view"), [{ opacity: 0, transform: "scale(1.05)" }, { opacity: 1, transform: "none" }], { ms: 900 }); }); scene.append(b); }
  const auto = btn("Autopilot", "dj-chip", () => { dmAuto(); auto.classList.toggle("on", DM.auto); }, "FruityLang picks the next songs and mixes them. Grab any knob whenever you like"); auto.id = "sd-auto"; $("#sp-look").after(scene, auto, lvButton("dj-chip"));
  box.addEventListener("dragover", (e) => { if (!SD.on) return; const t = [...e.dataTransfer.types]; if (t.includes("Files")) { e.preventDefault(); $("#dj-drop").hidden = false; } else if (t.includes("text/dj") && !e.target.closest("#sd-side")) { e.preventDefault(); e.dataTransfer.dropEffect = "copy"; SD.drop = sdSideOf(e); } });
  box.addEventListener("dragleave", (e) => { if (!e.relatedTarget || !box.contains(e.relatedTarget)) { SD.drop = -1; if (SD.on) $("#dj-drop").hidden = true; } });
  box.addEventListener("drop", (e) => { if (!SD.on) return; $("#dj-drop").hidden = true; const n = SD.drop, id = e.dataTransfer.getData("text/dj"); SD.drop = -1; if (e.dataTransfer.files.length) { e.preventDefault(); e.stopPropagation(); djDropped([...e.dataTransfer.items]).catch(quietly); } else if (id && n >= 0) { e.preventDefault(); e.stopPropagation(); djLoad(n, id); } });
  addEventListener("dragend", () => (SD.drop = -1));
}
/** The switch at the top: the playlist, or the decks. */
function sdSwitch() {
  const s = el("div", "seg"); s.id = "sp-what"; for (const [k, t] of [["playlist", "Playlist"], ["decks", "Decks"]]) { const b = btn(t, "", () => sdGo(k === "decks"), k === "decks" ? "Your DJ controller and both songs" : "The song as a wheel of light"); b.dataset.k = k; s.append(b); } return s;
}
function sdGo(decks) {
  if (decks === SD.on) return; localStorage.spWhat = decks ? "decks" : "playlist"; SD.want = decks; const cv = $("#sp-view"), g = $("#sp-names").getContext("2d"); g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, 1e4, 1e4); if (decks) sdEnter(); else { sdLeave(); enterSpace(); }
  spring(cv, [{ opacity: 0, transform: "scale(1.04)" }, { opacity: 1, transform: "none" }], { ms: 700 }); cv.style.cursor = "";
}
function sdMark() { showPlay(); document.body.dataset.space = SD.on ? "decks" : "playlist"; $$("#sp-what button").forEach(b => { const on = (b.dataset.k === "decks") === SD.on; b.classList.toggle("on", on); b.ariaPressed = on; }); $("#sp-view").setAttribute("aria-label", SD.on ? "Your controller in 3D. S and K play the decks, the arrows pick a song and move the crossfader" : "The playlist in 3D. Arrows move along the song, Space plays"); }
function sdEnter() {
  SD.on = true; spListen(false); sdBuild(); djBuild(); sdMark(); SD.rise = still.matches ? 1 : 0; SD.at = 0; SP.hover = SP.hold = null; spSay("");
  for (const id of ["dj-crate", "dj-ask", "dj-drop"]) $("#sd-side").append($("#" + id)); sdFold(true); api("POST", "/dj/open", undefined, { quiet: true }).catch(quietly);
  djFetchCrate().then(() => { dpReady(); djCrate(); djMaking(); djRowsNow(); if (!DJ.rows.length) spSay("Add some music to begin", "Drop songs or a folder anywhere here"); else if (!DK.some(d => d.row) && !localStorage.sdHint) { localStorage.sdHint = "1"; spSay("Drag a song onto a deck", "Everything on the controller works. Drag the light to scratch"); } }).catch(quietly); if (DJ.ctx && DJ.ctx.state === "suspended") DJ.ctx.resume();
}
function sdLeave() {
  if (!SD.on) return; SD.on = false; DO.shift(null, false); for (const id of [...SD.hands.keys()]) sdLet(id); SD.hover = null; sdMark(); $("#dj-low").append($("#dj-crate")); $("#dj").append($("#dj-drop"), $("#dj-ask")); $("#sp-view").title = "";
}
function sdFold(calm) { $("#space").classList.toggle("folded", SD.folded); const f = $("#sd-fold"); f.ariaExpanded = !SD.folded; f.title = SD.folded ? "Bring the crate back" : "Slide the crate away"; f.setAttribute("aria-label", f.title); $("#sd-side").inert = SD.folded; if (calm) SD.shift = sdShift(); setTimeout(() => djRowsNow(), 60); }
const sdShift = () => { const W = $("#sp-view").clientWidth || 1; return SD.folded || CRH.stereo === "sbs" ? 0 : -($("#sd-side").offsetWidth + 14) / W; };
const sdSideOf = (e) => { const r = $("#sp-view").getBoundingClientRect(); return (e.clientX - r.left) / r.width * 2 - 1 < SD.shift ? 0 : 1; };

// ── the console, from the layout ─────────────────────────────────────────
/** Where the console stands. It is as wide as the room beside the crate lets it be. */
function sdPlace(W, H) {
  const wide = Math.min(2.75, 2 * (W * (1 + SD.shift)) / H * 1.02), S = wide / 1060, c = Math.cos(SD_TILT), s = Math.sin(SD_TILT), hd = 214 * S, bob = still.matches ? 0 : Math.sin(spT() * .55) * .008 + SD.kick * .004, up = 1 - Math.pow(1 - SD.rise, 3), cz = -.52, front = cz + hd * c, y = SD_EYE - 1.03 * (3 - front) / 3;
  SD.C = { S, c, s, x: 0, y: y + hd * s + bob - (1 - up) * .75, z: cz, back: cz - hd * c, top: y + hd * 2 * s + bob - (1 - up) * .75 };
}
const sdPoint = (x, y, h = 0) => { const { S, c, s } = SD.C, a = (x - 500) * S, b = (y - 196) * S, u = h * S; return [SD.C.x + a, SD.C.y - b * s + u * c, SD.C.z + b * c + u * s]; };
const sdHex = (h) => spRgb(/^#[0-9a-f]{6}/i.test(h || "") ? h.slice(0, 7) : "#4a443b");
/** All its pieces: [x, y, half width, half depth, corner, from, to, what, r, g, b, light, four numbers] */
function sdPieces(ms) {
  const out = [], put = (x, y, w, d, r, h0, h1, kind, col, glow = 0, a = 0, b = 0, c = 0, e = 0) => out.push(x, y, w, d, r, h0, h1, kind, col[0], col[1], col[2], glow, a, b, c, e), shell = [.075, .068, .062], cap = [.12, .11, .1];
  put(500, 196, 530, 214, 46, -34, 0, 0, shell); for (const x of [190, 806]) put(x, 196, 198, 202, 34, 0, 1.5, 0, [.055, .05, .046]);
  for (const p of dpNow().parts) {
    if (p.as === "none") continue; const x = p.x + p.w / 2, y = p.y + p.h / 2, n = p.deck ?? -1, d = DK[Math.max(0, n)], col = n < 0 ? [.98, .92, .82] : sdHex(DCOL[n]), e = (DP.els[p.do + (p.deck ?? "")] || []).find(q => q.piece === p), lit = e && e.classList.contains("on"), hov = SD.hover === p ? .16 : 0;
    const was = SD.press.get(p) || 0, now = e && $("button.down", e) || sdHeld(p) || ms - (SD.hits.get(p) || -1e9) < 110 ? 1 : 0, press = was + (now - was) * (now ? .5 : .2); if (press > .002 || now) SD.press.set(p, press); else SD.press.delete(p);
    if (p.as === "jog") {
      const q = d.row ? partAt(d) : null, k = q ? sdHex(kindOf(q.p.kind)[1]) : [.29, .27, .23], beat = d.row ? beatAt(d) - d.row.down : 0, kick = d.on ? Math.exp(-(((beat % 1) + 1) % 1) * 5) : 0, R = p.w / 2, bars = q ? q.p.bars : 0;
      put(x, y, R, R, R, 0, 13, 2, k, .3 + d.burst * .7, bars, q ? djClamp(q.bar - q.p.bar, 0, bars) : 0, d.row ? ((Math.floor(beat) % 4) + 4) % 4 : -1, kick); const M = R * .74 * (1 + kick * .01 + d.burst * .04); put(x, y, M, M, M, 13, 21 - (d.touch ? 2.5 : 0), 3, k, hov * .5 + d.burst * .3, d.spin % (Math.PI * 200), q ? djClamp(q.done + d.burst * (1 - q.done) * .9, 0, 1) : -1, d.row ? 1 : 0, d.touch ? 1 : 0);
    } else if (p.as === "knob") {
      const v = djGet(nameOf(p)), mid = DEF[p.do] === .5 ? 1 : 0, s = sdEase(p, v); put(x, y, p.w * .5, p.w * .5, p.w * .5, 0, 2, 5, p.hot ? [1, .5, .16] : col, .8 + hov, s, mid); put(x, y, p.w * .36, p.w * .36, p.w * .36, 2, 19, 4, p.hot ? [.85, .4, .12] : cap, hov, s);
    } else if (p.as === "fader" || p.as === "tempo") {
      const up = p.as === "fader", v = sdEase(p, djGet(nameOf(p))), at = up ? 1 - v : v, len = p.h - 26; put(x, y, 4, p.h / 2 - 6, 4, 0, 1.6, 6, col, up && d.on ? Math.min(1, d.glow[3] * 1.05) : 0, up ? 1 : 2, v); put(x, p.y + 13 + at * len, p.w * .44, 11, 4, 1.6, 17, 7, cap, hov + (up ? 0 : d.tied ? .5 : 0), up ? 0 : 1, 0, col[0], col[2]);
    } else if (p.as === "cross") { const v = sdEase(p, djGet("x")); put(x, y, p.w / 2 - 6, 4, 4, 0, 1.6, 6, col, 0, 0, v); put(p.x + 16 + v * (p.w - 32), y, 12, p.h * .46, 4, 1.6, 18, 7, cap, hov, 2); }
    else if (p.as === "modes") { const w = p.w / 6; Object.keys(PADS).forEach((k, i) => put(p.x + w * (i + .5), y, w / 2 - 2, p.h / 2 - 1, 8, 1.5, 4, 1, d.pads === k ? col : [.2, .18, .16], d.pads === k ? .55 : .04)); }
    else if (p.as === "pad") { const c = e ? sdHex(getComputedVar(e, "--p")) : [.3, .27, .23], on = e && e.classList.contains("lit"); put(x, y, p.w / 2 - 1.5, p.h / 2 - 1.5, 8, 1.5, 9 - press * 5, 1, c, (on ? .62 : .1) + press * .9 + hov); }
    else if (p.as === "dream") { const run = DM.run ? .5 + .5 * Math.sin(ms / 240) : DM.plan ? .7 : .22; put(x, y, p.w / 2, p.w / 2, p.w / 2, 0, 12 - press * 6, 8, [.62, .5, 1], run + press + hov, ms / 1000 % 1000); }
    else { const round = p.as === "round", r = round ? p.w / 2 : Math.min(9, p.h / 2), c = p.do === "play" ? [.55, 1, .32] : p.do === "cue" ? [1, .82, .3] : col, wink = p.do === "sync" && d.sync && d.tied && d.beatOn === false ? Math.floor(ms / 260) % 2 : p.do === "play" && d.row && !d.on ? .25 + .2 * Math.sin(ms / 420) : 1; put(x, y, p.w / 2 - 1, p.h / 2 - 1, r, 1.5, (round ? 11 : 8) - press * 5, round ? 9 : 1, lit || p.do === "play" && d.row ? c : [.24, .22, .2], (lit ? .75 * wink : p.do === "play" && d.row ? wink * .6 : .06) + press * .8 + hov); }
  }
  return new Float32Array(out);
}
const getComputedVar = (e, k) => e.style.getPropertyValue(k);
/** Knobs and faders glide to where a jump puts them, and are where your hand is at once. */
function sdEase(p, v) { const was = SD.knob.get(p) ?? v, now = sdHeld(p) || Math.abs(v - was) < .03 ? v : was + (v - was) * .3; SD.knob.set(p, now); return now; }
/** What is printed on it: one picture laid over the top, drawn again only when a word changes. */
function sdLabels() {
  const words = [], ink = "#fbf5ea", dim = "#b9b0a2"; for (const p of dpNow().parts) {
    if (p.as === "none" || p.as === "jog") continue; const e = (DP.els[p.do + (p.deck ?? "")] || []).find(q => q.piece === p), x = p.x + p.w / 2, y = p.y + p.h / 2, d = DK[p.deck ?? 0];
    if (p.as === "pad" && e) { const [b, s] = e.firstChild.children, lit = e.classList.contains("lit"); words.push([b.textContent, x, y - 5, 13, lit ? "#0b0805" : ink, 600, p.w - 10], [s.textContent, x, y + 11, 10, lit ? "#0b0805" : dim, 400, p.w - 10]); }
    else if (p.as === "modes") Object.keys(PADS).forEach((k, i) => words.push([{ cue: "Cues", loop: "Loops", jump: "Jumps", stems: "Stems", fx: "Effects", shots: "Shots" }[k], p.x + p.w / 6 * (i + .5), y, 11, d.pads === k ? "#0b0805" : dim, 600, 60]));
    else if (p.as === "knob") words.push([p.label || "", x, p.y + p.h + 7, 10, dim, 400, 60]); else if (p.as === "dream") words.push([e && $("span", e).textContent || "", x, p.y + p.h + 9, 11, ink, 600, 100]);
    else if (p.as === "round" || p.as === "button") words.push([p.label || "", x, y, p.as === "round" ? 14 : 12, e && e.classList.contains("on") || p.do === "play" && d.row ? "#0b0805" : ink, 600, p.w - 6]);
  }
  words.push(["FruityLang", 500, 397, 9, "#8d8577", 400, 170]); const key = JSON.stringify(words); if (key === SD.key) return; SD.key = key; const k = 2, cv = SD.ink || (SD.ink = document.createElement("canvas")); cv.width = 1060 * k; cv.height = 428 * k; const g = cv.getContext("2d"); g.setTransform(k, 0, 0, k, 30 * k, 18 * k); g.textAlign = "center"; g.textBaseline = "middle";
  for (const [t, x, y, size, c, w, room] of words) { g.font = `${w} ${size}px Bahnschrift, 'Segoe UI', sans-serif`; g.fillStyle = c; g.fillText(t, x, y, Math.max(12, room)); }
  const gl = SP.gl; gl.bindTexture(gl.TEXTURE_2D, SD.G.ink); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, cv); gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, false); gl.generateMipmap(gl.TEXTURE_2D);
}

// ── the songs, as light ──────────────────────────────────────────────────
/** The light desk: it knows the part of the song, the bar and the beat, and plays the lamps to them.
 *  Slow and wide while it rests, closing in and rising as it builds, a new shape on every other
 *  beat when it drops. Nothing flashes: a lamp swells with its beat and fades, never more than about
 *  three times a second (WCAG 2.3.1). */
function sdLights(ms, dt) {
  const m = DK[SD.main], on = m && m.on && m.row, p = on && partAt(m), kind = p ? p.p.kind : "rest", beat = on ? beatAt(m) - m.row.down : ms / 1000, bar = Math.floor(beat / 4), f = ((beat % 1) + 1) % 1, T = ms / 1000, done = p ? p.done : 0, out = [], [A, B] = SD.pal, calm = still.matches, hot = /drop|chorus/.test(kind), build = kind === "build", low = /break|intro|outro|rest/.test(kind);
  SD.pulse = ((beat % 64) + 64) % 64; SD.joy += ((on ? (hot ? 1 : build ? .35 + done * .6 : low ? .22 : .5) : .08) - SD.joy) * Math.min(1, dt * 1.6); SD.cue = hot ? 3 : build ? 2 : low ? 0 : 1;
  // the last beat before a drop is dark. Nothing makes a drop larger
  const next = p && p.next && /drop|chorus/.test(p.next.kind) && !hot && p.left <= 1.02; SD.gone += ((next ? 1 : 0) - SD.gone) * Math.min(1, dt * (next ? 14 : 9)); if (hot && SD.part !== `${m.id}${p.p.bar}` && SD.part !== undefined && done < .1) SD.jet = calm ? 0 : 1; SD.part = p ? `${m.id}${p.p.bar}` : ""; SD.jet = Math.max(0, SD.jet - dt * .42);
  if (ms - (SD.kept || 0) > 62) { SD.kept = ms; SD.past.unshift([SD.lo, SD.mid, SD.hi]); SD.past.length = 8; } for (let i = 0; i < 8; i++) SD.past[i] = SD.past[i] || [0, 0, 0]; SD.past[0] = [SD.lo, SD.mid, SD.hi];
  const rnd = (a, b) => { const x = Math.sin(a * 127.1 + b * 311.7) * 43758.5453; return x - Math.floor(x); }, swell = Math.exp(-f * 2.6), day = SD.rise, fast = 60 / (m && on ? bpmNow(m) : 120) < .36;
  const lamp = (id, x, y, z, a, b, len, wide, col, light, quick) => {   // each lamp has a motor: it goes to where it is sent, it doesn't jump
    let s = SD.lamps.get(id); if (!s) SD.lamps.set(id, s = { a, b, l: 0 }); const k = 1 - Math.exp(-dt * quick * (calm ? .3 : 1)); s.a += (a - s.a) * k; s.b += (b - s.b) * k; s.l += (light - s.l) * Math.min(1, dt * (light > s.l ? 14 : 5)); if (s.l < .01) return; const q = [Math.sin(s.a), -Math.cos(s.a) * Math.cos(s.b), -Math.cos(s.a) * Math.sin(s.b)], l = s.l * day * (1 - SD.gone * .96); out.push(x, y, z, wide, q[0], q[1] * (y < 0 ? -1 : 1), q[2], len, ...col, l); if (wide > .1) { out.push(x, y, z, .14 + l * .16, 0, 0, 0, -1, ...col, l * 1.1); if (y > 0) out.push(x, -2 - y, z, wide * 1.3, q[0], -q[1], q[2], len, ...col, l * .2); }  // and its twin in the floor
  };
  const shape = hot ? (bar >> 2) % 3 : build ? 3 : low ? 4 : 5 + (bar >> 3) % 2, step = Math.floor(beat / 2), heads = [[-2.4, 10, 2.15, 4.3], [-6.2, 8, 3, 5.4]];
  heads.forEach(([z, n, y, half], row) => { for (let i = 0; i < n; i++) {
    const u = i / (n - 1) * 2 - 1, side = Math.sign(u), mir = Math.abs(u), x = u * half; let a, b = .35, l, q = 4;
    if (shape === 0) { a = side * (.15 + 1.05 * rnd(step, Math.round(mir * 9) + row)); b = .7 * rnd(step + 5, row) - .1; q = 11; l = .4 + .75 * swell * ((Math.floor(beat) + i) % 2 ? .45 : 1); }                                   // a new figure every two beats
    else if (shape === 1) { a = u * (1.15 + .35 * Math.sin(beat * Math.PI / 4)); b = .15 + .35 * Math.sin(beat * Math.PI / 8 + row); q = 7; l = .5 + .6 * swell; }                                                                      // a fan that breathes
    else if (shape === 2) { a = (i % 2 ? 1 : -1) * (.25 + .6 * Math.abs(Math.sin(beat * Math.PI / 8))); b = .25; q = 8; l = .45 + .7 * swell * (((Math.floor(beat) >> 1) + i) % 2 ? .4 : 1); }                                          // crossing swords
    else if (shape === 3) { a = Math.atan2(-x * (.35 + done * .65), y + .6) + .1 * Math.sin(beat * Math.PI * (1 + done)); b = .5 - done * .9; q = 6; l = .22 + done * .65 * (.55 + .45 * swell); }                                    // closing in, and up towards you
    else if (shape === 4) { a = .75 * Math.sin(T * .23 + u * 1.7 + row); b = .3 + .25 * Math.sin(T * .17 + i); q = 1.5; l = (i + row) % 2 ? .1 : .34 + .15 * SD.mid; }                                                                 // rest: a few, slowly
    else if (shape === 5) { a = .7 * Math.sin(beat * Math.PI / 8 + u * .9); b = .3; l = .3 + .5 * SD.mid + .3 * swell * ((Math.floor(beat) + i) % 4 === 0 ? 1 : 0); }                                                                    // a wave along the bar
    else { a = u * .5 + .45 * Math.sin(beat * Math.PI / 4 + row * Math.PI); b = .2 + .2 * Math.sin(beat * Math.PI / 8); l = ((Math.floor(beat) + i) % 2 ? .2 : .32 + .55 * swell) + SD.mid * .2; }                                       // one, then the other
    if (fast) l *= .8; lamp(`h${row}${i}`, x, y, z, a, b, 8.5, .2, (shape < 3 ? (i + step) % 2 : row ? i % 2 : 1 - (i % 2)) ? A : B, l * (row ? 1.15 : 1) * (.55 + .45 * SD.heat), q);
  } });
  for (let i = 0; i < 6; i++) { const u = i / 5 * 2 - 1, up = hot || build ? .5 + .4 * swell : .16; lamp(`f${i}`, u * 5, -.9, -8.6, u * -.35 + .4 * Math.sin(beat * Math.PI / 8 + i), -.12, 7, .17, i % 2 ? B : A, on ? up * .6 : .06, 5); }   // from the floor, behind the crowd
  const ray = on ? (hot ? .55 + .45 * SD.hi : build ? done * done * .7 : 0) : 0; for (let g = 0; g < 2; g++) for (let i = 0; i < 11; i++) { const s = g ? 1 : -1, u = i / 10 * 2 - 1, open = hot ? .75 + .2 * Math.sin(beat * Math.PI / 4) : .2 + done * .5; lamp(`l${g}${i}`, s * 3.4, 1.75, -9.5, -s * (.25 + .25 * Math.sin(beat * Math.PI / 8)) + u * open, -1.12 + .16 * Math.sin(beat * Math.PI / 4 + g * 2 + i * .2), 15, .02, g ? [.35, 1, .55] : [.95, .3, .95], ray * ((i + Math.floor(beat)) % 3 ? .5 : .95), 9); }   // lasers, over your head
  return new Float32Array(out);
}
/** A song in two pictures: how loud its three bands are, and the colours of its parts and where
 *  it sings. The shader reads them, so nothing is sent while it plays. */
function sdSong(d) {
  if (d.row && d.row.live && d.wave) return sdLive(d); const gl = SP.gl, had = SD.tex[d.n], key = d.row && d.wave && d.beats ? `${d.id}|${d.beats.length}|${d.row.down}|${(d.row.phrases || []).length}` : ""; if (had && had.key === key && had.gl === gl && had.wave === d.wave) return had.n ? had : null;
  if (had && had.gl === gl) for (const t of had.t || []) gl.deleteTexture(t); if (!key) { SD.tex[d.n] = { key, gl, n: 0, wave: d.wave }; return null; }
  const W = d.wave, N = Math.floor(W.length / 6), H = Math.ceil(N / 1024), a = new Uint8Array(1024 * H * 4), b = new Uint8Array(1024 * H * 4), ps = d.row.phrases || []; let ph = -1, col = [0, 0, 0]; const secOf = (i) => posAt(d, d.row.down + ps[i].bar * 4) / SR;
  for (let i = 0; i < N; i++) {
    for (let k = 0; k < 3; k++) { let v = 0; v = Math.max(W[i * 6 + k] || 0, W[i * 6 + 3 + k] || 0); a[i * 4 + k] = v; } const t = i / SD_RATE; a[i * 4 + 3] = d.voice ? (d.voice[Math.floor(t * 10)] || 0) * 255 : 0;
    while (ph + 1 < ps.length && secOf(ph + 1) <= t) { ph++; col = sdHex(kindOf(ps[ph].kind)[1]).map(x => x * 255); } b[i * 4] = col[0]; b[i * 4 + 1] = col[1]; b[i * 4 + 2] = col[2]; b[i * 4 + 3] = ph >= 0 ? (ps[ph].energy || 5) * 25 : 60;
  }
  const tex = (kind, fmt, type, data) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.texImage2D(gl.TEXTURE_2D, 0, kind, 1024, H, 0, fmt, type, data); for (const [k, x] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, x); return t; };
  return (SD.tex[d.n] = { key, gl, n: N, wave: d.wave, born: performance.now(), t: [tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, a), tex(gl.RGBA8, gl.RGBA, gl.UNSIGNED_BYTE, b)] });
}
/** Live sound: its picture grows, so only the new bit of it is sent. */
function sdLive(d) {
  const gl = SP.gl, W = d.wave, cap = Math.floor(W.length / 6), H = Math.ceil(cap / 1024), key = d.id + "|" + H, N = Math.floor(d.waveN / 2); let t = SD.tex[d.n];
  if (!t || t.key !== key || t.gl !== gl) {
    if (t && t.gl === gl) for (const x of t.t || []) gl.deleteTexture(x); const c = sdHex(DCOL[d.n]).map(x => x * 255), b = new Uint8Array(1024 * H * 4); for (let i = 0; i < b.length; i += 4) { b[i] = c[0]; b[i + 1] = c[1]; b[i + 2] = c[2]; b[i + 3] = 150; }
    const tex = (data) => { const x = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, x); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1024, H, 0, gl.RGBA, gl.UNSIGNED_BYTE, data); for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.NEAREST], [gl.TEXTURE_MAG_FILTER, gl.NEAREST], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); return x; };
    t = SD.tex[d.n] = { key, gl, n: 0, up: 0, wave: W, born: performance.now(), a: new Uint8Array(1024 * H * 4), t: [null, null] }; t.t = [tex(t.a), tex(b)];
  }
  if (N > t.up) { for (let i = t.up; i < N; i++) for (let k = 0; k < 3; k++) t.a[i * 4 + k] = Math.max(W[i * 6 + k], W[i * 6 + 3 + k]); const r0 = t.up >> 10, r1 = (N - 1) >> 10; gl.bindTexture(gl.TEXTURE_2D, t.t[0]); gl.pixelStorei(gl.UNPACK_ALIGNMENT, 1); gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, r0, 1024, r1 - r0 + 1, gl.RGBA, gl.UNSIGNED_BYTE, t.a.subarray(r0 * 4096, (r1 + 1) * 4096)); t.n = t.up = N; }
  return t.n ? t : null;
}
const sdPace = () => SD.pace;
const sdJog = (n) => { const p = dpNow().parts.find(q => q.as === "jog" && q.deck === n) || { x: n ? 672 : 56, y: 6, w: 252, h: 252 }; return [p.x + p.w / 2, p.y + p.h / 2, p.w / 2]; };
// the ribbons: how far round you, how high, and how each bends. `apart`: how far the bands float from each other
const SDW = { r: 2.6, z: -.2, mid: .66, bow: .5, y: [.875, .4], half: .205, sag: .5, round: 1.32, apart: .1, fall: .7 };
/** A place on a deck's ribbon, `s` seconds before it sounds (below 0: after), `v` -1 at its foot, 1 at its top. As in the shader. */
function sdWay(n, s, v = 0, o = 0) { const y = SDW.y[n] + v * SDW.half, th = Math.max(-2.2, Math.min(2.2, s * SD.pace / SDW.r)), R = SDW.r - SDW.bow * (y - SDW.mid) ** 2 - o; return [R * Math.sin(th), y - SDW.sag * (1 - Math.cos(th)), SDW.z - R * Math.cos(th)]; }
const sdLevel = (d) => (!d.row ? 0 : Math.pow(djGet(`${d.n}.fader`), 1.6) * (1 - djClamp((d.n ? 1 - djGet("x") : djGet("x")) * 2 - 1, 0, 1)));

// ── drawing ──────────────────────────────────────────────────────────────
const SD_SEE = `
uniform vec3 eye; uniform float asp, shift;
${LK_GLSL}
vec4 see(vec3 p){ p = spin * (p - pivot) + stand; float w = eye.z - p.z; vec2 s = eye.xy * w + (p.xy - eye.xy) * eye.z; return vec4(s.x / asp + shift * w, s.y, w * 1.0202 - .2525, w); }`;
// sky and sea, in one picture: under the horizon it is the same sky, on moving water
const SD_SKY = `#version 300 es
precision highp float; in vec2 u; out vec4 o; uniform float T, asp, shift, kick, turn, lo, mid, hi, heat, calm, wish, over; uniform vec3 eye, A, B; uniform vec4 moon; uniform float ring[4]; ${LK_GLSL}
float h(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + 1.), f.x), f.y); }
float f3(vec2 p){ return n(p) * .55 + n(p * 2.1 + 7.) * .3 + n(p * 4.3 + 3.) * .15; }
float stars(vec2 p, float k){ vec2 q = p * k, i = floor(q); float r = h(i); vec2 c = vec2(h(i + 3.1), h(i + 7.7)) * .7 + .15; float d = length(fract(q) - c); return smoothstep(.09, .0, d) * step(.86, r) * (.55 + .45 * sin(T * (1. + r * 3.) + r * 90.)) * (r - .8) * 5.; }
vec3 sky(vec2 a, float soft){   // a: how far round, how far up
  float z_ = sin(a.x); vec3 c = mix(B, A, smoothstep(-.8, .8, z_ + (f3(vec2(z_ * 1.4 + T * .02, T * .03)) - .5) * .9)); float e = max(a.y, 0.);
  vec3 s = c * exp(-e * 7.5) * (.13 + heat * .2 + lo * .07) + c * exp(-e * 38.) * (.1 + lo * .16);
  float x = z_ * 2.3 + turn * 2., w = f3(vec2(x + T * .045, T * .05)), v = f3(vec2(x * 2.6 - T * .06 + w * 3., 4.)), top = .13 + w * .3 + mid * .16, foot = .05 + w * .1; // the curtains
  float sail = smoothstep(foot, foot + .06, e) * exp(-max(0., e - foot) / top * 2.6) * smoothstep(.32, .75, v) * (.5 + .5 * n(vec2(x * 22. + w * 14., T * .25))); s += mix(A, B, smoothstep(.2, .8, w)) * sail * (.22 + mid * .8 + heat * .4);
  if (soft < .5) { float t = turn, q = cos(t), z = sin(t); vec2 r = vec2(a.x * q - a.y * z, a.x * z + a.y * q); s += (stars(r, 26.) + stars(r + 5., 49.) * .7) * vec3(1., .95, .88) * smoothstep(.0, .2, e) * (.55 + hi * .5); }
  vec2 m = a - moon.xy; float R = .05, d = length(m) / R; vec3 mc = mix(vec3(1., .95, .86), c * 1.25 + .1, .35); s += mc * (exp(-d * 1.05) * (.2 + kick * .05 + moon.z * .16)) * moon.w;
  if (d < 1.) { vec2 q = m / R; float z = sqrt(1. - dot(q, q)), ph = cos(3.14159 * moon.z), lit = smoothstep(-.12, .12, q.x - ph * sqrt(max(0., 1. - q.y * q.y))), face = .72 + .28 * f3(q * 2.6 + 4.) - .2 * smoothstep(.5, .75, n(q * 3.4 + 9.)); s = mix(s, mc * face * (.55 + .45 * z) * (lit * 1.05 + .035), smoothstep(1., .96, d) * moon.w * smoothstep(-.012, .004, a.y)); }
  float hill = .012 + .05 * f3(vec2(z_ * 3.1 + 20., 2.)) * smoothstep(.05, .5, abs(z_)); s = mix(s, c * .012, smoothstep(hill + .002, hill - .002, a.y));
  if (wish > 0. && wish < 1.) { vec2 g = a - (vec2(-.55, .52) + vec2(1.05, -.2) * wish); vec2 k = normalize(vec2(1.05, -.2)); float l = dot(g, k), j = abs(dot(g, vec2(-k.y, k.x))); s += vec3(1., .96, .9) * smoothstep(-.3, 0., l) * step(l, 0.) * exp(-j * 420.) * sin(wish * 3.14159) * .8; } // a song handed over on the beat
  return s;
}
void main(){
  vec2 s = vec2((u.x * 2. - 1. - shift) * asp, u.y * 2. - 1.); vec3 d = normalize(vec3(s - eye.xy, -eye.z)) * spin, at = (eye - stand) * spin + pivot; float az = atan(d.x, -d.z), up = d.y / max(length(d.xz), .001); vec3 c;
  if (up > 0.) c = sky(vec2(az, up), 0.);
  else {
    float t = max(at.y + 1.02, .01) / max(-d.y, .0004); vec2 p = at.xz + d.xz * t; float far = exp(-t * .075); vec2 w = (vec2(n(p * 2.1 + vec2(T * .32, T * .21)), n(p * 2.3 - vec2(T * .27, -T * .3) + 9.)) - .5) + (vec2(n(p * 6.3 + T * .6), n(p * 6.7 - T * .5)) - .5) * .4; w *= (.05 + lo * .05) * calm;
    vec2 q = p - vec2(0., -.9); float l = length(q), r_ = 0.; for (int i = 0; i < 4; i++) { float x = l - ring[i] * 1.9; r_ += exp(-x * x * 26.) * exp(-ring[i] * 1.25); } { float x = l - over * 9.; r_ += exp(-x * x * 1.6) * step(.001, over) * (1. - over) * 1.4; } w += q / max(l, .1) * r_ * .045 * calm; w *= far + .12;
    vec2 a = vec2(az + w.x * 1.3, -up + abs(w.y) * 1.5 + .004); float fres = .22 + .78 * pow(1. - min(1., -up * 1.5), 3.); c = sky(a, 1.) * fres * .8 + mix(B, A, .5) * r_ * .05 * calm; c *= .92;
  }
  vec2 v = u - .5; c *= 1. - dot(v, v) * .5; float g = max(c.r, max(c.g, c.b)); o = vec4(c + (h(u * 917. + fract(T)) - .5) / 220., g * .16);
}`;
const SD_WAY = `
uniform float pace; const float R0 = ${SDW.r.toFixed(3)}, MID = ${SDW.mid.toFixed(3)}, BOW = ${SDW.bow.toFixed(3)}, Z0 = ${SDW.z.toFixed(3)}, ROUND = ${SDW.round.toFixed(3)}, HALF = ${SDW.half.toFixed(3)}, SAG = ${SDW.sag.toFixed(3)};
vec3 way(float s, float y, float o, out float th){ th = s * pace / R0; float r = R0 - BOW * (y - MID) * (y - MID) - o; return vec3(r * sin(th), y - SAG * (1. - cos(th)), Z0 - r * cos(th)); }
float ends(float th){ return 1. - smoothstep(ROUND - .45, ROUND, abs(th)); }`;
// a song, in layers: dark glass, low, middle, high; then the light that rises from it, and what falls into its wheel
const SD_LVS = `#version 300 es
precision highp float; precision highp sampler2D; layout(location=0) in vec2 g;
uniform sampler2D tw, tp; uniform float pos, speed, count, fresh, stride, layer, Y, side, T, calm; uniform vec3 much, jog; ${SD_SEE}${SD_WAY}
out vec3 vc, vb; out float vx, vs, vk;
ivec2 at(float i){ int k = int(clamp(i, 0., count - 1.)); return ivec2(k & 1023, k >> 10); }
void main(){
  float v = g.x, th; vec3 q; float back_ = ROUND * R0 / pace, first = (floor((pos - back_ * speed) * 75. / stride) + g.y) * stride, s = (first / 75. - pos) / speed, u = g.y / ${(SD_ROWS - 1).toFixed(1)};
  if (layer > 4.5) { s = -u * ${SDW.fall.toFixed(2)}; first = (pos + s * speed) * 75.; }
  float ok = step(0., first) * step(first, count - 1.); vec4 w = max(texelFetch(tw, at(first), 0), texelFetch(tw, at(first + 1.), 0)); vec3 b = min(w.rgb * much, 1.); b *= b; vk = ok; vb = b;
  if (layer < 3.5) { float o = max(0., layer - 1.) * ${SDW.apart.toFixed(3)}, hump = exp(-v * v * 5.); o += hump * (layer < .5 ? -.03 : layer < 1.5 ? b.r * .13 : layer < 2.5 ? b.g * .1 : b.b * .08); q = way(s, Y + v * HALF, o, th); vk *= ends(th); }
  else if (layer < 4.5) { float h = v * .5 + .5, tall = .1 + b.r * .5 + b.g * .3; q = way(s + sin(h * 3. + s * 1.7 + T * .7) * .05 * h * calm / pace, Y + side * (HALF * .3 + h * tall), -.07 - h * .25, th); vk *= ends(th); vx = h; }
  else { vec3 a = way(0., Y - HALF, 0., th), c = vec3(jog.x * 1.15, mix(a.y, jog.y, .45), mix(a.z, jog.z, .35)); q = mix(mix(a, c, u), mix(c, jog, u), u); q.x += v * mix(.012, .17, u * u) ; q.z += sin(u * 9. - T * 3.) * .015 * calm; vk *= smoothstep(0., .08, u) * smoothstep(1., .8, u); }
  if (layer < 4.5) { float in_ = fresh * (ROUND * R0 + .6) - .3; vk *= 1. - smoothstep(in_, in_ + .4, abs(s) * pace); } if (layer < 3.5 || layer > 4.5) vx = v; vs = s; vc = texelFetch(tp, at(first), 0).rgb; gl_Position = see(q); if (ok < .5 || layer < 4.5 && abs(th) > ROUND + .05) gl_Position = vec4(0., 0., 9., 1.);
}`;
const SD_LFS = `#version 300 es
precision highp float; precision highp sampler2D; in vec3 vc, vb; in float vx, vs, vk; out vec4 o; uniform sampler2D tw; uniform vec3 hot, warm, much; uniform float live, level, layer, glass, on, kick, la, lb, pos, speed, count, T, pace, side, calm;
vec4 song(float i){ int k = int(clamp(i, 0., count - 1.)); return texelFetch(tw, ivec2(k & 1023, k >> 10), 0); }
float h1(float n){ return fract(sin(n * 91.7) * 4375.85); } float n1(float x){ float i = floor(x), f = fract(x); f = f * f * (3. - 2. * f); return mix(h1(i), h1(i + 1.), f); }
void main(){
  float e = abs(vx), aa = max(fwidth(vx), .004); if (live > .5 && layer < 4.5 && vs > 0.) discard; if (layer < .5) { o = vec4(0., 0., 0., glass * vk * (1. - e * e * e)); return; }
  float t = pos + vs * speed, dim = (.4 + .6 * level) * vk;
  if (layer > 4.5) { float a = exp(-vx * vx * 4.5) * (.06 + vb.r * 1.1 + vb.b * .25) * on; vec3 c = mix(hot, warm, vb.g * .8 + exp(-vx * vx * 30.) * .4) * a * (.35 + .65 * level) * vk; o = vec4(c, a * .3 * vk); return; }
  if (layer > 3.5) { float ray = .35 + .65 * n1(t * 9. + 3.) * (.5 + .5 * n1(t * 31. - T * .8)), a = pow(1. - vx, 1.7) * smoothstep(0., .08, vx) * ray * (vb.r * .7 + vb.g * .5); vec3 c = mix(mix(hot, warm, .4), vc, smoothstep(.1, .9, vx)) * a * dim * (.45 + .3 * on); o = vec4(c, a * .12 * dim); return; }
  float i = t * 75. - .5, f = floor(i); vec4 w = mix(song(f), song(f + 1.), i - f); vec3 b = min(w.rgb * much, 1.); b *= b * .4 + .6; vec3 in_ = smoothstep(b * vec3(.92, .66, .4) + aa, b * vec3(.92, .66, .4) - aa, vec3(e)), c = vec3(0.); float gone = smoothstep(0., -.03, vs), flash = exp(-abs(vs) * pace * 14.) * on;
  if (layer < 1.5) { float soft = exp(-max(0., e - b.r * .92) * 7.) * b.r; c = max(hot * soft * .38, hot * (.42 + .62 * b.r) * in_.r); c += vc * (exp(-abs(vx + side * .97) * 26.) * .8 + .03 * (1. - e)); c += vec3(1., .48, .85) * w.a * exp(-abs(vx - side * .93) * 40.) * .9; if (lb > la && t > la && t < lb) c += vec3(.4, .95, .2) * (.1 + smoothstep(.93, .97, e) * .7) * step(e, .985); c += (hot + .2) * flash * (.1 + kick * .35) * (1. - e); }
  else if (layer < 2.5) c = warm * (.5 + .55 * b.g) * in_.g; else c = vec3(1., .97, .92) * (.55 + .5 * b.b) * in_.b;
  float run = fract(-vs * pace * .5 - T * .35 * calm); c *= 1. + exp(-run * 8.) * .5 * on; c *= dim * mix(1., .5, gone); o = vec4(c, clamp(max(c.r, max(c.g, c.b)) * .32 + flash * kick * .25, 0., 1.) * vk);  // light runs along it, and it glows where it sounds
}`;
// the grid: a line for each beat, over one ribbon or both. [when, from, to (how high), how thick]
const SD_AVS = `#version 300 es
precision highp float; layout(location=0) in vec2 g; layout(location=1) in vec4 a; layout(location=2) in vec4 col; ${SD_SEE}${SD_WAY}
out vec4 c; out float e; void main(){ float th; vec3 p = way(a.x, mix(a.y, a.z, g.x), .02, th); p += vec3(cos(th), 0., sin(th)) * g.y * a.w; c = col; c.a *= ends(th); e = g.y; gl_Position = see(p); }`;
const SD_AFS = `#version 300 es
precision highp float; in vec4 c; in float e; out vec4 o; void main(){ float a = 1. - e * e; o = vec4(c.rgb * c.a * a, c.a * a * .8); }`;
// the console
const SD_CVS = `#version 300 es
precision highp float; layout(location=0) in vec4 m; layout(location=1) in vec4 nn; layout(location=2) in vec4 a; layout(location=3) in vec4 b; layout(location=4) in vec4 k; layout(location=5) in vec4 q; ${SD_SEE}
uniform vec3 C; uniform float S, tc, ts, rise; out vec3 P, N; out vec2 L, U; flat out vec4 K, Q; flat out vec3 H; out float up;
void main(){   // m: corner, direction. nn: how far in, which height, normal's side and up
  float bev = min(2.6, (b.z - b.y) * .4), r = max(b.x - (nn.x > .5 ? bev : 0.), 0.); vec2 half_ = a.zw - b.x, p = nn.x > 1.5 ? vec2(0.) : m.xy * half_ + m.zw * r; float h = nn.y < .5 ? b.y : nn.y < 1.5 ? b.z - bev : b.z;
  float late = clamp(rise * 1.9 - length(a.xy - vec2(500., 196.)) * .0013, 0., 1.), pop = 1. - pow(1. - late, 3.) * cos(late * 5.); h = b.y < -1. ? h : h * pop;
  vec2 xy = a.xy + p; vec3 X = vec3(1., 0., 0.), V = vec3(0., -ts, tc), n = vec3(0., tc, ts); P = C + X * (xy.x - 500.) * S + V * (xy.y - 196.) * S + n * h * S; N = normalize(X * m.z * nn.z + V * m.w * nn.z + n * nn.w); L = p; U = xy; H = vec3(a.zw, b.x); K = vec4(k.rgb, b.w); Q = q; up = nn.w * step(1.5, nn.y); gl_Position = see(P); K.a = b.w + clamp(k.a, 0., 3.) * .1; }`;
const SD_CFS = `#version 300 es
precision highp float; in vec3 P, N; in vec2 L, U; flat in vec4 K, Q; flat in vec3 H; in float up; out vec4 o; uniform vec3 eye, A, B, dA, dB; uniform sampler2D ink; uniform float T, kick, lo; uniform vec2 lv; uniform vec2 moonAt;
float h(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + 1.), f.x), f.y); }
void main(){
  float kind = floor(K.a + .0001), glow = fract(K.a + .0001) * 10.; vec3 base = K.rgb, nn = normalize(N), v = normalize(eye - P), em = vec3(0.); float r = length(L), top = step(.75, up), rough = 26., sheen = .35; vec2 q = L / max(H.x, .001);
  float edge = min(H.x - abs(L.x), H.y - abs(L.y)); { vec2 d = abs(L) - (H.xy - H.z); edge = H.z - (length(max(d, 0.)) + min(max(d.x, d.y), 0.)); }
  if (kind < .5) { base *= .9 + .2 * n(U * .9) * top; em += mix(A, B, U.x / 1000.) * exp(-edge * .16) * top * (.05 + lo * .1); }
  else if (kind < 1.5) { vec3 c = base; float f = smoothstep(0., 3., edge); base = c * .1 + .03; em += c * glow * (.55 + .45 * smoothstep(20., 0., edge)) * (top > .5 ? 1. : .5) + c * (1. - f) * .12; }
  else if (kind < 2.5) { float R = H.x, a = atan(L.x, -L.y), t = a / 6.28319 + .5; t = fract(t + .5); float rr = r / R; base = vec3(.045, .041, .038) * (rr > .955 ? .8 + .8 * step(.5, fract(t * 90.)) : 1.); rough = 60.;
    if (top > .5) { if (Q.x > .5) { float s = t * Q.x, i = floor(s), f = fract(s), g = smoothstep(.0, .06, f) * smoothstep(1., .94, f), b = smoothstep(.852, .862, rr) * smoothstep(.925, .915, rr); em += K.rgb * b * g * (s < Q.y ? .9 + glow * .4 : .07); } if (Q.z > -.5) for (int i = 0; i < 4; i++) { float w = (float(i) - 1.5) * .15; vec2 c = vec2(sin(w), -cos(w)) * R * .8; float on = abs(float(i) - Q.z) < .5 ? 1. : 0.; em += vec3(1., .96, .9) * smoothstep(R * .02 + on * Q.w, R * .012, length(L - c)) * (on > .5 ? 1.1 : .2); } } }
  else if (kind < 3.5) { float R = H.x, z = sqrt(max(0., 1. - min(1., r * r / R / R)));
    if (Q.z > .5) { float s = sin(Q.x), c = cos(Q.x); vec2 p = vec2(L.x * c + L.y * s, -L.x * s + L.y * c) / R; float sea = smoothstep(.42, .7, n(p * 2.2 + 3.) * .65 + n(p * 5.1) * .35), pit = 0.; for (int i = 0; i < 9; i++) { float f = float(i); vec2 at = vec2(h(vec2(f, 1.3)), h(vec2(f, 7.9))) * 1.7 - .85; float k = .06 + .13 * h(vec2(f, 4.1)), d = length(p - at) / k; pit += smoothstep(1., .85, d) * -.12 + smoothstep(.14, 0., abs(d - 1.)) * .16; } vec3 face = vec3(1., .95, .85) * (.86 - sea * .24 + pit); float ph = cos(3.14159 * max(Q.y, 0.)), lit = smoothstep(-.07, .07, q.x - ph * sqrt(max(0., 1. - q.y * q.y))); base = face * .1; em += face * (.52 + .3 * z) * (lit * .95 + .05) * top; em += K.rgb * smoothstep(.9, 1., r / R) * (.4 + Q.y * .9 + glow) * top;
      float w = atan(p.x, -p.y); em += K.rgb * smoothstep(.05, .03, abs(w)) * smoothstep(.84, .88, r / R) * 2. * top; nn = normalize(mix(nn, vec3(q.x * .5, nn.y, nn.z), .4)); }
    else { base = vec3(.04) * (.8 + .4 * step(.5, fract(r / R * 9.))); rough = 80.; sheen = .8; } if (Q.w > .5) em += vec3(.08); }
  else if (kind < 4.5) { float a = (Q.x - .5) * 4.7; vec2 d = vec2(sin(a), -cos(a)); float al = dot(L, d), ac = abs(dot(L, vec2(-d.y, d.x))); base *= .8 + .25 * step(.5, fract(atan(L.x, L.y) * 4.)) * (1. - top); if (top > .5) em += vec3(1., .96, .9) * smoothstep(1.7, .8, ac) * smoothstep(H.x * .2, H.x * .3, al) * .95; em += base * glow; sheen = .7; }
  else if (kind < 5.5) { float a = atan(L.x, -L.y) / 4.7 + .5, rr = r / H.x, b = smoothstep(.8, .86, rr) * smoothstep(1., .94, rr); float from = Q.y > .5 ? min(.5, Q.x) : 0., to = Q.y > .5 ? max(.5, Q.x) : Q.x; float in_ = step(0., a) * step(a, 1.); base = vec3(.03); em += b * in_ * (K.rgb * step(from - .012, a) * step(a, to + .012) * glow + .07); }
  else if (kind < 6.5) { base = vec3(.012); if (Q.x > .5 && Q.x < 1.5) { float y = .5 - L.y / (H.y * 2.); em += mix(vec3(.35, 1., .3), vec3(1., .5, .15), smoothstep(.6, .95, y)) * step(y, glow) * .9; } if (Q.x > 1.5) em += K.rgb * smoothstep(3., 1., abs(L.y)) * .9; }
  else if (kind < 7.5) { float l = Q.x > 1.5 ? abs(L.x) : abs(L.y); if (top > .5) em += (Q.x > .5 && Q.x < 1.5 ? vec3(Q.z, .7, Q.w) : vec3(1., .96, .9)) * smoothstep(1.9, .9, l) * (.85 + glow); base *= 1. + .5 * step(.5, fract(l * .22)); em += base * glow; sheen = .7; }
  else if (kind < 8.5) { float w = n(L * .06 + vec2(T * .3, -T * .2)) + n(L * .11 - T * .25) * .5; vec3 c = mix(A, B, smoothstep(.4, 1.1, w)); em += mix(K.rgb, c, .45) * glow * (.35 + .8 * w) * smoothstep(H.x, H.x * .7, r); vec2 m = L - vec2(-1.5, 0.); float cr = smoothstep(14.5, 13.5, length(m)) * smoothstep(12.2, 13.2, length(m - vec2(6., -4.))); em += vec3(1., .97, .92) * cr * top * .9; base = K.rgb * .08; }
  else { vec3 c = base; base = c * .12 + .02; float rr = r / H.x; em += c * glow * (.6 + .5 * smoothstep(.55, 1., rr)); em += c * smoothstep(.12, 0., abs(rr - .9)) * .14; }
  vec4 t = texture(ink, vec2((U.x + 30.) / 1060., (U.y + 18.) / 428.));
  vec3 l1 = normalize(vec3(moonAt.x * 2.2, 1.15, -1.)), l2 = normalize(vec3(-1.2, .8, .3)), l3 = normalize(vec3(1.2, .8, .3)); vec3 m = mix(A, vec3(1., .95, .88), .6); vec3 lit = base * (.42 + m * max(dot(nn, l1), 0.) * 1.5 + dA * max(dot(nn, l2), 0.) * (.35 + lv.x * .9) + dB * max(dot(nn, l3), 0.) * (.35 + lv.y * .9));
  vec3 sp = m * pow(max(dot(nn, normalize(l1 + v)), 0.), rough) * 1.1 + dA * pow(max(dot(nn, normalize(l2 + v)), 0.), rough) * (.2 + lv.x) + dB * pow(max(dot(nn, normalize(l3 + v)), 0.), rough) * (.2 + lv.y); lit += sp * sheen; float fr = pow(1. - max(dot(nn, v), 0.), 4.); lit += mix(A, B, .5) * fr * .25; vec3 c = lit + em;
  if (top > .5 && kind != 3. ) c = c * (1. - t.a) + t.rgb * .82; float g = max(em.r, max(em.g, em.b)); o = vec4(c, clamp(g * .62 * (1. - t.a * top), 0., 1.)); }`;
// the rave: a dark, empty hall with a floor like black water. Arches of pixels the music runs through,
// tubes of light on winches that rise and fall with the beat, and jets of fog when it drops. The
// beams and lasers are drawn over it, and the light desk (sdLights) plays all of it
const SD_RAVE = `#version 300 es
precision highp float; in vec2 u; out vec4 o; uniform float T, asp, shift, kick, turn, lo, mid, hi, heat, calm, over, H, beat, jet, joy, cue, gone; uniform vec3 eye, A, B; uniform vec3 past[8]; ${LK_GLSL}
float h(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + 1.), f.x), f.y); }
float f3(vec2 p){ return n(p) * .55 + n(p * 2.1 + 7.) * .3 + n(p * 4.3 + 3.) * .15; }
void main(){
  vec2 s = vec2((u.x * 2. - 1. - shift) * asp, u.y * 2. - 1.); vec3 d = normalize(vec3(s - eye.xy, -eye.z)) * spin, at = (eye - stand) * spin + pivot; if (d.z > -.02) d.z = -.02 - abs(d.z); float az = d.x / -d.z, up = d.y / -d.z, wet = 0., deep = 0.;
  if (d.y < 0.) { float t = (at.y + 1.) / -d.y; vec3 q = at + d * t; wet = 1.; deep = t; vec2 w = (vec2(n(q.xz * vec2(2.2, .9) + T * .1), n(q.xz * vec2(9., 2.) - T * .06)) - .5) * vec2(.018, .02) * calm; d.y = -d.y; d.xy += w * min(1., t * .14); at.y = -2. - at.y; }   // the floor gives it all back, a little unsteady
  float U = abs(up), fog = f3(vec2(az * 2.4 + T * .04, up * 3.2 - T * .03)), pow_ = 1. - gone; vec3 deepA = A * A, deepB = B * B, c = mix(deepB, deepA, smoothstep(-.5, .5, az + fog * .5 - .25)) * fog * fog * (.02 + heat * .05 + mid * .08) * exp(-U * 3.) * pow_;
  for (int i = 0; i < 5; i++) {   // the arches, the last one first
    float k = float(4 - i), z = -4.6 - k * 2.7, t = (z - at.z) / d.z; vec2 p = at.xy + d.xy * t; p.y += 1.; float R = 3.1, side_ = p.y < .9 ? abs(p.x) : length(vec2(p.x, p.y - .9)), gap = abs(side_ - R), in_ = abs(side_ - R + .16), a = p.y < .9 ? p.y * .28 : .25 + (atan(p.y - .9, abs(p.x)) / 1.5708) * .75; // how far along: 0 at its foot, 1 at the top
    vec3 L = past[int(min(7., k * 1.5))]; float cells = 44., cell = fract(a * cells), id = floor(a * cells) / cells, tile = smoothstep(.0, .2, cell) * smoothstep(1., .8, cell), px = t * 2. / (3. * H), q = beat * .5 - k * .125, lit;
    if (cue < .5) lit = exp(-pow((id - fract(q * .5)) * 7., 2.)) * .7 * (.4 + L.x);                                     // rest: one soft light climbs each arch
    else if (cue < 1.5) lit = smoothstep(id - .015, id + .03, L.x * 1.02) * (.35 + .65 * id);                          // groove: the bass climbs them, one after the other
    else if (cue < 2.5) lit = step(fract(id * 6. - beat * (1. + joy)), .3) * (.25 + joy * .75);                          // build: dashes that run faster
    else lit = max(step(fract(id * 3. + (mod(k, 2.) - .5) * beat), .34) * (.3 + .7 * exp(-fract(beat) * 2.4)), smoothstep(.12, .0, abs(id - L.x)) * .9);   // drop: they turn against each other
    lit = lit * pow_ + L.z * step(.93, h(vec2(id * 91., floor(beat * 2.) + k))) * .5 * pow_ + .012; float sweep = exp(-pow((k - (over * 8. - 1.5)), 2.) * 1.6) * step(.001, over); lit += sweep * .55; if (p.y < 0.) lit = 0.;
    vec3 ink = mix(mod(k, 2.) < .5 ? A : B, vec3(1., .96, .9), smoothstep(.7, 1.3, lit) * .35); float far = exp(-k * .2); c += ink * (smoothstep(.028 + px, .02 - px, gap) * tile * lit * 1.25 + smoothstep(.01 + px, .003, in_) * (.03 + lit * .35) + exp(-gap * 5.) * lit * .11) * far;
  }
  for (int i = 0; i < 4; i++) {   // the tubes, on winches: a wave that goes through them with the bar
    float k = float(3 - i), z = -3.9 - k * 1.7, t = (z - at.z) / d.z, w = .44; vec2 p = at.xy + d.xy * t; float cx = floor(p.x / w) + .5, x = cx * w; if (abs(x) > 2.75) continue; float ph = beat * .3927, y0 = 1.55 + (sin(x * 1.5 + ph + k * .8) * .22 + cos(x * .8 - ph * .5 + k) * .16) * calm * (.35 + joy * .65) - smoothstep(0., 1., joy) * .12, half_ = .27, dx = abs(p.x - x), dy = p.y - y0, px = t * 2. / (3. * H);
    float v = clamp(dy / half_ * .5 + .5, 0., 1.), bit = smoothstep(.0, .25, fract(v * 9.)) * smoothstep(1., .75, fract(v * 9.)), turnOf = mod(cx + k * 2. + floor(beat), 4.), run = exp(-fract(v * .8 - beat * .5 + abs(cx) * .11) * 5.), lit = (.06 + run * (.3 + mid * .8) + (turnOf < 1. ? exp(-fract(beat) * 3.) * joy * .8 : 0.)) * pow_ + .01;
    float m = smoothstep(half_ + px, half_ - px, abs(dy)); vec3 ink = mix(A, B, .5 + .5 * sin(x * 1.1 + k + beat * .1)); c += ink * (smoothstep(.011 + px, .004, dx) * m * bit * lit * 1.5 + exp(-dx * 34.) * exp(-max(0., abs(dy) - half_) * 18.) * lit * .16) * exp(-k * .22); c += vec3(.02) * smoothstep(.002 + px, .001, dx) * step(half_, dy) * .6;   // and the wire it hangs on
  }
  if (jet > .003) for (int i = 0; i < 4; i++) { float x0 = (float(i) - 1.5) * 1.75, t = (-5.2 - at.z) / d.z; vec2 p = at.xy + d.xy * t; float y = p.y + 1., go = (1. - jet) * 7.5, wide = .05 + y * .17, m = exp(-pow((p.x - x0 + (f3(vec2(y * 2. - T * 4., x0)) - .5) * y * .35) / wide, 2.)) * smoothstep(go, go - 1.6, y) * step(0., y); c += mix(A, B, float(i) / 3.) * m * jet * (.3 + .7 * f3(vec2(p.x * 5., y * 3. - T * 7.))) * .55; }
  if (wet > .5) c *= .34 * exp(-deep * .025); vec2 v = u - .5; c *= 1. - dot(v, v) * .8; float g = max(c.r, max(c.g, c.b)); o = vec4(c + (h(u * 917. + fract(T)) - .5) / 220., g * .26);
}`;
// zen: only stars. Each of them listens to one part of the sound, and swells with it, barely
const SD_ZEN = `#version 300 es
precision highp float; in vec2 u; out vec4 o; uniform float T, asp, shift, kick, turn, lo, mid, hi, heat, calm, over, wish; uniform vec3 eye, A, B; uniform vec4 moon; ${LK_GLSL}
vec3 h3(vec3 p){ p = fract(p * vec3(.1031, .1030, .0973)); p += dot(p, p.yxz + 33.33); return fract((p.xxy + p.yxx) * p.zyx); }
float n(vec3 p){ vec3 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); vec2 e = vec2(0, 1); return mix(mix(mix(h3(i).x, h3(i + e.yxx).x, f.x), mix(h3(i + e.xyx).x, h3(i + e.yyx).x, f.x), f.y), mix(mix(h3(i + e.xxy).x, h3(i + e.yxy).x, f.x), mix(h3(i + e.xyy).x, h3(i + 1.).x, f.x), f.y), f.z); }
float f4(vec3 p){ return n(p) * .5 + n(p * 2.03 + 5.) * .26 + n(p * 4.1 + 9.) * .15 + n(p * 8.3 + 2.) * .09; }
vec3 stars(vec3 d, float k, float many, float big, float wave){ vec3 p = d * k, i = floor(p), r = h3(i + k), at = normalize(i + .25 + .5 * r); float q = length(d - at) * k, on = step(1. - many, r.y), ear = r.z < .4 ? lo : r.z < .75 ? mid : hi, tw = .72 + .28 * sin(T * (.4 + r.x * 1.3) + r.z * 40.), m = pow(r.x, 5.); vec3 tint = mix(mix(vec3(.72, .82, 1.), vec3(1., .86, .7), r.z), mix(A, B, r.x), .28); return tint * on * (exp(-q * q * 900. / big) * (.35 + m * 2.2) + exp(-q * 26.) * m * .18) * tw * (.8 + ear * .55 + wave); }
void main(){
  vec2 s = vec2((u.x * 2. - 1. - shift) * asp, u.y * 2. - 1.); vec3 d = normalize(vec3(s - eye.xy, -eye.z)) * spin, m0 = d; float a = T * .006 * calm + turn, q = cos(a), z = sin(a); d.xy = vec2(d.x * q - d.y * z, d.x * z + d.y * q);
  float w = acos(clamp(-m0.z, -1., 1.)), wave = exp(-pow((w - over * 2.6) * 5., 2.)) * step(.001, over) * (1. - over) * 1.6;   // a song handed over: one soft wave goes out through the stars
  vec3 N = normalize(vec3(.42, .86, .22)); float b = dot(d, N), band = exp(-b * b * 11.), cloud = f4(d * 3.1 + vec3(0., 0., T * .008)), dust = smoothstep(.42, .7, f4(d * 5.3 + 3.)), river = band * (.25 + cloud * 1.25) * (1. - dust * .72);
  vec3 cold = vec3(.34, .42, .72), c = mix(cold, mix(B, A, smoothstep(.3, .7, cloud)), .5) * river * river * (.2 + lo * .05 + heat * .035); c += mix(B, A, .3) * pow(cloud, 3.) * .085 * (1. + mid * .5) + vec3(.004, .005, .011);
  c += stars(d, 16., .5, 2.2, wave) + stars(d.zxy, 31., .55, 1.7, wave) * .75 + stars(d.yzx, 58., .5 + band * .4, 1.5, wave) * .5 * (.6 + band); c += mix(A, B, .5) * wave * .012;
  vec2 g = vec2(atan(m0.x, -m0.z), m0.y / max(length(m0.xz), .001)) - moon.xy; float R = .04, l = length(g) / R; vec3 mc = mix(vec3(1., .95, .86), A, .25); c += mc * exp(-l * 1.3) * (.09 + moon.z * .07 + lo * .025) * moon.w; if (l < 1.) { vec2 e = g / R; float y = sqrt(1. - dot(e, e)), ph = cos(3.14159 * moon.z), lit = smoothstep(-.12, .12, e.x - ph * sqrt(max(0., 1. - e.y * e.y))); c = mix(c, mc * (.5 + .4 * y) * (.75 + .3 * n(vec3(e * 3., 1.))) * (lit + .03), smoothstep(1., .95, l) * moon.w); }
  if (wish > 0. && wish < 1.) { vec2 at = vec2(atan(m0.x, -m0.z), m0.y) - (vec2(-.6, .34) + vec2(1.1, -.16) * wish), k = normalize(vec2(1.1, -.16)); float e = dot(at, k); c += vec3(1., .96, .9) * smoothstep(-.26, 0., e) * step(e, 0.) * exp(-abs(dot(at, vec2(-k.y, k.x))) * 480.) * sin(wish * 3.14159) * .6; }
  float v = max(c.r, max(c.g, c.b)); o = vec4(c + (h3(vec3(u * 917., fract(T))).x - .5) / 255., v * .2);
}`;
// the lamps: beams, lasers, and the glare of the lamp itself. [where, how wide at the end] [which way, how long] [colour, light]
const SD_BVS = `#version 300 es
precision highp float; layout(location=0) in vec2 g; layout(location=1) in vec4 a; layout(location=2) in vec4 b; layout(location=3) in vec4 k; ${SD_SEE}
out vec4 c; out vec2 q; out float len_; flat out float kind; void main(){
  vec3 p = spin * (a.xyz - pivot) + stand; c = k; kind = b.w; len_ = b.w; if (b.w < 0.) { float r = a.w; vec3 v = p + vec3((g.x * 2. - 1.) * r, g.y * r, 0.); q = vec2(g.x * 2. - 1., g.y); float w = eye.z - v.z; vec2 s = eye.xy * w + (v.xy - eye.xy) * eye.z; gl_Position = vec4(s.x / asp + shift * w, s.y, w * 1.0202 - .2525, w); return; }
  vec3 to = p + spin * b.xyz * b.w; float w0 = eye.z - p.z, w1 = eye.z - to.z; if (w1 < .4) { to = mix(p, to, (w0 - .4) / (w0 - w1)); w1 = .4; } vec2 A = eye.xy * w0 + (p.xy - eye.xy) * eye.z, B = eye.xy * w1 + (to.xy - eye.xy) * eye.z, d = normalize(B / w1 - A / w0 + 1e-5), n = vec2(-d.y, d.x); float w = mix(w0, w1, g.x), r = mix(.018 + a.w * .05, a.w, g.x); vec2 s = mix(A, B, g.x) + n * g.y * r * eye.z; q = g; gl_Position = vec4(s.x / asp + shift * w, s.y, w * 1.0202 - .2525, w); }`;
const SD_BFS = `#version 300 es
precision highp float; in vec4 c; in vec2 q; in float len_; flat in float kind; out vec4 o; uniform float T;
float h(vec2 p){ p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + 1.), f.x), f.y); }
void main(){ float a; if (kind < 0.) { float d = length(q); a = exp(-d * d * 16.) * 1.6 + exp(-d * 4.5) * .35; a *= smoothstep(1., .6, d); a += exp(-abs(q.y) * 60.) * exp(-abs(q.x) * 4.) * .35; } else { float e = 1. - q.y * q.y; a = e * e * (.25 + .75 * exp(-q.x * 2.4)) * (1. - q.x) * (.45 + .75 * n(vec2(q.x * len_ * 1.4 - T * .5, q.y * 1.6 + T * .2 + len_ * 3.))) + exp(-q.y * q.y * 40.) * (1. - q.x) * .3; }
  vec3 l = mix(c.rgb, vec3(1., .97, .93), kind < 0. ? .5 : .28 * exp(-q.x * 5.)) * a * c.a; o = vec4(l, clamp(a * c.a * .3, 0., 1.)); }`;
// lanterns: a slow drift of lights over the water, brighter with the hats
const SD_DVS = `#version 300 es
precision highp float; ${SD_SEE} uniform float T, hi, H, turn, calm, kick; out float b, k; float h(float n){ return fract(sin(n * 127.1) * 43758.5453); }
void main(){ float i = float(gl_VertexID), s = h(i + .3); vec3 p = vec3((fract(h(i) + turn * .12 + T * .0022 * (s - .5)) - .5), fract(h(i + 9.) + T * (.004 + .008 * s) * calm), -.4 - h(i + 4.) * h(i + 4.) * 10.); p.x *= 3.2 * asp * (1. + -p.z * .32); p.y = -1. + p.y * (2.1 + -p.z * .22); p.x += sin(T * .4 * (.5 + s) + i) * .07 * calm; gl_Position = see(p); float w = eye.z - p.z, sz = h(i + 6.); gl_PointSize = clamp((.004 + sz * sz * sz * .022) * H * 1.5 / w * (1. + kick * .12), 1.2, 60.); float y = (p.y + 1.) / (2.1 + -p.z * .22); b = (.12 + .5 * sz) * (.4 + hi * 1.1) * smoothstep(0., .12, y) * smoothstep(1., .75, y) * exp(p.z * .1); k = h(i + 2.); }`;
const SD_DFS = `#version 300 es
precision highp float; in float b, k; out vec4 o; uniform vec3 A, B; void main(){ float d = length(gl_PointCoord - .5) * 2., a = exp(-d * d * 4.5) * smoothstep(1., .7, d); vec3 c = mix(mix(A, B, k), vec3(1., .9, .75), .45); o = vec4(c * a * b, a * b * .8); }`;

function sdStart() {
  const gl = SP.gl; if (SD.G && SD.G.gl === gl) return true; const G = { gl };
  try { G.sky = SP.make(SP_QUAD, SD_SKY); G.rave = SP.make(SP_QUAD, SD_RAVE); G.zen = SP.make(SP_QUAD, SD_ZEN); G.beam = SP.make(SD_BVS, SD_BFS); G.lane = SP.make(SD_LVS, SD_LFS); G.arch = SP.make(SD_AVS, SD_AFS); G.body = SP.make(SD_CVS, SD_CFS); G.dust = SP.make(SD_DVS, SD_DFS); } catch (e) { console.error(e); return false; }
  const vao = (fill) => { const v = gl.createVertexArray(); gl.bindVertexArray(v); const r = fill(); return { v, ...r }; }, buf = (data, use = gl.STATIC_DRAW) => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, data, use); return b; }, at = (i, n, stride, off, each = 0) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, n, gl.FLOAT, false, stride * 4, off * 4); if (each) gl.vertexAttribDivisor(i, 1); };
  G.rug = vao(() => {  // a song's cloth: cuts across it, rows along it
    const v = [], ix = []; for (let y = 0; y < SD_ROWS; y++) for (let x = 0; x < SD_CUTS; x++) { const u = x / (SD_CUTS - 1) * 2 - 1; v.push(Math.sign(u) * Math.pow(Math.abs(u), 1.35), y); } for (let y = 0; y < SD_ROWS - 1; y++) for (let x = 0; x < SD_CUTS - 1; x++) { const a = y * SD_CUTS + x, b = a + SD_CUTS; ix.push(a, a + 1, b, a + 1, b + 1, b); }
    buf(new Float32Array(v)); at(0, 2, 2, 0); const e = gl.createBuffer(); gl.bindBuffer(gl.ELEMENT_ARRAY_BUFFER, e); gl.bufferData(gl.ELEMENT_ARRAY_BUFFER, new Uint16Array(ix), gl.STATIC_DRAW); return { n: ix.length }; });
  G.bow = vao(() => { const v = []; for (const [a, b] of [[0, -1], [0, 1], [1, -1], [1, -1], [0, 1], [1, 1]]) v.push(a, b); buf(new Float32Array(v)); at(0, 2, 2, 0); const b = buf(new Float32Array(8), gl.DYNAMIC_DRAW); at(1, 4, 8, 0, 1); at(2, 4, 8, 4, 1); return { n: v.length / 2, b }; });
  G.block = vao(() => {  // every piece: a slab with round corners and a soft edge; as round as you like
    const ring = []; for (let q = 0; q < 4; q++) for (let i = 0; i <= 14; i++) { const a = (q + i / 14) * Math.PI / 2; ring.push([[1, -1, -1, 1][q], [1, 1, -1, -1][q], Math.cos(a), Math.sin(a)]); }
    const v = [], P = (c, inn, h, s, u) => v.push(...c, inn, h, s, u); for (let i = 0; i < ring.length; i++) { const a = ring[i], b = ring[(i + 1) % ring.length]; for (const [lo, hi] of [[[0, 0, 1, 0], [0, 1, 1, 0]], [[0, 1, .85, .5], [1, 2, .3, .72]]]) for (const [c, l] of [[a, lo], [b, lo], [b, hi], [a, lo], [b, hi], [a, hi]]) P(c, ...l); P(a, 1, 2, 0, 1); P(b, 1, 2, 0, 1); P(a, 2, 2, 0, 1); P(b, 0, 0, 0, -1); P(a, 0, 0, 0, -1); P(a, 2, 0, 0, -1); }
    buf(new Float32Array(v)); at(0, 4, 8, 0); at(1, 4, 8, 4); const b = buf(new Float32Array(16), gl.DYNAMIC_DRAW); for (let i = 0; i < 4; i++) at(2 + i, 4, 16, i * 4, 1); return { n: v.length / 8, b }; });
  G.ray = vao(() => { buf(new Float32Array([0, -1, 0, 1, 1, -1, 1, -1, 0, 1, 1, 1])); at(0, 2, 2, 0); const b = buf(new Float32Array(12), gl.DYNAMIC_DRAW); for (let i = 0; i < 3; i++) at(1 + i, 4, 12, i * 4, 1); return { n: 6, b }; });
  G.ink = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, G.ink); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array(4)); gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR); for (const k of [gl.TEXTURE_WRAP_S, gl.TEXTURE_WRAP_T]) gl.texParameteri(gl.TEXTURE_2D, k, gl.CLAMP_TO_EDGE); const any = gl.getExtension("EXT_texture_filter_anisotropic"); if (any) gl.texParameteri(gl.TEXTURE_2D, any.TEXTURE_MAX_ANISOTROPY_EXT, 8);
  gl.bindVertexArray(null); SD.G = G; SD.key = ""; return true;
}
/** The lines on both songs: beats, bars, where a part begins, hot cues, and now. Both decks' beats on
 *  one grid: the lead's go on, thin, over the other song, so a glance says how far off it is. */
function sdLines() {
  const out = [], end = SDW.round * SDW.r / SD.pace, both = DK.every(d => d.row && d.beats), one = both && SD.close < .025, green = [.65, .94, .31], lead = DJ.lead === 1 ? 1 : 0, foot = (n) => SDW.y[n] - SDW.half, head = (n) => SDW.y[n] + SDW.half; SD.signs = [];
  for (const d of DK) {
    if (!d.row || !d.beats) continue; const v = d.speed || 1, n = d.n, a = foot(n), z = head(n), dim = (.4 + .6 * SD.lv[n]) * Math.min(1, SD.rise * 1.4), t = (pos) => (pos - d.est) / SR / v, now = beatAt(d), span = end / (beatSecs(d) / v) + 1, last = Math.min(d.beats.length - 1, now + span), ps = d.row.phrases || [], tint = one ? green : [1, .96, .9], few = SD.pace < .28;
    for (let b = Math.max(0, Math.ceil(now - span)); b <= last; b++) { const k = ((b - d.row.down) % 4 + 4) % 4, s = t(posAt(d, b)); if (few && k) continue; const old = s < 0 ? .5 : 1; out.push(s, k ? a + .05 : a, k ? z - .05 : z, k ? .003 : .006, ...tint, (k ? .3 : .75) * dim * old); if (both && n === lead) out.push(s, n ? head(1) : foot(1), n ? head(0) : foot(0), k ? .0018 : .0035, ...tint, (k ? .15 : .32) * dim * old); }
    ps.forEach((p) => { const s = t(posAt(d, d.row.down + p.bar * 4)); if (Math.abs(s) > end) return; const [name, c] = kindOf(p.kind), old = s < 0 ? .4 : 1; out.push(s, a - .02, z + .02, .012, ...sdHex(c), 1.1 * dim * old); SD.signs.push([n, s, name, c, dim * old, 1]); });
    const q = partAt(d), next = q && q.next ? q.next.bar : null; if (next !== null) for (let k = 1; k < 17; k++) { const s = t(posAt(d, d.row.down + (next - k) * 4)); if (s > .05 && s < end && next - k > q.p.bar) SD.signs.push([n, s, String(k), "#b9b0a2", dim * .75, 0]); }
    for (const c of d.row.cues || []) if (c) { const s = t(c.at * SR), k = [...sdHex(c.color || kindOf(c.kind)[1]), .95 * dim]; if (Math.abs(s) < end) out.push(s, a, a + .07, .016, ...k, s, z - .07, z, .016, ...k); }
  }
  const k = Math.max(...SD.beat), g = one ? green : [1, .97, .92]; out.push(0, foot(1) - .05, head(0) + .05, .009 + k * .004, ...g, 1.1 + k * .9); return out;
}
function sdDraw(eye, x0, W, H, eyeIs) {
  const gl = SP.gl, f = spSize(W, H), asp = W / H, G = SD.G, C = SD.C, T = spT(), [pa, pb] = SD.pal, rings = SD.rings.map(t => T - t); while (rings.length < 4) rings.push(99); const calm = still.matches ? .3 : 1;
  gl.bindFramebuffer(gl.FRAMEBUFFER, f.ms); gl.viewport(0, 0, W, H); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.disable(gl.DEPTH_TEST);
  const use = (p) => { gl.useProgram(p.p); const u = p.u; gl.uniform3f(u.eye, eye.x, eye.y, eye.z); gl.uniform1f(u.asp, asp); gl.uniform1f(u.shift, SD.shift); lkSend(gl, u); const set = (o) => { for (const k in o) { const v = o[k]; if (u[k] === undefined) continue; typeof v === "number" ? gl.uniform1f(u[k], v) : gl[`uniform${v.length}fv`](u[k], v); } }; set({ T: T % 4000, kick: SD.kick, calm, turn: SD.turn, A: pa, B: pb, S: C.S, tc: C.c, ts: C.s, top: C.top, back: C.back, pace: sdPace(), C: [C.x, C.y, C.z] }); return set; };
  const over = Math.min(1, (performance.now() - SD.turned) / SD_OVER), day = SD.rise; const rave = SD.scene === "rave", zen = SD.scene === "zen", sky = rave ? G.rave : zen ? G.zen : G.sky; let u = use(sky); u({ lo: SD.lo, mid: SD.mid, hi: SD.hi, heat: SD.heat * day, moon: zen ? [SD.moonAt[0], SD.moonAt[1] - .012, SD.moonAt[2], SD.moonAt[3]] : SD.moonAt, wish: SD.wish, over: over < 1 ? over : 0, H, beat: SD.pulse, jet: SD.jet, joy: SD.joy, cue: SD.cue, gone: SD.gone }); if (rave) gl.uniform3fv(sky.u.past, SD.past.flat()); if (sky.u.ring) gl.uniform1fv(sky.u.ring, rings); gl.bindVertexArray(SP.none); gl.drawArrays(gl.TRIANGLES, 0, 3);
  // the console first, so that the light can pour over it
  gl.enable(gl.DEPTH_TEST); u = use(G.body); u({ rise: day, dA: sdHex(DCOL[0]), dB: sdHex(DCOL[1]), lv: [SD.lv[0] * (DK[0].on ? .4 + DK[0].glow[3] * .6 : .12), SD.lv[1] * (DK[1].on ? .4 + DK[1].glow[3] * .6 : .12)], lo: SD.lo, moonAt: rave || zen ? [0, .3] : SD.moonAt.slice(0, 2) }); gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, G.ink); gl.uniform1i(G.body.u.ink, 0); gl.bindVertexArray(G.block.v); gl.drawArraysInstanced(gl.TRIANGLES, 0, G.block.n, SD.parts.length / 16);
  gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE); gl.depthMask(false);
  if (rave && SD.rays.length) { u = use(G.beam); u({}); gl.bindVertexArray(G.ray.v); gl.bindBuffer(gl.ARRAY_BUFFER, G.ray.b); gl.bufferData(gl.ARRAY_BUFFER, SD.rays, gl.DYNAMIC_DRAW); gl.drawArraysInstanced(gl.TRIANGLES, 0, G.ray.n, SD.rays.length / 12); }
  const ways = (d) => { const [jx, jy] = sdJog(d.n), j = sdPoint(jx, jy, 24); return { jog: j, Y: SDW.y[d.n], side: d.n ? -1 : 1 }; };
  gl.bindVertexArray(G.rug.v); for (const layer of [0, 4, 5, 1, 2, 3]) {
    if (!layer) gl.blendFunc(gl.ZERO, gl.ONE_MINUS_SRC_ALPHA); else gl.blendFunc(gl.ONE, gl.ONE); gl.blendEquation(layer && layer < 4 ? gl.MAX : gl.FUNC_ADD);  // dark glass first, so that it reads against any sky
    for (const d of DK) {
      const t = SD.tex[d.n]; if (!t || !t.n) continue; u = use(G.lane); const g = (k) => Math.min(1.15, djGet(`${d.n}.${k}`) * 2), L = d.loop && d.loop.on ? d.loop : null, v = d.speed || 1; u({ ...ways(d), layer, glass: rave ? .6 : zen ? .3 : .5, pos: d.est / SR, speed: v, count: t.n, live: d.row.live && d.near && d.on ? 1 : 0, level: SD.lv[d.n], on: d.on ? 1 : .3, much: [g("low"), g("mid"), g("hi")], stride: Math.max(1, Math.ceil(SDW.round * 2 * SDW.r / SD.pace * v * 75 / (SD_ROWS - 3))), fresh: Math.min(1, (performance.now() - t.born) / (still.matches ? 1 : 1500)), hot: d.n ? [.04, .42, .82] : [.9, .27, .04], warm: d.n ? [.3, .85, 1] : [1, .62, .26], la: L ? L.a / SR : 0, lb: L ? L.b / SR : 0, kick: SD.beat[d.n] });
      t.t.forEach((x, i) => { gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, x); }); gl.uniform1i(G.lane.u.tw, 0); gl.uniform1i(G.lane.u.tp, 1); gl.drawElements(gl.TRIANGLES, G.rug.n, gl.UNSIGNED_SHORT, 0);
    }
  } gl.blendEquation(gl.FUNC_ADD); gl.blendFunc(gl.ONE, gl.ONE); gl.activeTexture(gl.TEXTURE0);
  if (SD.bows.length) { gl.bindVertexArray(G.bow.v); gl.bindBuffer(gl.ARRAY_BUFFER, G.bow.b); u = use(G.arch); u({}); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(SD.bows), gl.DYNAMIC_DRAW); gl.drawArraysInstanced(gl.TRIANGLES, 0, G.bow.n, SD.bows.length / 8); }
  u = use(G.dust); u({ hi: SD.hi, H }); gl.bindVertexArray(SP.none); gl.drawArrays(gl.POINTS, 0, 260); gl.depthMask(true); gl.disable(gl.BLEND);
  spGlow(f, x0, W, H, eyeIs);
}

// ── a picture ────────────────────────────────────────────────────────────
function sdFrame(ms) {
  const cv = $("#sp-view"), idle = SD.rise >= 1 && !CRH.on && djCalm(ms) && Math.abs(LK.mix - LK.on) < .001 && Math.abs(LK.run) < .01 && !LK.home && ms - SD.turned > SD_OVER && !SD.hands.size && ms - SP.stirred > 1500; if (idle && ms - SD.at < 44) return;
  const real = (ms - (SD.at || ms - 16)) / 1000, dt = Math.min(.05, real); SD.at = ms; if (!sdStart()) { sdGo(false); return spSay("This computer's graphics can't show the 3D decks", "", [], true); } djStep(ms, dt); SD.rise = Math.min(1, SD.rise + dt / 1.5); SD.shift += (sdShift() - SD.shift) * Math.min(1, dt * 7);
  const W = cv.clientWidth, H = cv.clientHeight; sdFeel(ms, dt); sdPlace(W, H); if (!SD.dpr) SD.dpr = Math.min(1.5, devicePixelRatio || 1); const pw = Math.round(W * SD.dpr), ph = Math.round(H * SD.dpr); if (cv.width !== pw || cv.height !== ph) { cv.width = pw; cv.height = ph; }
  for (const d of DK) sdSong(d); SD.parts = sdPieces(ms); const gl = SP.gl; gl.bindBuffer(gl.ARRAY_BUFFER, SD.G.block.b); gl.bufferData(gl.ARRAY_BUFFER, SD.parts, gl.DYNAMIC_DRAW); sdLabels(); SD.bows = sdLines(); if (SD.scene === "rave") SD.rays = sdLights(ms, dt);
  const e = headEye(ms, SP_D, W / H, SP.mouse, .5 + LK.mix), eye = SD.eye = lkStep(dt, LK.mix > .5 ? e : { ...e, y: e.y * .7 }, SD_EYE, [0, SD.C.y, SD.C.z - .35], Math.max(3.5, 5 / (W / H * (1 + SD.shift))), .5, -.04), two = CRH.stereo, half = SP_IPD / 4;
  if (two === "sbs") for (const s of [-1, 1]) sdDraw({ ...eye, x: eye.x + s * half }, s < 0 ? 0 : pw >> 1, pw >> 1, ph, 0); else if (two === "anaglyph") for (const s of [-1, 1]) sdDraw({ ...eye, x: eye.x + s * half }, 0, pw, ph, s); else sdDraw(eye, 0, pw, ph, 0);
  $("#space").classList.toggle("sbs", two === "sbs"); sdWords(W, H, eye, two, ms); sdHud(ms); if (DJ.look === "sky" && !SD.folded) djStars(ms, dt); DV.warp *= Math.exp(-dt * 1.6); $("#sd-side").style.transform = `perspective(1300px) rotateY(${(-5 - eye.x * 9).toFixed(2)}deg)`;
  if (!idle && ++SD.frames > 50 && real < .2) { SD.slow = SD.slow * .95 + real * .05; if (SD.slow > .024 && SD.dpr > .6) { SD.dpr = Math.max(.6, SD.dpr * .82); SD.slow = 0; SD.frames = 0; } }
}
/** What sounds, from the songs' own waves at this moment, as loud as each deck is up. */
function sdFeel(ms, dt) {
  SD.lv = DK.map(sdLevel); const v = [0, 0, 0]; for (const d of DK) { const i = Math.floor(d.est / SR * 150) * 3, k = d.on ? SD.lv[d.n] : 0; if (d.wave && k) for (let q = 0; q < 3; q++) v[q] = Math.max(v[q], (Math.max(d.wave[i + q] || 0, d.wave[i + q + 3] || 0) / 255) * k * Math.min(1, djGet(`${d.n}.${["low", "mid", "hi"][q]}`) * 2)); const b = d.row ? beatAt(d) : 0; SD.beat[d.n] = d.on ? Math.exp(-(((b % 1) + 1) % 1) * 5) * k : 0; if (d.on && Math.floor(b) !== d.sdBeat) { if (Math.floor(b) === (d.sdBeat ?? 0) + 1 && k > .4 && v[0] > .42) sdKick(v[0] * k); d.sdBeat = Math.floor(b); } }
  const go = (a, b, up, down) => a + (b - a) * Math.min(1, dt * (b > a ? up : down)); SD.lo = go(SD.lo, v[0], 18, 5); SD.mid = go(SD.mid, v[1], 9, 2.6); SD.hi = go(SD.hi, v[2], 20, 6); SD.kick *= Math.exp(-dt * 5); const [a, b] = DK; SD.close = a.row && b.row ? Math.abs(((beatAt(a) % 1) - (beatAt(b) % 1) + 1.5) % 1 - .5) : 1;
  // who has the floor: the louder one, once it has been for a moment
  const now = [0, 1].map(n => (DK[n].on ? SD.lv[n] : 0)), top = now[1] > now[0] ? 1 : 0; let to = SD.main; if (now[top] < .05) SD.wins = 0; else if (top !== SD.main || SD.song !== DK[top].id) { SD.wins += dt; if (now[top] > now[1 - top] * 1.6 + .04 && SD.wins > (SD.main < 0 ? .1 : 1)) to = top; } else SD.wins = 0;
  if (!SD.pal) SD.pal = SD.from = SD.to = [[.3, .26, .62], [.12, .3, .5]]; if (to !== SD.main || to >= 0 && SD.song !== DK[to].id && SD.wins > .1) sdTurn(to, ms);
  const m = DK[SD.main], p = m && m.id === SD.song && partAt(m), u = Math.min(1, (ms - SD.turned) / SD_OVER), e = u * u * (3 - 2 * u); SD.pal = SD.from.map((c, i) => c.map((x, k) => x + (SD.to[i][k] - x) * e)); if (!still.matches) SD.turn = SD.turnFrom + .24 * e; SD.heat = go(SD.heat, m && m.on ? .25 + (p ? { drop: .75, chorus: .7, build: .45, verse: .35, intro: .15, outro: .12, break: .1 }[p.p.kind] ?? .3 : .3) : .34, .8, .5);
  // one moon goes down behind the hills, the next comes up
  const set = u < .42 ? u / .42 : 1, up = u < .42 ? 0 : (u - .42) / .58, high = .222, gone = SD.had && u < .42; SD.wish = SD.smooth && u > .3 && u < .58 ? (u - .3) / .28 : 0; if (!gone && p) SD.moon += (p.done - SD.moon) * Math.min(1, dt * (p.done < SD.moon ? 1.2 : 6));
  SD.moonAt = gone ? [SD.side + .1 * set * SD.side, high - (high + .11) * set * set, SD.moonWas, 1] : [SD.side, -.1 + (high + .1) * (1 - Math.pow(Math.max(0, 1 - up), 2.4)), SD.moon, SD.main < 0 ? .0 : 1]; if (!gone && SD.sideTo !== undefined) { SD.side = SD.sideTo; SD.sideTo = undefined; }
}
function sdKick(v) { const T = spT(), last = SD.rings.at(-1) ?? -9; if (T - last < .3) return; SD.kick = Math.max(SD.kick, Math.min(1, v)); SD.rings.push(T); if (SD.rings.length > 4) SD.rings.shift(); }
/** The floor goes to the other song: the night turns, slowly, into that song's. */
function sdTurn(n, ms) {
  const d = DK[n], o = DK[1 - n]; if (!d || !d.row) return; const c = heardKey(d), hue = keyHue(c), hsl = (h, s, l) => { h = ((h % 360) + 360) % 360 / 30; const a = s * Math.min(l, 1 - l), f = (k) => { const q = (k + h) % 12; return l - a * Math.max(-1, Math.min(q - 3, 9 - q, 1)); }; return [f(0), f(8), f(4)]; };
  SD.had = SD.main >= 0; SD.smooth = SD.had && o.on && DK[SD.main] === o && SD.close < .04 && keyGap(heardKey(o), c) <= 1 && !still.matches; SD.from = SD.pal; SD.to = [hsl(hue, .78, .56), hsl(hue + ((((255 - hue) % 360) + 540) % 360 - 180) * .62, .72, .5)]; SD.turnFrom = SD.turn; SD.turned = ms; SD.moonWas = SD.moon; SD.moon = 0; SD.sideTo = n ? .07 : -.07; if (!SD.had) { SD.side = SD.sideTo; SD.sideTo = undefined; } SD.main = n; SD.song = d.id; SD.wins = 0;
  if (SD.had) spSay(d.row.title, SD.smooth ? "Handed over on the beat" : "Now playing");
}

// ── words ────────────────────────────────────────────────────────────────
function sdHud(ms) {
  if (ms - (SD.hud || 0) < 120) return; SD.hud = ms; for (const d of DK) {
    const at = $(`.sd-song[data-deck="${d.n}"]`), r = d.row, p = r && partAt(d); at.classList.toggle("on", d.on); at.classList.toggle("take", SD.drop === d.n); if (at.dataset.id !== d.id) { at.dataset.id = d.id; if (d.id) spring(at, [{ opacity: 0, transform: `translateX(${d.n ? 40 : -40}px)` }, { opacity: 1, transform: "none" }], { ms: 700 }); }
    const put = (q, t) => { const e = $(q, at); if (e.textContent !== t) e.textContent = t; }; put("b", r ? r.title : "Drag a song here"); put("span", r ? [hasBeat(d) ? `${bpmNow(d).toFixed(1)} BPM` : "", camText(heardKey(d)), r.live ? lvText(d) : "-" + say2((r.seconds - d.est / SR) / (d.speed || 1)), d.tied ? (d.beatOn === false ? "BPM sync" : "synced") : ""].filter(Boolean).join("  ·  ") : ""); put("small", p ? (p.next ? `${kindOf(p.next.kind)[0]} in ${Math.ceil(p.left)} ${Math.ceil(p.left) === 1 ? "beat" : "beats"}` : `${Math.ceil(p.left)} beats left`) : "");
  }
  const a = $("#sd-auto"); a.classList.toggle("on", !!DM.auto); $("#sd-quant").classList.toggle("on", !!DJ.quant); const both = DK.every(d => d.row), inKey = both && keyGap(heardKey(DK[0]), heardKey(DK[1])) === 0;
  for (const b of $$("#sd-hud [data-do]")) { const d = DK[+b.closest(".sd-song").dataset.deck], sync = b.dataset.do === "sync"; b.classList.toggle("on", sync ? !!d.sync : inKey && d.keyed === d.id); b.classList.toggle("bpm", sync && !!d.sync && !!d.tied && d.beatOn === false); b.classList.toggle("lead", sync && both && DJ.lead === d.n); }
  // how far apart they are, in words
  const g = $("#sd-grid span"), [t, how] = sdApart(); if (g.textContent !== t) g.textContent = t; g.className = how;
}
function sdApart() {
  const f = DK[DJ.lead === 1 ? 0 : 1], o = DK[1 - f.n]; if (!hasBeat(f) || !hasBeat(o) || !f.beats || !o.beats || f.on !== o.on && f.sync) return ["", ""]; const a = bpmNow(f), fold = a / bpmNow(o), gap = Math.abs(fold / Math.pow(2, Math.round(Math.log2(fold))) - 1);
  if (gap > .0012) return [`${a.toFixed(1)} against ${bpmNow(o).toFixed(1)} BPM`, "off"]; if (SD.close < .025) return [f.on && o.on ? "Together on the grid" : "Lined up on the grid", "one"]; const by = ((beatAt(f) % 1) - (beatAt(o) % 1) + 1.5) % 1 - .5, ms = Math.round(Math.abs(by) * beatSecs(f) / (f.speed || 1) * 1000); return [`Deck ${f.n + 1} is ${ms} ms ${by > 0 ? "early" : "late"}`, "off"];
}
function sdSee(p, eye, x0, W, H) { p = lkSee(p); const t = eye.z / (eye.z - p[2]); return [x0 + W / 2 + SD.shift * W / 2 + (eye.x + (p[0] - eye.x) * t) * H / 2, H / 2 - (eye.y + (p[1] - eye.y) * t) * H / 2, t]; }
/** On the moons and over the arches: flat letters, where they stand. */
function sdWords(W, H, eye, two, ms) {
  const cv = $("#sp-names"), k = Math.min(2, devicePixelRatio || 1), g = cv.getContext("2d"); if (cv.width !== Math.round(W * k) || cv.height !== Math.round(H * k)) { cv.width = Math.round(W * k); cv.height = Math.round(H * k); } g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, W, H); if (SD.rise < .7) return; const show = Math.min(1, (SD.rise - .7) / .3), half = SP_IPD / 4, font = "Bahnschrift, 'Segoe UI', sans-serif";
  const eyes = two === "sbs" ? [[-half, 0, W / 2, null], [half, W / 2, W / 2, null]] : two === "anaglyph" ? [[-half, 0, W, "#ff0000"], [half, 0, W, "#00ffff"]] : [[0, 0, W, null]]; g.globalCompositeOperation = two === "anaglyph" ? "lighter" : "source-over"; g.textAlign = "center"; g.textBaseline = "middle";
  for (const [dx, x0, w, tint] of eyes) {
    const e = { ...eye, x: eye.x + dx }; for (const [n, s, name, c, a, big] of SD.signs) { const th = Math.abs(s * SD.pace / SDW.r), at = sdSee(sdWay(n, s, n ? -1.24 : 1.24), e, x0, w, H), size = Math.min(big ? 17 : 12, (big ? .07 : .05) * at[2] * H / 2 + 3); if (size < 7) continue; g.globalAlpha = Math.min(1, a) * show * Math.max(0, Math.min(1, (SDW.round - .15 - th) * 3)); g.textAlign = big ? "left" : "center"; g.font = `600 ${size.toFixed(1)}px ${font}`; g.shadowColor = tint ? "transparent" : "#000"; g.shadowBlur = 7; g.fillStyle = tint || c; g.fillText(name, at[0], at[1]); } g.textAlign = "center";
    for (const d of DK) {
      const [x, y, R] = sdJog(d.n), at = sdSee(sdPoint(x, y, 22), e, x0, w, H), px = R * SD.C.S * at[2] * H / 2, q = d.row && partAt(d); g.fillStyle = tint || "#fbf5ea"; g.shadowColor = tint ? "transparent" : "#000"; g.shadowBlur = 10; if (!d.row) { g.globalAlpha = .55 * show; g.font = `500 ${(px * .15).toFixed(1)}px ${font}`; g.fillText(SD.drop === d.n ? "Let go" : "Drop a song", at[0], at[1]); continue; } if (!q) continue;
      const kick = SD.beat[d.n], near = q.left <= 16, size = px * (near ? .42 + kick * .03 : .29); g.globalAlpha = show * (near ? 1 : .88); g.font = `600 ${size.toFixed(1)}px ${font}`; g.fillText(Math.ceil(q.left), at[0], at[1] - px * .05); g.font = `600 ${Math.max(9, px * .115).toFixed(1)}px ${font}`; g.fillText(q.next ? `to ${kindOf(q.next.kind)[0].toLowerCase()}` : "to the end", at[0], at[1] + size * .5);
    }
    const p = sdWay(0, 0, -1.1), q = sdWay(1, 0, 1.1), at = sdSee([(p[0] + q[0]) / 2, (p[1] + q[1]) / 2, (p[2] + q[2]) / 2], e, x0, w, H); if (at[2] > 0) { g.globalAlpha = show; djLockMark(g, at[0], at[1], Math.max(4, Math.min(9, .022 * at[2] * H / 2)), tint); }
  } g.globalAlpha = 1; g.shadowBlur = 0; g.globalCompositeOperation = "source-over";
}

// ── hands ────────────────────────────────────────────────────────────────
/** Where on the console the pointer is, in the layout's own numbers. */
function sdOn(e, h = 10) {
  if (!SD.C || CRH.stereo === "sbs") return null; const r = $("#sp-view").getBoundingClientRect(), H = r.height, E0 = SD.eye, sx = (((e.clientX - r.left) / r.width) * 2 - 1 - SD.shift) * r.width / H, sy = 1 - (e.clientY - r.top) / H * 2, [E, d] = lkRay(sx, sy, E0), C = SD.C, N = [0, C.c, C.s], o = [C.x, C.y + h * C.S * C.c, C.z + h * C.S * C.s], b = d[1] * N[1] + d[2] * N[2]; if (Math.abs(b) < 1e-6) return null;
  const t = ((o[1] - E[1]) * N[1] + (o[2] - E[2]) * N[2]) / b, p = [E[0] + d[0] * t - o[0], E[1] + d[1] * t - o[1], E[2] + d[2] * t - o[2]]; if (t <= 0 || b > 0) return null; return [500 + p[0] / C.S, 196 + (-p[1] * C.s + p[2] * C.c) / C.S];
}
function sdPart(e) {
  const at = sdOn(e); if (!at) return null; const [x, y] = at; let hit = null, gap = e.pointerType === "touch" ? 16 : 7; for (const p of dpNow().parts) { if (p.as === "none") continue; const round = ["jog", "knob", "round", "dream"].includes(p.as), d = round ? Math.hypot(x - p.x - p.w / 2, y - p.y - p.h / 2) - p.w / 2 : Math.max(p.x - x, x - p.x - p.w, p.y - y, y - p.y - p.h); if (d < gap && (d < 0 || !hit)) { hit = p; gap = Math.max(0, d); if (d < 0) break; } } return hit;
}
/** A point on one of the ridges: which deck, and how many seconds ahead. */
function sdLane(e, only) {
  if (!SD.C || LK.mix > .1) return null; const r = $("#sp-view").getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top, end = 1.15 * SDW.r / SD.pace; for (const d of DK) { if (!d.row || only !== undefined && d.n !== only) continue; const see = (s, v = 0) => sdSee(sdWay(d.n, s, v), SD.eye, 0, r.width, r.height); let a = -end, b = end; for (let i = 0; i < 24; i++) { const m = (a + b) / 2; see(m)[0] < mx ? (a = m) : (b = m); } if (only !== undefined || my > see(a, 1)[1] - 3 && my < see(a, -1)[1] + 3) return { d, s: a }; } return null;
}
/** Let go of a track: with the grid on it drops onto the nearest beat, with the other song if that plays. */
function sdDrop(d) {
  if (!DJ.quant || !d.beats) return; const o = DK[1 - d.n], f = DJ.lead === d.n ? o : d; if (d.on && o.on && f.sync) return void djSync(f, true); if (!d.on) { const to = Math.max(0, posAt(d, Math.round(beatAt(d, d.pos)))); if (Math.abs(to - d.pos) > 40) djSend({ k: "seek", d: d.n, at: to }); SD.dropped = performance.now(); }
}
const SD_SAYS = { jog: "Turn it to scratch. The edge nudges", knob: "Drag up or down. Double-click puts it back", fader: "Volume", tempo: "Tempo. Double-click for its own", cross: "Crossfader. Double-click for the middle", dream: "FruityLang plans the mix into the other song and plays it. Right-click for another way" };
function sdMove(e) {
  if (SD.hands.size || LK.held || e.pointerType === "touch") return; const p = sdPart(e), l = p ? null : sdLane(e); SD.hover = p; const cv = $("#sp-view"); cv.style.cursor = p ? (["knob", "fader", "tempo", "cross", "jog"].includes(p.as) ? "grab" : "pointer") : l ? "ew-resize" : ""; const t = p ? SD_SAYS[p.as] || (canOf(p.do) || [])[1] || p.label || "" : l ? "Drag it to move the song. With Grid on it drops onto the beat. Scroll to see further ahead" : ""; if (cv.title !== t) cv.title = t;
}
/** Every finger, or the mouse, holds its own thing: two hands on a touchscreen play as on the real one. */
function sdDown(e) {
  if (e.button || SD.hands.has(e.pointerId)) return; const cv = $("#sp-view"), p = sdPart(e); cv.focus({ preventScroll: true }); if (!p) {
    const l = sdLane(e); if (!l) return LK.on ? lkDrag(e) : undefined; const d = l.d; let was = l.s; if (sdHeld(null, d)) return; const h = sdTake(e, null, d);  djSend({ k: "touch", d: d.n, on: true }); cv.style.cursor = "grabbing"; h.move = (m) => { const q = sdLane(m, d.n); if (!q || q.s === was) return; djSend({ k: "turn", d: d.n, by: (was - q.s) * SR * (d.speed || 1), t: m.timeStamp }); was = q.s; }; return sdUp(h, () => { djSend({ k: "touch", d: d.n, on: false }); setTimeout(() => sdDrop(d), 60); });
  }
  const d = DK[p.deck ?? 0], name = nameOf(p), at = sdOn(e); if (!at || sdHeld(p)) return; if (p.as === "jog" && !d.row) return need(d); const h = sdTake(e, p);  SD.hits.set(p, performance.now());
  if (p.as === "jog") {
    const [cx, cy, R] = sdJog(d.n), ang = (q) => Math.atan2(q[1] - cy, q[0] - cx), out = Math.hypot(at[0] - cx, at[1] - cy) > R * .84; let a = ang(at); if (!out) djSend({ k: "touch", d: d.n, on: true }); cv.style.cursor = "grabbing";
    h.move = (m) => { const q = sdOn(m, 21); if (!q) return; const b = ang(q); let by = b - a; if (by > Math.PI) by -= 2 * Math.PI; if (by < -Math.PI) by += 2 * Math.PI; a = b; djSend({ k: "turn", d: d.n, by: by / (2 * Math.PI) * djTurn(), t: m.timeStamp }); }; return sdUp(h, () => { if (!out) djSend({ k: "touch", d: d.n, on: false }); });
  }
  if (p.as === "knob") { let y = e.clientY, x = e.clientX; cv.style.cursor = "grabbing"; h.move = (m) => { djSet(name, djGet(name) + ((y - m.clientY) + (m.clientX - x) * .6) / 160 / (m.shiftKey ? 5 : 1)); y = m.clientY; x = m.clientX; }; return sdUp(h, () => { const v = djGet(name); if (Math.abs(v - .5) < .025 && DEF[p.do] === .5) djSet(name, .5); }); }
  if (["fader", "tempo", "cross"].includes(p.as)) {
    const flat = p.as === "cross", up = p.as === "fader", len = flat ? p.w - 32 : p.h - 26, z = flat ? p.x + 16 : p.y + 13, of = (q) => ((flat ? q[0] : q[1]) - z) / len, v = djGet(name), cap = up ? 1 - v : v; let off = Math.abs(of(at) - cap) * len < 18 ? of(at) - cap : 0; cv.style.cursor = "grabbing";
    const go = (m) => { const q = sdOn(m); if (!q) return; const w = djClamp(of(q) - off, 0, 1); djSet(name, up ? 1 - w : w); }; if (!off) go(e); h.move = go; return sdUp(h, () => {});
  }
  if (p.as === "modes") { DO.mode(d, Object.keys(PADS)[djClamp(Math.floor((at[0] - p.x) / p.w * 6), 0, 5)]); return sdUp(h, () => {}); }
  const shift = e.shiftKey && !DJ.shift; if (shift) DJ.shift = true; dpDo(p, true); if (shift) DJ.shift = false; sdUp(h, () => dpDo(p, false));
}
const sdHeld = (p, d) => { for (const h of SD.hands.values()) if (p ? h.p === p : h.d === d) return true; return false; };
function sdTake(e, p, d) { const h = { p, d, touch: e.pointerType === "touch", move: null, end: null }; SD.hands.set(e.pointerId, h); try { $("#sp-view").setPointerCapture(e.pointerId); } catch { /* it let go already */ } return h; }
function sdUp(h, end) { h.end = end; }
function sdLet(id) { const h = SD.hands.get(id); if (!h) return; SD.hands.delete(id); if (h.touch) SD.hover = null; if (!SD.hands.size) $("#sp-view").style.cursor = ""; if (h.end) h.end(); }
function sdHands(cv) {
  cv.addEventListener(HAND.slice(2), (e) => { const h = SD.hands.get(e.pointerId); if (h && h.move) h.move(e); }); for (const t of ["pointerup", "pointercancel", "lostpointercapture"]) cv.addEventListener(t, (e) => sdLet(e.pointerId));
}
function sdTwice(e) { const p = sdPart(e); if (!p && LK.on) return lkStraight(); if (p && ["knob", "fader", "tempo", "cross"].includes(p.as)) { const n = nameOf(p); djSet(n, DEF[n.split(".").pop()] ?? .5); } }
function sdWheel(e) {
  const p = sdPart(e), up = e.deltaY < 0 ? 1 : -1; if (p && ["knob", "fader", "tempo", "cross"].includes(p.as)) { const n = nameOf(p); return djSet(n, djGet(n) + up * (p.as === "tempo" ? -.004 : p.as === "knob" ? .03 : .04)); }
  if (p && p.as !== "jog") return; if (LK.on) { LK.far = djClamp(LK.far * (up > 0 ? .9 : 1.11), .4, 2.2); return; } SD.pace = djClamp(SD.pace * (up > 0 ? 1.12 : .89), .16, 1.8); localStorage.sdZoom = SD.pace;
}
function sdMenu(e) {
  if (SD.hands.size) return;   // a finger that rests on a pad plays it
  const p = sdPart(e), d = p && DK[p.deck ?? 0]; if (!p) return openMenu(e, [...(LK.on ? [["Set it straight", () => lkStraight()]] : []), ["See further ahead", () => { SD.pace = .3; localStorage.sdZoom = SD.pace; }], ["See it closer", () => { SD.pace = 1; localStorage.sdZoom = SD.pace; }], ["Jog wheel speed", djJogShow]]);
  if (p.do === "dream") dmStyle(); else if (p.do === "sync") djSyncMenu(d, e); else if (p.do === "jog") djJogShow(); else if (p.do === "pad" && d.pads === "cue" && d.row && d.row.cues[p.arg]) djMenu(e, [["Remove this cue", () => DO.forget(d, p.arg)], ["Move it here", () => { d.row.cues[p.arg] = null; DO.hot(d, p.arg); }]]);
}
