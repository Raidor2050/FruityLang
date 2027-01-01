// Where the sound goes and where it comes from: the two selectors under Audio in Settings.
//
// FruityLang makes sound in two places. The engine plays the song (WASAPI, chosen by its Windows
// id), and this page plays takes, clicks, previews and the decks. One choice moves both: the page
// finds the same speakers by their name. The input is the microphone everything here listens to:
// takes, humming, Create and the kalimba. Devices that come or go show up while Settings is open.
"use strict";

const IO = { made: new Set() };
const ioTidy = (label) => String(label || "").replace(/\s*\([0-9a-f]{4}:[0-9a-f]{4}\)$/i, "").trim();
const ioDevices = async (kind) => { try { return (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === kind && !["default", "communications"].includes(d.deviceId)); } catch { return []; } };
/** The speakers of that name among the page's own, "" when there are none. */
const ioMatch = (name, list) => (name && (list.find(d => ioTidy(d.label) === ioTidy(name)) || {}).deviceId) || "";

/** An audio context whose sound follows the chosen output. */
function ioContext(how) { const c = new AudioContext(how); IO.made.add(c); ioFollow().catch(quietly); return c; }
async function ioFollow() {
  const name = localStorage.outName || "", all = [...IO.made].filter(c => c.state !== "closed" && c.setSinkId); if (!all.length || (!name && all.every(c => !c.sinkId))) return;
  const id = ioMatch(name, name ? await ioDevices("audiooutput") : []);
  await Promise.all(all.map(c => (c.sinkId !== id && !(c.sinkId && c.sinkId.type) ? c.setSinkId(id).catch(quietly) : null)));
}

async function ioOut(s, id) {
  const was = localStorage.outName || "", to = s.speakers.find(x => x.id === id); if (to) localStorage.outName = to.name; else delete localStorage.outName;
  try { await setSet({ speaker: id }); } catch (e) { if (was) localStorage.outName = was; else delete localStorage.outName; throw e; }
  await ioFollow(); if ($("#io")) ioNote($("#io"), SETS).catch(quietly); toast(to ? `The sound comes from ${to.name}` : "The sound follows Windows' choice");
}
/** Another microphone, for whatever is listening now as well. */
async function ioIn(id, name) {
  if (id) localStorage.mic = id; else delete localStorage.mic; hmFollow(name);
  if (RC.phase !== "idle" || HUM.on) return toast("The next recording uses it");
  if (RC.stream) { closeMic(); await openMic(); if (view === "record") renderRecord(); } if (VO.stream) { voiceOff(); await voiceOn(); }
  toast(name ? `Recording and humming use ${name}` : "Recording and humming follow Windows' choice");
}

function ioRow(label, pick, title) { const r = el("label", "io-row"); r.title = title; r.append(el("span", "", label), pick); pick.setAttribute("aria-label", `Audio ${label.toLowerCase()}`); pick.onkeydown = (e) => e.stopPropagation(); return r; }
/** The Audio part of Settings. */
function audioPick(s) {
  const card = el("section", "upd io"), out = el("select", "rename"), into = el("select", "rename"), more = el("small"); card.id = "io"; card.append(el("b", "", "Audio"));
  out.append(new Option("Windows' own choice", ""), ...s.speakers.map(x => new Option(x.name, x.id)));
  if (s.speaker && !s.speakers.some(x => x.id === s.speaker)) out.append(new Option(`${localStorage.outName || "The one you chose"} (not connected)`, s.speaker));
  out.value = s.speaker || ""; out.disabled = !s.speakers.length; const at = s.speakers.find(x => x.id === s.speaker); if (at) localStorage.outName = at.name; else if (!s.speaker) delete localStorage.outName;
  out.onchange = () => ioOut(s, out.value).catch(() => (out.value = s.speaker || ""));
  into.onchange = () => (into.value === "?" ? ioAllow(into) : ioIn(into.value, into.value ? into.selectedOptions[0].text : "")).catch(quietly);
  const e = s.engine || {}, keys = (e.keyboards || []).length ? `Keyboards: ${e.keyboards.join(", ")}` : "Plug in a MIDI keyboard or controller and it works";
  more.textContent = `${e.ms ? `${Math.round(e.ms)} ms to the output. ` : ""}${keys}`;
  card.append(ioRow("Output", out, "Where all sound of FruityLang goes. Videos on a song's page keep to Windows' own choice"), ioRow("Input", into, "The microphone or line that recordings, humming and Create listen to"), more, btn("Controllers and links", "btn", () => mlOpen($("#settings-btn"))));
  ioInputs(into).catch(quietly); ioNote(card, s).catch(quietly); return card;
}
/** Windows gives the page the names of speakers only once the microphone may be used: until then it can't find the chosen ones. */
async function ioNote(card, s) {
  $(".io-note", card)?.remove(); if (!s.speaker) return; const all = await ioDevices("audiooutput"), name = localStorage.outName || ""; if (!all.length || ioMatch(name, all)) return;
  const note = el("small", "io-note", all.some(d => d.label) ? "The song plays there. Previews and the decks can't find it, so they keep to Windows' choice" : "The song plays there. For previews and the decks too, choose Show my microphones once: Windows keeps the names back until then"); card.lastChild.before(note);
}
async function ioInputs(pick) {
  const all = await ioDevices("audioinput"), named = all.filter(d => d.label), now = localStorage.mic || "";
  pick.replaceChildren(new Option(all.length ? "Windows' own choice" : "No microphone found", ""), ...named.map(d => new Option(ioTidy(d.label), d.deviceId)));
  if (all.length && !named.length) pick.append(new Option("Show my microphones", "?"));  // Windows names them once the microphone may be used
  else if (now && !named.some(d => d.deviceId === now)) pick.append(new Option("The one you chose (not connected)", now));
  pick.value = [...pick.options].some(o => o.value === now) ? now : ""; pick.disabled = !all.length;
}
async function ioAllow(pick) {
  pick.value = ""; try { (await navigator.mediaDevices.getUserMedia({ audio: true })).getTracks().forEach(t => t.stop()); localStorage.micOk = "1"; } catch { return toast("Windows doesn't let FruityLang use the microphone. Look under Privacy, Microphone in Windows' settings", true); }
  await ioInputs(pick); await ioFollow(); if (SETS) ioNote($("#io"), SETS).catch(quietly); pick.focus(); toast("Choose one from the list");
}
if (navigator.mediaDevices) navigator.mediaDevices.addEventListener("devicechange", () => { clearTimeout(IO.t); IO.t = setTimeout(() => { ioFollow().catch(quietly); if ($("#io") && !$("#pop").hidden) freshSettings(); else SETS = null; }, 400); });
