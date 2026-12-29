// What Create knows about music: answers to questions, a tip now and then, a dry remark now and then.
//
// Questions are told from orders in the daemon (studio/knowledge.py), offline, and answered from its
// own facts, with a button when Create can do it. A tip is about what is really in the loop, or on
// the main playlist when that is open: what it saw, why it matters, and one press that changes it,
// with Undo. It comes by itself only after an order is done, at most every few minutes, never the
// same one twice, and never while something is recorded or listened to. "Tips" at the top right, or
// "tips off", stops tips and remarks. Questions are always answered.
"use strict";

const KN = { on: localStorage.crTips !== "off", next: 0, orders: 0, timer: 0, watch: 0, ask: 0, last: "", seen: new Set(JSON.parse(sessionStorage.knSeen || "[]")) };
const KN_GAP = 5 * 60000, KN_AGAIN = 60000, KN_REST = 2800, KN_ODDS = 12;  // ms between tips, after nothing was found, after an order; one remark in 12
const KN_STILL = new Set(["none", "app", "ask", "help", "facts", "nice", "screen", "view", "look", "teach", "sounds", "stop", "play", "playall", "undo", "redo", "tuneup", "save", "export", "voice", "playin", "again", "goto"]);

/** Nothing is being recorded, sung, hummed, played in or listened to. */
const knQuiet = () => CR.on && CR.phase === "idle" && !CR.ears.on && !SG.on && !PI.on && !HUM.on && !LS.on && RC.phase === "idle" && !(RC.take && playing && mode === "song");
const knWhere = () => ({ screen: PM.on ? "main" : "loop", pattern: CR.pid || "", kinds: CR.kinds[CR.pid] || {} });
const knHere = (at) => (at.screen === "main") === PM.on && (PM.on || !at.pattern || at.pattern === CR.pid);

// ── answers ──────────────────────────────────────────────────────────────
/** A longer answer: its first sentence big, the rest under it. The caption stays while you read. */
function knTell(text, small, acts, more = "") {
  const cut = /^(.{24,150}?[.!?:]) (?=[A-Z0-9“])/.exec(text), head = cut ? cut[1] : text, rest = [cut ? text.slice(cut[0].length) : "", more].filter(Boolean);
  crSay(head.replace(/[.:]$/, ""), small, acts); const s = $("#cr-say"); if (!s) return; s.classList.add("kn");
  if (rest.length) { const box = el("div", "kn-more"); for (const t of rest) box.append(el("p", "", t)); $("b", s).after(box); if (!still.matches) spring(box, [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { ms: 520, delay: 90 }); }
  clearInterval(KN.hold); let left = Math.ceil(`${text} ${more}`.split(" ").length * 330 / 4000); KN.hold = setInterval(() => { if (!CR.on || left-- <= 0 || !s.classList.contains("kn")) return clearInterval(KN.hold); stWake(); }, 4000);
}
/** Before anything else is said (crSay). */
function knClear(s) { s.classList.remove("kn", "rd", "rd-wait"); s.querySelectorAll(".kn-more, .kn-quip, .spk-takes").forEach(n => n.remove()); }

/** An answer's button: the order, on the screen and the loop it was meant for, or not at all. */
function knDo(say, at) {
  if (knHere(at)) return crTyped(say);
  return knMoved(at, [["Do it here", () => crTyped(say)]]);
}
function knMoved(at, acts = []) {
  const main = at.screen === "main", there = main ? "the main playlist" : (jamList().find(j => j.pattern === at.pattern) || pat(at.pattern) || {}).name || "another loop";
  return crSay(`That was about ${there}`, "Nothing was changed", [...acts, ...(main === PM.on ? [] : [["Go there", () => crDo({ do: "screen", what: main ? "main" : "loop" })]])]);
}
async function knAnswer(cmd, small) {
  if (SPK.on) return spkTurn(cmd.text, { always: true });  // it talks: out loud, with an example
  const at = knWhere(), turn = ++KN.ask; let r;
  try { await save(); r = await api("POST", "/create/know", { text: cmd.text, ...at }, { quiet: true }); } catch (e) { return crSay(e.message, small, [], true); }
  if (turn !== KN.ask || !CR.on) return;
  if (!r.sure) return crSay(r.text, small, (r.ask || []).map(q => [q, () => crTyped(q)]));
  const here = r.here ? [[r.here.label, () => knFix(r.here)]] : []; if (r.here) knSeen(r.here.id);
  return knTell(r.text, small, [...here, ...r.do.filter(d => d.label !== r.here?.label).map(d => [d.label, () => knDo(d.say, at)])].slice(0, 3), r.here ? `Here: ${r.here.saw}.` : "");
}

// ── tips ─────────────────────────────────────────────────────────────────
function knSeen(id) { KN.seen.add(id); sessionStorage.knSeen = JSON.stringify([...KN.seen]); }
/** What a tip offers, done where it was seen. */
function knFix(t) {
  if (!knHere(t)) return knMoved(t);
  if (t.fix.plan) return crDo({ do: "main", plan: t.fix.plan });
  return crDo(t.fix.do === "section" ? { do: "section" } : { do: "tuneup", tip: t });
}
/** From crDoNow, in turn with the other orders: the loop may have changed while it waited. */
function knTune(t) {
  const m = crModel(), mine = t.fix.channels.filter(c => m && m.parts.some(pt => pt.ch === c)); if (!knHere(t)) return knMoved(t); if (!mine.length) return crSay("That part is gone already", "");
  return crChange(t.fix.do, mine, "", "", { what: t.fix.what || "", value: t.fix.value || 0 });
}
/** "What should I tune?": the next thing, now. */
async function knTipNow(small) {
  if (!PM.on && !(crModel()?.parts || []).length) return crSay("Make something first, then I'll listen", small, crIdeas());
  const at = knWhere(); let r; try { await save(); r = await api("POST", "/create/tip", { ...at, skip: [...KN.seen], asked: true }, { quiet: true }); } catch (e) { return crSay(e.message, small, [], true); }
  if (r.tip) { knSeen(r.tip.id); KN.next = performance.now() + KN_GAP; return knTell(`${r.tip.saw}. ${r.tip.why}`, small, [[r.tip.label, () => knFix(r.tip)], ["Another tip", () => crDo({ do: "app", what: "tip" })]]); }
  if (!r.fact) return crSay("Nothing new stands out. Trust your ears", small); knSeen(r.fact.id);
  return knTell(`${KN.seen.size > 1 ? "Nothing new" : "Nothing"} stands out here. ${r.fact.text}`, small, r.fact.do.slice(0, 2).map(d => [d.label, () => knDo(d.say, at)]));
}
function knHide() { clearInterval(KN.watch); const c = $("#kn-tip"); if (!c) return; c.id = ""; if (still.matches) return c.remove(); c.animate([{ opacity: 1 }, { opacity: 0, transform: "translateY(6px) scale(.97)" }], { duration: 180, fill: "forwards" }).onfinish = () => c.remove(); }
function knShow(t) {
  knHide(); const c = el("aside", "kn-tip"); c.id = "kn-tip"; c.setAttribute("role", "status"); c.setAttribute("aria-label", "A tip");
  const text = el("div"), acts = el("div", "kn-acts"); text.append(el("b", "", t.saw), el("p", "", t.why)); acts.append(btn(t.label, "btn hot", () => { knHide(); knFix(t); }), btn("Not now", "text", knHide)); c.append(text, acts);
  $("#cr-deck").insertBefore(c, $("#cr-say")); spring(c, [{ opacity: 0, transform: "translateY(14px) scale(.95)" }, { opacity: 1, transform: "none" }], { ms: 560 });
  let left = 45; KN.watch = setInterval(() => { if (!knQuiet() || !knHere(t) || !c.matches(":hover, :focus-within") && --left <= 0) knHide(); }, 1000);
}
async function knLook() {
  const turn = KN.orders, now = performance.now(); if (!KN.on || !knQuiet() || now < KN.next || $("#cr-text").value || $("#cr-say").classList.contains("kn")) return;
  let r; try { r = await api("POST", "/create/tip", { ...knWhere(), skip: [...KN.seen] }, { quiet: true }); } catch { KN.next = now + KN_AGAIN; return; }
  if (!r.tip) { KN.next = now + KN_AGAIN; return; }
  if (turn !== KN.orders || !KN.on || !knQuiet() || !knHere(r.tip) || $("#cr-text").value) return;  // you went on: another time
  knSeen(r.tip.id); KN.next = now + KN_GAP; knShow(r.tip); stWake();
}

// ── remarks ──────────────────────────────────────────────────────────────
// by what was just done: "do", "do:what" or "do:part". Said beside the answer, never instead of it.
const KN_QUIPS = {
  "add:drums": ["Somewhere, a neighbour sits up.", "Feet have been informed."], "add:kick": ["Somewhere, a neighbour sits up."], "add:clap": ["Polite applause, on schedule."],
  "add:bass": ["The wall would like a word.", "Felt first, heard second."], "add:808": ["The wall would like a word."], "add:sub": ["Your phone speaker sends its regrets."],
  "add:chords": ["Now it has feelings."], "add:pad": ["Fog, but in tune."], "add:lead": ["Careful. Someone may hum this."], "add:strings": ["Nobody had to book the orchestra."], "add:sax": ["Dim the lights accordingly."],
  "fx:reverb": ["Same part, larger building."], "fx:delay": ["Good point. Good point. Good point."], "fx:distortion": ["Broken, but on purpose."], "fx:pump": ["The bass has learned some manners."], "fx:tape": ["Aged overnight."], "fx:punch": ["It has been to the gym."],
  mute: ["It took that well."], solo: ["Everyone else, five minutes."], remove: ["It had a good run.", "Leaving things out is half the job."], louder: ["Nobody ever asks for the other one."], quieter: ["A rare and beautiful request."],
  octave: ["Twelve semitones, no luggage."], swing: ["Late, but precisely."], human: ["Now with certified imperfections."], tight: ["The grid is pleased."], reverse: ["Perfectly clear, if you're from the future."], harmony: ["It was lonely up there."],
  simpler: ["The gaps are doing the work now."], busier: ["There was room for one more idea."], sound: ["Same tune, new coat."], become: ["Same job, new hire."], fill: ["Every sentence needs a comma."], faster: ["Mind your coffee."], slower: ["No rush."],
  section: ["Careful, it's turning into a song."], send: ["From up here it looks like a song."], whole: ["That was the easy part. Now make it yours."], undo: ["We shall not speak of it.", "This is what undo is for."],
};
function knQuip(cmd) {
  const s = $("#cr-say"); if (!KN.on || !s || s.classList.contains("bad") || s.classList.contains("kn") || !$("b", s).textContent || MN.ask || Math.random() * KN_ODDS >= 1) return;
  if (["fx", "octave", "swing"].includes(cmd.do) && cmd.value < 0) return;  // less of it, or gone
  const some = (KN_QUIPS[`${cmd.do}:${cmd.what || cmd.part}`] || KN_QUIPS[`${cmd.do}:${cmd.part}`] || KN_QUIPS[cmd.do] || []).filter(q => q !== KN.last); if (!some.length) return;
  KN.last = some[Math.floor(Math.random() * some.length)]; const q = el("i", "kn-quip", KN.last); ($(".kn-more", s) || $("b", s)).after(q); spring(q, [{ opacity: 0 }, { opacity: 1 }], { ms: 700, delay: 500 });
}

// ── around each order (crDo) ─────────────────────────────────────────────
function knBefore() { clearTimeout(KN.timer); knHide(); KN.orders++; return { top: undo.at(-1), many: undo.length, back: redo.length }; }
/** It is done. Only when the song really changed is there something to remark on, or to look at. */
function knAfter(cmd, was) {
  if (undo.length === was.many && undo.at(-1) === was.top && redo.length === was.back || $("#cr-say")?.classList.contains("bad")) return;
  if (SPK.on) return;  // it says itself what comes next
  if (cmd.do !== "main" && cmd.do !== "tuneup") knQuip(cmd);
  if (!KN_STILL.has(cmd.do) && KN.orders >= 3 && Math.random() < .5) KN.timer = setTimeout(knLook, KN_REST);
}
function knLeave() { clearTimeout(KN.timer); clearInterval(KN.hold); knHide(); KN.ask++; }

// ── the switch ───────────────────────────────────────────────────────────
function knMark() { const b = $("#cr-tips"); if (!b) return; b.ariaPressed = KN.on; b.classList.toggle("lit", KN.on); b.title = KN.on ? "Tips and remarks, now and then. Click to turn them off" : "Tips and remarks are off. Click to turn them on"; }
function knSwitch(on, small = "") { KN.on = on; localStorage.crTips = on ? "on" : "off"; if (!on) { clearTimeout(KN.timer); knHide(); } knMark(); return crSay(on ? "Tips are on. One now and then" : "Tips are off. You can still ask me anything", small); }
function knButton() { const b = btn("", "h3d-tips", () => knSwitch(!KN.on)); b.id = "cr-tips"; b.innerHTML = '<svg viewBox="0 0 24 24"><path d="M9 17.5h6M10 20.5h4M12 3.5a6 6 0 0 0-3.6 10.8c.7.6 1.1 1.3 1.1 2.2v1h5v-1c0-.9.4-1.6 1.1-2.2A6 6 0 0 0 12 3.5z"/></svg><span>Tips</span>'; return b; }
/** "app" orders that are this file's: a question, a tip, the switch. */
const KN_APP = { know: (cmd, small) => knAnswer(cmd, small), tip: (_, small) => knTipNow(small), tips: (cmd, small) => knSwitch(cmd.value > 0, small) };
