// The piano roll, the mixer, the browser, keys, automation and songs. Loaded after app.js,
// whose names (P, api, edit, el, btn and so on) it shares.
"use strict";

// ── motion: one spring, used everywhere ──────────────────────────────────
const SPRING = "linear(0, .009, .035 2.1%, .141, .281 6.7%, .723 12.9%, .938 16.7%, 1.017, 1.077, 1.121, 1.149 24.3%, 1.159, 1.163, 1.161, 1.154 29.9%, 1.129 32.8%, 1.051 39.6%, 1.017 43.1%, .991, .977 51%, .974 53.8%, .975 57.1%, .997 69.8%, 1.003 76.9%, 1.004 83.8%, 1)";
const still = matchMedia("(prefers-reduced-motion: reduce)");
function spring(node, frames, { ms = 620, delay = 0 } = {}) {
  if (!node || still.matches) return;
  return node.animate(frames, { duration: ms, delay, easing: SPRING, fill: "backwards" });
}
/** A bar that glides from one report to the next, however far apart they come. `null`: it only shows that something goes on. */
function farBar(p, cls = "bar") { const b = el("div", cls); b.append(el("i")); farTo(b, p, true); return b; }
function farTo(b, p, now) {
  const i = b.firstChild, t = performance.now(), ms = Math.min(2500, Math.max(300, (t - (b.told || t)) * 1.25)); b.told = t; b.classList.toggle("wait", p === null);
  i.style.transition = now || p === null ? "none" : `transform ${Math.round(ms)}ms linear`; i.style.transform = p === null ? "" : `translateX(${(Math.max(0, Math.min(1, p)) * 100 - 100).toFixed(2)}%)`;
}
const popIn = (node, delay = 0) => spring(node, [{ opacity: 0, transform: "scale(.7, .5) translateY(14px)" }, { opacity: 1, transform: "none" }], { delay });
const squash = (node) => spring(node, [{ transform: "scale(1.08, .72)" }, { transform: "none" }], { ms: 560 });
/** Clips that just arrived drop in, from the start of the song to its end. */
function landClips(ids) {
  const els = ids.map(id => $(`[data-id="${id}"]`, $("#lanes"))).filter(Boolean);
  const first = Math.min(...els.map(e => e.offsetLeft));
  for (const e of els) {
    spring(e, [{ opacity: 0, transform: "translateY(-46px) scale(.94, 1.16)" }, { opacity: 1, transform: "none" }],
      { ms: 700, delay: Math.min(700, (e.offsetLeft - first) / 2.2) + 30 * (+e.parentElement.dataset.lane || 0) });
  }
}

// ── views ────────────────────────────────────────────────────────────────
const VIEWS = ["playlist", "rack", "roll", "mixer", "plugins", "record", "create", "dj", "space", "make"];
/** The decks are on the screen, flat or in 3D: their keys and their controller work. */
const djHere = () => view === "dj" || (view === "space" && document.body.dataset.space === "decks");
const VIEW_NAME = { playlist: "Playlist", rack: "Channel rack", roll: "Piano roll", mixer: "Mixer", plugins: "Plugins/VSTs", record: "Record", create: "Create", dj: "Mix/DJ", space: "3D", make: "Make" };
const SECTION = { playlist: "playlist", rack: "rack", roll: "piano", mixer: "mixer", plugins: "mixer", record: "playlist", create: "playlist", dj: "playlist", space: "playlist", make: "playlist" };
const ASK = {
  playlist: "Ask for anything: a beat, a remix, a whole song",
  rack: "Ask for drums, sounds or a groove",
  roll: "Ask for chords, a melody or a bassline",
  mixer: "Ask for effects, a mix move or automation",
  plugins: "Ask for a synth, an effect or a sound",
  record: "Ask for something to record over",
  create: "Say what to make",
  dj: "Ask for a song to mix",
  space: "Ask for anything, and watch it land",
  make: "Ask for anything",
};
const IDEAS = {
  playlist: [],
  rack: ["Give the hats more swing and ghost hits", "Layer a clap on the snare", "Make a fill for the last bar"],
  roll: ["Write a melody over these chords", "Turn the chords into an arpeggio", "Make the bass follow the kick"],
  mixer: ["Put a big reverb on the lead", "Glue the drums with light compression", "Sweep a filter up into the drop"],
  record: ["Make a simple beat to sing over", "Write four bars of soft chords", "Add reverb to my last recording"],
  plugins: ["Add a warm pad for the chords", "Find a good vocal reverb", "Swap the bass for a growling synth"],
  create: [],
  dj: [],
  space: [],
  make: [],
};
const drafts = {}, answers = {};
let lastView = "rack";
const viewBox = (v) => $(v === "playlist" ? "#stage" : "#" + v);
function goView(v) {
  if (v === view) return; const left = view, calm = inCollage(v) && inCollage(view);  // panes side by side: no slide, no redraw
  const dir = Math.sign(VIEWS.indexOf(v) - VIEWS.indexOf(view)), input = $("#say"), box = $("#answer");
  drafts[view] = input.value; answers[view] = box.hidden ? null : { cls: box.className, nodes: [...box.childNodes] };
  lastView = view; view = v; document.body.dataset.view = v; localStorage.view = v;
  input.value = drafts[v] || ""; grow();
  const old = answers[v]; box.hidden = !old; if (old) { box.className = old.cls; box.replaceChildren(...old.nodes); } showPanel(); syncCollage(true);
  movePuck(); renderMaster(); if (!calm) renderAll(); if (v === "mixer" && !calm || inCollage(v) && !inCollage(left)) loadMixer(); if (v === "plugins") loadPlugins(); if (left === "plugins") lyRest(); if (left === "record") { document.body.classList.remove("asking"); leaveRecord(); } if (v === "record") enterRecord(); if (left === "create") leaveCreate(); if (v === "create") enterCreate(); if (v === "make") mkEnter(); else mkLeave(); if (left === "dj") leaveDj(); if (v === "dj") enterDj(); if (left === "space") { document.body.classList.remove("asking"); leaveSpace(); } if (v === "space") enterSpace();
  if (!inCollage(v)) spring(viewBox(v), [{ opacity: 0, transform: `translateX(${dir * 90}px) scale(.985)` }, { opacity: 1, transform: "none" }], { ms: 640 });
  if (!calm) spring($("#ask"), [{ transform: "scale(.94, .84)" }, { transform: "none" }]);
}
function movePuck() {
  const b = $(`#views [data-view="${view}"]`), p = $("#puck"); p.style.width = b.offsetWidth + "px"; p.style.transform = `translateX(${b.offsetLeft}px)`;
  $$("#views button").forEach(x => x.classList.toggle("on", x === b));
}
// Ctrl+Tab works as Alt+Tab does between apps: a tap flips to the last view, holding Ctrl
// shows them all. (Windows keeps Alt+Tab itself.)
let order = null, at_ = 0;
function switchStep(back) {
  const box = $("#switcher");
  if (!order) { order = [view, lastView, ...VIEWS.filter(v => v !== view && v !== lastView)]; at_ = 0; }
  at_ = (at_ + (back ? -1 : 1) + order.length) % order.length;
  const was = box.hidden; box.hidden = false;
  box.replaceChildren(...order.map((v, i) => { const b = btn("", i === at_ ? "on" : "", () => { at_ = i; switchEnd(); }); b.append(el("i", "mini " + v), el("span", "", VIEW_NAME[v])); return b; }));
  if (was) spring(box, [{ opacity: 0, transform: "translate(-50%,-50%) scale(.8)" }, { opacity: 1, transform: "translate(-50%,-50%)" }], { ms: 420 });
  squash(box.children[at_]);
}
function switchEnd() { if (!order) return; const v = order[at_]; order = null; $("#switcher").hidden = true; goView(v); }
const pillAsked = () => view === "record" || view === "space" || view === "make";  // tabs where the prompt would cover what matters
function togglePill(on = pillAsked() ? !document.body.classList.contains("asking") : document.body.classList.contains("nopill")) {
  if (pillAsked()) document.body.classList.toggle("asking", on);  // it covers the tracks there, so only when asked for
  document.body.classList.toggle("nopill", !on); if (inCollage(view)) localStorage.pillCollage = on ? "on" : ""; else localStorage.pill = on ? "" : "off"; drawRoll();
  if (!on) { $("#say").blur(); return; }
  $("#say").focus(); spring($("#prompt"), [{ opacity: 0, transform: "translateX(-50%) translateY(90px) scale(.8, .6)" }, { opacity: 1, transform: "translateX(-50%)" }]);
}

// ── listening to sounds without FL ───────────────────────────────────────
let voice, heardLast = 0;
async function hear(path, semis = 0) {
  const turn = ++heardLast;
  try {
    const buf = await decodeSound(path), A = ctx(), g = A.createGain(), s = A.createBufferSource(); if (turn !== heardLast) return;
    if (voice) { voice[1].gain.setTargetAtTime(0, A.currentTime, .004); voice[0].stop(A.currentTime + .03); }  // cut short, it would click
    s.buffer = buf; s.detune.value = semis * 100; s.connect(g).connect(RC.bus); s.start(); voice = [s, g];
  } catch { toast("That sound can't be previewed here", true); }
}
const isSample = (p) => /\.(wav|mp3|ogg|flac|aiff?)$/i.test(p || "");
function audition(ch, note = ROOT) {
  if (!ch) return; const ins = P.rack[ch.index];
  if (!ch.away || LY.list.length) return api("POST", `/channels/${ch.index}/preview`, { note, here: !!ch.away }, { quiet: true }).catch(quietly);
  if (ins && isSample(ins.sound)) return hear(ins.sound, note - ROOT);
  toast(APART ? "FruityLang's sound engine is missing. Install FruityLang again" : "Open in FL to hear synths");
}

// ── piano roll ───────────────────────────────────────────────────────────
const R = { ch: null, x: 0, top: 84, step: 26, row: 16, snap: 1, len: 2, chord: false, scale: true, sel: new Set(), wrote: new Set(), auto: "", now: 0 };
const KEYW = 58, VELH = 74;
const SCALES = { major: [0, 2, 4, 5, 7, 9, 11], minor: [0, 2, 3, 5, 7, 8, 10], dorian: [0, 2, 3, 5, 7, 9, 10], phrygian: [0, 1, 3, 5, 7, 8, 10], mixolydian: [0, 2, 4, 5, 7, 9, 10] };
const songKey = () => P.key || AN.key || "";
function scaleNow() { const m = /^(\w#?) (\w+)$/.exec(songKey()); return m && SCALES[m[2]] ? { root: NOTE.indexOf(m[1]), in: SCALES[m[2]] } : null; }
const inKey = (n, s = scaleNow()) => !s || s.in.includes((n - s.root + 120) % 12);
/** Every note of a channel as [start, length, pitch, velocity], steps included. */
function notesOf(p, k) {
  const out = [...((p.roll || {})[k] || [])];
  (p.rows[k] || []).forEach((v, i) => { if (v) out.push([i, 1, ((p.notes || {})[k] || [])[i] || ROOT, v]); });
  return out;
}
function rollReady(p) {  // the channel's notes as free notes, ready to change
  const k = R.ch; p.roll = p.roll || {};
  if (p.rows[k]) { p.roll[k] = notesOf(p, k); delete p.rows[k]; delete (p.notes || {})[k]; R.sel.clear(); }
  return (p.roll[k] = p.roll[k] || []);
}
/** FL's untouched channels are near black, which says nothing here: those get one of our colours. */
const bright = (hex) => Math.max(...[1, 3, 5].map(i => parseInt(hex.slice(i, i + 2), 16) || 0)) > 90;
const hexOf = (c, p) => { const h = c.hex || (c.color ? cssColor(c.color) : ""); return h && bright(h) ? h : COLORS[c.index % COLORS.length] || (p && p.color); };
function renderRoll() {
  if (!shows("roll")) return;
  const p = pat(sel), box = $("#roll-ch"); box.replaceChildren(); if (!p) { drawRoll(); return; }
  if (!CH.some(c => String(c.index) === R.ch)) R.ch = null;
  if (R.ch === null) { const c = CH.find(c => isTune(c) && notesOf(p, c.index).length) || CH.find(isTune) || CH[0]; R.ch = c ? String(c.index) : null; }
  for (const c of CH.filter(c => isTune(c) || String(c.index) === R.ch || notesOf(p, c.index).length)) {
    const b = btn(c.name, "pick" + (String(c.index) === R.ch ? " on" : "") + (notesOf(p, c.index).length ? " has" : ""), () => { R.ch = String(c.index); R.sel.clear(); playWith(c.index); renderRoll(); });
    b.style.setProperty("--c", hexOf(c, p)); b.oncontextmenu = (e) => openMenu(e, [...nbMenu(String(c.index)), ["Open its mixer track", () => openMixer(c)]]); box.append(b);
  }
  if (R.auto !== sel + R.ch) { R.auto = sel + R.ch; frameRoll(p); }
  R.x = Math.min(R.x, lnEnd());  // the pattern got shorter: its end stays in view
  lnRow(); rollChanged(); drawRoll(); palSync();
}
function frameRoll(p) {
  const ns = R.ch === null ? [] : notesOf(p, R.ch), cv = $("#piano"), rows = Math.floor((cv.clientHeight - VELH) / R.row);
  const mid = ns.length ? (Math.min(...ns.map(n => n[2])) + Math.max(...ns.map(n => n[2]))) / 2 : 64;
  R.top = Math.min(127, Math.max(rows, Math.round(mid + rows / 2))); R.x = 0;
  R.step = Math.max(9, Math.min(44, (cv.clientWidth - KEYW) / (p.bars * STEPS)));
}
function drawRoll() {
  const cv = $("#piano"), w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return;
  const g = sizeCanvas(cv, w, h), p = pat(sel), body = h - VELH, s = scaleNow(), X = (t) => KEYW + (t - R.x) * R.step, Y = (n) => (R.top - n) * R.row;
  const block = (x, y, bw, bh, r) => { g.beginPath(); g.roundRect(x, y, bw, bh, r); g.fill(); };
  g.fillStyle = "#000"; g.fillRect(0, 0, w, h); g.font = "11px Bahnschrift, 'Segoe UI'"; g.textBaseline = "middle";
  for (let n = R.top, y = 0; y < body && n >= 0; n--, y += R.row) {
    const root = s && (n - s.root + 120) % 12 === 0, black = NOTE[n % 12].includes("#");
    g.fillStyle = root ? "#1e150c" : inKey(n, s) ? "#13110e" : "#070605"; g.fillRect(KEYW, y, w, R.row - 1);
    g.fillStyle = black ? "#1b1815" : "#d8d0c2"; block(0, y, KEYW - 6, R.row - 1, [0, 4, 4, 0]);
    if (root) { g.fillStyle = "#ff8a3d"; g.beginPath(); g.arc(KEYW - 14, y + R.row / 2, 3, 0, 7); g.fill(); }
    if (root || n % 12 === 0) { g.fillStyle = black ? "#d8d0c2" : "#2a261f"; g.fillText(noteName(n), 6, y + R.row / 2 + 1); }
  }
  const src = refSourceOf(p), was = src && src.key !== src.to ? refScale(src.key) : null;  // a song's own key, lit beside the keys
  if (was) for (let n = R.top, y = 0; y < body && n >= 0; n--, y += R.row) if (was.includes(n % 12)) { g.fillStyle = n % 12 === refKey(src.key).root ? "#ffc46b" : "#ffc46b66"; g.fillRect(KEYW - 5, y + 1, 3, R.row - 3); }
  if (was) { g.fillStyle = "#ffc46b"; g.textAlign = "right"; g.fillText(`${src.title}: its own key ${src.key}, written in ${src.to}`, w - 14, 12); g.textAlign = "left"; }
  const color = hexOf(CH.find(c => String(c.index) === R.ch) || {}, p), own = p && R.ch !== null ? lnOf(p, R.ch) : 0, all = p && R.ch !== null ? notesOf(p, R.ch) : [], mine = own ? all.filter(n => n[0] < own) : all, again = own ? lnRepeat(mine.map(n => [...n]), own, p.bars * STEPS)[1] : [], lit = litNow([...mine, ...again], color);
  for (const [n, l] of lit) {  // what sounds now: its key, and its row all the way across
    const y = Y(n); if (y < 0 || y >= body) continue; g.globalAlpha = l.a * (l.mine ? .3 : .14); g.fillStyle = l.c; g.fillRect(KEYW, y, w, R.row - 1); g.globalAlpha = l.a;
    g.shadowColor = l.c; g.shadowBlur = 14; block(0, y, KEYW - 2, R.row - 1, [0, 5, 5, 0]); g.shadowBlur = 0; g.fillStyle = "#000"; g.font = "bold 11px Bahnschrift, 'Segoe UI'"; g.fillText(noteName(n), 6, y + R.row / 2 + 1); g.font = "11px Bahnschrift, 'Segoe UI'"; g.globalAlpha = 1;
  }
  if (!p || R.ch === null) { g.fillStyle = "#b0a899"; g.fillText(p ? "Add a synth from Sounds, then draw its notes here" : "Make a pattern to start", KEYW + 24, 40); return; }
  for (let t = Math.floor(R.x); X(t) < w; t++) { if (t % 4 && R.step < 14) continue; g.fillStyle = t % 16 === 0 ? "#4a453c" : t % 4 === 0 ? "#2b2721" : "#15130f"; if (X(t) >= KEYW) g.fillRect(X(t), 0, 1, h); }
  g.fillStyle = "#000000a6"; g.fillRect(Math.max(KEYW, X(p.bars * STEPS)), 0, w, h);
  g.save(); g.beginPath(); g.rect(KEYW, 0, w - KEYW, body); g.clip();
  for (const c of CH) {  // what the other channels play, faintly
    const k = String(c.index); if (k === R.ch || !isTune(c)) continue;
    g.fillStyle = hexOf(c, p) + "2e"; for (const n of notesOf(p, k)) block(X(n[0]) + 1, Y(n[2]) + 1, Math.max(3, n[1] * R.step - 2), R.row - 3, 4);
  }
  for (const n of again) {  // the other rounds of a sound that repeats: the same notes, fainter
    const x = X(n[0]), y = Y(n[2]), nw = Math.max(4, n[1] * R.step - 1), now = playing && R.now !== null && rollSounds(n); g.globalAlpha = now ? .85 : .3; g.fillStyle = color; if (now) { g.shadowColor = color; g.shadowBlur = 14; } block(x, y, nw, R.row - 2, 5); g.shadowBlur = 0;
  }
  g.globalAlpha = 1; const size = LN.drag || own; if (size) for (let t = size; t < p.bars * STEPS + .01; t += size) { g.fillStyle = color + (t === size ? "d0" : "50"); g.fillRect(X(t) - 1, 0, t === size ? 2 : 1, body); }
  const trying = chordOpen() ? CHD.hide : [];
  for (const n of mine) {
    if (trying.some(h => h.every((v, i) => v === n[i]))) continue;
    let x = X(n[0]), y = Y(n[2]); const nw = Math.max(4, n[1] * R.step - 1), way = PAL.born.size ? rollWay(n, x, y) : null;
    if (way) { [x, y] = way; const s = way[2], hh = (R.row - 2) * s, ww = Math.max(4, nw * Math.min(1, s)); g.globalAlpha = .3 * way[3]; g.fillStyle = "#ffd9a0"; block(x - 6 * way[3], y - 6 * way[3], ww + 12 * way[3], R.row + 12 * way[3], 10); g.globalAlpha = Math.min(1, .3 + s); g.fillStyle = way[3] > .5 ? "#fff3e0" : R.sel.has(n) ? "#fbf5ea" : color; block(x, y + (R.row - 2 - hh) / 2, ww, hh, 5); g.globalAlpha = 1; continue; }
    g.globalAlpha = .45 + .55 * n[3] / 127; g.fillStyle = R.sel.has(n) ? "#fbf5ea" : color;
    if (playing && R.now !== null && rollSounds(n)) { g.globalAlpha = 1; g.shadowColor = color; g.shadowBlur = 18; block(x, y, nw, R.row - 2, 5); g.shadowBlur = 0; g.fillStyle = "#ffffffb0"; }
    block(x, y, nw, R.row - 2, 5); g.globalAlpha = 1;
    if (nw > 30) { g.fillStyle = "#000"; g.fillText(noteName(n[2]), x + 6, y + R.row / 2); }
  }
  drawChords(g, block, X, Y); palGhost(g, block, X, Y);
  if (R.band) { const b = R.band; g.fillStyle = "#ff8a3d22"; g.strokeStyle = "#ff8a3d"; g.fillRect(b.x, b.y, b.w, b.h); g.strokeRect(b.x, b.y, b.w, b.h); }
  g.restore();
  g.fillStyle = "#0a0908"; g.fillRect(0, body, w, VELH); g.fillStyle = "#b0a899"; g.fillText("Velocity", 6, body + 14);
  for (const n of again) { const x = X(n[0]), v = (VELH - 12) * n[3] / 127; if (x < KEYW - 2) continue; g.globalAlpha = .3; g.fillStyle = color; block(x, h - v - 4, Math.max(4, Math.min(8, R.step - 2)), v, 3); g.globalAlpha = 1; }
  for (const n of mine) { const x = X(n[0]), v = (VELH - 12) * n[3] / 127; if (x < KEYW - 2) continue; g.fillStyle = R.sel.has(n) ? "#fbf5ea" : color; block(x, h - v - 4, Math.max(4, Math.min(8, R.step - 2)), v, 3); }
  rqPlace(); lnPlace();
}
/** A press that only leaves something writes no note: a menu, a pop-up or the help that was open, a
 *  box you were typing in, or another window. Asked before anything has closed itself. */
const LEAVE = { now: false, back: -1e9 };
function leaving(t = performance.now()) {
  const open = ["#menu", "#pop", "#help"].some(q => !$(q).hidden) || !!$(".ref-menu, .ref-pop"), a = document.activeElement;
  return open || t - LEAVE.back < 350 || !!a && (/^(TEXTAREA|SELECT)$/.test(a.tagName) || a.tagName === "INPUT" && !["range", "checkbox", "button"].includes(a.type));
}
addEventListener("focus", (e) => { if (e.target === window) LEAVE.back = performance.now(); });
addEventListener("pointerdown", () => (LEAVE.now = leaving()), true);
/** Picked notes, a box of them say: a press beside them only lets them go. What was just written is no such pick. */
const rollHeld = (notes) => { const held = [...R.sel].filter(n => notes.includes(n)); return held.length > 1 && held.some(n => !R.wrote.has(n)); };
function wireRoll() {
  const cv = $("#piano");
  let round = null;  // which round of a repeating sound the hand is in, in 16ths: what it does there, it does in the first
  const roundAt = (t) => { const p = pat(sel), own = p && R.ch !== null ? lnOf(p, R.ch) : 0; return own && t >= own && t < p.bars * STEPS ? Math.floor(t / own) * own : 0; };
  const spot = (e) => { const b = cv.getBoundingClientRect(), x = e.clientX - b.left, y = e.clientY - b.top, at = R.x + (x - KEYW) / R.step; return { x, y, t: at - (round === null ? roundAt(at) : round), n: R.top - Math.floor(y / R.row), vel: y > b.height - VELH }; };
  const hit = (s) => { const p = pat(sel); return p && R.ch !== null ? notesOf(p, R.ch).findLast(n => n[2] === s.n && s.t >= n[0] && s.t < n[0] + Math.max(n[1], 5 / R.step)) : null; };
  const onEdge = (s, n) => s.t > n[0] + n[1] - Math.min(.6, 8 / R.step, n[1] / 2);
  const snap = (t) => Math.floor(t / R.snap + 1e-6) * R.snap;
  const fit = (n) => { const s = scaleNow(); if (!R.scale || !s) return n; for (const d of [0, -1, 1]) if (inKey(n + d, s)) return n + d; return n; };
  cv.onpointermove = (e) => { if (e.buttons) return; const s = spot(e), n = !s.vel && hit(s); cv.style.cursor = s.vel ? "ns-resize" : s.x < KEYW ? "pointer" : n ? (e.shiftKey ? "copy" : onEdge(s, n) ? "ew-resize" : "grab") : "crosshair"; };
  cv.addEventListener("pointerdown", () => { R.held = true; R.turn = null; }); for (const w of ["pointerup", "pointercancel"]) addEventListener(w, () => { if (R.held) { R.held = false; R.moved = performance.now(); } });
  cv.onpointerdown = (e) => {
    const p = pat(sel), ch = CH.find(c => String(c.index) === R.ch); cv.focus(); if (!p || !ch) return; e.preventDefault();
    if (e.button === 1) { const x0 = R.x, top = R.top, mv = (ev) => { R.top = Math.max(20, Math.min(127, top + Math.round((ev.clientY - e.clientY) / R.row))); rollTo(x0 - (ev.clientX - e.clientX) / R.step); }, up = () => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); cv.style.cursor = ""; }; cv.style.cursor = "grabbing"; addEventListener("pointermove", mv); addEventListener("pointerup", up); return; }  // the wheel held down: take hold of the roll
    const s = spot(e), before = JSON.stringify(P); let changed = false;
    if (s.x < KEYW) return audition(ch, s.n);
    if (LEAVE.now && s.vel && e.button !== 2) return;
    const own = lnOf(p, R.ch), shift = roundAt(R.x + (s.x - KEYW) / R.step); let under = hit(s), notes = rollReady(p); if (own) { const first = notes.filter(n => n[0] < own); notes.splice(0, notes.length, ...first); LN.hold = own; round = shift; }
    const len = own || p.bars * STEPS, leave = LEAVE.now || rollHeld(notes); R.wrote.clear();
    if (under) under = notes.find(n => n.every((v, i) => v === under[i]));
    const run = (move, end) => {
      const up = () => {
        removeEventListener("pointermove", move); removeEventListener("pointerup", up); R.band = null; if (end) end(); LN.hold = 0; round = null; if (own) lnPut(p, R.ch, p.roll[R.ch] || [], own);
        if (!(p.roll[R.ch] || []).length) delete p.roll[R.ch];
        PAL.calm = true; if (changed) { snapshot(before); queueSave(); renderRoll(); } else { rollChanged(); drawRoll(); } rollPicked();
      };
      addEventListener("pointermove", move); addEventListener("pointerup", up);
    };
    const write = () => {
      const key = scaleNow(), stack = [fit(s.n)];
      if (R.chord && key) for (let n = stack[0] + 1, d = 0; stack.length < 3 && n < 127; n++) if (inKey(n, key) && ++d % 2 === 0) stack.push(n);
      for (const n of stack) { const note = [snap(s.t), R.len, n, 100]; notes.push(note); R.sel.add(note); }
      changed = true; R.wrote = new Set(R.sel); audition(ch, stack[0]); rollBorn([...R.sel]);
    };
    if (s.vel) {
      const set = (ev) => {
        const q = spot(ev), v = Math.max(1, Math.min(127, Math.round(127 * (cv.clientHeight - 4 - q.y) / (VELH - 12))));
        for (const n of notes) if (Math.abs(KEYW + (n[0] + shift - R.x) * R.step + 3 - q.x) < Math.max(5, R.step / 2) && (!R.sel.size || R.sel.has(n))) { n[3] = v; changed = true; }
        drawRoll();
      };
      set(e); return run(set);
    }
    if (e.button === 2) {  // a click opens the chord manager, or quantize for picked notes; a drag rubs notes out
      let rubs = false; for (const n of [...R.sel]) if (!notes.includes(n)) R.sel.delete(n); // picked before an undo, say: gone since
      const rub = (ev) => { const q = spot(ev); if (!rubs) { if (Math.hypot(q.x - s.x, q.y - s.y) < 6) return; rubs = true; rub(e); } const i = notes.findIndex(n => n[2] === q.n && q.t >= n[0] && q.t < n[0] + n[1]); if (i >= 0) { R.sel.delete(notes[i]); rollGone(notes.splice(i, 1)); changed = true; drawRoll(); } };
      return run(rub, () => { if (!rubs) requestAnimationFrame(() => { const go = () => openChords(e, s, under); if (R.sel.size && (!under || [...R.sel].some(n => qtSame(n, under)))) qtMenu(e, go); else go(); }); });
    }
    if (!under) {  // drag for a box around notes; a plain click writes one
      let boxed = e.shiftKey; const kept = e.shiftKey ? [...R.sel] : []; if (!e.shiftKey) R.sel.clear();
      return run((ev) => {
        const q = spot(ev); if (!boxed && Math.hypot(q.x - s.x, q.y - s.y) < 6) return; boxed = true; R.band = { x: Math.min(s.x, q.x), y: Math.min(s.y, q.y), w: Math.abs(q.x - s.x), h: Math.abs(q.y - s.y) };
        R.sel = new Set(notes.filter(n => kept.includes(n) || n[2] <= Math.max(s.n, q.n) && n[2] >= Math.min(s.n, q.n) && n[0] < Math.max(s.t, q.t) && n[0] + n[1] > Math.min(s.t, q.t))); drawRoll();
      }, () => { if (!boxed && !leave && s.t < len) write(); });
    }
    // Shift and drag copies, as in FL: the notes stay, their copies are in the hand. Shift and a click picks one more
    let size = false, copies = null; const others = new Set(R.sel), dup = e.shiftKey;
    { if (!R.sel.has(under)) { if (!dup) R.sel.clear(); R.sel.add(under); } size = !dup && onEdge(s, under); }
    let hand = [...R.sel].map(n => [n, [...n]]), last = under[2]; drawRoll();
    run((ev) => {
      const q = spot(ev); if (dup && !copies) {
        if (Math.hypot(q.x - s.x, q.y - s.y) < 4) return; const from = others.has(under) ? [...R.sel] : [under]; copies = from.map(n => [...n]); notes.push(...copies); R.sel = new Set(copies); hand = copies.map(n => [n, [...n]]); under = copies[from.indexOf(under)]; cv.style.cursor = "copy";
      }
      const [dt, dn] = rollBlock(hand.map(h => h[1]), snap(q.t) - snap(s.t), q.n - s.n, len), keys = hand.map(([, o]) => (dn ? fit(o[2] + dn) : o[2])), calm = new Set(hand.map(([, o], i) => o[0] + "|" + keys[i])).size === new Set(hand.map(([, o]) => o[0] + "|" + o[2])).size; let far = false;
      hand.forEach(([n, o], i) => {
        if (size) n[1] = Math.max(R.snap, o[1] + snap(q.t) - snap(s.t)); else { n[0] = o[0] + dt; n[2] = calm ? keys[i] : o[2] + dn; }
        far = far || n.some((v, j) => v !== o[j]);
      });
      changed = far;
      if (size) R.len = under[1]; else if (under[2] !== last) { last = under[2]; if (!playing) audition(ch, last); }
      drawRoll();
    }, () => {
      if (copies && !changed) { for (const n of copies) notes.splice(notes.indexOf(n), 1); R.sel.clear(); }  // back where it came from: no copy
      else if (changed && !size) p.roll[R.ch] = notes.filter(n => R.sel.has(n) || ![...R.sel].some(m => m[2] === n[2] && Math.abs(m[0] - n[0]) < .002));  // laid right on another one: that one goes
      if (copies && changed) { rollBorn([...R.sel]); }
    });
  };
  cv.addEventListener("wheel", (e) => {
    e.preventDefault(); const x = e.clientX - cv.getBoundingClientRect().left - KEYW, side = e.shiftKey || Math.abs(e.deltaX) > Math.abs(e.deltaY);
    if (e.ctrlKey) { const t = R.x + x / R.step, p = pat(sel), least = p ? Math.min(5, (cv.clientWidth - KEYW) / (p.bars * STEPS + 1)) : 5; R.step = Math.max(least, Math.min(90, R.step * (e.deltaY < 0 ? 1.15 : .87))); return rollTo(t - x / R.step); }
    if (side) return rollTo(R.x + (e.deltaX || e.deltaY) / R.step);
    R.up = (Math.sign(R.up || 0) === Math.sign(e.deltaY) ? R.up : 0) + e.deltaY * 3 / 100; const rows = Math.trunc(R.up); if (!rows) return; R.up -= rows; R.top = Math.max(20, Math.min(127, R.top - rows)); drawRoll();
  }, { passive: false });
  const pickSnap = (v) => { R.snap = v; $$("#snap button").forEach(b => b.classList.toggle("on", +b.dataset.snap === v)); }; pickSnap(1);
  $$("#snap button").forEach(b => (b.onclick = () => pickSnap(+b.dataset.snap)));
  for (const k of ["chord", "scale"]) { const b = $("#" + k); b.classList.toggle("on", R[k]); b.onclick = () => { R[k] = !R[k]; b.classList.toggle("on", R[k]); }; }
}
/** Notes move as one block: none past an end of the pattern or the keyboard, so a chord keeps its shape. */
function rollBlock(notes, dt, dn, len) {
  const lo = Math.min(...notes.map(n => n[0])), hi = Math.max(...notes.map(n => n[0])), low = Math.min(...notes.map(n => n[2])), top = Math.max(...notes.map(n => n[2]));
  return [Math.max(-lo, Math.min(Math.max(0, len - R.snap - hi), dt)), Math.max(-low, Math.min(127 - top, dn))];
}
/** Ctrl+B: the picked notes once more, right after themselves. The pattern grows when they need it. */
function rollRepeat() {
  const p = pat(sel), k = R.ch, s = [...R.sel], a = Math.min(...s.map(n => n[0])), size = Math.max(...s.map(n => n[0] + n[1])) - a, one = s.every(n => n[0] === a), own = lnLen(p, k), by = one ? Math.max(size, R.snap) : size <= 4 ? 4 : size <= 8 ? 8 : Math.ceil((size - 1e-6) / STEPS) * STEPS;
  const more = s.map(n => [+(n[0] + by).toFixed(4), n[1], n[2], n[3]]), old = p.bars, bars = nbBars(old, Math.max(...more.map(n => n[0])) + 1), past = more.some(n => n[0] >= own), fit = more.filter(n => n[0] < bars * STEPS); if (!fit.length) return toast("The pattern is as long as it can be");
  edit(() => { const mine = p.roll[k]; if (past && p.lens) delete p.lens[k]; if (bars !== old) resize(p, bars); p.roll[k] = nbOver(mine, fit); R.sel = new Set(p.roll[k].filter(n => fit.some(m => m[0] === n[0] && m[2] === n[2]))); }); rollBorn([...R.sel]);
  const cv = $("#piano"), wide = (cv.clientWidth - KEYW) / R.step, end = Math.max(...fit.map(n => n[0] + n[1])); if (end > R.x + wide) R.x = Math.max(0, end - wide + 1); drawRoll(); if (bars !== old) toast(`The pattern is ${bars} bars now, to fit them`);
}
/** Keys while the piano roll is open. Returns true when it used the key. */
function rollKey(e) {
  if (chordKey(e)) return true;
  const p = pat(sel); if (view !== "roll" || !p || R.ch === null) return false;
  const k = e.key, ctrl = e.ctrlKey;
  if (ctrl && k.toLowerCase() === "a") { R.sel = new Set(rollReady(p).filter(n => n[0] < lnLen(p, R.ch))); drawRoll(); return true; }
  const there = (p.roll || {})[R.ch] || []; for (const n of [...R.sel]) if (!there.includes(n)) R.sel.delete(n); // gone since: undone, or changed elsewhere
  if (ctrl && k.toLowerCase() === "q") { if (!e.repeat) qtGo(R.snap); return true; }
  if (!ctrl && (k === "Home" || k === "End")) { rollTo(k === "Home" ? 0 : lnEnd(), true); return true; }
  if (!R.sel.size) return false;
  const change = (fn) => { snapshot(); fn(p.roll[R.ch]); queueSave(); lnRow(); drawRoll(); return true; };
  if (k === "Delete" || k === "Backspace") return change(ns => { rollGone([...R.sel]); p.roll[R.ch] = ns.filter(n => !R.sel.has(n)); if (!p.roll[R.ch].length) delete p.roll[R.ch]; R.sel.clear(); });
  if (k === "Escape") { R.sel.clear(); drawRoll(); return true; }
  if (k === "ArrowUp" || k === "ArrowDown") { const d = rollBlock([...R.sel], 0, (k === "ArrowUp" ? 1 : -1) * (e.shiftKey ? 12 : 1), lnLen(p, R.ch))[1]; return !d || change(() => { for (const n of R.sel) n[2] += d; }); }
  if (k === "ArrowLeft" || k === "ArrowRight") { const d = rollBlock([...R.sel], (k === "ArrowLeft" ? -1 : 1) * R.snap, 0, lnLen(p, R.ch))[0]; return !d || change(() => { for (const n of R.sel) n[0] = +(n[0] + d).toFixed(4); }); }
  if (ctrl && !e.shiftKey && "bd".includes(k.toLowerCase())) { rollRepeat(); return true; }
  return false;
}

// ── mixer ────────────────────────────────────────────────────────────────
let MX = [], fxAt = null;
/** FL may be busy for a moment: what was shown stays, and it's asked again. */
let mxT = 0;
let MIXING = false;
async function loadMixer(tries = 3) { clearTimeout(mxT); try { const got = await api("GET", "/mixer", undefined, { quiet: true }); if (got.length) { MX = got; mixColours(); } } catch { if (tries) mxT = setTimeout(() => loadMixer(tries - 1), 900); } renderMixer(); renderRecMix(); refreshBoxes(); renderDeck(); }
const strip = (i) => (P.mixer[i] = P.mixer[i] || { name: null, color: "", volume: null, pan: null, effects: {} });
// FL's fader: 0.8 is 0 dB, the top is +5.6 dB
const dB = (v) => (v < .005 ? "-inf" : (v >= .8 ? (v - .8) * 28 : 50 * Math.log10(v / .8)).toFixed(1));
async function finishMix() {
  if (MIXING) return; MIXING = true; $("#mix-finish").classList.add("mixing"); await save();
  try { await api("POST", "/studio/mix", {}, { quiet: true }); } catch (e) { mixEnds(); toast(e.message, true); }
}
function mixEnds() { MIXING = false; $("#mix-finish").classList.remove("mixing"); }
$("#mix-finish").onclick = finishMix;
function renderMixer() {
  if (!shows("mixer")) return;
  const box = $("#strips"), x = box.scrollLeft; box.replaceChildren();
  for (const m of MX) {
    const i = String(m.index), c = insertHex(m.index);
    const s = el("div", "strip" + (m.index ? "" : " master") + (fxAt && fxAt[0] === i ? " on" : "") + (MIXSEL === m.index ? " picked" : "")); s.dataset.insert = i; s.style.setProperty("--c", c); s.addEventListener("pointerdown", () => pickInsert(m.index));
    const name = el("input"); name.value = m.name; name.spellcheck = false; name.ariaLabel = "Insert name"; name.onchange = () => { m.name = name.value; edit(() => (strip(i).name = name.value.trim() || null)); };
    const slots = el("div", "slots");
    for (let k = 0; k < 10; k++) {
      const fx = (m.effects || {})[k], mix = (m.mix || {})[k]; if (!fx) continue;
      const b = btn(fx, "fx" + (mix && !mix[1] ? " off" : "") + (fxAt && fxAt[0] === i && fxAt[1] === k ? " on" : ""), () => { fxAt = [i, k]; renderMixer(); openEffect(i, k); if (DECK.on) deckTo(+i); }, fx + ". Right-click for more");
      fxHand(b, +i, k); const near = (d) => Object.keys(m.effects || {}).map(Number).filter(x => (m.effects[x] ? (d < 0 ? x < k : x > k) : false)).sort((x, y) => (y - x) * -d)[0];
      b.oncontextmenu = (e) => openMenu(e, [...(near(-1) !== undefined ? [["Move up", () => fxMove({ insert: +i, slot: k }, { insert: +i, slot: near(-1) })]] : []), ...(near(1) !== undefined ? [["Move down", () => fxMove({ insert: +i, slot: k }, { insert: +i, slot: near(1) + 1 })]] : []), ["Duplicate", () => fxMove({ insert: +i, slot: k }, { insert: +i, slot: k + 1 }, true)], ["Link on and off to a controller", () => mlLearn(`fx:${i}:${k}:on`)], ["Remove", () => mixEdit([{ do: "remove_effect", insert: +i, slot: k }]), "danger"], hmRow(+i)]); slots.append(b);
    }
    slots.append(btn("Add effect", "add", (e) => pickEffect(e, +i)));
    const turn = (what, on) => mixEdit([{ do: "strip", insert: +i, [what]: on }]), some = MX.some(x => x.solo), lights = el("div", "lights"), mute = btn("M", "mute" + (m.muted ? " on" : ""), () => turn("mute", !m.muted), m.muted ? "Unmute" : "Mute"), solo = btn("S", "solo" + (m.solo ? " on" : ""), () => turn("solo", !m.solo), m.solo ? "Solo off" : "Solo: hear only this");
    mute.ariaPressed = !!m.muted; solo.ariaPressed = !!m.solo; mute.ariaLabel = `Mute ${m.name}`; solo.ariaLabel = `Solo ${m.name}`; lights.append(mute, ...(m.index ? [solo] : [])); s.classList.toggle("quiet", !!m.muted || (some && !m.solo && m.index > 0));
    mute.dataset.ml = `mix:${i}:mute`; solo.dataset.ml = `mix:${i}:solo`; const pan = dial(m.pan, (v) => { m.pan = v; mlSay({ do: "level", to: `mix:${i}:pan`, v: (v + 1) / 2 }); mlTouch(`mix:${i}:pan`, (v + 1) / 2); }, (v) => edit(() => (strip(i).pan = v))); pan.dataset.ml = `mix:${i}:pan`;
    s.append(name, slots, lights, pan, fader(m, i));
    s.oncontextmenu = (e) => openMenu(e, [hmRow(+i), ["Show its devices", () => deckTo(+i)], ["Automate volume", () => automate({ on: "mixer", index: +i, param: "volume" }, `${m.name} volume`, m.volume)], ["Automate pan", () => automate({ on: "mixer", index: +i, param: "pan" }, `${m.name} pan`, (m.pan + 1) / 2)]]);
    box.append(s);
  }
  box.scrollLeft = x; hmSeat();
}
function fader(m, i) {
  const f = el("div", "fader"), read = el("small"); f.append(el("div", "level"), el("div", "cap"), read); f.title = "Drag, Shift for fine, double-click for 0 dB";
  const show = () => { f.style.setProperty("--v", m.volume); read.textContent = dB(m.volume); }; show(); f.dataset.ml = `mix:${i}:volume`; f.set = (v) => { m.volume = v; show(); };
  const set = (v) => { m.volume = v; show(); edit(() => (strip(i).volume = v)); };
  f.ondblclick = () => set(.8);
  drag(f, (dy, start) => { m.volume = Math.max(0, Math.min(1, start + dy / (f.clientHeight - 50))); show(); mlSay({ do: "level", to: f.dataset.ml, v: m.volume }); mlTouch(f.dataset.ml, m.volume); }, () => m.volume, () => set(+m.volume.toFixed(4)));
  return f;
}
function dial(value, live, done) {
  const d = el("div", "dial"); d.title = "Pan. Drag up or down, double-click for centre"; let v = value;
  const show = () => d.style.setProperty("--a", v * 135 + "deg"); show(); d.set = (x) => { v = x; show(); };
  d.ondblclick = () => { v = 0; show(); live(0); done(0); };
  drag(d, (dy, s) => { v = Math.max(-1, Math.min(1, s + dy / 90)); if (Math.abs(v) < .04) v = 0; show(); live(v); }, () => v, () => done(+v.toFixed(3)));
  return d;
}
function drag(node, move, start, end) {
  node.onpointerdown = (e) => {
    if (e.button) return; e.preventDefault(); const y = e.clientY, s = start(); let moved = false; node.classList.add("held");
    const mv = (ev) => { if (ev.clientY !== y) moved = true; if (moved) move((y - ev.clientY) * (ev.shiftKey ? .2 : 1), s); };
    const up = () => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); node.classList.remove("held"); if (moved) end(); };
    addEventListener("pointermove", mv); addEventListener("pointerup", up);
  };
}
async function mixEdit(edits) { await save(); try { await api("POST", "/studio/edit", { edits }); } catch { return false; } await pullSong(); await loadMixer(); return true; }
async function addEffect(insert, effect, fly, knobs) {
  const m = MX.find(x => x.index === insert); let slot = 0; while (m && (m.effects || {})[slot]) slot++;
  if (slot > 9) return toast("All ten slots are full", true);
  if (!await mixEdit([{ do: "effect", insert, slot, effect, ...(knobs ? { knobs } : {}) }])) return; const own = lyOf(((P.mixer[insert] || { effects: {} }).effects[slot] || {}).preset); effect = effect.split(/[\\/]/).pop().replace(/\.fst$/i, "");
  if (fly) await flyInto(fly, () => $$(`.strip[data-insert="${insert}"] .fx`).at(-1)); else popIn($$(`.strip[data-insert="${insert}"] .fx`).at(-1)); toast(own ? `${effect} is on` : APART ? `${effect} is on` : PROJ.open ? `${effect} added. Update FL to hear it` : `${effect} added. Open in FL to hear it`);
  fxAt = [String(insert), slot]; renderMixer(); if (!DECK.on || !deckNow() || deckNow().insert !== insert) openEffect(insert, slot);
}
/** What a mix reaches for first, so it doesn't start at "Edison". */
const FIRST_FX = ["Fruity Parametric EQ 2", "Fruity Limiter", "Fruity Compressor", "Maximus", "Fruity Reeverb 2", "Fruity Delay 3", "Fruity Filter", "Fruity Soft Clipper", "Fruity Multiband Compressor", "Fruity Chorus", "Fruity Stereo Shaper", "Fruity Blood Overdrive", "Fruity Phaser", "Fruity Flanger", "Gross Beat", "Fruity Delay 2", "Fruity Convolver", "Vocodex"];
function pickEffect(e, insert) {
  const find = el("input"), list = el("div", "pick-list"), take = (x) => { closePop(); addEffect(insert, x.name); }, rank = (p) => (FIRST_FX.indexOf(p.name) + 1) || 99; find.placeholder = "Search effects and presets"; find.spellcheck = false; let t, n = 0;
  const look = async () => {
    const me = ++n, q = find.value.trim().toLowerCase(), ws = q.split(/\s+/).filter(Boolean); let all, more = [];
    try { all = (await allPlugins()).list.filter(p => p.kind === "effect"); if (q) more = (await api("GET", `/plugins?kind=effect&limit=60&query=${encodeURIComponent(q)}`)).filter(x => !all.some(p => p.name === x.name)); } catch { return; } if (me !== n) return;
    const fronts = all.filter(p => ws.every(w => `${p.name} ${p.group}`.toLowerCase().includes(w))).sort((x, y) => rank(x) - rank(y));
    list.replaceChildren(...(fronts.length ? [fronted(fronts, (p) => p, take, "Add")] : []), ...(more.length ? [el("h4", "", "Presets")] : []), ...more.map(x => btn(x.name, "", () => take(x)))); if (!fronts.length && !more.length) list.append(el("p", "", "Nothing by that name"));
  };
  find.oninput = () => { clearTimeout(t); t = setTimeout(look, 120); };
  find.onkeydown = (ev) => { if (ev.key === "Enter") $("button", list)?.click(); if (ev.key === "Escape") closePop(); };
  openPop(e.currentTarget, [find, list], "picker swap-pop with-pics"); find.focus(); look();
}
function slider(label, value, done, text, auto) {
  const r = el("label", "knob"), i = el("input"); i.type = "range"; i.min = 0; i.max = 1; i.step = .001; i.value = value; i.style.setProperty("--p", value);
  const read = el("small", "", text || Math.round(value * 100) + "%");
  i.oninput = () => { i.style.setProperty("--p", i.value); read.textContent = Math.round(i.value * 100) + "%"; }; i.onchange = () => done(+i.value);
  r.append(el("span", "", label), read, i); if (auto) r.append(btn("Automate", "text", (e) => { e.preventDefault(); auto(); })); return r;
}

// ── automation, drawn on the playlist ────────────────────────────────────
function automate(target, name, value = .5) {
  const id = uid("a"), lane = freeLane(), v = Math.max(0, Math.min(1, value));
  edit(() => {
    while (P.lanes.length <= lane) P.lanes.push({ name: `Track ${P.lanes.length + 1}`, mute: false });
    P.lanes[lane].name = name.slice(0, 24); P.automation.push({ id, name, target, lane, start: startBar, bars: 8, points: [[0, v, 0], [32, v, 0]] });
  });
  goView("playlist"); requestAnimationFrame(() => landClips([id])); toast("Drag the points to shape it. Double-click adds one");
}
function autoEl(a) {
  const box = el("div", "auto" + (isPicked(a.id) ? " sel" : "") + (a.mute ? " mute" : "") + (together() && MIXSEL !== null ? (autoInsert(a) === MIXSEL ? " linked" : " unlinked") : "")), cv = el("canvas"), grip = el("div", "grip"); box.dataset.id = a.id; box.append(cv, el("span", "", a.name), grip);
  const w = () => a.bars * barPx - 2, h = () => box.clientHeight, beats = () => a.bars * 4, X = (b) => b / beats() * w(), Y = (v) => 5 + (1 - v) * (h() - 10);
  const place = () => { box.style.left = a.start * barPx + 1 + "px"; box.style.width = w() + "px"; }; place();
  const draw = () => {
    if (!h()) return; const g = sizeCanvas(cv, w(), h()); g.beginPath(); g.moveTo(X(a.points[0][0]), Y(a.points[0][1]));
    a.points.slice(1).forEach(([b, v], i) => {
      const [b0, v0, t] = a.points[i];
      for (let k = 1; k <= 12; k++) { const f = k / 12, c = t > 0 ? f ** (1 + t * 4) : t < 0 ? 1 - (1 - f) ** (1 - t * 4) : f; g.lineTo(X(b0 + (b - b0) * f), Y(v0 + (v - v0) * c)); }
    });
    g.strokeStyle = "#fbf5ea"; g.lineWidth = 1.6; g.stroke(); g.lineTo(X(a.points.at(-1)[0]), h()); g.lineTo(X(a.points[0][0]), h()); g.fillStyle = "#fbf5ea1a"; g.fill();
    g.fillStyle = "#ff8a3d"; for (const [b, v] of a.points) { g.beginPath(); g.arc(X(b), Y(v), 3.6, 0, 7); g.fill(); }
  };
  requestAnimationFrame(draw);
  const at = (e) => { const r = box.getBoundingClientRect(); return [(e.clientX - r.left) / w() * beats(), Math.max(0, Math.min(1, 1 - (e.clientY - r.top - 5) / (h() - 10))), e.clientX - r.left, e.clientY - r.top]; };
  const near = (e) => { const [, , x, y] = at(e); return a.points.findIndex(([b, v]) => Math.hypot(X(b) - x, Y(v) - y) < 10); };
  box.title = "Drag points to shape it, double-click to add one, drag it to move it. Right-click mutes, hold it for the menu";
  box.ondblclick = (e) => { const [b, v] = at(e); if (near(e) < 0) edit(() => { a.points.push([Math.round(b * 4) / 4, v, 0]); a.points.sort((p, q) => p[0] - q[0]); }); };
  rightClick(box, () => (isPicked(a.id) && pickedOnes().length > 1 ? muteItems(pickedOnes()) : muteItem(a)), (e) => {
    const i = near(e), cut = cutSpot(e, a, box); openMenu(e, manyMenu(e, a) || [["Duplicate to the right", () => repeatItems([a])], ...(cut !== null ? [["Split here", () => splitItems([a], cut)]] : []), [a.mute ? "Unmute" : "Mute", () => muteItem(a)], ...(i > 0 && i < a.points.length - 1 ? [["Remove point", () => edit(() => a.points.splice(i, 1))]] : []),
      ["Flip", () => edit(() => a.points.forEach(p => (p[1] = 1 - p[1])))], ["Delete", () => edit(() => (P.automation = P.automation.filter(x => x !== a))), "danger"]]);
  });
  box.onpointerdown = (e) => {
    if (e.button) return; e.stopPropagation();
    const i = e.target === grip || CUT.on || e.ctrlKey || e.metaKey ? -1 : near(e); if (i < 0) return itemDown(e, a, box, { draw });
    const before = JSON.stringify(P), x0 = e.clientX, y0 = e.clientY; let moved = false;
    const mv = (ev) => {
      if (Math.hypot(ev.clientX - x0, ev.clientY - y0) > 2) moved = true; if (!moved) return;
      const [b, v] = at(ev), lo = i ? a.points[i - 1][0] : 0, hi = i < a.points.length - 1 ? a.points[i + 1][0] : beats(); a.points[i][0] = i ? Math.max(lo, Math.min(hi, Math.round(b * 4) / 4)) : 0; a.points[i][1] = v; draw();
    };
    const up = () => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); if (moved) { snapshot(before); queueSave(); renderPlaylist(); } };
    addEventListener("pointermove", mv); addEventListener("pointerup", up);
  };
  return box;
}

// ── change a channel's sound, from the rack ───────────────────────────────
const ROLE_WORDS = { kick: ["kick"], snare: ["snare", "rim"], clap: ["clap", "snap"], hat: ["hat", "hh"], openhat: ["open", "oh"], tom: ["tom"], cymbal: ["crash", "ride", "cymbal"], perc: ["perc", "shaker", "conga", "bongo", "cowbell", "rim", "tamb"], bass: ["bass", "808", "sub"] };
const library = async () => LIB || (LIB = await api("GET", "/library"));
const soundNow = (ch) => { const i = P.rack[ch.index]; return i ? i.source || i.sound : ""; };
/** Sounds that could stand in for this channel's: presets of the same synth, or one-shots named like its role. */
async function likeThis(ch) {
  const now = soundNow(ch), synth = /[\\/]Generators[\\/]([^\\/]+)/i.exec(now);
  if (synth && !isSample(now)) { const name = synth[1].replace(/\.fst$/i, ""); return (await api("GET", `/plugins?kind=instrument&limit=1000&query=${encodeURIComponent(name)}`)).filter(s => s.plugin === name && s.preset); }
  const loop = /loop|\bbpm\b/i, all = (await library()).filter(s => (s.kind === "sample" || s.kind === "free") && (loop.test(now) || !loop.test(`${s.name} ${s.group}`)));
  const me = all.find(s => s.path === now), words = ROLE_WORDS[(AN.roles || {})[ch.index]] || [];
  const named = words.length ? all.filter(s => words.some(w => new RegExp(`(^|[^a-z])${w}`, "i").test(`${s.name} ${s.group}`))) : [];
  return named.length ? named : me ? all.filter(s => s.group === me.group) : [];
}
/** The arrows: try the next sound of the same sort, and hear it. */
async function nextSound(ch, by) {
  if (nextSound.busy) return; nextSound.busy = true;
  try {
    const now = soundNow(ch), list = await likeThis(ch), at = list.findIndex(s => s.path === now || (s.kind === "free" && now.endsWith(s.name)));
    if (!list.length) { toast("Nothing like it found. Use the swap button to pick one"); return; }
    const s = list[(at + by + (at < 0 && by < 0 ? 1 : 0) + list.length) % list.length]; if (s.kind !== "instrument") hear(s.path);
    await addSound(s.path, ch.index);
  } catch { /* said already */ } finally { nextSound.busy = false; }
}

// ── popover ──────────────────────────────────────────────────────────────
function openPop(from, nodes, cls = "") {
  if (cls !== "chord-pop" && CHD.list.length) chordDone();
  const p = $("#pop"), r = from.getBoundingClientRect(); p.className = cls; p.replaceChildren(...nodes); p.hidden = false;
  const x = Math.max(10, Math.min(innerWidth - p.offsetWidth - 10, r.left + r.width / 2 - p.offsetWidth / 2)), down = r.bottom + p.offsetHeight + 12 < innerHeight;
  p.style.left = x + "px"; p.style.top = Math.max(10, Math.min(innerHeight - p.offsetHeight - 10, down ? r.bottom + 8 : r.top - p.offsetHeight - 8)) + "px"; p.style.transformOrigin = `${r.left + r.width / 2 - x}px ${down ? 0 : "100%"}`;
  spring(p, [{ opacity: 0, transform: "scale(.6)" }, { opacity: 1, transform: "none" }], { ms: 520 });
}
const closePop = () => { $("#pop").hidden = true; if (CHD.list.length) chordDone(); };

// ── keys: the circle of fifths, with the original marked ─────────────────
function openKeys() {
  const now = songKey(), orig = P.original_key || now, m = /^(\w#?) (\w+)/.exec(now);
  if (!m) return toast("Add some notes first, then you can move them to any key");
  const box = el("div", "circle"), root = NOTE.indexOf(m[1]), rel = m[2] === "major" ? `${NOTE[(root + 9) % 12]} minor` : `${NOTE[(root + 3) % 12]} major`;
  for (let i = 0; i < 12; i++) for (const [mode, r, off] of [["major", 43, 0], ["minor", 28, 9]]) {
    const n = NOTE[(i * 7 + off) % 12], k = `${n} ${mode}`, a = i / 12 * 2 * Math.PI - Math.PI / 2;
    const b = btn(n + (mode === "minor" ? "m" : ""), `${mode}${k === now ? " now" : ""}${k === orig ? " orig" : ""}${k === rel ? " rel" : ""}`, () => setKey(k), k + (k === orig ? ", the original key" : k === rel ? ", the relative key" : ""));
    b.style.left = 50 + r * Math.cos(a) + "%"; b.style.top = 50 + r * Math.sin(a) + "%"; box.append(b);
  }
  box.append(el("div", "hub", now));
  const note = el("p"), mark = el("b", "orig-mark", orig); note.append("Original key ", mark, ". Chords, bass, melodies and tonal samples move; drums stay.");
  const row = el("div", "key-acts"); for (const [t, to] of [["Down", "-1"], ["Up", "+1"], ["Relative", "relative"], ["Original", "original"]]) row.append(btn(t, "btn", () => setKey(to)));
  openPop($("#key"), [box, note, row], "keys-pop");
  $$(".circle button").forEach((b, i) => spring(b, [{ transform: "translate(-50%,-50%) scale(0)" }, { transform: "translate(-50%,-50%)" }], { delay: i * 12 }));
}
async function setKey(to) {
  await save(); let r; try { r = await api("POST", "/studio/key", { to }); } catch { return; }
  await pullSong(); openKeys(); squash($("#key")); toast(`Now in ${r.key}`);
  $$(".clip").forEach((c, i) => spring(c, [{ transform: "translateY(-7px)" }, { transform: "none" }], { delay: Math.min(400, i * 12) }));
}
function renderKey() {
  tapLabels();
  const k = songKey(), b = $("#key"), moved = !!P.original_key && P.original_key !== k; b.textContent = k || "Key"; b.classList.toggle("moved", moved);
  b.title = moved ? `Original: ${P.original_key}. Click to change (Y)` : "Change the key (Y)";
}

// ── songs, FL, export ────────────────────────────────────────────────────
let PROJ = {};
let APART = false;  // FruityLang by itself: FL Studio is only somewhere a song can be exported to
async function loadProject() {
  try { PROJ = await api("GET", "/project", undefined, { quiet: true }); } catch { PROJ = {}; }
  if (PROJ.clicks !== undefined && !playing) showMetro(PROJ.clicks);
  showSync(PROJ.sync || { is: "closed", text: "" }); showSaved();
}
// The sync button: in step, being told, behind, or FL has something else. The server says when it changes
const SYNC = { synced: "In sync", working: "Syncing", behind: "Sync to FL", other: "Open in FL", closed: "Open in FL" };
function showSync(s) {
  const b = $("#open-fl"), was = b.dataset.sync; APART = s.is === "apart"; document.body.classList.toggle("apart", APART); b.hidden = APART; PROJ.sync = s; PROJ.current = s.is === "synced"; PROJ.open = PROJ.current || s.is === "behind" || (s.is === "working" && PROJ.open);
  b.dataset.sync = s.is; $("span", b).textContent = SYNC[s.is] || SYNC.closed; b.title = b.ariaLabel = s.text; b.disabled = s.is === "working" && !!PROJ.busy;
  if (was !== s.is && s.is === "synced") spring(b, [{ transform: "scale(.93)" }, { transform: "none" }], { ms: 420 });
}
async function openInFL() {
  if (playing && APART) stop(); await save(); if (!PROJ.current) job("working", "Opening in FL Studio");
  try { const r = await api("POST", "/project/open", undefined, { quiet: true }); if (r.same) toast(r.text); else job(r.opened ? "done" : "error", r.text); } catch (e) { job("error", e.message); }
  await pullSong().catch(quietly); loadChannels();
}
let jobT;
function job(phase, text, files = [], stop = "") {
  const j = $("#job"), b = $("button", j); clearTimeout(jobT); j.className = "show " + phase; $("span", j).textContent = text; b.hidden = !files.length;
  if (stop) { b.hidden = false; b.textContent = "Stop"; b.onclick = () => { b.hidden = true; api("POST", stop).catch(quietly); }; }
  if (files.length) { b.textContent = "Show file"; b.onclick = () => api("POST", "/project/show", { path: files[0] }).catch(quietly); }
  if (phase !== "working") { squash($("span", j)); jobT = setTimeout(() => (j.className = ""), files.length ? 15000 : phase === "error" ? 8000 : 3600); loadProject(); }
}
const KINDS = [["mp3", "MP3", "320 kbit/s, to share"], ["wav", "WAV", "24-bit, for a studio"], ["flac", "FLAC", "Full quality, half the size"], ["ogg", "OGG", "For games and the web"], ["mid", "MIDI", "The notes, a track for each channel"], ["flp", "FL Studio", "A project of its own to go on with in FL Studio"]];
const hasNotes = (p) => Object.values(p.rows || {}).some(r => r.some(Boolean)) || Object.values(p.roll || {}).some(r => r.length) || Object.values(p.notes || {}).some(r => r.length);
function openExport(p) {
  const pat = p && p.rows ? p : P.clips.length || (P.outside || []).length ? null : P.patterns.find(x => x.id === sel && hasNotes(x)) || P.patterns.find(hasNotes); // an empty playlist: the beat that's there
  const picks = new Set((localStorage.exports || "mp3,wav").split(",")), row = el("div", "formats"), act = btn("Export", "btn hot big"), note = el("p", "", ""), audio = () => ["mp3", "wav", "flac", "ogg"].some(f => picks.has(f)); let parts = false, by = "here";
  if (!PROJ.fl) picks.delete("flp");
  for (const [f, name, why] of KINDS) { if (f === "flp" && !PROJ.fl) continue; const b = btn(name, "fmt" + (picks.has(f) ? " on" : ""), () => { picks.has(f) ? picks.delete(f) : picks.add(f); b.ariaPressed = picks.has(f); b.classList.toggle("on", picks.has(f)); squash(b); says(); }, why); b.ariaPressed = picks.has(f); row.append(b); }
  const stems = toggle("Each channel as a file too", false, (v) => { parts = v; says(); }), own = toggle("Sound made by FL Studio", false, (v) => { by = v ? "fl" : "here"; act.textContent = "Export"; act.onclick = () => run(false); says(); });
  const choose = (k, all, was) => { const seg = el("div", "ex-seg"), one = all.some(([v]) => v === localStorage[k]) ? localStorage[k] : was; seg.dataset.v = one; for (const [v, t, why] of all) { const b = btn(t, v === one ? "on" : "", () => { seg.dataset.v = localStorage[k] = v; for (const x of seg.children) x.classList.toggle("on", x === b); squash(b); }, why); seg.append(b); } return seg; };
  const how = el("div", "ex-how"), loud = choose("exLoud", [["mix", "As mixed", "Exactly as you hear it"], ["stream", "Streaming", "Mastered to -14 LUFS, what Spotify and YouTube play at"], ["loud", "Loud", "Mastered to -9 LUFS, as loud as a finished record"]], "loud"), fine = choose("exFine", [["cd", "44.1 kHz", "24 bit: what music is released in"], ["video", "48 kHz", "24 bit, for video"], ["studio", "96 kHz", "The highest: WAV in 32-bit float, FLAC in 24 bit"]], "cd");
  how.append(el("span", "", "Loudness"), loud, el("span", "", "Quality"), fine);
  // some of it: the bars that loop, or the ones you say
  const whole = songLen(), part = el("div", "ex-seg"), nums = el("div", "ex-bars"), from = el("input"), to = el("input"), span = P.span; let some = "all"; from.type = to.type = "number"; from.min = to.min = 1; from.max = to.max = whole; from.value = span ? span[0] + 1 : 1; to.value = span ? span[0] + span[1] : whole; from.ariaLabel = "From bar"; to.ariaLabel = "To bar"; nums.append("Bars", from, "to", to, el("small", "", `of ${whole}`)); nums.hidden = true;
  for (const [v, t] of [["all", "All of it"], ...(span ? [["loop", `The loop, bars ${span[0] + 1} to ${span[0] + span[1]}`]] : []), ["bars", "Some bars"]]) { const b = btn(t, v === "all" ? "on" : "", () => { some = v; for (const x of part.children) x.classList.toggle("on", x === b); nums.hidden = v !== "bars"; if (v === "bars") { from.focus(); from.select(); } squash(b); }); part.append(b); }
  const barsNow = () => { if (some === "all" || pat || by === "fl") return {}; if (some === "loop") return { bars: [span[0], span[1]] }; const a = Math.max(1, Math.min(whole, Math.round(+from.value) || 1)), b = Math.max(1, Math.min(whole, Math.round(+to.value) || whole)); return { bars: [Math.min(a, b) - 1, Math.abs(b - a) + 1] }; };
  const says = () => { part.hidden = by === "fl" || !!pat; if (part.hidden) nums.hidden = true; how.hidden = !audio() || by === "fl"; stems.hidden = !audio() || by === "fl"; own.hidden = !audio() || !PROJ.fl || !!pat; note.textContent = by === "fl" ? "FL Studio renders the audio, with its own plugins. It closes for that." : parts && !stems.hidden ? "The channel files come before the master's effects. Together, they are the song before mastering." : "FruityLang makes it. Go on working meanwhile."; };
  const run = async (close) => {
    if (!picks.size) return toast("Pick a format first", true); localStorage.exports = [...picks].join();
    await save(); let r; try { r = await api("POST", "/project/export", { formats: [...picks].filter(f => by !== "fl" || !["mid", "flp"].includes(f)), close, by, ...(pat ? { pattern: pat.id } : {}), ...barsNow(), stems: parts && !stems.hidden, loud: loud.dataset.v, quality: fine.dataset.v }); } catch { return; }
    if (r.confirm) { note.textContent = r.text; act.textContent = "Close FL and export"; act.onclick = () => run(true); squash(act); } else { closePop(); job("working", "Getting ready"); }
  };
  act.onclick = () => run(false); says();
  const fl = btn("Open it in FL Studio", "btn big", () => { closePop(); openInFL(); }, "Writes the song as a new FL Studio project and opens it. The song here stays as it is"); fl.hidden = !APART || !PROJ.fl || !!pat;
  openPop($("#export"), [el("h3", "", pat ? `Export "${pat.name}"` : "Export the song"), row, part, nums, how, stems, own, note, act, fl], "export-pop");
}
async function startSong(body) {
  tryStop(); closePop(); dismiss(); if (!await saveFirst("starting a new song")) return; job("working", body.genre ? "Cooking it up" : "New song");
  try { const r = await api("POST", "/project/new", body, { quiet: true }); job("done", r.name); } catch (e) { job("error", e.message); return; }
  await arrive(); if (!Object.keys(body).length) bgOpen();
}
/** A genre picked in the side panel. An empty playlist gets a whole song; one with music in it is
    listened to and gets what that genre has and it doesn't. Nothing in it is replaced. */
async function pickGenre(g, from) {
  if (genNew || !P.clips.length) { genNew = false; await startSong({ genre: g.id }); return renderLibrary(); }
  if (GEN.busy) return; if (RC.phase !== "idle" || LS.on || HUM.on) return toast("Finish the recording first");
  GEN.busy = true; from?.classList.add("mixing"); job("working", `Listening, then adding ${g.name}`); const was = playing, at = bar; let r;
  try { await save(); r = await api("POST", "/studio/genre", { genre: g.id }, { quiet: true }); await pullSong(); } catch (e) { job("error", e.message); return; } finally { GEN.busy = false; from?.classList.remove("mixing"); }
  const f = r.found, fresh = ["Start a new one", () => { dismiss(); startSong({ genre: g.id }); }];
  if (!r.added.length) { job("done", `${g.name} is in already`); return say(`This song already has everything a ${g.name} track needs. Nothing changed.`, [["Try another arrangement", () => { dismiss(); showSide("arrange"); }], fresh]); }
  await loadChannels(); if (!shows("playlist")) goView("playlist"); const heads = r.clips.map(id => $(`#lanes .clip[data-id="${id}"]`)).filter(Boolean);
  for (const x of [heads[heads.length - 1], heads[0]]) x?.closest(".lane").scrollIntoView({ block: "nearest", inline: "nearest" });
  if (from && !still.matches) heads.filter((x, i, all) => all.findIndex(y => y.closest(".lane") === x.closest(".lane")) === i).slice(0, 5).forEach((x, i) => setTimeout(() => flyInto(flyFrom(from, { label: g.name, color: getComputedStyle(from).getPropertyValue("--c").trim() }), x), i * 90));
  landClips(r.clips); job("done", `${g.name} is in`); renderLibrary(); if (was) { if (mode === "song") paused = { bar: at, frac: 0 }; play(); }
  const list = r.added.length > 1 ? `${r.added.slice(0, -1).join(", ")} and ${r.added[r.added.length - 1]}` : r.added[0], [a, b] = r.tempo;
  say(`${f.sure ? `Heard ${f.key}, ${f.chords.join(" ")}. ` : ""}Added ${list} in ${g.name}.${r.kept_tempo ? " The tempo stays, because of the recording." : a !== b ? ` The tempo is now ${b}.` : ""}${r.muted ? " The last genre's beat is muted, not deleted." : ""}`, [["Undo", () => { dismiss(); timeTravel(undo, redo); }], fresh]);
}
async function arrive() { clearTimeout(saveT); dirty = false; selClip = null; sel = null; R.auto = ""; await pullSong().catch(quietly); goView("playlist"); landClips([...P.clips, ...P.automation].map(c => c.id)); await loadChannels(); loadProject(); if (libKind === "genres" && GEN) renderLibrary(); }

// ── browser: genres, sounds, synths, effects ─────────────────────────────
let GEN = null, lookT, genNew = false;  // genNew: the next genre starts a song of its own
function showBrowser(kind, on = true) {
  if (kind) { libKind = kind; $("#lib-search").value = ""; } localStorage.kind = libKind;
  const was = document.body.classList.contains("browse"); document.body.classList.toggle("browse", on); localStorage.browse = on ? "1" : "0"; $("#browser-toggle").classList.toggle("on", on);
  { const t = $("#side-toggle"); t.title = (on ? "Hide" : "Show") + " the side panel (B)"; t.setAttribute("aria-label", (on ? "Hide" : "Show") + " the side panel"); }
  if (on) loadLibrary(); if (!P || was === on) return;
  // The panel slides and the page follows it, in one movement (style.css). What is drawn to
  // measure keeps up by itself (wireWidths) and gets its final drawing when it has settled.
  const p = pat(sel); if (shows("rack") && p) $("#rows").style.setProperty("--cell", rackCell(p.bars * STEPS) + "px");
  document.body.classList.add("sliding"); clearTimeout(slideT); slideT = setTimeout(() => { document.body.classList.remove("sliding"); slid(); }, still.matches ? 0 : 400);
}
let slideT;
/** Only what is drawn to the width it has: the playlist and the mixer keep their sizes. */
function slid() {
  if (view === "plugins") return; if (view !== "playlist" && !inCollage(view)) return renderAll(); if (shows("rack")) renderRack(); if (shows("roll")) renderRoll();
}
/** The whole screen, and back. The app's own window does it; in a browser, the page does. */
async function fullScreen() {
  const own = window.pywebview && window.pywebview.api && window.pywebview.api.fullscreen; let on;
  try {
    if (own) on = await own();
    else { if (document.fullscreenElement) await document.exitFullscreen(); else await document.documentElement.requestFullscreen(); on = !!document.fullscreenElement; }
  } catch { return; }
  fullNow(on);
}
function fullNow(on) { document.body.classList.toggle("full", on); const b = $("#full"); b.title = (on ? "Leave full screen" : "Full screen") + " (F11)"; b.ariaLabel = on ? "Leave full screen" : "Full screen"; }
document.addEventListener("fullscreenchange", () => fullNow(!!document.fullscreenElement));
/** How wide the main area is, or will be once the side panel has finished moving. */
const mainWide = () => innerWidth - (parseFloat(getComputedStyle(document.body).getPropertyValue("--side")) || 0);
function wireWidths() {
  palWire();
  new ResizeObserver(() => { if (view === "record" && P) fitSong(); }).observe($("#rec-lanes"));
}
async function loadLibrary() {
  $$("#kinds button").forEach(b => b.classList.toggle("on", b.dataset.kind === libKind)); $("#lib-search").hidden = libKind === "genres";
  if (libKind === "files" && !FLS.at) { $("#lib-list").replaceChildren(el("div", "empty", "Looking")); return flGo(localStorage.fileAt); }
  if (libKind === "genres") { if (!GEN) try { GEN = await api("GET", "/templates"); } catch { return; } }
  else if ((libKind === "free" || libKind === "sample") && !LIB) { $("#lib-list").replaceChildren(el("div", "empty", "Looking through your sounds")); try { LIB = await api("GET", "/library"); } catch { return; } }
  renderLibrary();
}
/** One of a genre's written songs: hear its best bars, or start from it. */
const GTRY = { name: "", src: null, gain: null, turn: 0 };
const tryRow = (name) => [...document.querySelectorAll(".gen-song")].find(x => x.dataset.name === name);
function tryStop() {
  GTRY.turn++; tryRow(GTRY.name)?.classList.remove("on", "sounding"); GTRY.name = ""; const { src, gain } = GTRY; GTRY.src = null; if (!src) return;
  const A = ctx(); src.onended = null; gain.gain.setTargetAtTime(0, A.currentTime, .03); src.stop(A.currentTime + .2);
}
async function tryHear(name) {
  const again = GTRY.name === name; tryStop(); if (again) return; const turn = GTRY.turn; GTRY.name = name; tryRow(name)?.classList.add("on");
  try {
    const r = await fetch(`/api/v1/templates/${encodeURIComponent(name)}/hear`, { headers: { "X-Fruity-Token": TOKEN } }); if (!r.ok) throw new Error("gone");
    const A = ctx(), buf = await A.decodeAudioData(await r.arrayBuffer()); if (turn !== GTRY.turn) return; if (playing) stopSong();
    const s = A.createBufferSource(), g = A.createGain(), row = tryRow(name); s.buffer = buf; s.connect(g).connect(RC.bus); s.onended = tryStop; s.start(); GTRY.src = s; GTRY.gain = g;
    if (row) { row.style.setProperty("--long", buf.duration + "s"); row.classList.add("sounding"); }
  } catch { if (turn === GTRY.turn) { tryStop(); toast("That song can't be heard right now", true); } }
}
function songRow(g, s) {
  const row = el("div", "gen-song"), ear = btn("", "gs-hear", () => tryHear(s.name)), go = btn("", "gs-go", () => startSong({ genre: g.id, score: s.name }));
  row.dataset.name = s.name; ear.append(el("i")); ear.title = `Hear ${s.name}`; ear.setAttribute("aria-label", ear.title); go.title = `Start a song from ${s.name}`;
  go.append(el("b", "", s.name), el("small", "", `${s.tempo} BPM · ${s.key} · ${s.bars} bars`), el("span", "", s.about)); row.append(ear, go); return row;
}
const TIP = {
  files: "Sounds and MIDI files on this PC. Click to hear, drag onto the playlist. A copy is kept with FruityLang, so your song still plays if you move the file.",
  genres: "Press a genre for a new song, another one every time, on sounds picked by hand from FruityLang's own plugins. Or start from a written song under it: the round button lets you hear it first.",
  free: "Free to use in anything (CC0, from Sonic Pi and VCSL). Click to hear, drag to use.",
  sample: "Click to hear. Drag onto a track, or onto a channel to swap its sound.",
  instrument: "Drag into the rack, or onto a channel to swap its sound. A VST3 on this PC plays right here.",
  effect: "Drag onto a mixer strip.",
};
async function renderLibrary() {
  const list = $("#lib-list"), q = $("#lib-search").value.trim(), kind = libKind; $("#lib-tip").textContent = TIP[kind]; list.className = kind;
  if (kind === "files") return flDraw(list, q);
  if (kind === "genres") {
    if (!GEN) return;
    const has = P && P.clips.length, how = el("div", "seg gen-how");
    if (has) { $("#lib-tip").textContent = genNew ? TIP.genres : "FruityLang listens to your song and adds what the genre has and yours doesn't, in your key and over your chords. Your own parts stay as they are."; for (const [t, v] of [["Add to this song", false], ["New song", true]]) how.append(btn(t, v === genNew ? "on" : "", () => { genNew = v; renderLibrary(); })); }
    list.replaceChildren(...(has ? [how] : []), ...GEN.genres.map((g, i) => {
      const set = el("div", "gen-set"), b = btn("", "genre" + (has && !genNew && P.genre === g.id ? " now" : ""), () => pickGenre(g, b)), eq = el("i", "eq"); b.style.setProperty("--c", COLORS[i % COLORS.length]); b.style.setProperty("--beat", 60 / g.tempo + "s");
      eq.append(...Array.from({ length: 5 }, () => el("u"))); b.append(el("b", "", g.name), eq, el("span", "", g.about), el("small", "", `${g.tempo} BPM`)); b.oncontextmenu = (e) => openMenu(e, [...(has ? [["Add to this song", () => { genNew = false; pickGenre(g, b); }]] : []), ["Start a new song", () => startSong({ genre: g.id })]]); if (list.dataset.how !== String(genNew)) popIn(set, i * 28); set.style.setProperty("--c", COLORS[i % COLORS.length]); set.append(b); if (!has || genNew) set.append(...(g.songs || []).map(s => songRow(g, s))); return set;
    })); list.dataset.how = genNew; return;
  }
  const sounds = kind === "free" || kind === "sample"; let items;
  if (sounds) { const ws = q.toLowerCase().split(/\s+/); items = (LIB || []).filter(s => s.kind === kind && ws.every(w => `${s.name} ${s.group}`.toLowerCase().includes(w))).slice(0, 400); }
  else try { items = await api("GET", `/plugins?kind=${kind}&limit=200&query=${encodeURIComponent(q)}`); } catch { return; }
  if (kind !== libKind) return;
  let group = null; list.replaceChildren(); if (!sounds) { await lyReady; items = [...items.filter(isOurs), ...items.filter(s => !isOurs(s))]; } let shelf = list, theirs = null;
  for (const s of items) {
    const own = !sounds && isOurs(s);
    if (!sounds && own !== theirs) { theirs = own; group = null; if (own) list.append(shelf = el("section", "ours-shelf small")); else shelf = list; shelf.append(el("h4", "", own ? "FruityLang" : "FL Studio and other VSTs")); }
    if (s.group !== group && !(own && s.group === "FruityLang")) shelf.append(el("div", "group", (group = s.group)));
    const it = el("div", "item", s.name), what = sounds ? s.path : s.name; it.title = s.path; it.draggable = true;
    it.ondragstart = (e) => { e.dataTransfer.setData(kind === "effect" ? "text/fl-effect" : "text/fl-sound", what); e.dataTransfer.effectAllowed = "copy"; };
    if (sounds) it.onclick = () => hear(s.path); it.ondblclick = () => (kind === "effect" ? addEffect(fxAt ? +fxAt[0] : 1, s.name) : addSound(what)); shelf.append(it);
  }
  if (!items.length) list.append(el("div", "empty", "Nothing matches"));
}

function wireViews() {
  $$("#views button").forEach(b => (b.onclick = () => goView(b.dataset.view)));
  $("#key").onclick = () => ($("#pop").className === "keys-pop" && !$("#pop").hidden ? closePop() : openKeys()); $("#song").onclick = openSongs; $("#open-fl").onclick = openInFL; $("#export").onclick = openExport; $("#full").onclick = fullScreen;
  $("#browser-toggle").onclick = () => showBrowser(null, !document.body.classList.contains("browse")); $$("#kinds button").forEach(b => (b.onclick = () => showBrowser(b.dataset.kind))); if (localStorage.side === "loop") localStorage.side = "sounds";
  $("#lib-search").oninput = () => { clearTimeout(lookT); lookT = setTimeout(renderLibrary, 120); };
  $$("[data-hear]").forEach(b => (b.onclick = hearPattern));
  wireRoll(); wireLengths(); wireRecord();
  pillFor(view);
  if (VIEWS.includes(localStorage.view)) { view = localStorage.view; document.body.dataset.view = view; }
  wireCollage(); wireReference();
  if (TIP[localStorage.kind]) libKind = localStorage.kind;
  new ResizeObserver(movePuck).observe($("#views")); wireWidths();
  addEventListener("pointerdown", (e) => { if (!$("#pop").hidden && !e.target.closest("#pop, #key, #tempo")) closePop(); }, true);
  // every button gives under the finger and springs back
  addEventListener("pointerdown", (e) => {
    const b = e.target.closest("button"); if (!b || b.disabled || still.matches || b.closest(".circle")) return;
    const a = b.animate([{ transform: "none" }, { transform: "scale(.93, .86)" }], { duration: 90, fill: "forwards", easing: "ease-out" });
    addEventListener("pointerup", () => { a.cancel(); spring(b, [{ transform: "scale(.93, .86)" }, { transform: "none" }], { ms: 520 }); }, { once: true });
  }, true);
  addEventListener("keydown", (e) => {
    const k = e.key.toLowerCase();
    if (e.ctrlKey && k === "tab") { e.preventDefault(); e.stopPropagation(); switchStep(e.shiftKey); }
    else if (e.altKey && "123456789".includes(k)) { e.preventDefault(); goView(VIEWS[+k - 1]); }
    else if (k === "f11") { e.preventDefault(); if (!e.repeat) fullScreen(); }
    // an app window, so none of the browser's own keys
    else if (["f3", "f5", "f7"].includes(k) || (e.ctrlKey && k.length === 1 && "rpfgjuos+-=0".includes(k))) e.preventDefault();
  }, true);
  addEventListener("keyup", (e) => { if (e.key === "Control") switchEnd(); }, true);
  addEventListener("blur", switchEnd);
}

boot().then(() => { movePuck(); if (view === "plugins") loadPlugins(); if (view === "record") enterRecord(); if (view === "create") enterCreate(); if (view === "space") enterSpace(); if (view === "dj") enterDj(); if (view === "make") mkEnter(); else mkPill(); });
