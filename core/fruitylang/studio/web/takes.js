// The Create tab's hands and voice: playing an instrument into the loop on the computer's keyboard,
// and singing into it.
//
// "Let me play the current VST" takes the plugin that is open on the Plugins page, "let me play the
// last instrument" the one you last added, each on a channel and a mixer track of its own. What you
// play is in the loop the next time it comes round.
//
// "Let me record" takes your voice over the loop, "...and go silent" stops the music while you sing.
// The take is in the loop at once (studio/singing.py), and each one has a panel of its own.
"use strict";

// ── playing it in ────────────────────────────────────────────────────────
const PI = { on: false, t: null, made: null, notes: [], held: new Map(), live: [], sent: 0, flushT: 0, busy: null, mode: "" };
const crStepMs = () => (240 / (+$("#bpm").value || P.tempo || 120)) * 1000 / STEPS;

/** The plugin on the Plugins page's stage, with its knobs as they were left there. */
async function piPlugin() {
  if (!staged) { await lyReady; await allPlugins(); const all = everyPlugin(); staged = all.find(p => pid(p) === localStorage.staged) || null; }
  const p = staged; if (!p) return { say: "Pick an instrument on the Plugins page first" };
  if (p.kind === "effect") return { say: `${p.name} is an effect. Pick an instrument on the Plugins page` };
  const own = LY.list.find(x => x.id === p.ours), left = LY.stage && LY.stage.p === own ? LY.stage : LY.left && own && LY.left.id === own.id ? LY.left : null;
  if (!own) return p.path ? { sound: p.path, name: p.name } : { say: `${p.name} doesn't play here yet. Pick another on the Plugins page` };
  const s = own.presets[left ? left.preset : 0], top = p.path.slice(0, Math.max(p.path.lastIndexOf("/"), p.path.lastIndexOf("\\")) + 1);
  return s ? { sound: `${top}${lySafe(s.group)}\\${lySafe(s.name)}.fst`, name: s.name, knobs: left ? { ...left.knobs } : {} } : { sound: p.path, name: p.name };
}
/** The instrument you last added to the loop, else the one picked in the rack, else the plugin. */
function piLast(cmd) {
  if (cmd.ch !== undefined) return cmd.ch; const m = crModel(), tunes = (m ? m.parts : []).filter(pt => !pt.drum && !pt.voice).map(pt => pt.ch);
  if (CR.last && tunes.includes(CR.last.ch)) return CR.last.ch; if (tunes.length) return tunes.at(-1);
  const r = P.rack[RC.ch]; return r && !isSample(r.sound) ? RC.ch : null;
}
async function piStart(cmd, small = "", again = null) {
  if (RC.phase !== "idle" || LS.on || HUM.on) return crSay("Finish the recording first", small);
  let body = {}, r = again; if (!r) {
    if (cmd.part) body = { part: cmd.part, hints: cmd.hints || [] };
    else { const ch = cmd.what === "plugin" ? null : piLast(cmd); body = ch !== null ? { from: ch, part: crKindOf(ch) } : await piPlugin(); }
    if (body.say) return crSay(body.say, small, [["Open Plugins", () => goView("plugins")]], true);
    await crNeedLoop(); if (jamStaged()) await crLoop(true, true); await save();
    try { r = await api("POST", "/create/ready", { pattern: CR.pid, ...body }, { quiet: true }); } catch (e) { return crFail(e, small); }
    await crPulled(); for (const k of r.kit || [r]) crKind(k.channel, k.part);
  }
  if (!CR.on) return; ctx(); document.activeElement?.blur?.(); kbLetGo();
  Object.assign(PI, { on: true, made: r, notes: [], live: [], sent: 0, again: !!again, mode: KB.mode }); PI.held.clear(); PI.t = piTarget(r); if (r.kit) KB.mode = "drums"; else if (KB.mode === "drums") KB.mode = "piano";
  CR.phase = "playing"; crMark(); piDraw(); await crLoop(true); CR.nextBeat = null;
  if (!Object.keys({ ...crPat().rows, ...crPat().roll }).length) CR.beats = setInterval(crClick, 25);
  crSay(`Play ${r.kit ? "the drums" : r.label}`, small || "Your notes come round with the loop. Space when you're done, Esc to throw them away");
}
/** Who the keys play while you play into the loop: that channel, or a kit with a drum on each pad. */
function piTarget(r) {
  const ch = (i) => CH.find(c => c.index === i) || { index: i, name: (P.rack[i] || {}).name || r.label, away: true }, hit = (c, n, v, ms) => { sendNote(c, n, v); piNote(c.index, n, v, ms); };
  const t = { id: "pi", name: r.kit ? "Drums" : r.label, color: r.color || "#ff8a3d", on: (n, v, ms) => hit(ch(r.channel), n, v, ms), off: (n, ms) => { sendNote(ch(r.channel), n, 0); piNote(r.channel, n, 0, ms); }, pad: (c, v) => hit(c, ROOT, v) };
  if (r.kit) t.plays = (code) => { const k = r.kit[KB_PADS.indexOf(code)]; return k ? { notes: [], label: k.label, pad: ch(k.channel) } : null; };
  return t;
}
function piNote(ch, n, v, ms = performance.now()) {
  if (!PI.on) return; const key = ch + ":" + n; if (CR.anchor === null) return; const at = (ms - CR.anchor) / crStepMs();
  if (v) { const x = { ch, s: at, len: null, n, v }; PI.held.set(key, x); PI.live.push(x); if (PI.live.length > 160) PI.live.shift(); CR.flash[ch] = v / 100; }
  else { const x = PI.held.get(key); if (!x) return; PI.held.delete(key); x.len = Math.max(.4, at - x.s); PI.notes.push(x); clearTimeout(PI.flushT); PI.flushT = setTimeout(piFlush, 260); }
}
/** What was played so far, into the loop: it sounds from the next round on. */
async function piFlush() {
  if (PI.busy) await PI.busy; const now = PI.notes.splice(0); if (!now.length || !PI.made) return; const by = new Map(); for (const x of now) by.set(x.ch, [...(by.get(x.ch) || []), [x.s, x.len, x.n, x.v]]);
  PI.busy = (async () => {
    for (const [ch, notes] of by) { const steps = crPat().bars * STEPS; await api("POST", "/create/played", { pattern: PI.made.pattern, channel: ch, notes: notes.map(([s, ...x]) => [((s % steps) + steps) % steps, ...x]), add: PI.sent > 0 || PI.again, drum: !!PI.made.kit, ...(PI.made.kit ? { grid: 1 } : {}) }, { quiet: true }); }
    PI.sent += now.length; await crPulled(); PI.live = PI.live.filter(x => !now.includes(x)); piCount();
  })().catch(e => crSay(e.message, "", [], true)).finally(() => { PI.busy = null; }); return PI.busy;
}
async function piDone(cancel) {
  if (!PI.on) return; kbLetGo(); clearTimeout(PI.flushT); clearInterval(CR.beats); CR.beats = 0; const r = PI.made; PI.on = false; KB.mode = PI.mode; CR.phase = "reading"; crMark(); piDraw();
  if (cancel) { PI.notes = []; if (PI.busy) await PI.busy; } else await piFlush(); if (PI.busy) await PI.busy;
  const n = PI.sent; PI.live = []; PI.made = null; PI.t = null; CR.phase = "idle"; crMark(); crParts(); crFacts();
  const chans = (r.kit || [r]).map(k => k.channel).filter(c => crPat() && jamHas(crPat(), c)); if (!n || cancel) { if (n) await crChange("remove", chans, "", "Thrown away"); else crSay(cancel ? "Thrown away" : "Nothing was played", r.kit ? "" : `${r.label} stays in the channel rack`); return; }
  CR.last = { part: r.part, ch: chans[0] ?? r.channel, chs: chans }; crLoop(true); const strip = (P.rack[r.channel] || {}).insert;
  crSay(`${r.kit ? "Drums" : r.label}: ${n} ${n === 1 ? "note" : "notes"}`, r.kit ? "" : `In the channel rack${strip ? `, on mixer track ${strip}` : ""}`, [["Play more", () => piStart({}, "", r)], ["On the grid", () => crChange("tight", chans)], ["Remove", () => crChange("remove", chans)]]);
}
/** The keys, what each plays, and how many notes are in. */
function piDraw() {
  const box = $("#cr-hand"); if (!box) return; const was = !box.hidden; box.hidden = !PI.on; $("#create").classList.toggle("by-hand", PI.on); if (!PI.on) return;
  const head = kbSays(PI.t), low = el("div", "cr-hand-low"), seg = el("div", "seg"); box.style.setProperty("--c", PI.t.color);
  if (!PI.made.kit) seg.append(...KB_MODES.slice(0, 3).map(([id, name, tip]) => btn(name, id === KB.mode ? "on" : "", () => { kbLetGo(); KB.mode = PI.mode = localStorage.kbMode = id; piDraw(); }, tip)));
  const n = el("span", "cr-count"); low.append(seg, n, btn("Throw away", "text", () => piDone(true)), btn("Done", "btn hot", () => piDone(), "Keep it (Space)")); for (const b of $$("button", low)) b.tabIndex = -1;
  box.replaceChildren(head, kbMap(PI.t), low); piCount(); if (!was) spring(box, [{ opacity: 0, transform: "translateY(26px) scale(.94)" }, { opacity: 1, transform: "none" }], { ms: 560 });
}
function piCount() { const n = $("#cr-hand .cr-count"); if (n) { n.textContent = PI.sent ? `${PI.sent} ${PI.sent === 1 ? "note" : "notes"} in the loop` : "Listening to your keys"; if (PI.sent && !still.matches) spring(n, [{ transform: "scale(1.15)" }, { transform: "none" }], { ms: 300 }); } }
function piFrame() { if (!PI.on) return; const n = Object.keys(CR.flash).length, box = $("#cr-hand"); if (n) box.style.setProperty("--lv", Math.min(1, CR.flash[PI.made.channel] || 0).toFixed(2)); }

// ── singing ──────────────────────────────────────────────────────────────
const SG = { on: false, silent: false, bars: 0, size: 0, channel: null, from: null, peaks: [], first: 0, last: 0, floor: 1, card: null, state: "" };
const VT = { list: [], sig: "", cards: new Map(), ask: 0 };
const sgIs = (ch) => VT.list.find(v => v.channel === +ch) || null;
const crBarMs = () => crStepMs() * STEPS;

async function sgStart({ silent = false, bars = 0, channel = null } = {}, small = "") {
  if (RC.phase !== "idle" || LS.on || HUM.on) return crSay("Finish the recording first", small);
  await crNeedLoop(bars || 2); if (jamStaged()) await crLoop(true, true); if (CR.phase !== "idle") return;
  Object.assign(SG, { on: true, silent, bars: Math.min(16, bars), size: Math.min(16, bars) || (silent ? 2 : 0), channel, from: null, peaks: [], first: 0, last: 0, floor: 1, state: "Opening the microphone" });
  CR.phase = "waiting"; crMark(); sgCard(); crSay(silent ? "Get ready to sing" : "Sing", small || "Opening the microphone"); ctx(); CR.mic = true;
  if (CR.ears.on) api("POST", "/create/ears", { hum: true }, { quiet: true }).catch(quietly);
  const ok = await openMic(); if (!SG.on) return; if (!ok) { const n = RC.note; RC.note = null; sgEnd(); return crSay(n ? n.text : "The microphone didn't start", "", [["Try again", () => sgStart({ silent, bars, channel })]], true); }
  const empty = !Object.keys({ ...crPat().rows, ...crPat().roll }).length, cold = !crLooping(); await crLoop(true); RC.tape = []; CR.level = 0; SG.open = ctxNow(); CR.nextBeat = null;
  if (empty || (silent && cold)) CR.beats = setInterval(crClick, 25);  // something to come in on
  if (SG.size) {  // so many bars: from the next bar in silence, from the loop's start over the loop
    for (let i = 0; i < 80 && CR.anchor === null && SG.on; i++) await nap(40); if (!SG.on) return; if (CR.anchor === null) { sgEnd(); return crSay("The loop didn't start. Press play, then try again", "", [], true); }
    const unit = silent ? crBarMs() : crBarMs() * crPat().bars, least = performance.now() + (cold ? crBarMs() * .9 : 700); SG.from = CR.anchor + Math.ceil((least - CR.anchor) / unit) * unit;
    if (silent) SG.hushT = setTimeout(() => { if (!SG.on) return; clearInterval(CR.beats); CR.beats = 0; CR.hush = true; CR.playingMine = true; stop(); }, Math.max(0, SG.from - performance.now() - 30));
  }
  CR.phase = "singing"; crMark(); stWake();
  crSay(silent ? `Your ${SG.size === 1 ? "bar" : SG.size + " bars"}: the music stops for you` : "Sing", small || (silent ? "It waits until you're done, then comes back with your voice in it" : SG.size ? "It starts when the loop comes round" : "It's in the loop when you stop, or press Space. Headphones keep the music out of it"));
}
/** Each 21 ms from the microphone: how loud, and whether the singing is over. */
function sgTape(frame, data) {
  if (CR.phase !== "singing") return; const now = performance.now() - inLag() * 1000; let sum = 0, top = 0; for (const v of data) { sum += v * v; if (Math.abs(v) > top) top = Math.abs(v); }
  const rms = Math.sqrt(sum / data.length), bar = crBarMs(); CR.level += (Math.min(1, rms * 7) - CR.level) * .4; SG.floor = Math.min(SG.floor, rms * 1.4 + 1e-5) * 1.0015; SG.peaks.push([now, top]); if (SG.peaks.length > 3000) SG.peaks.shift();
  const from = SG.from ?? -Infinity, voice = rms > Math.max(.005, Math.min(SG.floor * 3, .035)); if (voice && now > from - 300) { if (!SG.first) SG.first = now; SG.last = now; }
  if (SG.from !== null) {
    const end = SG.from + SG.size * bar; if (now < end) return; if (!SG.silent) { if (now > end + 250) sgDone(); return; }
    if (SG.first && now - SG.last < 550 && now < SG.from + 16 * bar) return;  // still singing: the music waits
    return void sgDone();
  }
  if (SG.first && now - SG.last > Math.max(1300, bar * .8)) sgDone(); else if (now - SG.first > 16 * bar && SG.first) sgDone(); else if (!SG.first && performance.now() - CR.at < 1e9 && ctxNow() - SG.open > 40) sgDone();
}
async function sgDone() {
  if (!SG.on || CR.phase !== "singing") return SG.on ? sgCancel() : undefined; CR.phase = "reading"; clearInterval(CR.beats); clearTimeout(SG.hushT); crMark(); SG.state = "Laying it into the loop"; crSay("Laying it into the loop"); let made = null, bad = "";
  const { silent, bars, channel } = SG, again = { silent, bars, channel };
  try {
    if (!SG.first) throw new Error("No voice was heard. Sing a little louder, or closer to the microphone"); if (CR.anchor === null) throw new Error("The loop didn't start. Press play, then sing again");
    await nap(Math.min(260, inLag() * 1000 + 60)); const rate = RC.ctx.sampleRate, open = RC.tape[0][0] / rate, base = ctxNow(SG.from ?? CR.anchor) + inLag();
    // stopped early: only as many bars as were sung
    let size = SG.from === null ? 0 : SG.size; if (size && silent && SG.last) size = [1, 2, 4, 8, 16].find(n => n >= (SG.last - SG.from) / crBarMs() - .12) || 16; if (size && bars) size = Math.max(size, bars);
    const from = Math.max(open, SG.from === null ? ctxNow(SG.first) + inLag() - .5 : base - .25), end = RC.tape.at(-1)[0] / rate + 1024 / rate, wav = cutTape(from, end - from); RC.tape = null;
    const q = { pattern: CR.pid, tempo: 240 / barLen(), zero: (base - from).toFixed(4), bars: size }; if (channel !== null) q.channel = channel; await save(); made = await api("POST", "/create/voice?" + new URLSearchParams(q), wav, { quiet: true });
  } catch (e) { bad = e.message; }
  const card = SG.card, hush = CR.hush; SG.card = null; sgEnd(true); if (!made) { card?.remove(); if (hush) crLoop(true, true); return crSay(bad, "", [["Sing again", () => sgStart(again)], ["Dismiss", () => crSay("")]], true); }
  VT.list = [...VT.list.filter(v => v.channel !== made.channel), { channel: made.channel, bars: made.size, tempo: q0(), shape: made.shape }]; if (card) { card.remove(); VT.from = made.channel; }
  crKind(made.channel, "vocal"); CR.born[made.channel] = performance.now(); CR.last = { part: "vocal", ch: made.channel }; await crPulled(); await crLoop(true, hush);
  crSay(`${made.label} is in the loop`, `${made.size} ${made.size === 1 ? "bar" : "bars"}, cleaned up, with a little space round it`, [["Sing it again", () => sgStart({ ...again, channel: made.channel })], ["Another voice on top", () => sgStart({ silent, bars })], ["Remove", () => crChange("remove", [made.channel])]]);
}
const q0 = () => 240 / barLen();
function sgCancel() { const hush = CR.hush; sgEnd(); if (hush) crLoop(true, true); crSay("Thrown away"); }
function sgEnd(kept) {
  clearInterval(CR.beats); CR.beats = 0; clearTimeout(SG.hushT); SG.on = false; RC.tape = null; CR.hush = false; CR.phase = "idle"; CR.level = 0; crMark(); if (!kept && SG.card) { SG.card.remove(); SG.card = null; }
  if (CR.ears.on) api("POST", "/create/ears", { hum: false }, { quiet: true }).catch(quietly);
}
/** The song's tempo changed: the voices go with it, at their own pitch. */
let sgTempoT = 0;
function sgTempo(bpm) { clearTimeout(sgTempoT); if (!VT.list.some(v => Math.abs(v.tempo - bpm) > .01)) return; sgTempoT = setTimeout(async () => { try { await save(); if ((await api("POST", "/create/retime", { tempo: bpm }, { quiet: true })).moved) { VT.sig = ""; await pullSong(); sgPanels(); } } catch (e) { toast(e.message, true); } }, 700); }

// ── a panel for each recording ───────────────────────────────────────────
/** The recording that is being made: red, with your voice running through it. */
function sgCard() {
  const c = (SG.card = el("div", "vo-card live")), head = el("div", "vo-head"), cv = el("canvas"), low = el("div", "vo-low"); head.append(el("i"), el("b", "", SG.channel === null ? "Your voice" : (P.rack[SG.channel] || {}).name), el("small")); low.append(btn("Throw away", "text", sgCancel), btn("Done", "btn hot", () => sgDone(), "Space")); c.append(head, cv, low); $("#cr-takes").prepend(c);
  spring(c, [{ opacity: 0, transform: "translateX(60px) scale(.9)" }, { opacity: 1, transform: "none" }], { ms: 620 });
}
/** Which voices the loop has: a panel comes and goes with each. */
function sgPanels() {
  const box = $("#cr-takes"); if (!box || !P) return; const sig = P.rack.map((r, i) => /[\\/](Recordings|Pitched)[\\/]/.test(r.sound || "") ? i + r.sound : "").filter(Boolean).join("|");
  if (sig !== VT.sig) { VT.sig = sig; const me = ++VT.ask; if (!sig) VT.list = []; else api("GET", "/create/voices", undefined, { quiet: true }).then(v => { if (me === VT.ask) { VT.list = v; crFacts(); } }).catch(quietly); }
  const p = crPat(), here = VT.list.filter(v => p && jamHas(p, v.channel) && P.rack[v.channel]); $("#create").classList.toggle("voiced", here.length > 0 || SG.on);
  for (const [ch, c] of VT.cards) if (!here.some(v => v.channel === ch)) { VT.cards.delete(ch); if (still.matches) c.remove(); else c.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateX(50px) scale(.9)" }], { duration: 260, easing: "ease-in" }).finished.then(() => c.remove()).catch(() => c.remove()); }
  for (const v of here) { let c = VT.cards.get(v.channel); if (!c) { c = voCard(v); VT.cards.set(v.channel, c); box.prepend(c); spring(c, VT.from === v.channel ? [{ transform: "scale(1.06, .92)" }, { transform: "none" }] : [{ opacity: 0, transform: "translateX(60px) scale(.9)" }, { opacity: 1, transform: "none" }], { ms: 700 }); VT.from = null; } c.v = v; voSet(c); }
}
const voStrip = (ch) => (P.mixer || {})[(P.rack[ch] || {}).insert] || { effects: {} };
const voFx = (ch, name) => Object.values(voStrip(ch).effects || {}).find(e => e && new RegExp(name, "i").test(e.name + " " + e.preset));
/** Change something of the song under a knob: one thing to undo, however long it is turned. */
function voKnob(label, get, put, tell) { let turning = false; const set = (v) => { if (!turning) { snapshot(); turning = true; } put(v); queueSave(); }; const k = rotary(label, get(), set, (v) => { set(v); turning = false; }, undefined, tell); k.now = get; k.tell = tell; return k; }
function voCard(v) {
  const ch = v.channel, c = el("div", "vo-card"), head = el("div", "vo-head"), cv = el("canvas"), knobs = el("div", "vo-knobs"), ins = () => P.rack[ch] || {};
  const small = (t, tip, fn) => { const b = btn(t, "vo-b", fn, tip); b.ariaLabel = tip; return b; };
  c.mute = small("M", "Mute", () => crChange(ins().mute ? "unmute" : "mute", [ch])); c.solo = small("S", "Only this one", () => crChange(voSoloed(ch) ? "unmute" : "solo", voSoloed(ch) ? [] : [ch]));
  const name = el("b", "", ins().name); name.title = "Double-click to rename"; name.ondblclick = () => { name.contentEditable = "plaintext-only"; name.focus(); getSelection().selectAllChildren(name); }; name.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") { e.preventDefault(); name.blur(); } }; name.onblur = () => { name.contentEditable = "false"; const t = name.textContent.trim().slice(0, 40); if (t && t !== ins().name) edit(() => (P.rack[ch].name = t)); else name.textContent = ins().name; }; c.name = name;
  head.append(el("i"), name, c.mute, c.solo, small("↻", "Sing it again", () => sgStart({ channel: ch })), small("×", "Take it out of the loop", () => crChange("remove", [ch])));
  const wet = (label, plug, key) => voKnob(label, () => (voFx(ch, plug) || { mix: 0 }).mix ?? 0, (x) => { const e = voFx(ch, plug); if (e) { e.mix = x; e.on = x > 0; e.fresh = true; } else if (x > .05 && !c.adding) { c.adding = true; crChange("fx", [ch], "", "", { what: key, value: 1 }).finally(() => { c.adding = false; }); } });
  const pitch = rotary("Pitch", ((ins().pitch || 0) + 12) / 24, null, async (x) => { const n = Math.round(x * 24) - 12; if (n === (ins().pitch || 0) || c.busy) return; c.busy = true; c.classList.add("busy"); try { await save(); await api("POST", `/rack/${ch}/pitch`, { semitones: n }, { quiet: true }); await crPulled(); } catch (e) { crSay(e.message, "", [], true); } finally { c.busy = false; c.classList.remove("busy"); voSet(c); } }, undefined, (x) => { const n = Math.round(x * 24) - 12; return n ? (n > 0 ? "+" : "") + n : "0"; }); pitch.now = () => ((ins().pitch || 0) + 12) / 24;
  c.knobs = [voKnob("Volume", () => ins().volume ?? .78, (x) => { P.rack[ch].volume = x; P.rack[ch].fresh = true; }), wet("Reverb", "halo", "reverb"), wet("Echo", "boomerang", "delay"), pitch]; knobs.append(...c.knobs);
  c.append(head, cv, knobs); return c;
}
const voSoloed = (ch) => { const p = crPat(), all = p ? [...new Set([...Object.keys(p.rows), ...Object.keys(p.roll)])].map(Number) : []; return all.length > 1 && all.every(c => !!(P.rack[c] || {}).mute === (c !== ch)); };
function voSet(c) {
  const ch = c.v.channel, ins = P.rack[ch] || {}; c.style.setProperty("--c", ins.color || "#ff7ad9"); if (document.activeElement !== c.name) c.name.textContent = ins.name; c.mute.classList.toggle("on", !!ins.mute); c.mute.ariaPressed = !!ins.mute; const solo = voSoloed(ch); c.solo.classList.toggle("on", solo); c.solo.ariaPressed = solo; c.classList.toggle("off", !!ins.mute); c.knobs.forEach(k => k.set(k.now()));
}
/** Every picture of the tab: each panel's wave with the loop running through it. */
function sgFrame(ms) {
  const dpr = Math.min(2, devicePixelRatio || 1), fit = (cv) => { const w = Math.round(cv.clientWidth * dpr), h = Math.round(cv.clientHeight * dpr); if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } const g = cv.getContext("2d"); g.clearRect(0, 0, w, h); return [g, w, h]; };
  if (SG.on && SG.card) {
    const [g, w, h] = fit($("canvas", SG.card)), step = 3 * dpr, bar = crBarMs(), wait = SG.from !== null && ms < SG.from ? Math.ceil((SG.from - ms) / (bar / 4)) : 0, left = SG.from !== null ? Math.max(0, SG.size - (ms - SG.from) / bar) : 0, n = Math.floor(w / step); if (!w) return;
    const says = CR.phase === "waiting" ? "Opening" : CR.phase === "reading" ? "Laying it in" : wait ? `In ${wait}` : SG.from !== null ? (left > 0 ? `${left < 1 ? "Last bar" : Math.ceil(left) + " bars"}` : "Until you stop") : SG.first ? "Recording" : "Sing now"; const s = $("small", SG.card); if (s.textContent !== says) { s.textContent = says; if (wait && !still.matches) spring(s, [{ transform: "scale(1.5)" }, { transform: "none" }], { ms: 260 }); }
    const ps = SG.peaks.slice(-n); g.fillStyle = "#ff4152"; ps.forEach(([, v], i) => { const x = w - (ps.length - i) * step, a = Math.max(1.5 * dpr, Math.min(1, v * 1.7) * h * .46); g.globalAlpha = .35 + .65 * (i / ps.length); g.fillRect(x, h / 2 - a, step - dpr, a * 2); }); g.globalAlpha = 1; SG.card.style.setProperty("--lv", CR.level.toFixed(3));
  }
  for (const [ch, c] of VT.cards) {
    const [g, w, h] = fit($("canvas", c)); if (!w) continue; const v = c.v, n = v.shape.length, run = (crLooping() || jamStaged()) && !c.classList.contains("off"), len = v.bars * STEPS, at = run ? ((CR.nowStep % len) + len) % len / len : -1, lv = Math.min(1, CR.lv[ch] || 0), color = (P.rack[ch] || {}).color || "#ff7ad9", bw = w / n;
    for (let i = 0; i < n; i++) { const d = at < 0 ? 1 : at - i / n, near = d >= 0 && d < .06 ? 1 - d / .06 : 0, a = Math.max(dpr, v.shape[i] * h * .44 * (1 + near * (.12 + lv * .25))); g.fillStyle = near > .35 ? "#fff6e8" : color; g.globalAlpha = at < 0 ? .5 : d >= 0 ? .95 : .4; g.fillRect(i * bw, h / 2 - a, Math.max(1, bw - dpr * .8), a * 2); }
    if (at >= 0) { g.globalAlpha = .9; g.fillStyle = "#fff"; g.fillRect(at * w, 0, 1.5 * dpr, h); } g.globalAlpha = 1; c.style.setProperty("--lv", lv.toFixed(3));
  }
}
