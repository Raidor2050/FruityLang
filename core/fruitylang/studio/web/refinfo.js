// What the song screen tells about a song, beside its video: its chords, its words, its MIDI files
// and its key, one tab each. Chords and words follow the video.
//
// The chords come from the MIDI file that was picked (all of the song, and in time with the video
// once the two are matched), else from what was looked up. The words come from LRCLIB; they are
// shown and forgotten. Under the video: slower, and a loop round a part to learn.
"use strict";

const RI = { tab: localStorage.refInfo || "live", who: "", words: null, why: "", asked: 0, pick: "", at: -1, line: -1, hand: 0, move: false, loop: null, sheet: null, big: "" };
const RI_TABS = [["live", "Live"], ["chords", "Chords"], ["lyrics", "Lyrics"], ["midi", "MIDI"], ["key", "Key"]];

/** The video's own second, between its reports. */
const riNow = (now = performance.now()) => REF.t + (REF.playing && REF.now && REF.song && REF.now.video === REF.song.video ? (now - REF.tAt) / 1000 * (REF.rate || 1) : 0);
const riClockOf = (s) => (s || "").split(":").reduce((a, x) => a * 60 + (+x || 0), 0);

/** Another song is on the screen: what is known of the last one goes, and this one's is asked for. */
function riFor(s) {
  const who = refWho(s); if (who === RI.who) return; Object.assign(RI, { who, words: null, why: "", pick: "", at: -1, line: -1, sheet: null, big: "" }); riLoop(null); riRate(1); riLiveOff(); clearTimeout(RI.timer);
  RI.timer = setTimeout(() => { if (REF.song && refWho(REF.song) === who) { riWords(); if (!TN.rows && !TN.busy) tnFind(); } }, 300);
}
async function riWords() {
  const s = REF.song, turn = ++RI.asked; RI.why = "";
  try { const r = await api("GET", `/songs/lyrics?title=${encodeURIComponent(s.title)}&artist=${encodeURIComponent(s.artist || "")}&seconds=${riClockOf(s.length) || Math.round(REF.d) || 0}`, undefined, { quiet: true }); if (turn !== RI.asked) return; RI.words = r; if (r.album && !s.album) s.album = r.album; }
  catch (e) { if (turn !== RI.asked) return; RI.words = { kind: "", lines: [] }; RI.why = e.message; }
  if (REF.open && REF.mode === "song") riRender();
}

// ── live: what the video plays, as notes and pictures ─────────────────────
/** On while its tab is in sight; the stream shuts when nothing looks. */
function riLive() {
  const box = $("#ri-live"); if (RI.live) return riLiveBar(); const kinds = el("nav", "rv-kinds"), host = el("div", "wv-host"), foot = el("div", "rv-foot"); let kind = localStorage.riView; if (!(kind in WV_VIEWS)) kind = "notes"; let set = {}; try { set = JSON.parse(localStorage.riViewSet || "{}"); } catch { /* as it comes */ }
  box.replaceChildren(kinds, host, foot); const v = RI.live = wvView(host, kind, { source: "video", set, quiet: () => (!REF.playing ? "Play the video: its notes come up here" : !REF.loud ? "The video is muted. Turn it up a little: it is heard from what plays" : "Nothing to hear yet") });
  const draw = () => { kinds.replaceChildren(...Object.entries(WV_VIEWS).map(([k, o]) => { const b = btn("", k === v.kind ? "on" : "", () => { localStorage.riView = k; v.kindTo(k); draw(); }, `${o.name}: ${o.what}`); b.innerHTML = wvSvg(o.icon); b.ariaLabel = o.name; return b; }), el("span", "grow")); const out = btn("", "", () => wvOpen(v.kind, { from: out, set: { ...v.set } }), "This view in a window of its own: open as many as you like"); out.innerHTML = wvSvg('<path d="M9.500 2.500h4v4M13.500 2.500 8 8M12 9.500v3a1 1 0 0 1-1 1H3.500a1 1 0 0 1-1-1V5a1 1 0 0 1 1-1h3"/>'); out.ariaLabel = "Own window"; kinds.append(out); };
  draw(); riLiveBar();
}
function riLiveBar() {
  const foot = $("#ri-live .rv-foot"); if (!foot || foot.childElementCount) return; const keep = btn("Put on the Playlist", "ref-pill", () => riKeep(0), "What was heard, tidied up: drums, bass, chords and melody on tracks of their own"), part = btn("Last bars", "ref-pill", (e) => openMenu(e, [4, 8, 16, 32].map(n => [`The last ${n} bars`, () => riKeep(n)])), "Only the last few bars");
  foot.append(keep, part, earPill(), el("small", "", "By ear: a good sketch, not the exact score"));
}
async function riKeep(bars) {
  const s = REF.song, foot = $("#ri-live .rv-foot"), go = $("button", foot); if (go.disabled) return; const t = WV.w / WV_RATE, bar = WV.beat ? 240 / WV.beat.tempo : 2; let by = ((riBy() % 12) + 12) % 12; if (by > 6) by -= 12;
  go.disabled = true; go.textContent = "Tidying up…"; try { const r = await wvKeep({ from: bars ? t - bars * bar : 0, name: s.title, key: WV.key || s.key || "", shift: by, tell: (p) => { go.textContent = `Listening closely… ${Math.round(p * 100)}%`; } }); if (r) toast(`${r.notes} notes are on the Playlist, in ${Math.round(r.tempo * 10) / 10} BPM. Have a listen: what was hard to hear may be off`); } catch (e) { toast(e.message, true); } go.disabled = false; go.textContent = "Put on the Playlist";
}
function riLiveOff() { if (!RI.live) return; RI.live.off(); RI.live = null; $("#ri-live").replaceChildren(); }
function riLiveTick() { const on = RI.tab === "live" && !document.hidden; if (!on) { if (RI.live) riLiveOff(); } else if (!RI.live) riLive(); }

// ── tabs ──────────────────────────────────────────────────────────────────
function riTab(id) { if (RI.tab !== id) { RI.tab = id; localStorage.refInfo = id; RI.fresh = true; } riRender(); if (id === "key") refWheel(); }
function riRender() {
  if (!REF.song) return; const w = RI.words, n = (TN.rows || []).length;
  const mark = { live: RI.live && WV.heard && (WV.w - WV.heard) / WV_RATE < 1 ? "on" : "", chords: riSheet().rows.length ? "on" : "", lyrics: !w ? "wait" : w.lines.length ? "on" : "", midi: TN.busy === "find" || !TN.rows ? "wait" : tnOn() ? "on" : "", key: REF.song.key ? "on" : "" };
  $("#ref-itabs").replaceChildren(...RI_TABS.map(([id, name]) => { const b = btn("", id === RI.tab ? "on" : "", () => riTab(id)); b.append(el("span", "", name)); const m = mark[id]; if (m === "wait" || m === "on") b.append(el("i", m)); else if (m) b.append(el("small", "", m)); b.setAttribute("role", "tab"); b.setAttribute("aria-selected", id === RI.tab); b.title = { live: "The notes as they are played, and other pictures of the sound", chords: "The chords, with fingerings", lyrics: "The words, line by line with the video", midi: "MIDI files of this song: the one that matches the recording, or none", key: "The key to write in, its notes and chords" }[id]; return b; }));
  for (const [id, box] of [["live", "#ri-live"], ["chords", "#ri-chords"], ["lyrics", "#ri-lyrics"], ["midi", "#ref-more"], ["key", "#ri-key"]]) { const x = $(box), was = x.hidden; x.hidden = id !== RI.tab; if (was && !x.hidden && RI.fresh && !still.matches) spring(x, [{ opacity: 0, transform: "translateY(10px)" }, { opacity: 1, transform: "none" }], { ms: 380 }); } RI.fresh = false;
  if (RI.tab === "live") riLive(); else if (RI.tab === "chords") riChords(); else if (RI.tab === "lyrics") riLyrics(); else if (RI.tab === "midi") { if ($("#ref-more .tn")) tnShow(); else $("#ref-more").replaceChildren(tnPanel()); } else riScale();
  riTools(); riTick();
}

// ── chords ────────────────────────────────────────────────────────────────
const riMove = (name, by) => { const m = /^([A-G])([#b]?)(.*)$/.exec(name || ""); return m ? NOTE[(((NOTE.indexOf(m[1]) + (m[2] === "#" ? 1 : m[2] === "b" ? -1 : 0) + by) % 12) + 12) % 12] + m[3] : name || ""; };
const riParts = (name) => { const m = /^([A-G]#?)(.*)$/.exec(riMove(name, 0)); return m ? { root: NOTE.indexOf(m[1]), kind: m[2], tones: (CHORDS[m[2]] || CHORDS[/^m(?!aj)/.test(m[2]) ? "m" : ""])[1] } : null; };
const RI_STEPS = { major: ["I", "♭II", "II", "♭III", "III", "IV", "♯IV", "V", "♭VI", "VI", "♭VII", "VII"], minor: ["I", "♭II", "II", "III", "♯III", "IV", "♯IV", "V", "VI", "♯VI", "VII", "♯VII"] };
/** What a chord does in a key: "vi", "IV7", "ii°". */
function riNumeral(name, key) {
  const c = riParts(name), k = refKey(key); if (!c || !k) return ""; const low = /^(m(?!aj)|dim)/.test(c.kind), n = RI_STEPS[k.minor ? "minor" : "major"][(c.root - k.root + 12) % 12];
  return (low ? n.toLowerCase() : n) + c.kind.replace(/^m(?!aj)/, "").replace("dim7", "°7").replace("dim", "°").replace("aug", "+");
}
const riMatched = () => tnOn() && TN.sure !== null && TN.sure >= .25;
/** The key the chords are shown in, and how far that is from the song's own. */
const riOwnKey = () => REF.song.key || (tnOn() ? TN.song.key : ""), riBy = () => (RI.move && riOwnKey() && refTarget() ? refShift(riOwnKey(), refTarget()) : 0);
/** All chords there are: rows of bars. `from`: "file", "parts" (a verse, a chorus…) or "loop". */
function riSheet() {
  const s = REF.song, file = tnOn() && (TN.song.chords || []).some(c => c[1]) ? TN.song : null, id = file ? `f${file.id}${riMatched() ? TN.shift : ""}${s.key}` : JSON.stringify([s.chords, s.sections]);
  if (RI.sheet && RI.sheet.id === id) return RI.sheet; const rows = [], line = []; let from = "";
  if (file) {
    from = "file"; const by = riMatched() ? TN.shift : s.key && file.key ? refShift(file.key, s.key) : 0, last = Math.max(...file.parts.filter(p => p.part !== "drums").map(p => p.notes.length ? p.notes.at(-1)[0] : 0)); let held = "", i = 0;
    file.chords.forEach(([step, name]) => line.push({ step, name: riMove(name, by) }));
    for (let b = 0; b * 16 <= last; b++) { const cell = { bar: b, names: [], held: "" }; if (!line[i] || line[i].step > b * 16) cell.held = held; for (; i < line.length && line[i].step < b * 16 + 16; i++) { if (line[i].name) cell.names.push([i, line[i].name]); held = line[i].name; } if (b % 4 === 0) rows.push({ name: String(b + 1), cells: [] }); rows.at(-1).cells.push(cell); }
    while (rows.length && rows[0].cells.every(c => !c.names.length && !c.held)) rows.shift();
  } else {
    const all = (s.sections || []).length ? s.sections : (s.chords || []).length ? [{ name: "", chords: s.chords }] : []; from = (s.sections || []).length ? "parts" : all.length ? "loop" : "";
    for (const p of all) p.chords.forEach((name, i) => { if (i % 4 === 0) rows.push({ name: i ? "" : p.name, cells: [] }); line.push({ step: -1, name: riMove(name, 0) }); rows.at(-1).cells.push({ bar: i, names: [[line.length - 1, riMove(name, 0)]], held: "" }); });
  }
  return (RI.sheet = { id, from, rows, line });
}
/** Which chord sounds now: its place in the sheet's line, or -1. */
function riChordAt() {
  const S = riSheet(); if (S.from === "file") { let m = TN.run && !TN.run.video ? tnAt() : riMatched() ? tnFile(riNow()) : null; if (m === null || m < 0) return -1; const c = TN.song.clock; let i = 1; while (i < c.length - 1 && c[i][1] < m) i++; const [a, s] = c[i - 1], [b, t] = c[i], step = a + (m - s) * (b - a) / ((t - s) || 1); let k = -1; while (k + 1 < S.line.length && S.line[k + 1].step <= step + .1) k++; return k; }
  if (S.from !== "loop" || !REF.playing || !REF.one || !REF.song.tempo) return -1; const at = Math.floor((riNow() - REF.one) * REF.song.tempo / 240 + 1e-3), n = S.line.length; return ((at % n) + n) % n;
}
/** The video's second a chord starts at, where that is known. */
function riChordTime(step) { if (!riMatched() || step < 0) return null; const c = TN.song.clock; let i = 1; while (i < c.length - 1 && c[i][0] < step) i++; const [a, s] = c[i - 1], [b, t] = c[i]; return tnVideo(s + (step - a) * (t - s) / ((b - a) || 1)); }
/** The four chords that come round most often in the file, one per bar. */
function riRound() {
  const bars = []; for (const r of riSheet().rows) for (const c of r.cells) bars[c.bar] = c.names.length ? c.names[0][1] : c.held; const count = new Map();
  for (let b = 0; b + 4 <= bars.length; b += 4) { const four = Array.from({ length: 4 }, (_, i) => bars[b + i]); if (four.every(Boolean)) { const k = four.join(" "); count.set(k, (count.get(k) || 0) + 1); } }
  return [...count].sort((a, b) => b[1] - a[1])[0]?.[0].split(" ") || [];
}
/** What a MIDI file knows about the song and nothing else did: its key, tempo and the chords it goes round. */
function riLearn() {
  const s = REF.song, f = TN.song; if (!s || !f || !tnOn()) return; const got = s.byFile || (s.byFile = {});
  const heard = s.heard || {}, k = refKey(f.key), now = k && refName(k.root + (riMatched() ? TN.shift : 0), k.minor);
  if (k && (!s.key || got.key || heard.key || (riMatched() && refShift(s.key, now)))) { s.key = now; got.key = true; heard.key = false; }  // its notes are the song's: they know the key best
  if (f.tempo && (!s.tempo || got.tempo || heard.tempo)) { s.tempo = Math.round(f.tempo * (riMatched() ? tnPace() : 1) * 10) / 10; got.tempo = true; }
  RI.sheet = null; if (!(s.chords || []).length || got.chords) { const four = riRound(); if (four.length) { s.chords = four; got.chords = true; } } refRemember(); refBar();
}
function riPlay(name) { const c = riParts(name); if (!c) return; refTone(36 + c.root); c.tones.slice(0, 4).forEach(t => refTone(48 + c.root + t)); }

/** Two octaves of keys with the chord on them. */
function riKeys(c) {
  const on = new Set(c ? c.tones.map(t => { let n = c.root + t; while (n > 23) n -= 12; return n; }) : []), white = [0, 2, 4, 5, 7, 9, 11]; let a = "", b = "";
  for (let i = 0; i < 14; i++) { const n = white[i % 7] + 12 * Math.floor(i / 7); a += `<rect x="${i * 12 + .5}" y="0" width="11" height="52" rx="2.5" class="${on.has(n) ? "on" : ""}${c && n % 12 === c.root && on.has(n) ? " root" : ""}"/>`; if (![2, 6].includes(i % 7)) b += `<rect x="${i * 12 + 8}" y="0" width="8" height="32" rx="2" class="b ${on.has(n + 1) ? "on" : ""}${c && (n + 1) % 12 === c.root && on.has(n + 1) ? " root" : ""}"/>`; }
  return `<svg class="ri-piano" viewBox="0 0 168 52" aria-hidden="true">${a}${b}</svg>`;
}
const RI_STRINGS = [40, 45, 50, 55, 59, 64], riShapes = new Map();
/** A way to finger a chord on a guitar: a fret for each string, or null for one that stays quiet. */
function riShape(c) {
  const id = c.root + "/" + c.tones; if (riShapes.has(id)) return riShapes.get(id); const need = [...new Set(c.tones.map(t => (c.root + t) % 12))], fifth = (c.root + 7) % 12; let best = null;
  for (let f = 1; f < 10; f++) {
    const ways = RI_STRINGS.map(o => { const w = [null]; for (const x of [0, f, f + 1, f + 2, f + 3]) if ((x || f < 4) && need.includes((o + x) % 12) && !w.includes(x)) w.push(x); return w; }), pick = [];
    const go = (i) => {
      if (i < 6) { for (const x of ways[i]) { pick[i] = x; go(i + 1); } return; }
      const first = pick.findIndex(x => x !== null); if (first < 0 || first > 2 || (RI_STRINGS[first] + pick[first]) % 12 !== c.root) return; let end = 5; while (pick[end] === null) end--; const tail = 5 - end, inner = pick.slice(first, end).filter(x => x === null).length; if (inner > 1 || tail > 1) return;
      const have = new Set(pick.map((x, n) => (x === null ? -1 : (RI_STRINGS[n] + x) % 12))), miss = need.filter(n => !have.has(n)); if (miss.length > 1 || (miss.length && (miss[0] !== fifth || need.length < 4))) return;
      const down = pick.filter(x => x), low = Math.min(...down), at = pick.indexOf(low), bar = down.length && pick.filter(x => x === low).length > 1 && pick.slice(at).every(x => x === null || x >= low), fingers = bar ? 1 + down.filter(x => x > low).length : down.length; if (fingers > 4) return;
      const span = down.length ? Math.max(...down) - low : 0, score = (6 - first - inner - tail) * 2 - inner * 8 - tail * 2 - miss.length * 2 - fingers * .7 - (bar ? 1.6 : 0) - (down.length ? Math.max(...down) : 0) * .7 - span * .9 + pick.filter(x => x === 0).length * (down.length && Math.max(...down) > 3 ? -1.5 : .5); if (!best || score > best.score) best = { score, pick: [...pick] };
    }; go(0);
  }
  riShapes.set(id, best && best.pick); return best && best.pick;
}
function riGuitar(c) {
  const p = c && riShape(c); if (!p) return ""; const down = p.filter(x => x), from = !down.length || Math.max(...down) <= 4 ? 1 : Math.min(...down), X = (i) => 14 + i * 11, Y = (f) => 14 + f * 12; let s = `<svg class="ri-guitar" viewBox="0 0 84 68" role="img" aria-label="On a guitar: ${p.map(x => x ?? "x").join(" ")}"><title>${p.map(x => x ?? "x").join(" ")}, low string first</title>`;
  for (let f = 0; f <= 4; f++) s += `<path d="M14 ${Y(f)}H69" class="${f === 0 && from === 1 ? "nut" : ""}"/>`; for (let i = 0; i < 6; i++) s += `<path d="M${X(i)} 14V62"/>`; if (from > 1) s += `<text x="7" y="${Y(.5) + 1}">${from}</text>`;
  p.forEach((x, i) => { s += x === null ? `<path class="x" d="M${X(i) - 2.4} 4.6l4.8 4.8M${X(i) + 2.4} 4.6l-4.8 4.8"/>` : x === 0 ? `<circle class="o" cx="${X(i)}" cy="7" r="2.6"/>` : `<circle class="f" cx="${X(i)}" cy="${Y(x - from + .5)}" r="4.4"/>`; }); return s + "</svg>";
}
/** The chord that sounds, large: its name, what it does in the key, how to play it. */
function riBig() {
  const S = riSheet(), box = $("#ri-chords .ri-big"); if (!box) return; const by = riBy(), key = riMove(riOwnKey().split(" ")[0], by) + " " + (riOwnKey().split(" ")[1] || ""), here = RI.at >= 0 ? S.line[RI.at] : null, name = here ? here.name : RI.pick || (S.line.find(x => x.name) || {}).name || "", next = RI.at >= 0 ? S.from === "loop" ? S.line[(RI.at + 1) % S.line.length] : S.line.slice(RI.at + 1).find(x => x.name) : null, show = riMove(name, by), sig = [show, next && next.name, by, key].join("|"); if (sig === RI.big && box.childElementCount) return; const moved = RI.big.split("|")[0] !== show; RI.big = sig;
  const c = riParts(show), word = btn("", "ri-name", () => riPlay(show), "Hear it"); word.append(el("b", "", show || "–")); const about = el("div", "ri-about"); about.append(el("span", "", [riNumeral(show, key), c && (CHORDS[c.kind] || [""])[0].toLowerCase()].filter(Boolean).join("  ·  ")), el("small", "", next ? `then ${riMove(next.name, by)}` : c ? c.tones.map(t => NOTE[(c.root + t) % 12]).join("  ") : ""));
  const how = el("div", "ri-how"); how.innerHTML = riKeys(c) + riGuitar(c); const left = el("div", "ri-say"); left.append(word, about); box.replaceChildren(left, how); if (moved && RI.at >= 0 && !still.matches) spring(word, [{ transform: "scale(1.14)" }, { transform: "none" }], { ms: 360 });
}
function riChords() {
  const box = $("#ri-chords"), S = riSheet(), s = REF.song, was = $(".ri-sheet", box)?.scrollTop || 0; if (!S.rows.length) return riNoChords(box);
  const by = riBy(), own = riOwnKey(), to = refTarget(), big = el("div", "ri-big"), sheet = el("div", "ri-sheet " + S.from), foot = el("div", "ri-foot"); RI.big = "";
  for (const r of S.rows) {
    const row = el("div", "ri-row"); row.append(el("small", "", r.name));
    for (const c of r.cells) { const cell = el("div", "ri-bar"); if (!c.names.length) cell.append(el("em", "", riMove(c.held, by) || "–")); for (const [i, n] of c.names) { const b = btn(riMove(n, by), "ri-chord", () => { RI.pick = n; riPlay(riMove(n, by)); const t = riChordTime(S.line[i].step); if (t !== null) refYT({ seek: Math.max(0, t) }); riBig(); }, [riNumeral(riMove(n, by), riMove(own.split(" ")[0], by) + " " + (own.split(" ")[1] || "")), S.from === "file" && riMatched() ? "click to hear it and go there" : "click to hear it"].filter(Boolean).join(", ")); b.dataset.i = i; cell.append(b); } row.append(cell); }
    sheet.append(row);
  }
  if (own && to && refShift(own, to)) foot.append(btn(RI.move ? `Shown in ${to}` : `Show in ${to}`, "ref-pill" + (RI.move ? " on" : ""), () => { RI.move = !RI.move; riRender(); }, RI.move ? `Back to ${own}, the song's own key` : "The key you write in"));
  if (S.from === "file" && !tnReal() && TN.song.parts.some(p => p.part === "chords")) { foot.append(btn("Chords to Playlist", "ref-pill", () => tnSend(["chords"]), "Only the chords of the MIDI file, in the key you picked")); foot.lastChild.disabled = REF.busy; }
  const file = S.from === "file", hint = file ? (riMatched() ? "" : TN.busy === "match" ? "Listening to the video" : null) : "";
  if (hint === null && s.video) foot.append(btn("Follow the video", "ref-pill", () => tnMatch(), "Lines the MIDI file up with the video. About half a minute, with sound")); else if (hint) foot.append(el("small", "", hint)); if (S.from === "loop" && REF.playing && s.tempo) foot.append(btn("Tap on the 1", "ref-pill" + (REF.one ? " on" : ""), () => { REF.one = riNow(); riRender(); }, "Click it on the first beat of a bar, and the chords follow the video"));
  if (S.from === "loop" && !file) foot.append(...riWays(true)); foot.append(el("small", "ri-from", file ? `from ${TN.row.id.startsWith("s:") ? "the stems" : "the MIDI file"}` : (s.byFile || {}).chords ? "from a MIDI file" : ""));
  box.replaceChildren(big, sheet, foot); sheet.scrollTop = was; for (const t of ["wheel", "pointerdown"]) sheet.addEventListener(t, () => (RI.hand = performance.now()), { passive: true }); const at = RI.at; RI.at = -2; riFollow(at === -2 ? -1 : at); riBig();
}
/** Where chords can still come from. */
function riWays(more) {
  const s = REF.song, rows = TN.rows || [], out = []; if (rows.length && !tnOn() && !TN.none && s.video) { const b = btn(TN.busy && TN.busy !== "find" ? "Listening" : more ? "All of the song, from its MIDI" : "Find them by listening", "ref-pill" + (TN.busy && TN.busy !== "find" ? " busy" : ""), () => tnMatch(), "Listens to the video for half a minute, finds the MIDI file that matches it and reads every chord in it"); out.push(b); }
  if (AI && !(s.sections || []).length) { const busy = REF.looking === refWho(s), b = btn(busy ? "Looking it up" : more ? "Ask Claude for verse and chorus" : "Ask Claude", "ref-pill" + (busy ? " busy" : ""), () => refLook(), "Your own Claude searches the web, about half a minute"); b.disabled = busy; out.push(b); } return out;
}
function riNoChords(box) {
  const d = el("div", "ri-none"), ways = riWays(false), row = el("div", "ri-foot"); row.append(...ways); d.append(el("p", "", TN.busy === "find" || REF.asking ? "Looking for this song's chords" : ways.length ? "No chords for this one yet." : "Nobody has the chords of this one. Find its key by ear, and the Key tab shows the ones that fit."), row); box.replaceChildren(d); RI.big = "";
}
/** The sheet lights the chord that sounds and keeps it in sight. */
function riFollow(at) {
  if (at === RI.at) return; RI.at = at; const box = $("#ri-chords .ri-sheet"); if (!box) return; $$(".ri-chord.now", box).forEach(b => b.classList.remove("now")); const b = at >= 0 && $(`.ri-chord[data-i="${at}"]`, box);
  if (b) { b.classList.add("now"); riSight(box, b.closest(".ri-row")); } riBig();
}
function riSight(box, x) { if (performance.now() - RI.hand < 4000) return; const to = x.offsetTop - box.offsetTop - (box.clientHeight - x.offsetHeight) * .4; if (Math.abs(to - box.scrollTop) > 6) box.scrollTo({ top: to, behavior: still.matches ? "auto" : "smooth" }); }

// ── words ─────────────────────────────────────────────────────────────────
function riLyrics() {
  const box = $("#ri-lyrics"), w = RI.words, s = REF.song; if (!w || !w.lines.length) { const d = el("div", "ri-none"); d.append(el("p", "", !w ? "Looking for the words" : RI.why || (w.kind === "instrumental" ? "This one is instrumental: it has no words." : "Nobody has shared the words of this one yet."))); if (RI.why) d.append(btn("Try again", "ref-pill", () => { RI.words = null; riRender(); riWords(); })); box.replaceChildren(d); return; }
  const list = el("div", "ri-words" + (w.kind === "timed" ? " timed" : "")), timed_ = w.kind === "timed", S = timed_ && riMatched() ? riSheet() : null, when = S ? S.line.filter(c => c.name).map(c => [riChordTime(c.step), riMove(c.name, riBy())]) : [], was = $(".ri-words", box)?.scrollTop || 0;
  w.lines.forEach(([t, text], i) => {
    const b = timed_ ? btn("", "ri-line", () => { RI.hand = 0; refYT({ seek: Math.max(0, t - (s.lag || 0)), play: 1 }); }, `Go to ${refClock(t)}`) : el("p", "ri-line"); if (timed_) b.dataset.i = i;
    const end = timed_ ? (w.lines[i + 1] || [1e9])[0] : 0, over = when.filter(([c]) => c + (s.lag || 0) >= t - .25 && c + (s.lag || 0) < end - .25).map(c => c[1]); if (over.length) b.append(el("small", "", over.slice(0, 10).join("   "))); b.append(el("span", "", text || (timed_ ? "♪" : " "))); list.append(b);
  });
  const foot = el("div", "ri-foot"); if (timed_) { const lag = s.lag || 0, step = (by) => { s.lag = Math.round((lag + by) * 100) / 100; refRemember(); RI.line = -1; riRender(); }, a = btn("‹", "ref-pill tn-step", () => step(-.25), "The words a little later"), b = btn("›", "ref-pill tn-step", () => step(.25), "The words a little earlier"); a.ariaLabel = "Later"; b.ariaLabel = "Earlier"; foot.append(a, el("small", "", lag ? `${Math.abs(lag)} s ${lag > 0 ? "earlier" : "later"}` : "In time"), b); }
  foot.append(el("small", "ri-from", "from LRCLIB")); box.replaceChildren(list, foot); list.scrollTop = was; for (const t of ["wheel", "pointerdown"]) list.addEventListener(t, () => (RI.hand = performance.now()), { passive: true }); RI.line = -1;
}
function riLine() {
  const w = RI.words; if (!w || w.kind !== "timed") return; const t = riNow() + (REF.song.lag || 0) + .12; let i = -1; while (i + 1 < w.lines.length && w.lines[i + 1][0] <= t) i++; if (!REF.t) i = -1; if (i === RI.line) return; RI.line = i;
  const box = $("#ri-lyrics .ri-words"); if (!box) return; $$(".now", box).forEach(b => b.classList.remove("now")); const b = i >= 0 && box.children[i]; if (b) { b.classList.add("now"); riSight(box, b); }
}

// ── the key: its notes, the chords that fit, finding it by ear ─────────────
function riScale() {
  const box = $("#ri-scale"), s = REF.song, own = s.key, k = refTarget() || own, notes = refScale(k), out = [];
  if (k) {
    const fits = el("div", "ri-fits"), minor = refKey(k).minor; notes.forEach((n, i) => { const third = (notes[(i + 2) % 7] - n + 12) % 12, fifth = (notes[(i + 4) % 7] - n + 12) % 12, name = NOTE[n] + (third === 3 ? fifth === 6 ? "dim" : "m" : ""); const b = btn("", "ri-fit", () => riPlay(name), "Hear it"); b.append(el("b", "", name), el("small", "", riNumeral(name, k))); fits.append(b); });
    const n = refNum(k), near = [refAt(n % 12 + 1, minor), refAt((n + 10) % 12 + 1, minor), refRelative(k)]; out.push(el("h3", "", k), el("p", "", notes.map(x => NOTE[x]).join("   ")), fits, el("small", "", `Mixes well with ${near.map(x => `${refShort(x)} (${refCamelot(x)})`).join(", ")}`)); if (own && own !== k) out.push(el("small", "", `The song itself is in ${own}`));
  } else out.push(el("p", "", "Pick a key on the wheel, or find the song's own by ear."));
  if (REF.earOpen) out.push(refEar()); else out.push(btn(own ? "Check the key by ear" : "Find the key by ear", "ref-pill", () => { REF.earOpen = true; riScale(); }, "Play the notes you hear: the keys that fit come up")); box.replaceChildren(...out);
}

// ── under the video: slower, and round and round ──────────────────────────
function riRate(r) { if (REF.playing) { REF.t = riNow(); REF.tAt = performance.now(); } if ((REF.rate || 1) === r) return; REF.rate = r; if (r !== 1 && TN.run && TN.run.video) tnHush(); refYT({ rate: r }); riTools(); }
function riLoop(l) { RI.loop = l; const line = $(".rb-line"); if (line) { const on = l && l[1] !== null && REF.d; line.classList.toggle("looped", !!on); if (on) { line.style.setProperty("--la", l[0] / REF.d * 100 + "%"); line.style.setProperty("--lb", l[1] / REF.d * 100 + "%"); } } riTools(); }
function riTools() {
  const box = $("#ref-tools"), s = REF.song; if (!box) return; if (!s || !s.video) { box.replaceChildren(); return; } const l = RI.loop, seg = el("div", "seg"), rate = REF.rate || 1, sig = [rate, l].join(); if (box.dataset.sig === sig && box.childElementCount) return; box.dataset.sig = sig;
  for (const [r, name] of [[.5, "½"], [.75, "¾"], [1, "1×"]]) { const b = btn(name, r === rate ? "on" : "", () => riRate(r), r === 1 ? "The video at its own speed" : `The video at ${r * 100}% speed, in the same key`); seg.append(b); }
  const loop = btn(!l ? "Loop from here" : l[1] === null ? `${refClock(l[0])} to here` : `Looping ${refClock(l[0])} to ${refClock(l[1])}`, "ref-pill" + (l ? " on" : ""), () => { const t = riNow(); if (!l) riLoop([t, null]); else if (l[1] === null && t > l[0] + .5) { riLoop([l[0], t]); refYT({ seek: l[0] }); } else riLoop(null); }, !l ? "Click where the part begins, and again where it ends: it goes round until you let go" : l[1] === null ? "Click where the part ends" : "Click to let go");
  const back = btn("−5 s", "ref-pill", () => { REF.t = Math.max(0, riNow() - 5); REF.tAt = performance.now(); refYT({ seek: REF.t }); }, "Five seconds back"); box.replaceChildren(seg, loop, back);
}

/** Ten times a second while the screen is in sight: the loop, and what is lit. */
function riTick() {
  if (!REF.open || REF.mode !== "song" || !REF.song) { if (RI.live) riLiveOff(); return; } const l = RI.loop, t = riNow(); if (l && l[1] !== null && REF.playing && t >= l[1] && t < l[1] + 2 && performance.now() - (RI.jumped || 0) > 700) { RI.jumped = performance.now(); refYT({ seek: l[0] }); }
  tnWatch(); riLiveTick(); if (RI.tab === "chords") riFollow(riChordAt()); else if (RI.tab === "lyrics") riLine();
}
setInterval(riTick, 100);
