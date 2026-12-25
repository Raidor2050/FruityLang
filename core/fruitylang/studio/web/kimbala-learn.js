// "Play your kalimba": pick a song from the book, and its notes rise from underneath to the tines they
// are played on. The microphone listens to a real kalimba and says which notes were right.
//
// "Wait for me" stands still at each note until it is heard. "Keep time" goes on, and tells how early
// or late each one was. What was played goes onto the piano roll at the end, if you want it.
//
// The ears here only have to tell seventeen or twenty-one tines apart, so they work in the page, a few
// hundredths of a second behind the thumb: a tine was plucked when its own pitch jumps up, and the
// jump isn't just the overtone of a lower one plucked with it.
"use strict";

const KLN = { f: null, song: null, keys: localStorage.klnKeys === "21" ? 21 : 17, wait: localStorage.klnWait !== "0", bass: localStorage.klnBass === "1", speed: +localStorage.klnSpeed || 1, on: "", raf: 0, turn: 0, best: klnRead() };
function klnRead() { try { return JSON.parse(localStorage.klnBest || "{}"); } catch { return {}; } }
/** The tines from left to right, as they lie on the instrument: the longest in the middle. */
const KT_LAY = { 17: [86, 83, 79, 76, 72, 69, 65, 62, 60, 64, 67, 71, 74, 77, 81, 84, 88], 21: [86, 83, 79, 76, 72, 69, 65, 62, 59, 55, 53, 57, 60, 64, 67, 71, 74, 77, 81, 84, 88] };
const KT_LATE = .065, KT_NEAR = .2;  // seconds: what the ears need, and how far off is still right
const klnNum = (n) => ({ 0: 1, 2: 2, 4: 3, 5: 4, 7: 5, 9: 6, 11: 7 })[n % 12], klnDots = (n) => (n >= 84 ? "¨" : n >= 72 ? "˙" : n < 60 ? "." : ""), klnName = (n) => NOTE[n % 12] + (Math.floor(n / 12) - 1);

function klnOpen(f) {
  if (KLN.f) klnClose(); if (KL.on) return; if (f.demo) lyDemo(false);
  const box = el("div", "kt"), side = el("div", "kt-side"), list = el("div", "kt-list"), cv = el("canvas", "kt-cv"), bar = el("div", "kt-bar"), say = el("p", "kt-say"), find = el("input", "kt-find"); find.placeholder = `Find in ${KT_SONGS.length} songs`; find.spellcheck = false; find.oninput = () => klnList(find.value); find.onkeydown = (e) => e.stopPropagation();
  const two = (name, now, rows, pick) => { const s = el("div", "kt-two"); s.ariaLabel = name; rows.forEach(([v, t, tip]) => { const b = btn(t, v === now() ? "on" : "", () => { pick(v); [...s.children].forEach((x, i) => x.classList.toggle("on", rows[i][0] === now())); }, tip); s.append(b); }); return s; };
  const speed = el("input"); speed.type = "range"; speed.min = 40; speed.max = 120; speed.step = 5; speed.value = KLN.speed * 100; speed.title = "How fast"; const told = el("small", "", ""), tell = () => { told.textContent = KLN.song ? `${Math.round(KLN.song[3] * KLN.speed)} BPM` : ""; }; KLN.tell = tell; speed.oninput = () => { KLN.speed = localStorage.klnSpeed = speed.value / 100; tell(); };
  KLN.go = btn("Start", "kt-go", () => (KLN.on === "play" ? klnEnd(true) : klnPlay())); KLN.hear = btn("Hear it", "kt-hear", () => (KLN.on === "hear" ? klnStop() : klnHear()));
  bar.append(KLN.go, KLN.hear, two("How it goes", () => KLN.wait, [[true, "Wait for me", "Each note waits until you play it"], [false, "Keep time", "The song goes on, and your timing counts"]], (v) => { KLN.wait = v; localStorage.klnWait = +v; klnStop(); }), two("Keys", () => KLN.keys, [[17, "17 keys"], [21, "21 keys"]], (v) => { KLN.keys = localStorage.klnKeys = v; klnStop(); }), two("Hands", () => KLN.bass, [[false, "Melody", "One note at a time"], [true, "Both thumbs", "With the low notes too"]], (v) => { KLN.bass = v; localStorage.klnBass = +v; klnStop(); }), speed, told, btn("Close", "kt-x", () => klnClose()));
  side.append(find, list); box.append(side, cv, say, bar); Object.assign(KLN, { f, box, list, cv, say, glow: new Map(), hits: [] }); f.el.append(box); spring(box, [{ opacity: 0, transform: "translateY(4%)" }, { opacity: 1, transform: "none" }], { ms: 480 });
  cv.onpointerdown = (e) => { const r = cv.getBoundingClientRect(), n = klnAt((e.clientX - r.left) / r.width); if (!n) return; e.preventDefault(); f.key(n, 96); setTimeout(() => f.key(n, 0), 260); klnHit(n, performance.now() / 1000, .8); };
  KLN.esc = (e) => { if (e.key === "Escape" && KLN.f) { e.stopPropagation(); klnClose(); } }; addEventListener("keydown", KLN.esc, true);
  klnPick(KLN.song || KT_SONGS[1]); klnList(""); KLN.raf = requestAnimationFrame(klnDraw);
}
function klnClose() { klnStop(); cancelAnimationFrame(KLN.raf); removeEventListener("keydown", KLN.esc, true); if (KLN.box) KLN.box.remove(); KLN.f = KLN.box = null; }
function klnList(want) {
  const w = want.trim().toLowerCase(), some = KT_SONGS.filter(s => !w || `${s[0]} ${s[1]}`.toLowerCase().normalize("NFD").replace(/[̀-ͯ]/g, "").includes(w.normalize("NFD").replace(/[̀-ͯ]/g, "")));
  KLN.list.replaceChildren(...[1, 2, 3].flatMap(k => { const row = some.filter(s => s[4] === k); return row.length ? [el("h4", "", ["", "Easy", "A little harder", "Hard"][k]), ...row.map(s => { const b = btn("", "kt-song" + (s === KLN.song ? " on" : ""), () => { klnPick(s); klnList(want); }), got = KLN.best[s[0]]; b.append(el("b", "", s[0]), el("small", "", got ? `${s[1]}. Best ${got}%` : s[1])); return b; })] : []; }), ...(some.length ? [] : [el("p", "", "No song like that in the book")]));
}
function klnPick(s) { klnStop(); KLN.song = s; KLN.tell(); klnSay(s[1] === "Made for FruityLang" ? `${s[0]}. ${s[1]}` : `${s[0]}. ${s[1]}. Tuned in C, like the kalimba`); klnReady(); }
function klnSay(t, acts = []) { KLN.say.replaceChildren(t, ...acts.map(([x, fn]) => btn(x, "kl-act", fn))); }
/** The song as rows of notes that are played together. */
function klnReady() { KLN.notes = klnNotes(KLN.song, KLN.bass).map(([t, len, n, low]) => ({ t, len, n, low, got: 0, off: 0 })); KLN.rows = []; for (const n of KLN.notes) { const last = KLN.rows.at(-1); if (last && Math.abs(last.t - n.t) < .01) last.all.push(n); else KLN.rows.push({ t: n.t, all: [n] }); } KLN.at = -2; KLN.row = 0; KLN.hits = []; }
const klnRate = () => KLN.song[3] * KLN.speed / 60;  // beats a second

// ── playing it ───────────────────────────────────────────────────────────
function klnHear() { klnStop(); klnReady(); KLN.on = "hear"; KLN.t = performance.now(); KLN.hear.textContent = "Stop"; KLN.at = -.5; }
async function klnPlay() {
  klnStop(); klnReady(); const turn = KLN.turn; if (playing) stop(); klnSay("Opening the microphone…"); const ears = await klnEars(turn); if (turn !== KLN.turn || !KLN.f) return;
  KLN.on = "play"; KLN.t = performance.now(); KLN.go.textContent = "Finish"; KLN.go.classList.add("on"); klnSay(ears || (KLN.wait ? "Play the notes that glow. The song waits for you" : "Get ready, then play each note as it reaches its tine"));
}
function klnStop() {
  KLN.turn++; KLN.on = ""; if (KLN.stream) KLN.stream.getTracks().forEach(t => t.stop()); try { KLN.from?.disconnect(); } catch { /* already */ } KLN.stream = KLN.from = KLN.ear = null; if (KLN.f && KLN.down) for (const n of KLN.down.keys()) KLN.f.key(n, 0); KLN.down = new Map(); if (KLN.go) { KLN.go.textContent = "Start"; KLN.go.classList.remove("on"); KLN.hear.textContent = "Hear it"; }
}
function klnEnd(early) {
  const f = KLN.f, all = KLN.notes.length, got = KLN.notes.filter(n => n.got).length, off = KLN.notes.filter(n => n.got).map(n => n.off), wait = KLN.wait, turn = KLN.hits.length; klnStop(); if (early && !turn) { klnReady(); return klnSay("Nothing was played yet. Press Start and try again"); }
  const part = Math.round(100 * got / all), mean = off.length ? off.reduce((a, b) => a + b, 0) / off.length : 0, wrong = KLN.hits.filter(h => !h.ok).length; if (!early && part > (KLN.best[KLN.song[0]] || 0)) { KLN.best[KLN.song[0]] = part; localStorage.klnBest = JSON.stringify(KLN.best); klnList($(".kt-find", KLN.box).value); }
  const time = wait || off.length < 4 ? "" : Math.abs(mean) < .035 ? ", right on time" : mean > 0 ? `, ${Math.round(mean * 1000)} ms late` : `, ${Math.round(-mean * 1000)} ms early`;
  klnSay(`${got} of ${all} notes${wrong ? `, ${wrong} others` : ""}${time}. ${part > 94 ? "You know this one" : part > 74 ? "Nearly there" : part > 40 ? "Once more, a little slower" : "Try it with Wait for me first"}`, [["What I played to the piano roll", () => klnRoll(f, false)], ["The song to the piano roll", () => klnRoll(f, true)], ["Again", klnPlay]]);
}
/** What was played, or the song as it is written, on this sound's piano roll. */
async function klnRoll(f, book) {
  const step = barLen() / STEPS, list = book ? klnNotes(KLN.song, KLN.bass).map(([t, len, n, low]) => [t, len, n, low ? 72 : 96]) : KLN.hits.map(h => [h.at, h.len || 1, h.n, Math.round(56 + 60 * h.v)]); if (!list.length) return;
  const first = Math.max(0, Math.floor(Math.min(...list.map(x => x[0])) / KLN.song[2]) * KLN.song[2]), snap = KL.snap; KL.snap = book || KLN.wait ? "1" : snap; klnClose(); klSay(f, "Onto the piano roll…");
  KL.take = { f, got: { notes: list.map(([t, len, n, v]) => [(t - first) * 4 * step, len * 4 * step, n, v]), cents: 0, step }, step, beat0: 0, own: false, flat: true };
  try { await klPut(); } catch (e) { klSay(f, e.message || "That didn't work"); }
}

// ── the ears ─────────────────────────────────────────────────────────────
async function klnEars(turn) {
  const c = ctx(), id = localStorage.mic; let s = null;
  try {
    s = await navigator.mediaDevices.getUserMedia({ audio: { ...(id ? { deviceId: { ideal: id } } : {}), echoCancellation: false, noiseSuppression: false, autoGainControl: false, channelCount: { ideal: 1 } } }); if (turn !== KLN.turn) { s.getTracks().forEach(t => t.stop()); return ""; }
    const a = c.createAnalyser(); a.fftSize = 8192; a.smoothingTimeConstant = 0; a.minDecibels = -120; KLN.from = c.createMediaStreamSource(s); KLN.from.connect(a); Object.assign(KLN, { stream: s, ear: klnEar(c.sampleRate / 8192, KT_LAY[KLN.keys]), look: a, bins: new Float32Array(a.frequencyBinCount) }); return "";
  } catch (e) { return `${e.name === "NotFoundError" ? "No microphone found" : e.name === "NotAllowedError" ? "Windows is keeping the microphone from FruityLang" : "The microphone didn't start"}. You can play the tines here with the mouse`; }
}
/** Which tines were just plucked, from one spectrum after another: ear(decibels, now, expected). */
function klnEar(step, tines) {
  const all = [...tines].sort((a, b) => a - b), past = [], last = new Map();
  return (db, now, wanted) => {
    const near = (hz) => { let top = -200, at = 0; const a = Math.floor(hz * .974 / step), b = Math.ceil(hz * 1.026 / step); for (let i = a; i <= b; i++) if (db[i] > top) { top = db[i]; at = i; } return at > a - 1 && db[at] >= db[at - 1] && db[at] >= db[at + 1] ? top : top - 14; };
    const v = all.map(n => near(440 * 2 ** ((n - 69) / 12))), old = past.find(p => now - p.t < .13) || past.at(-1); past.push({ t: now, v }); while (past.length && now - past[0].t > .3) past.shift(); if (!old || now - past[0].t < .06) return [];
    const up = v.map((x, i) => x - old.v[i]), loud = Math.max(...v), out = [];
    all.forEach((n, i) => {
      const want = wanted.has(n), need = want ? 4.5 : 9; if (v[i] < -72 || v[i] < loud - (want ? 26 : 16) || up[i] < need || now - (last.get(n) ?? -9) < .14) return;
      const hz = 2 ** (n / 12); for (let k = 0; k < i; k++) { const by = hz / 2 ** (all[k] / 12); if (up[k] > 5 && [2, 3, 4, 5.4, 6.27].some(o => Math.abs(Math.log2(by / o)) < .05) && v[k] > v[i] + (want ? 12 : -3)) return; }
      for (const k of [i - 1, i + 1]) if (k >= 0 && k < all.length && Math.abs(all[k] - n) < 3 && v[k] > v[i] + 7) return;  // the skirt of the tine beside it
      last.set(n, now); out.push([n, Math.min(1, Math.max(.2, (v[i] + 72) / 50))]);
    });
    return out;
  };
}
/** A tine was played: is it one the song is asking for? */
function klnHit(n, now, v) {
  if (!KLN.f) return; KLN.glow.set(n, { t: performance.now(), ok: true }); if (KLN.on !== "play") return; const at = KLN.wait ? (KLN.rows[KLN.row]?.t ?? KLN.at) : KLN.at - KT_LATE * klnRate(), h = { n, at: Math.max(0, +at.toFixed(3)), v, len: 1, ok: false };
  let best = null; for (const x of KLN.wait ? KLN.rows[KLN.row]?.all || [] : KLN.notes) if (x.n === n && !x.got) { const off = KLN.wait ? 0 : (at - x.t) / klnRate(); if (Math.abs(off) <= KT_NEAR && (!best || Math.abs(off) < Math.abs(best.off))) best = { x, off }; }
  if (best) { best.x.got = performance.now(); best.x.off = best.off; h.ok = true; h.len = best.x.len; } KLN.glow.set(n, { t: performance.now(), ok: h.ok }); if (!KLN.wait && !h.ok && at < 0) return; KLN.hits.push(h);
}

// ── the picture ──────────────────────────────────────────────────────────
function klnAt(x) { const lay = KT_LAY[KLN.keys], i = Math.floor((x - .02) / .96 * lay.length); return lay[i]; }
function klnDraw(ms) {
  if (!KLN.f || !KLN.box.isConnected) { if (KLN.f) klnClose(); return; } KLN.raf = requestAnimationFrame(klnDraw); const cv = KLN.cv, w = cv.clientWidth, h = cv.clientHeight; if (!w) return; const dt = Math.min(.1, (ms - (KLN.ms || ms)) / 1000); KLN.ms = ms;
  const lay = KT_LAY[KLN.keys], rate = klnRate(), end = klnBeats(KLN.song), row = KLN.rows[KLN.row], wanted = new Set(KLN.on === "play" ? (KLN.wait ? row?.all.filter(n => !n.got) || [] : KLN.notes.filter(n => !n.got && Math.abs(n.t - KLN.at) < .5 * rate)).map(n => n.n) : []);
  if (KLN.on === "play" && KLN.look) { KLN.look.getFloatFrequencyData(KLN.bins); for (const [n, v] of KLN.ear(KLN.bins, ms / 1000, wanted)) klnHit(n, ms / 1000, v); }
  if (KLN.on === "play" && KLN.wait) { if (row && row.all.every(n => n.got)) KLN.row++; const to = KLN.rows[KLN.row]?.t; if (to === undefined) { KLN.over = (KLN.over || 0) + dt; if (KLN.over > 1.1) { KLN.over = 0; klnEnd(false); } } else KLN.at += Math.min(to - KLN.at, dt * Math.max(rate, (to - KLN.at) * 5)); }
  else if (KLN.on) { KLN.at += dt * rate; if (KLN.at > end + rate * .6) { if (KLN.on === "hear") { klnStop(); klnReady(); } else klnEnd(false); } }
  if (KLN.on === "hear") { for (const n of KLN.notes) if (!n.got && KLN.at >= n.t) { n.got = ms; KLN.f.key(n.n, n.low ? 70 : 100); KLN.down.set(n.n, KLN.at + n.len * .95); KLN.glow.set(n.n, { t: ms, ok: true }); } for (const [n, t] of KLN.down) if (KLN.at >= t) { KLN.f.key(n, 0); KLN.down.delete(n); } }
  const g = sizeCanvas(cv, w, h), ink = KLN.f.p.look.split(" ").map(c => "#" + c), left = w * .02, col = w * .96 / lay.length, tip = (i) => h * (.44 - .20 * Math.abs(i - (lay.length - 1) / 2) / ((lay.length - 1) / 2)), beat = h * .115; g.clearRect(0, 0, w, h);
  // the box, the bridge and the tines, their tips toward you
  const wood = g.createLinearGradient(0, 0, 0, h * .5); wood.addColorStop(0, "#3b2110"); wood.addColorStop(1, "#1a0d06"); g.fillStyle = wood; g.beginPath(); g.roundRect(w * .005, 0, w * .99, h * .47, [0, 0, w * .02, w * .02]); g.fill(); g.fillStyle = "#c9b9a0"; g.fillRect(left, h * .055, w * .96, h * .012);
  lay.forEach((n, i) => {
    const x = left + (i + .5) * col, y = tip(i), lit = KLN.glow.get(n), age = lit ? (ms - lit.t) / 1000 : 9, sing = Math.exp(-age * 2.4), shake = still.matches ? 0 : Math.sin(ms * .09) * sing * col * .07, want = wanted.has(n), wide = col * .62;
    g.fillStyle = want ? ink[1] : age < .5 && !lit.ok ? "#ff5a4a" : "#b9b3aa"; g.globalAlpha = want ? .75 + .25 * Math.sin(ms * .008) : .62 + .38 * sing; g.beginPath(); g.moveTo(x - wide / 2, h * .01); g.lineTo(x + wide / 2, h * .01); g.lineTo(x + wide / 2 + shake, y - wide / 2); g.arc(x + shake, y - wide / 2, wide / 2, 0, Math.PI); g.closePath(); g.fill(); g.globalAlpha = 1;
    if (sing > .03 && lit.ok) { g.fillStyle = ink[0]; g.globalAlpha = sing * .5; g.beginPath(); g.arc(x, y - wide / 2, wide * (.6 + (1 - sing) * 1.3), 0, 7); g.fill(); g.globalAlpha = 1; }
    g.fillStyle = "#1b1008"; g.textAlign = "center"; g.font = `600 ${Math.min(15, col * .38)}px Outfit, sans-serif`; g.fillText(klnNum(n), x + shake, y - wide * .42); g.fillText(klnDots(n), x + shake, y - wide * .42 - Math.min(15, col * .38) * .8); g.fillStyle = "#ffffff66"; g.font = `${Math.min(11, col * .28)}px Outfit, sans-serif`; g.fillText(klnName(n), x, y + Math.min(13, col * .34));
  });
  // the notes, coming up from underneath
  g.save(); g.beginPath(); g.rect(0, h * .2, w, h * .8); g.clip(); const per = KLN.song[2]; g.fillStyle = "#ffffff12"; for (let b = Math.ceil(KLN.at / per) * per; ; b += per) { const y = h * .5 + (b - KLN.at) * beat; if (y > h) break; if (b >= 0) g.fillRect(left, y, w * .96, 1); }
  for (const n of KLN.notes) {
    const i = lay.indexOf(n.n); if (i < 0) continue; const y = tip(i) + h * .035 + (n.t - KLN.at) * beat, long = Math.max(col * .5, n.len * beat * .86); if (y > h || y + long < tip(i)) continue; const x = left + (i + .5) * col, wide = col * (n.low ? .42 : .56), gone = n.got && KLN.on !== "hear" ? (ms - n.got) / 260 : 0; if (gone >= 1) continue;
    const missed = KLN.on === "play" && !KLN.wait && !n.got && KLN.at - n.t > KT_NEAR * rate; g.globalAlpha = (missed ? .25 : 1) * (n.got && KLN.on !== "hear" ? 1 - gone : 1); g.fillStyle = n.got ? "#8cffb0" : n.low ? ink[2] : ink[0]; const top = Math.max(y, tip(i)); g.beginPath(); g.roundRect(x - wide / 2 * (1 + gone * .5), top, wide * (1 + gone * .5), Math.max(wide * .5, y + long - top), wide * .3); g.fill(); if (n.t - KLN.at < 12) { g.fillStyle = "#1b1008"; g.font = `600 ${Math.min(14, col * .34)}px Outfit, sans-serif`; g.fillText(klnNum(n.n), x, top + Math.min(17, col * .42)); } g.globalAlpha = 1;
  }
  g.restore(); if (KLN.on) { g.fillStyle = "#ffffff14"; g.fillRect(left, h - 3, w * .96, 3); g.fillStyle = ink[0]; g.fillRect(left, h - 3, w * .96 * Math.min(1, Math.max(0, KLN.at / end)), 3); }
}
