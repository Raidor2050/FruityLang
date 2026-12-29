"use strict";
// What is in a clip, and what the mixer is doing (studio/reading.py, mixread.py): asked for on Create,
// from a clip's menu or in the Mixer. On Create it's an answer, anywhere else a card in the corner.
const RD = { wait: null, turn: 0 }, RD_SPOTS = ["Sub", "Bass", "Low mids", "Mids", "Upper mids", "Highs"];

/** Ask. `ask`: {plan, clip}; `small`: what was said; `card`: show it in the corner. */
async function rdAsk(ask, small = "", card = !CR.on, again = false) {
  const turn = again ? RD.turn : ++RD.turn; let r;
  const body = { ...ask, selected: P.clips.filter(c => isPicked(c.id)).map(c => c.id), pattern: PM.on ? "" : CR.pid || "", again };
  try { await save(); r = await api("POST", "/create/read", body, { quiet: true }); } catch (e) { RD.wait = null; if (turn !== RD.turn) return; return card ? toast(e.message, true) : crSay(e.message, small, [], true); }
  if (turn !== RD.turn) return;
  RD.wait = r.wait ? { ask, small, card } : null;
  return card ? rdCard(r, r.wait) : CR.on && rdTell(r, small);
}
/** The mixer has been heard through, or couldn't be. */
function rdJob(e) {
  const w = RD.wait; if (!w || e.phase === "working") return; RD.wait = null;
  if (e.phase === "error") return w.card ? rdClose() : crSay(e.text, w.small, [], true);
  return rdAsk(w.ask, w.small, w.card, true);
}
/** What a button of an answer does, and what it says afterwards. */
async function rdDo(d, card) {
  try {
    if (d.fit) { await save(); await api("POST", "/studio/fit", d.fit, { quiet: true }); await pullSong(d.fit.clips); }
    else if (d.fix) { await save(); const r = await api("POST", "/create/read", { fix: d.fix }, { quiet: true }); await pullSong(); loadMixer(); if (!card) return crSay(r.said, "", crBack(["Listen again", () => rdAsk({ plan: { about: "mix", ask: "" } }, "")])); toast(r.said); return rdClose(); }
    else if (card) { rdClose(); if (d.say === "mix it") return finishMix(); goView("create"); return crTyped(d.say); }
    else return crTyped(d.say);
  } catch (e) { return card ? toast(e.message, true) : crFail(e, ""); }
  if (card) { rdClose(); return toast(d.label); }
  return crSay(d.label, "", crBack());
}
const rdOff = (by) => (Math.abs(by) < 1.5 ? "in place" : `${by > 0 ? "+" : "−"}${Math.abs(by).toFixed(0)} dB`);
/** One line for each clip, fact or mixer track. */
function rdRows(r) {
  const box = el("div", "rd-rows" + (r.mix ? " rd-mix" : "")); box.setAttribute("role", "list");
  for (const row of r.rows || []) {
    const line = el("div", "rd-row"); line.setAttribute("role", "listitem"); line.append(el("b", "", row[0]));
    if (r.mix) {
      const bars = el("i", "rd-bars"), top = Math.max(...row[3], .001); bars.title = row[3].map((v, i) => `${RD_SPOTS[i]} ${Math.round(v * 100)}%`).join(", ");
      for (const v of row[3]) { const b = el("u"); b.style.setProperty("--v", (.08 + .92 * Math.sqrt(v / top)).toFixed(3)); bars.append(b); }
      const off = el("em", Math.abs(row[2]) >= 5 ? "far" : "", rdOff(row[2])); off.title = "Against where a sound like this usually sits"; line.append(bars, el("span", "", row[1]), off);
    } else line.append(el("span", "", row[1]));
    box.append(line);
  }
  return box;
}
function rdPoint(ids) {
  for (const id of ids || []) { const b = $(`#lanes [data-id="${CSS.escape(id)}"]`); if (b) { b.classList.remove("rd-lit"); void b.offsetWidth; b.classList.add("rd-lit"); setTimeout(() => b.classList.remove("rd-lit"), 2400); } }
}
/** On Create: the answer big, everything else under it. */
function rdTell(r, small) {
  const acts = r.do.map(d => [d.label, () => rdDo(d, false)]);
  crSay(r.big, r.small || small, r.wait ? [] : acts); const s = $("#cr-say"); if (!s) return; s.classList.add("kn", "rd"); s.classList.toggle("rd-wait", !!r.wait);
  const box = el("div", "kn-more"); if ((r.rows || []).length) box.append(rdRows(r)); for (const n of r.notes || []) box.append(el("p", "", n));
  if (box.childNodes.length) { $("b", s).after(box); if (!still.matches) spring(box, [{ opacity: 0, transform: "translateY(6px)" }, { opacity: 1, transform: "none" }], { ms: 480, delay: 70 }); }
  clearInterval(KN.hold); let left = 6 + (r.rows || []).length + 2 * (r.notes || []).length; KN.hold = setInterval(() => { if (!CR.on || left-- <= 0 || !s.classList.contains("kn")) return clearInterval(KN.hold); stWake(); }, 4000);
  rdPoint(r.clips);
}
// ── the card ─────────────────────────────────────────────────────────────
function rdClose() { const c = $("#rd-card"); if (!c) return; c.id = ""; if (still.matches) return c.remove(); c.animate([{ opacity: 1 }, { opacity: 0, transform: "translateY(10px)" }], { duration: 160, easing: "ease-in" }).onfinish = () => c.remove(); }
function rdCard(r, wait) {
  const old = $("#rd-card"), c = el("aside", ""); c.id = "rd-card"; c.setAttribute("aria-label", "What is in it"); c.classList.toggle("rd-wait", !!wait);
  const shut = btn("×", "rd-x", () => { RD.wait = null; RD.turn++; rdClose(); }); shut.setAttribute("aria-label", "Close");
  c.append(shut, el("h3", "", r.big), el("small", "", r.small || "")); if ((r.rows || []).length) c.append(rdRows(r)); for (const n of r.notes || []) c.append(el("p", "", n));
  if (r.do.length && !wait) { const acts = el("div", "rd-acts"); acts.append(...r.do.map(d => btn(d.label, "pill", () => rdDo(d, true)))); c.append(acts); }
  if (old) old.replaceWith(c); else document.body.append(c);
  if (!old && !still.matches) spring(c, [{ opacity: 0, transform: "translateY(16px) scale(.98)" }, { opacity: 1, transform: "none" }], { ms: 420 });
  rdPoint(r.clips);
}
addEventListener("keydown", (e) => { if (e.key === "Escape" && $("#rd-card")) { RD.wait = null; RD.turn++; rdClose(); } });
$("#mix-read").onclick = () => rdAsk({ plan: { about: "mix", ask: "" } }, "", true);
