// Eight smaller projects, each a little object made of a few solids merged into one mesh.
import { Group, Mesh, SphereGeometry, CylinderGeometry, TorusGeometry, Color, Float32BufferAttribute } from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { plastic, shadow, Spring, reduced } from '../toy.js';
import { mallet, note } from '../sound.js';
const box = (w, h, d, r = .08) => new RoundedBoxGeometry(w, h, d, 3, r), ball = (r) => new SphereGeometry(r, 28, 18), rod = (a, b, h) => new CylinderGeometry(a, b, h, 32), coin = (r, h) => rod(r, r, h).rotateX(Math.PI / 2), ring = (r, t, arc = Math.PI * 2) => new TorusGeometry(r, t, 12, 36, arc);
const RED = '#f04a2a', INK = '#2b1d48', CREAM = '#fff3dc', PINK = '#ff7eb0', BLUE = '#2a6cf0', TEAL = '#0f9d8a', SUN = '#ffb02e', VIO = '#6a3bea';
const put = (g, c, x = 0, y = 0, z = 0) => { g.translate(x, y, z); g.deleteAttribute('uv'); const n = g.attributes.position.count, k = new Color(c), a = new Float32Array(n * 3); for (let i = 0; i < n; i++) k.toArray(a, i * 3); g.setAttribute('color', new Float32BufferAttribute(a, 3)); return g.index ? g.toNonIndexed() : g; };
const each = (n, f) => Array.from({ length: n }, (_, i) => f(i)).flat();
const MAKE = [
  () => [put(rod(1, .62, .75), CREAM, 0, -.45), put(rod(.93, .93, .1), '#c4572a', 0, -.1), put(ball(.36), SUN, -.34, .05, .1), put(ball(.3), RED, .35, .02, .3), put(ball(.33), '#3fae4e', .22, .06, -.36), put(rod(.06, .06, 1.7).rotateZ(-.6), BLUE, .75, .55, 0)], // a bowl
  () => [put(coin(.98, .26), SUN), put(ring(.8, .06), '#ffd977', 0, 0, .14), put(box(.16, .95, .16), INK, -.08, 0, .16), put(box(.6, .14, .16), INK, .02, .2, .16), put(ring(.26, .075, Math.PI).rotateZ(Math.PI), INK, .18, -.2, .18)], // a coin
  () => [put(box(1.5, 1.8, .2), CREAM, 0, 0, -.1), ...each(4, i => put(box(i === 3 ? .6 : 1.05, .13, .1, .04), INK, i === 3 ? -.22 : 0, .5 - i * .28, .03)), put(ring(.42, .1), RED, .35, -.3, .36), put(rod(.1, .1, .7).rotateZ(.75), RED, .82, -.78, .36)], // a page and a lens
  () => each(9, i => put(box(.56, .56, .34, .12), [TEAL, CREAM, CREAM, CREAM, SUN, CREAM, CREAM, CREAM, PINK][i], (i % 3 - 1) * .62, (1 - Math.floor(i / 3)) * .62)), // a sheet
  () => [put(box(1.9, 1.05, .5, .24), INK), put(coin(.4, .3), SUN, -.45, 0, .24), put(coin(.4, .3), VIO, .45, 0, .24), put(ball(.15), CREAM, -.45, 0, .42), put(box(.26, .26, .2, .05), CREAM, .45, 0, .4)], // a two-way switch
  () => each(4, i => put(box(1.7 - i * .22, .3, 1.2 - i * .12, .1), [VIO, BLUE, TEAL, PINK][i], 0, -.62 + i * .4)).concat(put(ball(.24), CREAM, 0, .98)), // a stack
  () => [put(box(1.3, 1.9, .42, .14), CREAM), put(box(.98, .8, .1, .05), INK, 0, .4, .2), put(box(.42, .14, .14, .03), INK, -.28, -.42, .22), put(box(.14, .42, .14, .03), INK, -.28, -.42, .22), put(ball(.12), RED, .22, -.5, .24), put(ball(.12), RED, .45, -.34, .24), ...each(3, i => put(box(.14, .14, .08, .02), CREAM, -.2 + i * .2, .4 + (i % 2) * .14, .26))], // a handheld
  () => [put(box(1.1, .22, 1, .1), PINK, 0, -.1), put(box(1.1, 1.1, .2, .1), PINK, 0, .48, -.42), ...each(4, i => put(rod(.06, .045, .7), INK, i % 2 ? .44 : -.44, -.52, i > 1 ? .36 : -.36)), put(box(.5, .42, .18, .09).rotateZ(.3), SUN, 0, .28, -.2)], // a chair
];
export const shelf = ({ bg, el }) => {
  const group = new Group(), mat = plastic(bg, { vertexColors: true }), rows = [...el.querySelectorAll('#shelf li a')], sh = shadow(1.5, .3, .15, .7, .4); sh.position.set(0, -1.45, .4); sh.rotation.x = -1.2; group.add(sh);
  const items = MAKE.map((f, i) => { const m = new Mesh(mergeGeometries(f()), mat); m.frustumCulled = false; group.add(m); return { m, hop: new Spring(0, 160, 9) }; }), at = new Spring(0, 55, 11); let on = 0, drag = 0, twirl = 0;
  const go = (i, quiet) => { const n = ((i % 8) + 8) % 8, d = ((n - at.t) % 8 + 12) % 8 - 4; at.t = Math.round(at.t + d); if (n !== on || quiet) { items[n].hop.d += 5; if (!quiet) mallet(note(3 + n), .6); } on = n; rows.forEach((r, j) => r.classList.toggle('is', j === n)); };
  rows.forEach((r, i) => { r.addEventListener('pointerenter', e => { if (e.pointerType === 'mouse' && i !== on) go(i); }); r.addEventListener('focus', () => { if (i !== on) go(i); }); }); go(0, true);
  return {
    group, plane: group, fit: (a, full) => full ? [3.9, 3.1] : [7.2, 3.4],
    step({ dt, t, time }, first) {
      at.step(dt); let busy = !at.still; twirl += t; items.forEach(({ m, hop }, i) => {
        hop.step(dt); if (!hop.still) busy = true; if (!first) return; let d = i - at.v - drag; d -= Math.round(d / 8) * 8; const a = d * Math.PI / 4, near = Math.max(0, 1 - Math.abs(d));
        m.position.set(Math.sin(a) * 2.7, hop.v * .5 + near * .05 + (reduced.v ? 0 : Math.sin(time * 1.4 + i) * .04), Math.cos(a) * 2.7 - 2.9); m.scale.setScalar((.72 + near * .36) * (1 + hop.d * .012)); m.rotation.set(.22, -.35 + (reduced.v ? 0 : Math.sin(time * .8 + i) * .28) + hop.v * 2, 0);
      }); return busy;
    },
    move(p, { held, dx }) { if (held) drag -= dx * .42; }, up(p, { moved }) { if (moved < 8) { const s = Math.sign(p.x) * (Math.abs(p.x) > .9 ? 1 : 0); s ? go(on + s) : (items[on].hop.d += 6, mallet(note(3 + on), .6)); } else { at.v += drag; const to = Math.round(at.t + drag); drag = 0; go(to); } }, leave() { if (drag) { at.v += drag; go(Math.round(at.t + drag)); drag = 0; } },
  };
};
