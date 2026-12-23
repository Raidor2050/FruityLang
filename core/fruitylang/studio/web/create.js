// The Create tab: one pattern loops inside a tunnel of light, and you say what to add to it.
//
// "Let's make a sub bass that goes..." and hum it: the daemon turns the hum into notes on a new
// part with a fitting sound, folds it into the loop and FruityLang's own player plays it at once.
// "Add hats", "louder", "remove the bass", "done": the pattern goes to the playlist. Words are
// heard in the daemon while they are said (studio/ears.py), offline, and acted on before the sentence
// is over; the line at the bottom takes typing. Both go through one parser (studio/create.py). The
// sections of the song, and the microphone, are in jam.js.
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
  staged: false, chain: Promise.resolve(), era: 0, pre: null, flash: {}, born: {}, lv: {}, launch: 0, eye: { x: 0, y: 0, z: 2 }, mouse: { x: .5, y: .5 },
};
const CR_D = 2.1, CR_NOW = -.55, CR_DZ = .44, CR_AHEAD = 70, CR_R = 1, CR_IPD = .34;
const CR_DRUMS = new Set(["kick", "snare", "clap", "hats", "open", "perc", "shaker", "rim", "ride", "tom", "conga"]);
const CR_HOST = { what: "the tunnel", say: (...a) => crSay(...a), alive: () => CR.on };
try { CR.kinds = JSON.parse(localStorage.crKinds || "{}"); } catch { CR.kinds = {}; }

// ── the page ─────────────────────────────────────────────────────────────
function crBuild() {
  const box = $("#create"); if (CR.built) return; CR.built = true;
  box.innerHTML = `<canvas id="cr-tunnel" aria-hidden="true"></canvas>
    <div id="cr-top"><b id="cr-name">Create</b><span id="cr-facts"></span></div>
    <div id="cr-deck"><div id="cr-say" aria-live="polite"><small></small><b></b><div class="cr-acts"></div></div>
    <section id="cr-jam" aria-label="The song so far" hidden><div id="cr-grid"></div><div id="cr-ends"><button type="button" class="btn" id="cr-all" title="Play all sections, one after another">Play all</button></div></section>
    <form id="cr-line" autocomplete="off">
      <button type="button" id="cr-mic" aria-label="Listen for what to make" title="Listen"><i></i><svg viewBox="0 0 20 20"><rect x="7" y="2.5" width="6" height="10" rx="3"/><path d="M4.5 10a5.5 5.5 0 0 0 11 0M10 15.5V18"/></svg></button>
      <input id="cr-text" spellcheck="false" aria-label="Say or type what to make" placeholder="Say or type: “four on the floor drums and a bass that goes…”, “now the drop”, “send it”">
      <button type="button" id="cr-loop" aria-label="Play the loop" title="Play or stop the loop (Space)"><svg viewBox="0 0 12 12"><path class="i-play" d="M3 1.8v8.4L10 6z"/><path class="i-stop" d="M2.6 2.6h6.8v6.8H2.6z"/></svg></button>
      <button type="button" id="cr-done" class="btn hot" title="Put everything on the playlist: the drums on one track, each tune on its own">Send to playlist</button>
    </form></div>`;
  $("#cr-mic").onclick = () => (CR.phase === "humming" ? crHumDone() : crListen(!CR.ears.on));
  $("#cr-loop").onclick = () => (jamStaged() ? jamAll(false) : crLoop(!crLooping()));
  $("#cr-done").onclick = () => crDo({ do: "send" }); $("#cr-all").onclick = () => jamAll(!jamStaged());
  box.append(headUi(CR_HOST));
  $("#cr-line").onsubmit = (e) => { e.preventDefault(); const t = $("#cr-text"), v = t.value.trim(); if (!v) return; t.value = ""; crTyped(v); };
  $("#cr-text").onkeydown = (e) => { e.stopPropagation(); if (e.key === "Escape") e.target.blur(); };
  const cv = $("#cr-tunnel");
  cv.onpointermove = (e) => { const r = cv.getBoundingClientRect(); CR.mouse = { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height }; };
  cv.onpointerleave = () => { CR.mouse = { x: .5, y: .5 }; };
  cv.onclick = () => { if (CR.phase === "humming") crHumDone(); };
}
function enterCreate() {
  crBuild(); CR.on = true; if (CR.pid && !pat(CR.pid)) crForget(); if (!CR.pid && jamList().length) crKeep(jamList()[0].pattern); JAM.sig = "";
  if (CR.pid && !jamList().some(j => j.pattern === CR.pid)) jamDo({ do: "join", pattern: CR.pid });
  crParts(); crFacts(); crCaption(); crMark(); if (!CR.raf) CR.raf = requestAnimationFrame(crFrame);
  api("GET", "/create/ears", undefined, { quiet: true }).then((s) => { CR.ears = s; crMark(); if (CR.wantEars && s.able) crListen(true); else if (!CR.model?.parts.length) crSay(s.able ? "Press the microphone, then say what to make" : s.why || "Type what to make", "", crIdeas()); }).catch(quietly);
}
function leaveCreate() {
  CR.on = false; CR.era++; CR.chain = Promise.resolve(); voiceOff(); if (CR.phase === "humming" || CR.phase === "waiting") crHumCancel(); if (CR.ears.on) { CR.wantEars = true; crListen(false, true); }
  if (CRH.on) crHead(false); if (crLooping() || jamStaged()) stop(); CR.playingMine = CR.staged = false; CR.mic = false; if (view !== "record") closeMic();
}
const crLooping = () => playing && mode === "pattern" && sel === CR.pid && !!CR.pid;
const crPat = () => (CR.pid ? pat(CR.pid) : null);
function crForget() { CR.pid = null; delete localStorage.crPattern; }
function crKeep(pid) { CR.pid = pid; localStorage.crPattern = pid; }
function crKind(ch, kind) { (CR.kinds[CR.pid] ||= {})[ch] = kind; localStorage.crKinds = JSON.stringify(CR.kinds); }
/** The live recogniser is an update in Settings; offered here too, where it is missed. */
const crOffer = () => (CR.ears.offer && CR.ears.fetching == null ? [[`Get live voice, ${mb(CR.ears.offer)}`, voiceGet]] : []);
const crIdeas = () => [["“Give me some drums”", () => crTyped("give me some drums")], ["“A sub bass that goes…”", () => crTyped("a sub bass that goes")], ["“Now a lead”", () => crTyped("now a lead")]];

/** The top line, the parts, the buttons: what is in the loop now. */
function crFacts() {
  const p = crPat(), name = $("#cr-name"), facts = $("#cr-facts"); if (!name) return;
  name.textContent = p ? p.name : "Create"; const n = p ? Object.keys({ ...p.rows, ...p.roll }).length : 0;
  const j = jamList().find(x => x.pattern === CR.pid); if (j && jamList().length > 1) name.textContent = j.name;
  facts.textContent = p ? [`${p.bars} ${p.bars === 1 ? "bar" : "bars"}`, P.key || "", `${Math.round(+$("#bpm").value || P.tempo || 120)} BPM`, `${n} ${n === 1 ? "part" : "parts"}`].filter(Boolean).join("  ·  ") : "Say what to make, and it plays";
  $("#cr-done").disabled = !n && !jamList().some(j => Object.keys({ ...pat(j.pattern).rows, ...pat(j.pattern).roll }).length); const on = crLooping() || jamStaged(); $("#cr-loop").classList.toggle("on", on); $("#cr-loop").ariaLabel = on ? "Stop the loop" : "Play the loop"; jamMark();
}
const crParts = () => jamDraw();
const crKindOf = (ch) => (CR.kinds[CR.pid] || {})[ch] || crGuess(ch);
function crPartMenu(e, pt) {
  const kind = crKindOf(pt.ch), hummed = !pt.drum && !CR_DRUMS.has(kind);
  openMenu(e, [...(hummed ? [["Hum it again", () => crHumStart({ part: kind || "lead", label: pt.name }, pt.ch)], ["Another sound", () => crChange("sound", [pt.ch])], ["Octave up", () => crChange("octave", [pt.ch], "", "", { value: 1 })], ["Octave down", () => crChange("octave", [pt.ch], "", "", { value: -1 })]] : []), ["Busier", () => crChange("busier", [pt.ch])], ["Simpler", () => crChange("simpler", [pt.ch])], ["Louder", () => crChange("louder", [pt.ch])], ["Quieter", () => crChange("quieter", [pt.ch])], ["Remove", () => crChange("remove", [pt.ch]), "bad"]]);
}
/** What a channel is for, from its name, for parts made before this page knew. */
function crGuess(ch) {
  const n = ((P.rack[ch] || {}).name || "").toLowerCase(); return [["sub", "sub"], ["808", "808"], ["bass", "bass"], ["kick", "kick"], ["snare", "snare"], ["clap", "clap"], ["rim", "rim"], ["ride", "ride"], ["shaker", "shaker"], ["conga", "conga"], ["perc", "perc"], [" tom", "tom"], ["open", "open"], ["hat", "hats"], ["pad", "pad"], ["chord", "chords"], ["pluck", "pluck"], ["key", "keys"], ["bell", "bell"], ["string", "strings"], ["guitar", "guitar"], ["vocal", "vocal"], ["lead", "lead"]].find(([w]) => n.includes(w))?.[1] || "";
}
function crMark() {
  const mic = $("#cr-mic"); if (!mic) return; const box = $("#create");
  box.dataset.ears = CR.ears.on ? "on" : CR.ears.able ? "off" : "none"; box.dataset.phase = CR.phase;
  mic.ariaPressed = !!CR.ears.on; mic.title = CR.phase === "humming" ? "Done humming (Space)" : CR.ears.on ? "Listening. Click to stop" : CR.ears.able ? `Listen${CR.ears.by ? ` (${CR.ears.by})` : ""}` : CR.ears.why || "Type what to make";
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
  if (!CR.on || (CR.phase === "humming" && !e.command)) return;
  if (!e.final) { CR.heard = e.text; $("#cr-say small") && ($("#cr-say small").textContent = e.text); return; }
  CR.heard = ""; if (!e.command) { if (e.live) { $("#cr-say small").textContent = `“${e.text}”`; return; } if (e.text) crSay("Didn't catch that", `“${e.text}”`, crIdeas()); return; }
  crDo(e.command, e.text);
}
async function crTyped(text) {
  let cmd; try { cmd = await api("POST", "/create/say", { text }, { quiet: true }); } catch (e) { return crSay(e.message, "", [], true); }
  crDo(cmd, text); for (const more of cmd.then || []) crDo(more, more.text);
}
/** The ears' own news: the recogniser is being fetched, or is here now. */
function crEars(e) {
  CR.ears = e.state; voiceDraw(); if (e.came && !CR.on) toast("Live voice is ready in Create"); if (!CR.on) return; crMark();
  if (e.state.fetching != null) { if (CR.phase === "idle") crSay(`Getting live voice: ${Math.round(e.state.fetching * 100)}%`, "Once only. What you say stays on this computer"); }
  else if (e.came) CR.wantEars ? crListen(true) : crSay("Live voice is ready", "Press the microphone, then say what to make"); else if (e.came === false) crSay(e.state.bad || "The download stopped", "", [["Try again", voiceGet]], true);
}
function crListen(on, quiet) {
  if (on && !CR.ears.able) { $("#cr-text").focus(); return crSay(CR.ears.why || "Type what to make", "", [...crOffer(), ...crIdeas()]); }
  if (on) ctx(); CR.wantEars = on && !quiet ? true : quiet ? CR.wantEars : false;
  api("POST", "/create/ears", { on }, { quiet: true }).then(async (s) => {
    CR.ears = s; crMark(); if (!on || !CR.on) return voiceOff(); if (s.fetching !== null && !s.on) return crEars({ state: s });
    if (s.live) { CR.mic = true; if (!await voiceOn()) return crListen(false, true); openMic(); } if (CR.on && CR.phase === "idle") crSay("Listening", crPat() ? "" : "Say what to make. It plays while you talk", [...crOffer(), ...crIdeas()]);
  }).catch((e) => { CR.ears.on = false; crMark(); if (!quiet) crSay(e.message, "", [["Type instead", () => $("#cr-text").focus()]], true); });
  CR.ears.on = on; crMark();
}

/** Commands come faster than they are done: one after another, and none in the middle of a hum. */
function crDo(cmd, heard = "") {
  const era = CR.era, next = async () => {
    while (CR.phase !== "idle" && CR.on && era === CR.era) await new Promise(r => setTimeout(r, 60));
    if (CR.on && era === CR.era) await crDoNow(cmd, heard);
  };
  return (CR.chain = CR.chain.then(next).catch((e) => crSay(e.message, "", [], true)));
}
/** One command, from the parser: do it, and say what was done. */
async function crDoNow(cmd, heard = "") {
  const small = heard ? `“${heard}”` : "", m = crModel(), are = (kind) => (m ? m.parts : []).filter(pt => kind === "drums" ? pt.drum : [(CR.kinds[CR.pid] || {})[pt.ch], crGuess(pt.ch)].includes(kind)).map(pt => pt.ch), chans = (kind) => { const c = are(kind); return c.length || kind !== "bass" ? c : [...are("sub"), ...are("808")]; };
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
      const which = cmd.part ? chans(cmd.part) : cmd.do === "remove" ? (CR.last ? CR.last.chs || [CR.last.ch] : []) : [];
      if (cmd.part && !which.length) return crSay(`No ${(cmd.label || cmd.part).toLowerCase()} in the loop`, small);
      if (cmd.do === "remove" && !which.length) return crSay("Say which part: “remove the hats”", small);
      return crChange(cmd.do, which, small);
    }
    case "busier": case "simpler": case "octave": case "sound": {
      const all = m ? m.parts : [], tunes = all.filter(pt => !CR_DRUMS.has(crKindOf(pt.ch))).map(pt => pt.ch); let which = cmd.part ? chans(cmd.part) : CR.last && all.some(pt => pt.ch === CR.last.ch) ? (CR.last.chs || [CR.last.ch]).filter(c => all.some(pt => pt.ch === c)) : all.map(pt => pt.ch);
      if (!cmd.part && (cmd.do === "octave" || cmd.do === "sound")) which = which.filter(c => tunes.includes(c)).concat(tunes).slice(0, 1);
      if (!which.length) return crSay(cmd.part ? `No ${(cmd.label || cmd.part).toLowerCase()} in the loop` : "Add something first", small); return crChange(cmd.do, which, small, "", { hints: cmd.hints, value: cmd.value });
    }
    case "section": {
      const first = !jamList().length || !crPat(); if (first && !crPat()) return crSay("Add something first", small, crIdeas()); await save(); const r = await jamDo({ do: "new", from: CR.pid, kind: cmd.part || "", empty: (cmd.hints || []).includes("empty") }); if (!r) return;
      await jamGo(r.pattern, true); return crSay(r.section.name.length > 1 ? r.section.name : `Section ${r.section.name}`, small || "Say what to add or take out. “Play it all” plays the sections in a row");
    }
    case "goto": { const r = await jamDo({ do: "find", kind: cmd.part || "", number: cmd.value || 0 }); if (r) { await jamGo(r.pattern, true); crSay(r.section.name.length > 1 ? r.section.name : `Section ${r.section.name}`, small); } return; }
    case "playall": await jamAll(true); return CR.staged ? crSay("All of it", small) : undefined;
    case "send": case "done": return crDone(small);
    case "tempo": case "faster": case "slower": {
      const now = +$("#bpm").value || P.tempo || 120, to = cmd.do === "tempo" ? cmd.value : now + (cmd.do === "faster" ? 8 : -8);
      await sendTempo(to); crFacts(); return crSay(`${Math.round(to)} BPM`, small);
    }
    case "undo": timeTravel(undo, redo); await save(); crParts(); crFacts(); return crSay("Undone", small);
    case "clear": if (!crPat()) return crSay("The loop is empty", small); return crChange("remove", [], small, "Cleared. Say what to make");
    case "play": if (!crPat()) return crSay("Add something first", small, crIdeas()); crLoop(true); return crSay("Playing", small);
    case "stop": jamStaged() ? jamAll(false) : crLoop(false); return crSay("Stopped", small);
    case "help": return crSay("Say a part, then hum it", "“a boom bap beat and a bass that goes…”, “busier”, “a darker lead”, “remove the hats”, “now the drop”, “play it all”, “send it”", crIdeas());
    default: return crSay("Didn't get that", small || "", crIdeas());
  }
}
async function crDrums(cmd, small) {
  crSay(`Adding ${cmd.label.toLowerCase()}`, small); let r;
  try { r = await api("POST", "/create/drums", { pattern: crPat() ? CR.pid : null, parts: cmd.parts || [cmd.part], groove: cmd.groove || "" }, { quiet: true }); } catch (e) { return crFail(e, small); }
  crKeep(r.pattern); for (const a of r.added) { crKind(a.channel, a.part); CR.born[a.channel] = performance.now(); } CR.last = { part: r.added.length > 1 ? "drums" : r.added[0].part, ch: r.added.at(-1).channel, chs: r.added.map(a => a.channel) };
  if (r.tempo) await sendTempo(r.tempo); await crPulled(); crLoop(true); crSay(r.groove ? `${r.groove}, ${Math.round(+$("#bpm").value || r.tempo || 120)} BPM` : r.added.map(a => a.name).join(", "), small);
}
async function crChange(how, channels, small = "", said = "", more = {}) {
  if (!crPat()) return crSay("The loop is empty", small);
  let r; try { r = await api("POST", "/create/change", { pattern: CR.pid, do: how, channels, kinds: Object.fromEntries(channels.map(c => [c, crKindOf(c)])), ...more }, { quiet: true }); } catch (e) { return crFail(e, small); }
  if (how === "remove" && CR.last && (!channels.length || channels.includes(CR.last.ch))) CR.last = null;
  await crPulled(); const names = (channels.length > 2 && channels.every(c => CR_DRUMS.has(crKindOf(c))) ? "Drums" : channels.map(c => (P.rack[c] || {}).name).filter(Boolean).join(", ")) || "Everything";
  crSay(said || { remove: `${names}: gone`, louder: `${names}: louder`, quieter: `${names}: quieter`, busier: `${names}: busier`, simpler: `${names}: simpler`, sound: `${names}: ${(r.sounds || {})[channels[0]] || "another sound"}`, octave: `${names}: an octave ${more.value < 0 ? "down" : "up"}` }[how], small);
}
function crFail(e, small) {
  const fl = /FL's own channels/.test(e.message);
  crSay(e.message, small, fl ? [["Start a new song", crNewSong]] : [], true);
}
async function crNewSong() { if (!await saveFirst("starting a new song")) return; try { await api("POST", "/project/new", {}, { quiet: true }); } catch (e) { return crSay(e.message, "", [], true); } crForget(); await crPulled(); crSay("A new song. Say what to make", "", crIdeas()); }
async function crPulled() { await pullSong().catch(quietly); loadChannels(); crParts(); crFacts(); }

// ── the loop ─────────────────────────────────────────────────────────────
async function crLoop(on, again) {
  if (on && jamStaged() && !again) return;  // all of it plays: what was added is heard when its section comes
  if (!on) { if (crLooping() || CR.playingMine) stop(); CR.playingMine = false; crFacts(); return; }
  const p = crPat(); if (!p) return; sel = CR.pid; CR.playingMine = true; CR.staged = false; if (crLooping() && !again) return;
  await save(); await api("POST", "/transport/play", { mode: "pattern", pattern: CR.pid, start: 0 }).catch(quietly); mode = "pattern"; CR.anchor = null; CR.seen = [];
}
/** Where the loop is: FL's or our player's bar reports, against the page's clock. The earliest is
 *  the truest (a report only ever arrives late), so the loop's start is the smallest of the last few. */
function crTick(e) {
  const all = jamStaged(); if (!CR.on || !(crLooping() || all)) return; const p = crPat(), bars = all ? jamTotal() : p && p.bars; if (!bars) return;
  const bar = (240 / (+$("#bpm").value || P.tempo || 120)) * 1000, L = bars * bar; let t = performance.now() - ((e.bar % bars) + e.frac) * bar;
  if (CR.anchor !== null) t -= L * Math.round((t - CR.anchor) / L);
  CR.seen.push(t); if (CR.seen.length > 30) CR.seen.shift();
  const least = Math.min(...CR.seen); CR.anchor = CR.anchor === null || Math.abs(least - CR.anchor) > 120 ? least : CR.anchor + (least - CR.anchor) * .3;
}
/** Channel levels while it plays: each part's light swells with it. */
function crMeter(e) { if (!CR.on || !e.channels) return; for (const k in CR.lv) CR.lv[k] *= .6; for (const [k, v] of Object.entries(e.channels)) CR.lv[k] = Math.max(CR.lv[k] || 0, Math.min(1, v * 2.2)); }

// ── humming a part ───────────────────────────────────────────────────────
async function crHumStart(cmd, channel = null, small = "") {
  if (RC.phase !== "idle" || LS.on || HUM.on) { crHumEnd(); return crSay("Finish the recording first", small); }
  if (!crPat()) {  // a tune first: an empty loop goes round, with a click to hum to
    const id = uid("p"), name = (() => { let n = 1; while (P.patterns.some(p => p.name === `Create ${n}`)) n++; return `Create ${n}`; })();
    edit(() => P.patterns.push({ id, name, color: "#ff8a3d", bars: 2, rows: {}, notes: {}, roll: {} })); crKeep(id); await save();
  }
  if (jamStaged()) await crLoop(true, true);
  const label = cmd.label || cmd.part; CR.pre = crLooping() && CR.anchor !== null && RC.stream ? [] : null; CR.hum = { part: cmd.part, hints: cmd.hints || [], channel, label, color: crColor(cmd.part) }; CR.phase = "waiting"; crMark();
  crSay(`Hum the ${label.toLowerCase()}`, small || "Opening the microphone"); ctx(); CR.mic = true;
  if (CR.ears.on) api("POST", "/create/ears", { hum: true }, { quiet: true }).catch(quietly);
  const ok = await openMic(); if (CR.phase !== "waiting") return; if (!ok) { const n = RC.note; RC.note = null; crHumEnd(); return crSay(n ? n.text : "The microphone didn't start", "", [["Try again", () => crHumStart(cmd, channel)]], true); }
  await crLoop(true); const pre = CR.pre || []; CR.pre = null; RC.tape = []; CR.ring.fill(0); Object.assign(CR, { trace: [], first: 0, quiet: 0, notes: 0, level: 0, floor: 1, phase: "humming", open: ctxNow() }); crMark();
  for (const [f, d] of pre) { RC.tape.push([f, d]); crTape(f, d); }  // hummed before we were ready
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
  crKind(made.channel, made.part); CR.pre = null; CR.born[made.channel] = performance.now(); CR.last = { part: made.part, ch: made.channel };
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
  const p = crPat() || pat((jamList()[0] || {}).pattern); if (!p) return crSay("Add something first", small, crIdeas());
  if (CR.phase === "humming" || CR.phase === "waiting") crHumCancel(); CR.phase = "placing"; crMark(); crSay("Off to the playlist", small);
  let r; try { await save(); r = await api("POST", "/create/send", {}, { quiet: true }); } catch (e) { CR.phase = "idle"; crMark(); return crFail(e, small); }
  if (jamStaged() || crLooping()) stop(); CR.staged = CR.playingMine = false; CR.launch = performance.now(); await new Promise(res => setTimeout(res, still.matches ? 0 : 520));
  const cv = $("#cr-tunnel").getBoundingClientRect(), from = { from: new DOMRect(cv.left + cv.width / 2 - 130, cv.top + cv.height / 2 - 26, 260, 52), label: p.name, color: "#ff8a3d" };
  CR.phase = "idle"; crForget(); CR.last = null; sel = r.patterns[0]; selClip = r.clips[0]; goView("playlist"); await pullSong().catch(quietly);
  const clip = $(`#lanes .clip[data-id="${r.clips[0]}"]`); if (clip) await flyInto(from, clip); landClips(r.clips);
  toast(`${r.name} is on the playlist: ${r.bars} bars, ${r.lanes.length} ${r.lanes.length === 1 ? "track" : "tracks"}`); CR.launch = 0;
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
    const kind = crKindOf(ch), drum = CR_DRUMS.has(kind) || (!(p.roll || {})[ch] && row.length > 0);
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
  if (jamStaged() && CR.anchor !== null) { const at = jamAt((ms - CR.anchor) / step); if (at) { CR.nowStep = at.into; if (at.j.pattern !== CR.pid) { crKeep(at.j.pattern); CR.model = null; crParts(); crFacts(); return; } } }
  else if (crLooping() && CR.anchor !== null) CR.nowStep = (ms - CR.anchor) / step; else if (!still.matches) CR.nowStep += dt * (CR.phase === "idle" ? .9 : 0);
  if (CR.nowStep < CR.prevStep - L / 2) CR.prevStep = CR.nowStep;
  for (const k in CR.flash) CR.flash[k] *= Math.exp(-dt * 7); for (const k in CR.lv) CR.lv[k] *= Math.exp(-dt * 3);
  if (m && (crLooping() || jamStaged())) for (const pt of m.parts) for (const e of pt.ev) { const k = Math.floor((CR.nowStep - e.s) / L) * L + e.s; if (k > CR.prevStep && k <= CR.nowStep) CR.flash[pt.ch] = Math.min(1.4, (CR.flash[pt.ch] || 0) * .5 + e.v / 100); }
  jamRun(); CR.eye = headEye(ms, CR_D, W / H, CR.mouse); if (m !== CR.drawn) { CR.drawn = m; crParts(); crFacts(); }
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.globalCompositeOperation = "source-over"; g.fillStyle = "#000"; g.fillRect(0, 0, W, H); g.globalCompositeOperation = "lighter"; g.lineCap = "round";
  const eye = CR.eye, launch = CR.launch ? Math.min(1, (ms - CR.launch) / 520) : 0, scene = { m, L, ms, launch, p };
  if (CRH.stereo === "off") crScene(g, 0, W, H, eye, scene, null);
  else if (CRH.stereo === "anaglyph") { crScene(g, 0, W, H, { ...eye, x: eye.x - CR_IPD / 2 }, scene, "L"); crScene(g, 0, W, H, { ...eye, x: eye.x + CR_IPD / 2 }, scene, "R"); }
  else { for (const [side, x0] of [[-1, 0], [1, W / 2]]) { g.save(); g.beginPath(); g.rect(x0, 0, W / 2, H); g.clip(); crScene(g, x0, W / 2, H, { ...eye, x: eye.x + side * CR_IPD / 2 }, scene, null); g.restore(); } }
  if (CR.phase === "humming" || CR.phase === "waiting") { const r = $("#cr-mic i"); if (r) r.style.transform = `scale(${(1 + CR.level * 1.4).toFixed(3)})`; }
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
      const sounding = (crLooping() || jamStaged()) && sa <= now && now < sa + Math.max(1, e.len), lift = sounding ? 1.8 : 1, al = Math.min(1, f * (.5 + e.v / 254) * lift);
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

// Space plays the loop or ends a hum, Escape throws a hum away: only on this tab, not while typing.
addEventListener("keydown", (e) => {
  if (view !== "create" || /INPUT|TEXTAREA/.test(e.target.tagName) || e.ctrlKey || e.altKey || e.metaKey) return;
  if (e.key === " ") { e.preventDefault(); e.stopImmediatePropagation(); if (e.repeat) return; if (CR.phase === "humming") crHumDone(); else if (CR.phase === "idle") jamStaged() ? jamAll(false) : crLoop(!crLooping()); }
  else if (e.key === "Escape" && (CR.phase === "humming" || CR.phase === "waiting")) { e.preventDefault(); e.stopImmediatePropagation(); crHumCancel(); }
}, true);
