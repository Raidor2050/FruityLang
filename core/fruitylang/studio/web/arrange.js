// Arranging: shuffle whole arrangements, hear several one after another, move sections about,
// and loop a few bars of the playlist.
"use strict";

const TRY = { list: [], at: null, bar: 0, frac: 0, playing: false, busy: false, open: false, song: "" };
let arrGenre = "", FORMS = null, arrSig = "", arrBusy = false, side = localStorage.side || "sounds";
const partColor = (name, i) => ({ intro: "#4fd8ff", outro: "#4fd8ff", verse: "#a98bff", build: "#ffd84d", drop: "#ff6370", chorus: "#ff6370", hook: "#ff6370", break: "#4ff0b8", bridge: "#4ff0b8", groove: "#ff8a3d" })[name.toLowerCase().split(" ")[0]] || COLORS[i % COLORS.length];

// ── the side panel's pages ───────────────────────────────────────────────
function showSide(to, open = true) {
  if (to !== side) spring($("#browser"), [{ opacity: .3, transform: "translateX(26px)" }, { opacity: 1, transform: "none" }], { ms: 460 });
  side = localStorage.side = to; $("#browser").dataset.side = to; $$("#side-modes button").forEach(b => b.classList.toggle("on", b.dataset.side === to)); if (open && !document.body.classList.contains("browse")) showBrowser(null, true);
  if (to === "arrange") { arrSig = ""; loadForms(); } else drumHush(); if (to === "loop") renderPads(); if (to === "temps") tpRender();
}
async function loadForms() { if (!P) return; if (side === "arrange") drumLoad(); try { FORMS = await api("GET", `/studio/arrange${arrGenre ? `?genre=${arrGenre}` : ""}`, undefined, { quiet: true }); } catch { return; } drawArrange(); }
let formT;
function renderArrange() { if (side === "temps") tpSteps(); const sig = JSON.stringify([P.clips, P.sections, P.arrangement, P.arrangements.map(a => [a.id, a.name]), P.genre]); if (sig === arrSig) return; arrSig = sig; clearTimeout(formT); formT = setTimeout(loadForms, 180); renderMarks(); }

// ── changing it ──────────────────────────────────────────────────────────
/** One change by the arranger. If the song plays, it plays on with the new one. */
async function arr(body, from) {
  if (arrBusy) return; arrBusy = true; const was = playing; if (from) squash(from);
  try {
    await save(); await api("POST", "/studio/arrange", body); await pullSong(); await loadForms(); if (shows("playlist")) landClips(P.clips.map(c => c.id));
    if (was || TRY.playing) { startBar = Math.min(startBar, songLen() - 1); play(); }
  } catch { /* shown */ } finally { arrBusy = false; }
}
const lengthNow = () => localStorage.arrLength || undefined;
const shuffleArr = (from, form) => arr({ how: "shuffle", form, genre: form && arrGenre ? arrGenre : undefined, length: lengthNow() }, from);

function shape(parts) { const top = Math.max(1, ...parts.map(p => p[2])), s = el("div", "shape"); s.append(...parts.map(([n, bars_, w], i) => { const x = el("i"); x.style.cssText = `flex:${bars_};--w:${w / top};--c:${partColor(n, i)}`; x.title = `${n}, ${bars_} bars`; return x; })); return s; }
/** How much plays in each section, for its height in the picture. */
const HEAVY = { intro: 2, outro: 2, break: 2, bridge: 3, verse: 5, groove: 5, build: 6, drop: 9, chorus: 9, hook: 9 };
const asParts = (ss) => ss.map(s => [s.name, s.bars, HEAVY[s.name.toLowerCase().split(" ")[0]] || 5]);

function drawArrange() {
  const box = $("#arr-list"), all = $("#side-arrange"); if (side !== "arrange" || !FORMS || !P) return; const keep = all.scrollTop, out = [];
  const names = el("div", "arrs"); for (const a of P.arrangements) {
    const b = btn(a.name, a.id === P.arrangement ? "on" : "", () => { if (a.id !== P.arrangement) arr({ how: "open", id: a.id }, b); }, "Open this arrangement. Right-click for more");
    b.oncontextmenu = (e) => openMenu(e, [["Rename", () => { const i = el("input", "rename"); i.value = a.name; i.spellcheck = false; b.replaceWith(i); i.focus(); i.select(); let done = false; const ok = () => { if (done) return; done = true; i.value.trim() && i.value !== a.name ? arr({ how: "rename", id: a.id, name: i.value.trim() }) : drawArrange(); }; i.onblur = ok; i.onkeydown = (ev) => { if (ev.key === "Enter") ok(); if (ev.key === "Escape") { done = true; drawArrange(); } }; }], ["Delete", () => arr({ how: "delete", id: a.id }), "danger"]]); names.append(b);
  }
  names.append(btn("Copy", "plus", (e) => arr({ how: "copy" }, e.currentTarget), "A copy of this one to change freely"), btn("New", "plus", (e) => arr({ how: "new" }, e.currentTarget), "An empty playlist"));
  const len = el("div", "seg"); for (const [t, v] of [["Any length", ""], ["Short", "short"], ["Medium", "medium"], ["Long", "long"]]) len.append(btn(t, (localStorage.arrLength || "") === v ? "on" : "", () => { localStorage.arrLength = v; drawArrange(); }));
  const row = el("div", "side-row"); row.append(btn("Shuffle", "btn hot", (e) => shuffleArr(e.currentTarget), "A new arrangement from this song's own parts"), ...(FORMS.shuffled ? [btn("Keep it", "btn", (e) => { arr({ how: "keep" }, e.currentTarget); toast("Kept. The next shuffle makes another one"); }, "The next shuffle won't replace this one")] : []));
  out.push(head("Arrangements"), names, row, len); const tries = btn(TRY.busy ? "Making them" : TRY.list.length ? "Five more" : "Hear five new ones", "btn big", startTries, "Makes them together, so you can jump from one to the next while it plays"); tries.disabled = TRY.busy;
  out.push(head("Try them out", TRY.list.length ? btn("Done", "text", endTries, "Back to your song") : null), tries); TRY.list.forEach((t, i) => out.push(tryCard(t, i)));
  if (FORMS.sections.length) { const parts = el("div", "parts"); FORMS.sections.forEach((s, i) => parts.append(partRow(s, i))); out.push(head(`Sections of ${FORMS.name}`), parts); }
  out.push(head("How released tracks are arranged"), ...realForms());
  const own = el("div", "formlist"); for (const f of FORMS.forms) { const b = btn(f.name, "", () => shuffleArr(b, f.name), "Arrange the song like this"); b.append(shape(f.parts)); own.append(b); } out.push(head("Our own ideas"), own);
  box.replaceChildren(...out); all.scrollTop = keep; moveTry(); nowPart();
}
/** Every genre's real arrangements: measured on released tracks, or from a guide where nobody has. */
function realForms() {
  const now = arrGenre || FORMS.genre, pick = el("div", "chips genres"); for (const g of FORMS.genres) pick.append(btn(GENRE[g] || g, g === now ? "on" : "", () => { arrGenre = g; loadForms(); }));
  const m = FORMS.real; if (!m) return [pick, el("p", "dim", "Pick a genre to see how its tracks are built.")];
  const box = el("div", `real${m.guide ? " guide" : ""}`), top = el("div", "real-head");
  top.append(el("b", "", m.guide ? "Guide" : String(m.tracks)), el("span", "", m.guide ? `From ${m.what} by ${m.by}` : `${m.what}, every section marked by hand (${m.by})${m.close ? `. The closest thing measured: there's no published set of ${GENRE[now] || now} yet` : ""}`));
  const facts = el("ul"); facts.append(...m.facts.map(f => el("li", "", f))); box.append(top, facts);
  m.forms.forEach((f, i) => {
    const b = btn("", "realform", () => shuffleArr(b, f.name), `${f.parts.map(p => `${p[0]} ${p[1]}`).join(", ")}. Click to arrange your song like this`), t = el("div", "rf-top"); t.append(el("b", "", f.name), el("small", "", `${f.bars} bars`));
    if (f.share) { const s = el("i", "share"); s.style.setProperty("--p", f.share / 100); s.style.setProperty("--i", i); t.append(s, el("em", "", `${f.share}%`)); }
    const key = el("div", "rf-key"); for (const [n, len] of f.parts) { const x = el("span", "", `${n} ${len}`); x.style.setProperty("--c", partColor(n, 0)); key.append(x); }
    b.append(t, shape(f.parts), key); if (f.like) b.append(el("small", "like", `Like ${f.like}`)); box.append(b);
  });
  return [pick, box];
}
const GENRE = { trap: "Trap", drill: "Drill", house: "House", trance: "Trance", techno: "Techno", dnb: "Drum & bass", lofi: "Lo-fi", boombap: "Boom bap", futurebass: "Future bass", synthwave: "Synthwave", reggaeton: "Reggaeton", afrobeats: "Afrobeats", amapiano: "Amapiano", garage: "UK garage", jersey: "Jersey club", phonk: "Phonk", afrohouse: "Afro house", rnb: "R&B", disco: "Disco", dubstep: "Dubstep", cinematic: "Cinematic" };
const head = (t, extra) => { const h = el("h4", "", ""); h.append(el("span", "", t)); if (extra) h.append(extra); return h; };

// ── sections ─────────────────────────────────────────────────────────────
let partHeld = null;
function partRow(s, i) {
  const r = el("div", "part"), go = (how, more) => arr({ how, section: i, ...more }); r.style.setProperty("--c", partColor(s.name, i)); r.dataset.start = s.start; r.dataset.end = s.start + s.bars; r.draggable = true; r.title = "Click to play from here, drag to move it, right-click for more"; r.tabIndex = 0;
  const dice = btn("", "ib", (e) => { e.stopPropagation(); arr({ how: "shuffle", section: i }, r); }, "Other parts for this section"); dice.ariaLabel = "Shuffle this section"; dice.innerHTML = '<svg viewBox="0 0 16 16"><rect x="2.5" y="2.5" width="11" height="11" rx="3"/><path d="M5.6 5.6h0M10.4 10.4h0M10.4 5.6h0M5.6 10.4h0"/></svg>';
  r.append(el("i"), el("b", "", s.name), el("small", "", s.bars === 1 ? "1 bar" : `${s.bars} bars`), dice);
  r.onclick = () => { startBar = Math.floor(s.start); paused = null; if (shows("playlist")) { renderPlaylist(); $("#stage").scrollTo({ left: Math.max(0, startBar * barPx - 120), behavior: "smooth" }); } mode = "song"; play(); }; r.onkeydown = (e) => { if (e.key === "Enter") r.click(); };
  r.oncontextmenu = (e) => openMenu(e, [["Loop it", () => setSpan(Math.floor(s.start), Math.max(1, Math.round(s.bars)))], ["Repeat it", () => go("repeat")], ["Twice as long", () => go("double")], ["Half as long", () => go("halve")], ["Other parts", () => go("shuffle")], ["Rename", () => { const b = $("b", r), n = el("input", "rename"); n.value = s.name; b.replaceWith(n); r.draggable = false; n.focus(); n.select(); n.onclick = (ev) => ev.stopPropagation(); n.onblur = () => (n.value.trim() && n.value !== s.name ? go("rename", { name: n.value.trim() }) : drawArrange()); n.onkeydown = (ev) => { ev.stopPropagation(); if (ev.key === "Enter") n.blur(); }; }], ["Remove", () => go("remove"), "danger"]]);
  r.ondragstart = (e) => { partHeld = i; e.dataTransfer.setData("text/fl-part", String(i)); e.dataTransfer.effectAllowed = "move"; r.classList.add("gone"); }; r.ondragend = () => { partHeld = null; r.classList.remove("gone"); $$(".part.over").forEach(x => x.classList.remove("over")); };
  r.ondragover = (e) => { if (partHeld === null || partHeld === i) return; e.preventDefault(); e.stopPropagation(); e.dataTransfer.dropEffect = "move"; $$(".part.over").forEach(x => x !== r && x.classList.remove("over")); r.classList.add("over"); const q = r.getBoundingClientRect(); r.classList.toggle("below", e.clientY > q.top + q.height / 2); };
  r.ondrop = (e) => { if (partHeld === null) return; e.preventDefault(); const q = r.getBoundingClientRect(), j = i + (e.clientY > q.top + q.height / 2 ? 1 : 0), to = partHeld < j ? j - 1 : j; if (to !== partHeld) arr({ how: "move", section: partHeld, to }); }; return r;
}
function nowPart() { if (side !== "arrange") return; const at = playing && mode === "song" ? bar : null; $$(".part").forEach(r => r.classList.toggle("now", at !== null && at >= +r.dataset.start && at < +r.dataset.end)); }
function renderMarks() {
  const box = $("#marks"); if (!box || !P) return; const len = songLen(); box.replaceChildren(...[...(P.sections || [])].sort((a, b) => a.start - b.start).flatMap((s, i, all) => {
    if (s.start >= len) return []; const w = ((all[i + 1] ? all[i + 1].start : len) - s.start) * barPx, line = el("span"), name = el("b", "", s.name); line.style.cssText = `left:${s.start * barPx}px;width:${w - 3}px;--c:${partColor(s.name, i)}`; name.style.cssText = `left:${s.start * barPx}px;max-width:${w - 4}px;--c:${partColor(s.name, i)}`; return w > 34 ? [line, name] : [line];
  }));
}

// ── trying arrangements out, one straight after another ──────────────────
async function startTries() {
  if (TRY.busy) return; TRY.busy = true; drawArrange(); if (playing) stop(); await save(); job("working", "Making five arrangements");
  try { const r = await api("POST", "/studio/tryouts", { length: lengthNow() }, { quiet: true }); takeTries(r); job(r.open ? "done" : "error", r.open ? "Click one to hear it" : (APART ? "The sound engine is missing" : "FL didn't open them. Is it asking you something?")); if (r.open) playTry(Math.max(0, r.tries.findIndex(t => t.new))); } catch (e) { job("error", e.message); }
  TRY.busy = false; drawArrange(); $$(".try").forEach((t, i) => popIn(t, i * 55));
}
function takeTries(r) { Object.assign(TRY, { list: r.tries, at: r.at, open: r.open, playing: r.playing, song: r.song }); if (TRY.song !== P.name) TRY.list = []; }
async function playTry(i) { try { const r = await api("POST", `/studio/tryouts/${i}/play`); TRY.at = r.at; TRY.bar = r.bar; moveTry(); } catch { TRY.open = false; } }
async function useTry(i, b) {
  b.disabled = true; try { await save(); await api("POST", `/studio/tryouts/${i}/use`); } catch { b.disabled = false; return; }
  const name = TRY.list[i].name; TRY.list = []; TRY.at = null; await pullSong(); goView("playlist"); landClips(P.clips.map(c => c.id)); loadForms(); toast(`${name} is in your song`);
}
async function endTries() { TRY.list = []; TRY.at = null; drawArrange(); api("DELETE", "/studio/tryouts").then(loadChannels).catch(quietly); }
function tryCard(t, i) {
  const c = el("div", "try"), use = btn("Use", "btn hot", (e) => { e.stopPropagation(); useTry(i, use); }, t.new ? "Add it to your song" : "Open it in your song"), name = el("div"); name.append(el("b", "", t.name), el("small", "", `  ${t.bars} bars${t.new ? "" : ", yours"}${t.missing ? ", without some audio clips" : ""}`)); c.tabIndex = 0; c.title = "Hear it. While one plays, this jumps to the same bar";
  c.append(name, use, shape(asParts(t.sections))); c.onclick = () => (TRY.playing && TRY.at === i ? stop() : playTry(i)); c.onkeydown = (e) => { if (e.key === "Enter" && e.target === c) c.click(); };
  $(".shape", c).onclick = (e) => { e.stopPropagation(); const r = e.currentTarget.getBoundingClientRect(); api("POST", `/studio/tryouts/${i}/play`, { bar: Math.floor((e.clientX - r.left) / r.width * t.bars) }).catch(quietly); }; return c;
}
function tryEvent(e) {
  TRY.bar = e.bar; TRY.frac = e.frac || 0; if (e.i !== undefined && e.i !== null) TRY.at = e.i;
  if (e.event === "player") { if (e.playing && !TRY.playing) djMeet(); TRY.playing = e.playing; setPlaying(); } moveTry(); if (TRY.playing) $("#pos").textContent = `${e.bar + 1}.${Math.floor(TRY.frac * 4) + 1}`;
}
function moveTry() {
  $$("#side-arrange .try").forEach((c, i) => {
    const on = TRY.at === i && TRY.playing, s = $(".shape", c); let u = $("u", s); c.classList.toggle("on", on); if (!on) return u && u.remove(); if (!u) s.append((u = el("u"))); u.style.left = Math.min(100, (TRY.bar + TRY.frac) / TRY.list[i].bars * 100) + "%";
  });
}

// ── looping a few bars of the playlist ───────────────────────────────────
const SPANS = [4, 8, 16, 32, 64];
function setSpan(start, n) {
  edit(() => { P.span = n ? [Math.max(0, start), n] : null; P.loop = true; }); if (n) { if (startBar < start || startBar >= start + n) { startBar = start; paused = null; } } if (shows("playlist")) renderPlaylist(); toast(n ? `Looping bars ${start + 1} to ${start + n}` : "Looping the whole song");
}
function openSpan() {
  const now = P.span && P.loop ? P.span[1] : 0, box = el("div", "grids"), from = P.span && P.loop ? P.span[0] : Math.floor(startBar); for (const n of SPANS) box.append(btn(`${n} bars`, n === now ? "on" : "", () => { closePop(); setSpan(from, n); })); box.append(btn("Whole song", P.loop && !now ? "on" : "", () => { closePop(); setSpan(0, 0); }));
  openPop($("#loop-len"), [el("h3", "", "Loop"), box, el("p", "", `From bar ${from + 1}. Or hold Shift and drag on the bars. Drag the loop to move it, or its ends to change it.`)], "picker");
}
function renderSpan() {
  const loop_ = $("#loop"), len = $("#loop-len"); if (!P) return; loop_.classList.toggle("on", P.loop); len.textContent = P.span ? `${P.span[1]}` : "All"; len.title = P.span ? `Looping ${P.span[1]} bars. Click to change` : "Choose how many bars loop"; len.classList.toggle("on", !!P.span && P.loop); $("#span")?.remove(); $("#shade")?.remove(); if (!P.span || view !== "playlist") return;
  let [a, n] = P.span; const s = el("div", P.loop ? "" : "off"), l = el("i"), r = el("i"), b = el("b", "", `${n}`), shade = el("div"); s.id = "span"; shade.id = "shade"; s.title = "The bars that loop. Drag to move, drag an end to change"; const put = () => { s.style.left = a * barPx + "px"; s.style.width = n * barPx - 1 + "px"; shade.style.left = HEAD + a * barPx + "px"; shade.style.width = n * barPx - 1 + "px"; b.textContent = n; }; put(); s.append(b, l, r); $("#ruler").append(s); if (P.loop) $("#lanes").append(shade);
  s.onclick = (e) => e.stopPropagation(); s.onpointerdown = (e) => {
    if (e.button || e.shiftKey || e.ctrlKey || e.metaKey) return; e.preventDefault(); e.stopPropagation(); const x = e.clientX, a0 = a, n0 = n, end = e.target === l ? -1 : e.target === r ? 1 : 0; let moved = false; s.classList.add("held");
    const mv = (ev) => { const d = Math.round((ev.clientX - x) / barPx); if (Math.abs(ev.clientX - x) > 4) moved = true; if (end < 0) { a = Math.max(0, Math.min(a0 + n0 - 1, a0 + d)); n = a0 + n0 - a; } else if (end) n = Math.max(1, Math.min(512 - a0, n0 + d)); else a = Math.max(0, Math.min(512 - n0, a0 + d)); put(); };
    const up = (ev) => { removeEventListener("pointermove", mv); removeEventListener("pointerup", up); s.classList.remove("held"); if (a !== a0 || n !== n0) setSpan(a, n); else if (!moved) startAt(rulerBar(ev.clientX)) }; addEventListener("pointermove", mv); addEventListener("pointerup", up);
  };
}
function wireArrange() {
  $$("#side-modes button").forEach(b => (b.onclick = () => showSide(b.dataset.side))); if (!["sounds", "arrange", "temps"].includes(side)) side = "sounds"; if (side === "temps") setTimeout(tpRender, 0); $("#browser").dataset.side = side; $$("#side-modes button").forEach(b => b.classList.toggle("on", b.dataset.side === side));
  $("#loop-len").onclick = openSpan;
}
/** Still open in FL from before this page was loaded? */
function loadTries() {
  api("GET", "/studio/tryouts", undefined, { quiet: true }).then(r => { if (r.tries.length && P) { takeTries(r); arrSig = ""; renderArrange(); } }).catch(quietly);
}
