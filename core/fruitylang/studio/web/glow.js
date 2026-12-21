// The light behind the song screen: the song's own artwork, turned to liquid and moved by the
// music. The bass swells it, every kick sends a ring out of the video, the highs make it glint.
// The numbers come from /levels (how loud the computer's sound is, band by band); where that
// can't be measured, the kicks of the parts on the lanes move it instead.
// It is drawn at 320 x 180 and scaled up, 30 times a second, so it stays out of FL's way.
"use strict";

const GLOW = { gl: null, on: false, raf: 0, at: 0, was: 0, w: new Float32Array(16), aim: new Float32Array(16), kick: 0, rings: [], mix: 0, side: 0, vid: "", tint: [[1, .54, .24], [1, .54, .24]], sock: null, heard: 0, step: -1 };
const GLOW_VERT = `#version 300 es
in vec2 p; out vec2 v; void main() { v = p * vec2(.5, -.5) + .5; gl_Position = vec4(p, 0., 1.); }`;
const GLOW_FRAG = `#version 300 es
precision highp float;
uniform vec2 R; uniform float T, M, K, DIM; uniform vec3 C; uniform vec4 S; uniform float W[16]; uniform vec3 N[4]; uniform sampler2D A, B; in vec2 v; out vec4 o;
float h(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float n(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3. - 2. * f); return mix(mix(h(i), h(i + vec2(1, 0)), f.x), mix(h(i + vec2(0, 1)), h(i + 1.), f.x), f.y); }
float band(float x) { x = clamp(x, 0., .999) * 15.; int i = int(x); return mix(W[i], W[i + 1], smoothstep(0., 1., fract(x))); }
void main() {
  float lo = (W[0] + W[1] + W[2]) / 3., hi = (W[11] + W[12] + W[13]) / 3.; vec2 a = vec2(R.x / R.y, 1.), u = v;
  vec2 q = vec2(n(v * 2.1 * a + T * .06), n(v * 2.1 * a + 7.3 - T * .05)) - .5; vec2 r = vec2(n(v * 3. * a + q * 2.6 + T * .08), n(v * 3. * a + q * 2.6 + 9.2 - T * .07)) - .5;
  u += (q * .3 + r * .2) * (.8 + lo * 1.3); float ring = 0.;
  for (int i = 0; i < 4; i++) { vec2 d = (v - N[i].xy) * a; float l = length(d), g = N[i].z, e = exp(-pow((l - g * 1.1) * 6., 2.)) * exp(-g * 2.6); u -= d / (l + .05) / a * e * .13; ring += e; }
  u = (u - .5) * (.84 - lo * .1) + .5; vec3 c = mix(texture(A, u).rgb, texture(B, u).rgb, M); c = max(vec3(0.), mix(vec3(dot(c, vec3(.3, .59, .11))), c, 1.7 + hi * .6));
  float x = v.x + q.x * .3, w = band(x), y = 1. - v.y + r.y * .16, sail = smoothstep(w * .75 + .04, 0., y) * w + exp(-pow((y - w * .62 - .05) * 9., 2.)) * w * .7;
  vec2 b = (abs(v - S.xy) - S.zw) * a; float halo = exp(-length(max(b, 0.)) * 5.) * (.1 + K * .75);
  c = c * (.34 + lo * .5 + K * .22 + ring * .5) + C * (sail * .34 + halo * .5 + ring * .16) + vec3(1.) * hi * hi * smoothstep(.8, 1., n(v * 26. * a + T * 1.5)) * .16;
  c *= mix(.62, 1., smoothstep(.05, .75, v.x)) * DIM; o = vec4(c + (h(v * R + fract(T)) - .5) / 90., 1.);
}`;

function glowStart() {
  const cv = $("#ref-bg canvas"), gl = cv.getContext("webgl2", { alpha: false, antialias: false, depth: false, powerPreference: "low-power" }); if (!gl) return false;
  const make = (kind, src) => { const s = gl.createShader(kind); gl.shaderSource(s, src); gl.compileShader(s); if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(s)); return s; }, prog = gl.createProgram();
  gl.attachShader(prog, make(gl.VERTEX_SHADER, GLOW_VERT)); gl.attachShader(prog, make(gl.FRAGMENT_SHADER, GLOW_FRAG)); gl.linkProgram(prog); gl.useProgram(prog);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer()); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW); const p = gl.getAttribLocation(prog, "p"); gl.enableVertexAttribArray(p); gl.vertexAttribPointer(p, 2, gl.FLOAT, false, 0, 0);
  GLOW.tex = [0, 1].map(i => { const t = gl.createTexture(); gl.activeTexture(gl.TEXTURE0 + i); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([46, 24, 8, 255])); for (const [k, v] of [["MIN_FILTER", "LINEAR"], ["MAG_FILTER", "LINEAR"], ["WRAP_S", "MIRRORED_REPEAT"], ["WRAP_T", "MIRRORED_REPEAT"]]) gl.texParameteri(gl.TEXTURE_2D, gl["TEXTURE_" + k], gl[v]); return t; });
  GLOW.at_ = (name) => gl.getUniformLocation(prog, name); gl.uniform1i(GLOW.at_("A"), 0); gl.uniform1i(GLOW.at_("B"), 1); gl.uniform2f(GLOW.at_("R"), cv.width, cv.height); GLOW.gl = gl;
  cv.addEventListener("webglcontextlost", (e) => { e.preventDefault(); GLOW.gl = null; }); return true;
}
/** Another song: its artwork is blurred on a thumbnail and fades in over the last one. */
function glowArt(vid) {
  if (GLOW.vid === (vid || "")) return; GLOW.vid = vid || ""; if (!vid) return;
  const im = new Image(); im.crossOrigin = "anonymous"; im.onload = () => {
    if (GLOW.vid !== vid || (!GLOW.gl && !glowStart())) return; const small = el("canvas"), g = small.getContext("2d", { willReadFrequently: true }), gl = GLOW.gl; small.width = 64; small.height = 36; g.filter = "blur(3px)"; g.drawImage(im, -6, -4, 76, 44);
    const side = GLOW.side = 1 - GLOW.side, px = g.getImageData(0, 0, 64, 36).data; let best = 0, sum = [0, 0, 0];
    for (let i = 0; i < px.length; i += 16) { const [r, gr, b] = [px[i], px[i + 1], px[i + 2]], s = (Math.max(r, gr, b) - Math.min(r, gr, b)) ** 2; sum = [sum[0] + r * s, sum[1] + gr * s, sum[2] + b * s]; best += s; }
    const top = Math.max(...sum, 1); GLOW.tint[side] = best > 6e5 ? sum.map(v => .12 + .88 * v / top) : [1, .54, .24];
    gl.activeTexture(gl.TEXTURE0 + side); gl.bindTexture(gl.TEXTURE_2D, GLOW.tex[side]); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, small); if (still.matches) glowFrame(performance.now(), true);
  }; im.src = `https://i.ytimg.com/vi/${vid}/mqdefault.jpg`;
}
/** Runs only while the song screen is in sight. */
function glowRun(on) {
  GLOW.on = on; if (!on) { if (GLOW.sock) GLOW.sock.close(); GLOW.sock = null; cancelAnimationFrame(GLOW.raf); GLOW.raf = 0; return; }
  if (!GLOW.gl) try { glowStart(); } catch (e) { console.warn(e); } if (!GLOW.gl) return;
  if (!GLOW.sock && !still.matches) {
    const s = GLOW.sock = new WebSocket(`ws://${location.host}/api/v1/levels?token=${encodeURIComponent(TOKEN)}`); s.binaryType = "arraybuffer";
    s.onmessage = (m) => { if (typeof m.data === "string") return; const b = new Uint8Array(m.data); for (let i = 0; i < 16; i++) GLOW.aim[i] = b[i] / 255; if (b[16]) GLOW.heard = performance.now(); if (b[17]) glowKick(1); }; s.onclose = () => { if (GLOW.sock === s) GLOW.sock = null; };
  }
  if (!GLOW.raf) GLOW.raf = requestAnimationFrame(glowFrame);
}
function glowKick(v) { GLOW.kick = Math.max(GLOW.kick, v); GLOW.rings.push(performance.now()); if (GLOW.rings.length > 4) GLOW.rings.shift(); }
function glowFrame(now, once) {
  if (!once) { GLOW.raf = GLOW.on ? requestAnimationFrame(glowFrame) : 0; if (still.matches && GLOW.was || document.hidden || now - GLOW.at < 31) return; } const gl = GLOW.gl; if (!gl) return;
  const dt = Math.min(.1, (now - GLOW.at) / 1000); GLOW.at = GLOW.was = now; const deaf = now - GLOW.heard > 1500;
  if (deaf) {  // nothing measured: the drums on the lanes keep time
    GLOW.aim.fill(0); const pos = REF.pv ? refPos(now) : -1, i = Math.floor(pos); if (pos >= 0 && i !== GLOW.step) { GLOW.step = i; const d = REF.pv.parts.find(p => p.part === "drums"); if (d && d.notes.some(x => x[2] === 36 && Math.floor(x[0]) === i)) glowKick(.8); }
    if (pos >= 0) for (let b = 0; b < 16; b++) GLOW.aim[b] = .3 + .22 * Math.sin(now / 700 + b * .8) + GLOW.kick * (b < 4 ? .5 : .12);
  }
  for (let i = 0; i < 16; i++) { const d = GLOW.aim[i] - GLOW.w[i]; GLOW.w[i] += d * Math.min(1, dt * (d > 0 ? 20 : 6)); } GLOW.kick *= Math.exp(-dt * 6); GLOW.mix += (GLOW.side - GLOW.mix) * (once ? 1 : Math.min(1, dt * 2.4));
  const cv = gl.canvas, W = innerWidth, H = cv.parentElement.offsetHeight || 1, slot = $("#ref-slot"), song = REF.mode === "song" && slot.offsetWidth; let s = [.5, -.4, .1, .05];
  if (song) { const v = $("#ref-video"), at = REF.vid === "up" ? v.getBoundingClientRect() : slot.getBoundingClientRect(); s = [(at.left + at.width / 2) / (cv.parentElement.offsetWidth || W), (at.top - 56 + at.height / 2) / H, at.width / 2 / W, at.height / 2 / H]; }
  const rings = new Float32Array(12).fill(9); GLOW.rings.forEach((t, i) => rings.set([s[0], s[1], (now - t) / 1000], i * 3)); const c = GLOW.tint[0].map((v, i) => v + (GLOW.tint[1][i] - v) * GLOW.mix), set = GLOW.at_;
  gl.viewport(0, 0, cv.width, cv.height); gl.uniform1f(set("T"), now / 1000 % 4000); gl.uniform1f(set("M"), GLOW.mix); gl.uniform1f(set("K"), GLOW.kick); gl.uniform1f(set("DIM"), song ? 1 : .5); gl.uniform3f(set("C"), ...c); gl.uniform4f(set("S"), ...s); gl.uniform1fv(set("W"), GLOW.w); gl.uniform3fv(set("N"), rings); gl.drawArrays(gl.TRIANGLES, 0, 3);
}
document.addEventListener("visibilitychange", () => { if (document.hidden) glowRun(false); else if (REF.open) glowRun(true); });
