/* The song, and everything between it and the sound: what a track is, undo, saving, and the way to
   the engine. On the phone `Flang` is Java (Bridge.java); in a browser it is tools/mobile_dev.py. */
"use strict";
const $ = (q, at = document) => at.querySelector(q), $$ = (q, at = document) => [...at.querySelectorAll(q)];
function el(tag, props = {}, ...kids) {
  const n = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) { if (v == null || v === false) continue; if (k.startsWith("on")) n[k] = v; else if (k === "class") n.className = v; else if (k === "style") n.style.cssText = v; else n.setAttribute(k, v === true ? "" : v); }
  n.append(...kids.flat().filter(x => x != null && x !== false)); return n;
}
const icon = (d, extra = "") => { const s = document.createElement("span"); s.className = "ic " + extra; s.innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true">${ICONS[d] || d}</svg>`; return s; };

// ── the way to the engine ──────────────────────────────────────────────────
const Host = window.Flang ? {
  real: true, call: (name, ...a) => Flang[name](...a), frame: () => Flang.frame(),
} : {
  real: false, last: "", wait: [], queue: Promise.resolve(),
  ask(name, a) { const x = new XMLHttpRequest(); x.open("POST", "/call", false); x.send(JSON.stringify([name, ...a])); return x.responseText; },
  call(name, ...a) {
    if (["catalog", "knobs", "read", "text", "give"].includes(name)) return this.ask(name, a);
    this.wait.push([name, ...a]); if (this.wait.length === 1) setTimeout(() => { const all = this.wait; this.wait = []; this.queue = this.queue.then(() => fetch("/call", { method: "POST", body: JSON.stringify(["many", ...all]) })).catch(() => {}); });
    return name === "tap" ? Live.beat : "";
  },
  frame() { if (!this.busy) { this.busy = true; fetch("/call", { method: "POST", body: '["frame"]' }).then(r => r.text()).then(t => { this.last = t; this.busy = false; }).catch(() => { this.busy = false; }); } return this.last; },
};
const buzz = (ms = 8) => { if (Prefs.buzz && Host.real) Flang.buzz(ms); };
window.buzz = buzz;
const Prefs = Object.assign({ buzz: 1, seen: {}, low: 0 }, JSON.parse(localStorage.getItem("prefs") || "{}"));
const keepPrefs = () => localStorage.setItem("prefs", JSON.stringify(Prefs));

let CATALOG = [], PLUG = {}, LEVELS = {}, SONGS = [], GENRES = [], GENRE = {};
async function loadAll() {
  const [songs, levels] = await Promise.all(["songs.json", "levels.json"].map(f => fetch(f).then(r => r.json())));
  SONGS = songs.songs; GENRES = songs.genres; GENRES.forEach(g => GENRE[g.id] = g); LEVELS = levels;
  CATALOG = JSON.parse(Host.call("catalog"));
  for (const p of CATALOG) { let group = ""; p.presets = p.presets.map((x, n) => { if (Array.isArray(x)) [group, x] = x; return { n, group, name: x }; }); p.colors = p.look.split(" ").map(c => "#" + c); PLUG[p.i] = p; }
}
const trim = (p, n) => 10 ** ((-22 + (LEVELS[p]?.[n] ?? 220) / 10) / 20);
const presetOf = (t) => PLUG[t.p]?.presets[t.n] || { name: "?", group: "" };

// ── the song ───────────────────────────────────────────────────────────────
let S = null;
const uid = () => Math.random().toString(36).slice(2, 9);
const Song = {
  back: [], ahead: [], id: 0, map: new Map(), scene: 0, mode: "loop", dirty: 0,
  fresh(genre = "house") {
    const g = GENRE[genre];
    return { v: 1, id: uid(), name: "New song", genre, tempo: g.tempo, root: 9, mode: g.scale, swing: g.swing, finish: 0, push: .22, master: .8, tracks: [], scenes: [{ id: uid(), name: "Main", parts: {} }], form: [], at: Date.now() };
  },
  /** One of FruityLang's own songs, to begin with. */
  from(x) {
    const s = { ...this.fresh(x.genre), name: x.name, tempo: x.tempo, root: x.root, mode: x.mode, swing: x.swing, finish: x.finish, push: x.push, about: x.about };
    s.tracks = x.tracks.map((t, slot) => ({ id: uid(), slot, role: t.role, fruit: PARTS[t.role].fruit, name: PARTS[t.role].name, p: t.p, n: t.n, k: {}, vol: t.vol, pan: t.pan, rev: t.rev, echo: t.echo, pump: t.pump, fx: t.fx || null, mute: false }));
    const id = Object.fromEntries(s.tracks.map(t => [t.role, t.id]));
    s.scenes = x.scenes.map(c => ({ id: uid(), name: c.name, parts: Object.fromEntries(Object.entries(c.parts).filter(([r]) => id[r]).map(([r, p]) => [id[r], structuredClone(p)])) }));
    s.fill = structuredClone(x.fill); s.form = x.form.map(b => ({ id: uid(), name: b.name, scene: s.scenes[b.scene].id, bars: b.bars, off: b.off.map(r => id[r]).filter(Boolean), fill: b.fill }));
    return s;
  },
  open(s, { show = false } = {}) {
    S = s; this.back = []; this.ahead = []; this.scene = 0; this.mode = "loop"; this.map.clear(); this.push(); Stage.bring(S.tracks, show); UI.all();
  },
  get now() { return S.scenes[this.scene] || S.scenes[0]; },
  part(t, make = false) { const sc = this.now; if (!sc.parts[t.id] && make) sc.parts[t.id] = { bars: t.role === "drums" ? 2 : 4, notes: [] }; return sc.parts[t.id]; },

  /** Change something. The way back is kept, it is saved, and the engine hears of it. */
  change(what, fn, { when = 0, all = false, join = "" } = {}) {
    if (!join || join !== this.joined) { this.back.push([JSON.stringify(S), what]); if (this.back.length > 80) this.back.shift(); }
    this.joined = join; this.ahead = []; fn(S); this.after(all, when);
  },
  after(all, when = 0) { S.at = Date.now(); all ? this.push() : this.line(when); this.later(); UI.changed(all); },
  undo(way = -1) {
    const from = way < 0 ? this.back : this.ahead, to = way < 0 ? this.ahead : this.back, one = from.pop(); if (!one) return UI.say(way < 0 ? "That was the first step" : "Nothing to bring back");
    to.push([JSON.stringify(S), one[1]]); this.joined = ""; S = JSON.parse(one[0]); this.scene = Math.min(this.scene, S.scenes.length - 1); this.push(); Stage.bring(S.tracks); this.later(); UI.all(); UI.say((way < 0 ? "Took back: " : "Again: ") + one[1]);
  },
  later() { clearTimeout(this.timer); this.timer = setTimeout(() => this.save(), 700); },
  save() { clearTimeout(this.timer); if (!S || (!S.tracks.length && !S.kept)) return; S.kept = 1; const s = JSON.stringify(S); if (Host.real) Flang.save(S.id, s); else localStorage.setItem("song:" + S.id, s); localStorage.setItem("last", S.id); },
  list() {
    const all = Host.real ? JSON.parse(Flang.list()) : Object.keys(localStorage).filter(k => k.startsWith("song:")).map(k => localStorage[k]);
    return all.map(x => { try { return typeof x === "string" ? JSON.parse(x) : x; } catch { return null; } }).filter(x => x?.tracks && x?.scenes).sort((a, b) => b.at - a.at);
  },
  remove(id) { Host.real ? Flang.remove(id) : localStorage.removeItem("song:" + id); },

  // to the engine
  push() {
    Host.call("set", 0, S.tempo); Host.call("set", 6, S.finish); Host.call("set", 7, S.push); Host.call("set", 1, S.master);
    for (let i = 0; i < 12; i++) { const t = S.tracks.find(t => t.slot === i); t ? (this.sound(t), this.effect(t)) : Host.call("clear", i); }
    this.line();
  },
  sound(t) { Host.call("sound", t.slot, t.p, t.n, Object.entries(t.k || {}).map(([k, v]) => `${k}=${v}`).join(" ")); this.mix(t); },
  effect(t) { t.fx ? Host.call("effect", t.slot, t.fx[0], t.fx[1]) : Host.call("effect", t.slot, -1, 0); Host.call("mix", t.slot, 5, t.fx ? t.fx[2] : 1); if (t.fx?.[3]) { const ks = (UI.defs ||= {})[t.fx[0]] ||= JSON.parse(Host.call("knobs", t.fx[0])); for (const k of ks) if (k.id in t.fx[3]) Host.call("turn", t.slot, 1, k.i, t.fx[3][k.id]); } },
  mix(t) {
    const quiet = t.mute || (S.solo && S.solo !== t.id);
    [2 * t.vol ** 2 * trim(t.p, t.n), t.pan, t.rev, t.echo, t.pump].forEach((v, i) => Host.call("mix", t.slot, i, v)); Host.call("mix", t.slot, 6, quiet ? 1 : 0); Host.call("mix", t.slot, 7, t.role === "drums" ? 1 : 0);
  },
  mixAll() { S.tracks.forEach(t => this.mix(t)); },
  /** Notes in the order they sound, the odd 16ths a little late when the song swings. */
  lay(out, t, part, from, bars, last) {
    if (!part?.notes.length) return; const long = part.bars * 16, end = bars * 16, sw = S.swing || 0;
    for (let r = 0; r < end; r += long) for (const [a, b, k, v] of part.notes) { const at = r + a; if (a >= long || at >= end) continue; if (last && at >= end - 16) continue; out.push(`${r2(from + at + (Math.round(at * 100) / 100 % 2 === 1 ? sw : 0))},${r2(Math.min(b, end - at + .01))},${k},${v | 0}`); }
    if (last) for (const [a, b, k, v] of last.notes) out.push(`${r2(from + end - 16 + a + (a % 2 === 1 ? sw : 0))},${b},${k},${v | 0}`);
  },
  bars(sc) { return Math.max(1, ...S.tracks.map(t => sc.parts[t.id]?.notes.length ? sc.parts[t.id].bars : 1)); },
  length() { return S.form.reduce((a, b) => a + b.bars, 0); },
  text(mode, sc = this.now, loop = 1, form = S.form) {
    const id = ++this.id, rows = new Map(S.tracks.map(t => [t.slot, []])); let bars = 0;
    if (mode === "song") { for (const b of form) { const x = S.scenes.find(c => c.id === b.scene); if (x) for (const t of S.tracks) if (!b.off.includes(t.id)) this.lay(rows.get(t.slot), t, x.parts[t.id], bars * 16, b.bars, b.fill && t.role === "drums" && x.parts[t.id]?.notes.length ? S.fill : null); bars += b.bars; } }
    else { bars = this.bars(sc); for (const t of S.tracks) this.lay(rows.get(t.slot), t, sc.parts[t.id], 0, bars); }
    this.map.set(id, { mode, scene: sc?.id }); if (this.map.size > 40) this.map.delete(this.map.keys().next().value);
    return `${Math.max(bars, 1) * 4} ${loop} ${id}` + [...rows].map(([slot, n]) => n.length ? `\n${slot} ${n.join(" ")}` : "").join("");
  },
  line(when = 0, from = -1) { Host.call("timeline", this.text(this.mode), when, from); },
  play(from) { Host.call("play", from ?? (this.mode === "song" ? Live.rest || 0 : 0)); Live.want = true; UI.playing(true); },
  stop() { if (this.mode === "song") Live.rest = Math.floor(Live.beat / 4) * 4; Host.call("stop"); Live.want = false; UI.playing(false); },
  toggle() { Live.want ? this.stop() : this.play(); },
  /** Another scene: at the next bar while it plays, so it is always in time. */
  go(i) { this.scene = i; this.mode = "loop"; this.line(Live.on ? 1 : 0, 0); UI.scenes(); UI.sheet?.scene?.(); buzz(8); },
  setMode(mode) { if (mode === this.mode) return; this.mode = mode; Live.rest = 0; this.line(Live.on ? 1 : 0, 0); UI.scenes(); },
  freeSlot() { for (let i = 0; i < 12; i++) if (!S.tracks.some(t => t.slot === i)) return i; return -1; },
  add(role, fruit) {
    const slot = this.freeSlot(); if (slot < 0) return null; const same = SONGS.filter(x => x.genre === S.genre), x = pick(same.length ? same : SONGS), like = x.tracks.find(t => t.role === role) || SONGS.map(y => y.tracks.find(t => t.role === role)).find(Boolean);
    return { id: uid(), slot, role, fruit: fruit || (S.tracks.some(t => t.fruit === PARTS[role].fruit) ? SPARE.find(f => !S.tracks.some(t => t.fruit === f)) || PARTS[role].fruit : PARTS[role].fruit), name: PARTS[role].name, p: like.p, n: like.n, k: {}, vol: like.vol, pan: like.pan, rev: like.rev, echo: like.echo, pump: like.pump, fx: like.fx || null, mute: false };
  },
};

// ── what is sounding right now ─────────────────────────────────────────────
const Live = {
  beat: 0, on: false, want: false, load: 0, late: 0, shown: 0, peaks: [0, 0], rest: 0, tracks: [], cracks: 0, watchers: new Set(),
  frame(now) {
    const s = Host.frame(); if (!s) return;
    const v = s.split(",").map(Number), late = v[5]; let beat = v[0] - late * (S?.tempo || 120) / 60;
    if (!Host.real && this.on) { if (v[0] !== this.raw) this.raw = v[0], this.rawAt = now; beat = v[0] + Math.min(.1, (now - this.rawAt) / 1000) * (S?.tempo || 120) / 60; }
    if (beat < 0) beat = 0;
    // a phone that can't make the sound in time makes it a little simpler from then on
    if (Host.real && !Prefs.light && v[1]) { this.hot = (this.hot || 0) + (v[2] > .8 ? 1 : -2); if (this.hot < 0) this.hot = 0; if (this.hot > 180) { Prefs.light = 1; keepPrefs(); Host.call("light", 1); } }
    this.on = !!v[1]; this.load = v[2]; this.peaks = [v[3], v[4]]; this.late = late; this.beat = beat; this.cracks = v[8];
    if (v[6] !== this.shown) { this.shown = v[6]; UI.shown?.(); }
    if (v[7] && this.want) { this.want = false; this.rest = 0; UI.playing(false); }
    Stage.beat = beat; Stage.playing = this.on; Stage.tempo = S?.tempo;
    for (const p of Stage.players) {
      const i = 9 + p.t.slot * 3, hits = v[i + 1], key = v[i + 2]; p.level = v[i] || 0; p.silent = !!(S?.solo && S.solo !== p.t.id);
      if (p.seen >= 0 && hits !== p.seen) { p.hit(clamp(.35 + p.level * 2.2, .35, 1), key); if (p.t.role === "drums" && key % 12 === 0) p.kicked = true; } p.seen = hits;
    }
    for (const f of this.watchers) f(now);
  },
};
