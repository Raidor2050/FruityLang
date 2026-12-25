// What next: a small round button at the bottom right that knows how far the song on the main
// playlist is, and what would finish it.
//
// The daemon reads the song (studio/nextstep.py) and answers with the steps, best first. When you
// stop for a moment after real changes, one of them slides up beside the button: what was seen, why
// it matters, and one press that does it, shows where, or puts it off. It stays away while anything
// is played in, recorded, typed, dragged or open on top, comes at most every few minutes, and what
// you put off for this song it doesn't bring up again. The button itself opens the whole list.
"use strict";

const NX = { got: null, song: "", seen: new Set(), told: new Set(), top: undefined, many: -1, from: -1, moves: 0, still: 0, next: 0, asking: false, again: false, open: "", step: null, wait: 0, key: 0, box: null, pick: "" };
const NX_GAP = 4 * 60000, NX_REST = 7000, NX_FIRST = 25000, NX_TYPED = 4000;  // ms between hints, after the last change, after the start, after the last key
const NX_STAGE = { idea: "Idea", build: "Parts", arrange: "Arrange", mix: "Mix", master: "Loudness", export: "Finish" };
const NX_VIEWS = ["playlist", "rack", "roll", "mixer", "plugins"];
const nxAuto = () => localStorage.nxAuto !== "off";

// ── when ─────────────────────────────────────────────────────────────────
const nxShown = (sel) => { const n = $(sel); return !!n && !n.hidden && n.getClientRects().length > 0; };
/** Could the button be in the way here? Mixing a set, making a loop and the 3D views have the screen to themselves. */
const nxPlace = () => !!P && NX_VIEWS.includes(view) && !nxShown("#welcome > *");
/** Nothing is recorded, sung, played in or listened back to. */
const nxFree = () => RC.phase === "idle" && !(RC.take && playing) && !LS.on && !HUM.on && !SG.on && !PI.on && !CR.on;
/** And the hands are off: no menu, dialog or drag, and nobody is typing. */
function nxQuiet() {
  const at = document.activeElement, types = at && (at.isContentEditable || /^(INPUT|TEXTAREA|SELECT)$/.test(at.tagName)) && at.type !== "checkbox";
  return !document.hidden && nxPlace() && nxFree() && !HELD && !SV.done && !types && performance.now() - NX.key > NX_TYPED && !GEN?.busy
    && !["#pop", "#menu", "#switcher", "#help", "#ref", "#boxes > *", "dialog[open]", "#job.working"].some(nxShown) && !document.body.classList.contains("sliding");
}

// ── asking the daemon ────────────────────────────────────────────────────
/** Which song this is, for what was put off in it: its file, or its place among the songs opened since the start. */
const nxSong = (r) => PROJ.song?.path || `new ${r.song} ${r.name}`;
const nxOff = () => { try { return JSON.parse(localStorage.nxOff || "{}"); } catch { return {}; } };
function nxPutOff(key) {
  const all = nxOff(), mine = new Set(all[NX.song] || []); mine.add(key); delete all[NX.song];
  localStorage.nxOff = JSON.stringify(Object.fromEntries([...Object.entries(all).slice(-24), [NX.song, [...mine].slice(-60)]]));
}
const nxLeft = () => { const off = new Set(nxOff()[NX.song] || []); return (NX.got?.steps || []).filter(s => !off.has(s.key)); };

async function nxAsk() {
  if (NX.asking) { NX.again = true; return; } NX.asking = true;
  try {
    const r = await api("POST", "/studio/next", {}, { quiet: true }), was = NX.song; if (!r.steps) return; NX.got = r; NX.song = nxSong(r);
    if (was && was !== NX.song && was.startsWith("new ") && PROJ.song?.path && r.name === was.split(" ").slice(2).join(" ")) { const all = nxOff(); if (all[was]) { all[NX.song] = all[was]; delete all[was]; localStorage.nxOff = JSON.stringify(all); } }  // it was saved: still the same song
    else if (was !== NX.song) { NX.seen.clear(); NX.told.clear(); if (NX.open === "hint") nxClose(); }
    nxDraw();
  } catch { /* the next change asks again */ } finally { NX.asking = false; if (NX.again) { NX.again = false; nxAsk(); } }
}

/** Every second: has the song changed, and has it been left alone since? */
function nxTick() {
  const b = $("#nx"); if (!b || !P) return; b.hidden = !nxPlace(); nxPut();
  if (b.hidden || !nxFree()) { if (NX.open === "hint") nxClose(); if (b.hidden) nxClose(); return; }
  const now = performance.now(), top = undo.at(-1), sig = P;
  if (NX.top !== top || NX.many !== undo.length || NX.from !== sig) {
    if (NX.top !== undefined && (NX.top !== top || NX.many !== undo.length)) NX.moves++;
    NX.top = top; NX.many = undo.length; NX.from = sig; NX.still = now; NX.stale = true;
  }
  if (NX.stale && now - NX.still > (NX.open === "list" ? 500 : 1800) && !HELD && !document.hidden) { NX.stale = false; nxAsk(); }
  if (NX.wait && now > NX.wait) { NX.wait = 0; nxAsk(); }
  if (NX.open || NX.stale || !NX.got || !nxAuto() || NX.moves < 2 || now < NX.next || now - NX.still < NX_REST || !nxQuiet()) return;
  const s = nxLeft().find(x => !x.soft && !NX.told.has(x.key)); NX.moves = 0; if (!s) return;
  NX.next = now + NX_GAP; nxHint(s);
}

// ── the button ───────────────────────────────────────────────────────────
function nxButton() {
  const b = btn("", "", () => (NX.open === "list" ? nxClose(true) : nxList())); b.id = "nx"; b.hidden = true; b.title = "What next?"; b.setAttribute("aria-haspopup", "dialog"); b.setAttribute("aria-expanded", "false");
  b.innerHTML = '<svg viewBox="0 0 44 44" aria-hidden="true"><circle class="nx-way" cx="22" cy="22" r="19.5"/><circle class="nx-far" cx="22" cy="22" r="19.5" pathLength="100"/><path class="nx-go" d="M16 22h12M23.4 17.2 28.2 22l-4.8 4.8"/><path class="nx-ok" d="m15.6 22.6 4.4 4.4 8.6-9.4"/></svg><i></i>';
  document.body.append(b); return b;
}
function nxDraw() {
  const b = $("#nx"), r = NX.got; if (!b || !r) return; const left = nxLeft(), firm = left.filter(s => !s.soft), pct = Math.round(r.far * 100);
  b.style.setProperty("--far", pct); b.classList.toggle("done", pct >= 97 && !firm.length); b.classList.toggle("new", firm.some(s => !NX.seen.has(s.key)));
  b.setAttribute("aria-label", `What next? The song is ${pct}% there` + (firm.length ? `, ${firm.length} thing${firm.length > 1 ? "s" : ""} to do` : ""));
  if (NX.open === "hint" && NX.step && !r.steps.some(s => s.key === NX.step.key)) nxDone();
  if (NX.open === "list") nxFill();
}
/** Above the prompt where that reaches under it, beside it where there's room. */
function nxPut() {
  const b = $("#nx"); if (b.hidden) return; const p = $("#prompt"), r = nxShown("#prompt") && p.getBoundingClientRect(), side = innerWidth - (parseFloat(getComputedStyle(document.body).getPropertyValue("--side")) || 0);
  const up = r && r.right > side - 66; b.classList.toggle("up", !!up); b.style.setProperty("--over", up ? Math.round(r.height + 14) + "px" : "0px"); if (NX.box) NX.box.style.setProperty("--over", b.style.getPropertyValue("--over"));
}

// ── the box ──────────────────────────────────────────────────────────────
function nxClose(back) {
  const c = NX.box; NX.open = ""; NX.box = NX.step = null; const b = $("#nx"); b?.setAttribute("aria-expanded", "false"); b?.classList.remove("on"); if (!c) return; if (back) b?.focus({ preventScroll: true }); c.inert = true;
  if (still.matches) return c.remove(); c.animate([{ opacity: 1, transform: "none" }, { opacity: 0, transform: "translateY(8px) scale(.96)" }], { duration: 170, easing: "ease-in", fill: "forwards" }).onfinish = () => c.remove();
}
function nxBox(kind, label) {
  const old = NX.box; NX.box = null; old?.remove(); const c = el("aside", kind); c.id = "nx-box"; c.setAttribute("aria-label", label); NX.box = c; NX.open = kind === "list" ? "list" : "hint"; c.style.setProperty("--over", $("#nx").style.getPropertyValue("--over") || "0px"); document.body.append(c); nxPut();
  $("#nx").setAttribute("aria-expanded", String(kind === "list")); $("#nx").classList.toggle("on", kind === "list");
  if (!still.matches) spring(c, [{ opacity: 0, transform: "translateY(18px) scale(.92)" }, { opacity: 1, transform: "none" }], { ms: 560 }); return c;
}
function nxActs(s, more) {
  const row = el("div", "nx-acts"); if (s.act) row.append(btn(s.act.label, "btn hot", () => nxDo(s)));
  if (s.show) row.append(btn("Show me", s.act ? "btn" : "btn hot", () => nxShow(s))); row.append(btn("Not now", "text", () => nxLater(s))); if (more) row.append(btn("More", "text", () => nxList(s.key))); return row;
}
/** One step, beside the button. It leaves by itself when nobody looks at it. */
function nxHint(s) {
  NX.seen.add(s.key); NX.told.add(s.key); const c = nxBox("hint", "What next"); NX.step = s; c.setAttribute("role", "status");
  c.append(el("small", "", NX_STAGE[s.stage]), el("b", "", s.saw), el("p", "", s.why), nxActs(s, true)); nxDraw();
  let left = 40; const t = setInterval(() => { if (NX.box !== c) return clearInterval(t); if (!c.matches(":hover, :focus-within") && --left <= 0) nxClose(); }, 1000);
}
/** It's done, by the button or by hand. */
function nxDone(by) {
  const c = nxBox("hint ok", "Done"); c.setAttribute("role", "status"); const text = el("div"); text.append(el("b", "", "That's done"), el("p", "", by ? "Ctrl+Z takes it back" : "On to the next one")); c.insertAdjacentHTML("beforeend", '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="m5 12.6 4.6 4.6L19.4 7"/></svg>'); c.append(text);
  if (by) c.append(btn("Undo", "text", () => { nxClose(); timeTravel(undo, redo); })); NX.step = null; setTimeout(() => { if (NX.box === c) nxClose(); }, by ? 5200 : 2600);
}
function nxLater(s) { nxPutOff(s.key); if (NX.open === "list") { nxDraw(); } else { nxClose(); nxDraw(); } }

// ── the whole list ───────────────────────────────────────────────────────
function nxList(pick = "") {
  const c = nxBox("list", "What next"); c.setAttribute("role", "dialog"); c.tabIndex = -1; NX.pick = pick; nxFill(); nxAsk(); c.focus({ preventScroll: true });
}
function nxFill() {
  const c = NX.box, r = NX.got; if (!c) return; const at = c.scrollTop, had = c.contains(document.activeElement) ? document.activeElement.dataset.k : null; c.replaceChildren();
  if (!r) { c.append(el("p", "nx-empty", "Listening to your song")); return; }
  const left = nxLeft(), head = el("header"), pct = Math.round(r.far * 100), bars = el("div", "nx-stages"); head.append(el("b", "", left.some(s => !s.soft) ? "What next?" : pct >= 97 ? "This song is ready" : "Looking good"), el("span", "", `${pct}%`)); bars.setAttribute("role", "img"); bars.setAttribute("aria-label", Object.keys(NX_STAGE).map(k => `${NX_STAGE[k]} ${Math.round(r.stages[k] * 100)}%`).join(", "));
  for (const k of Object.keys(NX_STAGE)) { const d = el("div"), i = el("i"); i.style.setProperty("--v", r.stages[k]); d.append(i, el("small", "", NX_STAGE[k])); if (r.stages[k] >= .98) d.className = "full"; bars.append(d); }
  c.append(head, bars); for (const s of left) for (const f of [s]) f.at = Object.keys(NX_STAGE).indexOf(f.stage);
  for (const s of left) if (!NX.seen.has(s.key)) NX.seen.add(s.key); $("#nx").classList.remove("new");
  if (!left.some(s => s.key === NX.pick)) NX.pick = left[0]?.key || "";
  if (!left.length) c.append(el("p", "nx-empty", r.steps.length ? "Nothing but what you put off. Play it once from start to end." : "Nothing I can find. Play it once from start to end, somewhere else than here."));
  let was = -1; for (const s of [...left].sort((a, b) => a.at - b.at)) {
    if (s.at !== was) { was = s.at; c.append(el("h4", "", NX_STAGE[s.stage])); }
    const on = s.key === NX.pick, box = el("div", "nx-step" + (on ? " on" : "") + (s.soft ? " soft" : "")), top = btn(s.saw, "nx-saw", () => { NX.pick = on ? "-" : s.key; nxFill(); const n = $(".nx-step.on", c); if (n && !still.matches) spring(n.lastChild, [{ opacity: 0, transform: "translateY(-6px)" }, { opacity: 1, transform: "none" }], { ms: 420 }); });
    top.dataset.k = s.key; top.setAttribute("aria-expanded", String(on)); box.append(top); if (on) { const more = el("div"); more.append(el("p", "", s.why), nxActs(s)); box.append(more); } c.append(box);
  }
  const off = r.steps.length - left.length, foot = el("footer"); foot.append(toggle("Hints by themselves", nxAuto(), (v) => { localStorage.nxAuto = v ? "on" : "off"; }));
  if (off) foot.append(btn(`${off} put off: bring back`, "text", () => { const all = nxOff(); delete all[NX.song]; localStorage.nxOff = JSON.stringify(all); nxDraw(); })); c.append(foot);
  c.scrollTop = at; if (had) $$(".nx-saw", c).find(n => n.dataset.k === had)?.focus({ preventScroll: true });
}

// ── doing it ─────────────────────────────────────────────────────────────
async function nxDo(s) {
  const a = s.act; if (NX.busy) return; NX.step = null;
  if (a.how !== "fix") nxClose();
  switch (a.how) {
    case "mix": NX.wait = performance.now() + 15000; return finishMix();
    case "save": await saveSong(); return nxAsk();
    case "export": if (a.loud) localStorage.exLoud = a.loud; NX.wait = performance.now() + 60000; return openExport();
    case "create": return goView("create");
    case "genres": return showBrowser("genres");
  }
  NX.busy = true;
  try {
    await handsOff(); await save();
    if (a.how === "measure") { await api("POST", "/studio/next", { measure: true }); job("working", "Listening to the song"); nxMeasured(); return; }
    if (a.how === "fit") { job("working", "Matching"); await api("POST", "/studio/fit", { clips: a.clips, ...(a.tempo ? { tempo: a.tempo } : {}), ...(a.key ? { key: a.key } : {}) }, { quiet: true }); await pullSong(a.clips); job("done", a.label); }
    else if (a.how === "send") { const r = await api("POST", "/create/send", a.pattern ? { pattern: a.pattern } : {}); await pullSong(r.clips || []); if (!shows("playlist")) goView("playlist"); }
    else {
      const r = await api("POST", "/studio/next", { fix: s.key }, { quiet: true }); await pullSong(r.changed.clips, r.changed.patterns);
      if (r.changed.channels.length) loadChannels(); if (r.changed.strips.length) loadMixer(); nxDone(true);
    }
  } catch (e) { a.how === "fit" ? job("error", e.message) : toast(e.message, true); if (NX.open === "hint") nxClose(); } finally { NX.busy = false; nxAsk(); }
}
/** The answer comes when the song was played through in the background. */
function nxMeasured() {
  let many = 0; const t = setInterval(async () => { await nxAsk(); if (++many > 240 || !(NX.got?.steps || []).some(s => s.id === "measure")) clearInterval(t); }, 5000);
}

// ── showing where ────────────────────────────────────────────────────────
/** A soft light round something for a moment. */
function nxGlow(nodes) {
  const some = [nodes].flat().filter(Boolean).slice(0, 40); for (const n of some) { n.classList.remove("nx-glow"); void n.offsetWidth; n.classList.add("nx-glow"); setTimeout(() => n.classList.remove("nx-glow"), 3200); }
  return some.length > 0;
}
async function nxShow(s) {
  const w = s.show, how = { behavior: still.matches ? "auto" : "smooth" }; nxClose(); const go = async (v) => { if (!shows(v)) { goView(v); await nap(still.matches ? 30 : 420); } };
  switch (w.view) {
    case "playlist": {
      await go("playlist"); const stage = $("#stage"), ids = new Set(w.clips || []);
      if (w.bar !== undefined) stage.scrollTo({ left: Math.max(0, w.bar * barPx - 60), ...how });
      const some = $$("#lanes .clip").filter(n => ids.has(n.dataset.id)), lanes = (w.lanes || []).map(i => $$("#lanes .lane")[i]); if (some[0] || lanes[0]) { const n = (some[0] || lanes[0]).getBoundingClientRect(), v = stage.getBoundingClientRect(); if (n.top < v.top + 40 || n.bottom > v.bottom - 90) stage.scrollBy({ top: n.top - v.top - v.height / 3, ...how }); }
      if (w.pattern) { const chip = $(`#patterns .chip[data-id="${CSS.escape(w.pattern)}"]`); chip?.scrollIntoView({ inline: "center", block: "nearest", ...how }); nxGlow(chip); }
      if (!nxGlow([...some, ...lanes]) && w.bar !== undefined) nxBars(w.bar, w.bars || 1); return;
    }
    case "mixer": { const ch = CH.find(c => c.index === w.ch); if (ch) await openMixer(ch); else { await go("mixer"); await loadMixer(); } const n = $(`#strips .strip[data-insert="${w.insert ?? ch?.mixer}"]`); n?.scrollIntoView({ inline: "center", block: "nearest", ...how }); return void nxGlow(n); }
    case "roll": if (w.pattern && pat(w.pattern)) sel = w.pattern; R.ch = String(w.ch); R.auto = ""; if (shows("roll")) renderAll(); await go("roll"); return void nxGlow($("#roll"));
    case "rack": await go("rack"); return void nxGlow($(`#rows .row[data-ch="${w.ch}"]`));
    case "swing": await go("rack"); return void nxGlow($("#swing"));
    case "arrange": await go("playlist"); showSide("arrange"); await nap(400); return void nxGlow($("#arr-list") || $("#browser"));
    case "genres": showSide("sounds"); showBrowser("genres"); await nap(400); return void nxGlow($("#browser"));
    case "mix": await go("mixer"); return void nxGlow($("#mix-finish"));
    case "create": return goView("create");
    case "key": return void nxGlow($("#key"));
    case "export": return void nxGlow($("#export"));
    case "song": return void nxGlow($("#song"));
  }
}
/** A stretch of the playlist where there's nothing to light up: the bars themselves. */
function nxBars(bar, many) {
  const lanes = $("#lanes"), n = el("i", "nx-bars"); n.style.left = HEAD + bar * barPx + "px"; n.style.width = many * barPx + "px"; if (getComputedStyle(lanes).position === "static") lanes.style.position = "relative"; lanes.append(n); setTimeout(() => n.remove(), 3200);
}

// ── start ────────────────────────────────────────────────────────────────
addEventListener("keydown", (e) => {
  NX.key = performance.now(); if (e.key !== "Escape" || !NX.open || !NX.box) return;
  if (NX.box.contains(document.activeElement) || NX.open === "list") { e.stopImmediatePropagation(); e.preventDefault(); nxClose(true); }
}, true);
addEventListener("pointerdown", (e) => { if (NX.open === "list" && !e.target.closest("#nx-box, #nx")) nxClose(); }, true);
addEventListener("resize", () => { if ($("#nx")) nxPut(); });
document.addEventListener("DOMContentLoaded", () => { nxButton(); NX.next = performance.now() + NX_FIRST; setInterval(nxTick, 1000); });
