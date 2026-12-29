// AniMesh in miniature: one ball, four shaders, moved by whatever the page is playing.
import { Group, Mesh, SphereGeometry, ShaderMaterial, Color, Vector3, Vector4 } from 'three';
import { shadow, Spring, reduced } from '../toy.js';
import { levels, mallet, note } from '../sound.js';
const LOOKS = [['#ff5fa2', '#ffb02e', '#fff3dc'], ['#1ee0c0', '#2563eb', '#fff3dc'], ['#ffd23f', '#f04a2a', '#ff7eb0'], ['#b9e04c', '#0f9d8a', '#fff3dc']];
export const blob = ({ bg, small }) => {
  const u = { uT: { value: 0 }, uMix: { value: new Vector4(1, 0, 0, 0) }, uA: { value: new Color(LOOKS[0][0]) }, uB: { value: new Color(LOOKS[0][1]) }, uC: { value: new Color(LOOKS[0][2]) }, uBg: { value: new Color(bg) }, uLow: { value: 0 }, uMid: { value: 0 }, uHigh: { value: 0 }, uPoke: { value: new Vector3(0, 0, 1) }, uDent: { value: 0 } };
  const mat = new ShaderMaterial({
    uniforms: u, vertexShader: /* glsl */`
      uniform float uT, uLow, uMid, uHigh, uDent; uniform vec4 uMix; uniform vec3 uPoke; varying vec3 vN, vV; varying float vH, vK;
      // cheap smooth 3D wobble: three folded sines, no noise lookups
      float fold(vec3 p){ return sin(p.x + sin(p.y * 1.3 + uT)) * sin(p.y * 1.1 - uT * .7 + sin(p.z * 1.2)) + sin(p.z * 1.4 + uT * .9 + sin(p.x * 1.1)) * .5; }
      float height(vec3 d){
        float h = 0.;
        if (uMix.x > .01) h += uMix.x * (fold(d * 2.1) * .17 * (1. + uMid * 1.6) + fold(d * 5. + 3.) * .05 * uHigh * 3.);
        if (uMix.y > .01) { float q = fold(d * 2.4), r = 1.12 - sqrt(q * q + .05); h += uMix.y * (r * r * .17 * (1. + uMid * 1.2) - .06); }
        if (uMix.z > .01) h += uMix.z * (sin(d.y * 15. - uT * 3. + sin(atan(d.z, d.x) * 3.) * 1.2) * .075 * (1. + uMid * 2.5));
        if (uMix.w > .01) { float s = sin(acos(clamp(d.y, -1., 1.)) * 9.) * cos(atan(d.z, d.x) * 8.); h += uMix.w * (smoothstep(-.1, .55, s) * .2 * (1. + uLow * .8) - .06); }
        float k = max(dot(d, uPoke), 0.); h += (exp((k - 1.) * 14.) * -.55 + sin((1. - k) * 24.) * exp((k - 1.) * 3.) * .08) * uDent;
        return h + uLow * .07;
      }
      void main(){
        vec3 d = normalize(position), t = normalize(cross(d, abs(d.y) < .95 ? vec3(0., 1., 0.) : vec3(1., 0., 0.))), b = cross(d, t); float e = .035, h = height(d), h1, h2;
        vec3 d1 = normalize(d + t * e), d2 = normalize(d + b * e); h1 = height(d1); h2 = height(d2);
        vec3 p = d * (1. + h), n = cross(d1 * (1. + h1) - p, d2 * (1. + h2) - p); vN = normalMatrix * normalize(n); vH = h; vK = d.y;
        vec4 mv = modelViewMatrix * vec4(p, 1.); vV = -mv.xyz; gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: /* glsl */`
      uniform vec3 uA, uB, uC, uBg; varying vec3 vN, vV; varying float vH, vK;
      void main(){ vec3 N = normalize(vN), V = normalize(vV), L = normalize(vec3(-.45, .8, .55)); float dl = smoothstep(-.4, 1., dot(N, L)), f = pow(1. - max(dot(N, V), 0.), 2.5); vec3 R = reflect(-V, N);
        vec3 c = mix(uB, uA, smoothstep(-.16, .2, vH + vK * .06)); c = mix(c, uC, smoothstep(.2, .4, vH) * .55);
        c *= mix(vec3(.4, .32, .62), vec3(1.08), dl); c += uBg * f * .9 + pow(max(dot(N, normalize(L + V)), 0.), 70.) * .6 + smoothstep(.5, .62, R.y) * smoothstep(.45, .3, abs(R.x + .3)) * smoothstep(-.1, .2, R.z) * .1;
        gl_FragColor = vec4(c, 1.); }`,
  });
  const group = new Group(), ball = new Mesh(new SphereGeometry(1, small ? 96 : 150, small ? 64 : 100), mat), sh = shadow(1.3, 1.3, .65, .8, .42), hold = new Group(); ball.frustumCulled = false; sh.position.set(.12, -.3, -1.3); hold.add(ball); group.add(sh, hold);
  const mix = [1, 0, 0, 0].map(v => new Spring(v, 60, 12)), dent = new Spring(0, 140, 6), sc = new Spring(1, 200, 10), col = [u.uA.value, u.uB.value, u.uC.value], want = LOOKS[0].map(c => new Color(c)), v = new Vector3(); let look = 0, vy = 0, was = 0;
  const go = (i) => { look = i % 4; mix.forEach((s, j) => s.t = j === look ? 1 : 0); LOOKS[look].forEach((c, j) => want[j].set(c)); sc.d -= 5; [0, 4, 7].forEach((k, j) => mallet(note(look * 2 + k + j), .5)); };
  return {
    group, plane: group, fit: () => [3.1, 3.1],
    step({ dt, t }, first) {
      let busy = false; for (const s of [...mix, dent, sc]) { s.step(dt); if (!s.still) busy = true; }
      if (first) {
        const [a, b, c] = levels(), k = reduced.v ? .25 : 1; u.uLow.value += (a * k - u.uLow.value) * .35; u.uMid.value += (b * k - u.uMid.value) * .3; u.uHigh.value += (c * k - u.uHigh.value) * .4; if (a - was > .18) sc.d += 1.2 * k; was = a;
        u.uT.value += t * (.9 + u.uMid.value * 2.2); u.uMix.value.set(...mix.map(s => Math.max(0, s.v))); u.uDent.value = dent.v; ball.rotation.y += t * .18 + vy; vy *= .94; if (Math.abs(vy) > .0005) busy = true; hold.scale.setScalar(sc.v);
        col.forEach((c, j) => { c.lerp(want[j], .09); });
      }
      return busy;
    },
    down(p) { const r = Math.hypot(p.x, p.y); if (r > 1.35) return; const k = Math.min(1, .98 / Math.max(r, .001)); v.set(p.x * k, p.y * k, 0); v.z = Math.sqrt(Math.max(0, 1 - v.x * v.x - v.y * v.y)); u.uPoke.value.copy(v).applyAxisAngle(new Vector3(0, 1, 0), -ball.rotation.y).normalize(); dent.d += 9; dent.t = .35; mallet(note(2 + Math.round((p.y + 1) * 4)), .8); },
    move(p, { held, dx }) { if (held) vy += dx * .05; }, up() { dent.t = 0; }, leave() { dent.t = 0; }, act(a) { if (a === 'next') go(look + 1); },
  };
};
