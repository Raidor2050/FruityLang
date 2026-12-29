// The Indie Room's tour model. All 159 pieces are boxes, so the whole venue is one draw call and 5 kB.
import { Group, BoxGeometry, Object3D, InstancedBufferAttribute, Vector2 } from 'three';
import data from '../data/room.json';
import { plastic, instanced, shadow, Spring, rnd, reduced } from '../toy.js';
import { thud } from '../sound.js';
const PAINT = { Dark: '#2b1d48', Lamp: '#ffd23f', Plant: '#2fae5b', Pot: '#ff8a4c', Accent: '#f04a2a', Wood: '#b8703f', WoodLight: '#e0a468', Amber: '#ffb02e', Floor: '#ffe3b8', Wall: '#fff3dc', Glass: '#a9ecff', GlassTint: '#a9ecff', Chair: '#5b35d6', Light: '#ffffff' };
export const room = ({ bg }) => {
  const N = data.boxes.length, group = new Group(), turn = new Group(), spin = new Group(), geo = new BoxGeometry(1, 1, 1), late = new Float32Array(N), loose = new Float32Array(N), o = new Object3D();
  const uniforms = { uIn: { value: reduced.v ? 9 : 0 }, uHop: { value: 9 }, uAt: { value: new Vector2() } };
  const mat = plastic(bg, { uniforms, pre: 'attribute float aLate, aLoose; uniform float uIn, uHop; uniform vec2 uAt;', body: `
    float k = clamp((uIn - aLate) * 1.5, 0., 1.), q = 1. - k; float land = 1. - q * q * q * cos(k * 9.);
    vec3 mid = instanceMatrix[3].xyz; p = mid + (p - mid) * smoothstep(0., .35, k); p.y += (1. - land) * 7.;
    float w = uHop - distance(mid.xz, uAt) * .055; float hop = w > 0. && w < .5 ? sin(w * 6.2832) * (1. - w * 2.) : 0.; p.y += max(hop, 0.) * aLoose * 2.4;` });
  const m = instanced(geo, mat, N, i => PAINT[data.mats[data.boxes[i][0]]]);
  data.boxes.forEach(([k, x, y, z, sx, sy, sz], i) => {
    const name = data.mats[k], flat = name === 'Floor' && sx > 5; o.position.set(x, flat ? -.2 : y, z); o.scale.set(sx * 2, flat ? .4 : sy * 2, sz * 2); o.updateMatrix(); m.setMatrixAt(i, o.matrix);
    late[i] = flat ? 0 : .25 + (y + sy > 1.2 || name === 'Wall' ? .15 : .5) + rnd(i) * .7; loose[i] = /Floor|Wall|Glass/.test(name) ? 0 : .6 + rnd(i, 2) * .8;
  });
  geo.setAttribute('aLate', new InstancedBufferAttribute(late, 1)); geo.setAttribute('aLoose', new InstancedBufferAttribute(loose, 1));
  const sh = shadow(15, 12, 1, 3, .34); sh.rotation.x = -Math.PI / 2; sh.position.y = -1.6; turn.add(sh, m); spin.add(turn); spin.rotation.x = .82; spin.position.y = .4; group.add(spin);
  const y = new Spring(.65, 60, 13), x = new Spring(.82, 90, 14); let idle = 0;
  const hop = (px, pz) => { uniforms.uHop.value = 0; uniforms.uAt.value.set(px, pz); thud(); };
  // where the pointer meets the floor
  return {
    group, plane: floorPlane(turn), fit: (a) => a > 1.15 ? [22, 14.5] : [20, 15],
    step({ dt, t }, first) {
      if (first) { uniforms.uIn.value = Math.min(9, uniforms.uIn.value + dt * 2); uniforms.uHop.value = Math.min(9, uniforms.uHop.value + dt * 2); idle += t; if (idle > 2) y.t += t * .12; } y.step(dt); x.step(dt); turn.rotation.y = y.v; spin.rotation.x = x.v;
      return uniforms.uIn.value < 3 || uniforms.uHop.value < 2 || !y.still || !x.still;
    },
    move(p, { held, dx, dy, touch }) { if (!held) return; idle = -3; y.t += dx * .16; if (!touch) x.t = Math.max(.35, Math.min(1.35, x.t - dy * .06)); },
    up(p, { moved }) { if (moved < 8 && Math.abs(p.x) < 10 && Math.abs(p.y) < 9) hop(p.x, -p.y); },
    act() { hop(0, 0); y.t += .5; },
  };
};
function floorPlane(parent) { const p = new Object3D(); p.rotation.x = -Math.PI / 2; parent.add(p); return p; }
