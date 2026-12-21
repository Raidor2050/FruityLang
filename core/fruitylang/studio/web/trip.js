// The third press of the CRT button: psychedelic visuals that grow out of the interface.
//
// What it draws follows what people and papers describe, not a stock "trippy" look:
//  - Form constants (Klüver): tunnels, spirals, honeycombs and cobwebs. The eye maps onto the visual
//    cortex as x = ln r, y = angle, so all four are plain stripes and lattices drawn in those
//    coordinates (Ermentrout and Cowan; Bressloff and others).
//  - LSD: surfaces breathe, drift, flow and melt; colours shift; moving things leave tracers.
//  - DMT: the chrysanthemum (nested petals that keep unfolding), then wallpaper symmetry that no
//    longer fits flat space: a hyperbolic tiling, seven-sided, in the Poincaré disk. Finer, glossier
//    and more angular.
//  - Sacred geometry that draws itself: seed, flower of life, Metatron's cube.
// The layout takes part. The interface itself is bent by a slow warp. Every outline is fed into a
// loop that keeps the last picture, grows it, turns its hue and lets it run downwards: that gives the
// tracers and the melting. Panels bend the pattern around them, their edges drip, and what the
// pointer rests on grows petals. Text stays readable: inside panels the light is turned down.
// It moves with the music. Nothing flashes: light changes by a third at most, and gradually.
"use strict";

const TRIP = (() => {
  const FPS = 30, calm = matchMedia("(prefers-reduced-motion: reduce)");
  let gl = null, cv, P = {}, on = false, raf = 0, last = 0, t0 = 0, clock = 0, born = 0, wave = -1, scale = 1, slow = 0, map, fb = [], turn = 0, drips, cover, float_ = null, sock = null, heard = 0, kick = 0, beatWas = -1;
  const lv = new Float32Array(3), aim = new Float32Array(3), at = { x: innerWidth / 2, y: innerHeight / 2, v: 0, px: 0, py: 0 }, focus = { x: 0, y: 0, w: 0, h: 0, a: 0 };

  /** Metatron's cube: 13 centres, every one joined to every other. It has six mirrors, so it's
      enough to draw one twelfth: the lines that are ever the nearest there. */
  function metatron() {
    const c = [[0, 0]], segs = [], used = new Set(); for (const r of [1, 2]) for (let i = 0; i < 6; i++) c.push([r * Math.cos(i * Math.PI / 3), r * Math.sin(i * Math.PI / 3)]);
    for (let i = 0; i < 13; i++) for (let j = i + 1; j < 13; j++) segs.push([...c[i], ...c[j]]);
    const far = ([ax, ay, bx, by], x, y) => { const dx = bx - ax, dy = by - ay, k = Math.max(0, Math.min(1, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy))); return Math.hypot(x - ax - dx * k, y - ay - dy * k); };
    for (let a = 0; a <= 30; a += 1.5) for (let r = .04; r < 2.1; r += .035) { const x = r * Math.cos(a * Math.PI / 180), y = r * Math.sin(a * Math.PI / 180); let best = 9, k = 0; segs.forEach((s, i) => { const d = far(s, x, y); if (d < best - 1e-6) { best = d; k = i; } }); if (best < .03) used.add(k); }
    return [...used].map(i => segs[i]);
  }
  const LINES = metatron(), f1 = (v) => v.toFixed(5);

  const HEAD = `#version 300 es
precision highp float;
#define TAU 6.2831853
uniform vec2 full, size; uniform float time, kick, dose; uniform vec3 lv; uniform sampler2D map, prev; out vec4 o;
float h1(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
float h2(vec2 p) { p = fract(p * vec2(123.34, 456.21)); p += dot(p, p + 45.32); return fract(p.x * p.y); }
float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h2(i), h2(i + vec2(1, 0)), f.x), mix(h2(i + vec2(0, 1)), h2(i + 1.), f.x), f.y); }
mat2 rot(float a) { float c = cos(a), s = sin(a); return mat2(c, -s, s, c); }
vec3 pal(float t) { return .5 + .5 * cos(TAU * (t + vec3(0., .36, .66))); }                       // the whole rainbow
vec3 jewel(float t) { vec3 c = .5 + .5 * cos(TAU * (t * vec3(1., 1.3, .9) + vec3(.92, .42, .62))); return c * c * 1.35; }  // glossy, dark between
`;
  const VERT = "#version 300 es\nin vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }";

  // ── the loop: last picture, grown, turned, running down, with today's outlines laid in ──
  const LOOP = HEAD + `
uniform vec4 mouse; uniform vec2 ctr;
vec3 hue(vec3 c, float a) { const vec3 k = vec3(.57735); return c * cos(a) + cross(k, c) * sin(a) + k * dot(k, c) * (1. - cos(a)); }
void main() {
  vec2 uv = gl_FragCoord.xy / size, px = uv * full, d = px - ctr;
  float n = noise(vec2(px.x * .03, time * .12)), under = textureLod(map, uv - vec2(0., .03), 4.).g;
  vec2 from = ctr + rot(.0045 * sin(time * .11)) * d * (1. - .010 - .012 * lv.x);
  from.y -= (.25 + 3.4 * n * n * n) * (.4 + under);                                              // melting: it runs down, more under things
  from += (vec2(noise(px * .012 + time * .2), noise(px * .012 + 7.7 - time * .17)) - .5) * 2.6;   // drifting
  vec3 was = max(vec3(0.), hue(texture(prev, from / full).rgb, .055)); was = max(vec3(0.), was * (.885 + .02 * dose) - .006);
  float line = texture(map, uv).r, far = length(d) / full.y;
  vec3 ink = pal(far * 1.4 - time * .13 + n * .25) * line * (.2 + .22 * kick + .1 * lv.y);
  vec2 a = mouse.xy, ab = mouse.zw - a; float k = clamp(dot(px - a, ab) / max(1., dot(ab, ab)), 0., 1.), m = length(px - a - ab * k);
  ink += pal(time * .31) * exp(-m * m / 70.) * min(1., length(ab) / 9.) * .95;                    // the pointer's tracer
  o = vec4(max(was, ink * dose), 1.);
}`;

  // ── the picture ──
  const VIEW = HEAD + `
uniform vec4 w, focus; uniform vec2 ctr; uniform float wave, focusA, still; uniform sampler2D loop_;
const vec4 SEG[${LINES.length}] = vec4[](${LINES.map(s => `vec4(${s.map(f1).join(",")})`).join(",")});
float seg(vec2 p, vec4 s) { vec2 a = p - s.xy, b = s.zw - s.xy; return length(a - b * clamp(dot(a, b) / dot(b, b), 0., 1.)); }

// form constants: stripes and lattices in the cortex's own coordinates
vec3 forms(vec2 p, float T) {
  float r = length(p) + 1e-4, x = log(r), y = atan(p.y, p.x), q = fract(T * .022) * 4.;
  float ring = cos(13. * x - T * 1.5 + .7 * sin(y * 3. + T * .4)), spiral = cos(8.66 * x + 5. * y - T * 1.35);
  float comb = (cos(12. * y + T * .25) + cos(10.392 * x + 6. * y - T * 1.1) + cos(10.392 * x - 6. * y - T * 1.1)) / 1.7 - .25;
  float web = max(cos(14. * y + .5 * sin(T * .3)), cos(12. * x - T * 1.2)) * 1.4 - .55;
  float f = mix(mix(mix(ring, spiral, smoothstep(.75, 1.25, q)), comb, smoothstep(1.75, 2.25, q)), web, smoothstep(2.75, 3.25, q)); f = mix(f, ring, smoothstep(3.75, 4., q));
  float soft = smoothstep(-.35, .85, f), edge = exp(-pow((f - .1) * 7., 2.)) + .5 * exp(-pow((f - .62) * 9., 2.));
  return (pal(x * .23 + f * .16 - T * .05 + y / TAU) * soft * .3 + pal(x * .23 + .5 - T * .05) * edge * .9) * smoothstep(.0, .16, r);
}
// seed, flower of life, Metatron's cube: circles on a triangular lattice, then the lines between
vec3 sacred(vec2 p, float T, float grow) {
  vec2 q = rot(T * .035) * p * (5.2 - .45 * sin(T * .5) - .6 * lv.x); float r = length(q), best = 9., inside = 0.;
  float j0 = floor(q.y / .8660254);
  for (float j = -1.; j <= 2.; j++) { float row = j0 + j, i0 = floor(q.x - row * .5); for (float i = -1.; i <= 2.; i++) {
    vec2 c = vec2(i0 + i + row * .5, row * .8660254); float at = length(c); if (at > 2.05 + .01) continue;
    float d = length(q - c), born = clamp(grow * 4.2 - at, 0., 1.), a = abs(atan(q.y - c.y, q.x - c.x)) / 3.14159;
    if (a < born) best = min(best, abs(d - 1.)); inside += (d < 1. ? 1. : 0.) * born;
  } }
  best = min(best, abs(r - 3.) + (grow < .8 ? 9. : 0.)); best = min(best, abs(r - 3.12) + (grow < .85 ? 9. : 0.));
  float a = atan(q.y, q.x), fold = abs(mod(a + TAU / 12., TAU / 6.) - TAU / 12.); vec2 z = r * vec2(cos(fold), sin(fold)); float cube = 9.;
  float mt = clamp(grow * 3. - 1.7, 0., 1.); if (mt > 0. && r < 2.3) for (int i = 0; i < ${LINES.length}; i++) cube = min(cube, seg(z, SEG[i]));
  float px = 5.2 / full.y, l = exp(-pow(best / (px * 2.2), 2.)) + .34 * exp(-best * 13.), m = (exp(-pow(cube / (px * 1.7), 2.)) + .22 * exp(-cube * 16.)) * mt * (step(r, 2.02) * .8 + .2);
  float petals = .5 + .5 * cos(inside * 2.1 + T * .6 - r * 1.5);
  vec3 c = pal(r * .19 - T * .07 + inside * .06) * (l * 1.15 + petals * .17 * smoothstep(3., 2.4, r) * step(.5, inside)) + jewel(a / TAU * 2. + T * .05) * m;
  for (int k = 0; k < 3; k++) { float R = 3.55 + float(k) * .62, n = 18. + 12. * float(k), s = float(k % 2 * 2 - 1), pt = abs(r - R - .19 * cos(n * (a + s * T * .06))); c += pal(float(k) * .17 + a / TAU + T * .05) * (exp(-pow(pt / (px * 2.4), 2.)) + .2 * exp(-pt * 11.)) * smoothstep(.55, 1., grow) * .75; }
  return c;
}
vec3 petal(float t) { return vec3(.55, .32, .6) + vec3(.45, .32, .4) * cos(TAU * (t + vec3(0., .15, .35))); }  // magenta, gold, violet
// the chrysanthemum: rings of petals, each turned against the last, unfolding without end
vec3 flower(vec2 p, float T) {
  float r = length(p) + 1e-4, a = atan(p.y, p.x); vec3 c = vec3(0.);
  for (int s = 0; s < 2; s++) {
    float n = s == 0 ? 12. : 21., L = log(r) * (s == 0 ? 2.1 : 3.4) - T * (s == 0 ? .34 : .5), id = floor(L);
    for (float k = 0.; k < 2.; k++) {
      float ring = id + k - 1., f = L - ring - .5, ang = a + (mod(ring, 2.) * .5) * TAU / n + (s == 0 ? .05 : -.07) * T;
      float x = abs(fract(ang * n / TAU) - .5) * 2., tip = 1.12 - .95 * pow(x, 1.7) - f, in_ = smoothstep(0., .06, tip);  // a pointed petal
      float rim = exp(-pow(tip * 13., 2.)), vein = exp(-x * x * 60.) * .5 + .28 * cos(x * 19. + f * 7.) * cos(f * 21. - T);
      vec3 body = petal(ring * .137 + f * .22 + x * .16 + T * .035) * (.1 + .55 * smoothstep(1.1, .0, f) * (1. - x * .6) + .2 * vein) * smoothstep(-.02, .3, tip);
      c = mix(c, body, in_ * (s == 0 ? 1. : .42)); c += petal(ring * .21 + x * .3 + T * .08 + .5) * rim * (s == 0 ? .95 : .5);
    }
  }
  return c * smoothstep(0., .035, r) * smoothstep(.95, .22, r) + vec3(1., .86, .6) * exp(-r * r * 900.) * (.7 + .3 * kick);
}
// seven triangles' worth of angles that flat space has no room for: {7,3} in the Poincaré disk
vec3 hyper(vec2 p, float T) {
  vec2 z = p * 2.02; float R = length(z); if (R > .999) { float g = R - 1.; return pal(atan(p.y, p.x) / TAU * 3. + T * .1) * (exp(-g * 26.) * .8 + exp(-pow((g - .07 - .02 * cos(atan(p.y, p.x) * 21. + T)) * 60., 2.)) * .7); }
  vec2 m = .62 * vec2(cos(T * .17), sin(T * .23)) * (.75 + .25 * sin(T * .11)); float dm = dot(m, z);               // gliding through it
  vec2 num = z * (1. - dot(m, m)) + m * (1. + 2. * dm + dot(z, z)), z1 = num / (1. + 2. * dm + dot(m, m) * dot(z, z)); z = rot(T * .06) * z1;
  float f = 1., n = 0.; const float A = 3.14159265 / 7., D = 2.01219, S = 3.04891;                                     // S = D * D - 1
  for (int i = 0; i < 22; i++) {
    float a = atan(z.y, z.x), k = floor(a / (2. * A) + .5); z = rot(k * 2. * A) * z; n += abs(k) > .5 ? 1. : 0.; z.y = abs(z.y);
    vec2 q = z - vec2(D, 0.); float d2 = dot(q, q); if (d2 >= S) break; float s = S / d2; z = vec2(D, 0.) + q * s; f *= s; n += 1.;
  }
  float s = (1. - R * R) / max(1e-4, 1. - dot(z, z)), wall = abs(length(z - vec2(D, 0.)) - sqrt(S)), ray = min(abs(z.y), abs(dot(z, vec2(-sin(A), cos(A)))));
  float e = wall / f, y = ray / f, px = 2.02 * 2. / full.y, rr = length(z);
  vec3 c = jewel(rr * 1.6 + n * .23 + T * .06) * (.22 + .5 * smoothstep(.5, .0, rr) + .22 * cos(rr * 46. - T * 2.2)) * smoothstep(0., .05, wall);
  c += pal(n * .11 + T * .07) * (exp(-pow(e / (px * 1.5), 2.)) * 1.05 + exp(-pow(y / px, 2.)) * .3) + jewel(rr * 3. - T * .1 + .4) * exp(-pow((rr - .2) * 34., 2.)) * .8;
  return c * (.72 + .28 * smoothstep(1., .7, R)) + vec3(1.) * pow(max(0., 1. - rr * 2.6), 8.) * .4 * s;
}
void main() {
  vec2 px = gl_FragCoord.xy / size * full; px.y = full.y - px.y; vec2 uv = px / full;
  vec2 b = vec2(noise(uv * 3.1 + time * .07), noise(uv * 3.1 + 5.2 - time * .06)) - .5, e = 14. / full;                 // breathing
  vec2 bend = vec2(textureLod(map, uv + vec2(e.x, 0.), 5.).g - textureLod(map, uv - vec2(e.x, 0.), 5.).g, textureLod(map, uv + vec2(0., e.y), 5.).g - textureLod(map, uv - vec2(0., e.y), 5.).g);
  vec2 p = (px - ctr) / full.y; float in_ = .5 + .5 * sin(time * .55); p *= 1. - .035 * in_ - .05 * kick * exp(-length(p) * 3.); p += b * .055 * (1. + lv.x) + bend * .16;
  float T = time, panel = texture(map, uv).g, near_ = textureLod(map, uv, 3.).g, edge = texture(map, uv).r; vec3 c = vec3(0.);
  if (w.x > .002) c += forms(p, T) * w.x; if (w.y > .002) c += sacred(p, T, still > .5 ? 1. : clamp(w.y * 1.35, 0., 1.)) * w.y; if (w.z > .002) c += flower(p, T) * w.z; if (w.w > .002) c += hyper(p, T) * w.w;
  c *= (.62 + .26 * lv.x + .2 * kick * exp(-length(p) * 1.6) + .12 * lv.z) * dose;
  float quiet = smoothstep(.15, .7, panel); c *= mix(1. - .45 * near_, .085, quiet);                                    // text stays readable
  vec3 trail = texture(loop_, uv + b * .006).rgb; c += trail * mix(.5, .12, quiet);
  float along = (px.x + px.y) / 210. + b.x * 1.5 - T * .16, shine = pow(.5 + .5 * sin(along * TAU * 2. + T * 1.3), 6.);    // oil on every edge
  c += (pal(along) * .55 + shine * .4) * edge * edge * (.55 + .45 * kick) * dose;
  if (focusA > .01) {                                                                                               // petals round what the pointer rests on
    vec2 q = px - focus.xy, k = abs(q) - focus.zw; float sd = length(max(k, 0.)) + min(max(k.x, k.y), 0.), a = atan(q.y, q.x), n = 24.;
    for (float i = 0.; i < 3.; i++) { float at = 9. + i * 11. + 5. * cos(n * a + i * 3.14159 + T * (1. - i)), d = sd - at * focusA; c += pal(i * .2 + a / TAU + T * .2) * (exp(-d * d / 1.6) * .8 + exp(-abs(d) / 5.) * .13) * focusA * (1. - .24 * i) * (1. - .6 * quiet); }
  }
  if (wave >= 0.) {                                                                                                   // the ripple that brings it in
    float r = length(px - full * .5), q = r - wave, a = atan(px.y - full.y * .5, px.x - full.x * .5), l = q + 26. + 15. * cos(18. * a + r * .012) * smoothstep(0., 260., r);
    for (float i = 0.; i < 5.; i++) { float d = l + i * 40.; c += pal(i * .17 + a / TAU + r * .0016) * (exp(-pow(d / (15. - i * 1.6), 2.)) * (1.25 - i * .2)); }
  }
  c = 1. - exp(-c * 1.35); float g = dot(c, vec3(.3, .59, .11)); c = max(vec3(0.), mix(vec3(g), c, 1.28));
  o = vec4(c + (h2(px + fract(time)) - .5) / 180., 1.);
}`;

  // ── drips: thick, glossy, off the bottom of every panel ──
  const DRIP_V = `#version 300 es
in vec2 p; in vec4 rect, box; in vec2 misc; uniform vec2 full; flat out vec4 R, B; flat out vec2 M; out vec2 Q;
void main() { Q = mix(vec2(rect.x - 2., rect.w - 7.), vec2(rect.z + 2., rect.w + misc.y * 1.45 + 8.), p); R = rect; B = box; M = misc; gl_Position = vec4(Q.x / full.x * 2. - 1., 1. - Q.y / full.y * 2., 0., 1.); }`;
  const DRIP_F = HEAD + `
flat in vec4 R, B; flat in vec2 M; in vec2 Q;
float smin(float a, float b, float k) { float h = clamp(.5 + .5 * (b - a) / k, 0., 1.); return mix(b, a, h) - k * h * (1. - h); }
float field(vec2 P) {
  float x = P.x - R.x, y = P.y - R.w, W = 23., d = y - 1.2 - 1.6 * noise(vec2(x * .06 + M.x, time * .3)), id = floor(x / W), wide = R.z - R.x;
  for (float k = -1.; k <= 1.; k++) {
    float n = id + k + M.x * 17., r1 = h1(n), r2 = h1(n + 31.7), r3 = h1(n + 77.1), cx = (id + k + .3 + .4 * r2) * W; if (r1 < .58 || cx < 7. || cx > wide - 7.) continue;
    float t = fract(time * (.045 + .06 * r3) + r2), L = M.y * (.35 + .65 * r3), grow = smoothstep(0., .68, t), gone = smoothstep(.68, .9, t);
    float len = L * grow * (1. - gone * .8), fat = 2.5 + 1.7 * r1, sway = sin(y * .05 + time * .8 + n) * 1.3;
    vec2 q = vec2(P.x - R.x - cx - sway, y); float stem = length(q - vec2(0., clamp(q.y, 0., len))) - mix(fat, fat * .52, clamp(q.y / max(len, 1.), 0., 1.));
    d = smin(d, stem, 7.); d = smin(d, length((q - vec2(0., len)) * vec2(1., .82)) - fat * (1.05 + .5 * grow) * (1. - gone * .5), 5.);
    if (gone > 0.) { float fall = t - .68; d = smin(d, length((q - vec2(0., L + fall * fall * 1500.)) * vec2(1., .74)) - fat * 1.3, 3.); }
  }
  return d;
}
void main() {
  if (Q.x < B.x || Q.y < B.y || Q.x > B.z || Q.y > B.w) discard; float d = field(Q); if (d > 7.) discard;
  float in_ = smoothstep(.7, -.7, d); vec2 n = vec2(field(Q + vec2(.8, 0.)) - field(Q - vec2(.8, 0.)), field(Q + vec2(0., .8)) - field(Q - vec2(0., .8))) / 1.6; float z = clamp(-d / 3.4, 0., 1.);
  vec3 N = normalize(vec3(n * (1. - z * .85), .25 + z)); float spec = pow(max(0., dot(N, normalize(vec3(-.45, -.62, .64)))), 26.), film = .5 * (1. - N.z);
  float y = Q.y - R.w; vec3 c = pal(Q.x / 340. + y / 150. - time * .11 + film * .9 + M.x * .1) * (.34 + .5 * film + .2 * lv.x) + jewel(film * 2. + time * .1) * .22 + spec * .95;
  float over = texture(map, Q / full).g * smoothstep(4., 12., y), a = in_ * mix(1., .34, over) * dose * smoothstep(M.y * 1.45 + 6., M.y * 1.1, y); vec3 glow = pal(Q.x / 340. - time * .11) * exp(-max(d, 0.) * .5) * .13 * (1. - in_) * dose * (1. - over);
  o = vec4(c * a + glow, a);
}`;

  function start() {
    if (gl) return true; cv = document.getElementById("trip-glass"); gl = cv.getContext("webgl2", { alpha: false, antialias: false, depth: false, powerPreference: "high-performance" }); if (!gl) return false;
    const make = (vert, frag, names) => {
      const p = gl.createProgram(); for (const [k, src] of [[gl.VERTEX_SHADER, vert], [gl.FRAGMENT_SHADER, frag]]) { const s = gl.createShader(k); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); gl.attachShader(p, s); }
      names.forEach((n, i) => gl.bindAttribLocation(p, i, n)); gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw new Error(gl.getProgramInfoLog(p));
      const u = {}, n = gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); for (let i = 0; i < n; i++) { const a = gl.getActiveUniform(p, i); u[a.name] = gl.getUniformLocation(p, a.name); } gl.useProgram(p); gl.uniform1i(u.map ?? null, 0); gl.uniform1i(u.prev ?? null, 1); gl.uniform1i(u.loop_ ?? null, 1); return { p, u };
    };
    try { P = { loop: make(VERT, LOOP, ["p"]), view: make(VERT, VIEW, ["p"]), drip: make(DRIP_V, DRIP_F, ["p", "rect", "box", "misc"]) }; } catch (e) { console.error(e); gl = null; return false; }
    cover = gl.createBuffer(); drips = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, cover); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    float_ = gl.getExtension("EXT_color_buffer_float") ? gl.RGBA16F : null; map = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, map); clamp(gl.LINEAR_MIPMAP_LINEAR); fb = [];
    cv.addEventListener("webglcontextlost", (e) => { e.preventDefault(); gl = null; cancelAnimationFrame(raf); raf = 0; }, { once: true }); cv.addEventListener("webglcontextrestored", () => { if (on) run(); }, { once: true }); return true;
  }
  const clamp = (min) => { for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, min], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v); };
  function loops(w, h) {  // the two pictures that feed each other
    for (const f of fb) { gl.deleteTexture(f.t); gl.deleteFramebuffer(f.f); }
    fb = [0, 1].map(() => { const t = gl.createTexture(), f = gl.createFramebuffer(); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, float_ || gl.RGBA, w, h, 0, gl.RGBA, float_ ? gl.HALF_FLOAT : gl.UNSIGNED_BYTE, null); clamp(gl.LINEAR); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); gl.clearColor(0, 0, 0, 1); gl.clear(gl.COLOR_BUFFER_BIT); return { t, f, w, h }; }); gl.bindFramebuffer(gl.FRAMEBUFFER, null);
  }

  // ── the four scenes, one melting into the next ──
  const STAY = 17, MELT = 5, ORDER = [2, 1, 3, 0];  // chrysanthemum, sacred geometry, hyperbolic, form constants
  function weights(t) {
    const w = [0, 0, 0, 0], n = t / STAY, i = Math.floor(n), k = (n - i) * STAY, x = Math.max(0, (k - (STAY - MELT)) / MELT), s = x * x * (3 - 2 * x); w[ORDER[i % 4]] = 1 - s; w[ORDER[(i + 1) % 4]] += s; return w;
  }

  /** What it hears: the computer's sound, or else the song's own beat. */
  function listen(want) {
    if (!want) { if (sock) sock.close(); sock = null; return; } if (sock || calm.matches) return;
    try { const s = sock = new WebSocket(`ws://${location.host}/api/v1/levels?token=${encodeURIComponent(TOKEN)}`); s.binaryType = "arraybuffer"; s.onclose = () => { if (sock === s) sock = null; };
      s.onmessage = (m) => { if (typeof m.data === "string") return; const b = new Uint8Array(m.data), mean = (i, n) => { let v = 0; for (let k = i; k < i + n; k++) v += b[k]; return v / n / 255; }; aim[0] = mean(0, 3); aim[1] = mean(4, 5); aim[2] = mean(11, 4); if (b[16]) heard = performance.now(); if (b[17]) kick = Math.max(kick, .9); }; } catch { /* it moves by itself then */ }
  }
  function hear(now, dt) {
    if (now - heard > 1500) { const live = typeof playing !== "undefined" && playing, n = live ? now / 60000 * (+$("#bpm").value || 120) : 0, i = Math.floor(n); if (live && i !== beatWas) { beatWas = i; kick = Math.max(kick, .7); } aim[0] = live ? .3 : .16 + .1 * Math.sin(now / 1700); aim[1] = live ? .25 : .12; aim[2] = live ? .2 : .1; }
    for (let i = 0; i < 3; i++) { const d = aim[i] - lv[i]; lv[i] += d * Math.min(1, dt * (d > 0 ? 14 : 4)); } kick *= Math.exp(-dt * 4.2);
  }

  function draw(now = performance.now()) {
    if (!gl) return; const dt = Math.min(.1, Math.max(0, (now - last) / 1000)); last = now; hear(now, dt); clock += dt * (1 + kick * .5 + lv[0] * .35);
    const T = calm.matches ? 24 : 20 + clock, W = innerWidth, H = innerHeight, d = Math.min(devicePixelRatio || 1, 1.25) * scale, w = Math.round(W * d), h = Math.round(H * d), grown = calm.matches ? 1 : Math.min(1, (now - born) / 3200), dose = .35 + .65 * grown * grown * (3 - 2 * grown);
    if (cv.width !== w || cv.height !== h) { cv.width = w; cv.height = h; } if (!fb.length || fb[0].w !== Math.round(W * .5) || fb[0].h !== Math.round(H * .5)) loops(Math.round(W * .5), Math.round(H * .5));
    gl.activeTexture(gl.TEXTURE0); gl.bindTexture(gl.TEXTURE_2D, map); if (CRT.look(now) || !map.full) { gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, CRT.pad); gl.generateMipmap(gl.TEXTURE_2D); map.full = true; }
    const hot = CRT.lit.filter(([r, , , hover]) => hover && r.width < W * .6 && r.height < H * .5).pop(), ease = Math.min(1, dt * 7); focus.a += ((hot ? 1 : 0) - focus.a) * ease; if (hot) { const r = hot[0], f = focus.a < .05 ? 1 : ease; focus.x += (r.left + r.width / 2 - focus.x) * f; focus.y += (r.top + r.height / 2 - focus.y) * f; focus.w += (r.width / 2 - focus.w) * f; focus.h += (r.height / 2 - focus.h) * f; }
    const cx = W / 2 + (at.x - W / 2) * .06 + Math.sin(T * .13) * W * .02, cy = H / 2 + (at.y - H / 2) * .06 + Math.cos(T * .17) * H * .02;
    const all = ({ p, u }, sw, sh) => { gl.useProgram(p); gl.uniform2f(u.full ?? null, W, H); gl.uniform2f(u.size ?? null, sw, sh); gl.uniform1f(u.time ?? null, T); gl.uniform1f(u.kick ?? null, kick); gl.uniform1f(u.dose ?? null, dose); gl.uniform3f(u.lv ?? null, ...lv); gl.uniform2f(u.ctr ?? null, cx, cy); return u; };
    const plain = () => { gl.bindBuffer(gl.ARRAY_BUFFER, cover); gl.enableVertexAttribArray(0); for (const i of [1, 2, 3]) gl.disableVertexAttribArray(i); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0); };
    gl.disable(gl.BLEND); plain(); const a = fb[turn], b = fb[turn = 1 - turn]; gl.bindFramebuffer(gl.FRAMEBUFFER, b.f); gl.viewport(0, 0, b.w, b.h); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, a.t);
    let u = all(P.loop, b.w, b.h); gl.uniform4f(u.mouse, at.px || at.x, at.py || at.y, at.x, at.y); at.px = at.x; at.py = at.y; gl.drawArrays(gl.TRIANGLES, 0, 3);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, w, h); gl.bindTexture(gl.TEXTURE_2D, b.t);
    u = all(P.view, w, h); gl.uniform4f(u.w, ...weights(calm.matches ? 0 : clock)); gl.uniform4f(u.focus, focus.x, focus.y, focus.w, focus.h); gl.uniform1f(u.focusA, focus.a); gl.uniform1f(u.wave, wave); gl.uniform1f(u.still, calm.matches ? 1 : 0); gl.drawArrays(gl.TRIANGLES, 0, 3);
    const some = CRT.lit.filter(([r]) => r.width > 34 && r.height > 13 && r.bottom < H - 6).slice(0, 90); if (!some.length) return;
    const data = new Float32Array(some.length * 72); let n = 0; for (const [r, x, k] of some) for (const [px, py] of [[0, 0], [1, 0], [0, 1], [0, 1], [1, 0], [1, 1]]) { data.set([px, py, r.left, r.top, r.right, r.bottom, x ? x.left : 0, x ? x.top : 0, x ? x.right : W, x ? x.bottom : H, k.seed, Math.max(16, Math.min(82, 14 + r.height * .5 + r.width * .05))], n); n += 12; }
    all(P.drip, w, h); gl.enable(gl.BLEND); gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA); gl.bindBuffer(gl.ARRAY_BUFFER, drips); gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW); [[2, 0], [4, 8], [4, 24], [2, 40]].forEach(([c, o], i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, c, gl.FLOAT, false, 48, o); }); gl.drawArrays(gl.TRIANGLES, 0, some.length * 6);
  }

  // ── the interface itself breathes: a slow, smooth bend of everything on screen ──
  const wide = 256; let bent = 0;
  function bender() {
    if (document.getElementById("trip-bend")) return; const c = document.createElement("canvas"); c.width = c.height = wide; const g = c.getContext("2d"), im = g.createImageData(wide, wide);
    for (let y = 0; y < wide; y++) for (let x = 0; x < wide; x++) { const u = x / wide * Math.PI * 2, v = y / wide * Math.PI * 2, i = (y * wide + x) * 4; im.data[i] = 128 + 58 * Math.sin(2 * v + 1.3 * Math.sin(u)) + 42 * Math.sin(3 * v - 2 * u + 1); im.data[i + 1] = 128 + 58 * Math.sin(2 * u + 1.1 * Math.sin(v + 2)) + 42 * Math.sin(3 * u + 2 * v + 4); im.data[i + 2] = 128; im.data[i + 3] = 255; } g.putImageData(im, 0, 0);
    const box = document.createElement("div"); box.innerHTML = `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><filter id="trip-bend" x="0" y="0" width="100%" height="100%" color-interpolation-filters="sRGB"><feImage href="${c.toDataURL()}" x="0" y="0" width="100%" height="100%" preserveAspectRatio="none" result="m"/><feDisplacementMap in="SourceGraphic" in2="m" scale="0" xChannelSelector="R" yChannelSelector="G"/></filter></svg>`; document.body.append(box.firstChild);
  }
  function breathe(now) { if (now - bent < 60) return; bent = now; const d = document.querySelector("#trip-bend feDisplacementMap"); if (d) d.setAttribute("scale", (Math.sin(now / 2600) * 9 + Math.sin(now / 1430) * 4 + kick * 6).toFixed(2)); }

  function frame(now) {
    raf = on ? requestAnimationFrame(frame) : 0; if (now - last < 1000 / FPS - 3) return; const gap = now - last; draw(now); breathe(now);
    // a slower computer gets a coarser picture, not a jerky one
    if (gap < 400 && wave < 0) { slow += gap > 48 ? 1 : -.35; slow = Math.max(-40, slow); if (slow > 24 && scale > .45) { scale = Math.max(.45, scale * .8); slow = 0; } }
  }
  function run() { if (!start()) return false; cancelAnimationFrame(raf); last = performance.now() - 16; draw(); if (!calm.matches) raf = requestAnimationFrame(frame); return true; }
  addEventListener("pointermove", (e) => { at.x = e.clientX; at.y = e.clientY; }, { passive: true });
  document.addEventListener("visibilitychange", () => { if (!on) return; if (document.hidden) { cancelAnimationFrame(raf); raf = 0; listen(false); } else { run(); listen(true); } });

  return {
    ready: start, draw, set wave(v) { wave = v; }, get running() { return !!raf; },
    set(want) { on = want; document.body.classList.toggle("trip", want); if (want) { if (!calm.matches) bender(); born = performance.now(); clock = 0; slow = 0; if (gl) map.full = false; for (const f of fb) { gl.bindFramebuffer(gl.FRAMEBUFFER, f.f); gl.clear(gl.COLOR_BUFFER_BIT); } if (gl) gl.bindFramebuffer(gl.FRAMEBUFFER, null); run(); listen(true); } else { cancelAnimationFrame(raf); raf = 0; listen(false); } },
    /** For checks: jump to a moment, and see how it runs. */
    skip(s) { clock = s; born = -1e5; }, get scale() { return scale; },
  };
})();
