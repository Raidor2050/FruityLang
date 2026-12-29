// What every toy is made of: one plastic, one soft shadow, one spring.
import { ShaderMaterial, Mesh, PlaneGeometry, InstancedMesh, InstancedBufferAttribute, Color, DoubleSide, Vector2 } from 'three';

export const reduced = { v: false };
/** A damped spring. Everything on the page that moves by hand moves on one of these. */
export class Spring {
  constructor(v = 0, k = 180, c = 14) { this.v = this.t = v; this.d = 0; this.k = k; this.c = c; }
  step(dt) { this.d += ((this.t - this.v) * this.k - this.d * this.c) * dt; this.v += this.d * dt; return this.v; }
  get still() { return Math.abs(this.d) < .002 && Math.abs(this.t - this.v) < .001; }
}
export const rnd = (i, k = 0) => { const x = Math.sin(i * 127.1 + k * 311.7 + 1.7) * 43758.5453; return x - Math.floor(x); };
export const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));

const PLASTIC = /* glsl */`
  varying vec3 vN; varying vec3 vV; varying vec3 vC; uniform vec3 uBg; uniform float uGlow;
  void main() {
    vec3 N = normalize(vN); if (!gl_FrontFacing) N = -N; vec3 V = normalize(vV), L = normalize(vec3(-.45, .8, .55));
    float d = smoothstep(-.35, 1., dot(N, L)), up = N.y * .5 + .5, f = pow(1. - max(dot(N, V), 0.), 3.);
    vec3 R = reflect(-V, N);
    vec3 c = vC * mix(vec3(.42, .36, .56), vec3(1.07), d);
    c += vC * uBg * (1. - up) * .38;
    float win = smoothstep(.5, .62, R.y) * smoothstep(.45, .3, abs(R.x + .3)) * smoothstep(-.1, .2, R.z);
    c += win * .2 + pow(max(dot(N, normalize(L + V)), 0.), 90.) * .5 + mix(vec3(1.), uBg, .5) * f * .22;
    gl_FragColor = vec4(mix(c, vC * 1.12, uGlow), 1.);
  }`;
/** pre: extra uniforms and attributes; body: GLSL that may move \`p\` (object or instance space), \`n\` and \`c\`. */
export function plastic(bg, { color = '#fff', pre = '', body = '', uniforms = {}, both = false, vertexColors = false } = {}) {
  return new ShaderMaterial({
    vertexColors, side: both ? DoubleSide : 0,
    uniforms: { uBg: { value: new Color(bg) }, uColor: { value: new Color(color) }, uGlow: { value: 0 }, ...uniforms },
    vertexShader: /* glsl */`
      varying vec3 vN; varying vec3 vV; varying vec3 vC; uniform vec3 uColor; ${pre}
      void main() {
        vec3 p = position, n = normal, c = uColor;
        #ifdef USE_COLOR
          c *= color;
        #endif
        #ifdef USE_INSTANCING_COLOR
          c *= instanceColor;
        #endif
        #ifdef USE_INSTANCING
          mat3 im = mat3(instanceMatrix); n = im * (n / vec3(dot(im[0], im[0]), dot(im[1], im[1]), dot(im[2], im[2]))); p = (instanceMatrix * vec4(p, 1.)).xyz;
        #endif
        ${body}
        vec4 mv = modelViewMatrix * vec4(p, 1.); vV = -mv.xyz; vN = normalMatrix * n; vC = c; gl_Position = projectionMatrix * mv;
      }`,
    fragmentShader: PLASTIC,
  });
}
export function instanced(geo, mat, n, colorOf) {
  const m = new InstancedMesh(geo, mat, n), c = new Color(); m.frustumCulled = false;
  m.instanceColor = new InstancedBufferAttribute(new Float32Array(n * 3), 3);
  for (let i = 0; i < n; i++) m.setColorAt(i, c.set(colorOf(i))); return m;
}
const quad = new PlaneGeometry(1, 1);
/** A blurred rounded shadow on the wall behind a toy. One quad, no shadow map. */
export function shadow(w, h, r = .3, soft = .6, strength = .3) {
  const m = new Mesh(quad, new ShaderMaterial({
    transparent: true, depthWrite: false, uniforms: { uS: { value: new Vector2(w, h) }, uR: { value: new Vector2(r, soft) }, uA: { value: strength } },
    vertexShader: 'varying vec2 q; uniform vec2 uS, uR; void main(){ vec2 s = uS + uR.y * 2.; q = position.xy * s; gl_Position = projectionMatrix * modelViewMatrix * vec4(position.xy * s, position.z, 1.); }',
    fragmentShader: 'varying vec2 q; uniform vec2 uS, uR; uniform float uA; void main(){ vec2 d = abs(q) - uS * .5 + uR.x; float s = length(max(d, 0.)) + min(max(d.x, d.y), 0.) - uR.x; float a = smoothstep(uR.y, -uR.y, s); gl_FragColor = vec4(.07, .02, .16, a * a * uA); }',
  }));
  m.renderOrder = -1; m.frustumCulled = false; return m;
}
