// Where the playlist starts: the arrow on the ruler. Drag it, or anywhere on the bars; with Shift
// held a drag picks the bars that loop. Also the stop button, pause, and FL's metronome.
"use strict";

let METRO = false, paused = null;  // paused: { bar, frac } where the song was left
const rulerBar = (x, how = Math.floor) => Math.max(0, Math.min(511, how((x - $("#ruler").getBoundingClientRect().left) / barPx)));

/** The arrow, the line under it, and the small head that runs along while it plays. */
function placeCue() {
  const root = document.documentElement.style, at = playing ? bar + frac : paused ? paused.bar + paused.frac : 0, now = $("#now"); root.setProperty("--cue", startBar * barPx + "px");
  now.hidden = mode !== "song" || !(playing || paused); if (!now.hidden) now.style.left = at * barPx + "px"; $("#cue b").textContent = startBar + 1;
}
/** Start there. While the song plays it carries on from there at once. */
async function startAt(b) {
  const moved = b !== startBar || paused; startBar = b; paused = null; renderNums(); movePlayhead();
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
  const on = playing || TRY.playing || LS.on; if (on) stop(); else if (!paused) { startBar = P.span && P.loop && startBar !== P.span[0] ? P.span[0] : 0; $("#stage").scrollTo({ left: Math.max(0, startBar * barPx - 120), behavior: "smooth" }); }
  paused = null; squash($("#stop")); renderNums(); movePlayhead();
}
function showMetro(on) { if (on === undefined) return; METRO = !!on; const m = $("#metro"); m.classList.toggle("on", METRO); m.ariaPressed = METRO; m.title = METRO ? "Metronome is on (M)" : "Metronome (M)"; }
async function setMetro(on) { const was = METRO; showMetro(on); squash($("#metro")); try { await api("POST", "/transport/metronome", { on }); } catch { showMetro(was); } }
function wireCue() {
  $("#ruler").onpointerdown = (e) => { if (e.button) return; e.shiftKey || e.ctrlKey || e.metaKey ? dragLoop(e) : dragCue(e); };
  $("#stop").onclick = stopSong; $("#metro").onclick = () => setMetro(!METRO);
}
