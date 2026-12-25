// 0 Meow, 1 Purr, 2 Trill, 3 Collar bell, 4 Paw kit. See things.h.
// The voice is a throat and a mouth: overtones of the note, each as loud as a small cat's mouth lets it through
// while it opens and closes (m, e, a, o, w). Measured meows: about 0.84 s, 609 Hz rising to 880, formants near 1460
// and 3050 Hz. A purr: 21 to 27 pulses a second, breathing out 0.73 s and in 0.69 s.
#pragma once
#include <xmmintrin.h>
#include "dsp.h"

struct CatThing {
    static constexpr int MOST = 80, MODES = 16;
    bool over = true, down = false;
    int kind = 0, many = 0, pats = 0, last = 0;
    float rate = 44100, f0 = 440, vel = 1, tone = .5f, ring = .5f, t = 0, ph = 0, amp = 0, gain = 0;
    Noise n;

    // ── the voice ──
    struct Mouth { float f1, f2, f3, dark, level; };  // dark: how high a sound gets out of it
    alignas(16) float re[MOST]{}, im[MOST]{};  // how much of each overtone
    Mouth m{};
    float size = 1, len = 1, shut = -1, scoop = 3, quirk = 0, shake = 0, wander = 0, lean = 0, roll = 0, side = 0, flutter = 0;
    Svf air1, air2;

    int due = 0;
    void overtones(float f, float most, int k0) {  // the mouth as it is now, as an amount for each overtone; the sound glides there
        float dt = 1 / 32.f;
        if ((due -= k0) > 0) return;
        due = 32;
        float top = std::fmin(most, rate * .44f), f1 = std::fmax(m.f1 * size, f * .97f), f2 = std::fmax(m.f2 * size, f1 * 1.35f), f3 = std::fmax(m.f3 * size, f2 * 1.2f), f4 = f3 * 1.55f;
        const float F[4] = {f1, f2, f3, f4}, B[4] = {110 + f1 * .10f, 150 + f2 * .07f, 260 + f3 * .06f, 900};
        float eff = mix(900, 5200, clamp(tone * .75f + vel * .45f - .1f, 0, 1)), sum = 0;
        int k = std::min(MOST, (int)(top / f));
        many = std::max(last, (k + 3) & ~3), last = (k + 3) & ~3;
        alignas(16) float a[MOST], b[MOST];
        for (int i = 0; i < many; i++) {
            float x = f * (i + 1);
            if (i >= k) { a[i] = b[i] = 0; continue; }
            float c = 1, s = 0, g = 1;
            for (int j = 0; j < 4; j++) {
                float ff = F[j] * F[j], p = (ff - x * x) / ff, q = x * B[j] / ff, u = c * p - s * q;
                s = c * q + s * p, c = u;
            }
            g = 1 / (c * c + s * s) / (i + 1.f) / std::sqrt(1 + (x / eff) * (x / eff)) / (1 + (x / m.dark) * (x / m.dark)) * std::fmin(1, (top - x) / 1200);
            a[i] = c * g, b[i] = -s * g, sum += a[i] * a[i] + b[i] * b[i];
        }
        gain = 1 / std::sqrt(sum + 1e-9f);
        for (int i = 0; i < many; i++) st[i] = (a[i] * gain - re[i]) * dt, sb[i] = (b[i] * gain - im[i]) * dt;
    }
    alignas(16) float st[MOST]{}, sb[MOST]{};
    float px = 1, py = 0, tx = 1, ty = 0;  // where the first overtone is on its circle, and its next step
    void step_to(float step) { float g = 1.5f - .5f * (px * px + py * py); px *= g, py *= g, tx = std::cos(TAU * step), ty = std::sin(TAU * step); }
    float sing() {  // all the overtones, four at a time
        float c = px * tx - py * ty, s = px * ty + py * tx, c2 = c * c - s * s, s2 = 2 * c * s, c3 = c2 * c - s2 * s, s3 = c2 * s + s2 * c, c4 = c2 * c2 - s2 * s2, s4 = 2 * c2 * s2;
        px = c, py = s;
        __m128 x = _mm_setr_ps(c, c2, c3, c4), y = _mm_setr_ps(s, s2, s3, s4), co = _mm_set1_ps(c4), si = _mm_set1_ps(s4), o = _mm_setzero_ps();
        for (int i = 0; i < many; i += 4) {
            __m128 a = _mm_add_ps(_mm_load_ps(re + i), _mm_load_ps(st + i)), b = _mm_add_ps(_mm_load_ps(im + i), _mm_load_ps(sb + i));
            _mm_store_ps(re + i, a), _mm_store_ps(im + i, b);
            o = _mm_add_ps(o, _mm_add_ps(_mm_mul_ps(a, y), _mm_mul_ps(b, x)));
            __m128 u = _mm_sub_ps(_mm_mul_ps(x, co), _mm_mul_ps(y, si));
            y = _mm_add_ps(_mm_mul_ps(x, si), _mm_mul_ps(y, co)), x = u;
        }
        alignas(16) float q[4];
        _mm_store_ps(q, o);
        return q[0] + q[1] + q[2] + q[3];
    }
    void voice(float* l, float* r, int k, float ratio, bool held) {
        static const Mouth M{430, 1900, 3900, 900, .34f}, E{860, 3500, 5400, 9000, .8f}, A{1460, 3050, 5400, 14000, 1}, HO{1000, 2050, 4900, 8000, .9f}, W{430, 980, 4000, 1500, .62f}, R{520, 1500, 3700, 1700, .7f}, I{700, 3300, 5200, 8000, .9f};
        float s = std::fmin(len, 1.1f), at = t * quirk;
        if (shut < 0 && t > .13f && (!held || (t > len && ring < .9f))) shut = 0;
        const Mouth& to = shut >= 0 ? W : kind == 2 ? (at < .16f ? R : at < .20f + .2f * s ? I : at < .30f + .5f * s ? A : HO) : at < .05f ? M : at < .05f + .16f * s ? E : at < .10f + .5f * s ? A : HO;
        float dt = k / rate, g = 1 - std::exp(-dt / (shut >= 0 ? .050f : kind == 2 ? .030f : at < .3f ? .026f : .09f));
        float wide = .86f + .28f * tone + .10f * (vel - .5f);  // how far it opens
        m.f1 += (to.f1 * wide - m.f1) * g, m.f2 += (to.f2 * wide - m.f2) * g, m.f3 += (to.f3 - m.f3) * g, m.dark += (to.dark - m.dark) * g, m.level += (to.level - m.level) * g;
        // the tune: scooped up into, over by a hair, held true, and let fall as the mouth shuts
        float close = shut >= 0 ? shut += dt, clamp(shut / (.16f + .10f * std::fmin(len, 1)), 0, 1) : 0, late = clamp((t - .35f) * 2.5f, 0, 1);
        if ((n.bits() & 63) == 0) lean = n();
        wander += (lean - wander) * std::fmin(1, dt * 9);
        shake += dt * (5.4f + quirk * .5f), shake -= (int)shake;
        float st0 = -scoop * std::exp(-at / .031f) + (kind == 2 ? 0 : .20f * vel * std::fmin(1, .4f + len)) * std::exp(-(at - .14f) * (at - .14f) * 260) - 1.0f * std::pow(close, 7.f) + .015f + .05f * wander + late * .11f * std::sin(TAU * shake);
        float rolls = 0;
        if (kind == 2) rolls = std::exp(-std::fmax(0, at - .18f - .30f * ring) * 14), roll += dt * (23 + 60 * std::fmin(at, .16f)), roll -= (int)roll;
        float wob = std::sin(TAU * roll), f = f0 * ratio * semis(st0 + rolls * wob * .7f) * (1 + n() * (.0022f + .006f * std::exp(-at * 18) + .006f * close));  // never quite steady: a throat, not a wave
        overtones(f, 13500, k);
        air1.set(m.f1 * size, 2.2f, rate), air2.set(std::fmin(m.f2 * size, 9000), 2.5f, rate);
        float want = m.level * (1 - close) * (1 - rolls * .72f * (.5f - .5f * wob)) * (.75f + .25f * vel), ease = 1 - std::exp(-1 / (rate * (kind == 2 ? .004f : .011f)));
        flutter += (n() - flutter) * std::fmin(1, dt * 90), want *= 1 + .22f * flutter;
        float breath = (.026f + .034f * tone) * (1 + 3 * std::exp(-at * 22) + 2 * close), pl = 1 - .12f * std::fmax(0, side), pr = 1 + .12f * std::fmin(0, side);
        step_to(f / rate);
        for (int i = 0; i < k; i++) {
            amp += (want - amp) * ease;
            float o = sing(), w = n();
            o = soft(o * .62f) * 1.25f + (air1(w).band * .7f + air2(w).band) * breath * (.7f + .3f * px);
            o *= amp * (kind == 2 ? .30f : .26f), l[i] += o * pl, r[i] += o * pr;
        }
        t += dt;
        if (close >= 1 && amp < 2e-4f) over = true;
    }

    // ── the purr: a hum in the chest, let through in soft pulses, breathing ──
    float pulse = 0, puls = 0, hit = 1, breathe = 0, beat = 25, open = 0;
    OnePole rub, rub2, rub3;
    void purr(float* l, float* r, int k, float ratio, bool held) {
        float dt = k / rate, f = f0 * ratio;
        breathe += dt / (breathe < .515f ? .73f / .515f : .69f / .485f) * quirk, breathe -= (int)breathe;
        bool in = breathe >= .515f;
        float where = in ? (breathe - .515f) / .485f : breathe / .515f, swell = std::pow(std::sin(PI * clamp(where, .012f, .988f)), .38f), want = held ? swell * (in ? .72f : 1) : 0, ease = 1 - std::exp(-1 / (rate * (held ? .03f : .07f)));
        m = {150 + 60 * tone, 340 + 200 * tone, 900 + 900 * tone, (in ? 520.f : 380.f) * std::exp2(tone * 2.4f), 1};
        overtones(f, 700 + m.dark * 2, k);
        rub.low((in ? 1500 : 800) * std::exp2((tone - .4f) * 2.2f), rate), rub2.low(170, rate), rub3.low((in ? 3200 : 2200) * std::exp2((tone - .4f) * 2), rate);
        step_to(f / rate);
        float ps = beat * ratio * (in ? 1.035f : .985f) / rate, tight = mix(14, 3, ring), k2 = 1 - std::exp(-TAU * 95 / rate), deep = mix(.97f, .55f, ring * ring), tall = .55f + .16f * tight;
        for (int i = 0; i < k; i++) {
            pulse += ps;
            if (pulse >= 1) pulse -= 1, hit = .82f + .3f * n.up();
            puls += (hit * std::exp(-pulse * tight) * tall - puls) * k2, amp += (want - amp) * ease;
            float w = rub3.lp(rub.lp(n())) * 1.25f, g = 1 - deep + deep * puls;
            float o = soft(sing() * .8f) * g * .30f + (w - rub2.lp(w)) * puls * (in ? .34f : .20f) * (.35f + .9f * tone);
            o *= amp * 1.5f, l[i] += o, r[i] += o;
            // the breath itself is a little to each side
            float a = n() * .010f * amp * puls * tone; l[i] += a, r[i] -= a;
        }
        t += dt;
        if (!held && amp < 2e-4f) over = true;
    }

    // ── what rings: bells, bowls ──
    alignas(16) float x[MODES]{}, y[MODES]{}, c[MODES]{}, s[MODES]{}, hz[MODES]{}, fall[MODES]{}, a[MODES]{}, pan[MODES]{};
    int modes = 0, shots = 0, loose = MODES;
    float bent = 1, next = 0, gap = 0, power = 0, damp = 1;
    void mode(float f, float loud, float t60, float where) {
        if (modes >= MODES || f > rate * .44f) return;
        x[modes] = y[modes] = 0, hz[modes] = f, a[modes] = loud, pan[modes] = where, fall[modes] = std::exp(-6.9f / (t60 * rate)), modes++;
    }
    void tune(float ratio) {
        bent = ratio;
        for (int i = 0; i < modes; i++) { float w = TAU * std::fmin(hz[i] * ratio, rate * .47f) / rate; c[i] = std::cos(w) * fall[i], s[i] = std::sin(w) * fall[i]; }
    }
    void strike(float power_) { for (int i = 0; i < std::min(modes, loose); i++) x[i] += a[i] * power_ * (i < 2 ? 1 : .7f + .5f * n()); }  // starts at nothing, so it never clicks
    float ringing(float& right) {
        float o = 0, p = 0;
        for (int i = 0; i < modes; i++) {
            float u = x[i] * c[i] - y[i] * s[i];
            y[i] = x[i] * s[i] + y[i] * c[i], x[i] = u, o += y[i] * (1 - pan[i]), p += y[i] * (1 + pan[i]);
        }
        right = p;
        return o;
    }
    float left() const { float e = 0; for (int i = 0; i < modes; i++) e = std::fmax(e, x[i] * x[i] + y[i] * y[i]); return e; }
    void pellet() {  // the little ball inside, bouncing less and less
        if (shots <= 0) return;
        if ((next -= 1 / rate) > 0) return;
        strike(power * (.55f + .45f * n.up())), shots--, power *= .72f, next = gap * (.6f + .8f * n.up()), gap *= 1.07f;
    }
    void bell(float* l, float* r, int k, float ratio, bool held) {
        if (std::fabs(ratio / bent - 1) > 2e-5f) tune(ratio);
        float off = held ? 1 : std::exp(-1 / (rate * (.10f + 1.1f * ring)));
        for (int i = 0; i < k; i++) {
            pellet();
            float q, o = ringing(q);
            damp *= off;
            float w = tick(n() * (amp *= gain)).band * .5f;
            l[i] += (o + w) * damp, r[i] += (q + w) * damp;
        }
        t += k / rate;
        if (shots <= 0 && left() * damp * damp < 1e-9f) over = true;
    }
    Svf tick;

    // ── the kit: paws, claws, a bowl, a scratching post, a box, a jar of biscuits ──
    struct Hit { float f, drop, pd, d, body, hz, q, nd, noise, late, ridge, claw, claw_hz, grains, grain_hz, gd; int kind, pats; };
    Hit h{};
    float na = 0, ba = 0, dr = 0, cl = 0, gr = 0, ga = 0, ck = 0, speed = 1;
    Svf nf, cf, gf, gf2;
    void set(int key) {
        //                     thump: Hz, falls, in, lasts, loud | rub: Hz, sharp, lasts, loud, swells, ridges | claw, Hz | bits a second, Hz, last | rub: 0 low 1 band 2 high, pats
        static const Hit all[12] = {
            {52, 2.8f, .016f, .34f, 1.3f,   420, .7f, .035f, 1.0f, 0, 0,   .8f, 1900, 0, 0, 0, 0, 0},        // kick: a big soft paw on the floorboards
            {410, .3f, .004f, .05f, .75f,   2600, 2.2f, .026f, 1.1f, 0, 0, 1.5f, 3400, 0, 0, 0, 1, 0},         // rim: one claw on wood
            {186, .55f, .012f, .15f, .95f,  3000, .5f, .19f, 2.1f, 0, 34, 1.1f, 4300, 0, 0, 0, 1, 0},        // snare: a swipe down the scratching post
            {240, .3f, .006f, .05f, .16f,   1250, 1.0f, .13f, 4.2f, 0, 0, .3f, 2600, 0, 0, 0, 1, 3},        // clap: three pats, not quite together
            {620, .5f, .003f, .035f, .30f,  2300, 3.2f, .044f, 1.5f, 0, 0, .8f, 5200, 0, 0, 0, 1, 0},         // snap: a claw let go of the rope
            {78, .9f, .03f, .36f, .95f,     330, .9f, .06f, .9f, 0, 0,     .5f, 1500, 0, 0, 0, 0, 0},        // low tom: landing in the big box
            {0, 0, 1, 1, 0,                 9000, .7f, .035f, .34f, 0, 0,  .7f, 7600, 0, 0, 0, 2, 0},        // hat: the collar, once
            {142, .7f, .02f, .24f, .90f,    560, .9f, .05f, 1.0f, 0, 0,    .7f, 1900, 0, 0, 0, 0, 0},         // tom: the small box
            {0, 0, 1, 1, 0,                 6200, .8f, .085f, .75f, .024f, 0, 0, 0, 900, 5200, .085f, 2, 0},  // shaker: the biscuit jar
            {0, 0, 1, 1, 0,                 3000, 1.0f, .012f, .35f, 0, 0, .35f, 4200, 0, 0, 0, 1, 0},        // perc: the food bowl
            {0, 0, 1, 1, 0,                 8600, .7f, .16f, .20f, 0, 0,   .7f, 7600, 0, 0, 0, 2, 0},        // open hat: the collar, shaken
            {120, .6f, .02f, .18f, .35f,    5200, .5f, .60f, .24f, 0, 0,   .5f, 3600, 160, 6400, .35f, 2, 0},  // crash: something off the shelf
        };
        h = all[key], modes = 0, shots = 0, loose = MODES, speed = semis(n() * .25f);
        float last_ = std::exp2((ring - .5f) * 2.6f), up = std::exp2((tone - .5f) * 1.3f + (vel - .75f) * .5f);
        h.d *= last_, h.nd *= last_, h.gd *= last_, h.hz *= up, h.claw_hz *= up, h.grain_hz *= up;
        nf.clear(), cf.clear(), gf.clear(), gf2.clear();
        nf.set(h.hz * (1 + .06f * n()), h.q, rate);
        if (h.claw > 0) cf.set(h.claw_hz * (1 + .05f * n()), 3, rate);
        if (h.grains > 0) gf.set(h.grain_hz, 5, rate), gf2.set(h.grain_hz * 1.62f, 6, rate);
        ph = 0, na = 1, ba = 1, dr = 1, cl = h.claw, ga = 1, gr = 0, ck = 1;
        auto jingle = [&](float f, float loud, float t60, int hits, float every) {
            static const float q[8] = {1, 1.012f, 2.12f, 2.16f, 2.60f, 3.32f, 3.36f, 3.92f}, g[8] = {.5f, .4f, .9f, .6f, .8f, .6f, .4f, .4f};
            for (int i = 0; i < 8; i++) mode(f * q[i] * (1 + .006f * n()), g[i] * loud, t60 / (1 + i * .10f), i & 1 ? .45f : -.45f);
            shots = hits, gap = every, power = 1, next = 0;
        };
        if (key == 6) jingle(3150 * up, .30f, .085f * last_, 2, .011f);
        if (key == 10) jingle(3000 * up, .19f, .42f * last_, 7, .036f);
        if (key == 11) jingle(2350 * up, .10f, 1.3f * last_, 9, .045f);
        if (key == 9 || key == 11) {  // the bowl: a thin steel dish, its first ring in pairs
            static const float q[6] = {1, 1.009f, 2.42f, 2.44f, 4.17f, 6.22f}, g[6] = {.30f, .20f, .20f, .14f, .10f, .05f};
            for (int i = 0; i < 6; i++) mode((key == 9 ? 1046.5f : 1318.5f) * q[i], g[i] * (key == 9 ? 1.25f : .6f), (key == 9 ? .62f : 1.1f) * last_ / (1 + i * .16f), i & 1 ? .25f : -.25f);
            strike(1), loose = key == 9 ? modes : 8;  // the ball in the bell doesn't hit the bowl again
        }
        tune(1);
    }
    void kit(float* l, float* r, int k) {
        const float db_ = std::exp(-6.9f / (h.d * rate)), dn = std::exp(-6.9f / (h.nd * rate)), dd = std::exp(-1 / (h.pd * rate)), dc = std::exp(-1 / (.0022f * rate)), dg = h.gd > 0 ? std::exp(-6.9f / (h.gd * rate)) : 0, loud = .5f * (.55f + .45f * vel);
        for (int i = 0; i < k; i++) {
            float o = 0, p = 0;
            if (h.body > 0 && ba > 1e-4f) {
                ph += h.f * speed * (1 + h.drop * (.6f + .4f * vel) * dr) / rate, ph -= (int)ph;
                float v = std::sin(TAU * ph);
                o += soft(v * 1.5f) * ba * h.body * 1.05f, ba *= db_, dr *= dd;
            }
            if (na > 1e-4f) {
                auto q = nf(n());
                float e = na;
                if (h.pats) { int c_ = (int)(t / .0115f); e = c_ < h.pats ? std::exp(-(t - c_ * .0115f) * 300) * (.6f + .2f * c_) : na; if (c_ >= h.pats) na *= dn; }
                else na *= dn;
                if (h.late > 0) e *= std::fmin(1, t / h.late);
                if (h.ridge > 0) { float v = t * h.ridge * (1 + 1.4f * std::exp(-t * 14)); v -= (int)v; e *= .45f + .75f * std::exp(-v * 3.2f); }  // the claws catch each turn of the rope
                o += (h.kind == 0 ? q.low * 1.6f : h.kind == 1 ? q.band : q.high * .8f) * e * h.noise;
            }
            if (cl > 1e-4f) o += cf(n() * cl).band * 1.3f, cl *= dc;
            if (h.grains > 0 && ga > 1e-4f) {
                if (n.up() < h.grains / rate) gr = n() * (h.body > 0 ? 2 : 6);
                float e = ga * (h.late > 0 ? std::fmin(1, t / h.late) : 1), v = gf(gr * e).band, w = gf2(gr * e).band;
                gr *= .6f, ga *= dg, o += v, p += (v - w) * .5f;
            }
            if (modes) { pellet(); float q, v = ringing(q); p += (q - v) * .5f, o += (q + v) * .5f; }
            t += 1 / rate, o *= std::fmin(1, t * 4000);
            l[i] += (o - p) * loud, r[i] += (o + p) * loud;
        }
        if (std::fmax(std::fmax(h.body > 0 ? ba : 0, na), std::fmax(cl, h.grains > 0 ? ga : 0)) < 2e-4f && shots <= 0 && left() < 1e-8f) over = true;
    }

    void start(int which, float note, float vel_, float tone_, float ring_, float rate_, uint32_t seed) {
        bool on = !over && down && kind == which && (which == 0 || which == 2);  // one line sung on: it goes on from the mouth as it is
        kind = which, rate = rate_, f0 = key_hz(note), vel = clamp(vel_, 0, 1), tone = tone_, ring = ring_, n.s = seed * 2654435761u | 1, t = 0, over = false, down = true;
        for (int i = 0; i < 4; i++) n.bits();
        if (which == 4) return set((((int)std::lround(note)) % 12 + 12) % 12);
        if (which == 3) {  // the first pair of rings carries the note, the rest is the shell of a small round bell
            static const float q[10] = {1, 1.0016f, 2.12f, 2.127f, 2.60f, 3.32f, 3.33f, 3.92f, 5.1f, 6.4f}, g[10] = {1, .45f, .30f, .20f, .26f, .20f, .12f, .14f, .09f, .05f};
            modes = 0, loose = MODES;
            float life = 2.3f * std::exp2((ring - .5f) * 3.2f) * std::exp2(-(note - 72) / 40);
            for (int i = 0; i < 10; i++) { float loud = g[i] * std::pow(q[i], (tone - .5f) * 1.7f) * (i < 2 ? 1 : mix(.45f, 1.1f, vel)) * .30f; mode(f0 * q[i], loud, std::fmax(.05f, life / std::pow(q[i], .75f)), i < 2 ? 0 : i & 1 ? .4f : -.4f); }
            damp = 1, shots = 3 + (int)(vel * 5), gap = .050f * (.8f + .4f * n.up()), power = 1, next = 0, bent = 0;
            tune(1), strike(1), power = .20f + .22f * vel, next = gap;
            amp = .5f * vel * (.4f + tone), gain = std::exp(-1 / (.0016f * rate)), tick.clear(), tick.set(clamp(f0 * 4, 3000, 9000), 1.2f, rate);
            return;
        }
        if (!on) std::memset(re, 0, sizeof re), std::memset(im, 0, sizeof im), last = 0, px = 1, py = 0, amp = 0, air1.clear(), air2.clear();
        due = 0, side = n(), quirk = 1 + .10f * n(), shut = -1, wander = lean = 0, shake = n.up(), roll = 0;
        if (which == 1) {
            while (f0 > 208) f0 *= .5f;  // it sits in the chest, whatever key is played
            while (f0 < 38) f0 *= 2;
            beat = f0 / std::fmax(1, std::round(f0 / 25)), size = 1, pulse = 0, hit = 1, puls = 0, breathe = .02f, quirk = 1 + .02f * n(), rub.z = rub2.z = rub3.z = 0;
            return;
        }
        size = std::exp2(clamp((note - 72) / 60, -.45f, .35f)) * (1 + .03f * n());  // a low voice comes from a bigger cat
        len = (which == 2 ? .16f : .2f) * std::exp2(ring * 4.4f), scoop = (which == 2 ? 6.5f : 3.2f) * (1 + .2f * n());
        if (!on) m = which == 2 ? Mouth{480, 1400, 3600, 1200, .5f} : Mouth{430, 1900, 3900, 700, .25f};
        else scoop = 0;
    }
    void run(float* l, float* r, int k, float ratio, bool held) {
        if (over) return;
        down = held;
        if (kind == 4) kit(l, r, k);
        else if (kind == 3) bell(l, r, k, ratio, held);
        else if (kind == 1) purr(l, r, k, ratio, held);
        else voice(l, r, k, ratio, held);
    }
    bool done() const { return over; }
};
