// One canvas behind the page. Each section owns a toy; only toys on screen are drawn.
import { WebGLRenderer, Scene, PerspectiveCamera, Group, Mesh, PlaneGeometry, ShaderMaterial, Color, ColorManagement, Vector2, Vector3, Plane, Ray, Matrix4 } from 'three';
import { clamp, reduced as calm, Spring } from './toy.js';
import { letters } from './toys/letters.js';
import * as sound from './sound.js';
ColorManagement.enabled = false;

const lazy = {
  letters: () => letters('RAIDOR'), dev: () => letters('.DEV'),
  pads: () => import('./toys/pads.js').then(m => m.pads), pops: () => import('./toys/pops.js').then(m => m.pops), room: () => import('./toys/room.js').then(m => m.room),
  blob: () => import('./toys/blob.js').then(m => m.blob), strings: () => import('./toys/strings.js').then(m => m.strings), stars: () => import('./toys/stars.js').then(m => m.stars), shelf: () => import('./toys/shelf.js').then(m => m.shelf),
};
const DIST = 14, FOV = 30, VIEW = 2 * Math.tan(FOV * Math.PI / 360) * DIST; // world units from top to bottom of the screen

export async function createWorld(canvas, sections, motion) {
  const phone = matchMedia('(pointer: coarse)').matches, small = phone || innerWidth < 860;
  const gl = new WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: 'high-performance', stencil: false });
  gl.debug.checkShaderErrors = import.meta.env.DEV; gl.autoClear = false;
  const scene = new Scene(), cam = new PerspectiveCamera(FOV, 1, 1, 40); cam.position.z = DIST;
  const readMotion = () => { calm.v = motion.matches; poke(); }; let awake = 0, raf = 0;

  // Quality: start sharp, step down if frames come late, remember what this device liked.
  const top = Math.min(devicePixelRatio || 1, small ? 1.75 : 2); let dpr = top; try { dpr = clamp(+sessionStorage.dpr || top, .6, top); } catch {}
  let slow = 0, seen = 0;
  function judge(ms) { if (ms > 100) return; seen++; slow += ms > 21 ? 1 : 0; if (seen < 45) return; if (slow > 22 && dpr > .75) { dpr = Math.max(.75, dpr * .8); try { sessionStorage.dpr = dpr; } catch {} gl.setPixelRatio(dpr); back.uniforms.uPx.value = dpr; } seen = slow = 0; }

  // The coloured ground: at most two sections meet on screen, along a line that bends with the scroll.
  const back = new ShaderMaterial({
    depthTest: false, depthWrite: false, uniforms: { uA: { value: new Color() }, uB: { value: new Color() }, uEdge: { value: 0 }, uRes: { value: new Vector2(1, 1) }, uPx: { value: dpr }, uBend: { value: 0 }, uT: { value: 0 } },
    vertexShader: 'void main(){ gl_Position = vec4(position.xy, 1., 1.); }',
    fragmentShader: `uniform vec3 uA, uB; uniform float uEdge, uPx, uBend, uT; uniform vec2 uRes;
      void main(){ vec2 p = gl_FragCoord.xy / uPx; p.y = uRes.y - p.y; float x = p.x / uRes.x;
        float e = uEdge + (sin(x * 3.1416) * .8 + sin(x * 9. + uT) * .12) * uBend; float k = smoothstep(-.8, .8, p.y - e);
        vec3 c = mix(uA, uB, k); vec2 q = p / uRes - vec2(.5, .42); c *= 1.045 - dot(q, q) * .2; gl_FragColor = vec4(c, 1.); }`,
  });
  const ground = new Mesh(new PlaneGeometry(2, 2), back); ground.frustumCulled = false; ground.renderOrder = -10; scene.add(ground);

  const rooms = sections.map((el, i) => { const root = new Group(); root.visible = false; scene.add(root); return { el, i, root, stage: el.querySelector('.stage'), pin: el.querySelector('.pin'), name: el.dataset.toy, bg: el.dataset.bg, color: new Color(el.dataset.bg), toy: null, loading: null }; });
  let W = 1, H = 1, px = 1;
  function measure() {
    const w = canvas.clientWidth, h = canvas.clientHeight; if (w !== W || h !== H) { W = w; H = h; gl.setPixelRatio(dpr); gl.setSize(W, H, false); cam.aspect = W / H; cam.updateProjectionMatrix(); }
    px = VIEW / H; back.uniforms.uRes.value.set(W, H);
    for (const r of rooms) {
      const p = r.pin.getBoundingClientRect(), s = r.stage.getBoundingClientRect(), b = r.el.getBoundingClientRect();
      r.top = b.top + scrollY; r.h = b.height; r.pinH = p.height; r.cx = s.left + s.width / 2; r.cy = s.top - p.top + s.height / 2; r.sw = s.width; r.sh = s.height;
      if (r.toy) fit(r);
    }
    poke();
  }
  function fit(r) { const w = r.sw * px, h = r.sh * px, s = r.toy.fit(w / h, r.sw > W * .8); r.scale = Math.min(w / s[0], h / s[1]); }
  function load(r) {
    return r.loading ??= Promise.resolve(lazy[r.name]()).then(make => { const t = make({ bg: r.bg, small, el: r.el }); r.toy = t; r.root.add(t.group); fit(r); r.root.visible = true; const done = gl.compileAsync ? gl.compileAsync(r.root, cam, scene) : 0; return Promise.resolve(done).then(() => { r.ready = true; r.root.visible = false; poke(); }); });
  }

  // Pointer: measured on the toy's own plane, so toys never need a mesh raycast.
  const ray = new Ray(), plane = new Plane(new Vector3(0, 0, 1), 0), inv = new Matrix4(), v = new Vector3(), mouse = { x: 0, y: 0 }, look = [new Spring(0, 40, 11), new Spring(0, 40, 11)];
  let held = null;
  function local(r, e) {
    v.set(e.clientX / W * 2 - 1, 1 - e.clientY / H * 2, .5).unproject(cam); ray.origin.copy(cam.position); ray.direction.copy(v).sub(cam.position).normalize();
    r.toy.plane.updateWorldMatrix(true, false); inv.copy(r.toy.plane.matrixWorld).invert(); ray.applyMatrix4(inv); const out = new Vector3(); return ray.intersectPlane(plane, out) || out.set(1e3, 1e3, 0);
  }
  for (const r of rooms) {
    const st = r.stage; let lx = 0, ly = 0, moved = 0;
    const pass = (kind, e) => { poke(); if (r.ready) r.toy[kind]?.(local(r, e), { dx: (e.clientX - lx) * px / r.scale, dy: (ly - e.clientY) * px / r.scale, held: held === r, moved, touch: e.pointerType !== 'mouse' }); lx = e.clientX; ly = e.clientY; };
    st.addEventListener('pointerdown', e => { if (e.button) return; held = r; moved = 0; lx = e.clientX; ly = e.clientY; if (e.pointerType === 'mouse') st.setPointerCapture(e.pointerId); pass('down', e); });
    st.addEventListener('pointermove', e => { moved += Math.abs(e.clientX - lx) + Math.abs(e.clientY - ly); pass('move', e); });
    const up = e => { if (held === r) { held = null; pass('up', e); if (e.pointerType !== 'mouse') r.toy?.leave?.(); } }; st.addEventListener('pointerup', up); st.addEventListener('pointercancel', up);
    st.addEventListener('pointerleave', () => { if (held !== r) r.toy?.leave?.(); poke(); });
  }
  addEventListener('pointermove', e => { if (e.pointerType === 'mouse') { mouse.x = e.clientX / W - .5; mouse.y = e.clientY / H - .5; poke(); } }, { passive: true });

  let last = 0, lastY = scrollY, vel = 0, time = 0, pace = 1;
  const stats = { frames: 0, ms: 0 };
  function frame(now) {
    raf = 0; const gap = now - last; last = now; const dt = clamp(gap / 1000, .001, .034); if (gap > 0) judge(gap);
    // With nothing to react to for half a minute the world slows down, then stops costing anything.
    const busy = sound.playing || now - awake < 25000; pace += ((busy ? 1 : 0) - pace) * dt * (busy ? 8 : .8);
    const t = calm.v ? 0 : dt * pace; time += t;
    const y = scrollY; vel += (clamp((y - lastY) / Math.max(gap, 8) * 16, -120, 120) - vel) * Math.min(1, dt * 9); lastY = y;
    look[0].t = calm.v ? 0 : mouse.x; look[1].t = calm.v ? 0 : mouse.y; look.forEach(s => s.step(dt));
    let edge = -1e4, a = null, b = null, still = true; const sub = dt / 2;
    for (const r of rooms) {
      const secTop = r.top - y, end = secTop + r.h, on = end > 0 && secTop < H;
      if (secTop < H * 2.2 && end > -H * 1.2 && !r.loading) load(r);
      if (on) { if (!a) a = r; else if (!b) { b = r; edge = secTop; } }
      r.root.visible = on && !!r.ready; if (!r.root.visible) { if (r.toy && r.shown) { r.shown = false; r.toy.leave?.(); } continue; }
      const pinTop = secTop > 0 ? secTop : Math.min(0, end - r.pinH), off = clamp(pinTop / H, -1, 1), e = off * Math.abs(off); // 1 entering, 0 held, -1 gone
      const g = r.root; g.position.set((r.cx - W / 2) * px, (H / 2 - r.cy - pinTop) * px, calm.v ? 0 : -Math.abs(e) * 3);
      g.scale.setScalar(r.scale); g.rotation.set(calm.v ? 0 : e * 1.1 + look[1].v * .22 + vel * .0016, calm.v ? 0 : -e * .7 + look[0].v * .34, calm.v ? 0 : e * .25);
      if (!r.shown) { r.shown = true; r.toy.enter?.(); }
      const s = { dt: sub, t, time, in: 1 - Math.abs(off), vel: calm.v ? 0 : vel, near: clamp((secTop > 0 ? 1 - secTop / H : 1)) };
      const k1 = r.toy.step(s, true); const k2 = r.toy.step({ ...s, t: 0 }, false); if (k1 || k2) still = false;
    }
    const u = back.uniforms; if (a) u.uA.value.copy(a.color); u.uB.value.copy((b || a || rooms[0]).color); u.uEdge.value = b ? edge : 1e5; u.uT.value = time; u.uBend.value = calm.v ? 0 : clamp(vel * 1.4, -110, 110) + 0;
    gl.info.reset(); gl.render(scene, cam); stats.frames++; stats.ms = gap; stats.calls = gl.info.render.calls; stats.tris = gl.info.render.triangles;
    const moving = Math.abs(vel) > .05 || look.some(s => !s.still) || !still || now - awake < 400;
    if ((calm.v ? moving || sound.playing : pace > .01 || moving) && !document.hidden) raf = requestAnimationFrame(frame);
  }
  function poke() { awake = performance.now(); if (!raf && started && !document.hidden) { last = awake; raf = requestAnimationFrame(frame); } }
  let started = false; gl.info.autoReset = false;
  motion.addEventListener('change', readMotion); calm.v = motion.matches;
  new ResizeObserver(measure).observe(canvas); addEventListener('resize', measure); document.fonts?.ready.then(measure);
  addEventListener('scroll', poke, { passive: true }); document.addEventListener('visibilitychange', () => { if (!document.hidden) poke(); });
  sound.onPlaying(poke);
  canvas.addEventListener('webglcontextlost', e => { e.preventDefault(); document.documentElement.classList.remove('live'); }); canvas.addEventListener('webglcontextrestored', () => { document.documentElement.classList.add('live'); poke(); });

  measure();
  const nearest = rooms.reduce((m, r) => Math.abs(r.top - scrollY) < Math.abs(m.top - scrollY) ? r : m); await load(nearest);
  return {
    stats, get dpr() { return dpr; }, start() { started = true; poke(); },
    act(name, what) { const r = rooms.find(r => r.name === name); if (r) load(r).then(() => { r.toy.act?.(what); poke(); }); },
    key(k) { for (const r of rooms) if (r.root.visible && r.toy.key) { r.toy.key(k); poke(); } },
  };
}
