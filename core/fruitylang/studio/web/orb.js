// The orange. FruityLang's own ball with a leaf, alive: it asks the questions of the Make tab.
//
// It lives over the page, not in it. Wherever a seat for it is (`.mk-seat`, on the Make tab or in the
// pill), it flies there, on the same kind of spring as everything else, and leans into the turn. Its
// face is a handful of numbers (how open the eyes are, how the mouth bends, where it looks) that
// always swim towards a mood, so any mood can follow any other. It breathes, blinks, looks at the
// mouse, nods to the beat of what plays, and answers what you choose.
"use strict";

const OB = { box: null, parts: null, raf: 0, seat: null, at: null, now: {}, mood: "calm", until: 0, then: "calm", blink: 0, dart: 0, look: { x: 0, y: 0 }, beat: { t: 0, len: 0, till: 0 }, last: 0, hopV: 0, hop: 0, spin: 0, spinTo: 0, looked: 0, landed: false, moving: 0 };
/** eye: open, glee: eyes shut with joy, curve and gape: the mouth, wide: its width, tilt: the head, x y: where it looks, leaf, squash */
const OB_REST = { eye: 1, glee: 0, curve: .5, gape: 0, wide: 20, tilt: 0, x: 0, y: 0, leaf: 0, squash: 0, brow: 0, cheek: .3 };
const OB_MOODS = {
  calm: {}, ask: { eye: 1.08, curve: .7, tilt: 5, leaf: 8 }, happy: { curve: 1.1, gape: .75, wide: 24, cheek: .8, eye: 1.05, leaf: 14 }, glee: { glee: 1, curve: 1.2, gape: .9, wide: 26, cheek: 1, leaf: 20 },
  think: { x: .75, y: -.85, curve: .05, wide: 11, tilt: -8, eye: .92, leaf: -14, brow: .5 }, listen: { eye: 1.2, curve: .25, wide: 12, gape: .25, tilt: 9, leaf: 18 }, sing: { eye: .9, curve: .2, gape: 1.3, wide: 13, tilt: -5, cheek: .6, leaf: 10 },
  sad: { curve: -.75, eye: .82, tilt: -7, y: .5, leaf: -26, brow: -.9, wide: 15 }, dark: { eye: .55, curve: .35, tilt: 4, brow: 1.1, wide: 18 }, dreamy: { eye: .45, curve: .55, tilt: -9, y: -.5, leaf: -6, cheek: .6 }, sleepy: { eye: .28, curve: .35, tilt: 9, y: .4, leaf: -18, cheek: .5 },
  wow: { eye: 1.35, curve: .1, gape: 1.1, wide: 12, leaf: 28, brow: -.35 }, tense: { eye: 1.2, curve: -.25, wide: 17, squash: .05, brow: -.6, leaf: -10 }, oops: { eye: 1.1, curve: -.45, wide: 13, tilt: -10, leaf: -20, brow: -.7 },
};
const OB_SIZE = 220;

function obBuild() {
  if (OB.box) return; const box = OB.box = el("div"); box.id = "orb"; box.ariaHidden = "true"; box.hidden = true;
  const eye = (x) => `<g class="ob-eye" transform="translate(${x} -2)"><g><ellipse rx="9.5" ry="14.5" fill="#2a1204"/><circle cx="3" cy="-5.5" r="3.6" fill="#fff6e8"/><circle cx="-3" cy="5" r="1.7" fill="#fff6e8" opacity=".5"/></g><path d="M-11 4Q0 -13 11 4" fill="none" stroke="#2a1204" stroke-width="6.5" stroke-linecap="round" opacity="0"/><path class="ob-brow" d="M-9 -25Q0 -29 9 -25" fill="none" stroke="#8f3f0c" stroke-width="5" stroke-linecap="round" opacity="0"/></g>`;
  box.innerHTML = `<svg viewBox="-110 -122 220 236"><defs><radialGradient id="obSkin" cx=".36" cy=".28" r=".82"><stop offset="0" stop-color="#ffd0a3"/><stop offset=".42" stop-color="#ff8a3d"/><stop offset="1" stop-color="#d95a12"/></radialGradient><radialGradient id="obGlow"><stop offset="0" stop-color="#ff8a3d" stop-opacity=".3"/><stop offset="1" stop-color="#ff8a3d" stop-opacity="0"/></radialGradient><linearGradient id="obLeaf" x1="0" y1="1" x2="1" y2="0"><stop offset="0" stop-color="#4f9a1f"/><stop offset="1" stop-color="#a6f04f"/></linearGradient></defs>
    <ellipse class="ob-floor" cx="0" cy="100" rx="66" ry="10" fill="url(#obGlow)"/><g class="ob-body"><g class="ob-leaf"><path d="M0 -80Q-3 -92 3 -102" fill="none" stroke="#6b3a12" stroke-width="7" stroke-linecap="round"/><path d="M3 -94C16 -120 46 -120 58 -110C48 -90 22 -82 3 -94Z" fill="url(#obLeaf)"/><path d="M8 -96Q30 -106 50 -109" fill="none" stroke="#2f6b0f" stroke-width="2.4" stroke-linecap="round" opacity=".55"/></g>
    <circle r="84" fill="url(#obSkin)"/><g fill="#b8480c" opacity=".22"><circle cx="-58" cy="26" r="2.6"/><circle cx="-44" cy="48" r="2.2"/><circle cx="52" cy="40" r="2.8"/><circle cx="64" cy="14" r="2.1"/><circle cx="30" cy="62" r="2.4"/><circle cx="-14" cy="68" r="2.2"/><circle cx="58" cy="-26" r="2.1"/></g><ellipse cx="-36" cy="-48" rx="23" ry="12" transform="rotate(-34 -36 -48)" fill="#fff" opacity=".34"/>
    <g class="ob-face"><ellipse class="ob-cheek" cx="-50" cy="22" rx="13" ry="8" fill="#ff4d2e"/><ellipse class="ob-cheek" cx="50" cy="22" rx="13" ry="8" fill="#ff4d2e"/>${eye(-27)}${eye(27)}<path class="ob-mouth" fill="#5a1608" stroke="#2a1204" stroke-width="5.5" stroke-linecap="round" stroke-linejoin="round"/></g></g></svg>`;
  document.body.append(box); const q = (s) => $(s, box), all = (s) => $$(s, box);
  OB.parts = { body: q(".ob-body"), leaf: q(".ob-leaf"), face: q(".ob-face"), mouth: q(".ob-mouth"), floor: q(".ob-floor"), cheeks: all(".ob-cheek"), eyes: all(".ob-eye").map(e => ({ open: e.children[0], glee: e.children[1], brow: e.children[2] })) };
  for (const k in OB_REST) OB.now[k] = { v: OB_REST[k], d: 0 }; box.onclick = () => { obHop(1.1); obFeel("glee", 900); };
  addEventListener("pointermove", (e) => { if (!OB.at || !OB.raf) return; const x = e.clientX - OB.at.x.v, y = e.clientY - OB.at.y.v, far = Math.hypot(x, y) || 1, k = Math.min(1, far / 260); OB.look = { x: x / far * k, y: y / far * k }; OB.looked = performance.now(); }, { passive: true });
}
/** Come and sit on `seat`; no seat: go. `from`: it pops up there instead of flying. */
function obSit(seat) {
  obBuild(); if (!seat) { if (OB.seat) { OB.seat = null; const b = OB.box; if (still.matches || !OB.at) { b.hidden = true; OB.at = null; } else b.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 220 }).finished.then(() => { if (!OB.seat) { b.hidden = true; OB.at = null; } }).catch(quietly); } return; }
  const was = OB.seat; if (was !== seat) OB.landed = false; OB.seat = seat; OB.box.hidden = false; const r = seat.getBoundingClientRect(); OB.to = { x: r.left + r.width / 2, y: r.top + r.height / 2, s: r.width / OB_SIZE }; OB.seen = 0;
  if (!OB.at || !was) { OB.at = { x: { v: OB.to.x, d: 0 }, y: { v: OB.to.y + (still.matches ? 0 : 40), d: 0 }, s: { v: still.matches ? OB.to.s : OB.to.s * .3, d: 0 } }; }
  if (!OB.raf) { OB.last = performance.now(); OB.raf = requestAnimationFrame(obFrame); }
}
/** A mood; with `ms` only for so long, then the one before. */
function obFeel(mood, ms = 0) { if (!OB_MOODS[mood]) mood = "calm"; if (ms) { OB.mood = mood; OB.until = performance.now() + ms; } else { OB.then = mood; if (!OB.until) OB.mood = mood; } }
function obHop(push = 1) { if (!still.matches) OB.hopV = -430 * push; }
function obSpin() { if (!still.matches) { OB.spinTo += 360; obHop(1.25); } }
/** Its light and sparks, for something that worked out. */
function obCheer(many = 26) { const r = OB.box && !OB.box.hidden && OB.box.getBoundingClientRect(); if (!r || !r.width) return; for (const c of ["#ff8a3d", "#ffd84d", "#a6f04f"]) sparkle(r.left + r.width / 2, r.top + r.height / 2, c, many / 3 | 0, 3 + r.width / 60); }
/** The player's reports: where the beat is. */
function obTick(e) { if (!OB.raf) return; const len = 60000 / (+$("#bpm").value || P.tempo || 120), into = (e.frac * 4 % 1) * len; OB.beat = { t: performance.now() - into, len, till: performance.now() + 1400 }; }

function obSpring(s, to, dt, k = 150, d = 15) { s.d += ((to - s.v) * k - s.d * d) * dt; s.v += s.d * dt; }
function obFrame(ms) {
  if (!OB.seat) { OB.raf = 0; if (OB.box) OB.box.hidden = true; OB.at = null; return; } OB.raf = requestAnimationFrame(obFrame);
  const calm = still.matches, dt = Math.min(.032, Math.max(.001, (ms - OB.last) / 1000)), p = OB.parts, now = OB.now; OB.last = ms;
  if (ms - OB.seen > 120 || Math.abs(OB.at.x.v - OB.to.x) > .5 || ms < OB.moving) { OB.seen = ms; if (OB.seat.isConnected) { const r = OB.seat.getBoundingClientRect(); if (r.width) OB.to = { x: r.left + r.width / 2, y: r.top + r.height / 2, s: r.width / OB_SIZE }; } }
  if (OB.until && ms > OB.until) { OB.until = 0; OB.mood = OB.then; }
  const want = { ...OB_REST, ...OB_MOODS[OB.mood] }, free = !want.x && !want.y; if (free && ms - OB.looked < 2600) { want.x = OB.look.x; want.y = OB.look.y; }
  else if (free && !calm) { if (ms > OB.dart) { OB.dart = ms + 1400 + Math.random() * 3200; OB.idle = Math.random() < .45 ? { x: 0, y: 0 } : { x: (Math.random() - .5) * 1.4, y: (Math.random() - .5) * .8 }; } want.x = OB.idle?.x || 0; want.y = OB.idle?.y || 0; }
  if (calm) for (const k in now) now[k].v = want[k]; else for (const k in now) obSpring(now[k], want[k], dt, k === "x" || k === "y" ? 210 : 150, k === "leaf" ? 9 : 16);
  // where it is
  if (!OB.landed && Math.hypot(OB.at.x.v - OB.to.x, OB.at.y.v - OB.to.y) < 1.5 && Math.abs(OB.at.x.d) < 30) OB.landed = true;  // from here on it goes where its seat goes
  if (calm || OB.landed) { if (!calm) OB.at.x.d = (OB.to.x - OB.at.x.v) / dt * .5; OB.at.x.v = OB.to.x; OB.at.y.v = OB.to.y; OB.at.s.v = OB.to.s; } else { obSpring(OB.at.x, OB.to.x, dt, 92, 15); obSpring(OB.at.y, OB.to.y, dt, 92, 15); obSpring(OB.at.s, OB.to.s, dt, 120, 17); }
  const s = Math.max(.02, OB.at.s.v), lean = calm ? 0 : Math.max(-22, Math.min(22, OB.at.x.d * .022)); OB.box.style.transform = `translate(${OB.at.x.v.toFixed(2)}px, ${OB.at.y.v.toFixed(2)}px) scale(${s.toFixed(4)})`;
  // breathing, hopping, nodding
  let up = 0, flat = now.squash.v, tilt = now.tilt.v + lean; const small = s < .4 ? 1.5 : 1;
  if (!calm) {
    if (ms < OB.beat.till && playing) { const k = ((ms - OB.beat.t) / OB.beat.len % 1 + 1) % 1, fall = Math.exp(-k * 5); flat += .055 * small * fall; up -= Math.sin(k * Math.PI) * 5 * small; const side = Math.floor((ms - OB.beat.t) / OB.beat.len) & 1 ? 1 : -1; tilt += side * 2.4 * small * (1 - fall); } else { const b = Math.sin(ms / 900); flat += b * .012; up += b * 1.6; }
    OB.hopV += 1500 * dt; OB.hop += OB.hopV * dt; if (OB.hop > 0) { if (OB.hopV > 140) { now.squash.d += Math.min(3.4, OB.hopV / 130); OB.hopV *= -.26; } else OB.hopV = 0; OB.hop = 0; } up += OB.hop; if (OB.hop < -2) flat -= Math.min(.07, Math.abs(OB.hopV) / 5200);
    OB.spin += (OB.spinTo - OB.spin) * Math.min(1, dt * 6.5); if (OB.spinTo && OB.spinTo - OB.spin < .4) OB.spin = OB.spinTo = 0;
  }
  p.body.setAttribute("transform", `translate(0 ${(up + 84 * flat).toFixed(2)}) rotate(${(tilt + OB.spin).toFixed(2)}) scale(${(1 + flat * .8).toFixed(4)} ${(1 - flat).toFixed(4)})`);
  p.floor.setAttribute("transform", `translate(0 0) scale(${(1 + flat - Math.min(.5, -OB.hop / 160)).toFixed(3)} 1)`);
  p.leaf.setAttribute("transform", `rotate(${(now.leaf.v - lean * .8 - OB.hopV * .012).toFixed(2)} 0 -80)`);
  p.face.setAttribute("transform", `translate(${(now.x.v * 11).toFixed(2)} ${(now.y.v * 8).toFixed(2)})`);
  // the face
  let shut = 1; if (!calm) { if (ms > OB.blink + 170) { if (OB.blink && Math.random() < .16) OB.blink = ms + 90; else OB.blink = ms + 1800 + Math.random() * 3600; } const b = (ms - OB.blink) / 170; if (b > 0 && b < 1) shut = Math.abs(b * 2 - 1); }
  const glee = now.glee.v > .5; p.eyes.forEach((e, i) => {
    e.open.style.opacity = glee ? 0 : 1; e.glee.style.opacity = glee ? 1 : 0; e.open.setAttribute("transform", `translate(${(now.x.v * 4).toFixed(2)} ${(now.y.v * 3.5).toFixed(2)}) scale(1 ${Math.max(.07, now.eye.v * shut).toFixed(3)})`);
    const b = now.brow.v; e.brow.style.opacity = Math.min(1, Math.abs(b) * 1.4).toFixed(2); e.brow.setAttribute("transform", `translate(0 ${(b > 0 ? 7 * b : 0).toFixed(1)}) rotate(${((i ? -1 : 1) * b * 17).toFixed(1)} 0 -26)`);
  });
  const w = now.wide.v, c = now.curve.v * 13, g = Math.max(0, now.gape.v) * 21; p.mouth.setAttribute("d", `M${(-w).toFixed(1)} 30Q0 ${(30 + c).toFixed(1)} ${w.toFixed(1)} 30Q0 ${(30 + c + g).toFixed(1)} ${(-w).toFixed(1)} 30Z`);
  p.cheeks.forEach(x => x.setAttribute("opacity", (now.cheek.v * .42).toFixed(3)));
}
