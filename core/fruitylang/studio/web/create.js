// The Create tab: one pattern loops inside a tunnel of light, and you say what to add to it.
//
// "Let's make a sub bass that goes..." and hum it: the daemon turns the hum into notes on a new
// part with a fitting sound, folds it into the loop and FruityLang's own player plays it at once.
// "Add hats", "louder", "remove the bass", "done": the pattern goes to the playlist. Words are
// heard by Windows' own speech recognition in the daemon (studio/ears.py), offline; where that
// isn't there, the line at the bottom takes typing. Both go through one parser (studio/create.py).
//
// The tunnel is the pattern: time runs from the far end towards you, one loop after another. Each
// part is a lane of light along the wall in its colour; a tune climbs and falls around the wall
// with its pitch, a drum is an arc that flashes as it passes. It is drawn as a window into the
// screen: off-axis projection from where your eyes are (the camera follows your head, or the
// mouse leans the view), and for 3D glasses or 3D screens, once for each eye.
"use strict";

const CR = {
  on: false, pid: localStorage.crPattern || null, kinds: {}, last: null, raf: 0, at: 0, built: null, model: null,
  phase: "idle", hum: null, ring: new Float32Array(3072), trace: [], level: 0, first: 0, quiet: 0, notes: 0, floor: 1,
  anchor: null, seen: [], nowStep: 0, prevStep: 0, playingMine: false, ticks: 0, beats: 0,
  ears: { able: false, on: false, why: "" }, wantEars: false, mic: false, heard: "", said: "", sayT: 0,
  flash: {}, born: {}, lv: {}, launch: 0, eye: { x: 0, y: 0, z: 2 }, mouse: { x: .5, y: .5 },
  stereo: ["off", "anaglyph", "sbs"].includes(localStorage.crStereo) ? localStorage.crStereo : "off",
};
const CR_D = 2.1, CR_NOW = -.55, CR_DZ = .44, CR_AHEAD = 70, CR_R = 1, CR_IPD = .34;
try { CR.kinds = JSON.parse(localStorage.crKinds || "{}"); } catch { CR.kinds = {}; }

/** One Euro filter (Casiez, Roussel and Vogel, 2012): steady when still, quick when it moves. */
class CrEuro {
  constructor(min = 1, beta = .4, d = 1) { this.min = min; this.beta = beta; this.d = d; this.t = null; }
  at(x, t) {
    if (this.t === null) { this.t = t; this.x = x; this.dx = 0; return x; }
    const dt = Math.max(1e-3, t - this.t), a = (fc) => 1 / (1 + 1 / (2 * Math.PI * fc * dt)); this.t = t;
    this.dx += a(this.d) * ((x - this.x) / dt - this.dx); this.x += a(this.min + this.beta * Math.abs(this.dx)) * (x - this.x); return this.x;
  }
}
const CRF = [new CrEuro(.9, .6), new CrEuro(.9, .6), new CrEuro(.6, .3)];

// ── the page ─────────────────────────────────────────────────────────────
function crBuild() {
  const box = $("#create"); if (CR.built) return; CR.built = true;
  box.innerHTML = `<canvas id="cr-tunnel" aria-hidden="true"></canvas>
    <div id="cr-top"><b id="cr-name">Create</b><span id="cr-facts"></span></div>
    <div id="cr-3d"><span id="cr-cam" hidden><video muted playsinline aria-hidden="true"></video><i></i><small>Camera on</small></span>
      <button id="cr-3d-btn" aria-pressed="false" title="3D: the tunnel follows your head, through the camera. The camera starts only when you switch this on"><svg viewBox="0 0 24 24"><path d="M3 8.5 12 4l9 4.5v7L12 20l-9-4.5z"/><path d="M3 8.5 12 13l9-4.5M12 13v7"/></svg><span>3D</span></button>
      <button id="cr-3d-more" aria-label="3D settings" title="Head tracking and stereo"><svg viewBox="0 0 12 12"><path d="m3 4.5 3 3 3-3"/></svg></button></div>
    <div id="cr-parts" aria-label="What's in the loop"></div>
    <div id="cr-say" aria-live="polite"><small></small><b></b><div class="cr-acts"></div></div>
    <form id="cr-line" autocomplete="off">
      <button type="button" id="cr-mic" aria-label="Listen for what to make" title="Listen (Windows speech, on this computer)"><i></i><svg viewBox="0 0 20 20"><rect x="7" y="2.5" width="6" height="10" rx="3"/><path d="M4.5 10a5.5 5.5 0 0 0 11 0M10 15.5V18"/></svg></button>
      <input id="cr-text" spellcheck="false" aria-label="Say or type what to make" placeholder="Say or type: “a sub bass that goes…”, “add hats”, “done”">
      <button type="button" id="cr-loop" aria-label="Play the loop" title="Play or stop the loop (Space)"><svg viewBox="0 0 12 12"><path class="i-play" d="M3 1.8v8.4L10 6z"/><path class="i-stop" d="M2.6 2.6h6.8v6.8H2.6z"/></svg></button>
      <button type="button" id="cr-done" class="btn hot" title="Put the loop on the playlist, on a new track">Done</button>
    </form>`;
  $("#cr-mic").onclick = () => (CR.phase === "humming" ? crHumDone() : crListen(!CR.ears.on));
  $("#cr-loop").onclick = () => crLoop(!crLooping());
  $("#cr-done").onclick = () => crDo({ do: "done" });
  $("#cr-3d-btn").onclick = () => crHead(!CRH.on);
  $("#cr-3d-more").onclick = (e) => crMenu3d(e);
  $("#cr-line").onsubmit = (e) => { e.preventDefault(); const t = $("#cr-text"), v = t.value.trim(); if (!v) return; t.value = ""; crTyped(v); };
  $("#cr-text").onkeydown = (e) => { e.stopPropagation(); if (e.key === "Escape") e.target.blur(); };
  const cv = $("#cr-tunnel");
  cv.onpointermove = (e) => { const r = cv.getBoundingClientRect(); CR.mouse = { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height }; };
  cv.onpointerleave = () => { CR.mouse = { x: .5, y: .5 }; };
  cv.onclick = () => { if (CR.phase === "humming") crHumDone(); };
}
function enterCreate() {
  crBuild(); CR.on = true; if (CR.pid && !pat(CR.pid)) crForget();
  crParts(); crFacts(); crCaption(); crMark(); if (!CR.raf) CR.raf = requestAnimationFrame(crFrame);
  api("GET", "/create/ears", undefined, { quiet: true }).then((s) => { CR.ears = s; crMark(); if (CR.wantEars && s.able) crListen(true); else if (!CR.model?.parts.length) crSay(s.able ? "Press the microphone, then say what to make" : s.why || "Type what to make", "", crIdeas()); }).catch(quietly);
}
function leaveCreate() {
  CR.on = false; if (CR.phase === "humming" || CR.phase === "waiting") crHumCancel(); if (CR.ears.on) { CR.wantEars = true; crListen(false, true); }
  if (CRH.on) crHead(false); if (crLooping()) stop(); CR.playingMine = false; CR.mic = false; if (view !== "record") closeMic();
}
const crLooping = () => playing && mode === "pattern" && sel === CR.pid && !!CR.pid;
const crPat = () => (CR.pid ? pat(CR.pid) : null);
function crForget() { CR.pid = null; delete localStorage.crPattern; }
function crKeep(pid) { CR.pid = pid; localStorage.crPattern = pid; }
function crKind(ch, kind) { (CR.kinds[CR.pid] ||= {})[ch] = kind; localStorage.crKinds = JSON.stringify(CR.kinds); }
const crIdeas = () => [["“Give me some drums”", () => crTyped("give me some drums")], ["“A sub bass that goes…”", () => crTyped("a sub bass that goes")], ["“Now a lead”", () => crTyped("now a lead")]];

/** The top line, the parts, the buttons: what is in the loop now. */
function crFacts() {
  const p = crPat(), name = $("#cr-name"), facts = $("#cr-facts"); if (!name) return;
  name.textContent = p ? p.name : "Create"; const n = p ? Object.keys({ ...p.rows, ...p.roll }).length : 0;
  facts.textContent = p ? [`${p.bars} ${p.bars === 1 ? "bar" : "bars"}`, P.key || "", `${Math.round(+$("#bpm").value || P.tempo || 120)} BPM`, `${n} ${n === 1 ? "part" : "parts"}`].filter(Boolean).join("  ·  ") : "One loop, made by saying what to add";
  $("#cr-done").disabled = !n; $("#cr-loop").classList.toggle("on", crLooping()); $("#cr-loop").ariaLabel = crLooping() ? "Stop the loop" : "Play the loop";
}
function crParts() {
  const box = $("#cr-parts"); if (!box) return; const m = crModel(); box.replaceChildren(...(m ? m.parts : []).map(pt => {
    const b = btn("", "cr-part", (e) => crPartMenu(e, pt), `${pt.name}: click for more`); b.style.setProperty("--c", pt.color); b.append(el("i"), el("span", "", pt.name)); b.dataset.ch = pt.ch;
    b.oncontextmenu = (e) => crPartMenu(e, pt); return b;
  }));
}
function crPartMenu(e, pt) {
  const hummed = !pt.drum, kind = (CR.kinds[CR.pid] || {})[pt.ch] || crGuess(pt.ch);
  openMenu(e, [...(hummed ? [["Hum it again", () => crHumStart({ part: kind || "lead", label: pt.name }, pt.ch)]] : []), ["Louder", () => crChange("louder", [pt.ch])], ["Quieter", () => crChange("quieter", [pt.ch])], ["Remove", () => crChange("remove", [pt.ch]), "bad"]]);
}
/** What a channel is for, from its name, for parts made before this page knew. */
function crGuess(ch) {
  const n = ((P.rack[ch] || {}).name || "").toLowerCase(); return [["sub", "sub"], ["808", "808"], ["bass", "bass"], ["kick", "kick"], ["snare", "snare"], ["clap", "clap"], ["open", "open"], ["hat", "hats"], ["pad", "pad"], ["chord", "chords"], ["pluck", "pluck"], ["key", "keys"], ["bell", "bell"], ["string", "strings"], ["guitar", "guitar"], ["vocal", "vocal"], ["lead", "lead"]].find(([w]) => n.includes(w))?.[1] || "";
}
function crMark() {
  const mic = $("#cr-mic"); if (!mic) return; const box = $("#create");
  box.dataset.ears = CR.ears.on ? "on" : CR.ears.able ? "off" : "none"; box.dataset.phase = CR.phase; box.dataset.stereo = CR.stereo;
  mic.ariaPressed = !!CR.ears.on; mic.title = CR.phase === "humming" ? "Done humming (Space)" : CR.ears.on ? "Listening. Click to stop" : CR.ears.able ? "Listen (Windows speech, on this computer)" : CR.ears.why || "Type what to make";
  $("#cr-3d-btn").ariaPressed = CRH.on; $("#cr-3d-btn").classList.toggle("on", CRH.on || CR.stereo !== "off"); $("#cr-cam").hidden = !CRH.on;
}

// ── what is said ─────────────────────────────────────────────────────────
/** A caption over the line: what was heard (small) and what is happening (big). */
function crSay(big, small = "", acts = [], bad = false) {
  const s = $("#cr-say"); if (!s) return; $("small", s).textContent = small; $("b", s).textContent = big; s.classList.toggle("bad", bad);
  $(".cr-acts", s).replaceChildren(...acts.map(([t, fn]) => btn(t, "text", fn))); clearTimeout(CR.sayT);
  if (big && !still.matches) spring($("b", s), [{ opacity: 0, transform: "translateY(8px) scale(.96)" }, { opacity: 1, transform: "none" }], { ms: 480 });
}
const crCaption = () => crSay("", CR.heard);
/** Speech events from the daemon: live words while you talk, then a command. */
function crHeard(e) {
  if (!CR.on || CR.phase === "humming") return;
  if (!e.final) { CR.heard = e.text; $("#cr-say small") && ($("#cr-say small").textContent = e.text); return; }
  CR.heard = ""; if (!e.command) { if (e.text) crSay("Didn't catch that", `“${e.text}”`, crIdeas()); return; }
  crDo(e.command, e.text);
}
async function crTyped(text) {
  let cmd; try { cmd = await api("POST", "/create/say", { text }, { quiet: true }); } catch (e) { return crSay(e.message, "", [], true); }
  return crDo(cmd, text);
}
function crListen(on, quiet) {
  if (on && !CR.ears.able) { $("#cr-text").focus(); return crSay(CR.ears.why || "Type what to make", "", crIdeas()); }
  if (on) ctx(); CR.wantEars = on && !quiet ? true : quiet ? CR.wantEars : false;
  api("POST", "/create/ears", { on }, { quiet: true }).then((s) => { CR.ears = s; crMark(); if (on && CR.on) crSay("Listening", "", crIdeas()); }).catch((e) => { CR.ears.on = false; crMark(); if (!quiet) crSay(e.message, "", [["Type instead", () => $("#cr-text").focus()]], true); });
  CR.ears.on = on; crMark();
}

/** One command, from the parser: do it, and say what was done. */
async function crDo(cmd, heard = "") {
  const small = heard ? `“${heard}”` : "", m = crModel(), chans = (kind) => (m ? m.parts : []).filter(pt => kind === "drums" ? pt.drum : [(CR.kinds[CR.pid] || {})[pt.ch], crGuess(pt.ch)].includes(kind)).map(pt => pt.ch);
  if (CR.phase === "reading" || CR.phase === "placing") return crSay("One moment", small);
  switch (cmd.do) {
    case "add": {
      if (!cmd.hum) return crDrums(cmd, small);
      return crHumStart(cmd, null, small);
    }
    case "again": {
      const kind = cmd.part || CR.last?.part, ch = kind ? chans(kind).at(-1) : CR.last?.ch;
      if (!kind) return crSay("Say what to hum again: “redo the bass”", small);
      return crHumStart({ part: kind, label: cmd.label || (P.rack[ch] || {}).name || kind, hints: [] }, ch ?? null, small);
    }
    case "remove": case "louder": case "quieter": {
      const which = cmd.part ? chans(cmd.part) : cmd.do === "remove" ? (CR.last ? [CR.last.ch] : []) : [];
      if (cmd.part && !which.length) return crSay(`There's no ${(cmd.label || cmd.part).toLowerCase()} in the loop`, small);
      if (cmd.do === "remove" && !which.length) return crSay("Say which part: “remove the hats”", small);
      return crChange(cmd.do, which, small);
    }
    case "tempo": case "faster": case "slower": {
      const now = +$("#bpm").value || P.tempo || 120, to = cmd.do === "tempo" ? cmd.value : now + (cmd.do === "faster" ? 8 : -8);
      await sendTempo(to); crFacts(); return crSay(`${Math.round(to)} BPM`, small);
    }
    case "undo": timeTravel(undo, redo); await save(); crParts(); crFacts(); return crSay("Undone", small);
    case "clear": if (!crPat()) return crSay("The loop is empty", small); return crChange("remove", [], small, "Cleared. Say what to make");
    case "done": return crDone(small);
    case "play": if (!crPat()) return crSay("Add something first", small, crIdeas()); crLoop(true); return crSay("Playing", small);
    case "stop": crLoop(false); return crSay("Stopped", small);
    case "help": return crSay("Say a part, then hum it", "“a sub bass that goes…”, “add hats”, “louder”, “remove the lead”, “tempo 140”, “undo”, “done”", crIdeas());
    default: return crSay("Didn't get that", small || "", crIdeas());
  }
}
async function crDrums(cmd, small) {
  crSay(`Adding ${cmd.label.toLowerCase()}`, small); let r;
  try { r = await api("POST", "/create/drums", { pattern: crPat() ? CR.pid : null, parts: cmd.parts || [cmd.part] }, { quiet: true }); } catch (e) { return crFail(e, small); }
  crKeep(r.pattern); for (const a of r.added) { crKind(a.channel, a.part); CR.born[a.channel] = performance.now(); CR.last = { part: a.part, ch: a.channel }; }
  await crPulled(); crLoop(true); crSay(r.added.map(a => a.name).join(", "), small);
}
async function crChange(how, channels, small = "", said = "") {
  if (!crPat()) return crSay("The loop is empty", small);
  try { await api("POST", "/create/change", { pattern: CR.pid, do: how, channels }, { quiet: true }); } catch (e) { return crFail(e, small); }
  if (how === "remove" && CR.last && (!channels.length || channels.includes(CR.last.ch))) CR.last = null;
  await crPulled(); const names = channels.map(c => (P.rack[c] || {}).name).filter(Boolean).join(", ") || "Everything";
  crSay(said || { remove: `${names}: gone`, louder: `${names}: louder`, quieter: `${names}: quieter` }[how], small);
}
function crFail(e, small) {
  const fl = /FL's own channels/.test(e.message);
  crSay(e.message, small, fl ? [["Start a new song", crNewSong]] : [], true);
}
async function crNewSong() { await save(); try { await api("POST", "/project/new", {}, { quiet: true }); } catch (e) { return crSay(e.message, "", [], true); } crForget(); await crPulled(); crSay("A new song. Say what to make", "", crIdeas()); }
async function crPulled() { await pullSong().catch(quietly); loadChannels(); crParts(); crFacts(); }

// ── the loop ─────────────────────────────────────────────────────────────
async function crLoop(on) {
  if (!on) { if (crLooping() || CR.playingMine) stop(); CR.playingMine = false; crFacts(); return; }
  const p = crPat(); if (!p) return; sel = CR.pid; CR.playingMine = true; if (crLooping()) return;
  await save(); api("POST", "/transport/play", { mode: "pattern", pattern: CR.pid, start: 0 }).catch(quietly); mode = "pattern"; CR.anchor = null; CR.seen = [];
}
/** Where the loop is: FL's or our player's bar reports, against the page's clock. The earliest is
 *  the truest (a report only ever arrives late), so the loop's start is the smallest of the last few. */
function crTick(e) {
  if (!CR.on || !crLooping()) return; const p = crPat(); if (!p) return;
  const bar = (240 / (+$("#bpm").value || P.tempo || 120)) * 1000, L = p.bars * bar; let t = performance.now() - ((e.bar % p.bars) + e.frac) * bar;
  if (CR.anchor !== null) t -= L * Math.round((t - CR.anchor) / L);
  CR.seen.push(t); if (CR.seen.length > 30) CR.seen.shift();
  const least = Math.min(...CR.seen); CR.anchor = CR.anchor === null || Math.abs(least - CR.anchor) > 120 ? least : CR.anchor + (least - CR.anchor) * .3;
}
/** Channel levels while it plays: each part's light swells with it. */
function crMeter(e) { if (!CR.on || !e.channels) return; for (const k in CR.lv) CR.lv[k] *= .6; for (const [k, v] of Object.entries(e.channels)) CR.lv[k] = Math.max(CR.lv[k] || 0, Math.min(1, v * 2.2)); }

// ── humming a part ───────────────────────────────────────────────────────
async function crHumStart(cmd, channel = null, small = "") {
  if (RC.phase !== "idle" || LS.on || HUM.on) return crSay("Finish the recording first", small);
  if (!crPat()) {  // a tune first: an empty loop goes round, with a click to hum to
    const id = uid("p"), name = (() => { let n = 1; while (P.patterns.some(p => p.name === `Create ${n}`)) n++; return `Create ${n}`; })();
    edit(() => P.patterns.push({ id, name, color: "#ff8a3d", bars: 2, rows: {}, notes: {}, roll: {} })); crKeep(id); await save();
  }
  const label = cmd.label || cmd.part; CR.hum = { part: cmd.part, hints: cmd.hints || [], channel, label, color: crColor(cmd.part) }; CR.phase = "waiting"; crMark();
  crSay(`Hum the ${label.toLowerCase()}`, small || "Opening the microphone"); ctx(); CR.mic = true;
  if (CR.ears.on) api("POST", "/create/ears", { hum: true }, { quiet: true }).catch(quietly);
  const ok = await openMic(); if (CR.phase !== "waiting") return; if (!ok) { const n = RC.note; RC.note = null; crHumEnd(); return crSay(n ? n.text : "The microphone didn't start", "", [["Try again", () => crHumStart(cmd, channel)]], true); }
  await crLoop(true); RC.tape = []; CR.ring.fill(0); Object.assign(CR, { trace: [], first: 0, quiet: 0, notes: 0, level: 0, floor: 1, phase: "humming", open: ctxNow() }); crMark();
  const empty = !Object.keys(crPat().rows || {}).length; CR.beats = empty ? setInterval(crClick, 25) : 0; CR.nextBeat = null;
  crSay(`Hum the ${label.toLowerCase()}`, "Stop when it's done, or press Space. Headphones keep the loop out of the microphone");
}
/** A click on each beat while the loop has no drums to hum along to. */
function crClick() {
  if (CR.anchor === null || !RC.ctx) return; const beat = 60000 / (+$("#bpm").value || 120), now = performance.now();
  if (CR.nextBeat === null) CR.nextBeat = Math.ceil((now - CR.anchor) / beat);
  while (CR.anchor + CR.nextBeat * beat < now + 130) { const at = CR.anchor + CR.nextBeat * beat; if (at > now - 20) click(Math.max(RC.ctx.currentTime, ctxNow(at)), CR.nextBeat % 4 === 0); CR.nextBeat++; }
}
/** Each 21 ms from the microphone (record.js hands it over): level and pitch, for the picture and
 *  to hear when the tune is over. */
function crTape(frame, data) {
  if (CR.phase !== "humming") return; const r = CR.ring, rate = RC.ctx.sampleRate, now = frame / rate - inLag(); r.copyWithin(0, data.length); r.set(data, r.length - data.length);
  let sum = 0; for (const v of data) sum += v * v; const rms = Math.sqrt(sum / data.length); CR.level += (Math.min(1, rms * 7) - CR.level) * .4; CR.floor = Math.min(CR.floor, rms * 1.5 + 1e-5) * 1.002;
  const p = rms > Math.max(.0025, Math.min(CR.floor * 2.5, .02)) ? humPitch(r, rate) : 0; CR.trace.push([performance.now() - inLag() * 1000, p]); if (CR.trace.length > 1600) CR.trace.shift();
  if (p) { if (!CR.first) CR.first = now; CR.last2 = now; CR.notes++; }
  const bar = 240 / (+$("#bpm").value || 120), loop = (crPat()?.bars || 2) * bar;
  if (CR.first && CR.notes > 12 && now - CR.last2 > Math.max(1.5, bar * .8)) crHumDone();
  else if (now - CR.open > Math.max(40, loop * 4 + 4)) crHumDone();
}
async function crHumDone() {
  if (CR.phase !== "humming") return CR.phase === "waiting" ? crHumCancel() : undefined; const h = CR.hum; CR.phase = "reading"; clearInterval(CR.beats); crMark(); crSay("Writing it out", `${h.label}`);
  let made = null, bad = "";
  try {
    if (!CR.first) throw new Error("No tune was heard. Hum a little louder, or closer to the microphone");
    await new Promise(r => setTimeout(r, Math.min(260, inLag() * 1000 + 60)));
    const rate = RC.ctx.sampleRate, open = RC.tape[0][0] / rate, from = Math.max(open, CR.first + inLag() - .7), end = Math.min(CR.last2 + inLag() + .35, RC.tape.at(-1)[0] / rate + 1024 / rate), wav = cutTape(from, end - from); RC.tape = null;
    if (CR.anchor === null) throw new Error("The loop didn't start. Press play, then hum again");
    const zero = ctxNow(CR.anchor) + inLag() - from, q = { part: h.part, tempo: 240 / barLen(), zero: zero.toFixed(4), pattern: CR.pid, hints: h.hints.join(",") }; if (h.channel !== null && h.channel !== undefined) q.channel = h.channel;
    await save(); made = await api("POST", "/create/hum?" + new URLSearchParams(q), wav, { quiet: true });
  } catch (e) { bad = e.message; }
  crHumEnd(); if (!made) return crSay(bad, h.label, [["Hum again", () => crHumStart(h, h.channel)], ["Dismiss", () => crSay("")]], true);
  crKind(made.channel, made.part); CR.born[made.channel] = performance.now(); CR.last = { part: made.part, ch: made.channel };
  await crPulled(); crLoop(true); const n = made.notes.length;
  crSay(`${made.label}: ${n} ${n === 1 ? "note" : "notes"}`, [made.key, made.sound ? crSoundName(made.sound) : ""].filter(Boolean).join("  ·  "), [["Hum again", () => crHumStart(h, made.channel)], ["Remove", () => crChange("remove", [made.channel])]]);
}
function crHumCancel() { crHumEnd(); crSay("", ""); }
function crHumEnd() {
  clearInterval(CR.beats); CR.beats = 0; RC.tape = null; CR.phase = "idle"; CR.trace = []; crMark();
  if (CR.ears.on) api("POST", "/create/ears", { hum: false }, { quiet: true }).catch(quietly);
}
const crSoundName = (path) => String(path).split(/[\\/]/).pop().replace(/\.(fst|wav|ogg|mp3|flac)$/i, "");
const CR_INK = { sub: "#a98bff", "808": "#ff6370", bass: "#4fd8ff", lead: "#ff8a3d", pad: "#4ff0b8", chords: "#ffd84d", pluck: "#ffd9a0", keys: "#fbf5ea", bell: "#8cb8ff", strings: "#ff7ad9", guitar: "#ffb35c", vocal: "#ffd9a0" };
const crColor = (kind) => CR_INK[kind] || "#ff8a3d";

// ── done: the loop goes to the playlist ──────────────────────────────────
async function crDone(small = "") {
  const p = crPat(); if (!p || !Object.keys({ ...p.rows, ...p.roll }).length) return crSay("Add something first", small, crIdeas());
  if (CR.phase === "humming" || CR.phase === "waiting") crHumCancel(); CR.phase = "placing"; crMark(); crSay(`${p.name} goes to the playlist`, small);
  let r; try { await save(); r = await api("POST", "/create/done", { pattern: CR.pid, start: 0 }, { quiet: true }); } catch (e) { CR.phase = "idle"; crMark(); return crFail(e, small); }
  crLoop(false); CR.launch = performance.now(); await new Promise(res => setTimeout(res, still.matches ? 0 : 520));
  const cv = $("#cr-tunnel").getBoundingClientRect(), from = { from: new DOMRect(cv.left + cv.width / 2 - 130, cv.top + cv.height / 2 - 26, 260, 52), label: p.name, color: "#ff8a3d" };
  CR.phase = "idle"; crForget(); CR.last = null; sel = r.pattern; selClip = r.clip; goView("playlist"); await pullSong().catch(quietly);
  const clip = $(`#lanes .clip[data-id="${r.clip}"]`); if (clip) await flyInto(from, clip); else landClips([r.clip]);
  toast(`${p.name} is on the playlist, track ${r.lane + 1}`); CR.launch = 0;
}

// ── the tunnel ───────────────────────────────────────────────────────────
/** The pattern as the tunnel draws it: each channel a part, with its notes and where on the wall. */
function crModel() {
  const p = crPat(); if (!p) return (CR.model = null);
  if (CR.model && CR.model.src === p && CR.model.rack === P.rack) return CR.model;
  const keys = [...new Set([...Object.keys(p.rows || {}), ...Object.keys(p.roll || {})])].map(Number).sort((a, b) => a - b), steps = p.bars * STEPS;
  const parts = keys.map((ch) => {
    const ev = [], row = (p.rows || {})[ch] || [], pitch = (p.notes || {})[ch] || [];
    row.forEach((v, i) => { if (v > 0 && i < steps) ev.push({ s: i, len: 1, n: pitch[i] || ROOT, v }); });
    for (const [s, len, n, v] of (p.roll || {})[ch] || []) if (s < steps) ev.push({ s, len, n, v });
    ev.sort((a, b) => a.s - b.s); const ns = ev.map(e => e.n), lo = Math.min(...ns), hi = Math.max(...ns), ins = P.rack[ch] || {};
    const drum = !(p.roll || {})[ch] && (row.length > 0), kind = (CR.kinds[CR.pid] || {})[ch] || crGuess(ch);
    return { ch, ev, drum, kick: kind === "kick" || /kick/i.test(ins.name || ""), name: ins.name || `Channel ${ch + 1}`, color: ins.color || CR_INK[kind] || COLORS[ch % COLORS.length], mid: (lo + hi) / 2, span: Math.max(6, (hi - lo) / 2 + 2) };
  });
  const n = parts.length; parts.forEach((pt, i) => { pt.angle = -Math.PI / 2 + (i - (n - 1) / 2) * (2 * Math.PI / Math.max(n, 1)) * (n > 1 ? 1 : 0); pt.width = 2 * Math.PI / Math.max(n, 2) * .78; });
  return (CR.model = { src: p, rack: P.rack, parts, steps });
}
const crHex = (c, a) => { const n = parseInt((c || "#ff8a3d").slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255, a]; };
function crFrame(ms) {
  if (!CR.on) { CR.raf = 0; return; } CR.raf = requestAnimationFrame(crFrame); const cv = $("#cr-tunnel"); if (!cv || !cv.clientWidth) return;
  const dt = Math.min(.1, (ms - (CR.at || ms)) / 1000); CR.at = ms; const dpr = Math.min(1.5, devicePixelRatio || 1), W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  const g = cv.getContext("2d"), p = crPat(), m = crModel(), bar = (240 / (+$("#bpm").value || P.tempo || 120)) * 1000, step = bar / STEPS, L = m ? m.steps : 32;
  // where the loop is, in steps since its first round
  CR.prevStep = CR.nowStep;
  if (crLooping() && CR.anchor !== null) CR.nowStep = (ms - CR.anchor) / step; else if (!still.matches) CR.nowStep += dt * (CR.phase === "idle" ? .9 : 0);
  if (CR.nowStep < CR.prevStep - L / 2) CR.prevStep = CR.nowStep;
  for (const k in CR.flash) CR.flash[k] *= Math.exp(-dt * 7); for (const k in CR.lv) CR.lv[k] *= Math.exp(-dt * 3);
  if (m && crLooping()) for (const pt of m.parts) for (const e of pt.ev) { const k = Math.floor((CR.nowStep - e.s) / L) * L + e.s; if (k > CR.prevStep && k <= CR.nowStep) CR.flash[pt.ch] = Math.min(1.4, (CR.flash[pt.ch] || 0) * .5 + e.v / 100); }
  crEye(ms, W, H); if (m !== CR.drawn) { CR.drawn = m; crParts(); crFacts(); }
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.globalCompositeOperation = "source-over"; g.fillStyle = "#000"; g.fillRect(0, 0, W, H); g.globalCompositeOperation = "lighter"; g.lineCap = "round";
  const eye = CR.eye, launch = CR.launch ? Math.min(1, (ms - CR.launch) / 520) : 0, scene = { m, L, ms, launch, p };
  if (CR.stereo === "off") crScene(g, 0, W, H, eye, scene, null);
  else if (CR.stereo === "anaglyph") { crScene(g, 0, W, H, { ...eye, x: eye.x - CR_IPD / 2 }, scene, "L"); crScene(g, 0, W, H, { ...eye, x: eye.x + CR_IPD / 2 }, scene, "R"); }
  else { for (const [side, x0] of [[-1, 0], [1, W / 2]]) { g.save(); g.beginPath(); g.rect(x0, 0, W / 2, H); g.clip(); crScene(g, x0, W / 2, H, { ...eye, x: eye.x + side * CR_IPD / 2 }, scene, null); g.restore(); } }
  if (CR.phase === "humming" || CR.phase === "waiting") { const r = $("#cr-mic i"); if (r) r.style.transform = `scale(${(1 + CR.level * 1.4).toFixed(3)})`; }
}
/** Where the eyes are: the head, through the camera; else the mouse leans the view a little. */
function crEye(ms, W, H) {
  const t = ms / 1000, a = W / H; let x, y, z;
  if (CRH.on && CRH.lock && CRH.n0) { x = CRH.x; y = CRH.y; z = CRH.z; }
  else { const k = still.matches ? .12 : .5; x = (CR.mouse.x - .5) * k * a; y = -(CR.mouse.y - .5) * k * .7; z = CR_D; }
  CR.eye = { x: CRF[0].at(x, t), y: CRF[1].at(y, t), z: Math.max(.9, CRF[2].at(z, t)) };
}
/** One eye's picture. `tint`: null for colour, "L"/"R" for the red and cyan of 3D glasses. */
function crScene(g, x0, W, H, eye, s, tint) {
  const S = H / 2, cx = x0 + W / 2, cy = H / 2, a = W / H, { m, L, ms, launch } = s, now = CR.nowStep, rush = launch * launch * 26;
  const ink = (c, al) => { const [r, gg, b] = crHex(c); if (!tint) return `rgba(${r},${gg},${b},${al})`; const l = Math.round(.3 * r + .59 * gg + .11 * b); return tint === "L" ? `rgba(${l},0,0,${al})` : `rgba(0,${l},${l},${al})`; };
  const zOf = (sa) => CR_NOW - (sa - now) * CR_DZ + rush, P3 = (x, y, z) => { const t = eye.z / (eye.z - z); return [cx + (eye.x + (x - eye.x) * t) * S, cy - (eye.y + (y - eye.y) * t) * S, t]; };
  const fade = (z) => { const far = Math.min(1, Math.max(0, 1 + (z + 4) / (CR_AHEAD * CR_DZ - 4))); const near = z > 0 ? Math.max(0, 1 - z / (eye.z * .6)) : 1; return far * near * (1 - launch * .85); };
  const ring = (z, from, to, color, al, lw, r = CR_R) => { if (z > eye.z * .5) return; const n = Math.max(6, Math.ceil(Math.abs(to - from) / (Math.PI * 2) * 64)); g.beginPath(); let t0 = 1; for (let i = 0; i <= n; i++) { const th = from + (to - from) * i / n, [px, py, t] = P3(Math.cos(th) * r * Math.min(a, 1.6), Math.sin(th) * r, z); t0 = t; i ? g.lineTo(px, py) : g.moveTo(px, py); } g.strokeStyle = ink(color, al); g.lineWidth = Math.max(.6, lw * t0); g.stroke(); };
  // the structure: a ring each beat, brighter each bar, the loop's own start brightest
  const first = Math.floor(now - 2), last = now + CR_AHEAD;
  for (let st = Math.ceil(first / 4) * 4; st < last; st += 4) { const z = zOf(st), f = fade(z); if (f <= .01) continue; const loopStart = ((st % L) + L) % L === 0, barLine = st % 16 === 0; ring(z, 0, Math.PI * 2, loopStart ? "#ff8a3d" : "#fbf5ea", f * (loopStart ? .55 : barLine ? .16 : .06), loopStart ? 2.2 : barLine ? 1.3 : .8); }
  // breathing light at the far end
  const [vx, vy] = P3(0, 0, -CR_AHEAD * CR_DZ), glow = g.createRadialGradient(vx, vy, 0, vx, vy, S * .5), br = .08 + (crLooping() ? .05 * Math.exp(-((now % 4 + 4) % 4) * 1.5) : .02 * Math.sin(ms / 900));
  glow.addColorStop(0, ink("#ff8a3d", br)); glow.addColorStop(1, ink("#ff8a3d", 0)); g.fillStyle = glow; g.fillRect(x0, 0, W, H);
  if (!m || !m.parts.length) { crEmpty(g, cx, cy, S, ms, ink, P3); return; }
  for (const pt of m.parts) {
    const born = CR.born[pt.ch] ? Math.min(1, (ms - CR.born[pt.ch]) / 900) : 1, swell = 1 + (CR.lv[pt.ch] || 0) * .8 + (CR.flash[pt.ch] || 0) * .6, wide = pt.width, R = CR_R * (pt.drum ? .985 : .93);
    // the lane: a faint line along the wall where this part lives
    { const [ax, ay] = P3(Math.cos(pt.angle) * R * Math.min(a, 1.6), Math.sin(pt.angle) * R, Math.min(zOf(now - 1), eye.z * .45)), [bx, by] = P3(Math.cos(pt.angle) * R * Math.min(a, 1.6), Math.sin(pt.angle) * R, zOf(last)); g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.strokeStyle = ink(pt.color, .07 * born); g.lineWidth = 1; g.stroke(); }
    let prev = null;
    for (let k = Math.floor((first - L) / L); k * L < last; k++) for (const e of pt.ev) {
      const sa = k * L + e.s; if (sa + e.len < first || sa > last) continue; const z2 = zOf(sa + Math.max(.6, e.len) * (pt.drum ? 0 : 1)), z1 = pt.drum ? zOf(sa) : Math.min(zOf(sa), eye.z * .45), f = fade(z1) * born; if (f <= .01 || z2 > eye.z * .45) { prev = null; continue; }
      const sounding = crLooping() && sa <= now && now < sa + Math.max(1, e.len), lift = sounding ? 1.8 : 1, al = Math.min(1, f * (.5 + e.v / 254) * lift);
      if (pt.drum) {
        const half = wide / 2 * (.55 + e.v / 280);
        if (pt.kick) ring(z1, 0, Math.PI * 2, pt.color, al * .22 * swell, 1.6);
        ring(z1, pt.angle - half, pt.angle + half, pt.color, al * .22, 9 * swell); ring(z1, pt.angle - half, pt.angle + half, pt.color, al, 2.4 * swell);
      } else {
        const th = pt.angle + Math.max(-1, Math.min(1, (e.n - pt.mid) / pt.span)) * wide / 2, X = Math.cos(th) * R * Math.min(a, 1.6), Y = Math.sin(th) * R, [ax, ay, ta] = P3(X, Y, z1), [bx, by] = P3(X, Y, z2);
        if (prev && sa - prev.end < 4) { g.beginPath(); g.moveTo(prev.x, prev.y); g.lineTo(ax, ay); g.strokeStyle = ink(pt.color, al * .25); g.lineWidth = Math.max(.6, 1.2 * ta); g.stroke(); }
        for (const [lw, k2] of [[10, .16], [3.2, 1]]) { g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.strokeStyle = ink(sounding ? "#fbf5ea" : pt.color, al * k2 * (sounding && k2 < 1 ? 1.8 : 1)); g.lineWidth = Math.max(.8, lw * ta * swell); g.stroke(); }
        prev = { x: bx, y: by, end: sa + e.len };
      }
    }
    // where it sounds now: the part's arc on the "now" ring flares with every hit
    const fl = Math.min(1.2, CR.flash[pt.ch] || 0); if (fl > .03 && !still.matches) { ring(CR_NOW + rush, pt.angle - wide / 2, pt.angle + wide / 2, pt.color, fl * .7, 3 + fl * 6); ring(CR_NOW + rush, pt.angle - wide / 2, pt.angle + wide / 2, pt.color, fl * .18, 16 + fl * 26, CR_R * (1 + fl * .05)); }
    if (born < 1 && !still.matches) ring(zOf(now + born * 30), 0, Math.PI * 2, pt.color, (1 - born) * .8, 4);
  }
  ring(CR_NOW + rush, 0, Math.PI * 2, "#fbf5ea", crLooping() ? .14 : .07, 1.2);  // "now"
  if (CR.phase === "humming" && CR.trace.length && CR.hum) crTrace(g, s, ink, P3, zOf, a, eye);
}
/** The tune being hummed: written into the tunnel where it was sung, and again ahead, where the
 *  loop will bring it round. */
function crTrace(g, s, ink, P3, zOf, a, eye) {
  if (CR.anchor === null) return; const L = s.L, step = (240 / (+$("#bpm").value || 120)) * 1000 / STEPS, pts = CR.trace.filter(q => q[1]), color = CR.hum.color, m = s.m;
  if (!pts.length) return; const ps = pts.slice(-220).map(q => q[1]), mid = (Math.min(...ps) + Math.max(...ps)) / 2, span = Math.max(6, (Math.max(...ps) - Math.min(...ps)) / 2 + 2);
  const lane = m && m.parts.find(pt => pt.ch === CR.hum.channel), base = lane ? lane.angle : Math.PI / 2, wide = lane ? lane.width : Math.PI * .7;
  for (const rep of [0, 1, 2]) {
    g.beginPath(); let pen = false, last = 0;
    for (const [t, p] of CR.trace) { const sa = (t - CR.anchor) / step + rep * L, z = zOf(sa); if (!p || z > eye.z * .45 || z < -CR_AHEAD * CR_DZ) { pen = false; continue; } const th = base + Math.max(-1, Math.min(1, (p - mid) / span)) * wide / 2, [x, y, tt] = P3(Math.cos(th) * .9 * Math.min(a, 1.6), Math.sin(th) * .9, z); last = tt; pen ? g.lineTo(x, y) : g.moveTo(x, y); pen = true; }
    g.strokeStyle = ink(rep ? color : "#fbf5ea", rep ? .35 / rep : .9); g.lineWidth = Math.max(1, (rep ? 2 : 3) * last); g.stroke();
  }
}
function crEmpty(g, cx, cy, S, ms, ink, P3) {
  if (still.matches) return; for (let i = 0; i < 3; i++) { const k = ((ms / 2600 + i / 3) % 1), [x, y, t] = P3(0, 0, CR_NOW - k * 18); g.beginPath(); g.arc(x, y, Math.max(1, S * .9 * t), 0, Math.PI * 2); g.strokeStyle = ink("#ff8a3d", .18 * (1 - k)); g.lineWidth = 2 * t + .5; g.stroke(); }
}

// ── 3D: head tracking through the camera, and stereo ─────────────────────
// A small tracker of its own, nothing fetched: the face is found by the colour of skin (YCbCr),
// then followed with mean shift over a colour model learned from that face (as CAMShift does).
// Its size says how near the head is. 64 by 48 pixels, so it costs next to nothing.
const CRH = { on: false, stream: null, video: null, cv: null, g: null, lock: false, cx: 0, cy: 0, w: 0, hist: new Float32Array(256), prob: new Float32Array(64 * 48), n0: null, cal: [], lost: 0, x: 0, y: 0, z: CR_D, raf: 0, frames: 0 };
async function crHead(on) {
  if (!on) {
    CRH.on = false; if (CRH.stream) CRH.stream.getTracks().forEach(t => t.stop()); CRH.stream = null; CRH.lock = false; CRH.n0 = null; if (CRH.video) CRH.video.srcObject = null; crMark(); return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 320 }, height: { ideal: 240 }, frameRate: { ideal: 30 }, facingMode: "user" }, audio: false });
    if (!CR.on) { stream.getTracks().forEach(t => t.stop()); return; }
    CRH.stream = stream; CRH.video = $("#cr-cam video"); CRH.video.srcObject = stream; await CRH.video.play().catch(quietly);
    if (!CRH.cv) { CRH.cv = document.createElement("canvas"); CRH.cv.width = 64; CRH.cv.height = 48; CRH.g = CRH.cv.getContext("2d", { willReadFrequently: true }); }
    CRH.on = true; CRH.lock = false; CRH.n0 = null; CRH.cal = []; stream.getVideoTracks()[0].onended = () => crHead(false); crMark(); crHeadLoop();
    crSay("Move your head: the tunnel moves like a window", "Camera on. Only this page sees it, and nothing is kept");
  } catch (e) {
    crMark(); crSay(e.name === "NotAllowedError" ? "Windows is keeping the camera from FruityLang" : e.name === "NotFoundError" ? "No camera found. The mouse leans the view instead" : "The camera didn't start. The mouse leans the view instead", "", e.name === "NotAllowedError" ? [["Open Windows settings", () => api("POST", "/system/camera_settings").catch(quietly)]] : [], true);
  }
}
function crHeadLoop() {
  if (!CRH.on) return; const v = CRH.video, next = () => (v.requestVideoFrameCallback ? v.requestVideoFrameCallback(crHeadLoop) : setTimeout(crHeadLoop, 33));
  if (v.readyState >= 2) { try { crHeadFrame(); } catch { /* a frame that wasn't ready */ } } next();
}
function crHeadFrame() {
  const g = CRH.g, Wd = 64, Hd = 48, prob = CRH.prob, hist = CRH.hist; g.drawImage(CRH.video, 0, 0, Wd, Hd); const d = g.getImageData(0, 0, Wd, Hd).data;
  const cbcr = new Uint8Array(Wd * Hd); let seeds = 0, sx = 0, sy = 0;
  for (let i = 0, j = 0; i < Wd * Hd; i++, j += 4) {
    const r = d[j], gg = d[j + 1], b = d[j + 2], Y = .299 * r + .587 * gg + .114 * b, cb = 128 - .168736 * r - .331264 * gg + .5 * b, cr = 128 + .5 * r - .418688 * gg - .081312 * b;
    cbcr[i] = Y > 30 ? ((cb >> 4) << 4) | (cr >> 4) : 0;
    if (!CRH.lock) { const skin = Y > 45 && cr > 135 && cr < 175 && cb > 78 && cb < 130 ? 1 - (i / Wd | 0) / Hd * .5 : 0; prob[i] = skin; if (skin) { seeds += skin; sx += (i % Wd) * skin; sy += (i / Wd | 0) * skin; } }
    else prob[i] = Y > 30 ? hist[cbcr[i]] : 0;
  }
  if (!CRH.lock) {
    if (seeds < 40) return; CRH.cx = sx / seeds; CRH.cy = sy / seeds; CRH.w = Math.max(8, Math.min(34, Math.sqrt(seeds) * 1.1)); crHeadLearn(cbcr, 1, true); CRH.lock = true; CRH.lost = 0; CRH.cal = []; CRH.n0 = null;
  }
  let m00 = 0;
  for (let it = 0; it < 5; it++) {  // mean shift: the window moves to the middle of what looks like the face
    const hw = CRH.w * .6, hh = CRH.w * .75, x0 = Math.max(0, CRH.cx - hw | 0), x1 = Math.min(Wd - 1, CRH.cx + hw | 0), y0 = Math.max(0, CRH.cy - hh | 0), y1 = Math.min(Hd - 1, CRH.cy + hh | 0); let m10 = 0, m01 = 0; m00 = 0;
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const p = prob[y * Wd + x]; m00 += p; m10 += x * p; m01 += y * p; }
    if (m00 < 1) break; const nx = m10 / m00, ny = m01 / m00, moved = Math.abs(nx - CRH.cx) + Math.abs(ny - CRH.cy); CRH.cx = nx; CRH.cy = ny; if (moved < .2) break;
  }
  if (m00 < 10) { if (++CRH.lost > 12) CRH.lock = false; return; } CRH.lost = 0;
  CRH.w += (Math.max(6, Math.min(40, Math.sqrt(m00 / .55))) - CRH.w) * .25; if (++CRH.frames % 6 === 0) crHeadLearn(cbcr, .08, false);
  const nx = CRH.cx / Wd * 2 - 1, ny = CRH.cy / Hd * 2 - 1, size = CRH.w / Wd;
  if (!CRH.n0) { CRH.cal.push([nx, ny, size]); if (CRH.cal.length >= 15) CRH.n0 = CRH.cal.reduce((s, c) => s.map((v, k) => v + c[k] / CRH.cal.length), [0, 0, 0]); return; }
  const k = still.matches ? .5 : 1.5; CRH.x = Math.max(-2, Math.min(2, -(nx - CRH.n0[0]) * k * 1.3)); CRH.y = Math.max(-1.4, Math.min(1.4, -(ny - CRH.n0[1]) * k)); CRH.z = CR_D * Math.max(.55, Math.min(1.8, CRH.n0[2] / size));
}
/** The face's colours, from the middle of the window: what the tracker looks for next. */
function crHeadLearn(cbcr, rate, fresh) {
  const Wd = 64, h = new Float32Array(256), hw = CRH.w * .35, hh = CRH.w * .45; let top = 0;
  for (let y = Math.max(0, CRH.cy - hh | 0); y <= Math.min(47, CRH.cy + hh | 0); y++) for (let x = Math.max(0, CRH.cx - hw | 0); x <= Math.min(63, CRH.cx + hw | 0); x++) { const c = cbcr[y * Wd + x]; if (c) h[c]++; }
  for (const v of h) top = Math.max(top, v); if (!top) return;
  for (let i = 0; i < 256; i++) CRH.hist[i] = fresh ? h[i] / top : CRH.hist[i] * (1 - rate) + h[i] / top * rate;
  let m = 0; for (const v of CRH.hist) m = Math.max(m, v); if (m) for (let i = 0; i < 256; i++) CRH.hist[i] /= m;
}
function crMenu3d(e) {
  const pick = (to) => { CR.stereo = to; localStorage.crStereo = to; crMark(); if (to !== "off") crSay(to === "anaglyph" ? "Red and cyan: put on 3D glasses, red on the left eye" : "Side by side: for 3D screens and viewers", ""); };
  const tick = (on, t) => (on ? "✓  " : "     ") + t;
  openMenu(e, [[tick(CRH.on, CRH.on ? "Head tracking (camera on)" : "Head tracking (camera)"), () => crHead(!CRH.on)], ...(CRH.on ? [["Centre on where I am now", () => { CRH.n0 = null; CRH.cal = []; }]] : []), [tick(CR.stereo === "off", "No stereo"), () => pick("off")], [tick(CR.stereo === "anaglyph", "Red and cyan glasses"), () => pick("anaglyph")], [tick(CR.stereo === "sbs", "Side by side"), () => pick("sbs")]]);
}

// Space plays the loop or ends a hum, Escape throws a hum away: only on this tab, not while typing.
addEventListener("keydown", (e) => {
  if (view !== "create" || /INPUT|TEXTAREA/.test(e.target.tagName) || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === " ") { e.preventDefault(); e.stopImmediatePropagation(); if (e.repeat) return; if (CR.phase === "humming") crHumDone(); else if (CR.phase === "idle") crLoop(!crLooping()); }
  else if (e.key === "Escape" && (CR.phase === "humming" || CR.phase === "waiting")) { e.preventDefault(); e.stopImmediatePropagation(); crHumCancel(); }
}, true);
