// Ties the page, the song and the swarm together. One animation frame drives everything.
"use strict";
const $ = (s) => document.querySelector(s), $$ = (s) => [...document.querySelectorAll(s)], CALM = matchMedia("(prefers-reduced-motion: reduce)").matches;
const root = document.documentElement, parts = $$("main > section"), letters = [], clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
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
  const run = ++typing, away = () => run !== typing || (!fast && part() !== 1), box = $("#typed"), ask = $(".ask"), words = Song.G[id].words; ask.classList.remove("sent"); if (CALM) { box.textContent = words; choose(id); return; }
  while (box.textContent && run === typing) { box.textContent = box.textContent.slice(0, -2); await nap(12); }
  for (let i = 1; i <= words.length && run === typing; i++) { box.textContent = words.slice(0, i); await nap(fast ? 16 : 38 + Math.random() * 46); }
  if (away()) return; await nap(180); if (away()) return; ask.classList.add("sent"); choose(id); await nap(500); ask.classList.remove("sent");
}
(async () => { const ids = Object.keys(Song.G); for (let i = 0; ; i++) { while (part() !== 1 || mine || document.hidden) await nap(400); await type(ids[i % ids.length]); await nap(5200); if (CALM) return; } })();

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
Song.onStep((_i, s) => { if (part() !== 2 || CALM) { if (lit >= 0) $$(".now").forEach(b => b.classList.remove("now")); lit = -1; return; } for (const [k] of Song.DRUMS) { if (lit >= 0) pads[k][lit].classList.remove("now"); pads[k][s].classList.add("now"); } lit = s; });

/* knobs: drag up or down, or the arrow keys */
for (const [k, name] of [["tone", "Tone"], ["space", "Space"], ["drive", "Drive"]]) {
  const l = make("label", "knob"), i = make("input"), face = make("i"); Object.assign(i, { type: "range", min: 0, max: 1, step: .01, value: Song.knob[k] }); const put = (v) => { i.value = v; l.style.setProperty("--v", i.value); Song.turn(k, +i.value); }; i.oninput = () => put(i.value);
  let y = null, from = 0; i.onpointerdown = (e) => { e.preventDefault(); i.focus(); i.setPointerCapture(e.pointerId); y = e.clientY; from = +i.value; }; i.onpointermove = (e) => { if (y !== null) put(clamp(from + (y - e.clientY) / 160)); }; i.onpointerup = i.onpointercancel = () => { y = null; };
  l.append(i, face, name); $("#knobs").append(l); put(Song.knob[k]);
}

/* the record button, without a microphone */
let rec = 0, take = null; const say = $("#rec-say"), recBtn = $("#rec");
recBtn.onclick = () => { if (take) { take = null; recBtn.classList.remove("go"); say.textContent = "Stopped. Press it to go again."; return; } take = { from: Math.ceil(Song.at() / 4) * 4 }; recBtn.classList.add("go"); say.textContent = "Counting in"; };
Song.onStep((i) => {
  if (!take) return; const n = i - take.from; if (n < 0) return;
  if (n < 16) { if (n % 4 === 0) { say.replaceChildren(make("b", "", n / 4 + 1)); } } else if (n === 16) { say.textContent = "Recording. Let it out."; Swarm.pop(.35); } else if (n >= 48) { take = null; recBtn.classList.remove("go"); say.textContent = "That's a take, right on the bar. In the app it's on the playlist now."; Swarm.pop(.8); }
});

/* the tube */
let tube = false, crt = 0; const crtBtn = $("#crt");
function toggle() { tube = !tube; crtBtn.ariaPressed = tube; crtBtn.textContent = tube ? "Turn CRT off" : "Keep CRT on"; }
crtBtn.onclick = toggle; addEventListener("keydown", (e) => { if (e.key.toLowerCase() === "c" && !e.ctrlKey && !e.metaKey && !e.altKey && !e.repeat) toggle(); });

/* what there is to download, from GitHub itself */
$$("a.get").forEach(a => a.addEventListener("click", () => { $("#next").classList.add("hot"); Swarm.pop(1); }));
fetch("https://api.github.com/repos/Raidor2050/FruityLang/releases/latest").then(r => (r.ok ? r.json() : null)).then(r => { if (!r) return; $$(".version").forEach(v => { v.textContent = "Version " + r.tag_name.replace(/^v/, ""); }); const a = r.assets.find(x => x.name === "Install.FruityLang.exe"); if (a) $("#size").textContent = Math.round(a.size / 1048576) + " MB"; }).catch(() => {});

/* every frame */
addEventListener("pointermove", (e) => { if (e.pointerType === "mouse") { Swarm.mouse[0] = e.clientX / innerWidth * 2 - 1; Swarm.mouse[1] = 1 - e.clientY / innerHeight * 2; } }, { passive: true });
document.addEventListener("pointerleave", () => { Swarm.mouse[0] = Swarm.mouse[1] = 9; });
const gpu = Swarm.init($("#gl")); let last = performance.now(), T = 0, at = null, on = -1;
function frame(ms) {
  const real = (ms - last) / 1000, dt = clamp(real, .001, .05); last = ms; T += CALM ? 0 : dt; Song.tick(dt); if (CALM) Song.lv.fill(0);
  let want = 0; for (let i = 1; i < tops.length; i++) want += clamp((scrollY - tops[i] + vh) / vh); at = at === null || CALM ? want : at + (want - at) * Math.min(1, dt * 9);
  const p = part(), inside = clamp(1 - Math.abs(at - 6) * 2.2); crt += ((tube ? 1 : inside) - crt) * Math.min(1, dt * 5); rec += ((take && Song.at() - take.from >= 16 ? 1 : 0) - rec) * Math.min(1, dt * 6);
  if (gpu) Swarm.draw({ at: clamp(at, 0, 6.9999), T, dt, real, rec, crt, dim: 1 - clamp(at - 6.2) * .45 });
  if (p !== on) { on = p; clips.forEach((c, i) => { c.classList.toggle("on", i === p); if (i === p) c.setAttribute("aria-current", "true"); else c.removeAttribute("aria-current"); }); }
  const end = p + 1 < tops.length ? tops[p + 1] - vh * .5 : root.scrollHeight - vh, start = p ? tops[p] - vh * .5 : 0; head.style.transform = `translateX(${bars[p][0] + bars[p][1] * clamp((scrollY - start) / Math.max(1, end - start))}px)`;
  if (p === 0 && !CALM) dance(dt); root.style.setProperty("--beat", Song.lv[1].toFixed(2)); root.classList.toggle("tube", crt > .02); root.style.setProperty("--crt", (crt * .34).toFixed(3)); if (Song.on) meters.forEach((m, i) => m.style.setProperty("--l", (.15 + Song.lv[[1, 3, 6, 9][i]] * .85).toFixed(2)));
  requestAnimationFrame(frame);
}
measure(); addEventListener("resize", measure); document.fonts.ready.then(measure); requestAnimationFrame(frame);
