/* The song from start to end, the mix, the pad to perform on, and getting it out. */
"use strict";
const TINT = ["#ff8a3d", "#ff7ad9", "#5fd0ff", "#a98bff", "#a6f04f", "#ffd84a", "#4ff0b8", "#ff6f7a"];
const tint = (sc) => TINT[Math.max(0, S.scenes.findIndex(c => c.id === sc)) % TINT.length];
const colorOf = (t) => (FRUIT[t.fruit] || FRUIT.orange).color;
const JAMS = [["Sweep", "#ff8a3d", "Left is dark, right is thin"], ["Stutter", "#ff7ad9", "Right repeats faster"], ["Throw", "#5fd0ff", "Up throws it into the echo"], ["Crush", "#ff5f6e", "Up and right break it"], ["Brake", "#ffd84a", "A hand on the record"], ["Chop", "#a6f04f", "Right cuts faster"], ["Space", "#a98bff", "Up lifts it into a hall"]];

Object.assign(UI, {
  // ── the song ─────────────────────────────────────────────────────────────
  songSheet(tab = 0) {
    this.open("song", page => {
      const title = el("h2"), box = el("div", { class: "fill", style: "gap:0" }); let part = null;
      const play = el("button", { class: "round dice", "aria-label": "Play the song", onclick: () => { buzz(12); if (Live.want && Song.mode === "song") Song.stop(); else { if (!S.form.length) arrange(), show(tab); Song.setMode("song"); Song.play(0); } mark(); } }), mark = () => play.replaceChildren(icon(Live.want && Song.mode === "song" ? "stop" : "play"));
      const head = () => { const all = Song.length(), sec = Math.round(all * 240 / S.tempo); title.replaceChildren(S.name, el("small", {}, all ? `${all} bars, ${Math.floor(sec / 60)}:${String(sec % 60).padStart(2, "0")}` : "Not a whole song yet")); };
      const show = (i) => { part?.bye?.(); tab = i; box.replaceChildren(); part = [this.arrangeTab, this.mixTab, this.exportTab][i].call(this, box, head); head(); };
      page.append(el("div", { class: "head" }, title, play, el("button", { class: "round", "aria-label": "Close", onclick: () => this.close() }, icon("down"))), this.seg(["Arrange", "Mix", "Export"], tab, show), box); show(tab); mark();
      const mini = $("#mini"), on = () => Live.want && Song.mode === "song"; let was = on(); mini.style.visibility = "hidden"; const watch = () => { if (on() !== was) { was = on(); mark(); } }; Live.watchers.add(watch);
      return { bye: () => { part?.bye?.(); Live.watchers.delete(watch); mini.style.visibility = ""; }, redo: () => { show(tab); mark(); }, changed: () => { head(); mark(); } };
    });
  },
  arrangeTab(page, head) {
      const tape = el("div", { class: "tape" }), under = el("div", { class: "scroll" }); let on = S.form[0]?.id, runs = [];
      const draw = () => {
        head(); runs = [];
        tape.replaceChildren(...S.form.map((b, i) => { const run = el("i", { class: "run" }), n = el("button", { class: "block" + (b.id === on ? " on" : ""), style: `--k:${tint(b.scene)};width:${Math.max(76, 40 + b.bars * 9)}px`, onclick: () => { if (n.dragged) return; on = b.id; draw(); buzz(6); } }, el("b", {}, b.name), el("small", {}, `${b.bars} ${b.bars === 1 ? "bar" : "bars"}`), el("div", { class: "dots" }, S.tracks.map(t => el("i", { class: b.off.includes(t.id) || !S.scenes.find(c => c.id === b.scene)?.parts[t.id]?.notes.length ? "no" : "", style: `--d:${colorOf(t)}` }))), run); runs.push([b, run, n]); this.dragBlock(n, i, tape, () => { draw(); }); return n; }), el("button", { class: "block", style: "--k:#4a4338;width:70px;display:grid;place-items:center", "aria-label": "Add a part", onclick: () => { Song.change("Add a part", s => { const b = { id: uid(), name: Song.now.name, scene: Song.now.id, bars: 8, off: [], fill: 1 }; s.form.push(b); on = b.id; }, { all: true }); draw(); tape.scrollLeft = 1e5; } }, icon("plus")));
        const b = S.form.find(x => x.id === on); under.replaceChildren(); if (!S.form.length) under.append(el("p", { style: "margin:6px 0 16px" }, "Let the band work out a whole song from your loops. You can change every part of it.")); else if (b) under.append(...this.blockTools(b, draw, () => { on = S.form[0]?.id; draw(); }));
        under.append(el("button", { class: "wide" + (S.form.length ? "" : " hot"), style: "margin-top:16px", onclick: () => { arrange(); on = S.form[0]?.id; draw(); arrive(tape.children, { y: -60, gap: 55 }); buzz(18); Stage.players.forEach((p, i) => setTimeout(() => p.poke(), i * 50)); } }, icon("magic"), S.form.length ? "Arrange it another way" : "Arrange it for me"));
      };
      const watch = () => { const m = Song.map.get(Live.shown), at = Live.on && m?.mode === "song" ? Live.beat / 4 : -1; let from = 0; for (const [b, run, n] of runs) { const here = at >= from && at < from + b.bars; run.style.opacity = here ? 1 : 0; if (here) { run.style.transform = `translateX(${(at - from) / b.bars * n.offsetWidth}px)`; if (watch.now !== b.id) { watch.now = b.id; n.scrollIntoView({ inline: "center", block: "nearest", behavior: "smooth" }); } } from += b.bars; } };
      Live.watchers.add(watch); page.append(tape, under); draw(); return { bye: () => Live.watchers.delete(watch) };
  },
  blockTools(b, draw, gone) {
    const go = (what, fn) => { Song.change(what, fn, { all: true }); draw(); buzz(7); }, i = S.form.indexOf(b), start = S.form.slice(0, i).reduce((a, x) => a + x.bars, 0);
    return [
      el("div", { class: "row", style: "margin-bottom:14px" }, el("button", { class: "round", "aria-label": "Shorter", onclick: () => go("Shorter", () => { b.bars = Math.max(1, b.bars > 4 ? b.bars - 4 : b.bars - 1); }) }, icon("minus")), el("b", { style: "min-width:62px;text-align:center" }, `${b.bars} ${b.bars === 1 ? "bar" : "bars"}`), el("button", { class: "round", "aria-label": "Longer", onclick: () => go("Longer", () => { b.bars = Math.min(64, b.bars >= 4 ? b.bars + 4 : b.bars + 1); }) }, icon("plus")), el("span", { class: "grow" }), el("button", { class: "round", "aria-label": "Play from here", onclick: () => { Song.setMode("song"); Song.play(start * 4); buzz(9); } }, icon("play")), el("button", { class: "round", "aria-label": "More", onclick: () => this.menu(b.name, [
        ["wave", b.fill ? "No drum fill at the end" : "Drum fill at the end", () => go("Fill", () => { b.fill = b.fill ? 0 : 1; })], ["pen", "Rename", () => this.ask("Name this part", b.name, v => go("Rename", () => { b.name = v; }))], ["copy", "Copy it", () => go("Copy", s => { s.form.splice(i + 1, 0, { ...structuredClone(b), id: uid() }); })], ["bin", "Remove it", () => { Song.change("Remove", s => { s.form = s.form.filter(x => x !== b); }, { all: true }); gone(); }, "bad"]]) }, icon("more"))),
      el("div", { class: "chips" }, S.scenes.map(c => el("button", { class: "chip" + (c.id === b.scene ? " on" : ""), style: `--c:${tint(c.id)}`, onclick: () => go("Scene", () => { b.scene = c.id; }) }, c.name))),
      el("div", { class: "crew", style: `margin-top:4px;--n:${Math.max(7, Math.min(8, S.tracks.length))}` }, S.tracks.map(t => { const no = b.off.includes(t.id), cv = el("canvas"); portrait(cv, { ...t, mute: no }, { size: 48, tempo: no ? 0 : S.tempo > 130 ? S.tempo / 2 : S.tempo }); return el("button", { class: no ? "no" : "", "aria-label": t.name, "aria-pressed": !no, onclick: () => go(t.name, () => { b.off = no ? b.off.filter(x => x !== t.id) : [...b.off, t.id]; }) }, cv); })),
    ];
  },
  /** Hold a part and carry it to its new place. */
  dragBlock(n, i, tape, done) {
    let t = 0, x0 = 0, on = false, to = i;
    n.addEventListener("pointerdown", e => { x0 = e.clientX; n.dragged = false; t = setTimeout(() => { on = true; n.dragged = true; to = i; n.setPointerCapture(e.pointerId); n.classList.add("lift"); buzz(16); }, 330); });
    n.addEventListener("pointermove", e => { if (!on) { if (Math.abs(e.clientX - x0) > 8) clearTimeout(t); return; } const all = $$(".block", tape).slice(0, S.form.length), dx = e.clientX - x0; n.style.translate = dx + "px 0"; const mid = n.offsetLeft + dx + n.offsetWidth / 2; let k = all.filter((o, j) => j !== i && o.offsetLeft + o.offsetWidth / 2 < mid).length; if (k !== to) buzz(5); to = k; all.forEach((o, j) => { if (j !== i) o.style.translate = (j > i && j <= to ? -(n.offsetWidth + 6) : j < i && j >= to ? n.offsetWidth + 6 : 0) + "px 0"; }); });
    const up = () => { clearTimeout(t); if (!on) return; on = false; if (to !== i) Song.change("Move", s => { const [b] = s.form.splice(i, 1); s.form.splice(to, 0, b); }, { all: true }); setTimeout(done, 0); }; n.addEventListener("pointerup", up); n.addEventListener("pointercancel", up); n.addEventListener("touchmove", e => { if (on) e.preventDefault(); }, { passive: false });
  },

  // ── the mix ──────────────────────────────────────────────────────────────
  mixTab(page) {
      const box = el("div", { class: "scroll" }); const draw = () => {
        const top = box.scrollTop; box.replaceChildren(...S.tracks.map(t => {
          const cv = el("canvas"), face = el("button", { "aria-label": (t.mute ? "Wake " : "Put to sleep: ") + t.name }, cv); portrait(cv, { ...t, mute: t.mute || (S.solo && S.solo !== t.id) }, { size: 58, as: t }); const s = this.slider(t.name, t.vol, (v, first) => { if (first) Song.change("Volume", () => {}); t.vol = Math.max(.02, r2(v)); Song.mix(t); Song.later(); }); s.style.setProperty("--c", colorOf(t)); s.t = t; this.hold(face, () => { this.mute(t); draw(); buzz(9); }, () => this.playerMenu(t));
          return el("div", { class: "fader" }, face, s);
        }), el("h3", {}, "The whole song"), el("div", { class: "stack" }, this.slider("Loudness", S.push, (v, first) => { if (first) Song.change("Loudness", () => {}); S.push = r2(v); Host.call("set", 7, v); Song.later(); }), this.slider("Volume", S.master, (v, first) => { if (first) Song.change("Volume", () => {}); S.master = r2(v); Host.call("set", 1, v); Song.later(); })),
          el("h3", {}, "Finish"), el("div", { class: "chips wrap" }, (CATALOG.find(p => p.id === "coldpress" || p.name === "Cold Press")?.presets || []).map(x => el("button", { class: "chip" + (S.finish === x.n ? " on" : ""), onclick: () => { Song.change("Finish", s => { s.finish = x.n; }); Host.call("set", 6, x.n); Host.call("set", 7, S.push); draw(); } }, x.name)))); box.scrollTop = top;
      };
      const watch = () => { for (const s of $$(".fader .slide", box)) { const p = Stage.player(s.t); const much = p && !s.t.mute ? Math.round(clamp(p.level * 4) * 8) / 8 : 0; if (much !== s.lit) { s.lit = much; s.style.boxShadow = much ? `inset 0 -3px 0 ${glass(colorOf(s.t), much)}` : ""; } } }; Live.watchers.add(watch);
      page.append(box); draw(); return { bye: () => Live.watchers.delete(watch) };
  },

  // ── the pad ──────────────────────────────────────────────────────────────
  jamSheet() {
    this.open("jam", page => {
      let kind = this.jamKind ?? 0, id = null, x = .5, y = .5, on = 0, lock = false; const cv = el("canvas"), tip = el("p"), pad = el("div", { id: "pad", role: "application", "aria-label": "Performance pad" }, cv, tip), g = cv.getContext("2d"), marks = [], chips = el("div", { class: "chips" }), rows = el("div", { class: "chips", style: "padding-top:10px;padding-bottom:0" });
      const drawChips = () => { chips.replaceChildren(...JAMS.map(([n, c], i) => el("button", { class: "chip" + (i === kind ? " on" : ""), style: `--c:${c}`, onclick: () => { kind = this.jamKind = i; drawChips(); buzz(8); if (on) Host.call("set", 3, kind + 1); } }, n)), el("button", { class: "chip" + (lock ? " on" : ""), style: "--c:#fbf5ea", onclick: () => { lock = !lock; if (!lock && id == null) off(); drawChips(); } }, "Hold")); tip.textContent = JAMS[kind][2]; };
      const drawCrew = () => { rows.replaceChildren(...S.scenes.map((c, i) => el("button", { class: "chip" + (Song.mode === "loop" && i === Song.scene ? " on" : ""), style: "--c:#fbf5ea", onclick: () => { Song.go(i); drawCrew(); } }, c.name))); };
      const off = () => { on = 0; Host.call("set", 3, 0); }, move = (e) => { const r = pad.getBoundingClientRect(); x = clamp((e.clientX - r.left) / r.width); y = clamp(1 - (e.clientY - r.top) / r.height); Host.call("set", 4, x); Host.call("set", 5, y); if (marks.length < 90) marks.push({ x, y, t: 0, vx: (Math.random() - .5) * .12, vy: Math.random() * .1 }); };
      pad.onpointerdown = (e) => { if (id != null) return; id = e.pointerId; pad.setPointerCapture(id); move(e); Host.call("set", 3, kind + 1); on = 1; tip.style.opacity = 0; buzz(12); if (!Live.want) Song.play(); }; pad.onpointermove = (e) => { if (e.pointerId === id) move(e); }; pad.onpointerup = pad.onpointercancel = (e) => { if (e.pointerId !== id) return; id = null; if (!lock) off(); };
      let glow = 0, last = 0, px = .5, py = .5; const watch = (now) => {
        const d = Math.min(devicePixelRatio || 1, 2), w = pad.clientWidth, h = pad.clientHeight, dt = Math.min(.05, (now - last) / 1000); last = now; if (!w) return; if (cv.width !== Math.round(w * d) || cv.height !== Math.round(h * d)) cv.width = Math.round(w * d), cv.height = Math.round(h * d); const c = JAMS[kind][1]; glow += (on - glow) * Math.min(1, dt * 9); px += (x - px) * Math.min(1, dt * 20); py += (y - py) * Math.min(1, dt * 20);
        g.setTransform(d, 0, 0, d, 0, 0); g.globalCompositeOperation = "source-over"; g.fillStyle = "#070504"; g.fillRect(0, 0, w, h); const X = px * w, Y = (1 - py) * h, beat = Live.on ? 1 - Live.beat % 1 : 0, loud = Math.max(...Live.peaks);
        // a net of strings that the finger pulls, and the beat runs through
        const nx = 11, ny = Math.max(5, Math.round(nx * h / w)); g.lineWidth = 1.4; const at = (i, j) => { let a = i / nx * w, b = j / ny * h; const dx = a - X, dy = b - Y, r = Math.hypot(dx, dy), pull = glow * 56 * Math.exp(-r * r / 15000), wave = Math.sin(r / 26 - now / 130) * (2 + loud * 13) * Math.exp(-r / 260) * (.3 + glow); return [a - dx / (r || 1) * pull + dx / (r || 1) * wave, b - dy / (r || 1) * pull + dy / (r || 1) * wave]; };
        g.strokeStyle = glass(c, .16 + beat * .13 + glow * .2); for (let i = 0; i <= nx; i++) { g.beginPath(); for (let j = 0; j <= ny * 2; j++) g.lineTo(...at(i, j / 2)); g.stroke(); } for (let j = 0; j <= ny; j++) { g.beginPath(); for (let i = 0; i <= nx * 2; i++) g.lineTo(...at(i / 2, j)); g.stroke(); }
        g.globalCompositeOperation = "lighter"; for (const m of marks) { m.t += dt * 1.5; m.x += m.vx * dt; m.y += m.vy * dt; const r = 26 * (1 - m.t); if (r > 0) { g.fillStyle = glass(c, .28 * (1 - m.t)); g.beginPath(); g.arc(m.x * w, (1 - m.y) * h, r, 0, TAU); g.fill(); } } while (marks.length && marks[0].t >= 1) marks.shift();
        const R = 24 + glow * 26 + loud * 46 * glow + beat * 5, gr = g.createRadialGradient(X, Y, 2, X, Y, R * 2.4); gr.addColorStop(0, glass(c, .5 + glow * .4)); gr.addColorStop(.35, glass(c, .16 + glow * .25)); gr.addColorStop(1, glass(c, 0)); g.fillStyle = gr; g.beginPath(); g.arc(X, Y, R * 2.4, 0, TAU); g.fill(); g.fillStyle = "#fff"; g.globalAlpha = .75 + glow * .25; g.beginPath(); g.arc(X, Y, 7 + glow * 5, 0, TAU); g.fill(); g.globalAlpha = 1;
      };
      Live.watchers.add(watch); page.append(this.head2("Jam", "Tap the band to send them to sleep"), chips, pad, rows); drawChips(); drawCrew(); return { bye: () => { Live.watchers.delete(watch); off(); }, scene: drawCrew, redo: drawCrew };
    }, { strip: .2 });
  },

  // ── how it feels ─────────────────────────────────────────────────────────
  feelSheet() {
    this.open("feel", page => {
      const box = el("div", { class: "scroll" }); let taps = []; const draw = () => {
        const span = [50, 190], tempo = this.slider("Tempo", (S.tempo - span[0]) / (span[1] - span[0]), (v, first) => { if (first) Song.change("Tempo", () => {}); S.tempo = Math.round(span[0] + v * (span[1] - span[0])); Host.call("set", 0, S.tempo); this.head(); Song.later(); }, v => `${Math.round(span[0] + v * (span[1] - span[0]))} beats a minute`);
        const step = (by) => { Song.change("Tempo", s => { s.tempo = clamp(Math.round(s.tempo + by), ...span); }, { join: "tempo" }); Host.call("set", 0, S.tempo); draw(); };
        const key = (root, mode) => { Song.change("Key", s => toKey(s, root, mode)); draw(); buzz(9); };
        box.replaceChildren(el("div", { class: "stack" }, tempo), el("div", { class: "row", style: "margin-top:10px" }, el("button", { class: "round", "aria-label": "Slower", onclick: () => step(-1) }, icon("minus")), el("button", { class: "round", "aria-label": "Faster", onclick: () => step(1) }, icon("plus")), el("button", { class: "wide grow", onpointerdown: () => { const now = performance.now(); if (now - (taps.at(-1) || 0) > 2000) taps = []; taps.push(now); buzz(10); if (taps.length > 3) { const t = clamp(Math.round(60000 * (taps.length - 1) / (now - taps[0])), ...span); Song.change("Tempo", s => { s.tempo = t; }, { join: "tapped" }); Host.call("set", 0, t); tempo.show((t - span[0]) / (span[1] - span[0])); } } }, "Tap the tempo here")),
          el("h3", {}, "Swing"), el("div", { class: "stack" }, this.slider("Swing", (S.swing || 0) / .6, (v, first) => { if (first) Song.change("Swing", () => {}); S.swing = r2(v * .6); clearTimeout(draw.w); draw.w = setTimeout(() => Song.after(false), 80); })),
          el("h3", {}, "Key"), el("div", { class: "chips wrap" }, NOTES.map((n, i) => el("button", { class: "chip" + (S.root === i ? " on" : ""), style: "min-width:58px;justify-content:center", onclick: () => key(i, S.mode) }, n))), el("div", { class: "chips" }, [["minor", "Minor, dark"], ["major", "Major, bright"], ["dorian", "Dorian, warm"], ["phrygian", "Phrygian, tense"]].map(([m, n]) => el("button", { class: "chip" + (S.mode === m ? " on" : ""), onclick: () => key(S.root, m) }, n))),
          el("h3", {}, "This phone"), el("div", { class: "chips wrap" }, el("button", { class: "chip" + (Prefs.buzz ? " on" : ""), onclick: () => { Prefs.buzz = Prefs.buzz ? 0 : 1; keepPrefs(); draw(); buzz(20); } }, "Feel the taps"), el("button", { class: "chip" + (Prefs.click === 0 ? "" : " on"), onclick: () => { Prefs.click = Prefs.click === 0 ? 1 : 0; keepPrefs(); draw(); } }, "Click while recording"), el("button", { class: "chip" + (Prefs.low ? " on" : ""), onclick: () => { Prefs.low = Prefs.low ? 0 : 1; keepPrefs(); Stage.low = !!Prefs.low; Stage.fit(); draw(); } }, "Save power")));
      };
      page.append(this.head2("Tempo and key"), box); draw(); return { redo: draw };
    });
  },

  // ── out into the world ───────────────────────────────────────────────────
  exportTab(page) {
    const ways = [["wav", "wave", "Studio file", "WAV, 24 bit, nothing taken away"], ["stems", "mix", "Every part by itself", "A zip with a WAV of each of the band"], ["mid", "key", "Notes", "A MIDI file for any music program"], ["flang", "pc", "To your computer", "Go on with it in FruityLang for Windows"]], more = el("div", { class: "ways" });
    more.append(el("button", { class: "wide", onclick: () => more.replaceChildren(...ways.map(([k, ic, n, s]) => el("button", { class: "way", onclick: () => this.make(k, "song") }, icon(ic), el("b", {}, n), el("small", {}, s))), el("button", { class: "way", onclick: () => this.make("m4a", "loop") }, icon("note"), el("b", {}, "Only this loop"), el("small", {}, `"${Song.now.name}", as a music file`))) }, "Other kinds of files"));
    page.append(el("div", { class: "scroll" }, el("button", { class: "wide hot", style: "height:72px;border-radius:36px;font-size:19px;margin:4px 0 14px", onclick: () => this.make("m4a", "song") }, icon("share"), "Export the song"), el("p", { style: "margin:0 6px 20px" }, "The whole song as an M4A. It plays on every phone and in every chat."), more)); return {};
  },
  make(kind, mode) {
    buzz(10); if (!S.tracks.length) return this.say("There is nobody on the stage yet"); if (mode === "song" && !S.form.length) arrange(); const name = S.name.replace(/[\\/:*?"<>|]+/g, " ").trim() || "Song"; if (kind === "mid") return this.done(name + ".mid", "audio/midi", midiFile(mode)); if (kind === "flang") return this.done(name + ".flang", "application/json", btoa(unescape(encodeURIComponent(JSON.stringify(toDesktop(mode))))));
    const form = mode === "song" ? S.form : [{ scene: Song.now.id, bars: Math.max(8, Math.ceil(8 / Song.bars(Song.now)) * Song.bars(Song.now)), off: [], fill: 0 }], heard = S.tracks.filter(t => !t.mute && (!S.solo || S.solo === t.id)); if (Live.want) Song.stop();
    Host.call("bounce", Song.text("song", null, 0, form), name, kind, heard.map(t => `${t.slot}:${t.name}`).join(","));
    const bar = el("i"), said = el("p", { style: "text-align:center" }, "The band is playing it for you"), row = el("div", { style: "display:flex;justify-content:center" }, S.tracks.slice(0, 7).map(t => { const c = el("canvas"); portrait(c, { ...t, mute: false }, { size: 46, mood: "sing", tempo: S.tempo > 130 ? S.tempo / 2 : S.tempo }); return c; }));
    this.card(kind === "stems" ? "Every part by itself" : "Making your file", row, el("div", { class: "bar" }, bar), said, el("button", { class: "wide", onclick: () => { Host.call("cancel"); stop(); this.shut(); } }, "Stop")); $("#menu").onclick = null; bar.style.transform = "scaleX(.02)";
    Stage.busy = true; const stop = () => { clearInterval(t); Stage.busy = false; }, t = setInterval(async () => { const raw = Host.real ? Host.call("progress") : await fetch("/call", { method: "POST", body: '["progress"]' }).then(r => r.text()), [p, file] = String(raw).split("|"); if (+p < 0) { stop(); this.shut(); return +p < -1 ? this.say("That didn't work. Is the phone full?") : 0; } bar.style.transform = `scaleX(${Math.max(.02, Math.min(1, +p))})`; if (+p >= 1 && file) { stop(); this.ready(file); } }, 200);
  },
  done(name, mime, data) { this.ready(Host.call("give", name, mime, data) || name); },
  ready(file) { buzz(24); const name = file.split(/[\\/]/).pop(); setTimeout(() => party($("#menu .card")), 220); this.card("Done", el("div", { style: "display:flex;justify-content:center" }, S.tracks.slice(0, 7).map(t => { const c = el("canvas"); portrait(c, { ...t, mute: false }, { size: 46, mood: "sing", tempo: 116 }); return c; })), el("p", { style: "margin:0 4px 10px" }, name), el("button", { class: "wide hot", onclick: () => { Host.call("send", file); } }, icon("share"), "Send it"), el("button", { class: "wide", onclick: () => { Host.call("keep", file); } }, "Save on this phone")); },
});

/** One loop is no song yet: a verse with other ideas over a lighter beat, and a break that lets go. */
function grow(s) {
  const main = s.scenes[0], has = (t, c = main) => c.parts[t.id]?.notes.length, copy = (name) => { const c = structuredClone(main); c.id = uid(); c.name = name; s.scenes.push(c); return c; };
  const verse = copy("Verse"), rest = copy("Break"), tunes = s.tracks.filter(t => t.role !== "drums" && has(t)), quiet = tunes.filter(t => t.role !== "bass");
  for (const t of s.tracks) {
    if (!has(t)) continue;
    if (t.role === "drums") { verse.parts[t.id].notes = verse.parts[t.id].notes.filter(n => ![8, 9, 10].includes(n[2] - 36) && (n[2] - 36 !== 6 || n[0] % 4 < .1)); if (tunes.length) rest.parts[t.id].notes = []; else rest.parts[t.id].notes = rest.parts[t.id].notes.filter(n => n[2] !== 36); }
    else if (/lead|counter|bass|arp/.test(t.role)) { verse.parts[t.id] = idea(s, main, t); if (t.role === "bass" && quiet.length) rest.parts[t.id].notes = []; else if (t.role === "lead") rest.parts[t.id].notes = main.parts[t.id].notes.filter(n => n[0] % 4 < .1).map(n => [n[0], Math.max(n[1], 3.5), n[2], Math.round(n[3] * .8)]); }
  }
}
/** A whole song out of the loops, the way songs of that kind go. */
function arrange() {
  if (S.scenes.length === 1 && S.tracks.some(t => Song.now.parts[t.id]?.notes.length)) Song.change("More parts", grow, { all: true });
  const notes = (c) => S.tracks.reduce((a, t) => a + (c.parts[t.id]?.notes.length || 0) / (c.parts[t.id]?.bars || 1), 0), all = [...S.scenes], main = all[0], calmest = all.length > 1 ? [...all].sort((a, b) => notes(a) - notes(b))[0] : main, lift = all.find(c => /lift|chorus|hook|drop/i.test(c.name)) || all.find(c => c !== main && c !== calmest && !/verse/i.test(c.name)) || main, verse = all.find(c => /verse/i.test(c.name)) || main, rest = calmest === main ? main : calmest;
  const ids = (...roles) => S.tracks.filter(t => roles.includes(t.role)).map(t => t.id), b = (name, sc, bars, off = [], fill = 1) => ({ id: uid(), name, scene: sc.id, bars, off, fill });
  const club = /house|trance|techno|dnb|amapiano|garage|jersey|disco|dubstep|futurebass/.test(S.genre), forms = club ? [
    [b("Intro", main, 8, ids("lead", "counter", "chords", "pad"), 1), b("Build", main, 8, ids("lead", "bass"), 1), b("Drop", lift, 16), b("Break", rest, 8, ids("drums"), 0), b("Rise", main, 8, ids("bass", "lead"), 1), b("Drop", lift, 16), b("Outro", main, 8, ids("lead", "counter", "arp", "chords"), 0)],
    [b("Intro", rest, 8, ids("drums", "bass"), 0), b("Groove", main, 8, ids("lead", "counter")), b("Verse", verse, 8), b("Drop", lift, 16), b("Break", rest, 8, ids("bass")), b("Drop", lift, 8, ids("counter")), b("Last drop", lift, 8), b("Outro", main, 8, ids("lead", "counter", "bass"), 0)]] : [
    [b("Intro", rest, 4, ids("drums", "bass"), 1), b("Verse", verse, 8), b("Hook", lift, 8), b("Verse", main, 8, ids("lead")), b("Hook", lift, 8), b("Break", rest, 4, ids("drums")), b("Hook", lift, 8), b("Outro", rest, 4, ids("bass", "lead"), 0)],
    [b("Intro", main, 4, ids("lead", "bass", "counter")), b("Hook", main, 8), b("Verse", verse, 16, ids("counter")), b("Hook", lift, 8), b("Bridge", rest, 8, ids("bass")), b("Hook", lift, 16), b("Outro", main, 4, ids("drums", "lead"), 0)]];
  const was = S.form.map(x => x.name + x.bars).join(), next = forms.filter(f => f.map(x => x.name + x.bars).join() !== was); if (!S.fill) S.fill = structuredClone((SONGS.find(x => x.genre === S.genre) || SONGS[0]).fill);
  Song.change("Arrange", s => { s.form = pick(next.length ? next : forms); }, { all: true });
}
/** Every note, bar by bar, for files. */
function flat(mode) { const form = mode === "song" ? S.form : [{ scene: Song.now.id, bars: Song.bars(Song.now), off: [], fill: 0 }]; const text = Song.text("song", null, 0, form).split("\n"), beats = +text[0].split(" ")[0]; return { form, beats, rows: new Map(text.slice(1).map(l => { const [slot, ...n] = l.split(" "); return [+slot, n.map(x => x.split(",").map(Number))]; })) }; }
function midiFile(mode) {
  const { rows } = flat(mode), PPQ = 480, out = [], big = (v, n) => Array.from({ length: n }, (_, i) => v >> (8 * (n - 1 - i)) & 255), vari = (v) => { const o = [v & 127]; while (v >>= 7) o.unshift(v & 127 | 128); return o; }, text = (s) => [...new TextEncoder().encode(s)], chunk = (id, d) => [...text(id), ...big(d.length, 4), ...d], meta = (k, d) => [0, 255, k, ...vari(d.length), ...d];
  const tracks = [chunk("MTrk", [...meta(3, text(S.name)), ...meta(81, big(Math.round(6e7 / S.tempo), 3)), ...meta(88, [4, 2, 24, 8]), ...meta(47, [])])]; let ch = 0;
  const GM = [36, 37, 38, 39, 40, 41, 42, 45, 70, 48, 46, 49];
  for (const t of S.tracks) { const notes = rows.get(t.slot); if (!notes) continue; const drum = t.role === "drums", c = drum ? 9 : ch++, ev = []; if (ch === 9) ch = 10; for (const [a, b, k, v] of notes) { const key = drum ? GM[k % 12] : k, at = Math.round(a * PPQ / 4); ev.push([at, 1, 144 | c, key, clamp(Math.round(v), 1, 127)], [Math.max(at + 1, Math.round((a + b) * PPQ / 4) - 1), 0, 128 | c, key, 0]); } ev.sort((a, b) => a[0] - b[0] || a[1] - b[1]); const d = [...meta(3, text(t.name))]; let was = 0; for (const [at, , ...m] of ev) d.push(...vari(at - was), ...m), was = at; d.push(...meta(47, [])); tracks.push(chunk("MTrk", d)); }
  out.push(...chunk("MThd", [...big(1, 2), ...big(tracks.length, 2), ...big(PPQ, 2)]), ...tracks.flat()); let s = ""; for (const b of out) s += String.fromCharCode(b); return btoa(s);
}
/** The same song for FruityLang on Windows: one lane each, a clip for each part of the song. */
function toDesktop(mode) {
  const { form, beats } = flat(mode), path = (p, n) => `Plugins/Presets/${PLUG[p].name}/${PLUG[p].presets[n].group}/${PLUG[p].presets[n].name}.fst`, find = (plug, name) => { const p = CATALOG.find(x => x.name === plug); return path(p.i, (p.presets.find(x => x.name === name) || p.presets[0]).n); }, fx = (name, preset, mix, knobs = {}) => ({ name, preset, mix: Math.round(clamp(mix) * 1000) / 1000, on: true, knobs });
  const patterns = [], clips = [], sections = [], made = new Map(); let bar = 0;
  for (const b of form) {
    const sc = S.scenes.find(c => c.id === b.scene); S.tracks.forEach((t, lane) => {
      const part = sc?.parts[t.id]; if (!part?.notes.length || b.off.includes(t.id)) return; const fill = !!(b.fill && t.role === "drums"), key = [sc.id, t.id, fill, fill ? b.bars : 0].join(); let id = made.get(key);
      if (!id) { id = "m" + uid(); made.set(key, id); const bars = fill ? b.bars : part.bars, text = []; Song.lay(text, t, part, 0, bars, fill ? S.fill : null); patterns.push({ id, name: `${t.name}, ${sc.name}${fill ? " with fill" : ""}`, color: colorOf(t), bars, roll: { [lane]: text.map(x => x.split(",").map(Number)) } }); }
      clips.push({ id: "c" + uid(), pattern: id, lane, start: bar, bars: b.bars });
    }); sections.push({ name: b.name || sc?.name || "Part", start: bar, bars: b.bars }); bar += b.bars;
  }
  const push = CATALOG.find(p => p.name === "Cold Press"), mixer = { 0: { effects: { 0: { ...fx("Cold Press", path(push.i, S.finish), 1, { push: S.push }) } } } };
  S.tracks.forEach((t, i) => { const g = 2 * t.vol ** 2 * trim(t.p, t.n) * (S.master / .8) / .776, chain = []; if (t.fx) chain.push(fx(PLUG[t.fx[0]].name, path(t.fx[0], t.fx[1]), t.fx[2], t.fx[3] || {})); if (t.echo > .02) chain.push(fx("Boomerang", find("Boomerang", "Dotted Eighth"), t.echo * .6)); if (t.rev > .02) chain.push(fx("Halo", find("Halo", "Vocal Hall"), t.rev * .6, { mix: 1 })); if (t.pump > .02) chain.push(fx("Breather", find("Breather", "Classic Pump"), t.pump)); mixer[i + 1] = { name: t.name, color: colorOf(t), volume: Math.round(clamp(Math.log1p(10.0232 * g) / 3) * 1000) / 1000, pan: t.pan, mute: !!t.mute, effects: Object.fromEntries(chain.map((e, k) => [k, e])) }; });
  return { version: 1, name: S.name, tempo: S.tempo, key: `${["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"][S.root]} ${S.mode === "major" ? "major" : "minor"}`, genre: "", patterns, clips, sections, lanes: S.tracks.map(t => ({ name: t.name })).concat(Array.from({ length: Math.max(0, 8 - S.tracks.length) }, (_, i) => ({ name: `Track ${S.tracks.length + i + 1}` }))), rack: S.tracks.map((t, i) => ({ name: t.name, sound: path(t.p, t.n), color: colorOf(t), insert: i + 1, knobs: t.k || {} })), mixer };
}
