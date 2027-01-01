// MIDI controllers: plug one in and it works, link any knob, fader or pad to anything on the screen,
// and write what your hand does into the playlist as automation.
//
//  - A controller FruityLang knows (midi-map.js) is set up at once. On any other, each knob takes the
//    next main knob of the sound you play, the first time it is turned.
//  - Link: click a control here and move one there, or the other way round. Several in a row work too.
//  - A link lives in this song (Project.links) or in every song (/controllers). This song's wins.
//  - A value under your hand is heard over the socket at once, and goes into the song when you rest.
"use strict";

const ML = { names: [], devs: [], kept: { links: [], devices: {} }, ready: false, seen: new Map(), run: new Map(), now: new Map(), params: new Map(), learn: null, last: null, touched: null, bank: 0, write: false, tape: new Map(), owned: "", live: null, lit: new Map(), keepT: 0, commitT: 0, since: 0, open: "" };
const ML_DO = {
  "do:play": ["Play or pause", () => $("#play").click()], "do:stop": ["Stop", () => $("#stop").click()], "do:record": ["Record", () => mlRecord()], "do:metro": ["Metronome", () => setMetro(!METRO)], "do:loop": ["Loop", () => $("#loop").click()], "do:patsong": ["Pattern or song", () => setMode(mode === "song" ? "pattern" : "song")],
  "do:write": ["Write automation", () => mlWriting(!ML.write)], "do:tap": ["Tap the tempo", () => mlTap()], "do:next": ["Next sound in the rack", (n) => mlStep(n)], "do:prev": ["Sound before it", (n) => mlStep(-n)], "do:preset+": ["Next preset", (n) => mlPreset(n)], "do:preset-": ["Preset before it", (n) => mlPreset(-n)],
  "do:bank+": ["Next eight mixer tracks", (n) => mlBank(n)], "do:bank-": ["Eight mixer tracks back", (n) => mlBank(-n)], "do:undo": ["Undo", () => timeTravel(undo, redo)], "do:redo": ["Redo", () => timeTravel(redo, undo)], "do:save": ["Save the song", () => $("#song") && saveSong(P.name === "Untitled" ? "" : P.name).then(savedIt).catch(quietly)],
};
const ML_LIT = { "do:play": () => (djHere() ? djOn() : playing), "do:metro": () => METRO, "do:loop": () => P.loop, "do:write": () => ML.write, "do:record": () => KR.on || RC.phase === "rec" };
const mlKey = (s) => `${s.dev}|${s.kind}|${s.ch}|${s.n}`;
const mlSay = (m) => { if (LIVE && LIVE.readyState === 1) LIVE.send(JSON.stringify(m)); };
const mlPct = (v) => Math.round(v * 100) + "%";

// ── what is plugged in ───────────────────────────────────────────────────
function mlPorts(e) {
  const names = e.native === false && !e.web ? ML.names : (e.names || []).map(mlDevName); if (names.join("\n") === ML.names.join("\n") && ML.devs.length === names.length) return; const had = new Set(ML.names); ML.names = names;
  ML.devs = names.map((name, port) => { const deck = !!(e.decks || [])[port]; return { name, port, deck, known: deck ? null : mlKnow(name) }; }); ML.owned = ""; ML.lit.clear(); mlButton(); mlPanelAgain(); if (names.length && !MX.length && P) loadMixer();
  const fresh = ML.devs.filter(d => !d.deck && !had.has(d.name)); if (!fresh.length) return; const d = fresh.find(x => x.known) || fresh[0];
  mlReady.then(() => { mlCard(d, fresh.length - 1); }); squash($("#midi-btn"));
}
const mlReady = (async () => { try { ML.kept = await api("GET", "/controllers", undefined, { quiet: true }); } catch { /* the next start */ } ML.ready = true; })();
const mlSet = (name) => ML.kept.devices[name] || { auto: true, take: "scale" };
/** What a controller does without anyone linking anything, in a sentence. */
function mlDoes(d) {
  if (d.deck) return "Plays Mix/DJ. Link its knobs to anything else too"; if (!mlSet(d.name).auto) return "Only does what you link";
  if (!d.known) return "Its keys play the sound that is lit. A knob takes the sound's next main knob when you turn it";
  const has = (re) => d.known.lay.some(c => re.test(c.to)), bits = [has(/^sel:\d/) && "its knobs turn the sound you play", has(/bank:\d:volume/) && "its faders are the mixer", has(/do:play/) && "its buttons play, stop and record"].filter(Boolean), s = bits.length > 1 ? `${bits.slice(0, -1).join(", ")} and ${bits.at(-1)}` : bits[0] || "it is ready"; return s[0].toUpperCase() + s.slice(1);
}
/** It slides in when a controller is plugged in: what it is, what it does now, and where to change that. */
function mlCard(d, more) {
  $("#ml-card")?.remove(); const box = el("div"), words = el("span"); box.id = "ml-card"; box.setAttribute("role", "status"); box.append(mlPicture(d, true)); words.append(el("b", "", `${d.known ? d.known.name : d.name} is ready`), el("small", "", mlDoes(d) + (more ? `. ${more} more connected` : "")));
  const gone = () => { box.classList.add("away"); setTimeout(() => box.remove(), 420); }; box.append(words, btn("Change it", "btn", () => { gone(); mlOpen(); })); box.onpointerenter = () => clearTimeout(box.t); box.onpointerleave = () => (box.t = setTimeout(gone, 2500)); document.body.append(box); box.t = setTimeout(gone, 7000);
  [...box.querySelectorAll(".ml-c")].slice(0, 40).forEach((n, i) => spring(n, [{ transform: "scale(0)" }, { transform: "none" }], { ms: 520, delay: 160 + i * 16 }));
}
function mlButton() { const b = $("#midi-btn"); b.hidden = !ML.devs.length && !ML.learn; b.title = `${ML.names.join(", ") || "Controllers"}. Click to see what it does. Ctrl+L links a knob`; }

// ── what can be moved ────────────────────────────────────────────────────
/** "sel:2" for the sound you play now, "bank:1:volume" for the eight tracks on the desk now. */
function mlReal(to) {
  if (to === "last") return ML.touched; let m = /^bank:(\d):(\w+)$/.exec(to); if (m) return `mix:${+m[1] + ML.bank * 8}:${m[2]}`; m = /^sel:(\w+)$/.exec(to); if (!m) return to;
  const c = chan(); if (!c || !P.rack[c.index]) return null; if (!/^\d$/.test(m[1])) return `ch:${c.index}:${m[1]}`; const at = `ch:${c.index}`, ks = mlKnobs(at); if (!ks) return null; const own = ks.length ? ks[+m[1] - 1] : null;
  return own ? `knob:${at}:${own.id}` : ks.length ? null : [`${at}:volume`, `${at}:pan`][+m[1] - 1] || null;
}
/** Every knob of the plugin there: [{id, name, param, text(v)}]. None for a recording; null while they are being read. */
function mlKnobs(at) {
  const it = lyItem(at); if (!it) return []; const sound = it.sound || it.preset || "", own = lyOf(sound);
  if (own) { const p = own[0]; if (!p.mlKnobs) p.mlKnobs = p.params.slice(1).map((k, i) => ({ id: k.id, name: k.name, param: i + 1, text: (v) => lyText(k, v), many: k.list ? k.list.split(",").length : 0 })); return p.mlKnobs; }
  if (isSample(sound) || !sound) return []; const key = at + sound, had = ML.params.get(key); if (had) return had.list; const got = { list: null }; ML.params.set(key, got); const [kind, a, b] = at.split(":"), here = hzHosts(at);
  (here ? api("GET", `/hosted?at=${encodeURIComponent(at)}`, undefined, { quiet: true }) : api("GET", `/plugins/params?index=${a}&slot=${kind === "fx" ? b : -1}&start=0&all=true`, undefined, { quiet: true }))
    .then(r => (got.list = r.params.map(q => ({ id: String(here ? q.id : q.param), name: q.name, param: here ? q.index : q.param, value: q.value, text: q.words ? (v) => hzWords(q.words, v) : mlPct, hosted: here })))).catch(() => { got.list = []; setTimeout(() => ML.params.delete(key), 5000); }); return null;
}
const mlTrack = (i) => (MX.find(m => m.index === i) || {}).name || (P.mixer[i] || {}).name || (i ? `Mixer ${i}` : "Master");
const mlSound = (i) => (CH.find(c => c.index === i) || P.rack[i] || { name: `Sound ${i + 1}` }).name;
/** A thing that can be moved: its name, where it is, and how it is heard and kept.
    {to, name, get(), live(v), keep(v), text(v)}, or with `on` for a switch, or with `fire` for an action. */
function mlTarget(asked) {
  const to = mlReal(asked); if (!to || !P) return null; const [kind, a, b, c] = to.split(":"), i = +a;
  if (ML_DO[to]) return { to, name: ML_DO[to][0], fire: ML_DO[to][1] };
  if (kind === "pick") return { to, name: `Play sound ${i + ML.bank * 8}`, fire: () => mlChoose(i + ML.bank * 8 - 1) };
  if (kind === "do" && a === "view") return VIEWS.includes(b) ? { to, name: `Open ${VIEW_NAME[b]}`, fire: () => goView(b) } : null;
  if (to === "do:tempo") return { to, name: "Tempo", get: () => mlClamp((+$("#bpm").value - 60) / 140), live: (v) => dialSet(Math.round(60 + v * 140)), keep: () => {}, own: true, text: (v) => `${Math.round(60 + v * 140)} BPM` };
  if (kind === "mix") {
    const m = MX.find(x => x.index === i), s = P.mixer[i] || {}; if (!m && !P.mixer[i] && i > P.rack.length + 8) return null;
    if (b === "volume") return { to, name: `${mlTrack(i)} volume`, get: () => s.volume ?? (m ? m.volume : .8), live: (v) => mlSay({ do: "level", to, v }), keep: (v) => { strip(i).volume = v; if (m) m.volume = v; }, text: (v) => `${dB(v)} dB` };
    if (b === "pan") return { to, name: `${mlTrack(i)} pan`, get: () => ((s.pan ?? (m ? m.pan : 0)) + 1) / 2, live: (v) => mlSay({ do: "level", to, v }), keep: (v) => { strip(i).pan = v * 2 - 1; if (m) m.pan = v * 2 - 1; }, text: mlSide };
    if (b === "mute" || b === "solo") return { to, name: `${b === "mute" ? "Mute" : "Solo"} ${mlTrack(i)}`, on: () => !!(m && (b === "mute" ? m.muted : m.solo)), set: (on) => mixEdit([{ do: "strip", insert: i, [b]: on }]) }; return null;
  }
  if (kind === "ch") {
    const r = P.rack[i]; if (!r) return null; const ch = CH.find(x => x.index === i);
    if (b === "volume") return { to, name: `${mlSound(i)} volume`, get: () => r.volume ?? .78, live: (v) => mlSay({ do: "level", to, v }), keep: (v) => { P.rack[i].volume = v; if (ch) ch.volume = v; }, text: mlPct };
    if (b === "pan") return { to, name: `${mlSound(i)} pan`, get: () => ((r.pan || 0) + 1) / 2, live: (v) => mlSay({ do: "level", to, v }), keep: (v) => { P.rack[i].pan = v * 2 - 1; }, text: mlSide };
    if (b === "mute") return { to, name: `Mute ${mlSound(i)}`, on: () => !!(ch && ch.muted), set: (on) => api("PATCH", `/channels/${i}`, { mute: on }).then(loadChannels).catch(quietly) }; return null;
  }
  if (kind === "fx") {
    const it = lyItem(`fx:${a}:${b}`); if (!it) return null; const name = it.name || "Effect", edit_ = (more) => mixEdit([{ do: "effect", insert: i, slot: +b, ...more }]);
    if (c === "mix") return { to, name: `${name} mix`, get: () => it.mix ?? 1, live: (v) => mlSay({ do: "level", to, v }), keep: (v) => { const x = lyItem(`fx:${a}:${b}`); if (x) x.mix = v; }, text: mlPct };
    if (c === "on") return { to, name: `${name} on`, on: () => it.on !== false, set: (on) => edit_({ on }) }; return null;
  }
  if (kind === "knob") {
    const parts = to.slice(5).split(":"), id = parts.pop(), at = parts.join(":"), it = lyItem(at), k = it && (mlKnobs(at) || []).find(x => x.id === id); if (!k) return null; const own = lyOf(it.sound || it.preset || "");
    return { to, name: `${k.name}, ${it.name || (own ? own[0].name : "plugin")}`, param: k.param, many: k.many, text: k.text, get: () => (it.knobs || {})[id] ?? (own ? lyBase(own[0], own[1], id) : k.value ?? .5), live: (v) => mlSay({ do: "knob", at, id, v }),
      keep: (v) => { const x = lyItem(at); if (x) x.knobs = { ...(x.knobs || {}), [id]: v }; if (k.hosted) api("POST", "/hosted/knob", { at, id: +id, value: v }, { quiet: true }).catch(quietly); } };
  }
  return null;
}
const mlSide = (v) => { const n = Math.round((v * 2 - 1) * 100); return !n ? "Centre" : n < 0 ? `${-n}% left` : `${n}% right`; };
/** Its name even when it isn't there now: the sound changes, the bank moves. */
function mlName(to) {
  const m = /^(sel|bank|pick):(\w+)(?::(\w+))?$/.exec(to || ""); if (!to) return "Nothing"; if (to === "last") return "What you touched last";
  if (m && m[1] === "sel") return +m[2] ? `Knob ${m[2]} of the sound you play` : `${m[2][0].toUpperCase()}${m[2].slice(1)} of the sound you play`; if (m && m[1] === "bank") return `Mixer ${+m[2] + ML.bank * 8} ${m[3]}`; if (m && m[1] === "pick") return `Play sound ${+m[2] + ML.bank * 8}`; const t = P && mlTarget(to); return t ? t.name : "Something that isn't in this song";
}
const mlHas = (l) => l.to === "last" || /^(sel|bank|pick|do):/.test(l.to) || !!mlTarget(l.to);
function mlSrc(l) {  // what the thing in your hand is called
  const dev = ML.devs.find(d => d.name === l.dev), at = (dev ? dev.known : mlKnow(l.dev))?.lay.find(c => c.kind === l.kind && c.n === l.n && (l.kind !== "bend" || c.ch === l.ch)); if (at) return at.label;
  return l.kind === "cc" ? (l.n === 1 ? "Mod wheel" : l.n === 64 ? "Sustain pedal" : `Control ${l.n}`) : l.kind === "note" ? `Pad ${noteName(l.n)}` : l.kind === "bend" ? "Pitch wheel" : l.kind === "prog" ? `Program ${l.n + 1}` : ["Start", "Continue", "Stop"][l.n] || "Start";
}

// ── links ────────────────────────────────────────────────────────────────
const mlPlugged = (name) => ML.names.includes(name);
/** The same knob: by its controller, or on any if the one it was made with isn't plugged in. */
const mlSame = (l, s) => l.kind === s.kind && l.n === s.n && (l.ch === -1 || l.ch === s.ch) && (!l.dev || l.dev === s.dev || !mlPlugged(l.dev));
function mlPick(list, s) { const all = list.filter(l => mlSame(l, s)), own = all.filter(l => l.dev === s.dev); return own.length ? own : all; }
function mlLinks(s) { const song = mlPick((P && P.links) || [], s); if (song.length) return song; const all = mlPick(ML.kept.links, s); return all.length ? all : mlAuto(s); }
/** What it does by itself, on a controller that is known. */
function mlAuto(s) {
  const d = ML.devs.find(x => x.name === s.dev); if (!d || d.deck || !mlSet(d.name).auto) return []; if (s.kind === "start") return [{ id: `auto:${s.n}`, ...s, to: s.n === 2 ? "do:stop" : "do:play", auto: true }];
  const c = d.known && d.known.lay.find(x => x.kind === s.kind && x.n === s.n && (x.ch === -1 || x.ch === s.ch)); return c && c.to ? [{ id: `auto:${s.dev}:${s.kind}:${s.kind === "bend" ? s.ch : ""}:${s.n}`, dev: s.dev, kind: s.kind, ch: c.ch, n: s.n, to: c.to, turns: c.turns || "", auto: true }] : [];
}
/** A knob nobody knows takes the next main knob of the sound you play. */
function mlAdopt(s, seen) {
  const d = ML.devs.find(x => x.name === s.dev); if (!d || d.deck || !ML.ready || !mlSet(d.name).auto || (d.known && !d.known.rest) || s.kind !== "cc") return []; const vol = s.n === 7 ? "sel:volume" : s.n === 10 ? "sel:pan" : "";
  if (!vol && (mlSpoken(s.n) || new Set(seen.hist).size < 3 && !["twos", "offset", "sign"].includes(mlGuess(seen.hist)))) return []; let to = vol;
  if (!to) { const used = new Set([...ML.kept.links.filter(l => l.dev === d.name).map(l => l.to), ...(d.known ? d.known.lay.map(c => c.to) : [])]); for (let i = 1; i <= 8 && !to; i++) if (!used.has(`sel:${i}`)) to = `sel:${i}`; } if (!to) return [];
  const l = { id: uid("l"), dev: s.dev, kind: s.kind, ch: s.ch, n: s.n, to, name: "" }; ML.kept.links.push(l); mlKeep(); mlPanelAgain(); return [l];
}
function mlKeep() { ML.owned = ""; clearTimeout(ML.keepT); ML.keepT = setTimeout(() => api("PUT", "/controllers", ML.kept, { quiet: true }).catch(() => toast("The links couldn't be saved", true)), 250); }
const mlOfSong = (l) => ((P && P.links) || []).includes(l);
/** Sounds and plugins belong to a song; the mixer, the sound you play and the buttons to every song. */
const mlScope = (to) => (/^(knob|ch|fx):/.test(to) ? "song" : "all");
/** Make a link. The control's old one goes, unless `also`. */
function mlLink(s, to, { also = false, scope = mlScope(to), ...more } = {}) {
  const l = { id: uid("l"), dev: s.dev, kind: s.kind, ch: s.ch, n: s.n, to, name: mlName(to).slice(0, 120), ...more }, was = mlLinks(s).filter(x => x.to && x.to !== to)[0];
  const rest = (list) => list.filter(x => !(mlSame(x, s) && (x.dev === s.dev || !x.dev) && (!also || x.to === to)));
  // one more thing for a control that has some: they are all kept in one place, or the song's would hide the others
  let more_ = []; if (also) { const have = mlLinks(s).filter(x => x.to && x.to !== to); if (have.some(mlOfSong)) scope = "song"; else if (have.length && (scope === "song" || have[0].auto)) more_ = have.map(({ auto, ...x }) => ({ ...x, id: uid("l"), dev: s.dev, kind: s.kind, ch: s.ch, n: s.n, name: mlName(x.to).slice(0, 120) })); }
  const songs = P.links || [], fewer = rest(songs); if (scope === "song" || fewer.length !== songs.length) edit(() => (P.links = scope === "song" ? [...rest(P.links || []), ...more_, l] : rest(P.links || [])));
  if (scope === "all") { ML.kept.links = [...rest(ML.kept.links), ...more_, l]; mlKeep(); } ML.owned = ""; ML.run.delete(l.id); mlPanelAgain(); return { l, was: also ? null : was };
}
/** Take a link away. What a known controller does by itself comes back only if it wasn't that one. */
function mlUnlink(l) {
  if (l.auto) { ML.kept.links.push({ id: uid("l"), dev: l.dev, kind: l.kind, ch: l.ch, n: l.n, to: "", name: "" }); mlKeep(); }
  else if (mlOfSong(l)) edit(() => (P.links = P.links.filter(x => x.id !== l.id))); else { ML.kept.links = ML.kept.links.filter(x => x !== l); const s = { dev: l.dev, kind: l.kind, ch: l.ch, n: l.n }; if (l.dev && !mlPick(ML.kept.links, s).length && ML.devs.some(d => d.name === l.dev && !d.known)) ML.kept.links.push({ id: uid("l"), ...s, to: "", name: "" }); mlKeep(); }
  ML.owned = ""; mlPanelAgain();
}
/** Change one thing about a link. One that came by itself becomes yours. */
function mlChange(l, more) {
  if (l.auto) { const { auto, ...own } = l; l = { ...own, id: uid("l"), name: mlName(l.to).slice(0, 120), ...more }; ML.kept.links.push(l); mlKeep(); ML.open = l.id; }
  else if (mlOfSong(l)) edit(() => Object.assign(P.links.find(x => x.id === l.id), more)); else { Object.assign(l, more); mlKeep(); } ML.run.delete(l.id); ML.owned = ""; mlPanelAgain(); return l;
}
/** Every link that counts now, a known controller's own ones too. */
function mlAll() {
  const own = [...((P && P.links) || []), ...ML.kept.links], out = [...own]; for (const d of ML.devs) if (d.known && mlSet(d.name).auto) for (const c of d.known.lay) if (c.to) { const s = { dev: d.name, kind: c.kind, ch: c.ch === -1 ? 0 : c.ch, n: c.n }; if (!own.some(l => l.dev === d.name && l.kind === c.kind && l.n === c.n && (c.kind !== "bend" || l.ch === c.ch))) out.push(...mlAuto(s)); } return out;
}
const mlOn = (to) => mlAll().filter(l => l.to && (l.to === to || mlReal(l.to) === to) && (!l.dev || mlPlugged(l.dev) || !l.auto));

// ── a message from a controller ──────────────────────────────────────────
/** The rows nothing here took: keys to play. */
function mlRows(e) {
  if (!P) return e.rows; const rest = [], now = performance.now();
  for (const row of e.rows) {
    const [ago, s, n, v] = row, d = ML.devs[s >> 8], st = s & 255, k = st >= 250 ? "start" : { 128: "note", 144: "note", 176: "cc", 224: "bend", 192: "prog" }[st & 240]; if (!d || !k) { rest.push(row); continue; }
    const src = { dev: d.name, kind: k, ch: k === "start" ? 0 : st & 15, n: k === "bend" ? 0 : k === "start" ? st === 250 ? 0 : st === 251 ? 1 : 2 : n };
    if (!mlHear(d, src, k === "bend" ? v : (st & 240) === 128 ? 0 : v, k === "bend" ? (v << 7 | n) / 16383 : v / 127, now - ago)) rest.push(row);
  }
  return rest;
}
function mlHear(d, src, v, x, t) {
  const key = mlKey(src); let s = ML.seen.get(key);
  if (src.kind === "cc" && src.n >= 32 && src.n < 64 && !mlLinks(src).length) {  // the fine half of a knob that sends two numbers
    const top = ML.seen.get(mlKey({ ...src, n: src.n - 32 })); if (top && t - top.t < 8) { if (!ML.learn) mlMove(d, top.src, top, top.v, (top.v * 128 + v) / 16383); return true; }
  }
  if (!s) ML.seen.set(key, (s = { src, hist: [], n: 0 })); s.was = s.v; s.v = v; s.x = x; s.t = t; s.n++; if (src.kind === "cc") { s.hist.push(v); if (s.hist.length > 16) s.hist.shift(); if ((v > 12 && v < 52) || (v > 76 && v < 116)) s.plain = true; } mlFlash(src, x);
  if (src.kind !== "note" || v) { ML.last = { src, t: performance.now() }; }
  if (ML.learn) return mlTaught(d, src, s); if (djHere() && (DP.edit || d.deck || (src.kind !== "start" && DP.map.has(hx({ note: 144, cc: 176, bend: 224, prog: 192 }[src.kind] | src.ch, src.n))))) return false;
  return mlMove(d, src, s, v, x);
}
function mlMove(d, src, s, v, x) {
  let ls = mlLinks(src); if (!ls.length) ls = mlAdopt(src, s); if (!ls.length) return false; if (ls.every(l => !l.to)) return src.kind !== "note"; let hit = false;
  for (const l of ls) if (l.to) hit = mlRun(d, l, src, s, v, x) || hit; return hit || src.kind !== "note" || !!(d.known && !d.known.keys);
}
const ML_WAYS = ["twos", "offset", "sign"];
function mlRun(d, l, src, s, v, x) {
  const t = mlTarget(l.to); if (!t) return false; const how = l.turns || (s.plain ? "abs" : (s.how = s.how && s.how !== "abs" ? s.how : mlGuess(s.hist) || s.how || "")), endless = src.kind === "cc" && ML_WAYS.includes(how), down = mlPress(src.kind, v, s.was);
  if (t.fire) { if (endless) { const by = Math.sign(mlCount(v, how)); if (by && performance.now() - (s.fired || 0) > 60) { s.fired = performance.now(); t.fire(by); mlHud(t, null); } } else if (down) { t.fire(1); mlHud(t, null); } return true; }
  if (t.on) { const is = t.on(), want = endless ? mlCount(v, how) > 0 : l.press === "hold" ? (src.kind === "note" ? v > 0 : v >= 64) : l.press === "follow" ? v >= 64 : src.kind === "note" || src.kind === "prog" || l.press === "flip" || v === 127 || v === 0 ? (down ? !is : is) : v >= 64; if (want !== is && performance.now() - (s.fired || 0) > 90) { s.fired = performance.now(); t.set(want); mlHud({ ...t, text: () => (want ? "On" : "Off") }, want ? 1 : 0); } return true; }
  const now = ML.now.get(t.to), cur = now ? now.v : t.get(); let r = ML.run.get(l.id); if (!r) ML.run.set(l.id, (r = {})); if (cur === undefined || isNaN(cur)) return true;
  if (src.kind === "note") { if (v) mlPut(t, Math.abs(cur - (l.hi ?? 1)) < .01 ? l.lo ?? 0 : l.hi ?? 1, l); return true; } if (src.kind === "prog" || src.kind === "start") return true;
  if (endless) { const by = mlCount(v, how); if (!by) return true; r.pos = r.to === t.to && r.pos !== undefined && r.out !== undefined && Math.abs(r.out - cur) < .006 ? r.pos : mlBack(cur, l); r.pos = mlClamp(r.pos + by / (t.many > 1 ? Math.max(24, t.many * 3) : 127)); r.to = t.to; r.out = mlShape(r.pos, l); mlPut(t, r.out, l); return true; }
  if (r.to !== t.to || (r.out !== undefined && Math.abs(r.out - (r.goal ?? cur)) > .006) || (r.out !== undefined && !r.ease && Math.abs(r.out - cur) > .006)) r.on = false; r.to = t.to;
  const got = mlTake(r, x, mlBack(cur, l), l.take || mlSet(d.name).take || "scale"); if (got === null) { mlHud(t, cur, x, "Turn on to pick it up"); return true; } r.out = mlShape(got, l); mlPut(t, r.out, l, r.on ? null : x); return true;
}
/** A value under a hand: heard and seen now, kept in the song at rest. */
function mlPut(t, v, l, ghost = null) {
  const r = l && ML.run.get(l.id); if (l && l.smooth && r) { r.goal = v; if (!r.ease) { let cur = (ML.now.get(t.to) || { v: t.get() }).v; const k = 1 - Math.exp(-12 / (l.smooth / 3)); r.ease = setInterval(() => { cur += (r.goal - cur) * k; if (Math.abs(r.goal - cur) < .002) { cur = r.goal; clearInterval(r.ease); r.ease = 0; r.goal = undefined; } mlGo(t, cur, ghost); }, 12); } return; } mlGo(t, v, ghost);
}
function mlGo(t, v, ghost) { if (!Number.isFinite(v)) return; v = mlClamp(v); ML.now.set(t.to, { v, t, at: performance.now() }); t.live(v); mlShow(t.to, v); mlTouch(t.to, v); mlHud(t, v, ghost); mlRest(); }
function mlRest() { ML.since = ML.since || performance.now(); clearTimeout(ML.commitT); ML.commitT = setTimeout(mlCommit, performance.now() - ML.since > 4000 ? 0 : 340); }
/** Your hand rests: all that moved goes into the song, as one step to undo. */
function mlCommit() {
  clearTimeout(ML.commitT); ML.since = 0; const all = [...ML.now.values()]; ML.now.clear(); const some = all.filter(x => !x.t.own); if (some.length && P) edit(() => { for (const { t, v } of some) t.keep(+v.toFixed(5)); });
}
/** The control on the screen moves along, wherever it is drawn. */
function mlShow(to, v) {
  for (const n of mlNodes(to)) { if (n.classList.contains("held")) continue; if (n.tagName === "INPUT") { n.value = v; n.style.setProperty("--p", v); } else if (n.set) n.set(/:pan$/.test(to) ? v * 2 - 1 : v); }
  if (to.startsWith("knob:")) { const cut = to.lastIndexOf(":"), at = to.slice(5, cut), id = to.slice(cut + 1); for (const f of LY.faces) if (f.at === at) { f.moving = { ...f.moving, [id]: v }; f.touch = performance.now(); } for (const f of HZ.faces) if (f.at === at && f.params) { const p = f.params.find(q => String(f.fl ? q.param : q.id) === id); if (p) { p.value = v; f.dirty = f.moved = true; f.sent = performance.now(); } } }
}
function mlNodes(to) {
  if (to.startsWith("knob:")) { const cut = to.lastIndexOf(":"); return $$(`[data-at="${CSS.escape(to.slice(5, cut))}"] [data-id="${CSS.escape(to.slice(cut + 1))}"]`); } return $$(`[data-ml="${CSS.escape(to)}"]`);
}
/** What on the screen is under the mouse, as a target. */
function mlUnder(e) {
  const n = e.target.closest && e.target.closest("[data-ml], [data-id], canvas.sk-pic"); if (!n) return null; if (n.dataset.ml) return { to: n.dataset.ml, node: n }; if (n.mlAt) { const to = n.mlAt(e); return to ? { to, node: n, at: e } : null; }
  const box = n.dataset.id && n.closest("[data-at]"); return box && box.dataset.at !== "try" ? { to: `knob:${box.dataset.at}:${n.dataset.id}`, node: n } : null;
}

// ── what the actions do ──────────────────────────────────────────────────
function mlChoose(i) { const c = CH[i]; if (!c) return; playWith(c.index); toast(`${c.name} plays now`); }
function mlStep(by) { if (!CH.length) return; const i = CH.findIndex(c => c.index === playNow()); mlChoose((i + by + CH.length) % CH.length); }
function mlPreset(by) { const c = chan(), it = c && P.rack[c.index], own = it && lyOf(it.sound); if (!own) return c && nextSound(c, by); const f = lyOpen(`ch:${c.index}`); if (!f) return; lyPick(f, f.preset + by); LY.faces.delete(f); f.gone = true; toast(P.rack[c.index].name); }
function mlBank(by) { const most = Math.max(0, Math.ceil((Math.max(P.rack.length, MX.length - 1, 8)) / 8) - 1); ML.bank = Math.max(0, Math.min(most, ML.bank + by)); ML.run.clear(); ML.lit.clear(); toast(`Mixer ${ML.bank * 8 + 1} to ${ML.bank * 8 + 8}`); mlPanelAgain(); }
function mlTap() { const now = performance.now(); ML.taps = [...(ML.taps || []).filter(t => now - t < 6000 && now - (ML.taps.at(-1) || 0) < 2000), now].slice(-9); const n = ML.taps.length - 1; if (n >= 2) dialSet(Math.round(60000 * n / (now - ML.taps[0])), true); else toast("Keep tapping"); }
function mlRecord() { if (view === "record") return $("#rec-go").click(); keyRecToggle(KR.on ? KR.lane : rackLane()); }

// ── learning ─────────────────────────────────────────────────────────────
/** Link mode. `to`: what was already chosen (one thing, and it's over once it is linked). */
function mlLearn(to = null, src = null) {
  if (ML.learn && !to && !src) return mlLearnEnd(); dismiss(); closePop(); $("#menu").hidden = true; if (ML.learn) mlLearnEnd(true); mlCommit(); ML.learn = { picks: to ? [to] : [], src, once: !!to || !!src, n: new Map(), done: 0, last: "", lastT: 0 }; mlButton(); document.body.classList.add("mapping"); mlBar(); mlMarks(); ML.markT = setInterval(mlMarks, 200); findKeyboards();
}
function mlLearnEnd(quiet_) { const l = ML.learn; if (!l) return; ML.learn = null; clearInterval(ML.markT); $("#ml-marks")?.remove(); document.body.classList.remove("mapping"); const b = $("#ml-bar"); if (b) { b.classList.add("away"); setTimeout(() => b.remove(), 380); } mlButton(); if (!quiet_ && l.done > 1) toast(`${l.done} links made`); }
function mlBar(said) {
  let b = $("#ml-bar:not(.away)"); const l = ML.learn; if (!b) { $("#ml-bar")?.remove(); b = el("div"); b.id = "ml-bar"; b.setAttribute("role", "status"); b.append(el("i", "ml-hand"), el("span"), btn("Done", "btn", () => mlLearnEnd())); document.body.append(b); } const words = $("span", b), one = l.picks[0];
  const [head, small] = said || (one ? [`Move a control for ${mlName(one)}`, !ML.devs.length ? "No controller is plugged in yet. FruityLang finds it as soon as it is" : l.picks.length > 1 ? `Then ${l.picks.slice(1, 4).map(mlName).join(", ")}${l.picks.length > 4 ? " and more" : ""}` : "A knob, a fader, a button or a pad"] : l.src ? [`${mlSrc(l.src)} is waiting`, "Click what it should move"] : ["Click a knob here, then move one on your controller", "Or move yours first. Click several to link them in the same order. Esc when you're done"]);
  if (words.dataset.said === head + small) return; words.dataset.said = head + small; words.replaceChildren(el("b", "", head), el("small", "", small)); spring(words, [{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], { ms: 380 }); $("button", b).textContent = l.once && !l.done ? "Cancel" : "Done";
}
/** What can be linked glows; what is linked says to what. */
function mlMarks() {
  if (!ML.learn) return; let box = $("#ml-marks"); if (!box) { box = el("div"); box.id = "ml-marks"; document.body.append(box); } const all = new Map(); for (const l of [...mlAll()].sort((a, b) => mlPlugged(b.dev) - mlPlugged(a.dev))) if (l.to) { const r = mlReal(l.to); if (r && !all.has(r)) all.set(r, l); } const out = [];
  for (const n of $$("[data-ml], [data-at] [data-id]")) {
    const r = n.getBoundingClientRect(); if (r.width < 4 || r.height < 4 || r.bottom < 0 || r.right < 0 || r.top > innerHeight || r.left > innerWidth) continue; const x = r.left + r.width / 2, y = r.top + r.height / 2, over = document.elementFromPoint(x, y); if (!over || !(n.contains(over) || over.contains(n))) continue;
    const seen = (px, py) => { const o = document.elementFromPoint(px, py); return !o || n.contains(o) || o.contains(n); }; let top = r.top, bottom = r.bottom, left = r.left, right = r.right; while (top < y && !seen(x, top + 4)) top += 6; while (bottom > y && !seen(x, bottom - 4)) bottom -= 6; while (left < x && !seen(left + 4, y)) left += 6; while (right > x && !seen(right - 4, y)) right -= 6;  // only the part that isn't under something
    const u = mlUnder({ target: n }); if (!u) continue; const i = ML.learn.picks.indexOf(u.to), l = all.get(u.to), m = el("i", (l ? "has" : "") + (i >= 0 ? " picked" : "")); m.style.cssText = `left:${left - 3}px;top:${top - 3}px;width:${right - left + 6}px;height:${bottom - top + 6}px`; if (i >= 0) m.append(el("b", "", ML.learn.picks.length > 1 ? `${i + 1}` : "?")); else if (l) m.append(el("b", "", mlSrc(l))); out.push(m);
  }
  box.replaceChildren(...out);
}
function mlPicked(u) {
  const l = ML.learn, i = l.picks.indexOf(u.to); if (l.src) { mlMade(l.src, u.to, u.node); l.src = null; if (l.once) return mlLearnEnd(); return mlBar(); }
  if (i >= 0) l.picks.splice(i, 1); else { l.picks.push(u.to); l.once = false; } mlBar(); mlMarks(); if (u.node) squash(u.node.tagName === "CANVAS" ? null : u.node);
}
/** Something was moved while linking. True: it is for us. */
function mlTaught(d, src, s) {
  const l = ML.learn, key = mlKey(src), now = performance.now(); if (key === l.last && now - l.lastT < 900) { l.lastT = now; return true; } if (src.kind === "note" && !s.v) return true;
  const n = (l.n.get(key) || 0) + 1; l.n.set(key, n); if (src.kind === "bend" && Math.abs(s.x - .5) < .08) return true; if (src.kind === "cc" && n < 2 && s.v !== 127) return true;  // one lone message can be a knob that shakes
  if (src.kind === "cc" && s.v === 0 && s.was === 127) return true; l.last = key; l.lastT = now;
  if (!l.picks.length) { l.src = src; mlBar(); return true; } const to = l.picks.shift(); mlMade(src, to, mlNodes(to)[0]); if (l.once && !l.picks.length) { mlLearnEnd(); return true; } mlMarks(); return true;
}
function mlMade(src, to, node) {
  const { was } = mlLink(src, to), name = mlSrc(src); if (ML.learn) { ML.learn.done++; if (ML.learn.picks.length || !ML.learn.once) mlBar(ML.learn.picks.length ? null : [`${name} moves ${mlName(to)}`, was ? `It no longer moves ${mlName(was.to)}. Click the next one, or press Esc` : "Click the next one, or press Esc"]); if (ML.learn.once) toast(`${name} moves ${mlName(to)}${was ? `, not ${mlName(was.to)} any more` : ""}`); }
  if (node) { const r = node.getBoundingClientRect(); if (r.width && r.width < 400) sparkle(r.left + r.width / 2, r.top + r.height / 2, "#a6f04f", 22); }
}
/** The right-click menu of anything that can be linked. */
function mlMenu(to) {
  const t = mlTarget(to); if (!t) return null; const has = mlOn(to), last = ML.last && performance.now() - ML.last.t < 20000 ? ML.last.src : null, rows = [], head = el("div", "ml-menu"); head.append(el("b", "", t.name), el("small", "", has.length ? `Linked to ${has.map(mlSrc).join(", ")}` : "Not linked to a controller")); rows.push(head, ["Link to a controller", () => mlLearn(to)]);
  if (last && !has.some(l => mlSame(l, last))) rows.push([`Link to ${mlSrc(last)}, the one you just moved`, () => { ML.learn = null; const { was } = mlLink(last, to); toast(`${mlSrc(last)} moves ${t.name}${was ? `, not ${mlName(was.to)} any more` : ""}`); }]);
  const auto = mlAutomates(to); if (auto) rows.push(["Automate it", () => automate(auto, mlFree(t.name), t.get())]); if (has.length) rows.push(["Unlink", () => { has.forEach(mlUnlink); toast(`${t.name} is unlinked`); }, "danger"]); if (ML.devs.length || has.length) rows.push(["All links", () => mlOpen()]); return rows;
}

// ── your movement as automation ──────────────────────────────────────────
/** What an automation clip has to point at, to move this. */
function mlAutomates(to) {
  const [kind, a, b] = to.split(":"), t = mlTarget(to); if (!t || !t.get) return null; if (kind === "mix" && (b === "volume" || b === "pan")) return { on: "mixer", index: +a, param: b }; if (kind === "ch" && (b === "volume" || b === "pan")) return { on: "channel", index: +a, param: b };
  if (kind !== "knob" || t.param === undefined) return null; return a === "ch" ? { on: "channel", index: +b, param: +t.param } : { on: "effect", index: +b, slot: +to.split(":")[3], param: +t.param };
}
const mlFree = (name) => { const has = new Set(P.automation.map(a => a.name)); let n = name.slice(0, 48), i = 2; while (has.has(n)) n = `${name.slice(0, 44)} ${i++}`; return n; };
function mlWriting(on) { if (ML.write && !on) mlWritten(); ML.write = on; mlPanelAgain(); $("#midi-btn").classList.toggle("write", on); $("#midi-btn").hidden = false; toast(on ? (playing ? "Turn a knob: it is written into the playlist" : "Play the song and turn a knob: it is written into the playlist") : "Automation isn't written any more"); if (!on) mlButton(); }
/** Something moved, by a controller or the mouse. */
function mlTouch(to, v) {
  if (!to || to.includes(":try:")) return; ML.touched = to; if (!ML.write || !playing || mode !== "song" || !mlAutomates(to)) return; const beat = (bar + frac) * 4; let t = ML.tape.get(to);
  if (t && beat < t.at(-1)[0] - .5) { mlTaped(to, t); t = null; } if (!t) { ML.tape.set(to, (t = [])); t.from = mlTarget(to).get(); mlHud(mlTarget(to), v, null, "Writing it into the playlist"); } if (t.length && beat <= t.at(-1)[0]) t.at(-1)[1] = v; else t.push([beat, v]);
}
function mlWritten() { const all = [...ML.tape]; ML.tape.clear(); for (const [to, t] of all) mlTaped(to, t); }
/** One movement goes onto the playlist: into the clip that is there, or a new one. */
function mlTaped(to, pts) {
  const target = mlAutomates(to), from = pts.from ?? pts[0][1]; if (!target || !P) return; if (pts.length < 2) pts = [pts[0], [pts[0][0] + .25, pts[0][1]]]; const thin = mlThin(pts), first = thin[0][0] / 4, last = thin.at(-1)[0] / 4, same = (x) => x.on === target.on && x.index === target.index && (x.slot ?? null) === (target.slot ?? null) && String(x.param) === String(target.param);
  const mine = P.automation.filter(a => same(a.target)), over = mine.filter(a => a.start < last - 1e-6 && a.start + a.bars > first + 1e-6).sort((a, b) => a.start - b.start), into = over[0], num = (x) => +x.toFixed(4); let id;
  edit(() => {
    if (into) {
      // written over one that is already there: that one grows to hold it, and takes in any others it reaches
      const start = Math.min(into.start, Math.floor(first)), end = Math.max(...over.map(a => a.start + a.bars), Math.ceil(last - 1e-6)); let line = []; for (const a of over) { const own = a.points.map(([b, v, t]) => [b + (a.start - start) * 4, v, t || 0]); line = [...line, ...own.filter(p => !line.length || p[0] > line.at(-1)[0])]; }
      if (over.length > 1) P.automation = P.automation.filter(a => a === into || !over.includes(a)); if ([...P.clips, ...P.automation, ...(P.outside || [])].some(c => c !== into && c.lane === into.lane && c.start < end && c.start + c.bars > start)) into.lane = mlLane(); while (P.lanes.length <= into.lane) P.lanes.push({ name: `Track ${P.lanes.length + 1}`, mute: false });
      id = into.id; into.start = start; into.bars = end - start; into.points = line; into.points = mlInto(into.points, thin.map(([b, v]) => [b - into.start * 4, v])).map(([b, v, t]) => [num(Math.max(0, b)), num(v), t || 0]); return; }
    const start = Math.floor(first), bars = Math.max(1, Math.ceil(last - 1e-6) - start), fresh = thin.map(([b, v]) => [num(b - start * 4), num(v), 0]); if (fresh[0][0] > .02) fresh.unshift([0, num(from), 0], [num(fresh[0][0] - .01), num(from), 0]); else fresh[0][0] = 0; if (fresh.at(-1)[0] < bars * 4) fresh.push([bars * 4, fresh.at(-1)[1], 0]);
    const free = mine.find(a => !mine.some(o => o.lane === a.lane && o.start < start + bars && o.start + o.bars > start)), lane = free ? free.lane : mlLane(start, bars), name = mlFree(mlTarget(to).name); while (P.lanes.length <= lane) P.lanes.push({ name: `Track ${P.lanes.length + 1}`, mute: false }); if (!free) P.lanes[lane].name = name.slice(0, 24); id = uid("a"); P.automation.push({ id, name, target, lane, start, bars, points: fresh });
  });
  if (view === "playlist") requestAnimationFrame(() => landClips([id])); toast(`${mlName(to)} is on the playlist`);
}
const mlLane = () => { const busy = new Set([...P.clips, ...P.automation, ...(P.outside || [])].map(c => c.lane)); let i = 0; while (busy.has(i)) i++; return i; };

// ── a word while something moves ─────────────────────────────────────────
function mlHud(t, v, ghost = null, hint = "") {
  if (!t) return; let h = $("#ml-hud"); if (!h) { h = el("div"); h.id = "ml-hud"; h.innerHTML = '<svg viewBox="0 0 44 44"><path class="rail" pathLength="100" d="M10.7 35.3a16 16 0 1 1 22.6 0"/><path class="arc" pathLength="100" d="M10.7 35.3a16 16 0 1 1 22.6 0"/><g><path d="M22 9v7"/></g><g class="ghost"><path d="M22 2v4"/></g></svg><span><b></b><small></small></span>'; document.body.append(h); }
  h.classList.toggle("plain", v === null); h.classList.toggle("off", ghost === null); if (v !== null) h.style.setProperty("--p", v); if (ghost !== null) h.style.setProperty("--g", ghost); $("b", h).textContent = t.name; $("small", h).textContent = hint || (v === null ? "" : t.text ? t.text(v) : mlPct(v)); h.classList.toggle("write", ML.write && playing); if (!h.classList.contains("show")) { void h.offsetWidth; h.classList.add("show"); } clearTimeout(h.t); h.t = setTimeout(() => h.classList.remove("show"), 1100);
}

// ── its picture, and the panel ───────────────────────────────────────────
/** What a controller has: as its maker built it, or what has been moved so far. */
function mlLay(d) { if (d.known) { const more = [...ML.seen.values()].filter(s => s.src.dev === d.name && s.src.kind === "cc" && !mlSpoken(s.src.n) && !d.known.lay.some(c => c.kind === "cc" && c.n === s.src.n)); return [...d.known.lay, ...more.map(s => mlLooks(s))]; }
  const own = ML.kept.links.concat(P.links || []).filter(l => l.dev === d.name && l.kind !== "start").map(l => ({ ...l, t: l.kind === "note" ? "button" : "knob" })), seen = [...ML.seen.values()].filter(s => s.src.dev === d.name && (s.src.kind === "cc" || s.src.kind === "bend")).map(mlLooks), out = []; for (const c of [...own, ...seen]) if (!out.some(o => o.kind === c.kind && o.n === c.n && (o.ch === c.ch || o.ch === -1))) out.push(c); return out; }
const mlLooks = (s) => ({ ...s.src, t: s.src.kind === "bend" ? "fader" : s.hist.length && s.hist.every(v => v === 0 || v === 127) && s.hist.length > 1 ? "button" : "knob", label: mlSrc(s.src) });
function mlPicture(d, small) {
  const box = el("div", "ml-pic"), rows = []; for (const c of mlLay(d)) { const fam = c.t + (c.label || "").replace(/ \d+$/, ""), row = rows.at(-1); if (row && (row.fam === fam || row.t === c.t && c.t === "button" && row.loose && !/ \d+$/.test(c.label || "")) && row.list.length < 16) row.list.push(c); else rows.push({ fam, t: c.t, loose: !/ \d+$/.test(c.label || ""), list: [c] }); }
  for (const r of rows.slice(0, small ? 4 : 20)) { const line = el("div", "ml-line"); for (const c of r.list) { const src = { dev: d.name, kind: c.kind, ch: c.ch === -1 ? 0 : c.ch, n: c.n }, k = small ? el("i", "ml-c " + c.t) : btn("", "ml-c " + c.t, (e) => mlAsk(e, src), ""); k.dataset.src = `${d.name}|${c.kind}|${c.kind === "bend" ? c.ch : ""}|${c.n}`; k.append(el("u")); const ls = mlLinks(src).filter(l => l.to); k.classList.toggle("has", ls.length > 0); if (!small) { const s = ML.seen.get(mlKey(src)); if (s) k.style.setProperty("--p", s.x); k.title = `${mlSrc(src)}: ${ls.length ? ls.map(l => mlName(l.to)).join(", ") : "nothing yet"}`; k.ariaLabel = k.title; } line.append(k); } box.append(line); }
  if (d.known ? d.known.keys : !d.deck) { const keys = el("div", "ml-keys"); for (let i = 0; i < 14; i++) keys.append(el("i", [0, 3, 7, 10].includes(i % 14) ? "" : "black")); box.append(keys); } return box;
}
/** The picture moves with your hand. */
function mlFlash(src, x) {
  if ($("#pop").hidden && !$("#ml-card")) { const b = $("#midi-btn"); if (!b.t) { b.classList.add("hit"); b.t = setTimeout(() => { b.classList.remove("hit"); b.t = 0; }, 120); } return; }
  for (const k of $$(`[data-src="${CSS.escape(`${src.dev}|${src.kind}|${src.kind === "bend" ? src.ch : ""}|${src.n}`)}"]`)) { k.style.setProperty("--p", x); k.classList.toggle("down", x > 0); k.classList.add("moved"); clearTimeout(k.t); k.t = setTimeout(() => k.classList.remove("moved"), 500); }
}
/** What should this knob or button do? */
function mlAsk(e, src, also) {
  const pick = (to) => { $("#menu").hidden = true; mlLink(src, to, { also }); toast(`${mlSrc(src)}: ${mlName(to)}`); }, group = (title, list) => { const g = el("div", "ml-acts"); g.append(el("h5", "", title), ...list.map(([to, t]) => btn(t || ML_DO[to][0], mlLinks(src).some(l => l.to === to) ? "on" : "", () => pick(to)))); return g; }, all = el("div", "ml-ask");
  all.append(btn("Click it on the screen", "ml-screen", () => { $("#menu").hidden = true; closePop(); mlLearn(null, src); }), group("The sound you play", [...[1, 2, 3, 4, 5, 6, 7, 8].map(i => [`sel:${i}`, `Knob ${i}`]), ["sel:volume", "Volume"], ["sel:pan", "Pan"]]), group("Mixer", [...[1, 2, 3, 4, 5, 6, 7, 8].map(i => [`bank:${i}:volume`, `Track ${i}`]), ["mix:0:volume", "Master"]]),
    group("Buttons", ["do:play", "do:stop", "do:record", "do:metro", "do:loop", "do:patsong", "do:write", "do:tap", "do:next", "do:prev", "do:preset+", "do:preset-", "do:bank+", "do:bank-", "do:undo", "do:redo", "do:save"].map(k => [k])), group("More", [["do:tempo", "Tempo"], ["last", "What you touched last"], ...VIEWS.map(v => [`do:view:${v}`, `Open ${VIEW_NAME[v]}`])]));
  openMenu(e, [all]); $("#menu").style.top = Math.max(8, Math.min(e.clientY, innerHeight - $("#menu").offsetHeight - 8)) + "px";
}
const mlIsOpen = () => !$("#pop").hidden && $("#pop").classList.contains("ml-pop");
function mlPanelAgain() { if (!mlIsOpen() || ML.againT) return; ML.againT = requestAnimationFrame(() => { ML.againT = 0; if (mlIsOpen() && !$(".ml-more input:active", $("#pop"))) { const l = $(".ml-list"), y = l ? l.scrollTop : 0, p = $("#pop").scrollTop; $("#pop").replaceChildren(...mlPanel()); if ($(".ml-list")) $(".ml-list").scrollTop = y; $("#pop").scrollTop = p; } }); }
function mlOpen(from) { const b = from || ($("#midi-btn").hidden ? $("#settings-btn") : $("#midi-btn")); if (mlIsOpen() && !from) return closePop(); $("#ml-card")?.remove(); openPop(b, mlPanel(), "ml-pop"); }
function mlPanel() {
  const head = el("div", "ml-head"); head.append(el("h3", "", "Controllers"), el("span", "grow"), btn("Write automation", "btn ml-write" + (ML.write ? " on" : ""), () => mlWriting(!ML.write), "While the song plays, whatever you turn is written into the playlist"), btn("Link", "btn hot", () => mlLearn(), "Click a knob here, move one there (Ctrl+L)")); const out = [head];
  if (!ML.devs.length) { const p = el("p", "ml-none", "Plug in a MIDI controller. FruityLang finds it by itself and sets it up."); out.push(p); }
  for (const d of ML.devs) {
    const c = el("section", "ml-dev"), top = el("header"), set = mlSet(d.name), keep = (more) => { ML.kept.devices[d.name] = { ...mlSet(d.name), ...more }; ML.run.clear(); mlKeep(); mlPanelAgain(); }; top.append(el("i", "ml-dot"), el("b", "", d.name), el("small", "", d.known ? `Known: ${d.known.name}` : d.deck ? "DJ controller" : "Learns as you turn")); c.append(top, el("small", "ml-does", mlDoes(d) + ".")); const pic = mlPicture(d); if (pic.childNodes.length) c.append(pic);
    if (!d.deck) { const row = el("div", "ml-opts"); row.append(toggle("Set it up by itself", set.auto, (v) => keep({ auto: v })), mlSeg([["scale", "Glide", "The value moves along slowly until your knob and it agree"], ["pickup", "Pick up", "Nothing happens until your knob passes the value"], ["jump", "Jump", "The value goes where your knob is at once"]], set.take, (take) => keep({ take }), "When a knob isn't where the value is")); c.append(row); } out.push(c);
  }
  const mine = [...(P.links || []), ...ML.kept.links.filter(l => l.to)], list = el("div", "ml-list"); if (mine.length) { list.append(el("h4", "", "Your links"), ...mine.map(mlRowOf)); out.push(list); const off = ML.kept.links.some(l => !l.to); const foot = el("div", "ml-foot"); foot.append(btn("Remove every link", "text danger", (e) => openMenu(e, [["Remove them all", () => { if ((P.links || []).length) edit(() => (P.links = [])); ML.kept.links = []; mlKeep(); mlPanelAgain(); toast("The links are gone. Your controller is as FruityLang set it up"); }, "danger"]]))); if (off) foot.prepend(btn("Bring back what I switched off", "text", () => { ML.kept.links = ML.kept.links.filter(l => l.to); mlKeep(); mlPanelAgain(); })); out.push(foot); }
  else if (ML.devs.length) out.push(el("small", "", "Click any part of the picture to choose what it does. Or right-click a knob anywhere in FruityLang and link it.")); return out;
}
function mlSeg(some, now, set, title) { const s = el("div", "seg"); s.title = title || ""; s.append(...some.map(([v, t, tip]) => btn(t, v === now ? "on" : "", () => set(v), tip))); return s; }
function mlRowOf(l) {
  const box = el("div", "ml-link" + (mlHas(l) ? "" : " lost") + (l.dev && !mlPlugged(l.dev) ? " out" : "")), row = btn("", "ml-row", () => { ML.open = ML.open === l.id ? "" : l.id; mlPanelAgain(); }, "Click to change it"), s = { dev: l.dev, kind: l.kind, ch: Math.max(0, l.ch), n: l.n }; row.dataset.src = `${l.dev}|${l.kind}|${l.kind === "bend" ? l.ch : ""}|${l.n}`; row.append(el("span", "ml-from", mlSrc(l)), el("i", "ml-arrow"), el("b", "", mlHas(l) ? mlName(l.to) : l.name || mlName(l.to)), el("em", "", mlOfSong(l) ? "This song" : "")); box.append(row);
  if (ML.open !== l.id) return box; const more = el("div", "ml-more"), t = mlTarget(l.to), t_ = t || {}, line = (name, ...nodes) => { const r = el("div", "ml-set"); r.append(el("span", "", name), ...nodes); more.append(r); };
  const range = (v, set, min = 0, max = 1, words = mlPct) => { const i = el("input"), r = el("small", "", words(v)); i.type = "range"; i.min = min; i.max = max; i.step = (max - min) / 200; i.value = v; i.style.setProperty("--p", (v - min) / (max - min)); i.oninput = () => { r.textContent = words(+i.value); i.style.setProperty("--p", (i.value - min) / (max - min)); }; i.onchange = () => set(+i.value); return [i, r]; };
  line("Does", btn(mlHas(l) ? mlName(l.to) : "Choose", "btn", (e) => mlAsk(e, s)), btn("Also", "btn", (e) => mlAsk(e, s, true), "One control can move several things"));
  if (l.dev) line("On", el("small", "", `${l.dev}${mlPlugged(l.dev) ? "" : ", not plugged in"}. ${l.kind === "cc" ? `CC ${l.n}` : l.kind === "note" ? `Note ${l.n}` : mlSrc(l)}${l.ch < 0 ? "" : `, channel ${l.ch + 1}`}`));
  if (t_.get || !t) {
    const say = t_.text || mlPct; if (l.kind !== "prog" && l.kind !== "start") { line("From", ...range(l.lo ?? 0, (lo) => mlChange(l, { lo }), 0, 1, say)); line("To", ...range(l.hi ?? 1, (hi) => mlChange(l, { hi }), 0, 1, say)); line("Turned round", mlSeg([[false, "No"], [true, "Yes"]], (l.lo ?? 0) > (l.hi ?? 1), (on) => on !== ((l.lo ?? 0) > (l.hi ?? 1)) && mlChange(l, { lo: l.hi ?? 1, hi: l.lo ?? 0 }))); }
    if (l.kind === "cc" || l.kind === "bend") { line("Bend", ...range(l.curve ?? 0, (curve) => mlChange(l, { curve }), -1, 1, (v) => (Math.abs(v) < .03 ? "Straight" : v > 0 ? "Fine at the bottom" : "Fine at the top"))); line("Smooth", ...range(l.smooth ?? 0, (v) => mlChange(l, { smooth: Math.round(v) }), 0, 1000, (v) => (v < 5 ? "Off" : `${Math.round(v)} ms`))); line("Takes over", mlSeg([["", "As set"], ["scale", "Glide"], ["pickup", "Pick up"], ["jump", "Jump"]], l.take || "", (take) => mlChange(l, { take }))); }
  }
  if (l.kind === "cc") line("Kind of knob", mlSeg([["", "Find out"], ["abs", "Plain"], ["twos", "Endless 1"], ["offset", "Endless 2"], ["sign", "Endless 3"]], l.turns || "", (turns) => mlChange(l, { turns }), "Endless knobs count their steps in one of three ways")); if (t_.on) line("A press", mlSeg([["", "Flips it"], ["hold", "On while held"], ["follow", "Follows its light"]], l.press === "flip" ? "" : l.press || "", (press) => mlChange(l, { press })));
  line("Works in", mlSeg([["all", "Every song"], ["song", "This song"]], mlOfSong(l) ? "song" : "all", (scope) => { const { id, ...rest } = l; mlUnlinkOnly(l); const to = l.to, made = mlLink(s, to, { scope, also: true, ...Object.fromEntries(["lo", "hi", "curve", "smooth", "take", "turns", "press"].filter(k => rest[k] !== undefined).map(k => [k, rest[k]])) }); ML.open = made.l.id; mlPanelAgain(); })); more.append(btn("Remove this link", "text danger", () => mlUnlink(l))); box.append(more); return box;
}
function mlUnlinkOnly(l) { if (mlOfSong(l)) edit(() => (P.links = P.links.filter(x => x.id !== l.id))); else { ML.kept.links = ML.kept.links.filter(x => x !== l); mlKeep(); } }

// ── what the sound engine and the lights are told ────────────────────────
setInterval(() => {
  if (!P || !LIVE || LIVE.readyState !== 1 || !ML.devs.length) return;
  if (ML.live !== LIVE) { ML.live = LIVE; ML.owned = ""; ML.lit.clear(); } const all = mlAll(), st = { cc: 176, note: 144 };
  const ports = ML.devs.map(d => ({ still: !d.deck && !!d.known && !d.known.keys, rows: ML.learn ? Array.from({ length: 2048 }, (_, i) => [144 | i >> 7, i & 127]) : all.filter(l => l.to && st[l.kind] && (l.dev === d.name || !l.dev || !mlPlugged(l.dev))).flatMap(l => (l.ch === -1 ? Array.from({ length: 16 }, (_, c) => c) : [l.ch]).map(c => [st[l.kind] | c, l.n])) })), sig = JSON.stringify(ports);
  if (sig !== ML.owned) { ML.owned = sig; mlSay({ do: "midi-own", ports }); }
  for (const d of ML.devs) {  // its buttons show what is on
    if (!d.known || !d.known.lit) continue; const rows = []; for (const c of d.known.lay) { if (c.t !== "button") continue; const s = { dev: d.name, kind: c.kind, ch: 0, n: c.n }, l = mlLinks(s).find(x => x.to), t = l && !ML_DO[l.to] && mlTarget(l.to), pick = l && /^pick:(\d)$/.exec(l.to), on = !!(l && (ML_LIT[l.to] ? ML_LIT[l.to]() : pick ? (CH[+pick[1] + ML.bank * 8 - 1] || {}).index === playNow() && CH.length : t && t.on && t.on())), key = mlKey(s); if (ML.lit.get(key) !== on) { ML.lit.set(key, on); rows.push([(c.kind === "cc" ? 176 : 144) | (c.ch > 0 ? c.ch : 0), c.n, on ? 127 : 0]); } } if (rows.length) mlSay({ do: "light", port: d.port, rows });
  }
}, 250);
setInterval(() => { if (ML.tape.size && !(playing && mode === "song")) mlWritten(); }, 120);

// ── clicks and keys while linking ────────────────────────────────────────
function wireLearn() {
  $("#midi-btn").onclick = () => mlOpen(); $("#midi-btn").oncontextmenu = (e) => openMenu(e, [["Link a knob", () => mlLearn()], [ML.write ? "Stop writing automation" : "Write automation", () => mlWriting(!ML.write)], ["All links", () => mlOpen()]]);
  for (const [id, to] of [["play", "do:play"], ["stop", "do:stop"], ["metro", "do:metro"], ["patsong", "do:patsong"], ["loop", "do:loop"], ["tempo", "do:tempo"], ["rec-go", "do:record"], ["rack-rec", "do:record"]]) { const n = $("#" + id); if (n) n.dataset.ml = to; } for (const b of $$("#views button[data-view]")) b.dataset.ml = `do:view:${b.dataset.view}`;
  const skip = (e) => ML.learn && !e.target.closest("#ml-bar, #menu, #typing, #midi-btn"), stopIt = (e) => { e.preventDefault(); e.stopPropagation(); e.stopImmediatePropagation(); };
  addEventListener("pointerdown", (e) => { if (!skip(e)) return; const u = mlUnder(e); if (!u) return; if (e.button === 0 && u.to.startsWith("do:view:") && !e.altKey && !ML.learn.src) return; stopIt(e); ML.ate = performance.now(); if (e.button === 0) mlPicked(u); }, true);  // tabs still open while linking: hold Alt to link one
  for (const kind of ["mousedown", "click", "dblclick", "pointerup"]) addEventListener(kind, (e) => { if (ML.ate && performance.now() - ML.ate < 700 && e.target.closest && !e.target.closest("#ml-bar, #menu")) { if (kind !== "pointerup") stopIt(e); if (kind === "click") ML.ate = 0; } }, true);
  addEventListener("contextmenu", (e) => { if (!P || !e.target.closest || e.target.closest("#menu, #dj, #ml-bar, input[type=text], textarea")) return; const u = mlUnder(e), rows = u && !ML.learn && mlMenu(u.to); if (ML.learn) return stopIt(e); if (rows) { stopIt(e); openMenu(e, [...rows, ...hmUnder(e)]); } }, true);
  addEventListener("keydown", (e) => { if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "l") { stopIt(e); return mlLearn(); } if (ML.learn && e.key === "Escape") { stopIt(e); mlLearnEnd(); } }, true);
}
wireLearn();
