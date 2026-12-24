// Looking around: in the 3D tab the playlist, or the decks, can stand still as one thing in the
// room, and your head walks around it. Move to the side to see its side, stand up to see its top,
// come closer to see it larger. A small move goes a long way round, so a chair is enough. Without
// the camera the mouse leans it, and dragging the air turns it as far as you like.
"use strict";

const LK = { on: localStorage.spLook === "1", mix: 0, yaw: 0, pitch: 0, far: 1, by: { yaw: 0, pitch: 0 }, run: 0, spin: [1, 0, 0, 0, 1, 0, 0, 0, 1], pivot: [0, 0, 0], stand: [0, 0, 0], dist: 3 };
const LK_ROUND = 3, LK_UP = 2.4;          // how much further round you go than your head does

function lkButton() {
  const b = btn("Look around", "dj-chip", () => lkSet(!LK.on), "It stands still, and your head walks around it. Dragging the air turns it too, double-click sets it straight"); b.id = "sp-look"; b.ariaPressed = LK.on; b.classList.toggle("on", LK.on); return b;
}
function lkSet(on) {
  LK.on = on; localStorage.spLook = on ? "1" : "0"; const b = $("#sp-look"); b.classList.toggle("on", on); b.ariaPressed = on; SP.dirty = true; SP.off = 0; SP.stirred = performance.now(); if (on) { lkStraight(true); spSay("Move your head to walk around it", CRH.on ? "Lean in to come closer. Dragging turns it too" : "The 3D button starts the camera. Dragging turns it too"); } else spSay("");
}
function lkStraight(now) { LK.home = !now; LK.run = 0; LK.far = 1; if (now) LK.by.yaw = LK.by.pitch = 0; }
/** Where you stand now. `at`: the middle of the thing, `dist`: how far off, `up`: how much from above. Gives the eye. */
function lkStep(dt, e, up0, at, dist, up, high = 0) {
  LK.mix += ((LK.on ? 1 : 0) - LK.mix) * (still.matches ? 1 : Math.min(1, dt * 4.2)); if (Math.abs(LK.mix - (LK.on ? 1 : 0)) < .0005) LK.mix = LK.on ? 1 : 0; const m = LK.mix, B = LK.by;
  if (!LK.held) { B.yaw += LK.run * dt; LK.run *= Math.exp(-dt * 3); } if (LK.home) { B.yaw = Math.atan2(Math.sin(B.yaw), Math.cos(B.yaw)); const k = Math.exp(-dt * 6); B.yaw *= k; B.pitch *= k; if (Math.abs(B.yaw) + Math.abs(B.pitch) < .002) LK.home = false; }
  const yaw = LK.yaw = (Math.atan(e.x / SP_D) * LK_ROUND + B.yaw) * m, pitch = LK.pitch = Math.max(-.06, Math.min(1.5, up + Math.atan(e.y / SP_D) * LK_UP + B.pitch)) * m; B.pitch = Math.max(-1.6, Math.min(1.6, B.pitch)); LK.dist = Math.max(1.3, dist * LK.far * Math.pow(e.z / SP_D, 1.3));
  const cy = Math.cos(yaw), sy = Math.sin(yaw), cp = Math.cos(pitch), sp = Math.sin(pitch), s = LK.spin; s[0] = cy; s[1] = -sp * sy; s[2] = cp * sy; s[3] = 0; s[4] = cp; s[5] = sp; s[6] = -sy; s[7] = -sp * cy; s[8] = cp * cy;  // down its columns
  LK.pivot = at; LK.stand = [at[0] * (1 - m), at[1] * (1 - m) + high * m, at[2] * (1 - m) + (SP_D - LK.dist) * m]; return { x: e.x * (1 - m), y: (up0 + e.y) * (1 - m), z: e.z * (1 - m) + SP_D * m };
}
/** A place in the room, as you see it; and back, for a direction (`way`) or a place. */
function lkSee(p) { if (!LK.mix) return p; const s = LK.spin, [a, b, c] = LK.pivot, x = p[0] - a, y = p[1] - b, z = p[2] - c, t = LK.stand; return [s[0] * x + s[3] * y + s[6] * z + t[0], s[1] * x + s[4] * y + s[7] * z + t[1], s[2] * x + s[5] * y + s[8] * z + t[2]]; }
function lkBack(p, way) { if (!LK.mix) return p; const s = LK.spin, t = LK.stand, c = LK.pivot, x = p[0] - (way ? 0 : t[0]), y = p[1] - (way ? 0 : t[1]), z = p[2] - (way ? 0 : t[2]), o = [s[0] * x + s[1] * y + s[2] * z, s[3] * x + s[4] * y + s[5] * z, s[6] * x + s[7] * y + s[8] * z]; return way ? o : o.map((v, i) => v + c[i]); }
/** The line from your eye through a dot of the window: where it starts, and where it goes. */
function lkRay(sx, sy, E) { return [lkBack([E.x, E.y, E.z]), lkBack([sx - E.x, sy - E.y, -E.z], true)]; }
function lkSend(gl, u) { gl.uniformMatrix3fv(u.spin, false, LK.spin); gl.uniform3fv(u.pivot, LK.pivot); gl.uniform3fv(u.stand, LK.stand); if (u.look) gl.uniform1f(u.look, LK.mix); }
/** The air is held: it turns with the hand, and goes on a little when let go. */
function lkDrag(e, click) {
  const cv = $("#sp-view"); let x = e.clientX, y = e.clientY, t = e.timeStamp, moved = false; LK.held = true; LK.home = false; LK.run = 0; cv.style.cursor = "grabbing";
  spHeld((m) => { if (m.pointerId !== e.pointerId) return; const dx = m.clientX - x, dy = m.clientY - y, dt = Math.max(.004, (m.timeStamp - t) / 1000); if (!moved && Math.hypot(dx, dy) < 4) return; moved = true; const k = 3.4 / cv.clientHeight; LK.by.yaw -= dx * k; LK.by.pitch += dy * k * .8; LK.run = still.matches ? 0 : LK.run * .6 - dx * k / dt * .4; x = m.clientX; y = m.clientY; t = m.timeStamp; SP.stirred = performance.now(); }, () => { LK.held = false; cv.style.cursor = ""; if (performance.now() - t > 90) LK.run = 0; if (!moved && click) click(); });
}
const LK_GLSL = "uniform mat3 spin; uniform vec3 pivot, stand; uniform float look;";
