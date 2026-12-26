/* What a musician would know, so nobody has to: keys, chords, and new ideas that fit the song.
   The rhythms and tunes are FruityLang's own songs (songs.json), laid over the chords you have. */
"use strict";
const NOTES = ["C", "C♯", "D", "E♭", "E", "F", "F♯", "G", "A♭", "A", "B♭", "B"];
const MODES = { minor: [0, 2, 3, 5, 7, 8, 10], major: [0, 2, 4, 5, 7, 9, 11], dorian: [0, 2, 3, 5, 7, 9, 10], phrygian: [0, 1, 3, 5, 7, 8, 10] };
const mod = (a, b) => ((a % b) + b) % b;
const pick = (some) => some[Math.random() * some.length | 0];
const r2 = (v) => Math.round(v * 100) / 100;
const scaleOf = (s) => MODES[s.mode] || MODES.minor;
const inScale = (s, key) => scaleOf(s).includes(mod(key - s.root, 12));
/** The nearest key that belongs to the song. */
const snapKey = (s, key) => { for (const d of [0, 1, -1, 2, -2]) if (inScale(s, key + d)) return key + d; return key; };
/** The n-th note of the song's scale; 0 is its home note around middle C. */
const degree = (s, n) => 60 + mod(s.root + 5, 12) - 5 + scaleOf(s)[mod(n, 7)] + 12 * Math.floor(n / 7);
const degreeOf = (s, key) => { const base = degree(s, 0), d = key - base, i = scaleOf(s).indexOf(mod(d, 12)); return i < 0 ? null : i + 7 * Math.floor(d / 12); };

/** The seven chords that always fit, as {root, tones, name}. */
function chordOf(s, n, seventh = false) {
  const root = degree(s, n), tones = (seventh ? [0, 2, 4, 6] : [0, 2, 4]).map(i => degree(s, n + i) - root);
  return { n, root: mod(root, 12), tones, seventh, name: chordName(mod(root, 12), tones) };
}
function chordName(root, tones) {
  const has = (x) => tones.some(t => mod(t, 12) === x);
  return NOTES[mod(root, 12)] + (has(3) ? (has(6) && !has(7) ? "dim" : "m") : has(4) ? (has(8) && !has(7) ? "+" : "") : has(5) ? "sus" : has(2) ? "sus2" : "") + (has(2) && (has(3) || has(4)) ? (has(11) ? "maj9" : has(10) ? "9" : "add9") : has(11) ? "maj7" : has(10) ? "7" : "");
}
/** What the band is playing on, bar by bar: read from the chords, or from whoever holds a harmony. */
function harmony(s, scene) {
  const part = scene.parts, src = ["chords", "pad", "arp", "lead", "counter", "bass"].map(r => { const t = s.tracks.find(t => t.role === r && part[t.id]?.notes.length); return t && part[t.id]; }).find(Boolean);
  if (!src) { const g = GENRE[s.genre]; return (g?.progression[0] || [0, 5, 3, 4]).map(n => chordOf(s, n, g?.seventh)); }
  const bassT = s.tracks.find(t => t.role === "bass"), bass = bassT && part[bassT.id], out = [];
  for (let b = 0; b < Math.max(src.bars, 1); b++) {
    const now = src.notes.filter(n => n[0] < b * 16 + 8.5 && n[0] + n[1] > b * 16 + .5), pcs = [...new Set(now.map(n => mod(n[2], 12)))];
    if (!pcs.length) { out.push(out.at(-1) || chordOf(s, 0)); continue; }
    let low = null; if (bass?.notes.length) { const bb = b % bass.bars; low = bass.notes.filter(n => n[0] >= bb * 16 && n[0] < bb * 16 + 16).sort((a, c) => a[0] - c[0])[0]; }
    // the root is the one that makes a stack of thirds: the bass note, unless it says otherwise
    const score = (r) => { const t = pcs.map(p => mod(p - r, 12)); return (t.includes(7) ? 3 : 0) + (t.includes(3) || t.includes(4) ? 2.4 : 0) + (t.includes(10) || t.includes(11) ? .6 : 0) + (low && mod(low[2], 12) === r ? 2.5 : 0) + (mod(now[0][2], 12) === r ? .5 : 0); };
    const root = [...new Set([...pcs, ...(low ? [mod(low[2], 12)] : [])])].sort((a, c) => score(c) - score(a))[0];
    const tones = [...new Set(pcs.map(p => mod(p - root, 12)))].sort((a, c) => a - c); if (!tones.includes(0)) tones.unshift(0);
    out.push({ root, tones, name: chordName(root, tones) });
  }
  return out;
}
const nearest = (n, set) => { for (const d of [0, -1, 1, -2, 2, -3, 3, -4, 4, -5, 5, 6]) if (set.has(mod(n + d, 12))) return n + d; return n; };
/** A part laid over other chords: its rhythm and shape stay, its weight lands in the chord. */
function fitted(s, role, part, was, prog) {
  const scale = new Set(scaleOf(s).map(x => mod(x + s.root, 12))), out = [], long = part.bars;
  for (let b = 0; b < Math.max(prog.length, 1); b++) {
    const c = prog[b], old = was[(b % long) % was.length], tonal = new Set(c.tones.map(t => mod(c.root + t, 12))), from = (b % long) * 16, some = part.notes.filter(n => n[0] >= from && n[0] < from + 16);
    if (role === "chords" || role === "pad") {
      const voiced = [...tonal].map(p => mod(p - 55, 12) + 55).sort((a, d) => a - d), hits = new Map();
      for (const n of some) { const at = Math.round(n[0]); if (!hits.has(at)) hits.set(at, n); }
      if (!hits.size && role === "pad") hits.set(from, [from, 15.8, 60, 78]);
      for (const [at, n] of hits) voiced.forEach((k, i) => out.push([r2(b * 16 + at - from + i * .02), r2(Math.min(n[1], 16 - (at - from) - .1)), k, n[3] - (i ? 3 : 0)]));
      continue;
    }
    const by = mod(c.root - old.root + 6, 12) - 6;
    some.forEach((n, i) => { const heavy = n[0] % 4 < .5 || n[1] >= 3, set = role === "bass" && !i ? new Set([c.root]) : heavy ? tonal : new Set([...scale, ...tonal]); out.push([r2(b * 16 + n[0] - from), n[1], nearest(n[2] + by, set), n[3]]); });
  }
  return { bars: Math.max(prog.length, 1), notes: out };
}
/** Everybody follows new chords, in this scene. */
function reharmonise(s, scene, prog) {
  const was = harmony(s, scene);
  for (const t of s.tracks) { const p = scene.parts[t.id]; if (t.role !== "drums" && p?.notes.length) scene.parts[t.id] = fitted(s, t.role, p, was, prog); }
}
/** A new idea for one of them, from a song of the same kind, on the chords that are there. */
function idea(s, scene, track) {
  if (track.role === "drums") return drumIdea(s, scene);
  const near = SONGS.filter(x => x.genre === s.genre), far = SONGS.filter(x => Math.abs(x.tempo - s.tempo) < s.tempo * .16), from = pick(Math.random() < .55 && near.length ? near : far.length ? far : SONGS);
  const role = track.role, scenes = from.scenes.filter(x => x.parts[role]), src = scenes.length ? pick(scenes).parts[role] : null, prog = harmony(s, scene);
  if (role === "pad" || !src?.notes.length) return fitted(s, "pad", { bars: 1, notes: [[0, 15.8, 60, 80]] }, prog, prog);
  const theirs = { ...from, tracks: from.tracks.map(t => ({ ...t, id: t.role })) }, was = harmony(theirs, from.scenes[0]);
  let out = fitted(s, role, src, was, role === "chords" || prog.length >= src.bars ? prog : Array.from({ length: src.bars }, (_, i) => prog[i % prog.length]));
  if (role === "bass") { const mid = avg(out.notes.map(n => n[2])); const by = mid > 48 ? -12 : mid < 30 ? 12 : 0; out.notes.forEach(n => n[2] += by); }
  if (Math.random() < .3 && (role === "lead" || role === "counter") && out.notes.length > 8) out.notes = out.notes.filter((n, i) => n[0] % 4 < .5 || Math.random() < .7);
  return out;
}
const avg = (a) => a.reduce((x, y) => x + y, 0) / (a.length || 1);
function drumIdea(s) {
  const same = SONGS.filter(x => x.genre === s.genre), base = pick(same.length ? same : SONGS), more = pick(SONGS.filter(x => Math.abs(x.tempo - base.tempo) < 14)), out = [];
  const beat = base.scenes[0].parts.drums, spice = more.scenes[0].parts.drums, kinds = new Set([1, 5, 7, 8, 9]);
  for (const n of beat.notes) { const k = n[2] - 36; if (kinds.has(k) && Math.random() < .35) continue; if (k === 0 && n[0] % 4 && Math.random() < .22) continue; out.push([...n]); }
  for (const n of spice.notes) if (kinds.has(n[2] - 36) && Math.random() < .6) out.push([...n]);
  if (Math.random() < .5) for (const at of pick([[7], [15], [23, 31], [13, 29], [30, 31]])) out.push([at, 1, 36 + 6, 70]);
  const seen = new Set(); return { bars: beat.bars, notes: out.filter(n => { const k = n[0] + ":" + n[2]; return !seen.has(k) && seen.add(k); }) };
}
/** Another key: the notes move, the drums don't. A new mode turns each note of the scale into its twin. */
function toKey(s, root, mode) {
  const by = mod(root - s.root + 6, 12) - 6, a = scaleOf(s), b = MODES[mode] || a, old = s.root;
  for (const sc of s.scenes) for (const t of s.tracks) { const p = sc.parts[t.id]; if (!p || t.role === "drums") continue; for (const n of p.notes) { const pc = mod(n[2] - old, 12), i = a.indexOf(pc); n[2] = Math.max(12, Math.min(115, n[2] + by + (i >= 0 ? b[i] - a[i] : 0))); } }
  s.root = root; s.mode = mode;
}
