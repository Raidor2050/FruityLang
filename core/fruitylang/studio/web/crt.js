// CRT mode: the whole interface turns into a green phosphor tube of small falling code.
//
// The real interface stays underneath, live and clickable. One WebGL canvas lies over it with the
// "hard-light" blend: dark parts of the canvas dim what is below, bright parts add light. So the
// glyphs show up wherever the interface is lit, and its shapes are drawn out of code. A second
// layer turns every colour green. A second pass draws each panel's outline out of the same rain:
// drops land on its top edge and spread, run down its sides and drip off the bottom. A panel that
// appears or moves draws itself anew. Switching on ripples out from the middle; switching off
// collapses to a dot, leaves black, and the plain interface flickers in.
//
// The button goes round: plain, CRT, psychedelic (trip.js), CRT again, plain. Each step in ripples
// out from the middle; only the last one is the tube switching off.
"use strict";

const CRT = (() => {
  const GLYPHS = "アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワン0123456789ｦｲｸﾓ<>=*+:;|";
  const COLS = 16, ROWS = 6, FPS = 30;
  const calm = matchMedia("(prefers-reduced-motion: reduce)");
  let gl = null, canvas, prog, edges, quads, cover, U = {}, E = {}, on = false, raf = 0, last = 0, t0 = 0, wave = -1, glow = 0, switching = false, mode = "", second = false;

  const VERT = "attribute vec2 p; void main() { gl_Position = vec4(p, 0., 1.); }";
  const FRAG = `
precision highp float;
uniform vec2 size; uniform float time, dpr, wave, glow; uniform sampler2D atlas, shape;
float hash(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
float hash2(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
// one sheet of rain: x = glyph coverage with its trail, y = the bright leading glyph
vec2 rain(vec2 px, float w, float seed) {
  vec2 cell = vec2(w, w * 1.45), id = floor(px / cell), f = fract(px / cell);
  float r = hash(id.x + seed), speed = 7. + 15. * r, len = 14. + 26. * hash(id.x * 1.7 + seed);
  float gap = len + 8. + 40. * hash(id.x * 3.1 + seed);
  float d = mod(time * speed + r * 400. - id.y, gap);        // rows behind the leading glyph
  float trail = d < len ? pow(1. - d / len, 1.35) : 0.;
  float swap = floor(time * (1.2 + 5. * hash2(id + seed)) + hash2(id) * 9.);
  float g = floor(hash2(id + swap * .37 + seed) * 96.);
  vec2 uv = (vec2(mod(g, 16.), floor(g / 16.)) + vec2(.06, .04) + f * vec2(.88, .92)) / vec2(16., 6.);
  float ink = texture2D(atlas, uv).a;
  return vec2(ink * trail, ink * (d < 1. ? 1. : 0.));
}
void main() {
  vec2 px = gl_FragCoord.xy / dpr, full = size / dpr; px.y = full.y - px.y;
  vec2 c = px / full * 2. - 1.;                              // curved glass
  vec2 b = c * (1. + dot(c.yx, c.yx) * vec2(.012, .016)), q = (b * .5 + .5) * full;
  vec2 edge = full * .5 - abs(q - full * .5) - vec2(3.);     // rounded, curved screen edge
  float corner = 26., e = min(min(edge.x, edge.y), corner - length(max(corner - edge, 0.)));
  float inside = smoothstep(-.6, 1.6, e);
  vec2 a = rain(q, 8., 3.), far = rain(q + vec2(3., 0.), 6., 41.);
  float ink = max(a.x, far.x * .5), head = max(a.y, far.y * .4);
  float idle = texture2D(atlas, (vec2(mod(floor(hash2(floor(q / vec2(8., 11.6)) + 7.) * 96.), 16.),
    floor(hash2(floor(q / vec2(8., 11.6)) + 7.) * 6.)) + fract(q / vec2(8., 11.6))) / vec2(16., 6.)).a;
  vec2 s = texture2D(shape, px / full).rg;                   // r = outlines, g = panels with text
  float line0 = clamp(s.r * 1.25, 0., 1.), calm = s.g;
  float v = mix(.30 + .19 * idle + .42 * ink, .515 + .06 * idle + .05 * ink, calm);
  v += head * mix(.34, .05, calm);                           // below .5 dims, above adds light
  v += line0 * (.05 + .16 * idle + .25 * ink);               // a faint bed for the flowing outlines
  if (wave >= 0.) {                                          // the ripple's burning front
    float r = length(px - full * .5), w = r - wave;
    float front = exp(-pow((w + 26.) / 30., 2.)), echo = exp(-pow((w + 120.) / 22., 2.)) * .5
      + exp(-pow((w + 200.) / 18., 2.)) * .28;
    v += (front * (.25 + .75 * idle) + echo * idle) * .9;
  }
  float line = .86 + .14 * cos(q.y * 2.0944);                // scanlines, 3 px apart
  float roll = .035 * smoothstep(.0, .5, 1. - abs(fract(q.y / full.y * .6 - time * .11) * 2. - 1.));
  float hum = 1. + .012 * sin(time * 61.) + .02 * (hash(floor(time * 24.)) - .5);
  float vig = (1. - .50 * pow(dot(c * .74, c * .74), 2.)) * mix(.6, 1., smoothstep(-2., 40., e));
  float slot = mod(floor(gl_FragCoord.x / dpr), 3.);         // the tube's stripe mask
  vec3 mask = vec3(slot < 1. ? 1.05 : .95, slot == 1. ? 1.06 : .97, slot > 1. ? 1.05 : .95);
  v = (v * line + roll) * hum * vig + glow;
  float shine = smoothstep(.55, 0., length((c - vec2(-.55, -.8)) * vec2(.7, 1.6))) * .035;
  vec3 col = vec3(v * .82, v * 1.04, v * .86) * mask;
  col += vec3(head * .12) + shine;
  gl_FragColor = vec4(col * inside, 1.);
}`;

  // one quad per panel: p = corner, rect and box in px, misc = radius, seed, seconds since it moved, hover
  const EDGE_V = `
attribute vec2 p; attribute vec4 rect, box, misc; uniform vec2 full; varying vec4 R, M, B; varying vec2 P;
void main() { P = mix(rect.xy - vec2(12.), rect.zw + vec2(12., 64.), p); R = rect; M = misc; B = box;
  gl_Position = vec4(P.x / full.x * 2. - 1., 1. - P.y / full.y * 2., 0., 1.); }`;
  const EDGE_F = `
precision highp float;
uniform vec2 full; uniform float time; uniform sampler2D atlas, shape; varying vec4 R, M, B; varying vec2 P;
float hash(float n) { return fract(sin(n * 91.3458) * 47453.5453); }
float hash2(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }
void main() {
  if (P.x < B.x || P.y < B.y || P.x > B.z || P.y > B.w) discard;
  vec2 mid = (R.xy + R.zw) * .5, half_ = (R.zw - R.xy) * .5, q = abs(P - mid) - half_ + M.x;
  float sd = length(max(q, 0.)) + min(max(q.x, q.y), 0.) - M.x, under = P.y - R.w;
  if (abs(sd) > 11. && under < 0.) discard;
  vec2 cell = vec2(8., 11.6), id = floor(P / cell), f = fract(P / cell), map = texture2D(shape, P / full).rg;
  float g = floor(hash2(id + floor(time * (2. + 6. * hash2(id))) * .37) * 96.);
  float ink = texture2D(atlas, (vec2(mod(g, 16.), floor(g / 16.)) + f) / vec2(16., 6.)).a;
  // how far round the outline this point is, from the middle of the top, down either side
  float dt = P.y - R.y, db = R.w - P.y, dl = half_.x - abs(P.x - mid.x), s, top = 0.;
  if (dt < db && dt <= dl) { s = abs(P.x - mid.x); top = 1.; } else if (dl <= db) s = half_.x + dt; else s = half_.x + half_.y * 2. + dl;
  float hit = 0.;
  if (top > .5) for (float k = -6.; k <= 6.; k += 1.) {     // the same columns that fall behind: where they land
    float c = id.x + k, r = hash(c + 3.), speed = 7. + 15. * r, gap = 22. + 26. * hash(c * 1.7 + 3.) + 40. * hash(c * 3.1 + 3.);
    float age = mod(time * speed + r * 400. - floor(R.y / cell.y), gap) / speed, dx = abs(P.x - (c + .5) * 8.);
    hit += exp(-pow((dx - age * 64.) / 6., 2.)) * exp(-age * 2.6) + exp(-dx * dx / 30.) * exp(-age * 4.);
  }
  float m = s / cell.y, side = P.x < mid.x ? 0. : 7.3, flow = 0., head = 0.;
  for (float k = 0.; k < 2.; k += 1.) {                      // streams running round to the bottom
    float gap = 15. + 13. * hash(M.y + k + side), d = mod(time * (9. + 5. * k) - m + M.y * 31. + side, gap);
    flow += d < 9. ? pow(1. - d / 9., 1.4) : 0.; head += d < 1. ? 1. : 0.;
  }
  float front = M.z * 900., born = M.z < 4. ? exp(-pow((s - front) / 34., 2.)) : 0., drawn = smoothstep(front + 6., front - 20., s);
  float e = .16 + hit * .95 + flow * mix(.75, .3, top) + M.w * .4, edge = exp(-sd * sd / 7.), halo = exp(-abs(sd) / 4.5);
  float v = (edge * (.10 + .42 * e * (.35 + .9 * ink)) + halo * ink * e * .26) * drawn + (edge + halo * ink) * born * .8 + edge * head * .22 * drawn;
  v *= smoothstep(.02, .35, map.r);                          // hidden where another panel covers it
  if (under > 0. && abs(P.x - mid.x) < half_.x - M.x * .5) {   // drips
    float c = hash(id.x * 1.31 + M.y), y = mod(time * (26. + 40. * c) + c * 700., 230.), back = y - under;
    if (c > .62) v += ink * (back > 0. ? exp(-back / 16.) : exp(-back * back / 12.)) * (1. - under / 64.) * .55 * (1. - map.g);
  }
  vec2 c = P / full * 2. - 1.; v *= 1. - .5 * pow(dot(c * .74, c * .74), 2.);
  gl_FragColor = vec4(v * .78, v, v * .84, 1.);
}`;

  function atlas() {
    const s = 32, a = document.createElement("canvas"); a.width = s * COLS; a.height = s * ROWS;
    const x = a.getContext("2d"); x.font = `600 ${s * 0.86}px "MS Gothic", "Yu Gothic", Consolas, monospace`; x.textAlign = "center"; x.textBaseline = "middle"; x.fillStyle = "#fff";
    for (let i = 0; i < COLS * ROWS; i++) {
      x.save(); x.translate((i % COLS + 0.5) * s, (Math.floor(i / COLS) + 0.54) * s); if (i % 3 !== 1) x.scale(-1, 1);
      x.fillText(GLYPHS[(i * 7) % GLYPHS.length], 0, 0); x.restore();
    }
    return a;
  }

  function start() {
    if (gl) return true;
    canvas = document.getElementById("crt-glass");
    gl = canvas.getContext("webgl", { alpha: false, antialias: false, powerPreference: "low-power", preserveDrawingBuffer: false });
    if (!gl) return false;
    const program = (vert, frag, names) => {
      const p = gl.createProgram();
      for (const [type, src] of [[gl.VERTEX_SHADER, vert], [gl.FRAGMENT_SHADER, frag]]) {
        const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s);
        if (!gl.getShaderParameter(s, gl.COMPILE_STATUS)) { console.error(gl.getShaderInfoLog(s)); return null; }
        gl.attachShader(p, s);
      }
      names.forEach((n, i) => gl.bindAttribLocation(p, i, n)); gl.linkProgram(p); return p;
    };
    prog = program(VERT, FRAG, ["p"]); edges = program(EDGE_V, EDGE_F, ["p", "rect", "box", "misc"]);
    if (!prog || !edges) { gl = null; return false; }
    for (const n of ["full", "time", "atlas", "shape"]) E[n] = gl.getUniformLocation(edges, n);
    gl.useProgram(edges); gl.uniform1i(E.atlas, 0); gl.uniform1i(E.shape, 1); gl.useProgram(prog);
    quads = gl.createBuffer(); cover = gl.createBuffer(); gl.blendFunc(gl.ONE, gl.ONE);
    gl.bindBuffer(gl.ARRAY_BUFFER, cover); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture()); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, atlas());
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    for (const n of ["size", "time", "dpr", "wave", "glow", "atlas", "shape"]) U[n] = gl.getUniformLocation(prog, n);
    canvas.addEventListener("webglcontextlost", (e) => { e.preventDefault(); gl = null; cancelAnimationFrame(raf); raf = 0; });
    canvas.addEventListener("webglcontextrestored", () => { if (on) run(); });
    gl.uniform1i(U.atlas, 0); gl.uniform1i(U.shape, 1); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    for (const [k, v] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, v);
    seen = ""; t0 = performance.now(); return true;
  }

  // The shapes of the interface, redrawn a few times a second when something moved: outlines in
  // red for the code to run along, filled panels in green so text inside them stays calm.
  const PANELS = ".pane, #ref-bar, #hum, #ref-find, #ref-slot, .ref-tile > i, .ref-go, #top, #strip, #browser, #views, .genre, .plug, #stage-pic, .strip, #ask, #panel, #pop, #menu, #switcher > button, .btn, #play, #stop, #metro, #key, .clip, .auto, .chip, .add-row, .upd, .mini-roll, .lane, .lane-head, .row, .bar-head, #rec-go, #rec-zone, .rc, .pk, .rl.armed, .rmx, #rec-metro, #side-toggle, .box, #deck, .dev, .dock, .dev-add, .pad, .try, .part, #span, .lt, .scan, #toast.show, #job.show, #kr-bar, .help-card";
  const HOLDERS = ["#stage", "#rack", "#strips", "#lib-list", "#plugins", "#rec-lanes", "#rec-mixer", "#patterns", "#pop"], BARE = new Set(["top", "strip", "browser"]), THIN = /^lane( |$)/, CALM = /lane-head|^row|bar-head/;
  let seen = "", shapeAt = 0, lit = [], known = new WeakMap(); const pad = document.createElement("canvas"), g = pad.getContext("2d", { alpha: false });
  const corners = new WeakMap(), corner = (e) => { const was = corners.get(e); if (was && was[0] === e.className) return was[1]; const c = parseFloat(getComputedStyle(e).borderTopLeftRadius) || 0; corners.set(e, [e.className, c]); return c; };
  /** Look at the interface again. True when its picture (`pad`) was drawn anew. */
  function look(now) {
    if (now - shapeAt < 30) return false; shapeAt = now;
    const clip = new Map(HOLDERS.map(s => [document.querySelector(s), null])), list = [];
    for (const k of clip.keys()) if (k) clip.set(k, k.getBoundingClientRect());
    const referring = document.body.classList.contains("referring");
    for (const e of document.querySelectorAll(PANELS)) {
      if (e.closest(".mix > #rec-lanes, #rec-under:not(.mix) > #rec-mixer")) continue;  // the one that is tucked away
      if (referring && !e.closest("#ref, #top, #strip, #boxes, #ref-bar")) continue;  // under the song screen
      const r = e.getBoundingClientRect(); if (r.width < 4 || r.height < 4) continue;
      let box = null; for (const [k, b] of clip) if (k && k !== e && k.contains(e)) { box = b; if (k.id !== "pop") break; }
      if (box && (r.right < box.left || r.left > box.right || r.bottom < box.top || r.top > box.bottom)) continue;
      list.push([e, r, box]);
    }
    const key = innerWidth + "|" + innerHeight + "|" + list.map(([, r]) => `${r.left | 0},${r.top | 0},${r.width | 0},${r.height | 0}`).join(";");
    lit = list.filter(([e]) => BARE.has(e.id) || !(THIN.test(e.className) || CALM.test(e.className))).map(([e, r, box]) => {
      let k = known.get(e); const at = e.dataset.id || e.id ? `${r.left | 0},${r.top | 0},${r.width | 0}` : "";
      if (!k) known.set(e, (k = { at, seed: Math.random() * 10, born: now + Math.min(500, r.top * .45), round: Math.min(corner(e), r.width / 2, r.height / 2) }));
      else if (k.at !== at && !BARE.has(e.id)) { if (now - k.born > 900) k.born = now - 60; k.at = at; }
      return [r, box, k, e.matches(":hover") ? 1 : 0];
    });
    if (key === seen) return false; seen = key;
    if (pad.width !== innerWidth || pad.height !== innerHeight) { pad.width = innerWidth; pad.height = innerHeight; }
    g.setTransform(1, 0, 0, 1, 0, 0); g.globalCompositeOperation = "source-over"; g.fillStyle = "#000"; g.fillRect(0, 0, pad.width, pad.height);
    for (const [e, r, box] of list) {
      const bare = BARE.has(e.id), thin = !bare && THIN.test(e.className), quiet = !bare && CALM.test(e.className), round = Math.min(corner(e), r.width / 2, r.height / 2);
      g.save(); if (box) { g.beginPath(); g.rect(box.left, box.top, box.width, box.height); g.clip(); }
      g.beginPath(); g.roundRect(r.left + .5, r.top + .5, r.width - 1, r.height - 1, round);
      if (!bare && !thin) { g.globalCompositeOperation = "source-over"; g.fillStyle = "#00d800"; g.fill(); }  // covers outlines below it
      else if (bare) { g.globalCompositeOperation = "lighter"; g.fillStyle = "#007800"; g.fill(); }
      if (quiet) { g.restore(); continue; }  // labels: calm, but no outline of their own
      g.globalCompositeOperation = "lighter"; g.strokeStyle = thin ? "#380000" : bare ? "#900000" : "#ff0000"; g.lineWidth = thin ? 2 : 3.5; g.stroke(); if (!thin) for (const [wide, ink] of [[7, "#4a0000"], [12, "#260000"]]) { g.lineWidth = wide; g.strokeStyle = ink; g.stroke(); } g.restore();  // the glow, in two wide strokes: a real blur on every panel held each frame up
    }
    return true;
  }

  function draw(now = performance.now()) {
    if (!gl) return; if (look(now)) { gl.activeTexture(gl.TEXTURE1); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, pad); }
    const dpr = Math.min(devicePixelRatio || 1, 1.5), w = Math.round(innerWidth * dpr), h = Math.round(innerHeight * dpr);
    if (canvas.width !== w || canvas.height !== h) { canvas.width = w; canvas.height = h; gl.viewport(0, 0, w, h); }
    gl.useProgram(prog); gl.disable(gl.BLEND); gl.bindBuffer(gl.ARRAY_BUFFER, cover); gl.enableVertexAttribArray(0); for (const i of [1, 2, 3]) gl.disableVertexAttribArray(i); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
    gl.uniform2f(U.size, w, h); gl.uniform1f(U.dpr, dpr); gl.uniform1f(U.wave, wave); gl.uniform1f(U.glow, glow);
    gl.uniform1f(U.time, calm.matches ? 40 : 40 + (now - t0) / 1000); gl.drawArrays(gl.TRIANGLES, 0, 3);
    if (!lit.length) return;
    const data = new Float32Array(lit.length * 84); let n = 0;
    for (const [r, b, k, hover] of lit) for (const [x, y] of [[0, 0], [1, 0], [0, 1], [0, 1], [1, 0], [1, 1]]) {
      data.set([x, y, r.left, r.top, r.right, r.bottom, b ? b.left : 0, b ? b.top : 0, b ? b.right : innerWidth, b ? b.bottom : innerHeight, k.round, k.seed, calm.matches ? 9 : Math.max(0, (now - k.born) / 1000), hover], n); n += 14;
    }
    gl.useProgram(edges); gl.enable(gl.BLEND); gl.bindBuffer(gl.ARRAY_BUFFER, quads); gl.bufferData(gl.ARRAY_BUFFER, data, gl.DYNAMIC_DRAW);
    [[2, 0], [4, 8], [4, 24], [4, 40]].forEach(([c, o], i) => { gl.enableVertexAttribArray(i); gl.vertexAttribPointer(i, c, gl.FLOAT, false, 56, o); });
    gl.uniform2f(E.full, innerWidth, innerHeight); gl.uniform1f(E.time, calm.matches ? 40 : 40 + (now - t0) / 1000); gl.drawArrays(gl.TRIANGLES, 0, lit.length * 6);
  }
  function frame(now) {
    raf = on ? requestAnimationFrame(frame) : 0;
    if (wave < 0 && now - last < 1000 / FPS - 2) return;  // 30 a second is plenty between switches
    last = now; draw(now);
  }
  function run() {
    if (!start()) return;
    cancelAnimationFrame(raf); draw(); if (!calm.matches) raf = requestAnimationFrame(frame);
  }
  /** `to`: "" (plain), "crt" or "trip". */
  function apply(to) {
    mode = to; on = to === "crt"; document.body.classList.toggle("crt", on); const b = document.getElementById("crt-toggle"); b.classList.toggle("on", !!to); b.classList.toggle("deep", to === "trip");
    known = new WeakMap(); seen = ""; shapeAt = 0; if (to !== "trip") TRIP.set(false); if (on) run(); else { cancelAnimationFrame(raf); raf = 0; } if (to === "trip") TRIP.set(true);
  }

  /** Follow the CSS ripple with the canvas's own burning front. */
  function follow(ms, from, to, ease) {
    const s = performance.now();
    return new Promise((done) => (function step() {
      const k = Math.min(1, (performance.now() - s) / ms); wave = TRIP.wave = from + (to - from) * ease(k); glow = 0;
      if (on && !raf) draw();
      if (k < 1) requestAnimationFrame(step); else { wave = TRIP.wave = -1; done(); }
    })());
  }

  async function set(want, animate = true) {
    if (want === mode || switching) return; if (want === "trip" && !TRIP.ready()) return toast("This computer can't show that one", true);
    second = mode === "trip" && want === "crt"; localStorage.crtMode = want ? "1" : "0";  // it opens in CRT at most
    if (!animate || calm.matches || document.hidden || !document.startViewTransition) return apply(want);
    switching = true; const root = document.documentElement, far = Math.hypot(innerWidth, innerHeight) / 2 + 260;
    root.style.setProperty("--far", far + "px"); root.classList.add(want ? "crt-in" : "crt-out"); if (want === "trip") root.classList.add("trip-in");
    try {
      if (want === "crt") start();
      const vt = document.startViewTransition(() => apply(want));
      await vt.ready;
      if (want) follow(1500, 0, far, (k) => k * k * (1.9 - 0.9 * k));
      await vt.finished;
    } catch { apply(want); }
    root.classList.remove("crt-in", "crt-out", "trip-in"); wave = TRIP.wave = -1; switching = false;
  }
  document.addEventListener("visibilitychange", () => { if (!on) return; if (document.hidden) { cancelAnimationFrame(raf); raf = 0; } else run(); });
  /** Round it goes. */
  const next = () => set(mode === "" ? "crt" : mode === "trip" ? "crt" : second ? "" : "trip");
  return { set, toggle: next, draw, look, pad, get lit() { return lit; }, get on() { return on; }, get mode() { return mode; } };
})();
