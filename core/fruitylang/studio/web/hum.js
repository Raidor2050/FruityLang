// H on a playlist track: hum or sing, and the tune becomes notes on that track.
//
// With nothing playing, a click runs from the start and you come in whenever you like: your first
// note is the first beat. While the song plays, the notes land where you sang them over it. The
// line you see is a quick reading of your voice; when you stop, the daemon reads the whole take
// again with care (studio/hum.py), puts it in the song's key and on its grid, and the notes fly
// from the screen into their clip. The recording is kept beside them: the clip switches between
// the notes and your voice, and the voice can go on a track of its own.
"use strict";

const HUM = { on: false, phase: "", lane: 0, start: 0, sync: false, bar: 2, z: null, seen: [], from: 0, next: 0, tick: 0, ring: new Float32Array(3072), line: [], notes: [], cur: null, maybe: null, level: 0, mid: 60, range: 9, first: 0, last: 0, said: "", raf: 0, beats: [], at: 0, sparks: [] };
const HUM_TALL = 208, HUM_MOST = 120;
const humInk = (p) => { const k = Math.max(0, Math.min(1, .5 + (p - HUM.mid) / 16)); return `hsl(${Math.round(42 - k * 142 + (k > .29 ? 360 : 0)) % 360} 100% ${Math.round(66 + k * 8)}%)`; };

// ── mute and solo ────────────────────────────────────────────────────────
/** Tracks that don't sound: muted, or another one is soloed. */
const laneOff = (i, lanes = P.lanes) => !!(lanes[i] && (lanes[i].mute || (!lanes[i].solo && lanes.some(l => l.solo))));
/** One track alone, like FL's own; Shift+click adds another. A second click brings the rest back. */
function soloLane(li, more) {
  const was = P.lanes.map((_, i) => laneOff(i)); edit(() => { const on = !P.lanes[li].solo; P.lanes.forEach((l, i) => { if (i === li) l.solo = on; else if (!more) l.solo = false; }); });
  laneShift(was, li);
}
function muteLane(li) { const was = P.lanes.map((_, i) => laneOff(i)); edit(() => (P.lanes[li].mute = !P.lanes[li].mute)); laneShift(was, li); }
/** The light moves from the tracks that went quiet to the ones that didn't. */
function laneShift(was, from) {
  if (still.matches) return; $$("#lanes > .lane").forEach((row, i) => { if (!P.lanes[i]) return; const off = laneOff(i), delay = Math.min(260, Math.abs(i - from) * 32); if (off === was[i]) return; row.querySelectorAll(".clip, .auto").forEach(c => { const o = getComputedStyle(c).opacity; c.animate([{ opacity: off ? 1 : .3, filter: off ? "none" : "brightness(2.2)" }, { opacity: o, filter: "none" }], { duration: 420, delay, easing: "ease-out", fill: "backwards" }); }); });
  const b = $(`#lanes > .lane:nth-child(${from + 1}) .s`); if (b) squash(b);
}
function laneButtons(li) {
  const l = P.lanes[li], b = (t, cls, on, fn, title) => { const x = btn(t, cls + (on ? " on" : ""), fn, title); x.ariaPressed = !!on; x.ariaLabel = `${title.split(".")[0]}: ${l.name}`; return x; };
  return [b("M", "m", l.mute, () => muteLane(li), "Mute"), b("S", "m s", l.solo, (e) => soloLane(li, e.shiftKey), "Solo. Shift+click to hear several"), b("H", "m h", HUM.on && HUM.lane === li, () => humToggle(li), "Hum or sing a tune onto this track"), b("I", "m i", KR.on && KR.lane === li, () => keyRecToggle(li), "Record the sound picked in the channel rack onto this track. Play it with your keys")];
}

// ── listening ────────────────────────────────────────────────────────────
/** From the Record page: the playlist slides in and the hum opens on the track picked there. */
async function humFromRecord() {
  if (RC.phase !== "idle" || LS.on) return toast("Finish the recording first"); const li = RC.lane ?? nextLane(), b = $("#rec-hum");
  spring(b, [{ transform: "scale(.9)" }, { transform: "none" }], { ms: 300 }); goView("playlist"); await new Promise(r => setTimeout(r, still.matches ? 0 : 360)); humStart(li);
}
const humToggle = (li) => (HUM.on ? (HUM.lane === li ? humDone() : humCancel()) : humStart(li));
/** Where the tune goes: from the start marker, or just after what is there. A track that is full for longer gives it to the next one with room. */
function humSpot(li) {
  let at = startBar; for (let again = true; again;) { again = false; for (const c of [...P.clips, ...P.automation]) if (c.lane === li && c.start < at + 1 && c.start + c.bars > at) { at = Math.ceil(c.start + c.bars); again = true; } } return at - startBar > 8 ? startBar : at;
}
async function humStart(li) {
  if (RC.phase !== "idle" || LS.on) return toast("Finish the recording first"); if (TRY.playing || (playing && mode !== "song")) stop();
  Object.assign(HUM, { on: true, phase: "opening", lane: li, sync: playing && mode === "song", start: 0, z: null, seen: [], line: [], notes: [], cur: null, maybe: null, level: 0, mid: 60, first: 0, last: 0, said: "Opening the microphone", beats: [], sparks: [], tape: 0 }); HUM.ring.fill(0); dismiss();
  HUM.start = HUM.sync ? 0 : humSpot(li); HUM.bar = barLen(); const run = HUM.run = {}; humShow(); const c = ctx(), ok = await openMic(); if (run !== HUM.run || !HUM.on) { if (view !== "record") closeMic(); return; }
  if (!ok) { const n = RC.note || { text: "The microphone didn't start", acts: [] }; RC.note = null; humEnd(); return say(n.text, [...n.acts.filter(a => a[0] !== "Try again"), ["Try again", () => humStart(li)], ["Dismiss", dismiss]], { bad: true }); }
  RC.tape = []; HUM.phase = "listening"; HUM.said = HUM.sync ? "Hum along" : "Hum whenever you're ready";
  if (!HUM.sync) {
    HUM.z = c.currentTime + .12; HUM.next = 0; const beat = HUM.bar / 4;
    HUM.tick = setInterval(() => { while (HUM.z + HUM.next * beat < c.currentTime + .13) { const at = HUM.z + HUM.next * beat, k = HUM.next++; if (at < c.currentTime - .02) continue; if (RC.metro) click(Math.max(at, c.currentTime), k % 4 === 0); HUM.beats.push({ t: at + outLag(), strong: k % 4 === 0 }); } }, 25);
  }
}
/** FL says where the song is: the bar lines, in the audio clock's time. */
function humTick(e) {
  if (!HUM.on || !HUM.sync || HUM.phase !== "listening") return; const z = ctxNow() - (e.bar + e.frac) * HUM.bar;
  if (HUM.seen.length > 3 && Math.abs(z - HUM.z) > .35) { if (HUM.notes.length) return void humDone(); HUM.seen = []; }  // it went back to the start: that was the take
  HUM.seen.push(z); if (HUM.seen.length > 40) HUM.seen.shift(); HUM.z = Math.min(...HUM.seen);
}
/** Each 21 ms from the microphone: level, pitch, and the note it is on. */
function humTape(frame, data) {
  if (HUM.phase !== "listening") return; const rate = RC.ctx.sampleRate, r = HUM.ring, now = frame / rate - inLag(); r.copyWithin(0, data.length); r.set(data, r.length - data.length);
  let sum = 0; for (const v of data) sum += v * v; const rms = Math.sqrt(sum / data.length); HUM.level += (Math.min(1, rms * 7) - HUM.level) * .4; HUM.floor = Math.min(HUM.floor ?? 1, rms * 1.5 + 1e-5) * 1.002;
  const p = rms > Math.max(.0025, Math.min(HUM.floor * 2.5, .02)) ? humPitch(r, rate) : 0; HUM.line.push([now, p, rms]); if (HUM.line.length > 900) HUM.line.shift();
  const cur = HUM.cur;
  if (p) {
    if (!HUM.first) { HUM.first = now; HUM.mid = p; } HUM.last = now; const near = Math.round(p);
    if (cur && Math.abs(p - cur.p) < .64) { cur.t1 = now; HUM.maybe = null; }
    else if (HUM.maybe && HUM.maybe.p === near && Math.abs(p - HUM.maybe.at) < .3 && ++HUM.maybe.n > 2) { if (cur) cur.t1 = Math.min(cur.t1, HUM.maybe.t0); HUM.cur = { p: near, t0: HUM.maybe.t0, t1: now, born: performance.now() }; HUM.notes.push(HUM.cur); HUM.maybe = null; HUM.sparks.push({ t: performance.now(), p: near }); if (HUM.sparks.length > 5) HUM.sparks.shift(); }
    else if (HUM.maybe && HUM.maybe.p === near) HUM.maybe.at = p; else HUM.maybe = { p: near, t0: now, at: p, n: 1 };
  } else if (cur && now - cur.t1 > .05) HUM.cur = null;
  const quietFor = HUM.last ? now - HUM.last : 0; if (!HUM.sync && HUM.last && HUM.notes.length && quietFor > Math.max(1.9, HUM.bar * .9)) humDone(); else if (now - (RC.tape && RC.tape[0] ? RC.tape[0][0] / rate : now) > HUM_MOST) humDone();
}
/** A quick pitch: where the wave repeats best (YIN on 16 kHz). A MIDI number, 0 for none. */
function humPitch(r, rate) {
  const by = Math.max(1, Math.round(rate / 16000)), n = Math.floor(r.length / by), x = HUM.small && HUM.small.length === n ? HUM.small : (HUM.small = new Float32Array(n)), sr = rate / by, least = Math.floor(sr / 1150), most = Math.min(Math.ceil(sr / 60), n >> 1), W = n - most, d = HUM.diff || (HUM.diff = new Float32Array(600));
  for (let i = 0; i < n; i++) { let s = 0; for (let k = 0; k < by; k++) s += r[i * by + k]; x[i] = s / by; } let run = 0, best = 1, at = 0;
  d[0] = 1; for (let t = 1; t <= most; t++) { let s = 0; for (let i = 0; i < W; i += 2) { const v = x[i] - x[i + t]; s += v * v; } run += s; d[t] = run ? s * t / run : 1; }
  for (let t = least; t < most; t++) if (d[t] < .22 && d[t] <= d[t + 1]) { at = t; best = d[t]; break; } if (!at) { for (let t = least; t < most; t++) if (d[t] < best) { best = d[t]; at = t; } if (best > .32) return 0; }
  const a = d[at - 1], b = d[at], c = d[at + 1], bend = a - 2 * b + c, lag = at + (bend ? Math.max(-.5, Math.min(.5, .5 * (a - c) / bend)) : 0); return 69 + 12 * Math.log2(sr / lag / 440);
}

// ── the end of a take ────────────────────────────────────────────────────
async function humDone() {
  if (HUM.phase !== "listening") return HUM.phase === "opening" ? humCancel() : undefined; const run = HUM.run; HUM.phase = "reading"; HUM.stop = ctxNow(); clearInterval(HUM.tick); HUM.said = "Writing it out"; let made = null, bad = "";
  try {
    if (!HUM.notes.length) throw new Error("No tune was heard. Hum a little louder, or closer to the microphone"); await new Promise(r => setTimeout(r, Math.min(260, inLag() * 1000 + 60)));
    const rate = RC.ctx.sampleRate, open = RC.tape[0][0] / rate, from = Math.max(open, HUM.first + inLag() - .7), end = Math.min(HUM.last + inLag() + .35, RC.tape.at(-1)[0] / rate + 1024 / rate), wav = cutTape(from, end - from); RC.tape = null; HUM.from = from - inLag();
    const zero = HUM.sync ? HUM.z + inLag() - from : HUM.z + outLag() + inLag() - from; await save();
    made = await api("POST", "/record/hum?" + new URLSearchParams({ lane: HUM.lane, start: HUM.start, tempo: 240 / HUM.bar, zero: zero.toFixed(4), free: !HUM.sync }), wav, { quiet: true });
  } catch (e) { bad = e.message; }
  if (run !== HUM.run) return; if (view !== "record") closeMic(); if (!made) { humEnd(); return say(bad, [["Try again", () => humStart(HUM.lane)], ["Dismiss", dismiss]], { bad: true }); } await humLand(made);
}
function humCancel() { HUM.run = null; humEnd(); if (view !== "record") closeMic(); }
function humEnd() { clearInterval(HUM.tick); RC.tape = null; HUM.on = false; HUM.phase = ""; humHide(); humMark(); }
const humMark = () => $$("#lanes .h").forEach((b, i) => b.classList.toggle("on", HUM.on && HUM.lane === i));

/** The notes leave the screen they were sung on and fall into the clip. */
async function humLand(made) {
  const cv = $("#hum canvas"), box = cv.getBoundingClientRect(), from = made.notes.map((n, i) => { const [a, b] = made.times[i], t0 = HUM.from + a, t1 = HUM.from + b, live = HUM.notes.find(x => x.t0 < t1 && x.t1 > t0); return { x: box.left + Math.max(-40, humX(t0, box.width, HUM.stop)), y: box.top + humY(live ? live.p : HUM.mid, box.height), w: Math.max(5, (t1 - t0) * humPace(box.width)), h: 9, c: humInk(live ? live.p : HUM.mid) }; });
  await pullSong().catch(quietly); loadChannels(); sel = made.pattern; selClip = made.clip; const clip = $(`#lanes .clip[data-id="${made.clip}"]`);
  humEnd(); if (clip) { clip.scrollIntoView({ block: "nearest", inline: "nearest" }); if (!still.matches && shows("playlist")) await humFly(made, from, clip); }
  const p = pat(made.pattern), n = made.notes.length, ch = CH.find(c => c.index === made.channel) || { index: made.channel, name: made.sound };
  say(`${n} ${n === 1 ? "note" : "notes"}${made.key ? " in " + made.key : ""}, played by ${made.sound}${made.from !== undefined && made.from !== made.lane ? `, the sound of ${P.lanes[made.from]?.name || "track " + (made.from + 1)}` : ""}.${made.lane !== HUM.lane ? ` Track ${HUM.lane + 1} was full there, so it went on track ${made.lane + 1}.` : ""}`, [["Hear it", () => { dismiss(); if (playing) stop(); paused = null; startBar = made.start; mode = "song"; renderNums(); play(); }], ["Use the recording", () => { dismiss(); humSwap(made.clip); }], ["Split to a track", () => { dismiss(); humSplit(made.clip); }], ["Another sound", (e) => openPicker(e.currentTarget, ch)], ["Hum again", () => { dismiss(); timeTravel(undo, redo); save().then(() => humStart(HUM.lane)); }], ["Undo", () => { dismiss(); timeTravel(undo, redo); }]]); if (p) renderAll();
}
function humFly(made, from, clip) {
  const face = $("canvas", clip) || clip, r = face.getBoundingClientRect(), all = made.notes.map(n => n[2]), lo = Math.min(...all), hi = Math.max(...all), sw = r.width / (made.bars * STEPS), cv = el("canvas", "hum-fly"), dpr = Math.min(1.5, devicePixelRatio || 1), g = cv.getContext("2d"), n = from.length, gap = Math.min(26, 420 / n), one = 430, t0 = performance.now(); cv.width = innerWidth * dpr; cv.height = innerHeight * dpr; document.body.append(cv);
  const to = made.notes.map(([st, ln, p]) => ({ x: r.left + st * sw, y: r.top + (hi > lo ? (1 - (p - lo) / (hi - lo)) * (r.height - 4) : r.height / 2), w: Math.max(2, ln * sw - .7), h: 3 })); clip.style.opacity = .001;
  return new Promise(done => {
    const draw = (now) => {
      const t = now - t0; g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, innerWidth, innerHeight);
      const c = clip.getBoundingClientRect(), open = Math.min(1, t / 260); g.globalAlpha = open * .8; g.fillStyle = "#1b1410"; g.beginPath(); g.roundRect(c.left, c.top, c.width * open, c.height, 7); g.fill();
      from.forEach((a, i) => {
        const b = to[i], k = (t - i * gap) / one; if (k >= 1.35) { g.globalAlpha = 1; g.fillStyle = a.c; g.beginPath(); g.roundRect(b.x, b.y, b.w, b.h, 1.5); g.fill(); return; }
        for (let tail = 5; tail >= 0; tail--) { const q = Math.max(0, Math.min(1, k - tail * .045)), e = q * q * (3 - 2 * q); if (k <= 0 && tail) continue; g.globalAlpha = tail ? .13 * (1 - tail / 6) : 1; g.fillStyle = a.c; g.beginPath(); g.roundRect(a.x + (b.x - a.x) * e, a.y + (b.y - a.y) * e - Math.sin(e * Math.PI) * 46, a.w + (b.w - a.w) * e, a.h + (b.h - a.h) * e, 3); g.fill(); }
        if (k >= 1) { const z = (k - 1) / .35; g.globalAlpha = (1 - z) * .9; g.strokeStyle = a.c; g.lineWidth = 1.5; g.beginPath(); g.arc(b.x + b.w / 2, b.y, 3 + z * 17, 0, 7); g.stroke(); }
      });
      if (t < one * 1.35 + n * gap) requestAnimationFrame(draw);
      else { cv.remove(); clip.style.opacity = ""; spring(clip, [{ transform: "scale(1.04, .7)", filter: "brightness(2.6)" }, { transform: "none", filter: "none" }], { ms: 640 }); done(); }
    }; requestAnimationFrame(draw);
  });
}

// ── the notes, or the voice ──────────────────────────────────────────────
const humOf = (c) => { const p = c && pat(c.pattern); return p && p.hum && p.hum.wav ? p.hum : null; };
/** The switch on a hummed clip: notes or recording. */
function humSwitch(c) {
  const h = humOf(c); if (!h) return null; const b = btn("", "hum-sw" + (h.voice ? " voice" : ""), (e) => { e.stopPropagation(); humSwap(c.id); }, h.voice ? "Playing the recording. Click for the notes" : "Playing the notes. Click for the recording"); b.innerHTML = '<svg viewBox="0 0 34 14"><path class="n" d="M4 10h4M7 6h4M11 3h3"/><path class="w" d="M21 5v4M24 3v8M27 1.5v11M30 4.5v5"/></svg><i></i>'; b.ariaLabel = b.title;
  b.onpointerdown = (e) => e.stopPropagation(); b.ondblclick = (e) => e.stopPropagation(); return b;
}
const humMenu = (c) => { const h = humOf(c); return h ? [[h.voice ? "Play the notes" : "Play the recording", () => humSwap(c.id)], ["Split the recording to a track", () => humSplit(c.id)]] : []; };
const humAsk = async (body) => { await save(); let r; try { r = await api("POST", "/record/hum/voice", body); } catch { return null; } await pullSong().catch(quietly); loadChannels(); return r; };
async function humSwap(id) {
  const c = P.clips.find(x => x.id === id), was = c && pat(c.pattern); if (!was) return; const r = await humAsk({ clip: id }); if (!r) return; const now = pat(r.pattern); sel = r.pattern; await humMorph(id, r.voice ? was : now, r.voice); renderPlaylist(); squash($(`#lanes .clip[data-id="${id}"] .hum-sw`)); toast(r.voice ? "Playing the recording" : "Playing the notes");
}
async function humSplit(id) {
  const r = await humAsk({ clip: id, split: true }); if (!r) return; const a = $(`#lanes .clip[data-id="${id}"]`), b = $(`#lanes .clip[data-id="${r.split}"]`); if (!a || !b) return; b.scrollIntoView({ block: "nearest" }); const f = a.getBoundingClientRect(), t = b.getBoundingClientRect();
  spring(b, [{ transform: `translateY(${f.top - t.top}px) scale(1, 1)`, opacity: .2, filter: "brightness(2.4)" }, { transform: `translateY(${(f.top - t.top) * .5}px) scale(1.03, .8)`, opacity: 1, offset: .3 }, { transform: "none", opacity: 1, filter: "none" }], { ms: 820 }); spring(a, [{ transform: "scale(1, .62)", filter: "brightness(1.8)" }, { transform: "none", filter: "none" }]); if (!still.matches) for (let x = t.left + 8; x < Math.min(t.right, innerWidth); x += 22) sparkle(x, t.top + 6, "#ffd9a0", 2, 1.2); toast("The recording has its own track");
}
/** The notes bend into the shape of the voice, or the voice falls back into notes. */
async function humMorph(id, notes, toVoice) {
  const box = $(`#lanes .clip[data-id="${id}"]`), cv = box && $("canvas", box); if (!cv || still.matches || !cv.clientWidth) return; const c = P.clips.find(x => x.id === id), wave = await readWave(notes.hum.wav).catch(() => null); if (!wave) return;
  const over = el("canvas", "hum-morph"), w = cv.clientWidth, h = cv.clientHeight, all = Object.keys(notes.roll || {}).flatMap(k => notesOf(notes, k)), lo = Math.min(...all.map(n => n[2])), hi = Math.max(...all.map(n => n[2])), n = Math.min(240, Math.floor(w / 3)), span = c.bars * STEPS, secs = c.bars * barLen(), ink = [toVoice ? notes.color : (pat(notes.hum.twin) || notes).color, "#ffd9a0"]; box.append(over); cv.style.visibility = "hidden"; const g = sizeCanvas(over, w, h);
  const cols = Array.from({ length: n }, (_, i) => { const st = i / n * span, on = all.find(q => st >= q[0] && st < q[0] + q[1]), k = Math.floor(i / n * secs / wave.secs * wave.out.length), v = k < wave.out.length ? Math.max(2, Math.sqrt(wave.out[k] / wave.top) * (h - 4)) : 0; return [on ? (hi > lo ? (1 - (on[2] - lo) / (hi - lo)) * (h - 3) : h / 2) : h / 2, on ? 2.5 : 0, (h - v) / 2, v]; }), t0 = performance.now(), one = 460, lag = 260;
  await new Promise(done => { const draw = (t) => { g.clearRect(0, 0, w, h); cols.forEach(([y0, h0, y1, h1], i) => { let k = Math.max(0, Math.min(1, (t - t0 - i / n * lag) / one)); const kick = Math.sin(k * Math.PI); k = 1 - (1 - k) ** 3; if (!toVoice) k = 1 - k; g.fillStyle = kick > .5 ? ink[1] : ink[0]; g.globalAlpha = .75 + .25 * kick; const y = y0 + (y1 - y0) * k, tall = h0 + (h1 - h0) * k + kick * 3; g.fillRect(i * w / n, y - kick * 1.5, Math.max(1.4, w / n - 1), tall); }); if (t - t0 < one + lag) requestAnimationFrame(draw); else { over.remove(); cv.style.visibility = ""; done(); } }; requestAnimationFrame(draw); });
}

// ── what you see while you hum ───────────────────────────────────────────
const humPace = (W) => W * .3 / HUM.bar, humX = (t, W, now) => W * .72 - (now - t) * humPace(W), humY = (p, H) => H / 2 - (p - HUM.mid) * (H - 26) / (HUM.range * 2);
function humBox() {
  const row = $(`#lanes > .lane:nth-child(${HUM.lane + 1})`), stage = $("#stage").getBoundingClientRect(), r = row ? row.getBoundingClientRect() : stage, tall = Math.min(HUM_TALL, stage.height - 40), mid = r.top + r.height / 2, top = Math.max(stage.top + 34, Math.min(stage.bottom - tall - 8, mid - tall / 2)); return { left: stage.left, width: stage.width, lane: { top: r.top, height: r.height }, open: { top, height: tall } };
}
function humShow() {
  $$("#lanes > .lane")[HUM.lane]?.scrollIntoView({ block: "nearest" }); let h = $("#hum");
  if (!h) { h = el("div"); h.id = "hum"; const orb = btn("", "hum-orb", () => humDone(), "Done: write it out (Space)"), says = el("div", "hum-says"); orb.append(el("i"), el("b")); says.append(el("b"), el("small")); const shut = btn("", "hum-x", () => humCancel(), "Throw it away (Esc)"); shut.innerHTML = '<svg viewBox="0 0 20 20"><path d="m6 6 8 8M14 6l-8 8"/></svg>'; h.append(el("canvas"), orb, says, shut); document.body.append(h); }
  const b = humBox(); h.hidden = false; Object.assign(h.style, { left: b.left + "px", width: b.width + "px", top: b.open.top + "px", height: b.open.height + "px" }); document.body.classList.add("humming"); humMark();
  const s = b.lane.height / b.open.height; spring(h, [{ transform: `translateY(${b.lane.top + b.lane.height / 2 - b.open.top - b.open.height / 2}px) scale(1, ${s})`, opacity: .4 }, { transform: "none", opacity: 1 }], { ms: 540 }); if (!HUM.raf) HUM.raf = requestAnimationFrame(humFrame);
}
function humHide() {
  const h = $("#hum"); document.body.classList.remove("humming"); if (!h || h.hidden) return; const b = humBox(), s = b.lane.height / b.open.height;
  h.animate([{ transform: "none", opacity: 1 }, { transform: `translateY(${b.lane.top + b.lane.height / 2 - b.open.top - b.open.height / 2}px) scale(1, ${s})`, opacity: 0 }], { duration: still.matches ? 0 : 230, easing: "cubic-bezier(.5, 0, .8, .4)" }).finished.then(() => { if (!HUM.on) h.hidden = true; }).catch(quietly);
}
function humFrame(ms) {
  if (!HUM.on) { HUM.raf = 0; return; } HUM.raf = requestAnimationFrame(humFrame); if (ms - HUM.at < 15) return; HUM.at = ms;
  const h = $("#hum"), cv = $("canvas", h), W = cv.clientWidth, H = cv.clientHeight, dpr = Math.min(1.5, devicePixelRatio || 1); if (!W) return; if (cv.width !== Math.round(W * dpr) || cv.height !== Math.round(H * dpr)) { cv.width = Math.round(W * dpr); cv.height = Math.round(H * dpr); }
  const g = cv.getContext("2d"), now = HUM.phase === "reading" ? HUM.stop : RC.ctx ? ctxNow() : 0, x = (t) => humX(t, W, now), y = (p) => humY(p, H), scale = scaleNow(), rowH = (H - 26) / (HUM.range * 2), cur = HUM.cur;
  const lately = HUM.notes.filter(n => n.t1 > now - HUM.bar * 2.2).map(n => n.p); if (lately.length) { const lo = Math.min(...lately), hi = Math.max(...lately); HUM.mid += ((lo + hi) / 2 - HUM.mid) * .07; HUM.range += (Math.max(6, (hi - lo) / 2 + 3) - HUM.range) * .07; }
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H); g.font = "600 10px Bahnschrift, 'Segoe UI', sans-serif"; g.textBaseline = "middle";
  for (let p = Math.floor(HUM.mid - HUM.range); p <= HUM.mid + HUM.range; p++) { const into = !scale || scale.in.includes(((p - scale.root) % 12 + 12) % 12), lit = cur && cur.p === p; if (!into && !lit) continue; g.fillStyle = lit ? "#ff8a3d30" : "#ffffff0a"; g.fillRect(0, y(p) - .5, W, lit ? 2 : 1); g.fillStyle = lit ? "#ff8a3d" : "#6d665c"; if (rowH > 6) g.fillText(NOTE[((p % 12) + 12) % 12], W - 30, y(p)); }
  const beat = HUM.bar / 4; if (HUM.z !== null) for (let k = Math.ceil((now - W / humPace(W) - HUM.z) / beat); ; k++) { const t = HUM.z + (HUM.sync ? 0 : outLag()) + k * beat; if (x(t) > W * .72 + 1) break; if (x(t) < 0) continue; g.fillStyle = k % 4 ? "#ffffff0a" : "#ffffff1c"; g.fillRect(x(t), 0, 1, H); }
  for (const n of HUM.notes) {  // the notes, springing up where the voice settles
    const x0 = x(n.t0), w = Math.max(6, (n.t1 - n.t0) * humPace(W)); if (x0 + w < 0) continue; const k = Math.min(1, (ms - n.born) / 320), pop = 1 + Math.sin(k * Math.PI) * .8, hh = Math.min(15, rowH * .82) * pop * (.4 + .6 * k); g.fillStyle = humInk(n.p);
    if (n === cur) { g.globalAlpha = .2; g.beginPath(); g.roundRect(x0 - 5, y(n.p) - hh / 2 - 5, w + 10, hh + 10, 9); g.fill(); } g.globalAlpha = n === cur ? 1 : .8; g.beginPath(); g.roundRect(x0, y(n.p) - hh / 2, w, hh, Math.min(5, hh / 2)); g.fill();
  } g.globalAlpha = 1;
  g.lineCap = g.lineJoin = "round"; for (const [width, ink] of [[9, "#ffffff14"], [2.2, "#ffffffe0"]]) { g.lineWidth = width; g.strokeStyle = ink; g.beginPath(); let pen = false; for (const [t, p] of HUM.line) { const X = x(t); if (!p || X < -20) { pen = false; continue; } if (pen) g.lineTo(X, y(p)); else g.moveTo(X, y(p)); pen = true; } g.stroke(); }
  const tip = HUM.line.at(-1), live = HUM.phase === "listening"; if (tip && tip[1] && live) { const ty = y(tip[1]), r0 = 5 + HUM.level * 12, tx = W * .72; g.fillStyle = "#ff8a3d40"; g.beginPath(); g.arc(tx, ty, r0 * 2.1, 0, 7); g.fill(); g.fillStyle = "#fff"; g.beginPath(); g.arc(tx, ty, r0 * .6 + 2, 0, 7); g.fill(); }
  for (const s of HUM.sparks) { const k = (ms - s.t) / 620; if (k > 1) continue; g.strokeStyle = humInk(s.p); g.globalAlpha = 1 - k; g.lineWidth = 2; g.beginPath(); g.arc(W * .72, y(s.p), 8 + k * 44, 0, 7); g.stroke(); g.globalAlpha = 1; }
  if (HUM.phase === "reading") { const k = (ms / 700) % 1; const l = g.createLinearGradient((k - .2) * W, 0, (k + .1) * W, 0); l.addColorStop(0, "#ff8a3d00"); l.addColorStop(.8, "#ff8a3d3d"); l.addColorStop(1, "#ff8a3d00"); g.fillStyle = l; g.fillRect(0, 0, W, H); }
  const t = RC.ctx ? ctxNow() : 0; while (HUM.beats.length > 1 && HUM.beats[1].t <= t) HUM.beats.shift(); const b = HUM.beats[0], hit = b && t >= b.t ? Math.exp(-(t - b.t) * 9) * (b.strong ? 1 : .55) : 0; $(".hum-orb i", h).style.transform = `scale(${(1 + HUM.level * .55 + hit * .22).toFixed(3)})`; $(".hum-orb i", h).style.opacity = (.35 + hit * .5 + HUM.level * .3).toFixed(2);
  const big = $(".hum-says b", h), small = $(".hum-says small", h), name = live && cur ? NOTE[((cur.p % 12) + 12) % 12] : HUM.said, count = HUM.notes.length, sub = !live ? "" : !count ? (HUM.sync ? "Your notes land where you sing them" : "Your first note is the first beat") : `${count} ${count === 1 ? "note" : "notes"}  ·  ${HUM.sync ? "Space when you're done" : "stop humming, or press Space"}`; if (big.textContent !== name) { big.textContent = name; big.classList.toggle("note", !!(live && cur)); } if (small.textContent !== sub) small.textContent = sub;
}
addEventListener("keydown", (e) => { if (!HUM.on || !["Escape", " ", "Enter"].includes(e.key)) return; e.preventDefault(); e.stopImmediatePropagation(); if (e.key === "Escape") humCancel(); else humDone(); }, true);
addEventListener("resize", () => { if (HUM.on) { const b = humBox(), h = $("#hum"); Object.assign(h.style, { left: b.left + "px", width: b.width + "px", top: b.open.top + "px", height: b.open.height + "px" }); } });
