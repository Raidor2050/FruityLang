// Turns the source projects' own data into tiny files for the site. Usage:
//   node tools/build-data.mjs <folder holding clones of TheIndieRoom and EchoRepos>
import { writeFileSync, readFileSync, readdirSync } from 'node:fs';
import { NodeIO } from '@gltf-transform/core';
import { ALL_EXTENSIONS } from '@gltf-transform/extensions';
import { MeshoptDecoder } from 'meshoptimizer';
import subsetFont from 'subset-font';
import opentype from 'opentype.js';
const src = process.argv[2];

// The letters of raidor.dev, as outlines to extrude.
const dela = readFileSync('node_modules/@fontsource/dela-gothic-one/files/dela-gothic-one-latin-400-normal.woff2');
const ascii = Array.from({ length: 95 }, (_, i) => String.fromCharCode(32 + i)).join('') + '’';
writeFileSync('src/fonts/dela.woff2', await subsetFont(dela, ascii, { targetFormat: 'woff2' }));
const sfnt = await subsetFont(dela, 'RAIDOEV.', { targetFormat: 'sfnt' });
const font = opentype.parse(sfnt.buffer.slice(sfnt.byteOffset, sfnt.byteOffset + sfnt.length));
const r = v => Math.round(v / font.unitsPerEm * 1000) / 1000, glyphs = {};
for (const c of 'RAIDOEV.') {
  const g = font.charToGlyph(c);
  glyphs[c] = { w: r(g.advanceWidth), d: g.path.commands.map(k => [k.type, ...['x1', 'y1', 'x2', 'y2', 'x', 'y'].filter(a => a in k).map(a => r(k[a]))]) };
}
writeFileSync('src/data/glyphs.json', JSON.stringify(glyphs));

// The Indie Room: every mesh in the venue is a box, so it becomes one list of boxes.
const io = new NodeIO().registerExtensions(ALL_EXTENSIONS).registerDependencies({ 'meshopt.decoder': MeshoptDecoder });
const doc = await io.read(`${src}/TheIndieRoom/public/tour/venue.glb`);
const skip = /^(CEILING|CITY|SKY|LIGHT|WINDOW_GLASS|WALL_S|EXIT|CR_GLASS_F_HDR|CB_WALL_F_HDR|WALL_N_HEAD|EVT_BANNER)/;
const mats = [], boxes = [];
for (const n of doc.getRoot().listNodes()) {
  if (!n.getMesh() || skip.test(n.getName())) continue;
  const m = n.getMesh().listPrimitives()[0].getMaterial().getName().slice(4), t = n.getTranslation(), s = n.getScale();
  if (!mats.includes(m)) mats.push(m);
  let lo = -t[2] - s[2], hi = -t[2] + s[2];
  if (/Wall|GlassTint|Glass$/.test(m) || /MULL|DOOR/.test(n.getName())) { if (lo > 1.3) continue; hi = Math.min(hi, 1.3); }
  boxes.push([mats.indexOf(m), t[0], (lo + hi) / 2, t[1], s[0], (hi - lo) / 2, s[1]].map(v => Math.round(v * 100) / 100));
}
writeFileSync('src/data/room.json', JSON.stringify({ mats, boxes }));

// EchoRepos: name, ecosystem and stars of every repository in it.
const tax = readFileSync(`${src}/EchoRepos/src/data/taxonomy.ts`, 'utf8');
const cats = [...tax.matchAll(/\{ id: '(\w+)',\s+label: '([^']+)',.*?hue: '(#\w+)'/g)].map(m => ({ id: m[1], label: m[2], hue: m[3] }));
const repos = new Map();
for (const f of readdirSync(`${src}/EchoRepos/src/data/repos`)) {
  const t = readFileSync(`${src}/EchoRepos/src/data/repos/${f}`, 'utf8');
  for (const m of t.matchAll(/seed\('([^']+\/[^']+)',\s*'(\w+)'([\s\S]*?)\n\s*\}\)/g)) {
    const s = /\bs: (\d+)/.exec(m[3]), c = cats.findIndex(k => k.id === m[2]);
    if (!repos.has(m[1].toLowerCase())) repos.set(m[1].toLowerCase(), [m[1], c, Math.round((s ? +s[1] : 1000) / 1000)]);
  }
}
writeFileSync('src/data/repos.json', JSON.stringify({ cats: cats.map(c => [c.label, c.hue]), repos: [...repos.values()] }));
console.log('boxes', boxes.length, 'cats', cats.length, 'repos', repos.size, 'uncategorised', [...repos.values()].filter(r => r[1] < 0).length);
