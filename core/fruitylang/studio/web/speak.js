// Create talks: the Speak button at the top right.
//
// Switched on, Create greets you, says what an order did and what makes sense next, answers, and
// plays short examples, without and then with where that teaches. What to say comes from the daemon
// (studio/speaking.py), offline. The voice is one that Windows has on this computer, through the
// page's own speechSynthesis: only voices that work without the internet, never one from a cloud.
// Without such a voice it is all still there as text.
//
// While it talks the ears are held, so Create never hears itself, and music steps back. It is quiet
// at once when you click, type, press the microphone or leave, and it never talks over a take.
// Orders still run through crDo, as they do with Speak off.
"use strict";

const SPK = { on: localStorage.spkOn === "on", turn: 0, busy: false, mem: {}, voice: null, rate: +localStorage.spkRate || 1, next: localStorage.spkNext !== "off", last: null, utter: null, src: null, node: null, sounds: new Map(), held: false, hushed: 0, level: 0, raf: 0, watch: 0, did: null, didT: 0, lets: 0, claude: null, plays: [], chain: Promise.resolve() };
const SPK_KEEP = 14, SPK_REST = 420;  // examples kept; ms after an order before it is spoken about
const spkSilent = () => !!localStorage.djSilent;
const spkTalks = () => typeof speechSynthesis !== "undefined";
/** Is anything being recorded, sung, hummed or played in? Then not a word. */
const spkTake = () => RC.phase !== "idle" || HUM.on || SG.on || PI.on || LS.on || CR.phase !== "idle";

// ── the voice ────────────────────────────────────────────────────────────
/** The English voices on this computer, the best first. A voice of a cloud says so: localService is false. */
function spkVoices() {
  if (!spkTalks()) return []; const mine = navigator.language || "en-US", seen = new Set();
  const good = (v) => (/natural|neural/i.test(v.name) ? 8 : 0) + (v.lang.replace("_", "-") === mine ? 4 : 0) + (/zira|hazel|susan|catherine|heera|aria|jenny|sonia|libby|linda/i.test(v.name) ? 2 : /mark|george|james|ryan|guy/i.test(v.name) ? 1 : 0) - (/desktop/i.test(v.name) ? 1 : 0);
  return speechSynthesis.getVoices().filter(v => v.localService && /^en\b/i.test(v.lang)).sort((a, b) => good(b) - good(a)).filter(v => { const n = spkName(v) + v.lang; return !seen.has(n) && seen.add(n); });
}
const spkName = (v) => v.name.replace(/^Microsoft /, "").replace(/ Desktop/, "").replace(/ - .*$/, "").replace(/ \(.*\)$/, "");
function spkPick() { const some = spkVoices(); SPK.voice = some.find(v => v.voiceURI === localStorage.spkVoice) || some[0] || null; return SPK.voice; }
/** The list of voices arrives a moment after the page. */
function spkReady() {
  if (!spkTalks() || spkPick()) return Promise.resolve(SPK.voice);
  return new Promise((done) => { let t = 0; const end = () => { clearTimeout(t); speechSynthesis.removeEventListener("voiceschanged", see); done(spkPick()); }, see = () => spkPick() && end(); speechSynthesis.addEventListener("voiceschanged", see); t = setTimeout(end, 1500); });
}
/** One sentence. True when it was said to its end. A voice that never starts or stops is not waited for. */
function spkUtter(text, turn) {
  return new Promise((done) => {
    const u = SPK.utter = new SpeechSynthesisUtterance(text), long = 2500 + text.length * 130 / SPK.rate; let t = 0, over = false;
    const end = (ok) => { if (over) return; over = true; clearTimeout(t); u.onstart = u.onend = u.onerror = u.onboundary = null; done(ok); };
    u.voice = SPK.voice; u.lang = SPK.voice.lang; u.rate = SPK.rate; u.volume = spkSilent() ? 0 : 1;
    u.onstart = () => { clearTimeout(t); t = setTimeout(() => { speechSynthesis.cancel(); end(true); }, long); }; u.onend = () => end(true);
    u.onboundary = () => { SPK.level = .55 + Math.random() * .45; };
    u.onerror = (e) => { if (e.error === "not-allowed") SPK.barred = true; end(false); };
    t = setTimeout(() => { speechSynthesis.cancel(); end(false); }, 4000); if (turn !== SPK.turn) return end(false);
    speechSynthesis.resume(); speechSynthesis.speak(u);
  });
}

// ── room for it: the ears held, the music back ───────────────────────────
/** The microphone doesn't listen while something is said. Whoever hums or sings holds the ears by themselves. */
async function spkHold() { clearTimeout(SPK.lets); if (SPK.held || !CR.ears.on) return; SPK.held = true; await api("POST", "/create/ears", { hum: true }, { quiet: true }).catch(quietly); }
function spkLetGo(soon = 320) {
  clearTimeout(SPK.lets); if (!SPK.held) return;
  SPK.lets = setTimeout(() => { if (SPK.busy) return; SPK.held = false; if (!spkTake()) api("POST", "/create/ears", { hum: false }, { quiet: true }).catch(quietly); }, soon);
}
/** The music steps back, and comes up again by itself if this page ever forgets it. */
function spkDuck(to) { if (to === 1 ? !SPK.ducked : !(playing || jamStaged())) return; SPK.ducked = to !== 1; api("POST", "/create/talk", { do: "duck", to }, { quiet: true }).catch(quietly); }

/** Quiet, now. */
function spkHush() {
  SPK.turn++; clearTimeout(SPK.didT); SPK.did = null; if (!SPK.busy) return SPK.turn; SPK.busy = false; SPK.hushed = performance.now();
  if (spkTalks()) speechSynthesis.cancel(); spkCut(); spkDuck(1); spkLetGo(); spkLit(-1); spkMark(); return SPK.turn;
}
function spkCut() { const s = SPK.src; SPK.src = null; if (!s) return; s.onended = null; try { SPK.node.gain.setTargetAtTime(0, RC.ctx.currentTime, .012); s.stop(RC.ctx.currentTime + .06); } catch { /* it was over */ } if (s.done) s.done(); }

// ── examples ─────────────────────────────────────────────────────────────
function spkSound(p) {
  const key = `${p.play}#${p.take}`; let got = SPK.sounds.get(key); if (got) { SPK.sounds.delete(key); SPK.sounds.set(key, got); return got; }
  got = fetch(`/api/v1/create/talk/sound?${new URLSearchParams({ id: p.play, take: p.take })}`, { headers: { "X-Fruity-Token": TOKEN } }).then(r => { if (!r.ok) throw new Error("That example can't be played"); return r.arrayBuffer(); }).then(b => ctx().decodeAudioData(b));
  got.catch(() => SPK.sounds.delete(key)); SPK.sounds.set(key, got); while (SPK.sounds.size > SPK_KEEP) SPK.sounds.delete(SPK.sounds.keys().next().value); return got;
}
async function spkPlay(p, turn) {
  let buf; try { buf = await spkSound(p); } catch (e) { if (turn === SPK.turn) toast(e.message, true); return false; } if (turn !== SPK.turn) return false;
  const c = ctx(), src = c.createBufferSource(), g = SPK.node = c.createGain(), eye = c.createAnalyser(); src.buffer = buf; g.gain.value = spkSilent() ? 0 : 1; eye.fftSize = 512; src.connect(eye); src.connect(g).connect(c.destination); SPK.src = src; SPK.eye = eye; spkDuck(0); spkLit(SPK.plays.findIndex(x => x.play === p.play && x.take === p.take), buf.duration);
  return new Promise((done) => { src.done = () => done(false); src.onended = () => { if (SPK.src === src) SPK.src = null; done(true); }; src.start(c.currentTime + .03); }).finally(() => { if (SPK.eye === eye) SPK.eye = null; if (turn === SPK.turn) spkLit(-1); });
}
/** The takes as buttons under the caption: which one plays, and to hear one again. */
function spkTakes(s, plays) {
  SPK.plays = plays || []; if (!SPK.plays.length) return; const row = el("div", "spk-takes"); row.setAttribute("role", "group"); row.setAttribute("aria-label", "Examples");
  SPK.plays.forEach((p) => { const b = btn("", "", () => spkRun([p])); b.innerHTML = '<svg viewBox="0 0 12 12" aria-hidden="true"><path d="M3 1.8v8.4L10 6z"/></svg><span></span><i></i>'; $("span", b).textContent = p.label; b.title = `Hear “${p.label}” again`; row.append(b); });
  ($(".kn-more", s) || $("b", s)).after(row); if (!still.matches) spring(row, [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { ms: 480, delay: 120 });
}
function spkLit(at, secs = 0) { $$("#cr-say .spk-takes button").forEach((b, n) => { b.classList.toggle("on", n === at); b.ariaPressed = n === at; const i = $("i", b); i.getAnimations().forEach(a => a.cancel()); if (n === at && secs) i.animate([{ transform: "scaleX(0)" }, { transform: "scaleX(1)" }], { duration: secs * 1000, fill: "forwards" }); }); }

// ── saying it ────────────────────────────────────────────────────────────
/** What a turn says and plays, in order. A newer turn, or a click, ends it. */
async function spkRun(script) {
  if (!script.length || !CR.on) return; const turn = spkHush(); if (spkTake()) return;
  for (const p of script) if (p.play) spkSound(p).catch(quietly);
  const can = script.some(x => x.say) && await spkReady(); if (turn !== SPK.turn || !CR.on) return;
  if (script.some(x => x.say) && !can) spkNone(); if (!can && !script.some(x => x.play)) return;
  SPK.busy = true; spkMark(); spkLook(); await spkHold(); if (turn !== SPK.turn) return; spkDuck(.3);
  clearInterval(SPK.watch); let n = 0; SPK.watch = setInterval(() => { if (!SPK.busy) return clearInterval(SPK.watch); if (spkTake() || !CR.on) spkHush(); else if (++n % 20 === 0) { stWake(); if (SPK.ducked) spkDuck(SPK.src ? 0 : .3); } }, 150);
  await new Promise(r => setTimeout(r, 90)); // a voice that was just cut off needs a breath
  for (const x of script) {
    if (turn !== SPK.turn) return; if (x.play) { await spkPlay(x, turn); if (turn === SPK.turn) spkDuck(.3); } else if (can && !SPK.barred) await spkUtter(x.aloud, turn);
  }
  if (turn !== SPK.turn) return; SPK.barred = false; SPK.busy = false; spkDuck(1); spkLetGo(); spkMark();
}
function spkNone() { if (localStorage.spkTold) return; localStorage.spkTold = "1"; toast("Windows has no English voice on this computer, so I answer in writing. You can add one in Windows: Time and language, Speech"); }

/** A small line that lives while it speaks, above the caption: nothing moves out of its way. */
function spkLook() {
  const s = $("#cr-say"); if (!s || SPK.raf) return; let cv = $(".spk-wave", s); if (!cv) { cv = el("canvas", "spk-wave"); cv.ariaHidden = "true"; s.prepend(cv); }
  const w = 148, h = 20, d = Math.min(2, devicePixelRatio || 1); cv.width = w * d; cv.height = h * d; const g = cv.getContext("2d"), wave = new Uint8Array(256); let seen = 0;
  const frame = (t) => {
    if (!SPK.busy && seen < .02 || !cv.isConnected) { SPK.raf = 0; cv.remove(); return; } let v = 0;
    if (SPK.busy && SPK.eye) { SPK.eye.getByteTimeDomainData(wave); for (const x of wave) v = Math.max(v, Math.abs(x - 128) / 90); v = Math.min(1, v); } else if (SPK.busy && spkTalks() && speechSynthesis.speaking) { SPK.level += (.38 - SPK.level) * .06; v = SPK.level * (.72 + .28 * Math.sin(t / 61)); }
    seen += (v - seen) * .22; g.setTransform(d, 0, 0, d, 0, 0); g.clearRect(0, 0, w, h); g.lineCap = "round"; g.lineWidth = 2.4;
    for (let i = 0; i < 15; i++) { const near = 1 - Math.abs(i - 7) / 8.5, y = still.matches ? 3 : 1.2 + (h / 2 - 2.4) * seen * near * (.45 + .55 * Math.abs(Math.sin(t / 170 + i * 1.7))); g.strokeStyle = `rgba(255, ${Math.round(138 + 70 * near)}, ${Math.round(61 + 80 * near)}, ${.25 + .75 * near * Math.min(1, seen * 2 + .2)})`; g.beginPath(); g.moveTo(10 + i * 9.15, h / 2 - y); g.lineTo(10 + i * 9.15, h / 2 + y); g.stroke(); }
    SPK.raf = requestAnimationFrame(frame);
  }; SPK.raf = requestAnimationFrame(frame);
}

// ── a turn ───────────────────────────────────────────────────────────────
const spkAsk = (body) => api("POST", "/create/talk", { ...knWhere(), mem: SPK.mem, ...body }, { quiet: true });
/** What was said or typed, while Speak is on. False: it is an order, for the usual way. */
async function spkTurn(text, more = {}) {
  const turn = spkHush(), at = knWhere(), small = `“${text}”`; let r; try { await save(); r = await spkAsk({ do: "say", text, ...more }); } catch (e) { if (!more.always) return false; crSay(e.message, small, [], true); return true; }
  if (!CR.on || turn !== SPK.turn) return true; if (r.mem) SPK.mem = r.mem;
  if (r.pass) { if (!r.instead) return false; crTyped(r.text, true); return true; }
  await spkShow(r, small, at); return true;
}
async function spkShow(r, small, at = knWhere()) {
  if (r.mem) SPK.mem = r.mem; if (r.off) return spkSwitch(false, r.text);
  if (r.repeat) { if (SPK.last) spkRun(SPK.last); return; }
  if (r.rate) spkRate(SPK.rate * (r.rate < 0 ? .85 : 1.18));
  if (r.made) await spkMade(r.made); if (r.changed) await pullSong().catch(quietly);
  if (r.text) { knTell(r.text, small, (r.acts || []).map(a => [a.label, () => spkAct(a, at)])); spkTakes($("#cr-say"), r.plays); stWake(); }
  if (r.script?.length) { SPK.last = r.script; spkRun(r.script); }
}
function spkAct(a, at) {
  if (a.talk) return spkTurn(a.talk, { always: true }); if (a.claude) return spkClaude(a.claude);
  if (a.say) return knDo(a.say, at); if (!knHere(at)) return knMoved(at, [["Do it here", () => spkAct(a, knWhere())]]);
  spkHush(); return save().then(() => spkAsk(a.use ? { do: "use", use: a.use } : { do: "fix", fix: a.fix, label: a.label })).then(r => spkShow(r, a.label)).catch(e => crSay(e.message, a.label, [], true));
}
/** An example that is in the loop now. */
async function spkMade(m) {
  if (PM.on) pmGo("loop", "", true); crKeep(m.pattern); for (const a of m.added) { crKind(a.channel, a.part); CR.born[a.channel] = performance.now(); } if (m.added.length) CR.last = { part: m.added.at(-1).part, ch: m.added.at(-1).channel };
  await crPulled(); if (m.tempo) await sendTempo(m.tempo); crLoop(true);
}
/** After an order (crDo) or a hum: say what the caption says it did, and what makes sense next. */
function spkDid(cmd, bare) {
  if (!SPK.on || !CR.on) return; const was = SPK.did ? SPK.did.what : []; clearTimeout(SPK.didT); SPK.did = { what: [...was, cmd.do] };
  if (bare) return; SPK.didT = setTimeout(async () => {
    const s = $("#cr-say"), what = SPK.did ? SPK.did.what : []; SPK.did = null; if (!s || spkTake()) return; const said = $("b", s).textContent, turn = SPK.turn; let r;
    if (MN.ask) { r = await spkAsk({ do: "aloud", text: said }).catch(quietly); if (r && turn === SPK.turn && MN.ask) spkRun(r.script); return; }  // it wants to know which one
    try { r = await spkAsk({ do: "did", what, said, bad: s.classList.contains("bad"), guide: SPK.next }); } catch { return; }
    if (turn !== SPK.turn || !CR.on || $("b", s).textContent !== said) return; SPK.mem = r.mem || SPK.mem;
    if (r.hint) { const at = knWhere(), p = el("div", "kn-more"); p.append(el("p", "spk-hint", r.hint)); s.querySelectorAll(".kn-quip").forEach(n => n.remove()); ($(".kn-more", s) || $("b", s)).after(p); const box = $(".cr-acts", s); for (const a of r.acts) { const b = btn(a.label, "text", () => spkAct(a, at)); b.classList.add("spk-do"); box.append(b); } if (!still.matches) spring(p, [{ opacity: 0, transform: "translateY(5px)" }, { opacity: 1, transform: "none" }], { ms: 480 }); stWake(); }
    if (r.script?.length) { SPK.last = r.script; spkRun(r.script); }
  }, SPK_REST);
}
/** Words from the ears, in the order they came. An order runs as it always does. */
function spkHeard(e) {
  SPK.chain = SPK.chain.then(async () => { if (!CR.on) return; if (SPK.on && e.text && await spkTurn(e.text)) return; if (e.command) return crDo(e.command, e.text); if (e.live) { $("#cr-say small").textContent = `“${e.text}”`; return; } if (e.text) crSay("Didn't catch that", `“${e.text}”`, crIdeas()); }).catch(quietly);
}

// ── Claude, only when its button is pressed ──────────────────────────────
async function spkClaude(question) {
  if (busy) return crSay("Claude is busy with something else", "Try again in a moment"); SPK.claude = question; crSay("Asking Claude", `“${question}”`);
  try { const r = await api("POST", "/assistant", { prompt: `Answer this question about music in two to four short, plain sentences. Only answer: don't change anything in the song. The question: ${question}`, focus: "", section: "playlist", model: "fast" }, { quiet: true }); if (r.instant) spkClaudeSaid(r); } catch (e) { SPK.claude = null; crSay(e.message, `“${question}”`, [], true); }
}
async function spkClaudeSaid(r) {
  const q = SPK.claude; SPK.claude = null; const n = r.changed ? r.changed.patterns.length + r.changed.clips.length + r.changed.removed : 0; if (n || !CR.on) { setBusy(false); return finished(r); }
  const text = String(r.text || "").replace(/[*_`#]/g, "").trim(); knTell(text, `Claude, about “${q}”`, []); let said = null; try { said = await spkAsk({ do: "aloud", text }); } catch { return; } SPK.last = said.script; spkRun(said.script);
}
{ const was = onAssistant; onAssistant = (e) => { if (!SPK.claude) return was(e); if (e.phase === "start") return setBusy(true); if (e.phase === "step") return; setBusy(false); if (e.phase === "done") return spkClaudeSaid(e); const q = SPK.claude; SPK.claude = null; crSay(e.message || "Claude didn't answer", `“${q}”`, [["Try again", () => spkClaude(q)]], true); }; }

// ── the button, and its small panel ──────────────────────────────────────
function spkButton() {
  const b = btn("", "spk-go", () => spkSwitch(!SPK.on)), more = btn("", "h3d-more spk-more", () => spkPanel(more), "The voice, and how fast it talks"); b.id = "cr-speak"; more.ariaLabel = "Voice settings"; more.innerHTML = '<svg viewBox="0 0 12 12"><path d="M2.5 4.5 6 8l3.5-3.5"/></svg>';
  b.innerHTML = '<svg viewBox="0 0 24 24"><path d="M4 11v2M8 8v8M12 5v14M16 8v8M20 11v2"/></svg><span>Speak</span>'; return [b, more];
}
function spkMark() { const b = $("#cr-speak"); if (!b) return; b.ariaPressed = SPK.on; b.classList.toggle("is-on", SPK.on); b.classList.toggle("now", SPK.busy); b.title = SPK.on ? "Create talks with you. Click to turn its voice off" : "Create talks with you: it answers, plays examples and helps you build a song"; $("#cr-say")?.setAttribute("aria-live", SPK.on ? "off" : "polite"); }
function spkSwitch(on, text = "") {
  spkHush(); SPK.on = on; localStorage.spkOn = on ? "on" : "off"; spkMark(); if (!on) { SPK.mem = {}; return crSay(text || "Quiet now. Press Speak when you want me back", ""); } knHide(); ctx(); return spkHello();
}
async function spkHello() { sessionStorage.spkHi = "1"; try { spkShow(await spkAsk({ do: "hello" }), ""); } catch (e) { crSay(e.message, "", [], true); } }
/** Create is opened: a greeting, once each time the app is started. */
function spkEnter() { spkMark(); if (SPK.on && !sessionStorage.spkHi) setTimeout(() => { if (CR.on && SPK.on && !spkTake() && !sessionStorage.spkHi) spkHello(); }, 700); }
function spkLeave() { spkHush(); SPK.held = false; }
/** The microphone was pressed while Create talked: it is your turn, so the ears stay on. */
const spkMic = () => CR.ears.on && performance.now() - SPK.hushed < 500;
function spkRate(v) { SPK.rate = Math.max(.6, Math.min(1.8, Math.round(v * 20) / 20)); localStorage.spkRate = SPK.rate; }
async function spkPanel(from) {
  await spkReady(); const some = spkVoices(), row = (name, ...nodes) => { const d = el("div", "bk-row"), l = el("div"); d.append(el("small", "", name)); l.append(...nodes); d.append(l); return d; };
  const try_ = () => spkRun([{ say: "", aloud: "This is how I sound. Shall we make something?" }]);
  const names = some.map((v) => { const where = v.lang.split(/[-_]/)[1] || "", b = btn(`${spkName(v)}${where && where !== "US" ? ` (${where})` : ""}`, "bk-b", () => { SPK.voice = v; localStorage.spkVoice = v.voiceURI; names.forEach(n => { n.classList.toggle("on", n === b); n.ariaPressed = n === b; }); try_(); }); b.ariaPressed = v === SPK.voice; b.classList.toggle("on", v === SPK.voice); return b; });
  const l = el("label", "bk-dial"), i = el("input"); i.type = "range"; i.min = .6; i.max = 1.8; i.step = .05; i.value = SPK.rate; i.oninput = () => spkRate(+i.value); i.onchange = try_; l.append(el("span", "", "Speed"), i);
  const next = btn("Suggest the next step", "bk-b", () => { SPK.next = !SPK.next; localStorage.spkNext = SPK.next ? "on" : "off"; next.ariaPressed = SPK.next; next.classList.toggle("on", SPK.next); }, "After something is added, say what could come next"); next.ariaPressed = SPK.next; next.classList.toggle("on", SPK.next);
  const low = el("div", "bk-low"); low.append(next, btn("Hear it", "bk-b", try_));
  openPop(from, [some.length ? row("Voice", ...names) : el("p", "spk-none", "Windows has no English voice on this computer, so I answer in writing. You can add one in Windows: Settings, Time and language, Speech."), ...(some.length ? [l] : []), low], "bk-pop spk-pop");
}
addEventListener("pointerdown", (e) => { if (SPK.busy && CR.on && e.target.closest?.("#create, #top")) spkHush(); }, true);
addEventListener("keydown", (e) => { if (SPK.busy && CR.on && !["Shift", "Control", "Alt", "Meta", "Tab"].includes(e.key) && !e.target.closest?.("#pop")) spkHush(); }, true);
addEventListener("pagehide", () => { if (spkTalks()) speechSynthesis.cancel(); });
