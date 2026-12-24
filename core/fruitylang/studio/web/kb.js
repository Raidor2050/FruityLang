// The computer's keys as an instrument, as FL Studio's "typing keyboard to piano" is: a piano, a
// scale laid out in rows, a chord of the key on each key, or sixteen drum pads. Right-click the
// keyboard button at the top left to choose. On the Plugins page the keys play the plugin on stage.
//
// Every key that is down remembers what it played and on what, so its notes end where they began
// whatever changed in between: the view, the plugin, the layout. A note two keys share sounds once.
"use strict";

const KB = {
  mode: ["piano", "scale", "chords", "drums"].includes(localStorage.kbMode) ? localStorage.kbMode : "piano",
  root: (localStorage.kbRoot ?? "") === "" ? null : +localStorage.kbRoot, scale: localStorage.kbScale || "", voice: localStorage.kbVoice || "close",
  vel: Math.max(1, Math.min(127, +localStorage.kbVel || 100)), stage: localStorage.kbStage !== "off",
  held: new Map(),  // key code -> {notes, t (who plays them), pad (a drum channel)}
  hudT: 0, told: "", shows: [], restTill: 0,
};
const KB_ROWS = [
  ["Digit1", "Digit2", "Digit3", "Digit4", "Digit5", "Digit6", "Digit7", "Digit8", "Digit9", "Digit0", "Minus", "Equal"],
  ["KeyQ", "KeyW", "KeyE", "KeyR", "KeyT", "KeyY", "KeyU", "KeyI", "KeyO", "KeyP", "BracketLeft", "BracketRight"],
  ["KeyA", "KeyS", "KeyD", "KeyF", "KeyG", "KeyH", "KeyJ", "KeyK", "KeyL", "Semicolon", "Quote"],
  ["KeyZ", "KeyX", "KeyC", "KeyV", "KeyB", "KeyN", "KeyM", "Comma", "Period", "Slash"],
];
/** Scales and chords: the bottom row first, each row higher. */
const KB_LINES = [KB_ROWS[3].slice(0, 10), KB_ROWS[2].slice(0, 10), KB_ROWS[1].slice(0, 10)];
/** Drum pads, 4 by 4, the first at the bottom left as on an MPC or FL's FPC. */
const KB_PADS = [...KB_ROWS[3].slice(0, 4), ...KB_ROWS[2].slice(0, 4), ...KB_ROWS[1].slice(0, 4), ...KB_ROWS[0].slice(0, 4)];
const KB_GM = ["Kick", "Rim", "Snare", "Clap", "Snare", "Tom", "Hat", "Tom", "Pedal", "Tom", "Open", "Tom", "Tom", "Crash", "Tom", "Ride"];
const KB_FN = { BracketLeft: "oct−", BracketRight: "oct+", Minus: "soft", Equal: "hard" };
const KB_VELS = [32, 48, 64, 80, 100, 112, 127];
const KB_MODES = [["piano", "Piano", "FL Studio's two rows: Z to M, and Q to P an octave up"], ["scale", "Scale", "Only the notes of the key. Each row an octave higher"], ["chords", "Chords", "A chord of the key on each key: triads, then sevenths, then ninths"], ["drums", "Drums", "Sixteen pads, 4 by 4, from the bottom left"]];
const kbCap = (code) => ({ Minus: "-", Equal: "=", BracketLeft: "[", BracketRight: "]", Semicolon: ";", Quote: "'", Comma: ",", Period: ".", Slash: "/" })[code] || code.replace(/Key|Digit/, "");

/** The key scales and chords are in: chosen here, else the song's, else C minor. */
function kbKeyNow() {
  let s = null; try { s = P ? scaleNow() : null; } catch { s = null; }
  const name = PAL_SCALES[KB.scale] ? KB.scale : s ? Object.keys(SCALES).find(k => SCALES[k] === s.in) || "minor" : "minor"; return { root: KB.root ?? (s ? s.root : 0), name };
}
/** The rack's drum sounds: when the keys play one of them, each pad is one of them. */
const kbKit = () => (P ? CH.filter(c => (P.rack[c.index] ? isSample(soundOf(c)) : !isTune(c))).slice(0, 16) : []);

/** What a key plays in the chosen layout, for `t`: {notes, label, sub?, dark?, root?, pad?}, or null. */
function kbPlays(code, t) {
  if (t && t.plays) return t.plays(code);
  const low = lowNote();
  if (KB.mode === "piano") { const n = PIANO[code]; return n === undefined || low + n > 127 ? null : { notes: [low + n], label: noteName(low + n), dark: NOTE[(low + n) % 12].includes("#"), root: n % 12 === 0 }; }
  if (KB.mode === "drums") {
    const i = KB_PADS.indexOf(code); if (i < 0) return null; const kit = t && t.id === "ch" ? kbKit() : [];
    if (kit.some(c => c.index === playNow())) { const c = kit[i]; return c ? { notes: [], label: c.name, pad: c } : null; }  // pads are the rack's drums
    return { notes: [36 + i], label: KB_GM[i] };  // a kit in one instrument: the notes drum kits expect
  }
  const k = kbKeyNow(), r = KB_LINES.findIndex(line => line.includes(code)); if (r < 0) return null; const i = KB_LINES[r].indexOf(code);
  if (KB.mode === "scale") { const s = PAL_SCALES[k.name][1], d = i + r * s.length, n = low + k.root + s[d % s.length] + 12 * Math.floor(d / s.length); return n > 127 ? null : { notes: [n], label: noteName(n), root: d % s.length === 0 }; }
  if (i > 7) return null; const c = palStep(i % 7, 3 + r, k); if (!c) return null;
  const v = palVoiced(c[0], c[1], low + 18 + (i === 7 ? 12 : 0), VOICES[KB.voice] ? KB.voice : "close", 0); return { notes: v.keys, label: NOTE[c[0]] + c[1], sub: palRoman(i % 7, c[1]), root: i % 7 === 0 };
}

// ── who the keys play ────────────────────────────────────────────────────
/** The picked channel, everywhere: through the Record page's keys, so it is heard, shown and recorded. */
const KB_CH = {
  id: "ch", get name() { const c = chan(); return c ? c.name : "a sound"; }, get color() { const c = chan(); return c ? hexOf(c, null) : "#ff8a3d"; },
  on: (n, v, ms) => { noteOn(n, v, ms); squash($(".dock.on") || $(".row.keys .led")); }, off: (n, ms) => noteOff(n, ms),
  pad: (c, v) => { sendNote(c, ROOT, v); rollLight(ROOT, v, c); if (KR.on) { if (v) RC.log.push({ note: ROOT, vel: v, on: ctxNow(), off: null, ch: c.index }); else { const e = RC.log.findLast(x => x.ch === c.index && x.off === null); if (e) e.off = Math.max(e.on + .01, ctxNow()); } } if (v) squash($(`.row[data-ch="${c.index}"] .led`) || $(`.dock[data-ch="${c.index}"]`) || $(`.pad[data-ch="${c.index}"]`)); },
};
/** The rack channel that already plays one of FL's plugins: the one the keys play, if it is one. */
function kbChannelOf(p) {
  if (!P || !p) return null; const name = String(p.name).toLowerCase(), path = String(p.path || "").toLowerCase();
  const uses = (r) => { const s = String(r.source || r.sound || ""), g = /[\\/]Generators[\\/]([^\\/]+)/i.exec(s); return (path && s.toLowerCase() === path) || (g ? g[1] : s.split(/[\\/]/).pop().replace(/\.\w+$/, "")).toLowerCase() === name; };
  const all = P.rack.map((r, i) => (r && uses(r) ? i : -1)).filter(i => i >= 0); if (!all.length) return null; const i = all.includes(RC.ch) ? RC.ch : all[0];
  return CH.find(c => c.index === i) || { index: i, name: P.rack[i].name, away: true };
}
/** The instrument on the Plugins page's stage: ours plays right here, FL's through a channel that has it. */
function kbStageTarget() {
  const p = typeof staged === "undefined" ? null : staged; if (!KB.stage || !p || p.kind !== "instrument") return null; const f = LY.stage;
  if (f && !f.gone && f.p.kind === "instrument") return { id: "try", name: f.p.name, color: "#" + f.p.look.split(" ")[0], on: (n, v) => { f.key(n, v); f.down?.add(n); f.flash = Math.max(f.flash || 0, v / 127); }, off: (n) => { f.key(n, 0); f.down?.delete(n); } };
  const ch = kbChannelOf(p); if (ch) return { id: "ch:" + ch.index, name: ch.name, color: hexOf(ch, null), on: (n, v) => sendNote(ch, n, v), off: (n) => sendNote(ch, n, 0) };
  return { id: "none", name: p.name, none: true, on: () => { if (KB.told !== p.name) { KB.told = p.name; toast(`${p.name} isn't in the song yet. Add it to the rack and your keys play it`); } }, off: () => {} };
}
const kbStage = () => (view === "plugins" ? kbStageTarget() : null);
const kbTarget = () => PI.on ? PI.t : kbStage() || (typing && P && view !== "record" && !djHere() ? KB_CH : null);

// ── keys down and up ─────────────────────────────────────────────────────
const kbShares = (t, n) => [...KB.held.values()].some(h => h.t.id === t.id && h.notes.includes(n));
/** A key went down for `t`. True when it was one of the keys' own (a note, octave or velocity). */
function kbDown(e, t) {
  const code = e.code;
  if (code === "BracketLeft" || code === "BracketRight") { if (!e.repeat) kbOctave(code === "BracketLeft" ? -1 : 1); return true; }
  if (code === "Minus" || code === "Equal") { if (!e.repeat) kbVelocity(code === "Minus" ? -1 : 1); return true; }
  const x = kbPlays(code, t); if (!x) return false;
  if (e.repeat) return true;  // a held key's repeats are not more notes
  if (KB.held.has(code)) kbUp(code);  // its key-up went missing
  const fresh = x.notes.filter(n => !kbShares(t, n)); KB.held.set(code, { notes: x.notes, t, pad: x.pad });
  if (x.pad) t.pad(x.pad, KB.vel); else for (const n of fresh) t.on(n, KB.vel, e.timeStamp);
  kbLight(code, true, t); return true;
}
/** A key came up: its notes end, unless another key still holds them. */
function kbUp(code, ms) {
  const h = KB.held.get(code); if (!h) return false; KB.held.delete(code);
  if (h.pad) h.t.pad(h.pad, 0); else for (const n of h.notes) if (!kbShares(h.t, n)) h.t.off(n, ms);
  kbLight(code, false); return true;
}
const kbLetGo = () => [...KB.held.keys()].forEach(c => kbUp(c));
function kbOctave(d) { kbLetGo(); const was = RC.oct; shiftKeys(d); if (RC.oct === was) return toast(d < 0 ? "That's the lowest" : "That's the highest"); kbShow(true); }
function kbVelocity(d) { const i = KB_VELS.findIndex(v => v >= KB.vel), at = Math.max(0, Math.min(KB_VELS.length - 1, (i < 0 ? KB_VELS.length - 1 : i) + d)); KB.vel = KB_VELS[at]; localStorage.kbVel = KB.vel; kbShow(true); }

/** One listener for the whole window, ahead of the shortcuts: while the keys play, note keys are notes. */
function kbKeyEvent(e) {
  if (e.type === "keyup") { if (kbUp(e.code, e.timeStamp)) { e.preventDefault(); e.stopImmediatePropagation(); } return; }
  if (view === "record" || /INPUT|TEXTAREA|SELECT/.test(e.target.tagName) && e.target.type !== "range" || e.target.isContentEditable || !$("#help").hidden) return;  // Record has its own keys
  if (e.ctrlKey || e.metaKey || e.altKey || e.shiftKey) return;  // Shift: the shortcuts, as in FL
  const t = kbTarget(); if (t && kbDown(e, t)) { e.preventDefault(); e.stopImmediatePropagation(); }
}
for (const kind of ["keydown", "keyup"]) addEventListener(kind, kbKeyEvent, true);
addEventListener("blur", kbLetGo); document.addEventListener("visibilitychange", () => { if (document.hidden) kbLetGo(); });
new MutationObserver(() => { kbLetGo(); kbHudHide(); kbShow(); }).observe(document.body, { attributes: true, attributeFilter: ["data-view"] });

// ── what each key plays, lit while it is held ────────────────────────────
function kbMap(t = kbTarget() || KB_CH) {
  const box = el("div", "kb-map " + KB.mode); box.style.setProperty("--c", t.color || "#ff8a3d");
  KB_ROWS.forEach((row, r) => {
    const line = el("div", "kb-row"); line.style.setProperty("--in", [0, .5, .8, 1.3][r]);
    for (const code of row) { const x = kbPlays(code, t), fn = KB_FN[code], cap = el("i", "kb-cap" + (x ? " live" : fn ? " fn" : "") + (x && x.dark ? " dark" : "") + (x && x.root ? " root" : "") + (KB.held.has(code) ? " down" : "")); cap.dataset.code = code; cap.append(el("b", "", kbCap(code)), el("small", "", x ? x.label : fn || "")); if (x) cap.title = x.sub ? `${x.sub}: ${x.label}` : x.label; line.append(cap); }
    box.append(line);
  });
  return box;
}
function kbSays(t) {
  const k = kbKeyNow(), key = `${NOTE[k.root]} ${PAL_SCALES[k.name][0].toLowerCase()}`, how = { piano: "Piano", scale: key, chords: `Chords in ${key}`, drums: "Drum pads" }[KB.mode], head = el("div", "kb-head");
  head.append(el("b", "", t.name), el("span", "", [how, KB.mode === "drums" ? "" : noteName(lowNote()), `velocity ${KB.vel}`].filter(Boolean).join(" · "))); head.style.setProperty("--c", t.color || "#ff8a3d"); return head;
}
function kbLight(code, on, t) {
  for (const c of $$(`.kb-map [data-code="${code}"]`)) { c.classList.toggle("down", on); if (on && !still.matches) spring(c, [{ transform: "translateY(3px) scale(1.12, .78)" }, { transform: "none" }], { ms: 460 }); }
  if (!on) { if ($("#kb-hud.show")) { clearTimeout(KB.hudT); KB.hudT = setTimeout(kbHudHide, 120); } return; }  // the note is over, and so is the picture
  if (PI.on || shows("roll") || $(".kb-strip") && view === "plugins") return;
  if (!$("#kb-hud.show")) {  // ten times in a minute is enough: then it rests for a minute
    const now = performance.now(); if (now < KB.restTill) return; KB.shows = [...KB.shows.filter(x => now - x < 60000), now]; if (KB.shows.length >= 10) { KB.restTill = now + 60000; KB.shows = []; }
  }
  kbHud(t); clearTimeout(KB.hudT); KB.hudT = setTimeout(kbHudHide, 700);
}
/** Up from the bottom left with the first note, and away again with it: what the keys do. */
function kbHud(t = kbTarget() || KB_CH, again) {
  let h = $("#kb-hud"); if (!h) { h = el("div"); h.id = "kb-hud"; h.ariaHidden = "true"; document.body.append(h); }
  if (!h.classList.contains("show") || again) { h.replaceChildren(kbSays(t), kbMap(t)); h.style.setProperty("--c", t.color || "#ff8a3d"); requestAnimationFrame(() => h.classList.add("show")); }
}
function kbHudHide() { $("#kb-hud")?.classList.remove("show"); }
/** On the stage of the Plugins page: always there while an instrument is. */
function kbStrip(p) {
  if (!KB.stage || !p || p.kind !== "instrument") return document.createTextNode(""); const t = kbStageTarget() || KB_CH, box = el("div", "kb-strip"), head = kbSays(t);
  head.append(btn(KB_MODES.find(m => m[0] === KB.mode)[1], "kb-mode", (e) => kbMenu(e.currentTarget), "Piano, scale, chords or drum pads"));
  box.append(head, kbMap(t), el("small", "", t.none ? "Add it to the rack, then your keys play it" : "Your keys play it. Shift for shortcuts, [ ] octave, - = velocity")); return box;
}
/** Something changed: the octave, the layout. Everything that shows the keys follows. */
function kbShow(flash) {
  const s = $("#stage-info .kb-strip"); if (s && typeof staged !== "undefined") s.replaceWith(kbStrip(staged));
  const t = $("#typing"), live = kbStage(); t.classList.toggle("live", !!live && !live.none); if (live && !live.none) t.style.setProperty("--c", live.color); else if (typeof markPlayed === "function") markPlayed();
  if ($("#kb-hud.show") || flash && !$("#stage-info .kb-strip")) { const now = kbTarget(); if (now || view === "record") kbHud(now || KB_CH, true); if (flash) { clearTimeout(KB.hudT); KB.hudT = setTimeout(kbHudHide, 1800); } }
  if (view === "record" && P) renderPiano();
  const p = $("#pop"); if (!p.hidden && p.classList.contains("kb-pop")) { const at = p.scrollTop; p.replaceChildren(...kbMenuItems()); p.scrollTop = at; }
}

// ── the notes you play, on the piano roll ─────────────────────────────────
/** Notes that sound under your fingers: note -> {c: colour, vel, off: when it was let go}. */
const LIT = new Map(); let litRaf = 0;
const LIT_FADE = 320;
function rollLight(n, vel, ch) {
  if (vel) LIT.set(n, { c: hexOf(ch || {}, null) || "#ff8a3d", vel, off: 0 }); else { const l = LIT.get(n); if (!l) return; l.off = performance.now(); }
  if (!shows("roll")) { if (!vel) LIT.delete(n); return; }
  if (vel) { const rows = Math.floor(($("#piano").clientHeight - VELH) / R.row); if (rows > 4) { if (n > R.top - 1) R.top = Math.min(127, n + 2); else if (n < R.top - rows + 2) R.top = Math.max(rows, n + rows - 3); } }  // never off the screen
  if (!litRaf) litRaf = requestAnimationFrame(litDraw);
}
function litDraw() {
  const now = performance.now(); let fading = false; for (const [n, l] of LIT) if (l.off) { if (now - l.off > LIT_FADE) LIT.delete(n); else fading = true; }
  if (shows("roll")) drawRoll(); litRaf = fading ? requestAnimationFrame(litDraw) : 0;
}
/** Every note that sounds now: the ones the pattern plays, then yours on top. */
function litNow(mine, color) {
  const out = new Map(); if (playing && R.now !== null) for (const n of mine) if (rollSounds(n)) out.set(n[2], { c: color, a: 1 });
  const now = performance.now(); for (const [n, l] of LIT) out.set(n, { c: l.c, a: l.off ? Math.max(0, 1 - (now - l.off) / LIT_FADE) : 1, mine: true }); return out;
}
/** Is a note under the line now? The very short ones stay lit for half a step, or nobody saw them. */
const rollSounds = (n) => R.now >= n[0] - .02 && R.now < n[0] + Math.max(n[1], .5);

// ── the menu: right-click the keyboard button ────────────────────────────
function kbMenu(from = $("#typing")) { openPop(from, kbMenuItems(), "kb-pop"); }
function kbMenuItems() {
  const t = kbTarget() || KB_CH, k = kbKeyNow(), set = (fn) => { kbLetGo(); fn(); kbShow(); };
  const seg = (items, now, pick) => { const s = el("div", "seg"); s.append(...items.map(([v, label, title]) => btn(label, v === now ? "on" : "", () => set(() => pick(v)), title))); return s; };
  const out = [el("h3", "", "Your keys"), seg(KB_MODES, KB.mode, (v) => (KB.mode = localStorage.kbMode = v))];
  if (KB.mode === "scale" || KB.mode === "chords") {
    const key = el("div", "pal-key kb-key"), root = el("select"), scale = el("select"); root.ariaLabel = "Key"; scale.ariaLabel = "Scale";
    root.append(new Option("Song's key", "", false, KB.root === null), ...NOTE.map((n, i) => new Option(n, i, false, KB.root === i))); scale.append(new Option(`Song's (${PAL_SCALES[k.name][0].toLowerCase()})`, "", false, !KB.scale), ...Object.entries(PAL_SCALES).map(([id, [name]]) => new Option(name, id, false, KB.scale === id)));
    root.onchange = () => set(() => { KB.root = root.value === "" ? null : +root.value; localStorage.kbRoot = root.value; }); scale.onchange = () => set(() => { KB.scale = localStorage.kbScale = scale.value; }); key.append(root, scale); out.push(key);
  }
  if (KB.mode === "chords") out.push(el("small", "", "Voicing"), seg(Object.entries(VOICES).map(([id, [name]]) => [id, name]), KB.voice, (v) => (KB.voice = localStorage.kbVoice = v)));
  out.push(el("small", "", "Velocity"), seg([[48, "Soft"], [80, "Medium"], [100, "Firm"], [127, "Full"]], KB.vel, (v) => { KB.vel = v; localStorage.kbVel = v; }));
  if (KB.mode !== "drums") { const oct = el("div", "seg kb-oct"); oct.append(btn("−", "", () => kbOctave(-1), "An octave lower ([)"), el("span", "", `Starts at ${noteName(lowNote())}`), btn("+", "", () => kbOctave(1), "An octave higher (])")); out.push(oct); }
  out.push(kbSays(t), kbMap(t), toggle("Keys play the picked sound everywhere", typing, (v) => setTyping(v)), toggle("On Plugins, keys play the plugin on stage", KB.stage, (v) => set(() => { KB.stage = v; localStorage.kbStage = v ? "on" : "off"; })), el("small", "", "[ and ] change octave, - and = velocity. Hold Shift for the shortcuts"));
  return out;
}
$("#typing").addEventListener("contextmenu", (e) => { e.preventDefault(); e.stopPropagation(); kbMenu(); });
