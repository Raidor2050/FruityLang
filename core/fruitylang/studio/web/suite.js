// FruityLang's own plugins, in their own windows: here, without FL Studio.
//
// The moving picture in each is the one its window in FL draws (plugins/src/scenes.txt), so both
// look the same. One hidden graphics canvas paints them all; every window only copies its frame.
// A knob is heard while it turns (over the live socket) and is saved with the song when let go.
"use strict";

const LY = { list: [], scenes: "", paths: new Map(), gl: null, cv: null, ways: new Map(), faces: new Set(), raf: 0, pics: new Map(), stage: null, levels: {} };
const lyReady = (async () => {
  try { const r = await api("GET", "/suite", undefined, { quiet: true }); LY.list = r.plugins; LY.scenes = r.scenes; } catch { return; }
  LY.list.forEach((p, i) => { p.i = i; p.at = new Map(p.params.map((k, n) => [k.id, n])); LY.paths.set(`${lySafe(p.name)}/${lySafe(p.name)}.fst`.toLowerCase(), [p, 0]); p.presets.forEach((s, n) => LY.paths.set(`${lySafe(p.name)}/${lySafe(s.group)}/${lySafe(s.name)}.fst`.toLowerCase(), [p, n])); });
})();
const lySafe = (s) => s.replace(/[<>:"/\\|?*\x00-\x1f]/g, "-").replace(/^[ .]+|[ .]+$/g, "");
/** [plugin, preset] of a sound that is one of ours, or null. */
function lyOf(sound) { const p = String(sound || "").toLowerCase().split(/[\\/]/); return LY.paths.get(p.slice(-3).join("/")) || LY.paths.get(p.slice(-2).join("/")) || null; }
/** The rack channel or mixer slot itself: where its sound and knobs are kept. */
function lyItem(at) { const [k, a, b] = at.split(":"); return k === "ch" ? P.rack[+a] : ((P.mixer || {})[a] || { effects: {} }).effects[b]; }
const lyBase = (p, n, id) => p.presets[n].v[id] ?? p.params[p.at.get(id)].def;

/** A knob's value in words, as the plugin itself says it. */
function lyText(k, n) {
  if (k.say) return k.say(n);  // a plugin of another maker says it in its own words
  const names = k.list ? k.list.split(",") : null; if (names) return names[Math.round(n * (names.length - 1))] || "";
  const v = k.kind === "exp" ? k.lo * (k.hi / k.lo) ** n : k.kind === "cube" ? k.lo + (k.hi - k.lo) * n ** 3 : k.kind === "int" ? Math.round(k.lo + (k.hi - k.lo) * n) : k.lo + (k.hi - k.lo) * n;
  if (k.unit === "%") return Math.round(v * 100) + "%"; if (k.unit === "Hz") return v >= 1000 ? (v / 1000).toFixed(2) + " kHz" : v >= 20 ? Math.round(v) + " Hz" : v.toFixed(2) + " Hz";
  if (k.unit === "s") return v < 1 ? Math.round(v * 1000) + " ms" : v.toFixed(2) + " s"; return (k.kind === "int" ? String(v) : v.toFixed(1)) + (k.unit ? " " + k.unit : "");
}

// ── the picture ──────────────────────────────────────────────────────────
const LY_HEAD = `
precision highp float; precision highp sampler2D;
uniform vec4 size, now; uniform vec3 tint[3]; uniform float knob[12], extra[8]; uniform sampler2D wave; out vec4 ink;
#define atan2(y, x) atan(y, x)
#define V3(x) vec3(x)
float T, L, B; vec3 C1, C2, C3;
float M(int i) { return knob[i]; }
float X(int i) { return extra[i]; }
float W(float x) { return texture(wave, vec2(clamp(x, 0.0, 1.0), 0.5)).r; }
float R(float x) { return W(1.0 - abs(2.0 * x - 1.0)); }
`, LY_FOOT = `
void main() {
  T = now.x; L = now.y; B = now.z; C1 = tint[0]; C2 = tint[1]; C3 = tint[2];
  float s = size.z; vec2 at = vec2(gl_FragCoord.x, size.y - gl_FragCoord.y), p = vec2(at.x - size.x * 0.5, 250.0 * s - at.y) / (215.0 * s);
  vec3 o = scene(p); o = 1.0 - exp(-o * 1.35); o *= mix(1.0, now.w, smoothstep(330.0 * s, 470.0 * s, at.y)); o *= smoothstep(-10.0 * s, 150.0 * s, at.y) * 0.5 + 0.5;
  ink = vec4(pow(clamp(o, 0.0, 1.0), vec3(1.05)), 1.0);
}`;
function lyGL() {
  if (LY.gl || LY.dead) return LY.gl; const cv = (LY.cv = el("canvas")), g = cv.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "high-performance" }); if (!g) { LY.dead = true; return null; }
  LY.gl = g; g.bindVertexArray(g.createVertexArray()); g.bindTexture(g.TEXTURE_2D, g.createTexture()); for (const [k, v] of [[g.TEXTURE_MIN_FILTER, g.LINEAR], [g.TEXTURE_MAG_FILTER, g.LINEAR], [g.TEXTURE_WRAP_S, g.CLAMP_TO_EDGE], [g.TEXTURE_WRAP_T, g.CLAMP_TO_EDGE]]) g.texParameteri(g.TEXTURE_2D, k, v);
  cv.addEventListener("webglcontextlost", (e) => { e.preventDefault(); LY.gl = null; LY.ways.clear(); }); return g;
}
/** The program for one plugin's picture, compiled the first time it is looked at. */
function lyWay(i) {
  const g = lyGL(); if (!g) return null; if (LY.ways.has(i)) return LY.ways.get(i);
  const make = (kind, text) => { const s = g.createShader(kind); g.shaderSource(s, text); g.compileShader(s); return s; }, p = g.createProgram();
  g.attachShader(p, make(g.VERTEX_SHADER, "#version 300 es\nvoid main() { gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0); }"));
  const f = make(g.FRAGMENT_SHADER, `#version 300 es\n#define SCENE ${i}\n${LY_HEAD}${LY.scenes}${LY_FOOT}`); g.attachShader(p, f); g.linkProgram(p);
  if (!g.getProgramParameter(p, g.LINK_STATUS)) { console.error("scene", i, g.getShaderInfoLog(f)); LY.ways.set(i, null); return null; }
  const u = {}; for (const n of ["size", "now", "tint", "knob", "extra"]) u[n] = g.getUniformLocation(p, n); LY.ways.set(i, { p, u }); return LY.ways.get(i);
}
const lyInk = (p) => p.look.split(" ").map(h => [0, 2, 4].map(n => parseInt(h.slice(n, n + 2), 16) / 255));
/** One frame of it into `cv`. `see` has knobs (12), extra (8), wave (512), level, beat, time, dim. */
function lyPaint(cv, p, see) {
  const way = lyWay(p.i), g = LY.gl; if (!way || !g) return false; const w = cv.width, h = cv.height; if (!w || !h) return false;
  if (LY.cv.width < w || LY.cv.height < h) { LY.cv.width = Math.max(w, LY.cv.width); LY.cv.height = Math.max(h, LY.cv.height); }
  g.viewport(0, 0, w, h); g.useProgram(way.p); g.texImage2D(g.TEXTURE_2D, 0, g.R16F, 512, 1, 0, g.RED, g.FLOAT, see.wave);
  g.uniform4f(way.u.size, w, h, w / 960, 0); g.uniform4f(way.u.now, see.time, see.level, see.beat, see.dim); g.uniform3fv(way.u.tint, lyInk(p).flat()); g.uniform1fv(way.u.knob, see.knobs); g.uniform1fv(way.u.extra, see.extra);
  g.drawArrays(g.TRIANGLES, 0, 3); cv.getContext("2d").drawImage(LY.cv, 0, LY.cv.height - h, w, h, 0, 0, w, h); return true;
}
/** What a picture sees when nothing plays: a calm wave, and the first preset's knobs. */
function lySee(p, n = 0) {
  const wave = new Float32Array(512), extra = new Float32Array(8), knobs = new Float32Array(12); for (let i = 0; i < 512; i++) { const x = i / 512; wave[i] = (Math.sin(x * 18.8) * .3 + Math.sin(x * 44) * .14 + Math.sin(x * 7) * .1) * Math.sin(x * Math.PI); }
  p.params.slice(0, 12).forEach((k, i) => (knobs[i] = i ? lyBase(p, n, k.id) : n / Math.max(1, p.presets.length - 1))); return { wave, extra, knobs, level: .22, beat: 1.3, time: 7 + p.i * 3.1, dim: .75 };
}
/** Its front panel for the wall of plugins: a still of the picture with its name. */
function lyPic(p) {
  if (LY.pics.has(p.id)) return LY.pics.get(p.id); const cv = el("canvas"); cv.width = 640; cv.height = 400; if (!lyPaint(cv, p, lySee(p))) return faceplate(p.name);
  const g = cv.getContext("2d"), s = g.createLinearGradient(0, 0, 0, 150); s.addColorStop(0, "#000b"); s.addColorStop(1, "#0000"); g.fillStyle = s; g.fillRect(0, 0, 640, 150);
  g.fillStyle = "#" + p.look.split(" ")[1]; g.font = "600 44px Bahnschrift, 'Segoe UI', sans-serif"; g.fillText(p.name, 30, 62); g.globalAlpha = .75; g.font = "400 19px Bahnschrift, 'Segoe UI', sans-serif"; g.fillText(p.genre || (p.kind === "effect" ? "Effect" : "Every genre"), 32, 92);
  const url = cv.toDataURL("image/jpeg", .86); LY.pics.set(p.id, url); return url;
}
/** The still comes alive while the pointer is on it. */
function lyWake(b, p) {
  b.addEventListener("pointerenter", () => { if (still.matches || b.lively) return; const cv = el("canvas", "ly-live"), see = lySee(p), t0 = performance.now(); cv.width = 480; cv.height = 300; b.lively = true; $("img", b).after(cv); const go = (t) => { if (!b.lively || !cv.isConnected) return cv.remove(); see.time = lySee(p).time + (t - t0) / 1000; see.level = .22 + .16 * Math.max(0, Math.sin((t - t0) / 240)); lyPaint(cv, p, see); requestAnimationFrame(go); }; go(t0); cv.animate([{ opacity: 0 }, { opacity: 1 }], 260); });
  b.addEventListener("pointerleave", () => { const cv = $(".ly-live", b); b.lively = false; if (cv) cv.animate([{ opacity: 1 }, { opacity: 0 }], 200).finished.then(() => cv.remove()).catch(quietly); });
}

// ── a knob ───────────────────────────────────────────────────────────────
function lyKnob(k, value, base, live, done) {
  const n = k.list ? k.list.split(",").length : k.kind === "int" ? k.hi - k.lo + 1 : 0, snap = (v) => (n > 1 ? Math.round(v * (n - 1)) / (n - 1) : v), node = el("div", "ly-knob"), read = el("b"); let v = value, sent = -1, due = 0;
  if (n === 2 && k.list) {
    const flip = btn("", "ly-flip", () => { v = v > .5 ? 0 : 1; show(); live(v); done(v); squash(flip); }), show = () => { flip.classList.toggle("on", v > .5); flip.ariaPressed = v > .5; }; flip.append(el("i")); node.classList.add("flat"); node.append(flip, el("span", "", k.name)); node.set = (x) => { v = x; show(); }; show(); return node;
  }
  node.tabIndex = 0; node.role = "slider"; node.ariaLabel = k.name; node.title = "Drag up or down, Shift for fine. Double-click puts it back";
  node.innerHTML = '<svg viewBox="0 0 60 60"><path class="rail" pathLength="100" d="M13.7 46.3a23 23 0 1 1 32.6 0"/><path class="arc" pathLength="100" d="M13.7 46.3a23 23 0 1 1 32.6 0"/><g><circle cx="30" cy="30" r="16"/><path d="M30 22v-6"/></g></svg>'; node.append(read, el("span", "", k.name));
  const show = () => { node.style.setProperty("--p", v); read.textContent = lyText(k, v); node.ariaValueText = read.textContent; }, turn = (x, end) => { x = snap(Math.max(0, Math.min(1, x))); if (x !== v) { v = x; show(); } if (v !== sent && !due) due = setTimeout(() => { due = 0; if (v !== sent) { sent = v; live(v); } }, 16); if (end) { sent = v; live(v); done(+v.toFixed(5)); } };
  node.set = (x) => { if (!node.classList.contains("held")) { v = x; show(); } }; node.ondblclick = () => { turn(base(), true); spring($("g", node), [{ scale: .8 }, { scale: 1 }]); };
  let raw = v; drag(node, (dy, s) => { raw = s + dy / 150; turn(raw); }, () => v, () => turn(raw, true)); let w; node.addEventListener("wheel", (e) => { e.preventDefault(); e.stopPropagation(); turn(v + (e.deltaY < 0 ? 1 : -1) * (n > 1 ? 1 / (n - 1) : e.shiftKey ? .005 : .03)); clearTimeout(w); w = setTimeout(() => turn(v, true), 180); }, { passive: false });
  node.onkeydown = (e) => { const by = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[e.key]; if (!by) return; e.preventDefault(); e.stopPropagation(); turn(v + by * (n > 1 ? 1 / (n - 1) : .02), true); }; show(); return node;
}

// ── the window ───────────────────────────────────────────────────────────
const LY_PARTS = [["Oscillator A", "a_wave", "a_wide"], ["Oscillator B", "b_wave", "fm"], ["Sub and noise", "sub", "noise_tone"], ["Body", "body", "body_decay"], ["Filter", "f_type", "f_vel"], ["Volume over time", "e_a", "e_r"], ["Filter over time", "g_a", "g_r"], ["Pitch and touch", "p_amt", "vel"], ["LFO", "l_rate", "l_fade"], ["Vibrato", "vib", "vib_rate"], ["Voices", "mode", "chord"], ["Arp and drums", "arp", "kit"], ["Dirt", "drive_type", "dust"], ["Tone", "low", "locut"], ["Chorus and echo", "chorus", "d_tone"], ["Reverb", "rev", "shimmer"], ["Output", "pump", "volume"]];
/** A plugin's window. `f`: {p, preset, knobs, at, key(note, vel), kept()} — kept() after a change that lasts. */
function lyFace(f) {
  const p = f.p, synth = p.kind === "instrument", ink = p.look.split(" "), top = el("header"), name = el("div", "ly-name"), pill = el("div", "ly-pill"), main = el("div", "ly-main"), here = btn("", "ly-now", () => lyBrowse(f), "Presets"); f.el = el("div", "ly"); f.cv = el("canvas", "ly-scene"); f.see = lySee(p, f.preset); f.see.time = performance.now() / 1000; f.see.level = 0; f.live = new Map(); f.octave = f.octave ?? (p.id === "beatmaker" ? -1 : 0);
  ["--c", "--c2", "--c3"].forEach((v, i) => f.el.style.setProperty(v, "#" + ink[i])); f.el.dataset.plugin = p.id; f.el.dataset.at = f.at; name.append(el("b", "", p.name), el("small", "", p.line)); top.append(name);
  const hub = p.id === "langlibrary", first = hub ? "home" : "play"; if (synth) { const seg = el("div", "ly-seg"); f.seg = seg; for (const [k, t] of [...(hub ? [["home", "Home"]] : []), ["play", "Play"], ["sound", "Sound"]]) seg.append(btn(t, k === first ? "on" : "", (e) => { if (f.page === k) return; f.page = k; [...seg.children].forEach(x => x.classList.toggle("on", x === e.currentTarget)); lyPage(f); })); top.append(seg); }
  pill.append(btn("‹", "", () => lyPick(f, f.preset - 1), "Previous preset"), here, btn("›", "", () => lyPick(f, f.preset + 1), "Next preset")); top.append(pill); f.now = here; f.main = main; f.page = first; f.el.append(f.cv, top, main); if (synth) f.el.append(lyKeys(f)); lyPage(f, true); lyName(f);
  LY.faces.add(f); if (!LY.raf) LY.raf = requestAnimationFrame(lyFrame); return f;
}
const lyName = (f) => { const s = f.p.presets[f.preset]; f.now.replaceChildren(el("b", "", s.name), el("small", "", s.group + (Object.keys(f.knobs).length ? ", changed" : ""))); };
const lyNow = (f, id) => f.knobs[id] ?? lyBase(f.p, f.preset, id);
const lyTell = (f, id, v) => { mlTouch(`knob:${f.at}:${id}`, v); if (LIVE && LIVE.readyState === 1) LIVE.send(JSON.stringify({ do: "knob", at: f.at, id, v })); };
function lyTurn(f, id, v, last) { f.touch = performance.now(); if (!last) { f.moving = { ...f.moving, [id]: v }; return lyTell(f, id, v); } delete (f.moving || {})[id]; if (Math.abs(v - lyBase(f.p, f.preset, id)) < 1e-4) delete f.knobs[id]; else f.knobs[id] = v; lyName(f); f.kept({ knob: id }); }
const lyMade = (f, id) => { const k = f.p.params[f.p.at.get(id)], node = lyKnob(k, lyNow(f, id), () => lyBase(f.p, f.preset, id), (v) => lyTurn(f, id, v), (v) => lyTurn(f, id, v, true)); node.dataset.id = id; f.live.set(id, node); return node; };
function lyPage(f, first) {
  const p = f.p, synth = p.kind === "instrument"; f.live.clear(); f.el.dataset.page = f.page; let nodes;
  if (f.page === "home") nodes = lyHome(f);
  else if (f.page === "sound") {
    const all = el("div", "ly-deep"); for (const [t, a, b] of p.id === "beatmaker" ? BM_PARTS : LY_PARTS) { const box = el("section"), row = el("div"); for (let i = p.at.get(a); i <= p.at.get(b); i++) row.append(lyMade(f, p.params[i].id)); box.append(el("h4", "", t), row); all.append(box); } nodes = [all];
  } else if (p.id === "beatmaker") nodes = bmPlay(f);
  else { const row = el("div", "ly-row"), ids = p.params.slice(1, synth ? p.macros + 1 : 1 + Math.min(p.id === "timepeel" ? 14 : 16, p.params.length - 1)).map(k => k.id).filter(id => p.id !== "timepeel" || !/^[trv]\d+$/.test(id)); row.style.setProperty("--n", ids.length > 14 ? ids.length / 2 : ids.length); row.classList.toggle("two", ids.length > 14); row.append(...ids.map(id => lyMade(f, id))); nodes = p.id === "timepeel" ? [lySteps(f), row] : [row]; }
  f.main.replaceChildren(...nodes); if (f.page === "home") return lyHomeIn(f); if (first) return; [...f.main.querySelectorAll(f.page === "sound" ? "section" : ".ly-knob")].slice(0, 20).forEach((n, i) => spring(n, [{ opacity: 0, transform: "translateY(18px) scale(.9)" }, { opacity: 1, transform: "none" }], { ms: 480, delay: i * 18 }));
}
/** The LangLibrary's first page: every plugin FruityLang makes, each a moving picture. None needs FL. */
function lyHome(f) {
  const p = f.p, head = el("div", "ly-home-head"), grid = el("div", "ly-home"), synths = LY.list.filter(q => q.kind !== "effect"), fx = LY.list.length - synths.length, sounds = LY.list.reduce((n, q) => n + q.presets.length, 0);
  head.append(el("b", "", "FruityLang sounds"), el("small", "", `${synths.length} instruments · ${fx} effects · ${sounds} presets. All play right here, FL or not`));
  LY.list.forEach((q, i) => {
    const t = btn("", "ly-tile" + (q === p ? " me" : "") + (q.kind === "effect" ? " fx" : ""), () => lyGo(f, q, t), q === p ? "You are here: play it" : q.kind === "effect" ? `${q.name}: put it on this sound` : `${q.name}: play this instead`), img = el("img");
    img.src = lyPic(q); img.alt = ""; img.draggable = false; t.style.setProperty("--c", "#" + q.look.split(" ")[0]); t.style.setProperty("--d", (i % 7) * -1.9 + "s");
    t.append(img, el("b", "", q.name), el("small", "", q === p ? "You are here" : q.kind === "effect" ? "Effect" : q.genre || "Every genre")); lyWake(t, q); grid.append(t);
  });
  return [head, grid];
}
function lyHomeIn(f) { $$(".ly-tile", f.main).forEach((n, i) => spring(n, [{ opacity: 0, transform: "translateY(22px) scale(.86) rotate(-2deg)" }, { opacity: 1, transform: "none" }], { ms: 560, delay: 40 + i * 26 })); }
/** A tile picked: the same plugin plays; another instrument takes the channel; an effect goes on its mixer track. */
function lyGo(f, q, tile) {
  if (q === f.p) { const b = f.seg && f.seg.children[1]; if (b) b.click(); return; }
  if (f.at === "try") { const there = (ALL_PLUGINS.list || []).find(x => x.ours === q.id); return there ? setStage(there, tile) : toast("Scan your plugins first"); }
  const it = lyItem(f.at); if (!it || !f.at.startsWith("ch:")) return; const many = String(it.sound || "").split(/[\\/]/), lone = (many.at(-2) || "").toLowerCase() === lySafe(f.p.name).toLowerCase(), root = many.slice(0, lone ? -2 : -3).join("\\") + "\\", s = q.presets[0], path = `${root}${lySafe(q.name)}\\${lySafe(s.group)}\\${lySafe(s.name)}.fst`;
  if (q.kind === "effect") { addEffect(lyInsert(f.at), path, flyFrom(tile, { img: lyPic(q), label: q.name, color: "#" + q.look.split(" ")[0] }), null); return; }
  edit(() => { const x = lyItem(f.at); if (x) { x.sound = path; x.knobs = {}; x.name = s.name; } });
  const nf = lyOpen(f.at); if (!nf) return; f.gone = true; LY.faces.delete(f); f.el.replaceWith(nf.el); for (const b of BOXES.values()) if (b.face === f) b.face = nf;
  spring(nf.el, [{ opacity: 0, transform: "scale(.94)", filter: "brightness(2.4) saturate(1.6)" }, { opacity: 1, transform: "none", filter: "none" }], { ms: 620 });
}
/** Another preset: the knobs swing to it. */
function lyPick(f, n, quiet) {
  const many = f.p.presets.length; n = (n + many) % many; const by = n > f.preset ? 1 : -1; f.preset = n; f.knobs = {}; f.touch = performance.now(); lyName(f); for (const [id, node] of f.live) node.set(lyNow(f, id)); if (f.paintSteps) f.paintSteps();
  if (f.told) f.told(); spring(f.now, [{ transform: `translateX(${by * 26}px)`, opacity: 0 }, { transform: "none", opacity: 1 }], { ms: 420 }); $$(".ly-list button", f.el).forEach(b => b.classList.toggle("on", +b.dataset.n === n)); f.flash = 1; if (!quiet) f.kept({ preset: n });
}
/** The presets, over the picture: groups on the left, the sounds of one on the right. */
function lyBrowse(f) {
  const old = $(".ly-browse", f.el); if (old) return lyShut(f); const p = f.p, box = el("div", "ly-browse"), groups = [...new Set(p.presets.map(s => s.group))], side = el("div", "ly-groups"), list = el("div", "ly-list"), find = el("input", "find"); let group = p.presets[f.preset].group; find.placeholder = `Search ${p.presets.length} sounds`; find.ariaLabel = "Search presets"; find.spellcheck = false;
  const look = (moved) => {
    const q = find.value.trim().toLowerCase(); [...side.children].forEach(b => b.classList.toggle("on", !q && b.textContent === group)); const some = p.presets.map((s, n) => [s, n]).filter(([s]) => (q ? `${s.name} ${s.group}`.toLowerCase().includes(q) : s.group === group));
    list.replaceChildren(...some.map(([s, n]) => { const b = btn(s.name, n === f.preset ? "on" : "", () => { lyPick(f, n); if (f.heard) f.heard(); }); b.dataset.n = n; b.ondblclick = () => lyShut(f); return b; })); if (!some.length) list.append(el("p", "", "Nothing by that name"));
    if (moved) [...list.children].slice(0, 24).forEach((b, i) => spring(b, [{ opacity: 0, transform: "translateX(18px)" }, { opacity: 1, transform: "none" }], { ms: 360, delay: i * 12 })); $(".on", list)?.scrollIntoView({ block: "nearest" });
  };
  side.append(...groups.map(g => btn(g, "", () => { group = g; find.value = ""; look(true); }))); find.oninput = () => look(); find.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Escape") lyShut(f); }; box.append(find, side, list); f.el.append(box); f.el.classList.add("browsing"); look(true); spring(box, [{ opacity: 0, transform: "translateY(-14px) scale(.97)" }, { opacity: 1, transform: "none" }], { ms: 420 }); find.focus({ preventScroll: true });
}
function lyShut(f) { const b = $(".ly-browse", f.el); f.el.classList.remove("browsing"); if (!b) return; b.animate([{ opacity: 1 }, { opacity: 0, transform: "translateY(-10px)" }], { duration: 150 }).finished.then(() => b.remove()).catch(quietly); }
/** Three octaves to play. Slide across them. */
function lyKeys(f) {
  const box = el("div", "ly-keys"); let held = -1; const from = () => 48 + f.octave * 12, off = () => { if (held >= 0) { f.key(held, 0); f.down.delete(held); held = -1; } }; f.down = new Set();
  const make = () => { box.replaceChildren(); let white = 0; for (let n = from(); n <= from() + 36; n++) { const dark = [1, 3, 6, 8, 10].includes(n % 12), k = el("i", dark ? "dark" : ""); k.dataset.n = n; k.style.setProperty("--x", dark ? white - .3 : white++); if (n % 12 === 0) k.append(el("u", "", noteName(n))); box.append(k); } };
  const at = (e) => { const k = document.elementFromPoint(e.clientX, e.clientY); return k && k.parentNode === box ? +k.dataset.n : k && k.parentNode?.parentNode === box ? +k.parentNode.dataset.n : -1; };
  box.onpointerdown = (e) => { if (e.button) return; e.preventDefault(); const n = at(e); if (n < 0) return; box.setPointerCapture(e.pointerId); const r = box.getBoundingClientRect(), vel = Math.round(50 + 77 * Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))); const go = (m) => { if (m === held) return; off(); if (m < 0) return; held = m; f.down.add(m); f.key(m, vel); }; go(n); box.onpointermove = (ev) => go(at(ev)); const up = () => { off(); box.onpointermove = null; box.removeEventListener("pointerup", up); box.removeEventListener("pointercancel", up); }; box.addEventListener("pointerup", up); box.addEventListener("pointercancel", up); };
  box.addEventListener("wheel", (e) => { e.preventDefault(); const o = Math.max(-2, Math.min(3, f.octave + (e.deltaY < 0 ? 1 : -1))); if (o !== f.octave) { const by = o - f.octave; f.octave = o; make(); spring(box, [{ transform: `translateX(${by * 60}px)` }, { transform: "none" }], { ms: 420 }); } }, { passive: false }); box.title = "Play it. Lower on a key is louder, the wheel changes octave"; make(); f.keys = box; return box;
}
/** Timepeel's three rows of 32 steps: how far back, how fast, how loud. */
function lySteps(f) {
  const cv = el("canvas", "ly-steps"), rows = [["t", "Back"], ["r", "Speed"], ["v", "Volume"]]; let own = null;
  const paint = () => {
    const w = cv.clientWidth, h = cv.clientHeight; if (!w) return; const g = sizeCanvas(cv, w, h), H = h / 3, ink = f.p.look.split(" "); g.font = `600 ${Math.round(H * .2)}px Bahnschrift, sans-serif`;
    rows.forEach(([r, t], y) => { for (let i = 0; i < 32; i++) { const v = own && own[r + (i + 1)] !== undefined ? own[r + (i + 1)] : lyNow(f, r + (i + 1)), x = i * w / 32, tall = H - 6; g.fillStyle = i % 8 < 4 ? "#ffffff14" : "#ffffff0c"; g.fillRect(x + 1, y * H + 3, w / 32 - 2, tall); g.fillStyle = "#" + ink[y]; g.globalAlpha = .35 + .65 * (i === f.step ? 1 : .55); g.beginPath(); g.roundRect(x + 1, y * H + 3 + tall * (1 - v), w / 32 - 2, Math.max(2, tall * v), 2); g.fill(); g.globalAlpha = 1; } g.fillStyle = "#fffb"; g.fillText(t, 6, y * H + H * .28); });
  }; f.paintSteps = paint; new ResizeObserver(paint).observe(cv); cv.title = "Draw across the steps";
  cv.onpointerdown = (e) => {
    if (e.button) return; e.preventDefault(); cv.setPointerCapture(e.pointerId); const r = cv.getBoundingClientRect(), row = Math.min(2, Math.floor((e.clientY - r.top) / r.height * 3)); own = {}; let last = -1;
    const mv = (ev) => { const i = Math.max(0, Math.min(31, Math.floor((ev.clientX - r.left) / r.width * 32))), v = Math.max(0, Math.min(1, 1 - ((ev.clientY - r.top) - r.height / 3 * row - 3) / (r.height / 3 - 6))), a = last < 0 ? i : Math.min(last, i), b = last < 0 ? i : Math.max(last, i); for (let k = a; k <= b; k++) { own[rows[row][0] + (k + 1)] = v; lyTell(f, rows[row][0] + (k + 1), v); } last = i; paint(); };
    mv(e); cv.onpointermove = mv; cv.onpointerup = cv.onpointercancel = () => { cv.onpointermove = cv.onpointerup = cv.onpointercancel = null; Object.assign(f.knobs, own); own = null; lyName(f); f.kept({ knob: "steps" }); paint(); };
  }; return cv;
}

// ── every frame ──────────────────────────────────────────────────────────
function lyFrame(t) {
  for (const f of LY.faces) if (f.gone) LY.faces.delete(f); if (!LY.faces.size) { LY.raf = 0; return; } LY.raf = requestAnimationFrame(lyFrame); if (document.hidden) return;
  for (const f of LY.faces) {
    if (!f.el.isConnected || !f.cv.clientWidth) continue; const busy = f.see.level > .01 || t - (f.touch || 0) < 1500 || f.flash > .02 || f.el.matches(":hover"); if (t - (f.drawn || 0) < (still.matches ? 400 : busy ? 14 : 30)) continue; const dt = Math.min(.1, (t - (f.drawn || t)) / 1000); f.drawn = t;
    const see = f.see, dpr = Math.min(1.5, devicePixelRatio || 1), w = Math.round(f.cv.clientWidth * dpr * .8), h = Math.round(f.cv.clientHeight * dpr * .8); if (f.cv.width !== w || f.cv.height !== h) { f.cv.width = w; f.cv.height = h; }
    if (!f.asked && t - (f.askedAt || 0) > (busy || playing ? 30 : 350)) { f.asked = true; f.askedAt = t; lyListen(f).finally(() => (f.asked = false)); }
    if (!f.beatAt) see.beat += dt * (+$("#bpm").value || 120) / 60; see.time += dt * (1 + see.level * .6); see.level += ((f.level || 0) + (f.flash || 0) * .5 - see.level) * ((f.level || 0) > see.level ? .5 : .12); f.flash = (f.flash || 0) * .9; f.level = (f.level || 0) * .94;
    f.p.params.slice(0, 12).forEach((k, i) => { const to = i ? (f.moving || {})[k.id] ?? lyNow(f, k.id) : f.preset / Math.max(1, f.p.presets.length - 1); see.knobs[i] += (to - see.knobs[i]) * .2; }); see.dim = f.page === "sound" ? .5 : .62; lyPaint(f.cv, f.p, see);
    if (f.keys) { const mine = f.at.startsWith("ch:") && +f.at.slice(3) === playNow(); for (const k of f.keys.children) k.classList.toggle("down", f.down.has(+k.dataset.n) || (mine && RC.held.has(+k.dataset.n))); }
    if (f.paintSteps) { const s = Math.floor(see.beat * 4) % 32; if (s !== f.step) { f.step = s; f.paintSteps(); } }
    if (f.pads && f.pads[0].isConnected) bmLight(f);
  }
}
/** The sound itself, for the picture: its wave, how loud it is, and what it is doing. */
async function lyListen(f) {
  let d; try { const r = await fetch(`/api/v1/suite/scope?at=${encodeURIComponent(f.at)}`, { headers: { "X-Fruity-Token": TOKEN } }); if (!r.ok) throw r; d = new Float32Array(await r.arrayBuffer()); } catch { f.beatAt = 0; return void await nap(1500); }
  const see = f.see; if (d.length < 523) { f.beatAt = 0; f.level = Math.max(f.level || 0, LY.levels[lyInsert(f.at)] || 0); return; } f.beatAt = 1; f.level = Math.max(f.level || 0, Math.min(1, (d[0] + d[1]) * .9)); if (d[2] > 0) see.beat = d[2]; see.extra.set(d.subarray(3, 11)); see.wave.set(d.subarray(11, 523));
}
const lyInsert = (at) => { const [k, a] = at.split(":"); return k === "ch" ? (P.rack[+a] || {}).insert || 0 : k === "fx" ? a : 0; };

// ── in the song: a box, or a device of the row below ─────────────────────
/** The window of a channel or a mixer slot that holds one of our plugins; null when it holds something else. */
function lyOpen(at) {
  const it = P && lyItem(at), got = it && lyOf(it.sound || it.preset); if (!got) return null; const [p, n] = got, ch = at.startsWith("ch:") ? +at.slice(3) : -1;
  const f = lyFace({ p, preset: n, knobs: { ...(it.knobs || {}) }, at, key: (note, v) => { if (ch >= 0) sendNote(CH.find(c => c.index === ch) || { index: ch, name: it.name, away: true }, note, v); }, kept: (what) => lyKeep(f, what) }); return f;
}
/** Into the song, with undo. */
function lyKeep(f, what) {
  if (what.preset !== undefined) { const s = f.p.presets[what.preset]; edit(() => { const it = lyItem(f.at); if (!it) return; const k = it.sound ? "sound" : "preset", was = lyOf(it[k]), own = was && it.name === was[0].presets[was[1]].name, many = it[k].split(/[\\/]/), lone = many.at(-2).toLowerCase() === lySafe(f.p.name).toLowerCase(), root = many.slice(0, lone ? -2 : -3).join("\\") + "\\"; it[k] = `${root}${lySafe(f.p.name)}\\${lySafe(s.group)}\\${lySafe(s.name)}.fst`; it.knobs = {}; if (it.sound && (own || it.name === f.p.name)) it.name = s.name; }); }
  else edit(() => { const it = lyItem(f.at); if (it) it.knobs = { ...f.knobs }; });
}
/** After an undo, or a knob turned in FL: every open window follows the song. */
function lySync() {
  for (const f of LY.faces) { if (f.at === "try" || f.gone) continue; const it = lyItem(f.at), got = it && lyOf(it.sound || it.preset); if (!got || got[0] !== f.p) continue; const same = got[1] === f.preset, k = it.knobs || {}; if (same && JSON.stringify(k) === JSON.stringify(f.knobs)) continue; f.preset = got[1]; f.knobs = { ...k }; lyName(f); for (const [id, node] of f.live) node.set(lyNow(f, id)); if (f.paintSteps) f.paintSteps(); }
}
/** Its knobs in the row below: the eight that matter most. */
function lyDeck(at, room) {
  const it = lyItem(at), got = it && lyOf(it.sound || it.preset); if (!got) return null; const [p, n] = got, now = (id) => (lyItem(at) || { knobs: {} }).knobs?.[id] ?? lyBase(p, n, id);
  return p.params.slice(1, room + 1).map(k => rotary(k.name, now(k.id), (v) => lyTell({ at }, k.id, v), (v) => { lyTell({ at }, k.id, v); edit(() => { const x = lyItem(at); if (x) x.knobs = { ...(x.knobs || {}), [k.id]: v }; }); }, lyText(k, now(k.id)), (v) => lyText(k, v))).map((n, i) => { n.dataset.id = p.params[i + 1].id; return n; });
}

// ── on the stage of the Plugins view: try it before it's in the song ─────
async function lyTry(p, more = {}) { const f = LY.stage; return api("POST", "/suite/try", { plugin: p.id, preset: f ? f.preset : 0, knobs: f ? f.knobs : {}, ...more }, { quiet: true }); }
function lyStage(p, pic) {
  lyLeave(); const f = lyFace({ p, preset: 0, knobs: {}, at: "try", key: (note, v) => { if (LIVE && LIVE.readyState === 1) LIVE.send(JSON.stringify({ do: "try", note, velocity: v })); }, kept: () => { lyTry(p).catch(quietly); if (f.told) f.told(); } }); LY.stage = f; f.heard = () => { if (!f.demo) lyDemo(true); }; pic.append(f.el); lyTry(p).catch(quietly); return f;
}
async function lyDemo(on) { const f = LY.stage; if (!f) return; f.demo = on; if (f.hear) { f.hear.textContent = on ? "Stop" : "Hear it"; f.hear.classList.toggle("on", on); } if (on && playing) stop(); try { await lyTry(f.p, { demo: on, tempo: +$("#bpm").value || 120 }); } catch (e) { f.demo = false; toast(e.message, true); } }
function lyLeave() { const f = LY.stage; if (!f) return; LY.stage = null; LY.left = { id: f.p.id, preset: f.preset, knobs: { ...f.knobs } }; f.gone = true; f.el.remove(); api("DELETE", "/suite/try", undefined, { quiet: true }).catch(quietly); }

// ── Beatmaker: twelve pads that light with their drums, and the bass as a wave ──
const BM_PADS = ["Kick", "Rim", "Snare", "Clap", "Snap", "Low Tom", "Hat", "Perc", "Shaker", "Tom", "Open Hat", "Cymbal"], BM_BASS = ["808", "Sub", "Reese", "Acid", "Donk", "Log drum"];
const BM_PARTS = [["Kit and output", "layout", "volume"], ["Bass", "b_type", "duck"], ["Bass shape", "b_decay", "b_env"], ...["kick", "rim", "snare", "clap", "snap", "lotom", "hat", "perc", "shaker", "tom", "open", "cymbal"].map((id, i) => [BM_PADS[i], id + "_tune", id + "_level"])];
const bmPick = (f, id) => { const k = f.p.params[f.p.at.get(id)], n = k.list.split(",").length; return Math.round(lyNow(f, id) * (n - 1)); };
function bmPlay(f) {
  const pads = el("div", "bm-pads"), strip = el("canvas", "bm-strip"), row = el("div", "ly-row"), ids = f.p.params.slice(1, 9).map(k => k.id);
  f.pads = BM_PADS.map((t, i) => {
    const b = btn("", "bm-pad", null, `${t}: ${noteName(36 + i)}. Lower on the pad is louder`); b.append(el("b", "", t), el("small", "", noteName(36 + i))); b.hit = 0;
    b.onpointerdown = (e) => { if (e.button) return; e.preventDefault(); const r = b.getBoundingClientRect(), v = Math.round(60 + 67 * Math.min(1, Math.max(0, (e.clientY - r.top) / r.height))); f.key(36 + i, v); b.hit = v / 127; const up = () => { f.key(36 + i, 0); b.removeEventListener("pointerup", up); b.removeEventListener("pointerleave", up); }; b.addEventListener("pointerup", up); b.addEventListener("pointerleave", up); };
    return b;
  });
  pads.append(...f.pads); f.strip = strip; strip.title = "The bass: C4 and up plays it two octaves down, or below C3 as it is";
  row.style.setProperty("--n", ids.length); row.append(...ids.map(id => lyMade(f, id))); return [pads, strip, row];
}
/** Each frame: the pads glow with what each drum is doing, and the bass draws its wave. */
function bmLight(f) {
  const x = f.see.extra; let lo = x[6], hi = x[7]; const layout = bmPick(f, "layout"); f.el.dataset.layout = layout;
  f.pads.forEach((b, i) => { let v; if (i < 6) { v = lo % 16; lo = Math.floor(lo / 16); } else { v = hi % 16; hi = Math.floor(hi / 16); } v = Math.max(v / 15, b.hit); b.hit *= .82; b.v = Math.max(v, (b.v || 0) * .84); b.style.setProperty("--v", b.v.toFixed(3)); b.classList.toggle("lit", b.v > .5); });
  const cv = f.strip, w = cv.clientWidth, h = cv.clientHeight; if (!w) return; const g = sizeCanvas(cv, w, h), ink = "#" + f.p.look.split(" ")[2], bass = Math.min(1, x[3] || 0), wave = f.see.wave;
  g.font = `600 ${Math.round(h * .3)}px Bahnschrift, sans-serif`; g.fillStyle = ink; g.globalAlpha = layout === 1 ? .35 : .95; g.fillText(layout === 1 ? "No bass" : BM_BASS[bmPick(f, "b_type")] || "", h * .35, h * .45);
  g.font = `400 ${Math.round(h * .22)}px Bahnschrift, sans-serif`; g.fillStyle = "#fffa"; g.fillText(bass > .02 ? noteName(Math.round(x[4] * 48 + 24)) : layout === 2 ? "every key" : "C4 and up", h * .35, h * .8);
  let from = 0; for (let i = 1; i < 200; i++) if (wave[i - 1] <= 0 && wave[i] > 0) { from = i; break; }
  g.beginPath(); for (let i = 0; i < 160; i++) { const v = wave[Math.min(511, from + i * 2)] || 0, px = w * .2 + (w * .78) * i / 159, py = h / 2 - v * h * .42; i ? g.lineTo(px, py) : g.moveTo(px, py); }
  g.strokeStyle = ink; g.lineJoin = "round"; g.globalAlpha = (.08 + .22 * bass) * (layout === 1 ? .35 : 1); g.lineWidth = 6; g.stroke(); g.globalAlpha = (.45 + .55 * bass) * (layout === 1 ? .35 : 1); g.lineWidth = 2; g.stroke(); g.globalAlpha = 1;
}
