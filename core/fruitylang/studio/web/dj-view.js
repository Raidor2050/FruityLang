// What the Mix/DJ tab looks like. Everything that moves says something: the two songs run under
// one line, their beats meet in the middle, and each deck's moon grows full as a phrase ends.
"use strict";
/** Where the hand is as soon as the mouse says so, not once a frame. */
const HAND = "onpointerrawupdate" in window ? "onpointerrawupdate" : "onpointermove";
const DV = { raf: 0, t: 0, felt: 0, w: 0, h: 0, stars: [], rings: [], warp: 0, hue: [28, 190], fps: 60 };

// ── the page ─────────────────────────────────────────────────────────────
function djBuild() {
  if (DJ.built) return; DJ.built = true; const box = $("#dj");
  const info = (n) => `<div class="dj-info" id="dj-info${n}" data-deck="${n}" style="--c:${DCOL[n]}"><div class="dj-name"><i class="dj-num">${n + 1}</i><div><b>Drag a song here</b><span></span></div><button class="dj-lead" title="The sync master: the other deck follows this one">Master</button><em class="dj-key" title="The key it sounds in. Click to fit the other deck"></em><strong class="dj-bpm" title="Its tempo now. Drag to change, double-click to go back"><u>--.-</u><small></small></strong><span class="dj-time" title="Click: time left or time gone"></span></div>
    <canvas class="dj-over" aria-label="The whole song: click to go there"></canvas><div class="dj-chips"></div></div>`;
  box.innerHTML = `<canvas id="dj-sky" aria-hidden="true"></canvas><div id="dj-lanes"><canvas id="dj-waves" aria-label="Both songs, moving under the line in the middle"></canvas><div id="dj-plan" hidden></div></div>
    <div id="dj-infos">${info(0)}<div id="dj-mid"><button id="dj-again" title="Take the whole mix back 16 bars and try it again (Backspace)"><svg viewBox="0 0 20 20"><path d="M5 10a5.6 5.6 0 1 1 1.8 4.1M5 10 2.6 7.6M5 10l2.5-2.3"/></svg><span>16 bars</span></button><button id="dj-tape" title="Record the mix as a WAV, with its tracklist"><i></i><span>Record</span></button><canvas id="dj-arc" title="The energy of your set so far, and where the next song would take it"></canvas></div>${info(1)}</div>
    <div id="dj-low"><div id="dj-table"><div id="dj-top"></div><div id="dj-stage"></div></div>
    <div id="dj-crate"><div class="dj-cratebar"><input id="dj-find" type="search" placeholder="Search your crate" aria-label="Search your crate"><div class="seg" id="dj-look"><button data-look="list">List</button><button data-look="sky">Sky</button></div><button class="btn" id="dj-add">Add music</button></div><div id="dj-tabs" role="tablist" aria-label="Playlists"></div><div id="dj-making" hidden></div><div id="dj-rows" role="listbox" aria-label="The crate"></div><canvas id="dj-stars" hidden aria-label="Your songs as stars: what mixes well shines"></canvas><div id="dj-hint"></div></div></div><input type="file" id="dj-files" multiple hidden accept="audio/*,.flac,.m4a,.m3u8,.m3u"><div id="dj-drop" hidden>Drop it into the crate</div><div id="dj-ask" hidden></div>`;
  $("#dj-again").onclick = () => DO.again(null, true); $("#dj-tape").onclick = () => djTape().catch(quietly); $("#dj-find").oninput = (e) => { DJ.find = e.target.value; DJ.chosen = -1; DJ.sel.clear(); $("#dj-rows").scrollTop = 0; djCrate(); };
  $("#dj-look").onclick = (e) => { const b = e.target.closest("button"); if (!b) return; DJ.look = localStorage.djLook = b.dataset.look; djLookNow(); };
  $("#dj-add").onclick = (e) => djAddMenu(e.currentTarget); $("#dj-files").onchange = (e) => { djFiles(e.target.files); e.target.value = ""; };
  box.addEventListener("dragover", (e) => { if ([...e.dataTransfer.types].includes("Files")) { e.preventDefault(); $("#dj-drop").hidden = false; } }); box.addEventListener("dragleave", (e) => { if (!e.relatedTarget) $("#dj-drop").hidden = true; });
  box.addEventListener("drop", (e) => { $("#dj-drop").hidden = true; if (e.dataTransfer.files.length) { e.preventDefault(); e.stopPropagation(); djDropped([...e.dataTransfer.items]).catch(quietly); } });
  for (const d of DK) {
    const at = $(`#dj-info${d.n}`), over = $(".dj-over", at); over.onpointerdown = (e) => { if (!d.row) return; over.setPointerCapture(e.pointerId); const go = (x) => { const r = over.getBoundingClientRect(), u = djClamp((x.clientX - r.left) / r.width, 0, 1); if (d.row.live && u > .985) return djSend({ k: "now", d: d.n }); const p = d.row.live ? Math.max(0, d.came - (1 - u) * BACK * SR) : u * d.row.seconds * SR; d.on ? djSend({ k: "leap", d: d.n, at: p }) : djSend({ k: "seek", d: d.n, at: snapBeat(d, p) }); }; go(e); over.onpointermove = go; over.onpointerup = () => (over.onpointermove = null); };
    $(".dj-key", at).onclick = () => DO.fit(d, true); $(".dj-lead", at).onclick = () => DO.lead(d, true); $(".dj-time", at).onclick = () => { d.gone = !d.gone; }; const bpm = $(".dj-bpm", at); bpm.ondblclick = () => djSet(`${d.n}.tempo`, .5);
    bpm.onpointerdown = (e) => { bpm.setPointerCapture(e.pointerId); const y = e.clientY, v = djGet(`${d.n}.tempo`); bpm.onpointermove = (m) => djSet(`${d.n}.tempo`, v + (y - m.clientY) / 900); bpm.onpointerup = () => (bpm.onpointermove = null); };
    djTakes(at, d.n); const chips = $(".dj-chips", at); chips.addEventListener("wheel", (e) => { if (chips.scrollWidth > chips.clientWidth && !e.shiftKey) { e.preventDefault(); chips.scrollLeft += e.deltaY; } }, { passive: false });
  }
  const lanes = $("#dj-waves"); lanes.onwheel = (e) => { e.preventDefault(); DJ.zoom = djClamp(DJ.zoom * (e.deltaY < 0 ? 1.15 : .87), 28, 420); localStorage.djZoom = DJ.zoom; };
  lanes.onpointerdown = (e) => { const r = lanes.getBoundingClientRect(), d = DK[e.clientY - r.top < r.height / 2 ? 0 : 1]; if (!d.row) return; lanes.setPointerCapture(e.pointerId); let x = e.clientX; djSend({ k: "touch", d: d.n, on: true }); lanes[HAND] = (m) => { if (m.clientX === x) return; djSend({ k: "turn", d: d.n, by: (x - m.clientX) / DJ.zoom * SR * (d.speed || 1), t: m.timeStamp }); x = m.clientX; }; lanes.onpointerup = lanes.onpointercancel = () => { djSend({ k: "touch", d: d.n, on: false }); lanes[HAND] = lanes.onpointerup = null; }; };
  DJ.zoom = +localStorage.djZoom || DJ.zoom; DJ.look = localStorage.djLook || "list"; new ResizeObserver(() => { DV.w = 0; djFit(); djRowsNow(); }).observe(box); dpBuild(); djStarsReady(); djLookNow(); djHints(); $("#dj-lanes").append(lvButton("dj-chip"));
}
function djTakes(node, n) { node.addEventListener("dragover", (e) => { if ([...e.dataTransfer.types].includes("text/dj")) { e.preventDefault(); node.classList.add("take"); } }); node.addEventListener("dragleave", () => node.classList.remove("take")); node.addEventListener("drop", (e) => { node.classList.remove("take"); const id = e.dataTransfer.getData("text/dj"); if (id) { e.preventDefault(); e.stopPropagation(); djLoad(n, id); } }); }
function enterDj() {
  djBuild(); DJ.on = true; if (!DV.raf) DV.raf = requestAnimationFrame(djFrame); api("POST", "/dj/open", undefined, { quiet: true }).catch(quietly); djFetchCrate().then(() => { dpReady(); djCrate(); djMaking(); djInfo(0); djInfo(1); djComeBack(); }).catch(quietly); djMarks();
  if (DJ.ctx && DJ.ctx.state === "suspended") DJ.ctx.resume();
}
function leaveDj() { DJ.on = false; DO.shift(null, false); showPlay(); }
function djMarks() { djMark(0); djMark(1); djInfo(0); djInfo(1); const p = $("#dj-tape"); if (p) p.classList.toggle("on", !!DJ.tape); dpMarks(); }

// ── a deck's lines ───────────────────────────────────────────────────────
function djWait(n, on) { const e = $(`#dj-info${n}`); if (e) e.classList.toggle("wait", on); }
function djLanded(n) {
  djInfo(n); djPads(n); djMark(n); DK[n].over2 = null; const at = $(`#dj-info${n}`); spring($(".dj-name", at), [{ opacity: 0, transform: `translateX(${n ? 60 : -60}px) scale(.96)` }, { opacity: 1, transform: "none" }], { ms: 760 }); DK[n].burst = 1; DV.warp = 1;
}
function djMark(n) { const at = $(`#dj-info${n}`); if (!at) return; const d = DK[n]; at.classList.toggle("on", d.on); at.classList.toggle("lead", DJ.lead === n && !!d.row); dpMarks(); showPlay(); }
const chip = (text, on, fn, title, cls = "") => { const b = btn(text, "dj-chip " + cls + (on ? " on" : ""), () => { squash(b); fn(); }, title); return b; };
function djInfo(n) {
  const d = DK[n], at = $(`#dj-info${n}`); if (!at || !DJ.built) return; const r = d.row; $(".dj-name b", at).textContent = r ? r.title : "Drag a song here"; $(".dj-name div span", at).textContent = r ? [r.artist, r.genre && !/^\W*\d+\W*$/.test(r.genre) ? r.genre : ""].filter(Boolean).join("  ·  ") : DJ.rows.length ? "or pick one and press its number" : "The crate is empty: add some music first";
  const k = $(".dj-key", at), c = r && heardKey(d); k.textContent = c ? camText(c) : ""; k.style.setProperty("--k", c ? `hsl(${keyHue(c)} 90% 70%)` : "transparent"); const o = heardKey(DK[1 - n]); k.dataset.gap = c && o ? keyGap(c, o) : "";
  const has = r && Object.keys(r.parts || {}).length, chips = $(".dj-chips", at), L = d.loop && d.loop.on;
  const group = (...x) => { const g = el("span", "dj-group"); g.append(...x); return g; };
  at.classList.toggle("live", !!(r && r.live));
  chips.replaceChildren(
    r && r.live ? group(chip(d.near ? "Live now" : "Back to live", d.near, () => djSend({ k: "now", d: n }), "As it plays right now. Jump back, loop or scratch and it stays behind; this returns to now", "now"), chip("Take off", false, () => djLiveOff(n), "Ends the live sound on this deck")) : group(...STEMS.map(s => { const name = r && r.parts && r.parts[s] || STEM_NAME[s], b = chip(name, has && d.stems[s] !== false, () => DO.stem(d, s), has ? `${name}: click to mute, right-click for only that` : "Take the song apart, to mute or keep its voice, drums, bass and music", "stem" + (has ? "" : " no")); b.dataset.s = s; b.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); DO.onlyStem(d, s); }; return b; })),
    group(chip("−", false, () => DO.loopHalf(d, true), "Loop half as long"), chip(L ? `Loop ${djFrac(d.loop.beats || 4)}` : "Loop 4", L, () => (L ? djSend({ k: "loop", d: n, off: 1 }) : DO.beatLoop(d, 4)), "Loop the next four beats"), chip("+", false, () => DO.loopTwice(d, true), "Loop twice as long")),
    group(chip("◂", false, () => DO.fxPick(d, -1), "Another effect"), chip(`${FXS[d.fx]} ${djFrac(d.fxBeats)}`, d.fxOn, () => DO.fx(d, true), "The effect, in time. Scroll to change its beats"), chip("▸", false, () => DO.fxPick(d, 1), "Another effect")),
    group(chip("♭", false, () => DO.semis(d, -1), "A semitone down"), chip(d.semis ? `Key ${d.semis > 0 ? "+" : ""}${d.semis}` : "Key lock", d.lock, () => DO.lock(d, true), "Key lock: the tempo moves, the key stays"), chip("♯", false, () => DO.semis(d, 1), "A semitone up")),
    chip("Slip", d.slip, () => DO.slip(d, true), "Slip: scratch or loop, and it goes on where it would have been"));
  const fxb = chips.children[2]; fxb.onwheel = (e) => { e.preventDefault(); DO.fxBeats(d, e.deltaY < 0 ? 1 : -1); };
}
function djFit() { const box = $("#dj"); if (!box) return; const w = box.clientWidth, h = box.clientHeight; box.classList.toggle("tight", w < 1180 || h < 600); dpFit(); }

// ── frames ───────────────────────────────────────────────────────────────
function sizeOf(cv, most = 2) { const k = Math.min(most, devicePixelRatio || 1), w = Math.round(cv.clientWidth * k), h = Math.round(cv.clientHeight * k); if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } return [cv.clientWidth, cv.clientHeight, k]; }
/** Nothing plays and nobody touches anything: a third of the pictures will do, and the computer rests. */
function djCalm(ms) { return DJ.look !== "sky" && DV.warp < .01 && ms - DV.felt > 1500 && !DK.some(d => d.on || d.touch || d.burst > .01 || Math.abs(d.v) > .001 || Math.abs(d.est - d.pos) > 40); }
for (const k of ["pointermove", "pointerdown", "keydown", "wheel", "dragover"]) addEventListener(k, () => (DV.felt = performance.now()), { passive: true, capture: true });
function djFrame(ms) {
  if (!DJ.on) { DV.raf = 0; return; } DV.raf = requestAnimationFrame(djFrame); if (djCalm(ms) && ms - DV.t < 46) return; const dt = Math.min(.05, (ms - DV.t) / 1000 || .016); DV.t = ms; DV.fps += ((dt ? 1 / dt : 60) - DV.fps) * .05; djStep(ms, dt);
  djSky(ms, dt); djWaves(ms); djOver(0); djOver(1); djNumbers(ms); dpFrame(ms, dt); if (DJ.look === "sky") djStars(ms, dt); DV.warp *= Math.exp(-dt * 1.6);
}
/** Where both songs are now, and a mix that runs. For this tab and the decks in 3D. */
function djStep(ms, dt) {
  for (const d of DK) {
    if (!d.row) continue; const S = DJ.ctx ? DJ.ctx.sampleRate : SR, hand = d.touch || !d.on, want = d.pos + d.v * S * djClamp((ms - d.t) / 1000, 0, .05) - (hand ? 0 : d.v * S * Math.min(.12, (DJ.ctx && DJ.ctx.outputLatency) || 0));
    // under a hand it is where the hand is, at once. By itself it glides, and never shivers
    d.est += d.v * S * dt; const gap = want - d.est; d.est = Math.abs(gap) > SR * .12 ? want : d.est + gap * Math.min(1, dt * (hand ? 60 : 10));
    d.spin = d.est / djTurn() * Math.PI * 2; for (let k = 0; k < 4; k++) d.glow[k] += (d.peak[k] - d.glow[k]) * Math.min(1, dt * 18); d.burst *= Math.exp(-dt * 2.4);
    const p = partAt(d); if (p && p.i !== d.phrase) { if (d.phrase >= 0 && d.on) djTurned(d, p); d.phrase = p.i; }
  }
  djLock(dt); dmTick(dt, ms);
}
const LOCK = { beat: "#3f8cff", key: "#ff9a3d", both: "#5fe06a" };
/** Whether both songs hold together: their beats, and their keys. Each has a mark on the line in the middle. */
function djLock(dt) {
  const L = DJ.lock || (DJ.lock = { beat: false, key: false, b: 0, k: 0, one: 0 }), [a, b] = DK, both = hasBeat(a) && hasBeat(b) && a.beats && b.beats, go = (v, want, fast) => { const x = v + (want - v) * Math.min(1, dt * fast); return Math.abs(x - want) < .004 ? want : x; };
  const far = both ? Math.abs(((beatAt(a) % 1) - (beatAt(b) % 1) + 1.5) % 1 - .5) : 1, fold = both ? bpmNow(a) / bpmNow(b) : 0; L.beat = !!both && a.on && b.on && far < (L.beat ? .05 : .03) && Math.abs(fold / Math.pow(2, Math.round(Math.log2(fold))) - 1) < .0015; L.key = !!both && keyGap(heardKey(a), heardKey(b)) === 0;
  L.b = go(L.b, L.beat ? 1 : 0, 9); L.k = go(L.k, L.key ? 1 : 0, 9); L.one = go(L.one, L.beat && L.key ? 1 : 0, 7);
}
/** Blue: the beats hold. Orange: the keys belong together. Both: they slide into one green one. */
function djLockMark(g, x, y, size, tint) {
  const L = DJ.lock; if (!L || L.b + L.k < .01) return; const beat = DK[DJ.lead || 0].on ? Math.exp(-(((beatAt(DK[DJ.lead || 0]) % 1) + 1) % 1) * 5) : 0, was = g.globalAlpha;
  const gem = (dy, s, c, a) => { if (a < .01) return; g.globalAlpha = was * a; g.fillStyle = tint || "#0b0805"; g.shadowColor = tint ? "transparent" : c; g.shadowBlur = s * (1.2 + beat); const shape = (r) => { g.beginPath(); g.moveTo(x, y + dy - r); g.lineTo(x + r, y + dy); g.lineTo(x, y + dy + r); g.lineTo(x - r, y + dy); g.closePath(); g.fill(); }; if (!tint) shape(s * 1.5); g.shadowBlur = 0; g.fillStyle = tint || c; shape(s); };
  const off = size * 1.9 * (1 - L.one), s = size * (1 + beat * .12); gem(-off, s * L.b, LOCK.beat, L.b * (1 - L.one)); gem(off, s * L.k, LOCK.key, L.k * (1 - L.one)); gem(0, s * (.7 + .65 * L.one), LOCK.both, L.one); g.globalAlpha = was; g.shadowBlur = 0;
}
/** A new part of the song begins: its moon is full, and rings go out from it. */
function djTurned(d, p) { d.burst = 1; const at = dpMoonAt(d.n); if (at) DV.rings.push({ x: at.x, y: at.y, r: at.r, c: kindOf(p.p.kind)[1], t: performance.now(), big: p.p.kind === "drop" || p.p.kind === "chorus" }); if (p.p.kind === "drop") DV.warp = Math.max(DV.warp, .7); }
function djNumbers(ms) {
  if (ms - (DV.num || 0) < 90) return; DV.num = ms;
  for (const d of DK) {
    const at = $(`#dj-info${d.n}`), r = d.row, t = $(".dj-time", at), b = $(".dj-bpm u", at), s = $(".dj-bpm small", at); if (!r) { b.textContent = "--.-"; s.textContent = t.textContent = ""; continue; }
    b.textContent = hasBeat(d) ? bpmNow(d).toFixed(1) : "--.-"; const pc = ((d.speed || 1) - 1) * 100; s.textContent = d.tied ? (d.beatOn === false ? "BPM sync" : "beat sync") : r.live && !d.sure ? (r.live === "mic" ? "" : "finding it") : Math.abs(pc) < .005 ? "" : `${pc > 0 ? "+" : ""}${pc.toFixed(2)}%`; at.classList.toggle("locked", !!d.tied && d.locked && d.on);
    if (r.live) { t.textContent = lvText(d); t.classList.toggle("soon", d.on && d.near); const L = d.loop && d.loop.on ? djFrac(d.loop.beats || 4) : ""; if (d.loopSaid !== L) { d.loopSaid = L; djInfo(d.n); } continue; } const gone = d.est / SR, left = (r.seconds - gone) / (d.speed || 1); t.textContent = d.gone ? say2(gone) : "-" + say2(left); t.classList.toggle("soon", d.on && left < 30);
    const L = d.loop && d.loop.on ? djFrac(d.loop.beats || 4) : ""; if (d.loopSaid !== L) { d.loopSaid = L; djInfo(d.n); }
  }
}

// ── the two songs ────────────────────────────────────────────────────────
function djWaves(ms) {
  const cv = $("#dj-waves"), [w, h, k] = sizeOf(cv), g = cv.getContext("2d"); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h); const mid = Math.round(w * .42), half = h / 2;
  for (const d of DK) djLane(g, d, w, half, mid, ms);
  // where the beats of both meet: a line from one to the other, bright when they are one
  const [a, b] = DK, both = hasBeat(a) && hasBeat(b); if (both) { const close = Math.abs(((beatAt(a) % 1) - (beatAt(b) % 1) + 1.5) % 1 - .5), one = a.on && b.on && close < .03; g.fillStyle = one ? "#a6f04f" : "#857d70"; g.globalAlpha = one ? .8 : .35; g.fillRect(0, half - .5, w, 1); g.globalAlpha = 1; }
  const pulse = Math.max(...DK.map(d => (d.on ? Math.exp(-(beatAt(d) % 1) * 5) : 0))), grad = g.createLinearGradient(0, 0, 0, h); grad.addColorStop(0, "#fbf5ea00"); grad.addColorStop(.12, "#fbf5ea"); grad.addColorStop(.88, "#fbf5ea"); grad.addColorStop(1, "#fbf5ea00"); g.fillStyle = grad; g.fillRect(mid - 1, 0, 2, h);
  g.globalAlpha = .1 + pulse * .22; const glow = g.createLinearGradient(mid - 34, 0, mid + 34, 0); glow.addColorStop(0, "#fbf5ea00"); glow.addColorStop(.5, "#fbf5ea"); glow.addColorStop(1, "#fbf5ea00"); g.fillStyle = glow; g.fillRect(mid - 34, 0, 68, h); g.globalAlpha = 1; djLockMark(g, mid, half, 6);
}
const TILE = 512, TILES = 40;             // pixels wide, and how many a deck keeps
/** A piece of a song's wave, its three bands under each other. Drawn once, then only moved. */
function djTile(d, i, T, h, k) {
  const sig = `${d.id}|${DJ.zoom}|${h}|${k}`; if (!d.tiles || d.tileSig !== sig || d.tileOf !== d.wave) { d.tiles = new Map(); d.tileSig = sig; d.tileOf = d.wave; } let cv = d.tiles.get(i); const end = Math.min(waveLen(d), ((i + 1) * T + 2 / DJ.zoom) * 150), part = cv && d.row.live && cv.upTo < end - 1; if (cv && !part) { d.tiles.delete(i); d.tiles.set(i, cv); return cv; }
  if (part) { /* more of it came in: drawn anew */ } else if (d.tiles.size >= TILES) { const old = d.tiles.keys().next().value; cv = d.tiles.get(old); d.tiles.delete(old); } else cv = document.createElement("canvas"); cv.width = Math.ceil((TILE + 2) * k); cv.height = h * 3 * k; cv.upTo = end; d.tiles.set(i, cv);
  const g = cv.getContext("2d"), W = d.wave, N = waveLen(d), cols = d.n ? ["#1583b8", "#4fd8ff", "#eafcff"] : ["#d4541a", "#ffa04d", "#fff3df"], step = Math.max(1, 150 / DJ.zoom / 1.2), a = Math.floor(((i * T - 2 / DJ.zoom) * 150) / step) * step, b = ((i + 1) * T + 2 / DJ.zoom) * 150, half = h / 2 - 2; g.setTransform(k, 0, 0, k, k, 0);
  for (let q = 0; q < 3; q++) {
    const cy = h * q + h / 2, ys = []; g.beginPath(); for (let p = a; p <= b + step; p += step) { let v = 0; for (let j = Math.max(0, Math.floor(p)); j < p + step && j < N; j++) { const y = W[j * 3 + q]; if (y > v) v = y; } const x = (p / 150 - i * T) * DJ.zoom, y = p < 0 || p >= N ? 0 : Math.max(.6, v / 255 * half); ys.length ? g.lineTo(x, cy - y) : g.moveTo(x, cy - y); ys.push(x, y); }
    for (let p = ys.length - 2; p >= 0; p -= 2) g.lineTo(ys[p], cy + ys[p + 1]); g.closePath(); g.fillStyle = cols[q]; g.fill();
  }
  return cv;
}
function djLane(g, d, w, h, mid, ms) {
  const top = d.n ? h : 0, edge = 17, y0 = d.n ? h + 4 : edge + 3, tall = h - edge - 7, cy = y0 + tall / 2, c = DCOL[d.n]; if (!d.row) { g.fillStyle = "#857d70"; g.textAlign = "center"; g.font = "15px Bahnschrift, 'Segoe UI', sans-serif"; g.fillText(d.loading && $(`#dj-info${d.n}`).classList.contains("wait") ? "Loading" : `Deck ${d.n + 1}: drag a song here`, w / 2, top + h / 2 + 5); return; }
  const z = DJ.zoom / (d.speed || 1), pos = d.est / SR, at = (sec) => mid + (sec - pos) * z, from = pos - mid / z, to = pos + (w - mid) / z, W = d.wave, N = waveLen(d), level = djGet(`${d.n}.fader`) * (1 - .75 * djClamp((d.n ? 1 - djGet("x") : djGet("x")) * 2 - 1, 0, 1)), lit = d.on ? .55 + .45 * level : .62;
  // parts of the song: a coloured floor under the wave and a name where each one starts
  const ps = d.row.phrases || [], strip = d.n ? top + h - edge + 1 : top + 1, ph = edge - 3; const secOf = (bar) => posAt(d, d.row.down + bar * 4) / SR; g.textAlign = "left"; g.font = "600 11px Bahnschrift, 'Segoe UI', sans-serif";
  for (let i = 0; i < ps.length; i++) {
    const p = ps[i], s = secOf(p.bar), e = i + 1 < ps.length ? secOf(ps[i + 1].bar) : d.row.seconds; if (e < from || s > to) continue; const [name, col] = kindOf(p.kind), x1 = Math.max(-8, at(s)), x2 = Math.min(w + 8, at(e)), now = s <= pos && e > pos;
    g.globalAlpha = now ? .13 : .06; g.fillStyle = col; g.fillRect(x1, y0, x2 - x1, tall); g.globalAlpha = now ? 1 : .62; roundBar(g, x1 + 1, strip, Math.max(2, x2 - x1 - 2), ph, 7); g.fillStyle = "#0b0805"; g.globalAlpha = 1; const tx = Math.max(8, at(s) + 9), room = x2 - tx; if (room > 46) g.fillText(name, tx, strip + 11);
    if (room > 130 && now) { const left = Math.ceil((e - pos) / beatSecs(d) / (d.speed || 1)), nx = ps[i + 1]; const t = nx ? `${kindOf(nx.kind)[0]} in ${left} ${left === 1 ? "beat" : "beats"}` : `${left} beats left`; g.textAlign = "right"; g.fillText(t, Math.min(x2 - 9, w - 10), strip + 11); g.textAlign = "left"; }
    if (s > pos) { g.fillStyle = col; g.globalAlpha = .75; g.fillRect(Math.round(at(s)) - 1, y0, 2, tall); g.globalAlpha = 1; }
  }
  // the wave: low, middle and high laid over each other, put together from pieces drawn before
  const lo = djGet(`${d.n}.low`), md = djGet(`${d.n}.mid`), hi = djGet(`${d.n}.hi`), much = [Math.min(1, lo * 2), Math.min(1, md * 2), Math.min(1, hi * 2)], k = Math.min(2, devicePixelRatio || 1), T = TILE / DJ.zoom, box = Math.ceil(tall);
  for (let i = Math.max(0, Math.floor(from / T)); i * T < to && i * T * 150 < N; i++) {
    const x1 = Math.max(0, Math.round(at(i * T) * k)), x2 = Math.min(Math.round((d.row.live && d.near && d.on ? mid : w) * k), Math.round(at((i + 1) * T) * k)); if (x2 <= x1) continue; const pic = djTile(d, i, T, box, k), sx = (t) => ((t - i * T) * DJ.zoom + 1) * k, s1 = sx(from + x1 / k / z), s2 = sx(from + x2 / k / z);
    for (let q = 0; q < 3; q++) { const tallNow = box * (.35 + .65 * much[q]); g.globalAlpha = lit * [.95, .9, .95][q] * (.3 + .7 * much[q]); g.drawImage(pic, s1, q * box * k, s2 - s1, box * k, x1 / k, cy - tallNow / 2, (x2 - x1) / k, tallNow); }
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
  const d = DK[n], cv = $(`#dj-info${n} .dj-over`), [w, h, k] = sizeOf(cv), g = cv.getContext("2d"); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h); if (!d.row || w < 20) return; if (d.row.live) return lvOver(d, g, w, h, k);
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
const ROW = 56;                           // a song's height in the list: only the ones in sight are made
/** The list as it is now. Songs that change places slide there; the rest stays untouched. */
function djCrate() {
  DJ.ver++; djTabs(); djHints(); djArc(); const box = $("#dj-rows"); if (!box || DJ.look !== "list") return; const rows = djShown(); if (!rows.length) { box.replaceChildren(djEmpty()); DV.rows = null; return; }
  if (!DV.rows || !box.contains(DV.rows.list)) { const list = el("div", "dj-list"), ins = el("div", "dj-ins"); ins.hidden = true; list.append(ins); DV.rows = { list, ins, has: new Map(), head: el("div", "dj-heads") }; box.replaceChildren(DV.rows.head, list); box.onscroll = () => djRowsNow(); djCarry(list); }
  const L = djList(), heads = [DJ.list === HERE && DJ.sort !== "match" ? ["place", "Order"] : L && DJ.sort !== "match" ? ["order", "Order"] : ["match", "Mixes with"], ["title", "Song"], ["tempo", "BPM"], ["key", "Key"], ["energy", "Energy"]], sig = DJ.sort + !!L + (DJ.list === HERE); if (DV.rows.sig !== sig) {
    DV.rows.sig = sig; DV.rows.head.replaceChildren(...heads.map(([k, t]) => btn(t, DJ.sort === k ? "on" : "", () => { const own = DJ.list === HERE ? "place" : L ? "order" : ""; DJ.sort = own && k === DJ.sort && k === own ? "match" : own && k === "match" && DJ.sort === "match" ? own : k; DJ.chosen = -1; djCrate(); }, k === "match" ? "Best next songs first: key, tempo and energy against the one that plays" : k === "order" ? "The order you gave it. Drag songs up and down. Click: what mixes best first" : k === "place" ? "As they come on your playlist. Click: what mixes best first" : `Sort by ${t.toLowerCase()}`)));
  }
  DV.rows.list.style.height = rows.length * ROW + "px"; djRowsNow(true);
}
function djRowsNow(anew) {
  const V = DV.rows, box = $("#dj-rows"); if (!V || !box) return; const rows = djShown(), a = Math.max(0, Math.floor(box.scrollTop / ROW) - 4), b = Math.min(rows.length, Math.ceil((box.scrollTop + box.clientHeight) / ROW) + 4), keep = new Set(), first = !V.has.size, fresh = [];
  for (let i = a; i < b; i++) {
    const r = rows[i], sig = djRowSig(r, i); let e = V.has.get(r.id); keep.add(r.id); if (!e || (anew && e.sig !== sig)) { const n = djRow(r); n.sig = sig; n.was = r.state; if (e) { n.style.transform = e.style.transform; if (e.was === "waiting" && r.state === "ready") n.classList.add("heard"); e.replaceWith(n); n.offsetWidth; } else { if (anew && !first) n.classList.add("in"); fresh.push(n); } V.has.set(r.id, n); e = n; }
    if (e.at !== i) { e.at = i; e.style.transform = `translateY(${i * ROW}px)`; }
  }
  for (const [id, e] of V.has) if (!keep.has(id)) { e.remove(); V.has.delete(id); } V.list.append(...fresh); djMarkRow();
}
const djRowSig = (r, i) => [r.place, r.busy, r.title, r.artist, r.state, r.error, r.there, r.tempo, r.camelot, r.energy, r.kind, Object.keys(r.parts || {}).length, DK.findIndex(d => d.id === r.id), DJ.played.has(r.id), Math.round((DJ.fits.get(r.id) ?? -1) * 50), djSorted() ? i : ""].join("|");
function djRow(r) {
  const e = el("div", "dj-row"), m = DJ.fits.get(r.id) ?? null, on = DK.findIndex(d => d.id === r.id), clip = r.kind === "clip", ready = r.state === "ready", told = ready || r.state === "clip", id = r.id; e.dataset.id = id; e.draggable = r.state !== "error"; e.setAttribute("role", "option"); e.style.setProperty("--k", keyColor(r)); if (on >= 0) { e.classList.add("deck"); e.style.setProperty("--c", DCOL[on]); } if (DJ.played.has(id)) e.classList.add("played"); if (!ready && r.state !== "clip") e.classList.add(r.state);
  const fit = el("i", "dj-fit"); if (on >= 0) { fit.textContent = on + 1; } else if (djSorted()) { fit.classList.add("no"); fit.textContent = djList().tracks.indexOf(id) + 1; if (m !== null) fit.title = djWhy(r); } else if (clip && m === null) { fit.classList.add("lies"); fit.style.setProperty("--c", r.color || "#ffb347"); } else if (m !== null) { fit.style.setProperty("--m", m); fit.title = djWhy(r); } const t = el("div", "dj-song"); t.append(el("b", "", r.title), el("span", "", r.busy ? "Getting it ready" : r.state === "waiting" ? (clip ? "Getting it ready" : "Waiting to be heard") : r.state === "error" ? r.error : r.there === false ? "The file isn't where it was" : [r.artist, clip ? "" : say2(r.seconds)].filter(Boolean).join("  ·  ")));
  const strip = el("div", "dj-strip"); for (const p of (ready && r.phrases) || []) { const s = el("i"); s.style.flex = p.bars; s.style.background = kindOf(p.kind)[1]; s.style.opacity = .35 + .65 * p.full; strip.append(s); } t.append(strip);
  const bpm = el("span", "dj-n", told ? (Math.round(r.tempo * 10) / 10).toString() : ""), key = el("span", "dj-k", told ? r.camelot : ""), en = el("span", "dj-e"); if (ready) { en.title = `Energy ${r.energy} of 10`; for (let k = 0; k < 5; k++) { const b = el("i"); b.style.opacity = djClamp(r.energy / 2 - k, .12, 1); en.append(b); } } key.title = r.key || "";
  const put = el("span", "dj-put"); if (r.state !== "error") for (const n of [0, 1]) put.append(btn(String(n + 1), "", (x) => { x.stopPropagation(); djLoad(n, id); }, `Onto deck ${n + 1}`)); if (r.parts && Object.keys(r.parts).length) t.firstChild.append(el("em", "", "stems")); if (r.kind !== "file" && !clip) t.firstChild.append(el("em", "ours", r.kind === "dream" ? "dream" : "yours"));
  put.onpointerenter = () => djSoon(id); e.append(fit, t, bpm, key, en, put); const now = () => DJ.rows.find(x => x.id === id) || r;
  e.ondragstart = (x) => { if (!DJ.sel.has(id)) djPick(e.at); const ids = djPicked(); x.dataTransfer.setData("text/dj", id); x.dataTransfer.setData("text/djs", JSON.stringify(ids)); x.dataTransfer.effectAllowed = "copyMove"; if (ids.length > 1) { const g = el("div", "dj-ghost", djMany(ids.length)); document.body.append(g); x.dataTransfer.setDragImage(g, 18, 18); setTimeout(() => g.remove()); } for (const [k, n] of DV.rows.has) n.classList.toggle("drag", DJ.sel.has(k)); $("#dj").classList.add("carry"); djSoon(id); };
  e.ondragend = () => { for (const n of DV.rows ? DV.rows.has.values() : []) n.classList.remove("drag"); $("#dj").classList.remove("carry"); if (DV.rows) DV.rows.ins.hidden = true; };
  e.onclick = (x) => djPick(e.at, x); e.ondblclick = () => { const n = !DK[0].row || !DK[0].on && DK[1].on ? 0 : !DK[1].on ? 1 : -1; n < 0 ? toast("Both decks are playing") : djLoad(n, id); }; e.oncontextmenu = (x) => { x.preventDefault(); x.stopPropagation(); if (!DJ.sel.has(id)) djPick(e.at); djRowMenu(now(), x); }; return e;
}
/** Songs carried up and down a playlist: a line shows where they go. */
function djCarry(list) {
  const spot = (e) => djClamp(Math.round((e.clientY - list.getBoundingClientRect().top) / ROW), 0, djShown().length), ok = (e) => djSorted() && [...e.dataTransfer.types].includes("text/dj");
  list.ondragover = (e) => { if (!ok(e)) return; e.preventDefault(); const V = DV.rows, was = V.ins.hidden; V.ins.hidden = false; V.ins.style.transition = was ? "none" : ""; V.ins.style.transform = `translateY(${spot(e) * ROW - 1}px)`; const box = $("#dj-rows"), r = box.getBoundingClientRect(); if (e.clientY < r.top + 46) box.scrollTop -= 9; else if (e.clientY > r.bottom - 34) box.scrollTop += 9; };
  list.ondragleave = (e) => { if (!list.contains(e.relatedTarget)) DV.rows.ins.hidden = true; };
  list.ondrop = (e) => { if (!ok(e)) return; e.preventDefault(); e.stopPropagation(); DV.rows.ins.hidden = true; const ids = djCarried(e), rows = djShown(); let at = spot(e); while (at < rows.length && ids.includes(rows[at].id)) at++; const L = djList(), left = L.tracks.filter(x => !ids.includes(x)), k = at < rows.length ? left.indexOf(rows[at].id) : left.length; L.tracks = [...left.slice(0, k), ...ids, ...left.slice(k)]; djCrate(); djListTo(L.id, { tracks: L.tracks }).catch(() => djFetchCrate().then(djCrate)); };
}
const djMarkRow = (scroll) => {
  if (!DV.rows) return; for (const [id, e] of DV.rows.has) { const on = DJ.sel.has(id); e.classList.toggle("on", on); e.ariaSelected = on; } if (!scroll || DJ.chosen < 0) return;
  const box = $("#dj-rows"), top = DJ.chosen * ROW, h = box.clientHeight - 26; if (top < box.scrollTop) box.scrollTo({ top, behavior: "smooth" }); else if (top + ROW > box.scrollTop + h) box.scrollTo({ top: top + ROW - h, behavior: "smooth" });
};
function djWhy(r) { const d = DK[DJ.lead || 0].row ? DK[DJ.lead || 0] : DK.find(x => x.row); if (!d) return ""; const k = keyGap(heardKey(d), camOf(r)), t = tempoGap(bpmNow(d), r.tempo) * 100, e = (r.energy || 5) - (d.row.energy || 5); return [["The keys belong together", "The keys are close", "The key lifts it", "The keys rub: fit the key first"][k], t < .5 ? "same tempo" : `${t.toFixed(1)}% tempo change`, e > 1 ? "more energy" : e < -1 ? "calmer" : "the same energy"].join(", "); }
function djEmpty() { const e = el("div", "dj-empty"); if (DJ.list === HERE && !DJ.find) { e.append(el("b", "", "Nothing on your playlist yet"), el("span", "", "Record or write something there and it shows up here, ready for a deck.")); return e; } if (DJ.rows.length && (DJ.find || DJ.list)) { e.append(el("b", "", "Nothing by that name")); return e; } e.append(el("b", "", "Your crate is empty"), el("span", "", "Drop songs or a whole folder's worth here. FruityLang finds their beats, phrases, key and energy by itself.")); const a = el("div"); a.append(btn("Add music", "btn hot", () => $("#dj-files").click()), btn("Use the song I'm making", "btn", djThisSong)); e.append(a); return e; }
function djMaking() {
  const b = $("#dj-making"); if (!b) return; const left = DJ.rows.filter(r => r.state === "waiting" && r.kind !== "clip").length, H = DJ.hear; if (!left) DJ.hear = null; else if (!H) DJ.hear = { all: left, left, t: performance.now() }; else { if (left > H.left) H.all += left - H.left; H.left = left; }
  const hear = () => { const { all, t } = DJ.hear, done = all - left, secs = done > 1 ? (performance.now() - t) / 1000 / done * left : 0; return { text: `Listening: ${done} of ${djMany(all)}${secs > 3 ? `, ${secs > 90 ? `${Math.round(secs / 60)} minutes` : `${Math.round(secs / 5) * 5 || 5} seconds`} left` : ""}`, done: done / all, plain: true }; };
  const m = DJ.making && DJ.making.text ? DJ.making : DJ.splitting ? { text: DJ.splitting.phase === "model" ? "Getting the splitter" : `Taking ${((DJ.rows.find(r => r.id === DJ.splitting.id) || {}).title) || "the song"} apart`, done: DJ.splitting.done } : DJ.hear ? hear() : null; b.hidden = !m; if (!m) return;
  if (!b.firstChild) b.append(el("span"), el("i")); $("span", b).textContent = m.plain ? m.text : `${m.text}, ${Math.round((m.done || 0) * 100)}%`; $("i", b).style.transform = `scaleX(${m.done || 0})`;
}
/** How much music this is, and what else there is to do. */
function djHints() {
  const h = $("#dj-hint"); if (!h) return; const rows = djShown(), some = rows.filter(r => DJ.sel.has(r.id)), of = some.length > 1 ? some : rows, secs = of.reduce((t, r) => t + (r.seconds || 0), 0), long = secs >= 3600 ? `${Math.floor(secs / 3600)} h ${Math.round(secs % 3600 / 60)} min` : `${Math.round(secs / 60)} min`, text = !of.length ? "" : DJ.list === HERE ? `${of.length} ${of.length === 1 ? "clip" : "clips"} on your playlist` : `${djMany(of.length)}${some.length > 1 ? " picked" : ""}, ${long}`, any = DK.some(d => d.row), sig = text + any; if (h.sig === sig) return; h.sig = sig;
  h.replaceChildren(el("span", "", text), ...(any ? [btn("Dream up the next track", "text", (e) => djDreamMenu(e.currentTarget), "FruityLang writes a new song in a key and tempo that mix with this one")] : []));
}
function djAddMenu(at) { djMenu(at, [["Music files", () => $("#dj-files").click()], ["A folder on this PC", djFolder], ["The song I'm making in FruityLang", djThisSong], ["A song I saved", async () => { const rows = await api("GET", "/dj/songs"); rows.length ? djMenu(at, rows.slice(0, 14).map(r => [r.name, async () => { DJ.making = await api("POST", "/dj/song", { path: r.path }); djMaking(); }])) : toast("No songs saved yet"); }]]); }
function djDreamMenu(at) { djMenu(at, [["What fits best", () => djDream()], ["House", () => djDream("house")], ["Techno", () => djDream("techno")], ["Trance", () => djDream("trance")], ["Drum and bass", () => djDream("dnb")], ["Trap", () => djDream("trap")], ["UK garage", () => djDream("garage")], ["Afro house", () => djDream("afrohouse")], ["Disco", () => djDream("disco")], ["Lo-fi", () => djDream("lofi")]]); }
function djRowMenu(r, e) {
  const ids = djPicked(), many = ids.length > 1, L = djList(), rows = many ? [] : r.state !== "error" ? [["Onto deck 1", () => djLoad(0, r.id)], ["Onto deck 2", () => djLoad(1, r.id)]] : []; rows.push([many ? `Add the ${ids.length} songs to a playlist` : "Add to a playlist", () => djWhere(ids, e)]); if (L) rows.push([`Take out of ${L.name}`, () => djListTake(ids).catch(quietly)]);
  if (!many && r.state === "ready") rows.push(...(Object.keys(r.parts || {}).length ? [] : [["Take it apart: voice, drums, bass, music", () => djSplit(r.id)]]), ["Set its exact BPM, or slide the beats", () => djBeatPop(r, e), "act"], ["Beats run at half this tempo", () => djGrid(r, { tempo: r.tempo / 2 })], ["Beats run at twice this tempo", () => djGrid(r, { tempo: r.tempo * 2 })], ["The bar starts a beat later", () => djGrid(r, { down: (r.down + 1) % 4 })]);
  if (rows.length && (r.kind === "clip" || DJ.list === HERE)) return djMenu(e, rows.filter(x => !/^(Beats|The bar|Set its)/.test(x[0]))); djMenu(e, [...rows, ["Listen to it again", async () => { await api("POST", "/dj/again", { ids }); await djFetchCrate(); djCrate(); djMaking(); }, "act"], [many ? "Take them out of the crate" : "Take it out of the crate", () => djOut(ids), "act"]]);
}
async function djGrid(r, body) { const row = await api("PATCH", `/dj/track/${r.id}`, body); Object.assign(r, row); const d = DK.find(x => x.id === r.id); if (d) { d.row = { ...(await api("GET", `/dj/track/${r.id}`)) }; d.beats = gridOf2(d.row); d.over2 = null; djSend({ k: "beats", d: d.n, beats: Float64Array.from(d.beats) }); } djCrate(); toast("The beat grid moved"); }
/** A song's tempo typed in, and its beat grid slid until the clicks sit on the drums. */
function djBeatPop(r, e) {
  const box = e.getBoundingClientRect ? e.getBoundingClientRect() : { left: e.clientX, right: e.clientX, top: e.clientY, bottom: e.clientY, width: 0, height: 0 }, bp = el("input", "bp"), say = el("p"), deck = () => DK.find(d => d.id === r.id);
  bp.value = +(+r.tempo).toFixed(3); bp.inputMode = "decimal"; bp.ariaLabel = "Beats per minute"; const beat = () => 60 / r.tempo;
  const show = () => { if (document.activeElement !== bp) bp.value = +(+r.tempo).toFixed(3); say.textContent = `The first beat is ${((r.first || 0) * 1000).toFixed(0)} ms in.` + (deck() ? " Its deck shows the beats as they move." : " Put it on a deck to see the beats move."); };
  const put = async (body) => { try { await djGrid(r, body); } catch { return; } show(); };
  const type = () => { const v = parseFloat(bp.value.replace(",", ".")); if (!v || v < 40 || v > 260) { bp.value = +(+r.tempo).toFixed(3); return toast("A tempo is between 40 and 260 BPM"); } if (Math.abs(v - r.tempo) > .0005) put({ tempo: v }); };
  const slide = (ms) => { let first = (r.first || 0) + ms / 1000, down = r.down || 0; while (first < 0) { first += beat(); down = (down + 3) % 4; } while (first >= beat()) { first -= beat(); down = (down + 1) % 4; } put({ first, down }); };
  bp.onkeydown = (ev) => { ev.stopPropagation(); if (ev.key === "Enter") type(); if (ev.key === "Escape") closePop(); }; bp.onchange = type;
  const times = el("div", "key-acts"), move = el("div", "key-acts"), more = el("div", "key-acts"); for (const [t, f] of [["Half", .5], ["Double", 2]]) times.append(btn(t, "btn", () => { const v = r.tempo * f; if (v >= 40 && v <= 260) put({ tempo: v }); else toast("A tempo is between 40 and 260 BPM"); }));
  for (const [t, ms] of [["-10 ms", -10], ["-1", -1], ["+1", 1], ["+10 ms", 10]]) move.append(btn(t, "btn", () => slide(ms), ms < 0 ? "The beats a little earlier" : "The beats a little later")); more.append(btn("The bar starts a beat later", "btn", () => put({ down: (r.down + 1) % 4 })));
  if (deck()) more.append(btn("A beat is where the deck stands", "btn", () => { const d = deck(); if (!d) return; const at = d.est / SR, first = ((at % beat()) + beat()) % beat(); put({ first, down: ((Math.round((at - first) / beat()) % 4) + 4) % 4 }); }, "Stop the deck right on a bar's first drum, then press this"));
  if (r.first === undefined) api("GET", `/dj/track/${r.id}`, undefined, { quiet: true }).then(x => { r.first = x.first ?? (x.beats || [0])[0]; show(); }).catch(quietly);
  show(); openPop({ getBoundingClientRect: () => box }, [el("h3", "", r.title || "This song"), bp, times, el("p", "", "Slide the beats"), move, more, say], "dj-beat");
}
function djMenu(at, rows) {
  const old = $("#dj-menu"); if (old) old.remove(); const m = el("div"); m.id = "dj-menu"; for (const [t, fn, cls] of rows) m.append(btn(t, cls || "", () => { m.remove(); fn(); })); const r = at.getBoundingClientRect ? at.getBoundingClientRect() : { left: at.clientX, bottom: at.clientY, top: at.clientY }; document.body.append(m); m.style.left = Math.max(8, Math.min(innerWidth - m.offsetWidth - 10, r.left)) + "px"; m.style.top = (r.bottom + m.offsetHeight + 12 > innerHeight ? Math.max(8, r.top - m.offsetHeight - 6) : r.bottom + 6) + "px";
  spring(m, [{ opacity: 0, transform: "scale(.86) translateY(-8px)" }, { opacity: 1, transform: "none" }], { ms: 460 }); [...m.children].forEach((b, i) => spring(b, [{ opacity: 0, transform: "translateX(-10px)" }, { opacity: 1, transform: "none" }], { ms: 420, delay: 22 * i })); setTimeout(() => addEventListener("pointerdown", function gone(e) { if (!m.contains(e.target)) { m.remove(); } else return; removeEventListener("pointerdown", gone, true); }, true)); return m;
}
function djAsk(text, acts) { const a = $("#dj-ask"); a.hidden = false; a.replaceChildren(el("p", "", text), ...acts.map(([t, fn], i) => btn(t, "btn" + (i ? "" : " hot"), () => { a.hidden = true; fn(); }))); popIn(a); }

// ── the arc of the night ─────────────────────────────────────────────────
function djArc() {
  const cv = $("#dj-arc"); if (!cv) return; const [w, h, k] = sizeOf(cv), g = cv.getContext("2d"); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h); const pts = DJ.set.slice(-9).map(s => s.energy), next = djShown().find(r => djMatch(r) > .6); if (!pts.length) { g.fillStyle = "#857d70"; g.font = "11px Bahnschrift, 'Segoe UI', sans-serif"; g.textAlign = "center"; g.fillText("The arc of your set", w / 2, h / 2 + 4); return; }
  const all = next ? [...pts, next.energy || 5] : pts, X = (i) => 10 + i * (w - 20) / Math.max(1, all.length - 1), Y = (e) => h - 7 - (e - 1) / 9 * (h - 14); g.lineWidth = 2; g.lineCap = "round"; for (let i = 1; i < all.length; i++) { const last = i === all.length - 1 && next; g.setLineDash(last ? [2, 5] : []); const c = g.createLinearGradient(X(i - 1), 0, X(i), 0); c.addColorStop(0, `hsl(${40 - all[i - 1] * 4} 100% ${50 + all[i - 1] * 2}%)`); c.addColorStop(1, `hsl(${40 - all[i] * 4} 100% ${50 + all[i] * 2}%)`); g.strokeStyle = c; g.beginPath(); g.moveTo(X(i - 1), Y(all[i - 1])); const mx = (X(i - 1) + X(i)) / 2; g.bezierCurveTo(mx, Y(all[i - 1]), mx, Y(all[i]), X(i), Y(all[i])); g.stroke(); } g.setLineDash([]);
  all.forEach((e, i) => { const last = i === all.length - 1 && next; g.fillStyle = last ? "#857d70" : i === pts.length - 1 ? "#fbf5ea" : "#ff8a3d"; g.beginPath(); g.arc(X(i), Y(e), i === pts.length - 1 ? 4 : 2.6, 0, 7); g.fill(); });
}

// ── the crate as a sky ───────────────────────────────────────────────────
// Around: the key wheel, so neighbours mix. Out from the middle: the tempo. Bigger: more energy.
function djStarsReady() {
  const cv = $("#dj-stars"), pick = (e) => { const r = cv.getBoundingClientRect(), x = e.clientX - r.left, y = e.clientY - r.top; let best = null, b = 22; for (const s of DV.stars) { const d = Math.hypot(s.x - x, s.y - y) - s.r; if (d < b) { b = d; best = s; } } return best; };
  cv.onpointermove = (e) => { const s = pick(e); DV.over = s ? s.row.id : null; cv.style.cursor = s ? "pointer" : ""; }; cv.onpointerleave = () => (DV.over = null); cv.ondblclick = (e) => { const s = pick(e); if (s) { const n = !DK[0].row || !DK[0].on && DK[1].on ? 0 : !DK[1].on ? 1 : -1; n < 0 ? toast("Both decks are playing") : djLoad(n, s.row.id); } }; cv.onclick = (e) => { const s = pick(e); if (s) { DV.pick = s.row.id; djPick(djShown().findIndex(r => r.id === s.row.id)); } else DV.pick = null; }; cv.oncontextmenu = (e) => { const s = pick(e); if (s) { e.preventDefault(); e.stopPropagation(); djRowMenu(s.row, e); } };
}
const glowOf = new Map();
function djGlowOf(hue) { hue = Math.round(hue); let c = glowOf.get(hue); if (c) return c; c = document.createElement("canvas"); c.width = c.height = 96; const g = c.getContext("2d"), f = g.createRadialGradient(48, 48, 0, 48, 48, 48); f.addColorStop(0, `hsl(${hue} 95% 72%)`); f.addColorStop(1, `hsl(${hue} 95% 60% / 0)`); g.fillStyle = f; g.fillRect(0, 0, 96, 96); glowOf.set(hue, c); return c; }
function djStars(ms, dt) {
  const cv = $("#dj-stars"), [w, h, k] = sizeOf(cv), g = cv.getContext("2d"); g.setTransform(k, 0, 0, k, 0, 0); g.clearRect(0, 0, w, h); if (!w) return; const rows = djShown().filter(r => r.state === "ready"), cx = w / 2, cy = h / 2, rad = Math.min(w, h) / 2 - 24, t = rows.map(r => r.tempo), lo = Math.min(...t, 80), hi = Math.max(...t, 150), had = new Map(DV.stars.map(s => [s.row.id, s]));
  g.strokeStyle = "#fbf5ea"; g.lineWidth = 1; for (const q of [.35, .7, 1]) { g.globalAlpha = .06; g.beginPath(); g.arc(cx, cy, rad * q, 0, 7); g.stroke(); } g.font = "11px Bahnschrift, 'Segoe UI', sans-serif"; g.textAlign = "center"; for (let i = 0; i < 12; i++) { const a = i * Math.PI / 6 - Math.PI / 2; g.globalAlpha = .75; g.fillStyle = `hsl(${((i + 1) * 30 + 340) % 360} 85% 68%)`; g.fillText(i + 1, cx + Math.cos(a) * (rad + 13), cy + Math.sin(a) * (rad + 13) + 4); }
  const load = DK.map(d => rows.findIndex(r => r.id === d.id)), seen = new Map(); DV.stars = rows.map((r) => { const c = camOf(r) || { n: 12, a: true }; let q = `${c.n}${Math.round(r.tempo / 3)}`; const same = seen.get(q) || 0; seen.set(q, same + 1); const a = (c.n - 1) * Math.PI / 6 - Math.PI / 2 + (c.a ? -.09 : .09) + (same % 2 ? 1 : -1) * Math.ceil(same / 2) * .085, d = (.24 + .74 * (r.tempo - lo) / Math.max(1, hi - lo)) * rad, x = cx + Math.cos(a) * d, y = cy + Math.sin(a) * d, o = had.get(r.id) || { x: cx, y: cy, r: 0 }, m = DJ.fits.get(r.id) ?? null, size = 2.2 + (r.energy || 5) * .55; return { row: r, m, x: o.x + (x - o.x) * Math.min(1, dt * 5), y: o.y + (y - o.y) * Math.min(1, dt * 5), r: o.r + (size - o.r) * Math.min(1, dt * 7), c }; });
  const lead = DV.stars[load[DJ.lead || 0]]; if (lead) for (const s of DV.stars) if (s.m > .62 && s !== lead) { const p = (ms / 2600 + s.x * .01) % 1; g.globalAlpha = (s.m - .55) * .8; const c = g.createLinearGradient(lead.x, lead.y, s.x, s.y), hue = keyHue(s.c); c.addColorStop(0, `hsl(${keyHue(lead.c)} 90% 70%)`); c.addColorStop(1, `hsl(${hue} 90% 70%)`); g.strokeStyle = c; g.beginPath(); const mx = (lead.x + s.x) / 2 + (s.y - lead.y) * .12, my = (lead.y + s.y) / 2 - (s.x - lead.x) * .12; g.moveTo(lead.x, lead.y); g.quadraticCurveTo(mx, my, s.x, s.y); g.stroke(); const q = 1 - p, bx = q * q * lead.x + 2 * q * p * mx + p * p * s.x, by = q * q * lead.y + 2 * q * p * my + p * p * s.y; g.globalAlpha = 1; g.fillStyle = "#fff8ea"; g.beginPath(); g.arc(bx, by, 1.5, 0, 7); g.fill(); }
  for (const s of DV.stars) { const deck = load.indexOf(rows.indexOf(s.row)), shine = deck >= 0 ? 1 : s.m === null ? .55 : .16 + s.m * .84, hue = keyHue(s.c), beat = deck >= 0 && DK[deck].on ? Math.exp(-(beatAt(DK[deck]) % 1) * 4) : 0, big = s.r * (1 + beat * .5) * (DV.over === s.row.id ? 1.5 : 1), glow = big * 4; g.globalAlpha = shine * .75; g.drawImage(djGlowOf(hue), s.x - glow, s.y - glow, glow * 2, glow * 2); g.globalAlpha = .25 + shine * .75; g.fillStyle = "#fff8ea"; g.beginPath(); g.arc(s.x, s.y, big * .6, 0, 7); g.fill(); if (deck >= 0) { g.strokeStyle = DCOL[deck]; g.lineWidth = 2; g.beginPath(); g.arc(s.x, s.y, big + 5, 0, 7); g.stroke(); g.lineWidth = 1; } }
  g.globalAlpha = 1; const named = DV.stars.filter(s => s.row.id === DV.over || s.row.id === DV.pick || load.includes(rows.indexOf(s.row)) || DV.stars.length < 9); g.font = "12px Bahnschrift, 'Segoe UI', sans-serif"; const lines = []; for (const s of named.sort((a, b) => a.y - b.y)) { const text = s.row.title.slice(0, 34); let y = s.y + 4; const x0 = s.x > w * .62 ? s.x - g.measureText(text).width - 16 : s.x, x1 = x0 + g.measureText(text).width + 16; for (const l of lines) if (x0 < l.x1 && x1 > l.x0 && y < l.y + 14) y = l.y + 14; lines.push({ x0, x1, y }); g.textAlign = s.x > w * .62 ? "right" : "left"; const x = s.x + (s.x > w * .62 ? -s.r - 8 : s.r + 8); g.lineWidth = 3; g.strokeStyle = "#000"; g.strokeText(text, x, y); g.fillStyle = "#fbf5ea"; g.fillText(text, x, y); if (s.row.id === DV.over) { g.fillStyle = "#b0a899"; const more = `${Math.round(s.row.tempo)} BPM, ${s.row.camelot}, energy ${s.row.energy}`; g.strokeText(more, x, y + 15); g.fillText(more, x, y + 15); } }
  if (!rows.length) { g.fillStyle = "#857d70"; g.textAlign = "center"; g.fillText("Add music, and every song becomes a star", cx, cy); }
}
