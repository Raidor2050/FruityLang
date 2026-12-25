// The Files tab in the side panel: folders of this PC. Every file shows
// its shape, click it to hear it, drag it onto the playlist. And clips of notes that become audio.
"use strict";
const FLS = { at: null, turn: 0, on: "", src: null, gain: null, sounds: new Map(), shapes: new Map(), wait: [], busy: 0, eye: null, line: null, vol: +(localStorage.fileVol ?? .8) };
const flPins = () => { try { return JSON.parse(localStorage.filePins || "[]"); } catch { return []; } };

async function flGo(path) {
  const turn = ++FLS.turn; let r; try { r = await api("GET", "/files?path=" + encodeURIComponent(path || "")); } catch { if (path && path === localStorage.fileAt) { delete localStorage.fileAt; if (!FLS.at) return flGo(""); } return; }
  if (turn !== FLS.turn) return; FLS.at = r; localStorage.fileAt = r.path; $("#lib-search").value = ""; if (libKind === "files") { renderLibrary(); $("#lib-list").scrollTop = 0; }
}
function flDraw(list, q) {
  const r = FLS.at; if (!r) return; const words = q.toLowerCase().split(/\s+/), fits = (x) => words.every(w => x.name.toLowerCase().includes(w)), pins = flPins(), pinned = pins.includes(r.path);
  const spots = el("div", "fl-spots"), head = el("div", "fl-head"), up = btn("", "fl-up", () => flGo(r.up), "Up a folder"); up.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 13V3M3.500 7.500 8 3l4.500 4.500"/></svg>'; up.disabled = !r.up;
  for (const p of [...pins.map(p => ({ name: p.split(/[\\/]/).filter(Boolean).pop() || p, path: p, mine: true })), ...r.places]) spots.append(btn(p.name, (p.path === r.path ? "on" : "") + (p.mine ? " mine" : ""), () => flGo(p.path), p.path));
  head.append(up, el("b", "", r.name), btn(pinned ? "Unpin" : "Pin", "text", () => { localStorage.filePins = JSON.stringify(pinned ? pins.filter(p => p !== r.path) : [...pins, r.path]); renderLibrary(); }, pinned ? "Take this folder off the top" : "Keep this folder at the top")); head.title = r.path;
  const rows = [...r.folders.filter(fits).map(f => { const b = btn("", "fl-row dir", () => flGo(f.path), f.path); b.append(el("span", "", f.name)); return b; }), ...r.files.filter(fits).map(flRow)];
  if (r.more && !q) rows.push(el("div", "empty", `And ${r.more} more. This folder is very full`)); if (!rows.length) rows.push(el("div", "empty", q ? "Nothing here matches" : "No sounds or MIDI files in this folder"));
  const vol = el("input", "fl-vol"); vol.type = "range"; vol.min = 0; vol.max = 1; vol.step = .01; vol.value = FLS.vol; vol.title = vol.ariaLabel = "How loud files are when you listen here"; vol.oninput = () => { FLS.vol = localStorage.fileVol = +vol.value; if (FLS.src) FLS.gain.gain.value = FLS.vol; }; $("b", head).after(vol);
  FLS.wait = []; list.replaceChildren(spots, head, ...rows);
}
const FL_INKS = ["#a98bff", "#4fd8ff", "#ffd84d", "#ff6370", "#4ff0b8", "#ff7ad9", "#a6f04f", "#ff8a3d"];
const flLong = (s) => s >= 60 ? `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}` : s >= 10 ? `${Math.round(s)} s` : `${s.toFixed(1)} s`;
/** One file: its shape is always there. Click it anywhere to hear it, on the shape to hear it from there. */
function flRow(f) {
  const midi = f.kind === "midi", b = el("div", "fl-row file " + f.kind + (FLS.on === f.path ? " on" : "")), dot = f.name.lastIndexOf("."), play = btn("", "fl-play", null, "Hear it (Enter)"), add = btn("", "fl-add", (e) => { e.stopPropagation(); flUse(f.path); }, "Put it on the playlist, on a free track"), name = el("span", "fl-name", f.name.slice(0, dot)), kind = midi ? "MIDI" : f.name.slice(dot + 1).toUpperCase(), facts = el("small", "", kind), shape = el("div", "fl-shape"), cv = el("canvas");
  b.dataset.path = f.path; b.tabIndex = 0; b.setAttribute("role", "button"); b.ariaLabel = `Hear ${f.name}`; b.draggable = true; b.title = f.path; b.flFile = f; play.tabIndex = add.tabIndex = -1;
  play.innerHTML = '<svg viewBox="0 0 16 16"><path class="go" d="M5 2.5v11l8.5-5.5z"/><path class="no" d="M4 3h3v10H4zM9 3h3v10H9z"/></svg>'; add.innerHTML = '<svg viewBox="0 0 16 16"><path d="M8 3v10M3 8h10"/></svg>'; shape.append(cv, el("i", "fl-at")); b.append(play, name, facts, add, shape);
  b.onclick = (e) => { const r = shape.getBoundingClientRect(), on = e.target.closest(".fl-shape"); if (e.detail > 1) return; if (on) flHear(b, Math.max(0, Math.min(.98, (e.clientX - r.left) / r.width))); else FLS.on === f.path ? flStop() : flHear(b); };
  b.ondblclick = (e) => { if (!e.target.closest("button")) flUse(f.path); }; b.ondragstart = (e) => { e.dataTransfer.setData("text/fl-file", f.path); e.dataTransfer.effectAllowed = "copy"; const w = shape.getBoundingClientRect(); if (w.width) e.dataTransfer.setDragImage(cv, 10, w.height / 2); flStop(); };
  b.onkeydown = (e) => {
    if (e.ctrlKey || e.altKey || e.metaKey) return; const next = { ArrowDown: b.nextElementSibling, ArrowUp: b.previousElementSibling }[e.key];
    if (next !== undefined) { e.preventDefault(); e.stopPropagation(); if (next?.matches(".fl-row")) { next.focus(); if (next.matches(".file")) flHear(next); else flStop(); } return; }
    if (e.target === b && (e.key === "Enter" || e.key === " ")) { e.preventDefault(); e.stopPropagation(); FLS.on === f.path ? flStop() : flHear(b); }
  };
  FLS.eye ||= new IntersectionObserver((es) => { for (const x of es) if (x.isIntersecting) { FLS.eye.unobserve(x.target); FLS.wait.push(x.target); } flLook(); }, { root: $("#lib-list"), rootMargin: "200px" }); FLS.eye.observe(b); return b;
}
/** The shapes of the files in view, a few at a time. */
async function flLook() {
  while (FLS.busy < 3 && FLS.wait.length) {
    const b = FLS.wait.shift(); if (!b.isConnected) continue; const path = b.dataset.path; FLS.busy++;
    (async () => { let s = FLS.shapes.get(path); if (!s) { try { s = await api("GET", "/files/shape?path=" + encodeURIComponent(path), undefined, { quiet: true }); } catch (e) { s = { bad: e.message }; } if (FLS.shapes.size > 800) FLS.shapes.clear(); FLS.shapes.set(path, s); } if (b.isConnected) flPaint(b, s); })().catch(quietly).finally(() => { FLS.busy--; flLook(); });
  }
}
function flPaint(b, s) {
  const cv = $("canvas", b), facts = $("small", b), kind = b.flFile.kind === "midi" ? "MIDI" : b.flFile.name.split(".").pop().toUpperCase(); if (s.bad) { facts.textContent = "Can't be read"; b.classList.add("bad"); return; }
  facts.textContent = s.kind === "midi" ? `MIDI, ${s.bars} ${s.bars === 1 ? "bar" : "bars"}, ${Math.round(s.tempo)} BPM` : `${kind}, ${flLong(s.seconds)}`; if (s.kind === "midi") b.title = `${b.dataset.path}\n${s.count} notes: ${s.parts.join(", ")}`;
  const W = cv.clientWidth, H = cv.clientHeight; if (!W) return; const g = sizeCanvas(cv, W, H);
  if (s.kind === "midi") { const lo = Math.min(...s.notes.map(n => n[2])) - 1, hi = Math.max(...s.notes.map(n => n[2])) + 1, h = Math.max(2, Math.min(5, H / (hi - lo + 1))); for (const [at, long, note, part] of s.notes) { g.fillStyle = FL_INKS[part % FL_INKS.length]; g.fillRect(at / s.bars * W, (1 - (note - lo) / (hi - lo)) * (H - h), Math.max(1.6, long / s.bars * W - .8), h); } }
  else { const n = Math.floor(W / 3); g.fillStyle = "#ff8a3d"; for (let i = 0; i < n; i++) { const from = Math.floor(i / n * s.peaks.length), to = Math.max(from + 1, Math.floor((i + 1) / n * s.peaks.length)), v = Math.max(0, ...s.peaks.slice(from, to)), h = Math.max(1.5, Math.sqrt(v) * H); g.fillRect(i * 3, (H - h) / 2, 2, h); } }
}
function flStop() { FLS.hear = (FLS.hear || 0) + 1; for (const x of $$(".fl-row.on")) x.classList.remove("on", "sounding", "getting"); FLS.on = ""; const { src, gain } = FLS; FLS.src = null; FLS.line?.cancel(); if (src) { const A = ctx(); src.onended = null; gain.gain.setTargetAtTime(0, A.currentTime, .02); src.stop(A.currentTime + .15); } }
/** Plays a file from `part` (0 to 1) of its length. A MIDI file is played on the sounds it would get in the song. */
async function flHear(row, part = 0) {
  const f = row.flFile; flStop(); const turn = FLS.hear; FLS.on = f.path; row.classList.add("on", "getting"); if (f.kind === "midi" && playing) stopSong();
  try {
    let buf = FLS.sounds.get(f.path); if (!buf) { const r = await fetch("/api/v1/files/audio?path=" + encodeURIComponent(f.path), { cache: "no-store", headers: { "X-Fruity-Token": TOKEN } }); if (!r.ok) throw new Error((await r.json().catch(() => ({}))).detail || "gone"); buf = await ctx().decodeAudioData(await r.arrayBuffer()); if (FLS.sounds.size > 16) FLS.sounds.delete(FLS.sounds.keys().next().value); FLS.sounds.set(f.path, buf); }
    if (turn !== FLS.hear) return; const A = ctx(), s = A.createBufferSource(), g = A.createGain(), all = Math.max(.05, FLS.shapes.get(f.path)?.seconds || buf.duration), from = Math.min(part * all, buf.duration * .98); s.buffer = buf; g.gain.value = FLS.vol; s.connect(g).connect(RC.bus); s.onended = flStop; s.start(0, from); FLS.src = s; FLS.gain = g;
    row.classList.remove("getting"); row.classList.add("sounding"); const end = Math.min(all, buf.duration); FLS.line = $(".fl-at", row).animate([{ left: `${from / all * 100}%` }, { left: `${end / all * 100}%` }], { duration: Math.max(1, (end - from) * 1000), fill: "forwards" });
  } catch { if (turn === FLS.hear) { flStop(); toast(`${f.name} can't be played`, true); } }
}
/** A file of this PC onto the playlist: where it was dropped, or on a free track at the start. */
async function flUse(path, lane = freeLane(), start = Math.floor(startBar)) {
  flStop(); job("working", "Bringing it in"); let r; try { await save(); r = await api("POST", "/files/use", { path, lane, start }, { quiet: true }); } catch (e) { return job("error", e.message); }
  LIB = null; await pullSong(r.clips); await loadChannels(); if (!shows("playlist")) goView("playlist"); landClips(r.clips); job("done", r.kind === "midi" ? `Placed ${r.parts.join(", ")}` : `${r.name} is on track ${r.lane + 1}`);
  if (r.tempo) say(`${r.parts.join(", ")} from a MIDI file.`, [[`Use its tempo, ${r.tempo}`, () => sendTempo(r.tempo)], ["Dismiss", dismiss]]);
}

// ── whose tempo, whose key ───────────────────────────────────────────────
/** A row of a clip's menu: the playlist's or its own. Nothing is lit where the clips differ. */
function ftRow(clips, what, name) {
  const row = el("div", "fit-row"), of = (c) => { const p = P.patterns.find(x => x.id === c.pattern), o = (p && p.own) || {}; const said = o[what === "tempo" ? "paced" : "keyed"]; return said || (what === "tempo" && auIs(p) ? "own" : what === "key" && auIs(p) ? "own" : "song"); };
  const now = new Set(clips.map(of)), one = now.size === 1 ? [...now][0] : "", own = clips.length === 1 ? (P.patterns.find(x => x.id === clips[0].pattern) || {}).own || {} : {}, was = what === "tempo" ? (own.tempo ? `${Math.round(own.tempo * 10) / 10} BPM` : "") : own.key || "";
  row.append(el("span", "", name), ...[["song", "Playlist", what === "tempo" ? `${Math.round((P.tempo || 120) * 10) / 10} BPM` : P.key || "The key of the song"], ["own", "Original", was || (what === "tempo" ? "The tempo it was made in" : "The key it was made in")]].map(([v, t, tip]) => { const b = btn(t, one === v ? "on" : "", () => { $("#menu").hidden = true; ftDo(clips, { [what]: v }); }, tip); b.ariaPressed = one === v; return b; })); return row;
}
function ftMenu(clips) {
  const some = clips.filter(c => c.pattern && P.patterns.some(p => p.id === c.pattern)); if (!some.length || !P.rack.length) return [];
  const box = el("div", "fit"), up = some.some(c => P.clips.some(x => x.lane < c.lane)), b = btn("Match the track above", "", () => { $("#menu").hidden = true; ftDo(some, { above: true }); }, up ? "The tempo, key and beat of the clip above it" : "There's no clip on a track above"); b.disabled = !up;
  box.append(ftRow(some, "tempo", "Tempo"), ftRow(some, "key", "Key"), b); return [box];
}
async function ftDo(clips, how) {
  if (ftDo.busy) return; ftDo.busy = true; job("working", how.above ? "Matching the track above" : "Fitting it"); let r;
  try { await save(); r = await api("POST", "/studio/fit", { clips: clips.map(c => c.id), ...how }, { quiet: true }); } catch (e) { return job("error", e.message); } finally { ftDo.busy = false; }
  await pullSong(r.clips); await loadChannels(); landClips(r.clips); const t = r.told[0] || {}, n = r.told.length, bpm = `${Math.round(t.tempo * 10) / 10} BPM`;
  job("done", n > 1 ? `${n} clips fitted` : how.above ? `Matched to ${t.above}: ${[t.no_tempo ? "" : bpm, t.no_key ? "" : t.key].filter(Boolean).join(", ")}` : how.tempo ? bpm : t.key || "Its own key");
  if (n === 1 && how.above && (t.no_key || t.no_tempo)) say(t.no_key && t.no_tempo ? "It has no clear tempo or key of its own, so only its place could change." : t.no_key ? "No clear key was heard in it, so its pitch stayed." : "It's too short to have a tempo, so its length stayed.", [["Undo", () => { dismiss(); timeTravel(undo, redo); }], ["Dismiss", dismiss]]);
}

// ── notes into audio ─────────────────────────────────────────────────────
/** One recording that starts with its clip: there is nothing to turn into sound. */
const auIs = (p) => !!p && !Object.values(p.roll || {}).some(n => n.length) && Object.entries(p.rows).every(([ch, row]) => row.every((v, i) => !v || !i) && isSample((P.rack[ch] || {}).sound) && (p.bars > 1 || P.rack[ch].cut));
const auMenu = (clips) => { const ids = clips.filter(c => c.pattern && !auIs(P.patterns.find(p => p.id === c.pattern))).map(c => c.id); return ids.length ? [[ids.length > 1 ? `Turn ${ids.length} into audio` : "Turn into audio", () => toAudio(ids)]] : []; };
async function toAudio(ids) {
  if (toAudio.busy) return; toAudio.busy = true; job("working", "Turning it into audio"); let r; if (playing) stopSong();
  try { await save(); r = await api("POST", "/studio/bounce", { clips: ids }, { quiet: true }); } catch (e) { return job("error", e.message); } finally { toAudio.busy = false; }
  LIB = null; await pullSong(r.clips); await loadChannels(); landClips(r.clips); job("done", r.clips.length > 1 ? `${r.clips.length} clips are audio now` : "It's audio now");
  say("It plays through the same mixer tracks as before. The notes are still in the pattern list.", [["Undo", () => { dismiss(); timeTravel(undo, redo); }], ["Dismiss", dismiss]]);
}
