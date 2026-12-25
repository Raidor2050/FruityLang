// VoiceNox's own face (see LY_OWN in suite.js): the note you sing glides onto the scale, and the whole chain on cards.
// Live, from the sound itself (f.see.extra): note sung, note it became, how far off in semitones, held down, S, open, in, out.
"use strict";

const VX_KEYS = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"], VX_SCALES = [["Any note", 0xFFF], ["Major", 0xAB5], ["Minor", 0x5AD], ["Major five", 0x295], ["Minor five", 0x4A9], ["Harmonic", 0x9AD], ["Blues", 0x4E9]];
const VX_CARDS = [["Clean", ["gain", "ride", "locut", "hush", "breath", "deess"], 5], ["Tune", ["tune", "speed", "key", "scale", "vib", "throat"], -1], ["Tone", ["body", "mud", "front", "air", "hicut", "warm"], 4], ["Level", ["level", "peaks", "out", "live"], 3], ["Wide", ["twin", "harm", "harm2", "h_level"], -1], ["Space", ["room", "plate", "pre", "decay", "echo", "e_time", "e_fb", "duck"], -1]];
const VX_LIVE = { 3: "How far it is held down", 4: "How much S is taken out", 5: "Open while you sing, closed between the words" }, VX_LONG = 6;  // seconds across the lane
const vxAt = (f, id) => (f.moving || {})[id] ?? lyNow(f, id), vxKey = (f) => Math.round(vxAt(f, "key") * 11), vxScale = (f) => Math.round(vxAt(f, "scale") * 6);
const vxIn = (f, n) => (VX_SCALES[vxScale(f)][1] >> ((n - vxKey(f) + 120) % 12)) & 1;
const vxTurn = (f, id, v) => { if (Math.abs(lyNow(f, id) - v) < 1e-4) return; lyTell(f, id, v); lyTurn(f, id, v, true); const k = f.live.get(id); if (k) k.set(v); };

function vxSing(f) {
  const vx = f.vx, lane = el("div", "vx-lane"), cv = el("canvas"), said = el("div", "vx-said"), note = el("b"), cents = el("small"), bars = el("div", "vx-bars"), keys = el("div", "vx-keys"), scales = el("div", "vx-scales"), row = el("div", "ly-row vx-row");
  said.append(note, cents); vx.bars = [["In", 6], ["Held", 3], ["S", 4], ["Out", 7]].map(([t, i]) => { const b = el("i"); b.title = t; b.append(el("u"), el("span", "", t)); b.of = i; bars.append(b); return b; }); lane.append(cv, said, bars); Object.assign(vx, { cv, note, cents });
  vx.keys = VX_KEYS.map((t, i) => { const b = btn(t, "vx-key" + (t[1] ? " dark" : ""), () => { vxTurn(f, "key", i / 11); squash(b); }, `The song is in ${t}`); keys.append(b); return b; });
  vx.scales = VX_SCALES.map(([t], i) => { const b = btn(t, "", () => { vxTurn(f, "scale", i / 6); squash(b); }, i ? `Only the notes of ${t.toLowerCase()}` : "The nearest note, whatever the key"); scales.append(b); return b; });
  vx.song = btn("Song's key", "vx-song", () => { const got = vxSong(); if (!got) return toast("This song has no key yet"); vxTurn(f, "key", got[0] / 11); vxTurn(f, "scale", got[1] / 6); squash(vx.song); }, "Take the key of the open song"); scales.prepend(vx.song); vx.shown = "";
  const ids = ["tune", "speed", "vib", "level", "air", "twin", "harm", "plate"]; row.style.setProperty("--n", ids.length); row.append(...ids.map(id => lyMade(f, id))); return [lane, keys, scales, row];
}
/** The song's key as [note, scale]; null when it has none. */
function vxSong() {
  const m = /^([A-G])([#b♯♭]?)\s*(m(?:in(?:or)?)?\b)?/.exec(typeof songKey === "function" ? songKey() : ""); if (!m) return null; const n = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 }[m[1]] + (/[#♯]/.test(m[2]) ? 1 : m[2] ? -1 : 0); return [(n + 12) % 12, m[3] ? 2 : 1];
}
function vxAll(f) {
  const all = el("div", "ly-deep vx-all"); f.vx.meters = []; VX_CARDS.forEach(([t, ids, live], i) => {
    const box = el("section", "vx-card"), head = el("h4", "", t), row = el("div"); box.style.setProperty("--i", i); if (live >= 0) { const m = el("i", "vx-meter"); m.title = VX_LIVE[live]; m.of = live; head.append(m); f.vx.meters.push(m); } row.append(...ids.map(id => lyMade(f, id))); box.append(head, row); all.append(box);
  }); return [all];
}
/** The lane: the scale's notes lie across it, the sung line comes in warm and the tuned one cool on top. */
function vxDraw(f, dt) {
  const vx = f.vx, cv = vx.cv, w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return; const x = f.see.extra, sung = x[0] > 1 ? x[0] : 0, right = x[1], amount = vxAt(f, "tune"), now = performance.now() / 1000;
  // the ear hears it off, what comes out is that much nearer. The picture glides between two readings
  if (sung) { const near = vx.sung && Math.abs(sung - vx.sung) < 3, k = near ? 1 - Math.exp(-dt * 38) : 1, out = sung + (right - sung) * amount; vx.sung = near ? vx.sung + (sung - vx.sung) * k : sung; vx.out = near ? vx.out + (out - vx.out) * k : out; vx.right = right; } else vx.sung = 0;
  vx.past.push([now, vx.sung, vx.sung ? vx.out : 0]); while (vx.past.length && now - vx.past[0][0] > VX_LONG) vx.past.shift(); const span = 13, want = vx.sung ? vx.out : vx.mid; if (Math.abs(want - vx.mid) > 2.2 || vx.pull) { vx.pull = Math.abs(want - vx.mid) > .4; vx.mid += (want - vx.mid) * (1 - Math.exp(-dt * 4.5)); }
  const g = sizeCanvas(cv, w, h), [c, c2, c3] = f.p.look.split(" ").map(q => "#" + q), y = (m) => h * (.5 - (m - vx.mid) / span), head = w * .8, X = (t) => head - (now - t) / VX_LONG * head, one = h / span, good = vx.sung ? Math.max(0, 1 - Math.abs(vx.out - vx.right) / .3) : 0; vx.good += (good - vx.good) * (1 - Math.exp(-dt * 9));
  g.font = `600 ${Math.max(9, one * .42)}px Bahnschrift, sans-serif`; g.textBaseline = "middle";
  for (let n = Math.floor(vx.mid - span / 2); n <= vx.mid + span / 2 + 1; n++) { const lit = vx.lit[n] = (vx.lit[n] || 0) + ((vx.sung && n === vx.right ? 1 : 0) - (vx.lit[n] || 0)) * (1 - Math.exp(-dt * (vx.sung && n === vx.right ? 16 : 3.5))), inside = vxIn(f, n), root = (n - vxKey(f) + 120) % 12 === 0; if (!inside && lit < .02) continue;
    const at = y(n), tall = one * (.5 + lit * .34); g.globalAlpha = inside ? (root ? .2 : .1) + lit * .3 : lit * .2; const ink = g.createLinearGradient(0, 0, w, 0); ink.addColorStop(0, c); ink.addColorStop(.8, lit > .1 ? c2 : c); ink.addColorStop(1, "#0000"); g.fillStyle = ink; g.beginPath(); g.roundRect(w * .05, at - tall / 2, w * .93, tall, tall / 2); g.fill();
    g.globalAlpha = .45 + lit * .55; g.fillStyle = lit > .3 ? c2 : root ? c : "#fff"; g.fillText(noteName(n), w * .008, at); }
  g.lineJoin = g.lineCap = "round"; const path = (i) => { g.beginPath(); let on = false, last = 0; for (const p of vx.past) { if (!p[i] || (on && Math.abs(p[i] - last) > 4)) { on = false; if (!p[i]) continue; } const px = X(p[0]), py = y(p[i]); on ? g.lineTo(px, py) : g.moveTo(px, py); on = true; last = p[i]; } };
  for (const [i, ink, wide, soft] of [[1, c3, .07, .55], [2, c, .15, 1]]) { path(i); g.strokeStyle = ink; g.globalAlpha = .16 * soft; g.lineWidth = Math.max(5, one * wide * 5); g.stroke(); g.globalAlpha = .9 * soft; g.lineWidth = Math.max(1.5, one * wide); g.stroke(); }
  g.globalAlpha = 1; if (vx.sung) {  // where the voice is now: a drop of light, a ring when it sits
    const py = y(vx.out), r = one * (.24 + .3 * Math.min(1, f.see.level)), glow = g.createRadialGradient(head, py, 0, head, py, r * 5); glow.addColorStop(0, c2 + "cc"); glow.addColorStop(.25, c + "77"); glow.addColorStop(1, c + "00"); g.fillStyle = glow; g.fillRect(head - r * 5, py - r * 5, r * 10, r * 10); g.fillStyle = "#fff"; g.beginPath(); g.arc(head, py, r * .7, 0, 7); g.fill();
    g.globalAlpha = vx.good * .8; g.strokeStyle = c2; g.lineWidth = 1.5; g.beginPath(); g.arc(head, py, r * (1.5 + (still.matches ? 0 : .35 * Math.sin(now * 7))), 0, 7); g.stroke(); g.globalAlpha = .5; g.fillStyle = c3; g.beginPath(); g.arc(head, y(vx.sung), r * .32, 0, 7); g.fill(); g.globalAlpha = 1;
  }
  const word = vx.sung ? noteName(vx.right) : "", off = vx.sung ? Math.round((vx.sung - vx.right) * 100) : 0, line = !vx.sung ? "Sing" : Math.abs(off) < 8 ? "right on it" : off < 0 ? `${-off} cents low` : `${off} cents high`; if (word !== vx.word) { vx.word = word; vx.note.textContent = word; if (word && !still.matches) spring(vx.note, [{ scale: .72 }, { scale: 1 }], { ms: 460 }); }
  if (now - (vx.saidAt || 0) > .14 && vx.line !== line) { vx.saidAt = now; vx.line = line; vx.cents.textContent = line; } vx.note.style.setProperty("--good", vx.good.toFixed(3)); for (const b of vx.bars) b.style.setProperty("--v", Math.max(0, Math.min(1, x[b.of])).toFixed(3));
}

LY_OWN.voicenox = {
  tabs: [["sing", "Sing"], ["all", "Every knob"]],
  page(f) { f.vx = f.vx || { past: [], lit: {}, mid: 60, good: 0, sung: 0, out: 60, right: 60, preset: f.preset }; return f.page === "all" ? vxAll(f) : vxSing(f); },
  frame(f, dt) {
    const vx = f.vx; if (!vx) return;
    // another sound keeps the singer's key. An undo brings its own back
    if (f.preset !== vx.preset) { const mine = vx.mine; vx.preset = f.preset; if (mine && performance.now() - (f.touch || 0) < 600) for (const [id, v] of Object.entries(mine)) if (f.knobs[id] === undefined) vxTurn(f, id, v); }
    vx.mine = Object.fromEntries(["key", "scale", "live"].filter(id => f.knobs[id] !== undefined).map(id => [id, f.knobs[id]]));
    if (f.page === "all") { for (const m of vx.meters || []) m.style.setProperty("--v", Math.max(0, Math.min(1, f.see.extra[m.of])).toFixed(3)); return; }
    const k = vxKey(f), s = vxScale(f), now = `${k}/${s}`; if (now !== vx.shown) { vx.shown = now; vx.keys.forEach((b, i) => { b.classList.toggle("on", i === k); b.classList.toggle("in", !!vxIn(f, i + 60)); b.ariaPressed = i === k; }); vx.scales.forEach((b, i) => { b.classList.toggle("on", i === s); b.ariaPressed = i === s; }); }
    vxDraw(f, dt);
  },
};
