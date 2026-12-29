/* Create, understanding you: what your words were taken as, what it learns from that, and new sounds
   made from words. The thinking is in studio/meaning.py, habits.py, crafting.py and mysounds.py. */
"use strict";
const YO = { open: null, ask: null, teach: "", t: 0, mine: [] };
const YO_AS = { sub: "deep", echo: "echoing", crush: "crushed", growl: "growling", wobble: "wobbling", tremble: "trembling", drift: "drifting", metal: "metallic", glass: "glassy", vocal: "singing", buzz: "buzzing", glide: "sliding", drop: "falling", space: "spacious" };
const yoTell = (body) => api("POST", "/create/habits", body, { quiet: true }).catch(() => ({}));
const yoBig = (s) => s[0].toUpperCase() + s.slice(1);

/** What was said, with what it was taken as when those aren't the same words. */
const yoHeard = (cmd, heard) => (cmd.took && heard && !heard.includes("→") ? `${heard}” → “${cmd.took}` : heard);
/** What it was taken as is learned when you go on, and unlearned when you take it back. */
function yoSettle(good) {
  const o = YO.open; YO.open = null; clearTimeout(YO.t); if (!o) return; yoTell(good ? { meant: o.took, said: o.said } : { wrong: o.took, said: o.said });
}
function yoBefore(cmd) { if (YO.open) yoSettle(cmd.do !== "undo"); return undo.length; }
/** After something was done: "Not that" when the words were read freely, and what you usually do next. */
async function yoAfter(cmd, len) {
  const s = $("#cr-say .cr-acts"); if (!s || !CR.on) return;
  if (cmd.took && cmd.said) {
    const o = YO.open = { said: cmd.said, took: cmd.took, len }; YO.t = setTimeout(() => YO.open === o && yoSettle(true), 25000);
    s.append(btn("Not that", "text", () => yoWrong(o), "Take it back, and say what you meant"));
  }
  if (["maybe", "none", "undo", "redo"].includes(cmd.do)) { if (cmd.do === "undo") yoTell({ did: { do: "undo" } }); return; }
  const big = $("#cr-say b").textContent, { text, plan, took, ...did } = cmd, r = await yoTell({ did: { ...did, ...(cmd.do === "craft" ? { do: "none" } : {}) } });
  if (!CR.on || big !== $("#cr-say b")?.textContent || !s.isConnected) return; // something else is on the screen by now
  for (const o of (r.next || []).slice(0, 1)) { const b = btn(yoBig(o), "text yo-next", () => crTyped(o, true), "What you usually do next"); s.append(b); spring(b, [{ opacity: 0, translate: "10px 0" }, { opacity: 1, translate: "0 0" }], { ms: 420 }); }
  if (r.row) s.append(btn("One word for these", "text yo-next", () => yoRow(r.row), `You often do: ${r.row.join(", ")}`));
}
/** Steps that always come together: a word for all of them. */
function yoRow(row) {
  const i = $("#cr-text"), from = "when I say ".length, word = "my start"; i.value = `when I say ${word}, ${row.join(" then ")}`; i.focus(); i.setSelectionRange(from, from + word.length);
  crSay("Write the words you want for it", row.join(", then "));
}
async function yoWrong(o) {
  YO.open = null; clearTimeout(YO.t); await yoTell({ wrong: o.took, said: o.said }); if (undo.length > o.len) await crDo({ do: "undo" });
  let r = {}; try { r = await api("POST", "/create/say", { text: o.said, screen: PM.on ? "main" : "loop", about: crAbout() }, { quiet: true }); } catch { /* then it is only asked */ }
  const could = r.do === "maybe" ? r.plan.could : r.took ? [r.took] : []; yoAsk(o.said, could.filter(c => c !== o.took), "What did you mean?");
}
/** "Did you mean...?" What you press, or say instead, is remembered for those words. */
function yoAsk(said, could, big = "Did you mean this?") {
  YO.ask = could[0] || null; YO.teach = said; crSay(could.length ? big : "What did you mean?", `“${said}”  ·  Or say it another way, and I'll remember`, could.map(o => [yoBig(o), () => yoMeant(said, o)])); if (!CR.mic) $("#cr-text")?.focus();
}
async function yoMeant(said, order) { YO.ask = null; YO.teach = ""; await yoTell({ meant: order, said, told: true }); return crTyped(order, true); }
/** Called with every new request: an answer to "what did you mean?" is learned. */
function yoNew(text, cmd) {
  const said = YO.teach; YO.ask = null; if (!said) return; YO.teach = "";
  if (cmd && !["none", "maybe", "undo", "redo", "stop", "play", "help", "app", "ask", "nice"].includes(cmd.do) && text !== said) yoTell({ meant: cmd.took || text, said, told: true });
}

// ── new sounds from words ────────────────────────────────────────────────
const yoWords = (traits) => (traits || []).map(t => YO_AS[t] || t).join(", ");
async function yoCraft(cmd, small) {
  const plan = cmd.plan || {}, m = crModel(), tunes = (m ? m.parts : []).filter(pt => !pt.drum && !pt.voice), last = CR.last && tunes.some(pt => pt.ch === CR.last.ch) ? CR.last.ch : tunes.at(-1)?.ch;
  let part = cmd.part || (last !== undefined ? crKindOf(last) : "lead"), ch = cmd.part ? tunes.filter(pt => crKindOf(pt.ch) === part || (part === "bass" && ["sub", "808"].includes(crKindOf(pt.ch)))).at(-1)?.ch : last;
  if (ch === undefined && plan.more) return crSay("Say what to make first: “a dark bass sound”", small);
  if (ch === undefined) { await crWrite({ part, label: part, hints: [], text: `add ${part}` }, null, small); if (!CR.last || CR.last.part === "drums") return; ch = CR.last.ch; part = CR.last.part; }
  return yoMake({ channel: ch, part, said: cmd.said || cmd.text || "", traits: plan.traits, how: plan.more ? "more" : "new" }, small);
}
async function yoMake(body, small) {
  const name = (P.rack[body.channel] || {}).name || "Sound"; crSay(body.how === "more" ? "Turning it further" : body.how === "again" ? "Making another" : "Making a sound", [small, yoWords(Object.keys(body.traits || {}))].filter(Boolean).join("  ·  ")); $("#cr-say")?.classList.add("yo-busy");
  let r; try { await save(); r = await api("POST", "/create/craft", body, { quiet: true }); } catch (e) { return crFail(e, small); } finally { $("#cr-say")?.classList.remove("yo-busy"); }
  CR.last = { part: body.part, ch: body.channel }; CR.born[body.channel] = performance.now(); await crPulled(); crLoop(true);
  const again = (how, traits) => yoMake({ channel: body.channel, part: body.part, how, ...(traits ? { traits } : {}) }, ""), top = r.traits[0];
  return crSay(`${name}: ${r.name}`, [small, yoWords(r.traits), `the best of ${r.tried} tries`].filter(Boolean).join("  ·  "), crBack(["Keep it", () => yoKeep(body.channel, body.part)], ["Another", () => again("again")], ...(top ? [[`More ${YO_AS[top] || top}`, () => again("more", { [top]: 1 })]] : [])));
}
async function yoKeep(channel, part, name) {
  let r; try { await save(); r = await api("POST", "/create/mine", { keep: channel, part, ...(name ? { name } : {}) }, { quiet: true }); } catch (e) { return crFail(e, ""); }
  yoLoad(); return crSay(`${r.name} is yours`, `Say “use ${r.name.toLowerCase()}” to have it again, in any song`, [["Your sounds", () => yoMine({}, "")], ...crBack()]);
}
async function yoLoad() { try { YO.mine = await api("GET", "/create/mine", undefined, { quiet: true }); } catch { YO.mine = []; } return YO.mine; }
/** One of your sounds on a part, or all of them to choose from. */
async function yoMine(cmd, small) {
  if (cmd.what) {
    const m = crModel(), tunes = (m ? m.parts : []).filter(pt => !pt.drum && !pt.voice), part = cmd.part || (cmd.plan || {}).part || "lead"; let ch = tunes.filter(pt => crKindOf(pt.ch) === part).at(-1)?.ch ?? (cmd.part ? undefined : CR.last && tunes.some(pt => pt.ch === CR.last.ch) ? CR.last.ch : undefined);
    if (ch === undefined) { await crWrite({ part, label: part, hints: [], text: `add ${part}` }, null, small); if (!CR.last) return; ch = CR.last.ch; }
    let r; try { await save(); r = await api("POST", "/create/mine", { id: cmd.what, channel: ch, part }, { quiet: true }); } catch (e) { return crFail(e, small); }
    CR.last = { part, ch }; CR.born[ch] = performance.now(); await crPulled(); crLoop(true); return crSay(`${(P.rack[ch] || {}).name}: ${r.name}`, small || yoWords(r.traits), crBack(["Your sounds", () => yoMine({}, "")]));
  }
  const all = await yoLoad(); if (!all.length) return crSay("Nothing of yours yet", small || "Say “make me a dark bass sound like a chainsaw”, then Keep it");
  const show = (from) => crSay(`Your sounds: ${all.length}`, small || "Press one to put it on its part, or say its name", [...all.slice(from, from + 9).map(s => [s.name, () => yoMine({ what: s.id, plan: { part: s.part } }, "")]), ...(all.length > from + 9 ? [["More", () => show(from + 9)]] : from ? [["From the start", () => show(0)]] : [])]);
  return show(0);
}

/** In a plugin's preset browser: your own sounds of it, and keeping the one you just turned. */
function yoShelf(f, sifts, list, said, fill) {
  const id = f.p.name + ": ", key = (n) => id + f.p.presets[n].name; if (f.p.kind === "effect") return; let on = false;
  const mine = btn("Yours", "yo-yours", async () => { on = !on; mine.classList.toggle("on", on); mine.ariaPressed = on; if (!on) return fill(); await yoLoad(); draw(); }, "The sounds you made and kept"); mine.ariaPressed = false; said.before(mine);
  const draw = () => {
    const some = YO.mine.filter(s => s.base.startsWith(id)); said.textContent = `${some.length}`; list.replaceChildren(...some.map(s => { const b = btn("", "yo-row", () => { const n = f.p.presets.findIndex((_, n) => key(n) === s.base); if (n < 0) return; lyPick(f, n); Object.assign(f.knobs, s.knobs); lyName(f); for (const [k, node] of f.live) node.set(lyNow(f, k)); f.kept({ knob: "" }); if (f.heard) f.heard(); }), x = el("span", "yo-x", "✕"); x.title = "Take it off your shelf"; x.onclick = async (e) => { e.stopPropagation(); try { YO.mine = await api("POST", "/create/mine", { id: s.id, remove: true }, { quiet: true }); toast(`${s.name} is off your shelf`); } catch (er) { toast(er.message); } draw(); }; b.append(el("span", "", s.name), el("small", "", yoWords(s.traits) || s.part), x); return b; }), ...(some.length ? [] : [el("p", "", `None of ${f.p.name} yet. In Create, say “make me a warm pad sound”, then Keep it`)]));
  };
  for (const b of sifts.children) if (b !== mine) b.addEventListener("click", () => { if (on) { on = false; mine.classList.remove("on"); mine.ariaPressed = false; } });
}

// ── in Settings: what it has learned ─────────────────────────────────────
function yoCard() {
  const card = el("section", "upd"), head = el("div", "upd-head"), body = el("div", "yo-learned"); card.id = "upd-learned"; card.append(head, body);
  const draw = (h) => {
    const n = h.phrases.length; head.replaceChildren(el("b", "", "What Create has learned from you"), btn(h.on ? "Stop learning" : "Learn from me", "btn", async () => draw(await yoTell({ on: !h.on }))));
    const what = [n ? `${n} way${n === 1 ? "" : "s"} you say things` : "", h.steps.length ? "what you usually do next" : "", h.sounds.length ? "how you like your sounds" : ""].filter(Boolean);
    body.replaceChildren(el("p", "", what.length ? `${yoBig(what.join(", "))}. It stays on this computer` : h.on ? "Nothing yet. It learns as you use Create, and it stays on this computer" : "It isn't learning"));
    const ul = el("div", "yo-list"); for (const p of h.phrases.slice(0, 60)) { const row = el("div", "yo-said"); row.append(el("span", "", `“${p.say}”`), el("small", "", p.do), btn("✕", "text", async () => draw(await yoTell({ forget: p.key })), "Forget it")); ul.append(row); } if (n) body.append(ul);
    if (what.length) { const acts = el("div", "fx-acts"); acts.append(btn("Forget everything", "btn", async (e) => { const b = e.currentTarget; if (b.dataset.sure) return draw(await yoTell({ forget_all: true })); b.dataset.sure = 1; b.textContent = "Sure? Press again"; })); body.append(acts); }
  };
  api("GET", "/create/habits", undefined, { quiet: true }).then(draw).catch(() => { card.hidden = true; }); return card;
}
