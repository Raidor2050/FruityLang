// How a blank song begins: six ways in, a small drum machine to click a groove into, and a groove
// that is tapped in: kicks, hats, claps, then a chord, then back to the playlist with it all there.
// This file is loaded first, so that its keys come before every other one while it is open.
"use strict";
const BG = { on: false, box: null, stage: "", kit: null, tempo: 120, hits: {}, chords: [], run: false, t0: 0, next: 0, timer: 0, raf: 0, skip: new Set(), bufs: {}, only: null, part: 0, held: new Set(), take: new Set(), settle: 0, armed: false, keys: 0, busy: false, count: false };
const BG_TAPS = [["kick", "Tap the kicks", "The low thump. Start with the first beat."], ["hat", "Now the hats", "The quick ticks on top. Eight even taps always work."], ["clap", "Now the claps", "Beats 2 and 4 are where most songs have them."]];
const BG_NAMES = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"];
const BG_READY = [["Am", [57, 60, 64]], ["F", [53, 57, 60]], ["C", [55, 60, 64]], ["G", [55, 59, 62]], ["Dm", [57, 62, 65]], ["Em", [55, 59, 64]]];
const bgSome = () => Object.values(BG.hits).some(r => r.some(Boolean)), bgStep = () => 15 / BG.tempo, bgRow = (p) => (BG.hits[p] ||= Array(16).fill(0));
const bgPart = (p) => BG.kit.parts.find(x => x.part === p);

/** What a chord is called: the triads and sevenths people play, else its notes. */
function bgCalled(notes) {
  const set = [...new Set(notes.map(n => n % 12))], low = Math.min(...notes) % 12;
  for (const r of [low, ...set]) { const k = set.map(n => (n - r + 12) % 12).sort((a, b) => a - b).join(); const t = { "0,4,7": "", "0,3,7": "m", "0,3,6": "dim", "0,4,8": "aug", "0,5,7": "sus4", "0,2,7": "sus2", "0,4,7,10": "7", "0,4,7,11": "maj7", "0,3,7,10": "m7", "0,3,6,10": "m7b5", "0,2,4,7": "add9", "0,2,3,7": "madd9", "0,7": "5" }[k]; if (t !== undefined) return BG_NAMES[r] + t; }
  return [...notes].sort((a, b) => a - b).map(n => BG_NAMES[n % 12]).join(" ");
}

// ── opening and leaving ──────────────────────────────────────────────────
async function bgOpen(stage = "home") {
  if (BG.on || !P) return; if (playing) stopSong();
  Object.assign(BG, { on: true, hits: {}, chords: [], stage: "", part: 0, only: null, busy: false, armed: false, count: false }); closePop();
  const box = BG.box = el("div"); box.id = "begin"; box.tabIndex = -1; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Start a song"); document.body.append(box); box.focus({ preventScroll: true });
  requestAnimationFrame(() => box.classList.add("in")); if (!await bgKit("")) return bgClose(); if (BG.on) bgShow(stage);
}
async function bgKit(genre) {
  let k; try { k = await api("GET", "/studio/start" + (genre ? "?genre=" + encodeURIComponent(genre) : "")); } catch { return false; }
  BG.kit = k; BG.tempo = k.tempo; ctx(); await Promise.all(k.parts.map(async p => (BG.bufs[p.part] = await loadBuf(p.sound)))); return true;
}
function bgClose(then) {
  if (!BG.on) return; bgHalt(); bgKeysOff(); BG.on = false; cancelAnimationFrame(BG.raf); clearTimeout(BG.settle); const box = BG.box; BG.box = null; box.classList.remove("in"); box.classList.add("out"); setTimeout(() => box.remove(), 420); if (then) then();
}
function bgShow(stage) {
  BG.stage = stage; const box = BG.box, page = el("div", "bg-page p-" + stage); clearTimeout(BG.settle); BG.held.clear(); BG.take.clear(); BG.armed = false; if (stage !== "chord") bgKeysOff();
  const x = btn("", "bg-x", () => (stage === "home" ? bgClose() : (bgHalt(), bgShow("home"))), stage === "home" ? "Start with an empty playlist (Esc)" : "Back (Esc)"); x.append(el("span", "", stage === "home" ? "Empty playlist" : "Back"));
  page.append(...({ home: bgHome, tap: bgTap, chord: bgChord })[stage]()); box.replaceChildren(x, page); cancelAnimationFrame(BG.raf); bgDraw(); box.focus({ preventScroll: true });
}

// ── the clock: the page plays the drums itself ───────────────────────────
function bgRun() {
  if (BG.run) return; const c = ctx(); BG.run = true; BG.next = 0; BG.t0 = c.currentTime + .12; BG.skip.clear(); BG.timer = setInterval(bgFeed, 25); bgFeed(); bgPlaySays();
}
function bgHalt() { if (!BG.run) return; BG.run = false; clearInterval(BG.timer); bgPlaySays(); }
function bgFeed() {
  const c = ctx(), len = bgStep(); while (BG.t0 + BG.next * len < c.currentTime + .11) {
    const n = BG.next++, at = Math.max(c.currentTime, BG.t0 + n * len), s = n % 16;
    if (BG.count && s % 4 === 0) click(at, s === 0);
    for (const [part, row] of Object.entries(BG.hits)) if (row[s] && !BG.skip.delete(part + n)) bgHit(part, at, row[s], BG.stage === "chord" ? .55 : 1);
  }
}
function bgHit(part, at, vel = 100, soft = 1) { const b = BG.bufs[part], p = bgPart(part); if (b && p) sound(b, at, { vel, gain: p.volume * soft }); }
/** Which step is heard now, with its fraction. */
const bgNow = (ms) => (ctxNow(ms) - outLag() - BG.t0) / bgStep();
function bgTempo(v) { const n = Math.max(60, Math.min(200, Math.round(v) || 120)); if (n === BG.tempo) return; const at = BG.run ? bgNow() : 0; BG.tempo = n; if (BG.run) { const c = ctx(); BG.t0 = c.currentTime - outLag() - at * bgStep(); BG.next = Math.max(0, Math.ceil((c.currentTime - BG.t0) / bgStep())); } const x = $(".bg-bpm b", BG.box); if (x) x.textContent = n; }
function bgPlaySays() { const b = BG.box && $(".bg-play", BG.box); if (b) { b.classList.toggle("on", BG.run); b.ariaLabel = BG.run ? "Stop" : "Play"; } }

// ── the first page ───────────────────────────────────────────────────────
const BG_ICONS = {
  make: '<circle cx="23" cy="25" r="14"/><path d="M23 11c1-6 7-8 12-6-2 6-7 8-12 6M18 22v3M28 22v3M17 30c3 4 9 4 12 0"/>',
  chord: '<path d="M8 34V18M18 34V10M28 34V14M38 34V22"/>', vst: '<circle cx="16" cy="20" r="9"/><path d="M16 20 22 13"/><circle cx="36" cy="26" r="6"/><path d="M36 26v-5"/>', hum: '<path d="M4 24c4-14 7-14 10 0s6 12 9-2 6-10 8 1 5 6 11-3"/>',
  voice: '<rect x="17" y="6" width="12" height="20" rx="6"/><path d="M10 20c0 9 6 13 13 13s13-4 13-13M23 33v7"/>', genre: '<circle cx="23" cy="22" r="15"/><circle cx="23" cy="22" r="5"/><path d="M23 12a10 10 0 0 1 10 10"/>', tap: '<circle cx="23" cy="24" r="6"/><circle cx="23" cy="24" r="13"/><circle cx="23" cy="24" r="19"/>',
};
function bgHome() {
  const ways = [["make", "Make it with me", "A few questions, and you have a song", () => bgClose(() => goView("make"))], ["chord", "Put down a chord", "Play one, or pick one that's ready", () => bgShow("chord")], ["vst", "Pick a VST", "Find a sound and play it", () => bgClose(() => goView("plugins"))], ["hum", "Hum a tune", "It becomes notes you can change", () => bgClose(() => { goView("playlist"); setTimeout(() => humStart(0), 450); })], ["voice", "Record your voice", "Opens the Record page", () => bgClose(() => goView("record"))], ["genre", "Pick a genre", "A whole song to make yours", () => bgClose(() => { showSide("sounds"); genNew = true; showBrowser("genres"); })], ["tap", "Tap in a groove", "Kicks, hats, claps, then a chord", () => { BG.hits = {}; BG.chords = []; BG.part = 0; bgShow("tap"); }]];
  const grid = el("div", "bg-ways"); ways.forEach(([id, a, b, f], i) => { const n = btn("", "bg-way w-" + id, f); n.style.setProperty("--i", i); n.innerHTML = `<svg viewBox="0 0 46 44" aria-hidden="true">${BG_ICONS[id]}</svg>`; n.append(el("b", "", a), el("small", "", b)); grid.append(n); });
  return [el("h1", "", "How do you want to start?"), grid, bgMachine()];
}
function bgMachine() {
  const box = el("section", "bg-drums"), head = el("div", "bg-head"), play = btn("", "bg-play", () => (BG.run ? bgHalt() : bgRun()), "Play or stop (Space)"), kits = el("div", "bg-kits"), rows = el("div", "bg-grid"); play.innerHTML = '<svg viewBox="0 0 16 16"><path class="go" d="M4 2.5v11l9-5.500z"/><path class="no" d="M4 3h8v10H4z"/></svg>';
  for (const k of BG.kit.kits) kits.append(btn(k.name, k.id === BG.kit.genre ? "on" : "", async (e) => { const all = $$("button", kits); all.forEach(b => b.classList.toggle("on", b === e.currentTarget)); const was = BG.run; bgHalt(); if (await bgKit(k.id) && BG.on) { const x = $(".bg-bpm b", BG.box); if (x) x.textContent = BG.tempo; if (was) bgRun(); } }));
  const bpm = el("div", "bg-bpm"); bpm.append(btn("−", "", () => bgTempo(BG.tempo - 2), "Slower"), el("b", "", BG.tempo), el("small", "", "BPM"), btn("+", "", () => bgTempo(BG.tempo + 2), "Faster")); bpm.onwheel = (e) => { e.preventDefault(); bgTempo(BG.tempo - Math.sign(e.deltaY)); };
  head.append(play, kits, bpm); let paint = null; addEventListener("pointerup", () => (paint = null));
  for (const p of BG.kit.parts) {
    const row = el("div", "bg-row"), name = btn(p.name, "bg-name", () => bgHit(p.part, ctx().currentTime), "Hear it"); row.style.setProperty("--c", p.color); row.append(name);
    for (let s = 0; s < 16; s++) {
      const c = btn("", "bg-step" + (s % 4 ? "" : " beat") + (bgRow(p.part)[s] ? " on" : "")); c.dataset.at = p.part + s; c.ariaLabel = `${p.name}, step ${s + 1}`; c.ariaPressed = !!bgRow(p.part)[s];
      const set = (v) => { if (!!bgRow(p.part)[s] === v) return; bgRow(p.part)[s] = v ? (s % 4 ? 88 : 108) : 0; c.classList.toggle("on", v); c.ariaPressed = v; if (v && !BG.run) bgHit(p.part, ctx().currentTime, bgRow(p.part)[s]); bgCan(); };
      c.onpointerdown = (e) => { e.target.releasePointerCapture?.(e.pointerId); paint = !bgRow(p.part)[s]; set(paint); }; c.onpointerenter = () => { if (paint !== null) set(paint); }; c.onclick = (e) => { if (!e.detail) set(!bgRow(p.part)[s]); }; row.append(c);
    }
    rows.append(row);
  }
  const foot = el("div", "bg-foot"); foot.append(el("p", "", "Or click in a groove right here. Drag to paint."), btn("Add a chord to it", "btn bg-need", () => { BG.chords = []; bgShow("chord"); }), btn("Put it in the song", "btn hot bg-need", bgDone)); box.append(head, rows, foot); setTimeout(() => { bgCan(); bgPlaySays(); }); return box;
}
function bgCan() { for (const b of $$(".bg-need", BG.box || document.createElement("i"))) b.disabled = !bgSome(); }

// ── tapping ──────────────────────────────────────────────────────────────
function bgStrip(at) { const s = el("ol", "bg-strip"); ["Kicks", "Hats", "Claps", "Chord"].forEach((n, i) => s.append(el("li", i < at ? "done" : i === at ? "now" : "", n))); return s; }
function bgTap() {
  const [part, title, tip] = BG_TAPS[BG.part], pad = btn("", "bg-pad", null, "Tap here, or press Space"), cv = el("canvas"), acts = el("div", "bg-acts"); BG.count = true; bgRow(part); bgRun();
  pad.style.setProperty("--c", bgPart(part).color); pad.append(cv, el("span", "", "Space")); pad.onpointerdown = (e) => { e.preventDefault(); bgTapped(e.timeStamp); };
  const next = btn(BG.part < 2 ? `Next: ${["hats", "claps"][BG.part]}` : "Next: a chord", "btn hot", bgNext, "Enter"); acts.append(btn("Clear these", "btn", bgWipe, "Backspace"), next);
  return [bgStrip(BG.part), el("h1", "", title), el("p", "bg-tip", tip), pad, acts, el("p", "bg-keys", "Space taps, Backspace clears, Enter goes on. It keeps going round, so add a few each time.")];
}
function bgTapped(ms) {
  if (!BG.run) return; const c = ctx(), part = BG_TAPS[BG.part][0], n = Math.max(0, Math.round(bgNow(ms))), s = n % 16, row = bgRow(part), fresh = !row[s]; row[s] = s % 4 ? 90 : 108;
  bgHit(part, c.currentTime, row[s]); if (n >= BG.next && fresh) BG.skip.add(part + n); else if (n >= BG.next) BG.skip.add(part + n);  // it was just heard: not again when its step comes
  const pad = $(".bg-pad", BG.box); if (pad && !still.matches) spring(pad, [{ transform: "scale(.94)" }, { transform: "none" }], { ms: 420 }); BG.hitAt = performance.now();
}
function bgWipe() { BG.hits[BG_TAPS[BG.part][0]] = Array(16).fill(0); }
function bgNext() { if (BG.part < 2) { BG.part++; return bgShow("tap"); } BG.count = false; bgShow("chord"); }

// ── a chord ──────────────────────────────────────────────────────────────
/** The sound chords are played on: one of FruityLang's own, tried without putting it in the song. */
async function bgKeysOn() { const k = BG.kit.keys[BG.keys]; if (!k) return; try { await api("POST", "/suite/try", { plugin: k.plugin, preset: k.preset }, { quiet: true }); BG.tried = true; } catch { /* it stays silent; the chord still counts */ } }
function bgKeysOff() { if (BG.tried) { BG.tried = false; api("DELETE", "/suite/try", undefined, { quiet: true }).catch(quietly); } }
const bgNote = (note, velocity) => { if (LIVE && LIVE.readyState === 1) LIVE.send(JSON.stringify({ do: "try", note, velocity })); };
function bgChord() {
  const guided = BG.part === 2 && bgSome(), keys = el("div", "bg-piano"), sounds = el("div", "bg-kits"), slots = el("div", "bg-slots"), ready = el("div", "bg-ready"), acts = el("div", "bg-acts"); if (bgSome()) bgRun(); bgKeysOn();
  BG.kit.keys.forEach((k, i) => sounds.append(btn(k.name, i === BG.keys ? "on" : "", (e) => { BG.keys = i; $$("button", sounds).forEach(b => b.classList.toggle("on", b === e.currentTarget)); bgKeysOn(); })));
  const whites = [], codes = Object.fromEntries(Object.entries(PIANO).map(([c, n]) => [n, c])); for (let n = 0; n <= 24; n++) { const dark = BG_NAMES[n % 12].includes("#"), k = btn("", dark ? "dark" : "", null, BG_NAMES[n % 12]); k.dataset.n = 48 + n; k.append(el("small", "", codes[n] ? kbCap(codes[n]) : "")); if (!dark) whites.push(n); k.style.setProperty("--x", dark ? whites.length : whites.length - 1); k.onpointerdown = (e) => { e.preventDefault(); bgKey(48 + n, 100); const up = () => { removeEventListener("pointerup", up); bgKey(48 + n, 0, true); }; addEventListener("pointerup", up); }; keys.append(k); }
  ready.append(el("small", "", "Or take one:"), ...BG_READY.map(([n, notes]) => btn(n, "", () => { bgArm(); bgHear(notes); bgKeep(notes); })));
  acts.append(btn("Start over", "btn", () => { BG.chords = []; bgSlots(); }), btn("Put it in the song", "btn hot bg-done", bgDone, "Enter")); setTimeout(bgSlots);
  return [...(guided ? [bgStrip(3)] : []), el("h1", "bg-say", "Press Space, then play a chord"), el("p", "bg-tip", "Hold a few keys at once and let go. Up to four chords, one for each bar."), slots, keys, ready, sounds, acts];
}
function bgArm() { if (BG.stage !== "chord" || BG.chords.length > 3) return; BG.armed = true; BG.take.clear(); clearTimeout(BG.settle); bgSlots(); }
function bgHear(notes) { for (const n of notes) bgNote(n, 96); setTimeout(() => notes.forEach(n => bgNote(n, 0)), 900); }
function bgKey(n, v, slow) {
  const key = BG.box && $(`.bg-piano [data-n="${n}"]`, BG.box); key?.classList.toggle("down", !!v);
  if (v) { bgNote(n, v); BG.held.add(n); if (BG.armed) { clearTimeout(BG.settle); BG.take.add(n); } return; }
  if (!BG.held.delete(n)) return; bgNote(n, 0); if (!BG.armed || BG.held.size || !BG.take.size) return;
  clearTimeout(BG.settle); BG.settle = setTimeout(() => { if (BG.armed && !BG.held.size && BG.take.size) bgKeep([...BG.take]); }, slow ? 1100 : 160);  // a mouse plays a chord one key at a time
}
function bgKeep(notes) { BG.armed = false; BG.chords.push([...notes].sort((a, b) => a - b)); bgSlots(true); }
function bgSlots(fresh) {
  const row = BG.box && $(".bg-slots", BG.box); if (!row) return; const n = BG.chords.length, say = $(".bg-say", BG.box);
  row.replaceChildren(...[0, 1, 2, 3].map(i => { const c = BG.chords[i], s = c ? btn(bgCalled(c), "full", () => bgHear(c), "Hear it") : el("i", i === n && BG.armed ? "wait" : ""); if (fresh && i === n - 1 && !still.matches) spring(s, [{ transform: "scale(.6)" }, { transform: "none" }], { ms: 620 }); return s; }));
  say.textContent = BG.armed ? "Now play a chord" : !n ? "Press Space, then play a chord" : n > 3 ? "Four chords. That's a song" : "Space for another, Enter when it's done"; $(".bg-done", BG.box).disabled = !n && !bgSome();
}

// ── into the song ────────────────────────────────────────────────────────
async function bgDone() {
  if (BG.busy || !(bgSome() || BG.chords.length)) return; BG.busy = true; bgHalt(); let r;
  const hits = Object.fromEntries(Object.entries(BG.hits).map(([p, row]) => [p, row.flatMap((v, s) => (v ? [[s, v]] : []))]).filter(([, h]) => h.length));
  try { await save(); r = await api("POST", "/studio/start", { genre: BG.kit.genre, tempo: BG.tempo, bars: 1, hits, chords: BG.chords, keys: BG.kit.keys[BG.keys]?.full }); } catch { BG.busy = false; return; }
  await pullSong(r.clips); await loadChannels(); bgClose(); goView("playlist"); landClips(r.clips); say("Your start is on the playlist. Add to it, or press Space to hear it.", [["Hear it", () => { dismiss(); mode = "song"; paused = null; startBar = 0; play(); }], ["Undo", () => { dismiss(); timeTravel(undo, redo); }]]);
}

// ── what moves ───────────────────────────────────────────────────────────
function bgDraw() {
  if (!BG.on) return; BG.raf = requestAnimationFrame(bgDraw); const at = BG.run ? bgNow() : -1, s = at < 0 ? -1 : Math.floor(at) % 16;
  if (BG.stage === "home" && s !== BG.lit) { BG.lit = s; for (const c of $$(".bg-step", BG.box)) c.classList.toggle("now", s >= 0 && c.dataset.at.replace(/\D+/, "") === String(s)); }
  const cv = $(".bg-pad canvas", BG.box); if (!cv) return; const d = Math.min(2, devicePixelRatio || 1), W = cv.clientWidth, g = cv.getContext("2d"); if (cv.width !== Math.round(W * d)) cv.width = cv.height = Math.round(W * d); g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, W, W);
  const m = W / 2, pos = at < 0 ? 0 : at % 16, beat = Math.max(0, 1 - (pos % 4) / 1.6), hit = Math.max(0, 1 - (performance.now() - (BG.hitAt || -999)) / 260), R = W * .2 * (1 + beat * .03 + hit * .1), now = BG_TAPS[BG.part][0];
  BG_TAPS.forEach(([p], i) => { const row = BG.hits[p] || [], c = bgPart(p).color, r = W * (.29 + i * .075), mine = p === now; for (let n = 0; n < 16; n++) { const a = n / 16 * 2 * Math.PI - Math.PI / 2, on = row[n], lit = on ? Math.max(0, 1 - ((pos - n + 16) % 16) / 3) : 0, x = m + Math.cos(a) * (r + lit * 5), y = m + Math.sin(a) * (r + lit * 5); g.globalAlpha = on ? .6 + lit * .4 : mine ? .42 : .16; g.fillStyle = on || mine ? c : "#8d877c"; g.beginPath(); g.arc(x, y, on ? 5 + lit * 5 : n % 4 ? 1.7 : 2.8, 0, 7); g.fill(); } });
  const a = pos / 16 * 2 * Math.PI - Math.PI / 2; g.globalAlpha = .8; g.strokeStyle = "#fff"; g.lineWidth = 2; g.lineCap = "round"; g.beginPath(); g.moveTo(m + Math.cos(a) * W * .245, m + Math.sin(a) * W * .245); g.lineTo(m + Math.cos(a) * W * .475, m + Math.sin(a) * W * .475); g.stroke(); g.globalAlpha = 1;
  const peel = g.createRadialGradient(m - R * .32, m - R * .44, R * .05, m, m, R * 1.02); peel.addColorStop(0, "#ffd0a3"); peel.addColorStop(.42, "#ff8a3d"); peel.addColorStop(1, "#d95a12"); g.fillStyle = peel; g.beginPath(); g.arc(m, m, R, 0, 7); g.fill();
}

// ── keys: all of them are this screen's while it is open ─────────────────
function bgKeyEvent(e) {
  if (!BG.on || !BG.box || e.ctrlKey || e.metaKey || e.altKey || /^F\d+$/.test(e.key)) return; const down = e.type === "keydown", inBox = BG.box.contains(e.target);
  if (e.key === "Tab" || (inBox && e.key === "Enter" && BG.stage === "home" && e.target.closest("button"))) return e.stopImmediatePropagation(); e.preventDefault(); e.stopImmediatePropagation();
  if (BG.stage === "chord" && PIANO[e.code] !== undefined) { if (!e.repeat) bgKey(48 + PIANO[e.code], down ? 100 : 0); return; }
  if (!down || e.repeat) return;
  if (e.key === "Escape") return BG.stage === "home" ? bgClose() : (bgHalt(), bgShow("home"));
  if (e.code === "Space") return BG.stage === "tap" ? bgTapped(e.timeStamp) : BG.stage === "chord" ? bgArm() : BG.run ? bgHalt() : bgRun();
  if (e.key === "Enter") return BG.stage === "tap" ? bgNext() : BG.stage === "chord" ? bgDone() : undefined;
  if (e.key === "Backspace") { if (BG.stage === "tap") bgWipe(); else if (BG.stage === "chord") { BG.chords.pop(); BG.armed = false; bgSlots(); } }
}
for (const kind of ["keydown", "keyup"]) addEventListener(kind, bgKeyEvent, true);
/** A MIDI keyboard: notes for the chord, or taps. True when they were for this screen. */
function bgMidi(rows) {
  if (!BG.on) return false; const now = performance.now();
  for (const [ago, s, n, v] of rows) { const on = (s & 240) === 144 && v; if (BG.stage === "chord") { if (on) bgKey(n, v); else if ([128, 144].includes(s & 240)) bgKey(n, 0); } else if (BG.stage === "tap" && on) bgTapped(now - ago); }
  return true;
}
