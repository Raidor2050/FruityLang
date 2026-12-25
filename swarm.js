// Six thousand note blocks that are the orange, the playlist, the steps, the mixer, the record
// button, the link, the rain and the orange again. Plain WebGL2, no library.
"use strict";
const Swarm = (() => {
  const N = innerWidth < 820 ? 3600 : 6000, F = 13, TAU = Math.PI * 2; // floats per block: place 3, size 3, colour 3, [group, mode, phase, height]
  const rnd = (i, k = 0) => { const x = Math.sin(i * 127.1 + k * 311.7 + 1.7) * 43758.5453; return x - Math.floor(x); };
  const rgb = (h) => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16) / 255), mix = (a, b, t) => a.map((v, i) => v + (b[i] - v) * t);
  const PEEL = rgb("#ff8a3d"), ROW = ["#ff8a3d", "#ffd84a", "#4ad8ff", "#a98bff", "#a6f04f", "#ff6fd8", "#ff6370", "#3dffb0"].map(rgb);
  const make = (f) => { const d = new Float32Array(N * F); for (let i = 0; i < N; i++) { const [p, s, c, e] = f(i); d.set(p, i * F); d.set(s, i * F + 3); d.set(c, i * F + 6); d.set(e, i * F + 9); } return d; };
  const ball = (i, n) => { const y = 1 - (i + .5) / n * 2, r = Math.sqrt(1 - y * y), a = i * 2.399963; return [Math.cos(a) * r, y, Math.sin(a) * r]; };
  const OFF = [[0, 0, 0], [0, 0, 0], [0, 0, 0], [0, 0, 0, 0]];

  function orange(ring) {
    const leaf = 150, n = ring ? Math.floor(N * .62) : N - leaf;
    return make(i => {
      if (i < n) { const p = ball(i, n), seg = Math.abs(Math.sin(Math.atan2(p[2], p[0]) * 5)), s = .055 + rnd(i) * .05; return [p.map(v => v * 2.5), [s, s, s], mix(rgb("#e0560f"), rgb("#ffb066"), seg * .55 + rnd(i, 2) * .45), [i % 12, 0, rnd(i, 3), p[1]]]; }
      if (i < n + leaf) { const t = (i - n) / leaf, a = rnd(i) * 2 - 1, w = Math.sin(t * Math.PI) * .42; return [[t * 1.5, 2.5 + Math.sin(t * 2.4) * .5, a * w], [.06, .03, .06], mix(rgb("#4c9a20"), rgb("#b8ff62"), rnd(i, 1)), [3, 0, rnd(i), 1]]; }
      const a = rnd(i, 1) * TAU, k = Math.floor(rnd(i, 2) * 4), r = 3.35 + k * .36 + rnd(i, 4) * .06; return [[Math.cos(a) * r, 0, Math.sin(a) * r], [.1 + rnd(i, 5) * .16, .05, .05], ROW[(k * 2 + 1) % 8], [k + 1, 4, a, r]];
    });
  }
  /** The playlist of the song that's playing: eight tracks of sixteen bars. */
  function playlist() {
    const g = Song.now, rows = [g.kick, g.clap, g.hat, g.perc, g.bass, null, g.lead, g.lead], from = [0, 2, 1, 4, 2, 0, 4, 8], notes = [];
    rows.forEach((r, t) => { for (let b = from[t]; b < 16; b++) { if ((t < 4 && b === 7) || (t === 7 && b > 13)) continue; for (let s = 0; s < 16; s++) {
      if (t === 5) { if (s % 8 === 0) for (const n of g.chords[b % 4]) notes.push([t, b, s, (n % 12) / 12, 7]); } else if (t < 4 ? r[s] : r[s] >= 0) notes.push([t, b, s, t < 4 ? .5 : (r[s] % 13) / 13, t === 4 ? 1.6 : 1]); } } });
    // what the visitor recorded takes over the last track
    const own = Song.takes.filter(t => !t.mute); if (own.length) { from[7] = 0; for (let i = notes.length; i--;) if (notes[i][0] === 7) notes.splice(i, 1); for (let b = 0; b < 16; b++) for (let s = 0; s < 16; s++) { const v = Math.max(...own.map(t => t.env[((b * 16 + s - t.from) % (t.bars * 16) + t.bars * 16) % (t.bars * 16) * 2] || 0)); notes.push([7, b, s, .5 + v * .5, .6], [7, b, s, .5 - v * .5, .6]); } }
    const W = 9.6, X = (b, s) => (b + s / 16) / 16 * W - W / 2, Y = (t) => 2.35 - t * .67, slabs = 8 * 16;
    return make(i => {
      if (i < slabs) { const t = i >> 4, b = i & 15; return b < from[t] ? OFF : [[X(b, 8), Y(t), -.12], [W / 32 - .012, .29, .02], ROW[t].map(v => v * .26), [t, 1, X(b, 8), 0]]; }
      const n = notes[(i - slabs) % notes.length], again = Math.floor((i - slabs) / notes.length); if (again > 1) return OFF;
      return [[X(n[1], n[2] + n[4] / 2), Y(n[0]) + (n[3] - .5) * .42, .02 + again * .07], [Math.max(.013, n[4] * .016), .026, .03], ROW[n[0]], [n[0], 1, X(n[1], n[2]), 1]];
    });
  }
  const towers = () => make(i => { const c = i % 64, r = c >> 4, s = c & 15, k = Math.floor(i / 64), n = Math.floor(N / 64), lay = Math.ceil(n / 9), q = k % 9, l = Math.floor(k / 9); return [[(s - 7.5) * .58 + (q % 3 - 1) * .145, -1.2, (r - 1.5) * .95 + (Math.floor(q / 3) - 1) * .145], [.064, .07, .064], mix(ROW[r], [1, 1, 1], l / lay * .25), [c, 2, s, l / lay]]; });
  const mixer = () => make(i => { const c = i % 16, k = Math.floor(i / 16), n = Math.floor(N / 16), l = Math.floor(k / 4) / Math.ceil(n / 4), side = k % 4; return [[(c - 7.5) * .56 + (side % 2 - .5) * .2, l * 5 - 2.5, (side > 1 ? .12 : -.12)], [.085, .018, .09], l > .82 ? rgb("#ff4438") : l > .62 ? rgb("#ffd84a") : mix(rgb("#39b54a"), rgb("#a6f04f"), l), [c, 3, 0, l]]; });
  const record = () => make(i => {
    const core = Math.floor(N * .42); if (i < core) { const p = ball(i, core); return [[p[0] * 1.45, p[1] * 1.45, p[2] * .5], [.06, .06, .06], mix(rgb("#b3000f"), rgb("#ff4a4f"), Math.max(0, p[1] * .5 + .5) * .8 + rnd(i) * .2), [1, 0, rnd(i), 0]]; }
    const ringN = 150, k = i - core, a = (k % ringN) / ringN * TAU, l = Math.floor(k / ringN) / Math.ceil((N - core) / ringN); return [[Math.cos(a), Math.sin(a), 0], [.05, .05, .05], mix(rgb("#ff2a38"), rgb("#ffb3a8"), l), [(k % ringN) / ringN * 16, 5, a, l]];
  });
  const link = () => make(i => {
    const a = Math.floor(N * .34), b = Math.floor(N * .68); if (i < a) { const p = ball(i, a); return [[p[0] * 1.25 - 3.1, p[1] * 1.25, p[2] * 1.25], [.05, .05, .05], mix(rgb("#e0560f"), rgb("#ffb066"), rnd(i)), [1, 7, -3.1, 0]]; }
    if (i < b) { const n = 16, k = i - a, f = k % 6, u = (k * .7548776662) % 1 * 2 - 1, v = (k * .5698402910) % 1 * 2 - 1, p = [[u, v, 1], [u, v, -1], [1, u, v], [-1, u, v], [u, 1, v], [u, -1, v]][f]; return [[p[0] * 1.05 + 3.1, p[1] * 1.05, p[2] * 1.05], [.05, .05, .05], mix(rgb("#127a9c"), rgb("#7be6ff"), rnd(i)), [5, 7, 3.1, n]]; }
    const s = i % 8; return [[0, 0, 0], [.09, .032, .032], ROW[s], [s, 6, rnd(i), s]];
  });
  const rain = () => make(i => { const cols = 76, c = i % cols, t = rnd(Math.floor(i / cols), c); return [[(c / cols - .5) * 19, 0, -3.5 + rnd(c, 4) * 5], [.055, .085, .02], mix(rgb("#0d7a36"), rgb("#8dffb9"), rnd(i, 2) ** 3), [c % 16, 8, t, .25 + rnd(c, 9) * .5]]; });

  // how each is seen: turn, tilt, size, where on the screen (wide, then tall)
  const VIEW = [
    { yaw: .4, spin: .16, pitch: .25, size: 1.02, at: [0, .12], tall: [0, .26] }, { yaw: -.5, sway: .07, pitch: .3, size: .94, at: [.46, .04], tall: [0, .42] }, { yaw: -.55, sway: .12, pitch: .62, size: .78, at: [.5, .02], tall: [0, .5] }, { yaw: -.5, sway: .14, pitch: .12, size: .74, at: [.46, .05], tall: [0, .45] },
    { yaw: -.35, sway: .12, pitch: .1, size: .86, at: [.45, .05], tall: [0, .56] }, { yaw: -.25, sway: .16, pitch: .22, size: .76, at: [.46, .03], tall: [0, .46] }, { yaw: 0, sway: .04, pitch: 0, size: 1.15, at: [0, 0], tall: [0, 0] }, { yaw: .2, spin: .2, pitch: .34, size: .8, at: [0, .34], tall: [0, .56] },
  ];

  const VS = `#version 300 es
precision highp float;
layout(location=0) in vec3 c; layout(location=1) in vec3 n;
layout(location=2) in vec3 p0; layout(location=3) in vec3 s0; layout(location=4) in vec3 c0; layout(location=5) in vec4 e0;
layout(location=6) in vec3 p1; layout(location=7) in vec3 s1; layout(location=8) in vec3 c1; layout(location=9) in vec4 e1;
uniform float T, M, L[16], G[64], step_, head, rec, aspect, burst; uniform vec4 V0, V1; uniform vec2 at0, at1, mouse; uniform mat3 R0, R1;
out vec3 col; out vec3 nn; out float glow;
float h(float x){ return fract(sin(x*91.7+3.1)*43758.5); }
void place(vec3 p, vec3 s, vec3 c, vec4 e, out vec3 P, out vec3 S, out vec3 C, out float g){
  float l = L[int(mod(e.x,16.))]; P=p; S=s; C=c; g=0.;
  if(e.y<.5){ float wave=.5+.5*sin(p.y*3.+p.x*2.+T*1.3+e.z*2.); P=p*(1.+l*.14*e.z+wave*.035); S=s*(.8+wave*.45+l*.5); g=l*.5*e.z; }
  else if(e.y<1.5){ float d=head-e.z; float hit=e.w*exp(-max(d,0.)*9.)*step(-.02,d); P.z+=hit*.55; S*=1.+hit*vec3(1.,1.5,1.); g=hit*1.5; C=mix(c*(e.w>.5?.95:1.),vec3(1.),hit*.4); }
  else if(e.y<2.5){ int i=int(e.x); float on=G[i]; float now=1.-step(.5,abs(step_-e.z)); float tall=mix(.07,1.5+now*.95,on); P.y+=e.w*tall*2.; S.y=max(.012,tall*.085); C=mix(vec3(.17,.15,.12)*(1.+now*1.6),c,on); g=on*now*1.1; }
  else if(e.y<3.5){ float lit=step(e.w,.1+l*.9); C=mix(c*.13,c,lit); g=lit*.35; S.z*=1.+lit*.5; }
  else if(e.y<4.5){ float a=e.z+T*(.5-e.x*.06); P=vec3(cos(a)*e.w,sin(a*3.+T)*.05+l*.14*sin(a*8.),sin(a)*e.w); S=s*(1.+l*.6); g=l*.6; }
  else if(e.y<5.5){ float w=abs(sin(e.z*7.+T*3.)*sin(e.z*13.-T*5.)); float r=2.+e.w*(.22+(l*.8+rec*1.3)*w*1.5+.12*sin(e.z*4.+T)); P=vec3(cos(e.z)*r,sin(e.z)*r,0.); S=s*(.6+.6*(1.-e.w)); g=.15+rec*.6*w; }
  else if(e.y<6.5){ float dir=mod(e.w,2.)<.5?1.:-1.; float t=fract(e.z+dir*T*(.16+e.w*.012)); float a=e.w/8.*6.2832+T*.4; float b=sin(t*3.1416); P=vec3(mix(-1.9,2.05,t),b*cos(a)*1.25,b*sin(a)*1.25); S=s*(.35+b); g=.5+l*.5; }
  else if(e.y<7.5){ vec3 q=p-vec3(e.z,0,0); float a=T*(e.w>.5?-.35:.35); q.xz=mat2(cos(a),sin(a),-sin(a),cos(a))*q.xz; P=vec3(e.z,0,0)+q*(1.+l*.12); g=l*.25; }
  else { float y=fract(e.z-T*e.w*.32); P.y=y*13.-6.5; float k=fract(y*1.+T*e.w*.7+h(e.x+p.x)); g=pow(k,9.)*1.5; C=mix(c,vec3(.85,1.,.9),pow(k,9.)); S.x*=.5+h(floor(T*5.+e.z*40.)); }
}
void main(){
  float id=float(gl_InstanceID), r=h(id*.013);
  float m=clamp(M*1.7-r*.7,0.,1.); m=m*m*(3.-2.*m);
  vec3 A,B,Sa,Sb,Ca,Cb; float ga,gb; place(p0,s0,c0,e0,A,Sa,Ca,ga); place(p1,s1,c1,e1,B,Sb,Cb,gb);
  float fly=sin(m*3.14159);
  vec3 P=mix(R0*A*V0.x,R1*B*V1.x,m), S=mix(Sa*V0.x,Sb*V1.x,m);
  vec3 dir=normalize(vec3(h(id*.31)-.5,h(id*.71)-.5,h(id*.53)-.4)+1e-4);
  P+=dir*(fly*2.6+burst*1.4*h(id*.9)); float tw=fly*3.5*(r-.5)+burst*2.; mat2 W=mat2(cos(tw),sin(tw),-sin(tw),cos(tw)); P.xz=mix(P.xz,W*P.xz,fly*.6);
  vec3 q=c*S, k=n; q.xy=W*q.xy; k.xy=W*k.xy; vec3 q0=R0*q,q1=R1*q; q=mix(q0,q1,m); k=normalize(mix(R0*k,R1*k,m));
  vec3 v=P+q; float z=12.-v.z; vec2 at=mix(at0,at1,m);
  vec2 o=P.xy*vec2(1./aspect,1.)*2.6/(12.-P.z)+at; vec2 d=(o-mouse)*vec2(aspect,1.); float near=exp(-dot(d,d)*9.);
  vec2 xy=v.xy*vec2(1./aspect,1.)*2.6/z+at+normalize(d+1e-5)*vec2(1./aspect,1.)*near*.2;
  gl_Position=vec4(xy*z,(z-12.)*.5,z); col=mix(Ca,Cb,m); glow=mix(ga,gb,m)+near*.5+fly*.12; nn=k;
}`;
  const FS = `#version 300 es
precision highp float; in vec3 col; in vec3 nn; in float glow; out vec4 o;
void main(){ float d=max(dot(normalize(nn),normalize(vec3(-.35,.75,.6))),0.); o=vec4(col*(.22+d*.85)+col*glow,clamp(glow,0.,1.)); }`;
  const QUAD = `#version 300 es
out vec2 u; void main(){ u=vec2((gl_VertexID<<1)&2,gl_VertexID&2); gl_Position=vec4(u*2.-1.,0,1); }`;
  const BLUR = `#version 300 es
precision mediump float; in vec2 u; uniform sampler2D t; uniform vec2 d; uniform float first; out vec4 o;
vec3 s(vec2 p){ vec4 c=texture(t,p); return first>.5?max(c.rgb-.18,0.)*(.35+c.a*1.1):c.rgb; }
void main(){ o=vec4(s(u)*.227+(s(u+d*1.385)+s(u-d*1.385))*.316+(s(u+d*3.231)+s(u-d*3.231))*.07,1); }`;
  const POST = `#version 300 es
precision highp float; in vec2 u; uniform sampler2D t,b; uniform float crt,T,dim; uniform vec2 size; out vec4 o;
void main(){ vec2 q=u-.5; vec2 v=.5+q*(1.+crt*dot(q,q)*.16); float a=.0011+crt*.0016; vec3 c=vec3(texture(t,v+q*a).r,texture(t,v).g,texture(t,v-q*a).b); c+=texture(b,v).rgb*(1.15+crt*.5);
  float y=dot(c,vec3(.35,.5,.15)); vec3 g=vec3(.16,1.,.48)*y*1.25+vec3(.5)*pow(y,4.); c=mix(c,g,crt*.88);
  float line=.72+.28*sin(v.y*size.y*1.6); c*=mix(1.,line*(1.-.06*sin(T*40.+v.y*4.)),crt); c*=1.-dot(q,q)*(.35+crt*1.1); vec2 e=step(vec2(0.),v)*step(v,vec2(1.)); o=vec4(c*mix(1.,e.x*e.y,crt)*dim,1); }`;

  let gl, canvas, main, blur, post, bufs, vaos = {}, fbo, w = 0, h = 0, dpr = Math.min(devicePixelRatio || 1, 1.75), yaw = [0, 0], slow = 0, frames = 0;
  const mouse = [9, 9], G = new Float32Array(64); let burst = 0;
  function prog(vs, fs) { const p = gl.createProgram(); for (const [t, s] of [[gl.VERTEX_SHADER, vs], [gl.FRAGMENT_SHADER, fs]]) { const x = gl.createShader(t); gl.shaderSource(x, s); gl.compileShader(x); if (!gl.getShaderParameter(x, gl.COMPILE_STATUS)) throw Error(gl.getShaderInfoLog(x)); gl.attachShader(p, x); } gl.linkProgram(p); if (!gl.getProgramParameter(p, gl.LINK_STATUS)) throw Error(gl.getProgramInfoLog(p)); const u = {}; for (let i = 0; i < gl.getProgramParameter(p, gl.ACTIVE_UNIFORMS); i++) { const n = gl.getActiveUniform(p, i).name.replace("[0]", ""); u[n] = gl.getUniformLocation(p, n); } return { p, u }; }
  let cube;
  function vao(a, b) {
    if (vaos[a + "-" + b]) return vaos[a + "-" + b]; const v = gl.createVertexArray(); gl.bindVertexArray(v); gl.bindBuffer(gl.ARRAY_BUFFER, cube); for (const k of [0, 1]) { gl.enableVertexAttribArray(k); gl.vertexAttribPointer(k, 3, gl.FLOAT, false, 24, k * 12); }
    [a, b].forEach((s, j) => { gl.bindBuffer(gl.ARRAY_BUFFER, bufs[s]); [[3, 0], [3, 3], [3, 6], [4, 9]].forEach(([n, o], k) => { const l = 2 + j * 4 + k; gl.enableVertexAttribArray(l); gl.vertexAttribPointer(l, n, gl.FLOAT, false, F * 4, o * 4); gl.vertexAttribDivisor(l, 1); }); }); return (vaos[a + "-" + b] = v);
  }
  function init(el) {
    canvas = el; gl = el.getContext("webgl2", { antialias: false, alpha: false, powerPreference: "high-performance" }); if (!gl) return false;
    try { main = prog(VS, FS); blur = prog(QUAD, BLUR); post = prog(QUAD, POST); } catch (e) { console.error(e); return false; }
    const v = []; for (const ax of [0, 1, 2]) for (const s of [-1, 1]) { const n = [0, 0, 0]; n[ax] = s; for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, -1], [1, 1], [-1, 1]]) { const p = []; p[ax] = s; p[(ax + 1) % 3] = a * s; p[(ax + 2) % 3] = b; v.push(...p, ...n); } }
    cube = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, cube); gl.bufferData(gl.ARRAY_BUFFER, new Float32Array(v), gl.STATIC_DRAW);
    bufs = [orange(false), playlist(), towers(), mixer(), record(), link(), rain(), orange(true)].map(d => { const b = gl.createBuffer(); gl.bindBuffer(gl.ARRAY_BUFFER, b); gl.bufferData(gl.ARRAY_BUFFER, d, gl.STATIC_DRAW); return b; }); size(); return true;
  }
  const tex = (tw, th) => { const t = gl.createTexture(); gl.bindTexture(gl.TEXTURE_2D, t); gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA8, tw, th, 0, gl.RGBA, gl.UNSIGNED_BYTE, null); for (const [k, x] of [[gl.TEXTURE_MIN_FILTER, gl.LINEAR], [gl.TEXTURE_MAG_FILTER, gl.LINEAR], [gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE], [gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE]]) gl.texParameteri(gl.TEXTURE_2D, k, x); const f = gl.createFramebuffer(); gl.bindFramebuffer(gl.FRAMEBUFFER, f); gl.framebufferTexture2D(gl.FRAMEBUFFER, gl.COLOR_ATTACHMENT0, gl.TEXTURE_2D, t, 0); return { t, f, w: tw, h: th }; };
  function size() {
    const nw = Math.round(canvas.clientWidth * dpr), nh = Math.round(canvas.clientHeight * dpr); if (!nw || !nh || (nw === w && nh === h)) return; w = canvas.width = nw; h = canvas.height = nh;
    if (fbo) { for (const x of [fbo.out, fbo.a, fbo.b]) { gl.deleteTexture(x.t); gl.deleteFramebuffer(x.f); } gl.deleteFramebuffer(fbo.ms); fbo.rb.forEach(r => gl.deleteRenderbuffer(r)); }
    const ms = gl.createFramebuffer(), n = Math.min(4, gl.getParameter(gl.MAX_SAMPLES)), rb = [gl.RGBA8, gl.DEPTH_COMPONENT24].map((f, i) => { const r = gl.createRenderbuffer(); gl.bindRenderbuffer(gl.RENDERBUFFER, r); gl.renderbufferStorageMultisample(gl.RENDERBUFFER, n, f, w, h); gl.bindFramebuffer(gl.FRAMEBUFFER, ms); gl.framebufferRenderbuffer(gl.FRAMEBUFFER, i ? gl.DEPTH_ATTACHMENT : gl.COLOR_ATTACHMENT0, gl.RENDERBUFFER, r); return r; });
    fbo = { ms, rb, out: tex(w, h), a: tex(w >> 2, h >> 2), b: tex(w >> 2, h >> 2) };
  }
  const turn = (y, p) => { const a = Math.cos(y), b = Math.sin(y), c = Math.cos(p), d = Math.sin(p); return [a, d * b, -c * b, 0, c, d, b, -d * a, c * a]; };
  /** `at`: which shape, as a fraction between two (2.5 is halfway from the steps to the mixer). */
  function draw(o) {
    size(); const i = Math.min(VIEW.length - 2, Math.floor(o.at)), m = o.at - i, asp = w / h, tall = asp < 1.1 || innerWidth <= 820, A = VIEW[i], B = VIEW[i + 1], fit = tall ? Math.min(1, asp * 1.02) : Math.min(1, asp / 1.75);
    const rot = (v) => turn(v.yaw + (v.spin ? o.T * v.spin : Math.sin(o.T * .5) * (v.sway || 0)) + (tall ? 0 : mouse[0] < 5 ? mouse[0] * .1 : 0), v.pitch - (mouse[1] < 5 ? mouse[1] * .05 : 0)), scale = (v) => [v.size * (v.yaw === 0 ? (tall ? .75 : 1) : fit), 0, 0, 0];
    for (let k = 0; k < 64; k++) G[k] += ((Song.steps[Song.DRUMS[k >> 4][0]][k & 15] ? 1 : 0) - G[k]) * Math.min(1, o.dt * 11); burst *= Math.exp(-o.dt * 3.2);
    const U = main.u; gl.bindFramebuffer(gl.FRAMEBUFFER, fbo.ms); gl.viewport(0, 0, w, h); gl.enable(gl.DEPTH_TEST); gl.clearColor(0, 0, 0, 0); gl.clear(gl.COLOR_BUFFER_BIT | gl.DEPTH_BUFFER_BIT); gl.useProgram(main.p);
    const f = (n, v) => gl.uniform1f(U[n], v), at = Song.at(); f("T", o.T); f("M", m); f("step_", Math.floor(at) % 16); f("head", ((at / 16) % 16) / 16 * 9.6 - 4.8); f("rec", o.rec); f("aspect", asp); f("burst", burst); gl.uniform1fv(U.L, Song.lv); gl.uniform1fv(U.G, G);
    gl.uniform4fv(U.V0, scale(A)); gl.uniform4fv(U.V1, scale(B)); gl.uniform2fv(U.at0, tall ? A.tall : A.at); gl.uniform2fv(U.at1, tall ? B.tall : B.at); gl.uniform2fv(U.mouse, mouse); gl.uniformMatrix3fv(U.R0, false, rot(A)); gl.uniformMatrix3fv(U.R1, false, rot(B));
    gl.bindVertexArray(vao(i, i + 1)); gl.drawArraysInstanced(gl.TRIANGLES, 0, 36, N);
    gl.bindFramebuffer(gl.READ_FRAMEBUFFER, fbo.ms); gl.bindFramebuffer(gl.DRAW_FRAMEBUFFER, fbo.out.f); gl.blitFramebuffer(0, 0, w, h, 0, 0, w, h, gl.COLOR_BUFFER_BIT, gl.NEAREST); gl.disable(gl.DEPTH_TEST);
    gl.useProgram(blur.p); gl.activeTexture(gl.TEXTURE0); const pass = (src, dst, x, y, first) => { gl.bindFramebuffer(gl.FRAMEBUFFER, dst.f); gl.viewport(0, 0, dst.w, dst.h); gl.bindTexture(gl.TEXTURE_2D, src.t); gl.uniform2f(blur.u.d, x / dst.w, y / dst.h); gl.uniform1f(blur.u.first, first); gl.drawArrays(gl.TRIANGLES, 0, 3); };
    pass(fbo.out, fbo.a, 1, 0, 1); pass(fbo.a, fbo.b, 0, 1, 0); pass(fbo.b, fbo.a, 2.4, 0, 0); pass(fbo.a, fbo.b, 0, 2.4, 0); pass(fbo.b, fbo.a, 5, 0, 0); pass(fbo.a, fbo.b, 0, 5, 0);
    gl.bindFramebuffer(gl.FRAMEBUFFER, null); gl.viewport(0, 0, w, h); gl.useProgram(post.p); gl.bindTexture(gl.TEXTURE_2D, fbo.out.t); gl.activeTexture(gl.TEXTURE1); gl.bindTexture(gl.TEXTURE_2D, fbo.b.t); gl.uniform1i(post.u.t, 0); gl.uniform1i(post.u.b, 1); gl.uniform1f(post.u.crt, o.crt); gl.uniform1f(post.u.T, o.T); gl.uniform1f(post.u.dim, o.dim); gl.uniform2f(post.u.size, w / dpr, h / dpr); gl.drawArrays(gl.TRIANGLES, 0, 3); gl.activeTexture(gl.TEXTURE0);
    // a slow graphics card gets fewer pixels, not fewer frames
    frames++; if (frames > 40 && o.real < .2) { slow = slow * .95 + o.real * .05; if (slow > .024 && dpr > .75) { dpr = Math.max(.75, dpr * .8); slow = 0; frames = 0; } }
  }
  function compose(b = 1) { if (!gl) return; gl.bindBuffer(gl.ARRAY_BUFFER, bufs[1]); gl.bufferData(gl.ARRAY_BUFFER, playlist(), gl.STATIC_DRAW); burst = b; }
  return { init, draw, compose, mouse, pop: (v = 1) => { burst = v; }, get scale() { return dpr; } };
})();
