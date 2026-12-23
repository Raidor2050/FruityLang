// FL's own plugins with their own face: the one FruityLang learned from the FL Studio on this
// computer (studio/skins.py). Every knob is shown the way the plugin itself draws it at that
// place, and turning it turns it here, in the song and in FL, open or not.
"use strict";

const SK = { known: new Map(), state: { running: false } };
/** Gross Beat's slots: [knob, left, top, cell width, cell height, columns, how many]. */
const SK_CELLS = { "gross beat": (g) => { const h = Math.round((g.h - 246) / 18); return [[0, 11, 102, 62, h, 4, 36], [1, 11, 117 + 9 * h, 62, h, 4, 36]]; } };  // the rows are as high as its window allows

function skLoad(key) {
  if (!SK.known.has(key)) SK.known.set(key, (async () => {
    const skin = await api("GET", `/skins/one?key=${encodeURIComponent(key)}`, undefined, { quiet: true }); if (!skin || !skin.pages) { SK.known.delete(key); return null; }
    const pic = async (name) => { const r = await fetch(`/api/v1/skins/picture?key=${encodeURIComponent(key)}&name=${name}`, { headers: { "X-Fruity-Token": TOKEN } }); return r.ok ? createImageBitmap(await r.blob()) : null; };
    await Promise.all(skin.pages.map(async (g, i) => { [g.base, g.sheet] = await Promise.all([pic(`page${i}.png`), g.knobs.length ? pic(`looks${i}.png`) : null]); })); skin.pages = skin.pages.filter(g => g.base); skin.cells = skin.pages[0] && SK_CELLS[key]?.(skin.pages[0]); for (const [id] of skin.cells || []) skin.pages[0].knobs = skin.pages[0].knobs.filter(k => k.p !== id); return skin.pages.length ? skin : null;
  })().catch(() => { SK.known.delete(key); return null; }));
  return SK.known.get(key);
}
/** The plugin's own face in this panel, if it has been learned. */
async function skFace(f) {
  const skin = await skLoad(f.plug); if (!skin || f.gone) return false;
  if (f.cl) { f.cl.remove(); f.cl = null; } f.skin = skin; f.look = { skin: true, c: "#a6f04f", c2: "#fff" }; f.sk = el("div", "sk"); f.el.classList.remove("classic"); f.el.classList.add("skinned"); f.grid.hidden = f.find.hidden = true; f.grid.before(f.sk); if (f.get) f.get.remove(); f.tab = 0; skPage(f);
  for (const b of BOXES.values()) if (b.face === f) fitBox(b); return true;
}
const skBy = (f, id) => f.byId.get(id);
function skTurnTo(f, i) { f.tab = i; skPage(f); for (const b of BOXES.values()) if (b.face === f) fitBox(b); }
function skPage(f) {
  const pages = f.skin.pages; f.byId = new Map(f.params.map(p => [p.param, p])); f.knobs.clear(); f.draws = []; f.placed = new Set(); f.curve = null; f.sk.replaceChildren();
  const seen = new Set(pages.flatMap(g => g.knobs.map(k => k.p))); for (const c of f.skin.cells || []) seen.add(c[0]);
  const rest = f.params.map((p, i) => i).filter(i => !seen.has(f.params[i].param) && !CL_SKIP.test(f.params[i].name)), names = pages.map((g, i) => g.title || (i ? `PAGE ${i + 1}` : "PLUGIN")); if (rest.length) names.push("MORE KNOBS");
  if (names.length > 1) f.sk.append(clTabs(names, f.tab, (i) => skTurnTo(f, i)));
  if (f.tab >= pages.length) { const box = el("div", "cl cl-slate flowing"), flow = el("div", "cl-flow"); box.style.setProperty("--c", f.look.c); box.style.setProperty("--c2", f.look.c2); box.style.setProperty("--k", rest.length > 28 ? "4.3cqw" : "5.4cqw"); flow.append(...clAuto(f, rest, /^$/)); box.append(flow); f.sk.append(box); f.page = null; return; }
  const g = f.page = pages[f.tab], cv = f.cvs = el("canvas", "sk-pic"), wrap = el("div", "sk-view"); cv.width = g.w; cv.height = g.h; f.tip = el("div", "sk-tip"); f.tip.hidden = true; wrap.append(cv, f.tip); f.sk.append(wrap); f.dirty = true;
  for (const k of g.knobs) { const p = skBy(f, k.p); if (p) f.knobs.set(k.p, { set: (v) => { if (p.value !== v) { p.value = v; f.dirty = true; } }, told: (v, words) => { p.text = words; }, classList: { contains: () => false } }); }
  for (const [id] of f.skin.cells || []) { const p = skBy(f, id); if (p) f.knobs.set(id, { set: (v) => { p.value = v; f.dirty = true; }, told: () => {}, classList: { contains: () => false } }); }
  skHands(f, cv, g);
}
function skDraw(f, t) {
  for (const d of f.draws) d(t, f.look.c, f.look.c2); const g = f.page; f.level *= .94; if (!g || !f.dirty) return; f.dirty = false;
  const c = f.cvs.getContext("2d"), n = f.skin.steps - 1; c.drawImage(g.base, 0, 0); const put = (rects, xy) => rects.forEach(([x, y, w, h], i) => c.drawImage(g.sheet, xy[i][0], xy[i][1], w, h, x, y, w, h));
  const last = g.knobs.find(k => k.p === f.lastId); if (last && last.shows.length) put(last.show, last.shows[Math.round(skBy(f, last.p).value * (last.shows.length - 1))]);
  for (const k of g.knobs) { const p = skBy(f, k.p); if (p) put(k.at, k.xy[k.which[Math.round(Math.max(0, Math.min(1, p.value)) * n)]]); }
  for (const [id, x, y, w, h, cols, many] of f.skin.cells || []) { const p = skBy(f, id); if (!p) continue; const i = Math.round(p.value * (many - 1)); c.lineWidth = 2; c.strokeStyle = "#1c272d"; c.strokeRect(x + 1, y + 1, w - 2, h - 2); c.strokeStyle = id ? "#f7b26a" : "#a6f04f"; c.beginPath(); c.rect(x + i % cols * w + 1, y + Math.floor(i / cols) * h + 1, w - 2, h - 2); c.stroke(); }
}
const skSays = (p) => (p.words ? hzWords(p.words, p.value) : `${Math.round(p.value * 100)}%`);
/** The knob at a point of the picture: the smallest one it lies in, or one right beside it. */
function skAt(g, x, y) {
  let best = null, least = 1e9; for (const k of g.knobs) for (const [a, b, w, h] of k.at) { const px = w < 16 ? 5 : 1, py = h < 16 ? 5 : 1; if (x < a - px || y < b - py || x > a + w + px || y > b + h + py) continue; const size = w * h + (x < a || y < b || x > a + w || y > b + h ? 400 : 0); if (size < least) { least = size; best = [k, [a, b, w, h]]; } } return best;
}
function skHands(f, cv, g) {
  const at = (e) => { const r = cv.getBoundingClientRect(); return [(e.clientX - r.left) * g.w / r.width, (e.clientY - r.top) * g.h / r.height]; }; let held = null;
  const turn = (p, v, last) => { p.value = Math.max(0, Math.min(1, v)); f.lastId = p.param; f.dirty = true; f.sent = f.sentTo === p ? f.sent : 0; f.sentTo = p; hzTurn(f, p, p.value, last); };
  const tip = (p, e) => { if (!p) { f.tip.hidden = true; return; } const r = cv.getBoundingClientRect(); f.tip.hidden = false; f.tip.textContent = `${p.name.trim()}  ${skSays(p)}`; f.tip.style.left = `${Math.max(70, Math.min(r.width - 70, e.clientX - r.left))}px`; f.tip.style.top = `${Math.max(26, e.clientY - r.top - 12)}px`; };
  const cell = (x, y) => { for (const [id, a, b, w, h, cols, many] of f.skin.cells || []) { const c = Math.floor((x - a) / w), r = Math.floor((y - b) / h), i = r * cols + c; if (c >= 0 && c < cols && r >= 0 && i < many && f.tab === 0) return [skBy(f, id), i / (many - 1)]; } return null; };
  const near = (k, x, y) => { let best = -1, least = 30; (k.spots || []).forEach(([a, b], i) => { const d = Math.hypot(a - x, b - y); if (d < least) { least = d; best = i; } }); return best; };  // a row of buttons: the one under the mouse
  const pick = (k, p, i) => { const n = f.skin.steps - 1, a = k.which.indexOf(i), b = k.which.lastIndexOf(i); turn(p, a === 0 ? 0 : b === n ? 1 : (a + b) / 2 / n, true); };
  const next = (k, p, by) => { const n = f.skin.steps - 1, runs = []; k.which.forEach((w, i) => { const l = runs.at(-1); if (l && l.w === w) l.b = i; else runs.push({ w, a: i, b: i }); }); const here = runs.findIndex(r => p.value * n <= r.b + .5), to = runs[((here < 0 ? 0 : here) + by + runs.length) % runs.length]; turn(p, to.a === 0 ? 0 : to.b === n ? 1 : (to.a + to.b) / 2 / n, true); };
  // the plugin's own tabs, in its picture. Those within a page (MiniSynth's effects) only work on it
  const pages = f.skin.pages, first = (i) => pages[i].tab && (Math.abs(pages[i].tab[1] - pages[0].tab[1]) < 5 || Math.abs(pages[i].tab[0] - pages[0].tab[0]) < 5), above = (i) => { while (i > 0 && !first(i)) i--; return i; };
  const page = (x, y) => (pages.length < 2 ? -1 : pages.findIndex((q, i) => i !== f.tab && q.tab && Math.abs(q.tab[0] - x) < 28 && Math.abs(q.tab[1] - y) < 11 && (first(i) || above(i) === above(f.tab))));
  cv.onpointerdown = (e) => {
    const [x, y] = at(e), one = cell(x, y); if (one && one[0]) { e.preventDefault(); turn(one[0], one[1], true); return tip(one[0], e); } const hit = skAt(g, x, y); if (!hit) { const to = page(x, y); if (to >= 0) { e.preventDefault(); skTurnTo(f, to); } return; } const p = skBy(f, hit[0].p); if (!p) return; e.preventDefault();
    const one_ = near(hit[0], x, y); if (one_ >= 0) return pick(hit[0], p, one_), tip(p, e);
    if (hit[0].kind === "switch") return next(hit[0], p, 1), tip(p, e); held = { k: hit[0], r: hit[1], p, v: p.value, x: e.clientX, y: e.clientY, moved: false }; cv.setPointerCapture(e.pointerId); cv.classList.add("held"); tip(p, e);
  };
  cv.onpointermove = (e) => {
    const [x, y] = at(e); if (!held) { const h = skAt(g, x, y), c = !h && cell(x, y); cv.style.cursor = h || c || page(x, y) >= 0 ? "pointer" : ""; return tip(h ? skBy(f, h[0].p) : c ? c[0] : null, e); }
    const s = g.w / cv.getBoundingClientRect().width, dx = (e.clientX - held.x) * s, dy = (held.y - e.clientY) * s, [, , w, h] = held.r; if (Math.abs(dx) + Math.abs(dy) > 2) held.moved = true; if (!held.moved) return;
    const fine = e.shiftKey || e.ctrlKey ? .15 : 1; turn(held.p, held.v + fine * (h > 2 * w && h > 40 ? dy / (h * .85) : held.k.kind === "across" || w > 2.4 * h && w > 40 ? dx / (w * .9) : dy / 160)); tip(held.p, e);
  };
  cv.onpointerup = cv.onpointercancel = (e) => { if (!held) return; const h = held; held = null; cv.classList.remove("held"); if (!h.moved && h.k.kind === "list") next(h.k, h.p, 1); else if (h.moved) turn(h.p, h.p.value, true); tip(h.p, e); };
  cv.onpointerleave = () => { if (!held) tip(null); };
  cv.ondblclick = (e) => { const h = skAt(g, ...at(e)), p = h && skBy(f, h[0].p); if (p && (h[0].kind === "knob" || h[0].kind === "across") && p.def !== undefined) { turn(p, p.def, true); tip(p, e); } };
  cv.oncontextmenu = (e) => { e.preventDefault(); e.stopPropagation(); const h = skAt(g, ...at(e)), p = h && skBy(f, h[0].p); if (p && (h[0].kind === "list" || h[0].kind === "switch")) { next(h[0], p, -1); tip(p, e); } };
  cv.mlAt = (e) => { const h = skAt(g, ...at(e)), p = h && h[0].kind !== "list" && h[0].kind !== "switch" && skBy(f, h[0].p); return p ? `knob:${f.at}:${f.fl ? p.param : p.id}` : null; };
  let rest = 0; cv.addEventListener("wheel", (e) => { const h = skAt(g, ...at(e)), p = h && skBy(f, h[0].p); if (!p) return; e.preventDefault(); if (h[0].kind === "list" || h[0].kind === "switch") next(h[0], p, e.deltaY < 0 ? 1 : -1); else { turn(p, p.value + (e.deltaY < 0 ? 1 : -1) * (e.shiftKey ? .004 : .02)); clearTimeout(rest); rest = setTimeout(() => turn(p, p.value, true), 300); } tip(p, e); }, { passive: false });
}

// ── getting them ─────────────────────────────────────────────────────────
/** The button on a face that is only drawn: have FL show the real one. */
function skOffer(f) {
  if (f.get || f.gone || CL_NONE[f.plug]) return; f.get = btn(SK.state.running ? "Learning faces" : "Get its real face", "hz-open", (e) => openMenu(e, SK.state.running ? [["Stop learning", () => api("POST", "/skins/stop").catch(quietly)]] : [
    [`Only ${f.name || "this one"} (under a minute)`, () => skLearn([f.plug])], ["Every plugin (about 30 minutes)", () => skLearn(null)],
  ]), "FL Studio opens it in an empty project, FruityLang learns how it looks at every turn of its knobs, and FL gets your song back. The pictures stay on this computer"); f.el.querySelector(".hz-tools").append(f.get);
}
async function skLearn(keys) { try { SK.state = await api("POST", "/skins/learn", keys ? { keys } : {}); toast("FL Studio is showing its plugins. Your song comes back after"); } catch { /* said already */ } }
/** How the learning goes: faces that are open change as theirs comes in. */
function skNews(e) {
  const was = SK.state; SK.state = e; if (e.running && e.done !== was.done) toast(`Real faces: ${e.done} of ${e.all}`); if (was.running && !e.running) toast(e.failed.length ? `Done. No face for ${e.failed.slice(0, 4).join(", ")}${e.failed.length > 4 ? "…" : ""}` : "Done: the plugins look as they do in FL");
  for (const f of HZ.faces) if (f.fl && !f.skin && f.plug && !f.gone) { if (f.get) f.get.textContent = e.running ? "Learning faces" : "Get its real face"; skFace(f).then(yes => yes && hzSays(f, f.said)).catch(quietly); }
}

// ── another maker's VST3: its real window, in the box ────────────────────
// The plugin draws itself at full speed; studio/dock.py keeps its window over the place left for it
// here. While something lies over that place, or the box is moved, its last picture stands there.
async function dkOpen(f) {
  if (f.dockEl || f.gone || !f.el.isConnected || typeof lyBox !== "function") return false; const hole = el("div", "sk-view dk"), cv = el("canvas", "sk-pic"); hole.append(cv);
  let r; try { r = await api("POST", "/hosted/dock", { at: f.at, box: { x: 0, y: 0, w: innerWidth, h: innerHeight, show: false } }, { quiet: true }); } catch { return false; }
  if (!r || !r.w || f.gone) return false; f.dockEl = hole; f.cvs = cv; f.grid.hidden = f.find.hidden = true; f.grid.before(hole); f.el.classList.add("skinned", "docked"); dkSize(f, r); f.open.textContent = "Its knobs"; f.open.classList.remove("on"); f.window = true; hzWatch(f); dkFollow(f); return true;
}
function dkSize(f, r) {
  if (!r || !r.w || f.dw === r.w && f.dh === r.h) return; f.dw = r.w; f.dh = r.h; f.dockEl.style.width = r.w + "px"; f.dockEl.style.height = r.h + "px"; f.page = { w: r.w, h: r.h }; for (const b of BOXES.values()) if (b.face === f) fitBox(b);
}
async function dkPicture(f) {
  try { const r = await fetch(`/api/v1/hosted/picture?at=${encodeURIComponent(f.at)}`, { headers: { "X-Fruity-Token": TOKEN } }); if (r.status !== 200) return; const d = await r.arrayBuffer(), [w, h] = new Uint32Array(d, 0, 2), px = new Uint32Array(d.slice(8)), im = new ImageData(w, h), out = new Uint32Array(im.data.buffer); for (let i = 0; i < px.length; i++) { const v = px[i]; out[i] = 0xff000000 | (v & 0xff) << 16 | v & 0xff00 | v >> 16 & 0xff; } f.cvs.width = w; f.cvs.height = h; f.cvs.getContext("2d").putImageData(im, 0, 0); } catch { /* the next one */ }
}
function dkFollow(f) {
  let was = "", said = 0, still_ = 0, pic = 0; const step = (t) => {
    if (f.gone || !f.dockEl) return; if (!f.el.isConnected) { if (f.shown) return dkShut(f); requestAnimationFrame(step); return; }
    requestAnimationFrame(step); const r = f.dockEl.getBoundingClientRect(), x = r.left, y = r.top, key = `${x},${y}`; if (key !== f.dkWas) { f.dkWas = key; still_ = t; }
    const free = [[.03, .03], [.97, .03], [.5, .5], [.03, .97], [.97, .97], [.5, .03], [.5, .97]].every(([a, b]) => { const e = document.elementFromPoint(x + r.width * a, y + r.height * b); return e && f.dockEl.contains(e); });
    const show = !document.hidden && r.width > 0 && free && t - still_ > 90 && x >= 0 && y >= 0 && r.right <= innerWidth && r.bottom <= innerHeight, now = `${x.toFixed(1)},${y.toFixed(1)},${show}`;
    if ((now !== was || t - said > 800) && LIVE && LIVE.readyState === 1) { was = now; said = t; LIVE.send(JSON.stringify({ do: "dock", at: f.at, box: { x, y, w: innerWidth, h: innerHeight, show } })); }
    if (show && t - pic > 1500 && t - still_ > 400) { pic = t; dkPicture(f); }
  }; requestAnimationFrame(step); dkPicture(f);
}
/** Back to the panel of knobs. */
function dkShut(f, quiet) {
  if (!f.dockEl) return; f.dockEl.remove(); f.dockEl = null; f.dw = 0; f.page = null; f.window = false; f.grid.hidden = f.find.hidden = false; f.el.classList.remove("skinned", "docked"); if (!quiet) for (const b of BOXES.values()) if (b.face === f) fitBox(b);
  f.open.textContent = "Its window"; return api("POST", "/hosted/window", { at: f.at, on: false }, { quiet: true }).catch(quietly);
}
