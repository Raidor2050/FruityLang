// Hear yourself: the microphone goes into a mixer track, and you hear it with that track's effects while
// you add and turn them. Right-click a track of the mixer.
//
// The sound never comes through this page: the engine plays it (api /mixer/mic), so it is as quick as
// the sound card allows, and it never ends up in a song or an export. The page only switches it, says
// what it does, and shows that a microphone is open: on its track, and at the top on every tab.
"use strict";

const HM = { track: null, state: "off", level: 0, ms: 0, gain: 0, mic: "", name: "", why: "", mics: null, lamp: null, seat: null, x: 0, v: 0, aim: 0, raf: 0, t: 0, last: 0, turn: 0, asking: 0, miss: 0, mine: false, face: null };
const HM_ICON = '<svg viewBox="0 0 16 16"><rect x="5.8" y="1.5" width="4.4" height="7.8" rx="2.2"/><path d="M3.3 7.5a4.7 4.7 0 0 0 9.4 0M8 12.2v2.3"/></svg>';
/** Why nothing is heard, for when the engine doesn't say it itself, and what the button under it does. */
const HM_BAD = {
  howl: ["It began to howl, so it was switched off: the microphone heard your speakers. Put headphones on", "Switch it on again"], moved: ["The sound went to other speakers, so it was switched off. Check your headphones", "Switch it on again"], none: ["No microphone found. Plug one in", "Try again"],
  denied: ["Windows is keeping the microphone from FruityLang", "Open Windows settings"], lost: ["The microphone stopped. Is it still plugged in, or is another program using it?", "Try again"],
};
const hmLive = () => HM.state === "opening" || HM.state === "on";  // the microphone is open. After a howl or a fault it is closed, and its track says why
const hmTrack = (i = HM.track) => (MX.find(m => m.index === i) || {}).name || (i ? `Insert ${i}` : "Master");
const hmSays = () => HM.why || (HM_BAD[HM.state] || [""])[0];
const hmOpen = () => !!HM.face && !$("#pop").hidden && $("#pop").classList.contains("hm-pop");
const hmSeen = () => !!HM.lamp && HM.lamp.isConnected && shows("mixer") && !document.hidden;

// ── the menu, on and off ─────────────────────────────────────────────────
/** The line in a mixer track's menu. */
const hmRow = (i) => (hmLive() && HM.track === i ? ["Stop hearing my microphone", () => hmStop()] : ["Hear my microphone here", () => hmStart(i)]);
/** The same for whatever part of a mixer track is under the mouse: its fader and lights have menus of their own. */
const hmUnder = (e) => { const s = e.target.closest?.("#strips .strip"); return s ? [hmRow(+s.dataset.insert)] : []; };
/** The microphone chosen in Record or Settings, by its name: the page's own ids mean nothing to the engine. */
async function hmName() {
  const id = localStorage.mic, d = id && (await ioDevices("audioinput")).find(x => x.deviceId === id); return d && d.label ? ioTidy(d.label) : localStorage.hmMic || "";
}
/** Only the last answer counts, and nothing that was asked before it. */
async function hmPost(b) {
  const n = ++HM.turn; HM.asking++; if (b.on) HM.mine = true; let r; try { r = await api("POST", "/mixer/mic", b); } catch { r = null; } finally { HM.asking--; }
  if (n !== HM.turn) return false; if (!r) { if (!await hmAsk("", true) && HM.state === "opening") hmTake({}, true); return false; } hmTake(r, true); return true;
}
async function hmStart(i) {
  if (!localStorage.hmKnow) return hmHint(i); await save(); if (HM.state === "on") { if (await hmPost({ on: true, track: i }) && HM.state === "on") toast(`You hear yourself on ${hmTrack()} now`); return; }
  const mic = await hmName(), gain = +(localStorage.hmGain ?? MS.gain); hmTake({ on: true, track: i, state: "opening", mic, gain }, true);
  if (!await hmPost({ on: true, track: i, mic, gain })) return; if (hmLive()) toast(`Your microphone is on ${hmTrack()}. Every effect you add there is heard at once`); else if (HM.state === "off") toast(HM.why || "The microphone didn't start", true);
}
async function hmStop(quiet) { if (await hmPost({ on: false }) && !quiet) toast("Your microphone is off"); }
/** Said until someone has said that they know: through speakers it howls. */
function hmHint(i) {
  const go = btn("My headphones are on", "btn hot big", () => { localStorage.hmKnow = "1"; closePop(); hmStart(i); }), at = $(`#strips .strip[data-insert="${i}"] > input`) || $("#sys");
  openPop(at, [el("h3", "", "Put headphones on first"), el("p", "", "You hear yourself with this track's effects, as you add them. Through speakers the microphone hears itself, and it howls."), go], "hm-hint"); go.focus({ preventScroll: true });
}
/** Another microphone was chosen, here, in Record or in Settings: one choice for all of them. */
function hmFollow(name = "") { if (name) localStorage.hmMic = name; else delete localStorage.hmMic; if (hmLive()) hmPost({ mic: name }).catch(quietly); }

// ── what the engine says ─────────────────────────────────────────────────
async function hmAsk(more = "", mine) {
  const n = HM.turn; try { const r = await api("GET", "/mixer/mic" + more, undefined, { quiet: true }); HM.miss = 0; if (n === HM.turn && !HM.asking) hmTake(r, mine); else if (r.mics) HM.mics = r.mics; return true; } catch { if (hmLive() && !HM.asking && LIVE && LIVE.readyState !== 1 && ++HM.miss > 3) hmTake({}); return false; }  // asked again. FruityLang itself is gone: its microphone went with it
}
/** News by itself. While an answer is on its way, that one tells it all. */
const hmNews = (e) => { if (!HM.asking) { HM.turn++; hmTake(e); } };
/** News, or an answer (`mine`: to something done here). */
function hmTake(r, mine) {
  const was = HM.state, at = HM.track, open = hmLive(); for (const k of ["track", "level", "ms", "gain", "mic", "name", "mics"]) if (r[k] !== undefined && r[k] !== null) HM[k] = r[k];
  HM.why = r.why || ""; HM.state = r.state && (r.on || HM_BAD[r.state]) ? r.state : "off"; if (HM.state === "off") { HM.level = HM.ms = 0; HM.mine = false; }
  const db = 20 * Math.log10(Math.max(HM.level || 0, 1e-5)), to = Math.max(0, Math.min(1, 1 + db / 54)); HM.aim = to > HM.aim ? to : HM.aim + (to - HM.aim) * .4;
  if (hmLive() && RC.monitor) { RC.monitor = false; hearMe(); }  // Record's own way of hearing yourself: never both
  if (HM.state !== was || HM.track !== at) {
    if (HM.state === "off" ? open && !mine : HM_BAD[HM.state] && HM.state !== was) toast(HM.state === "off" ? HM.why || "Your microphone is off" : hmSays(), HM.state !== "off");
    hmSeat(); hmSign(); if (hmOpen()) { if (HM.state === "off") closePop(); else hmPanel(true); }
  } else hmTell();
  hmBeat();
}
/** While it is open the level is asked for: often when it can be seen, now and then when it can't. */
function hmBeat() {
  clearTimeout(HM.t); if (!hmLive()) return; if (!HM.raf && hmSeen() && !still.matches) { HM.last = performance.now(); HM.raf = requestAnimationFrame(hmFrame); }
  HM.t = setTimeout(async () => { if (!HM.asking) await hmAsk(); hmCover(); hmBeat(); }, hmSeen() || (hmOpen() && !document.hidden) ? 120 : 900);
}

// ── the lamp on its track ────────────────────────────────────────────────
/** The tracks are drawn anew all the time; the lamp is always the same one and only takes its seat again. */
function hmSeat() {
  if (!HM.lamp) { HM.lamp = btn("", "hm-lamp", () => hmPanel()); HM.lamp.innerHTML = "<i></i>" + HM_ICON; }
  const l = HM.lamp, to = HM.state === "off" ? null : $(`#strips .strip[data-insert="${HM.track}"] .lights`); if (!to) { l.remove(); if (HM.state === "off") HM.seat = null; return; }
  if (l.parentNode !== to) to.append(l); l.dataset.state = HM.state; l.title = HM_BAD[HM.state] ? hmSays() : `Your microphone is on ${hmTrack()}. Click for its level and delay`; l.ariaLabel = l.title;
  if (HM.seat !== HM.track) { HM.seat = HM.track; spring(l, [{ scale: 0, rotate: "-50deg" }, { scale: 1, rotate: "0deg" }], { ms: 640 }); } if (still.matches) hmGlow(HM.state === "on" ? .5 : 0); hmBeat();
}
const hmGlow = (x) => { const g = HM.lamp.firstChild.style; g.transform = `scale(${(1 + x * .8).toFixed(3)})`; g.opacity = (.12 + x * .6).toFixed(3); };
/** It breathes with the voice: the level is where a spring wants to go, so it never jumps. */
function hmFrame(now) {
  const dt = Math.min(.04, (now - HM.last) / 1000); HM.last = now; if (!hmLive() || !hmSeen() || still.matches) { HM.raf = HM.x = HM.v = 0; hmGlow(still.matches && HM.state === "on" ? .5 : 0); return; }
  const to = HM.state === "on" ? HM.aim : HM.state === "opening" ? .3 + .25 * Math.sin(now / 260) : 0; HM.v += ((to - HM.x) * 150 - HM.v * 20) * dt; HM.x += HM.v * dt; hmGlow(Math.max(0, HM.x)); HM.raf = requestAnimationFrame(hmFrame);
}

// ── the sign at the top, on every tab ────────────────────────────────────
function hmSign() {
  const b = $("#hm-sign"), on = hmLive(), came = on && b.hidden; b.hidden = !on; b.dataset.state = HM.state; b.title = `Your microphone is on, on ${hmTrack()}. Click to switch it off`; b.ariaLabel = b.title; b.onclick = () => hmStop(); hmCover();
  if (came) spring(b, [{ scale: 0 }, { scale: 1 }], { ms: 560 });
}
/** Something lies over the top bar, a song's page or the start screen: then the sign stands in the corner. */
function hmCover() {
  const b = $("#hm-sign"); if (b.hidden) return; const r = $("#sys i").getBoundingClientRect(), x = r.left + r.width / 2, top = r.width ? document.elementFromPoint(x, r.top + r.height / 2) : null, over = !!r.width && !!top && !top.closest("#top, #menu, #pop, #toast, #job, #hm-sign");
  if (over === b.classList.contains("over")) return; b.classList.toggle("over", over); if (over) document.body.append(b); else $("#sys").before(b);
}

// ── its panel ────────────────────────────────────────────────────────────
function hmPanel(again) {
  const p = $("#pop"), bad = HM_BAD[HM.state], out = [el("h3", "", `You, on ${hmTrack()}`)], acts = el("div", "ms-acts"), f = HM.face = {};
  if (bad) out.push(el("p", "hm-bad", hmSays()));
  else {
    const level = el("div", "ms-level"), lamp = el("div", "ms-lamp"); f.bar = el("i"); f.lamp = lamp; f.said = el("b"); lamp.append(el("s"), f.bar); level.append(lamp, f.said);
    const row = el("div", "ms-row"), gain = el("input"), says = el("small"), show = () => { gain.style.setProperty("--p", (+gain.value + 24) / 48); says.textContent = `${gain.value > 0 ? "+" : ""}${gain.value} dB`; }; let t = 0;
    Object.assign(gain, { type: "range", min: -24, max: 24, step: 1, value: Math.round(HM.gain), ariaLabel: "Input level", title: "How loud the microphone goes into the track. Double-click to put it back" }); show();
    gain.oninput = () => { show(); localStorage.hmGain = gain.value; if (!t) t = setTimeout(() => { t = 0; hmPost({ gain: +gain.value }); }, 70); }; gain.ondblclick = () => { gain.value = 0; gain.oninput(); }; row.append(el("span", "", "Input level"), gain, says);
    f.late = el("p", "ms-why"); out.push(level, row);
  }
  const mic = el("div", "ms-row"), pick = f.pick = el("select", "rename"); pick.ariaLabel = "Microphone"; pick.onkeydown = (e) => e.stopPropagation(); pick.onchange = () => hmChoose(pick.value).catch(quietly); mic.append(el("span", "", "Microphone"), pick); hmMics(); out.push(mic);
  if (f.late) out.push(f.late, el("p", "ms-why", "Wear headphones, or it howls. Bluetooth ones add a delay of their own."));
  const tune = !bad && hmPitch(); if (tune) out.push(tune);
  if (bad) acts.append(btn(bad[1], "btn hot", () => (HM.state === "denied" ? api("POST", "/system/mic_settings").catch(quietly) : hmStart(HM.track))), HM.state === "denied" ? btn("Try again", "btn", () => hmStart(HM.track)) : btn("Leave it off", "btn", () => { closePop(); hmStop(true); })); else acts.append(btn("Add an effect", "btn hot", () => pickEffect({ currentTarget: hmSeen() ? HM.lamp : $("#hm-sign") }, HM.track), "You hear it on your voice at once"), btn("Stop", "btn", () => { closePop(); hmStop(); }, "Stop hearing yourself"));
  out.push(acts);
  if (again) p.replaceChildren(...out); else { openPop(HM.lamp, out, "mic-pop hm-pop"); hmAsk("?list=1").then(hmMics); } hmTell();
}
/** Pitch is made for this: offered as long as the track doesn't have it. */
function hmPitch() {
  const q = LY.list.find(x => x.id === "pitch"), on = Object.values((P.mixer[HM.track] || {}).effects || {}); if (!q || !q.presets.length || on.some(x => x && (lyOf(x.preset) || [{}])[0].id === "pitch")) return null;
  const b = btn("", "hm-pitch", () => { closePop(); addEffect(HM.track, `${q.name}: ${q.presets[0].name}`); }, "Put it on this track"); b.append(el("b", "", "Add Pitch"), el("span", "", "It puts your voice on the note")); return b;
}
function hmMics() {
  const pick = HM.face && HM.face.pick; if (!pick || document.activeElement === pick) return; const all = (HM.mics || []).filter(m => m.id), now = all.find(m => m.id === HM.mic || m.name === HM.mic), off = HM.mic && !now;
  pick.replaceChildren(new Option("Windows' own choice", ""), ...all.map(m => new Option(m.name, m.id))); if (off) pick.append(new Option(HM.name || HM.mic, HM.mic)); pick.value = now ? now.id : off ? HM.mic : "";
}
async function hmChoose(id) {
  const m = (HM.mics || []).find(x => x.id === id), name = m ? m.name : "", own = name && ioMatch(name, await ioDevices("audioinput")); HM.face.pick.blur();
  if (own || !name) await ioIn(own || "", name); else hmFollow(name);  // the page knows it too: recordings use it from now on
}
/** What moves while the panel is open: the level and the delay. */
function hmTell() {
  const f = HM.face; if (!hmOpen() || !f.bar) return; const db = 20 * Math.log10(Math.max(HM.level || 0, 1e-5)), ms = Math.round(HM.ms || 0), hot = db > -1;
  f.bar.style.transform = `scaleX(${Math.max(0, Math.min(1, 1 + db / 60)).toFixed(3)})`; f.lamp.classList.toggle("hot", hot); const said = HM.state === "opening" ? "Opening" : db < -70 ? "Silent" : `${Math.round(db)} dB`; if (f.said.textContent !== said) f.said.textContent = said; f.said.title = hot ? "Too loud: turn it down" : "";
  const late = HM.state === "opening" ? "Switching your microphone on" : (ms < 1 ? "" : ms <= 25 ? `About ${ms} ms: you won't notice the delay.` : `About ${ms} ms: you may hear yourself late. Effects with a long wait on this track or on the master cause it.`) + (HM.why ? ` ${HM.why}` : "");
  if (f.late.textContent !== late) f.late.textContent = late;
}

/** A closed page can't show that a microphone is open: it goes off with the one that opened it. Another window that
 *  only shows it may close; after the very last one the daemon switches it off (api_v1.py `left`). */
addEventListener("pagehide", () => { if (HM.mine && HM.state !== "off") fetch("/api/v1/mixer/mic", { method: "POST", keepalive: true, headers: { "X-Fruity-Token": TOKEN, "Content-Type": "application/json" }, body: '{"on":false}' }).catch(quietly); });
document.addEventListener("visibilitychange", () => { if (!document.hidden) hmBeat(); });
