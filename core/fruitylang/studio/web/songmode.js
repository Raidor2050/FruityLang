// Create's other screen: the whole main playlist.
//
// "Now on the main playlist" and the tunnel falls away behind it: every track and clip of the song
// comes flying in, and what you say is about the song from then on, without naming it: "move the
// drums to bar 9", "swap the verse and the drop", "mute the bass in the chorus". Clips spring from
// where they were to where they go. "Now on the loop" and the tunnel comes back. Two buttons at the
// top do the same. The daemon's ears and parser are told which screen it is (orders.py).
"use strict";

const PM = { on: false, t0: -1e9, moved: -1e9, raf: 0, cells: [], rows: [], hot: new Set(), bars: 8, seen: "", hover: null, wait: 0, going: 0 };
const PM_SIDE = 124, PM_TOP = 42, PM_IN = 560, PM_MOVE = 760;
/** Out past the mark and back: how everything here arrives. */
const pmBack = (t) => (t <= 0 ? 0 : t >= 1 ? 1 : 1 + 2.6 * Math.pow(t - 1, 3) + 1.6 * Math.pow(t - 1, 2));
// what only the loop can do: asked for here, the loop's screen comes first, so you see it happen
const PM_LOOP = new Set(["whole", "voice", "playin", "add", "again", "become", "next", "vary", "section", "goto", "playall", "sections", "sounds", "sound", "tune", "clear", "craft", "mine"]);

function pmBuild() {
  if ($("#cr-song")) return; const box = el("section"); box.id = "cr-song"; box.hidden = true; box.setAttribute("aria-label", "The main playlist");
  box.innerHTML = '<div class="pm-card"><header><b>Main playlist</b><span></span><i></i></header><canvas></canvas><p>Nothing here yet. Say “send the loop here”, or press the button</p></div>';
  $("#cr-tunnel").after(box); const cv = $("canvas", box);
  const at = (e) => { const r = cv.getBoundingClientRect(); return { x: e.clientX - r.left, y: e.clientY - r.top, bar: Math.max(0, Math.min(PM.bars - .01, (e.clientX - r.left - PM_SIDE) / (cv.clientWidth - PM_SIDE - 8) * PM.bars)) }; };
  cv.onpointermove = (e) => { const p = at(e); PM.hover = p; const c = pmHit(p); cv.title = c ? `${c.name}: bar ${Math.floor(c.b.x) + 1}. Click to play from here, double-click to open it` : p.x > PM_SIDE ? `Play from bar ${Math.floor(p.bar) + 1}` : ""; pmRun(); };
  cv.onpointerleave = () => { PM.hover = null; pmRun(); };
  cv.onclick = (e) => { const p = at(e); clearTimeout(PM.wait); if (p.x < PM_SIDE || !P.clips.length) return; PM.wait = setTimeout(() => mnPlay(Math.floor(p.bar)).then(pmRun), 230); };
  cv.ondblclick = (e) => { clearTimeout(PM.wait); const c = pmHit(at(e)); mnShow(c ? [c.id] : [], Math.floor(at(e).bar)); };
  const tabs = el("div"); tabs.id = "cr-screens"; tabs.setAttribute("role", "tablist"); tabs.setAttribute("aria-label", "What you are working on");
  for (const [k, n] of [["loop", "Loop"], ["main", "Main playlist"]]) { const b = btn(n, "", () => crDo({ do: "screen", what: k }), k === "main" ? "Or say “now on the main playlist”" : "Or say “now on the loop”"); b.dataset.to = k; b.setAttribute("role", "tab"); tabs.append(b); }
  tabs.append(el("i")); $("#create").append(tabs); pmTabs();
  new ResizeObserver(() => pmRun()).observe(box);
}
function pmTabs() {
  const box = $("#cr-screens"); if (!box) return; const now = $(`[data-to=${PM.on ? "main" : "loop"}]`, box), i = $("i", box); for (const b of $$("button", box)) { b.setAttribute("aria-selected", b === now); b.classList.toggle("on", b === now); }
  i.style.width = now.offsetWidth + "px"; i.style.transform = `translateX(${now.offsetLeft}px)`;
  const d = $("#cr-done"); d.textContent = PM.on ? "Back to the loop" : "Send to main playlist"; d.title = PM.on ? "Or say “now on the loop”" : "Put everything on the main playlist: the drums on one track, each tune on its own"; if (PM.on) d.disabled = false; else crFacts();
}
/** Which screen: with everything that flies. */
function pmGo(to, small = "", quiet = false) {
  pmBuild(); const on = to === "main", box = $("#create"), song = $("#cr-song"), tun = $("#cr-tunnel"), turn = ++PM.going;
  if (on === PM.on) return quiet || crSay(on ? "This is the main playlist" : "This is the loop", small, on ? pmIdeas() : crIdeas());
  PM.on = on; box.dataset.screen = to; api("POST", "/create/ears", { screen: to }, { quiet: true }).catch(quietly); if (!ST.first) { ST.first = true; stGo("open"); } stWishes(false); stWake();
  if (on) {
    mnClose(); if (crLooping() || jamStaged()) stop(); CR.staged = CR.playingMine = false; song.hidden = false; for (const a of song.getAnimations({ subtree: true })) a.cancel(); pmCells(new Map(), []); PM.t0 = performance.now(); PM.moved = -1e9;
    if (!still.matches) { spring($(".pm-card", song), [{ opacity: 0, transform: "translateY(78%) rotateX(52deg) scale(.62)" }, { opacity: 1, transform: "none" }], { ms: 1250 }); spring(tun, [{ transform: "none", opacity: 1 }, { transform: "scale(1.5) rotate(-2.5deg)", opacity: .3 }], { ms: 1100 }); }
    pmRun();
  } else {
    if (mnPlaying()) stop(); cancelAnimationFrame(PM.raf); PM.raf = 0; const done = () => { if (turn === PM.going && !PM.on) song.hidden = true; };
    if (still.matches) done(); else { const a = $(".pm-card", song).animate([{ opacity: 1, transform: "none" }, { opacity: 1, transform: "translateY(-3%) scale(1.025)", offset: .25 }, { opacity: 0, transform: "translateY(86%) rotateX(46deg) scale(.6)" }], { duration: 560, easing: "cubic-bezier(.5, 0, .75, .4)", fill: "forwards" }); a.onfinish = () => { done(); a.cancel(); }; spring(tun, [{ transform: "scale(1.5) rotate(-2.5deg)", opacity: .3 }, { transform: "none", opacity: 1 }], { ms: 1250, delay: 140 }); spring($("#cr-jam"), [{ opacity: 0, transform: "translateY(70px) scale(.9)" }, { opacity: 1, transform: "none" }], { ms: 1000, delay: 260 }); }
    for (const pt of crModel()?.parts || []) CR.born[pt.ch] = performance.now() + 240;
  }
  pmTabs(); if (!still.matches) spring($("#cr-screens"), [{ transform: "translateX(-50%) scale(.86, 1.16)" }, { transform: "translateX(-50%)" }], { ms: 800 });
  $("#cr-text").placeholder = pmHint(); return quiet || crSay(on ? "Main playlist" : crPat() ? "Back on the loop" : "The loop", small, on ? pmIdeas() : crIdeas());
}
const pmHint = () => (PM.on ? "Say what to do with the song" : "Say or type what to make");
const pmIdeas = () => (P.clips.length ? [["“Play it”", "play"], ...((P.sections || []).length > 1 ? [[`“Loop the ${P.sections[1].name.toLowerCase()}”`, `loop the ${P.sections[1].name}`]] : []), ["“Mute the drums from bar 1 to 4”", "mute the drums from bar 1 to 4"], ["“Now on the loop”", "now on the loop"]] : [["“Send the loop here”", "send this loop to the main playlist"], ["“Now on the loop”", "now on the loop"]]).map(([t, s]) => [t, () => crTyped(s)]);

/** The song as it is; `before`: where its clips were, so they can travel. */
function pmCells(before, ids) {
  const after = mnShot(), was = [...before.values()], n = performance.now(); PM.hot = new Set(ids); PM.cells = [];
  const infos = new Map([...P.clips, ...(P.automation || []), ...(P.outside || [])].map(c => [c.id || `${c.name}@${c.start}`, c]));
  for (const [id, b] of after) { const c = infos.get(id) || {}, p = c.pattern && pat(c.pattern), near = before.get(id) || was.find(w => w.c === b.c && w.x <= b.x + .01 && w.x + w.w >= b.x + b.w - .01) || was.find(w => w.c === b.c); PM.cells.push({ id, b, a: near || (before.size ? { ...b, y: b.y - 1.2, on: 0 } : b), fresh: before.size && !before.has(id), name: (p && p.name) || c.name || "Automation", notes: pmNotes(c, p) }); }
  for (const [id, a] of before) if (!after.has(id)) PM.cells.push({ id, a, b: { ...a, on: 0, y: a.y + .6 }, name: "", notes: null, gone: true });
  PM.rows = [...new Set(PM.cells.filter(c => !c.gone).map(c => Math.floor(c.b.y)))].sort((x, y) => x - y); PM.bars = Math.max(8, ...PM.cells.filter(c => !c.gone).map(c => c.b.x + c.b.w)); if (before.size) PM.moved = n; PM.seen = pmSig();
  const box = $("#cr-song"); box.classList.toggle("bare", !P.clips.length && !after.size); $("header span", box).textContent = P.clips.length ? [`${songLen()} bars`, `${PM.rows.length} ${PM.rows.length === 1 ? "track" : "tracks"}`, P.key || "", `${Math.round(+$("#bpm").value || P.tempo || 120)} BPM`].filter(Boolean).join("  ·  ") : "Empty";
}
const pmSig = () => JSON.stringify([P.clips, (P.automation || []).length, P.lanes, P.sections, P.key]);
/** A clip's notes as [place, height] from 0 to 1, for the picture inside it. */
function pmNotes(c, p) {
  if (!p) return null; const out = [], steps = p.bars * STEPS; let lo = 127, hi = 0; const all = [];
  for (const [ch, row] of Object.entries(p.rows || {})) row.forEach((v, i) => { if (v > 0) all.push([i, 1, (p.notes || {})[ch]?.[i] || 36 + (+ch % 12) * 4]); });
  for (const roll of Object.values(p.roll || {})) for (const [s, len, n] of roll) all.push([s, len, n]);
  for (const [, , n] of all) { lo = Math.min(lo, n); hi = Math.max(hi, n); } for (const [s, len, n] of all.slice(0, 160)) out.push([s / steps, len / steps, hi > lo ? 1 - (n - lo) / (hi - lo) : .5]); return { bars: p.bars, all: out };
}
/** After a change: everything travels to where it is now. */
function pmMove(before, ids) { if (PM.on) { pmCells(before, ids); pmRun(); } }
function pmRun() { if (PM.raf || !PM.on || !CR.on) return; PM.raf = requestAnimationFrame(function step() { PM.raf = 0; if (!PM.on || !CR.on) return; const n = performance.now(); if (PM.seen !== pmSig()) { pmCells(new Map(PM.cells.filter(c => !c.gone).map(c => [c.id, c.b])), []); } pmDraw(n); if (mnPlaying() || n - PM.t0 < 2600 || n - PM.moved < PM_MOVE + 900 || n < MN.until) PM.raf = requestAnimationFrame(step); }); }
const pmRow = (y) => { const i = Math.max(0, Math.floor(y)), at = PM.rows.indexOf(i), near = at < 0 ? PM.rows.findIndex(r => r > i) : at; return (near < 0 ? PM.rows.length : near) + (y - i); };
const pmSize = (H) => Math.max(9, Math.min(58, (H - PM_TOP - 6) / Math.max(1, PM.rows.length)));
function pmHit(p) { const cv = $("#cr-song canvas"), h = pmSize(cv.clientHeight), row = PM.rows[Math.floor((p.y - PM_TOP) / h)]; return p.x < PM_SIDE ? null : PM.cells.find(c => !c.gone && Math.floor(c.b.y) === row && p.bar >= c.b.x && p.bar < c.b.x + c.b.w); }
function pmDraw(n) {
  const cv = $("#cr-song canvas"); if (!cv || !cv.clientWidth) return; const dpr = Math.min(2, devicePixelRatio || 1), W = cv.clientWidth, H = cv.clientHeight; if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  const g = cv.getContext("2d"), px = (W - PM_SIDE - 8) / PM.bars, X = (b) => PM_SIDE + b * px, h = pmSize(H), calm = still.matches, came = calm ? 1e9 : n - PM.t0, went = calm ? 1 : Math.min(1, (n - PM.moved) / PM_MOVE), e = pmBack(went), glow = Math.max(0, 1 - Math.max(0, n - PM.moved - PM_MOVE) / 900), low = PM_TOP + PM.rows.length * h, runs = mnPlaying(), at = runs ? bar + frac : -1, font = getComputedStyle(cv).fontFamily;
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); g.textBaseline = "middle";
  // the bars, and the parts of the song over them
  const every = [1, 2, 4, 8, 16, 32, 64].find(k => k * px >= 38) || 128; g.font = `11px ${font}`;
  for (let b = 0; b < PM.bars; b += every) { g.fillStyle = "#ffffff10"; g.fillRect(Math.round(X(b)), PM_TOP - 6, 1, low - PM_TOP + 6); g.fillStyle = "#8d8577"; g.fillText(b + 1, X(b) + 4, PM_TOP - 12); }
  (P.sections || []).forEach((s, i) => { const k = pmBack((came - 260 - i * 70) / 520), x = X(s.start) + 1, w = Math.max(3, s.bars * px - 3), c = bkColor(i, ["#ff8a3d", "#ffb347", "#ff6f91", "#8fb4ff", "#3ddc84"][i % 5]); if (k <= 0) return; g.globalAlpha = Math.min(1, k); g.fillStyle = c + "26"; g.beginPath(); g.roundRect(x, 2 - (1 - k) * 22, w, 19, 6); g.fill(); g.fillStyle = c; g.save(); g.clip(); g.font = `600 11.5px ${font}`; g.fillText(s.name, x + 7, 12 - (1 - k) * 22); g.restore(); g.fillStyle = c + "0a"; g.fillRect(x, PM_TOP, w, low - PM_TOP); g.globalAlpha = 1; });
  // the tracks
  PM.rows.forEach((y, i) => { const l = (P.lanes || [])[y] || {}, k = pmBack((came - 120 - i * 38) / 520); if (i % 2 === 0) { g.fillStyle = "#ffffff06"; g.fillRect(0, PM_TOP + i * h, W, h); } g.save(); g.beginPath(); g.rect(0, 0, PM_SIDE - 10, H); g.clip(); g.globalAlpha = Math.max(0, Math.min(1, k)); g.fillStyle = l.mute ? "#5d564c" : "#d6cdbd"; g.font = `${Math.min(12.5, Math.max(9, h * .62))}px ${font}`; if (h > 10 || i % 2 === 0) g.fillText(l.name || `Track ${y + 1}`, 4 - (1 - k) * 40, PM_TOP + i * h + h / 2 + .5); g.restore(); });
  // the clips: they drop in from the start of the song to its end, and travel when they are moved
  const order = [...PM.cells].sort((p, q) => PM.hot.has(p.id) - PM.hot.has(q.id)); g.save(); g.beginPath(); g.rect(PM_SIDE - 2, 0, W, H); g.clip();
  for (const c of order) {
    const { a, b } = c, wait = 180 + b.x / PM.bars * 620 + pmRow(b.y) * 26, k = calm ? 1 : Math.min(1.2, pmBack((came - wait) / PM_IN)); if (k <= 0) continue; const on = a.on + (b.on - a.on) * Math.min(1, went * 1.6); if (on < .012) continue;
    const hot = PM.hot.has(c.id) ? glow : 0, now = runs && at >= b.x && at < b.x + b.w && !c.gone, over = PM.hover && !c.gone && pmHit(PM.hover) === c, x = X(a.x + (b.x - a.x) * e), w = Math.max(2.5, (a.w + (b.w - a.w) * e) * px - 1.6), y = PM_TOP + (pmRow(a.y) + (pmRow(b.y) - pmRow(a.y)) * e) * h + 1.2 - (1 - k) * 90, hh = h - 2.4, lift = went < 1 && (a.x !== b.x || a.y !== b.y) ? Math.sin(Math.PI * went) * .16 : 0;
    g.save(); g.translate(x + w / 2, y + hh / 2); g.scale(1 + lift + (over ? .012 : 0), (k < 1 ? .55 + .45 * k : 2 - k) + lift + (over ? .06 : 0)); g.translate(-w / 2, -hh / 2); g.globalAlpha = Math.min(1, k) * on * (b.auto ? .45 : 1);
    g.shadowColor = b.c; g.shadowBlur = hot * 22 + (now ? 12 : 0) + lift * 90; g.fillStyle = b.c; g.beginPath(); g.roundRect(0, 0, w, hh, Math.min(6, hh / 3)); g.globalAlpha *= now ? .95 : over ? .85 : .66 + hot * .3; g.fill(); g.shadowBlur = 0;
    if (c.notes && hh > 9 && w > 8) { g.clip(); g.fillStyle = "#0008"; const one = c.notes.bars * px; for (let o = 0; o < w; o += one) { for (const [s, l, q] of c.notes.all) { const nx = o + s * one; if (nx > w) continue; g.fillRect(nx, (hh > 22 ? 12 : 2) + q * (hh - (hh > 22 ? 16 : 5)), Math.max(1, l * one - .6), Math.max(1, hh / 15)); } if (one < 6) break; } if (hh > 22 && w > 34) { g.fillStyle = "#0b0a08d0"; g.font = `600 10.5px ${font}`; g.fillText(c.name, 6, 8); } }
    if (hot > .02) { g.globalAlpha = hot; g.strokeStyle = "#fff"; g.lineWidth = 1.5; g.beginPath(); g.roundRect(.7, .7, w - 1.4, hh - 1.4, Math.min(6, hh / 3)); g.stroke(); } g.restore();
  }
  g.globalAlpha = 1; if (PM.hover && PM.hover.x > PM_SIDE && !runs) { g.fillStyle = "#ffffff30"; g.fillRect(X(Math.floor(PM.hover.bar)), PM_TOP - 6, 1, low - PM_TOP + 6); }
  if (runs) { const x = X(at), t = g.createLinearGradient(x - 60, 0, x, 0); t.addColorStop(0, "#fff0"); t.addColorStop(1, "#ffffff2e"); g.fillStyle = t; g.fillRect(x - 60, PM_TOP - 6, 60, low - PM_TOP + 6); g.fillStyle = "#fff"; g.shadowColor = "#fff"; g.shadowBlur = 12; g.fillRect(x - 1, PM_TOP - 8, 2, low - PM_TOP + 8); g.shadowBlur = 0; }
  g.restore();
}
/** The play button and Space, here: the song, from where it was or from its start. */
function pmPlay() { if (mnPlaying()) { stop(); crFacts(); pmRun(); return; } if (!P.clips.length) return crSay("There's nothing on the main playlist yet", "", pmIdeas()); mnPlay(0).then(pmRun); }

// ── presets, words of your own, later ────────────────────────────────────
/** Presets to press: "show me the pad sounds". Each plays at once, on the part it is for. */
async function pmSounds(cmd, small) {
  const m = crModel(), parts = m ? m.parts.filter(pt => !pt.drum && !pt.voice) : [], mine = (k) => parts.filter(pt => crKindOf(pt.ch) === k).at(-1);
  if (cmd.what === "?") { const some = cmd.part ? parts.filter(pt => crKindOf(pt.ch) === cmd.part) : parts; return crSay(some.length ? some.map(pt => `${pt.name}: ${crSoundName((P.rack[pt.ch] || {}).sound || "") || "its own"}`).join("  ·  ") : "No such part in the loop", small, some.length ? [["Next sound", () => crDo({ do: "sound", part: crKindOf(some.at(-1).ch) })]] : []); }
  let list; try { list = await api("POST", "/create/sounds", { part: cmd.part || "", hints: cmd.hints || [], plugin: cmd.what || "" }, { quiet: true }); } catch (e) { return crFail(e, small); } if (!list.length) return crSay("Nothing like that among the presets", small);
  const show = (from) => crSay(cmd.what || (cmd.part ? `${cmd.label || cmd.part} sounds` : "A few of each kind"), small || "Press one to hear it, or say its name", [...list.slice(from, from + 9).map(s => [s.name, () => { const pt = mine(s.part) || (cmd.part ? null : undefined); crDoNow(pt ? { do: "sound", part: s.part, sound: s.sound } : { do: "add", part: s.part, label: s.part, sound: s.sound, text: `add ${s.name}` }).then(() => show(from)); }]), ...(list.length > from + 9 ? [["More", () => show(from + 9)]] : from ? [["From the start", () => show(0)]] : [])]);
  return show(0);
}
async function pmTeach(plan, small) {
  if (plan.list) { const w = await api("GET", "/create/words", undefined, { quiet: true }), some = Object.entries(w); return crSay(some.length ? `You taught me ${some.length === 1 ? "one thing" : some.length + " things"}` : "Nothing yet. Say “when I say lights out, mute the drums”", small, some.slice(-8).map(([say]) => [`“${say}”`, () => crTyped(say)])); }
  try { await api("POST", "/create/words", plan, { quiet: true }); } catch (e) { return crFail(e, small); } return crSay(plan.do ? `“${plan.say}” means: ${plan.do}` : `Forgot “${plan.say}”`, small, plan.do ? [["Try it", () => crTyped(plan.say)], ["Forget it", () => pmTeach({ say: plan.say, do: "" }, "")]] : []);
}
const PM_LATER = new Set(), PM_ENDS = { mute: "unmute", solo: "unmute", unmute: "mute", fx: "fx", louder: "quieter", quieter: "louder", octave: "octave" };
/** Bars until the bar line `n` bars from here, in ms: a touch early, for the way it has to go. */
function pmUntil(n) { const long = 240000 / (+$("#bpm").value || P.tempo || 120), here = (crLooping() || jamStaged()) && CR.anchor !== null ? (performance.now() - CR.anchor) / long : mnPlaying() ? bar + frac : null; return Math.max(0, here === null ? n * long : ((n < 1 ? Math.floor(here) + 1 : Math.round(here + n)) - here) * long - 140); }
/** "In two bars...", "...for four bars": done at the bar line, and taken back when its time is up. */
function pmLater(cmd, heard) {
  const { wait = 0, lasts = 0 } = cmd.when, now = { ...cmd, when: undefined }, era = CR.era, small = heard ? `“${heard}”` : "", at = (ms, fn) => { const t = setTimeout(() => { PM_LATER.delete(t); if (CR.on && era === CR.era) fn(); }, ms); PM_LATER.add(t); return t; };
  const go = async () => { await crDo(now, heard); const ends = PM_ENDS[cmd.do]; if (!lasts || !ends) return; const back = { ...now, do: ends, hints: [], text: "", ...(cmd.do === "fx" ? { value: -9 } : cmd.do === "octave" ? { value: -(cmd.value || 1) } : cmd.do === "solo" ? { part: "", parts: undefined } : {}) }; at(pmUntil(lasts), () => crDo(back, "")); };
  if (!wait) return go(); const t = at(pmUntil(wait), go); return crSay(wait < 1 ? "On the next bar" : `In ${wait === 1 ? "a bar" : `${wait} bars`}`, small, [["Don't", () => { clearTimeout(t); PM_LATER.delete(t); crSay("Left as it is", ""); }]]);
}
const pmForget = () => { for (const t of PM_LATER) clearTimeout(t); PM_LATER.clear(); };
/** What is asked of the app itself. */
async function pmApp(cmd, small) {
  const v = cmd.value || 0;
  if (cmd.what === "metro") { await setMetro(v > 0); return crSay(v > 0 ? "Metronome on" : "Metronome off", small); }
  if (cmd.what === "full") { await fullScreen(); return crSay("Full screen", small); }
  if (cmd.what === "new") return crNewSong(); if (cmd.what === "settings") { openSettings().catch(quietly); return crSay("Settings", small); }
  if (cmd.what === "zen") { document.activeElement?.blur?.(); crSay("", ""); return stGo("pill"); }
  if (cmd.what === "master") { const by = (cmd.hints || []).includes("by"), to = Math.max(0, Math.min(1, by ? masterNow() + v / 100 : v / 100)); masterTo(to, true); return crSay(`Everything: ${Math.round(to * 100)}%`, small); }
}
