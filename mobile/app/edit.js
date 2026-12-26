/* One of the band, up close: play it with your fingers, change its notes, its sound and its space. */
"use strict";
const KIT = (p, x) => p.id === "beatmaker" || /\bkit\b/i.test(x.name) || /\bkits?\b/i.test(x.group);
const LIKE = { bass: /bass|sub|808|low/i, chords: /chord|key|piano|organ|guitar|stab|pluck/i, pad: /pad|choir|string|atmos|texture|drone|swell/i, lead: /lead|bell|mallet|flute|solo|voice|brass|wind|synth/i, arp: /pluck|arp|bell|mallet|sequence|seq|key/i, counter: /lead|string|bell|brass|wind|voice|pluck/i };

Object.assign(UI, {
  edit(t, tab = this.lastTab ?? 0) {
    const p = Stage.player(t), color = p?.color || "#ff8a3d"; this.hush();
    this.open("edit", page => {
      let part = null; const title = el("h2", {}), box = el("div", { class: "fill" });
      const head = () => { const x = presetOf(t); title.replaceChildren(t.name, el("small", {}, `${PLUG[t.p]?.name || ""}, ${x.name}`)); };
      const dice = el("button", { class: "round dice", "aria-label": "New idea", onclick: () => { dice.animate([{ rotate: "0deg", scale: 1 }, { rotate: "200deg", scale: 1.3 }, { rotate: "360deg", scale: 1 }], { duration: 560, easing: "cubic-bezier(.2,1.4,.4,1)" }); this.roll(t); } }, icon("dice"));
      const show = (i) => { part?.bye?.(); tab = this.lastTab = i; box.replaceChildren(); part = [this.playTab, this.notesTab, this.soundTab, this.spaceTab][i].call(this, box, t, head) || {}; };
      page.append(el("div", { class: "head" }, title, dice, el("button", { class: "round", "aria-label": "Close", onclick: () => this.close() }, icon("down"))), this.seg(["Play", "Notes", "Sound", "Space"], tab, show), box); head(); show(tab);
      return { bye: () => part?.bye?.(), scene: () => show(tab), redo: () => { t = S.tracks.find(x => x.id === t.id); if (!t) return this.close(); head(); show(tab); }, changed: () => { head(); part?.changed?.(); } };
    }, { aim: p, color, strip: .26 });
  },

  // ── play ─────────────────────────────────────────────────────────────────
  playTab(box, t) {
    const drums = t.role === "drums", grid = el("div", { class: "pads", "aria-label": "Pads" }), down = new Map(), now = new Set(); let keys = [], names = [], oct = this.oct?.[t.id] ?? (t.role === "bass" ? -2 : t.role === "lead" || t.role === "arp" || t.role === "counter" ? 0 : -1), chords = this.asChords?.[t.id] ?? (t.role === "chords" || t.role === "pad"), rec = false, took = [];
    const build = () => {
      grid.replaceChildren(); const wide = this.wide || innerWidth > 700;
      if (drums) { const order = [11, 10, 6, 8, 9, 7, 5, 1, 4, 3, 2, 0], show = [0, 2, 3, 6, 10, 8, 5, 7, 9, 1, 4, 11]; keys = show.map(k => [36 + k]); names = show.map(k => piecesOf(t)[k]); grid.style.gridTemplateColumns = `repeat(${wide ? 6 : 3}, 1fr)`; void order; }
      else if (chords) { const set = [0, 1, 2, 3, 4, 5, 6, 7].map(n => chordOf(S, n, GENRE[S.genre]?.seventh)); keys = set.map((c, i) => { const base = degree(S, 0) + 12 * (oct + (i > 6 ? 1 : 0)); const root = base + mod(c.root - S.root, 12); return c.tones.map(x => root + x); }); names = set.map(c => c.name); grid.style.gridTemplateColumns = `repeat(${wide ? 4 : 2}, 1fr)`; }
      else { const many = wide ? 14 : 15, cols = wide ? 7 : 3; keys = Array.from({ length: many }, (_, i) => [degree(S, i) + 12 * oct]); names = keys.map(([k]) => NOTES[mod(k, 12)]); grid.style.gridTemplateColumns = `repeat(${cols}, 1fr)`; }
      const rows = []; keys.forEach((ks, i) => { const d = el("div", { class: !drums && mod(ks[0] - S.root, 12) === 0 ? "home" : "", style: drums ? `--k:${drumColor(ks[0])}` : "" }, names[i]); d.i = i; rows.push(d); });
      // low notes at the bottom, like on every instrument that lies in front of you
      if (!drums && !chords) { const cols = wide ? 7 : 3, out = []; for (let r = Math.ceil(rows.length / cols) - 1; r >= 0; r--) out.push(...rows.slice(r * cols, r * cols + cols)); grid.append(...out); } else grid.append(...rows);
    };
    const cell = (e) => document.elementFromPoint(e.clientX, e.clientY)?.closest?.(".pads > div");
    const on = (id, d, e) => { const r = d.getBoundingClientRect(), hard = clamp(.62 + .38 * (e.clientY - r.top) / r.height, .6, 1), ks = keys[d.i]; let beat = 0; ks.forEach((k, i) => { beat = +Host.call("tap", t.slot, k, hard * (i ? .92 : 1)) || Live.beat; now.add(k); }); d.classList.add("hit"); buzz(9); const p = Stage.player(t); p?.hit(hard, ks[0]); if (p) p.wide = Math.max(p.wide, .25); down.set(id, { d, ks, beat, hard }); };
    const off = (id) => { const x = down.get(id); if (!x) return; down.delete(id); x.ks.forEach(k => { Host.call("tap", t.slot, k, 0); now.delete(k); }); x.d.classList.remove("hit"); if (rec && Live.on) keep(x); };
    const keep = (x) => {
      const part = Song.part(t, true), long = part.bars * 16, exact = x.beat * 4, at = mod(Math.round(exact - (Math.round(exact) % 2 ? S.swing || 0 : 0)), long), len = drums ? 1 : clamp(Math.round((Live.beat - x.beat) * 4), 1, long - at), wait = drums ? 180 : 140;
      setTimeout(() => { const p = Song.part(t, true); for (const k of x.ks) if (!p.notes.some(n => n[0] === at && n[2] === k)) { p.notes.push([at, len, k, Math.round(x.hard * 118)]); took.push(k); } Song.after(false); }, wait);
    };
    grid.onpointerdown = (e) => { const d = cell(e); if (!d) return; grid.setPointerCapture(e.pointerId); on(e.pointerId, d, e); };
    grid.onpointermove = (e) => { const x = down.get(e.pointerId); if (!x) return; const d = cell(e); if (d && d !== x.d) { off(e.pointerId); on(e.pointerId, d, e); } }; grid.onpointerup = grid.onpointercancel = (e) => off(e.pointerId);
    const recB = el("button", { class: "chip rec", onclick: () => { rec = !rec; recB.classList.toggle("on", rec); buzz(14); if (rec) { took = []; Song.change("Recording", () => { Song.part(t, true); }); Host.call("set", 2, Prefs.click === 0 ? 0 : 1); if (!Live.want || Song.mode === "song") { Song.setMode("loop"); if (!Live.want) Song.play(); } this.say("Play along: it goes into the loop"); } else { Host.call("set", 2, 0); if (took.length) this.say(`${took.length} notes are in the loop`); } } }, el("i"), "Record");
    const row = el("div", { class: "row" }, recB, el("span", { class: "grow" }));
    if (!drums) row.append(el("button", { class: "chip" + (chords ? " on" : ""), onclick: (e) => { chords = !chords; (this.asChords ||= {})[t.id] = chords; e.currentTarget.classList.toggle("on", chords); build(); } }, "Chords"), el("button", { class: "round", "aria-label": "Lower", onclick: () => { oct = Math.max(-3, oct - 1); (this.oct ||= {})[t.id] = oct; build(); } }, icon("minus")), el("button", { class: "round", "aria-label": "Higher", onclick: () => { oct = Math.min(2, oct + 1); (this.oct ||= {})[t.id] = oct; build(); } }, icon("plus")));
    build(); box.append(grid, row);
    return { bye: () => { for (const id of [...down.keys()]) off(id); if (rec) Host.call("set", 2, 0); } };
  },

  // ── notes ────────────────────────────────────────────────────────────────
  notesTab(box, t) {
    const drums = t.role === "drums", hold = el("div", { class: "roll" }), chordRow = el("div", { class: "chord-row" }), pages = el("div", { class: "chips", style: "margin:0;padding:0;flex:1" }); let roll = null;
    const harm = () => { if (drums) return; const prog = roll.chords = harmony(S, Song.now), show = Array.from({ length: roll.view }, (_, i) => roll.bar + i).filter(b => b < roll.bars); chordRow.style.gridTemplateColumns = `repeat(${roll.view}, 1fr)`; chordRow.replaceChildren(...show.map(b => { const c = prog[b % prog.length]; return el("button", { "aria-label": "Chord of bar " + (b + 1), onclick: () => this.chordCard(prog, b % prog.length, () => harm()) }, c.name); })); };
    const page = () => { const n = roll.bars; pages.replaceChildren(...Array.from({ length: Math.ceil(n / roll.view) }, (_, i) => { const b = i * roll.view; return el("button", { class: "chip" + (roll.bar === b ? " on" : ""), "aria-label": "Bar " + (b + 1), onclick: () => { roll.bar = b; roll.follow = false; page(); } }, roll.view > 1 ? `${b + 1}-${Math.min(n, b + roll.view)}` : b + 1); }), el("button", { class: "chip", onclick: longer }, "Length")); $(".on", pages)?.scrollIntoView({ inline: "center", block: "nearest" }); harm(); };
    const longer = () => { const n = roll.bars; this.menu(`${n} ${n === 1 ? "bar" : "bars"} long`, [1, 2, 4, 8, 16].map(b => [b === n ? "note" : "wave", `${b} ${b === 1 ? "bar" : "bars"}`, () => { Song.change("Length", () => { const p = Song.part(t, true), was = p.bars; if (b > was) { const seed = p.notes.map(x => [...x]); for (let r = was; r < b; r += was) for (const x of seed) if (x[0] + r * 16 < b * 16) p.notes.push([x[0] + r * 16, ...x.slice(1)]); } else p.notes = p.notes.filter(x => x[0] < b * 16); p.bars = b; }); roll.bar = 0; page(); }]).concat([["clear", "Empty it", () => { Song.change("Empty", () => { Song.part(t, true).notes = []; }); harm(); }, "bad"]])); };
    const row = el("div", { class: "row" }, pages);
    box.append(...(drums ? [] : [chordRow]), hold, row); roll = new Roll(t, hold); if (innerWidth > 700 || this.wide) roll.view = Math.min(2, roll.bars); roll.onpage = page; roll.onchange = harm; page();
    this.tellSheet(drums ? "beat" : "notes", drums ? "Tap to add a hit. Drag to paint. Hold and slide for how hard." : "Only notes that fit are shown. Tap to add, drag to move, pull the end to make it longer.");
    return { bye: () => roll.bye(), changed: () => { roll.kept = null; } };
  },
  tellSheet(key, text) { if (Prefs.seen[key]) return; Prefs.seen[key] = 1; keepPrefs(); this.say(text, 5200); },
  chordCard(prog, at, done) {
    let seventh = prog[at].tones.length > 3; const set = el("div", { class: "chordset" }), fill = () => set.replaceChildren(...[0, 1, 2, 3, 4, 5, 6].map(n => { const c = chordOf(S, n, seventh); return el("button", { class: c.name === prog[at].name ? "on" : "", onclick: () => { const next = prog.map(x => ({ ...x })); next[at] = c; prog = next; Song.change("Chord", s => reharmonise(s, Song.now, next)); fill(); done(); buzz(9); for (const k of c.tones) this.ping(k + degree(S, 0) - 12 + mod(c.root - S.root, 12)); this.sheet?.redo?.(); } }, c.name); }), el("button", { class: seventh ? "on" : "", "aria-label": "Add a seventh", onclick: () => { seventh = !seventh; fill(); } }, "+7"));
    fill(); const g = GENRE[S.genre]; this.card(`Chord of bar ${at + 1}`, el("p", { style: "margin:0 4px 6px" }, "Everybody who plays along follows it."), set, g ? el("button", { class: "item", onclick: () => { this.shut(); const p = pick(g.progression).map(n => chordOf(S, n, g.seventh)); Song.change("New chords", s => reharmonise(s, Song.now, p)); this.sheet?.redo?.(); buzz(16); } }, icon("dice"), "New chords for all bars") : null);
  },
  ping(k, t = S.tracks.find(t => t.role === "chords") || S.tracks.find(t => t.role !== "drums")) { if (!t || Live.on) return; Host.call("tap", t.slot, k, .7); setTimeout(() => Host.call("tap", t.slot, k, 0), 600); },

  // ── sound ────────────────────────────────────────────────────────────────
  soundTab(box, t, head) {
    const drums = t.role === "drums", scroll = el("div", { class: "scroll" }), plugs = el("div", { class: "plugs" }), groups = el("div", { class: "chips" }), list = el("div", { class: "sounds" }), knobs = el("div", {});
    const fits = (p) => !p.fx && (drums ? p.presets.some(x => KIT(p, x)) : p.id !== "beatmaker"), all = CATALOG.filter(fits); let p = PLUG[t.p], g = presetOf(t).group;
    const like = LIKE[t.role], best = (q) => like ? -q.presets.filter(x => like.test(x.group)).length / q.presets.length : 0; if (!drums) all.sort((a, b) => (b.i === t.p) - (a.i === t.p) || best(a) - best(b));
    const mine = () => p.presets.filter(x => !drums || KIT(p, x)), names = () => [...new Set(mine().map(x => x.group))];
    const drawPlugs = () => plugs.replaceChildren(...all.map(q => el("button", { class: q === p ? "on" : "", style: `--c1:${q.colors[0]}`, onclick: () => { p = q; g = p.i === t.p ? presetOf(t).group : names().find(x => like?.test(x)) || names()[0]; drawPlugs(); drawGroups(); buzz(6); } }, q.name)));
    const drawGroups = () => { const some = names(); if (!some.includes(g)) g = some[0]; groups.replaceChildren(el("button", { class: "chip", "aria-label": "Surprise me", onclick: () => take(pick(mine())) }, icon("dice")), ...some.map(x => el("button", { class: "chip" + (x === g ? " on" : ""), onclick: () => { g = x; drawGroups(); buzz(5); } }, x))); drawList(); $(".on", groups)?.scrollIntoView({ inline: "center", block: "nearest" }); };
    const drawList = () => list.replaceChildren(...mine().filter(x => x.group === g).map(x => el("button", { class: t.p === p.i && t.n === x.n ? "on" : "", onclick: () => take(x) }, x.name)));
    const take = (x) => {
      Song.change("Sound", () => { t.p = p.i; t.n = x.n; t.k = {}; }); Song.sound(t); g = x.group; drawGroups(); head(); buzz(9); const s = Stage.player(t); if (s) s.vsq += 8, s.wide = .7;
      if (!Live.on) { const k = drums ? 36 : t.role === "bass" ? degree(S, 0) - 24 : degree(S, 0); Host.call("tap", t.slot, k, .85); setTimeout(() => Host.call("tap", t.slot, k, 0), 700); if (drums) setTimeout(() => { Host.call("tap", t.slot, 38, .85); setTimeout(() => Host.call("tap", t.slot, 38, 0), 200); }, 240); } drawKnobs();
    };
    const drawKnobs = () => { clearTimeout(drawKnobs.t); drawKnobs.t = setTimeout(() => this.knobSet(knobs, t, 0), 130); };
    scroll.append(plugs, groups, list, knobs); box.append(scroll); drawPlugs(); drawGroups(); drawKnobs(); $(".sounds .on", scroll)?.scrollIntoView({ block: "nearest" }); scroll.scrollTop = 0;
    return { bye: () => clearTimeout(drawKnobs.t) };
  },
  /** Its knobs: the eight that matter, and the rest when you ask. */
  knobSet(box, t, fx) {
    const p = fx ? t.fx?.[0] : t.p; if (p == null) return box.replaceChildren(); const defs = this.defs ||= {}, some = defs[p] ||= JSON.parse(Host.call("knobs", p)), at = String(Host.call("read", t.slot, fx)).split(" ").map(Number);
    const one = (k) => { const steps = k.kind === "list" ? k.list.split(",").length : 0; let last = -1; return this.knob(k.name, () => at[k.i] ?? k.def, (v, first) => { if (first) Song.change(k.name, () => {}); if (steps) { const s = Math.round(v * (steps - 1)); if (s !== last && last >= 0) buzz(4); last = s; } const o = fx ? (t.fx[3] ||= {}) : (t.k ||= {}); o[k.id] = Math.round(v * 1e4) / 1e4; at[k.i] = v; Host.call("turn", t.slot, fx, k.i, v); Song.later(); }, { mark: v => steps ? k.list.split(",")[Math.round(v * (steps - 1))] : Host.real ? Host.call("text", t.slot, fx, k.i, v) : Math.round(v * 100) + "%" }); };
    const main = el("div", { class: "knobs" }, some.slice(0, 8).map(one)), rest = el("div", { class: "knobs", hidden: true, style: "margin-top:16px" }), more = some.length > 8 && el("button", { class: "wide", style: "margin-top:18px", onclick: () => { rest.append(...some.slice(8).map(one)); rest.hidden = false; more.remove(); } }, `All ${some.length} knobs`);
    box.replaceChildren(el("h3", { style: "margin-top:20px" }, "Shape it"), main, rest, more || "");
  },

  // ── the space around it ──────────────────────────────────────────────────
  spaceTab(box, t) {
    const scroll = el("div", { class: "scroll" }), knobs = el("div"), list = el("div"); const turn = (key, name, text) => this.slider(name, key === "pan" ? (t.pan + 1) / 2 : t[key], (v, first) => { if (first) Song.change(name, () => {}); t[key] = key === "pan" ? Math.abs(v - .5) < .03 ? 0 : v * 2 - 1 : v; Song.mix(t); Song.later(); }, text);
    const side = (v) => { const x = Math.round(v * 200 - 100); return Math.abs(x) < 6 ? "Middle" : x < 0 ? `${-x}% left` : `${x}% right`; };
    const fxs = CATALOG.filter(p => p.fx); let p = t.fx ? PLUG[t.fx[0]] : null;
    const take = (q, n) => { const amount = t.fx?.[2] ?? .5; Song.change("Effect", () => { t.fx = q ? [q.i, n, amount] : null; }); Song.effect(t); buzz(8); draw(); };
    const draw = () => {
      list.replaceChildren(el("div", { class: "chips" }, el("button", { class: "chip" + (t.fx ? "" : " on"), onclick: () => { p = null; take(null); } }, "None"), fxs.map(q => el("button", { class: "chip" + (q === p ? " on" : ""), onclick: () => { p = q; take(q, 0); } }, q.name))));
      if (p) list.append(el("p", { style: "margin:0 2px 12px" }, p.line), el("div", { class: "stack", style: "margin-bottom:12px" }, this.slider("Amount", t.fx[2], (v, first) => { if (first) Song.change("Amount", () => {}); t.fx[2] = r2(v); Host.call("mix", t.slot, 5, v); Song.later(); })), el("div", { class: "sounds" }, p.presets.map(x => el("button", { class: t.fx[1] === x.n ? "on" : "", onclick: () => take(p, x.n) }, x.name))));
      $(".chips .on", list)?.scrollIntoView({ inline: "center", block: "nearest" });
    };
    scroll.append(el("div", { class: "stack" }, turn("vol", "Volume"), turn("rev", "Room"), turn("echo", "Echo"), t.role === "drums" ? null : turn("pump", "Pump with the kick"), turn("pan", "Side", side)), el("h3", {}, "Effect"), list, knobs); draw(); box.append(scroll);
  },
});
