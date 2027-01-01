// The Create tab: one pattern loops inside a tunnel of light, and you say what to add to it.
//
// "Let's make a sub bass that goes..." and hum it: the daemon turns the hum into notes on a new
// part with a fitting sound, folds it into the loop and FruityLang's own player plays it at once.
// "Add hats", "louder", "remove the bass", "done": the pattern goes to the main playlist. Words are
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
    <div id="cr-takes" aria-label="Your recordings"></div>
    <aside id="cr-wish" aria-label="Things you can say"><div></div></aside>
    <div id="cr-deck"><div id="cr-say" aria-live="polite"><small></small><b></b><div class="cr-acts"></div></div>
    <section id="cr-jam" aria-label="The song so far" hidden><div id="cr-grid"></div><div id="cr-ends"><button type="button" class="btn" id="cr-all" title="Play all sections, one after another">Play all</button><button type="button" class="btn" id="cr-one" title="Put only the loop you hear on the main playlist. It stays here too">Send this loop</button></div></section>
    <section id="cr-hand" aria-label="Play it in" hidden></section>
    <form id="cr-line" autocomplete="off">
      <button type="button" id="cr-mic" aria-label="Listen for what to make" title="Listen"><i></i><svg viewBox="0 0 20 20"><rect x="7" y="2.5" width="6" height="10" rx="3"/><path d="M4.5 10a5.5 5.5 0 0 0 11 0M10 15.5V18"/></svg></button>
      <label id="cr-in"><span id="cr-ghost" aria-hidden="true"></span><input id="cr-text" spellcheck="false" aria-label="Say or type what to make" placeholder="Say or type what to make"></label>
      <button type="button" id="cr-ask" aria-label="What can I say?" title="What can I say?">?</button>
      <button type="button" id="cr-loop" aria-label="Play the loop" title="Play or stop the loop (Space)"><svg viewBox="0 0 12 12"><path class="i-play" d="M3 1.8v8.4L10 6z"/><path class="i-stop" d="M2.6 2.6h6.8v6.8H2.6z"/></svg></button>
      <button type="button" id="cr-done" class="btn hot" title="Put everything on the main playlist: the drums on one track, each tune on its own">Send to main playlist</button>
    </form></div>`;
  $("#cr-mic").onclick = () => spkMic() || (CR.phase === "humming" ? crHumDone() : CR.phase === "singing" ? sgDone() : CR.phase === "playing" ? piDone() : crListen(!CR.ears.on));
  $("#cr-loop").onclick = () => (PM.on ? pmPlay() : jamStaged() ? jamAll(false) : crLoop(!crLooping()));
  $("#cr-done").onclick = () => crDo(PM.on ? { do: "screen", what: "loop" } : { do: "send" }); $("#cr-one").onclick = () => crDo({ do: "send", hints: ["only"] }); $("#cr-all").onclick = () => jamAll(!jamStaged());
  box.append(headUi(CR_HOST)); $(".h3d", box).prepend(knButton(), bkButton()); $(".h3d", box).append(...spkButton()); knMark(); spkMark(); bkSet({}, true); pmBuild();
  $("#cr-line").onsubmit = (e) => { e.preventDefault(); const t = $("#cr-text"), v = t.value.trim(); if (!v) return; t.value = ""; stGhost(); stKeep(v); crTyped(v); };
  stBuild();
  const cv = $("#cr-tunnel");
  cv.onpointermove = (e) => { const r = cv.getBoundingClientRect(); CR.mouse = { x: (e.clientX - r.left) / r.width, y: (e.clientY - r.top) / r.height }; };
  cv.onpointerleave = () => { CR.mouse = { x: .5, y: .5 }; };
  cv.onclick = () => { if (CR.phase === "humming") crHumDone(); else if (CR.phase === "singing") sgDone(); };
}
function enterCreate() {
  crBuild(); CR.on = true; if (CR.pid && !pat(CR.pid)) crForget(); if (!CR.pid && jamList().length) crKeep(jamList()[0].pattern); JAM.sig = "";
  if (CR.pid && !jamList().some(j => j.pattern === CR.pid)) jamDo({ do: "join", pattern: CR.pid });
  crParts(); crFacts(); crCaption(); crMark(); stEnter(); if (!CR.raf) CR.raf = requestAnimationFrame(crFrame);
  api("GET", "/create/ears", undefined, { quiet: true }).then((s) => { CR.ears = s; crMark(); if (CR.wantEars && s.able) crListen(true); else if (!CR.model?.parts.length) crSay(s.able ? "Press the microphone, then say what to make" : s.why || "Type what to make", "", crIdeas()); }).catch(quietly).then(spkEnter);
}
function leaveCreate() {
  knLeave(); spkLeave(); CR.on = false; CR.era++; CR.chain = Promise.resolve(); voiceOff(); if (CR.phase === "playing") piDone(); if (SG.on) sgCancel(); if (CR.phase === "humming" || CR.phase === "waiting") crHumCancel(); if (CR.ears.on) { CR.wantEars = true; crListen(false, true); }
  mnClose(); pmForget(); MN.ask = MN.was = null; if (CRH.on) crHead(false); if (crLooping() || jamStaged()) stop(); CR.playingMine = CR.staged = false; CR.mic = false; if (view !== "record") closeMic();
}
const crLooping = () => playing && mode === "pattern" && sel === CR.pid && !!CR.pid;
const crPat = () => (CR.pid ? pat(CR.pid) : null);
function crForget() { CR.pid = null; delete localStorage.crPattern; }
function crKeep(pid) { CR.pid = pid; localStorage.crPattern = pid; }
function crKind(ch, kind) { (CR.kinds[CR.pid] ||= {})[ch] = kind; localStorage.crKinds = JSON.stringify(CR.kinds); }
/** The live recogniser is an update in Settings; offered here too, where it is missed. */
const crOffer = () => (CR.ears.offer && CR.ears.fetching == null ? [[`Get ${CR.ears.here ? "better ears" : "live voice"}, ${mb(CR.ears.offer)}`, voiceGet]] : []);

/** The top line, the parts, the buttons: what is in the loop now. */
function crFacts() {
  const p = crPat(), name = $("#cr-name"), facts = $("#cr-facts"); if (!name) return;
  name.textContent = p ? p.name : "Create"; const n = p ? Object.keys({ ...p.rows, ...p.roll }).length : 0;
  const j = jamList().find(x => x.pattern === CR.pid); if (j && jamList().length > 1) name.textContent = j.name;
  facts.textContent = p ? [`${p.bars} ${p.bars === 1 ? "bar" : "bars"}`, P.key || "", `${Math.round(+$("#bpm").value || P.tempo || 120)} BPM`, `${n} ${n === 1 ? "part" : "parts"}`].filter(Boolean).join("  ·  ") : "Say what to make, and it plays";
  sgPanels(); $("#cr-one").disabled = !n; $("#cr-done").disabled = !n && !jamList().some(j => Object.keys({ ...pat(j.pattern).rows, ...pat(j.pattern).roll }).length); if (PM.on) $("#cr-done").disabled = false; const on = crLooping() || jamStaged() || PM.on && mnPlaying(); $("#cr-loop").classList.toggle("on", on); $("#cr-loop").ariaLabel = on ? "Stop the loop" : "Play the loop"; jamMark();
}
const crParts = () => jamDraw();
const crKindOf = (ch) => (CR.kinds[CR.pid] || {})[ch] || crGuess(ch);
function crPartMenu(e, pt) {
  const kind = crKindOf(pt.ch), voice = sgIs(pt.ch), tune = !voice && !pt.drum && !CR_DRUMS.has(kind), go = (how, more = {}) => () => crChange(how, [pt.ch], "", "", more), fx = (what, value = 1) => go("fx", { what, value }), off = !!(P.rack[pt.ch] || {}).mute;
  const more = (e2) => openMenu(e2, [["Reverb", fx("reverb")], ["Echo", fx("delay")], ["Distortion", fx("distortion")], ["Wide chorus", fx("chorus")], ["Pump with the kick", fx("pump")], ["Lo-fi tape", fx("tape")], ["Chopped up", fx("stutter")], ["Muffled", fx("filter")], ["Brighter", fx("bright")], ["Warmer", fx("warm")], ["No effects", go("dry")]]);
  openMenu(e, [...(tune ? [["Another tune", () => crDo({ do: "vary", part: kind })], ["Hum it instead", () => crHumStart({ part: kind || "lead", label: pt.name }, pt.ch)], ["Play this instrument", () => crDo({ do: "playin", what: "channel", ch: pt.ch })]] : []), ...(voice ? [["Sing it again", () => sgStart({ channel: pt.ch })]] : [["Another sound", go("sound")]]), ...(tune ? [["Octave up", go("octave", { value: 1 })], ["Octave down", go("octave", { value: -1 })], ["Layer it", go("layer")]] : []),
    ["Effects…", () => more(e)], [off ? "Unmute" : "Mute", go(off ? "unmute" : "mute")], ["Solo", go("solo")], ...(voice ? [] : [["Busier", go("busier")], ["Simpler", go("simpler")]]), ["Louder", go("louder")], ["Quieter", go("quieter")], ["Remove", go("remove"), "bad"]]);
}
/** What a channel is for, from its name, for parts made before this page knew. */
function crGuess(ch) {
  const n = ((P.rack[ch] || {}).name || "").toLowerCase(); return [["war drum", "wardrums"], ["braam", "braam"], ["orchestra", "orchestra"], ["woodwind", "winds"], ["voice", "vocal"], ["sub", "sub"], ["808", "808"], ["log b", "log"], ["bass", "bass"], ["kick", "kick"], ["snare", "snare"], ["clap", "clap"], ["rim", "rim"], ["ride", "ride"], ["shaker", "shaker"], ["conga", "conga"], ["perc", "perc"], [" tom", "tom"], ["open", "open"], ["hat", "hats"], ["pad", "pad"], ["chord", "chords"], ["pluck", "pluck"], ["stab", "stab"], ["arp", "arp"], ["organ", "organ"], ["mallet", "mallet"], ["brass", "brass"], ["sax", "sax"], ["flute", "flute"], ["riser", "riser"], ["impact", "impact"], ["downl", "downer"], ["siren", "siren"], ["key", "keys"], ["bell", "bell"], ["string", "strings"], ["guitar", "guitar"], ["harp", "harp"], ["vocal", "vocal"], ["lead", "lead"]].find(([w]) => n.includes(w))?.[1] || "";
}
function crMark() {
  const mic = $("#cr-mic"); if (!mic) return; const box = $("#create");
  box.dataset.ears = CR.ears.on ? "on" : CR.ears.able ? "off" : "none"; box.dataset.phase = CR.phase;
  mic.ariaPressed = !!CR.ears.on; mic.title = CR.phase === "humming" ? "Done humming (Space)" : CR.ears.on ? "Listening. Click to stop" : CR.ears.able ? `Listen${CR.ears.by ? ` (${CR.ears.by})` : ""}` : CR.ears.why || "Type what to make";
}

// ── what is said ─────────────────────────────────────────────────────────
/** A caption over the line: what was heard (small) and what is happening (big). */
function crSay(big, small = "", acts = [], bad = false) {
  const s = $("#cr-say"); if (!s) return; knClear(s); $("small", s).textContent = small; $("b", s).textContent = big; s.classList.toggle("bad", bad);
  $(".cr-acts", s).replaceChildren(...acts.map(([t, fn]) => btn(t, "text", fn))); clearTimeout(CR.sayT);
  if (big && !still.matches) spring($("b", s), [{ opacity: 0, transform: "translateY(8px) scale(.96)" }, { opacity: 1, transform: "none" }], { ms: 480 });
}
const crCaption = () => crSay("", CR.heard);
/** Speech events from the daemon: live words while you talk, then a command. */
function crHeard(e) {
  if (!CR.on || ((CR.phase === "humming" || CR.phase === "singing") && !e.command)) return;
  if (!e.final) { stHeard(e.text); CR.heard = e.text; $("#cr-say small") && ($("#cr-say small").textContent = e.text); return; }
  if (MN.ask && /^(yes|yeah|yep|sure|please do|do it|ok|okay)\b/i.test(e.text || "")) return mnYes(e.text);
  if (YO.ask && /^(yes|yeah|yep|sure|please do|do it|ok|okay)\b/i.test(e.text || "")) return yoMeant(YO.teach, YO.ask);
  if (SPK.on && e.text) { CR.heard = ""; return spkHeard(e); }
  CR.heard = ""; if (!e.command) { if (e.live) { $("#cr-say small").textContent = `“${e.text}”`; return; } if (e.text) crSay("Didn't catch that", `“${e.text}”`, crIdeas()); return; }
  yoNew(e.text, e.command); crDo(e.command, e.text);
}
/** The part "it" is: only right after it was made or changed by name. */
const crAbout = () => (CR.last && CR.last.part && crPat() ? CR.last.part : "");
/** `plain`: an order for certain, also while Create talks (speak.js). */
async function crTyped(text, plain) {
  if (MN.ask && /^(yes|yeah|yep|sure|please do|do it|ok|okay)\b/i.test(text)) return mnYes(text);
  if (YO.ask && /^(yes|yeah|yep|sure|please do|do it|ok|okay)\b/i.test(text)) return yoMeant(YO.teach, YO.ask);
  if (SPK.on && !plain && await spkTurn(text)) return;
  let cmd; try { cmd = await api("POST", "/create/say", { text, screen: PM.on ? "main" : "loop", about: crAbout() }, { quiet: true }); } catch (e) { return crSay(e.message, "", [], true); }
  yoNew(text, cmd); crDo(cmd, text); for (const more of cmd.then || []) crDo(more, more.text);
}
/** The ears' own news: the recogniser is being fetched, or is here now. */
function crEars(e) {
  CR.ears = e.state; voiceDraw(); if (e.came && !CR.on) toast("Live voice is ready in Create"); if (!CR.on) return; crMark();
  if (e.state.fetching != null) { if (CR.phase === "idle") crSay(`Getting live voice: ${Math.round(e.state.fetching * 100)}%`, "Once only. What you say stays on this computer"); }
  else if (e.came) CR.wantEars ? crListen(true) : crSay("Live voice is ready", "Press the microphone, then say what to make"); else if (e.came === false) crSay(e.state.bad || "The download stopped", "", [["Try again", voiceGet]], true);
}
function crListen(on, quiet) {
  if (on && !CR.ears.able) { $("#cr-text").focus(); return crSay(CR.ears.why || "Type what to make", "", [...crOffer(), ...crIdeas()]); }
  if (on) { ctx(); spkHush(); } CR.wantEars = on && !quiet ? true : quiet ? CR.wantEars : false;
  api("POST", "/create/ears", { on }, { quiet: true }).then(async (s) => {
    CR.ears = s; crMark(); if (!on || !CR.on) return voiceOff(); if (s.fetching !== null && !s.on) return crEars({ state: s });
    if (s.live) { CR.mic = true; if (!await voiceOn()) return crListen(false, true); openMic(); } if (CR.on && CR.phase === "idle") crSay("Listening", crPat() ? "" : "Say what to make. It plays while you talk", [...crOffer(), ...crIdeas()]);
  }).catch((e) => { CR.ears.on = false; crMark(); if (!quiet) crSay(e.message, "", [["Type instead", () => $("#cr-text").focus()]], true); });
  CR.ears.on = on; crMark();
}

/** Commands come faster than they are done: one after another, and none in the middle of a hum. */
function crDo(cmd, heard = "") {
  heard = yoHeard(cmd, heard); const era = CR.era, next = async () => {
    if (CR.phase === "playing") { await piDone(); if (["done", "stop"].includes(cmd.do) && !/send|playlist/.test(cmd.text || heard)) return; }
    else if (CR.phase === "singing" && ["done", "stop"].includes(cmd.do)) return sgDone();
    while (CR.phase !== "idle" && CR.on && era === CR.era) await new Promise(r => setTimeout(r, 60));
    if (CR.on && era === CR.era) { if (cmd.do !== "none") stFirst(); const kn = knBefore(), was = PM.on ? mnShot() : null, len = yoBefore(cmd); cmd.when ? pmLater(cmd, heard) : await crDoNow(cmd, heard); if (was && PM.on && cmd.do !== "main" && PM.seen !== pmSig()) pmMove(was, []); if (!cmd.when) knAfter(cmd, kn); spkDid(cmd); yoAfter(cmd, len); }
  };
  return (CR.chain = CR.chain.then(next).catch((e) => crSay(e.message, "", [], true)));
}
/** One command, from the parser: do it, and say what was done. */
async function crDoNow(cmd, heard = "") {
  const small = heard ? `“${heard}”` : ""; if (cmd.do === "app" && KN_APP[cmd.what]) return KN_APP[cmd.what](cmd, small);  // asking changes nothing
  if (PM.on && PM_LOOP.has(cmd.do)) { pmGo("loop", "", true); await new Promise(r => setTimeout(r, still.matches ? 0 : 420)); }
  const m = crModel(), are = (kind) => (m ? m.parts : []).filter(pt => kind === "drums" ? pt.drum && !pt.voice : kind === "vocal" && pt.voice || [(CR.kinds[CR.pid] || {})[pt.ch], crGuess(pt.ch)].includes(kind)).map(pt => pt.ch), chans = (kind) => { const c = are(kind); return c.length || kind !== "bass" ? c : [...are("sub"), ...are("808")]; };
  if (cmd.do !== "main") { MN.ask = null; MN.was = { text: cmd.text || heard, undo: undo.length }; if (!["none", "stop", "undo", "redo", "help", "nice", "facts", "ask"].includes(cmd.do)) mnClose(); }
  if (cmd.but) { // everything except...
    const not = cmd.but.flatMap(chans), some = (m ? m.parts : []).map(pt => pt.ch).filter(c => !not.includes(c)); if (!some.length) return crSay("There's nothing else in the loop", small);
    return crChange(cmd.do, some, small, "", { value: cmd.value || 0, what: cmd.what || "", sound: cmd.sound || "", hints: cmd.hints });
  }
  switch (cmd.do) {
    case "screen": return pmGo(cmd.what, small);
    case "pitch": return crPitch(cmd, small, heard, m, chans);
    case "hear": return crHear(cmd, small);
    case "tuneup": return knTune(cmd.tip);
    case "look": return bkLook(cmd.plan || {}, small);
    case "app": return pmApp(cmd, small);
    case "teach": return pmTeach(cmd.plan || {}, small);
    case "sounds": return pmSounds(cmd, small);
    case "craft": return yoCraft(cmd, small);
    case "mine": return yoMine(cmd, small);
    case "read": return rdAsk({ plan: cmd.plan || {} }, small, false);
    case "maybe": return yoAsk(cmd.text || heard, (cmd.plan || {}).could || []);
    case "view": goView(cmd.what); return toast(`${VIEW_NAME[cmd.what]}. Create is still in the tabs`);
    case "main": return mnDo(cmd, small);
    case "sections": { const r = await jamDo({ do: "arrange", plan: cmd.plan }); if (!r) return; const now = jamList().map(j => j.name + (j.times > 1 ? ` × ${j.times}` : "")).join(", "); return crSay(`Create playlist · ${now || "empty"}`, small, crBack()); }
    case "add": {
      if (cmd.hum) return crHumStart(cmd, null, small);
      if (cmd.part === "drums" || CR_DRUMS.has(cmd.part)) return crDrums(cmd, small);
      return crWrite(cmd, /\b(make|turn) (it|this|that|the|my)\b/i.test(cmd.text || "") ? chans(cmd.part).at(-1) ?? null : null, small);
    }
    case "again": {
      const kind = cmd.part || CR.last?.part, ch = kind ? chans(kind).at(-1) : CR.last?.ch;
      if (!kind) return crSay("Say what to hum again: “redo the bass”", small);
      return crHumStart({ part: kind, label: cmd.label || (P.rack[ch] || {}).name || kind, hints: [] }, ch ?? null, small);
    }
    case "remove": case "louder": case "quieter": {
      const some = (cmd.parts || [cmd.part]).flatMap(chans), rest = cmd.do === "remove" && (cmd.hints || []).includes("others");
      if (rest && !some.length) return crSay(`No ${(cmd.label || cmd.part).toLowerCase()} in the loop`, small);
      const which = rest ? m.parts.map(pt => pt.ch).filter(c => !some.includes(c)) : cmd.part ? [...new Set([...(cmd.parts ? some : []), ...(cmd.part === "drums" || !cmd.parts ? chans(cmd.part) : [])])] : cmd.do === "remove" ? (CR.last ? CR.last.chs || [CR.last.ch] : []) : [];
      if (cmd.do === "louder" && cmd.part && !which.length && /\b(more|enough)\b/.test(cmd.text || "")) return crDoNow({ ...cmd, do: "add", value: 0 }, heard); // "more bass", and there is none
      if (cmd.part && !which.length) return crSay(`No ${(cmd.label || cmd.part).toLowerCase()} in the loop`, small);
      if (rest && !which.length) return crSay("There's nothing else in the loop", small);
      if (cmd.do === "remove" && !which.length) return crSay("Say which part: “remove the hats”", small);
      return crChange(cmd.do, which, small, "", { value: cmd.value || 0 });
    }
    case "whole": return crWhole(cmd, small);
    case "voice": return sgStart({ silent: (cmd.hints || []).includes("silent"), bars: Math.round(cmd.value || 0) }, small);
    case "playin": return piStart(cmd, small);
    case "become": {
      const all = m ? m.parts : [], last = CR.last && all.some(pt => pt.ch === CR.last.ch && !pt.drum) ? CR.last.ch : all.filter(pt => !pt.drum && !pt.voice).map(pt => pt.ch).at(-1), ch = cmd.part ? chans(cmd.part).at(-1) : last;
      if (ch === undefined) return crDoNow({ do: "add", part: cmd.what, label: cmd.to, hints: cmd.hints, sound: cmd.sound, text: cmd.text }, heard); // nothing to take over from: a new one
      let r; try { await save(); r = await api("POST", "/create/change", { pattern: CR.pid, do: "become", channels: [ch], what: cmd.what, hints: cmd.hints || [], sound: cmd.sound || "" }, { quiet: true }); } catch (e) { return crFail(e, small); }
      const now = r.channels[0], was = (P.rack[ch] || {}).name || ""; crKind(now, cmd.what); CR.born[now] = performance.now(); CR.last = { part: cmd.what, ch: now }; await crPulled(); crLoop(true);
      return crSay(`${was} → ${(P.rack[now] || {}).name}: ${r.sounds[now] || ""}`, small, crBack(["Another sound", () => crChange("sound", [now])]));
    }
    case "next": { // what a loop usually has and this one doesn't
      if (!m || !m.parts.length) return crWhole({ what: "", text: "" }, small);
      const want = [["drums", "Drums", "drums"], ["bass", "Bass", "a bassline"], ["chords", "Chords", "chords"], ["lead", "Melody", "a melody"], ["perc", "Percussion", "percussion"], ["pad", "Pad", "a pad"], ["arp", "Arp", "an arpeggio"], ["bell", "Bells", "bells"], ["strings", "Strings", "strings"]].find(([k]) => !chans(k).length);
      if (!want) return crSay("It has everything. Try “busier”, “another melody” or “now the drop”", small, crIdeas());
      return crDoNow({ do: "add", part: want[0], label: want[1], text: `add ${want[2]}`, ...(want[0] === "drums" ? { parts: ["kick", "snare", "hats"] } : {}) }, heard);
    }
    case "facts": { const n = (m ? m.parts : []).map(pt => (P.rack[pt.ch] || {}).name).filter(Boolean); return crSay([P.key || "No key yet", `${Math.round(+$("#bpm").value || P.tempo || 120)} BPM`, crPat() ? `${crPat().bars} bars` : ""].filter(Boolean).join("  ·  "), n.length ? n.join(", ") : "The loop is empty"); }
    case "nice": return crSay("Good. Say what's next", small, crPat() ? [["Send it", () => crDo({ do: "send" })], ["What's missing", () => crDo({ do: "next" })]] : []);
    case "ask": return crSay(cmd.what, small, /key/i.test(cmd.what) ? [["Up one", () => crDo({ do: "key", what: "+1" })], ["Down one", () => crDo({ do: "key", what: "-1" })], ["The relative key", () => crDo({ do: "key", what: "relative" })]] : []);
    case "export": openExport(); return crSay("Exporting: choose the files", small);
    case "vary": {
      if (cmd.part === "drums") return chans("drums").length ? crDrums({ label: "Another beat", part: "drums", parts: ["drums"], groove: "/*", not: CR.groove }, small) : crDoNow({ do: "add", part: "drums", label: "Drums", parts: ["kick", "snare", "hats"], text: cmd.text }, heard);
      const last = cmd.part ? null : CR.last; if (last && last.part === "drums") return crDrums({ label: "Another beat", part: "drums", parts: ["drums"], groove: "/*", not: CR.groove }, small);
      const tunes = (m ? m.parts : []).filter(pt => !pt.drum && !pt.voice).map(pt => pt.ch), ch = cmd.part ? chans(cmd.part).at(-1) ?? tunes.at(-1) : last && tunes.includes(last.ch) ? last.ch : tunes.at(-1);
      if (ch === undefined) return cmd.part ? crWrite({ ...cmd, do: "add" }, null, small) : crSay("Add a tune first, then ask for another", small, crIdeas());
      return crWrite({ part: crKindOf(ch) || "lead", label: P.rack[ch].name, text: (CR.words || {})[ch] || "" }, ch, small);
    }
    case "key": { let r; try { await save(); r = await api("POST", "/create/key", { to: cmd.what }, { quiet: true }); } catch (e) { return crFail(e, small); } await crPulled(); return crSay(`Now in ${r.key}`, small, crBack()); }
    case "mix": { try { await save(); await api("POST", "/create/mix", {}, { quiet: true }); } catch (e) { return crFail(e, small); } return crSay("Listening to every part, then mixing", small); }
    case "save": await saveSong(); return crSay("Saving", small);
    case "redo": if (!redo.length) return crSay("There's nothing to redo", small); return crTravel(redo, undo, "Back again", small);
    case "mute": case "unmute": case "solo": case "pan": case "level": case "fx": case "dry": case "bars": case "swing": case "human": case "tight": case "quick": case "slow": case "reverse": case "harmony": case "layer": case "roll": case "fill": case "transpose": case "short": case "long": case "broken": case "strum": case "sevenths": case "lock": case "tune": case "thin": {
      const all = (m ? m.parts : []), tunes = all.filter(pt => !pt.drum).map(pt => pt.ch), last = CR.last && all.some(pt => pt.ch === CR.last.ch) ? (CR.last.chs || [CR.last.ch]).filter(c => all.some(pt => pt.ch === c)) : [], whole = cmd.all || /\b(it|this|everything|all)\b/i.test(cmd.text || "") && cmd.do === "fx";
      if (!all.length) return crSay("Add something first", small, crIdeas());
      const some = (cmd.parts || [cmd.part]).filter(Boolean).flatMap(chans);
      if (cmd.do === "unmute" && cmd.part && !some.length) return crDoNow({ ...cmd, do: "add", parts: cmd.part === "drums" ? ["kick", "snare", "hats"] : cmd.parts }, heard); // it was taken out: a new one
      let which = cmd.part ? some : ["unmute", "bars", "fill"].includes(cmd.do) ? [] : whole || ["dry", "swing", "human", "tight", "quick", "slow", "reverse", "tune"].includes(cmd.do) ? all.map(pt => pt.ch) : last.length ? last : tunes.length ? tunes.slice(-1) : all.map(pt => pt.ch);
      if (["harmony", "layer"].includes(cmd.do)) which = which.filter(c => tunes.includes(c)).concat(cmd.part ? [] : tunes).slice(0, 1);
      if (cmd.part && !which.length && ["broken", "strum", "sevenths"].includes(cmd.do) && tunes.length) which = tunes.slice(-1);
      if (cmd.part && !which.length) return crSay(`No ${(cmd.label || cmd.part).toLowerCase()} in the loop`, small);
      return crChange(cmd.do, which, small, "", { value: cmd.value || 0, what: cmd.what || "", sound: cmd.sound || "", hints: cmd.hints });
    }
    case "busier": case "simpler": case "octave": case "sound": {
      const all = m ? m.parts : [], tunes = all.filter(pt => !CR_DRUMS.has(crKindOf(pt.ch))).map(pt => pt.ch); let which = cmd.part ? [...new Set((cmd.parts && cmd.part !== "drums" ? cmd.parts : [cmd.part]).flatMap(chans))] : CR.last && all.some(pt => pt.ch === CR.last.ch) ? (CR.last.chs || [CR.last.ch]).filter(c => all.some(pt => pt.ch === c)) : all.map(pt => pt.ch);
      if (!cmd.part && (cmd.do === "octave" || cmd.do === "sound")) which = which.filter(c => tunes.includes(c)).concat(tunes).slice(0, 1);
      if (!which.length && cmd.do === "sound" && cmd.sound) return crWrite({ part: cmd.part || (cmd.hints || [])[0] || "lead", label: crSoundName(cmd.sound) || "sound", sound: cmd.sound, text: "" }, null, small);
      if (!which.length && cmd.part && ["busier", "sound"].includes(cmd.do)) return crDoNow({ ...cmd, do: "add", value: 0, parts: cmd.part === "drums" ? ["kick", "snare", "hats"] : [cmd.part] }, heard);
      if (!which.length) return crSay(cmd.part ? `No ${(cmd.label || cmd.part).toLowerCase()} in the loop` : "Add something first", small); return crChange(cmd.do, which, small, "", { hints: cmd.hints, value: cmd.value, sound: cmd.sound || "", what: cmd.what || "" });
    }
    case "section": {
      const first = !jamList().length || !crPat(); if (first && !crPat()) return crSay("Add something first", small, crIdeas()); await save(); const r = await jamDo({ do: "new", from: CR.pid, kind: cmd.part || "", empty: (cmd.hints || []).includes("empty") }); if (!r) return;
      await jamGo(r.pattern, true); return crSay(r.section.name.length > 1 ? r.section.name : `Section ${r.section.name}`, small || "Say what to add or take out. “Play it all” plays the sections in a row");
    }
    case "goto": { const r = await jamDo({ do: "find", kind: cmd.part || "", number: cmd.value || 0 }); if (r) { await jamGo(r.pattern, true); crSay(r.section.name.length > 1 ? r.section.name : `Section ${r.section.name}`, small); } return; }
    case "playall": await jamAll(true); return CR.staged ? crSay("All of it", small) : undefined;
    case "send": case "done": return (cmd.hints || []).includes("only") ? crSendOne(small, cmd.plan) : crDone(small, cmd.plan);
    case "tempo": case "faster": case "slower": {
      const now = +$("#bpm").value || P.tempo || 120, to = Math.max(40, Math.min(300, cmd.what ? now * +cmd.what.slice(1) : cmd.do === "tempo" ? cmd.value : now + (cmd.do === "faster" ? 1 : -1) * (cmd.value || 8)));
      await sendTempo(to); crFacts(); return crSay(`${Math.round(to)} BPM`, small);
    }
    case "undo": return crTravel(undo, redo, "Undone", small, redo.length || undo.length ? [["Redo", () => crDo({ do: "redo" })]] : []);
    case "clear": if (!crPat()) return crSay("The loop is empty", small); return crChange("remove", [], small, "Cleared. Say what to make");
    case "play": if (!crPat()) return crSay("Add something first", small, crIdeas()); crLoop(true); return crSay("Playing", small);
    case "stop": mnPlaying() ? (stop(), crFacts()) : jamStaged() ? jamAll(false) : crLoop(false); return crSay("Stopped", small);
    case "help": stWishes(true); return crSay("Here's what you can say", small || "Press one, or say it your own way");
    default: return crSay("Didn't get that", small || "", crIdeas());
  }
}
/** Undo and redo; the main playlist's map shows its clips going back. */
async function crTravel(from, to, said, small, acts = []) {
  const was = mnShot(); timeTravel(from, to); await save(); crParts(); crFacts(); if ($("#cr-main")) mnOpen(was, []); return crSay(said, small, acts);
}
async function crDrums(cmd, small) {
  crSay(`Adding ${cmd.label.toLowerCase()}`, small); let r;
  try { r = await api("POST", "/create/drums", { pattern: crPat() ? CR.pid : null, parts: cmd.parts || [cmd.part], hits: cmd.what || "", groove: cmd.groove || "", not: cmd.not || "" }, { quiet: true }); } catch (e) { return crFail(e, small); }
  crKeep(r.pattern); for (const a of r.added) { crKind(a.channel, a.part); CR.born[a.channel] = performance.now(); } CR.last = { part: r.added.length > 1 ? "drums" : r.added[0].part, ch: r.added.at(-1).channel, chs: r.added.map(a => a.channel) };
  if (r.tempo) await sendTempo(r.tempo); await crPulled(); crLoop(true); crSay(r.groove ? `${r.groove}, ${Math.round(+$("#bpm").value || r.tempo || 120)} BPM` : r.added.map(a => a.name).join(", "), small, crBack(["Another", () => crDo({ do: r.groove || r.added.length > 1 ? "vary" : "sound", part: r.groove || r.added.length > 1 ? "" : r.added[0].part })])); if (r.groove) CR.groove = r.groove;
}
async function crChange(how, channels, small = "", said = "", more = {}) {
  if (!crPat()) return crSay("The loop is empty", small);
  let r; try { r = await api("POST", "/create/change", { pattern: CR.pid, do: how, channels, kinds: Object.fromEntries(channels.map(c => [c, crKindOf(c)])), ...more }, { quiet: true }); } catch (e) { return crFail(e, small); }
  if (how === "remove" && CR.last && (!channels.length || channels.includes(CR.last.ch))) CR.last = null;
  await crPulled(); const every = (crModel()?.parts || []).length, names = (channels.length > 1 && channels.length === every ? "Everything" : channels.length > 2 && channels.every(c => CR_DRUMS.has(crKindOf(c))) ? "Drums" : channels.map(c => (P.rack[c] || {}).name).filter(Boolean).join(", ")) || "Everything";
  if (r.bars && how === "layer") CR.born[Math.max(...Object.keys(P.rack).map(Number))] = performance.now();
  crSay(said || { ...crTold(how, names, more), remove: `${names}: gone`, louder: `${names}: ${more.value === 2 ? "a lot " : ""}louder`, quieter: `${names}: ${more.value === 2 ? "a lot " : ""}quieter`, busier: `${names}: busier`, simpler: `${names}: simpler`, sound: `${names}: ${(r.sounds || {})[channels[0]] || "another sound"}`, octave: `${names}: an octave ${more.value < 0 ? "down" : "up"}` }[how], small, crBack(...(how === "sound" ? [["Another", () => crChange("sound", channels)]] : how === "solo" || how === "mute" ? [["Bring everything back", () => crChange("unmute", [])]] : how === "fx" && more.value > 0 ? [["More", () => crChange("fx", channels, "", "", { ...more, value: 1 })], ["Less", () => crChange("fx", channels, "", "", { ...more, value: -1 })]] : [])));
}
const crBack = (...more) => [...more, ["Undo", () => crDo({ do: "undo" })]];
const CR_FX = { delay: "echo", crush: "bit crush", phone: "telephone", vinyl: "vinyl crackle", tape: "tape", pump: "pump", gate: "gate", filter: "muffled", thin: "thin", bright: "bright", dark: "dark", warm: "warm", low: "low end", soft: "soft" };
const CR_TONE = new Set(["filter", "thin", "bright", "dark", "warm", "low", "soft"]);
function crTold(how, names, m) {
  const fx = CR_FX[m.what] || m.what, v = m.value;
  return { mute: `${names}: muted`, unmute: names === "Everything" ? "Everything plays" : `${names}: back`, solo: `Only ${names.toLowerCase()}`, pan: `${names}: ${v < 0 ? "to the left" : v > 0 ? "to the right" : "in the middle"}`, level: `${names}: ${Math.round(v)}%`, dry: `${names}: no effects`,
    fx: v <= -9 ? `${names}: ${fx} off` : CR_TONE.has(m.what) ? `${names}: ${v < 0 ? "less " : v > 1 ? "very " : v < 1 ? "a little " : ""}${fx}` : `${names}: ${v < 0 ? "less" : v > 1 ? "lots of" : v < 1 ? "a little" : "with"} ${fx}`,
    bars: `${crPat()?.bars} bars`, swing: v > 0 ? `${names}: swinging` : `${names}: straight`, human: `${names}: played by hand`, tight: `${names}: on the grid`, quick: `${names}: double time`, slow: `${names}: half time`, reverse: `${names}: backwards`, harmony: `${names}: in harmony`, short: `${names}: short notes`, long: `${names}: held notes`, broken: `${names}: broken into an arpeggio`, strum: `${names}: strummed`, sevenths: `${names}: with sevenths`, tune: `${names}: in ${P.key || "key"}`, thin: `${names}: every ${v === 2 ? "second" : v === 3 ? "third" : `${v}th`} one gone`, lock: `${names}: follows the kick`, layer: `${names}: layered`, roll: `${names}: a roll at the end`, fill: "A fill at the end", transpose: `${names}: ${v > 0 ? "up" : "down"} ${Math.abs(v)}` };
}
/** A tune, written by the daemon to fit the loop: at once, on one of FruityLang's own sounds. */
async function crWrite(cmd, ch, small) {
  const label = (cmd.label || cmd.part || "part").toLowerCase(); crSay(ch === null ? `Writing ${label}` : `Another ${label}`, small); let r;
  try { await save(); r = await api("POST", "/create/write", { pattern: crPat() ? CR.pid : null, part: cmd.part, said: cmd.text || "", hints: cmd.hints || [], sound: cmd.sound || "", channel: ch }, { quiet: true }); } catch (e) { return crFail(e, small); }
  crKeep(r.pattern); crKind(r.channel, r.part); (CR.words ||= {})[r.channel] = cmd.text || ""; CR.born[r.channel] = performance.now(); CR.last = { part: r.part, ch: r.channel };
  await crPulled(); crLoop(true); const chords = ["chords", "pad", "keys", "stab", "guitar", "strings", "organ"].includes(r.part) ? r.chords.slice(0, 8).join(" ") : "";
  crSay(`${r.label}: ${crSoundName(r.sound)}`, [small, r.key, chords].filter(Boolean).join("  ·  "), crBack(["Another", () => crWrite(cmd, r.channel, "")], ["Another sound", () => crChange("sound", [r.channel])], ["Hum it instead", () => crHumStart({ part: r.part, label: r.label, hints: cmd.hints || [] }, r.channel)]));
}
/** Drums, chords, a bass and melodies at once; a new section when the loop has something. */
async function crWhole(cmd, small) {
  crSay("Making a whole beat", small); let r; try { await save(); r = await api("POST", "/create/whole", { pattern: crPat() ? CR.pid : null, genre: cmd.what || "", said: cmd.text || "" }, { quiet: true }); } catch (e) { return crFail(e, small); }
  crKeep(r.pattern); r.added.forEach((a, i) => { crKind(a.channel, a.part); CR.born[a.channel] = performance.now() + i * 110; }); CR.last = null; CR.model = null; if (r.tempo) await sendTempo(r.tempo); await crPulled(); await crLoop(true, true);
  crSay(`${r.label}: ${r.groove}`, [small, r.key, `${Math.round(+$("#bpm").value || 120)} BPM`, r.chords.slice(0, 8).join(" ")].filter(Boolean).join("  ·  "), crBack(["Another one", async () => { await crDo({ do: "undo" }); crDo({ ...cmd, what: cmd.what || r.genre }); }], ["Send this loop", () => crDo({ do: "send", hints: ["only"] })]));
}
/** Your recorded voice through Pitch, on its mixer track (studio/pitching.py). Words a written vocal
 *  part understands too go to that one when nobody has sung yet. */
async function crPitch(cmd, small, heard, m, chans) {
  const plan = cmd.plan || {}, loop = !PM.on && crPat(), other = cmd.part && cmd.part !== "vocal"; let channels = [], r;
  if (other) {
    channels = loop ? chans(cmd.part) : []; if (!channels.length) channels = Object.keys(P.rack).map(Number).filter(c => crGuess(c) === cmd.part);
    if (!channels.length) return crSay(`No ${(cmd.label || cmd.part).toLowerCase()} here`, small);
  }
  const written = !!loop && (m ? m.parts : []).some(pt => !pt.voice && chans("vocal").includes(pt.ch));
  try { await save(); r = await api("POST", "/create/change", { do: "pitch", plan, channels, written, ...(loop ? { pattern: CR.pid } : {}) }, { quiet: true }); } catch (e) { return crFail(e, small); }
  if (r.none) return r.instead && plan.instead ? crDoNow(plan.instead, heard) : crSay(r.said, small, [["Record my voice", () => sgStart()]]);
  await crPulled(); if (loop) crLoop(true); return crSay(r.said, [small, r.small].filter(Boolean).join("  ·  "), crBack(...r.do.map(b => [b.label, () => crTyped(b.say, true)])));
}
/** Hear yourself through the mixer: on the track that was said, or the newest take's (hearme.js). */
async function crHear(cmd, small) {
  if (typeof hmStart !== "function") return crSay("Hearing yourself through the mixer isn't here", small);
  if (cmd.value < 0) { const was = hmLive(); await hmStop(true); return crSay(was ? "Your microphone is off" : "You don't hear yourself now", small || (was ? "" : "To stop me listening, press the microphone")); }
  const said = (cmd.plan || {}).track, take = Object.keys(P.rack).map(Number).filter(c => sgIs(c) || /^(Voice|Recording) \d/.test((P.rack[c] || {}).name || "")).at(-1), track = said ?? ((P.rack[take] || {}).insert || (hmLive() ? HM.track : 0) || 0);
  await hmStart(track); const off = [["Stop hearing me", () => crDo({ do: "hear", value: -1 })]];
  if (hmLive()) return crSay(`You hear yourself on ${hmTrack()}`, small || "Every effect you add there is heard at once", off);
  return localStorage.hmKnow ? crSay(hmSays() || "The microphone didn't start", small, [["Try again", () => crHear(cmd, "")]], true) : crSay("Put headphones on first", small || "Through speakers the microphone hears itself and howls");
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

/** Something recorded first: an empty loop goes round, with a click to keep time to. */
async function crNeedLoop(bars = 2) {
  if (crPat()) return; const id = uid("p"), name = (() => { let n = 1; while (P.patterns.some(p => p.name === `Create ${n}`)) n++; return `Create ${n}`; })();
  edit(() => P.patterns.push({ id, name, color: "#ff8a3d", bars, rows: {}, notes: {}, roll: {} })); crKeep(id); await save();
}

// ── humming a part ───────────────────────────────────────────────────────
async function crHumStart(cmd, channel = null, small = "") {
  spkHush();
  if (RC.phase !== "idle" || LS.on || HUM.on) { crHumEnd(); return crSay("Finish the recording first", small); }
  await crNeedLoop(); if (jamStaged()) await crLoop(true, true);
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
  if (CR.phase !== "humming") return; const r = CR.ring, rate = RC.reel.rate, now = frame / rate - inLag(); r.copyWithin(0, data.length); r.set(data, r.length - data.length);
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
    const rate = RC.reel.rate, open = RC.tape[0][0] / rate, from = Math.max(open, CR.first + inLag() - .7), end = Math.min(CR.last2 + inLag() + .35, RC.tape.at(-1)[0] / rate + 1024 / rate), wav = cutTape(from, end - from); RC.tape = null;
    if (CR.anchor === null) throw new Error("The loop didn't start. Press play, then hum again");
    const zero = ctxNow(CR.anchor) + inLag() - from, q = { part: h.part, tempo: 240 / barLen(), zero: zero.toFixed(4), pattern: CR.pid, hints: h.hints.join(",") }; if (h.channel !== null && h.channel !== undefined) q.channel = h.channel;
    await save(); made = await api("POST", "/create/hum?" + new URLSearchParams(q), wav, { quiet: true });
  } catch (e) { bad = e.message; }
  crHumEnd(); if (!made) return crSay(bad, h.label, [["Hum again", () => crHumStart(h, h.channel)], ["Dismiss", () => crSay("")]], true);
  crKind(made.channel, made.part); CR.pre = null; CR.born[made.channel] = performance.now(); CR.last = { part: made.part, ch: made.channel };
  await crPulled(); crLoop(true); const n = made.notes.length;
  crSay(`${made.label}: ${n} ${n === 1 ? "note" : "notes"}`, [made.key, made.sound ? crSoundName(made.sound) : ""].filter(Boolean).join("  ·  "), [["Another sound", () => crChange("sound", [made.channel])], ["Choose a sound", (e) => openPicker(e.currentTarget, CH.find(c => c.index === made.channel) || { index: made.channel, name: made.label })], ["Hear it alone", () => crDo({ do: "solo", part: made.part })], ["Hum again", () => crHumStart(h, made.channel)], ["Remove", () => crChange("remove", [made.channel])]]); spkDid({ do: "hum" });
}
function crHumCancel() { crHumEnd(); crSay("", ""); }
function crHumEnd() {
  clearInterval(CR.beats); CR.beats = 0; RC.tape = null; CR.phase = "idle"; CR.trace = []; crMark();
  if (CR.ears.on) api("POST", "/create/ears", { hum: false }, { quiet: true }).catch(quietly);
}
const crSoundName = (path) => String(path).split(/[\\/]/).pop().replace(/\.(fst|wav|ogg|mp3|flac)$/i, "");
const CR_INK = { log: "#ffb35c", stab: "#ffd84d", arp: "#8cb8ff", organ: "#ffb35c", mallet: "#ffd9a0", harp: "#fbf5ea", brass: "#ffd84d", sax: "#ffb35c", flute: "#a6f04f", riser: "#8cb8ff", impact: "#ff6370", downer: "#a98bff", siren: "#ff6370", sub: "#a98bff", "808": "#ff6370", bass: "#4fd8ff", lead: "#ff8a3d", pad: "#4ff0b8", chords: "#ffd84d", pluck: "#ffd9a0", keys: "#fbf5ea", bell: "#8cb8ff", strings: "#ff7ad9", guitar: "#ffb35c", vocal: "#ffd9a0" };
const crColor = (kind) => CR_INK[kind] || "#ff8a3d";

// ── done: the loop goes to the playlist ──────────────────────────────────
const crPlace = ({ to, which, parts } = {}) => ({ ...(to ? { at: to } : {}), ...(which ? { which } : {}), ...(parts ? { parts } : {}) });
async function crDone(small = "", plan) {
  const p = crPat() || pat((jamList()[0] || {}).pattern); if (!p) return crSay("Add something first", small, crIdeas());
  if (CR.phase === "humming" || CR.phase === "waiting") crHumCancel(); CR.phase = "placing"; crMark(); crSay("Off to the main playlist", small);
  let r; try { await save(); r = await api("POST", "/create/send", crPlace(plan), { quiet: true }); } catch (e) { CR.phase = "idle"; crMark(); return crFail(e, small); }
  if (jamStaged() || crLooping()) stop(); CR.staged = CR.playingMine = false; CR.launch = performance.now(); await new Promise(res => setTimeout(res, still.matches ? 0 : 520));
  const cv = $("#cr-tunnel").getBoundingClientRect(), from = { from: new DOMRect(cv.left + cv.width / 2 - 130, cv.top + cv.height / 2 - 26, 260, 52), label: p.name, color: "#ff8a3d" };
  CR.phase = "idle"; crForget(); CR.last = null; sel = r.patterns[0]; selClip = r.clips[0]; goView("playlist"); await pullSong().catch(quietly);
  const clip = $(`#lanes .clip[data-id="${r.clips[0]}"]`); if (clip) await flyInto(from, clip); landClips(r.clips);
  toast(`${r.name} is on the main playlist: ${r.bars} bars, ${r.lanes.length} ${r.lanes.length === 1 ? "track" : "tracks"}`); CR.launch = 0;
}

/** Only the loop that sounds: a copy goes, and you stay in it. */
async function crSendOne(small = "", plan) {
  const p = crPat(); if (!p) return crSay("Add something first", small, crIdeas()); let r; const before = mnShot();
  try { await save(); r = await api("POST", "/create/send", { pattern: CR.pid, ...crPlace(plan) }, { quiet: true }); } catch (e) { return crFail(e, small); }
  const deck = $("#cr-one"), fly = deck.offsetWidth ? deck : $("#cr-line"), to = $('#views [data-view="playlist"]'); if (to && !still.matches) crFly(fly, to, p.name);
  await crPulled(); const at = r.clips.map(id => P.clips.find(c => c.id === id)).find(Boolean);
  MN.last = r.clips; mnOpen(before, r.clips);
  crSay(`${plan && (plan.parts || plan.which) ? "That" : p.name} is on the main playlist`, `From bar ${(at ? at.start : 0) + 1}, on ${r.lanes.length} ${r.lanes.length === 1 ? "track" : "tracks"}. It stays here too`, [["Show it", () => { selClip = r.clips[0]; goView("playlist"); landClips(r.clips); }], ...crBack()]);
}
/** A pill of light from one thing to another. */
function crFly(from, to, label) {
  const a = from.getBoundingClientRect(), b = to.getBoundingClientRect(), n = el("div", "cr-fly", label); document.body.append(n); const w = n.offsetWidth / 2, h = n.offsetHeight / 2;
  const at = (r, y = 0) => `translate(${r.left + r.width / 2 - w}px, ${r.top + r.height / 2 - h + y}px)`; n.animate([{ transform: at(a) + " scale(.9)", opacity: 0 }, { opacity: 1, offset: .15 }, { transform: at(b) + " scale(.35)", opacity: .2 }], { duration: 720, easing: "cubic-bezier(.5, 0, .2, 1)" }).finished.then(() => { n.remove(); spring(to, [{ transform: "scale(1.25)" }, { transform: "none" }]); }).catch(() => n.remove());
}

// ── the tunnel ───────────────────────────────────────────────────────────
/** The pattern as the tunnel draws it: each channel a part, with its notes and where on the wall. */
function crModel() {
  const p = crPat(); if (!p) return (CR.model = null);
  if (CR.model && CR.model.src === p && CR.model.rack === P.rack && CR.model.voices === VT.list) return CR.model;
  const keys = [...new Set([...Object.keys(p.rows || {}), ...Object.keys(p.roll || {})])].map(Number).sort((a, b) => a - b), steps = p.bars * STEPS;
  const parts = keys.map((ch) => {
    const ev = [], row = (p.rows || {})[ch] || [], pitch = (p.notes || {})[ch] || [];
    row.forEach((v, i) => { if (v > 0 && i < steps) ev.push({ s: i, len: 1, n: pitch[i] || ROOT, v }); });
    for (const [s, len, n, v] of (p.roll || {})[ch] || []) if (s < steps) ev.push({ s, len, n, v });
    const wave = sgIs(ch); if (wave) { const at = ev.map(e => e.s), size = wave.bars * STEPS, n = wave.shape.length; ev.length = 0; for (const s0 of at) for (let i = 0; i < n; i += 2) { const s = s0 + i / n * size, v = Math.max(wave.shape[i], wave.shape[i + 1] || 0); if (v > .07 && s < steps) ev.push({ s, len: .5, n: ROOT, v: 18 + v * 95 }); } if (!ev.length) ev.push({ s: 0, len: .5, n: ROOT, v: 1 }); }
    ev.sort((a, b) => a.s - b.s); const ns = ev.map(e => e.n), lo = Math.min(...ns), hi = Math.max(...ns), ins = P.rack[ch] || {};
    const kind = crKindOf(ch), drum = !!wave || CR_DRUMS.has(kind) || (!(p.roll || {})[ch] && row.length > 0);
    return { ch, ev, drum, voice: !!wave, kick: kind === "kick" || /kick/i.test(ins.name || ""), name: ins.name || `Channel ${ch + 1}`, color: ins.color || CR_INK[kind] || COLORS[ch % COLORS.length], mid: (lo + hi) / 2, span: Math.max(6, (hi - lo) / 2 + 2) };
  });
  const n = parts.length; parts.forEach((pt, i) => { pt.angle = -Math.PI / 2 + (i - (n - 1) / 2) * (2 * Math.PI / Math.max(n, 1)) * (n > 1 ? 1 : 0); pt.width = 2 * Math.PI / Math.max(n, 2) * .78; });
  return (CR.model = { src: p, rack: P.rack, voices: VT.list, parts, steps });
}
const crHex = (c, a) => { const n = parseInt((c || "#ff8a3d").slice(1), 16); return [(n >> 16) & 255, (n >> 8) & 255, n & 255, a]; };
/** How fine the picture is drawn: coarser while the computer can't keep up, finer when it can. */
function crSharp(dt) {
  if (dt > 0 && dt < .1 && !document.hidden) CR.pace = (CR.pace || .016) * .96 + dt * .04; CR.even = (CR.even || 0) + 1;
  if (CR.even > 60) { const was = CR.sharp || 1; if (CR.pace > .027) CR.sharp = Math.max(.5, was * .84); else if (CR.pace < .0185 && was < 1 && CR.even > 600) CR.sharp = Math.min(1, was * 1.12); if (CR.sharp !== was || CR.even > 600) CR.even = 0; }
  return CR.sharp || 1;
}
function crFrame(ms) {
  if (!CR.on) { CR.raf = 0; return; } CR.raf = requestAnimationFrame(crFrame); const cv = $("#cr-tunnel"); if (!cv || !cv.clientWidth) return;
  const dt = Math.min(.1, (ms - (CR.at || ms)) / 1000); CR.at = ms; const sharp = crSharp(dt), dpr = Math.min(1.5, devicePixelRatio || 1) * sharp, W = cv.clientWidth, H = cv.clientHeight;
  if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  const g = cv.getContext("2d"), p = crPat(), m = crModel(), bar = (240 / (+$("#bpm").value || P.tempo || 120)) * 1000, step = bar / STEPS, L = m ? m.steps : 32;
  // where the loop is, in steps since its first round
  CR.prevStep = CR.nowStep;
  if (jamStaged() && CR.anchor !== null) { const at = jamAt((ms - CR.anchor) / step); if (at) { CR.nowStep = at.into; if (at.j.pattern !== CR.pid) { crKeep(at.j.pattern); CR.model = null; crParts(); crFacts(); return; } } }
  else if ((crLooping() || CR.hush) && CR.anchor !== null) CR.nowStep = (ms - CR.anchor) / step; else if (!still.matches) CR.nowStep += dt * (CR.phase === "idle" ? .9 : 0);
  if (CR.nowStep < CR.prevStep - L / 2) CR.prevStep = CR.nowStep;
  for (const k in CR.flash) CR.flash[k] *= Math.exp(-dt * 7); for (const k in CR.lv) CR.lv[k] *= Math.exp(-dt * 3);
  if (m && (crLooping() || jamStaged())) for (const pt of m.parts) for (const e of pt.ev) { const k = Math.floor((CR.nowStep - e.s) / L) * L + e.s; if (k > CR.prevStep && k <= CR.nowStep) CR.flash[pt.ch] = Math.min(1.4, (CR.flash[pt.ch] || 0) * .5 + e.v / 100); }
  bkTick(ms); jamRun(); sgFrame(ms); piFrame(ms); CR.eye = headEye(ms, CR_D, W / H, CR.mouse); const runs = crLooping() || jamStaged() ? 1 : 0; if (m !== CR.drawn || runs !== CR.ran) { CR.drawn = m; CR.ran = runs; crParts(); crFacts(); }
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.globalCompositeOperation = "source-over"; g.fillStyle = "#000"; g.fillRect(0, 0, W, H); g.globalCompositeOperation = "lighter"; g.lineCap = "round";
  const eye = CR.eye, launch = CR.launch ? Math.min(1, (ms - CR.launch) / 520) : 0, scene = { m, L, ms, launch, p };
  if (CRH.stereo === "off") crScene(g, 0, W, H, eye, scene, null);
  else if (CRH.stereo === "anaglyph") { crScene(g, 0, W, H, { ...eye, x: eye.x - CR_IPD / 2 }, scene, "L"); crScene(g, 0, W, H, { ...eye, x: eye.x + CR_IPD / 2 }, scene, "R"); }
  else { for (const [side, x0] of [[-1, 0], [1, W / 2]]) { g.save(); g.beginPath(); g.rect(x0, 0, W / 2, H); g.clip(); crScene(g, x0, W / 2, H, { ...eye, x: eye.x + side * CR_IPD / 2 }, scene, null); g.restore(); } }
  if (["humming", "singing", "waiting"].includes(CR.phase)) { const r = $("#cr-mic i"); if (r) r.style.transform = `scale(${(1 + CR.level * 1.4).toFixed(3)})`; }
}
/** One eye's picture. `tint`: null for colour, "L"/"R" for the red and cyan of 3D glasses. */
function crScene(g, x0, W, H, eye, s, tint) {
  const S = H / 2, cx = x0 + W / 2, cy = H / 2, a = W / H, { m, L, ms, launch } = s, now = CR.nowStep, rush = launch * launch * 26;
  const ink = (c, al) => { const [r, gg, b] = crHex(c); if (!tint) return `rgba(${r},${gg},${b},${al})`; const l = Math.round(.3 * r + .59 * gg + .11 * b); return tint === "L" ? `rgba(${l},0,0,${al})` : `rgba(0,${l},${l},${al})`; };
  const zOf = (sa) => CR_NOW - (sa - now) * CR_DZ + rush, P3 = (x, y, z) => { const t = eye.z / (eye.z - z); return [cx + (eye.x + (x - eye.x) * t) * S, cy - (eye.y + (y - eye.y) * t) * S, t]; };
  const wall = (th, r, z) => { const q = r * bkWall(th, z), t = th + bkTurn(z); return P3(Math.cos(t) * q * Math.min(a, 1.6), Math.sin(t) * q, z); };
  const fade = (z) => { const far = Math.min(1, Math.max(0, 1 + (z + 4) / (CR_AHEAD * CR_DZ - 4))); const near = z > 0 ? Math.max(0, 1 - z / (eye.z * .6)) : 1; return far * near * (1 - launch * .85); };
  const ring = (z, from, to, color, al, lw, r = CR_R) => { if (z > eye.z * .5) return; const n = Math.max(6, Math.ceil(Math.abs(to - from) / (Math.PI * 2) * 72)); g.beginPath(); let t0 = 1; for (let i = 0; i <= n; i++) { const th = from + (to - from) * i / n, [px, py, t] = wall(th, r, z); t0 = t; i ? g.lineTo(px, py) : g.moveTo(px, py); } g.strokeStyle = ink(color, al); g.lineWidth = Math.max(.6, lw * t0); g.stroke(); };
  { const [px, py] = P3(0, 0, -CR_AHEAD * CR_DZ); bkPaint(g, { x0, W, H, cx: px, cy: py, S, a, P3, ink }); } const dim = bkRings();
  // the structure: a ring each beat, brighter each bar, the loop's own start brightest
  const first = Math.floor(now - 2), last = now + CR_AHEAD;
  for (let st = Math.ceil(first / 4) * 4; st < last; st += 4) { const z = zOf(st), f = fade(z); if (f <= .01) continue; const loopStart = ((st % L) + L) % L === 0, barLine = st % 16 === 0; ring(z, 0, Math.PI * 2, loopStart ? bkColor(0, "#ff8a3d") : bkColor(1, "#fbf5ea"), f * dim * (loopStart ? .55 : barLine ? .16 : .06), loopStart ? 2.2 : barLine ? 1.3 : .8); }
  // breathing light at the far end
  const [vx, vy] = P3(0, 0, -CR_AHEAD * CR_DZ), glow = g.createRadialGradient(vx, vy, 0, vx, vy, S * .5); let br = .08 + (crLooping() ? .05 * Math.exp(-((now % 4 + 4) % 4) * 1.5) : .02 * Math.sin(ms / 900));
  br *= BK.is.glow * dim; glow.addColorStop(0, ink(bkColor(0, "#ff8a3d"), br)); glow.addColorStop(1, ink(bkColor(0, "#ff8a3d"), 0)); g.fillStyle = glow; g.fillRect(x0, 0, W, H);
  if (!m || !m.parts.length) { crEmpty(g, cx, cy, S, ms, ink, P3); return; }
  m.parts.forEach((pt, at) => { pt.ink = bkPart(pt, at); });
  for (const pt0 of m.parts) {
    const pt = { ...pt0, color: pt0.ink }, born = CR.born[pt.ch] ? Math.min(1, (ms - CR.born[pt.ch]) / 900) : 1, swell = 1 + (CR.lv[pt.ch] || 0) * .8 + (CR.flash[pt.ch] || 0) * .6, wide = pt.width, R = CR_R * (pt.drum ? .985 : .93);
    // the lane: a faint line along the wall where this part lives
    { const near = Math.min(zOf(now - 1), eye.z * .45), far = zOf(last), n = BK.is.shape === "spiral" ? 16 : 1; g.beginPath(); for (let i = 0; i <= n; i++) { const [px, py] = wall(pt.angle, R, near + (far - near) * i / n); i ? g.lineTo(px, py) : g.moveTo(px, py); } g.strokeStyle = ink(pt.color, .07 * born); g.lineWidth = 1; g.stroke(); }
    let prev = null;
    for (let k = Math.floor((first - L) / L); k * L < last; k++) for (const e of pt.ev) {
      const sa = k * L + e.s; if (sa + e.len < first || sa > last) continue; const z2 = zOf(sa + Math.max(.6, e.len) * (pt.drum ? 0 : 1)), z1 = pt.drum ? zOf(sa) : Math.min(zOf(sa), eye.z * .45), f = fade(z1) * born; if (f <= .01 || z2 > eye.z * .45) { prev = null; continue; }
      const sounding = (crLooping() || jamStaged()) && sa <= now && now < sa + Math.max(1, e.len), lift = sounding ? 1.8 : 1, al = Math.min(1, f * (.5 + e.v / 254) * lift);
      if (pt.drum) {
        const half = wide / 2 * (.55 + e.v / 280);
        if (pt.kick) ring(z1, 0, Math.PI * 2, pt.color, al * .22 * swell, 1.6);
        ring(z1, pt.angle - half, pt.angle + half, pt.color, al * .22, 9 * swell); ring(z1, pt.angle - half, pt.angle + half, pt.color, al, 2.4 * swell);
      } else {
        const th = pt.angle + Math.max(-1, Math.min(1, (e.n - pt.mid) / pt.span)) * wide / 2, [ax, ay, ta] = wall(th, R, z1), [bx, by] = wall(th, R, z2);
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
  for (const n of PI.live) { const th = Math.PI / 2 + Math.max(-1, Math.min(1, (n.n - 60) / 30)) * 1.2, X = Math.cos(th) * .9 * Math.min(a, 1.6), Y = Math.sin(th) * .9, sa = n.s + Math.floor((now - n.s) / L) * L, end = n.len === null ? now : sa + n.len; for (const k of [0, L]) { const z = zOf(sa + k); if (z > eye.z * .45) continue; const [ax, ay, ta] = P3(X, Y, z), [bx, by] = P3(X, Y, zOf(end + k)); g.beginPath(); g.moveTo(ax, ay); g.lineTo(bx, by); g.strokeStyle = ink(PI.t ? PI.t.color : "#ff8a3d", fade(z)); g.lineWidth = Math.max(1, 5 * ta); g.stroke(); } }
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
  if (e.key === " ") { e.preventDefault(); e.stopImmediatePropagation(); if (e.repeat) return; if (CR.phase === "humming") crHumDone(); else if (CR.phase === "singing") sgDone(); else if (CR.phase === "playing") piDone(); else if (CR.phase === "idle") PM.on ? pmPlay() : mnPlaying() ? stop() : jamStaged() ? jamAll(false) : crLoop(!crLooping()); }
  else if (e.key === "Escape" && (SG.on || CR.phase === "playing")) { e.preventDefault(); e.stopImmediatePropagation(); SG.on ? sgCancel() : piDone(true); }
  else if (e.key === "Escape" && (CR.phase === "humming" || CR.phase === "waiting")) { e.preventDefault(); e.stopImmediatePropagation(); crHumCancel(); }
}, true);
