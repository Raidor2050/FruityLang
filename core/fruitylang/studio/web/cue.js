// Where the playlist starts: the arrow on the ruler. Drag it, or anywhere on the bars; with Shift
// held a drag picks the bars that loop. Also the stop button, pause, and FL's metronome.
"use strict";

/** Effects only FL can make, left out while the song plays here: said once for each. */
const LEFT_OUT = new Set();
function leftOut(names) {
  const some = (names || []).filter(n => !LEFT_OUT.has(n)); if (!some.length) return; some.forEach(n => LEFT_OUT.add(n));
  toast(APART ? `${some.join(", ")}: only FL Studio makes ${some.length > 1 ? "these" : "this"}, so the song plays without. An FL Studio export has ${some.length > 1 ? "them" : "it"}` : `${some.join(", ")}: only FL makes ${some.length > 1 ? "these" : "this"}, so you hear the song without. FL and exports have ${some.length > 1 ? "them" : "it"}`);
}
let STOPPING = null, BY = null, WHY = "";  // a stop on its way; who makes the sound, "here" or "fl"
const CUE = { told: undefined, t: 0 };  // where FL was told its playhead goes
let METRO = false, paused = null;  // paused: { bar, frac } where the song was left
const rulerBar = (x, how = Math.floor) => Math.max(0, Math.min(511, how((x - $("#ruler").getBoundingClientRect().left) / barPx)));

// PAT or SONG, like FL's own switch: play the picked pattern round and round, or the playlist.
let lent = false, heardPat = null, modeAt = 0;  // lent: "Play pattern" borrowed it, the playlist wants it back
function setMode(to) {
  if (to === mode || !P) return; if (to === "pattern" && !pat(sel)) return toast("Make a pattern first (N)");
  if (RC.phase !== "idle" || LS.on || HUM.on) return toast("Finish the recording first");
  mode = to; lent = false; modeAt = performance.now(); squash($("#patsong")); movePlayhead();
  if (playing) play(); else api("POST", "/transport/mode", { mode }, { quiet: true }).catch(quietly);
}
/** The mode something else started or chose: Claude, the command line, or the switch in FL itself. */
function hearMode(to, chosen) {
  if ((to !== "song" && to !== "pattern") || to === mode || performance.now() - modeAt < 1500 || (to === "pattern" && !pat(sel))) return;
  mode = to; lent = to === "pattern" && !chosen; heardPat = sel; movePlayhead();
}
function settleMode(now) { if (lent && view === "playlist" && (now || !playing)) { lent = false; mode = "song"; } }
function hearPattern() {
  const was = playing && mode === "pattern"; if (mode !== "pattern") { if (!pat(sel)) return toast("Make a pattern first (N)"); mode = "pattern"; lent = true; } modeAt = performance.now(); was ? stop() : play();
}
/** Another pattern was picked while one goes round: that one, then. */
function followPattern() { if (playing && mode === "pattern" && sel !== heardPat && pat(sel)) play(); }
function showMode() {
  const b = $("#patsong"), song = mode === "song", round = playing && !song; document.body.classList.toggle("patmode", !song);
  if (b.dataset.mode !== mode) { b.dataset.mode = mode; b.setAttribute("aria-checked", song); b.ariaLabel = song ? "Play the song" : "Play the pattern"; }
  const p = P && pat(sel); b.title = song ? "Playing the song, from the playlist. Click for the pattern (L)" : `Playing the pattern${p ? `, ${p.name}` : ""}. Click for the song (L)`;
  $$("#lanes .clip").forEach(c => c.classList.toggle("round", round && c.dataset.p === sel));
}

/** The arrow, the line under it, and the small head that runs along while it plays. */
function placeCue() {
  showMode(); tellCue(); const root = document.documentElement.style, at = playing ? bar + frac : paused ? paused.bar + paused.frac : 0, now = $("#now"); root.setProperty("--cue", startBar * barPx + "px");
  now.hidden = mode !== "song" || !(playing || paused); if (!now.hidden) now.style.left = at * barPx + "px"; $("#cue b").textContent = startBar + 1; if (side === "arrange" && !playing) drumNote();
}
/** FL's playhead stands here now (paused, stopped or moved in FL): the song goes on from there. At
 *  the very start it's as if stopped, and the start arrow counts. */
function restAt(at) {
  paused = at > .01 && Math.abs(at - startBar) > .01 ? { bar: Math.floor(at), frac: at % 1 } : null; CUE.told = cueAt(); renderNums();
}
const cueAt = () => (paused ? paused.bar + paused.frac : startBar);
/** And the other way: play in FL starts where it would start here. */
function tellCue() {
  if (playing) { CUE.told = null; return; } if (mode !== "song" || !P) return; const at = cueAt(); if (CUE.told === undefined) CUE.told = at; if (at === CUE.told) return;
  CUE.told = at; clearTimeout(CUE.t); CUE.t = setTimeout(async () => { await STOPPING; if (!playing && cueAt() === at) api("POST", "/transport/cue", { bar: at }, { quiet: true }).catch(quietly); }, 90);
}
/** Start there. While the song plays it carries on from there at once. */
async function startAt(b) {
  const moved = b !== startBar || paused; startBar = b; paused = RQ.song = null; renderNums(); movePlayhead();
  if (!playing || mode !== "song") return moved; const r = await api("POST", "/transport/seek", { bar: b }).catch(() => ({})); if (!r.moved) play(); return true;
}
/** Follow the pointer till it lets go; near the edge the playlist scrolls along. */
function trackMouse(e, move, end) {
  const stage = $("#stage"); let x = e.clientX, held = true; document.body.classList.add("cueing");
  const mv = (ev) => { x = ev.clientX; move(x); }, run = () => { if (!held) return; const r = stage.getBoundingClientRect(), by = x > r.right - 46 ? (x - r.right + 46) / 3 : x < r.left + HEAD + 14 && stage.scrollLeft ? (x - r.left - HEAD - 14) / 3 : 0; if (by) { stage.scrollLeft += Math.max(-22, Math.min(22, by)); move(x); } requestAnimationFrame(run); };
  const up = (ev) => { held = false; for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); removeEventListener("pointermove", mv); document.body.classList.remove("cueing"); end(ev); };
  addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up); run();
}
function dragCue(e) {
  e.preventDefault(); const cue = $("#cue"), own = e.target.closest("#cue"), off = own ? e.clientX - cue.getBoundingClientRect().left - cue.offsetWidth / 2 : 0; let b = own ? startBar : rulerBar(e.clientX);
  const show = () => { document.documentElement.style.setProperty("--cue", b * barPx + "px"); $("b", cue).textContent = b + 1; if (!playing) $("#pos").textContent = `${b + 1}.1`; };
  cue.classList.add("held"); show(); trackMouse(e, (x) => { const to = own ? rulerBar(x - off, Math.round) : rulerBar(x); if (to !== b) { b = to; show(); } }, () => { cue.classList.remove("held"); squash($("svg", cue)); startAt(b); });
}
/** Shift and drag: these bars loop. A Shift+click without dragging lets go of the loop. */
function dragLoop(e, still) {
  e.preventDefault(); e.stopPropagation(); const a = rulerBar(e.clientX), x0 = e.clientX; let b = a, moved = false; const box = el("div", "picking"), n = el("b"), shade = el("div", "picking-shade"); box.append(n);
  const put = () => { const s = Math.min(a, b), w = Math.abs(b - a) + 1; box.style.left = s * barPx + "px"; shade.style.left = HEAD + s * barPx + "px"; box.style.width = shade.style.width = w * barPx - 1 + "px"; n.textContent = w; };
  trackMouse(e, (x) => { if (!moved && Math.abs(x - x0) < 5) return; if (!moved) { moved = true; $("#ruler").append(box); $("#lanes").append(shade); $("#span")?.classList.add("off"); } b = rulerBar(x); put(); }, () => {
    box.remove(); shade.remove(); if (!moved) return still ? still() : P.span && setSpan(0, 0);
    const s = Math.min(a, b); startBar = s; paused = null; setSpan(s, Math.abs(b - a) + 1);
  });
}
function pause() { const at = { bar, frac }; stop(); if (mode === "song") paused = at; movePlayhead(); }
function stopSong() {
  if (DR.on) { squash($("#stop")); return drumHush(); } const on = playing || TRY.playing || LS.on; if (!on) RQ.step = 0; if (on) stop(); else if (!paused) { startBar = P.span && P.loop && startBar !== P.span[0] ? P.span[0] : 0; $("#stage").scrollTo({ left: Math.max(0, startBar * barPx - 120), behavior: "smooth" }); }
  paused = RQ.song = null; squash($("#stop")); renderNums(); movePlayhead();
}
function showMetro(on) { if (on === undefined) return; METRO = !!on; const m = $("#metro"); m.classList.toggle("on", METRO); m.ariaPressed = METRO; m.title = `${METRO ? "Metronome is on (M)" : "Metronome (M)"}. Right-click for how loud`; }
async function setMetro(on) { const was = METRO; showMetro(on); squash($("#metro")); try { await api("POST", "/transport/metronome", { on, loud: metroLoud() }); } catch { showMetro(was); } }
/** The top bar tightens a step at a time until everything on it fits, whatever the key or status says. */
function fitTop() {
  const t = $("#top"), last = $("#full"), say = $("#sys span"); for (let i = 0; i < 4; i++) { t.dataset.fit = i; if (last.getBoundingClientRect().right <= innerWidth - 6 && (i || say.scrollWidth <= say.clientWidth + 1)) break; }
  movePuck(); $("#views .on")?.scrollIntoView({ block: "nearest", inline: "nearest" });
}
function wireCue() {
  const ro = new ResizeObserver(() => fitTop()); ro.observe($("#top")); for (const e of $("#top").children) if (!e.matches("#views, .grow")) ro.observe(e);
  $("#ruler").onpointerdown = (e) => { if (e.button) return; e.shiftKey || e.ctrlKey || e.metaKey ? dragLoop(e) : dragCue(e); };
  wireRollCue(); $("#patsong").onclick = () => setMode(mode === "song" ? "pattern" : "song"); $("#stop").onclick = () => (djHere() ? djTopStop() : stopSong()); $("#metro").onclick = () => setMetro(!METRO);
}
