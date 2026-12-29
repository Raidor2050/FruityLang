// FruityLang's step sequencer, as something to thump. 32 pads in one draw call.
import { Group, Mesh, Object3D, Color, InstancedBufferAttribute } from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { plastic, instanced, shadow, Spring } from '../toy.js';
import { beat, STEPS, hit, current, playing } from '../sound.js';
const ROW = ['#ff6a2b', '#ffd23f', '#5fe08a', '#ff6fb5'];
export const pads = ({ bg }) => {
  const group = new Group(), tilt = new Group(), N = 32; group.add(tilt);
  const body = new Mesh(new RoundedBoxGeometry(8.7, 4.7, .7, 4, .3), plastic(bg, { color: '#4a3575' })); body.position.z = -.42;
  const lit = new InstancedBufferAttribute(new Float32Array(N), 1), geo = new RoundedBoxGeometry(.88, .88, .5, 3, .17); geo.setAttribute('aLit', lit);
  const mat = plastic(bg, { pre: 'attribute float aLit; varying float vLit;', body: 'c = mix(c * .34 + vec3(.07, .05, .12), c, min(aLit, 1.)) + max(aLit - 1., 0.) * vec3(.45); vLit = aLit;' });
  const caps = instanced(geo, mat, N, i => ROW[i >> 3]), o = new Object3D(); tilt.add(shadow(8.6, 4.6, .4, 1.1, .5), body, caps); tilt.children[0].position.set(.2, -.5, -1.3);
  const z = Array.from({ length: N }, (_, i) => new Spring(0, 420, 17)), glow = new Float32Array(N); tilt.rotation.set(-.32, 0, 0);
  const wob = [new Spring(0, 110, 9), new Spring(0, 110, 9)]; let was = -1, paint = null, seen = -1;
  const cell = (p) => { const c = Math.floor(p.x + 4), r = Math.floor(2 - p.y); return c >= 0 && c < 8 && r >= 0 && r < 4 ? r * 8 + c : -1; };
  const set = (i, on) => { const r = i >> 3, c = i & 7; beat[r][c] = on; z[i].d -= 9; if (on) { glow[i] = 1; if (!playing) hit(r, c); } };
  return {
    group, plane: tilt, fit: () => [9.4, 5.2],
    step({ dt }, first) {
      let busy = playing;
      if (first) { const s = current(); if (s !== was) { was = s; if (s >= 0) for (let r = 0; r < 4; r++) if (beat[r][s]) { const i = r * 8 + s; glow[i] = 1; z[i].d += 5; if (!r) wob[0].d -= .5; } } }
      for (let i = 0; i < N; i++) {
        const on = beat[i >> 3][i & 7], c = i & 7; z[i].t = (on ? .16 : 0) + (c === was ? .05 : 0); z[i].step(dt); glow[i] = Math.max(0, glow[i] - dt * 4); if (!z[i].still || glow[i]) busy = true;
        if (first) { o.position.set(c - 3.5, 1.5 - (i >> 3), .1 + Math.max(-.3, z[i].v)); o.updateMatrix(); caps.setMatrixAt(i, o.matrix); lit.array[i] = (on ? 1 : (c === was ? .3 : 0) + glow[i] * .3) + (on ? glow[i] * .9 : 0); }
      }
      wob.forEach(s => { s.step(dt); if (!s.still) busy = true; }); if (first) { caps.instanceMatrix.needsUpdate = lit.needsUpdate = true; tilt.rotation.set(-.32 + wob[0].v * .2, wob[1].v * .2, 0); }
      return busy;
    },
    down(p) { const i = cell(p); if (i < 0) return; seen = i; paint = !beat[i >> 3][i & 7]; set(i, paint); wob[0].d -= p.y * .5; wob[1].d += p.x * .3; },
    move(p, { held }) { if (!held || paint === null) return; const i = cell(p); if (i >= 0 && i !== seen) { seen = i; if (beat[i >> 3][i & 7] !== paint) set(i, paint); } },
    up() { paint = null; seen = -1; },
    act(a) {
      if (a !== 'shuffle') return; const R = Math.random;
      for (let c = 0; c < STEPS; c++) { const v = [c === 0 || (c % 3 === 0 ? R() < .55 : R() < .22), c === 2 || c === 6 ? R() < .85 : R() < .08, R() < .72, R() < .42]; v.forEach((on, r) => { const i = r * 8 + c; if (beat[r][c] !== on) { beat[r][c] = on; z[i].d -= 7 + R() * 4; glow[i] = on ? .8 : 0; } }); }
      wob[1].d += R() < .5 ? 2 : -2;
    },
  };
};
