// The Temps tab: templates for songs, recordings, sessions, ideas and covers. Each is drawn as the
// playlist it makes. Once one is open, its first steps are listed on top and tick themselves off.
"use strict";

const TP = { data: null, open: "", genre: {}, full: localStorage.tpFull === "1", busy: false, seen: null, sig: "", song: "" };
const tpKind = () => localStorage.tpKind || "song";
const tpLane = (name) => P.lanes.findIndex(l => l.name === name);

// ── what each first step presses ─────────────────────────────────────────
const tpClip = (li) => P.clips.filter(c => c.lane === li).sort((a, b) => a.start - b.start)[0];
const tpGlow = (n) => { n?.scrollIntoView({ block: "nearest", inline: "nearest" }); nxGlow(n); };
async function tpNotes(li) {
  const c = tpClip(li), l = P.lanes[li]; if (!c) return goView("rack"); if (l && l.plays != null) { playWith(l.plays); R.ch = String(l.plays); } openPattern(c.pattern); await nap(still.matches ? 30 : 420);
}
const TP_DO = {
  async rec(li) { goView("record"); await nap(60); if (RC.phase !== "idle") return; if (RC.src !== "mic") $('#rec-src [data-src="mic"]')?.click(); RC.lane = li; RC.insert = null; renderRecord(); renderChips(); await nap(360); tpGlow($("#rec-go")); },
  async play(li) { goView("playlist"); await nap(60); await keyRec(li); },
  async hum(li) { goView("playlist"); await nap(420); await humStart(li); },
  open: tpNotes,
  async chords(li) { await tpNotes(li); toast("Right-click in the piano roll: chords that fit"); },
  drop(li) { const f = el("input"); f.type = "file"; f.multiple = true; f.accept = "audio/*,.mid,.midi,.flac,.aif,.aiff"; f.onchange = async () => { if (!f.files.length) return; goView("playlist"); await importFiles([...f.files], li, 0); }; f.click(); },
  box(li) { const l = P.lanes[li]; if (l && l.plays != null) { playWith(l.plays); openChannel(l.plays); } },
  video: () => goView("reference"),
  tempo: () => { tpGlow($("#tempo")); toast("Drag the tempo, or double-click it and type"); },
  key: () => openKeys(),
  arrange: () => showSide("arrange"),
  async mix() { goView("mixer"); await nap(420); tpGlow($("#mix-finish")); },
  mixer: () => goView("mixer"),
  wave: () => wvOpen(),
  export: () => openExport(),
  create: () => goView("create"),
  async micset() { goView("record"); await nap(420); const b = $("#mic-name") || $("#rec-src"); micStudio(b); },
};
/** Is a step done? Seen from the song itself; what can't be seen is ticked by hand. */
function tpDone(s) {
  if (s.done) return true; const [what, name] = s.does.split(/:(.*)/), li = name ? tpLane(name) : -1; if (li < 0) return false;
  const on = P.clips.filter(c => c.lane === li).map(c => pat(c.pattern)).filter(Boolean), any = (p) => Object.values(p.rows || {}).some(r => r.some(v => v)) || Object.values(p.roll || {}).some(r => r.length) || Object.keys(p.notes || {}).length;
  return ["rec", "drop"].includes(what) ? on.length > 0 : ["open", "hum", "play", "chords"].includes(what) && on.some(any);
}
async function tpStep(s) { const [what, name] = s.does.split(/:(.*)/), li = name ? tpLane(name) : 0; if (name && li < 0) return toast(`The track "${name}" isn't in this song any more`); try { await TP_DO[what]?.(li); } catch (e) { toast(e.message || "That didn't work", true); } }

// ── drawing ──────────────────────────────────────────────────────────────
/** A template as the playlist it makes: tracks for the microphone are hollow. */
function tpDraw(cv, t) {
  const w = cv.clientWidth, h = cv.clientHeight, d = Math.min(2, devicePixelRatio || 1); if (!w) return; cv.width = w * d; cv.height = h * d; const c = cv.getContext("2d"); c.scale(d, d);
  const bars = Math.max(1, t.bars || 1), some = t.tracks.slice(0, 16), row = h / some.length, x = (b) => b / bars * w; let at = 0;
  c.fillStyle = "#ffffff0d"; t.form.forEach(([, n], i) => { if (i % 2) c.fillRect(x(at), 0, x(n), h); at += n; });
  some.forEach((k, i) => {
    const y = i * row + row * .14, tall = Math.max(1.5, row * .72); c.fillStyle = c.strokeStyle = k.color || "#8a8172";
    if (k.mic && !k.at.length) { c.globalAlpha = .55; c.setLineDash([3, 3]); c.lineWidth = 1; c.strokeRect(.5, y + .5, w - 1, Math.max(1, tall - 1)); c.setLineDash([]); c.globalAlpha = 1; return; }
    for (const [a, n] of k.at) { c.beginPath(); c.roundRect(x(a) + .7, y, Math.max(1.5, x(n) - 1.4), tall, Math.min(3, tall / 2)); c.fill(); }
  });
}
function tpCard(t, i, own) {
  const box = el("section", "tp-card" + (TP.open === t.id ? " open" : "")), head = btn("", "tp-head", () => tpOpen(t.id)), map = el("div", "tp-map"), cv = el("canvas"); box.dataset.id = t.id; box.style.setProperty("--c", COLORS[i % COLORS.length]);
  map.append(cv, el("i")); head.append(el("b", "", t.name), el("span", "", own ? [t.tempo ? `${Math.round(t.tempo)} BPM` : "", t.key, t.notes ? "with its notes" : ""].filter(Boolean).join(" · ") : t.about), map); head.ariaExpanded = TP.open === t.id; box.append(head);
  if (own) head.oncontextmenu = (e) => openMenu(e, [["Start a song from it", () => tpStart(t)], ["Throw this template away", () => tpDrop(t)]]);
  TP.seen.observe(cv); cv.t = t; if (TP.open === t.id) box.append(tpMore(t, own)); return box;
}
function tpMore(t, own) {
  const more = el("div", "tp-more"), form = el("div", "tp-form"), rows = el("ol", "tp-tracks"), acts = el("div", "tp-acts");
  t.form.forEach(([name, n]) => { const c = el("span", "", name); c.style.flexGrow = n; c.title = `${name}, ${n} bars`; form.append(c); });
  for (const k of t.tracks) { const li = el("li", k.mic ? "mic" : "", k.name); li.style.setProperty("--k", k.color || "#8a8172"); li.title = k.mic ? "For a microphone or a file, with its own effects" : "An instrument, with its own effects"; rows.append(li); }
  if (t.form.length) more.append(form); more.append(rows);
  if (t.genre && !own && GEN) {
    const pick = el("select", "tp-genre"), was = TP.genre[t.id] || t.genre; for (const g of GEN.genres) { const o = el("option", "", g.name); o.value = g.id; o.selected = g.id === was; pick.append(o); }
    pick.ariaLabel = "Whose sounds"; pick.onchange = () => { TP.genre[t.id] = pick.value; squash(pick); }; const lab = el("label", "tp-say"); lab.append(el("span", "", "Sounds of"), pick); more.append(lab);
    const seg = el("div", "seg"); for (const [name, v, why] of [["Empty patterns", false, "Everything is set up, and you write the music"], ["With music in it", true, "A new song written for you to change"]]) { const b = btn(name, v === TP.full ? "on" : "", () => { TP.full = v; localStorage.tpFull = v ? "1" : "0"; [...seg.children].forEach(x => x.classList.toggle("on", x === b)); squash(b); }, why); seg.append(b); } more.append(seg);
  }
  const go = btn("Start", "btn hot big", () => tpStart(t, go)); acts.append(go); if (own) acts.append(btn("Throw away", "btn", () => tpDrop(t))); more.append(acts); return more;
}
function tpOpen(id) {
  const was = $(`.tp-card[data-id="${CSS.escape(TP.open)}"]`), box = $(`.tp-card[data-id="${CSS.escape(id)}"]`), t = [...TP.data.temps, ...TP.data.mine].find(x => x.id === id);
  if (was) { was.classList.remove("open"); was.querySelector(".tp-head").ariaExpanded = false; was.querySelector(".tp-more")?.remove(); } if (TP.open === id) { TP.open = ""; return; } TP.open = id; if (!box || !t) return;
  box.classList.add("open"); box.querySelector(".tp-head").ariaExpanded = true; const more = tpMore(t, id.startsWith("my-")); box.append(more); if (!still.matches) { spring(more, [{ opacity: 0, transform: "translateY(-14px)" }, { opacity: 1, transform: "none" }], { ms: 460 }); [...more.querySelectorAll(".tp-tracks li")].forEach((n, i) => spring(n, [{ opacity: 0, transform: "translateX(-12px)" }, { opacity: 1, transform: "none" }], { ms: 420, delay: 30 + i * 22 })); }
  setTimeout(() => box.scrollIntoView({ block: "nearest", behavior: still.matches ? "auto" : "smooth" }), 60);
}
function tpSteps() {
  const box = $("#tp-now"), t = P && P.temp; if (!box) return; if (!t || !t.steps.length) { box.replaceChildren(); TP.sig = ""; return; }
  const now = t.steps.map(tpDone), sig = JSON.stringify([t, now, P.name]); if (sig === TP.sig) return; const was = TP.sig ? JSON.parse(TP.sig)[1] : null; TP.sig = sig;
  const n = now.filter(Boolean).length, next = now.indexOf(false), top = el("div", "tp-top"), bar = el("div", "tp-bar"), fill = el("i"); fill.style.transform = `scaleX(${n / now.length})`; bar.append(fill);
  top.append(el("b", "", t.name), el("small", "", n === now.length ? "All done" : `${n} of ${now.length}`), btn("Hide", "text", () => edit(() => { P.temp = null; }), "Put these steps away. The song stays as it is"));
  box.replaceChildren(top, bar, ...t.steps.map((s, i) => {
    const row = el("div", "tp-step" + (now[i] ? " done" : i === next ? " next" : "")), tick = btn("", "tp-tick", () => edit(() => { P.temp.steps[i].done = !P.temp.steps[i].done; })), go = btn(s.text, "tp-go", () => tpStep(s)); tick.ariaLabel = now[i] ? "Done" : "Tick off"; tick.title = tick.ariaLabel; row.append(tick, go); if (was && now[i] && !was[i]) setTimeout(() => squash(row), 60); return row;
  }));
}
function tpRender() {
  const box = $("#side-temps"); if (!box || !P) return; if (!TP.data) return tpLoad(); if (TP.song !== P.name) { TP.song = P.name; TP.sig = ""; }
  TP.seen?.disconnect(); TP.seen = new IntersectionObserver((all) => { for (const e of all) if (e.isIntersecting) { tpDraw(e.target, e.target.t); TP.seen.unobserve(e.target); } }, { root: box, rootMargin: "200px" });
  const kind = tpKind(), chips = el("div", "seg tp-kinds"); for (const k of [...TP.data.kinds, { id: "mine", name: "Yours" }]) chips.append(btn(k.name, k.id === kind ? "on" : "", () => { localStorage.tpKind = k.id; TP.open = ""; tpRender(); }));
  const some = kind === "mine" ? TP.data.mine : TP.data.temps.filter(t => t.kind === kind), list = el("div", "tp-list"); some.forEach((t, i) => { const c = tpCard(t, i, kind === "mine"); list.append(c); if (!still.matches) popIn(c, i * 32); });
  if (kind === "mine") { if (!some.length) list.append(el("p", "tp-none", "Set a song up the way you like to start, then keep it here: its tracks, sounds, mixer, sections and tempo.")); list.append(btn("Keep this song as a template", "btn hot", tpKeep)); }
  const now = $("#tp-now") || el("div"); now.id = "tp-now"; box.replaceChildren(now, chips, list); TP.sig = ""; tpSteps();
}
async function tpLoad() { if (TP.loading) return; TP.loading = true; try { if (!GEN) GEN = await api("GET", "/templates", undefined, { quiet: true }); TP.data = await api("GET", "/temps", undefined, { quiet: true }); } catch (e) { $("#side-temps").replaceChildren(el("p", "tp-none", e.message)); return; } finally { TP.loading = false; } tpRender(); }

// ── using them ───────────────────────────────────────────────────────────
async function tpStart(t, from) {
  if (TP.busy) return; TP.busy = true; tryStop(); if (from) squash(from);
  try {
    if (!await saveFirst("starting from a template")) return; job("working", `Setting up ${t.name}`); let r;
    try { r = await api("POST", "/temps/start", { id: t.id, genre: t.genre ? TP.genre[t.id] || "" : "", full: !!t.genre && TP.full }, { quiet: true }); } catch (e) { return void job("error", e.message); }
    job("done", r.name); TP.open = ""; await arrive(); tpRender(); $("#side-temps").scrollTo({ top: 0, behavior: still.matches ? "auto" : "smooth" });
    const mics = P.lanes.filter(l => l.insert).length, inst = P.rack.length; say(`${t.name} is ready. ${[inst ? `${inst} sounds` : "", mics ? `${mics} ${mics === 1 ? "track" : "tracks"} to record on` : ""].filter(Boolean).join(" and ")}, each on its own mixer track with its effects.`, [...(P.temp && P.temp.steps[0] ? [[P.temp.steps[0].text, () => { dismiss(); tpStep(P.temp.steps[0]); }]] : []), ["Dismiss", dismiss]]);
  } finally { TP.busy = false; }
}
function tpKeep(e) {
  const name = el("input"), notes = { on: false }, go = btn("Keep it", "btn hot", async () => { const n = name.value.trim(); if (!n) return name.focus(); await save(); try { await api("POST", "/temps/mine", { name: n, notes: notes.on }); } catch { return; } closePop(); TP.data = null; localStorage.tpKind = "mine"; await tpLoad(); toast(`${n} is kept`); });
  name.value = P.name; name.maxLength = 60; name.ariaLabel = "Its name"; name.onkeydown = (k) => { if (k.key === "Enter") go.click(); };
  openPop(e.currentTarget, [el("h3", "", "Keep this song as a template"), name, toggle("With its notes and beats", false, (v) => { notes.on = v; }), el("p", "", "Recordings stay out of it. Their tracks and mixer tracks stay in."), go], "tp-pop"); name.focus(); name.select();
}
const tpDrop = (t) => say(`Throw away the template "${t.name}"? Songs made from it stay.`, [["Throw it away", async () => { dismiss(); try { await api("DELETE", `/temps/mine/${t.id}`); } catch { return; } TP.open = ""; TP.data = null; tpLoad(); }], ["Keep it", dismiss]]);
