// The orchestra: 1 Violins … 28 Orchestra kit, by their place in STAGE (defs.h).
// What is bowed or blown is up to sixteen players, at four desks of four. Every player has their own tuning, drift,
// vibrato and entry; every desk its own instruments, whose bodies ring at fixed pitches whatever the note. How loud
// it is played decides how bright it is, the most for brass, whose high overtones only come with force. What is
// struck is made of its overtones (body.h). Nothing here is a recording.
#pragma once
#include <xmmintrin.h>
#include "body.h"

struct StageThing {
    enum How { LONG, SLOW, SHORT, PLUCK, TREMOLO, SWELL, SFORZANDO, TRILL, MUTED };
    enum Family { BOW, BRASS, REED, FLUTE };
    struct Kind {
        Family of;
        float f[4], q[4], g[4];     // where the body rings, how sharply, and how loud (dB)
        float direct, pulse;        // what reaches the ear past the body; 0 a saw, .5 a hollow square, little: a thin reed
        float dark, open, force;    // the brightest it gets, softly and with all force, and how late that comes
        float air, air_hz, up, down, shake, level;
    };
    static const Kind& kind_of(int i) {
        static const Kind all[] = {
            // 0 violin, 1 viola, 2 cello, 3 bass
            {BOW, {285, 520, 1150, 2900}, {5, 4, 2.2f, 1.6f}, {0, 1.5f, 0, 3.5f}, .80f, 0, 1500, 11000, 1.2f, .10f, 5200, .085f, .16f, 21, 1},
            {BOW, {225, 400, 900, 2100}, {5, 4, 2.2f, 1.7f}, {0, 2, 1, 1.5f}, .68f, 0, 1200, 8600, 1.2f, .10f, 4200, .095f, .18f, 18, 1},
            {BOW, {105, 210, 560, 1500}, {4.5f, 4, 2.4f, 1.6f}, {1, 2.5f, 1, 0}, .48f, 0, 900, 7000, 1.2f, .09f, 3300, .10f, .20f, 16, 1},
            {BOW, {62, 118, 330, 900}, {4, 4, 2.4f, 1.6f}, {2, 3, 1, -2}, .42f, 0, 600, 4300, 1.2f, .08f, 2400, .12f, .24f, 10, 1.1f},
            // 4 flute, 5 piccolo
            {FLUTE, {620, 1250, 2300, 4200}, {1.4f, 1.4f, 1.4f, 1.4f}, {0, -7, -13, -18}, .30f, 0, 500, 3600, 1.4f, .30f, 3400, .055f, .09f, 14, 1},
            {FLUTE, {1200, 2400, 4200, 7000}, {1.4f, 1.4f, 1.4f, 1.4f}, {0, -7, -13, -18}, .30f, 0, 900, 5600, 1.4f, .26f, 5600, .045f, .08f, 12, .9f},
            // 6 oboe, 7 cor anglais, 8 clarinet, 9 bassoon
            {REED, {560, 1150, 2850, 4600}, {2.4f, 3.6f, 3.2f, 3}, {-6, 4, 0, -9}, .13f, .07f, 1900, 7200, 1.1f, .03f, 4800, .035f, .07f, 12, 1},
            {REED, {420, 930, 2150, 3600}, {2.4f, 3.6f, 3.2f, 3}, {-3, 4, -3, -13}, .14f, .07f, 1400, 5400, 1.1f, .03f, 3800, .04f, .08f, 12, 1},
            {REED, {380, 1450, 2500, 3700}, {1.2f, 2.6f, 2.4f, 2.4f}, {0, -5, -9, -11}, .30f, .46f, 700, 5200, 1.3f, .04f, 3600, .04f, .08f, 5, .8f},
            {REED, {270, 450, 1150, 2100}, {2, 3.4f, 3, 3}, {-3, 5, -4, -11}, .15f, .075f, 850, 3900, 1.1f, .04f, 2400, .035f, .08f, 7, 1.1f},
            // 10 horn, 11 trumpet, 12 trombone, 13 tuba
            {BRASS, {330, 480, 780, 1650}, {2, 2.2f, 2, 1.8f}, {2, 3, -2, -8}, .22f, .07f, 380, 3400, 1.9f, .05f, 1300, .055f, .12f, 5, 1.1f},
            {BRASS, {620, 1250, 2350, 4200}, {1.8f, 2.4f, 2.2f, 2}, {-2, 3, 1, -6}, .30f, .05f, 750, 9800, 1.7f, .05f, 3600, .03f, .08f, 9, 1},
            {BRASS, {290, 540, 1450, 2600}, {2, 2.2f, 2, 2}, {0, 3, -1, -6}, .30f, .045f, 430, 7200, 1.9f, .05f, 2100, .04f, .10f, 6, 1.1f},
            {BRASS, {110, 235, 420, 900}, {2, 2.2f, 2, 2}, {2, 3, -2, -10}, .30f, .07f, 230, 2500, 1.9f, .06f, 900, .05f, .12f, 4, 1.25f},
        };
        return all[i];
    }

    static constexpr int DESKS = 4, P = 4, ALL = DESKS * P;
    int which = 0, how = 0, desks = 0, tick = 0;
    bool struck = false, off = false, over = true;
    float rate = 48000, hz = 220, note = 60, vel = 1, tone = .5f, ring = .5f, size = .5f, air = .4f, shake = .5f, t = 0, gone = 0, gain = 1;
    Noise rnd;
    float from(float a, float b) { return a + (b - a) * rnd.up(); }

    alignas(16) float ph[ALL]{}, step[ALL]{}, amp[ALL]{}, amp1[ALL]{}, second[ALL]{};
    float cents[ALL]{}, drift[ALL]{}, vp[ALL]{}, vr[ALL]{}, late[ALL]{}, weight[ALL]{}, stroke[ALL]{}, stroke_r[ALL]{}, oct[DESKS]{};
    struct Desk {
        const Kind* k = nullptr;
        Svf low, low2, hiss;
        alignas(16) float a[4]{}, b[4]{}, c1[4]{}, c2[4]{}, c3[4]{}, out[4]{};
        float pl = .7f, pr = .7f, nph = 0, dir = 0;
    } desk[DESKS];

    // ── what is struck ──
    Body bank;
    struct Hiss { float amp = 0, fall = 0, up = 1, k = 1; int type = 0; Svf f; } hiss[3];
    int hisses = 0;
    float again = 0, thump = 0, thump_p = 0, thump_hz = 0, thump_to = 0, thump_fall = 0, blows = 0;
    float base_re[Body::MOST]{};

    /** which: its place in STAGE. how: in STAGE_HOW. All of vel, tone, ring, size, air and shake are 0..1. */
    void start(int w, int h, float key, float v, float to, float ri, float si, float ai, float sh, float sr, uint32_t seed) {
        which = w, how = h, note = key, vel = v, tone = to, ring = ri, size = si, air = ai, shake = sh, rate = sr, rnd.s = seed | 1;
        hz = key_hz(key), t = gone = 0, off = false, over = false, struck = w >= 23, tick = 0;
        if (struck) return strike();
        // who plays: solos have one player at one desk; sections four desks, some of them of several instruments
        static const int solo[23] = {-1, -1, -1, -1, -1, -1, 0, 2, 4, 5, 6, 7, 8, 9, 10, -1, 11, -1, -1, 13, -1, -1, -1};
        int who[DESKS] = {0, 0, 0, 0}, each = 4;
        float o[DESKS] = {1, 1, 1, 1};
        auto seat = [&](int a, int b, int c, int d) { who[0] = a, who[1] = b, who[2] = c, who[3] = d; };
        desks = DESKS;
        if (int s = solo[w]; s >= 0) who[0] = s, desks = 1, each = 1;
        else switch (w) {
            case 1: break;
            case 2: seat(1, 1, 1, 1); break;
            case 3: seat(2, 2, 2, 2); break;
            case 4: seat(3, 3, 3, 3); each = 3; break;
            case 5: if (key >= 67) seat(0, 0, 0, 1); else if (key >= 55) seat(0, 1, 1, 2); else if (key >= 43) seat(1, 2, 2, 3); else seat(2, 2, 3, 3); break;
            case 15: seat(10, 10, 10, 10), each = 1 + (size > .3f); break;
            case 17: seat(11, 11, 11, 11), each = 1 + (size > .6f); break;
            case 18: seat(12, 12, 12, 12), each = 1 + (size > .5f); break;
            case 20: seat(12, 12, 13, 12), each = 2, o[2] = key >= 48 ? .5f : 1; break;
            case 21: if (key >= 64) seat(11, 11, 10, 12); else if (key >= 50) seat(10, 11, 12, 12); else seat(12, 10, 13, 12); each = 2; break;
            case 22: if (key >= 72) seat(4, 6, 8, 4); else if (key >= 58) seat(4, 6, 8, 7); else seat(8, 7, 9, 9); each = 1 + (size > .6f); break;
            default: break;
        }
        static const float place[DESKS] = {-.62f, -.2f, .24f, .6f};
        const float spread = desks == 1 ? 0 : mix(3, 17, size), tardy = desks == 1 ? 0 : mix(.004f, .045f, size) * (how == SHORT || how == PLUCK ? .35f : 1);
        float sum = 0, all = 0;
        int n = 0;
        for (int d = 0; d < desks; d++) {
            Desk& k = desk[d];
            k = {}, k.k = &kind_of(who[d]), oct[d] = o[d];
            float pan = desks == 1 ? 0 : place[d] * mix(.55f, 1, size);
            k.pl = std::sqrt(.5f * (1 - pan)), k.pr = std::sqrt(.5f * (1 + pan)), k.nph = rnd.up();
            for (int i = 0; i < P; i++) {
                int p = d * P + i;
                bool plays = i < each;
                cents[p] = plays ? from(-1, 1) : 0, cents[p] *= (.4f + .6f * std::fabs(cents[p])) * spread;
                weight[p] = plays ? from(.8f, 1.15f) : 0, sum += cents[p] * weight[p], all += weight[p], n += plays;
                ph[p] = rnd.up(), vp[p] = rnd.up(), vr[p] = from(4.9f, 6.1f), drift[p] = 0, late[p] = plays ? from(0, 1) * tardy : 0;
                amp[p] = amp1[p] = 0, stroke[p] = rnd.up(), stroke_r[p] = from(10.5f, 14), second[p] = 0;
            }
            bodies(k, how == MUTED);
        }
        for (int p = 0; p < desks * P; p++) cents[p] -= sum / all;
        gain = 1 / std::pow((float)n, .55f) * mix(.55f, 1, vel);
    }
    void bodies(Desk& d, bool muted) {  // no two instruments ring quite alike
        for (int i = 0; i < 4; i++) {
            float f = clamp(d.k->f[i] * from(.95f, 1.05f), 30, rate * .4f), g0 = d.k->g[i];
            if (muted) g0 += d.k->of == BRASS ? (i == 2 ? 7.f : i == 0 ? -9.f : -2.f) : i == 3 ? -9.f : i == 1 ? 1.f : -1.f;
            float g = std::tan(PI * f / rate), kk = 1 / d.k->q[i];
            d.c1[i] = 1 / (1 + g * (g + kk)), d.c2[i] = g * d.c1[i], d.c3[i] = g * d.c2[i], d.out[i] = kk * db(g0) * (i & 1 && d.k->of != BOW ? -1 : 1);
        }
        d.dir = d.k->direct * (muted ? .5f : 1);
    }
    /** How loud it is played right now, 0..1: this is what the bow or the breath does. */
    float play(const Kind& k, float at) const {
        float up = k.up * mix(1.7f, .55f, vel), x = 1 - std::exp(-at / up);
        switch (how) {
            case SLOW: return 1 - std::exp(-at / mix(.35f, 1.3f, ring));
            case SHORT: return x * (at < .05f + ring * .16f ? 1.12f : 1.12f * std::exp(-(at - .05f - ring * .16f) / (.035f + ring * .07f)));
            case PLUCK: return std::exp(-at / ((k.of == BOW ? .16f : .05f) * std::exp2((60 - note) / 26) * std::exp2(ring * 3 - 1.5f)));
            case SWELL: { float w = clamp(at / (.5f + ring * ring * 7.5f), 0, 1); return .05f + .95f * w * w * (1.6f - .6f * w); }
            case SFORZANDO: { float w = clamp((at - .25f) / (.6f + ring * 4), 0, 1); return x * (.22f + .95f * std::exp(-at / .13f) + .75f * w * w); }
            default: return x * (1 + .18f * vel * std::exp(-at / .09f));
        }
    }
    void run(float* l, float* r, int n, float ratio, bool held) {
        if (over) return;
        if (struck) return ringing(l, r, n, ratio, held);
        const float dt = n / rate;
        if (!held && !off) off = true, gone = 0;
        gone += dt;
        const float strong = clamp(tone * .85f + (vel - .55f) * .55f + .08f, 0, 1);
        float loudest = 0;
        for (int g = 0; g < desks; g++) {
            Desk& d = desk[g];
            const Kind& k = *d.k;
            const bool pluck = how == PLUCK && k.of == BOW;
            float down = k.down * mix(.5f, 2.6f, ring) * (how == SHORT || how == PLUCK ? .5f : 1), lift = off ? std::exp(-gone / down) : 1, top = 0;
            float loud = play(k, t) * lift, trill = 0;
            if (how == TRILL) { float at = t * 6.8f + g * .11f; trill = t > .12f && std::fmod(at, 1.f) > .5f ? 1 : 0; }
            for (int i = g * P; i < g * P + P; i++) {
                if (weight[i] <= 0) continue;
                drift[i] += ((k.of == BOW ? 46 : 26) * rnd() - drift[i]) * std::fmin(1, dt * 8);
                vp[i] += vr[i] * (1 + .005f * drift[i]) * dt, vp[i] -= (int)vp[i];
                float grow = clamp((t - .16f) * 2.4f, 0, 1), scoop = k.of == BRASS ? 55 : k.of == BOW ? 14 : 22;
                second[i] += (trill * 200 - second[i]) * std::fmin(1, dt * 90);
                float c = cents[i] + drift[i] * mix(.35f, 1, size) + (pluck ? 0 : k.shake * shake * 1.7f * std::sin(TAU * vp[i]) * grow) - (pluck ? -9 * std::exp(-t / .03f) : scoop * std::exp(-t / .03f)) + second[i];
                step[i] = std::fmin(.4f, hz * oct[g] * ratio * std::exp2(c / 1200) / rate);
                float to = t >= late[i] ? weight[i] * play(k, t - late[i]) * lift : 0;
                if (how == TREMOLO) {  // the bow goes to and fro, each player at their own speed; breath flutters
                    stroke[i] += (k.of == BOW ? stroke_r[i] : 23.f) * dt, stroke[i] -= (int)stroke[i];
                    to *= k.of == BOW ? .30f + .95f * std::pow(std::fabs(std::sin(PI * stroke[i])), .7f) : .45f + .6f * (.5f + .5f * std::sin(TAU * stroke[i]));
                } else if (k.of == FLUTE || desks == 1) to *= 1 + .09f * shake * std::sin(TAU * vp[i] + 1) * grow;
                amp1[i] = pluck && t <= late[i] + dt ? to : amp[i] + (to - amp[i]) * std::fmin(1, dt * (how == PLUCK || how == SHORT ? 900 : 260));
                top = std::fmax(top, amp1[i]);
            }
            loudest = std::fmax(loudest, top);
            float bright = strong * std::fmin(1.1f, loud * (how == PLUCK ? .9f : 1));
            float fc = mix(k.dark, k.open, std::pow(clamp(bright, 0, 1), k.force)) * (how == MUTED ? .55f : 1) + (pluck ? 2600 * strong * std::exp(-t / .018f) : 0);
            fc = std::fmax(fc, hz * oct[g] * ratio * (k.of == FLUTE ? .9f : 1.25f));
            d.low.set(fc, .62f, rate), d.low2.set(fc * (k.of == BRASS ? 1.35f : 2.1f), .7f, rate), d.hiss.set(k.air_hz * (k.of == BOW ? 1 : clamp(hz / 520, .7f, 1.6f)), .7f, rate);
            float breath = k.air * air * air * 4.5f * (pluck ? 0 : std::pow(std::fmax(loud, 0), .6f)) * (.30f + 1.5f * std::exp(-t / (k.of == BOW ? .06f : .035f))) * mix(1.25f, .75f, strong);
            if (pluck) breath = k.air * air * 3 * std::exp(-t / .006f);
            desk_run(d, g, l, r, n, breath);
        }
        t += dt;
        if ((off && loudest < 1e-4f) || (t > .3f && (how == SHORT || how == PLUCK) && loudest < 1e-4f)) over = true;
    }
    void desk_run(Desk& d, int g, float* l, float* r, int n, float breath) {
        const Kind& k = *d.k;
        const __m128 one = _mm_set1_ps(1), two = _mm_set1_ps(2), zero = _mm_setzero_ps(), w = _mm_set1_ps(k.pulse);
        int b = g * P;
        __m128 p = _mm_load_ps(ph + b), s = _mm_load_ps(step + b), inv = _mm_div_ps(one, s), a = _mm_load_ps(amp + b), da = _mm_mul_ps(_mm_sub_ps(_mm_load_ps(amp1 + b), a), _mm_set1_ps(1.f / n));
        __m128 x1 = _mm_load_ps(d.a), x2 = _mm_load_ps(d.b), c1 = _mm_load_ps(d.c1), c2 = _mm_load_ps(d.c2), c3 = _mm_load_ps(d.c3), out = _mm_load_ps(d.out);
        auto saw = [&](__m128 q) {  // its corner rounded off
            __m128 x = _mm_max_ps(zero, _mm_sub_ps(one, _mm_mul_ps(q, inv))), y = _mm_max_ps(zero, _mm_sub_ps(one, _mm_mul_ps(_mm_sub_ps(one, q), inv)));
            return _mm_add_ps(_mm_sub_ps(_mm_add_ps(q, q), one), _mm_sub_ps(_mm_mul_ps(x, x), _mm_mul_ps(y, y)));
        };
        auto add = [](__m128 v) { v = _mm_add_ps(v, _mm_movehl_ps(v, v)); return _mm_cvtss_f32(_mm_add_ss(v, _mm_shuffle_ps(v, v, 1))); };
        const float narrow = k.pulse > 0 ? (k.pulse < .3f ? .47f / std::sqrt(k.pulse) : .8f) : 1, bow = k.of == BOW ? 1.f : 0.f, pitch = step[b];
        for (int i = 0; i < n; i++) {
            p = _mm_add_ps(p, s), p = _mm_sub_ps(p, _mm_and_ps(_mm_cmpge_ps(p, one), one));
            a = _mm_add_ps(a, da);
            __m128 v = saw(p);
            if (k.pulse > 0) { __m128 q = _mm_add_ps(p, w); q = _mm_sub_ps(q, _mm_and_ps(_mm_cmpge_ps(q, one), one)), v = _mm_sub_ps(v, saw(q)); }
            float x = add(_mm_mul_ps(v, a)) * narrow;
            x = d.low2(d.low(x).low).low;
            d.nph += pitch, d.nph -= (int)d.nph;
            x += d.hiss(rnd()).band * breath * (1 - bow * .75f * d.nph);
            __m128 v3 = _mm_sub_ps(_mm_set1_ps(x), x2), v1 = _mm_add_ps(_mm_mul_ps(c1, x1), _mm_mul_ps(c2, v3)), v2 = _mm_add_ps(x2, _mm_add_ps(_mm_mul_ps(c2, x1), _mm_mul_ps(c3, v3)));
            x1 = _mm_sub_ps(_mm_mul_ps(two, v1), x1), x2 = _mm_sub_ps(_mm_mul_ps(two, v2), x2);
            float y = (add(_mm_mul_ps(v1, out)) + x * d.dir) * gain * k.level;
            l[i] += y * d.pl, r[i] += y * d.pr;
        }
        _mm_store_ps(ph + b, p), _mm_store_ps(amp + b, _mm_load_ps(amp1 + b)), _mm_store_ps(d.a, x1), _mm_store_ps(d.b, x2);
    }

    // ── struck: 23 timpani, 24 celesta, 25 glockenspiel, 26 xylophone, 27 tubular bells, 28 the kit ──
    void modes(std::initializer_list<std::pair<float, float>> all, float f, float life, float slope, float wide) {
        int i = 0;
        float hard = clamp(tone * .8f + vel * .5f - .15f, .03f, 1.1f);
        for (auto [q, a] : all) {
            float tilt = q > 1 ? std::pow(q, (hard - .72f) * 1.5f) : 1;
            bank.add(f * q * (1 + .0008f * rnd()), a * tilt, life / std::pow(std::fmax(q, 1), slope), (i++ & 1 ? wide : -wide) + clamp((note - 66) / 60, -.4f, .4f));
        }
    }
    void metal(int many, float lo, float hi, float a, float life, float wide) {  // a sheet of metal: overtones everywhere
        for (int i = 0; i < many; i++) {
            float f = lo * std::pow(hi / lo, (i + rnd.up()) / many);
            bank.add(f, a * from(.35f, 1) / std::sqrt((float)many), life * from(.45f, 1) * std::pow(lo / f, .35f), rnd() * wide);
        }
    }
    void noise(float a, float t60, float f, float q, int type, float up = 0) {
        if (hisses >= 3) return;
        Hiss& h = hiss[hisses++];
        h.amp = a, h.fall = std::exp(-6.9f / (t60 * rate)), h.k = up > 0 ? 0 : 1, h.up = up > 0 ? 1 / (up * rate) : 1, h.type = type, h.f = {}, h.f.set(f, q, rate);
    }
    void boom(float a, float f, float to, float t60) { thump = a, thump_hz = f, thump_to = to, thump_p = 0, thump_fall = std::exp(-6.9f / (t60 * rate)); }
    void strike() {
        float life = std::exp2((ring - .5f) * 3.2f) * (how == SHORT || how == PLUCK ? .22f : how == MUTED ? .4f : 1), f = hz, hard = clamp(tone * .7f + vel * .5f, 0, 1), v = mix(.4f, 1, vel);
        bank.rate = rate, bank.n = 0, bank.noise.s = rnd.bits() | 1, bank.soft_in = 0, bank.soft_k = 1, bank.bark = 0, bank.drop = 0, bank.knock = 0;
        std::memset(bank.l, 0, sizeof bank.l), std::memset(bank.r, 0, sizeof bank.r);
        hisses = 0, thump = 0, blows = 0;
        auto knock = [&](float at, float wide, float a) { bank.knock = a, bank.knock_fall = std::exp(-1 / (wide * rate)), bank.knocked.clear(), bank.knocked.set(at, .9f, rate); };
        if (which == 23) {
            modes({{1, 1.f}, {1.504f, .75f}, {1.742f, .22f}, {2, .5f}, {2.245f, .14f}, {2.494f, .30f}, {2.98f, .19f}, {3.47f, .11f}, {4.2f, .06f}}, f, 3.4f * life * std::exp2((48 - note) / 30), .55f, .16f);
            bank.add(f * .82f, .5f, .16f, 0), knock(170 + 520 * hard, .012f, .9f * hard), noise(.10f * hard, .10f, 1700, .8f, 0);
        } else if (which == 24) {
            modes({{1, 1.f}, {2.005f, .16f}, {2.76f, .10f}, {4.0f, .07f}, {5.41f, .08f}, {8.9f, .03f}}, f, 2.3f * life * std::exp2((72 - note) / 30), .8f, .2f);
            knock(1500, .004f, .22f * hard), bank.soft_k = 1 - std::exp(-1 / (rate * .0009f));
        } else if (which == 25) {
            modes({{1, 1.f}, {2.756f, .38f}, {5.404f, .28f}, {8.933f, .14f}, {13.34f, .05f}}, f, 4.2f * life * std::exp2((84 - note) / 34), .7f, .22f);
            knock(6800, .0016f, .34f * hard);
        } else if (which == 26) {
            modes({{1, 1.f}, {3.0f, .42f}, {6.12f, .20f}, {9.9f, .10f}, {15.2f, .04f}}, f, .55f * life * std::exp2((72 - note) / 20), .75f, .15f);
            knock(clamp(f * 4, 1500, 6000), .003f, .55f * hard);
        } else if (which == 27) {
            modes({{1, .42f}, {1.21f, .16f}, {2.0f, 1.f}, {2.99f, .82f}, {4.17f, .55f}, {5.56f, .30f}, {7.1f, .16f}, {8.8f, .08f}}, f, 6.5f * life, .55f, .25f);
            knock(3200, .003f, .4f * hard);
        } else kit(life, hard, v);
        for (int i = 0; i < bank.n; i++) { bank.l[i] *= v * .8f, bank.r[i] *= v * .8f; }
        bank.tune(1);
        again = 0;
    }
    void kit(float life, float hard, float v) {
        switch ((int)note % 12) {
            case 0: boom(1.5f * v, 92, 43, 1.5f * life), bank.add(71, .35f, .7f * life, .1f), bank.add(103, .2f, .5f * life, -.1f), noise(.35f * hard, .09f, 420, .7f, 0); break;                                                       // bass drum
            case 1: boom(1.9f * v, 120, 37, 2.8f * life), bank.add(58, .4f, 1.4f * life, 0), noise(.5f * hard, .16f, 700, .7f, 0), noise(.12f, .7f * life, 130, .8f, 0); break;                                                           // the great bass drum
            case 2: bank.add(196, .5f, .16f, 0), bank.add(331, .3f, .11f, .1f), noise(.9f * v, .20f * life, 2600, .6f, 1), noise(.5f * v * hard, .11f, 6200, .7f, 2); break;                                                                // snare
            case 3: metal(44, 420, 11000, .9f, 3.4f * life, .9f), noise(.7f * v, 1.6f * life, 6500, .6f, 2), noise(.5f * v * hard, .12f, 3000, .6f, 1); break;                                                                               // two cymbals, clashed
            case 4: bank.add(196, .25f, .16f, 0), noise(.55f * v, .17f, 2800, .6f, 1), noise(.3f * v, .10f, 6200, .7f, 2); break;                                                                                                            // snare drum roll
            case 5: boom(1.1f * v, 150, 104, .55f * life), bank.add(187, .4f, .3f * life, -.1f), noise(.3f * hard, .05f, 1900, .8f, 1); break;                                                                                               // field drum
            case 6: noise(.8f * v, .06f, 3600, .7f, 1), noise(.6f * v, .20f * life, 8200, .8f, 2), bank.add(5210, .12f, .3f, .2f), bank.add(6630, .12f, .35f, -.2f), bank.add(8120, .1f, .3f, .1f); break;                                   // tambourine
            case 7: metal(56, 62, 3600, 1.5f, 8.5f * life, .8f), bank.add(67, .5f, 9 * life, 0), bank.soft_k = 1 - std::exp(-1 / (rate * .02f)), noise(.16f, 2.4f * life, 1500, .5f, 1, .35f), boom(.5f * v, 70, 58, 1.2f * life); break;   // tam-tam
            case 8: for (float q : {1.f, 2.56f, 4.1f, 5.9f}) bank.add(1210 * q * (1 + .01f * rnd()), .5f / q, .10f * life, 0); noise(.4f * hard, .02f, 2400, 1, 1); break;                                                                   // wood block
            case 9: metal(40, 500, 10500, .55f, 2.6f * life, .9f), noise(.55f * v, 2.0f * life, 6200, .5f, 2); break;                                                                                                                        // a cymbal on its stand
            case 10: for (float q : {1.f, 1.47f, 2.09f, 2.62f, 3.4f}) bank.add(4180 * q * (1 + .004f * rnd()), .30f / q, 4.6f * life, .3f * rnd()); break;                                                                                  // triangle
            default: noise(1.6f * v, .045f, 2100, .7f, 1), noise(1.0f * v, .10f * life, 5200, .6f, 2), bank.add(840, .25f, .05f, 0); break;                                                                                                  // whip
        }
    }
    void ringing(float* l, float* r, int n, float ratio, bool held) {
        const float dt = n / rate;
        int key = (int)note % 12;
        const bool kit_ = which == 28, rolls = how == TREMOLO || (kit_ && key == 4) || (how == SWELL && (which != 28 || key == 0 || key == 1 || key == 9 || key == 7));
        float grow = 1;
        if (how == SWELL) { float w = clamp(t / (.5f + ring * ring * 7.5f), 0, 1); grow = .06f + .94f * w * w; }
        if (rolls && held && (again -= dt) <= 0 && t > .001f) {  // two sticks, never quite even
            blows = blows > .5f ? 0.f : 1.f, again = (kit_ && key == 4 ? .043f : .068f) * from(.86f, 1.15f);
            float hit = grow * from(.42f, .72f) * (blows > .5f ? 1 : .88f);
            for (int i = 0; i < bank.n; i++) { float q = rnd.up() * TAU; bank.re[i] += std::cos(q) * hit * .55f, bank.im[i] += std::sin(q) * hit * .55f; }
            for (int i = 0; i < hisses; i++) hiss[i].k = std::fmin(1.1f, hiss[i].k + hit * .8f);
            if (thump > 0) thump = std::fmin(1.6f, thump + hit * .5f);
        }
        float out[2][64]{};
        bank.run(out[0], out[1], n, ratio, how == SWELL && t < .02f ? .08f : 1);
        float left = bank.left();
        for (int i = 0; i < n; i++) {
            float x = 0;
            for (int h = 0; h < hisses; h++) {
                Hiss& o = hiss[h];
                auto q = o.f(rnd());
                float e = o.k;
                if (o.up < 1) { o.k += o.up; if (o.k >= 1) o.k = 1, o.up = 1; } else o.k *= o.fall;
                x += (o.type == 0 ? q.low : o.type == 1 ? q.band * 1.4f : q.high) * o.amp * e;
            }
            if (thump > 1e-4f) {
                float f = thump_to + (thump_hz - thump_to) * std::exp(-t / .045f);
                thump_p += f / rate, thump_p -= (int)thump_p, x += std::sin(TAU * thump_p) * thump, thump *= thump_fall, t += 0;
            }
            l[i] += out[0][i] + x, r[i] += out[1][i] + x * .97f;
        }
        for (int h = 0; h < hisses; h++) left = std::fmax(left, hiss[h].k * hiss[h].amp);
        t += dt;
        if (left < 2e-5f && thump < 1e-4f && !(rolls && held)) over = true;
    }
    bool done() const { return over; }
};
