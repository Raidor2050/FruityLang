// The page itself. It works without any of the 3D; the world is fetched after the first paint.
import * as sound from './sound.js';
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const sections = $$('section'), header = $('header'), rail = $('#rail'), hint = $('#hint');
const reduced = matchMedia('(prefers-reduced-motion: reduce)');

for (const s of sections) {
  s.style.setProperty('--bg', s.dataset.bg); s.style.setProperty('--ink', s.dataset.ink);
  const a = document.createElement('a'); a.href = '#' + s.id;
  const t = document.createElement('span'); t.textContent = s.dataset.name; a.append(t); rail.append(a);
}
const paint = (el, s) => { el.style.setProperty('--bg', s.dataset.bg); el.style.setProperty('--ink', s.dataset.ink); };
const under = (y) => sections.findLast(s => s.offsetTop <= y) || sections[0];
let onTop, inMiddle, queued = false;
function track() {
  queued = false;
  const y = scrollY, top = under(y + 40), mid = under(y + innerHeight / 2);
  if (top !== onTop) { onTop = top; paint(header, top); $('meta[name=theme-color]').content = top.dataset.bg; }
  if (mid !== inMiddle) { inMiddle = mid; paint(rail, mid); $$('a', rail).forEach((a, i) => { const on = sections[i] === mid; a.classList.toggle('is', on); on ? a.setAttribute('aria-current', 'true') : a.removeAttribute('aria-current'); }); }
}
const queue = () => { if (!queued) { queued = true; requestAnimationFrame(track); } };
addEventListener('scroll', queue, { passive: true }); addEventListener('resize', queue); track();

// sound: nothing plays until someone touches a toy
const mute = $('#sound');
let on = true; try { on = localStorage.sound !== 'off'; } catch {}
const showSound = () => { mute.setAttribute('aria-pressed', on); $('span', mute).textContent = on ? 'Sound on' : 'Sound off'; sound.setMuted(!on); };
mute.onclick = () => { on = !on; try { localStorage.sound = on ? 'on' : 'off'; } catch {} showSound(); }; showSound();
document.addEventListener('visibilitychange', () => sound.sleep(document.hidden));
sound.onPlaying(p => $$('[data-do=play]').forEach(b => { b.setAttribute('aria-pressed', p); b.textContent = p ? 'Stop the beat' : 'Play the beat'; }));

// a hint follows the mouse over a toy until that toy has been used
for (const st of $$('.stage')) {
  const sec = st.closest('section');
  st.addEventListener('pointermove', e => { if (e.pointerType !== 'mouse' || st.dataset.used) return hint.classList.remove('is'); hint.textContent = st.dataset.hint; paint(hint, sec); hint.style.transform = `translate(${Math.min(e.clientX + 18, innerWidth - 280)}px, ${e.clientY + 22}px)`; hint.classList.add('is'); });
  st.addEventListener('pointerleave', () => hint.classList.remove('is'));
  st.addEventListener('pointerdown', () => { st.dataset.used = 1; hint.classList.remove('is'); });
}

// the buttons beside the toys do what a finger can, so a keyboard can too
let world;
document.addEventListener('click', e => {
  const b = e.target.closest('[data-do]'); if (!b) return;
  if (b.dataset.do === 'play') return sound.toggleBeat();
  world?.act(b.closest('section').dataset.toy, b.dataset.do);
});
addEventListener('keydown', e => { if (!e.ctrlKey && !e.metaKey && !e.altKey && !e.target.closest?.('input, textarea')) world?.key(e.key.toUpperCase()); });

const start = async () => {
  if (matchMedia('(forced-colors: active)').matches) return;
  try { const { createWorld } = await import('./world.js'); world = await createWorld($('#gl'), sections, reduced); document.documentElement.classList.add('live'); world.start(); if (import.meta.env.DEV || location.hash === '#stats') window.__world = world; }
  catch (err) { console.warn('3D is unavailable, the page works without it.', err); }
};
requestAnimationFrame(() => setTimeout(start, 0));
