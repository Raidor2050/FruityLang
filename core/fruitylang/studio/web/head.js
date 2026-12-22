// Head tracking and stereo, shared by the Create and 3D tabs: the screen is a window, and what is
// behind it is drawn from where your eyes are.
//
// Windows finds the face (studio/face.py) a few times a second in a small grey picture; between
// two answers the page follows it itself on every camera frame, by lining up the face with where
// it just was (Lucas and Kanade, 1981: a shift and a size, solved directly). So it is as quick as
// the camera and never wanders off. Where Windows has no face finder the colours of the face are
// followed instead (mean shift, as CAMShift does). The camera is only on while you want it, and
// the picture never leaves this computer.
"use strict";

/** One Euro filter (Casiez, Roussel and Vogel, 2012): steady when still, quick when it moves. */
class CrEuro {
  constructor(min = 1, beta = .4, d = 1) { this.min = min; this.beta = beta; this.d = d; this.t = null; }
  at(x, t) {
    if (this.t === null) { this.t = t; this.x = x; this.dx = 0; return x; }
    const dt = Math.max(1e-3, t - this.t), a = (fc) => 1 / (1 + 1 / (2 * Math.PI * fc * dt)); this.t = t;
    this.dx += a(this.d) * ((x - this.x) / dt - this.dx); this.x += a(this.min + this.beta * Math.abs(this.dx)) * (x - this.x); return this.x;
  }
}
const CRF = [new CrEuro(1.1, .9), new CrEuro(1.1, .9), new CrEuro(1, 1.6)];  // z in a scale of its own, see headEye
const HDW = 160, HDH = 120, HD_EVERY = 140, HD_LAG = .05;  // the grey picture, ms between looks, seconds the camera is behind
const CRH = {
  on: false, host: null, ui: {}, stream: null, video: null, cv: null, g: null, able: null, lock: false, lost: 0,
  px: 0, py: 0, pw: 0, grey: null, was: null, asked: 0, asking: false, trail: [],                       // the face, in dots of the grey picture
  cx: 0, cy: 0, w: 0, hist: new Float32Array(256), prob: new Float32Array(64 * 48), frames: 0,           // the colour follower's
  n0: null, cal: [], x: 0, y: 0, z: 1, mix: 0, at: 0,                                                   // where the eyes are, against where they began; z: times as far
  stereo: ["off", "anaglyph", "sbs"].includes(localStorage.crStereo) ? localStorage.crStereo : "off",
};

// ── the button ───────────────────────────────────────────────────────────
/** The 3D switch for a tab. `host`: { say(big, small, acts, bad), alive(), what } */
function headUi(host) {
  const box = el("div", "h3d"); box.innerHTML = `<span class="h3d-cam" hidden><video muted playsinline aria-hidden="true"></video><i></i><small>Camera on</small></span>
    <button class="h3d-go" aria-pressed="false" title="Head tracking: ${host.what} follows your head, through the camera. The camera starts only when you switch this on"><svg viewBox="0 0 24 24"><path d="M3 8.5 12 4l9 4.5v7L12 20l-9-4.5z"/><path d="M3 8.5 12 13l9-4.5M12 13v7"/></svg><span>3D</span></button>
    <button class="h3d-more" aria-label="3D settings" title="Head tracking and stereo"><svg viewBox="0 0 12 12"><path d="m3 4.5 3 3 3-3"/></svg></button>`;
  host.box = box; $(".h3d-go", box).onclick = () => crHead(!CRH.on, host); $(".h3d-more", box).onclick = (e) => headMenu(e, host); CRH.ui[host.what] = host; headMark(); return box;
}
function headMark() {
  for (const h of Object.values(CRH.ui)) {
    const go = $(".h3d-go", h.box), on = CRH.on && CRH.host === h; go.ariaPressed = on; go.classList.toggle("on", on || CRH.stereo !== "off");
    $(".h3d-cam", h.box).hidden = !on; $(".h3d-cam", h.box).classList.toggle("lost", on && !CRH.lock); h.box.dataset.stereo = CRH.stereo;
  }
}
function headMenu(e, host) {
  const pick = (to) => { CRH.stereo = to; localStorage.crStereo = to; headMark(); if (to !== "off") host.say(to === "anaglyph" ? "Red and cyan: put on 3D glasses, red on the left eye" : "Side by side: for 3D screens and viewers", ""); };
  const tick = (on, t) => (on ? "✓  " : "     ") + t;
  openMenu(e, [[tick(CRH.on, CRH.on ? "Head tracking (camera on)" : "Head tracking (camera)"), () => crHead(!CRH.on, host)], ...(CRH.on ? [["Centre on where I am now", headCentre]] : []), [tick(CRH.stereo === "off", "No stereo"), () => pick("off")], [tick(CRH.stereo === "anaglyph", "Red and cyan glasses"), () => pick("anaglyph")], [tick(CRH.stereo === "sbs", "Side by side"), () => pick("sbs")]]);
}
function headCentre() { CRH.n0 = null; CRH.cal = []; }

// ── the camera ───────────────────────────────────────────────────────────
async function crHead(on, host = CRH.host) {
  if (!on) {
    CRH.on = false; if (CRH.stream) CRH.stream.getTracks().forEach(t => t.stop()); CRH.stream = null; CRH.lock = false; headCentre(); if (CRH.video) CRH.video.srcObject = null; headMark(); return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ video: { width: { ideal: 640 }, height: { ideal: 480 }, frameRate: { ideal: 60, min: 15 }, facingMode: "user" }, audio: false });
    if (!host.alive()) { stream.getTracks().forEach(t => t.stop()); return; }
    CRH.host = host; CRH.stream = stream; CRH.video = $(".h3d-cam video", host.box); CRH.video.srcObject = stream; await CRH.video.play().catch(quietly);
    if (!CRH.cv) { CRH.cv = document.createElement("canvas"); CRH.g = CRH.cv.getContext("2d", { willReadFrequently: true }); }
    Object.assign(CRH, { on: true, lock: false, was: null, trail: [], asking: false, lost: 0, seen: performance.now() }); headCentre(); stream.getVideoTracks()[0].onended = () => crHead(false); headMark(); crHeadLoop();
    host.say(`Move your head: ${host.what} moves like a window`, "Camera on. The picture stays on this computer and isn't kept");
  } catch (e) {
    headMark(); host.say(e.name === "NotAllowedError" ? "Windows is keeping the camera from FruityLang" : e.name === "NotFoundError" ? "No camera found. The mouse leans the view instead" : "The camera didn't start. The mouse leans the view instead", "", e.name === "NotAllowedError" ? [["Open Windows settings", () => api("POST", "/system/camera_settings").catch(quietly)]] : [], true);
  }
}
function crHeadLoop() {
  if (!CRH.on) return; const v = CRH.video, next = () => (v.requestVideoFrameCallback ? v.requestVideoFrameCallback(crHeadLoop) : setTimeout(crHeadLoop, 33));
  if (v.readyState >= 2) { try { CRH.able === false ? crHeadFrame() : headFrame(performance.now()); } catch { /* a frame that wasn't ready */ } } next();
}
function headGrey(w, h) {
  const g = CRH.g; if (CRH.cv.width !== w) { CRH.cv.width = w; CRH.cv.height = h; } g.drawImage(CRH.video, 0, 0, w, h);
  const d = g.getImageData(0, 0, w, h).data, out = new Uint8Array(w * h); for (let i = 0, j = 0; i < out.length; i++, j += 4) out[i] = (d[j] * 77 + d[j + 1] * 150 + d[j + 2] * 29) >> 8; return out;
}
/** A camera frame: follow the face from the last one, and now and then ask Windows where it is. */
function headFrame(now) {
  const grey = headGrey(HDW, HDH), was = CRH.was; CRH.was = grey;
  if (CRH.lock && was) { const m = headFollow(was, grey, CRH.px, CRH.py, CRH.pw); if (m) { CRH.px += m[0]; CRH.py += m[1]; CRH.pw = Math.max(12, Math.min(HDW * .9, CRH.pw * (1 + m[2]))); } }
  if (!CRH.asking && now - CRH.asked > (CRH.lock ? HD_EVERY : 90)) {
    CRH.asking = true; CRH.asked = now; const at = [CRH.px, CRH.py, CRH.pw], far = !CRH.lock || CRH.pw < 30, w = far ? 240 : HDW;  // a small face needs more dots
    api("POST", `/head/face?wide=${w}`, new Blob([far ? headGrey(240, 180) : grey]), { quiet: true }).then((r) => headFound(r, at, performance.now()), () => { CRH.able = false; }).finally(() => { CRH.asking = false; });
  }
  if (CRH.lock) headAt((CRH.px / HDW) * 2 - 1, (CRH.py / HDH) * 2 - 1, CRH.pw / HDW);
}
/** Windows' answer is about a frame from a moment ago: what it says is off is put right now. */
function headFound(r, at, now) {
  CRH.able = r.able; if (!r.able || !CRH.on) return;
  const all = r.faces.map(([x, y, w, h]) => [(x + w / 2) * HDW, (y + h / 2) * HDH, w * HDW]);
  if (!all.length) { if (CRH.lock && now - CRH.seen > 1400) { CRH.lock = false; headMark(); } return; }
  const f = CRH.lock ? all.reduce((a, b) => (Math.hypot(b[0] - at[0], b[1] - at[1]) < Math.hypot(a[0] - at[0], a[1] - at[1]) ? b : a)) : all[0]; CRH.seen = now;
  if (!CRH.lock) { [CRH.px, CRH.py, CRH.pw] = f; CRH.lock = true; headMark(); return; }
  const far = Math.hypot(f[0] - at[0], f[1] - at[1]) > at[2] * .6, k = far ? 1 : .3; CRH.px += (f[0] - at[0]) * k; CRH.py += (f[1] - at[1]) * k; const off = Math.abs(Math.log(f[2] / Math.max(1, at[2]))); CRH.pw += (f[2] - at[2]) * (far ? 1 : off > .22 ? .6 : off > .1 ? .35 : .15);  // leaning in or out is seen at once, a detector that wavers isn't
}
/** How the face moved from picture `a` to `b`: across, down, and how much larger. */
function headFollow(a, b, cx, cy, w) {
  const r = Math.max(7, Math.min(30, w * .5)), step = r > 18 ? 2 : 1; let dx = 0, dy = 0, ds = 0;
  for (let it = 0; it < 5; it++) {
    let xx = 0, xy = 0, xs = 0, yy = 0, ys = 0, ss = 0, bx = 0, by = 0, bs = 0, n = 0;
    for (let v = -r; v <= r; v += step) for (let u = -r; u <= r; u += step) {
      const x = Math.round(cx + u), y = Math.round(cy + v); if (x < 1 || y < 1 || x > HDW - 2 || y > HDH - 2) continue;
      const fx = x + dx + u * ds, fy = y + dy + v * ds, x0 = Math.floor(fx), y0 = Math.floor(fy); if (x0 < 0 || y0 < 0 || x0 > HDW - 2 || y0 > HDH - 2) continue;
      const i = y * HDW + x, j = y0 * HDW + x0, p = fx - x0, q = fy - y0, now = (b[j] * (1 - p) + b[j + 1] * p) * (1 - q) + (b[j + HDW] * (1 - p) + b[j + HDW + 1] * p) * q;
      const gx = (a[i + 1] - a[i - 1]) / 2, gy = (a[i + HDW] - a[i - HDW]) / 2, gs = (gx * u + gy * v) / r, e = a[i] - now; if (Math.abs(e) > 60) continue;  // a hand, a blink of light
      xx += gx * gx; xy += gx * gy; xs += gx * gs; yy += gy * gy; ys += gy * gs; ss += gs * gs; bx += gx * e; by += gy * e; bs += gs * e; n++;
    }
    const c0 = yy * ss - ys * ys, c1 = xs * ys - xy * ss, c2 = xy * ys - xs * yy, det = xx * c0 + xy * c1 + xs * c2; if (n < 40 || Math.abs(det) < 1e4) return null;
    const mx = (bx * c0 + by * c1 + bs * c2) / det, my = (bx * c1 + by * (xx * ss - xs * xs) + bs * (xy * xs - xx * ys)) / det, ms = (bx * c2 + by * (xy * xs - xx * ys) + bs * (xx * yy - xy * xy)) / det;
    dx += mx; dy += my; ds += ms / r; if (Math.abs(mx) + Math.abs(my) + Math.abs(ms) < .03) break;
  }
  return Math.hypot(dx, dy) > w * .5 || Math.abs(ds) > .25 ? null : [dx, dy, ds];
}
/** The face in the camera's picture (-1 to 1, and its width) against where it began. A webcam sees
 *  about 66 degrees, so half its picture is .65 of the distance: that makes x and y parts of how
 *  far away you sit, whatever the screen or camera. */
function headAt(nx, ny, size) {
  if (!CRH.n0) { CRH.cal.push([nx, ny, size]); if (CRH.cal.length >= 12) CRH.n0 = CRH.cal.reduce((s, c) => s.map((v, k) => v + c[k] / CRH.cal.length), [0, 0, 0]); return; }
  const near = Math.max(.3, Math.min(2.6, CRH.n0[2] / size)), side = (v, k) => v * near - k;  // the same place in the picture is further to the side the further back you are
  CRH.z = near; CRH.x = Math.max(-1.1, Math.min(1.1, -side(nx, CRH.n0[0]) * .65)); CRH.y = Math.max(-.8, Math.min(.8, -side(ny, CRH.n0[1]) * .49));
}

// ── the eyes ─────────────────────────────────────────────────────────────
/** Where the eyes are, in halves of the window's height from its middle, `far` away when they
 *  haven't moved: the head's place, a moment ahead of the camera's delay; else the mouse leans the
 *  view a little. One fades into the other. */
function headEye(ms, far, aspect, mouse, lean = 1) {
  const t = ms / 1000, dt = Math.min(.1, Math.max(0, t - CRH.at)); CRH.at = t; const here = CRH.on && CRH.lock && CRH.n0; CRH.mix += ((here ? 1 : 0) - CRH.mix) * Math.min(1, dt * 4);
  const k = (still.matches ? .12 : .5) * lean, calm = still.matches ? .4 : 1, m = CRH.mix, mx = (mouse.x - .5) * k * aspect, my = -(mouse.y - .5) * k * .7;
  const x = CRF[0].at(mx * (1 - m) + CRH.x * far * calm * m, t), y = CRF[1].at(my * (1 - m) + CRH.y * far * calm * m, t), z = far * Math.exp(CRF[2].at(Math.log(CRH.z) * m * calm, t) + Math.max(-.12, Math.min(.12, CRF[2].dx * HD_LAG * m))), ahead = (f, most) => Math.max(-most, Math.min(most, f.dx * HD_LAG * m));
  return { x: x + ahead(CRF[0], .12), y: y + ahead(CRF[1], .08), z: Math.max(far * .3, Math.min(far * 2.7, z)) };
}

// ── without Windows' face finder: the colours of the face ────────────────
function crHeadFrame() {
  const g = CRH.g, Wd = 64, Hd = 48, prob = CRH.prob, hist = CRH.hist; if (CRH.cv.width !== Wd) { CRH.cv.width = Wd; CRH.cv.height = Hd; } g.drawImage(CRH.video, 0, 0, Wd, Hd); const d = g.getImageData(0, 0, Wd, Hd).data;
  const cbcr = new Uint8Array(Wd * Hd); let seeds = 0, sx = 0, sy = 0;
  for (let i = 0, j = 0; i < Wd * Hd; i++, j += 4) {
    const r = d[j], gg = d[j + 1], b = d[j + 2], Y = .299 * r + .587 * gg + .114 * b, cb = 128 - .168736 * r - .331264 * gg + .5 * b, cr = 128 + .5 * r - .418688 * gg - .081312 * b;
    cbcr[i] = Y > 30 ? ((cb >> 4) << 4) | (cr >> 4) : 0;
    if (!CRH.lock) { const skin = Y > 45 && cr > 135 && cr < 175 && cb > 78 && cb < 130 ? 1 - (i / Wd | 0) / Hd * .5 : 0; prob[i] = skin; if (skin) { seeds += skin; sx += (i % Wd) * skin; sy += (i / Wd | 0) * skin; } }
    else prob[i] = Y > 30 ? hist[cbcr[i]] : 0;
  }
  if (!CRH.lock) {
    if (seeds < 40) return; CRH.cx = sx / seeds; CRH.cy = sy / seeds; CRH.w = Math.max(8, Math.min(34, Math.sqrt(seeds) * 1.1)); crHeadLearn(cbcr, 1, true); CRH.lock = true; CRH.lost = 0; headCentre(); headMark();
  }
  let m00 = 0;
  for (let it = 0; it < 5; it++) {  // mean shift: the window moves to the middle of what looks like the face
    const hw = CRH.w * .6, hh = CRH.w * .75, x0 = Math.max(0, CRH.cx - hw | 0), x1 = Math.min(Wd - 1, CRH.cx + hw | 0), y0 = Math.max(0, CRH.cy - hh | 0), y1 = Math.min(Hd - 1, CRH.cy + hh | 0); let m10 = 0, m01 = 0; m00 = 0;
    for (let y = y0; y <= y1; y++) for (let x = x0; x <= x1; x++) { const p = prob[y * Wd + x]; m00 += p; m10 += x * p; m01 += y * p; }
    if (m00 < 1) break; const nx = m10 / m00, ny = m01 / m00, moved = Math.abs(nx - CRH.cx) + Math.abs(ny - CRH.cy); CRH.cx = nx; CRH.cy = ny; if (moved < .2) break;
  }
  if (m00 < 10) { if (++CRH.lost > 12) { CRH.lock = false; headMark(); } return; } CRH.lost = 0;
  CRH.w += (Math.max(6, Math.min(40, Math.sqrt(m00 / .55))) - CRH.w) * .25; if (++CRH.frames % 6 === 0) crHeadLearn(cbcr, .08, false);
  headAt(CRH.cx / Wd * 2 - 1, CRH.cy / Hd * 2 - 1, CRH.w / Wd);
}
/** The face's colours, from the middle of the window: what the follower looks for next. */
function crHeadLearn(cbcr, rate, fresh) {
  const Wd = 64, h = new Float32Array(256), hw = CRH.w * .35, hh = CRH.w * .45; let top = 0;
  for (let y = Math.max(0, CRH.cy - hh | 0); y <= Math.min(47, CRH.cy + hh | 0); y++) for (let x = Math.max(0, CRH.cx - hw | 0); x <= Math.min(63, CRH.cx + hw | 0); x++) { const c = cbcr[y * Wd + x]; if (c) h[c]++; }
  for (const v of h) top = Math.max(top, v); if (!top) return;
  for (let i = 0; i < 256; i++) CRH.hist[i] = fresh ? h[i] / top : CRH.hist[i] * (1 - rate) + h[i] / top * rate;
  let m = 0; for (const v of CRH.hist) m = Math.max(m, v); if (m) for (let i = 0; i < 256; i++) CRH.hist[i] /= m;
}
