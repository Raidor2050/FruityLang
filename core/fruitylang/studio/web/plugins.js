// Plugins and VSTs, adding channels, filling steps.
"use strict";

// ── one picker for "add a channel" and "change this sound" ───────────────
const AUDIO_KINDS = [["All", null], ["Kicks", /kick|\bbd\b/i], ["Snares", /snare|rim/i], ["Claps", /clap|snap/i], ["Hats", /hat|\bhh\b|\boh\b|\bch\b/i], ["808s", /808|sub/i], ["Percussion", /perc|shaker|conga|bongo|tom|cymbal|crash|ride/i],
  ["Loops", /loop|bpm/i], ["Vocals", /voc|voice|choir|chant|acapella/i], ["Effects", /\bfx\b|riser|sweep|impact|noise|down ?lifter|up ?lifter|transition/i]];
const SYNTH_KINDS = [["All", null], ["Plugins", (s) => !s.preset], ["Presets", (s) => !!s.preset]];
const ALL_PLUGINS = { list: null, unscanned: [] };

function chips(defs, at, pick) {
  const row = el("div", "chips"); defs.forEach(([label], i) => row.append(btn(label, i === at ? "on" : "", (e) => { [...row.children].forEach(x => x.classList.toggle("on", x === e.currentTarget)); pick(i); }))); return row;
}
async function allPlugins(again) {
  if (!ALL_PLUGINS.list || again) { const r = await api("GET", "/plugins/all" + (again === true ? "?refresh=true" : "")); ALL_PLUGINS.list = r.plugins; ALL_PLUGINS.unscanned = r.unscanned; }
  return ALL_PLUGINS;
}

/** Sounds, instruments and VSTs, with filters. `ch` = replace that channel, none = add one. */
function openPicker(from, ch) {
  const find = el("input", "find"), tabs = el("div", "seg"), bar = el("div"), list = el("div", "pick-list"), now = ch ? soundNow(ch) : "";
  find.placeholder = "Search"; find.spellcheck = false; find.ariaLabel = "Search sounds";
  const KINDS = [...(ch ? [["like", "Similar"]] : []), ["audio", "Audio clips"], ["instrument", "Instruments"], ["vst", "VSTs"]], at = { audio: 0, instrument: 0 };
  let kind = ch ? "like" : localStorage.addKind || "audio", t, n = 0, went = false; if (!KINDS.some(([k]) => k === kind)) kind = KINDS[0][0];
  const pick = (s) => { closePop(); const what = s.kind === "instrument" ? s.path || s.name : s.path; addSound(what, ch && ch.index); };
  const look = async () => {
    const me = ++n, q = find.value.trim().toLowerCase(), ws = q.split(/\s+/).filter(Boolean); let r;
    try {
      if (kind === "like") r = await likeThis(ch);
      else if (kind === "audio") { const re = AUDIO_KINDS[at.audio][1]; r = (await library()).filter(s => (s.kind === "sample" || s.kind === "free") && (!re || re.test(`${s.name} ${s.group}`))); }
      else if (kind === "vst") r = (await allPlugins()).list.filter(p => p.vst && p.kind === "instrument");
      else { const f = SYNTH_KINDS[at.instrument][1]; r = (await api("GET", `/plugins?kind=instrument&limit=1000&query=${encodeURIComponent(q)}`)).filter(s => !f || f(s)); }
    } catch { return; }
    if (me !== n) return; if (kind === "like" && !q && !r.length && !went) { went = true; [...tabs.children][2].click(); return; }  // nothing alike: straight to the instruments
    r = r.filter(s => ws.every(w => `${s.name} ${s.group}`.toLowerCase().includes(w))); const total = r.length; r = r.slice(0, 200);
    const wide = kind === "instrument" || kind === "vst"; $("#pop").classList.toggle("with-pics", wide); const all = wide || r.some(s => s.kind === "instrument") ? (await allPlugins().catch(() => ALL_PLUGINS)).list || [] : []; if (me !== n) return;
    if (wide) r = [...r.filter(isOurs), ...r.filter(s => !isOurs(s))];
    const art = (s) => all.find(x => x.kind === "instrument" && x.name === (s.plugin || s.name)) || { name: s.plugin || s.name }, fronts = wide ? r.filter(s => !s.preset) : [], rows = wide ? r.filter(s => s.preset) : r;
    const waiting = kind === "vst" ? ALL_PLUGINS.unscanned.filter(s => ws.every(w => s.name.toLowerCase().includes(w))) : [];
    const own = fronts.filter(isOurs), others = fronts.filter(s => !isOurs(s)), shelf = own.length && el("section", "ours-shelf small"); if (shelf) shelf.append(el("h4", "", "FruityLang"), fronted(own, art, (s) => pick(s), ch ? "Use" : "Add"));
    list.replaceChildren(...(shelf ? [shelf] : []), ...(shelf && others.length ? [el("h4", "", kind === "vst" ? "Other VSTs" : "FL Studio and other VSTs")] : []), ...(others.length ? [fronted(others, art, (s) => pick(s), ch ? "Use" : "Add")] : []), ...(fronts.length && rows.length ? [el("h4", "", "Presets")] : []), ...rows.map(s => {
      const synth = s.kind === "instrument", row = el("div", "swap-row" + (s.path === now ? " on" : "")), use = btn(ch ? "Use" : "Add", "use", () => pick(s));
      if (synth) { const th = el("img", "thumb"); th.alt = ""; th.plug = art(s); nearPic.observe(th); row.append(th); }
      const name = btn(s.name, "", () => (synth ? pick(s) : hear(s.path)), synth ? (ch ? "Use this" : "Add this") : "Click to hear, double-click to use"); if (!synth) name.ondblclick = () => pick(s);
      name.append(el("small", "", s.kind === "free" ? "Free" : s.group || "")); row.append(name, use); return row;
    }));
    if (waiting.length && APART) list.append(el("h4", "", "Installed on this PC"), fronted(waiting, (s) => s, (s, b) => (s.plays === "fl" ? toast(`${s.name} isn't a VST3, so only FL Studio can play it`, true) : (closePop(), hzUse(s, b))), "Add"));
    else if (waiting.length) { const scan = el("div", "scan"); scan.append(el("p", "", "Installed, but FL has to scan these first"), btn("Scan in FL", "btn", scanPlugins)); list.append(scan, fronted(waiting, (s) => s, scanPlugins, "Scan")); }
    if (total > r.length) list.append(el("p", "", `${total - r.length} more. Search to narrow it down`));
    if (!r.length && !waiting.length) list.append(...(kind === "vst" ? noVsts() : [el("p", "", kind === "like" && !q ? "Nothing similar found. Try the other tabs" : "Nothing matches")]));
  };
  const show = () => { bar.replaceChildren(...(kind === "audio" ? [chips(AUDIO_KINDS, at.audio, (i) => { at.audio = i; look(); })] : kind === "instrument" ? [chips(SYNTH_KINDS, at.instrument, (i) => { at.instrument = i; look(); })] : [])); list.replaceChildren(el("p", "", "Looking through your sounds")); look(); };
  for (const [k, label] of KINDS) { const b = btn(label, k === kind ? "on" : "", () => { kind = k; if (!ch) localStorage.addKind = k; [...tabs.children].forEach(x => x.classList.toggle("on", x === b)); show(); }); tabs.append(b); }
  find.oninput = () => { clearTimeout(t); t = setTimeout(look, 120); };
  find.onkeydown = (e) => { if (e.key === "Escape") closePop(); if (e.key === "Enter") $(".plug, .use", list)?.click(); };
  const mine = btn("Choose a file", "btn", () => { const f = el("input"); f.type = "file"; f.accept = "audio/*,.wav,.mp3,.ogg,.flac,.aif,.aiff"; f.onchange = () => { closePop(); if (f.files[0]) addFile(f.files[0], ch); }; f.click(); }, "A sound from this computer");
  const head = el("div", "upd-head"); head.append(el("h3", "", ch ? `Change ${ch.name}` : "Add a channel"), mine);
  openPop(from, [head, tabs, bar, find, list], "picker swap-pop"); show(); find.focus();
}
/** One of FruityLang's own, or a preset of one. */
const isOurs = (s) => LY.list.some(x => x.name === (s.plugin || s.name));
/** Plugins as their own front panels, to pick from. */
function fronted(some, art, pick, verb) {
  const g = el("div", "fronts"); for (const s of some) { const p = art(s), b = btn("", "plug", () => pick(s), `${verb} ${s.name}`), im = el("img"), say = el("span", "", s.name); im.alt = ""; b.plug = p; b.style.setProperty("--c", hue(s.name)); say.append(el("em", "", verb)); b.append(im, say); const own = p && LY.list.find(x => x.id === p.ours || x.name === s.name); if (own) b.append(lyBadge(own)); near.observe(b); g.append(b); }
  return g;
}
const nearPic = new IntersectionObserver((seen) => { for (const e of seen) if (e.isIntersecting) { nearPic.unobserve(e.target); artURL(e.target.plug).then(u => (e.target.src = u)).catch(quietly); } }, { rootMargin: "300px" });
async function addFile(file, ch) {
  await save(); LIB = null; const q = ch ? `&replace=${ch.index}` : "";
  try { await api("POST", `/library/import?name=${encodeURIComponent(file.name)}${q}`, file); } catch { return; }
  await pullSong(); await loadChannels(); const i = ch ? ch.index : CH.length - 1; arriveRow(i); toast(`${file.name.replace(/\.\w+$/, "")} is in`);
}
const arriveRow = (i) => { const r = $(`.row[data-ch="${i}"]`); r?.scrollIntoView({ block: "nearest", behavior: "smooth" }); spring(r, [{ transform: "translateX(-40px)", opacity: 0 }, { transform: "none", opacity: 1 }]); };
const openSwap = (ch, from) => openPicker(from, ch);

function noVsts() {
  if (APART) return [el("p", "", "No VST3 plugins on this PC yet. Install one, or drop its file here.")];
  const un = ALL_PLUGINS.unscanned, out = [el("p", "", un.length ? `${un.length} installed here, but FL hasn't scanned them: ${un.slice(0, 6).map(x => x.name).join(", ")}${un.length > 6 ? " and more" : ""}.` : "FL hasn't found any VSTs on this PC yet.")];
  out.push(btn("Scan in FL's Plugin Manager", "btn", scanPlugins)); return out;
}
async function scanPlugins() { try { await api("POST", "/system/scan_plugins"); } catch { return; } toast("Press \"Find installed plugins\" there, then come back and refresh"); }

// ── pictures ─────────────────────────────────────────────────────────────
const ART = new Map();  // name + version → a promise of an object URL
const hue = (s) => COLORS[[...s].reduce((a, c) => (a * 31 + c.charCodeAt(0)) >>> 0, 7) % COLORS.length];
function artURL(p) {
  const own = LY.list.find(x => x.id === p.ours || x.name === p.name); if (own && !p.mine) return lyCompiled(own).then(() => lyPic(own));
  if (!p.art) return Promise.resolve(faceplate(p.name));
  const key = `${p.name}|${p.art.join()}`;
  if (!ART.has(key)) ART.set(key, fetch(`/api/v1/plugins/art?name=${encodeURIComponent(p.name)}&path=${encodeURIComponent(p.path)}`, { headers: { "X-Fruity-Token": TOKEN } })
    .then(r => (r.ok ? r.blob() : Promise.reject(r))).then(b => URL.createObjectURL(b)).catch(() => { ART.delete(key); return faceplate(p.name); }));
  return ART.get(key);
}
/** No picture anywhere: a front panel drawn from the plugin's name, the same each time. */
const plates = new Map();
function faceplate(name) {
  if (plates.has(name)) return plates.get(name);
  const c = el("canvas"), g = c.getContext("2d"), col = hue(name); c.width = 640; c.height = 360;
  let n = [...name].reduce((a, ch) => (a * 33 + ch.charCodeAt(0)) >>> 0, 5); const rnd = () => ((n = (n * 1103515245 + 12345) >>> 0) / 2 ** 32);
  const bg = g.createLinearGradient(0, 0, 0, 360); bg.addColorStop(0, "#2a2723"); bg.addColorStop(1, "#15130f"); g.fillStyle = bg; g.fillRect(0, 0, 640, 360);
  g.fillStyle = "#0b0a08"; g.beginPath(); g.roundRect(28, 28, 584, 150, 12); g.fill(); g.strokeStyle = col; g.lineWidth = 3; g.shadowColor = col; g.shadowBlur = 14; g.beginPath();
  const a = 1 + rnd() * 4, b = 2 + rnd() * 7; for (let x = 0; x <= 560; x += 4) { const t = x / 560, y = 103 + Math.sin(t * Math.PI * 2 * a) * 34 * Math.sin(t * Math.PI) + Math.sin(t * Math.PI * 2 * b) * 18 * Math.sin(t * Math.PI); x ? g.lineTo(40 + x, y) : g.moveTo(40, y); } g.stroke(); g.shadowBlur = 0;
  const many = 5 + Math.floor(rnd() * 3);
  for (let k = 0; k < many; k++) {
    const x = 70 + k * (500 / (many - 1)), y = 246, v = rnd(); g.lineWidth = 5; g.strokeStyle = "#3b362e"; g.beginPath(); g.arc(x, y, 31, Math.PI * .75, Math.PI * 2.25); g.stroke();
    g.strokeStyle = col; g.beginPath(); g.arc(x, y, 31, Math.PI * .75, Math.PI * (.75 + 1.5 * v)); g.stroke(); g.fillStyle = "#0e0c0a"; g.beginPath(); g.arc(x, y, 22, 0, 7); g.fill();
    const t = Math.PI * (.75 + 1.5 * v); g.strokeStyle = "#f3ece0"; g.lineWidth = 3; g.beginPath(); g.moveTo(x + Math.cos(t) * 9, y + Math.sin(t) * 9); g.lineTo(x + Math.cos(t) * 19, y + Math.sin(t) * 19); g.stroke();
  }
  plates.set(name, c.toDataURL()); return plates.get(name);
}

// ── the Plugins view: every plugin as its own front panel, with one on the stage ──
let plugKind = "all", plugFrom = "all", plugGroup = "", plugFind = "", staged = null, wallW = 0;
const everyPlugin = () => [...ALL_PLUGINS.unscanned, ...(ALL_PLUGINS.list || [])];
const pid = (p) => p.kind + "|" + p.name;
async function loadPlugins(again) {
  if (!ALL_PLUGINS.list) $("#plug-list").replaceChildren(el("div", "empty", "Looking through your plugins"));
  try { await lyReady; await allPlugins(again); } catch { return; }
  const all = everyPlugin(), keep = localStorage.staged; staged = all.find(p => pid(p) === (staged ? pid(staged) : keep)) || all.find(p => p.name === "Harmor") || all.find(p => p.art) || all[0];
  renderPlugins(); if (staged) setStage(staged);
}
function inSong() {
  const out = [];
  (P.rack || []).forEach((ins, i) => { if (ins.sound && !isSample(ins.sound)) out.push([ins.name, "#a6f04f", () => { goView("rack"); arriveRow(i); }]); });
  for (const [i, s] of Object.entries(P.mixer || {})) for (const [k, fx] of Object.entries(s.effects || {})) if (fx) { const name = (fx.preset || "").split(/[\\/]/).pop().replace(/\.fst$/i, ""); if (name) out.push([`${name}, ${s.name || (i === "0" ? "Master" : "Insert " + i)}`, "#4fd8ff", async () => { goView("mixer"); await loadMixer(); openEffect(+i, k); }]); }
  return out;
}
function shown() {
  const ws = plugFind.toLowerCase().split(/\s+/).filter(Boolean);
  return everyPlugin().filter(p => (plugKind === "all" || p.kind === plugKind || !p.kind) && (plugFrom === "all" || p.vst === (plugFrom === "vst")) && ws.every(w => `${p.name} ${p.group}`.toLowerCase().includes(w)));
}
function renderPlugins() {
  if (view !== "plugins" || !ALL_PLUGINS.list) return;
  $$("#plug-kind button").forEach(b => b.classList.toggle("on", b.dataset.plug === plugKind)); $$("#plug-from button").forEach(b => b.classList.toggle("on", b.dataset.from === plugFrom));
  const found = shown(), groups = [...new Set(found.map(p => p.group).filter(Boolean))].sort(); if (plugGroup && !groups.includes(plugGroup)) plugGroup = "";
  const row = $("#plug-groups"); row.replaceChildren(...[["", "Everything"], ...groups.map(g => [g, g])].map(([g, t]) => btn(t, g === plugGroup ? "on" : "", () => { plugGroup = g; renderPlugins(); })));
  const used = inSong(), song = $("#plug-song"); song.replaceChildren(...used.slice(0, 14).map(([t, c, go]) => { const b = btn(t, "chip", go); b.style.setProperty("--c", c); return b; })); song.hidden = !used.length || !!plugFind; if (used.length) song.prepend(el("span", "", "In this song"));
  const box = $("#plug-list"), out = [], list = found.filter(p => !plugGroup || p.group === plugGroup); wallW = box.clientWidth - 40;
  const waiting = list.filter(p => !p.kind), ready = list.filter(p => p.kind && !p.ours), mine = list.filter(p => p.ours);
  if (mine.length) out.push(oursOn(mine));
  const maker = (name, some, about) => {  // one maker's shelf: instruments, then effects
    if (!some.length) return; const h = el("h3", "maker", name); h.append(el("small", "", about)); out.push(h);
    for (const kind of ["instrument", "effect"]) { const of = some.filter(p => p.kind === kind); if (of.length) { const s = el("h4", "", kind === "effect" ? "Effects" : "Instruments"); s.append(el("small", "", String(of.length))); out.push(s, wall(of)); } }
  };
  maker("FL Studio", ready.filter(p => !p.vst), "They open, turn and play here");
  if (waiting.length || (plugFrom === "vst" && !ready.length)) {
    const note = el("div", "scan"), say = el("p"); say.append(el("b", "", waiting.length ? (APART ? "Installed on this PC" : "Waiting for FL") : "No VSTs yet"), el("span", "", waiting.length ? (APART ? "Click one to play it here. FL Studio needs its own scan before an exported project can use it." : "Installed here. A VST3 plays in FruityLang already; FL loads them once it has scanned them.") : APART ? "Add one above. A VST3 plays right here." : "Add one above, or let FL look for them."));
    note.append(say, btn("Scan in FL", "btn", scanPlugins)); out.push(note); if (waiting.length) out.push(wall(waiting));
  }
  maker("Other VSTs", ready.filter(p => p.vst), "Installed on this PC. A VST3 plays right here, and goes along when you export to FL Studio");
  if (!list.length && plugFrom !== "vst") out.push(el("div", "empty", "Nothing matches"));
  box.replaceChildren(...out); markStaged();
}
/** FruityLang's own, on a lit shelf above everything else. */
function oursOn(mine) {
  const box = el("section", "ours-shelf"), head = el("header"), say = el("div"), kinds = [["instrument", "instrument"], ["effect", "effect"]].map(([k, t]) => { const n = mine.filter(p => p.kind === k).length; return n ? `${n} ${t}${n > 1 ? "s" : ""}` : ""; }).filter(Boolean).join(" and ");
  say.append(el("h3", "", "FruityLang"), el("p", "", `${kinds}. They open and play right here, and go along when you export to FL Studio.`)); head.append(say); box.append(head); wallW -= 44; box.append(wall(mine)); wallW += 44;
  box.onpointermove = (e) => { const r = box.getBoundingClientRect(); box.style.setProperty("--mx", e.clientX - r.left + "px"); box.style.setProperty("--my", e.clientY - r.top + "px"); }; return box;
}
/** Rows of true-shaped panels that fill the width exactly, like a wall of hardware. */
function wall(list) {
  const box = el("div", "wall"), gap = 12, H = wallW < 700 ? 118 : 150; let row = [], sum = 0;
  const shape = (p) => p.ours ? 1.6 : Math.max(.82, Math.min(3.4, p.art ? p.art[0] / p.art[1] : 16 / 9));
  const flush = (last) => {
    if (!row.length) return; const h = last ? Math.min(H, (wallW - gap * (row.length - 1)) / sum) : (wallW - gap * (row.length - 1)) / sum, line = el("div", "wall-row");
    for (const p of row) line.append(panel(p, Math.floor(shape(p) * h * 100) / 100, h)); box.append(line); row = []; sum = 0;
  };
  for (const p of list) { row.push(p); sum += shape(p); if (sum * H + gap * (row.length - 1) >= wallW) flush(); } flush(true); return box;
}
const near = new IntersectionObserver((seen) => { for (const e of seen) if (e.isIntersecting) { near.unobserve(e.target); hang(e.target); } }, { rootMargin: "300px" });
async function hang(b) { const url = await artURL(b.plug), i = $("img", b); i.onload = () => b.classList.add("hung"); i.src = url; }
function panel(p, w, h) {
  const b = btn("", "plug", () => setStage(p, b)); b.plug = p; b.style.cssText = `width:${w}px;height:${h}px`; b.style.setProperty("--c", hue(p.group || p.name)); b.draggable = !!p.kind; b.setAttribute("aria-label", p.name); b.dataset.pid = pid(p);
  const pic = el("img"), tag = el("span", "", p.name); pic.alt = ""; pic.draggable = false; b.append(pic, tag);
  if (p.plays && !p.ours) { const w = el("i", "hz-plays " + p.plays, p.plays === "here" ? "Plays here" : p.plays === "trying" ? "Trying it" : "Plays in FL"); b.title = p.plays === "here" ? `${p.name}: FruityLang plays it itself, and FL gets it with the song` : p.plays === "trying" ? `${p.name}: FruityLang is trying it` : `${p.name}: its sound is made in FL Studio`; b.append(w); }
  b.ondblclick = () => (p.kind ? usePlugin(p) : p.path && p.plays !== "fl" && hzUse(p, b));
  b.ondragstart = (e) => { e.dataTransfer.setData(p.kind === "effect" ? "text/fl-effect" : "text/fl-sound", p.kind === "effect" ? p.name : p.path); e.dataTransfer.effectAllowed = "copy"; };
  b.onpointermove = (e) => { if (still.matches) return; const r = b.getBoundingClientRect(), x = (e.clientX - r.left) / r.width, y = (e.clientY - r.top) / r.height; b.style.setProperty("--rx", (0.5 - y) * 9 + "deg"); b.style.setProperty("--ry", (x - 0.5) * 9 + "deg"); b.style.setProperty("--mx", x * 100 + "%"); b.style.setProperty("--my", y * 100 + "%"); };
  b.oncontextmenu = (e) => openMenu(e, [...(p.kind ? [[p.kind === "effect" ? "Add to the mixer" : "Add to the rack", () => usePlugin(p)]] : [...(p.path && p.plays !== "fl" ? [["Play it in FruityLang", () => hzUse(p, b)]] : []), ["Scan in FL", scanPlugins]]), ...pictureMenu(p)]);
  if (p.ours) { const own = LY.list.find(x => x.id === p.ours); b.style.setProperty("--c", "#" + own.look.split(" ")[0]); b.append(lyBadge(own)); lyWake(b, own); }
  near.observe(b); return b;
}
const pictureMenu = (p) => [["Choose a picture", () => pickPicture(p)], ...(p.mine ? [["Use the original picture", async () => { try { await api("DELETE", `/plugins/art?name=${encodeURIComponent(p.name)}`); } catch { return; } loadPlugins("art"); }]] : [])];
const markStaged = () => $$("#plug-list .plug").forEach(b => b.classList.toggle("on", !!staged && b.dataset.pid === pid(staged)));

let stageRun = 0;
/** Put one plugin on the stage. From the wall, its panel flies up. */
async function setStage(p, from) {
  const me = ++stageRun; staged = p; localStorage.staged = pid(p); markStaged(); $("#plugins").classList.add("has-stage");
  const url = await artURL(p); if (me !== stageRun) return; const pic = $("#stage-pic"), info = $("#stage-info"), start = from && from.getBoundingClientRect();
  $("#stage-glow").style.backgroundImage = `url("${url}")`; pic.style.setProperty("--w", p.art ? p.art[0] : 640); pic.style.setProperty("--h", p.art ? p.art[1] : 360); $("img", pic).src = url;
  lyLeave(); const own = LY.list.find(x => x.id === p.ours), mine = own && lyStage(own, pic); $("#plug-stage").classList.toggle("ours", !!own);
  const fx = p.kind === "effect", h = el("h2", "", p.name), about = [p.kind ? (fx ? "Effect" : "Instrument") : APART ? "VST3" : "Not scanned by FL yet", p.group, p.ours ? "Made for FruityLang" : p.vst ? "VST" : "Comes with FL Studio", p.ours || p.plays === "here" ? "Plays here in FruityLang" : p.plays === "trying" ? "FruityLang is trying it" : "Plays in FL Studio", p.presets ? `${p.presets} preset${p.presets > 1 ? "s" : ""}` : ""].filter(Boolean), acts = el("div", "stage-acts"), tryIt = !p.kind && p.path && p.plays !== "fl";
  acts.append(btn(p.kind ? (fx ? "Add to the mixer" : "Add to the rack") : tryIt ? "Play it here" : "Scan in FL", "btn hot", (e) => (mine ? usePlugin(p, all[mine.preset], e.currentTarget, { ...mine.knobs }) : p.kind ? usePlugin(p, undefined, e.currentTarget) : tryIt ? hzUse(p, e.currentTarget) : scanPlugins())), mine ? lyHear() : btn(p.art ? "Change picture" : "Add a picture", "btn", () => pickPicture(p), "Or drop a picture here"));
  if (p.mine) acts.append(btn("Use the original", "text", pictureMenu(p)[1][1]));
  let all = []; const sets = el("div", "stage-presets"); info.replaceChildren(h, el("p", "", about.join(" · ")), acts, kbStrip(p), sets); kbShow();
  if (from && start) {
    if ($("#plugins").scrollTop > 120) $("#plugins").scrollTo({ top: 0, behavior: "smooth" });
    const r = pic.getBoundingClientRect(), off = $("#plugins").scrollTop; spring(pic, [{ transform: `translate(${start.left - r.left}px, ${start.top - r.top - off}px) scale(${start.width / r.width}, ${start.height / r.height})`, transformOrigin: "0 0" }, { transform: "none", transformOrigin: "0 0" }], { ms: 620 });
    [...info.children].forEach((c, i) => spring(c, [{ opacity: 0, transform: "translateX(26px)" }, { opacity: 1, transform: "none" }], { ms: 480, delay: 60 + i * 45 }));
  }
  if (own) {
    const find = el("input", "find"), list = el("div", "preset-list"), top = p.path.slice(0, Math.max(p.path.lastIndexOf("/"), p.path.lastIndexOf("\\")) + 1); all = own.presets.map((s, n) => ({ preset: `${s.group}/${s.name}`, path: `${top}${lySafe(s.group)}\\${lySafe(s.name)}.fst`, n })); find.placeholder = `Search ${all.length} sounds`; find.spellcheck = false; find.ariaLabel = "Search presets";
    const look = () => { const q = find.value.trim().toLowerCase(), out = []; let group = ""; for (const s of all) { if (!s.preset.toLowerCase().includes(q)) continue; const [g, name] = s.preset.split("/"); if (g !== group) out.push(el("h5", "", (group = g))); const b = btn(name, "", () => { lyPick(mine, s.n); mine.heard(); }, "Click to pick it, arrow keys for the next. Double-click adds it to the song"); b.dataset.n = s.n; b.onkeydown = (e) => { const to = { ArrowDown: 1, ArrowUp: -1 }[e.key]; if (!to) return; e.preventDefault(); e.stopPropagation(); const row = $$("button", list), n = row[row.indexOf(b) + to]; if (n) { n.focus(); n.click(); } }; b.ondblclick = (e) => usePlugin(p, s, e.currentTarget, {}); out.push(b); } list.replaceChildren(...out); if (!out.length) list.append(el("span", "", "No preset by that name")); mine.told(); };
    mine.told = () => $$("button", list).forEach(b => b.classList.toggle("on", +b.dataset.n === mine.preset)); find.oninput = look; if (all.length > 8) sets.append(find); sets.append(list); look(); return;
  }
  if (!p.presets) return;
  try { all = (await api("GET", `/plugins?kind=${p.kind}&limit=1000&query=${encodeURIComponent(p.name)}`)).filter(s => s.plugin === p.name && s.preset); } catch { return; } if (me !== stageRun) return;
  const find = el("input", "find"), list = el("div", "preset-list"); find.placeholder = "Search presets"; find.spellcheck = false; find.ariaLabel = "Search presets";
  const look = () => { const q = find.value.trim().toLowerCase(); list.replaceChildren(...all.filter(s => s.preset.toLowerCase().includes(q)).slice(0, 150).map(s => btn(s.preset.split("/").pop(), "", (e) => usePlugin(p, s, e.currentTarget), s.preset))); if (!list.children.length) list.append(el("span", "", "No preset by that name")); };
  find.oninput = look; if (all.length > 8) sets.append(find); sets.append(list); look(); spring(sets, [{ opacity: 0 }, { opacity: 1 }], { ms: 300 });
}
/** Into the rack, or onto a mixer track you choose. */
async function usePlugin(p, preset, from, knobs) {
  const shot = $("#stage-pic"), src = staged && pid(staged) === pid(p) && shot.offsetWidth ? shot : $(`#plug-list .plug[data-pid="${CSS.escape(pid(p))}"]`) || from, fly = src && flyFrom(src, { img: await artURL(p).catch(() => ""), label: preset ? preset.preset.split("/").pop() : p.name, color: LY.list.some(x => x.id === p.ours) ? "#" + LY.list.find(x => x.id === p.ours).look.split(" ")[0] : hue(p.group || p.name) }), turned = knobs && Object.keys(knobs).length;
  lyRest();
  if (p.kind !== "effect") { const first = !P.rack.length && !CH.length, ch = await addSound(preset ? preset.path : p.path, undefined, fly || undefined); if (!ch) return; if (turned && P.rack[ch.index]) edit(() => (P.rack[ch.index].knobs = knobs)); if (first) firstPattern(ch); if (!fly) { goView("rack"); arriveRow(ch.index); } return; }
  if (!MX.length) try { MX = await api("GET", "/mixer", undefined, { quiet: true }); } catch { MX = []; }
  const put = (i) => { closePop(); goView("mixer"); loadMixer().then(() => addEffect(i, preset ? preset.path || preset.name : p.path || p.name, fly, turned ? knobs : null)); }; if (MX.length < 2) return put(MX[0]?.index ?? 0);
  const list = el("div", "pick-list"); list.append(...MX.map(m => btn(m.name, "", () => put(m.index)))); openPop(from || $("#stage-info .btn.hot"), [el("h3", "", "On which track?"), list], "picker track-pop");
}
const askFile = (accept, then) => { const f = el("input"); f.type = "file"; f.accept = accept; f.onchange = () => f.files[0] && then(f.files[0]); f.click(); };
const PICS = "image/png,image/jpeg,image/webp,image/gif";
const pickPicture = (p) => askFile(PICS, (f) => setPicture(p, f));
async function setPicture(p, file) { try { await api("POST", `/plugins/art?name=${encodeURIComponent(p.name)}`, file); } catch { return; } staged = p; await loadPlugins("art"); toast(`${p.name} has its new picture`); }

/** Add a plugin: its file and, if you like, a picture. */
function openAddPlugin(from, file) {
  let pic = null, kind = "instrument"; const drop = btn("", "drop-file", () => askFile(".vst3,.dll,.fst,.zip", take)), look = btn("", "drop-pic", () => askFile(PICS, show)), seg = el("div", "seg"), add = btn("Add it", "btn hot big", go), note = el("p", "", "");
  const take = (f) => { file = f; drop.replaceChildren(el("b", "", f.name), el("span", "", `${(f.size / 1e6).toFixed(1)} MB. Click to change`)); add.disabled = false; const preset = /\.fst$/i.test(f.name); seg.hidden = !preset; note.textContent = preset ? "It goes into FL's plugin database." : "It goes into your VST folder. Then FL scans it once."; };
  const show = (f) => { pic = f; const i = el("img"); i.alt = ""; i.src = URL.createObjectURL(f); look.replaceChildren(i); };
  drop.append(el("b", "", "Choose a plugin"), el("span", "", ".vst3, .dll, .fst, or a .zip. You can drop it here")); look.append(el("b", "", "Add a picture"), el("span", "", "Optional")); add.disabled = true; seg.hidden = true;
  for (const [k, t] of [["instrument", "Instrument"], ["effect", "Effect"]]) { const b = btn(t, k === kind ? "on" : "", () => { kind = k; [...seg.children].forEach(x => x.classList.toggle("on", x === b)); }); seg.append(b); }
  async function go() {
    add.disabled = true; add.textContent = "Adding"; let r; try { r = await api("POST", `/plugins/add?name=${encodeURIComponent(file.name)}&kind=${kind}`, file); if (pic) await api("POST", `/plugins/art?name=${encodeURIComponent(r.name)}`, pic); } catch { add.disabled = false; add.textContent = "Add it"; return; }
    closePop(); plugFind = $("#plug-find").value = ""; plugKind = plugFrom = "all"; plugGroup = ""; staged = { kind: r.scan ? "" : kind, name: r.name }; await loadPlugins(true); toast(r.scan ? `${r.name} is in your VST folder. Scan in FL to use it` : `${r.name} is in`);
  }
  openPop(from, [el("h3", "", "Add a plugin"), drop, seg, look, note, add], "picker add-pop"); $("#pop").taking = (f) => (/^image\//.test(f.type) ? show(f) : take(f)); if (file) take(file);
}
/** A file dropped on this page: a picture for the plugin under it, or a plugin. */
function dropOnPlugins(e, files) {
  const f = files[0], at = e.target.closest?.(".plug"), pop = $("#pop"); if (!f) return;
  if (!pop.hidden && pop.classList.contains("add-pop")) return pop.taking(f);
  if (/^image\//.test(f.type)) { const p = at ? at.plug : staged; if (p) setPicture(p, f); } else openAddPlugin($("#plug-add"), f);
}
function wirePlugins() {
  $$("#plug-kind button").forEach(b => (b.onclick = () => { plugKind = b.dataset.plug; renderPlugins(); })); $$("#plug-from button").forEach(b => (b.onclick = () => { plugFrom = b.dataset.from; renderPlugins(); }));
  let t, w; $("#plug-find").oninput = (e) => { clearTimeout(t); t = setTimeout(() => { plugFind = e.target.value.trim(); renderPlugins(); }, 100); };
  $("#plug-refresh").onclick = () => loadPlugins(true).then(() => toast("Plugins refreshed")); $("#plug-add").onclick = (e) => openAddPlugin(e.currentTarget);
  new ResizeObserver(() => { clearTimeout(w); w = setTimeout(() => { if (view === "plugins" && Math.abs($("#plug-list").clientWidth - 40 - wallW) > 4) renderPlugins(); }, 90); }).observe($("#plug-list"));
}
let artT; const onArt = () => { clearTimeout(artT); artT = setTimeout(() => { if (view === "plugins") loadPlugins("art"); else ALL_PLUGINS.list = null; }, 2500); };  // the makers' pictures arrive one by one

// ── filling steps ────────────────────────────────────────────────────────
const EVERY = [1, 2, 3, 4, 6, 8, 12, 16];
/** A hit on every `every`th step, from `from`. A melody keeps its lowest note as the pitch. */
function fillEvery(p, k, every, from = 0) {
  const roll = (p.roll || {})[k], note = roll && roll.length ? Math.min(...roll.map(x => x[2])) : undefined;
  const end = lnLen(p, k); edit(() => { if (roll) delete p.roll[k]; delete p.rows[k]; if (note === undefined) { /* steps keep no pitch of their own */ } else delete p.notes[k]; for (let i = from % every; i < end; i += every) setStep(p, k, i, 100, note); });
  landSteps(k); if (roll && roll.length) toast("Its notes became steps. Ctrl+Z brings them back");
}
function shiftSteps(p, k, by) {
  const n = lnLen(p, k), own = lnOf(p, k); if (own) { const { notes } = nbRead(p, k); return edit(() => lnPut(p, k, notes.filter(x => x[0] < own).map(x => [(x[0] + by + own) % own, x[1], x[2], x[3]]), own)); }
  const turn = (a) => { const f = [...a, ...Array(n).fill(0)].slice(0, n); return f.map((_, i) => f[(i - by + n) % n]); };
  edit(() => { if ((p.roll || {})[k]) p.roll[k] = p.roll[k].map(x => [(x[0] + by + n) % n, x[1], x[2], x[3]]); for (const m of [p.rows, p.notes || {}]) if (m[k]) m[k] = turn(m[k]); });
}
const landSteps = (k) => $$(`.row[data-ch="${k}"] .cell.on i`).forEach((c, i) => spring(c, [{ transform: "translateY(-14px) scale(.5)", opacity: 0 }, { transform: "none", opacity: 1 }], { ms: 460, delay: Math.min(380, i * 18) }));
/** The fill buttons at the top of a channel's right-click menu. */
function fillTools(p, k, from = 0) {
  const box = el("div", "fill"), row = el("div", "fill-row"), more = el("div", "fill-row"), close = (fn) => () => { fn(); };
  for (const n of EVERY) row.append(btn(String(n), "", () => { $("#menu").hidden = true; fillEvery(p, k, n, from); }, n === 1 ? "Fill every step" : `Fill every ${n} steps`));
  more.append(btn("Shift left", "", close(() => shiftSteps(p, k, -1))), btn("Shift right", "", close(() => shiftSteps(p, k, 1))));
  box.append(el("small", "", from ? `Fill every x steps, from step ${from + 1}` : "Fill every x steps"), row, more); return box;
}
