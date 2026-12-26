/* The first screen, and waking everything up. */
"use strict";
const VERSION = "1.0.1", SITE = "https://raidor2050.github.io/FruityLang/";
const HUES = { trap: "#ff5f6e", drill: "#8b7dff", house: "#ff8a3d", trance: "#5fd0ff", techno: "#c3baaa", dnb: "#a6f04f", lofi: "#ffb36b", boombap: "#ffd84a", futurebass: "#ff7ad9", synthwave: "#d36bff", reggaeton: "#4ff0b8", afrobeats: "#ffc04a", amapiano: "#c9e265", garage: "#4fb8ff", jersey: "#ff9ec4", phonk: "#b04fff", afrohouse: "#e8874f", rnb: "#ff6f9f", disco: "#ffe36b", dubstep: "#6ff08a", cinematic: "#9fb4ff" };
const FACE = { trap: "plum", drill: "grapes", house: "orange", trance: "blueberry", techno: "coconut", dnb: "pear", lofi: "peach", boombap: "lemon", futurebass: "strawberry", synthwave: "plum", reggaeton: "melon", afrobeats: "orange", amapiano: "kiwi", garage: "blueberry", jersey: "peach", phonk: "grapes", afrohouse: "coconut", rnb: "strawberry", disco: "lemon", dubstep: "melon", cinematic: "cherry" };

const Start = {
  show() {
    if (Live.want) Song.stop(); if (S) Song.save(); UI.close(); UI.hush(); const box = $("#start"), hi = S ? "What's next?" : "Pick a fruit, start a band", mine = Song.list(); Stage.hidden = true; box.hidden = false; box.scrollTop = 0;
    const title = el("h1", { "aria-label": hi }, hi.split(" ").flatMap((w, i) => [el("span", { "aria-hidden": "true" }, w), " "]));
    box.replaceChildren(title, el("div", { class: "top" }, el("button", { class: "wide hot", onclick: () => this.go(pick(SONGS)) }, icon("dice"), "Surprise me"), el("button", { class: "wide", onclick: () => this.empty() }, "Empty stage")), mine.length ? el("h3", {}, "Your songs") : "", mine.length ? el("div", { class: "mine" }, this.rows(mine.slice(0, 3), mine)) : "", el("h3", {}, mine.length ? "Start something new" : "What do you feel like?"),
      el("div", { class: "genres" }, GENRES.map(g => { const cv = el("canvas"), b = el("button", { class: "genre", style: `--g:${HUES[g.id] || "#ff8a3d"}`, onclick: () => { const some = SONGS.filter(x => x.genre === g.id && x.name !== S?.name); this.go(pick(some)); } }, cv, el("b", { class: g.name.length > 11 ? "long" : "" }, g.name), el("small", {}, `${g.tempo} bpm`)); portrait(cv, { role: "chords", fruit: FACE[g.id] || "orange", vol: .6 }, { size: 88, mood: "sing", tempo: g.tempo > 130 ? g.tempo / 2 : g.tempo }); return b; })),
      el("p", { class: "fine" }, `FruityLang ${VERSION} for Android. Your songs are kept on this phone. `, el("button", { onclick: () => this.about() }, "About and licences")));
    if (!calm.matches) { $$("span", title).forEach((s, i) => s.animate([{ transform: "translateY(60px) scale(1.2,.6)", opacity: 0 }, { transform: "translateY(-10px) scale(.94,1.1)", opacity: 1, offset: .55 }, { transform: "translateY(3px) scale(1.04,.95)", offset: .78 }, { transform: "none", opacity: 1 }], { duration: 680, delay: i * 70, easing: "ease-out", fill: "backwards" })); $$(".genre", box).slice(0, 10).forEach((s, i) => s.animate([{ transform: "scale(.4)", opacity: 0 }, { transform: "scale(1.05)", opacity: 1, offset: .6 }, { transform: "none", opacity: 1 }], { duration: 460, delay: 120 + i * 40, easing: "ease-out", fill: "backwards" })); }
    this.iris(true); this.news();
  },
  rows(some, all) {
    const out = some.map(s => { const at = new Date(s.at), row = el("div", {}, el("button", { class: "open", onclick: () => { this.hide(); Song.open(s, { show: true }); } }, el("span", { class: "dots" }, s.tracks.slice(0, 6).map(t => el("i", { style: `--d:${colorOf(t)}` }))), el("span", { style: "min-width:0" }, el("b", {}, s.name), el("small", {}, `${GENRE[s.genre]?.name || ""}, ${at.toLocaleDateString(undefined, { day: "numeric", month: "short" })}`))), el("button", { class: "round", "aria-label": "More for " + s.name, onclick: () => UI.menu(s.name, [["copy", "Copy it", () => { const c = structuredClone(s); c.id = uid(); c.name += " copy"; c.at = Date.now(); Host.real ? Flang.save(c.id, JSON.stringify(c)) : localStorage.setItem("song:" + c.id, JSON.stringify(c)); this.show(); }], ["bin", "Delete it for good", () => UI.menu(`Delete "${s.name}"?`, [["bin", "Yes, delete it", () => { Song.remove(s.id); if (S?.id === s.id) S = null, Stage.bring([]); this.show(); }, "bad"], ["x", "Keep it", () => {}]]), "bad"]]) }, icon("more"))); return row; });
    if (all.length > some.length) out.push(el("button", { class: "wide", onclick: (e) => { e.currentTarget.parentElement.replaceChildren(...this.rows(all, all)); } }, `All ${all.length} songs`)); return out;
  },
  /** The stage opens where you touched, like the end of an old cartoon, the other way round. */
  hide() { Stage.hidden = false; this.iris(false); },
  iris(open) {
    const box = $("#start"), ring = $("#iris"), was = this.eye; this.eye = null; was?.forEach(a => a.cancel()); box.style.pointerEvents = open ? "" : "none";
    const over = () => { this.eye = null; ring.hidden = true; if (!open) { box.hidden = true; box.replaceChildren(); } };
    if (calm.matches || (open && !this.shown)) { this.shown = true; return over(); }
    const { x, y } = this.touch || { x: innerWidth / 2, y: innerHeight / 2 }, far = Math.hypot(Math.max(x, innerWidth - x), Math.max(y, innerHeight - y)) + 30, c = (r) => ({ clipPath: `circle(${r}px at ${x}px ${y}px)` });
    ring.hidden = false; const go = (n, wait, extra) => n.animate(open ? [c(0), c(far + extra)] : [c(far + extra), c(0)], { duration: open ? 460 : 520, delay: wait, easing: open ? "cubic-bezier(.2,.7,.2,1)" : "cubic-bezier(.6,0,.75,.35)", fill: "both" });
    this.eye = open ? [go(ring, 0, 60), go(box, 70, 0)] : [go(box, 0, 0), go(ring, 70, 60)]; this.eye[1].onfinish = () => { const a = this.eye; over(); a?.forEach(x => x.cancel()); };
  },
  go(x) { buzz(16); $("#iris").style.background = HUES[x.genre] || "#ff8a3d"; this.hide(); if (S && S.tracks.length) Song.save(); Song.open(Song.from(x), { show: true }); setTimeout(() => { if (!Stage.hidden) Song.play(0); }, calm.matches ? 50 : 620); this.guide(); },
  empty() { buzz(10); this.hide(); Song.open(Song.fresh(pick(["house", "lofi", "futurebass", "synthwave"])), { show: true }); setTimeout(() => UI.addPlayer(), 260); },
  guide() { const one = (role) => S?.tracks.find(t => t.role === role); setTimeout(() => UI.tell("tap", one("drums") || S.tracks[0], "Tap one of us to change what we play"), 5200); setTimeout(() => UI.tell("drag", one("lead") || S.tracks[1], "Drag me up to make me louder"), 15000); setTimeout(() => UI.tell("scene", one("bass") || S.tracks[0], "Lift and Break are other parts of the song. Try them"), 26000); },
  about() { UI.card("FruityLang for Android", el("p", { style: "margin:0 4px" }, `Version ${VERSION}. Every sound is made on this phone, by the same instruments as FruityLang for Windows.`), el("p", { style: "margin:0 4px" }, "Fonts: Anybody and Sofia Sans, under the SIL Open Font License."), el("button", { class: "item", onclick: () => fetch("OFL.txt").then(r => r.text()).then(t => UI.card("Font licence", el("p", { style: "white-space:pre-wrap;font-size:13px;margin:0 4px" }, t))) }, icon("note"), "Read the font licence"), el("button", { class: "item", onclick: () => Host.call("open", SITE) }, icon("pc"), "FruityLang for Windows")); },
  /** Once a day: is there a newer one? */
  async news() { if (!Host.real) return; const day = new Date().toDateString(); if (Prefs.day !== day) { try { const n = await (await fetch(SITE + "mobile.json", { cache: "no-store" })).json(); Prefs.day = day; Prefs.next = /^\d+\.\d+\.\d+$/.test(n.version) ? n.version : ""; keepPrefs(); } catch { return; } } const num = (v) => v.split(".").reduce((a, x) => a * 1000 + +x, 0); if (Prefs.next && num(Prefs.next) > num(VERSION) && !$("#start .new")) $("#start .top")?.after(el("button", { class: "wide new", style: "margin-bottom:8px", onclick: () => Host.call("open", SITE + "#android") }, icon("update"), `Get version ${Prefs.next}`)); },
};

// Java calls these
addEventListener("pointerdown", (e) => { Start.touch = { x: e.clientX, y: e.clientY }; }, { capture: true, passive: true });
window.back = () => UI.goBack();
window.insets = (t, b, l, r, ime = 0) => { const s = document.documentElement.style; s.setProperty("--t", t + "px"); s.setProperty("--b", b + "px"); s.setProperty("--l", l + "px"); s.setProperty("--r", r + "px"); s.setProperty("--ime", Math.max(0, ime - b) + "px"); Stage.top = t + 66; Stage.bottom = b + 184; Stage.place(); };
window.paused = () => { if (Live.want) Song.stop(); if (S) Song.save(); };
window.silenced = () => { if (Live.want) Song.stop(); };
document.addEventListener("contextmenu", e => { if (!e.target.closest("input")) e.preventDefault(); });
document.addEventListener("keydown", e => { if (e.target.closest("input")) return; if (e.code === "Space") { e.preventDefault(); if (!e.repeat && $("#start").hidden) Song.toggle(); } if (e.key === "Escape") UI.goBack(); if (e.key === "z" && (e.ctrlKey || e.metaKey)) Song.undo(e.shiftKey ? 1 : -1); });
addEventListener("resize", () => { if (UI.sheet && !$("#sheet").hidden) { const high = UI.wide ? 0 : Math.max(150, Math.min(260, innerHeight * .27)); $("#sheet").style.setProperty("--strip", high + "px"); Stage.strip = high || innerHeight; Stage.side = UI.wide ? innerWidth * .36 : 0; } });

(async () => {
  Stage.low = !!Prefs.low; Stage.start($("#stage")); await Promise.all([loadAll(), document.fonts.ready]); UI.start(); if (Prefs.light && Host.real) Host.call("light", 1); Host.call("ready"); Start.show(); window.up = true;
})().catch(e => { document.body.append(el("p", { style: "position:fixed;inset:40% 24px auto;z-index:99;text-align:center;color:#fff" }, "FruityLang could not start: " + e.message)); console.error(e); });
