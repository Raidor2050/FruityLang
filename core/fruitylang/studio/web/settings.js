// Settings: updates from GitHub, start with Windows, where FL is, what's connected.
"use strict";

let UPD = null;  // the newest update state
const mb = (n) => `${Math.round(n / 1e6)} MB`;

function toggle(text, on, change) {
  const l = el("label", "switch"), box = el("input"); box.type = "checkbox"; box.checked = on; box.setAttribute("role", "switch");
  box.onchange = () => change(box.checked, box); l.append(el("span", "", text), box, el("i")); return l;
}

const updFar = (u) => (u.busy === "Downloading" ? u.progress : null), updSays = (u) => `${u.busy}${u.busy === "Downloading" ? ` ${Math.round(u.progress * 100)}%` : ""}`;
/** While it is busy the card stays and only its bar and words move on: a new card each time would stutter. */
function updateDraw() {
  const card = $("#upd"); if (!card) return; if (!UPD.busy || !card.classList.contains("busy")) return card.replaceWith(updateCard());
  const b = $(".upd-head b", card), says = updSays(UPD); if (b.textContent !== says) b.textContent = says; farTo($(".bar", card), updFar(UPD));
}
function updateCard() {
  const u = UPD, card = el("section", "upd" + (u.newer ? " new" : "")), head = el("div", "upd-head"); card.id = "upd";
  const title = u.busy ? updSays(u) : u.newer ? `FruityLang ${u.latest} is here` : `FruityLang ${u.version}`;
  head.append(el("b", "", title)); card.append(head);
  if (u.busy) { card.classList.add("busy"); card.append(farBar(updFar(u)), el("p", "", "Your song is saved. FruityLang closes and reopens by itself.")); return card; }
  if (u.error) card.append(el("p", "bad", u.error));
  else if (u.newer) card.append(el("p", "", `You have ${u.version}. ${mb(u.size)}`));
  else card.append(el("p", "", u.checked ? "You're up to date" : "Looking for updates"));
  if (u.newer && u.notes) card.append(el("div", "notes", u.notes.replace(/[*`]/g, "")));
  if (u.newer && u.source) card.append(el("p", "", "This copy runs from source. Update it with git pull."));
  else if (u.ready) card.append(btn(u.failed ? "Try again" : "Update now", "btn hot big", async () => { await save(); takeUpdate(await api("POST", "/update/install")); }));
  if (u.newer && !u.source && u.error) {  // the way that always works: the installer replaces this copy
    const a = el("a", "", "Or download the installer and run it"); a.href = u.installer; a.target = "_blank"; a.rel = "noopener"; card.append(a);
  }
  if (!u.newer) head.append(btn("Check now", "btn", async (e) => { e.target.disabled = true; e.target.textContent = "Checking"; takeUpdate(await api("POST", "/update/check")); }));
  return card;
}

/** Claude Code and FruityLang: connected by itself where it can be, else with one press, else with a text for Claude. */
let CLD = null;
function claudeCard() {
  const c = CLD, card = el("section", "upd"); card.id = "upd-claude"; card.hidden = !c; if (!c) return card;
  const head = el("div", "upd-head"), acts = el("div", "fx-acts"), copy = btn("Copy a prompt for Claude", "btn", claudeWords, "Paste it into Claude, and Claude connects them for you"); card.append(head);
  if (c.linked) {
    head.append(el("b", "", "Claude Code is connected"), btn("Disconnect", "btn", () => claudeSet(false)));
    card.append(el("p", "", "Open Claude Code anywhere and ask for a beat. It works on the song you have open"));
    return card;
  }
  head.append(el("b", "", c.found ? "Connect Claude Code" : "Claude Code"));
  card.append(el("p", c.bad ? "bad" : "", c.bad || (c.found ? "Then you can ask Claude for a beat, and it works on the song you have open" : `It isn't on this ${document.documentElement.classList.contains("mac") ? "Mac" : "PC"} yet. With it, you can ask for whole songs in your own words. Everything else works without it`)));
  acts.append(c.found ? btn(c.busy ? "Connecting" : "Connect", "btn hot", () => claudeSet(true)) : btn("Get Claude Code", "btn hot", () => api("POST", "/system/get_claude").catch(quietly)), copy); card.append(acts); return card;
}
function claudeDraw() { $("#upd-claude")?.replaceWith(claudeCard()); }
async function claudeSet(connect) {
  CLD = { ...CLD, busy: true, bad: "" }; claudeDraw();
  try { CLD = await api("POST", "/claude", { connect }, { quiet: true }); toast(connect ? "Claude Code is connected" : "Claude Code is disconnected"); } catch (e) { CLD = { ...CLD, busy: false, bad: e.message }; }
  claudeDraw();
}
async function claudeWords() {
  try { await navigator.clipboard.writeText(CLD.words); toast("Copied. Paste it into Claude, and Claude connects them"); } catch { toast("Couldn't copy it", true); }
}
const claudeLook = () => api("GET", "/claude", undefined, { quiet: true }).then((c) => { CLD = c; claudeDraw(); return c; });
/** Said once: that they are connected now, or how to connect them. */
async function claudeFirst() {
  const c = await claudeLook(); if (c.fresh) { localStorage.claudeSaid = "1"; return void toast("Connected to your Claude Code. Ask it for a beat"); }
  if (c.linked || localStorage.claudeSaid || !c.found) return; localStorage.claudeSaid = "1";
  toast("Claude Code is here but not connected. Settings can connect it");
}

/** Live voice is an update of its own: the speech model, fetched once when it is asked for. */
function voiceCard() {
  const s = CR.ears, card = el("section", "upd" + (s.offer && s.fetching == null ? " new" : "")), head = el("div", "upd-head"), going = s.fetching != null; card.id = "upd-voice"; card.hidden = !(s.here || s.offer || going); const more = s.here && s.offer;
  head.append(el("b", "", going ? `Getting live voice ${Math.round(s.fetching * 100)}%` : "Live voice for Create")); card.append(head);
  if (going) { card.classList.add("busy"); card.append(farBar(s.fetching)); }
  else if (s.here && !more) card.append(el("p", "", "Installed. Create acts on what you say while you say it, and leaves out the music that plays"));
  else { if (s.bad) card.append(el("p", "bad", s.bad)); card.append(el("p", "", more ? `Better ears are ready: they get far more of your words right. A one-time download of ${mb(s.offer)}; what you say stays on this PC` : `Create acts on your words while you say them. A one-time download of ${mb(s.offer)}; what you say stays on this PC`), btn(more ? "Get better ears" : "Get it", "btn hot big", voiceGet)); }
  return card;
}
function voiceDraw() {
  const card = $("#upd-voice"), far = CR.ears.fetching; if (!card) return; if (far == null || !card.classList.contains("busy")) return card.replaceWith(voiceCard());
  $(".upd-head b", card).textContent = `Getting live voice ${Math.round(far * 100)}%`; farTo($(".bar", card), far);
}
const voiceGet = () => api("POST", "/create/ears", { get: true }).then((state) => crEars({ state })).catch(quietly);

function takeUpdate(u) {
  const was = UPD; UPD = u; $("#settings-btn").classList.toggle("new", u.newer); $("#settings-btn").title = u.newer ? `Settings: FruityLang ${u.latest} is ready` : "Settings";
  updateDraw(); if (SETS) SETS.update = u;
  if (u.newer && !was?.newer && !u.busy && $("#pop").hidden) toast(`FruityLang ${u.latest} is ready in Settings`);
  if (u.busy === "Restarting") job("working", "Restarting into the new version");
}

/** How the app looks. The CRT button in the corner goes through the same three. */
function lookPick() {
  const row = el("div", "sort"), seg = el("div", "seg"); row.append(el("span", "", "Look"), seg);
  for (const [t, m] of [["Plain", ""], ["CRT", "crt"], ["Psychedelic", "trip"]]) seg.append(btn(t, m === CRT.mode ? "on" : "", () => { closePop(); CRT.set(m); })); return row;
}
/** Where FruityLang keeps its songs, sounds and temporary files, and the way to another drive. */
function filesPick(f) {
  const gb = (n) => (n > 1e9 ? `${(n / 1e9).toFixed(1)} GB` : `${Math.max(1, Math.round(n / 1e6))} MB`), row = el("div", "sort"), said = el("span", "", `Files, ${gb(f.size)}`), all = (f.drives || []).sort((a, b) => b.free - a.free); said.title = f.home; row.append(said);
  const go = async (to) => { try { await api("POST", "/settings/files", { to }); closePop(); toast("Moving. FruityLang opens again by itself"); } catch { /* said already */ } };
  row.append(btn(f.home.length > 24 ? f.home.slice(0, 3) + "…" + f.home.slice(-18) : f.home, "btn", (e) => openMenu(e, all.length ? all.map(d => [`Move to ${d.path} and open again (${gb(d.free)} free)`, () => go(d.path)]) : [["There's no other drive to move them to", () => {}]]), `${f.home}. Songs, recordings, learned faces and temporary files. Click to keep them on another drive`));
  return row;
}
/** What Settings shows, as it was last seen: it opens with that at once and is brought up to date while you look. */
let SETS = null, setsAt = 0, setsAsked = null;
const setSet = (body) => api("PATCH", "/settings", body).then((s) => { setsAt = performance.now(); return (SETS = s); });
const askSettings = () => (setsAsked = setsAsked || api("GET", "/settings", undefined, { quiet: true }).then((s) => { SETS = s; setsAt = performance.now(); return s; }).finally(() => { setsAsked = null; }));
/** What would look different: the engine's load and the size on the drive change all the time. */
const setsLook = (s) => JSON.stringify([s.autostart, s.fl_exe, s.fl_version, s.live, s.sound, s.speaker, s.speakers, s.checks, s.files.home, (s.files.drives || []).length, (s.engine || {}).keyboards]);
async function freshSettings() {
  const was = SETS && setsLook(SETS), s = await askSettings(), p = $("#pop"), a = document.activeElement; if (p.hidden || !p.classList.contains("settings-pop")) return;
  if (!UPD || !UPD.busy) { UPD = s.update; updateDraw(); } if (setsLook(s) === was || (p.contains(a) && /INPUT|SELECT/.test(a.tagName) && a.type !== "checkbox")) return;
  const at = p.scrollTop; p.replaceChildren(...settingsNodes(s)); p.scrollTop = at;
}

function settingsNodes(s) {
  const fl = s.checks.map(c => { const r = el("div", "check" + (c.ok ? " ok" : "")); r.append(el("i"), el("span", "", c.text)); return r; });
  const path = el("input", "rename"); path.value = s.fl_exe || ""; path.placeholder = "Path to FL64.exe"; path.spellcheck = false; path.setAttribute("aria-label", "FL Studio program");
  const keep = async () => { if (path.value.trim() && path.value.trim() !== s.fl_exe) try { const r = await setSet({ fl_exe: path.value.trim().replace(/^"|"$/g, "") }); path.value = s.fl_exe = r.fl_exe; toast("FL Studio found"); } catch { path.value = s.fl_exe || ""; } };
  path.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") path.blur(); }; path.onblur = keep;
  const links = el("div", "checks"); links.append(...fl);
  return [el("h3", "", "Settings"), updateCard(), audioPick(s), voiceCard(), yoCard(), claudeCard(), links, el("small", "", `FL Studio${s.fl_version ? " " + s.fl_version : ""}`), path,
    toggle("Start with Windows", s.autostart, (v, box) => setSet({ autostart: v }).catch(() => (box.checked = !v))),
    toggle("Side panel", document.body.classList.contains("browse"), (v) => showBrowser(null, v)),
    toggle("Live link with FL Studio", s.live, (v, box) => setSet({ live: v }).then(() => { toast(v ? "FL Studio follows what you do here" : "FruityLang works by itself"); loadProject(); loadChannels(); openSettings().catch(quietly); }).catch(() => (box.checked = !v))),
    ...(!s.live ? [] : [toggle("Play songs in FL, with its own sound", s.sound === "fl", (v, box) => setSet({ sound: v ? "fl" : "here" }).then(() => toast(v ? "FL plays the songs it has open" : "FruityLang plays, and FL follows")).catch(() => (box.checked = !v)))]),
    toggle("Welcome at the start", hiWanted(), (v) => { localStorage.welcome = v ? "1" : "0"; }),
    toggle("Dial clicks", localStorage.clicks !== "0", (v) => { localStorage.clicks = v ? "1" : "0"; detent(120); }),
    jogPick(), filesPick(s.files), layoutPick(),
    lookPick()];
}
async function openSettings() {
  const known = SETS; if (!known) await askSettings(); if (!UPD || !UPD.busy) UPD = SETS.update; openPop($("#settings-btn"), settingsNodes(SETS), "settings-pop"); if (known) freshSettings().catch(quietly);
  api("GET", "/create/ears", undefined, { quiet: true }).then((e) => { CR.ears = e; voiceDraw(); }).catch(quietly); claudeLook().catch(quietly);
  if (!UPD.busy && Date.now() / 1000 - (UPD.checked || 0) > 120) api("POST", "/update/check", undefined, { quiet: true }).then(takeUpdate).catch(quietly);
}

function wireSettings() {
  $("#settings-btn").onclick = () => openSettings().catch(quietly); $("#settings-btn").onpointerenter = () => { if (performance.now() - setsAt > 20000) askSettings().catch(quietly); }; setTimeout(() => { if (!SETS) askSettings().catch(quietly); }, 5000); setTimeout(() => claudeFirst().catch(quietly), 12000);
  $("#side-toggle").onclick = () => showBrowser(null, !document.body.classList.contains("browse"));
  $("#crt-toggle").onclick = () => CRT.toggle();
  if (localStorage.crtMode === "1") CRT.set("crt", false);
}
