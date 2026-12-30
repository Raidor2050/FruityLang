// Ties the page, the song and the swarm together. One animation frame drives everything.
"use strict";
const $ = (s) => document.querySelector(s), $$ = (s) => [...document.querySelectorAll(s)], CALM = matchMedia("(prefers-reduced-motion: reduce)").matches;
const root = document.documentElement, parts = $$("main > section").map(p => (p.style.setProperty("--c", p.dataset.c), p)), letters = [], clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const make = (tag, cls, text) => { const e = document.createElement(tag); if (cls) e.className = cls; if (text != null) e.textContent = text; return e; };

/* the name: ten letters, ten channels */
for (const c of "FRUITYLANG") { const s = make("span", "", c); s.ariaHidden = "true"; $("#word").append(s); letters.push({ el: s, w: 90 }); }
const CHANNEL = [1, 9, 5, 3, 2, 4, 6, 1, 10, 7];
function fit() { const w = $("#word"); letters.forEach(l => { l.el.style.fontVariationSettings = '"wdth" 92'; }); w.style.setProperty("--fs", "100px"); let sum = 0; letters.forEach(l => { sum += l.el.offsetWidth; }); w.style.setProperty("--fs", (root.clientWidth * .93 / sum * 100).toFixed(1) + "px"); }
function dance(dt) {
  const t = performance.now() / 1000, want = letters.map((_l, i) => 74 + Song.lv[CHANNEL[i]] * 82 + Math.sin(t * .9 + i * .8) * 7), mean = want.reduce((a, b) => a + b) / want.length;
  letters.forEach((l, i) => { l.w += (clamp(want[i] * 92 / mean, 50, 150) - l.w) * Math.min(1, dt * 15); l.el.style.fontVariationSettings = `"wdth" ${l.w.toFixed(1)}`; });
}

/* headlines unfold letter by letter, and screen readers get them whole */
for (const h of $$("h2")) { const text = h.textContent; let i = 0; h.textContent = ""; h.ariaLabel = text; text.split(" ").forEach((word, n) => { if (n) h.append(" "); const w = make("span", "w"); w.ariaHidden = "true"; for (const c of word) { const l = make("span", "l", c); l.style.setProperty("--i", i++); w.append(l); } h.append(w); }); }
const seen = new IntersectionObserver((es) => es.forEach(e => e.target.classList.toggle("in", e.isIntersecting)), { rootMargin: "-38% 0px -38% 0px" }); parts.forEach(p => seen.observe(p));

/* the page as a song */
const line = $("#line"), clips = parts.map((p, i) => { p.id ||= "part" + i; const a = make("a"); a.href = i ? "#" + p.id : "#top"; a.ariaLabel = p.dataset.name; a.style.setProperty("--g", p.dataset.c); a.append(make("span", "", p.dataset.name)); line.append(a); return a; }), head = make("div"); head.id = "head"; line.append(head);
let tops = [], vh = 1, bars = [];
/** Every word keeps the width it ends up with, so lines never break anew while letters unfold. */
function hold() {
  root.classList.add("measuring"); const all = $$("h2 .w"); all.forEach(w => { w.style.width = ""; });
  const px = all.map(w => w.getBoundingClientRect().width / parseFloat(getComputedStyle(w).fontSize));
  all.forEach((w, i) => { w.style.width = px[i].toFixed(3) + "em"; }); root.classList.remove("measuring");
}
function measure() { fit(); hold(); vh = innerHeight; tops = parts.map(p => p.offsetTop); bars = clips.map(c => [c.offsetLeft, c.offsetWidth]); }
const named = (n) => parts.findIndex(p => p.dataset.name.endsWith(n)), START = named("Start"), CHANGE = named("Change"), RECORD = named("Record"), shape = parts.map(p => +p.dataset.shape), dims = parts.map(p => +(p.dataset.dim || 0));
const part = () => parts.findIndex((_p, i) => i === parts.length - 1 || scrollY < tops[i + 1] - vh * .5);

/* sound */
const soundBtn = $("#sound"), meters = $$("#sound u");
function sound(v) { (v ? Song.start : Song.stop)(); soundBtn.ariaPressed = v; soundBtn.querySelector("b").textContent = v ? "Sound on" : "Turn sound on"; }
soundBtn.onclick = () => sound(!Song.on);
document.addEventListener("visibilitychange", () => { if (document.hidden && Song.on) sound(false); });

/* a sentence becomes a song */
let mine = false; const genres = $("#genres");
function choose(id) { Song.pick(id); Swarm.compose(); paintSteps(); for (const b of genres.children) b.classList.toggle("on", b.dataset.id === id); }
for (const [id, g] of Object.entries(Song.G)) { const b = make("button", "", g.name); b.type = "button"; b.dataset.id = id; b.style.setProperty("--g", g.c); b.onclick = () => { mine = true; type(id, true); }; genres.append(b); }
let typing = 0;
const nap = (ms) => new Promise(r => setTimeout(r, ms));
async function type(id, fast) {
  const run = ++typing, away = () => run !== typing || (!fast && part() !== START), box = $("#typed"), ask = $(".ask"), words = Song.G[id].words; ask.classList.remove("sent"); if (CALM) { box.textContent = words; choose(id); return; }
  while (box.textContent && run === typing) { box.textContent = box.textContent.slice(0, -2); await nap(12); }
  for (let i = 1; i <= words.length && run === typing; i++) { box.textContent = words.slice(0, i); await nap(fast ? 16 : 38 + Math.random() * 46); }
  if (away()) return; await nap(180); if (away()) return; ask.classList.add("sent"); choose(id); await nap(500); ask.classList.remove("sent");
}
(async () => { const ids = Object.keys(Song.G); for (let i = 0; ; i++) { while (part() !== START || mine || document.hidden) await nap(400); await type(ids[i % ids.length]); await nap(5200); if (CALM) return; } })();

/* the step sequencer */
const pads = {}, grid = $("#steps");
for (const [k, name, c] of Song.DRUMS) { const r = make("div", "srow"); r.style.setProperty("--g", c); r.append(make("span", "", name)); pads[k] = []; for (let s = 0; s < 16; s++) { const b = make("button", s % 8 < 4 ? "b" : ""); b.type = "button"; b.ariaLabel = `${name}, step ${s + 1}`; b.dataset.k = k; b.dataset.s = s; r.append(b); pads[k].push(b); } grid.append(r); }
function paintSteps() { for (const [k] of Song.DRUMS) pads[k].forEach((b, s) => { b.classList.toggle("on", !!Song.steps[k][s]); b.ariaPressed = !!Song.steps[k][s]; }); }
paintSteps(); let paint = null;
const set = (b, v) => { mine = true; Song.steps[b.dataset.k][b.dataset.s] = v; paintSteps(); };
grid.addEventListener("pointerdown", (e) => { const b = e.target.closest("button"); if (b && e.pointerType === "mouse") { paint = b.classList.contains("on") ? 0 : 1; set(b, paint); } });
grid.addEventListener("pointerover", (e) => { const b = e.target.closest("button"); if (b && paint !== null && e.buttons) set(b, paint); });
addEventListener("pointerup", () => setTimeout(() => { paint = null; }));
grid.addEventListener("click", (e) => { const b = e.target.closest("button"); if (b && (e.detail === 0 || paint === null || e.pointerType === "touch")) set(b, b.classList.contains("on") ? 0 : 1); });
let lit = -1;
Song.onStep((_i, s) => { if (part() !== CHANGE || CALM) { if (lit >= 0) $$(".now").forEach(b => b.classList.remove("now")); lit = -1; return; } for (const [k] of Song.DRUMS) { if (lit >= 0) pads[k][lit].classList.remove("now"); pads[k][s].classList.add("now"); } lit = s; });

/* knobs: drag up or down, or the arrow keys */
for (const [k, name] of [["tone", "Tone"], ["space", "Space"], ["drive", "Drive"]]) {
  const l = make("label", "knob"), i = make("input"), face = make("i"); Object.assign(i, { type: "range", min: 0, max: 1, step: .01, value: Song.knob[k] }); const put = (v) => { i.value = v; l.style.setProperty("--v", i.value); Song.turn(k, +i.value); }; i.oninput = () => put(i.value);
  let y = null, from = 0; i.onpointerdown = (e) => { e.preventDefault(); i.focus(); i.setPointerCapture(e.pointerId); y = e.clientY; from = +i.value; }; i.onpointermove = (e) => { if (y !== null) put(clamp(from + (y - e.clientY) / 160)); }; i.onpointerup = i.onpointercancel = () => { y = null; };
  l.append(i, face, name); $("#knobs").append(l); put(Song.knob[k]);
}

/* the record button: your microphone, cut on the beat, looping with the song */
let rec = 0, note = ""; const say = $("#rec-say"), recBtn = $("#rec"), takesBox = $("#takes"), wave = $("#wave"), ink = wave.getContext("2d");
const WHY = { NotAllowedError: "Your browser blocked the microphone. Allow it for this page, then press again.", NotFoundError: "No microphone found. Plug one in and press again.", NotReadableError: "Another program is using the microphone. Close it and press again.", NotSupportedError: "This browser can't record here. A recent Chrome, Edge, Firefox or Safari can." };
recBtn.onclick = async () => {
  if (Song.job) { Song.done(); return; } if (Song.takes.length > 3) { note = "Four takes is the most here. Remove one first."; shown(); return; }
  mine = true; note = ""; if (!Song.on) sound(true); try { await Song.record(); } catch (e) { note = WHY[e.name] || "The microphone didn't start. Press to try again."; shown(); }
};
function shown(what) {
  const j = Song.job, n = Song.takes.length; recBtn.classList.toggle("go", !!j); recBtn.ariaLabel = j ? "Stop recording" : "Record"; root.classList.toggle("taking", !!j || n > 0);
  if (what === "kept") { note = "That's you, in the loop. Press again to add another layer."; Swarm.compose(.35); } else if (what === "quiet") note = "It didn't hear anything. Check your microphone and press again."; else if (what === "gone") { note = n ? "Removed." : ""; Swarm.compose(.2); } else if (what === "mute") Swarm.compose(0); else if (j) note = "";
  say.textContent = j ? { asking: "Allow the microphone to start.", counting: "Get ready", recording: "Recording. Press to stop.", keeping: "Got it" }[j.state] : note || (n ? "Press again to add another layer." : "Try it: press, then sing, talk or tap the desk.");
  takesBox.replaceChildren(...Song.takes.map(t => { const w = make("span", t.mute ? "take off" : "take"), b = make("button", "", "Take " + t.id), x = make("button", "", "\u00d7"); b.type = x.type = "button"; b.ariaPressed = !t.mute; b.title = t.mute ? "Bring it back" : "Mute it"; b.onclick = () => Song.hush(t, !t.mute); x.ariaLabel = "Remove take " + t.id; x.onclick = () => Song.drop(t); w.append(b, x); return w; }));
}
Song.onTake(shown); shown();
Song.onStep((i) => { const j = Song.job; if (j?.state === "counting" && i >= j.from - 16 && i < j.from && i % 4 === 0) say.replaceChildren(make("b", "", (i - j.from + 16) / 4 + 1)); });
/** The take as a waveform, as it's sung and then as it loops. */
function drawWave() {
  const j = Song.job, w = wave.width = wave.clientWidth * 2, h = wave.height = wave.clientHeight * 2; if (!w) return; const all = j ? [{ env: j.env, bars: 8, live: true }] : Song.takes, rowH = h / Math.max(1, all.length);
  all.forEach((t, r) => { const n = t.bars * 32, bw = w / n, mid = rowH * (r + .5), pos = t.live ? -1 : (((Song.at() - t.from) % (t.bars * 16)) + t.bars * 16) % (t.bars * 16) * 2; ink.fillStyle = "#2c1013"; for (let b = 0; b <= t.bars; b++) ink.fillRect(Math.min(w - 2, b * bw * 32), rowH * r, 2, rowH - 4);
    for (let i = 0; i < n; i++) { const v = t.env[i]; if (v === undefined) continue; const y = Math.max(3, Math.min(1, v * (t.live ? 2.2 : 1)) * rowH * .86); ink.fillStyle = t.mute ? "#51302f" : Math.abs(i - pos) < 1 ? "#fff" : i < pos || t.live ? "#ff5a60" : "#b3252f"; ink.fillRect(i * bw, mid - y / 2, Math.max(1.5, bw * .66), y); } });
}

/* the tube */
let tube = false, crt = 0; const crtBtn = $("#crt");
function toggle() { tube = !tube; crtBtn.ariaPressed = tube; crtBtn.textContent = tube ? "Turn it off" : "Try it"; }
crtBtn.onclick = toggle; addEventListener("keydown", (e) => { if (e.key.toLowerCase() === "c" && !e.ctrlKey && !e.metaKey && !e.altKey && !e.repeat) toggle(); });

/* what there is to download, from GitHub itself */
$$("a.get").forEach(a => a.addEventListener("click", () => { $$(".next").forEach(n => n.classList.add("hot")); Swarm.pop(1); }));
fetch("https://api.github.com/repos/Raidor2050/FruityLang/releases/latest").then(r => (r.ok ? r.json() : null)).then(r => { if (!r) return; $$(".version").forEach(v => { v.textContent = "Version " + r.tag_name.replace(/^v/, ""); }); const a = r.assets.find(x => x.name === "Install.FruityLang.exe"); if (a) $("#size").textContent = Math.round(a.size / 1048576) + " MB"; }).catch(() => {});

/* every frame */
addEventListener("pointermove", (e) => { if (e.pointerType === "mouse") { Swarm.mouse[0] = e.clientX / innerWidth * 2 - 1; Swarm.mouse[1] = 1 - e.clientY / innerHeight * 2; } }, { passive: true });
document.addEventListener("pointerleave", () => { Swarm.mouse[0] = Swarm.mouse[1] = 9; });
const gpu = Swarm.init($("#gl")); let last = performance.now(), T = 0, at = null, on = -1;
function frame(ms) {
  const real = (ms - last) / 1000, dt = clamp(real, .001, .05); last = ms; T += CALM ? 0 : dt; Song.tick(dt); if (CALM) Song.lv.fill(0);
  let want = 0; for (let i = 1; i < tops.length; i++) want += clamp((scrollY - tops[i] + vh) / vh); at = at === null || CALM ? want : at + (want - at) * Math.min(1, dt * 9);
  const p = part(); root.classList.toggle("reading", parts[p].classList.contains("flow") || (p === parts.length - 1 && scrollY > tops[p] + 40)); crt += ((tube ? 1 : 0) - crt) * Math.min(1, dt * 5); rec += (Song.loud() * 1.25 - rec) * Math.min(1, dt * 16); if (p === RECORD && (Song.job || Song.takes.length)) drawWave();
  const n = Math.min(parts.length - 2, Math.floor(at)), m = at - n; if (gpu) Swarm.draw({ a: shape[n], b: shape[n + 1], m, T, dt, real, rec, crt, dim: 1 - (dims[n] + (dims[n + 1] - dims[n]) * m) - (n === parts.length - 2 ? m * .45 : 0) });
  if (p !== on) { on = p; clips.forEach((c, i) => { c.classList.toggle("on", i === p); if (i === p) c.setAttribute("aria-current", "true"); else c.removeAttribute("aria-current"); }); }
  const end = p + 1 < tops.length ? tops[p + 1] - vh * .5 : root.scrollHeight - vh, start = p ? tops[p] - vh * .5 : 0; head.style.transform = `translateX(${bars[p][0] + bars[p][1] * clamp((scrollY - start) / Math.max(1, end - start))}px)`;
  if (p === 0 && !CALM) dance(dt); root.style.setProperty("--beat", Song.lv[1].toFixed(2)); root.classList.toggle("tube", crt > .02); root.style.setProperty("--crt", (crt * .34).toFixed(3)); if (Song.on) meters.forEach((m, i) => m.style.setProperty("--l", (.15 + Song.lv[[1, 3, 6, 9][i]] * .85).toFixed(2)));
  requestAnimationFrame(frame);
}
measure(); addEventListener("resize", measure); document.fonts.ready.then(measure); requestAnimationFrame(frame);

// The numbers on the picture and the list under it light up together.
const pins = $$(".shot i"), points = $$(".points li"); points.forEach((li, i) => { li.onpointerenter = () => pins[i].classList.add("hot"); li.onpointerleave = () => pins[i].classList.remove("hot"); pins[i].onpointerenter = () => li.classList.add("hot"); pins[i].onpointerleave = () => li.classList.remove("hot"); });
$$("img, details").forEach(e => e.addEventListener(e.tagName === "IMG" ? "load" : "toggle", measure));
$("#other").onclick = () => { forMac(!root.classList.contains("for-mac")); measure(); };

// The download that fits: a Mac's first on a Mac. Choosing either shows how to install that one.
const forMac = (on) => document.documentElement.classList.toggle("for-mac", on);
if (/Macintosh/.test(navigator.userAgent) && !navigator.maxTouchPoints) { forMac(true); document.documentElement.classList.add("on-mac"); measure(); }
document.querySelectorAll(".get[data-os]").forEach((a) => a.addEventListener("click", () => { forMac(a.dataset.os === "mac"); measure(); }));
