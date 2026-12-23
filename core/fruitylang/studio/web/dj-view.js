// What the Mix/DJ tab looks like. Everything that moves says something: the two songs run under
// one line, their beats meet in the middle, and each deck's moon grows full as a phrase ends.
"use strict";
const DV = { raf: 0, t: 0, w: 0, h: 0, stars: [], rings: [], warp: 0, hue: [28, 190], fps: 60 };

// ── the page ─────────────────────────────────────────────────────────────
function djBuild() {
  if (DJ.built) return; DJ.built = true; const box = $("#dj");
  const info = (n) => `<div class="dj-info" id="dj-info${n}" data-deck="${n}" style="--c:${DCOL[n]}"><div class="dj-name"><i class="dj-num">${n + 1}</i><div><b>Drag a song here</b><span></span></div><em class="dj-key" title="The key it sounds in. Click to fit the other deck"></em><strong class="dj-bpm" title="Its tempo now. Drag to change, double-click to go back"><u>--.-</u><small></small></strong><span class="dj-time" title="Click: time left or time gone"></span></div>
    <canvas class="dj-over" aria-label="The whole song: click to go there"></canvas><div class="dj-chips"></div></div>`;
  box.innerHTML = `<canvas id="dj-sky" aria-hidden="true"></canvas><div id="dj-lanes"><canvas id="dj-waves" aria-label="Both songs, moving under the line in the middle"></canvas><div id="dj-plan" hidden></div></div>
    <div id="dj-infos">${info(0)}<div id="dj-mid"><button id="dj-again" title="Take the whole mix back 16 bars and try it again (Backspace)"><svg viewBox="0 0 20 20"><path d="M5 10a5.6 5.6 0 1 1 1.8 4.1M5 10 2.6 7.6M5 10l2.5-2.3"/></svg><span>16 bars</span></button><button id="dj-tape" title="Record the mix as a WAV, with its tracklist"><i></i><span>Record</span></button><canvas id="dj-arc" title="The energy of your set so far, and where the next song would take it"></canvas></div>${info(1)}</div>
    <div id="dj-low"><div id="dj-table"><div id="dj-top"></div><div id="dj-stage"></div></div>
    <div id="dj-crate"><div class="dj-cratebar"><input id="dj-find" type="search" placeholder="Search your crate" aria-label="Search your crate"><div class="seg" id="dj-look"><button data-look="list">List</button><button data-look="sky">Sky</button></div><button class="btn" id="dj-add">Add music</button></div><div id="dj-making" hidden></div><div id="dj-rows" role="listbox" aria-label="The crate"></div><canvas id="dj-stars" hidden aria-label="Your songs as stars: what mixes well shines"></canvas><div id="dj-hint"></div></div></div><input type="file" id="dj-files" multiple hidden accept="audio/*,.flac,.m4a"><div id="dj-drop" hidden>Drop it into the crate</div><div id="dj-ask" hidden></div>`;
  $("#dj-again").onclick = () => DO.again(null, true); $("#dj-tape").onclick = () => djTape().catch(quietly); $("#dj-find").oninput = (e) => { DJ.find = e.target.value; DJ.chosen = -1; djCrate(); };
  $("#dj-look").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; DJ.look = localStorage.djLook = b.dataset.look; djLookNow(); };
  $("#dj-add").onclick = (e) => djAddMenu(e.currentTarget); $("#dj-files").onchange = (e) => { djFiles(e.target.files); e.target.value = ""; };
  box.addEventListener("dragover", (e) => { if ([...e.dataTransfer.types].includes("Files")) { e.preventDefault(); $("#dj-drop").hidden = false; } }); box.addEventListener("dragleave", (e) => { if (!e.relatedTarget) $("#dj-drop").hidden = true; });
  box.addEventListener("drop", (e) => { $("#dj-drop").hidden = true; if (e.dataTransfer.files.length) { e.preventDefault(); e.stopPropagation(); djFiles(e.dataTransfer.files); } });
  for (const d of DK) {
    const at = $(`#dj-info${d.n}`), over = $(".dj-over", at); over.onpointerdown = (e) => { if (!d.row) return; over.setPointerCapture(e.pointerId); const go = (x) => { const r = over.getBoundingClientRect(), p = djClamp((x.clientX - r.left) / r.width, 0, 1) * d.row.seconds * SR; d.on ? djSend({ k: "leap", d: d.n, at: p }) : djSend({ k: "seek", d: d.n, at: snapBeat(d, p) }); }; go(e); over.onpointermove = go; over.onpointerup = () => (over.onpointermove = null); };
    $(".dj-key", at).onclick = () => DO.fit(d, true); $(".dj-time", at).onclick = () => { d.gone = !d.gone; }; const bpm = $(".dj-bpm", at); bpm.ondblclick = () => djSet(`${d.n}.tempo`, .5);
    bpm.onpointerdown = (e) => { bpm.setPointerCapture(e.pointerId); const y = e.clientY, v = djGet(`${d.n}.tempo`); bpm.onpointermove = (m) => djSet(`${d.n}.tempo`, v + (y - m.clientY) / 900); bpm.onpointerup = () => (bpm.onpointermove = null); };
    djTakes(at, d.n);
  }
  const lanes = $("#dj-waves"); lanes.onwheel = (e) => { e.preventDefault(); DJ.zoom = djClamp(DJ.zoom * (e.deltaY < 0 ? 1.15 : .87), 28, 420); localStorage.djZoom = DJ.zoom; };
  lanes.onpointerdown = (e) => { const r = lanes.getBoundingClientRect(), d = DK[e.clientY - r.top < r.height / 2 ? 0 : 1]; if (!d.row) return; lanes.setPointerCapture(e.pointerId); let x = e.clientX; djSend({ k: "touch", d: d.n, on: true }); lanes.onpointermove = (m) => { djSend({ k: "turn", d: d.n, by: (x - m.clientX) / DJ.zoom * SR * (d.speed || 1) }); x = m.clientX; }; lanes.onpointerup = lanes.onpointercancel = () => { djSend({ k: "touch", d: d.n, on: false }); lanes.onpointermove = lanes.onpointerup = null; }; };
  DJ.zoom = +localStorage.djZoom || DJ.zoom; DJ.look = localStorage.djLook || "list"; new ResizeObserver(() => { DV.w = 0; djFit(); }).observe(box); dpBuild(); djStarsReady(); djLookNow(); djHints();
}
function djTakes(node, n) { node.addEventListener("dragover", (e) => { if ([...e.dataTransfer.types].includes("text/dj")) { e.preventDefault(); node.classList.add("take"); } }); node.addEventListener("dragleave", () => node.classList.remove("take")); node.addEventListener("drop", (e) => { node.classList.remove("take"); const id = e.dataTransfer.getData("text/dj"); if (id) { e.preventDefault(); e.stopPropagation(); djLoad(n, id); } }); }
function enterDj() {
  djBuild(); DJ.on = true; if (!DV.raf) DV.raf = requestAnimationFrame(djFrame); djFetchCrate().then(() => { dpReady(); djCrate(); djMaking(); djInfo(0); djInfo(1); }).catch(quietly); djMarks();
  if (DJ.ctx && DJ.ctx.state === "suspended") DJ.ctx.resume();
}
function leaveDj() { DJ.on = false; DO.shift(null, false); }
function djMarks() { djMark(0); djMark(1); djInfo(0); djInfo(1); const p = $("#dj-tape"); if (p) p.classList.toggle("on", !!DJ.tape); dpMarks(); }

// ── a deck's lines ───────────────────────────────────────────────────────
function djWait(n, on) { const e = $(`#dj-info${n}`); if (e) e.classList.toggle("wait", on); }
function djLanded(n) {
  djInfo(n); djPads(n); djMark(n); DK[n].over2 = null; const at = $(`#dj-info${n}`); spring($(".dj-name", at), [{ opacity: 0, transform: `translateX(${n ? 60 : -60}px) scale(.96)` }, { opacity: 1, transform: "none" }], { ms: 760 }); DK[n].burst = 1; DV.warp = 1;
}
function djMark(n) { const at = $(`#dj-info${n}`); if (!at) return; const d = DK[n]; at.classList.toggle("on", d.on); at.classList.toggle("lead", DJ.lead === n && !!d.row); dpMarks(); }
const chip = (text, on, fn, title, cls = "") => { const b = btn(text, "dj-chip " + cls + (on ? " on" : ""), () => { squash(b); fn(); }, title); return b; };
function djInfo(n) {
  const d = DK[n], at = $(`#dj-info${n}`); if (!at || !DJ.built) return; const r = d.row; $(".dj-name b", at).textContent = r ? r.title : "Drag a song here"; $(".dj-name div span", at).textContent = r ? [r.artist, r.genre && !/^\W*\d+\W*$/.test(r.genre) ? r.genre : ""].filter(Boolean).join("  ·  ") : DJ.rows.length ? "or pick one and press its number" : "The crate is empty: add some music first";
  const k = $(".dj-key", at), c = r && heardKey(d); k.textContent = c ? camText(c) : ""; k.style.setProperty("--k", c ? `hsl(${keyHue(c)} 90% 70%)` : "transparent"); const o = heardKey(DK[1 - n]); k.dataset.gap = c && o ? keyGap(c, o) : "";
  const has = r && Object.keys(r.parts || {}).length, chips = $(".dj-chips", at), L = d.loop && d.loop.on;
  const group = (...x) => { const g = el("span", "dj-group"); g.append(...x); return g; };
  chips.replaceChildren(
    group(...STEMS.map(s => { const name = r && r.parts && r.parts[s] || STEM_NAME[s], b = chip(name, has && d.stems[s] !== false, () => DO.stem(d, s), has ? `${name}: click to mute, right-click for only that` : "Take the song apart, to mute or keep its voice, drums, bass and music", "stem" + (has ? "" : " no")); b.dataset.s = s; b.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); DO.onlyStem(d, s); }; return b; })),
    group(chip("−", false, () => DO.loopHalf(d, true), "Loop half as long"), chip(L ? `Loop ${djFrac(d.loop.beats || 4)}` : "Loop 4", L, () => (L ? djSend({ k: "loop", d: n, off: 1 }) : DO.beatLoop(d, 4)), "Loop the next four beats"), chip("+", false, () => DO.loopTwice(d, true), "Loop twice as long")),
    group(chip("◂", false, () => DO.fxPick(d, -1), "Another effect"), chip(`${FXS[d.fx]} ${djFrac(d.fxBeats)}`, d.fxOn, () => DO.fx(d, true), "The effect, in time. Scroll to change its beats"), chip("▸", false, () => DO.fxPick(d, 1), "Another effect")),
    group(chip("♭", false, () => DO.semis(d, -1), "A semitone down"), chip(d.semis ? `Key ${d.semis > 0 ? "+" : ""}${d.semis}` : "Key lock", d.lock, () => DO.lock(d, true), "Key lock: the tempo moves, the key stays"), chip("♯", false, () => DO.semis(d, 1), "A semitone up")),
    chip("Slip", d.slip, () => DO.slip(d, true), "Slip: scratch or loop, and it goes on where it would have been"));
  const fxb = chips.children[2]; fxb.onwheel = (e) => { e.preventDefault(); DO.fxBeats(d, e.deltaY < 0 ? 1 : -1); };
}
function djFit() { const box = $("#dj"); if (!box) return; const w = box.clientWidth, h = box.clientHeight; box.classList.toggle("tight", w < 1180 || h < 600); dpFit(); }

// ── frames ───────────────────────────────────────────────────────────────
function sizeOf(cv, most = 2) { const k = Math.min(most, devicePixelRatio || 1), w = Math.round(cv.clientWidth * k), h = Math.round(cv.clientHeight * k); if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } return [cv.clientWidth, cv.clientHeight, k]; }
function djFrame(ms) {
  if (!DJ.on) { DV.raf = 0; return; } DV.raf = requestAnimationFrame(djFrame); const dt = Math.min(.05, (ms - DV.t) / 1000 || .016); DV.t = ms; DV.fps += ((dt ? 1 / dt : 60) - DV.fps) * .05;
  for (const d of DK) {
    if (!d.row) continue; const S = DJ.ctx ? DJ.ctx.sampleRate : SR, want = d.pos + d.v * S * Math.min(.06, (performance.now() - d.t) / 1000) - (d.on ? d.v * S * Math.min(.12, (DJ.ctx && DJ.ctx.outputLatency) || 0) : 0); d.est += d.v * S * dt; const gap = want - d.est; d.est = Math.abs(gap) > SR * .12 ? want : d.est + gap * Math.min(1, dt * 9);
    d.spin = d.est / SR * (100 / 180) * Math.PI * 2; for (let k = 0; k < 4; k++) d.glow[k] += (d.peak[k] - d.glow[k]) * Math.min(1, dt * 18); d.burst *= Math.exp(-dt * 2.4);
    const p = partAt(d); if (p && p.i !== d.phrase) { if (d.phrase >= 0 && d.on) djTurned(d, p); d.phrase = p.i; }
  }
  dmTick(dt, ms); djSky(ms, dt); djWaves(ms); djOver(0); djOver(1); djNumbers(ms); dpFrame(ms, dt); if (DJ.look === "sky") djStars(ms, dt); DV.warp *= Math.exp(-dt * 1.6);
}
/** A new part of the song begins: its moon is full, and rings go out from it. */
function djTurned(d, p) { d.burst = 1; const at = dpMoonAt(d.n); if (at) DV.rings.push({ x: at.x, y: at.y, r: at.r, c: kindOf(p.p.kind)[1], t: performance.now(), big: p.p.kind === "drop" || p.p.kind === "chorus" }); if (p.p.kind === "drop") DV.warp = Math.max(DV.warp, .7); }
function djNumbers(ms) {
  if (ms - (DV.num || 0) < 90) return; DV.num = ms;
  for (const d of DK) {
    const at = $(`#dj-info${d.n}`), r = d.row, t = $(".dj-time", at), b = $(".dj-bpm u", at), s = $(".dj-bpm small", at); if (!r) { b.textContent = "--.-"; s.textContent = t.textContent = ""; continue; }
    b.textContent = bpmNow(d).toFixed(1); const pc = ((d.speed || 1) - 1) * 100; s.textContent = d.sync && DJ.lead !== d.n ? (d.locked ? "locked" : "syncing") : Math.abs(pc) < .005 ? "" : `${pc > 0 ? "+" : ""}${pc.toFixed(2)}%`; at.classList.toggle("locked", d.sync && d.locked && d.on);
    const gone = d.est / SR, left = (r.seconds - gone) / (d.speed || 1); t.textContent = d.gone ? say2(gone) : "-" + say2(left); t.classList.toggle("soon", d.on && left < 30);
    const L = d.loop && d.loop.on ? djFrac(d.loop.beats || 4) : ""; if (d.loopSaid !== L) { d.loopSaid = L; djInfo(d.n); }
  }
}

// ── the two songs ────────────────────────────────────────────────────────
function djWaves(ms) {
  const cv = $("#dj-waves"), [w, h, k] = sizeOf(cv), g = cv.getContext("2d"); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h); const mid = Math.round(w * .42), half = h / 2;
  for (const d of DK) djLane(g, d, w, half, mid, ms);
  // where the beats of both meet: a line from one to the other, bright when they are one
  const [a, b] = DK, both = a.row && b.row; if (both) { const close = Math.abs(((beatAt(a) % 1) - (beatAt(b) % 1) + 1.5) % 1 - .5), one = a.on && b.on && close < .03; g.fillStyle = one ? "#a6f04f" : "#857d70"; g.globalAlpha = one ? .8 : .35; g.fillRect(0, half - .5, w, 1); g.globalAlpha = 1; }
  const pulse = Math.max(...DK.map(d => (d.on ? Math.exp(-(beatAt(d) % 1) * 5) : 0))), grad = g.createLinearGradient(0, 0, 0, h); grad.addColorStop(0, "#fbf5ea00"); grad.addColorStop(.12, "#fbf5ea"); grad.addColorStop(.88, "#fbf5ea"); grad.addColorStop(1, "#fbf5ea00"); g.fillStyle = grad; g.fillRect(mid - 1, 0, 2, h);
  g.globalAlpha = .1 + pulse * .22; const glow = g.createLinearGradient(mid - 34, 0, mid + 34, 0); glow.addColorStop(0, "#fbf5ea00"); glow.addColorStop(.5, "#fbf5ea"); glow.addColorStop(1, "#fbf5ea00"); g.fillStyle = glow; g.fillRect(mid - 34, 0, 68, h); g.globalAlpha = 1;
}
function djLane(g, d, w, h, mid, ms) {
  const top = d.n ? h : 0, edge = 17, y0 = d.n ? h + 4 : edge + 3, tall = h - edge - 7, cy = y0 + tall / 2, c = DCOL[d.n]; if (!d.row) { g.fillStyle = "#857d70"; g.textAlign = "center"; g.font = "15px Bahnschrift, 'Segoe UI', sans-serif"; g.fillText(d.loading && $(`#dj-info${d.n}`).classList.contains("wait") ? "Loading" : `Deck ${d.n + 1}: drag a song here`, w / 2, top + h / 2 + 5); return; }
  const z = DJ.zoom / (d.speed || 1), pos = d.est / SR, at = (sec) => mid + (sec - pos) * z, from = pos - mid / z, to = pos + (w - mid) / z, W = d.wave, N = W.length / 3, level = djGet(`${d.n}.fader`) * (1 - .75 * djClamp((d.n ? 1 - djGet("x") : djGet("x")) * 2 - 1, 0, 1)), lit = d.on ? .55 + .45 * level : .62;
  // parts of the song: a coloured floor under the wave and a name where each one starts
  const ps = d.row.phrases || [], strip = d.n ? top + h - edge + 1 : top + 1, ph = edge - 3; const secOf = (bar) => posAt(d, d.row.down + bar * 4) / SR; g.textAlign = "left"; g.font = "600 11px Bahnschrift, 'Segoe UI', sans-serif";
  for (let i = 0; i < ps.length; i++) {
    const p = ps[i], s = secOf(p.bar), e = i + 1 < ps.length ? secOf(ps[i + 1].bar) : d.row.seconds; if (e < from || s > to) continue; const [name, col] = kindOf(p.kind), x1 = Math.max(-8, at(s)), x2 = Math.min(w + 8, at(e)), now = s <= pos && e > pos;
    g.globalAlpha = now ? .13 : .06; g.fillStyle = col; g.fillRect(x1, y0, x2 - x1, tall); g.globalAlpha = now ? 1 : .62; roundBar(g, x1 + 1, strip, Math.max(2, x2 - x1 - 2), ph, 7); g.fillStyle = "#0b0805"; g.globalAlpha = 1; const tx = Math.max(8, at(s) + 9), room = x2 - tx; if (room > 46) g.fillText(name, tx, strip + 11);
    if (room > 130 && now) { const left = Math.ceil((e - pos) / beatSecs(d) / (d.speed || 1)), nx = ps[i + 1]; const t = nx ? `${kindOf(nx.kind)[0]} in ${left} ${left === 1 ? "beat" : "beats"}` : `${left} beats left`; g.textAlign = "right"; g.fillText(t, Math.min(x2 - 9, w - 10), strip + 11); g.textAlign = "left"; }
    if (s > pos) { g.fillStyle = col; g.globalAlpha = .75; g.fillRect(Math.round(at(s)) - 1, y0, 2, tall); g.globalAlpha = 1; }
  }
  // the wave: low, middle and high laid over each other, from the middle out
  const step = Math.max(1, 150 / z / 1.2), a = Math.max(0, Math.floor(from * 150)), b = Math.min(N - 1, Math.ceil(to * 150)), half = tall / 2 - 2; const cols = d.n ? ["#1583b8", "#4fd8ff", "#eafcff"] : ["#d4541a", "#ffa04d", "#fff3df"], first = Math.floor(a / step) * step;
  const lo = djGet(`${d.n}.low`), md = djGet(`${d.n}.mid`), hi = djGet(`${d.n}.hi`), much = [Math.min(1, lo * 2), Math.min(1, md * 2), Math.min(1, hi * 2)];
  for (let q = 0; q < 3; q++) {
    g.beginPath(); const ys = []; let started = false; for (let i = first; i <= b; i += step) { let v = 0; for (let j = Math.max(0, Math.floor(i)); j < i + step && j < N; j++) { const y = W[j * 3 + q]; if (y > v) v = y; } const x = at(i / 150), y = Math.max(.6, v / 255 * half * (.35 + .65 * much[q])); if (!started) { g.moveTo(x, cy - y); started = true; } else g.lineTo(x, cy - y); ys.push(x, y); }
    for (let i = ys.length - 2; i >= 0; i -= 2) g.lineTo(ys[i], cy + ys[i + 1]); g.closePath(); g.globalAlpha = lit * [.95, .9, .95][q] * (.3 + .7 * much[q]); g.fillStyle = cols[q]; g.fill();
  }
  // what has been played is behind you: a veil over it
  g.globalAlpha = .42; g.fillStyle = "#000"; g.fillRect(0, y0, mid, tall); g.globalAlpha = 1;
  // beats, and the first of each bar
  const B = d.beats; let i = Math.max(0, Math.floor(beatAt(d, Math.max(0, from) * SR))); const wide = z * beatSecs(d) * (d.speed || 1) > 14;
  for (; i < B.length && B[i] / SR < to; i++) { const x = at(B[i] / SR), bar = (i - d.row.down) % 4 === 0; if (!bar && !wide) continue; const phrase = bar && (i - d.row.down) % 16 === 0; g.fillStyle = bar ? "#fbf5ea" : "#b0a899"; g.globalAlpha = bar ? .8 : .34; const len = phrase ? 13 : bar ? 9 : 5; g.fillRect(x - (bar ? 1 : .5), d.n ? top : top + h - len, bar ? 2 : 1, len); g.fillRect(x - (bar ? 1 : .5), d.n ? y0 + tall - len * .6 : y0, bar ? 2 : 1, len * .6); }
  g.globalAlpha = 1;
  if (d.voice) { g.fillStyle = "#ff7ad9"; const clash = DK[0].on && DK[1].on; for (let v = Math.max(0, Math.floor(from * 10)); v < d.voice.length && v / 10 < to; v++) if (d.voice[v]) { const x = at(v / 10); g.globalAlpha = .35 + d.voice[v] * .6; if (clash && singing(DK[1 - d.n], DK[1 - d.n].est + (v / 10 - pos) * SR / (d.speed || 1) * (DK[1 - d.n].speed || 1)) > .1) g.fillStyle = "#ff3344"; else g.fillStyle = "#ff7ad9"; g.fillRect(x, d.n ? y0 + 1 : y0 + tall - 4, z / 10 + .6, 3); } g.globalAlpha = 1; }
  const o = d.loop; if (o) { const x1 = at(o.a / SR), x2 = at(o.b / SR); g.globalAlpha = o.on ? .24 : .08; g.fillStyle = "#a6f04f"; g.fillRect(x1, y0, x2 - x1, tall); g.globalAlpha = o.on ? 1 : .4; g.fillRect(x1 - 1, y0, 2, tall); g.fillRect(x2 - 1, y0, 2, tall); g.globalAlpha = 1; }
  (d.row.cues || []).forEach((q, n) => { if (!q || q.at < from - 1 || q.at > to) return; const x = at(q.at), col = q.color || kindOf(q.kind)[1]; g.fillStyle = col; g.fillRect(x - 1, y0, 2, tall); const y = d.n ? y0 + tall - 16 : y0; g.beginPath(); g.roundRect(x - 1, y, 17, 16, [0, 5, 5, 0]); g.fill(); g.fillStyle = "#0b0805"; g.fillText(String(n + 1), x + 4, y + 12); });
  const cx = at(d.cue / SR); if (cx > -10 && cx < w + 10) { g.fillStyle = "#ffd84d"; const y = d.n ? y0 + tall : y0, s = d.n ? -1 : 1; g.beginPath(); g.moveTo(cx - 6, y); g.lineTo(cx + 6, y); g.lineTo(cx, y + 8 * s); g.fill(); }
  if (d.away !== null && d.away !== undefined && d.on) { const x = at(d.away / SR); g.setLineDash([4, 4]); g.strokeStyle = "#a98bff"; g.beginPath(); g.moveTo(x, y0); g.lineTo(x, y0 + tall); g.stroke(); g.setLineDash([]); }
}
function roundBar(g, x, y, w, h, r) { g.beginPath(); g.roundRect(x, y, w, h, Math.min(r, w / 2, h / 2)); g.fill(); }
function djOver(n) {
  const d = DK[n], cv = $(`#dj-info${n} .dj-over`), [w, h, k] = sizeOf(cv), g = cv.getContext("2d"); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h); if (!d.row || w < 20) return;
  if (!d.over2 || d.over2.w !== w * k) {   // the still part is drawn once
    const o = (d.over2 = { w: w * k, cv: document.createElement("canvas") }); o.cv.width = Math.round(w * k); o.cv.height = Math.round(h * k); const q = o.cv.getContext("2d"); q.scale(k, k); const N = d.wave.length / 3, cols = n ? ["#1583b8", "#4fd8ff", "#eafcff"] : ["#d4541a", "#ffa04d", "#fff3df"], base = h - 6;
    for (const [i, p] of (d.row.phrases || []).entries()) { const s = posAt(d, d.row.down + p.bar * 4) / SR / d.row.seconds, nx = d.row.phrases[i + 1], e = nx ? posAt(d, d.row.down + nx.bar * 4) / SR / d.row.seconds : 1; q.fillStyle = kindOf(p.kind)[1]; q.globalAlpha = .9; roundBar(q, s * w + .5, h - 5, Math.max(1, (e - s) * w - 1), 4, 2); q.globalAlpha = .07; q.fillRect(s * w, 0, (e - s) * w, base); }
    for (let b = 0; b < 3; b++) { q.fillStyle = cols[b]; q.globalAlpha = .92; for (let x = 0; x < w; x += 1.5) { let v = 0; const a = Math.floor(x / w * N), z = Math.max(a + 1, Math.floor((x + 1.5) / w * N)); for (let i = a; i < z; i += 3) v += d.wave[i * 3 + b]; v = v / Math.ceil((z - a) / 3) / 255; q.fillRect(x, base - v * base * 1.15, 1.1, v * base * 1.15); } }
  }
  g.drawImage(d.over2.cv, 0, 0, w, h); const x = d.est / SR / d.row.seconds * w; g.fillStyle = "#000"; g.globalAlpha = .58; g.fillRect(0, 0, x, h - 6); g.globalAlpha = 1;
  for (const [i, q] of (d.row.cues || []).entries()) if (q) { const cx = q.at / d.row.seconds * w; g.fillStyle = q.color || kindOf(q.kind)[1]; g.beginPath(); g.moveTo(cx - 4, 0); g.lineTo(cx + 4, 0); g.lineTo(cx, 6); g.fill(); }
  if (d.loop && d.loop.on) { g.fillStyle = "#a6f04f"; g.globalAlpha = .5; g.fillRect(d.loop.a / SR / d.row.seconds * w, 0, Math.max(2, (d.loop.b - d.loop.a) / SR / d.row.seconds * w), h - 6); g.globalAlpha = 1; } g.fillStyle = "#fbf5ea"; g.fillRect(x - 1, 0, 2, h); g.beginPath(); g.arc(x, h - 3, 4, 0, 7); g.fill();
}

// ── the night behind it: the clouds take the keys' colours, and follow the crossfader ─────
const SKY = `precision mediump float; uniform vec2 R; uniform float T, X, E, W; uniform vec3 A, B; uniform vec2 M[2]; uniform vec2 F;
float h(vec2 p){ p = fract(p * vec2(127.1, 311.7)); p += dot(p, p + 34.5); return fract(p.x * p.y); }
float n(vec2 p){ vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + vec2(1, 1)), f.x), f.y); }
float c(vec2 p){ float s = 0., a = .5; for (int i = 0; i < 4; i++) { s += a * n(p); p = p * 2.03 + vec2(1.7, 9.2); a *= .5; } return s; }
void main(){ vec2 u = gl_FragCoord.xy / R, p = vec2(u.x * R.x / R.y, u.y); float t = T * .018;
  float q = c(p * 1.7 + vec2(t, -t * .4)), k = c(p * 2.4 + vec2(q * 1.6 - t * 1.4, q + t * .3)); float cloud = smoothstep(.42, .86, k + (1. - u.y) * .16 - .05);
  float side = smoothstep(-.28, .28, u.x - .5 + (q - .5) * .5 - (X - .5) * .85); vec3 tint = mix(A, B, side); float rim = smoothstep(.5, .62, k) * (1. - smoothstep(.62, .82, k));
  vec3 col = tint * cloud * (.07 + E * .15) + tint * rim * (.03 + E * .09);
  for (int i = 0; i < 2; i++) { vec2 m = M[i]; float d = length(p - vec2(m.x * R.x / R.y, m.y)); float f = i == 0 ? F.x : F.y; col += (i == 0 ? A : B) * exp(-d * 5.5) * f * .34; }
  vec2 g = p * 46.; float s = h(floor(g)); if (s > .955) { vec2 o = fract(g) - .5; float tw = .5 + .5 * sin(T * (1. + s * 3.) + s * 90.); col += vec3(1., .95, .86) * smoothstep(.16, .0, length(o * vec2(1. / (1. + W * 5.), 1.))) * tw * (1. - cloud) * .55; }
  col *= smoothstep(-.1, .25, u.y) * .85 + .15; gl_FragColor = vec4(col + (h(gl_FragCoord.xy + T) - .5) * .008, 1.); }`;
function djSky(ms, dt) {
  const cv = $("#dj-sky"); if (DV.sky === null) return; if (!DV.sky) {
    const g = cv.getContext("webgl", { alpha: false, antialias: false, powerPreference: "low-power" }); if (!g) { DV.sky = null; return; } const mk = (t, s) => { const o = g.createShader(t); g.shaderSource(o, s); g.compileShader(o); if (!g.getShaderParameter(o, g.COMPILE_STATUS)) console.error(g.getShaderInfoLog(o)); return o; }, p = g.createProgram(); g.attachShader(p, mk(g.VERTEX_SHADER, "attribute vec2 a; void main(){ gl_Position = vec4(a, 0, 1); }")); g.attachShader(p, mk(g.FRAGMENT_SHADER, SKY)); g.linkProgram(p); g.useProgram(p); g.bindBuffer(g.ARRAY_BUFFER, g.createBuffer()); g.bufferData(g.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), g.STATIC_DRAW); g.enableVertexAttribArray(0); g.bindAttribLocation(p, 0, "a"); g.vertexAttribPointer(0, 2, g.FLOAT, false, 0, 0); const u = {}; for (const k of ["R", "T", "X", "E", "W", "A", "B", "M", "F"]) u[k] = g.getUniformLocation(p, k); DV.sky = { g, u, e: 0, col: [[1, .5, .2], [.3, .8, 1]], skip: 0 };
    cv.addEventListener("webglcontextlost", (e) => { e.preventDefault(); DV.sky = null; });
  }
  const s = DV.sky; if (++s.skip % (DV.fps < 45 ? 4 : 2)) return; const { g, u } = s, w = Math.max(2, Math.round(cv.clientWidth / 3)), h = Math.max(2, Math.round(cv.clientHeight / 3)); if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; g.viewport(0, 0, w, h); }
  const loud = Math.max(DK[0].on ? DK[0].glow[0] : 0, DK[1].on ? DK[1].glow[0] : 0); s.e += (Math.min(1, loud * 1.1) - s.e) * .25; DK.forEach((d, i) => { const c = heardKey(d), hue = c ? keyHue(c) : i ? 195 : 24, rgb = hslRgb(hue, .85, .58); for (let k = 0; k < 3; k++) s.col[i][k] += (rgb[k] - s.col[i][k]) * .04; });
  g.uniform2f(u.R, w, h); g.uniform1f(u.T, still.matches ? 0 : ms / 1000); g.uniform1f(u.X, djGet("x")); g.uniform1f(u.E, still.matches ? .3 : .25 + s.e * .75); g.uniform1f(u.W, still.matches ? 0 : DV.warp); g.uniform3fv(u.A, s.col[0]); g.uniform3fv(u.B, s.col[1]);
  const m = [], f = []; for (let i = 0; i < 2; i++) { const at = dpMoonAt(i), p = DK[i].row ? partAt(DK[i]) : null; m.push(at ? at.x / cv.clientWidth : i ? .6 : .2, at ? 1 - at.y / cv.clientHeight : .3); f.push(at && p ? .12 + p.done * .55 + DK[i].burst * .8 : 0); } g.uniform2fv(u.M, new Float32Array(m)); g.uniform2f(u.F, f[0], f[1]); g.drawArrays(g.TRIANGLES, 0, 3);
}
function hslRgb(h, s, l) { const f = (n) => { const k = (n + h / 30) % 12, a = s * Math.min(l, 1 - l); return l - a * Math.max(-1, Math.min(k - 3, 9 - k, 1)); }; return [f(0), f(8), f(4)]; }

// ── the crate as a list ──────────────────────────────────────────────────
function djLookNow() { $$("#dj-look button").forEach(b => b.classList.toggle("on", b.dataset.look === DJ.look)); $("#dj-rows").hidden = DJ.look !== "list"; $("#dj-stars").hidden = DJ.look === "list"; djCrate(); }
function djCrate() {
  const box = $("#dj-rows"); if (!box || DJ.look !== "list") { DV.starsAt = 0; djHints(); djArc(); return; } const rows = djShown(), had = new Map([...box.querySelectorAll(".dj-row")].map(e => [e.dataset.id, e.getBoundingClientRect().top]));
  if (!rows.length) { box.replaceChildren(djEmpty()); djHints(); djArc(); return; }
  const head = el("div", "dj-heads"); for (const [k, t] of [["match", "Mixes with"], ["title", "Song"], ["tempo", "BPM"], ["key", "Key"], ["energy", "Energy"]]) head.append(btn(t, DJ.sort === k ? "on" : "", () => { DJ.sort = k; djCrate(); }, k === "match" ? "Best next songs first: key, tempo and energy against the one that plays" : `Sort by ${t.toLowerCase()}`));
  box.replaceChildren(head, ...rows.slice(0, 400).map((r, i) => djRow(r, i))); if (had.size && !still.matches) for (const e of box.querySelectorAll(".dj-row")) { const was = had.get(e.dataset.id), now = e.getBoundingClientRect().top; if (was !== undefined && Math.abs(was - now) > 2 && Math.abs(was - now) < 900) spring(e, [{ transform: `translateY(${was - now}px)` }, { transform: "none" }], { ms: 520 }); }
  djMarkRow(); djHints(); djArc();
}
function djRow(r, i) {
  const e = el("div", "dj-row"), m = djMatch(r), on = DK.findIndex(d => d.id === r.id), ready = r.state === "ready"; e.dataset.id = r.id; e.draggable = ready; e.style.setProperty("--k", keyColor(r)); if (on >= 0) { e.classList.add("deck"); e.style.setProperty("--c", DCOL[on]); } if (DJ.played.has(r.id)) e.classList.add("played"); if (!ready) e.classList.add(r.state);
  const fit = el("i", "dj-fit"); if (on >= 0) { fit.textContent = on + 1; } else if (m !== null) { fit.style.setProperty("--m", m); fit.title = djWhy(r); } const t = el("div", "dj-song"); t.append(el("b", "", r.title), el("span", "", r.state === "waiting" ? "Listening to it" : r.state === "error" ? r.error : r.there === false ? "The file isn't where it was" : [r.artist, say2(r.seconds)].filter(Boolean).join("  ·  ")));
  const strip = el("div", "dj-strip"); for (const p of (ready && r.phrases) || []) { const s = el("i"); s.style.flex = p.bars; s.style.background = kindOf(p.kind)[1]; s.style.opacity = .35 + .65 * p.full; strip.append(s); } t.append(strip);
  const bpm = el("span", "dj-n", ready ? (Math.round(r.tempo * 10) / 10).toString() : ""), key = el("span", "dj-k", ready ? r.camelot : ""), en = el("span", "dj-e"); if (ready) { en.title = `Energy ${r.energy} of 10`; for (let k = 0; k < 5; k++) { const b = el("i"); b.style.opacity = djClamp(r.energy / 2 - k, .12, 1); en.append(b); } } key.title = r.key || "";
  const put = el("span", "dj-put"); if (ready) put.append(btn("1", "", (x) => { x.stopPropagation(); djLoad(0, r.id); }, "Onto deck 1"), btn("2", "", (x) => { x.stopPropagation(); djLoad(1, r.id); }, "Onto deck 2")); if (r.parts && Object.keys(r.parts).length) t.firstChild.append(el("em", "", "stems")); if (r.kind !== "file") t.firstChild.append(el("em", "ours", r.kind === "dream" ? "dream" : "yours"));
  e.append(fit, t, bpm, key, en, put); e.ondragstart = (x) => { x.dataTransfer.setData("text/dj", r.id); x.dataTransfer.effectAllowed = "copy"; e.classList.add("drag"); $("#dj").classList.add("carry"); }; e.ondragend = () => { e.classList.remove("drag"); $("#dj").classList.remove("carry"); };
  e.onclick = () => { DJ.chosen = i; djMarkRow(); }; e.ondblclick = () => { const n = !DK[0].row || !DK[0].on && DK[1].on ? 0 : !DK[1].on ? 1 : -1; n < 0 ? toast("Both decks are playing") : djLoad(n, r.id); }; e.oncontextmenu = (x) => { x.preventDefault(); x.stopPropagation(); djRowMenu(r, x); }; return e;
}
const djMarkRow = (scroll) => { const all = $$("#dj-rows .dj-row"); all.forEach((e, i) => e.classList.toggle("on", i === DJ.chosen)); if (scroll && all[DJ.chosen]) all[DJ.chosen].scrollIntoView({ block: "nearest", behavior: "smooth" }); };
function djWhy(r) { const d = DK[DJ.lead || 0].row ? DK[DJ.lead || 0] : DK.find(x => x.row); if (!d) return ""; const k = keyGap(heardKey(d), camOf(r)), t = tempoGap(bpmNow(d), r.tempo) * 100, e = (r.energy || 5) - (d.row.energy || 5); return [["The keys belong together", "The keys are close", "The key lifts it", "The keys rub: fit the key first"][k], t < .5 ? "same tempo" : `${t.toFixed(1)}% tempo change`, e > 1 ? "more energy" : e < -1 ? "calmer" : "the same energy"].join(", "); }
function djEmpty() { const e = el("div", "dj-empty"); if (DJ.rows.length) { e.append(el("b", "", "Nothing by that name")); return e; } e.append(el("b", "", "Your crate is empty"), el("span", "", "Drop songs or a whole folder's worth here. FruityLang finds their beats, phrases, key and energy by itself.")); const a = el("div"); a.append(btn("Add music", "btn hot", () => $("#dj-files").click()), btn("Use the song I'm making", "btn", djThisSong)); e.append(a); return e; }
function djMaking() {
  const b = $("#dj-making"); if (!b) return; const m = DJ.making && DJ.making.text ? DJ.making : DJ.splitting ? { text: DJ.splitting.phase === "model" ? "Getting the splitter" : `Taking ${((DJ.rows.find(r => r.id === DJ.splitting.id) || {}).title) || "the song"} apart`, done: DJ.splitting.done } : null; b.hidden = !m; if (!m) return;
  if (!b.firstChild) b.append(el("span"), el("i")); $("span", b).textContent = `${m.text}, ${Math.round((m.done || 0) * 100)}%`; $("i", b).style.width = `${(m.done || 0) * 100}%`;
}
function djHints() { const h = $("#dj-hint"); if (!h) return; const waiting = DJ.rows.filter(r => r.state === "waiting").length, any = DK.some(d => d.row); h.replaceChildren(...(waiting ? [el("span", "", `Listening to ${waiting} ${waiting === 1 ? "song" : "songs"}`)] : []), ...(any ? [btn("Dream up the next track", "text", (e) => djDreamMenu(e.currentTarget), "FruityLang writes a new song in a key and tempo that mix with this one")] : [])); }
function djAddMenu(at) { djMenu(at, [["Music files", () => $("#dj-files").click()], ["The song I'm making in FruityLang", djThisSong], ["A song I saved", async () => { const rows = await api("GET", "/dj/songs"); rows.length ? djMenu(at, rows.slice(0, 14).map(r => [r.name, async () => { DJ.making = await api("POST", "/dj/song", { path: r.path }); djMaking(); }])) : toast("No songs saved yet"); }]]); }
function djDreamMenu(at) { djMenu(at, [["What fits best", () => djDream()], ["House", () => djDream("house")], ["Techno", () => djDream("techno")], ["Trance", () => djDream("trance")], ["Drum and bass", () => djDream("dnb")], ["Trap", () => djDream("trap")], ["Lo-fi", () => djDream("lofi")]]); }
function djRowMenu(r, e) {
  const rows = r.state === "ready" ? [["Onto deck 1", () => djLoad(0, r.id)], ["Onto deck 2", () => djLoad(1, r.id)], ...(Object.keys(r.parts || {}).length ? [] : [["Take it apart: voice, drums, bass, music", () => djSplit(r.id)]]), ["Beats run at half this tempo", () => djGrid(r, { tempo: r.tempo / 2 })], ["Beats run at twice this tempo", () => djGrid(r, { tempo: r.tempo * 2 })], ["The bar starts a beat later", () => djGrid(r, { down: (r.down + 1) % 4 })]] : [];
  djMenu(e, [...rows, ["Take it out of the crate", async () => { if (DK.some(d => d.id === r.id)) return toast("It's on a deck"); await api("DELETE", `/dj/track/${r.id}`); DJ.rows = DJ.rows.filter(x => x.id !== r.id); djCrate(); toast("Out of the crate. The file is still where it was"); }]]);
}
async function djGrid(r, body) { const row = await api("PATCH", `/dj/track/${r.id}`, body); Object.assign(r, row); const d = DK.find(x => x.id === r.id); if (d) { d.row = { ...(await api("GET", `/dj/track/${r.id}`)) }; d.beats = gridOf2(d.row); d.over2 = null; djSend({ k: "beats", d: d.n, beats: Float64Array.from(d.beats) }); } djCrate(); toast("The beat grid moved"); }
function djMenu(at, rows) {
  const old = $("#dj-menu"); if (old) old.remove(); const m = el("div"); m.id = "dj-menu"; for (const [t, fn, cls] of rows) m.append(btn(t, cls || "", () => { m.remove(); fn(); })); const r = at.getBoundingClientRect ? at.getBoundingClientRect() : { left: at.clientX, bottom: at.clientY, top: at.clientY }; document.body.append(m); m.style.left = Math.max(8, Math.min(innerWidth - m.offsetWidth - 10, r.left)) + "px"; m.style.top = (r.bottom + m.offsetHeight + 12 > innerHeight ? Math.max(8, r.top - m.offsetHeight - 6) : r.bottom + 6) + "px";
  spring(m, [{ opacity: 0, transform: "scale(.86) translateY(-8px)" }, { opacity: 1, transform: "none" }], { ms: 460 }); [...m.children].forEach((b, i) => spring(b, [{ opacity: 0, transform: "translateX(-10px)" }, { opacity: 1, transform: "none" }], { ms: 420, delay: 22 * i })); setTimeout(() => addEventListener("pointerdown", function gone(e) { if (!m.contains(e.target)) { m.remove(); } else return; removeEventListener("pointerdown", gone, true); }, true)); return m;
}
function djAsk(text, acts) { const a = $("#dj-ask"); a.hidden = false; a.replaceChildren(el("p", "", text), ...acts.map(([t, fn], i) => btn(t, "btn" + (i ? "" : " hot"), () => { a.hidden = true; fn(); }))); popIn(a); }

// ── the arc of the night ─────────────────────────────────────────────────
function djArc() {
  const cv = $("#dj-arc"); if (!cv) return; const [w, h, k] = sizeOf(cv), g = cv.getContext("2d"); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h); const pts = DJ.set.slice(-9).map(s => s.energy), next = djShown().find(r => djMatch(r) > .6); if (!pts.length) { g.fillStyle = "#857d70"; g.font = "11px Bahnschrift, 'Segoe UI', sans-serif"; g.textAlign = "center"; g.fillText("The arc of your set", w / 2, h / 2 + 4); return; }
  const all = next ? [...pts, next.energy] : pts, X = (i) => 10 + i * (w - 20) / Math.max(1, all.length - 1), Y = (e) => h - 7 - (e - 1) / 9 * (h - 14); g.lineWidth = 2; g.lineCap = "round"; for (let i = 1; i < all.length; i++) { const last = i === all.length - 1 && next; g.setLineDash(last ? [2, 5] : []); const c = g.createLinearGradient(X(i - 1), 0, X(i), 0); c.addColorStop(0, `hsl(${40 - all[i - 1] * 4} 100% ${50 + all[i - 1] * 2}%)`); c.addColorStop(1, `hsl(${40 - all[i] * 4} 100% ${50 + all[i] * 2}%)`); g.strokeStyle = c; g.beginPath(); g.moveTo(X(i - 1), Y(all[i - 1])); const mx = (X(i - 1) + X(i)) / 2; g.bezierCurveTo(mx, Y(all[i - 1]), mx, Y(all[i]), X(i), Y(all[i])); g.stroke(); } g.setLineDash([]);
  all.forEach((e, i) => { const last = i === all.length - 1 && next; g.fillStyle = last ? "#857d70" : i === pts.length - 1 ? "#fbf5ea" : "#ff8a3d"; g.beginPath(); g.arc(X(i), Y(e), i === pts.length - 1 ? 4 : 2.6, 0, 7); g.fill(); });
}

// ── the crate as a sky ───────────────────────────────────────────────────
// Around: the key wheel, so neighbours mix. Out from the middle: the tempo. Bigger: more energy.
function djStarsReady() {
  const cv = $("#dj-stars"), pick = (e) => { const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let best = null, b = 22; for (const s of DV.stars) { const d = Math.hypot(s.x - x, s.y - y) - s.r; if (d < b) { b = d; best = s; } } return best; };
  cv.onpointermove = (e) => { const s = pick(e); DV.over = s ? s.row.id : null; cv.style.cursor = s ? "pointer" : ""; }; cv.onpointerleave = () => (DV.over = null); cv.ondblclick = (e) => { const s = pick(e); if (s) { const n = !DK[0].row || !DK[0].on && DK[1].on ? 0 : !DK[1].on ? 1 : -1; n < 0 ? toast("Both decks are playing") : djLoad(n, s.row.id); } }; cv.onclick = (e) => { const s = pick(e); if (s) { DV.pick = s.row.id; DJ.chosen = djShown().findIndex(r => r.id === s.row.id); } else DV.pick = null; }; cv.oncontextmenu = (e) => { const s = pick(e); if (s) { e.preventDefault(); e.stopPropagation(); djRowMenu(s.row, e); } };
}
function djStars(ms, dt) {
  const cv = $("#dj-stars"), [w, h, k] = sizeOf(cv), g = cv.getContext("2d"); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h); if (!w) return; const rows = djShown().filter(r => r.state === "ready"), cx = w / 2, cy = h / 2, rad = Math.min(w, h) / 2 - 24, t = rows.map(r => r.tempo), lo = Math.min(...t, 80), hi = Math.max(...t, 150), had = new Map(DV.stars.map(s => [s.row.id, s]));
  g.strokeStyle = "#fbf5ea"; g.lineWidth = 1; for (const q of [.35, .7, 1]) { g.globalAlpha = .06; g.beginPath(); g.arc(cx, cy, rad * q, 0, 7); g.stroke(); } g.font = "11px Bahnschrift, 'Segoe UI', sans-serif"; g.textAlign = "center"; for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6 - Math.PI / 2; g.globalAlpha = .75; g.fillStyle = `hsl(${((i + 1) * 30 + 340) % 360} 85% 68%)`; g.fillText(i + 1, cx + Math.cos(a) * (rad + 13), cy + Math.sin(a) * (rad + 13) + 4); }
  const load = DK.map(d => rows.findIndex(r => r.id === d.id)), seen = new Map(); DV.stars = rows.map((r) => { const c = camOf(r) || { n: 12, a: true }; let q = `${c.n}${Math.round(r.tempo / 3)}`; const same = seen.get(q) || 0; seen.set(q, same + 1); const a = (c.n - 1) * Math.PI / 6 - Math.PI / 2 + (c.a ? -.09 : .09) + (same % 2 ? 1 : -1) * Math.ceil(same / 2) * .085, d = (.24 + .74 * (r.tempo - lo) / Math.max(1, hi - lo)) * rad, x = cx + Math.cos(a) * d, y = cy + Math.sin(a) * d, o = had.get(r.id) || { x: cx, y: cy, r: 0 }, m = djMatch(r), size = 2.2 + (r.energy || 5) * .55; return { row: r, m, x: o.x + (x - o.x) * Math.min(1, dt * 5), y: o.y + (y - o.y) * Math.min(1, dt * 5), r: o.r + (size - o.r) * Math.min(1, dt * 7), c }; });
  const lead = DV.stars[load[DJ.lead || 0]]; if (lead) for (const s of DV.stars) if (s.m > .62 && s !== lead) { const p = (ms / 2600 + s.x * .01) % 1; g.globalAlpha = (s.m - .55) * .8; const c = g.createLinearGradient(lead.x, lead.y, s.x, s.y), hue = keyHue(s.c); c.addColorStop(0, `hsl(${keyHue(lead.c)} 90% 70%)`); c.addColorStop(1, `hsl(${hue} 90% 70%)`); g.strokeStyle = c; g.beginPath(); const mx = (lead.x + s.x) / 2 + (s.y - lead.y) * .12, my = (lead.y + s.y) / 2 - (s.x - lead.x) * .12; g.moveTo(lead.x, lead.y); g.quadraticCurveTo(mx, my, s.x, s.y); g.stroke(); const q = 1 - p, bx = q * q * lead.x + 2 * q * p * mx + p * p * s.x, by = q * q * lead.y + 2 * q * p * my + p * p * s.y; g.globalAlpha = 1; g.fillStyle = "#fff8ea"; g.beginPath(); g.arc(bx, by, 1.5, 0, 7); g.fill(); }
  for (const s of DV.stars) { const deck = load.indexOf(rows.indexOf(s.row)), shine = deck >= 0 ? 1 : s.m === null ? .55 : .16 + s.m * .84, hue = keyHue(s.c), beat = deck >= 0 && DK[deck].on ? Math.exp(-(beatAt(DK[deck]) % 1) * 4) : 0, big = s.r * (1 + beat * .5) * (DV.over === s.row.id ? 1.5 : 1), f = g.createRadialGradient(s.x, s.y, 0, s.x, s.y, big * 4); f.addColorStop(0, `hsl(${hue} 95% 72% / ${shine * .75})`); f.addColorStop(1, `hsl(${hue} 95% 60% / 0)`); g.globalAlpha = 1; g.fillStyle = f; g.beginPath(); g.arc(s.x, s.y, big * 4, 0, 7); g.fill(); g.globalAlpha = .25 + shine * .75; g.fillStyle = "#fff8ea"; g.beginPath(); g.arc(s.x, s.y, big * .6, 0, 7); g.fill(); if (deck >= 0) { g.strokeStyle = DCOL[deck]; g.lineWidth = 2; g.beginPath(); g.arc(s.x, s.y, big + 5, 0, 7); g.stroke(); g.lineWidth = 1; } }
  g.globalAlpha = 1; const named = DV.stars.filter(s => s.row.id === DV.over || s.row.id === DV.pick || load.includes(rows.indexOf(s.row)) || DV.stars.length < 9); g.font = "12px Bahnschrift, 'Segoe UI', sans-serif"; const lines = []; for (const s of named.sort((a, b) => a.y - b.y)) { const text = s.row.title.slice(0, 34); let y = s.y + 4; const x0 = s.x > w * .62 ? s.x - g.measureText(text).width - 16 : s.x, x1 = x0 + g.measureText(text).width + 16; for (const l of lines) if (x0 < l.x1 && x1 > l.x0 && y < l.y + 14) y = l.y + 14; lines.push({ x0, x1, y }); g.textAlign = s.x > w * .62 ? "right" : "left"; const x = s.x + (s.x > w * .62 ? -s.r - 8 : s.r + 8); g.lineWidth = 3; g.strokeStyle = "#000"; g.strokeText(text, x, y); g.fillStyle = "#fbf5ea"; g.fillText(text, x, y); if (s.row.id === DV.over) { g.fillStyle = "#b0a899"; const more = `${Math.round(s.row.tempo)} BPM, ${s.row.camelot}, energy ${s.row.energy}`; g.strokeText(more, x, y + 15); g.fillText(more, x, y + 15); } }
  if (!rows.length) { g.fillStyle = "#857d70"; g.textAlign = "center"; g.fillText("Add music, and every song becomes a star", cx, cy); }
}
