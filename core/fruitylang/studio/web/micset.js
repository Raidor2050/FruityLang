// The microphone's settings: what a take is made of, from the microphone to its track in the mixer.
// Press the microphone's name in Record. A take is always kept as it was recorded too.
"use strict";

const MS_KINDS = {
  Voice: [{ noise: 15, low: 45, bits: 24, up: true }, "For singing and talking at home: the room goes down, quiet takes come up"],
  "Loud room": [{ noise: 24, low: 80, bits: 24, up: true }, "A fan, a street or a computer close by: more of the room goes"],
  Instrument: [{ noise: 8, low: 0, bits: 24, up: true }, "Guitar, keys or percussion: all of the low end, and just a little off the noise"],
  Untouched: [{ noise: 0, low: 0, bits: 32, up: false }, "Exactly what the microphone gives, for a treated room or mixing elsewhere"],
};
const MS_SOUNDS = [["Dry", ""], ["Clean", "Clean Start"], ["Pop", "Studio Pop"], ["Ballad", "Warm Ballad"], ["Rap", "Rap Upfront"], ["Tuned", "Hard Tune"], ["Podcast", "Podcast"]];
const MS = { rate: 0, side: "", gain: 0, sound: "", ...MS_KINDS.Voice[0], ...(() => { try { return JSON.parse(localStorage.micSet || "{}"); } catch { return {}; } })() };
/** The rate the microphone is read at; 0: the one everything else runs at. Humming and Create always use that. */
const micRate = () => (view === "record" ? MS.rate : 0);
const msKhz = (hz) => `${+(hz / 1000).toFixed(1)} kHz`, msKind = () => (Object.entries(MS_KINDS).find(([, [w]]) => Object.keys(w).every(k => MS[k] === w[k])) || [""])[0];

async function msSet(some, b) {
  const again = "rate" in some || "side" in some; Object.assign(MS, some); localStorage.micSet = JSON.stringify(MS); if (again) { closeMic(); await openMic(); renderRecord(); } if (b) micStudio(b, true);
}
/** One line: what it is, and its choices. */
function msRow(name, key, list, b, why) {
  const row = el("div", "ms-row"), seg = el("div", "seg"); for (const [t, v, tip] of list) { const x = btn(t, MS[key] === v ? "on" : "", () => msSet({ [key]: v }, b), tip); x.ariaPressed = MS[key] === v; seg.append(x); }
  row.append(el("span", "", name), seg); if (why) row.title = why; return row;
}
async function micStudio(b, stay) {
  const p = $("#pop"), at = stay && !p.hidden ? p.scrollTop : 0; if (!(await openMic())) return renderRecord(); if (stay && p.hidden) return;
  const all = (await navigator.mediaDevices.enumerateDevices()).filter(d => d.kind === "audioinput" && !["default", "communications"].includes(d.deviceId)), reel = RC.reel, kind = msKind(), out = [];
  const list = el("div", "pick-list"); for (const d of all) list.append(btn(d.label || "Microphone", RC.micName && d.label.startsWith(RC.micName) ? "on" : "", async () => { localStorage.mic = d.deviceId; hmFollow(ioTidy(d.label)); closeMic(); await openMic(); renderRecord(); micStudio(b, true); }));
  const lamp = el("div", "ms-lamp"), bar = el("i"), top = el("u"), said = el("b"), zone = el("s"); lamp.append(zone, bar, top); const level = el("div", "ms-level"); level.append(lamp, said);
  const gain = el("input"), gainSays = el("small", "", msGain()); Object.assign(gain, { type: "range", min: -12, max: 24, step: 1, value: MS.gain, ariaLabel: "Input level", title: "Before anything else. Double-click to put it back. If the microphone has a knob of its own, use that first" }); gain.oninput = () => { MS.gain = +gain.value; gain.style.setProperty("--p", (MS.gain + 12) / 36); gainSays.textContent = msGain(); }; gain.onchange = () => msSet({ gain: +gain.value }); gain.ondblclick = () => { gain.value = 0; gain.oninput(); gain.onchange(); };
  gain.style.setProperty("--p", (MS.gain + 12) / 36); const boost = el("div", "ms-row"); boost.append(el("span", "", "Input level"), gain, gainSays);
  const kinds = el("div", "ms-kinds"); for (const [name, [w, why]] of Object.entries(MS_KINDS)) { const x = btn(name, name === kind ? "on" : "", () => msSet({ ...w }, b), why); x.ariaPressed = name === kind; kinds.append(x); }
  out.push(el("h3", "", "Microphone"), all.length ? list : el("p", "", "No microphone found."), level, boost, kinds, el("p", "ms-why", kind ? MS_KINDS[kind][1] : "Your own mix of settings"));
  out.push(msRow("Noise", "noise", [["Off", 0, "Leaves the room in"], ["Light", 8, "8 dB quieter between the words"], ["Normal", 15, "15 dB quieter"], ["Strong", 24, "24 dB quieter. Very soft endings may lose a little air"]], b, "Hiss, fans and hum, learned from the quiet moments of each take"));
  out.push(msRow("Low cut", "low", [["Off", 0], ["45", 45, "Takes out rumble nobody hears"], ["80", 80, "Desk knocks, traffic and handling noise"], ["120 Hz", 120, "For thin, clear voices over a full beat"]], b, "Everything below this goes"));
  out.push(msRow("Quiet takes", "up", [["Bring up", true, "Up to four times louder, never into the red"], ["Leave", false, "At the level they were recorded"]], b));
  out.push(msRow("File", "bits", [["16 bit", 16, "Small files"], ["24 bit", 24, "What studios record with"], ["32 float", 32, "Even too loud a take can be turned down again, unless the microphone itself was too loud"]], b, "How finely each sample is kept"));
  out.push(msRow("Rate", "rate", [["Auto", 0, `The one the song plays at: ${msKhz(ctx().sampleRate)}`], ["44.1", 44100, "Like a CD"], ["48", 48000, "Like films and videos"], ["96 kHz", 96000, "For microphones and sound cards that give it"]], b));
  if (reel && reel.sides > 1) out.push(msRow("Input", "side", [["Both", "", "Both sides together, or the one that has sound"], ["1 / Left", "left"], ["2 / Right", "right"]], b, "For a sound card with a microphone in one of its inputs"));
  if (reel) out.push(el("p", "ms-why", `This microphone gives ${msKhz(reel.own)}, ${reel.sides > 1 ? "two sides" : "one side"}.${reel.own && reel.rate > reel.own * 1.05 ? ` Recording at ${msKhz(reel.rate)} makes the files bigger, not better.` : ""}`));
  const sound = el("div", "ms-sound"); sound.append(el("span", "", "Studio sound")); const seg = el("div", "seg"); for (const [t, v] of MS_SOUNDS) { const x = btn(t, MS.sound === v ? "on" : "", () => msSet({ sound: v }, b), v ? `VoiceNox, "${v}", on each new take's mixer track. Change or remove it there at any time` : "Nothing on the take's mixer track"); x.ariaPressed = MS.sound === v; seg.append(x); } sound.append(seg); out.push(sound);
  const lag = localStorage["micWait:" + (RC.mic || "")], match = btn(lag ? `Matched: ${Math.round(lag)} ms` : "Match timing", "btn" + (lag ? " done" : ""), () => matchTiming(match), "Do takes land late or early? Put the microphone by your speakers: eight clicks are played and timed");
  const ear = btn(RC.monitor ? "Hear yourself: on" : "Hear yourself", "btn" + (RC.monitor ? " done" : ""), async () => { if (!RC.monitor && hmLive()) await hmStop(true); RC.monitor = !RC.monitor; hearMe(); if (RC.monitor) toast("Use headphones, or it will howl"); micStudio(b, true); }); ear.ariaPressed = !!RC.monitor;
  const acts = el("div", "ms-acts"); acts.append(btn("Check it", "btn hot", checkMic, "Six seconds: a pause, then a few words. It says what could be better"), ear, match); out.push(acts);
  if (stay) { p.replaceChildren(...out); p.scrollTop = at; } else openPop(b, out, "picker rec-pop mic-pop"); msMeter({ bar, top, said, lamp });
}
const msGain = () => `${MS.gain > 0 ? "+" : ""}${MS.gain} dB`;
/** The level, live: it should reach the marked part when it is loudest. */
function msMeter({ bar, top, said, lamp }) {
  let most = 0, since = performance.now(); const x = (v) => Math.max(0, Math.min(1, 1 + 20 * Math.log10(Math.max(v, 1e-5)) / 60));
  const step = (t) => {
    if (!lamp.isConnected || $("#pop").hidden) return; const v = RC.level; if (v >= most) { most = v; since = t; } else if (t - since > 2500) most = Math.max(v, most * .97);
    bar.style.transform = `scaleX(${x(v).toFixed(4)})`; top.style.left = `${(x(most) * 100).toFixed(2)}%`; const db = 20 * Math.log10(Math.max(most, 1e-5)), hot = db > -1; lamp.classList.toggle("hot", hot);
    said.textContent = db < -70 ? "Silent" : `${Math.round(db)} dB`; said.title = hot ? "Too loud: turn the microphone or the input level down" : db < -30 ? "Quiet: come closer or turn it up" : "A good level"; requestAnimationFrame(step);
  }; requestAnimationFrame(step);
}
