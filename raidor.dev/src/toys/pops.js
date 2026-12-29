// The fidget app's pop board. Domes turn inside out through real holes in the board.
import { Group, Mesh, Shape, Path, ExtrudeGeometry, SphereGeometry, Object3D } from 'three';
import { plastic, instanced, shadow, Spring } from '../toy.js';
import { pop } from '../sound.js';
const ROWS = ['#f04a2a', '#ff9b21', '#ffd93b', '#35c26b', '#2a86ff', '#7a3ff2'], n = 6, N = n * n, R = .4;
export const pops = ({ bg, small }) => {
  const group = new Group(), s = new Shape(), h = 3.28, r = .9;
  s.moveTo(-h + r, -h); s.lineTo(h - r, -h); s.absarc(h - r, -h + r, r, -Math.PI / 2, 0); s.lineTo(h, h - r); s.absarc(h - r, h - r, r, 0, Math.PI / 2); s.lineTo(-h + r, h); s.absarc(-h + r, h - r, r, Math.PI / 2, Math.PI); s.lineTo(-h, -h + r); s.absarc(-h + r, -h + r, r, Math.PI, Math.PI * 1.5);
  const X = (i) => (i % n) - 2.5, Y = (i) => 2.5 - Math.floor(i / n);
  for (let i = 0; i < N; i++) { const p = new Path(); p.absarc(X(i), Y(i), R, 0, Math.PI * 2, true); s.holes.push(p); }
  const board = new Mesh(new ExtrudeGeometry(s, { depth: .12, bevelThickness: .09, bevelSize: .06, bevelSegments: 3, curveSegments: small ? 9 : 13 }), plastic(bg, { color: '#fff3dc' })); board.position.z = -.12;
  const dome = new SphereGeometry(R * 1.12, small ? 20 : 28, small ? 7 : 10, 0, Math.PI * 2, 0, Math.PI / 2); dome.rotateX(Math.PI / 2);
  const caps = instanced(dome, plastic(bg, { both: true }), N, i => ROWS[Math.floor(i / n)]), o = new Object3D(), tilt = new Group(), sh = shadow(6.4, 6.4, .9, 1, .32); sh.position.set(.3, -.5, -1.2);
  tilt.add(sh, board, caps); group.add(tilt);
  const z = Array.from({ length: N }, () => new Spring(1, 520, 16)), wob = [new Spring(-.18, 90, 8), new Spring(.22, 90, 8), new Spring(0, 90, 8)]; let seen = -1, queue = [], clock = 0, paint = 1;
  const flip = (i) => { z[i].t = -z[i].t; pop(4 + n - 1 - Math.floor(i / n) + i % n, z[i].t > 0); wob[0].d += Y(i) * -.35; wob[1].d += X(i) * .35; if (z.every(s => s.t < 0)) all(); };
  const all = () => { const to = z.some(s => s.t > 0) && !z.every(s => s.t < 0) ? -1 : 1; queue = z.map((s, i) => [clock + .25 + (i % n + Math.floor(i / n)) * .055, i, to]); };
  const cell = (p) => { const c = Math.floor(p.x + 3), q = Math.floor(3 - p.y); return c >= 0 && c < n && q >= 0 && q < n ? q * n + c : -1; };
  return {
    group, plane: tilt, fit: () => [7.4, 7.4],
    step({ dt, time }, first) {
      let busy = queue.length > 0; clock += dt; if (first) queue = queue.filter(([t, i, to]) => { if (clock < t) return true; if (z[i].t !== to) { z[i].t = to; if (i % 2 === 0) pop(4 + 5 - Math.floor(i / n) + i % n, to > 0); } });
      for (let i = 0; i < N; i++) { z[i].step(dt); if (!z[i].still) busy = true; if (first) { const v = z[i].v; o.position.set(X(i), Y(i), v < 0 ? -.02 : .02); o.scale.set(1, 1, Math.sign(v || 1) * Math.max(.04, Math.abs(v)) * (v < 0 ? .72 : 1)); o.updateMatrix(); caps.setMatrixAt(i, o.matrix); } }
      wob.forEach(s => { s.step(dt); if (!s.still) busy = true; }); if (first) { caps.instanceMatrix.needsUpdate = true; tilt.rotation.set(wob[0].v, wob[1].v + Math.sin(time * .7) * .05, wob[2].v - .06); }
      return busy;
    },
    down(p) { seen = cell(p); if (seen >= 0) { flip(seen); paint = z[seen].t; } },
    move(p, { held }) { if (!held) return; const i = cell(p); if (i >= 0 && i !== seen) { seen = i; if (z[i].t !== paint) flip(i); } },
    up() { seen = -1; }, act() { all(); },
  };
};
