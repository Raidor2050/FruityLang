// The name as six squeaky blocks on springs. Pull one, press one, or type it.
import { Group, Mesh, ShapePath, ExtrudeGeometry, Color } from 'three';
import glyphs from '../data/glyphs.json';
import { plastic, shadow, Spring, reduced } from '../toy.js';
import { mallet, note } from '../sound.js';
const PAINT = ['#f04a2a', '#3d1fa8', '#ff5fa2', '#0f9d8a', '#fff3dc', '#2563eb'], DEPTH = .3, geos = {};

function geometry(ch) {
  if (geos[ch]) return geos[ch]; const s = new ShapePath(), { d, w } = glyphs[ch];
  for (const [t, ...a] of d) t === 'M' ? s.moveTo(...a) : t === 'L' ? s.lineTo(...a) : t === 'Q' ? s.quadraticCurveTo(...a) : t === 'C' ? s.bezierCurveTo(...a) : 0;
  const g = new ExtrudeGeometry(s.toShapes(), { depth: DEPTH, bevelThickness: .055, bevelSize: .028, bevelSegments: 4, curveSegments: 7 });
  g.translate(-w / 2, -.38, -DEPTH / 2); g.computeBoundingBox(); return geos[ch] = g;
}
export const letters = (word) => ({ bg }) => {
  const group = new Group(), tones = word.length > 4 ? [0, 2, 4, 5, 7, 9] : [4, 5, 7, 10];
  const all = [...word].map((ch, i) => {
    const g = new Group(), mesh = new Mesh(geometry(ch), plastic(bg, { color: PAINT[(i + (word.length > 4 ? 0 : 2)) % 6] })), w = glyphs[ch].w, sh = shadow(w * .72, .62, .16, .26, .34);
    sh.position.set(.05, -.09, -.42); g.add(sh, mesh); group.add(g);
    return { g, mesh, sh, w, i, x: 0, y: 0, k: 1, base: (i % 2 ? .05 : -.05), px: new Spring(0, 170, 11), py: new Spring(0, 170, 11), pz: new Spring(0, 320, 13), rx: new Spring(0, 130, 9), ry: new Spring(0, 130, 9), rz: new Spring(0, 130, 9), s: new Spring(reduced.v ? 1 : 0, 150, 11), held: false };
  });
  const play = (l, vel = 1) => { l.pz.d -= 9; l.s.d -= 2.6; l.rx.d += 5 * vel; mallet(note(tones[l.i]), .9); };
  const at = (p) => all.find(l => Math.abs(p.x - l.x) < l.w * .52 && Math.abs(p.y - l.y) < .47);
  let last = null, grabbed = null, born = 0, wait = 0;
  return {
    group, plane: group,
    fit(aspect) {
      const rows = aspect > 1.75 || word.length < 5 ? [all] : [all.slice(0, 3), all.slice(3)], width = Math.max(...rows.map(r => r.reduce((s, l) => s + l.w, 0)));
      rows.forEach((row, j) => { let x = -row.reduce((s, l) => s + l.w, 0) / 2; for (const l of row) { l.x = x + l.w * .5; l.y = ((rows.length - 1) / 2 - j) * .98; x += l.w; } });
      return [width * 1.08, word.length < 5 ? 1.7 : rows.length * .98 + .22];
    },
    step({ dt, time, vel }, first) {
      let busy = false; if (!wait) wait = 1; born += dt;
      for (const l of all) {
        if (born > l.i * .07) l.s.t = 1;
        if (first && Math.abs(vel) > 2) { l.py.d += vel * .012 * (1 + l.i % 3 * .4); l.rz.d += vel * .006 * (l.i % 2 ? 1 : -1); }
        for (const s of [l.px, l.py, l.pz, l.rx, l.ry, l.rz, l.s]) { s.step(dt); if (!s.still) busy = true; }
        const f = reduced.v ? 0 : Math.sin(time * 1.1 + l.i * 1.3), sc = Math.max(.001, l.s.v);
        l.g.position.set(l.x + l.px.v, l.y + l.py.v + f * .022, 0); l.mesh.position.z = l.pz.v * .5; l.mesh.rotation.set(l.rx.v * .5 + f * .05, l.ry.v * .5 + f * .07, l.rz.v * .4 + l.base);
        l.mesh.scale.set(sc * (1 - l.pz.v * .16), sc * (1 - l.pz.v * .16), sc); l.sh.material.uniforms.uA.value = .34 * Math.min(1, sc);
      }
      return busy;
    },
    down(p) { const l = at(p); if (!l) return; grabbed = l; play(l); l.ry.d += (p.x - l.x) * 16; l.rx.d -= (p.y - l.y) * 16; },
    move(p, { dx, dy, held }) {
      if (held && grabbed) { grabbed.px.t = Math.max(-.7, Math.min(.7, grabbed.px.t + dx)); grabbed.py.t = Math.max(-.5, Math.min(.5, grabbed.py.t + dy)); grabbed.rz.t = -grabbed.px.t * .8; const o = at(p); if (o && o !== grabbed && o !== last) play(o); last = o; return; }
      for (const l of all) { const x = p.x - l.x, y = p.y - l.y, d = x * x + y * y, k = Math.exp(-d * 3.2); l.ry.t = x * k * 1.5; l.rx.t = -y * k * 1.5; l.pz.t = k * .32; }
    },
    up() { if (grabbed) { grabbed.px.t = grabbed.py.t = grabbed.rz.t = 0; } grabbed = last = null; },
    leave() { this.up(); for (const l of all) l.ry.t = l.rx.t = l.pz.t = 0; },
    key(k) { const c = all.filter(l => word[l.i] === k); if (!c.length) return; const l = c[(this.turn = (this.turn || 0) + 1) % c.length]; play(l, 1.4); },
  };
};
