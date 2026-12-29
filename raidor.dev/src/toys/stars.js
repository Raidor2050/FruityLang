// EchoRepos: every repository in it, gathered by ecosystem on one globe. One draw call.
import { Group, SphereGeometry, Object3D, Vector3 } from 'three';
import data from '../data/repos.json';
import { plastic, instanced, shadow, Spring, rnd, reduced } from '../toy.js';
import { mallet, note } from '../sound.js';
export const stars = ({ bg, small, el }) => {
  const { cats, repos } = data, N = repos.length, group = new Group(), spin = new Group(), o = new Object3D(), pos = [], size = new Float32Array(N), count = cats.map(() => 0), total = cats.map((_, c) => repos.filter(r => r[1] === c).length);
  const hub = cats.map((_, i) => { const y = 1 - (i + .5) / cats.length * 2, r = Math.sqrt(1 - y * y), a = i * 2.399963; return new Vector3(Math.cos(a) * r, y, Math.sin(a) * r); }), t1 = new Vector3(), t2 = new Vector3();
  const uIn = { value: reduced.v ? 1 : 0 }, m = instanced(new SphereGeometry(1, small ? 8 : 10, small ? 6 : 7), plastic(bg, { uniforms: { uIn }, pre: 'uniform float uIn;', body: 'vec3 mid = instanceMatrix[3].xyz; float k = clamp(uIn * 2. - length(mid.xz) * .8, 0., 1.); k = 1. - pow(1. - k, 3.); p = mid * (.2 + .8 * k) + (p - mid) * k;' }), N, i => cats[repos[i][1]][1]);
  repos.forEach(([, c, s], i) => { // a sunflower of dots around each ecosystem's hub
    const h = hub[c], k = count[c]++, r = Math.sqrt((k + .5) / total[c]) * .36, a = k * 2.399963; t1.set(-h.z, 0, h.x).normalize(); t2.crossVectors(h, t1); const p = h.clone().addScaledVector(t1, Math.cos(a) * r).addScaledVector(t2, Math.sin(a) * r).normalize().multiplyScalar(1 + rnd(i) * .12); pos.push(p);
    size[i] = .013 + Math.sqrt(Math.min(s, 400)) * .0022; place(i, 1);
  });
  function place(i, k) { o.position.copy(pos[i]); o.scale.setScalar(size[i] * k); o.updateMatrix(); m.setMatrixAt(i, o.matrix); m.instanceMatrix.needsUpdate = true; }
  const sh = shadow(1.4, 1.4, .7, .8, .3); sh.position.set(.1, -.25, -1.5); spin.add(m); group.add(sh, spin);
  const out = el.querySelector('#repo'), grow = new Spring(1, 300, 12), v = new Vector3(), ry = new Spring(.4, 70, 13), rx = new Spring(.25, 70, 13); let on = -1, idle = 9, shown = -1;
  function choose(i, loud) { if (i === on) return; if (on >= 0) place(on, 1); on = i; if (i < 0) return; grow.v = 1; grow.t = 2.2; grow.d = 10; if (loud) mallet(note(repos[i][1] % 12 + 2), .45); show(i); }
  function show(i) { if (shown === i) return; shown = i; const [name, c, s] = repos[i], a = document.createElement('a'); a.href = 'https://github.com/' + name; a.textContent = name; out.replaceChildren(a, `, ${s}k stars, ${cats[c][0]}`); }
  function near(p, reach) { let best = reach, hit = -1; for (let i = 0; i < N; i++) { v.copy(pos[i]).applyEuler(spin.rotation); if (v.z < .1) continue; const d = Math.hypot(v.x - p.x, v.y - p.y) - size[i]; if (d < best) { best = d; hit = i; } } return hit; }
  return {
    group, plane: group, fit: () => [2.5, 2.5],
    step({ dt, t }, first) { grow.step(dt); ry.step(dt); rx.step(dt); if (first) { uIn.value = Math.min(1.6, uIn.value + dt * .8); idle += t; if (idle > 2.5) ry.t += t * .16; spin.rotation.set(rx.v, ry.v, 0); if (on >= 0) place(on, grow.v); } return uIn.value < 1.6 || !grow.still || !ry.still || !rx.still; },
    down(p) { idle = 0; const i = near(p, .07); if (i >= 0) choose(i, true); },
    move(p, { held, dx, dy, touch, moved }) { if (held) { if (moved > 5) { idle = 0; ry.t += dx * 1.1; if (!touch) rx.t = Math.max(-1.2, Math.min(1.2, rx.t - dy * 1.1)); } } else { const i = near(p, .05); if (i >= 0) { idle = 0; choose(i, i !== on); } } },
    act() { const i = Math.floor(Math.random() * N), p = pos[i]; idle = -4; const want = -Math.atan2(p.x, p.z), now = ry.t; ry.t = want + Math.round((now - want) / (Math.PI * 2)) * Math.PI * 2 + Math.PI * 2; rx.t = Math.asin(p.y / p.length()) * .9; choose(i, true); },
  };
};
