// Drums, at the top of the Arrange page: ready patterns by genre. A click puts one on new tracks
// of the playlist, a track for every drum; the small button plays it here first.
"use strict";

const DR = { data: null, genre: localStorage.drumGenre || "", len: +(localStorage.drumLen || 0), own: localStorage.drumOwn === "1", on: null, card: null, busy: false, live: [], run: 0, asked: "", said: "" };

/** The patterns of the genre that was picked here, or else the song's. */
async function drumLoad(again) {
  const want = JSON.stringify([DR.genre || P.genre, DR.own && P.rack.map(r => [r.name, r.sound])]); if (!again && want === DR.asked) return drumPaintAll(); DR.asked = want;
  try { DR.data = await api("GET", `/studio/drums?genre=${encodeURIComponent(DR.genre || P.genre || "")}${DR.own ? "&sounds=song" : ""}`, undefined, { quiet: true }); } catch { DR.asked = ""; return; } drumHush(); drumDraw();
}
/** Where the next one goes: the bars that loop, or from the start arrow on. */
const drumSpot = () => (P.span && P.loop && !DR.len ? [P.span[0], P.span[1]] : [startBar, DR.len]);
function drumNote() {
  const p = $("#dr-note"); if (!p || !P) return; const looped_ = P.span && P.loop, [a, n] = drumSpot(), end = n ? a + n : Math.max(a + 1, P.clips.length ? songLen() : 0, P.clips.length && a < songLen() ? 0 : a + 8);
  const text = `Goes on new tracks, bars ${a + 1} to ${end}${looped_ && !DR.len ? ", the part that loops" : ". Move the orange arrow to start elsewhere"}`; if (text !== DR.said || !p.textContent) p.textContent = DR.said = text; $("#dr-end").textContent = looped_ ? "The loop" : "To the end";
}
function drumDraw() {
  const d = DR.data, fresh = !$("#drums").childElementCount; if (!d) return; const chips = el("div", "chips genres dr-genres"), list = el("div", "dr-list"), len = el("div", "seg"), own = el("div", "seg"), note = el("p", "dim"); note.id = "dr-note";
  for (const g of d.genres) chips.append(btn(g.name, g.id === d.genre ? "on" : "", () => { DR.genre = localStorage.drumGenre = g.id; drumLoad(true); }));
  chips.addEventListener("wheel", (e) => { if (e.deltaX) return; chips.scrollLeft += e.deltaY; e.preventDefault(); }, { passive: false });
  for (const [t, v] of [["4 bars", 4], ["8 bars", 8], ["To the end", 0]]) { const b = btn(t, v === DR.len ? "on" : "", () => { DR.len = localStorage.drumLen = v; $$("button", len).forEach(x => x.classList.toggle("on", x === b)); drumNote(); }); if (!v) b.id = "dr-end"; len.append(b); }
  for (const [t, v, tip] of [["Their own sounds", false, "Each pattern brings its genre's drums from FL"], ["This song's drums", true, "Played by the drums already in the channel rack. What's missing is added"]]) own.append(btn(t, v === DR.own ? "on" : "", () => { if (v === DR.own) return; DR.own = v; localStorage.drumOwn = v ? "1" : "0"; drumLoad(true); }, tip));
  list.append(...d.patterns.map(drumCard)); $("#drums").replaceChildren(head("Drums"), chips, list, len, own, note);
  const on = $(".on", chips); if (on) chips.scrollLeft = on.offsetLeft - chips.offsetLeft - (chips.clientWidth - on.offsetWidth) / 2; drumNote(); drumPaintAll(); if (!still.matches) $$(".dr", list).forEach((c, i) => popIn(c, (fresh ? 120 : 0) + i * 34));
}
function drumCard(p) {
  const c = el("div", "dr"), cv = el("canvas"), name = el("b", "", p.name), hear = btn("", "ib", (e) => { e.stopPropagation(); DR.on === p.id ? drumHush() : drumHear(p, c); }, "Hear it first"); hear.ariaLabel = `Hear ${p.name}`;
  hear.innerHTML = '<svg viewBox="0 0 12 12"><path class="i-play" d="M3.4 2v8l6-4z"/><path class="i-stop" d="M3 3h6v6H3z"/></svg>'; c.tabIndex = 0; c.setAttribute("role", "button"); c.title = `Click to add it on ${p.parts.length} new tracks: ${p.parts.map(x => x.name.toLowerCase()).join(", ")}`; c.pattern = p;
  c.append(cv, name, hear); c.onclick = () => drumAdd(p, c); c.onkeydown = (e) => { if (e.target === c && e.key === "Enter") c.click(); }; return c;
}
function drumPaintAll() { $$("#drums .dr").forEach(c => { if (c !== DR.card) drumPaint(c, -1); }); }
/** The hits of every drum in its own row. While it plays, the ones that sound light up. */
function drumPaint(c, at) {
  const cv = $("canvas", c), w = cv.clientWidth, h = cv.clientHeight, p = c.pattern; if (!w || !h) return; const g = sizeCanvas(cv, w, h), n = p.bars * STEPS, sw = w / n, rh = h / p.parts.length;
  g.fillStyle = "#ffffff12"; for (let s = 0; s < n; s += 4) g.fillRect(s * sw, 0, s % STEPS ? .5 : 1, h);
  p.parts.forEach((x, r) => { for (const [s, v] of x.hits) {
    const hot = at >= 0 ? Math.max(0, 1 - ((at - s + n) % n) / 2.4) : 0, bh = Math.max(2, Math.min(9, rh - 3)) * (.55 + .45 * v / 127) + hot * 3, bw = Math.max(1.4, (s % 1 || x.hits.some(o => o[0] > s && o[0] - s < .9) ? .4 : .82) * sw - .4);
    g.globalAlpha = Math.min(1, .3 + .7 * v / 118 + hot); g.fillStyle = hot > .55 ? "#fff" : x.color; g.beginPath(); g.roundRect(s * sw + .6, r * rh + (rh - bh) / 2, bw, bh, Math.min(1.6, bw / 2)); g.fill();
  } }); g.globalAlpha = 1;
  if (at >= 0) { g.fillStyle = "#fff"; g.globalAlpha = .55; g.fillRect(at * sw, 0, 1, h); g.globalAlpha = 1; }
}

// ── hearing one here ─────────────────────────────────────────────────────
function drumHush() { DR.run++; DR.live.forEach(s => { try { s.stop(); } catch { /* ended */ } }); DR.live = []; const c = DR.card; DR.on = DR.card = null; if (c) { c.classList.remove("on"); drumPaint(c, -1); } }
async function drumHear(p, c) {
  drumHush(); if (playing || TRY.playing) stop(); api("POST", "/transport/hush", {}, { quiet: true }).catch(quietly); const run = DR.run, A = ctx(); DR.on = p.id; DR.card = c; c.classList.add("on");
  const bufs_ = await Promise.all(p.parts.map(x => (x.sound ? loadBuf(x.sound) : null))); if (run !== DR.run) return; if (!bufs_.some(Boolean)) { drumHush(); return toast("FL's drum sounds aren't on this PC", true); }
  const step = 60 / (+$("#bpm").value || DR.data.tempo) / 4, n = p.bars * STEPS, t0 = A.currentTime + .06, all = p.parts.flatMap((x, i) => x.hits.map(([s, v]) => [s, v, i])).sort((a, b) => a[0] - b[0]); let k = 0;
  const more = () => { if (run !== DR.run) return; for (;;) { const [s, v, i] = all[k % all.length], at = t0 + (Math.floor(k / all.length) * n + s) * step; if (at > A.currentTime + .25) break; if (bufs_[i]) DR.live.push(sound(bufs_[i], Math.max(at, A.currentTime), { vel: v, gain: p.parts[i].volume, cut: p.parts[i].part === "open" ? "dr-open" : null })); k++; } DR.live = DR.live.slice(-60); setTimeout(more, 60); };
  const draw = () => { if (run !== DR.run) return; if (!c.isConnected || side !== "arrange") return drumHush(); const at = (A.currentTime - outLag() - t0) / step; drumPaint(c, at < 0 ? 0 : at % n); requestAnimationFrame(draw); }; more(); draw();
}

// ── into the song ────────────────────────────────────────────────────────
async function drumAdd(p, c) {
  if (DR.busy) return; if (RC.phase !== "idle" || LS.on || HUM.on) return toast("Finish the recording first"); DR.busy = true; drumHush(); c.classList.add("adding"); squash(c); const was = playing, at = bar, [start, n] = drumSpot(); let r;
  try { await save(); r = await api("POST", "/studio/drums", { id: p.id, start, bars: n, sounds: DR.own ? "song" : "kit" }); await pullSong(); } catch { return; /* shown */ } finally { DR.busy = false; c.classList.remove("adding"); }
  loadChannels(); if (!shows("playlist")) goView("playlist"); const first = $(`#lanes .clip[data-id="${r.clips[0]}"]`), last = $(`#lanes .clip[data-id="${r.clips[r.clips.length - 1]}"]`);
  for (const x of [last, first]) x?.closest(".lane").scrollIntoView({ block: "nearest", inline: "nearest" }); landClips(r.clips); if (was) { if (mode === "song") paused = { bar: at, frac: 0 }; play(); }
  const a = r.lanes[0] + 1, b = r.lanes[r.lanes.length - 1] + 1;
  say(`${r.name} is on ${a === b ? `track ${a}` : `tracks ${a} to ${b}`}, bars ${r.start + 1} to ${r.start + r.bars}.`, [...(was ? [] : [["Hear it", () => { dismiss(); paused = null; startBar = r.start; mode = "song"; renderNums(); play(); }]]), ["Undo", () => { dismiss(); timeTravel(undo, redo); }]]);
}
