// The Make tab: a song by answering a few questions, with the orange (orb.js) asking.
//
// The first questions fill the tab: what you want to make, and in which style. Then the orange takes
// the next one along in a pill at the top and goes with you from tab to tab: the drums in the channel
// rack, chords, bass and tunes in the piano roll, a voice on the Create tab, the whole song on the
// playlist, the mix in the mixer. For each part you choose: make one up (studio/guided.py), or
// tap, play, hum or sing it yourself, with the Create tab's own recorders (takes.js, create.js).
//
// Everything it does is an ordinary edit of an ordinary song: you can change it by hand meanwhile,
// undo it, put the pill away and go on later. Where you are is kept in `localStorage.make`.
"use strict";

const MK = { what: null, stage: "kind", pick: {}, run: null, busy: "", rec: null, turn: 0, note: "", pill: null, sig: "" };
try { MK.run = JSON.parse(localStorage.make || "null"); } catch { MK.run = null; }
const MK_VIEW = { drums: "rack", feel: "roll", chords: "roll", low: "roll", tune: "roll", voice: "create", long: "playlist", mix: "mixer", done: "playlist" };
const MK_FACE = { song: "sing", beat: "dark", dance: "glee", calm: "sleepy", film: "wow", happy: "glee", sad: "sad", dark: "dark", dreamy: "dreamy", epic: "wow", chill: "sleepy", romantic: "glee", tense: "tense" };
const MK_ICON = {
  song: '<path d="M16 6a5 5 0 0 1 10 0v9a5 5 0 0 1-10 0z"/><path d="M11 14a10 10 0 0 0 20 0M21 24v8M15 32h12"/>', beat: '<rect x="5" y="7" width="13" height="11" rx="3"/><rect x="24" y="7" width="13" height="11" rx="3"/><rect x="5" y="22" width="13" height="11" rx="3"/><rect class="full" x="24" y="22" width="13" height="11" rx="3"/>',
  dance: '<path d="M5 33V20M12 33V8M19 33V15M26 33V5M33 33V13M38 33V22"/>', calm: '<path d="M4 25c5-7 9-7 13 0s8 7 13 0 6-6 9-3M4 15c5-7 9-7 13 0s8 7 13 0 6-6 9-3"/>', film: '<path d="M5 15h32v18H5zM5 15l2-8 31 0-1 8M13 7l-3 8M21 7l-3 8M29 7l-3 8"/>', any: '<path d="M21 5l4 11 12 4-12 4-4 11-4-11-12-4 12-4z"/>',
};
const mkPat = () => (MK.run && P ? pat(MK.run.pattern) : null);
const mkStep = () => MK.run && MK.run.steps[MK.run.at];
const mkKeep = () => { if (MK.run) localStorage.make = JSON.stringify(MK.run); else delete localStorage.make; };
/** A song is on its way, and it is still in the song that is open. */
const mkGoing = () => !!(MK.run && mkPat());
const mkUp = () => mkGoing() && !MK.run.shut && view !== "make";

// ── the tab ──────────────────────────────────────────────────────────────
async function mkEnter() {
  const box = $("#make"); mkPill(); if (!MK.what) { try { MK.what = await api("GET", "/make", undefined, { quiet: true }); } catch (e) { box.replaceChildren(el("p", "", e.message)); return; } }
  if (view !== "make") return; if (MK.run && !mkPat() && !MK.busy) { MK.run = null; mkKeep(); } mkPage(mkGoing() ? "run" : "kind");
}
function mkLeave() { mkPill(); }
/** One question at a time. The old one leaves upwards, the new one rises. */
function mkPage(stage) {
  MK.stage = stage; const box = $("#make"), page = el("div", "mk-page s-" + stage), seat = el("div", "mk-seat"), top = el("div", "mk-ask"); top.setAttribute("aria-live", "polite"); page.append(seat, top);
  const say = (q, p = "") => top.replaceChildren(el("h1", "", q), ...(p ? [el("p", "", p)] : [])), cards = el("div", "mk-cards");
  if (stage === "kind") {
    say("What do you want to make?", "I'll ask, you choose, and we build it together."); obFeel("ask");
    for (const k of [...MK.what.kinds, { id: "any", name: "Surprise me", about: "I'll think of something" }]) cards.append(mkCard(k.name, k.about, MK_ICON[k.id], (n) => mkChose(n, () => { MK.pick = { kind: k.id }; k.id === "any" ? mkBegin({}) : mkPage("style"); }, MK_FACE[k.id] || "glee")));
    page.append(cards, mkLine());
  } else if (stage === "style") {
    const k = MK.what.kinds.find(x => x.id === MK.pick.kind); say("In which style?", `${k.name} ${k.about}. Each one starts with its own drums and sounds.`); obFeel("ask"); cards.classList.add("small");
    for (const id of k.styles) { const s = MK.what.styles[id]; cards.append(mkCard(s.name, `${s.tempo} BPM`, "", (n) => mkChose(n, () => mkBegin({ kind: k.id, style: id }), "happy"), s.about)); }
    cards.append(mkCard("You choose", "Any of these", "", (n) => mkChose(n, () => mkBegin({ kind: k.id, style: k.styles[Math.random() * k.styles.length | 0] }), "glee"))); page.append(cards, btn("Back", "text mk-back", () => mkPage("kind")));
  } else if (stage === "where") {
    say("There is a song open already", "Should this go into it, or do we start a new one?"); obFeel("think"); const acts = el("div", "mk-acts");
    acts.append(btn("Start a new song", "btn hot big", async () => { if (!await saveFirst("starting a new song")) return; try { await api("POST", "/project/new", {}, { quiet: true }); await pullSong(); await loadProject(); } catch (e) { return mkOops(e.message); } mkBegin(MK.pick, true); }), btn("Into this one", "btn big", () => mkBegin(MK.pick, true)), btn("Back", "text", () => mkPage("kind"))); page.append(acts);
  } else {
    const r = MK.run, left = r.steps.filter(s => !["made", "skip"].includes(s.state) && s.id !== "done").length; say(mkTitle(), left ? "Press a step to go back to it, or go on where we were." : "All of it is there."); obFeel("happy"); const list = el("ol", "mk-list");
    r.steps.forEach((s, i) => { if (s.id === "done") return; const li = el("li"), b = btn("", (s.state || "") + (i === r.at ? " now" : ""), () => mkGo(i)); b.append(el("i"), el("span", "", s.name)); b.title = s.state === "made" ? "Done. Press to change it" : s.state === "skip" ? "Left out. Press to make it after all" : ""; li.append(b); list.append(li); });
    const acts = el("div", "mk-acts"); acts.append(btn("Go on", "btn hot big", () => mkGo(r.at)), btn("Make something new", "btn big", () => { MK.run = null; mkKeep(); mkPage("kind"); })); page.append(list, acts);
  }
  const old = $(".mk-page:not(.gone)", box); if (old) { old.classList.add("gone"); old.inert = true; if (still.matches) old.remove(); else old.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(-26px) scale(.985)" }], { duration: 200, easing: "ease-in", fill: "forwards" }).finished.then(() => old.remove()).catch(() => old.remove()); }
  box.append(page); const late = old ? 90 : 60; spring(top, [{ opacity: 0, transform: "translateY(26px)" }, { opacity: 1, transform: "none" }], { ms: 700, delay: late }); $$(".mk-card, .mk-list li", page).forEach((n, i) => spring(n, [{ opacity: 0, transform: "translateY(34px) scale(.92)" }, { opacity: 1, transform: "none" }], { ms: 720, delay: late + 60 + i * 38 })); $$(".mk-acts, .mk-line, .mk-back", page).forEach(n => spring(n, [{ opacity: 0 }, { opacity: 1 }], { ms: 500, delay: late + 340 }));
  obSit(seat); if (old) obHop(.55);
}
function mkCard(name, about, icon, fn, tip = "") { const n = btn("", "mk-card", () => fn(n), tip); if (icon) n.innerHTML = `<svg viewBox="0 0 42 38" aria-hidden="true">${icon}</svg>`; n.append(el("b", "", name), el("small", "", about)); return n; }
/** The answer that was chosen lights up, the others step back, the orange has an opinion. */
async function mkChose(node, then, face) {
  if (MK.chose) return; MK.chose = true; obFeel(face, 1300); obHop(1); $$(".mk-card", node.parentNode).forEach(n => n.classList.add(n === node ? "yes" : "no")); await nap(still.matches ? 60 : 430); MK.chose = false; then();
}
/** Or in one's own words. */
function mkLine() {
  const f = el("form", "mk-line"), t = el("input"); f.autocomplete = "off"; t.placeholder = "Or say it your way: a dark trap beat with bells, in D minor"; t.ariaLabel = "What do you want to make?"; t.maxLength = 300; t.spellcheck = false; t.oninput = () => { obFeel(t.value ? "listen" : "ask"); go.disabled = !t.value.trim(); }; const go = btn("Make it", "btn hot", () => {}); go.type = "submit"; go.disabled = true;
  f.onsubmit = (e) => { e.preventDefault(); const said = t.value.trim(); if (!said) return; MK.pick = { said }; obFeel("glee", 1200); obHop(1); mkBegin({ said }); }; f.append(t, go); return f;
}
const mkTitle = () => { const r = MK.run, w = (r.what || "A song").replace(/^A /, "").replace(/^Something calm$/, "calm piece").replace(/^Film music$/, "film score").toLowerCase(); return `${/^[aeiou]/i.test(r.label) ? "An" : "A"} ${r.label} ${w}`; };
function mkOops(text) { obFeel("oops", 2200); toast(text, true); }

/** The first answers are given: an empty loop, the parts it needs, and off to the first one. */
async function mkBegin(pick, sure) {
  if (MK.busy) return; MK.pick = pick; if (!sure && (P.clips.length || P.patterns.some(hasNotes))) return mkPage("where");
  MK.busy = "begin"; let r; try { if (playing) stop(); await save(); r = await api("POST", "/make/begin", pick, { quiet: true }); await pullSong(); if (r.fresh) await sendTempo(r.tempo); } catch (e) { return mkOops(e.message); } finally { MK.busy = ""; }
  const steps = []; for (const s of r.steps) { if (s.role === "chords" && !r.feel) steps.push({ id: "feel", name: "Feeling" }); steps.push({ ...s, id: s.role }); }
  if (r.sings) steps.push({ id: "voice", name: "Voice", by: ["sing"] }); steps.push({ id: "long", name: "Length" }, { id: "mix", name: "Mix" }, { id: "done", name: "Done" });
  MK.run = { pattern: r.pattern, kind: r.kind, style: r.style, label: r.label, what: r.what, feel: r.feel, steps, at: 0, clips: [], shut: false }; mkGo(0);
}

// ── the pill ─────────────────────────────────────────────────────────────
/** What the pill says for a step: the question, a line about where you are, the answers. */
function mkSays(s) {
  const lower = (s.name || "").toLowerCase(), made = s.state === "made", again = s.hand ? ["Record again", () => mkRecord(s.by[0])] : null;
  if (MK.rec && !MK.rec.seen) return { q: "Getting ready", p: s.id === "voice" || MK.rec.by === "hum" ? "Your microphone and the music" : "The sound and the music", acts: [["Stop", () => mkRecDone(true)]] };
  if (MK.rec && ["reading", "placing"].includes(MK.rec.phase)) return { q: "Turning it into notes", p: "One moment", acts: [] };
  if (MK.rec) return { q: MK.rec.by === "sing" ? "Sing or rap" : MK.rec.by === "hum" ? `Hum the ${lower}` : MK.rec.by === "tap" ? "Tap the drums" : `Play the ${lower}`, p: MK.rec.by === "sing" ? "Over the loop. Headphones keep the music out of it" : MK.rec.by === "hum" ? "Stop when it's done: it becomes notes" : "It goes round, layer on layer. Space when you're done", acts: [["Done", () => mkRecDone(), "hot"], ["Throw away", () => mkRecDone(true)]] };
  if (MK.busy) return { q: MK.busy, p: "", acts: [] };
  switch (s.id) {
    case "drums": case "chords": case "low": case "tune": {
      const part = s.id === "drums";
      if (!made) return { q: part ? "First, the drums" : s.id === "chords" ? `Now the ${lower}` : s.id === "low" ? (/bass/i.test(s.name) ? `Something low: the ${lower}` : `Something low: ${/^\d/.test(s.name) ? "an" : "the"} ${lower}`) : `Next, ${/s$/.test(lower) ? "" : /^[aeiou]/.test(lower) ? "an " : "a "}${lower}`, p: "Shall I make it up, or do you want to?", acts: [["Make one for me", () => mkMake(), "hot"], ...s.by.map(b => [{ tap: "Tap it myself", play: "Play it myself", hum: "Hum it" }[b], () => mkRecord(b)]), ["Skip", () => mkSkip(), "text"]] };
      return { q: s.mine ? "Nice, now it's yours" : "Do you like it?", p: part ? `${s.beat ? s.beat + ". " : ""}Click the squares to change it` : `${s.label ? s.label + ". " : ""}Click to add a note, drag to move one`, acts: [["Keep it", () => mkNext(), "hot"], again || ["Another one", () => mkMake()], ["More", (e) => openMenu(e, [...(again ? [["Make one for me instead", () => mkMake()]] : s.by.map(b => [{ tap: "Tap it myself", play: "Play it myself", hum: "Hum it myself" }[b], () => mkRecord(b)])), ["Busier", () => mkChange("busier", "A bit busier")], ["Simpler", () => mkChange("simpler", "A bit simpler")], ["Another sound", () => mkChange("sound", "Another sound")], ["Louder", () => mkChange("louder", "Louder")], ["Quieter", () => mkChange("quieter", "Quieter")], ["Take it out", () => mkDrop(), "danger"]])]] };
    }
    case "feel": return { q: "How should it feel?", p: "This decides the chords", acts: MK.what ? MK.what.feels.map(f => [f.name, () => mkFeel(f.id), "chip" + (MK.run.feel === f.id ? " on" : "")]) : [] };
    case "voice": return made ? { q: "That's your voice in it", p: "Its panel here has reverb, echo and pitch", acts: [["Keep it", () => mkNext(), "hot"], ["Sing again", () => mkRecord("sing")], ["Take it out", () => mkDrop()]] } : { q: "Do you want to sing or rap on it?", p: "Your microphone, over the loop", acts: [["Record my voice", () => mkRecord("sing"), "hot"], ["No voice", () => mkSkip()]] };
    case "long": return made ? { q: `${mkClock(s.seconds)}, from start to end`, p: "Drag a block to move it, drag its edge for longer", acts: [["Keep it", () => mkNext(), "hot"], ["Another length", () => { s.state = "ask"; mkDraw(); }]] } : { q: MK.run.clips.length ? "Lay the song out again?" : "How long should it be?", p: MK.run.clips.length ? "Your loop has changed since. This takes the place of what I laid down" : "I'll lay your loop out as a song, with quiet and full parts", acts: [["A whole song", () => mkArrange("full"), "hot"], ["A short one", () => mkArrange("short")], ["Just the loop", () => mkArrange("loop")], ...(MK.run.clips.length ? [["Leave it", () => { s.state = "made"; mkNext(); }, "text"]] : [])] };
    case "mix": return made ? { q: MK.off ? "This is without the mix" : "Mixed. Every part has its place", p: "Each strip is one part: its fader is how loud it is", acts: [["Keep it", () => { if (MK.off) mkBefore(); mkNext(); }, "hot"], ...(MK.mixes ? [[MK.off ? "With the mix" : "Without the mix", () => mkBefore()]] : [])] } : { q: "Shall I mix it for you?", p: "I listen to every part and set how loud it is", acts: [["Mix it for me", () => mkMix(), "hot"], ["I'll do it myself", () => mkSkip()]] };
    default: return { q: "That's your song!", p: "All of it is yours to change, in any tab", acts: [["Export it", () => $("#export").click(), "hot"], ["Save it", () => saveSong()], ["Make another", () => { MK.run = null; mkKeep(); goView("make"); }]] };
  }
}
const mkClock = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
/** The pill as it should be now: there or not, and with which question. */
function mkPill() {
  const up = mkUp(), on = document.body.classList.contains("making"); if (view === "make") { if (MK.pill) mkFold(); return; }
  if (!up) { if (MK.pill) mkFold(true); else if (OB.seat && !OB.seat.closest("#mk-pill")) obSit(null); return; } if (!MK.what) { api("GET", "/make", undefined, { quiet: true }).then(w => { MK.what = w; mkDraw(); }).catch(quietly); }
  if (!MK.pill) {
    const n = MK.pill = el("section"); n.id = "mk-pill"; n.ariaLabel = "Make"; n.append(el("div", "mk-seat"), el("div", "mk-in"), btn("", "mk-x", () => mkShut(), "Put this away. The Make tab goes on with it")); $(".mk-x", n).ariaLabel = "Put this away"; $(".mk-x", n).innerHTML = '<svg viewBox="0 0 14 14"><path d="M3 3l8 8M11 3l-8 8"/></svg>'; document.body.append(n); MK.sig = "";
    if (!on) document.body.classList.add("making"); spring(n, [{ opacity: 0, transform: "translate(-50%, -30px) scale(.5, .7)" }, { opacity: 1, transform: "translate(-50%, 0)" }], { ms: 760, delay: 120 }); requestAnimationFrame(() => renderAll());
  }
  mkDraw(); obSit($(".mk-seat", MK.pill));
}
function mkFold(go) { const n = MK.pill; MK.pill = null; document.body.classList.remove("making"); n.inert = true; if (go) obSit(null); if (still.matches) n.remove(); else n.animate([{ opacity: 1, transform: "translate(-50%, 0)" }, { opacity: 0, transform: "translate(-50%, -24px) scale(.8, .7)" }], { duration: 230, easing: "ease-in", fill: "forwards" }).finished.then(() => n.remove()).catch(() => n.remove()); if (view !== "make") requestAnimationFrame(() => renderAll()); }
function mkShut() { if (MK.rec) mkRecDone(true); MK.run.shut = true; mkKeep(); mkPill(); toast("The Make tab goes on with this when you want to"); $('#views [data-view="make"]') && squash($('#views [data-view="make"]')); }
function mkDraw() {
  const n = MK.pill, s = mkStep(); if (!n || !s) return; const says = mkSays(s), sig = JSON.stringify([MK.run.at, says.q, MK.note || says.p, says.acts.map(a => a[0] + (a[2] || ""))]); mkFace(s); if (sig === MK.sig) return; MK.sig = sig;
  const box = $(".mk-in", n), was = n.offsetWidth, txt = el("div", "mk-txt"), acts = el("div", "mk-acts"), dots = el("div", "mk-dots"), chips = says.acts.some(a => /chip/.test(a[2] || "")); txt.setAttribute("aria-live", "polite"); txt.append(el("b", "", says.q), el("small", "", MK.note || says.p)); if (MK.note) { const note = MK.note; setTimeout(() => { if (MK.note === note) MK.note = ""; }, 5000); }
  for (const [label, fn, cls] of says.acts) acts.append(btn(label, cls === "text" ? "text" : cls && /chip/.test(cls) ? "mk-" + cls : "btn" + (cls === "hot" ? " hot" : ""), fn)); if (MK.busy) acts.append(farBar(null, "bar mk-wait"));
  MK.run.steps.forEach((x, i) => { if (x.id === "done") return; const d = btn("", (x.state || "") + (i === MK.run.at ? " now" : ""), () => !MK.busy && !MK.rec && mkGo(i), x.name); d.ariaLabel = x.name; dots.append(d); }); n.classList.toggle("chips", chips); box.replaceChildren(txt, acts, dots);
  OB.moving = performance.now() + 900; if (still.matches) return; const to = n.offsetWidth; if (was && Math.abs(was - to) > 4) spring(n, [{ width: was + "px" }, { width: to + "px" }], { ms: 560 }); spring(txt, [{ opacity: 0, transform: "translateY(12px)" }, { opacity: 1, transform: "none" }], { ms: 520 }); [...acts.children].forEach((b, i) => { if (b.tagName === "BUTTON") spring(b, [{ opacity: 0, transform: "translateY(12px) scale(.85)" }, { opacity: 1, transform: "none" }], { ms: 540, delay: 50 + i * 34 }); });
}
function mkFace(s) { obFeel(MK.rec ? (MK.rec.by === "sing" ? "sing" : "listen") : MK.busy ? "think" : s.id === "done" ? "glee" : s.state === "made" ? "happy" : "ask"); }

// ── from step to step ────────────────────────────────────────────────────
async function mkGo(i) {
  const r = MK.run; if (!r || MK.busy || MK.rec) return; if (!mkPat()) { MK.run = null; mkKeep(); if (view === "make") mkPage("kind"); else mkPill(); return toast("That loop isn't in this song any more"); }
  MK.note = ""; r.at = Math.max(0, Math.min(r.steps.length - 1, i)); r.shut = false; const s = mkStep(); if (s.state === "made" && s.channels && !s.channels.some(c => mkPat().rows[c] || (mkPat().roll || {})[c] || (mkPat().notes || {})[c])) s.state = "ask"; mkKeep(); sel = r.pattern;
  if (!["voice"].includes(s.id) || s.state === "made") await mkShow(s); else { crKeep(r.pattern); if (view !== "create") goView("create"); }
  mkPill(); if (s.id === "done") { obSpin(); obCheer(40); obFeel("glee"); if (MK.run.clips.length) mkHear(); } else if (["feel", "drums", "chords", "low", "tune"].includes(s.id)) mkPlay();
}
/** On to the next question; with the song laid out already, to the next one that is still open. */
const mkNext = () => { const r = MK.run; let i = r.at + 1; if (r.clips.length) while (i < r.steps.length - 1 && ["made", "skip"].includes(r.steps[i].state)) i++; obHop(.8); obFeel("glee", 700); mkGo(i); };
/** A part has changed after the song was laid out: that is asked again. */
function mkStale() { const r = MK.run, s = r.steps.find(x => x.id === "long"); if (r.clips.length && s.state === "made") { s.state = "ask"; mkKeep(); } }
function mkSkip() { mkStep().state = "skip"; obFeel("calm"); mkGo(MK.run.at + 1); }
/** Go to where the step lives, and light up what it made. */
async function mkShow(s) {
  const r = MK.run, v = MK_VIEW[s.id], ch = s.channels || [];
  if (ch.some(c => !CH.some(x => x.index === c))) await loadChannels(); if (v === "roll" && ch.length) await nxShow({ show: { view: "roll", pattern: r.pattern, ch: ch[0] } }); else if (!shows(v)) { goView(v); await nap(still.matches ? 20 : 260); }
  if (v === "rack") { renderAll(); await nap(30); nxGlow(ch.map(c => $(`#rows .row[data-ch="${c}"]`))); } if (v === "create") crKeep(r.pattern);
}
/** The loop goes round while you choose. */
async function mkPlay() {
  const p = mkPat(); if (!p || !hasNotes(p)) return; sel = p.id; if (playing && mode === "pattern" && MK.plays === p.id) return; await save(); await api("POST", "/transport/play", { mode: "pattern", pattern: p.id, start: 0 }, { quiet: true }).catch(quietly); mode = "pattern"; heardPat = MK.plays = p.id; $("#patsong").ariaChecked = "false"; renderAll();
}
/** The whole song, from its first bar. */
async function mkHear() { const c = P.clips.filter(x => MK.run.clips.includes(x.id)); if (!c.length) return; if (playing) stop(); MK.plays = ""; mode = "song"; paused = null; startBar = Math.floor(Math.min(...c.map(x => x.start))); $("#stage").scrollLeft = Math.max(0, startBar * barPx - 60); renderAll(); await play(); }
/** Something takes a moment: the orange thinks, and nothing else can be pressed. */
async function mkWork(says, fn) {
  if (MK.busy) return false; MK.busy = says; mkDraw(); const t = performance.now(); let ok = true;
  try { await save(); await fn(); await pullSong(); await loadChannels(); } catch (e) { ok = false; MK.note = e.message; }
  await nap(Math.max(0, (still.matches ? 0 : 520) - (performance.now() - t))); MK.busy = ""; if (!ok) { obFeel("oops", 2200); obHop(.4); } mkKeep(); return ok;
}
async function mkMake() {
  const s = mkStep(), r = MK.run, again = s.state === "made"; let out;
  const ok = await mkWork(again ? "Another one, then" : s.id === "drums" ? "Putting a beat together" : `Writing the ${s.name.toLowerCase()}`, async () => { out = await api("POST", "/make/part", { pattern: r.pattern, style: r.style, part: s.part, feel: r.feel, ...(again && s.id !== "drums" && s.channels ? { channel: s.channels[0] } : {}), ...(s.beat ? { not: s.beat } : {}) }, { quiet: true }); });
  if (MK.run !== r) return; if (ok) await mkMade(s, { channels: out.channels, label: out.label, beat: out.beat || "", hand: false }); mkDraw();
}
async function mkMade(s, more) {
  Object.assign(s, more, { state: "made", mine: false }); mkStale(); mkKeep(); obFeel("glee", 1100); obHop(1); const from = OB.box && !OB.box.hidden && OB.box.getBoundingClientRect(); await mkShow(s); mkPill(); mkPlay();
  const ch = s.channels || [], c = (P.rack[ch[0]] || {}).color || "#ff8a3d", to = $(`#rows .row[data-ch="${ch[0]}"]`); if (from && from.width && view === "rack" && to) flyInto({ from: new DOMRect(from.left + from.width / 2 - 46, from.top + from.height / 2 - 14, 92, 28), color: c, label: "" }, to, 560); else obCheer(18);
}
async function mkChange(how, says) { const s = mkStep(), r = MK.run; const ok = await mkWork(says, () => api("POST", "/create/change", { pattern: r.pattern, do: how, channels: s.channels }, { quiet: true })); if (ok) { mkStale(); obFeel("happy", 900); obHop(.7); await mkShow(s); mkPlay(); } mkDraw(); }
async function mkDrop() { const s = mkStep(), r = MK.run; if (await mkWork("Out it goes", () => api("POST", "/create/change", { pattern: r.pattern, do: "remove", channels: s.channels }, { quiet: true }))) { Object.assign(s, { state: "ask", channels: null, beat: "", label: "" }); mkStale(); } mkKeep(); mkDraw(); }
function mkFeel(id) { const r = MK.run, s = mkStep(); r.feel = id; s.state = "made"; mkKeep(); obFeel(MK_FACE[id] || "happy", 1700); obHop(.9); const on = $$(".mk-chip", MK.pill).find(b => b.textContent === MK.what.feels.find(f => f.id === id).name); if (on) on.classList.add("on"); setTimeout(() => { if (MK.run === r && mkStep() === s) mkGo(r.at + 1); }, still.matches ? 60 : 620); }
async function mkArrange(long) {
  const s = mkStep(), r = MK.run; let out; if (playing) stop(); MK.plays = "";
  const ok = await mkWork("Laying it out as a song", async () => { out = await api("POST", "/make/arrange", { pattern: r.pattern, kind: r.kind, long, steps: r.steps.map(s => ({ id: s.id, channels: s.channels || [] })), instead: r.clips }, { quiet: true }); }); if (!ok) return mkDraw();
  r.clips = out.clips; Object.assign(s, { state: "made", seconds: out.seconds }); mkKeep(); obFeel("wow", 1500); obHop(1.1); if (!shows("playlist")) goView("playlist"); mkDraw(); landClips(out.clips); obCheer(24); mkHear();
}
const mkDesk = () => JSON.stringify([P.mixer, P.rack]);  // everything a mix is
async function mkMix() {
  const s = mkStep(), r = MK.run; if (playing) stop(); if (!shows("mixer")) goView("mixer"); MK.busy = "Listening to every part"; mkDraw(); const before = mkDesk(); MIXING = false; await finishMix(); for (let i = 0; i < 1200 && MIXING; i++) await nap(150); await nap(500); MK.busy = "";
  if (MK.run !== r) return; const after = mkDesk(); if (after !== before) { MK.mixes = [before, after]; MK.off = false; s.state = "made"; obFeel("glee", 1200); obHop(1); obCheer(20); mkHear(); } else MK.note = "Nothing has changed. Try it again, or go on without"; mkKeep(); mkDraw();
}
/** The mix off and on again, to hear what it did. */
function mkBefore() { const m = MK.mixes; if (!m) return; MK.off = !MK.off; edit(() => { [P.mixer, P.rack] = JSON.parse(m[MK.off ? 0 : 1]); }); if (view === "mixer") loadMixer(); squash($(".mk-seat", MK.pill)); mkDraw(); }

// ── recording it yourself, with the Create tab's recorders ───────────────
async function mkRecord(by) {
  const s = mkStep(), r = MK.run; if (MK.busy || MK.rec) return; if (s.channels && s.channels.length && s.state === "made") { if (!await mkWork("Making room", () => api("POST", "/create/change", { pattern: r.pattern, do: "remove", channels: s.channels }, { quiet: true }))) return mkDraw(); s.state = "ask"; s.channels = null; }
  const p = mkPat(), had = new Set([...Object.keys(p.rows || {}), ...Object.keys(p.roll || {})].map(Number)); MK.rec = { by, s, had, seen: false, t: performance.now() }; crKeep(r.pattern); mkDraw(); if (view !== "create") { goView("create"); await nap(still.matches ? 60 : 480); } if (!MK.rec) return; mkPill();
  if (by === "sing") sgStart({}); else if (by === "hum") crHumStart({ part: s.part, label: s.name, hints: [] }); else piStart({ part: s.part, hints: [] }); clearInterval(MK.watch); MK.watch = setInterval(mkWatch, 140);
}
function mkRecDone(away) { if (MK.rec) MK.rec.away = !!away; if (CR.phase === "playing") piDone(away); else if (CR.phase === "singing") away ? sgCancel() : sgDone(); else if (CR.phase === "humming" || CR.phase === "waiting") { if (away && SG.on) sgCancel(); else away ? crHumCancel() : crHumDone(); } else if (CR.phase === "idle") MK.rec && (MK.rec.seen = true); }
/** Until the recorder listens, keys that are played already do nothing, rather than what they do elsewhere. */
addEventListener("keydown", (e) => { if (MK.rec && !MK.rec.seen && !e.ctrlKey && !e.metaKey && !e.altKey && e.key.length === 1 && !/INPUT|TEXTAREA/.test(e.target.tagName)) { e.preventDefault(); e.stopImmediatePropagation(); } }, true);
/** Over when the recorder is: whatever is new in the loop is the part. */
async function mkWatch() {
  const x = MK.rec; if (!x) return clearInterval(MK.watch); if (CR.phase !== "idle") { if (!x.seen || x.phase !== CR.phase) { x.seen = true; x.phase = CR.phase; mkDraw(); } return; } if (!x.seen && performance.now() - x.t < 20000) return; clearInterval(MK.watch); if (PI.busy) await PI.busy;
  const fresh = () => { const p = mkPat(); return p ? [...new Set([...Object.keys(p.rows || {}), ...Object.keys(p.roll || {})].map(Number))].filter(c => !x.had.has(c)) : []; }, bad = () => $("#cr-say").classList.contains("bad");
  let now = fresh(); for (let i = 0; i < 60 && !now.length && !x.away && !bad(); i++) { await nap(100); now = fresh(); } if (MK.rec !== x) return; MK.rec = null; if (!mkPat()) return mkPill();
  if (!now.length) { const why = bad() ? $("#cr-say b").textContent : ""; if (view === "create" && x.s.id !== "voice") await mkShow(x.s); if (!x.away) { obFeel("oops", 1800); MK.note = why || "Nothing came in. Try again, or I'll make one"; } MK.sig = ""; mkPill(); mkPlay(); return; }
  await mkMade(x.s, { channels: now, hand: true, beat: "", label: (P.rack[now[0]] || {}).name || "" });
}
/** You changed something by hand: that is the best answer. */
function mkEdited() { const s = mkUp() && !MK.busy && !MK.rec && mkStep(); if (!s || s.mine || s.state !== "made" || !s.channels || !["rack", "roll"].includes(view)) return; s.mine = true; mkStale(); obFeel("glee", 1000); obHop(.8); mkDraw(); }
/** Another song was opened, or the loop is gone: so is the pill. */
function mkSong() { if (MK.pill && !mkGoing()) { MK.rec = null; clearInterval(MK.watch); mkPill(); } else if (view === "make" && MK.stage === "run" && !mkGoing() && !MK.busy) mkPage("kind"); }
