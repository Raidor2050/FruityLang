// The song screen. Search YouTube and the results come up as a wall of pictures; pick one and it
// plays on the right, with its key on a wheel, its tempo and its chords beside it, over its own
// artwork. Four lanes show the parts FruityLang writes from it (drums, bass, chords and a melody
// of our own, over the song's chords), and "Send to Playlist" puts them on free tracks.
// The video is YouTube's own player. It rises from the bar at the bottom and sinks back into it,
// it plays only while it is in sight, nothing is laid over it, and nothing is taken from it.
"use strict";

const REF = {
  open: false, mode: "finding", tab: "home", list: [], recent: JSON.parse(localStorage.refRecent || "[]"), notes: [], song: null, now: null, queue: [], query: 0,
  to: null, genre: "", bars: 8, parts: new Set(["drums", "bass", "chords", "melody"]), useTempo: null, busy: false, taps: [], ear: new Set(), earOpen: false, asking: "", looking: "", mine: {},
  vid: "down", loaded: "", ytReady: false, ytWant: null, playing: false, t: 0, d: 0, tAt: 0, one: 0, why: "", tried: new Set(), pinned: false, moved: 0, loud: +(localStorage.refVolume ?? 80),
  spin: 0, pv: null, pvKey: "", pvAt: 0, raf: 0, hear: null, lay: null, drawn: 0,
};
const REF_GENRES = { trap: "trap", drill: "drill", house: "house", trance: "trance", techno: "techno", dnb: "drum & bass", lofi: "lo-fi", boombap: "boom bap", futurebass: "future bass", synthwave: "synthwave", reggaeton: "reggaeton", afrobeats: "afrobeats", amapiano: "amapiano", garage: "UK garage", jersey: "jersey club", phonk: "phonk", afrohouse: "afro house", rnb: "R&B", disco: "disco", dubstep: "dubstep", cinematic: "cinematic" };
const REF_PARTS = { drums: ["Drums", "#3fd6dd"], bass: ["Bass", "#ff6fa8"], chords: ["Chords", "#ffc46b"], melody: ["Melody", "#b18cff"] };
const REF_ICON = {
  prev: '<path d="M15 4.6v10.8L7.4 10zM5 4.6h1.8v10.8H5z"/>', next: '<path d="M5 4.6v10.8l7.6-5.4zM13.2 4.6H15v10.8h-1.8z"/>', play: '<path d="M6.5 4.2v11.6c0 .7.8 1.1 1.4.7l8.6-5.8c.5-.3.5-1.1 0-1.4L7.9 3.5c-.6-.4-1.4 0-1.4.7z"/>',
  pause: '<rect x="5" y="4" width="3.4" height="12" rx="1"/><rect x="11.6" y="4" width="3.4" height="12" rx="1"/>', up: '<path class="line" d="m5 12.5 5-5 5 5"/>', big: '<path class="line" d="M12 4h4v4M8 16H4v-4M16 4l-5 5M4 16l5-5"/>', small: '<path class="line" d="M16 9h-5V4M4 11h5v5M11 9l5-5M9 11l-5 5"/>',
  loud: '<path d="M4 8h2.6L10 5v10l-3.4-3H4z"/><path class="line" d="M12.6 7.6a3.4 3.4 0 0 1 0 4.8M14.8 5.6a6.2 6.2 0 0 1 0 8.8"/>', mute: '<path d="M4 8h2.6L10 5v10l-3.4-3H4z"/><path class="line" d="m13 8.2 3.6 3.6M16.6 8.2 13 11.8"/>', shut: '<path class="line" d="m6 6 8 8M14 6l-8 8"/>',
};
const refSvg = (name) => `<svg viewBox="0 0 20 20">${REF_ICON[name]}</svg>`;
const REF_HEAD = 22, REF_BAR = 72;
let refAudio = null;

/** "C# minor" -> { root, minor } */
function refKey(k) { const m = /^(\w#?) (major|minor)$/.exec(k || ""); return m ? { root: NOTE.indexOf(m[1]), minor: m[2] === "minor" } : null; }
const refName = (root, minor) => `${NOTE[(root % 12 + 12) % 12]} ${minor ? "minor" : "major"}`;
const refShort = (k) => (k || "").replace(" minor", "m").replace(" major", "");
const refScale = (k) => { const x = refKey(k); return x ? (x.minor ? SCALES.minor : SCALES.major).map(d => (x.root + d) % 12) : []; };
const refRelative = (k) => { const x = refKey(k); return x ? refName(x.root + (x.minor ? 3 : -3), !x.minor) : ""; };
/** Camelot number 1-12 of a key; its letter is A for minor, B for major. */
function refNum(k) { const x = refKey(k); if (!x) return 0; const r = x.minor ? (x.root + 3) % 12 : x.root; return (r * 7 + 7) % 12 + 1; }
function refCamelot(k) { const x = refKey(k); return x ? `${refNum(k)}${x.minor ? "A" : "B"}` : ""; }
/** The key at a place on the wheel. */
const refAt = (n, minor) => { const major = (((n - 8) * 7) % 12 + 12) % 12; return refName(minor ? major - 3 : major, minor); };
const refArtUrl = (vid, size = "hqdefault") => `url(https://i.ytimg.com/vi/${vid}/${size}.jpg)`;
const refClock = (s) => `${Math.floor(s / 60)}:${String(Math.floor(s % 60)).padStart(2, "0")}`;
const refBpm = (t) => String(Math.round(t * 10) / 10);
const refWho = (s) => (s ? `${s.title}|${s.artist || ""}`.toLowerCase().replace(/[^\p{L}\p{N}|]/gu, "") : "");

// ── the screen ───────────────────────────────────────────────────────────
function refToggle(on = !REF.open) {
  if (on === REF.open) return; REF.open = on; const s = $("#ref"); document.body.classList.toggle("referring", on); $("#ref-tab").setAttribute("aria-expanded", on);
  if (on) {
    s.hidden = false; spring(s, [{ transform: "translateX(-104%)", opacity: .6 }, { transform: "none", opacity: 1 }], { ms: 620 });
    refMode(REF.song ? "song" : "finding"); if (!REF.song) setTimeout(() => $("#ref-hq").focus({ preventScroll: true }), 60);
  } else {
    refHush(); if (REF.vid === "full") REF.vid = "up";
    s.animate([{ transform: "none", opacity: 1 }, { transform: "translateX(-104%)", opacity: .5 }], { duration: still.matches ? 0 : 300, easing: "cubic-bezier(.6, 0, .9, .5)" }).finished.then(() => { if (!REF.open) s.hidden = true; }).catch(quietly);
  }
  refPlace(); refBar(); glowRun(on);
}
/** "finding": the wall of results. "song": the one picked. */
function refMode(mode) {
  REF.mode = mode; $("#ref").classList.toggle("finding", mode === "finding"); if (mode === "finding") refHush();
  $("#ref-back").title = mode === "song" ? "Back to the results (Esc)" : "Back to the studio (Esc)";
  if (mode === "song") refRender(); else refWall(); refPlace(); refBar();
}
const refBack = () => (REF.mode === "song" ? refMode("finding") : REF.tab.startsWith("list:") ? refTab("playlists") : REF.tab === "results" ? refTab("home") : refToggle(false));
async function refSearch(q) {
  q = (q || "").trim(); if (!q) return; const n = ++REF.query, link = /youtu\.?be/.test(q); REF.notes = []; REF.list = []; REF.more = 0; REF.tab = "results"; $("#ref-q").value = $("#ref-hq").value = q; refMode("finding"); refWall(true);
  try { const r = await api("GET", "/songs/lookup?q=" + encodeURIComponent(q), undefined, { quiet: true }); if (n !== REF.query) return; REF.list = r.results; REF.notes = r.notes; REF.found = q; }
  catch (e) { if (n !== REF.query) return; REF.notes = [e.message]; }
  if (link && REF.list[0]) refPick(REF.list[0]); else refWall();
}
const REF_TABS = [["home", "Home"], ["results", "Results"], ["recent", "Recent"], ["library", "Library"], ["playlists", "Playlists"], ["liked", "Liked"], ["history", "History"]];
const refOwn = () => ["playlists", "liked", "history"].includes(REF.tab) || REF.tab.startsWith("list:");
/** The wall shows one thing at a time: what was found, what was opened, what is kept, or the user's own YouTube. */
async function refTab(id, title) {
  REF.tab = id; REF.notes = []; if (title) REF.listName = title; if (id === "home" || id === "results" || id === "recent") return refWall();
  const had = REF.mine[id]; if (had) refWall(); else refWall(true);
  try {
    if (id === "library") { REF.mine[id] = { rows: (await api("GET", "/songs/library", undefined, { quiet: true })).songs }; }
    else if (!window.pywebview || !pywebview.api.youtube) REF.mine[id] = { away: true };
    else if (!had || Date.now() - had.at > 120000) { const r = await pywebview.api.youtube(id); if (r.error) throw new Error(r.error); REF.mine[id] = { ...r, at: Date.now() }; }
  } catch (e) { if (REF.tab === id) REF.notes = [e.message]; }
  if (REF.tab === id && REF.mode === "finding" && (!had || JSON.stringify(had.rows) !== JSON.stringify((REF.mine[id] || {}).rows))) refWall();
}
/** Called by the app window when the user has signed in on YouTube's page. */
function refSigned() { for (const k in REF.mine) if (k !== "library") delete REF.mine[k]; toast("Signed in to YouTube"); if (REF.open && REF.mode === "finding") refTab(refOwn() ? REF.tab : "playlists"); }
function refWall(waiting) {
  const box = $("#ref-tiles"), own = REF.mine[REF.tab] || {}, rows = REF.tab === "results" ? REF.list : REF.tab === "recent" ? REF.recent : own.rows || [], ask = $("#ref-ask"), top = REF.tab === "home" || REF.tab === "results";
  ask.textContent = REF.listName || ""; ask.hidden = !REF.tab.startsWith("list:"); $("#ref").classList.toggle("athome", top); $("#ref").classList.toggle("found", REF.tab === "results"); box.classList.toggle("shelves", REF.tab === "home" && !waiting);
  const tabs = REF_TABS.filter(([id]) => id !== "results" || REF.found || waiting).map(([id, name]) => btn(name, id === REF.tab || (id === "playlists" && REF.tab.startsWith("list:")) ? "on" : "", () => refTab(id)));
  if (REF.tab === "library" && rows.length) tabs.push(btn("Open the folder", "end", () => api("POST", "/songs/library/open", {}).catch(quietly), "The MIDI files, one per part"));
  if (refOwn() && own.signed) tabs.push(btn("Sign out", "end", () => { REF.mine = { library: REF.mine.library }; pywebview.api.youtube("signout").then(() => refTab("recent")).catch(quietly); }, "Sign out of YouTube in FruityLang"));
  $("#ref-tabs").replaceChildren(...tabs);
  if (waiting) { box.replaceChildren(...Array.from({ length: 8 }, (_, i) => { const w = el("div", "ref-tile wait"); w.style.setProperty("--i", i); w.append(el("i"), el("b"), el("small")); return w; })); return; }
  if (refOwn() && !REF.notes.length && !own.signed && REF.mine[REF.tab]) { box.replaceChildren(refDoor(own.away)); return; }
  if (REF.tab === "home") { refShelves(); return; }
  const tiles = rows.map((s, i) => refTile(s, i, rows));
  const none = { results: REF.found ? "YouTube has nothing for that. Try other words." : "", recent: "Songs you open show up here.", library: "Songs you look up or send to the playlist are kept here, with a MIDI file for each part.", playlists: "No playlists yet.", liked: "No liked videos yet.", history: "Your history is empty, or paused on YouTube." }[REF.tab.startsWith("list:") ? "none" : REF.tab] || "";
  box.replaceChildren(...REF.notes.map(n => el("p", "ref-note", n)), ...tiles); $("#ref-wall").scrollTop = 0; refScrolled(); if (!rows.length && !REF.notes.length && none) box.append(el("p", "ref-note", none));
}
function refTile(s, i, rows) {
    const list = s.list, b = btn("", "ref-tile" + (!list && REF.now && REF.now.video && REF.now.video === s.video ? " on" : ""), () => (list ? refTab("list:" + list, s.title) : refPick(s, b, REF.tab === "results" ? null : rows))); b.style.setProperty("--i", Math.min(i, 14));
    const pic = el("i"); if (s.video) pic.style.backgroundImage = refArtUrl(s.video, "mqdefault"); else if (s.art) { pic.style.backgroundImage = `url("${s.art}")`; pic.classList.add("pile"); } if (s.length || s.count) pic.append(el("em", "", s.length || s.count));
    const facts = [s.key && refShort(s.key), s.tempo && refBpm(s.tempo)].filter(Boolean).join("  "); if (facts) pic.append(el("em", "f", facts));
    b.append(pic, el("b", "", s.title), el("small", "", [s.artist || s.channel, s.views && s.views + " views", s.age].filter(Boolean).join("  ·  "))); b.title = s.full || s.title;
    if (s.saved) b.oncontextmenu = (e) => { e.preventDefault(); openMenu(e, [["Open its MIDI files", () => api("POST", "/songs/library/open", { name: s.saved }).catch(quietly)], ["Remove from the library", () => api("DELETE", "/songs/library?name=" + encodeURIComponent(s.saved)).then(() => { delete REF.mine.library; refTab("library"); }).catch(quietly), "danger"]]); };
    return b;
}

// ── home: the search in the middle, and shelves that keep coming as you scroll ─
/** What the shelves are filled with: the song's own genre first, then the others, new each day. */
function refAisles() {
  const own = REF.genre || Object.keys(REF_GENRES).find(g => REF_GENRES[g] === (P.genre || "").toLowerCase()) || "", day = Math.floor(Date.now() / 864e5), year = new Date().getFullYear();
  const all = Object.keys(REF_GENRES).filter(g => g !== own), turned = all.map((_, i) => all[(i + day) % all.length]), name = (g) => REF_GENRES[g][0].toUpperCase() + REF_GENRES[g].slice(1);
  const ways = [(g) => [`New in ${name(g)}`, `new ${REF_GENRES[g]} songs ${year}`], (g) => [`${name(g)} classics`, `best ${REF_GENRES[g]} songs of all time`], (g) => [`${name(g)}, live`, `${REF_GENRES[g]} live session`]];
  return ways.flatMap(w => [...(own ? [own] : []), ...turned].map(w));
}
function refShelf(title, rows) {
  const s = el("section", "ref-shelf"), g = el("div", "ref-grid"); g.append(...rows.map((x, i) => refTile(x, i, rows))); s.append(el("h2", "", title), g); return s;
}
const refWaiting = (n) => Array.from({ length: n }, (_, i) => { const w = el("div", "ref-tile wait"); w.style.setProperty("--i", i); w.append(el("i"), el("b"), el("small")); return w; });
function refShelves() {
  const box = $("#ref-tiles"), out = REF.recent.length ? [refShelf("Jump back in", REF.recent.slice(0, 5))] : [];
  REF.shelves = REF.shelves || []; box.replaceChildren(...out, ...REF.shelves.map(s => refShelf(s.title, s.rows))); refQuick(); refScrolled();
}
/** The next lot, when the end comes near: another shelf at home, more of the same in a search. */
async function refMore() {
  if (REF.fetching || REF.mode !== "finding" || !REF.open) return; const home = REF.tab === "home", q = REF.query, box = $("#ref-tiles");
  if (home ? REF.dry > 2 : REF.tab !== "results" || !REF.list.length || REF.more >= 6) return;
  const aisles = home ? refAisles() : [], next = home ? aisles[REF.aisle = (REF.aisle ?? -1) + 1] : ["", `${REF.found} ${["official audio", "live", "remix", "cover", "instrumental", "lyrics"][REF.more++]}`]; if (!next) return;
  REF.fetching = true; const wait = home ? refShelf(next[0], []) : null, ghosts = refWaiting(4); if (wait) { wait.lastChild.append(...ghosts); box.append(wait); } else box.append(...ghosts);
  let rows = []; try { rows = (await api("GET", "/songs/lookup?q=" + encodeURIComponent(next[1]), undefined, { quiet: true })).results || []; REF.dry = 0; } catch { REF.dry = (REF.dry || 0) + 1; }
  REF.fetching = false; const had = new Set((home ? REF.shelves.flatMap(s => s.rows) : REF.list).map(s => s.video)); rows = rows.filter(s => s.video && !had.has(s.video)); if (home) rows = rows.slice(0, 10);
  if (home && rows.length) REF.shelves.push({ title: next[0], rows }); ghosts.forEach(g => g.remove());
  if (home ? REF.tab !== "home" : q !== REF.query || REF.tab !== "results") return;
  if (home) { if (rows.length && wait.isConnected) wait.lastChild.append(...rows.map((x, i) => refTile(x, i, rows))); else if (rows.length) return refShelves(); else wait.remove(); }
  else { const from = REF.list.length; REF.list.push(...rows); box.append(...rows.map((x, i) => refTile(x, i, null))); if (!from) return; }
  refScrolled();
}
/** The big search gives way to the small one in the header as it leaves; the end calls for more. */
function refScrolled() {
  const w = $("#ref-wall"), h = $("#ref-home"), tall = h.offsetHeight || 1, k = Math.min(1, w.scrollTop / tall); h.style.setProperty("--gone", k); $("#ref").classList.toggle("passed", k > .62);
  if (w.clientHeight && w.scrollHeight - w.scrollTop - w.clientHeight < 600) refMore();
}
function refQuick() { $("#ref-quick").replaceChildren(...Object.entries(REF_GENRES).map(([g, name]) => btn(name, g === REF.genre ? "on" : "", () => refSearch(`${name} songs`)))); }
/** Not signed in yet: one door, to YouTube's own page. */
function refDoor(away) {
  const d = el("div", "ref-door"); d.append(el("h2", "", "Your YouTube, right here"), el("p", "", away ? "Signing in works in FruityLang's own window, not in a browser." : "Your playlists, liked songs and history. You sign in on Google's page; FruityLang never sees your password."));
  if (!away) { const b = btn("Sign in to YouTube", "ref-go", async () => { b.disabled = true; try { const r = await pywebview.api.youtube("signin"); if (r.error) toast(r.error, true); } catch (e) { toast(String(e), true); } setTimeout(() => (b.disabled = false), 1500); }); d.append(b); } return d;
}
/** Open a song. From a tile, the video flies out of its picture to its place. */
function refPick(song, tile, rows) {
  refHush(); tnHush(); REF.song = { genres: [], chords: [], ...song }; Object.assign(REF, { to: null, genre: song.genre || "", earOpen: false, taps: [], one: 0, asking: "", pv: null, pvKey: "" }); REF.ear.clear(); glowArt(song.video); if (rows) REF.queue = rows.filter(x => x.video);
  REF.recent = [REF.song, ...REF.recent.filter(x => refWho(x) !== refWho(song))].slice(0, 16); refRemember();
  if (tile && song.video && !still.matches) { const r = tile.querySelector("i").getBoundingClientRect(), v = $("#ref-video"); v.classList.add("held"); Object.assign(v.style, { left: r.left + "px", top: r.top - REF_HEAD + "px", width: r.width + "px" }); v.classList.toggle("down", false); void v.offsetWidth; v.classList.toggle("held", false); }
  if (song.video) REF.vid = REF.vid === "full" ? "full" : "up"; refNow(REF.song, true); refFill(); refMode("song"); refQueue();
}
const refRemember = () => { try { localStorage.refRecent = JSON.stringify(REF.recent); } catch { /* full */ } };
/** Put what was learned about a song on every row that shows it. */
function refLearned(song, got) {
  const who = refWho(song); for (const s of new Set([REF.song, REF.now, ...REF.list, ...REF.recent, ...REF.queue])) {
    if (!s || refWho(s) !== who) continue;
    for (const k of ["key", "tempo", "time", "year", "genre"]) if (got[k] && !s[k]) s[k] = got[k];
    for (const k of ["genres", "chords"]) if (got[k] && got[k].length && !(s[k] || []).length) s[k] = got[k]; if (got.seen) s.seen = got.seen;
  }
  refRemember();
}
const refLacks = (s) => [!s.key && "key", !s.tempo && "tempo", !(s.chords || []).length && "chords"].filter(Boolean);
/** What is kept or listed about a song comes by itself. Claude is only asked by the button. */
function refFill() {
  const s = REF.song; clearTimeout(REF.askTimer); REF.asking = ""; if (!s || !refLacks(s).length || s.asked) return; const who = REF.asking = refWho(s);
  REF.askTimer = setTimeout(() => refGot(s, api("GET", `/songs/facts?title=${encodeURIComponent(s.title)}&artist=${encodeURIComponent(s.artist || "")}`, undefined, { quiet: true }).catch(() => null)).then(() => { if (REF.asking === who) { REF.asking = ""; refShown(); } }), 250);
}
/** "Look it up": the user's own Claude searches the web, about half a minute. The answer is kept in the library. */
async function refLook() {
  const s = REF.song, who = refWho(s); if (REF.looking) return; REF.looking = who; refRender(); let bad = "";
  const got = await refGot(s, api("POST", "/songs/look", { title: s.title, artist: s.artist || "" }, { quiet: true }).catch((e) => { bad = e.message; return null; })); REF.looking = "";
  if (bad) toast(bad, true); else if (got && !got.key && !got.tempo) toast("Claude found nothing sure about this one. Tap the tempo, or find the key by ear", true); s.asked = true; refShown(); if (got) refKeep(s);
}
async function refGot(s, job) { const got = await job; if (got) refLearned(s, got); if (got && REF.song && refWho(REF.song) === refWho(s) && !REF.genre) REF.genre = REF.song.genre || refGuess(REF.song.genres); return got; }
function refShown() { if (REF.open && REF.mode === "song") refRender(); refBar(); }
/** Into the MIDI library: its data and a MIDI file per part, so nobody has to be asked again. */
function refKeep(s) { if (!s || !(s.key || s.tempo)) return; delete REF.mine.library; const { to, ...rest } = s; api("POST", "/songs/library", { ...rest, genre: s.genre || REF.genre || "", bars: REF.bars }, { quiet: true }).catch(quietly); }
function refGuess(names) {
  const t = (names || []).join(" ").toLowerCase(); for (const [id, r] of [["drill", /drill/], ["phonk", /phonk/], ["trap", /trap/], ["jersey", /jersey club|baltimore club/], ["garage", /uk garage|speed garage|2-?step/], ["dubstep", /dubstep|brostep/], ["afrohouse", /afro.?house/], ["boombap", /boom bap/], ["dnb", /drum and bass|jungle/], ["techno", /techno/], ["trance", /trance/], ["synthwave", /synth/], ["house", /house|edm|electro|\bdance/], ["disco", /disco|funk|boogie/], ["futurebass", /future bass/], ["reggaeton", /reggaeton|latin/], ["amapiano", /amapiano/], ["afrobeats", /afro|dancehall/], ["rnb", /r&b|rnb|neo.?soul/], ["cinematic", /soundtrack|orchestral|cinematic|epic/], ["lofi", /lo-?fi|chill|soul|jazz/], ["trap", /hip.?hop|rap/]]) if (r.test(t)) return id; return "";
}
/** What plays next: the songs YouTube puts after this one, else the rest of the list. */
async function refQueue() {
  const s = REF.now; if (!s || !s.video || REF.queue.some(x => x.video === s.video)) return; REF.queue = [s];
  try { const r = await api("GET", "/songs/next?video=" + s.video, undefined, { quiet: true }); if (REF.now === s || (REF.now && REF.now.video === s.video)) REF.queue = [s, ...r.results]; } catch { REF.queue = REF.list.length ? [...REF.list] : [s]; }
  refBar();
}
function refStep(dir) {
  if (dir < 0 && REF.t > 4) { refYT({ seek: 0 }); return; }
  const i = REF.queue.findIndex(x => REF.now && x.video === REF.now.video), next = REF.queue[i + dir]; if (!next) { if (dir < 0) refYT({ seek: 0 }); return; }
  if (REF.open && REF.mode === "song") refPick(next); else { REF.song = { genres: [], chords: [], ...next }; REF.to = null; REF.pv = null; REF.pvKey = ""; refNow(REF.song, REF.vid !== "down"); glowArt(next.video); }
}

// ── the player: YouTube's own, in a frame on "localhost" (see yt.html) ──────
function refFrame() {
  let f = $("#ref-yt iframe"); if (f) return f;
  f = el("iframe"); f.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen"; f.allowFullscreen = true; f.title = "YouTube video player";
  f.src = `http://localhost:${location.port}/studio/yt.html`; $("#ref-yt").append(f); return f;
}
function refYT(msg) { if (!$("#ref-yt iframe") && !msg.load && !msg.cue) return; const f = refFrame(); if (REF.ytReady) f.contentWindow.postMessage(msg, "*"); else REF.ytWant = { ...REF.ytWant, ...msg }; }
addEventListener("message", (e) => {
  if (!/^http:\/\/localhost:\d+$/.test(e.origin) || !e.data) return; const m = e.data;
  if (m.ready) { REF.ytReady = true; refFrame().contentWindow.postMessage({ volume: REF.loud, ...REF.ytWant }, "*"); REF.ytWant = null; }
  if (m.error && [101, 150, 152].includes(m.error) && REF.now) {  // its owner keeps this upload on YouTube: another upload of the song
    REF.tried.add(REF.now.video); const alt = [...REF.list, ...REF.queue].find(r => r.video && !REF.tried.has(r.video) && refWho(r) === refWho(REF.now)); if (alt) { REF.now.video = alt.video; glowArt(alt.video); refLoad(true); refBar(); return; }
  }
  if (m.error) { REF.why = m.error === "offline" ? "YouTube can't be reached" : [101, 150, 152].includes(m.error) ? "Its owner lets this one play only on YouTube. Try another result" : "This video can't be played"; REF.playing = false; refVideo("down"); }
  if (typeof m.d === "number") { REF.t = m.t || 0; REF.d = m.d || REF.d; REF.tAt = performance.now(); refTime(); }
  if ("state" in m) {
    const was = REF.playing; REF.playing = m.state === 1 || (m.state === 3 && was); if (m.state === 1) { REF.why = ""; refHush(); if (REF.vid === "down") refYT({ pause: 1 }); refSpin(); }
    if (m.state === 0 && REF.vid !== "down") refStep(1); if (was !== REF.playing) refBar();
  }
});
/** What the bar is about: a song looked up here, or the one a clip came from. */
function refNow(song, play) {
  REF.now = song; REF.why = ""; REF.tried = new Set(); REF.t = REF.d = 0; REF.playing = false; const f = $("#ref-yt"); f.style.backgroundImage = song && song.video ? refArtUrl(song.video) : "";
  if (!song || !song.video) { refYT({ stop: 1 }); refVideo("down"); } else if (REF.vid !== "down") refLoad(play); else refYT({ pause: 1 }); refBar();
}
/** Bring the bar's video into the player. Only while it is in sight: YouTube doesn't start a hidden one. */
function refLoad(play) {
  const v = REF.now && REF.now.video; if (!v || REF.vid === "down") return;
  if (REF.loaded !== v) { REF.loaded = v; refYT(play ? { load: v } : { cue: v }); } else if (play) refYT({ play: 1 });
  if (play) { clearTimeout(REF.again); REF.again = setTimeout(() => { if (!REF.playing && !REF.why && REF.vid !== "down" && REF.now && REF.now.video === v) refYT({ play: 1 }); }, 1500); }
}
/** "down" (sunk into the bar, paused), "up" (in its place) or "full". */
function refVideo(state, play) {
  const veil = $("#ref-veil"); if (state !== "down" && !(REF.now && REF.now.video)) state = "down"; const was = REF.vid; REF.vid = state;
  if (state === "full") { veil.hidden = false; requestAnimationFrame(() => veil.classList.add("on")); } else { veil.classList.toggle("on", false); setTimeout(() => { if (REF.vid !== "full") veil.hidden = true; }, 400); }
  if (state === "down") { clearTimeout(REF.again); if (REF.playing) refYT({ pause: 1 }); REF.playing = false; } else if (was === "down") refLoad(play);
  refPlace(); refBar();
}
function refPlayPause() {
  if (!REF.now || !REF.now.video) return; if (REF.playing) { refYT({ pause: 1 }); return; }
  if (REF.vid === "down") refVideo("up", true); else refLoad(true);
}
function refLoud(v) { REF.loud = Math.max(0, Math.min(100, Math.round(v))); localStorage.refVolume = REF.loud; refYT({ volume: REF.loud }); refBar(); }

/** Where the video goes in each state: into the song screen's right side, or risen from the bar. */
function refSpots() {
  const cs = getComputedStyle(document.body), num = (k) => parseFloat(cs.getPropertyValue(k)) || 0, right = innerWidth - num("--side"), bar = innerHeight - 46 - num("--deck") - REF_BAR;
  const slot = $("#ref-slot"); let up; if (REF.open && REF.mode === "song" && slot.offsetWidth) { let x = 0, y = 0; for (let n = slot; n && n.id !== "ref"; n = n.offsetParent) { x += n.offsetLeft; y += n.offsetTop; } up = { left: x, top: y + 56 - REF_HEAD - $("#ref-stage").scrollTop, width: slot.offsetWidth }; }
  else { const w = Math.min(384, right - 28); up = { left: right - w - 16, top: bar - w * 9 / 16 - REF_HEAD, width: w }; }
  const h = bar - 56 - 44 - REF_HEAD, w = Math.max(356, Math.min(right - 72, h * 16 / 9)); const full = { left: (right - w) / 2, top: 56 + 18 + Math.max(0, h - w * 9 / 16) / 2, width: w };
  return { up, full, down: { ...up, top: bar + 10 }, bar };
}
function refPlace(now) {
  const v = $("#ref-video"), at = refSpots()[REF.vid]; if (now) v.classList.add("held"); else REF.moved = performance.now();
  Object.assign(v.style, { left: at.left + "px", top: at.top + "px", width: at.width + "px" }); v.classList.toggle("down", REF.vid === "down"); v.classList.toggle("drawer", REF.vid === "up" && !(REF.open && REF.mode === "song"));
  if (now) { void v.offsetWidth; v.classList.toggle("held", false); } document.body.classList.toggle("watching", REF.vid !== "down"); document.body.classList.toggle("videoed", v.classList.contains("drawer")); document.body.style.setProperty("--video", at.width + 16 + "px"); refHole();
}
/** Pull the bar up to raise the video, pull the video's top edge down to sink it. */
function refDrag(e) {
  if (e.button || e.target.closest("button, input, .rb-line") || !REF.now || !REF.now.video) return; e.preventDefault();
  const v = $("#ref-video"), spots = refSpots(), from = REF.vid === "down" ? spots.down : spots[REF.vid], up = REF.vid === "down" ? spots.up : from, y0 = e.clientY; let top = from.top, moved = false;
  const mv = (ev) => {
    const dy = ev.clientY - y0; if (!moved && Math.abs(dy) < 5) return; if (!moved) { moved = true; v.classList.add("held"); v.classList.toggle("down", false); document.body.classList.add("ref-pull"); }
    top = Math.max(up.top - 10, Math.min(spots.down.top, from.top + dy)); Object.assign(v.style, { left: up.left + "px", width: up.width + "px", top: top + "px" });
  };
  const done = () => {
    for (const k of ["pointerup", "pointercancel"]) removeEventListener(k, done); removeEventListener("pointermove", mv); if (!moved) return; v.classList.toggle("held", false); document.body.classList.toggle("ref-pull", false);
    const risen = (spots.down.top - top) / (spots.down.top - up.top); const was = REF.vid; refVideo(was === "down" ? (risen > .22 ? "up" : "down") : risen < .8 ? "down" : was, true);
  };
  addEventListener("pointermove", mv); for (const k of ["pointerup", "pointercancel"]) addEventListener(k, done);
}
/** CRT mode tints the whole window: leave the video out of it. */
function refHole() {
  const glass = ["#crt-tint", "#crt-glass", "#trip-warp", "#trip-glass"].map(s => $(s)).filter(Boolean);
  const put = () => {
    if (REF.vid === "down" || !CRT.mode) { glass.forEach(h => (h.style.clipPath = "")); return; }
    const r = $("#ref-yt").getBoundingClientRect(), [L, T, R, B] = [r.left, r.top, r.right, r.bottom].map(Math.round);
    glass.forEach(h => (h.style.clipPath = `polygon(evenodd, 0 0, 100% 0, 100% 100%, 0 100%, 0 0, ${L}px ${T}px, ${L}px ${B}px, ${R}px ${B}px, ${R}px ${T}px, ${L}px ${T}px)`));
  };
  put(); clearInterval(REF.holeTimer); let n = 0; REF.holeTimer = setInterval(() => { put(); if (++n > 16) clearInterval(REF.holeTimer); }, 50);
}

// ── the bar at the bottom ─────────────────────────────────────────────────
function refBarBuild() {
  const bar = $("#ref-bar"), b = (cls, name, title, fn) => { const x = btn("", cls, fn, title); x.innerHTML = refSvg(name); x.ariaLabel = title; return x; };
  const line = el("div", "rb-line"); line.append(el("i")); line.title = "Go to a place in the video"; line.onpointerdown = (e) => { if (!REF.d) return; const r = line.getBoundingClientRect(); REF.t = Math.max(0, Math.min(1, (e.clientX - r.left) / r.width)) * REF.d; REF.tAt = performance.now(); refYT({ seek: REF.t }); refTime(); };
  const who = btn("", "rb-who", () => refShow(), "Open it on the song screen"); who.append(el("i"), el("span")); who.lastChild.append(el("b"), el("small"));
  const left = el("div", "rb-left"); left.append(who, el("div", "rb-keys"), el("div", "rb-stems"));
  const mid = el("div", "rb-mid"); mid.append(el("span", "rb-t"), b("rb-b rb-prev", "prev", "Previous song", () => refStep(-1)), b("rb-play", "play", "Play (Space)", () => refPlayPause()), b("rb-b rb-next", "next", "Next song", () => refStep(1)), btn("With the video", "rb-duo", () => (REF.open || !tnPlaced() ? TN.run && TN.run.video ? (tnHush(), refYT({ pause: 1 })) : tnPlay(true) : tnDuo()), "Your MIDI and the video, together"), el("span", "rb-d"));
  const loud = el("input", "rb-vol"); loud.type = "range"; loud.min = 0; loud.max = 100; loud.ariaLabel = "Volume of the video"; loud.oninput = () => refLoud(+loud.value); let before = 80;
  const right = el("div", "rb-right"); right.append(b("rb-b rb-loud", "loud", "Mute", () => { if (REF.loud) { before = REF.loud; refLoud(0); } else refLoud(before); }), loud,
    b("rb-b rb-up", "up", "Raise the video", () => refVideo(REF.vid === "down" ? "up" : "down", true)), b("rb-b rb-big", "big", "Bigger", () => refVideo(REF.vid === "full" ? "up" : "full", true)),
    b("rb-b rb-shut", "shut", "Close", () => { REF.pinned = false; refVideo("down"); if (!REF.open) { REF.now = null; refBar(); } }));
  bar.append(line, el("i", "rb-grip"), left, mid, right); bar.addEventListener("pointerdown", refDrag); $("#ref-video .rv-head").addEventListener("pointerdown", refDrag);
}
function refBar() {
  const bar = $("#ref-bar"), s = REF.now, on = !!s && (REF.open || REF.vid !== "down" || REF.pinned); if (on !== document.body.classList.contains("songbar")) { document.body.classList.toggle("songbar", on); if (REF.open) requestAnimationFrame(() => refPlace(true)); }
  if (!on) { if (!bar.hidden) bar.animate([{ transform: "none" }, { transform: "translateY(110%)" }], { duration: still.matches ? 0 : 260, easing: "ease-in" }).finished.then(() => { if (!document.body.classList.contains("songbar")) bar.hidden = true; }).catch(quietly); return; }
  if (bar.hidden) { bar.hidden = false; spring(bar, [{ transform: "translateY(110%)" }, { transform: "none" }], { ms: 560 }); }
  const set = (sel_, fn) => fn($(sel_, bar)), here = REF.open && REF.mode === "song" && REF.song && REF.song.video === s.video, i = REF.queue.findIndex(x => x.video === s.video), next = REF.queue[i + 1];
  set(".rb-who i", x => (x.style.backgroundImage = s.video ? refArtUrl(s.video, "mqdefault") : "")); set(".rb-who b", x => (x.textContent = s.title)); set(".rb-who small", x => { x.textContent = REF.why || s.artist || "YouTube"; x.classList.toggle("why", !!REF.why); });
  set(".rb-play", x => { x.innerHTML = refSvg(REF.playing ? "pause" : "play"); x.classList.toggle("on", REF.playing); x.disabled = !s.video; x.title = REF.playing ? "Pause (Space)" : "Play (Space)"; x.ariaLabel = x.title; });
  set(".rb-prev", x => (x.disabled = !s.video)); set(".rb-next", x => { x.disabled = !next; x.title = next ? `Next: ${next.title}${next.artist ? " by " + next.artist : ""}` : "Next song"; });
  set(".rb-duo", x => { const file = TN.song && refWho(s) === TN.who, on = !!(TN.duo || (TN.run && TN.run.video)); x.hidden = !s.video || !(REF.open ? file : tnPlaced()); x.classList.toggle("on", on); x.textContent = on ? "Playing together" : REF.open ? "MIDI with the video" : "Song with the video"; });
  set(".rb-loud", x => { x.innerHTML = refSvg(REF.loud ? "loud" : "mute"); x.title = REF.loud ? "Mute the video" : "Sound on"; }); set(".rb-vol", x => { x.value = REF.loud; x.style.setProperty("--v", REF.loud + "%"); });
  set(".rb-up", x => { x.classList.toggle("on", REF.vid !== "down"); x.disabled = !s.video; x.title = REF.vid === "down" ? "Raise the video" : "Sink the video into the bar"; x.ariaLabel = x.title; });
  set(".rb-big", x => { x.innerHTML = refSvg(REF.vid === "full" ? "small" : "big"); x.disabled = !s.video; x.title = REF.vid === "full" ? "Smaller (Esc)" : "Bigger"; }); set(".rb-shut", x => (x.hidden = REF.open));
  const keys = [], key = (k, cls, title) => { const x = el("span", "rb-key " + cls, refShort(k)); x.title = title; return x; };
  if (!here) { if (s.key) keys.push(key(s.key, "orig", `${s.key}: the song's own key`)); if (s.to && s.to !== s.key) keys.push(el("i", "", "→"), key(s.to, "", `${s.to}: the key its parts are written in`)); if (s.tempo) keys.push(el("span", "rb-bpm", refBpm(s.tempo) + " BPM")); }
  $(".rb-keys", bar).replaceChildren(...keys);
  const stems = here || REF.open ? [] : P.patterns.filter(x => refSourceOf(x) && refWho(x.source) === refWho(s));
  $(".rb-stems", bar).replaceChildren(...stems.map(x => { const b = btn("", "rb-stem" + (x.id === sel ? " on" : ""), () => { openPattern(x.id); refBar(); }, `Open ${x.name}`); b.style.setProperty("--c", x.color || "#ff8a3d"); b.append(el("i"), el("span", "", x.source.part || x.name)); return b; }));
  refTime();
}
function refTime() {
  const bar = $("#ref-bar"), fill = $(".rb-line i", bar); if (!fill) return; fill.style.width = REF.d ? `${Math.min(100, (REF.t / REF.d) * 100)}%` : "0";
  $(".rb-t", bar).textContent = REF.d ? refClock(REF.t) : ""; $(".rb-d", bar).textContent = REF.d ? refClock(REF.d) : (REF.now && REF.now.length) || "";
  if (playing && !REF.flWas && REF.playing && !TN.duo) refYT({ pause: 1 }); REF.flWas = playing;  // your song started: the video steps aside
}
/** From the bar back to the song's own page. */
function refShow() {
  const s = REF.now; if (!s) return; if (!REF.open) refToggle(true); if (!REF.song || refWho(REF.song) !== refWho(s)) { REF.song = s; REF.to = s.to || null; REF.genre = s.genre || ""; REF.pv = null; REF.pvKey = ""; glowArt(s.video); refFill(); refQueue(); } refMode("song");
}

// ── the song itself ──────────────────────────────────────────────────────
function refRender() {
  const s = REF.song; if (!s) return; tnFor(s); const looking = REF.looking === refWho(s), wait = looking || REF.asking === refWho(s), lacks = refLacks(s), hero = $("#ref-hero"), name = el("h1", "ref-name", s.title), who = refWho(s), fresh = hero.dataset.who !== who; hero.dataset.who = who;
  name.classList.toggle("long", s.title.length > 22); name.classList.toggle("longer", s.title.length > 44); hero.classList.toggle("still", !fresh);
  hero.replaceChildren(name, el("p", "ref-by", [s.artist, s.year, ...(s.genres || []).slice(0, 2)].filter(Boolean).join("   ·   "))); hero.title = s.full || "";
  const agree = s.seen > 1 ? `${s.seen} sources agree` : "", key = el("div", "ref-fact key"), big = el("b", s.key || !wait ? "" : "wait", s.key ? refShort(s.key) : wait ? "" : "?"); big.title = agree;
  const ear = btn(REF.earOpen ? "Done" : s.key ? "By ear" : "Find it by ear", "ref-small", () => { REF.earOpen = !REF.earOpen; refRender(); }, "Play the notes you hear: the keys that fit come up"); key.append(big, el("small", "", s.key ? `${refCamelot(s.key)}  ${s.key.split(" ")[1]}` : wait ? "Looking it up" : "Key"), ear);
  const tempo = el("div", "ref-fact tempo"), beat = btn("", "ref-beat", () => refTap(), agree ? `${agree}. Tap along to set it yourself` : "Tap along with the song"); beat.style.setProperty("--beat", s.tempo ? `${60 / s.tempo}s` : "0s");
  beat.append(el("b", s.tempo || !wait ? "" : "wait", s.tempo ? refBpm(s.tempo) : wait ? "" : "Tap"), el("i")); const tweak = el("span", "ref-tweak"), half = btn("½", "ref-small", () => refTempo(s.tempo / 2), "Half time"), dbl = btn("×2", "ref-small", () => refTempo(s.tempo * 2), "Double time"); half.disabled = dbl.disabled = !s.tempo; tweak.append(half, dbl);
  tempo.append(beat, el("small", "", s.tempo ? `BPM${s.time ? "  " + s.time : ""}` : wait ? "Looking it up" : "Tap along to find it"), tweak);
  const loop = el("div", "ref-loop"); (s.chords || []).slice(0, 8).forEach((c, i) => { const x = el("span", "", c); x.style.setProperty("--i", i); loop.append(x); }); if (loop.childElementCount) loop.title = "The chords it loops, one per bar";
  if (lacks.length && !REF.asking) { const names = lacks.length > 1 ? lacks.slice(0, -1).join(", ") + " and " + lacks.at(-1) : lacks[0], look = btn("", "ref-look" + (looking ? " busy" : ""), () => refLook(), "Your own Claude searches the web for it, once. The answer is kept in your library"); look.append(el("b", "", looking ? "Looking it up" : s.asked ? "Look again" : "Look it up"), el("small", "", looking ? "about half a minute" : `${names}, with Claude`)); look.disabled = looking || !AI; if (!AI) look.title = "This needs Claude Code on this computer"; loop.append(look); }
  loop.append(tnButton());
  $("#ref-facts").replaceChildren(key, tempo, loop); if (!REF.earOpen && TN.open && $("#ref-more .tn")) tnShow(); else $("#ref-more").replaceChildren(...(REF.earOpen ? [refEar()] : TN.open ? [tnPanel()] : [])); $("#ref-left").classList.toggle("ear", REF.earOpen); $("#ref-left").style.setProperty("--room", $("#ref-row").offsetHeight + "px"); $("#ref-left").classList.toggle("midi", TN.open && !REF.earOpen);
  $("#ref-slot i").style.backgroundImage = s.video ? refArtUrl(s.video) : ""; refWheel(); refRenderSend(); refNames(); refPreviewSoon();
}
function refTaught() {  // the user's own ear is kept with the song
  const s = REF.song; clearTimeout(REF.teach); REF.teach = setTimeout(() => api("POST", "/songs/facts", { title: s.title, artist: s.artist, key: s.key, tempo: s.tempo }, { quiet: true }).then(() => refKeep(s)).catch(quietly), 1200); refRemember();
}
function refTempo(t) { const s = REF.song; if (!s || !t) return; s.tempo = Math.round(t * 10) / 10; refRender(); refBar(); refTaught(); }
function refTap() {
  const now = performance.now(), t = REF.taps; if (t.length && now - t[t.length - 1] > 2000) t.length = 0; t.push(now); if (t.length > 9) t.shift();
  if (t.length >= 4) refTempo(60000 * (t.length - 1) / (t[t.length - 1] - t[0])); squash($("#ref .ref-beat"));
}
/** Find the key by ear: click the notes you hear, the keys they fit come up. */
function refEar() {
  const box = el("div", "ref-ear"), keys = el("div", "ref-keys"), fits = el("div", "ref-fits");
  for (let n = 0; n < 24; n++) {
    const b = el("button", NOTE[n % 12].includes("#") ? "b" : "w"); b.type = "button"; b.title = NOTE[n % 12]; if (REF.ear.has(n % 12)) b.classList.add("on");
    b.onpointerdown = (e) => { e.preventDefault(); refTone(60 + n); const pc = n % 12; if (REF.ear.has(pc)) REF.ear.delete(pc); else REF.ear.add(pc); $("#ref-more").replaceChildren(refEar()); }; keys.append(b);
  }
  if (REF.ear.size >= 3) {
    const score = []; for (let r = 0; r < 12; r++) for (const minor of [false, true]) { const sc = refScale(refName(r, minor)); let v = 0; REF.ear.forEach(pc => (v += sc.includes(pc) ? 1 : -2)); if (REF.ear.has(r)) v += .5; score.push([v, refName(r, minor)]); }
    score.sort((a, b) => b[0] - a[0]); fits.append(el("small", "", "It fits"), ...score.slice(0, 3).map(([, k]) => btn(k, "ref-pill" + (REF.song.key === k ? " on" : ""), () => { if (REF.song.key !== k) REF.song.chords = []; REF.song.key = k; REF.to = null; refRender(); refBar(); refTaught(); })));
  } else fits.append(el("small", "", REF.ear.size ? "A few more notes" : "Play the notes you hear in the song"));
  box.append(keys, fits); return box;
}

// ── the wheel: every key, the song's own outlined, the one to write in lit ─
function refArc(r0, r1, a0, a1) {
  const p = (r, a) => `${(r * Math.sin(a)).toFixed(2)} ${(-r * Math.cos(a)).toFixed(2)}`;
  return `M${p(r1, a0)}A${r1} ${r1} 0 0 1 ${p(r1, a1)}L${p(r0, a1)}A${r0} ${r0} 0 0 0 ${p(r0, a0)}Z`;
}
function refWheel() {
  const box = $("#ref-wheel"); let svg = $("svg", box);
  if (!svg) {
    const mk = (tag, at) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const k in at) e.setAttribute(k, at[k]); return e; };
    svg = mk("svg", { viewBox: "-180 -180 360 360", role: "group", "aria-label": "The key to write in" }); const spin = mk("g", { class: "rw-spin" });
    for (let n = 1; n <= 12; n++) for (const minor of [false, true]) {
      const a = (n - 1) * Math.PI / 6, gap = .03, [r0, r1] = minor ? [74, 122] : [127, 177], k = refAt(n, minor), mid = (r0 + r1) / 2, g = mk("g", { class: "rw-seg" + (minor ? " in" : ""), "data-key": k, tabindex: 0, role: "button", "aria-label": k });
      const tx = mk("text", { x: (mid * Math.sin(a)).toFixed(1), y: (-mid * Math.cos(a)).toFixed(1) }), tip = mk("title", {}); tx.textContent = refShort(k); tip.textContent = `${k}, ${n}${minor ? "A" : "B"}`;
      g.append(tip, mk("path", { d: refArc(r0, r1, a - Math.PI / 12 + gap, a + Math.PI / 12 - gap) }), tx); const pick = () => { if (!REF.song) return; REF.to = k; refTone(48 + refKey(k).root); refWheel(); refRenderSend(); refPreviewSoon(); };
      g.onclick = pick; g.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); e.stopPropagation(); pick(); } }; spin.append(g);
    }
    const hub = mk("g", { class: "rw-hub" }); hub.append(mk("circle", { r: 68 }), mk("text", { class: "rw-big", y: 6 }), mk("text", { class: "rw-sub", y: 32 })); svg.append(spin, hub); box.append(svg);
  }
  const s = REF.song, own = s && s.key, to = refTarget(), near = new Set();
  if (to) { const n = refNum(to), minor = refKey(to).minor; for (const d of [-1, 1]) near.add(refAt((n - 1 + d + 12) % 12 + 1, minor)); near.add(refAt(n, !minor)); }
  $$(".rw-seg", svg).forEach(g => { const k = g.dataset.key; g.classList.toggle("orig", k === own); g.classList.toggle("to", k === to); g.classList.toggle("near", near.has(k) && k !== to); });
  if (to) REF.spin += ((-(refNum(to) - 1) * 30 - REF.spin) % 360 + 540) % 360 - 180; svg.style.setProperty("--spin", `${REF.spin}deg`);
  const st = refShift(own, to); $(".rw-big", svg).textContent = to ? refShort(to) : "?"; $(".rw-sub", svg).textContent = !to ? "pick a key" : !own ? "write in" : st === 0 ? (to === own ? "own key" : "relative") : `${st > 0 ? "+" : "−"}${Math.abs(st)} semi`;
}
/** Semitones from one key to another; a key and its relative share their notes, so that is 0. */
function refShift(a, b) { const x = refKey(a), y = refKey(b); if (!x || !y) return 0; const major = (k) => (k.minor ? k.root + 3 : k.root); return ((major(y) - major(x)) % 12 + 18) % 12 - 6; }

// ── the small playlist: the parts to be written, each on its own lane ──────
const refBody = () => { const s = REF.song; return { title: s.title, artist: s.artist || "", key: s.key || "", to: refTarget() || s.key || "", tempo: s.tempo || null, genre: REF.genre || s.genre || "trap", genres: s.genres || [], chords: s.chords || [], bars: REF.bars, video: s.video || "" }; };
function refNames() {
  const box = $("#ref-names"), on = REF.hear || TN.run, hear = btn("", "rl-hear" + (on ? " on" : ""), () => (TN.run ? tnHush() : tnOn() ? tnPlay(false) : refHear()), on ? "Stop" : "Hear the parts, with simple sounds. Sent to the playlist they play your own"); hear.innerHTML = refSvg(on ? "pause" : "play"); hear.append(el("span", "", on ? "Stop" : "Hear it"));
  box.replaceChildren(hear, ...Object.entries(REF_PARTS).map(([id, [name, color]]) => { const b = btn("", "rl-part" + (REF.parts.has(id) ? " on" : ""), () => { if (REF.parts.has(id)) REF.parts.delete(id); else REF.parts.add(id); if (REF.hear) REF.hear.gains[id].gain.value = +REF.parts.has(id); if (TN.run && TN.run.era) TN.run.era[id].gain.value = +REF.parts.has(id); refNames(); refRenderSend(); refSpin(); }, `${REF.parts.has(id) ? "Leave out" : "Put back"} the ${name.toLowerCase()}`); b.style.setProperty("--c", color); b.append(el("i"), name); return b; }));
}
function refPreviewSoon() { clearTimeout(REF.pvTimer); REF.pvTimer = setTimeout(refPreview, 140); }
async function refPreview() {
  if (!REF.song || !REF.open) return; if (tnOn()) { refSpin(); return; } const body = refBody(), want = JSON.stringify(body); if (want === REF.pvKey) { refSpin(); return; } REF.pvKey = want;
  try { const r = await api("POST", "/songs/preview", body, { quiet: true }); if (REF.pvKey !== want) return; REF.pv = r; REF.pvAt = performance.now(); if (REF.hear) { refHush(); refHear(); } refSpin(); } catch (e) { if (REF.pvKey === want) { REF.pvKey = ""; toast(e.message, true); } }
}
const refSpin = () => { if (!REF.raf) REF.raf = requestAnimationFrame(refScore); };
/** Where the music is in the lanes, in sixteenths; -1 when nothing plays. */
function refPos(now) {
  const pv = REF.pv, steps = pv.bars * 16; if (REF.hear) { const at = (refAudio.currentTime - REF.hear.t0) / REF.hear.step; return at < 0 ? 0 : at % steps; }
  const s = REF.song; if (!REF.playing || !s.tempo || !REF.now || REF.now.video !== s.video) return -1; const at = (REF.t + (now - REF.tAt) / 1000 - REF.one) * s.tempo / 15; return ((at % steps) + steps) % steps;
}
/** Every note's place on the lanes, worked out once per size and song. */
function refLayout(W, H) {
  const pv = REF.pv, top = 24, steps = pv.bars * 16, lane = (H - top) / 4, x = (v) => v / steps * W, notes = [];
  pv.parts.forEach((p, i) => {
    const y0 = top + i * lane, drums = p.part === "drums", ps = p.notes.map(n => n[2]), kinds = drums ? [...new Set(ps)].sort((a, b) => b - a) : [], lo = Math.min(...ps), hi = Math.max(...ps), h = drums ? Math.max(2.5, Math.min(5, lane / Math.max(5, kinds.length) - 1)) : Math.max(3, Math.min(5, lane / 5)), room = lane - h - 8;
    for (const [at, len, pitch, vel] of p.notes) { const up = drums ? 1 - kinds.indexOf(pitch) / Math.max(1, kinds.length - 1) : hi > lo ? (pitch - lo) / (hi - lo) : .5; notes.push({ i, part: p.part, c: REF_PARTS[p.part][1], at, len, a: .42 + vel / 300, x: x(at), y: y0 + 4 + (1 - up) * room, w: Math.max(3, x(drums ? Math.min(len, .8) : len) - 1.5), h }); }
  });
  return { W, H, top, steps, pv, notes, still: null };
}
function refSheet(g, L, bar, age) {
  const { W, H, top, pv } = L, bw = W / pv.bars; g.textBaseline = "middle"; g.font = "600 11px Bahnschrift, 'Segoe UI', sans-serif";
  for (let b = 0; b < pv.bars; b++) {
    if (b % 2 === 0) { g.fillStyle = "#ffffff07"; g.beginPath(); g.roundRect(b * bw, top - 2, bw, H - top + 2, 8); g.fill(); }
    const k = Math.max(0, Math.min(1, (age - b * 60) / 300)); g.globalAlpha = k; g.fillStyle = b === bar ? "#ff8a3d" : pv.chords.length ? "#cfc6b8" : "#6d665c"; g.fillText(pv.chords[b] || String(b + 1), b * bw + 6, 10 + (1 - k) * 8); g.globalAlpha = 1;
  }
}
function refScore(now) {
  REF.raf = 0; const file = REF.open && REF.mode === "song" && tnOn() ? tnSheet() : null, c = $("#ref-score"), pv = REF.pv, W = c.clientWidth, H = c.clientHeight; if (!REF.open || REF.mode !== "song" || !pv || !W) return;
  if (now - REF.drawn < 24) { refSpin(); return; } REF.drawn = now;
  const dpr = Math.min(1.5, devicePixelRatio || 1); if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) { c.width = Math.round(W * dpr); c.height = Math.round(H * dpr); }
  let L = REF.lay; if (!L || L.pv !== pv || L.W !== W || L.H !== H) L = REF.lay = refLayout(W, H); const g = c.getContext("2d"), age = still.matches ? 1e9 : now - REF.pvAt, pos = file ?? refPos(now), bar = pos < 0 ? -1 : Math.floor(pos / 16), set = [...REF.parts].join();
  g.setTransform(dpr, 0, 0, dpr, 0, 0); g.clearRect(0, 0, W, H);
  if (age < 1700) {  // they rain in, bar by bar
    refSheet(g, L, bar, age); for (const n of L.notes) { const k = Math.max(0, Math.min(1, (age - n.at / L.steps * 620 - n.i * 110) / 460)); if (!k) continue; const e = 1 - (1 - k) ** 3, over = 1 + Math.sin(k * Math.PI) * .9; g.fillStyle = n.c; g.globalAlpha = Math.min(1, e * (REF.parts.has(n.part) ? n.a : .13)); g.beginPath(); g.roundRect(n.x, n.y - (1 - e) * 22 - (over - 1) * n.h / 2, n.w, n.h * over, n.h / 2); g.fill(); } g.globalAlpha = 1;
  } else {  // then the sheet is one picture, and only what sounds is drawn again
    if (!L.still || L.set !== set || L.bar !== bar) { const o = L.still = L.still || new OffscreenCanvas(c.width, c.height), q = o.getContext("2d"); o.width = c.width; o.height = c.height; q.setTransform(dpr, 0, 0, dpr, 0, 0); refSheet(q, L, bar, 1e9); for (const n of L.notes) { q.fillStyle = n.c; q.globalAlpha = Math.min(1, REF.parts.has(n.part) ? n.a : .13); q.beginPath(); q.roundRect(n.x, n.y, n.w, n.h, n.h / 2); q.fill(); } L.set = set; L.bar = bar; }
    g.drawImage(L.still, 0, 0, W, H);
  }
  if (pos >= 0) {
    const a = pos / L.steps * W, w = W / pv.bars * 1.2, t = g.createLinearGradient(a - w, 0, a, 0); t.addColorStop(0, "#ff8a3d00"); t.addColorStop(1, "#ff8a3d2e"); g.fillStyle = t; g.fillRect(a - w, L.top - 2, w, H - L.top + 2);
    for (const n of L.notes) { const since = pos - n.at, hit = since >= 0 && REF.parts.has(n.part) ? 1 - since / Math.max(3, n.len) : 0; if (hit <= 0) continue; g.fillStyle = n.c; for (const [grow, alpha] of [[7, .14], [3.5, .22], [1.2, 1]]) { const d = grow * hit; g.globalAlpha = alpha * hit; g.beginPath(); g.roundRect(n.x - d, n.y - d, n.w + d * 2, n.h + d * 2, n.h / 2 + d); g.fill(); } }
    g.globalAlpha = .25; g.fillStyle = "#ff8a3d"; g.fillRect(a - 3, L.top - 4, 6, H - L.top + 4); g.globalAlpha = 1; g.fillStyle = "#ffd9bd"; g.fillRect(a - .75, L.top - 4, 1.5, H - L.top + 4);
  }
  $("#ref-lanes").classList.toggle("follow", REF.playing && pos >= 0); if (pos >= 0 || age < 1700) refSpin();
}
/** Hear the parts before they are sent, on plain sounds. */
function refHear() {
  if (REF.hear) { refHush(); return; } const pv = REF.pv; if (!pv) return; if (REF.playing) refYT({ pause: 1 }); refAudio = refAudio || new AudioContext(); refAudio.resume();
  const out = refAudio.createGain(), squeeze = refAudio.createDynamicsCompressor(), gains = {}; out.gain.value = .75; out.connect(squeeze).connect(refAudio.destination); for (const id in REF_PARTS) { gains[id] = refAudio.createGain(); gains[id].gain.value = +REF.parts.has(id); gains[id].connect(out); }
  const step = 15 / (pv.pace || 120), t0 = refAudio.currentTime + .08, long = pv.bars * 16 * step, h = REF.hear = { t0, step, gains, out, timer: 0 }; let round = 0;
  const lay = () => { const from = t0 + round++ * long; for (const p of pv.parts) for (const n of p.notes) refVoice(p.part, n, from + n[0] * step, n[1] * step, gains[p.part]); h.timer = setTimeout(lay, (from + long - refAudio.currentTime - .4) * 1000); }; lay(); refNames(); refSpin();
}
function refHush() { const h = REF.hear; if (!h) return; REF.hear = null; clearTimeout(h.timer); h.out.gain.setTargetAtTime(0, refAudio.currentTime, .02); setTimeout(() => h.out.disconnect(), 200); refNames(); }
function refVoice(part, [, , pitch, vel], t, len, out) {
  const A = refAudio, g = A.createGain(), v = vel / 127; let src, end; g.connect(out); const osc = (type, f) => { const o = A.createOscillator(); o.type = type; o.frequency.value = f; return o; }, pass = (type, f) => { const b = A.createBiquadFilter(); b.type = type; b.frequency.value = f; b.connect(g); return b; };
  if (part === "drums") {
    const low = pitch === 36 || pitch === 45; end = pitch === 36 ? .28 : pitch === 46 ? .22 : pitch === 42 ? .05 : .16; g.gain.setValueAtTime(v * (low ? .9 : pitch < 42 ? .45 : .2), t); g.gain.exponentialRampToValueAtTime(.001, t + end);
    if (low) { src = osc("sine", 150); src.frequency.setValueAtTime(pitch === 36 ? 150 : 320, t); src.frequency.exponentialRampToValueAtTime(pitch === 36 ? 44 : 170, t + .09); src.connect(g); }
    else { if (!REF.noise) { REF.noise = A.createBuffer(1, A.sampleRate / 2, A.sampleRate); const d = REF.noise.getChannelData(0); for (let i = 0; i < d.length; i++) d[i] = Math.random() * 2 - 1; } src = A.createBufferSource(); src.buffer = REF.noise; src.connect(pass("highpass", pitch < 42 ? 1400 : 7200)); }
  } else {
    const f = 440 * 2 ** ((pitch - 69) / 12), peak = v * (part === "bass" ? .5 : part === "chords" ? .13 : .24); end = Math.max(.12, len) + .16; src = osc(part === "bass" ? "sawtooth" : part === "chords" ? "sawtooth" : "triangle", f); src.connect(pass("lowpass", part === "bass" ? 420 : part === "chords" ? 1500 : 5200));
    g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(peak, t + (part === "chords" ? .03 : .008)); g.gain.setValueAtTime(peak * .8, t + Math.max(.04, len * .8)); g.gain.linearRampToValueAtTime(0, t + end);
  }
  src.start(t); src.stop(t + end + .02);
}
function refTone(n) {
  refAudio = refAudio || new AudioContext(); refAudio.resume(); const t = refAudio.currentTime, o = refAudio.createOscillator(), g = refAudio.createGain();
  o.type = "triangle"; o.frequency.value = 440 * 2 ** ((n - 69) / 12); g.gain.setValueAtTime(0, t); g.gain.linearRampToValueAtTime(.18, t + .01); g.gain.exponentialRampToValueAtTime(.001, t + .9); o.connect(g).connect(refAudio.destination); o.start(t); o.stop(t + 1);
}

// ── send it ──────────────────────────────────────────────────────────────
/** The key to write in: picked on the wheel, else the open song's key, else two semitones up. */
function refTarget() {
  const s = REF.song; if (!s) return ""; if (REF.to) return REF.to; if (refKey(P.key || "")) return P.key; const k = refKey(s.key); return k ? refName(k.root + 2, k.minor) : "";
}
const refUseTempo = () => !!(REF.song && (REF.song.tempo || tnOn())) && (REF.useTempo ?? !P.clips.length);
function refRenderSend() {
  const s = REF.song, to = refTarget(), p = el("p", "ref-say"), word = (text, on, fn, title) => btn(text, "ref-word" + (on ? " on" : ""), fn, title), genre = REF.genre || s.genre || "trap", n = REF.parts.size;
  if (tnOn()) p.append(TN.row.id.startsWith("s:") ? "The four sounds of " : "Every part of ", el("b", "", TN.row.name)); else p.append(word(`${REF.bars} bars`, true, () => { REF.bars = REF.bars === 4 ? 8 : REF.bars === 8 ? 16 : 4; refRenderSend(); refPreviewSoon(); }, "4, 8 or 16 bars"), " of ", word(REF_GENRES[genre] || genre, true, (e) => refGenres(e.currentTarget), "Pick the style"), " in ", el("b", "", to || "its style's own key"));
  const bpm = tnOn() ? TN.song.tempo * tnPace() : s.tempo; if (bpm) { const use = refUseTempo(); p.append(", ", word(`at ${refBpm(bpm)} BPM`, use, () => { REF.useTempo = !use; refRenderSend(); }, use ? "Your song's tempo changes to this. Click to keep yours" : "Your song keeps its tempo. Click to use this one")); }
  const go = btn("", "ref-go", () => refSend()); go.innerHTML = '<svg viewBox="0 0 20 20"><path d="M3 5h9M3 10h9M3 15h6M14 12l3 3-3 3M17 15h-5"/></svg><span>Send to Playlist</span>'; go.disabled = REF.busy || !(n || tnOn()); const one = btn("Tap on the 1", "ref-one", () => { REF.one = REF.t + (performance.now() - REF.tAt) / 1000; squash(one); }, "Lines the lanes up with the video: click it on the first beat of a bar");
  $("#ref-send").replaceChildren(p, el("span", "grow"), one, go);
}
function refGenres(at) {
  $$(".ref-menu").forEach(m => m.remove()); const m = el("div", "ref-menu"), now = REF.genre || REF.song.genre || "trap"; Object.entries(REF_GENRES).forEach(([id, name]) => m.append(btn(name, now === id ? "on" : "", () => { REF.genre = id; m.remove(); refRenderSend(); refPreviewSoon(); })));
  document.body.append(m); const r = at.getBoundingClientRect(); m.style.left = Math.max(8, Math.min(innerWidth - 250, r.left - 10)) + "px"; m.style.bottom = innerHeight - r.top + 10 + "px"; spring(m, [{ opacity: 0, transform: "translateY(8px) scale(.96)" }, { opacity: 1, transform: "none" }], { ms: 380 }); refAway(m);
}
const refAway = (node) => setTimeout(() => { const off = (e) => { if (e.type === "keydown" ? e.key !== "Escape" : node.contains(e.target)) return; if (e.type === "keydown") e.stopImmediatePropagation(); node.remove(); removeEventListener("pointerdown", off, true); removeEventListener("keydown", off, true); }; addEventListener("pointerdown", off, true); addEventListener("keydown", off, true); }, 0);
async function refSend() {
  const s = REF.song; if (!s || REF.busy) return; if (tnOn()) return tnSend(); REF.busy = true; refHush(); refRenderSend(); const use = refUseTempo();
  try {
    await save(); const r = await api("POST", "/songs/sketch", { ...refBody(), parts: [...REF.parts], use_tempo: use, start: 0 }, { quiet: true });
    await pullSong(r.clips); if (r.tempo && use) setTempo(r.tempo); s.to = r.to; if (REF.now && refWho(REF.now) === refWho(s)) REF.now.to = r.to; else refNow(s); refKeep(s); REF.pinned = true; refVideo("down"); refToggle(false); goView("playlist"); landClips(r.clips); refBar();
    say(`${r.parts.join(", ")} from "${s.title}", written in ${r.to}${r.key && r.key !== r.to ? ` (the song is in ${r.key})` : ""}. Its own key and its parts stay in the bar below.`, [["Open the notes", () => goView("roll")], ["Dismiss", dismiss]]);
  } catch (e) { toast(e.message, true); }
  REF.busy = false; if (REF.song) refRenderSend();
}

// ── a clip that came from a song ─────────────────────────────────────────
const refSourceOf = (p) => (p && p.source && p.source.title ? p.source : null);
/** Clicking such a clip brings the song back in the bar: its own key, the key it is in, its parts. */
function openSongBox(pid) {
  const p = pat(pid), src = refSourceOf(p); if (!src) return; sel = p.id; REF.pinned = true;
  if (REF.now && refWho(REF.now) === refWho(src)) { REF.now.to = src.to; refBar(); return; }
  refNow({ title: src.title, artist: src.artist, video: src.video, key: src.key, to: src.to, tempo: +src.tempo || null, genre: src.genre, genres: [], chords: src.chords ? src.chords.split(" ") : [] }); refQueue();
}

function wireReference() {
  refBarBuild(); $("#ref-tab").onclick = () => refToggle(); $("#ref-back").onclick = refBack; const q = $("#ref-q");
  q.onkeydown = (e) => { if (e.key === "Enter") { refSearch(q.value); q.blur(); } if (e.key === "Escape") { e.stopPropagation(); q.blur(); } }; q.onfocus = () => { q.select(); if (REF.mode === "song" && REF.list.length) refMode("finding"); };
  const big = $("#ref-hq"); big.onkeydown = (e) => { if (e.key === "Enter") { refSearch(big.value); big.blur(); } if (e.key === "Escape") { e.stopPropagation(); big.blur(); } }; big.onfocus = () => big.select(); $("#ref-hgo").onclick = () => refSearch(big.value);
  for (const i of [q, big]) i.onpaste = () => setTimeout(() => { if (/youtu\.?be/.test(i.value)) refSearch(i.value); }, 0); $("#ref-wall").addEventListener("scroll", refScrolled, { passive: true });
  $("#ref-keys").onclick = (e) => refKeysPop(e.currentTarget); $("#ref-veil").onclick = () => refVideo("up"); $("#ref-slot").onclick = () => refVideo("up", true);
  addEventListener("keydown", (e) => {
    if (e.defaultPrevented || (e.target.closest && e.target.closest("input, textarea, [contenteditable]")) || e.ctrlKey || e.altKey || e.metaKey) return; const take = () => { e.preventDefault(); e.stopImmediatePropagation(); };
    if (e.key === "Escape" && REF.vid === "full") { take(); refVideo("up"); } else if (e.key === "Escape" && REF.open && !$(".ref-menu, .ref-pop")) { take(); refBack(); } else if (e.key === " " && REF.open && REF.now && REF.now.video) { take(); refPlayPause(); }
  }, true);
  const ro = new ResizeObserver(() => { if (performance.now() - REF.moved > 700) refPlace(true); refSpin(); }); ro.observe($("#ref-slot")); ro.observe($("#ref-score")); ro.observe($("#ref-bar")); addEventListener("resize", () => refPlace(true)); $("#ref-stage").addEventListener("scroll", () => refPlace(true)); refPlace(true); refWall();
}
/** The user's own free keys for song data. */
async function refKeysPop(at) {
  let st = {}; try { st = await api("GET", "/settings", undefined, { quiet: true }); } catch { /* still lets them type one */ } const saved = st.song_keys || {};
  const pop = el("div", "ref-pop"), link = (text, url) => { const a = el("a", "", text); a.href = url; a.target = "_blank"; a.rel = "noopener"; return a; };
  const row = (id, name, url, about, get) => { const r = el("label"), inp = el("input"); inp.type = "password"; inp.placeholder = saved[id] ? "Saved. Type to replace" : "Paste your key"; inp.autocomplete = "off"; inp.onchange = () => api("PATCH", "/settings", { [id]: inp.value }).then(() => { inp.value = ""; inp.placeholder = "Saved"; toast(`${name} key saved`); }).catch(quietly); r.append(el("b", "", name), el("small", "", about), inp, link(get, url)); return r; };
  pop.append(row("getsongbpm_key", "GetSongBPM", "https://getsongbpm.com/api", "Key and tempo of most songs, at once", "Song data by GetSongBPM: get a free key"), row("youtube_key", "YouTube", "https://developers.google.com/youtube/v3/getting-started", "Searches through YouTube's official service, about 100 a day", "Get a free key"));
  document.body.append(pop); const r = at.getBoundingClientRect(); pop.style.top = r.bottom + 8 + "px"; pop.style.right = innerWidth - r.right + "px"; spring(pop, [{ opacity: 0, transform: "translateY(-8px) scale(.96)" }, { opacity: 1, transform: "none" }], { ms: 420 }); refAway(pop);
}
