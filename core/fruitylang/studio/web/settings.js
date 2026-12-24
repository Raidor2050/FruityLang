// Settings: updates from GitHub, start with Windows, where FL is, what's connected.
"use strict";

let UPD = null;  // the newest update state
const mb = (n) => `${Math.round(n / 1e6)} MB`;

function toggle(text, on, change) {
  const l = el("label", "switch"), box = el("input"); box.type = "checkbox"; box.checked = on; box.setAttribute("role", "switch");
  box.onchange = () => change(box.checked, box); l.append(el("span", "", text), box, el("i")); return l;
}

function updateCard() {
  const u = UPD, card = el("section", "upd" + (u.newer ? " new" : "")), head = el("div", "upd-head"); card.id = "upd";
  const title = u.busy ? `${u.busy}${u.busy === "Downloading" ? ` ${Math.round(u.progress * 100)}%` : ""}` : u.newer ? `FruityLang ${u.latest} is here` : `FruityLang ${u.version}`;
  head.append(el("b", "", title)); card.append(head);
  if (u.busy) { const bar = el("div", "bar"); bar.append(el("i")); bar.style.setProperty("--p", u.busy === "Downloading" ? u.progress : 1); card.append(bar, el("p", "", "Your song is saved. FruityLang closes and reopens by itself.")); return card; }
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

/** Live voice is an update of its own: the speech model, fetched once when it is asked for. */
function voiceCard() {
  const s = CR.ears, card = el("section", "upd" + (s.offer && s.fetching == null ? " new" : "")), head = el("div", "upd-head"), going = s.fetching != null; card.id = "upd-voice"; card.hidden = !(s.here || s.offer || going);
  head.append(el("b", "", going ? `Getting live voice ${Math.round(s.fetching * 100)}%` : "Live voice for Create")); card.append(head);
  if (going) { const bar = el("div", "bar"); bar.append(el("i")); bar.style.setProperty("--p", s.fetching); card.append(bar); }
  else if (s.here) card.append(el("p", "", "Installed. Create acts on what you say while you say it"));
  else { if (s.bad) card.append(el("p", "bad", s.bad)); card.append(el("p", "", `Create acts on your words while you say them. A one-time download of ${mb(s.offer)}; what you say stays on this PC`), btn("Get it", "btn hot big", voiceGet)); }
  return card;
}
function voiceDraw() { $("#upd-voice")?.replaceWith(voiceCard()); }
const voiceGet = () => api("POST", "/create/ears", { get: true }).then((state) => crEars({ state })).catch(quietly);

function takeUpdate(u) {
  const was = UPD; UPD = u; $("#settings-btn").classList.toggle("new", u.newer); $("#settings-btn").title = u.newer ? `Settings: FruityLang ${u.latest} is ready` : "Settings";
  $("#upd")?.replaceWith(updateCard());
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
/** Where the sound goes, and how the engine that makes it is doing. */
function speakerPick(s) {
  if (!s.speakers.length) return []; const pick = el("select", "rename"); pick.setAttribute("aria-label", "Sound comes out of"); pick.append(new Option("Windows' own choice of speakers", ""), ...s.speakers.map(x => new Option(x.name, x.id))); pick.value = s.speaker || ""; pick.onkeydown = (e) => e.stopPropagation();
  pick.onchange = () => api("PATCH", "/settings", { speaker: pick.value }).then(() => toast("The sound comes from there now")).catch(quietly);
  const e = s.engine, keys = e.keyboards.length ? `Connected: ${e.keyboards.join(", ")}` : "Plug in a MIDI keyboard or controller and it works";
  return [pick, el("small", "", `${e.ms ? `${Math.round(e.ms)} ms to the speakers, ${Math.round(e.load * 100)}% busy. ` : ""}${keys}`), btn("Controllers and links", "btn", () => mlOpen($("#settings-btn")))];
}

async function openSettings() {
  const s = await api("GET", "/settings"); UPD = s.update;
  const fl = s.checks.map(c => { const r = el("div", "check" + (c.ok ? " ok" : "")); r.append(el("i"), el("span", "", c.text)); return r; });
  const path = el("input", "rename"); path.value = s.fl_exe || ""; path.placeholder = "Path to FL64.exe"; path.spellcheck = false; path.setAttribute("aria-label", "FL Studio program");
  const keep = async () => { if (path.value.trim() && path.value.trim() !== s.fl_exe) try { const r = await api("PATCH", "/settings", { fl_exe: path.value.trim().replace(/^"|"$/g, "") }); path.value = s.fl_exe = r.fl_exe; toast("FL Studio found"); } catch { path.value = s.fl_exe || ""; } };
  path.onkeydown = (e) => { e.stopPropagation(); if (e.key === "Enter") path.blur(); }; path.onblur = keep;
  const links = el("div", "checks"); links.append(...fl);
  openPop($("#settings-btn"), [el("h3", "", "Settings"), updateCard(), voiceCard(), links, ...speakerPick(s), el("small", "", `FL Studio${s.fl_version ? " " + s.fl_version : ""}`), path,
    toggle("Start with Windows", s.autostart, (v, box) => api("PATCH", "/settings", { autostart: v }).catch(() => (box.checked = !v))),
    toggle("Side panel", document.body.classList.contains("browse"), (v) => showBrowser(null, v)),
    toggle("Live link with FL Studio", s.live, (v, box) => api("PATCH", "/settings", { live: v }).then(() => { toast(v ? "FL Studio follows what you do here" : "FruityLang works by itself"); loadProject(); loadChannels(); openSettings().catch(quietly); }).catch(() => (box.checked = !v))),
    ...(!s.live ? [] : [toggle("Play songs in FL, with its own sound", s.sound === "fl", (v, box) => api("PATCH", "/settings", { sound: v ? "fl" : "here" }).then(() => toast(v ? "FL plays the songs it has open" : "FruityLang plays, and FL follows")).catch(() => (box.checked = !v)))]),
    toggle("Welcome at the start", hiWanted(), (v) => { localStorage.welcome = v ? "1" : "0"; }),
    toggle("Dial clicks", localStorage.clicks !== "0", (v) => { localStorage.clicks = v ? "1" : "0"; detent(120); }),
    jogPick(), filesPick(s.files), layoutPick(),
    lookPick()], "settings-pop");
  api("GET", "/create/ears", undefined, { quiet: true }).then((e) => { CR.ears = e; voiceDraw(); }).catch(quietly);
  if (!UPD.busy && Date.now() / 1000 - (UPD.checked || 0) > 120) api("POST", "/update/check", undefined, { quiet: true }).then(takeUpdate).catch(quietly);
}

function wireSettings() {
  $("#settings-btn").onclick = () => openSettings().catch(quietly);
  $("#side-toggle").onclick = () => showBrowser(null, !document.body.classList.contains("browse"));
  $("#crt-toggle").onclick = () => CRT.toggle();
  if (localStorage.crtMode === "1") CRT.set("crt", false);
}
