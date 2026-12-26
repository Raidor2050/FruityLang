/* The frame around the band: the sheet that rises, menus, knobs, the play button, and what your
   finger does on the stage. */
"use strict";
const ICONS = {
  undo: '<path d="M8 5 4 9l4 4M4 9h10a5 5 0 0 1 0 10h-3"/>', play: '<path d="M7 5v14l12-7z"/>', stop: '<path d="M7 7h10v10H7z"/>', dice: '<rect x="4" y="4" width="16" height="16" rx="4.5"/><path d="M9 9h.01M15 15h.01M15 9h.01M9 15h.01M12 12h.01" stroke-width="2.8"/>',
  mute: '<path d="M4 10v4h3l5 4V6L7 10zM16 9.5l5 5M21 9.5l-5 5"/>', loud: '<path d="M4 10v4h3l5 4V6L7 10zM15.5 9a4 4 0 0 1 0 6M18.5 6.5a8 8 0 0 1 0 11"/>', down: '<path d="m6 9 6 6 6-6"/>', plus: '<path d="M12 5v14M5 12h14"/>', minus: '<path d="M5 12h14"/>', x: '<path d="M6 6l12 12M18 6 6 18"/>',
  song: '<rect x="3" y="7" width="7" height="10" rx="2.5"/><rect x="12.5" y="7" width="4" height="10" rx="2"/><path d="M20 7v10"/>', mix: '<path d="M6 4v6M6 15v5M12 4v2M12 11v9M18 4v9M18 18v2M3.5 12.5h5M9.5 8.5h5M15.5 15.5h5"/>', jam: '<circle cx="12" cy="12" r="8.5"/><circle cx="14.5" cy="9.5" r="2" fill="currentColor"/>', share: '<path d="M12 15V4M7.5 8 12 3.5 16.5 8M5 13v5a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-5"/>',
  solo: '<path d="M12 3v3M4.5 7.5l2 1.5M19.5 7.5l-2 1.5M8 20l4-11 4 11z"/>', copy: '<rect x="8" y="8" width="12" height="12" rx="3"/><path d="M4 15V7a3 3 0 0 1 3-3h8"/>', bin: '<path d="M5 7h14M10 7V4.5h4V7M7 7l1 13h8l1-13"/>', pen: '<path d="M4 20l1-4L16 5l3 3L8 19z"/>', wave: '<path d="M3 12h2l2-6 3 13 3-15 3 12 2-4h3"/>', clear: '<path d="M4 16 14 6l5 5-8 8H7zM9 11l5 5"/>', note: '<path d="M9 18V6l10-2v11"/><circle cx="6.5" cy="18" r="2.5"/><circle cx="16.5" cy="15" r="2.5"/>', pc: '<rect x="3" y="5" width="18" height="12" rx="2.5"/><path d="M8 21h8"/>', key: '<path d="M5 4h14v16H5zM9.7 4v9M14.3 4v9"/>', more: '<path d="M5 12h.01M12 12h.01M19 12h.01" stroke-width="3.5"/>', magic: '<path d="M5 19 15 9M18 3v4M16 5h4M7 4v3M5.5 5.5h3M19 14v3M17.5 15.5h3"/>', update: '<path d="M12 4v10M7.5 10l4.5 4.5L16.5 10M5 19h14"/>',
};

const UI = {
  sheet: null, stack: [],
  start() {
    $("#undo").append(icon("undo")); $$("#bar [data-go]").forEach(b => { b.prepend(icon(b.dataset.go)); b.onclick = () => { buzz(6); this[b.dataset.go + "Sheet"](); }; });
    $("#play").onclick = () => { buzz(12); this.pressed = performance.now(); Song.toggle(); }; $("#undo").onclick = () => Song.undo();
    $("#mini").onclick = () => { buzz(12); Song.toggle(); };
    let hold; $("#undo").onpointerdown = () => { hold = setTimeout(() => { Song.undo(1); hold = 0; }, 550); }; $("#undo").onpointerup = $("#undo").onpointercancel = () => clearTimeout(hold);
    $("#undo").addEventListener("click", (e) => { if (!hold) e.stopImmediatePropagation(); }, true);
    $("#home").onclick = () => Start.show(); $("#title").onclick = () => this.rename(); $("#feel").onclick = () => this.feelSheet();
    this.fingers(); this.gripping(); this.playing(false); Live.watchers.add(now => this.orb(now));
  },
  all() { this.head(); this.scenes(); if (this.sheet?.redo) this.sheet.redo(); },
  head() { $("#title b").textContent = S.name; $("#title small").textContent = GENRE[S.genre]?.name || ""; $("#feel b").textContent = Math.round(S.tempo * 10) / 10; $("#feel small").textContent = `${NOTES[S.root]} ${S.mode}`; $("#undo").disabled = !Song.back.length && !Song.ahead.length; },
  changed(all) { this.head(); if (all) this.scenes(); this.sheet?.changed?.(); },
  say(text, ms = 2100) { const t = $("#toast"); t.textContent = text; t.classList.add("on"); clearTimeout(this.quiet); this.quiet = setTimeout(() => t.classList.remove("on"), ms); },
  playing(on) { const s = $("#play span"); s.replaceChildren(icon(on ? "stop" : "play")); $("#mini").replaceChildren(icon(on ? "stop" : "play")); $("#mini").setAttribute("aria-label", on ? "Stop" : "Play"); $("#play").setAttribute("aria-label", on ? "Stop" : "Play"); if (Host.real) Flang.awake(on); },

  /** The play button is an orange: it breathes with the music and squashes under your finger. */
  orb(now) {
    const cv = $("#play canvas"), d = Math.min(devicePixelRatio || 1, 2); if (cv.width !== 112 * d) cv.width = cv.height = 112 * d; if (document.body.classList.contains("sheeted")) return;
    const g = cv.getContext("2d"), o = this.ball ||= { s: 0, v: 0, w: 0 }, dt = .016, beat = Live.on ? Live.beat % 1 : 1, loud = Math.max(...Live.peaks);
    if (this.pressed) o.v -= 9, this.pressed = 0; if (Live.on && beat < o.last) o.v += 2.6; o.last = beat;
    o.v += (-o.s * 260 - o.v * 13) * dt; o.s += o.v * dt; const r = 40 * (1 + o.s * .5), k = 1 + o.s * .35;
    g.setTransform(d, 0, 0, d, 56 * d, 56 * d); g.clearRect(-56, -56, 112, 112);
    let gr = g.createRadialGradient(0, 0, 30, 0, 0, 56); gr.addColorStop(0, `rgba(255,138,61,${.12 + loud * .5})`); gr.addColorStop(1, "rgba(255,138,61,0)"); g.fillStyle = gr; g.fillRect(-56, -56, 112, 112);
    g.save(); g.scale(k, 1 / k); gr = g.createRadialGradient(-13, -16, 3, 0, 0, 44); gr.addColorStop(0, "#ffd9b3"); gr.addColorStop(.4, "#ff9248"); gr.addColorStop(1, "#c94f0c"); g.fillStyle = gr; g.beginPath(); for (let i = 0; i <= 48; i++) { const a = i / 48 * TAU, w = r * (1 + Math.sin(a * 6 + now / 150) * loud * .04); g.lineTo(Math.cos(a) * w, Math.sin(a) * w); } g.fill(); g.restore();
    if (Live.on && S) { const len = Song.mode === "song" ? Song.length() * 4 : Song.bars(Song.now) * 4, p = (Live.beat % len) / len; g.strokeStyle = "#fbf5ea"; g.lineWidth = 3; g.lineCap = "round"; g.beginPath(); g.arc(0, 0, 49, -Math.PI / 2, -Math.PI / 2 + p * TAU); g.stroke(); }
  },

  scenes() {
    const box = $("#scenes"); if (!S) return;
    box.replaceChildren(...S.scenes.map((c, i) => { const b = el("button", { role: "tab", class: Song.mode === "loop" && i === Song.scene ? "on" : "", "aria-selected": Song.mode === "loop" && i === Song.scene ? "true" : "false" }, c.name); this.hold(b, () => i === Song.scene && Song.mode === "loop" ? this.sceneMenu(i) : Song.go(i), () => this.sceneMenu(i)); return b; }),
      ...(S.scenes.length < 4 ? [el("button", { class: "more", "aria-label": "New scene", onclick: () => this.addScene() }, icon("plus"))] : []));
    if (S.form.length) box.append(el("button", { class: Song.mode === "song" ? "on" : "", onclick: () => Song.setMode("song") }, "Whole song"));
    const on = $(".on", box); if (on) box.scrollLeft = on.offsetLeft - box.offsetLeft - box.clientWidth / 2 + on.offsetWidth / 2; this.shown();
  },
  /** The one you picked blinks until the bar is over and the band is there. */
  shown() { const on = $("#scenes .on"); if (!on || !Live.on) return $$("#scenes .wait").forEach(b => b.classList.remove("wait")); const m = Song.map.get(Live.shown), here = !m || (m.mode === Song.mode && (m.mode === "song" || m.scene === Song.now.id)); on.classList.toggle("wait", !here); if (!here) on.scrollIntoView({ inline: "center", block: "nearest", behavior: "smooth" }); },
  addScene() { const n = "ABCDEFGHIJKLMNOP"[S.scenes.length] || "New"; if (S.scenes.length >= 12) return this.say("Twelve is as many as there can be"); Song.change("New scene", s => { const c = structuredClone(Song.now); c.id = uid(); c.name = "Part " + n; s.scenes.splice(Song.scene + 1, 0, c); }, { all: false }); Song.go(Song.scene + 1); this.say("A copy to change as you like"); },
  sceneMenu(i) {
    const c = S.scenes[i];
    this.menu(c.name, [
      ["pen", "Rename", () => this.ask("Name this part", c.name, v => Song.change("Rename", () => { c.name = v; }, { all: true }))],
      ["magic", "New ideas for everyone", () => { Song.go(i); this.newIdeas(); }],
      ["copy", "Copy it", () => { Song.scene = i; this.addScene(); }],
      S.scenes.length > 1 && ["bin", "Remove it", () => { Song.change("Remove " + c.name, s => { s.scenes = s.scenes.filter(x => x.id !== c.id); s.form = s.form.filter(b => b.scene !== c.id); Song.scene = Math.max(0, Math.min(Song.scene, s.scenes.length - 1)); }, { all: true }); this.scenes(); }, "bad"],
    ]);
  },
  newIdeas() { Song.change("New ideas", s => { for (const t of s.tracks) if (Song.now.parts[t.id]?.notes.length) Song.now.parts[t.id] = idea(s, Song.now, t); }); Stage.players.forEach((p, i) => setTimeout(() => p.whirl(), i * 60)); this.sheet?.redo?.(); buzz(20); },

  // ── the sheet ────────────────────────────────────────────────────────────
  get wide() { return innerWidth > innerHeight && innerHeight <= 620; },
  open(name, build, { strip = .27, aim = null, color } = {}) {
    const box = $("#sheet"), was = !box.hidden; this.close(true); const page = $("#page"), high = this.wide ? 0 : Math.max(150, Math.min(260, innerHeight * strip));
    box.style.setProperty("--strip", high + "px"); document.body.style.setProperty("--c", color || "#ff8a3d"); page.replaceChildren(); box.hidden = false; document.body.classList.add("sheeted");
    this.sheet = { name }; Stage.strip = high || innerHeight; Stage.side = this.wide ? innerWidth * .36 : 0; Stage.aim = aim; Stage.place(); this.sheet = Object.assign(this.sheet, build(page) || {});
    if (!was) { this.slide(1, 0); arrive($$("#page > *:not(.fill):not(.scroll)"), { y: 26, gap: 45 }); } else { box.style.transform = "none"; page.animate?.([{ opacity: 0, transform: "translateY(18px)" }, { opacity: 1, transform: "none" }], { duration: 260, easing: "cubic-bezier(.2,.9,.2,1)" }); }
  },
  slide(from, to, done) { const box = $("#sheet"), ax = this.wide ? "X" : "Y"; box.style.transform = `translate${ax}(${to * 100}%)`; const a = box.animate([{ transform: `translate${ax}(${from * 100}%)` }, { transform: `translate${ax}(${to * 100}%)` }], { duration: calm.matches ? 1 : to ? 260 : 620, easing: to ? "cubic-bezier(.5,0,.8,.4)" : getComputedStyle(document.documentElement).getPropertyValue("--soft") || "cubic-bezier(.18,1.16,.36,1)" }); if (done) a.onfinish = done; },
  close(swap = false) {
    if (!this.sheet) return; const old = this.sheet; this.sheet = null; old.bye?.(); if (swap) return;
    Stage.aim = null; Stage.strip = Stage.side = 0; Stage.place(); document.body.classList.remove("sheeted"); this.slide((this.pulled || 0), 1.05, () => { if (!this.sheet) { $("#sheet").hidden = true; $("#page").replaceChildren(); } }); this.pulled = 0; this.head();
  },
  gripping() {
    const grip = $("#grip"), box = $("#sheet"); let y0 = 0, x0 = 0, at = 0;
    grip.onpointerdown = (e) => { grip.setPointerCapture(e.pointerId); y0 = e.clientY; x0 = e.clientX; at = performance.now(); };
    grip.onpointermove = (e) => { if (!at) return; const d = this.wide ? e.clientX - x0 : e.clientY - y0; box.style.transform = `translate${this.wide ? "X" : "Y"}(${d < 0 ? d * .15 : d}px)`; };
    grip.onpointerup = grip.onpointercancel = (e) => { if (!at) return; const d = this.wide ? e.clientX - x0 : e.clientY - y0, size = this.wide ? box.offsetWidth : box.offsetHeight, quick = d / (performance.now() - at) > .5; at = 0; this.pulled = Math.max(0, d / size); if (d > size * .28 || (quick && d > 30) || Math.abs(d) < 5) this.close(); else { this.slide(this.pulled, 0); this.pulled = 0; } };
  },
  head2(title, small, ...more) { return el("div", { class: "head" }, el("h2", {}, title, small ? el("small", {}, small) : null), ...more, el("button", { class: "round", "aria-label": "Close", onclick: () => this.close() }, icon("down"))); },
  seg(names, on, pick) {
    const puck = el("i"), box = el("div", { class: "seg", role: "tablist" }, puck, names.map((n, i) => el("button", { role: "tab", onclick: () => { const was = $$("button", box).findIndex(b => b.classList.contains("on")); set(i); buzz(6); pick(i); const page = box.nextElementSibling; if (page && i !== was) { const kids = page.children.length === 1 && page.children[0].children.length > 1 ? page.children[0].children : page.children; arrive(kids, { x: i > was ? 46 : -46, y: 0 }); } } }, n)));
    const set = (i) => { $$("button", box).forEach((b, k) => { b.classList.toggle("on", k === i); b.setAttribute("aria-selected", k === i); }); const b = $$("button", box)[i]; puck.style.width = b.offsetWidth + "px"; puck.style.transform = `translateX(${b.offsetLeft}px)`; }; new ResizeObserver(() => { const i = $$("button", box).findIndex(b => b.classList.contains("on")); set(i < 0 ? on : i); }).observe(box); return box;
  },
  /** Back: whatever is on top goes first. false: nothing was open. */
  goBack() { if (!$("#menu").hidden) return this.shut(), true; if (this.sheet) return this.close(), true; if (!$("#start").hidden && S?.tracks.length) return Start.hide(), true; if ($("#start").hidden) return Start.show(), true; return false; },

  // ── menus ────────────────────────────────────────────────────────────────
  card(title, ...kids) {
    const m = $("#menu"), card = el("div", { class: "card", role: "dialog", "aria-label": title }, el("h2", {}, title), ...kids); m.replaceChildren(card); m.hidden = false; m.onclick = (e) => { if (e.target === m) this.shut(); };
    m.animate([{ background: "#0000" }, { background: "#000a" }], 200); card.animate([{ transform: "translateY(100%)" }, { transform: "none" }], { duration: calm.matches ? 1 : 460, easing: "cubic-bezier(.18,1.16,.36,1)" }); return card;
  },
  menu(title, items) { return this.card(title, ...items.filter(Boolean).map(([ic, name, fn, kind = ""]) => el("button", { class: "item " + kind, onclick: () => { this.shut(); buzz(8); fn(); } }, icon(ic), name))); },
  shut() { const m = $("#menu"); if (m.hidden) return; const c = $(".card", m); m.onclick = null; c.animate([{ transform: "none" }, { transform: "translateY(100%)" }], { duration: 170, easing: "ease-in", fill: "forwards" }).onfinish = () => { if ($(".card", m) === c) m.hidden = true; }; },
  ask(title, value, fn) { const input = el("input", { value, maxlength: 60, enterkeyhint: "done" }), go = () => { const v = input.value.trim(); this.shut(); if (v) fn(v); }; input.onkeydown = (e) => { if (e.key === "Enter") go(); }; this.card(title, input, el("button", { class: "wide hot", onclick: go }, "Done")); setTimeout(() => { input.focus(); input.select(); }, 80); },
  rename() { this.ask("Name your song", S.name, v => Song.change("Rename", s => { s.name = v; })); },
  /** Tap does one thing, holding does another. */
  hold(node, tap, long) { let t = 0, x = 0; node.addEventListener("pointerdown", (e) => { x = e.clientX; t = setTimeout(() => { t = -1; buzz(18); long(); }, 420); }); node.addEventListener("pointermove", (e) => { if (Math.abs(e.clientX - x) > 9 && t > 0) clearTimeout(t), t = 0; }); node.addEventListener("pointerup", () => { if (t > 0) clearTimeout(t); }); node.addEventListener("pointercancel", () => { clearTimeout(t); }); node.onclick = () => { if (t !== -1) tap(); t = 0; }; node.oncontextmenu = (e) => e.preventDefault(); },

  // ── a knob ───────────────────────────────────────────────────────────────
  knob(name, get, set, { color = "var(--c)", mark } = {}) {
    const dot = (v) => { const a = (-225 + v * 270) * Math.PI / 180; return [34 + Math.cos(a) * 30, 34 + Math.sin(a) * 30]; }, arc = (v) => { const [x, y] = dot(v), [x0, y0] = dot(0); return `M${x0} ${y0}A30 30 0 ${v > .667 ? 1 : 0} 1 ${x} ${y}`; };
    const node = el("div", { class: "knob", role: "slider", "aria-label": name, tabindex: 0 }), pic = document.createElement("div"), label = el("b", {}, name); node.append(pic, label);
    pic.innerHTML = `<svg viewBox="0 0 68 68"><defs><radialGradient id="kg" cx=".38" cy=".3" r=".8"><stop offset="0" stop-color="#5a5246"/><stop offset=".7" stop-color="#1f1b16"/></radialGradient></defs><path d="${arc(1)}" stroke="#2a2620" stroke-width="5"/><path class="v" stroke-width="5" style="stroke:${color}"/><circle cx="34" cy="34" r="22" fill="url(#kg)" stroke="none"/><path class="n" stroke-width="4" style="stroke:${color}"/></svg>`;
    let v = 0, shown = 0, speed = 0, held = null, run = 0; const line = $(".v", pic), hand = $(".n", pic);
    const paint = () => { line.setAttribute("d", arc(clamp(shown, .001, 1))); const a = (-225 + shown * 270) * Math.PI / 180; hand.setAttribute("d", `M${34 + Math.cos(a) * 11} ${34 + Math.sin(a) * 11}L${34 + Math.cos(a) * 18} ${34 + Math.sin(a) * 18}`); };
    const go = () => { speed += ((v - shown) * .22 - speed * .34); shown += speed; paint(); run = Math.abs(v - shown) + Math.abs(speed) > .001 ? requestAnimationFrame(go) : (shown = v, paint(), 0); };
    node.show = (to) => { v = clamp(to); node.setAttribute("aria-valuenow", Math.round(v * 100)); if (!run) run = requestAnimationFrame(go); }; const tell = () => { if (mark) label.textContent = mark(v); };
    const move = (to, first) => { v = clamp(to); node.show(v); set(v, first); tell(); };
    node.onpointerdown = (e) => { node.setPointerCapture(e.pointerId); held = { y: e.clientY, x: e.clientX, v, first: true, at: performance.now() }; node.classList.add("held"); tell(); };
    node.onpointermove = (e) => { if (!held) return; const d = (held.y - e.clientY + (e.clientX - held.x) * .6) / 190; if (Math.abs(d) < .012 && held.first) return; const to = clamp(held.v + d); if ((to === 0 || to === 1) && v !== to) buzz(9); move(to, held.first); held.first = false; };
    node.onpointerup = node.onpointercancel = () => { if (!held) return; node.classList.remove("held"); label.textContent = name; held = null; };
    node.onkeydown = (e) => { const d = { ArrowUp: .05, ArrowRight: .05, ArrowDown: -.05, ArrowLeft: -.05 }[e.key]; if (d) move(v + d, true); }; shown = v = clamp(get()); node.show(v); paint(); return node;
  },
  slider(name, v, set, text = x => Math.round(x * 100) + "%") {
    const fill = el("i"), b = el("b", {}, text(v)), node = el("div", { class: "slide", role: "slider", "aria-label": name, tabindex: 0 }, fill, el("span", {}, name), b); let held = null;
    const show = (x) => { v = clamp(x); fill.style.transform = `scaleX(${v})`; b.textContent = text(v); node.setAttribute("aria-valuenow", Math.round(v * 100)); }; show(v); node.show = show;
    node.onpointerdown = (e) => { held = { x: e.clientX, y: e.clientY, v, on: false, id: e.pointerId }; };
    node.onpointermove = (e) => { if (!held) return; const d = e.clientX - held.x; if (!held.on) { if (Math.abs(d) < 7) return; held.on = true; node.setPointerCapture(held.id); held.x = e.clientX; set(v, true); return; } show(held.v + d / node.clientWidth); set(v, false); };
    node.onpointerup = node.onpointercancel = () => { held = null; }; node.onkeydown = (e) => { const d = { ArrowRight: .05, ArrowLeft: -.05 }[e.key]; if (d) { show(v + d); set(v, true); } }; return node;
  },

  // ── your finger on the stage ─────────────────────────────────────────────
  fingers() {
    const cv = $("#stage"); let f = null;
    cv.onpointerdown = (e) => {
      if (f) return; cv.setPointerCapture(e.pointerId); this.hush(); const x = e.clientX, y = e.clientY, p = Stage.at(x, y); Stage.finger = { x, y }; const plus = Stage.plus;
      f = { id: e.pointerId, x, y, p, plus: !Stage.aim && Math.hypot(x - plus.x, y - (plus.y - 25)) < 34 };
      if (p && !Stage.aim) { p.poke(); buzz(7); f.vol = p.t.vol; f.timer = setTimeout(() => { if (f && !f.moved) { const who = f.p; f = null; Stage.finger = null; buzz(22); this.playerMenu(who.t); } }, 480); }
    };
    cv.onpointermove = (e) => {
      if (!f || e.pointerId !== f.id) return; Stage.finger = { x: e.clientX, y: e.clientY }; const dx = e.clientX - f.x, dy = e.clientY - f.y;
      if (!f.p || Stage.aim) return; if (!f.moved && Math.hypot(dx, dy) < 10) return;
      if (!f.moved) { f.moved = true; clearTimeout(f.timer); f.p.held = true; f.first = true; f.x0 = f.p.x; }
      const vol = clamp(f.vol - dy / 260, .05, 1); f.p.up = Math.max(0, Math.min(90, -dy * .5)); f.p.pull = clamp(dx / 200, -.5, .5); f.p.x = f.x0 + clamp(dx * .3, -40, 40);
      if (vol !== f.p.t.vol) { if (f.first) Song.change("Volume", () => {}, { join: "vol" + f.p.t.id + f.id + e.timeStamp }); f.first = false; if (vol === 1 || vol === .05) buzz(10); f.p.t.vol = vol; Song.mix(f.p.t); this.tag(f.p, `${Math.round(vol * 100)}%`); }
    };
    const up = (e) => {
      if (!f || e.pointerId !== f.id) return; clearTimeout(f.timer); Stage.finger = null; const { p, moved, plus } = f; f = null; if (p) { p.held = false; p.pull = 0; if (moved) { p.air = true; p.vup = 0; Song.later(); this.untag(); } }
      if (e.type === "pointercancel" || moved) return; if (Stage.aim) { if (p && p !== Stage.aim) this.edit(p.t); else if (p) p.poke(), buzz(8); return; } if (p && this.sheet?.name === "jam") { this.mute(p.t); buzz(12); } else if (p) this.edit(p.t); else if (plus) this.addPlayer();
    };
    cv.onpointerup = cv.onpointercancel = up;
  },
  tag(p, text) { let b = $("#says .tag"); if (!b) { b = el("div", { class: "bubble tag" }); $("#says").append(b); } b.textContent = text; b.style.left = p.x + "px"; b.style.top = p.y - p.up - p.home.s * 2.5 + "px"; }, untag() { $("#says .tag")?.remove(); },
  /** Somebody in the band says how it works, once. */
  tell(key, track, text) { if (Prefs.seen[key]) return; const p = Stage.player(track); if (!p || this.sheet || !$("#start").hidden) return; Prefs.seen[key] = 1; keepPrefs(); this.hush(); const b = el("div", { class: "bubble" }, text); b.style.left = clamp(p.home.x, 110, innerWidth - 110) + "px"; b.style.top = p.home.y - p.home.s * 2.55 + "px"; $("#says").append(b); p.wide = .7; p.vsq += 4; this.bubbleAt = setTimeout(() => this.hush(), 6500); },
  hush() { clearTimeout(this.bubbleAt); $$("#says .bubble:not(.tag)").forEach(b => { b.classList.add("bye"); setTimeout(() => b.remove(), 230); }); },
  playerMenu(t) {
    this.menu(t.name + ", " + presetOf(t).name, [
      ["mute", t.mute ? "Wake up" : "Go to sleep", () => this.mute(t)],
      ["solo", S.solo === t.id ? "Everybody again" : "Only this one", () => { Song.change("Solo", s => { s.solo = s.solo === t.id ? "" : t.id; }); Song.mixAll(); }],
      ["dice", "New idea", () => this.roll(t)], ["wave", "Another sound", () => this.edit(t, 2)],
      S.tracks.length < 12 && ["copy", "A twin", () => { Song.change("Twin", s => { const n = { ...structuredClone(t), id: uid(), slot: Song.freeSlot(), fruit: SPARE.find(f => !s.tracks.some(x => x.fruit === f)) || t.fruit }; s.tracks.push(n); for (const c of s.scenes) if (c.parts[t.id]) c.parts[n.id] = structuredClone(c.parts[t.id]); }, { all: true }); Stage.bring(S.tracks); }],
      ["bin", "Leave the band", () => { Song.change(t.name + " left", s => { s.tracks = s.tracks.filter(x => x.id !== t.id); for (const c of s.scenes) delete c.parts[t.id]; if (s.solo === t.id) s.solo = ""; }, { all: true }); Stage.bring(S.tracks); }, "bad"],
    ]);
  },
  mute(t) { Song.change(t.mute ? "Wake up" : "Sleep", () => { t.mute = !t.mute; }); Song.mix(t); const p = Stage.player(t); if (p && !t.mute) p.poke(); },
  roll(t) { const p = Stage.player(t); p?.whirl(); buzz(16); Song.change("New idea for " + t.name, s => { Song.now.parts[t.id] = idea(s, Song.now, t); }); if (!Live.want) Song.play(); this.sheet?.redo?.(); },
  addPlayer() {
    const roles = Object.keys(PARTS), join = (role) => { this.shut(); const t = Song.add(role); if (!t) return this.say("The stage is full: twelve is the most"); Song.change("New " + t.name, s => { s.tracks.push(t); s.scenes.forEach(c => { if (c === Song.now || c.name !== "Break") c.parts[t.id] = idea(s, c, t); }); }, { all: true }); Stage.bring(S.tracks); buzz(20); if (!Live.want) Song.play(); };
    this.card("Who joins the band?", el("div", { class: "joins" }, roles.map(r => { const cv = el("canvas"); portrait(cv, { role: r, fruit: PARTS[r].fruit, vol: .6 }, { size: 74, mood: "sing", tempo: S.tempo > 130 ? S.tempo / 2 : S.tempo }); return el("button", { onclick: () => join(r) }, cv, PARTS[r].name); })));
  },
};
