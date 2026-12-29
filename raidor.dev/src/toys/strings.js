// Chordbook's chord diagram, standing up, with strings that ring.
import { Group, Mesh, CylinderGeometry, SphereGeometry, BoxGeometry, Object3D, InstancedBufferAttribute } from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { plastic, instanced, shadow, Spring } from '../toy.js';
import { pluck } from '../sound.js';
const OPEN = [40, 45, 50, 55, 59, 64], CHORDS = { G: [3, 2, 0, 0, 0, 3], D: [-1, -1, 0, 2, 3, 2], Em: [0, 2, 2, 0, 0, 0], Cadd9: [-1, 3, 2, 0, 3, 3], Am: [-1, 0, 2, 2, 1, 0] };
const TINT = { G: '#ffd23f', D: '#5fe08a', Em: '#ff7eb0', Cadd9: '#6fd6ff', Am: '#fff3dc' }, X = (i) => (i - 2.5) * .78, FRET = 1.42, TOP = 3.05;
export const strings = ({ bg, el }) => {
  const group = new Group(), tilt = new Group(), o = new Object3D(); tilt.rotation.set(-.2, .3, -.05); group.add(tilt);
  const neck = new Mesh(new RoundedBoxGeometry(4.9, 7.1, .7, 4, .32), plastic(bg, { color: '#5b2a3c' })); neck.position.z = -.5;
  const bars = instanced(new RoundedBoxGeometry(1, 1, 1, 2, .3), plastic(bg), 5, i => i ? '#ffd9a0' : '#fff3dc'); for (let i = 0; i < 5; i++) { o.position.set(0, TOP - i * FRET, -.08); o.scale.set(4.5, i ? .1 : .26, i ? .14 : .3); o.updateMatrix(); bars.setMatrixAt(i, o.matrix); }
  const amp = new InstancedBufferAttribute(new Float32Array(6), 1), hz = new InstancedBufferAttribute(new Float32Array([31, 35, 39, 44, 48, 53]), 1), cyl = new CylinderGeometry(1, 1, 7.1, 6, 40, true); cyl.setAttribute('aAmp', amp); cyl.setAttribute('aHz', hz);
  const time = { value: 0 }, wires = instanced(cyl, plastic(bg, { uniforms: { uT: time }, pre: 'attribute float aAmp, aHz; uniform float uT;', body: 'float s = p.y / 7.1 + .5; p.x += sin(s * 3.1416) * sin(uT * aHz) * aAmp + sin(s * 6.2832) * sin(uT * aHz * 1.7) * aAmp * .35;' }), 6, i => i < 3 ? '#ffc56b' : '#fff8ea');
  for (let i = 0; i < 6; i++) { const r = .062 - i * .0065; o.position.set(X(i), 0, .2); o.scale.set(r, 1, r); o.updateMatrix(); wires.setMatrixAt(i, o.matrix); }
  const dots = instanced(new SphereGeometry(.3, 24, 16), plastic(bg), 6, () => TINT.G), sh = shadow(4.6, 6.8, .4, 1, .36); sh.position.set(.35, -.5, -1.6); tilt.add(sh, neck, bars, wires, dots);
  const pos = Array.from({ length: 6 }, (_, i) => ({ y: new Spring(TOP, 260, 20), s: new Spring(0, 260, 16), z: new Spring(.2, 300, 12) })), push = new Spring(0, 80, 8), a = new Float32Array(6); let chord = 'G', prev = null;
  const btns = [...el.querySelectorAll('.chords [data-do]')];
  const pick = (name) => { chord = name; CHORDS[name].forEach((f, i) => { pos[i].s.t = f > 0 ? 1 : 0; if (f > 0) { pos[i].y.t = TOP - (f - .5) * FRET; pos[i].z.d -= 3; } dots.setColorAt(i, new_.set(TINT[name])); }); dots.instanceColor.needsUpdate = true; btns.forEach(b => { b.classList.toggle('is', b.dataset.do === name); b.setAttribute('aria-pressed', b.dataset.do === name); }); };
  const ring = (i, vel = 1, delay = 0) => { const f = CHORDS[chord][i]; if (f < 0) return; pluck(OPEN[i] + f, vel, delay); setTimeout(() => { a[i] = .15 * vel; }, delay * 1000); };
  const new_ = bars.material.uniforms.uColor.value.clone(); pick('G');
  return {
    group, plane: tilt, fit: () => [6, 8],
    step({ dt }, first) {
      time.value += dt; let busy = false;
      for (let i = 0; i < 6; i++) { a[i] *= Math.exp(-dt * 2.4); if (a[i] > .002) busy = true; else a[i] = 0; const p = pos[i]; for (const s of [p.y, p.s, p.z]) { s.step(dt); if (!s.still) busy = true; } if (first) { amp.array[i] = a[i]; o.position.set(X(i), p.y.v, p.z.v); o.scale.setScalar(Math.max(.001, p.s.v)); o.updateMatrix(); dots.setMatrixAt(i, o.matrix); } }
      push.step(dt); if (!push.still) busy = true; if (first) { amp.needsUpdate = dots.instanceMatrix.needsUpdate = true; tilt.rotation.y = .3 + push.v * .1; } return busy;
    },
    down(p) { prev = p.x; const i = Math.round(p.x / .78 + 2.5); if (i >= 0 && i < 6 && Math.abs(p.y) < 3.7) ring(i); },
    // a mouse strums just by passing over; a finger strums while it's down
    move(p, { held, touch, dx }) { if (prev !== null && Math.abs(p.y) < 3.7 && (held || !touch)) for (let i = 0; i < 6; i++) if ((prev < X(i)) !== (p.x < X(i))) { if (held) { ring(i, Math.min(1, .45 + Math.abs(dx) * 2)); push.d += Math.sign(dx) * .8; } else a[i] = Math.max(a[i], .05); } prev = p.x; },
    up() { }, leave() { prev = null; }, act(name) { if (!CHORDS[name]) return; pick(name); for (let i = 0; i < 6; i++) ring(i, .9, i * .035); push.d += 3; },
  };
};
