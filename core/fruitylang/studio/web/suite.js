// FruityLang's own plugins, in their own windows: here, without FL Studio.
//
// The moving picture in each is the one its window in FL draws (plugins/src/scenes.txt), so both
// look the same. One hidden graphics canvas paints them all; every window only copies its frame.
// A knob is heard while it turns (over the live socket) and is saved with the song when let go.
"use strict";

const LY = { list: [], scenes: "", paths: new Map(), gl: null, cv: null, ways: new Map(), soon: new Map(), line: Promise.resolve(), faces: new Set(), raf: 0, pics: new Map(), stage: null, levels: {} };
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
/** The other way round: what someone typed, as the knob's 0 to 1. Null when it says nothing. A number alone is in the unit that shows now. */
function lyRead(k, text, now = "") {
  const said = String(text).trim().toLowerCase().replace(",", "."), names = k.list ? k.list.split(",").map(x => x.trim().toLowerCase()) : null; if (!said) return null;
  if (names) { let i = names.indexOf(said); if (i < 0) i = names.findIndex(x => x.startsWith(said)); if (i < 0) i = names.findIndex(x => x.includes(said)); return i < 0 ? null : i / Math.max(1, names.length - 1); }
  const m = /^([-+]?(?:\d+\.?\d*|\.\d+))\s*([a-z%]*)/.exec(said); if (!m) return null; let v = +m[1]; const u = m[2] || (/ (kHz|ms)$/.exec(now) || ["", ""])[1].toLowerCase();
  if (k.unit === "%") v /= 100; else if (k.unit === "Hz") { if (u[0] === "k" && (m[2] || v < 21)) v *= 1000; } else if (k.unit === "s" && u === "ms") v /= 1000;
  const lo = k.lo, hi = k.hi, n = k.kind === "exp" ? Math.log(Math.max(v, 1e-9) / lo) / Math.log(hi / lo) : (v - lo) / (hi - lo); return Number.isFinite(n) ? Math.max(0, Math.min(1, k.kind === "cube" ? Math.cbrt(Math.max(0, n)) : n)) : null;
}

// ── what it is made for ──────────────────────────────────────────────────
/** The genre a plugin was made for. An effect says what kind it is instead. */
const lyGenre = (p) => (p.kind === "effect" ? (p.tag || "").split("|")[1] || "Effect" : p.genre || "Every genre");
function lyBadge(p) {
  const b = el("i", "ly-badge" + (p.kind === "effect" ? " fx" : p.genre ? "" : " all"), lyGenre(p)); b.style.setProperty("--g", "#" + p.look.split(" ")[0]); b.title = p.kind === "effect" ? `An effect: ${lyGenre(p).toLowerCase()}` : p.genre ? `Made for ${p.genre}` : "For every genre"; return b;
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
  cv.addEventListener("webglcontextlost", (e) => { e.preventDefault(); LY.gl = null; LY.ways.clear(); LY.soon.clear(); }); return g;
}
/** The program for one plugin's picture, compiled the first time it is looked at. */
function lyBegin(i) {
  const g = lyGL(); if (!g || g.isContextLost()) return null; if (LY.soon.has(i)) return LY.soon.get(i);
  const make = (kind, text) => { const s = g.createShader(kind); g.shaderSource(s, text); g.compileShader(s); return s; }, p = g.createProgram();
  g.attachShader(p, make(g.VERTEX_SHADER, "#version 300 es\nvoid main() { gl_Position = vec4(gl_VertexID == 1 ? 3.0 : -1.0, gl_VertexID == 2 ? 3.0 : -1.0, 0.0, 1.0); }"));
  const f = make(g.FRAGMENT_SHADER, `#version 300 es\n#define SCENE ${i}\n${LY_HEAD}${LY.scenes}${LY_FOOT}`); g.attachShader(p, f); g.linkProgram(p); LY.soon.set(i, { p, f }); return LY.soon.get(i);
}
/** Waits beside everything else until its program is there: compiling one takes up to a fifth of a
 *  second, and asking for it sooner would hold up the page. One after the other. */
function lyCompiled(p) {
  const wait = (ms) => new Promise(done => setTimeout(done, ms)), one = async () => {
    if (LY.ways.has(p.i) || !lyBegin(p.i)) return; const g = LY.gl, ext = g.getExtension("KHR_parallel_shader_compile"), b = LY.soon.get(p.i);
    if (!ext) return wait(40); for (let n = 0; n < 300 && LY.gl === g && !g.isContextLost() && !g.getProgramParameter(b.p, ext.COMPLETION_STATUS_KHR); n++) await wait(16);
  };
  return (LY.line = LY.line.then(one, one));
}
function lyWay(i) {
  if (LY.gl && LY.ways.has(i)) return LY.ways.get(i); const b = lyBegin(i), g = LY.gl; if (!b) return null; const { p, f } = b; LY.soon.delete(i);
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
  g.fillStyle = "#" + p.look.split(" ")[1]; g.font = "600 44px Bahnschrift, 'Segoe UI', sans-serif"; g.fillText(p.name, 30, 62);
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
  const mark = () => node.classList.toggle("moved", !k.say && Math.abs(snap(v) - snap(base())) > 1e-4);  // a dot: not where its sound put it
  if (n === 2 && k.list) {
    const flip = btn("", "ly-flip", () => { v = v > .5 ? 0 : 1; show(); live(v); done(v); squash(flip); }), show = () => { flip.classList.toggle("on", v > .5); flip.ariaPressed = v > .5; mark(); }; flip.append(el("i")); node.classList.add("flat"); if (k.says) flip.title = k.says; node.append(flip, el("span", "", k.name)); node.set = (x) => { v = x; show(); }; show(); return node;
  }
  node.tabIndex = 0; node.role = "slider"; node.ariaLabel = k.name; node.title = (k.says ? k.says + "\n" : "") + (k.say ? "Drag up or down, Shift for fine. Double-click puts it back" : "Drag up or down, Shift for fine. Click the value or press Enter to type one. Double-click puts it back");
  node.innerHTML = '<svg viewBox="0 0 60 60"><path class="rail" pathLength="100" d="M13.7 46.3a23 23 0 1 1 32.6 0"/><path class="arc" pathLength="100" d="M13.7 46.3a23 23 0 1 1 32.6 0"/><g><circle cx="30" cy="30" r="16"/><path d="M30 22v-6"/></g></svg>'; node.append(read, el("span", "", k.name));
  const show = () => { node.style.setProperty("--p", v); read.textContent = lyText(k, v); node.ariaValueText = read.textContent; mark(); }, turn = (x, end) => { x = snap(Math.max(0, Math.min(1, x))); if (x !== v) { v = x; show(); } if (v !== sent && !due) due = setTimeout(() => { due = 0; if (v !== sent) { sent = v; live(v); } }, 16); if (end) { sent = v; live(v); done(+v.toFixed(5)); } };
  node.set = (x) => { if (!node.classList.contains("held")) { v = x; show(); } }; node.ondblclick = () => { turn(base(), true); spring($("g", node), [{ scale: .8 }, { scale: 1 }]); };
  let raw = v; drag(node, (dy, s) => { raw = s + dy / 150; turn(raw); }, () => v, () => turn(raw, true)); let w; node.addEventListener("wheel", (e) => { e.preventDefault(); e.stopPropagation(); turn(v + (e.deltaY < 0 ? 1 : -1) * (n > 1 ? 1 / (n - 1) : e.shiftKey ? .005 : .03)); clearTimeout(w); w = setTimeout(() => turn(v, true), 180); }, { passive: false });
  if (!k.say) { let from = null; read.classList.add("types"); read.addEventListener("pointerdown", (e) => (from = [e.clientX, e.clientY])); read.onclick = (e) => { if (from && Math.hypot(e.clientX - from[0], e.clientY - from[1]) < 4) lyType(node, k, read.textContent, (x) => turn(x, true), () => node.ondblclick()); }; }
  node.onkeydown = (e) => { if (e.key === "Enter" && !k.say && e.target === node) { e.preventDefault(); e.stopPropagation(); return lyType(node, k, read.textContent, (x) => turn(x, true)); } const by = { ArrowUp: 1, ArrowRight: 1, ArrowDown: -1, ArrowLeft: -1 }[e.key]; if (!by) return; e.preventDefault(); e.stopPropagation(); turn(v + by * (n > 1 ? 1 / (n - 1) : .02), true); }; show(); return node;
}
/** A field over the knob for a value. Enter takes it, Escape leaves it as it was; `twice` is for a double-click that began here. */
function lyType(node, k, now, take, twice) {
  if ($("input", node)) return; const i = el("input", "ly-type"), at = performance.now(); let done = false; i.value = now; i.spellcheck = false; i.ariaLabel = `${k.name}, ${now}`; if (k.list) i.title = k.list.split(",").join(", ");
  const end = (yes, focus) => { if (done) return; const v = yes ? lyRead(k, i.value, now) : null; if (yes === "asked" && v === null) return void i.animate([{ translate: "-3px" }, { translate: "3px" }, { translate: "-2px" }, { translate: "0" }], { duration: 220 }); done = true; i.remove(); if (v !== null && i.value !== now) take(v); if (focus) node.focus({ preventScroll: true }); };
  i.onpointerdown = (e) => { e.stopPropagation(); if (twice && performance.now() - at < 350) { e.preventDefault(); end(false, true); twice(); } }; i.ondblclick = i.onclick = (e) => e.stopPropagation(); i.addEventListener("wheel", (e) => e.stopPropagation());
  i.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") { e.preventDefault(); end("asked", true); } if (e.key === "Escape") { e.preventDefault(); end(false, true); } }; i.onblur = () => end(true); node.append(i); i.focus({ preventScroll: true }); i.select();
}

// ── the window ───────────────────────────────────────────────────────────
const LY_PARTS = [["Oscillator A", "a_wave", "a_wide"], ["Oscillator B", "b_wave", "fm"], ["Sub and noise", "sub", "noise_tone"], ["Body", "body", "body_decay"], ["Filter", "f_type", "f_vel"], ["Volume over time", "e_a", "e_r"], ["Filter over time", "g_a", "g_r"], ["Pitch and touch", "p_amt", "vel"], ["LFO", "l_rate", "l_fade"], ["Vibrato", "vib", "vib_rate"], ["Voices", "mode", "chord"], ["Arp and drums", "arp", "kit"], ["Object", "thing", "thing_ring"], ["Dirt", "drive_type", "dust"], ["Tone", "low", "locut"], ["Chorus and echo", "chorus", "d_tone"], ["Reverb", "rev", "shimmer"], ["Output", "pump", "volume"], ["Life and attack", "life", "polish"], ["Impact and lows", "quake", "anchor"], ["Rolling notes", "roll", "sub_clean"], ["Growl", "growl", "wob_vary"], ["Orchestra", "stage", "stage_ring"], ["Film", "film", "film_len"]];
/** Plugins with a face of their own: {id: {tabs: [[page, title], …], page(f) → nodes, frame(f, dt), dress(f) once, loose: the knobs Vary may move}}, filled in by their own files. */
const LY_OWN = {};
/** The parts of the Sound page; what a plugin is really about stands first. */
function lyParts(p) { const all = (p.id === "beatmaker" ? BM_PARTS : LY_PARTS).filter(x => p.at.has(x[1]) && p.at.has(x[2])), own = { nightfreight: "Rolling notes", jawbreaker: "Growl", orchard: "Orchestra", thirdact: "Film" }[p.id]; return own ? [...all.filter(x => x[0] === own), ...all.filter(x => x[0] !== own)] : all; }
/** A plugin's window. `f`: {p, preset, knobs, at, key(note, vel), kept()} — kept() after a change that lasts. */
function lyFace(f) {
  const p = f.p, synth = p.kind === "instrument", ink = p.look.split(" "), top = el("header"), name = el("div", "ly-name"), pill = el("div", "ly-pill"), main = el("div", "ly-main"), here = btn("", "ly-now", () => lyBrowse(f), "Presets"); f.el = el("div", "ly"); f.cv = el("canvas", "ly-scene"); f.see = lySee(p, f.preset); f.see.time = performance.now() / 1000; f.see.level = 0; f.live = new Map(); f.octave = f.octave ?? (p.id === "beatmaker" ? -1 : 0);
  ["--c", "--c2", "--c3"].forEach((v, i) => f.el.style.setProperty(v, "#" + ink[i])); f.el.dataset.plugin = p.id; f.el.dataset.at = f.at; name.append(el("b", "", p.name), lyBadge(p)); top.append(name);
  const hub = p.id === "langlibrary", tabs = LY_OWN[p.id]?.tabs || (synth ? [...(hub ? [["home", "Home"]] : []), ["play", "Play"], ["sound", "Sound"]] : []), first = tabs.length ? tabs[0][0] : "play"; if (tabs.length > 1) { const seg = el("div", "ly-seg"); f.seg = seg; for (const [k, t] of tabs) seg.append(btn(t, k === first ? "on" : "", (e) => { if (f.page === k) return; f.page = k; [...seg.children].forEach(x => x.classList.toggle("on", x === e.currentTarget)); lyPage(f); })); top.append(seg); }
  pill.append(btn("‹", "", () => lyPick(f, f.preset - 1), "Previous sound: left arrow"), here, btn("›", "", () => lyPick(f, f.preset + 1), "Next sound: right arrow")); top.append(pill); if (lyLoose(p).length) top.append(f.vary = btn("Vary", "ly-vary", () => lyVary(f), "Small changes to a few knobs, new ones each time. Pick the sound again to undo them")); f.help = el("p", "ly-help"); f.now = here; f.main = main; f.page = first; f.el.append(f.cv, top, f.help, main); lyHelps(f); if (synth) f.el.append(lyKeys(f)); lyPage(f, true); lyName(f);
  LY_OWN[p.id]?.dress?.(f);
  LY.faces.add(f); if (!LY.raf) LY.raf = requestAnimationFrame(lyFrame); return f;
}
const lyName = (f) => { const s = f.p.presets[f.preset]; f.now.replaceChildren(el("b", "", s.name), el("small", "", s.group + (Object.keys(f.knobs).length ? ", changed" : ""))); };
/** One calm line under the name: what the knob under the pointer does, or else what the plugin is. */
function lyHelps(f) {
  const { main, help, p } = f; let now = ""; const say = (id) => { if (now === id) return; now = id; const k = id && p.params[p.at.get(id)]; help.classList.toggle("says", !!k); help.replaceChildren(...(k ? [el("b", "", k.name), k.says || ""] : [p.line])); if (!still.matches) help.animate([{ opacity: 0 }, { opacity: 1 }], 160); }, of = (n) => n && n.closest && n.closest(".ly-knob")?.dataset.id || "", rest = () => say(of($(".ly-knob.held", main)) || (main.contains(document.activeElement) ? of(document.activeElement) : ""));
  help.append(p.line); main.addEventListener("pointerover", (e) => { const id = of(e.target); if (id && !$(".ly-knob.held", main)) say(id); else if (!id) rest(); }); main.addEventListener("pointerleave", rest); main.addEventListener("focusin", (e) => { const id = of(e.target); if (id) say(id); }); main.addEventListener("focusout", (e) => { if (!main.contains(e.relatedTarget)) say(""); });
}
/** The knobs that can move a little and still be the same sound: no pitches, levels or switches. */
function lyLoose(p) {
  if (LY_OWN[p.id]?.loose) return LY_OWN[p.id].loose; if (/Recorder/.test(p.tag || "")) return []; if (p.id === "dopamine") return p.params.slice(1, 9).map(k => k.id); const free = p.params.slice(1).filter(k => /^(lin|exp|cube)$/.test(k.kind) && k.unit !== "st" && k.unit !== "ct" && !/_(level|tune)$|^[trv]\d+$|^(volume|out|gain|top|push|at|makeup|mix|sub|vel|mono|p_time|glide|b_sus|knee|locut|hicut)$/.test(k.id)); if (!p.macros) return free.map(k => k.id);
  const deep = ["f_cut", "f_res", "f_env", "body_tone", "body_decay", "a_det", "b_det", "e_d", "e_r", "g_d", "noise_tone", "chorus", "delay", "rev", "drive"]; return [...p.params.slice(1, p.macros + 1).map(k => k.id), ...deep.filter(id => p.at.has(id))];
}
/** New each time, always from the sound as it was before the first Vary. */
function lyVary(f) {
  const p = f.p, was = f.varied || {}; for (const [id, v] of Object.entries(was)) if (v === null) delete f.knobs[id]; else f.knobs[id] = v; f.varied = {}; const big = (id) => /^m\d$/.test(id), can = lyLoose(p).filter(id => big(id) || !p.macros || (lyNow(f, id) > .02 && (!/^body_/.test(id) || lyNow(f, "body") > .01)));
  const some = [], pool = [...can], many = 3 + Math.floor(Math.random() * 2); while (some.length < many && pool.length) { const near = some.length ? [] : pool.filter(id => f.live.has(id)), from = near.length ? near : pool, id = from[Math.floor(Math.random() * from.length)]; pool.splice(pool.indexOf(id), 1);  // the first is one you see
    if (some.filter(big).length < 2 || !big(id)) some.push(id); }
  for (const id of some) { const v = lyNow(f, id), far = (.05 + Math.random() * .1) * (big(id) ? 1.5 : id === "f_cut" ? .7 : 1), by = v < far ? far : v > 1 - far ? -far : Math.random() < .5 ? -far : far; f.varied[id] = f.knobs[id] ?? null; f.knobs[id] = +(v + by).toFixed(5); }
  f.touch = performance.now(); f.flash = 1; lyName(f); for (const [id, node] of f.live) { node.set(lyNow(f, id)); if (some.includes(id)) spring($("svg", node) || node, [{ scale: 1.35 }, { scale: 1 }], { ms: 520 }); } spring(f.vary, [{ rotate: "-5deg" }, { rotate: "0deg" }], { ms: 500 }); f.kept({ knob: "vary" }); if (f.heard) f.heard();
}
const lyNow = (f, id) => f.knobs[id] ?? lyBase(f.p, f.preset, id);
const lyTell = (f, id, v) => { mlTouch(`knob:${f.at}:${id}`, v); if (LIVE && LIVE.readyState === 1) LIVE.send(JSON.stringify({ do: "knob", at: f.at, id, v })); };
function lyTurn(f, id, v, last) { f.touch = performance.now(); if (!last) { f.moving = { ...f.moving, [id]: v }; return lyTell(f, id, v); } delete (f.moving || {})[id]; if (Math.abs(v - lyBase(f.p, f.preset, id)) < 1e-4) delete f.knobs[id]; else f.knobs[id] = v; if (f.varied) delete f.varied[id]; lyName(f); f.kept({ knob: id }); }
const lyMade = (f, id) => { const k = f.p.params[f.p.at.get(id)], node = lyKnob(k, lyNow(f, id), () => lyBase(f.p, f.preset, id), (v) => lyTurn(f, id, v), (v) => lyTurn(f, id, v, true)); node.dataset.id = id; f.live.set(id, node); return node; };
function lyPage(f, first) {
  const p = f.p, synth = p.kind === "instrument"; f.live.clear(); f.el.dataset.page = f.page; let nodes;
  if (f.page === "home") nodes = lyHome(f);
  else if (LY_OWN[p.id]?.page) nodes = LY_OWN[p.id].page(f);
  else if (f.page === "sound") {
    const all = el("div", "ly-deep"); for (const [t, a, b] of lyParts(p)) { const box = el("section"), row = el("div"); for (let i = p.at.get(a); i <= p.at.get(b); i++) row.append(lyMade(f, p.params[i].id)); box.append(el("h4", "", t), row); all.append(box); } nodes = [all];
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
    lyCompiled(q).then(() => (img.src = lyPic(q))); img.alt = ""; img.draggable = false; t.style.setProperty("--c", "#" + q.look.split(" ")[0]); t.style.setProperty("--d", (i % 7) * -1.9 + "s");
    t.append(img, lyBadge(q), el("b", "", q.name), ...(q === p ? [el("small", "", "You are here")] : [])); lyWake(t, q); grid.append(t);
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
  const nf = lyOpen(f.at); if (!nf) return; f.gone = true; if (LY.hot === f) LY.hot = nf; LY.faces.delete(f); f.el.replaceWith(nf.el); for (const b of BOXES.values()) if (b.face === f) b.face = nf;
  spring(nf.el, [{ opacity: 0, transform: "scale(.94)", filter: "brightness(2.4) saturate(1.6)" }, { opacity: 1, transform: "none", filter: "none" }], { ms: 620 });
}
/** Another preset: the knobs swing to it. */
function lyPick(f, n, quiet) {
  const many = f.p.presets.length; n = (n + many) % many; const by = n > f.preset ? 1 : -1; f.preset = n; f.knobs = {}; f.varied = null; f.touch = performance.now(); lyName(f); for (const [id, node] of f.live) node.set(lyNow(f, id)); if (f.paintSteps) f.paintSteps();
  if (f.told) f.told(); spring(f.now, [{ transform: `translateX(${by * 26}px)`, opacity: 0 }, { transform: "none", opacity: 1 }], { ms: 420 }); $$(".ly-list button", f.el).forEach(b => b.classList.toggle("on", +b.dataset.n === n)); f.flash = 1; if (f.follow) f.follow(); if (!quiet) f.kept({ preset: n });
}
// ── the sounds of a plugin, to pick from ─────────────────────────────────
const LY_ABC = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz", LY_COLS = 48;
/** The quick filters: which of [bright, wide, long, hard], and from which end. Against this plugin's other sounds, so each finds something. */
const LY_SIFT = [["Bright", 0, 1], ["Dark", 0, -1], ["Soft", 3, -1], ["Hard", 3, 1], ["Short", 2, -1], ["Long", 2, 1], ["Wide", 1, 1]];
/** A sound's outline, all 0 to 1: its peaks, how full it is there, and what it `is`. Played and measured by tools/draw_waves.py. */
function lyWave(p, n) {
  const memo = p.drawn || (p.drawn = []); if (memo[n]) return memo[n]; const text = (p.waves || {})[p.presets[n].name];
  if (typeof text === "string" && text.length === LY_COLS * 2 + 4) { const v = Float32Array.from(text, c => LY_ABC.indexOf(c) / 61); if (v.every(x => x >= 0)) return (memo[n] = { peak: v.slice(0, LY_COLS), full: v.slice(LY_COLS, LY_COLS * 2), is: [...v.slice(LY_COLS * 2)], real: true }); }
  return (memo[n] = lyCalm(p, n));
}
/** A sound nobody measured yet: a calm outline from its knobs, the same each time. */
function lyCalm(p, n) {
  const at = (id, or) => (p.at.has(id) ? lyBase(p, n, id) : or), secs = (id, or) => { const k = p.params[p.at.get(id)]; return k ? k.lo + (k.hi - k.lo) * lyBase(p, n, id) ** 3 : or; }, mean = (re) => { const v = p.params.slice(1).filter(k => !k.list && re.test(k.id)).map(k => lyBase(p, n, k.id)); return v.length ? v.reduce((a, b) => a + b) / v.length : .5; };
  const a = secs("e_a", .002), d = secs("e_d", 1), s = at("e_s", .7), r = secs("e_r", .15), few = p.params.slice(1, 13).map(k => lyBase(p, n, k.id)), peak = new Float32Array(LY_COLS), full = new Float32Array(LY_COLS);
  for (let i = 0; i < LY_COLS; i++) {
    const t = i / LY_COLS * 2, held = Math.min(t, 1.25), body = held < a ? held / a : s + (1 - s) * Math.exp(-(held - a) / Math.max(.02, d) * 3), env = t > 1.25 ? body * Math.exp(-(t - 1.25) / Math.max(.02, r) * 3) : body;
    const wave = few.reduce((q, v, k) => q + Math.sin(i * (.25 + v * 1.3) + k * 2.1), 0) / Math.max(1, few.length); peak[i] = Math.max(.02, Math.min(1, env * (.8 + .45 * wave))); full[i] = peak[i] * .55;
  }
  const synth = p.at.has("f_cut"); return { peak, full, is: [synth ? at("f_cut", .5) * .8 + at("high", .5) * .2 : mean(/tone|high|air|hicut/), synth ? at("width", .5) * .6 + at("a_wide", .5) * .4 : mean(/width|cross/), synth ? peak.filter(x => x > .06).length / LY_COLS : mean(/decay|size|fb|release/), synth ? at("drive", 0) * .6 + (a < .02 ? .3 : 0) + at("f_res", 0) * .1 : mean(/drive|clip|juice|grit|push/)], real: false };
}
/** Is this sound one of the plugin's brighter (softer, longer) ones? */
function lyFits(p, n, name) {
  const [, axis, end] = LY_SIFT.find(x => x[0] === name), all = p.ranks || (p.ranks = [0, 1, 2, 3].map(k => { const v = p.presets.map((_, i) => lyWave(p, i).is[k]).sort((a, b) => a - b); return [v[Math.floor(v.length * .35)], v[Math.min(v.length - 1, Math.ceil(v.length * .65))]]; }));
  const [lo, hi] = all[axis], v = lyWave(p, n).is[axis]; return hi - lo > .02 && (end > 0 ? v >= hi : v <= lo);
}
/** Its colours: from the plugin's deep one to its light one, the brighter the sound. */
function lyTint(p, n) { const [c, c2, c3] = lyInk(p), t = .35 + .65 * lyWave(p, n).is[0], css = (x) => `rgb(${x.map(v => Math.round(v * 255)).join(" ")})`; return [css(c.map((v, i) => c3[i] + (v - c3[i]) * t)), css(c2)]; }
/** `live`: {now (48 heights), mix} is the sound as it plays, over its outline. */
function lyDrawWave(cv, p, n, { flat, live } = {}) {
  const w = cv.clientWidth, h = cv.clientHeight; if (!w || !h) return; const g = sizeCanvas(cv, w, h), { peak, full } = lyWave(p, n), step = w / LY_COLS, wide = Math.max(1, step * .64), m = live ? live.mix : 0; let ink = "#000"; if (!flat) { const [a, b] = lyTint(p, n); ink = g.createLinearGradient(0, 0, w, 0); ink.addColorStop(0, b); ink.addColorStop(.35, a); ink.addColorStop(1, a); } g.fillStyle = ink;
  for (const [part, alpha] of [[peak, .4], [full, 1]]) { g.globalAlpha = alpha; g.beginPath(); for (let i = 0; i < LY_COLS; i++) { const now = m ? live.now[i] * (part === full ? .6 : 1) : 0, tall = Math.max(1.2, Math.min(1, part[i] * (1 - m * .85) + now * m) * h); g.roundRect(i * step + (step - wide) / 2, (h - tall) / 2, wide, tall, wide / 2); } g.fill(); } g.globalAlpha = 1;
}
const lyKey = (p, n) => `${p.id}/${p.presets[n].group}/${p.presets[n].name}`;
function lyHearts() { if (!LY.hearts) { try { LY.hearts = new Set(JSON.parse(localStorage.lyHearts || "[]")); } catch { LY.hearts = new Set(); } } return LY.hearts; }
/** The heart on a sound. `then` runs after a click. */
function lyHeart(p, n, then) {
  const i = el("i", "ly-heart"), show = () => { const on = lyHearts().has(lyKey(p, n)); i.classList.toggle("on", on); i.ariaPressed = on; i.title = i.ariaLabel = on ? "Take it off your favourites" : "Keep it with your favourites"; }; i.role = "button"; i.ondblclick = (e) => e.stopPropagation();
  i.onclick = (e) => { e.stopPropagation(); const all = lyHearts(), key = lyKey(p, n); if (!all.delete(key)) all.add(key); localStorage.lyHearts = JSON.stringify([...all]); show(); spring(i, [{ scale: .4 }, { scale: 1 }], { ms: 560 }); then(); }; i.of = (m) => { n = m; show(); }; show(); return i;
}
/** The presets, over the picture. "List" has groups on the left and the sounds of one on the right, "3D" is a row of cards to turn through. */
function lyBrowse(f) {
  if ($(".ly-browse", f.el)) return lyShut(f); const p = f.p, box = el("div", "ly-browse"), groups = [...new Set(p.presets.map(s => s.group))], bar = el("div", "ly-bar"), sifts = el("div", "ly-sifts"), side = el("div", "ly-groups"), list = el("div", "ly-list"), find = el("input", "find"), said = el("small", "ly-many"), on = new Set(), live = { now: new Float32Array(LY_COLS), mix: 0 };
  let group = p.presets[f.preset].group, some = [], lit = null, hearts = false, look = localStorage.lyLook === "deep" ? "deep" : "list"; find.placeholder = `Search ${p.presets.length} sounds`; find.ariaLabel = "Search presets"; find.spellcheck = false; said.ariaLive = "polite";
  const words = () => find.value.trim().toLowerCase(), narrow = () => !!words() || on.size > 0 || hearts, take = (n) => { lyPick(f, n); if (f.heard) f.heard(); }, kept = () => { if (hearts) fill(); };
  const draw = (b) => b && lyDrawWave($("canvas", b), p, +b.dataset.n, { flat: b.classList.contains("on") }), seen = new IntersectionObserver((all) => { for (const e of all) if (e.isIntersecting) { seen.unobserve(e.target); e.target.drawn = true; draw(e.target); } }, { root: list, rootMargin: "80px" });
  const light = () => { const now = $(`button[data-n="${f.preset}"]`, list); if (now === lit) return; for (const b of [lit, now]) if (b) { b.classList.toggle("on", b === now); if (b.drawn) draw(b); } lit = now; };
  const hall = lyHall(f, { take, kept, live, front: (n) => [...side.children].forEach(b => { const me = b.textContent === p.presets[n].group; if (b.classList.contains("on") !== me) { b.classList.toggle("on", me); if (me) side.scrollTo({ left: b.offsetLeft - side.offsetLeft - side.clientWidth / 2 + b.offsetWidth / 2, behavior: still.matches ? "auto" : "smooth" }); } }) });
  const fill = (moved) => {
    const q = words(), all = narrow(); some = p.presets.map((_, n) => n).filter(n => { const s = p.presets[n]; return (!q || `${s.name} ${s.group}`.toLowerCase().includes(q)) && [...on].every(x => lyFits(p, n, x)) && (!hearts || lyHearts().has(lyKey(p, n))) && (all || look === "deep" || s.group === group); }); said.textContent = all ? `${some.length} of ${p.presets.length}` : "";
    const none = some.length ? null : el("p", "", hearts && !q && !on.size ? "No favourites yet. Click the heart on a sound to keep it here" : q && !on.size && !hearts ? "Nothing by that name" : "No sound is all of that. Take a filter off"); if (look === "deep") { seen.disconnect(); list.replaceChildren(); lit = null; [...side.children].forEach(b => b.classList.remove("on")); return hall.set(some, moved, none); }
    [...side.children].forEach(b => b.classList.toggle("on", !all && b.textContent === group)); seen.disconnect(); list.replaceChildren(...some.map(n => { const s = p.presets[n], b = btn("", n === f.preset ? "on" : "", () => take(n)); b.append(el("span", "", s.name), ...(all ? [el("small", "", s.group)] : []), lyHeart(p, n, kept), el("canvas")); b.ariaLabel = `${s.name}, ${s.group}`; b.dataset.n = n; b.ondblclick = () => lyShut(f); return b; }), ...(none ? [none] : []));
    lit = $(".on[data-n]", list); if (moved) [...list.children].slice(0, 24).forEach((b, i) => spring(b, [{ opacity: 0, transform: "translateY(26px) scale(.82) rotate(-1.5deg)" }, { opacity: 1, transform: "none" }], { ms: 540, delay: i * 16 })); for (const b of list.children) if (b.dataset.n) seen.observe(b); lit?.scrollIntoView({ block: "nearest" });
  };
  f.follow = () => { if (!box.isConnected) return; if (look === "deep") return hall.go(f.preset); const g = p.presets[f.preset].group; if (!narrow() && g !== group) { group = g; return fill(true); } light(); lit?.scrollIntoView({ block: "nearest", behavior: still.matches ? "auto" : "smooth" }); };
  f.next = (by) => { if (!some.length) return null; if (look === "list" && !narrow()) return f.preset + by; const away = look === "deep" ? hall.away() : -1, i = away >= 0 ? away : some.indexOf(f.preset); return some[i < 0 ? (by > 0 ? 0 : some.length - 1) : (i + by + some.length) % some.length]; };
  f.stir = (dt) => {  // each frame: the cards turn, and the picked one moves with what is heard
    const want = still.matches ? 0 : Math.min(1, f.see.level * 2.4), was = live.mix; live.mix += (want - live.mix) * Math.min(1, dt * 9); if (live.mix < .012) live.mix = 0; if (live.mix) for (let i = 0; i < LY_COLS; i++) { let v = 0; for (let k = Math.floor(i * 512 / LY_COLS); k < Math.floor((i + 1) * 512 / LY_COLS); k++) v = Math.max(v, Math.abs(f.see.wave[k])); live.now[i] += (Math.min(1, v * 1.15) - live.now[i]) * .45; }
    if (look === "deep") hall.stir(dt, live.mix > 0 || was > 0); else if (lit && lit.drawn && (live.mix || was)) lyDrawWave($("canvas", lit), p, +lit.dataset.n, { flat: true, live });
  };
  f.shut = () => { seen.disconnect(); f.stir = f.next = f.follow = f.shut = null; };
  const clear = () => { find.value = ""; on.clear(); hearts = false; [...sifts.children].forEach(b => { b.classList.remove("on"); b.ariaPressed = false; }); };
  side.append(...groups.map(g => btn(g, "", () => { const was = narrow(); if (was) clear(); group = g; if (look === "deep") { if (was) fill(); hall.to(p.presets.findIndex(s => s.group === g)); } else fill(true); })));
  for (const [name] of LY_SIFT) if (p.presets.some((_, n) => lyFits(p, n, name))) { const b = btn(name, "", () => { const now = !on.has(name), twin = { Bright: "Dark", Dark: "Bright", Soft: "Hard", Hard: "Soft", Short: "Long", Long: "Short" }[name]; if (now) { on.add(name); on.delete(twin); } else on.delete(name); [...sifts.children].forEach(x => { if (x.dataset.sift) { x.classList.toggle("on", on.has(x.dataset.sift)); x.ariaPressed = on.has(x.dataset.sift); } }); fill(true); }, `The ${{ Bright: "brighter", Dark: "darker", Soft: "softer", Hard: "harder", Short: "shorter", Long: "longer", Wide: "wider" }[name]} sounds of ${p.name}`); b.dataset.sift = name; b.ariaPressed = false; sifts.append(b); }
  const mine = btn("Favourites", "ly-loved", () => { hearts = !hearts; mine.classList.toggle("on", hearts); mine.ariaPressed = hearts; fill(true); }, "Only the sounds you gave a heart"); mine.ariaPressed = false; sifts.append(mine, said); yoShelf(f, sifts, list, said, () => fill(true));
  const luck = btn("Surprise me", "ly-luck", () => { const from = (narrow() ? some : p.presets.map((_, n) => n)).filter(n => n !== f.preset); if (!from.length) return; take(from[Math.floor(Math.random() * from.length)]); if (look === "list") spring(lit, [{ scale: .7, rotate: "-4deg" }, { scale: 1, rotate: "0deg" }]); }, "Any of these sounds, by chance"), seg = el("div", "ly-seg");
  for (const [k, t, tip] of [["list", "List", "Groups on the left, their sounds on the right"], ["deep", "3D", "Cards to turn through: wheel, drag or arrow keys"]]) { const b = btn(t, k === look ? "on" : "", () => { if (look === k) return; look = localStorage.lyLook = box.dataset.look = k; group = p.presets[f.preset].group; [...seg.children].forEach(x => { x.classList.toggle("on", x === b); x.ariaPressed = x === b; }); fill(true); }, tip); b.ariaPressed = k === look; seg.append(b); }
  find.oninput = () => fill(); find.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Escape" || e.key === "Enter") lyShut(f); }; box.onkeydown = (e) => { if (e.key === "Escape") { e.stopPropagation(); lyShut(f); } };
  bar.append(find, luck, seg); box.dataset.look = look; box.append(bar, sifts, side, list, hall.el); f.el.append(box); f.el.classList.add("browsing"); fill(true); spring(box, [{ opacity: 0, transform: "translateY(-14px) scale(.97)" }, { opacity: 1, transform: "none" }], { ms: 420 }); [...bar.children, ...sifts.children].forEach((b, i) => spring(b, [{ opacity: 0, translate: "0 -10px" }, { opacity: 1, translate: "0 0" }], { ms: 420, delay: 40 + i * 18 })); find.focus({ preventScroll: true });
}
function lyShut(f) { const b = $(".ly-browse", f.el); f.el.classList.remove("browsing"); if (f.shut) f.shut(); if (!b) return; b.animate([{ opacity: 1 }, { opacity: 0, transform: "translateY(-10px)" }], { duration: 150 }).finished.then(() => b.remove()).catch(quietly); }
/** The sounds as cards in depth. Only the eleven nearest the front exist; they are used again as it turns. Wheel and drag only look around, a click (or Enter) picks. */
function lyHall(f, { take, kept, live, front }) {
  const p = f.p, hall = el("div", "ly-hall"), POOL = 11, HALF = 5, cards = []; let some = [], pos = 0, to = 0, vel = 0, held = false, free = false, acc = 0, picked = 0, shown = -1, dirty = true; hall.tabIndex = 0; hall.role = "group";
  const end = (v) => Math.max(0, Math.min(some.length - 1, v)), kick = () => { dirty = true; if (still.matches) { pos = to; lay(); } };
  for (let k = 0; k < POOL; k++) { const c = el("div", "ly-card"), text = el("div"), o = { el: c, name: el("b"), small: el("small"), cv: el("canvas"), heart: lyHeart(p, 0, kept), n: -1 }; text.append(o.name, o.small); c.append(o.cv, text, o.heart); c.style.display = "none"; cards.push(o); hall.append(c); }
  const away = (c) => { c.n = -1; c.on = false; c.el.classList.remove("on", "front"); c.el.style.display = "none"; };
  const lay = () => {
    dirty = false; const mid = Math.round(pos), flat = still.matches;
    cards.forEach((c, k) => {
      const i = mid - HALF + ((((k - mid + HALF) % POOL) + POOL) % POOL), n = some[i], d = i - pos, far = Math.abs(d), turn = Math.max(-1, Math.min(1, d)); if (n === undefined || far > HALF) { if (c.n >= 0) away(c); return; }
      if (c.n !== n) { c.n = n; c.el.style.display = ""; const s = p.presets[n]; c.name.textContent = s.name; c.small.textContent = s.group; c.heart.of(n); c.el.dataset.n = n; lyDrawWave(c.cv, p, n); } const on = n === f.preset; if (c.on !== on) { c.on = on; c.el.classList.toggle("on", on); if (!on) lyDrawWave(c.cv, p, n); } c.el.classList.toggle("front", i === mid);
      c.el.style.transform = flat ? `translate(-50%, -50%) translateX(${d * 27}cqw) scale(${i === mid ? 1 : .86})` : `translate(-50%, -50%) translateX(${turn * 13 + d * 8.5}cqw) translateZ(${-Math.min(1, far) * 15 - far * 5}cqw) rotateY(${turn * -46}deg)`; c.el.style.opacity = Math.max(0, Math.min(1, (HALF - far) / 1.6)); c.el.style.zIndex = 50 - Math.round(far * 4);
    });
    if (mid !== shown && some[mid] !== undefined) { shown = mid; front(some[mid]); const s = p.presets[some[mid]]; hall.ariaLabel = `${s.name}, ${s.group}, ${mid + 1} of ${some.length}. Enter picks it`; }
  };
  hall.addEventListener("wheel", (e) => { e.preventDefault(); e.stopPropagation(); acc += (Math.abs(e.deltaX) > Math.abs(e.deltaY) ? e.deltaX : e.deltaY) * (e.deltaMode ? 40 : 1); if (Math.abs(acc) < 40) return; to = end(Math.round(to) + Math.sign(acc) * Math.max(1, Math.round(Math.abs(acc) / 110))); acc = 0; free = true; kick(); }, { passive: false });
  hall.onpointerdown = (e) => {
    if (e.button || e.target.closest(".ly-heart")) return; e.preventDefault(); hall.focus({ preventScroll: true }); const card = e.target.closest(".ly-card"), x0 = e.clientX, was = pos, gap = Math.max(20, hall.clientWidth * .12); let moved = false, x = x0, t = e.timeStamp, v = 0;
    const mv = (ev) => { if (!moved && Math.abs(ev.clientX - x0) < 5) return; moved = held = true; hall.classList.add("held"); const dt = Math.max(1, ev.timeStamp - t); v += ((ev.clientX - x) / dt - v) * .5; x = ev.clientX; t = ev.timeStamp; pos = to = Math.max(-.45, Math.min(some.length - .55, was - (x - x0) / gap)); vel = 0; dirty = true; if (still.matches) lay(); };
    const up = (ev) => { removeEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, up); held = false; hall.classList.remove("held"); if (moved) { to = end(Math.round(pos - (ev.timeStamp - t < 80 ? v * 190 / gap : 0))); free = true; return kick(); } if (!card || ev.type === "pointercancel" || !hall.isConnected) return; const now = performance.now(); if (now - picked < 350) return lyShut(f); picked = now; take(+card.dataset.n); };
    addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, up);
  };
  hall.onpointermove = (e) => { if (still.matches) return; const r = hall.getBoundingClientRect(); hall.style.perspectiveOrigin = `${50 + ((e.clientX - r.left) / r.width - .5) * 26}% ${46 + ((e.clientY - r.top) / r.height - .5) * 34}%`; };
  hall.onkeydown = (e) => { if (e.key !== "Enter" || e.target !== hall || !some.length) return; e.preventDefault(); e.stopPropagation(); const n = some[end(Math.round(to))]; if (n === f.preset) lyShut(f); else take(n); };
  return {
    el: hall, away: () => (free ? end(Math.round(to)) : -1), to: (i) => { if (i < 0) return; if (Math.abs(i - pos) > 9) pos = i - Math.sign(i - pos) * 9; to = end(i); free = true; kick(); },
    go(n) { const i = some.indexOf(n); free = false; if (i < 0) return kick(); if (Math.abs(i - pos) > 9) pos = i - Math.sign(i - pos) * 9; to = i; kick(); },
    set(now, moved, none) { some = now; free = false; shown = -1; cards.forEach(away); $("p", hall)?.remove(); if (none) hall.append(none); to = Math.max(0, some.indexOf(f.preset)); vel = 0; pos = moved && !still.matches ? to + (to > some.length / 2 ? -1.6 : 1.6) * (some.length > 3) : to; lay(); if (moved) for (const c of cards) if (c.n >= 0) spring(c.el, [{ scale: .55, translate: "0 5cqw", opacity: 0 }, { scale: 1, translate: "0 0" }], { ms: 640, delay: Math.abs(some.indexOf(c.n) - to) * 45 }); dirty = true; },
    stir(dt, loud) {
      if (!held && !still.matches && (Math.abs(to - pos) > .0008 || Math.abs(vel) > .002)) { for (let k = 0; k < 3; k++) { vel += ((to - pos) * 170 - vel * 21) * dt / 3; pos += vel * dt / 3; } if (Math.abs(to - pos) <= .0008 && Math.abs(vel) <= .02) { pos = to; vel = 0; } dirty = true; }
      if (dirty) lay(); if (loud) { const c = cards.find(x => x.n === f.preset); if (c) lyDrawWave(c.cv, p, c.n, { live }); }
    },
  };
}
/** The arrow keys go through the sounds of a plugin once its window was clicked, until a click elsewhere: right and down the next,
 *  left and up the one before. While searching or filtering, only through what was found. A knob that has the
 *  focus keeps up and down for itself, and what is marked data-arrows all four. */
window.addEventListener("pointerdown", (e) => { const own = e.target.closest && e.target.closest(".ly"); LY.hot = own ? [...LY.faces].find(f => f.el === own) || null : null; }, true);
window.addEventListener("keydown", (e) => {
  const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key], was = LY.hot, t = e.target, f = was && !was.el.isConnected ? (LY.hot = [...LY.faces].find(x => x.at === was.at && !x.gone && x.el.isConnected) || was) : was; if (!by || !f || e.ctrlKey || e.altKey || e.metaKey || e.shiftKey) return;
  if (f.gone || !f.el.isConnected || !f.el.getClientRects().length || f.p.presets.length < 2) return; const flat = e.key === "ArrowLeft" || e.key === "ArrowRight", box = $(".ly-browse", f.el), find = box && $("input", box);
  if (find && t === find ? flat && find.value : /^(INPUT|TEXTAREA|SELECT)$/.test(t.tagName) || t.isContentEditable) return; if (t.closest && (t.closest("[data-arrows]") || (!flat && t.closest(".ly-knob")))) return;
  e.preventDefault(); e.stopImmediatePropagation(); const now = performance.now(); if (e.repeat && now - (LY.stepped || 0) < 110) return; LY.stepped = now; let to = f.preset + by;
  if (find && f.next) { to = f.next(by); if (to === null) return; }
  lyPick(f, to); if (f.heard) f.heard();
}, true);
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
    f.p.params.slice(0, 12).forEach((k, i) => { const to = i ? (f.moving || {})[k.id] ?? lyNow(f, k.id) : f.preset / Math.max(1, f.p.presets.length - 1); see.knobs[i] += (to - see.knobs[i]) * .2; }); see.dim = f.page === "sound" ? .5 : .62; lyPaint(f.cv, f.p, see); if (f.stir) f.stir(dt); if (LY_OWN[f.p.id]?.frame) LY_OWN[f.p.id].frame(f, dt);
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
  for (const f of LY.faces) { if (f.at === "try" || f.gone) continue; const it = lyItem(f.at), got = it && lyOf(it.sound || it.preset); if (!got || got[0] !== f.p) continue; const same = got[1] === f.preset, k = it.knobs || {}; if (same && JSON.stringify(k) === JSON.stringify(f.knobs)) continue; f.preset = got[1]; f.knobs = { ...k }; f.varied = null; lyName(f); if (f.follow) f.follow(); for (const [id, node] of f.live) node.set(lyNow(f, id)); if (f.paintSteps) f.paintSteps(); }
}
/** Its knobs in the row below: the eight that matter most. */
function lyDeck(at, room) {
  const it = lyItem(at), got = it && lyOf(it.sound || it.preset); if (!got) return null; const [p, n] = got, now = (id) => (lyItem(at) || { knobs: {} }).knobs?.[id] ?? lyBase(p, n, id);
  return p.params.slice(1, room + 1).map(k => rotary(k.name, now(k.id), (v) => lyTell({ at }, k.id, v), (v) => { lyTell({ at }, k.id, v); edit(() => { const x = lyItem(at); if (x) x.knobs = { ...(x.knobs || {}), [k.id]: v }; }); }, lyText(k, now(k.id)), (v) => lyText(k, v))).map((n, i) => { n.dataset.id = p.params[i + 1].id; return n; });
}

// ── on the stage of the Plugins view: try it before it's in the song ─────
async function lyTry(p, more = {}) { const f = LY.stage; return api("POST", "/suite/try", { plugin: p.id, preset: f ? f.preset : 0, knobs: f ? f.knobs : {}, ...more }, { quiet: true }); }
function lyStage(p, pic) {
  lyLeave(); const f = lyFace({ p, preset: 0, knobs: {}, at: "try", key: (note, v) => { if (LIVE && LIVE.readyState === 1) LIVE.send(JSON.stringify({ do: "try", note, velocity: v })); }, kept: () => { lyTry(p).catch(quietly); if (f.told) f.told(); } }); LY.stage = f; f.heard = () => { if (LY.hear !== false) lyDemo(true); }; pic.append(f.el); lyTry(p).catch(quietly); return f;
}
/** The switch under the stage: while it is on, the preset you pick is what plays. */
function lyHear() {
  const f = LY.stage, b = btn("Hear it", "btn ly-hear", () => { LY.hear = !f.demo; lyDemo(LY.hear); }); for (let i = 0; i < 4; i++) b.prepend(el("i")); f.hear = b; lyHearing(f); if (LY.hear) lyDemo(true); return b;
}
function lyHearing(f) { if (!f.hear) return; f.hear.classList.toggle("on", !!f.demo); f.hear.ariaPressed = !!f.demo; f.hear.title = f.demo ? "On: pick any preset and it plays. Press to stop" : "Plays the preset you pick, a few bars round and round. Press again to stop"; }
/** Away from the Plugins view, or the song starts: quiet. Coming back, the next pick is heard again. */
function lyRest() { if (LY.stage && LY.stage.demo) lyDemo(false); LY.hear = LY.hear === false ? false : null; }
async function lyDemo(on) { const f = LY.stage; if (!f) return; f.demo = on; lyHearing(f); if (on && playing) stop(); try { await lyTry(f.p, { demo: on, tempo: +$("#bpm").value || 120 }); } catch (e) { f.demo = false; toast(e.message, true); } }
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
