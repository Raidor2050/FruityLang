// "Look up MIDI" on the song screen: a MIDI file of the song itself, played beside the video.
// The files come from the user's own folders and from BitMidi; one is fetched when it is picked.
// "Match" listens to what the computer plays for a few seconds (which notes and strikes, never the
// sound), finds where the file lies on the video, its speed and its key, and from then on the video
// is the clock: the MIDI follows it, wherever it is paused or moved to.
"use strict";

const TN = {
  who: "", open: false, rows: null, busy: "", why: "", song: null, row: null, line: [], shift: 0, sure: null, nudge: 0, spots: [], step: 0, asked: 0,
  loud: +(localStorage.tnLoud ?? 80), key: +(localStorage.tnKey ?? 2), run: null, d: null, held: false, page: null, duo: null, off: "", audio: [], st: null, all: false,
};
const TN_GM = (p) => p <= 36 ? 36 : p <= 40 ? 38 : [42, 44, 70, 54, 69].includes(p) ? 42 : p === 46 || p >= 49 ? 46 : 45;

/** The song on the screen changed: its MIDI goes with it. */
function tnFor(s) {
  const who = s ? refWho(s) : ""; if (who === TN.who) return; tnHush();
  Object.assign(TN, { who, open: false, off: "", rows: null, busy: "", why: "", song: null, row: null, line: [], shift: 0, sure: null, nudge: 0, spots: [], step: 0, page: null }); TN.asked++;
}
const tnOn = () => !!(TN.song && REF.song && refWho(REF.song) === TN.who);

// ── finding one ───────────────────────────────────────────────────────────
function tnButton() {
  const b = btn("", "ref-look tn-look" + (TN.busy === "find" ? " busy" : "") + (TN.open ? " on" : ""), () => { TN.open = !TN.open; REF.earOpen = false; if (TN.open && !TN.rows) tnFind(); else refRender(); }, "MIDI files of this song: hear one with the video, or put it in your playlist");
  b.append(el("b", "", TN.busy === "find" ? "Looking for MIDI" : "Look up MIDI")); b.setAttribute("aria-expanded", TN.open); return b;
}
async function tnFind() {
  const s = REF.song, turn = ++TN.asked; TN.busy = "find"; TN.why = ""; refRender();
  try { const r = await api("GET", `/songs/midi?title=${encodeURIComponent(s.title)}&artist=${encodeURIComponent(s.artist || "")}`, undefined, { quiet: true }); if (turn !== TN.asked) return; TN.rows = r.results; TN.why = r.why; TN.audio = r.audio || []; tnStemState(); }
  catch (e) { if (turn !== TN.asked) return; TN.rows = []; TN.why = e.message; }
  TN.busy = ""; refRender();
}
async function tnPick(row) {
  const s = REF.song, turn = ++TN.asked, play = !!TN.run; TN.busy = row.id; tnHush(); refRender();
  try {
    const r = await api("POST", "/songs/midi/read", { ...row, title: s.title, artist: s.artist || "" }, { quiet: true }); if (turn !== TN.asked) return;
    Object.assign(TN, { song: r, row, line: [], shift: 0, sure: null, nudge: 0, page: null, busy: "", off: "" }); TN.flat = r.parts.flatMap(p => p.notes.map(n => ({ part: p.part, n }))).sort((a, b) => a.n[4] - b.n[4]);
    refHush(); TN.all = false; REF.pvAt = performance.now(); refRender(); refBar(); if (TN.spots.length) await tnCompare(); if (play) tnPlay(true);
  } catch (e) { if (turn !== TN.asked) return; TN.busy = ""; toast(e.message, true); refRender(); }
}
function tnDrop() { tnHush(); Object.assign(TN, { song: null, row: null, line: [], sure: null, page: null }); REF.pv = null; REF.pvKey = ""; refRender(); refBar(); }

// ── where it lies on the video ────────────────────────────────────────────
const tnPace = () => { const l = TN.line; return l.length > 1 ? (l.at(-1)[1] - l[0][1]) / (l.at(-1)[0] - l[0][0]) : 1; };
/** The file's second at a second of the video, and back. */
function tnFile(v) { const [a, b] = TN.line[0] || [0, 0]; return b + (v - a) * tnPace() + TN.nudge; }
function tnVideo(m) { const [a, b] = TN.line[0] || [0, 0]; return a + (m - TN.nudge - b) / tnPace(); }
/** The video's own clock, between its reports. */
const tnNow = () => TN.d === null ? REF.t : TN.d + performance.now() / 1000;
const tnWait = (ms) => new Promise(r => setTimeout(r, ms));
async function tnUntil(test, ms) { const end = performance.now() + ms; while (performance.now() < end) { if (test()) return true; await tnWait(60); } return false; }

/** Listen to two places in the video, far apart, and compare the file with them. */
async function tnMatch() {
  const s = REF.song, turn = ++TN.asked, back = REF.t, stopped = () => turn !== TN.asked || !REF.open || !REF.now || refWho(REF.now) !== TN.who; tnHush(); refHush(); if (playing) stop();
  const loud = REF.loud; if (loud < 5) refLoud(15); TN.busy = "match"; TN.off = ""; TN.step = 0; TN.spots = []; refRender();
  try {
    refVideo(REF.vid === "full" ? "full" : "up", true); if (!await tnUntil(() => REF.playing && TN.d !== null && REF.d > 20 || stopped(), 12000)) throw new Error(REF.why || "The video didn't start, so there's nothing to match with"); if (stopped()) return;
    for (const share of [.24, .68]) {
      const to = REF.d * share; refYT({ seek: to, play: 1 }); TN.step++; refRender();
      if (!await tnUntil(() => REF.playing && !TN.held && Math.abs(tnNow() - to) < 6 && tnNow() - to > .9 || stopped(), 12000)) throw new Error("The video stopped while it was matched. Try again"); if (stopped()) return;
      const t = tnNow(), r = await api("POST", "/songs/midi/hear", { seconds: 9 }, { quiet: true }); if (stopped()) return; const moved = tnNow() - t - r.seconds - r.began;
      if (!REF.playing || Math.abs(moved) > .6) throw new Error("The video paused while it was matched. Try again"); TN.spots.push({ heard: r.heard, t: t + r.began });
    }
    await tnCompare(); if (stopped()) return; refYT({ seek: back }); if (TN.sure >= .25) tnPlay(true);
  } catch (e) { if (turn === TN.asked) { TN.spots = []; TN.off = e.message; } }
  finally { if (loud < 5) refLoud(loud); if (turn === TN.asked) { TN.busy = ""; refRender(); } }
}
async function tnCompare() {
  const r = await api("POST", "/songs/midi/match", { id: TN.song.id, spots: TN.spots, tempo: REF.song.tempo || null }, { quiet: true }); TN.sure = r.sure; TN.nudge = 0;
  if (r.sure >= .25) { TN.line = r.at; TN.shift = r.shift; } else { TN.line = []; TN.shift = 0; } refRender();
}
function tnNudge(by) { TN.nudge = Math.round((TN.nudge + by) * 1000) / 1000; tnAgain(); refRender(); }

// ── playing it: with the video, or by itself ──────────────────────────────
function tnPlay(video) {
  if (!TN.song) return; tnHush(); refHush(); if (playing) stop(); refAudio = refAudio || new AudioContext(); refAudio.resume();
  const squeeze = refAudio.createDynamicsCompressor(), out = refAudio.createGain(); out.gain.value = TN.loud / 100 * .8; out.connect(squeeze).connect(refAudio.destination);
  TN.run = { video, out, t0: refAudio.currentTime + .1, from: 0, era: null, next: 0, timer: setInterval(tnTurn, 60) };
  if (video) { if (!REF.playing) refPlayPause(); } else if (REF.playing) refYT({ pause: 1 });
  refNames(); refBar(); refSpin(); tnShow();
}
/** The panel again, in place: it rises only when it is opened, and its list stays where it was scrolled. */
function tnShow() { const old = $("#ref-more .tn"); if (!TN.open || REF.earOpen || !old) return; const at = $(".tn-list", old).scrollTop, now = tnPanel(); now.classList.add("still"); $("#ref-more").replaceChildren(now); $(".tn-list", now).scrollTop = at; }
function tnHush() { const r = TN.run; if (!r) return; TN.run = null; clearInterval(r.timer); tnCut(r); setTimeout(() => r.out.disconnect(), 300); refNames(); refBar(); tnShow(); }
function tnCut(r) { const e = r.era; if (!e) return; r.era = null; for (const g of Object.values(e)) { g.gain.cancelScheduledValues(0); g.gain.setTargetAtTime(0, refAudio.currentTime, .015); setTimeout(() => g.disconnect(), 200); } }
const tnAgain = () => { if (TN.run) tnCut(TN.run); };
/** The file's second that sounds now, or null while nothing should. */
function tnAt() {
  const r = TN.run; if (!r) return null; if (!r.video) return refAudio.currentTime - r.t0;
  return REF.playing && !TN.held && TN.d !== null && REF.now && refWho(REF.now) === TN.who ? tnFile(tnNow()) : null;
}
/** Every 60 ms: the notes of the next third of a second. */
function tnTurn() {
  const r = TN.run, m = tnAt(); if (!r) return; if (m === null) { tnCut(r); return; } const A = refAudio, pace = r.video ? tnPace() : 1, late = r.video ? (A.outputLatency || 0) : 0;
  if (!r.era) { r.era = {}; for (const id in REF_PARTS) { const g = r.era[id] = A.createGain(); g.gain.value = +REF.parts.has(id); g.connect(r.out); } let a = 0, b = TN.flat.length; while (a < b) { const c = (a + b) >> 1; if (TN.flat[c].n[4] < m - .02) a = c + 1; else b = c; } r.next = a; }
  const to = m + .34 * pace; for (; r.next < TN.flat.length && TN.flat[r.next].n[4] < to; r.next++) {
    const { part, n } = TN.flat[r.next], at = A.currentTime + (n[4] - m) / pace - late; if (at < A.currentTime - .03) continue; const drum = part === "drums";
    refVoice(part, [0, 0, drum ? TN_GM(n[2]) : n[2] + TN.shift, n[3]], Math.max(A.currentTime, at), Math.min(8, n[5] / pace), r.era[part]);
  }
  if (!r.video && m > TN.song.seconds + 1) tnHush();
}
addEventListener("message", (e) => {
  if (!/^http:\/\/localhost:\d+$/.test(e.origin) || !e.data) return; const m = e.data; if ("state" in m) { TN.held = m.state !== 1; if (TN.held) { tnAgain(); TN.d = null; } if (m.state === 2 && TN.duo) tnDuoEnd(); }
  if (typeof m.t === "number" && !TN.held) { const d = m.t - performance.now() / 1000; if (TN.d === null || Math.abs(d - TN.d) > .12) { if (TN.d !== null) tnAgain(); TN.d = d; } else TN.d += (d - TN.d) * .2; if (TN.duo) tnDuoKeep(); }
});

// ── real stems, from the user's own copy of the song ───────────────────────
async function tnStemState() { try { TN.st = await api("GET", "/songs/stems", undefined, { quiet: true }); tnShow(); } catch { /* no splitter */ } }
function tnStems(e) {  // how far the splitter is
  const was = TN.st || {}; TN.st = { ...was, ...e, model: was.model || e.phase === "working" || e.phase === "done" }; if (e.phase === "error") toast(e.text, true);
  if (e.phase === "done") { TN.st.phase = ""; if (TN.stemsFor === TN.who && REF.open) { TN.open = true; tnPick({ id: e.id, name: `${e.name}, real stems`, from: "Your stems" }).then(tnFind); } else toast(`The stems of ${e.name} are ready`); }
  const old = $("#ref-more .tn-stems"); if (e.phase === was.phase && old) { tnStemFar(old); return; } tnShow();  // only the bar moves: the panel stays as it is
}
function tnStemFar(box) {
  const st = TN.st, bar = $(".tn-bar", box), say = $("small", box); if (!bar || !say) return; const pc = Math.round((st.done || 0) * 100); bar.style.setProperty("--p", pc + "%");
  const now = performance.now(), run = TN.far && TN.far.phase === st.phase && TN.far.done <= st.done ? TN.far : (TN.far = { phase: st.phase, done: st.done || 0, from: now, first: st.done || 0 }); if (st.done > run.done) { run.done = st.done; run.left = (now - run.from) / (st.done - run.first) * (1 - st.done) / 60000; }
  const text = st.phase === "working" && !pc ? "Getting started" : `${pc}%${run.left >= 1 ? `, about ${Math.round(run.left)} min left` : run.left ? ", nearly there" : ""}`; box.title = st.phase === "model" ? "Getting the splitter" : "Taking it apart"; if (say.textContent !== text) say.textContent = text;
}
function tnSplit(file) {
  const s = REF.song, go = () => { TN.stemsFor = TN.who; api("POST", "/songs/stems", { path: file.path, title: s.title, artist: s.artist || "", fetch: true }, { quiet: true }).then(r => { TN.st = r; tnShow(); }).catch(e => toast(e.message, true)); };
  if (TN.st.model) go(); else say(`Splitting a song needs a model that isn't here yet: HT-Demucs, ${Math.round(TN.st.size / 1e6)} MB, from Hugging Face. It is downloaded once and then works without the internet.`, [["Download it and split", () => { dismiss(); go(); }], ["Not now", dismiss]]);
}
async function tnOwn(f) { try { const r = await api("POST", `/songs/stems/file?name=${encodeURIComponent(f.name)}`, f, { quiet: true }); TN.audio = [r, ...TN.audio.filter(x => x.path !== r.path)]; tnShow(); tnSplit(r); } catch (e) { toast(e.message, true); } }
function tnStemRow() {
  const box = el("div", "tn-stems"), st = TN.st, busy = st.phase === "model" || st.phase === "working"; box.append(el("b", "", "Real stems"));
  if (busy) { const p = el("span", "tn-bar"); box.append(p, el("small"), btn("Stop", "ref-pill", () => api("DELETE", "/songs/stems").then(r => { TN.st = { ...r, phase: "" }; tnShow(); }).catch(quietly))); tnStemFar(box); return box; }
  for (const a of TN.audio.slice(0, 2)) box.append(btn(`Split ${a.name.length > 30 ? a.name.slice(0, 28) + "…" : a.name}`, "ref-pill", () => tnSplit(a), a.path));
  const pick = el("input"); pick.type = "file"; pick.accept = ".wav,.mp3,.flac,.ogg,.aif,.aiff"; pick.hidden = true; pick.onchange = () => pick.files[0] && tnOwn(pick.files[0]); box.append(btn(TN.audio.length ? "Another file" : "Split your copy of the song", "ref-pill", () => pick.click(), "A WAV, MP3, FLAC or OGG of this song from your PC, taken apart into drums, bass, vocals and the rest"), pick);
  return box;
}

// ── on the screen ─────────────────────────────────────────────────────────
function tnPanel() {
  const box = el("div", "tn"), list = el("div", "tn-list"), top = el("div", "tn-top"), shut = btn("Close", "ref-small", () => { TN.open = false; refRender(); }, "Close (the MIDI stays)"); top.append(el("b", "", "MIDI of this song"), shut); box.append(top, list);
  if (TN.busy === "find") list.append(el("small", "tn-say", "Looking through your files and BitMidi"));
  else if (TN.rows && !TN.rows.length) list.append(el("small", "tn-say", TN.why || "Nobody has shared a MIDI file of this one. A MIDI file in your own folders would show up here."));
  const some = tnOn() && !TN.all ? [TN.row] : TN.rows || [];
  for (const r of some) {
    const on = TN.row && TN.row.id === r.id, b = btn("", "tn-row" + (on ? " on" : "") + (TN.busy === r.id ? " busy" : ""), () => (on ? tnDrop() : tnPick(r)), on ? "Put it away" : r.from === "BitMidi" ? "Get this file from BitMidi" : r.path || "");
    b.append(el("i"), el("b", "", r.name), el("small", "", on ? `${refBpm(TN.song.tempo)} BPM   ${TN.song.key ? refShort(TN.song.key) : ""}   ${TN.song.parts.length} parts` : r.from + (r.plays ? `   ${r.plays.toLocaleString()} plays` : ""))); list.append(b);
  }
  if (tnOn()) {
    const row = el("div", "tn-acts"), withIt = TN.run && TN.run.video, matching = TN.busy === "match";
    const go = btn("", "tn-go" + (withIt ? " on" : ""), () => (withIt ? (tnHush(), refYT({ pause: 1 })) : TN.sure === null && !TN.off ? tnMatch() : tnPlay(true)), TN.row.id.startsWith("s:") ? "The notes of the stems and the video, together" : TN.sure === null ? "Lines the MIDI up with the video first (half a minute, with sound), then plays both" : "The MIDI and the video, together, in the video's own time and key"); go.innerHTML = refSvg(withIt ? "pause" : "play"); go.append(el("span", "", "MIDI with the video")); go.disabled = matching || !REF.song.video;
    const m = btn(matching ? `Listening ${TN.step} of 2` : TN.sure === null ? "Match to the video" : "Match again", "ref-pill" + (matching ? " busy" : ""), () => tnMatch(), "Listens to two places in the video and lines the MIDI up with it. About half a minute, with sound"); m.disabled = matching || !REF.song.video;
    const less = btn("‹", "ref-pill tn-step", () => tnNudge(.02), "The MIDI 20 ms earlier"), more = btn("›", "ref-pill tn-step", () => tnNudge(-.02), "The MIDI 20 ms later"); less.ariaLabel = "Earlier"; more.ariaLabel = "Later";
    const v = el("input", "rb-vol tn-vol"); v.type = "range"; v.min = 0; v.max = 100; v.value = TN.loud; v.ariaLabel = v.title = "Volume of the MIDI"; v.style.setProperty("--v", TN.loud + "%"); v.oninput = () => { TN.loud = +v.value; localStorage.tnLoud = TN.loud; v.style.setProperty("--v", TN.loud + "%"); if (TN.run) TN.run.out.gain.setTargetAtTime(TN.loud / 100 * .8, refAudio.currentTime, .02); };
    const others = (TN.rows || []).length - 1; if (others > 0) list.append(btn(TN.all ? "Only this one" : `${others} other file${others > 1 ? "s" : ""}`, "ref-small tn-more", () => { TN.all = !TN.all; refRender(); }));
    const low = el("div", "tn-low"); low.append(el("small", "tn-say" + (TN.off && !TN.busy || TN.sure !== null && TN.sure < .25 ? " bad" : ""), tnSay()), v); row.append(go, m, less, more); box.append(row, low); if (!TN.row.id.startsWith("s:")) box.append(tnKeyRow());
  }
  if (TN.st && TN.st.able && TN.rows) box.append(tnStemRow());
  return box;
}
function tnSay() {
  if (TN.busy === "match") return "Listening to the video. Leave it playing"; if (TN.off) return TN.off; if (TN.sure === null) return "Press play: it is lined up with the video first, so it plays just like it";
  if (TN.sure < .25) return "It doesn't sound like this video. Try another file, or another upload of the song";
  const bits = [TN.sure >= .4 ? "Matched" : "Probably matched"], p = (tnPace() - 1) * 100; if (Math.abs(p) >= .3) bits.push(`runs ${Math.abs(p).toFixed(1)}% ${p > 0 ? "faster" : "slower"}`); if (TN.shift) bits.push(`${Math.abs(TN.shift)} semitone${Math.abs(TN.shift) > 1 ? "s" : ""} ${TN.shift > 0 ? "up" : "down"}`); if (TN.nudge) bits.push(`${Math.round(Math.abs(TN.nudge) * 1000)} ms ${TN.nudge > 0 ? "earlier" : "later"}`); return bits.join(", ");
}
/** The lanes show eight bars of the file at a time, the ones that are playing. */
function tnSheet() {
  const m = tnAt() ?? (REF.playing && TN.d !== null ? tnFile(tnNow()) : null), c = TN.song.clock; let step = 0; if (m !== null) { let i = 1; while (i < c.length - 1 && c[i][1] < m) i++; const [a, s] = c[i - 1], [b, t] = c[i]; step = a + (m - s) * (b - a) / ((t - s) || 1); }
  const first = Math.max(0, Math.floor(Math.max(0, step) / 128)); if (!TN.page || TN.page.first !== first || TN.page.id !== TN.song.id) {
    const lo = first * 128, parts = Object.keys(REF_PARTS).map(id => ({ part: id, name: REF_PARTS[id][0], notes: TN.song.parts.filter(p => p.part === id).flatMap(p => p.notes.filter(n => n[0] >= lo && n[0] < lo + 128)).map(n => [n[0] - lo, Math.min(n[1], 128 - n[0] + lo), n[2], n[3]]) })), fresh = !TN.page || TN.page.id !== TN.song.id;
    TN.page = { first, id: TN.song.id, bars: 8, chords: Array.from({ length: 8 }, (_, i) => String(lo / 16 + i + 1)), parts, pace: TN.song.tempo }; REF.pvAt = fresh ? performance.now() : -1e9;
  }
  REF.pv = TN.page; REF.pvKey = ""; return m === null ? -1 : Math.max(0, step - first * 128);
}
/** How far from the song's own key it goes to the playlist, in semitones. Stems are sound: they stay. */
const tnKey = () => TN.row && TN.row.id.startsWith("s:") ? 0 : TN.key;
const tnKeySays = (k) => k ? `${Math.abs(k)} semitone${Math.abs(k) > 1 ? "s" : ""} ${k > 0 ? "up" : "down"}` : "Same key";
function tnKeyRow() {
  const row = el("div", "tn-key"), says = el("b", "", tnKeySays(TN.key)), move = (by) => { TN.key = Math.max(-6, Math.min(6, TN.key + by)); localStorage.tnKey = TN.key; says.textContent = tnKeySays(TN.key); if (!still.matches) spring(says, [{ opacity: .2, transform: `translateY(${by > 0 ? 8 : -8}px)` }, { opacity: 1, transform: "none" }], { ms: 320 }); };
  const down = btn("−", "ref-pill tn-step", () => move(-1), "A semitone lower"), up = btn("+", "ref-pill tn-step", () => move(1), "A semitone higher"); down.ariaLabel = "Lower"; up.ariaLabel = "Higher";
  row.append(el("small", "", "Key in your playlist"), down, says, up); row.title = "The notes are the same, moved to another key. Beside the video it plays in the video's key"; return row;
}
async function tnSend() {
  const s = REF.song; REF.busy = true; tnHush(); refHush(); refRenderSend();
  try {
    await save(); const line = TN.line.map(([v, m]) => [v, m + TN.nudge]), r = await api("POST", "/songs/midi/send", { id: TN.song.id, title: s.title, artist: s.artist || "", video: s.video || "", at: line, shift: TN.shift + tnKey(), use_tempo: refUseTempo() }, { quiet: true });
    await pullSong(r.clips); if (r.used_tempo) setTempo(r.tempo); loadChannels(); REF.pinned = true; refVideo("down"); refToggle(false); goView("playlist"); landClips(r.clips); refBar();
    if (r.stems) say(`The stems of "${s.title}" are on ${r.parts.length} tracks${r.used_tempo ? `, at ${refBpm(r.tempo)} BPM` : ""}${r.key ? `, in ${r.key}` : ""}. The recording belongs to its owners, so ask them before you release anything with it.`, [["Dismiss", dismiss]]); else say(`"${TN.row.name}" is in your playlist: ${r.parts.length} parts${r.key ? `, in ${r.key}` : ""}${r.used_tempo ? `, at ${refBpm(r.tempo)} BPM` : ""}. The file was made by a fan and the song belongs to its writers, so ask them before you release anything with it.${r.remarks.length ? ` ${r.remarks.join(". ")}.` : ""}`, [["Finish the mix", () => { dismiss(); goView("mixer"); finishMix(); }], ["Open the notes", () => goView("roll")], ["Dismiss", dismiss]]);
  } catch (e) { toast(e.message, true); }
  REF.busy = false; if (REF.song) refRenderSend();
}

// ── the playlist and the video together ───────────────────────────────────
/** The clips that came from a matched MIDI file, for the song in the bar: where each bar is on the video. */
function tnPlaced() {
  const s = REF.now; if (!s || !s.video) return null; for (const c of P.clips) { const p = pat(c.pattern), src = p && p.source; if (src && src.at && src.video === s.video) return { at: src.at.split(" ").map(x => x.split(":").map(Number)), pace: +src.pace }; } return null;
}
function tnDuo() {
  if (TN.duo) { tnDuoEnd(); stop(); return; } const placed = tnPlaced(); if (!placed) return; const bpm = +$("#bpm").value;
  if (Math.abs(bpm / placed.pace - 1) > .002) { say(`The video runs at ${refBpm(placed.pace)} BPM and your song at ${refBpm(bpm)}. They can only play together at the same tempo.`, [[`Use ${refBpm(placed.pace)} BPM`, () => { dismiss(); setTempo(placed.pace); $("#bpm").dispatchEvent(new Event("change")); setTimeout(tnDuo, 400); }], ["Dismiss", dismiss]]); return; }
  hearMode("song"); const [v, step] = placed.at[0]; TN.duo = { zero: v - step * 15 / placed.pace, lead: .25, sought: 0, tries: 0 }; refVideo("up", true); refYT({ seek: Math.max(0, tnDuoWant(startBar * 16)), play: 1 }); refBar();
  tnUntil(() => REF.playing && !TN.held || !TN.duo, 12000).then(ok => { if (TN.duo && ok) { TN.duo.on = performance.now(); play(); } else if (TN.duo) { tnDuoEnd(); toast(REF.why || "The video didn't start", true); } });
}
const tnDuoWant = (step) => TN.duo.zero + step * 15 / +$("#bpm").value;
/** Your song is the clock here. The video is moved when it is off by more than an ear would miss. */
function tnDuoKeep() {
  const d = TN.duo, now = performance.now(); if (!playing) { if (d.ran) tnDuoEnd(); return; } d.ran = now; if (now - d.sought < 1400 || now - d.on < 900 || !GLIDE.at) return;
  const step = (bar + GLIDE.frac) * 16 + (now - GLIDE.at) / 1000 * +$("#bpm").value / 15, off1 = tnNow() - tnDuoWant(step); (d.off = d.off || []).push(off1); if (d.off.length < 5) return;  // one look can be wrong: the middle of five isn't
  const off = [...d.off].sort((a, b) => a - b)[2]; d.off = []; if (Math.abs(off) < .05 || (d.tries > 3 && Math.abs(off) < .12)) return;
  if (d.sought && Math.abs(off) < 1) d.lead = Math.max(0, d.lead - off * .9);  // a jump takes the video a moment: aim that much ahead
  d.sought = now; d.tries++; refYT({ seek: Math.max(0, tnNow() - off + d.lead) });
}
function tnDuoEnd() { if (!TN.duo) return; TN.duo = null; refYT({ pause: 1 }); refBar(); }
