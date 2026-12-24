"use strict";
// The volume of everything, bottom left; swing for the beat; how loud the metronome is.

const turnOf = (v) => (v - .5) * 270 + "deg";
/** The master: the song's own, and on Mix/DJ the decks' own. */
const MA = { v: .8, held: false };
const masterNow = () => (djHere() ? djGet("master") : (P.mixer["0"] || {}).volume ?? .8);
function renderMaster() { if (MA.held || !P) return; MA.v = masterNow(); masterShow(); }
function masterShow() {
  const b = $("#master"), v = MA.v, dj = djHere(); $(".dial", b).style.setProperty("--a", turnOf(v)); $("small", b).textContent = dj ? Math.round(v * 100) + "%" : v < .005 ? "Silent" : `${dB(v)} dB`; b.style.setProperty("--v", v);
  $("span", b).textContent = dj ? "Decks" : "Master"; b.title = `${dj ? "How loud the decks are" : "How loud the whole song is"}. Drag up or down or scroll, Shift for fine, double-click for ${dj ? "where it was" : "0 dB"}`; $(".dial", b).ariaValueNow = Math.round(v * 100);
}
function masterTo(v, last) {
  MA.v = v = Math.max(0, Math.min(1, v)); masterShow(); if (djHere()) return djSet("master", v);
  const m = MX.find(x => x.index === 0), f = $('#strips .strip[data-insert="0"] .fader'); if (m) m.volume = v; if (f) f.set(v);
  if (last) edit(() => (strip("0").volume = +v.toFixed(4))); else { mlSay({ do: "level", to: "mix:0:volume", v }); mlTouch("mix:0:volume", v); }
}
function wireDials() {
  const b = $("#master"), d = $(".dial", b); b.dataset.ml = "mix:0:volume"; let t = 0; b.set = (v) => { if (!djHere()) { MA.v = v; masterShow(); } };
  drag(b, (dy, s) => { MA.held = true; masterTo(s + dy / 160); }, () => MA.v, () => { MA.held = false; masterTo(MA.v, true); });
  b.ondblclick = () => { MA.held = false; masterTo(.8, true); squash(d); };
  b.addEventListener("wheel", (e) => { e.preventDefault(); MA.held = true; masterTo(MA.v + (e.deltaY < 0 ? 1 : -1) * (e.shiftKey ? .005 : .02)); clearTimeout(t); t = setTimeout(() => { MA.held = false; masterTo(MA.v, true); }, 350); }, { passive: false });
  d.onkeydown = (e) => { const by = { ArrowUp: .02, ArrowRight: .02, ArrowDown: -.02, ArrowLeft: -.02 }[e.key]; if (!by) return; e.preventDefault(); e.stopPropagation(); masterTo(MA.v + by, true); };
  (DJ.watch.master ||= []).push(() => renderMaster()); renderMaster();

  const s = $("#swing"), k = $(".dial", s); let sw = 0, st = 0; const show = () => { k.style.setProperty("--a", turnOf(sw)); $("small", s).textContent = Math.round(sw * 100) + "%"; s.classList.toggle("on", sw > 0); }; s.set = (v) => { sw = v; show(); };
  const put = () => { const v = +sw.toFixed(2); if (v !== (P.swing || 0)) edit(() => (P.swing = v)); };
  drag(s, (dy, from) => { sw = Math.max(0, Math.min(1, from + dy / 140)); show(); }, () => sw, put); s.ondblclick = () => { sw = 0; show(); put(); squash(k); };
  s.addEventListener("wheel", (e) => { e.preventDefault(); sw = Math.max(0, Math.min(1, sw + (e.deltaY < 0 ? .05 : -.05))); show(); clearTimeout(st); st = setTimeout(put, 300); }, { passive: false });
  $("#metro").oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); metroPop(); }; $("#metro").title = "Metronome (M). Right-click for how loud";
}
function renderSwing() { const s = $("#swing"); if (s.set && !s.classList.contains("held")) s.set(P.swing || 0); }

const metroLoud = () => Math.max(0, Math.min(1, +(localStorage.metroLoud ?? .7)));
/** Next to the 0.7 it always was. */
const metroGain = () => (metroLoud() / .7) ** 2;
function metroPop() {
  const tell = () => api("POST", "/transport/metronome", { on: METRO, loud: metroLoud() }, { quiet: true }).catch(quietly), s = slider("How loud", metroLoud(), () => tell()), i = $("input", s); let t = 0, n = 0;
  i.addEventListener("input", () => { localStorage.metroLoud = i.value; clearTimeout(t); t = setTimeout(() => { tell(); if (!METRO || !playing) { ctx(); click(RC.ctx.currentTime + .01, n++ % 4 === 0); } }, 90); });
  openPop($("#metro"), [el("h3", "", "Metronome"), s, toggle("Click while it plays", METRO, (v) => setMetro(v))], "metro-pop");
}
