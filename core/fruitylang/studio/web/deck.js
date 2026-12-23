// The rack along the bottom: the picked sound's instrument and its effects, left to right, the
// way the sound travels. Every device has its main knobs, folds to a spine, and opens its window.
"use strict";

const DECK = { on: localStorage.deck === "on", at: null, sig: "", fold: new Set(JSON.parse(localStorage.folded || "[]")), params: new Map(), devs: [], turn: 0, who: "" };
const DICON = {
  fold: '<svg viewBox="0 0 16 16"><path d="M4 3v10M12 5 9 8l3 3"/></svg>', plus: '<svg viewBox="0 0 16 16"><path d="M8 3v10M3 8h10"/></svg>',
};

/** What the rack shows: the sound the keys play, unless a mixer track was asked for. */
function deckNow() {
  if (DECK.at !== null) { const m = MX.find(x => x.index === DECK.at); if (m) return { insert: m.index, name: m.name, color: m.hex || (m.color ? cssColor(m.color) : "#ff8a3d"), ch: null }; if (MX.length) DECK.at = null; }
  const c = chan(); if (!c) return null; const ins = P.rack[c.index];
  return { insert: (ins && ins.insert) || c.mixer || 0, name: c.name, color: hexOf(c, null), ch: c };
}
function deckDevices(t) {
  const out = []; if (t.ch) { const a = about({ kind: "ch", index: t.ch.index }); if (a) out.push({ key: `ch:${t.ch.index}`, kind: "ch", index: t.ch.index, slot: -1, name: a.sample ? a.name : a.plugin || a.name, sample: a.sample, plugin: a.plugin || a.name, a, on: !t.ch.muted }); }
  if (!t.insert && t.ch) return out;  // straight to the master: its effects aren't this sound's
  const m = MX.find(x => x.index === t.insert), fx = (m && m.effects) || {};
  for (const k of Object.keys(fx).sort((a, b) => a - b)) if (fx[k]) { const [mix, on] = (m.mix || {})[k] || [1, true]; out.push({ key: `fx:${t.insert}:${k}`, kind: "fx", index: t.insert, slot: +k, name: String(fx[k]), plugin: String(fx[k]).split(":")[0], on, mix }); }
  return out;
}
function setDeck(on) {
  if (DECK.on === on) return; DECK.on = on; localStorage.deck = on ? "on" : "off"; document.body.classList.toggle("deck", on); $("#deck-btn").classList.toggle("on", on); DECK.sig = ""; DECK.who = "";
  if (on) { if (!MX.length) loadMixer(); renderDeck(); renderDocks(); } clearTimeout(DECK.t); DECK.t = setTimeout(() => { if (view !== "plugins") renderAll(); }, still.matches ? 0 : 420);
}
/** Show one mixer track's effects, or with null the sound the keys play. */
function deckTo(insert) { DECK.at = insert; if (!DECK.on) setDeck(true); else renderDeck(); }

function renderDeck() {
  if (!DECK.on || !P) return; const t = deckNow(), box = $("#deck-chain"), who = $("#deck-who");
  if (!t) { box.replaceChildren(el("p", "empty", "Pick a genre or add a sound, and it shows up here.")); who.textContent = ""; DECK.sig = ""; return; }
  const devs = deckDevices(t), id = (t.ch ? "c" + t.ch.index : "m" + t.insert), sig = JSON.stringify([id, t.name, t.color, t.insert, devs.map(d => [d.key, d.name, d.on, d.mix, d.a && [d.a.path, d.a.away]])]); if (sig === DECK.sig) return;
  if (DECK.who === id && $(".rot.held", box)) return;  // a knob is in someone's hand
  const same = DECK.who === id, had = new Set(DECK.devs.map(d => d.key + d.name)), keep = box.scrollLeft; DECK.sig = sig; DECK.who = id; DECK.devs = devs; $("#deck").style.setProperty("--c", t.color);
  who.replaceChildren(el("i"), el("b", "", t.name), el("small", "", t.insert ? `Mixer ${t.insert}` : "Master")); if (!same) spring(who, [{ transform: "translateX(-24px)", opacity: 0 }, { transform: "none", opacity: 1 }]);
  const parts = []; devs.forEach((d, i) => { if (i) parts.push(cable(t.insert)); parts.push((d.el = device(d, t))); });
  if (parts.length) parts.push(cable(t.insert)); parts.push(plusDevice(t)); box.replaceChildren(...parts); box.scrollLeft = same ? keep : 0;
  let n = 0; for (const x of parts) { const d = devs.find(v => v.el === x); if (same && (!d || had.has(d.key + d.name))) continue; spring(x, [{ transform: d ? "translateX(-70px) scale(.8, .94)" : "scaleX(0)", opacity: 0 }, { transform: "none", opacity: 1 }], { ms: 700, delay: 45 * n++ }); }
}
function cable(insert) { const w = el("i", "wire"); w.dataset.insert = insert; w.append(el("u"), el("u"), el("u")); return w; }
function plusDevice(t) {
  const b = btn("", "dev-add", async () => { const to = t.ch && !t.insert ? await ownInsert(t.ch) : t.insert; if (to !== null) pickEffect({ currentTarget: $(".dev-add") || b }, to); }, "Add an effect. Or drop one here"); b.innerHTML = DICON.plus; b.append(el("span", "", "Add effect")); return b;
}
/** A sound that goes straight to the master gets a mixer track of its own before its first effect. */
async function ownInsert(ch) {
  const used = new Set([0, ...P.rack.map(r => r.insert), ...CH.map(c => c.mixer), ...Object.entries(P.mixer || {}).filter(([, s]) => s.name).map(([k]) => +k)]); let n = 1; while (used.has(n)) n++; if (n > 126) { toast("Every mixer track is taken", true); return null; }
  if (P.rack.length) return (await mixEdit([{ do: "instrument", index: ch.index, insert: n }, { do: "strip", insert: n, name: ch.name }])) ? n : null;
  try { await api("PATCH", `/channels/${ch.index}`, { insert: n }); await loadChannels(); return n; } catch { return null; }
}

function device(d) {
  const box = el("section", `dev ${d.kind}` + (d.on ? "" : " off") + (DECK.fold.has(d.key) ? " folded" : "")), head = el("header"), body = el("div", "dev-body"); box.dataset.key = d.key; box.dataset.at = d.key;
  const power = btn("", "power", () => flip(d), d.kind === "fx" ? "Bypass it, or turn it back on" : "Mute it"); power.ariaLabel = `${d.name}: on or off`; power.ariaPressed = d.on; power.disabled = d.kind === "ch" && d.a.away && !APART;
  const open = () => (d.kind === "ch" ? openChannel(d.index) : openEffect(d.index, d.slot)), b = { kind: d.kind, index: d.index, insert: d.index, slot: d.slot };
  head.append(power, btn(d.name, "dev-name", open, "Open its window. Double-click the bar to fold it"));
  if (!d.sample) head.append(icon("prev", "Previous preset", () => stepPreset(d, b, -1)), icon("next", "Next preset", () => stepPreset(d, b, 1)));
  head.append(icon("up", "Open its window", open)); if (d.kind === "fx") head.append(icon("close", "Remove it", () => leave(box).then(() => mixEdit([{ do: "remove_effect", insert: d.index, slot: d.slot }]))));
  const fold = btn("", "ib fold", (e) => { e.stopPropagation(); foldDev(d, box); }, "Fold or unfold"); fold.innerHTML = DICON.fold; fold.ariaLabel = "Fold or unfold"; head.append(fold);
  head.ondblclick = (e) => { if (!e.target.closest("button")) foldDev(d, box); }; box.onclick = (e) => { if (box.classList.contains("folded") && !e.target.closest("button")) foldDev(d, box); };
  box.append(head, body);
  if (d.sample) clipBody(d, body); else {
    const pic = btn("", "dev-pic", open, "Open its window"), img = el("img"), knobs = el("div", "knobs"); img.alt = ""; pic.append(img); d.img = img; d.knobs = knobs; body.append(pic, knobs);
    allPlugins().then(x => x.list.find(p => p.name.toLowerCase() === d.plugin.toLowerCase()) || { name: d.plugin }).then(artURL).then(u => (img.src = u)).catch(quietly); fillKnobs(d);
  }
  return box;
}
const leave = (box) => (still.matches ? Promise.resolve() : box.animate([{ transform: "none", opacity: 1 }, { transform: "translateY(40px) scale(.7, .5)", opacity: 0 }], { duration: 240, easing: "cubic-bezier(.6, 0, .9, .5)", fill: "forwards" }).finished.catch(quietly));
function foldDev(d, box) {
  const from = box.offsetWidth, on = box.classList.toggle("folded"); on ? DECK.fold.add(d.key) : DECK.fold.delete(d.key); localStorage.folded = JSON.stringify([...DECK.fold].slice(-60)); const to = box.offsetWidth;
  if (!still.matches) box.animate([{ width: from + "px" }, { width: to + "px" }], { duration: 520, easing: SPRING });
}
function flip(d) {
  d.on = !d.on; d.el.classList.toggle("off", !d.on); spring(d.el, [{ filter: d.on ? "brightness(2.2)" : "brightness(.4)" }, { filter: "none" }], { ms: 500 });
  if (d.kind === "fx") mixEdit([{ do: "effect", insert: d.index, slot: d.slot, on: d.on }]); else api("PATCH", `/channels/${d.index}`, { mute: !d.on }).then(loadChannels).catch(quietly);
}
function stepPreset(d, b, by) { preset(b, by); spring(d.img, [{ transform: `translateX(${by * 46}px)`, opacity: 0 }, { transform: "none", opacity: 1 }]); setTimeout(() => fillKnobs(d, true), 450); }

// ── knobs ────────────────────────────────────────────────────────────────
/** A round knob: drag up or down, Shift for fine, double-click for where it was. */
function rotary(label, value, live, done, text, tell) {
  const k = el("div", "rot"), read = el("small"), first = value; let v = value, sent = 0; k.title = `${label}. Drag up or down, Shift for fine, double-click to put it back`;
  k.innerHTML = '<svg viewBox="0 0 44 44"><path class="rail" pathLength="100" d="M10.7 35.3a16 16 0 1 1 22.6 0"/><path class="arc" pathLength="100" d="M10.7 35.3a16 16 0 1 1 22.6 0"/><g><circle cx="22" cy="24" r="10.5"/><path d="M22 20v-5"/></g></svg>';
  k.append(read, el("span", "", label)); const show = (words) => { k.style.setProperty("--p", v); read.textContent = words || (tell ? tell(v) : Math.round(v * 100) + "%"); }; show(text);
  k.set = (x, words) => { if (!k.classList.contains("held")) { v = x; show(words); } }; k.ondblclick = () => { v = first; show(); done(v); };
  drag(k, (dy, s) => { v = Math.max(0, Math.min(1, s + dy / 130)); show(); const now = performance.now(); if (live && now - sent > 60) { sent = now; live(v); } }, () => v, () => done(+v.toFixed(4)));
  k.addEventListener("wheel", (e) => { e.preventDefault(); e.stopPropagation(); v = Math.max(0, Math.min(1, v + (e.deltaY < 0 ? .02 : -.02))); show(); clearTimeout(k.t); k.t = setTimeout(() => done(+v.toFixed(4)), 160); }, { passive: false }); return k;
}
async function readParams(d) { const r = await api("GET", hzHosts(d.key) ? `/hosted?at=${encodeURIComponent(d.key)}` : `/plugins/params?index=${d.index}&slot=${d.slot}`, undefined, { quiet: true }); DECK.params.set(d.key + d.name, r.params); return r.params; }
async function fillKnobs(d, again) {
  const key = d.key + d.name, mix = d.kind === "fx" ? [rotary("Mix", d.mix, null, (v) => mixEdit([{ do: "effect", insert: d.index, slot: d.slot, mix: v }]))] : [], room = 8 - mix.length, away = () => (APART ? "This one only has knobs in FL Studio" : PROJ.open ? "Its knobs are in its window" : "Open the song in FL to reach its knobs"); if (mix[0]) { mix[0].classList.add("mix"); mix[0].dataset.ml = `${d.key}:mix`; } const hosted = hzHosts(d.key);
  const put = (ps) => {
    if (d.rots && d.rots.length && d.rots.length === Math.min(room, ps.length)) return ps.slice(0, room).forEach((q, i) => d.rots[i].set(q.value, q.text));
    d.rots = ps.slice(0, room).map(q => { const id = String(hosted ? q.id : q.param), say_ = async (v, last) => { mlTouch(`knob:${d.key}:${id}`, v); if (!hosted) return hzSend(d.key, d.index, d.slot, q.param, v, last); mlSay({ do: "knob", at: d.key, id, v }); if (last) { const t = mlTarget(`knob:${d.key}:${id}`); if (t) edit(() => t.keep(+v.toFixed(5))); } }; const node = rotary(q.name.replace(/^.* - (?=\S)/, ""), q.value, (v) => say_(v).catch(quietly), (v) => say_(v, true).then(() => refreshDev(d)).catch(quietly), q.text, q.words && ((v) => hzWords(q.words, v))); node.dataset.id = id; return node; });
    d.knobs.replaceChildren(...mix, ...(d.rots.length ? d.rots : [el("p", "", away())]));
  };
  const own = lyDeck(d.kind === "ch" ? `ch:${d.index}` : `fx:${d.index}:${d.slot}`, room); if (own) { d.rots = null; d.knobs.replaceChildren(...mix, ...own); return; }
  if (!d.rots) { d.knobs.replaceChildren(...mix, el("p", "", "Reading its knobs")); if (DECK.params.has(key) && !again) put(DECK.params.get(key)); }
  try { put(await readParams(d)); } catch { if (!d.rots) put([]); }
}
async function refreshDev(d) { if (!d.rots || !d.rots.length || !d.knobs.isConnected) return; try { const ps = await readParams(d); d.rots.forEach((r, i) => ps[i] && r.set(ps[i].value, ps[i].text)); } catch { /* FL is away */ } }
// knobs FL moves by itself (automation, its own window) move here too, one device at a time
setInterval(() => { if (!DECK.on || document.hidden || !P) return; const some = DECK.devs.filter(d => d.rots && d.rots.length && !DECK.fold.has(d.key)); if (some.length) refreshDev(some[DECK.turn++ % some.length]); }, 900);

function clipBody(d, body) {
  const cv = el("canvas", "dev-wave"), knobs = el("div", "knobs short"), ins = P.rack[d.index], ch = CH.find(c => c.index === d.index), path = d.a.plays || d.a.path; cv.title = "Click to hear it"; cv.onclick = () => { audition(ch); spring(cv, [{ transform: "scaleY(1.3)" }, { transform: "none" }]); };
  readWave(path).then(w => { const paint_ = () => { const W = cv.clientWidth, H = cv.clientHeight; if (!W) return; const g = sizeCanvas(cv, W, H); g.fillStyle = d.a.color; for (let x = 0; x < W; x += 3) { const y = Math.max(2, Math.sqrt(w.out[Math.floor(x / W * w.out.length)] / w.top) * (H - 10)); g.beginPath(); g.roundRect(x, (H - y) / 2, 2, y, 1); g.fill(); } }; paint_(); new ResizeObserver(paint_).observe(cv); }).catch(quietly);
  const vol = ins ? ins.volume ?? .78 : ch.volume ?? .78; knobs.append(rotary("Volume", vol, null, (v) => { if (ins) edit(() => (P.rack[d.index].volume = v)); else api("PATCH", `/channels/${d.index}`, { volume: v }).catch(quietly); }));
  if (ins) knobs.append(btn(`Pitch ${ins.pitch > 0 ? "+" : ""}${ins.pitch || 0}`, "btn", (e) => openPitch(ch, e.currentTarget))); knobs.append(btn("Change", "btn", (e) => openSwap(ch, e.currentTarget))); body.append(cv, knobs);
}
function wireDeck() {
  document.body.classList.toggle("deck", DECK.on); $("#deck-btn").classList.toggle("on", DECK.on); $("#deck-btn").onclick = () => setDeck(!DECK.on); $("#deck-hide").onclick = () => setDeck(false); if (DECK.on) loadMixer();
  $("#deck-chain").addEventListener("wheel", (e) => { if (!e.deltaX && !e.ctrlKey && !e.defaultPrevented) { $("#deck-chain").scrollLeft += e.deltaY; e.preventDefault(); } }, { passive: false });
}
