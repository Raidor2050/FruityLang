// A loop session: a few bars go round, and everything you play joins in on the next time round.
// The page keeps the time (record.js has the clock). Synths and sounds that are open in FL are
// played there, a moment early so they land on the beat; the rest is played here.
"use strict";

const LS = { on: false, rec: false, bars: +localStorage.loopBars || 4, layers: [], zero: 0, len: 0, timer: 0, sent: 0, live: false, beats: 0, song: false, sideWas: "", deal: new Map() };
const loopMode = () => document.getElementById("record").classList.contains("looping");
const stepLen = () => LS.len / (LS.bars * STEPS);

function setLoopMode(on) {
  if (on === loopMode()) return; if (!on) loopStop(); if (RC.phase !== "idle") recCancel(); $("#record").classList.toggle("looping", on); $("#rec-loop").classList.toggle("on", on); $("#rec-loop").ariaPressed = on;
  if (on) { LS.sideWas = side; if (view !== "record") goView("record"); if (RC.src !== "keys") $('#rec-src [data-src="keys"]').click(); showSide("loop"); if (!LS.layers.length) LS.song = P.clips.some(c => c.start < RC.start + LS.bars && c.start + c.bars > RC.start); spring($("#loop-box"), [{ transform: "translateY(80px)", opacity: 0 }, { transform: "none", opacity: 1 }]); }
  else if (side === "loop") showSide(LS.sideWas && LS.sideWas !== "loop" ? LS.sideWas : "sounds", false);
  renderRecord(); renderLoop();
}

// ── going round ──────────────────────────────────────────────────────────
async function loopStart() {
  if (LS.on || RC.phase !== "idle") return; ctx(); RC.phase = "ready"; RC.note = null; renderRecord(); const run = (RC.run = {}), gone = () => run !== RC.run || !loopMode(); let r, samples = null;
  try {
    if (playing || TRY.playing) stop(); hush(); if (RC.src === "mic" && !(await openMic())) throw new Error(RC.note ? RC.note.text : "The microphone didn't start");
    await save(); r = await api("POST", "/record/ready", { start: RC.start }, { quiet: true }); const ch = chan(); if (RC.src === "keys" && !ch) throw new Error("Add a sound to play first"); if (RC.src === "keys" && !r.fl && !APART && !isSample(soundOf(ch))) throw new Error(`${ch.name} is a synth, so it sounds in FL Studio. Press Open in FL`);
    LS.live = r.fl || (APART && LY.list.length > 0); if (r.tempo) setTempo(r.tempo); LS.len = LS.bars * barLen();
    if (LS.song && r.backing === "fl") await api("POST", "/transport/play", { mode: "song", start: RC.start, loop: LS.bars, hold: true }); if (LS.song && r.backing === "studio") samples = await playSamples(RC.start, LS.bars);
    if (gone()) { RC.phase = "idle"; return; }
  } catch (e) { RC.phase = "idle"; toast(e.message, true); renderRecord(); return; }
  const c = RC.ctx, beat = LS.len / LS.bars / 4, lead = Math.min(.5, +(localStorage.flLead ?? .08)); LS.beats = RC.count * 4; LS.zero = c.currentTime + .15 + LS.beats * beat + (LS.beats ? 0 : lead); LS.sent = LS.zero - .001; LS.next = -LS.beats; LS.samples = samples; LS.pass = -1; LS.seen = []; LS.fl = LS.song && r.backing === "fl"; LS.deal.clear();
  if (LS.layers.some(l => l.buf && Math.abs(l.len - LS.len) > .005)) { LS.layers = LS.layers.filter(l => !l.buf); toast("The tempo changed, so your recordings no longer fit and were removed"); } LS.layers.forEach(l => { if (l.buf) l.pass = l.played = -1; });
  RC.tape = RC.src === "mic" ? [] : null; RC.log = []; RC.phase = "loop"; LS.on = LS.rec = true; LS.recFrom = LS.zero; LS.timer = setInterval(loopPump, 25); if (LS.fl) LS.go = setTimeout(() => api("POST", "/transport/go").catch(quietly), Math.max(0, (LS.zero + outLag() - lead - ctxNow()) * 1000)); document.body.classList.add("sounding"); $("#play").classList.add("on"); renderRecord(); renderLoop();
}
/** The tempo moved under a running loop: go round again at the new one. */
function loopTempo() { if (!LS.on) return; clearTimeout(LS.later); LS.later = setTimeout(() => { if (LS.on && Math.abs(LS.len - LS.bars * barLen()) > .005) { loopStop(); loopStart(); } }, 300); }
function loopStop() {
  if (!LS.on) { if (RC.phase === "ready") { RC.run = null; RC.phase = "idle"; } return; } letGo(); LS.on = LS.rec = false; clearInterval(LS.timer); clearTimeout(LS.go); const late = []; LS.deal.forEach(d => { clearTimeout(d.t); late.push(...d.notes.filter(n => !n[2])); }); LS.deal.clear(); if (LS.fl) { api("POST", "/transport/stop").catch(quietly); playing = false; }
  const off = [...late, ...new Set(LS.layers.flatMap(l => (l.notes || []).map(n => `${l.ch}:${n.note}`)))].map(x => (Array.isArray(x) ? x : [...x.split(":").map(Number), 0])); if (LS.live) for (let i = 0; i < off.length; i += 60) tell(off.slice(i, i + 60));
  hush(); RC.tape = null; RC.phase = "idle"; RC.log = []; setPlaying(); renderRecord(); renderLoop();
}
const tell = (notes) => { if (LIVE && LIVE.readyState === 1 && notes.length) LIVE.send(JSON.stringify({ do: "notes", notes, here: !PROJ.open })); };
/** What sounds in the next moment: clicks, the layers, and the song's own samples. */
function loopPump() {
  const c = RC.ctx, beat = LS.len / LS.bars / 4, to = c.currentTime + .14; while (LS.zero + LS.next * beat < to) { const at = LS.zero + LS.next * beat, k = LS.next++; if (at > c.currentTime - .02) { if (k < 0 || RC.metro && !(METRO && LS.fl)) click(Math.max(at, c.currentTime), k % 4 === 0); RC.ripples.push({ t: at + outLag(), strong: k % 4 === 0 }); } }
  const pass = Math.floor((to - LS.zero) / LS.len); if (pass > LS.pass && pass >= 0) { LS.pass = pass; if (LS.samples) LS.samples(LS.zero + pass * LS.len); }
  for (const l of LS.layers) if (!l.mute) {
    if (l.buf) { const at = LS.zero + pass * LS.len; if (pass > l.pass && l.played < pass) { l.played = pass; const late = Math.max(0, c.currentTime + .01 - at); l.voice = sound(l.buf, Math.max(at, c.currentTime + .01), { gain: 1, vel: 127, skip: late }); } continue; }
    for (const n of l.notes) { for (let p = Math.max(0, Math.floor((LS.sent - LS.zero) / LS.len)); p <= pass; p++) { const at = LS.zero + p * LS.len + n.step * stepLen(); if (at > LS.sent && at <= to && at > n.after) give(l, n, at); } }
  }
  LS.sent = Math.max(LS.sent, to); const k = Math.floor((c.currentTime - LS.zero - outLag() - .12) / LS.len) - 1; if (RC.tape && k >= 0 && k !== LS.cut) { LS.cut = k; keepPass(k); }
}
function give(l, n, at) {
  const ch = CH.find(x => x.index === l.ch); if (!ch) return; const ins = P.rack[ch.index], gap = n.len * stepLen();
  if (!LS.live) { if (ins && isSample(ins.sound)) loadBuf(ins.sound).then(b => b && LS.on && sound(b, at, { semis: n.note - ROOT, vel: n.vel, gain: ins.volume ?? .78, cut: ins.cut ? "k" + ch.index : null })); return; }
  const early = outLag() - .02, when = (t, v) => { const key = Math.round(t * 500) + (v ? "on" : "off"), one = [l.ch, n.note, v]; const old = LS.deal.get(key); if (old && old.notes) return old.notes.push(one); const d = { notes: [one] }; LS.deal.set(key, d); d.t = setTimeout(() => { LS.deal.delete(key); if (LS.on) tell(d.notes); }, Math.max(0, (t + early - ctxNow()) * 1000)); };
  when(at, n.vel); when(at + Math.max(.03, gap - .012), 0);
}
/** A note was let go: while recording, it joins the loop. */
function loopNote(e) {
  if (!LS.on || !LS.rec) return; const zero = LS.zero + outLag(), step = stepLen(), total = LS.bars * STEPS; let a = (e.on - zero) / step; if (a < -2 || e.on < LS.recFrom - 2 * step) return; const q = RC.tidy, len = Math.min(total, Math.max(.25, (e.off - e.on) / step)); if (q) a = Math.round(a / q) * q; a = Math.max(0, a);
  const pass = Math.floor(a / total), n = { step: +(a % total).toFixed(3), len: +len.toFixed(3), note: e.note, vel: Math.max(1, Math.round(e.vel)), after: Math.max(e.off, e.on + LS.len * .5) }; let l = LS.layers.find(x => x.ch === e.ch && x.pass === pass && x.run === LS.zero);
  if (!l) { const ch = CH.find(x => x.index === e.ch); if (!ch) return; l = { ch: e.ch, name: ch.name, color: hexOf(ch, null), pass, run: LS.zero, notes: [], mute: LS.layers.some(x => x.ch === e.ch && x.mute) }; LS.layers.push(l); } l.notes.push(n); renderLoop(); renderPads();
}
async function keepPass(k) {
  const from = LS.zero + k * LS.len, tape = RC.tape; if (from < LS.recFrom - .05 || !LS.rec) { trim(from); return; }
  try { const wav = cutTape(from + outLag() + inLag(), LS.len), buf = await RC.ctx.decodeAudioData(await wav.arrayBuffer()); if (!tape) return; const n = LS.layers.filter(l => l.buf).length + 1; LS.layers.push({ name: `Voice ${n}`, color: ["#ff6370", "#ff7ad9", "#ffd84d", "#4fd8ff"][n % 4], buf, wav, len: LS.len, pass: k, played: k, run: LS.zero, mute: false }); renderLoop(); } catch { /* nothing was sung that time round */ }
  trim(from + LS.len * .5);
}
function trim(before) { if (RC.tape) { const f = before * RC.ctx.sampleRate - 48000; RC.tape = RC.tape.filter(([at]) => at > f); } }
/** FL plays the song behind it: keep to FL's time. */
function loopTick(e) {
  if (!LS.on || !LS.fl) return; const bars_ = LS.len / LS.bars, at = (e.bar + e.frac - RC.start) * bars_, round = Math.round((ctxNow() - outLag() - at - LS.zero) / LS.len), off = ctxNow() - at - round * LS.len - (LS.zero + outLag()); LS.seen.push(off); if (LS.seen.length < 14) return; const d = Math.min(...LS.seen); LS.seen = []; if (Math.abs(d) > .4) return; if (Math.abs(d) > .012) { LS.zero += d; LS.recFrom += d; LS.layers.forEach(l => { if (l.run) l.run = LS.zero; }); }
}

// ── changing it ──────────────────────────────────────────────────────────
/** One row per sound, whatever number of times round it was built up in. */
function loopRows() { const rows = []; for (const l of LS.layers) { const r = !l.buf && rows.find(x => x.ch === l.ch && !x.buf); if (r) r.layers.push(l); else rows.push({ ch: l.ch, buf: l.buf, name: l.name, color: l.color, layers: [l], mute: l.mute }); } return rows; }
function undoLoop() { const l = LS.layers.pop(); if (!l) return toast("Nothing to undo"); if (l.voice) try { l.voice.stop(); } catch { /* ended */ } renderLoop(); renderPads(); toast(`Removed the last ${l.buf ? "recording" : `go at ${l.name}`}`); }
function setLoopBars(n) {
  if (n === LS.bars) return; const was = LS.bars, again = LS.on; if (again) loopStop(); LS.bars = n; localStorage.loopBars = n;
  for (const l of LS.layers) if (l.notes) { if (n > was) { const own = l.notes; l.notes = []; for (let i = 0; i < n / was; i++) own.forEach(x => l.notes.push({ ...x, step: x.step + i * was * STEPS })); } else l.notes = l.notes.filter(x => x.step < n * STEPS); }
  if (LS.layers.some(l => l.buf)) { LS.layers = LS.layers.filter(l => !l.buf); toast("Recordings only fit the length they were made at, so they were removed"); } renderLoop(); renderPads(); if (again) loopStart();
}
async function placeLoop() {
  const rows = loopRows().filter(r => !r.mute); if (!rows.length) return toast("Play something first"); loopStop(); RC.phase = "landing"; renderRecord(); let lane = nextLane(), n = 0;
  try {
    await save(); for (const r of rows) {
      if (r.buf) { const q = new URLSearchParams({ lane, start: RC.start, bars: LS.bars }); lane = (await api("POST", "/record/audio?" + q, r.layers[0].wav)).lane + 1; } else lane = (await api("POST", "/record/notes", { channel: r.ch, notes: r.layers.flatMap(l => l.notes).sort((a, b) => a.step - b.step).map(x => [x.step, Math.min(x.len, LS.bars * STEPS - x.step), x.note, x.vel]), lane, start: RC.start, bars: LS.bars })).lane + 1; n++; LS.layers = LS.layers.filter(l => !r.layers.includes(l));
    }
  } catch { /* shown */ }
  RC.phase = "idle"; const had = new Set(P.clips.map(c => c.id)); await pullSong().catch(quietly); await loadChannels(); renderLoop(); if (!n) return renderRecord(); RC.lane = null; setLoopMode(false); goView("playlist"); landClips(P.clips.filter(c => !had.has(c.id)).map(c => c.id)); toast(`${n === 1 ? "Your loop is" : `${n} loops are`} on the playlist at bar ${RC.start + 1}`);
}

// ── what it looks like ───────────────────────────────────────────────────
function renderLoop() {
  if (!loopMode() || view !== "record") return; const bar_ = $("#loop-bar"), box = $("#loop-tracks"), rows = loopRows(), len = el("div", "seg"), song = btn("With the song", "text" + (LS.song ? " on" : ""), () => { LS.song = !LS.song; if (LS.on) { loopStop(); loopStart(); } renderLoop(); }, `Play bars ${RC.start + 1} to ${RC.start + LS.bars} of your song behind it`);
  for (const n of [1, 2, 4, 8, 16]) len.append(btn(`${n}`, n === LS.bars ? "on" : "", () => setLoopBars(n))); const acts = [btn("Undo", "btn", undoLoop, "Remove the last go (Backspace)"), btn("Clear", "btn", () => { LS.layers.forEach(l => { if (l.voice) try { l.voice.stop(); } catch { /* ended */ } }); LS.layers = []; renderLoop(); renderPads(); }), btn("Put on playlist", "btn hot", placeLoop, "Each sound becomes a clip (Enter)")]; acts.forEach(b => (b.disabled = !rows.length));
  bar_.replaceChildren(el("span", "", "Bars"), len, song, el("span", "grow"), ...(LS.on ? [btn(LS.rec ? "Recording" : "Just playing", "btn" + (LS.rec ? " hot" : ""), () => toggleRec(), "Tab turns recording on and off while it loops"), btn("Stop", "btn", loopStop, "Space")] : []), ...acts);
  box.replaceChildren(...(rows.length ? rows.map(r => {
    const d = el("div", "lt" + (r.mute ? " off" : "")), h = el("div", "lt-head"), cv = el("canvas", "lt-notes"); d.style.setProperty("--c", r.color); h.append(btn("M", "m" + (r.mute ? " on" : ""), () => { const m = !r.mute; r.layers.forEach(l => { l.mute = m; if (m && l.voice) try { l.voice.stop(); } catch { /* ended */ } }); renderLoop(); }, "Mute"), btn("", "", () => r.ch !== undefined && !r.buf && playWith(r.ch)), icon("close", "Remove", () => { r.layers.forEach(l => { if (l.voice) try { l.voice.stop(); } catch { /* ended */ } }); LS.layers = LS.layers.filter(l => !r.layers.includes(l)); renderLoop(); renderPads(); })); h.children[1].append(el("b", "", r.name)); h.children[1].style.cssText = "flex:1;min-width:0;display:flex"; d.append(h, cv);
    requestAnimationFrame(() => { const w = cv.clientWidth, H = cv.clientHeight; if (!w) return; const g = sizeCanvas(cv, w, H), all = LS.bars * STEPS; g.fillStyle = "#ffffff14"; for (let i = 1; i < LS.bars * 4; i++) g.fillRect(i / LS.bars / 4 * w, 0, i % 4 ? .5 : 1.5, H); g.fillStyle = r.color; if (r.buf) { const a = r.buf.getChannelData(0), n = Math.floor(w / 3); let top = .02; const v = Array.from({ length: n }, (_, i) => { let m = 0; for (let j = Math.floor(i / n * a.length), e = Math.floor((i + 1) / n * a.length); j < e; j += 8) m = Math.max(m, Math.abs(a[j])); top = Math.max(top, m); return m; }); v.forEach((x, i) => { const y = Math.max(2, Math.sqrt(x / top) * (H - 8)); g.fillRect(i * 3, (H - y) / 2, 2, y); }); return; } const ns = r.layers.flatMap(l => l.notes), lo = Math.min(...ns.map(n => n.note)), hi = Math.max(...ns.map(n => n.note)); for (const n of ns) { g.globalAlpha = .45 + .55 * n.vel / 127; g.beginPath(); g.roundRect(n.step / all * w, hi > lo ? 4 + (1 - (n.note - lo) / (hi - lo)) * (H - 14) : H / 2 - 3, Math.max(4, n.len / all * w - 1), 6, 3); g.fill(); } }); return d;
  }) : [el("p", "empty", RC.src === "mic" ? "Press the red button and sing. Each time round becomes a layer." : "Pick a sound on the right, press the red button and play. What you play comes round again, and you can add more on top.")])); const line = el("div"); line.id = "loop-line"; line.hidden = !LS.on; box.append(line);
}
function toggleRec() { LS.rec = !LS.rec; if (LS.rec) LS.recFrom = Math.max(LS.zero, ctxNow() - outLag()); renderLoop(); $("#record").dataset.phase = LS.rec ? "rec" : "idle"; squash($("#rec-go")); }
/** One frame of the page while it goes round: how much of the loop has passed. */
function loopFrame(now) {
  const at = (now - LS.zero - outLag()) / LS.len, face = $("#rec-go b"), line = $("#loop-line"); if (at < 0) { const n = LS.beats ? String(Math.max(1, Math.min(LS.beats, Math.ceil(-at * LS.bars * 4 - 1e-3)))) : ""; if (face.textContent !== n) { face.textContent = n; spring(face, [{ transform: "scale(1.7)", opacity: .2 }, { transform: "none", opacity: 1 }], { ms: 380 }); } $("#record").dataset.phase = "count"; return LS.beats ? Math.max(0, 1 + at * LS.bars * 4 / LS.beats) : 0; }
  if (face.textContent) face.textContent = ""; const want = LS.rec ? "rec" : "idle", page = $("#record"); if (page.dataset.phase !== want) page.dataset.phase = want; if (line) { line.hidden = false; const w = line.parentElement.clientWidth - 180; line.style.transform = `translateX(${at % 1 * w}px)`; } $("#pos").textContent = `${Math.floor(at % 1 * LS.bars) + 1}.${Math.floor(at % 1 * LS.bars % 1 * 4) + 1}`; return at % 1;
}
/** Channels that make a sound: FL lists automation clips among them. */
const playable = () => CH.filter(c => !P.rack.length || P.rack[c.index]);
/** The channel rack as pads: click one, or use the arrow keys, then play it. */
function renderPads() {
  if (side !== "loop" || !P) return; const box = $("#side-loop"), keep = box.scrollTop, now = playNow(), pads = el("div", "pads"), has = new Set(LS.layers.map(l => l.ch)); for (const c of playable()) { const b = btn("", "pad" + (c.index === now ? " on" : "") + (has.has(c.index) ? " has" : ""), () => { playWith(c.index); if (RC.src !== "keys" && RC.phase === "idle") $('#rec-src [data-src="keys"]').click(); audition(c); b.blur(); }, `Play ${c.name}`), a = about({ kind: "ch", index: c.index }); b.style.setProperty("--c", hexOf(c, null)); b.dataset.ch = c.index; b.dataset.insert = c.mixer; b.append(el("b", "", c.name), el("small", "", a && a.sample ? "Clip" : (a && a.plugin) || "")); pads.append(b); }
  pads.append(btn("Add a sound", "pad plus", (e) => openPicker(e.currentTarget))); const keys = el("div", "hints"); for (const [k, t] of [["Z to M, Q to P", "Play the sound that's lit"], ["Up, Down", "Pick another sound"], ["Left, Right", "Lower or higher"], ["Space", "Start, or stop"], ["Tab", "Recording on or off"], ["Backspace", "Undo the last go"], ["Enter", "Put it on the playlist"]]) keys.append(el("kbd", "", k), el("span", "", t));
  box.replaceChildren(...(loopMode() ? [] : [btn("Start a loop session", "btn hot big", () => setLoopMode(true))]), head("Your sounds"), pads, head("Keys"), keys, ...(loopMode() ? [btn("Leave the loop session", "btn", () => setLoopMode(false))] : [])); box.scrollTop = keep;
}
function loopKey(e) {
  if (!loopMode() || view !== "record" || e.type !== "keydown" || e.ctrlKey || e.metaKey || e.altKey || !$("#pop").hidden) return false; const k = e.code;
  if (k === "Space") { if (!e.repeat) LS.on ? loopStop() : loopStart(); return true; } if (k === "Tab") { if (LS.on && !e.repeat) toggleRec(); return true; } if (k === "Backspace") { if (!e.repeat) undoLoop(); return true; } if (k === "Enter") { if (!e.repeat && RC.phase !== "landing") placeLoop(); return true; } if (k === "Escape") { if (LS.on) loopStop(); return true; }
  if (k === "ArrowUp" || k === "ArrowDown") { const all = playable(), i = all.findIndex(c => c.index === playNow()), c = all[(i + (k === "ArrowUp" ? -1 : 1) + all.length) % all.length]; if (c) { playWith(c.index); if (!LS.on) audition(c); $(".pad.on")?.scrollIntoView({ block: "nearest" }); } return true; } return false;
}
function wireLoops() { $("#rec-loop").onclick = (e) => { e.currentTarget.blur(); setLoopMode(!loopMode()); }; }
