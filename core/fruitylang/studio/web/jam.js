// The Create tab's own playlist, and its ears.
//
// The strip over the line holds the song while you say it: a column for each section, a row for
// each part. Press a section to hear it, a square to take a part out of it or put it in, "Play all"
// to hear them in a row. "Send to main playlist" lays everything out on the real one (studio/jam.py).
//
// The ears: while the microphone is on, its sound goes to the daemon a tenth of a second at a time
// (studio/hearing.py). What plays is taken out of it there (studio/quiet.py), which needs the sound
// as it is; where that can't be done the browser's echo cancelling has to do, and quiet voices are
// brought up here.
"use strict";

const VO = { stream: null, reel: null, up: 1, bits: [], opening: false, level: 0, turn: 0 };
const JAM = { sig: "", busy: false };
const JAM_KINDS = [["Intro", "intro"], ["Verse", "verse"], ["Build up", "build"], ["Drop", "drop"], ["Breakdown", "breakdown"], ["Chorus", "chorus"], ["Bridge", "bridge"], ["Outro", "outro"]];

// ── the microphone, to the daemon ────────────────────────────────────────
async function voiceOn() {
  if (VO.stream || VO.opening) return !!VO.stream; VO.opening = true; const turn = ++VO.turn;
  let stream = null, reel = null;
  try {
    stream = await navigator.mediaDevices.getUserMedia(micWish(CR.ears.quiet ? { echoCancellation: false, noiseSuppression: false, autoGainControl: false } : { echoCancellation: { ideal: "all" }, noiseSuppression: true }));
    reel = await micTape(stream, (_, data) => voiceSend(data), { rate: 16000 });
    if (turn !== VO.turn || !CR.on) throw new DOMException("left", "AbortError");
    stream.getAudioTracks()[0].onended = () => { voiceOff(); crListen(false); crSay("The microphone was unplugged", "", [], true); };
    Object.assign(VO, { stream, reel, up: 1, bits: [] }); return true;
  } catch (e) {
    if (stream) stream.getTracks().forEach(t => t.stop()); if (reel) reel.stop();
    if (e.name !== "AbortError") crSay(e.name === "NotFoundError" ? "No microphone found. Plug one in, or type what to make" : e.name === "NotAllowedError" ? "Windows is keeping the microphone from FruityLang" : e.name === "NotReadableError" ? "Another program is using the microphone" : "The microphone didn't start", "", e.name === "NotAllowedError" ? [["Open Windows settings", () => api("POST", "/system/mic_settings").catch(quietly)]] : [["Try again", () => crListen(true)]], true);
    return false;
  } finally { if (turn === VO.turn) VO.opening = false; }
}
function voiceOff() {
  VO.turn++; VO.opening = false; if (VO.stream) VO.stream.getTracks().forEach(t => { t.onended = null; t.stop(); }); if (VO.reel) VO.reel.stop();
  Object.assign(VO, { stream: null, reel: null, bits: [], level: 0 });
}
function voiceSend(data) {
  if (!VO.reel) return; let sum = 0, top = 0; for (const v of data) { sum += v * v; top = Math.max(top, Math.abs(v)); }
  const rms = Math.sqrt(sum / data.length); if (rms > .003) VO.up += (Math.max(1, Math.min(8, .09 / rms)) - VO.up) * (rms * VO.up > .09 ? .3 : .06); const up = Math.min(VO.up, .95 / Math.max(top, .01)), was = data; if (!CR.ears.quiet) data = was.map(v => v * up); sum *= up * up; VO.level += (Math.min(1, Math.sqrt(sum / data.length) * 9) - VO.level) * .5;
  if (CR.phase === "idle") { const i = $("#cr-mic i"); if (i) i.style.transform = `scale(${(1 + VO.level * .9).toFixed(3)})`; }
  if (CR.phase === "humming" || !LIVE || LIVE.readyState !== 1) { VO.bits = []; return; }
  VO.bits.push(data); if (VO.bits.length < 2) return; const pcm = new Int16Array(VO.bits.length * data.length); let k = 0;
  for (const part of VO.bits) for (const v of part) pcm[k++] = Math.max(-1, Math.min(1, v)) * 32767; VO.bits = [];
  let s = ""; const b = new Uint8Array(pcm.buffer); for (let i = 0; i < b.length; i += 4096) s += String.fromCharCode.apply(null, b.subarray(i, i + 4096));
  LIVE.send(JSON.stringify({ do: "hear", pcm: btoa(s) }));
}

// ── the strip ────────────────────────────────────────────────────────────
const jamList = () => (P.jam || []).filter(j => pat(j.pattern));
const jamBars = (j) => pat(j.pattern).bars * j.times;
const jamTotal = () => jamList().reduce((n, j) => n + jamBars(j), 0);
const jamStaged = () => playing && !!CR.staged;
const jamHas = (p, ch) => ch in (p.rows || {}) || ch in (p.roll || {});
/** Where "Play all" is: the section, and the steps into it. */
function jamAt(steps) {
  const list = jamList(), all = jamTotal() * STEPS; if (!all) return null; let at = ((steps % all) + all) % all;
  for (const j of list) { const n = jamBars(j) * STEPS; if (at < n) return { j, into: at, part: at / n }; at -= n; } return null;
}
function jamDraw() {
  const box = $("#cr-jam"); if (!box) return; const list = jamList(), chans = [...new Set(list.flatMap(j => { const p = pat(j.pattern); return [...Object.keys(p.rows || {}), ...Object.keys(p.roll || {})].map(Number); }))].sort((a, b) => a - b);
  const sig = JSON.stringify([list, CR.pid, chans.map(c => [(P.rack[c] || {}).name, (P.rack[c] || {}).color]), list.map(j => chans.map(c => jamHas(pat(j.pattern), c)))]);
  box.hidden = !chans.length; $("#create").classList.toggle("jamming", !!chans.length); if (sig === JAM.sig) return jamMark(); const was = new Set(JSON.parse(JAM.sig || "[[]]")[0].map(j => j.id)); JAM.sig = sig;
  const grid = $("#cr-grid"), cols = list.map(j => `minmax(${Math.max(62, 30 + jamBars(j) * 5)}px, ${jamBars(j)}fr)`).join(" "); grid.style.gridTemplateColumns = `minmax(96px, 150px) ${cols} 34px`;
  const cells = [el("span", "cr-corner", "Create playlist")];
  for (const j of list) {
    const h = btn("", "cr-sec", () => jamGo(j.pattern, true), `${j.name}: ${jamBars(j)} bars. Click to hear it, right-click for more`); h.dataset.id = j.id; h.append(el("b", "", j.name), el("small", "", `${pat(j.pattern).bars} × ${j.times}`), el("i"));
    h.oncontextmenu = (e) => jamMenu(e, j); h.ondblclick = (e) => jamMenu(e, j); cells.push(h); if (!was.has(j.id) && was.size && !still.matches) spring(h, [{ opacity: 0, transform: "scale(.6)" }, { opacity: 1, transform: "none" }]);
  }
  const plus = btn("+", "cr-plus", (e) => openMenu(e, [...JAM_KINDS.map(([t, k]) => [t, () => crDo({ do: "section", part: k })]), ["The same again", () => crDo({ do: "section" })], ["Something new", () => crDo({ do: "section", hints: ["empty"] })]]), "Add a section"); plus.ariaLabel = "Add a section"; cells.push(plus);
  for (const ch of chans) {
    const ins = P.rack[ch] || {}, color = ins.color || "#ff8a3d", pt = { ch, name: ins.name || `Channel ${ch + 1}`, color, drum: CR_DRUMS.has(crKindOf(ch)) }, name = btn("", "cr-part", (e) => crPartMenu(e, pt), `${pt.name}: click for more`);
    name.style.setProperty("--c", color); name.append(el("i"), el("span", "", pt.name)); name.dataset.ch = ch; name.oncontextmenu = (e) => crPartMenu(e, pt); cells.push(name);
    for (const j of list) { const p = pat(j.pattern), on = jamHas(p, ch), c = btn("", "cr-cell" + (on ? " on" : ""), () => jamPart(j, ch), `${pt.name} in ${j.name}: ${on ? "click to take it out" : "click to put it in"}`); c.ariaPressed = on; c.dataset.id = j.id; c.style.setProperty("--c", color); if (on) c.append(jamMini(p, ch, j.times)); cells.push(c); }
    cells.push(el("span"));
  }
  grid.replaceChildren(...cells); jamMark();
}
/** A part's notes, small: what a square of the strip shows. */
function jamMini(p, ch, times) {
  const cv = el("canvas"), W = cv.width = 160, H = cv.height = 18, g = cv.getContext("2d"), n = p.bars * STEPS, reps = Math.min(4, times), ev = []; g.fillStyle = (P.rack[ch] || {}).color || "#ff8a3d";
  ((p.rows || {})[ch] || []).forEach((v, i) => { if (v && i < n) ev.push([i, .8, ((p.notes || {})[ch] || [])[i] || 60, v]); }); for (const x of (p.roll || {})[ch] || []) ev.push(x);
  const ns = ev.map(e => e[2]), lo = Math.min(...ns), hi = Math.max(...ns), flat = hi === lo;
  for (let r = 0; r < reps; r++) for (const [s, len, k, v] of ev) { g.globalAlpha = (.45 + v / 230) * (r ? .55 : 1); const x = (s / n + r) / reps * W, w = Math.max(1.4, len / n / reps * W - .6), y = flat ? H * .3 : (H - 4) * (1 - (k - lo) / (hi - lo)); g.fillRect(x, y, w, flat ? H * .42 : 3); }
  return cv;
}
function jamMark() {
  const all = jamStaged(); for (const h of $$("#cr-grid .cr-sec")) { const j = jamList().find(x => x.id === h.dataset.id); h.classList.toggle("now", !!j && j.pattern === CR.pid); h.ariaPressed = !!j && j.pattern === CR.pid; }
  for (const c of $$("#cr-grid .cr-cell")) { const j = jamList().find(x => x.id === c.dataset.id); c.classList.toggle("dim", !!j && j.pattern !== CR.pid); }
  const b = $("#cr-all"); if (b) { b.textContent = all ? "Stop" : "Play all"; b.classList.toggle("hot", all); }
}
/** The line that runs through the section that sounds. Called for each picture. */
function jamRun() {
  if (!playing || (!crLooping() && !jamStaged())) { if (JAM.run) { JAM.run.style.opacity = 0; JAM.run = null; } return; }
  const j = jamList().find(x => x.pattern === CR.pid), h = j && $(`#cr-grid .cr-sec[data-id="${j.id}"] i`); if (h !== JAM.run) { if (JAM.run) JAM.run.style.opacity = 0; JAM.run = h; } if (!h) return;
  const n = (jamStaged() ? jamBars(j) : pat(j.pattern).bars) * STEPS; h.style.opacity = 1; h.style.transform = `scaleX(${(((CR.nowStep % n) + n) % n / n).toFixed(4)})`;
}
function jamMenu(e, j) {
  e.preventDefault(); const list = jamList(), at = list.indexOf(j), set = (body, said) => () => jamDo({ section: j.id, ...body }, said);
  openMenu(e, [["Hear it", () => jamGo(j.pattern, true)], ...[1, 2, 4, 8].filter(n => n !== j.times).map(n => [`Play it ${n === 1 ? "once" : n + " times"}`, set({ do: "times", times: n })]),
    ...(at ? [["Move left", set({ do: "move", to: at - 1 })]] : []), ...(at < list.length - 1 ? [["Move right", set({ do: "move", to: at + 1 })]] : []), ["The same again", async () => { await jamGo(j.pattern); crDo({ do: "section" }); }], ["Remove", set({ do: "remove" }, `${j.name}: gone`), "bad"]]);
}
async function jamDo(body, said = "") {
  let r; try { await save(); r = await api("POST", "/create/jam", body, { quiet: true }); } catch (e) { crSay(e.message, "", [], true); return null; }
  await crPulled(); if (body.do === "remove" && r.pattern === CR.pid) { const next = jamList()[0]; next ? await jamGo(next.pattern) : (crLoop(false), crForget()); } crParts(); crFacts(); if (said) crSay(said); return r;
}
async function jamPart(j, ch) { const p = pat(j.pattern), on = p && jamHas(p, ch), name = (P.rack[ch] || {}).name; if (await jamDo({ do: "part", section: j.id, channel: ch })) { CR.born[ch] = on ? 0 : performance.now(); crSay(on ? `${name}: out of ${j.name}` : `${name}: in ${j.name}`); } }
/** Onto another section: the one that loops, from the next bar if music plays. */
async function jamGo(pid, start) {
  if (!pat(pid)) return; const going = crLooping(), all = jamStaged(); if (pid === CR.pid) { if (start && !going) await crLoop(true, true); return; }
  crKeep(pid); CR.model = null; crParts(); crFacts(); if (going || all || start) { if (going) await crBar(); await crLoop(true, true); }
}
/** Until just before the next bar of what plays, so a change of section lands on the beat. */
function crBar() {
  if (CR.anchor === null || !playing) return Promise.resolve(); const bar = (240 / (+$("#bpm").value || 120)) * 1000, left = bar - (((performance.now() - CR.anchor) % bar) + bar) % bar;
  return new Promise(r => setTimeout(r, Math.max(0, left - 70)));
}
async function jamAll(on) {
  if (!on) { stop(); CR.staged = false; crParts(); crFacts(); return; } if (!jamList().length) return crSay("Add something first", "", crIdeas());
  await save(); CR.anchor = null; CR.seen = []; CR.staged = true; CR.playingMine = true; mode = "song";
  try { await api("POST", "/transport/play", { mode: "song", start: 0, staged: true }, { quiet: true }); } catch (e) { CR.staged = false; crSay(e.message, "", [], true); } crFacts();
}
