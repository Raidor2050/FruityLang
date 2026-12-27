// After a hum: a bar that stays. Hear the tune again, by itself or with the song, and try other
// sounds on it while it plays: a kind (Keys, Strings, Lead), the arrows for the next one of that
// kind, or any instrument or VST from the picker. It is the bar a played take gets (keyrec.js), with
// its own rows. A clip that was hummed earlier brings it back from its right-click menu.
"use strict";

const HT_KINDS = [["Keys", "keys"], ["Strings", "strings"], ["Lead", "lead"], ["Pluck", "pluck"], ["Bells", "bell"], ["Guitar", "guitar"], ["Winds", "winds"], ["Brass", "brass"], ["Voices", "vocal"], ["Pad", "pad"], ["Bass", "bass"]];
const HT = { lists: new Map(), want: null, busy: false, alone: true };
const htClip = (t) => P.clips.find(c => c.id === t.made.clip);
/** The pattern with the notes, also while the clip plays the recording. */
const htNotes = (t) => { const c = htClip(t), p = c && pat(c.pattern); return p && p.hum && p.hum.voice ? pat(p.hum.twin) || p : p; };
const htChannel = (t) => { const p = htNotes(t), k = p && Object.keys(p.roll || {})[0]; return k === undefined ? t.made.channel : +k; };
const htName = (t) => { const k = htChannel(t), r = P.rack[k]; return r ? crSoundName(r.sound) || r.name : (CH.find(c => c.index === k) || {}).name || t.made.sound || "Its sound"; };

function htRows(t, act) {
  const c = htClip(t), p = htNotes(t), voice = !!(c && pat(c.pattern)?.hum?.voice), rows = [], top = el("div", "kr-row"), about = el("span"), n = p ? notesOf(p, String(htChannel(t))).length : t.n, lane = P.lanes[c ? c.lane : t.made.lane]?.name || `Track ${t.made.lane + 1}`;
  about.append(el("b", "", `${n} ${n === 1 ? "note" : "notes"}${t.made.key ? ` in ${t.made.key}` : ""}`), el("small", "", `Hummed onto ${lane}${t.made.lane !== t.wanted ? `. Track ${t.wanted + 1} was full there` : ""}`));
  const seg = (items) => { const s = el("div", "seg"); for (const [text, on, fn, why] of items) { const b = act(text, on ? "on" : "", fn, why); b.ariaPressed = on; s.append(b); } return s; };
  const x = act("", "kr-x", krBarOff, "Close. The tune stays"); x.innerHTML = '<svg viewBox="0 0 20 20"><path d="m6 6 8 8M14 6l-8 8"/></svg>'; x.ariaLabel = "Close";
  top.append(about, act(KT.hearing ? "Stop" : "Hear it", "btn hot", () => htHear(), HT.alone ? "Your tune, over and over" : "Your tune with the song"), seg([["Alone", HT.alone, () => htWith(true), "Only your tune, over and over"], ["With the song", !HT.alone, () => htWith(false), "From the bar it starts on"]]));
  if (t.before) top.append(act("Hum again", "btn", krAgain, "Remove this one and hum it again"), act("Undo", "btn", krUndo, "Remove this one")); top.append(x); rows.push(top);
  const row = el("div", "kr-row kr-to ht-sound"), arrow = (by, d, why) => { const b = act("", "ht-go", () => htStep(by), why); b.innerHTML = `<svg viewBox="0 0 20 20"><path d="${d}"/></svg>`; b.ariaLabel = why; return b; }, name = act(htName(t), "btn ht-name", (b) => htPick(b), "Every instrument, preset and VST"); name.id = "ht-name";
  row.append(el("span", "", "Sound")); if (P.rack.length) row.append(arrow(-1, "m12 5-5 5 5 5", "The sound before"), name, arrow(1, "m8 5 5 5-5 5", "The next sound")); else row.append(name);
  row.append(act("All sounds", "btn", (b) => htPick(b), "Every instrument, preset and VST")); if (humOf(c)) row.append(seg([["Notes", !voice, () => voice && htVoice(), "The notes, on the sound beside"], ["My voice", voice, () => !voice && htVoice(), "The recording of your hum"]])); row.append(earPill()); rows.push(row);
  if (P.rack.length) { const kinds = el("div", "ht-kinds"); for (const [text, part] of HT_KINDS) { const b = act(text, t.kind === part ? "on" : "", () => htKind(part), t.kind === part ? "Again: the next one" : `Play it on ${text.toLowerCase()}`); b.ariaPressed = t.kind === part; kinds.append(b); } rows.push(kinds); }
  return rows;
}
/** Only the words that changed: the bar keeps still while sounds go by. */
function htShow() { if (KT.take?.hum) krBar(); }

async function htHear(again) {
  const t = KT.take; if (!t) return; if (!again && (KT.hearing || playing)) { KT.hearing = false; stop(); return krBar(); }
  const c = htClip(t); if (!c) return krBarOff(); if (playing) stop(); if (!HT.alone) return krHear();
  sel = c.pattern; KT.hearing = true; krBar(); paused = null; mode = "pattern"; lent = false; modeAt = performance.now(); await play(); lent = mode === "pattern"; const t0 = performance.now(); let on = false;
  const watch = () => { if (KT.take !== t || !KT.hearing) return; if (playing) on = true; if (on ? !playing : performance.now() - t0 > 5000) { KT.hearing = false; return krBar(); } requestAnimationFrame(watch); }; requestAnimationFrame(watch);
}
async function htWith(alone) { if (HT.alone === alone) return; HT.alone = alone; const was = KT.hearing; if (was) { KT.hearing = false; stop(); } krBar(); if (was) { await nap(60); htHear(true); } }
async function htVoice() { const t = KT.take, was = KT.hearing; if (!t) return; if (was) { KT.hearing = false; stop(); } await htSwap(t); if (KT.take !== t) return; krBar(); htHear(true); }
/** The clip plays the other one of the two, and Undo still takes all of it back. */
async function htSwap(t) { const same = JSON.stringify(P) === t.after; await humSwap(t.made.clip); await save(); if (same) t.after = JSON.stringify(P); }

async function htList(part) { if (!HT.lists.has(part)) HT.lists.set(part, await api("POST", "/create/sounds", { part }, { quiet: true })); return HT.lists.get(part); }
async function htKind(part) {
  const t = KT.take; if (!t) return; if (t.kind === part) return htStep(1); t.kind = part; t.at = 0; htShow(); let list; try { list = await htList(part); } catch (e) { return toast(e.message, true); }
  if (KT.take !== t || t.kind !== part) return; if (!list.length) return toast("Nothing of that kind yet. Try All sounds"); const now = htName(t); if (list[0].name === now && list.length > 1) t.at = 1; htPut(t, list[t.at].sound);
}
async function htStep(by) {
  const t = KT.take; if (!t) return; const kind = t.kind || (role5(t) === "bass" ? "bass" : "keys"); let list; try { list = await htList(kind); } catch (e) { return toast(e.message, true); }
  if (KT.take !== t || !list.length) return; if (!t.kind || t.at === undefined) { t.kind = kind; t.at = list.findIndex(s => s.name === htName(t)); if (t.at < 0 && by < 0) t.at = 0; } t.at = (t.at + by + list.length) % list.length; htPut(t, list[t.at].sound);
}
const role5 = (t) => (/bass|sub|808/i.test(htName(t)) ? "bass" : "");
/** That sound on the tune, heard at once. Quick clicks: only the last one counts. */
async function htPut(t, sound) {
  HT.want = sound; const say = $("#ht-name"); if (say) say.textContent = crSoundName(sound.split(": ").pop()); if (HT.busy) return; HT.busy = true;
  try {
    while (HT.want && KT.take === t) {
      const now = HT.want; HT.want = null; const c = htClip(t); if (!c) return krBarOff(); if (pat(c.pattern)?.hum?.voice) await htSwap(t); await htOwn(t); const same = JSON.stringify(P) === t.after; await save();
      await api("POST", "/studio/edit", { edits: [{ do: "instrument", sound: now, index: htChannel(t) }] }); await pullSong(); if (same) t.after = JSON.stringify(P); t.said = "";
    }
    await loadChannels();
  } catch { /* said already */ } finally { HT.busy = false; }
  if (KT.take !== t) return; htShow(); if (!KT.hearing && !playing) htHear(true);
}
/** A sound that other patterns play too stays as it is there: the tune gets a channel of its own. */
async function htOwn(t) {
  const k = String(htChannel(t)), own = htNotes(t); if (!P.rack.length || !P.patterns.some(p => p !== own && ((p.roll || {})[k] || (p.rows || {})[k]))) return;
  const same = JSON.stringify(P) === t.after; await save(); const r = await api("POST", "/record/mixer", { clip: t.made.clip, insert: 0 }, { quiet: true }); await pullSong(); t.made.insert = r.insert; if (same) t.after = JSON.stringify(P); if (r.copied) toast(`${r.copied} plays elsewhere too, so your hum got a sound of its own`);
}
async function htPick(from) {
  const t = KT.take; if (!t) return; await htOwn(t).catch(quietly); const k = htChannel(t); openPicker(from.isConnected ? from : KT.el, CH.find(c => c.index === k) || { index: k, name: htName(t) });
}
/** The bar notices a sound that was chosen in the picker. */
function htTick(t) { const n = htName(t); if (HT.busy || t.said === n) return; const first = !t.said; t.said = n; if (first) return; t.kind = ""; t.at = undefined; htShow(); if (!KT.hearing && !playing) htHear(true); }
/** A hummed clip from its menu: the bar again, without Hum again and Undo. */
function htOpen(c) { const p = pat(c.pattern), notes = p.hum.voice ? pat(p.hum.twin) || p : p, k = +(Object.keys(notes.roll || {})[0] ?? 0); krTook({ hum: true, made: { clip: c.id, pattern: notes.id, channel: k, lane: c.lane, start: c.start, sound: "", insert: (P.rack[k] || {}).insert }, n: 0, wanted: c.lane, before: "" }); htHear(true); }
