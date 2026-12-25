// 0 Church choir, 1 Dribble, 2 Swish, 3 Court horn, 4 Court kit. See things.h.
// (Partials of the ball: thump under 100 Hz, shell 410, damped 560 to 620, cavity 970, 1572, 2111, as measured by Russell.)
// The choir is sixteen singers a note: a glottal pulse each, with its own drift, vibrato, scoop and entry, through
// the formants of men or women (by the note's height). The horn is eight reeds blown through the same bank of
// resonances. Everything else is a ball: modes of a hollow sphere struck for a few milliseconds, and moving air.
#pragma once
#include "dsp.h"
#include <emmintrin.h>

struct BallThing {
    static constexpr int VOX = 16, BANDS = 16, MODES = 12, AIRS = 4;
    bool over = true, off = false;
    int which = 0, modes = 0, airs = 0, tick = 0;
    float rate = 48000, hz = 220, vel = 1, tone = .5f, ring = .5f, t = 0, gone = 0, level = 1;
    Noise rnd;
    float from(float a, float b) { return a + (b - a) * rnd.up(); }

    // ── voices and horns ──
    float ph[VOX], step[VOX], amp[VOX], amp1[VOX], pl[VOX], pr[VOX];
    float cents[VOX], drift[VOX], vp[VOX], vr[VOX], vd[VOX], late[VOX], weight[VOX], oct[VOX];
    float sa[BANDS], sb[BANDS], c1[BANDS], c2[BANDS], c3[BANDS], out[BANDS], buzz[BANDS], hiss[BANDS];
    float F[5], G[5], lean[2], man = 0, wp = 0;

    void choir() {
        // oo, oh, ah, eh: where the mouth rings, and how loud each ring is (dB)
        static const float M[4][10] = {{350, 620, 2400, 2750, 3300, 0, -17, -25, -23, -36}, {420, 790, 2500, 2750, 3200, 0, -10, -17, -17, -31}, {640, 1070, 2500, 2750, 3250, 0, -6, -10, -10, -23}, {450, 1660, 2500, 2900, 3500, 0, -12, -10, -13, -21}};
        static const float W[4][10] = {{345, 710, 2650, 3700, 4900, 0, -14, -30, -36, -52}, {460, 820, 2830, 3700, 4900, 0, -10, -20, -25, -46}, {800, 1170, 2850, 3800, 4900, 0, -5, -16, -19, -36}, {430, 1850, 2750, 3500, 4900, 0, -13, -15, -23, -38}};
        float note = 69 + 12 * std::log2(hz / 440), at = clamp(tone + (vel - .7f) * .12f, 0, 1) * 2.999f;
        int a = (int)at;
        float f = at - a, push = (vel - .62f) * 1.5f + (tone - .5f) * .3f;
        man = clamp((66 - note) / 10, 0, 1);
        for (int k = 0; k < 5; k++) {
            F[k] = mix(mix(W[a][k], W[a + 1][k], f), mix(M[a][k], M[a + 1][k], f), man);
            G[k] = mix(mix(W[a][k + 5], W[a + 1][k + 5], f), mix(M[a][k + 5], M[a + 1][k + 5], f), man);
        }
        F[0] = std::fmax(F[0], hz * 1.04f), F[1] = std::fmax(F[1], F[0] * 1.32f), F[2] = std::fmax(F[2], F[1] * 1.2f);  // high notes: the jaw opens to follow
        if (hz * 2 > 480 && hz * 2 < 1080) F[0] = mix(F[0], hz * 2, .7f * clamp(tone * 2.5f - 1.4f, 0, 1) * vel);  // belted: the second harmonic rings loudest
        for (int k = 0; k < 5; k++) G[k] = db(G[k]) * std::pow(F[k] / F[0], 1 + push);  // a push of breath brightens the voice
        float sum = 0, all = 0, wide = mix(15, 13, man) * mix(.6f, 1, clamp(tone * 2, 0, 1));  // a hushed choir blends closer
        for (int i = 0; i < VOX; i++) {
            int seat = (i * 7 + 3) % VOX;  // neighbours in pitch don't stand side by side
            float far = (i + .5f) / VOX * 2 - 1;  // most sing true, a few at the edges spread the sound
            cents[i] = far * (.45f + .7f * far * far) * wide + from(-1.5f, 1.5f), weight[i] = from(.8f, 1.15f) * (1.35f - .7f * std::fabs(far)), oct[i] = 1;
            sum += cents[i] * weight[i], all += weight[i];
            float pan = clamp((seat + .5f) / VOX * 2 - 1 + from(-.06f, .06f), -1, 1) * .92f;
            pl[i] = std::sqrt(.5f * std::fmax(0.f, 1 - pan)), pr[i] = std::sqrt(.5f * std::fmax(0.f, 1 + pan));
            ph[i] = rnd.up(), vp[i] = rnd.up(), vr[i] = from(4.7f, 6.1f), vd[i] = from(9, 30) * mix(.7f, 1.2f, vel) * mix(.7f, 1, clamp(tone * 2, 0, 1)) * mix(1.1f, .8f, man);
            late[i] = from(0, mix(.085f, .012f, vel));
        }
        for (int i = 0; i < VOX; i++) cents[i] -= sum / all;
        level = .115f * mix(.55f, 1, vel) / std::sqrt(1 + (hz / 620) * (hz / 620));
    }
    void horn() {
        for (int i = 0; i < VOX; i++) {
            static const float tuned[8] = {0, -5.5f, 5.5f, 2.2f, -2.2f, 0, -3.4f, 3.4f}, side[8] = {0, -.8f, .8f, -.35f, .35f, 0, -.55f, .55f};
            int k = i & 7;
            cents[i] = tuned[k], oct[i] = k == 5 ? .5f : 1, weight[i] = (k == 5 ? tone * 1.5f : 1) * (i < 8 ? 1 : -1), vp[i] = 0, vr[i] = 5, vd[i] = 0;
            pl[i] = std::sqrt(.5f * std::fmax(0.f, 1 - side[k])), pr[i] = std::sqrt(.5f * std::fmax(0.f, 1 + side[k])), late[i] = 0;
            ph[i] = i < 8 ? rnd.up() : ph[k] + mix(.5f, .2f, tone), ph[i] -= (int)ph[i];
        }
        static const float at[5] = {430, 900, 1750, 2900, 4600};
        for (int k = 0; k < 5; k++) F[k] = std::fmax(at[k], hz * (k + 1) * .9f), G[k] = std::pow(at[k] / 430, .15f + tone * .75f + (vel - .6f) * .8f);
        level = .17f;
    }
    void bank() {  // the resonances, moving with the mouth
        float shut = which ? 0 : std::exp(-t / mix(.06f, .03f, vel)), breath = which ? .02f : (.03f + .05f * (1 - vel)) + vel * vel * .5f * std::exp(-t / .035f);
        static const float bw[5] = {105, 120, 170, 200, 260};
        for (int i = 0; i < BANDS; i++) {
            int k = i & 7, s = i >> 3;
            float f, q, g, src = 1, air = breath;
            if (k < 5) f = F[k] * lean[s] * (k < 2 ? 1 - (k ? .12f : .42f) * shut : 1), q = which ? 1.6f : 1 / std::fmax(.03f, bw[k] / f), g = G[k] * (k & 1 ? -1 : 1) * (k > 1 ? 1 - .7f * shut : 1);
            else if (k == 5) f = F[0] * lean[1 - s] * 1.07f, q = which ? 1 : 4, g = .5f;                      // not every mouth is the same size
            else if (k == 6) f = hz, q = .8f, g = which ? .7f : mix(.05f, .13f, man), air = 0;                 // the chest
            else f = 7800, q = .8f, g = which ? .5f + tone : .8f + .5f * vel, src = which ? .5f : 0;         // the air in front of the lips
            float w = PI * clamp(f, 30, rate * .4f) / rate, w2 = w * w, gg = w * (1 + w2 * (.33333f + w2 * (.13333f + w2 * .05397f))), kk = 1 / q;
            c1[i] = 1 / (1 + gg * (gg + kk)), c2[i] = gg * c1[i], c3[i] = gg * c2[i], out[i] = g * kk, buzz[i] = src, hiss[i] = air;
        }
    }
    void sing(float* l, float* r, int n, float ratio, bool held) {
        float dt = n / rate, top = 0;
        if (!held && !off) off = true, gone = 0;
        gone += dt;
        float stab = !which && ring < .34f ? std::exp(-std::fmax(0, t - .06f) / (.05f + ring * ring * 7)) : 1;
        float swell = which ? 1 : mix(mix(.70f, 1.1f, vel), 1, 1 - std::exp(-t / .8f)), up = which ? .014f : mix(.075f, .016f, vel), down = which ? .03f + ring * .12f : .05f + ring * ring * .75f;
        const float rise = 1 - std::exp(-dt / up), grow = clamp((t - .12f) * 2.2f, 0, 1), scoop = std::exp(-t / (which ? .022f : .045f));
        for (int i = 0; i < VOX; i++) {
            if (which && i >= 8) step[i] = step[i - 8], drift[i] = drift[i - 8];
            else {
                drift[i] += ((which ? 9 : 60) * rnd() - drift[i]) * std::fmin(1, dt * 9);
                vp[i] += vr[i] * (1 + .004f * drift[i]) * dt, vp[i] -= (int)vp[i];
                float c = cents[i] + drift[i] + vd[i] * std::sin(TAU * vp[i]) * grow;
                c -= which ? 70 * scoop - (off ? -90 * std::fmin(1, gone / .15f) : 0) : (18 + 2 * vd[i]) * scoop * (ring < .34f ? .3f : 1);  // a stab has no time to climb
                step[i] = std::fmin(.4f, hz * oct[i] * ratio * (1 + c * .00057779f) / rate);
            }
            float to = off ? (gone > late[i] * .8f ? 0 : amp[i]) : t >= late[i] ? weight[i] * swell * stab : 0;
            amp1[i] = amp[i] + (to - amp[i]) * (off ? 1 - std::exp(-dt / (down * (.75f + late[i] * 4))) : rise);
            top = std::fmax(top, std::fabs(amp1[i]));
        }
        if (t < .35f || (tick++ & 7) == 0) lean[0] = .965f + .012f * std::sin(t * 1.3f + wp), lean[1] = 1.035f + .012f * std::sin(t * 1.7f + wp * 2), bank();
        const __m128 one = _mm_set1_ps(1), two = _mm_set1_ps(2);
        __m128 X[4], Y[4], ml[16], mr[16];
        for (int i = 0; i < n; i++) ml[i] = mr[i] = _mm_setzero_ps();
        for (int v = 0; v < 4; v++) {  // four singers at a time
            __m128 p = _mm_loadu_ps(ph + v * 4), d = _mm_loadu_ps(step + v * 4), inv = _mm_div_ps(one, d), a = _mm_loadu_ps(amp + v * 4), da = _mm_mul_ps(_mm_sub_ps(_mm_loadu_ps(amp1 + v * 4), a), _mm_set1_ps(1.f / n)), gl = _mm_loadu_ps(pl + v * 4), gr = _mm_loadu_ps(pr + v * 4);
            for (int i = 0; i < n; i++) {
                p = _mm_add_ps(p, d), p = _mm_sub_ps(p, _mm_and_ps(_mm_cmpge_ps(p, one), one));
                __m128 x = _mm_max_ps(_mm_setzero_ps(), _mm_sub_ps(one, _mm_mul_ps(p, inv))), y = _mm_max_ps(_mm_setzero_ps(), _mm_sub_ps(one, _mm_mul_ps(_mm_sub_ps(one, p), inv)));
                a = _mm_add_ps(a, da);
                __m128 saw = _mm_mul_ps(a, _mm_add_ps(_mm_sub_ps(_mm_add_ps(p, p), one), _mm_sub_ps(_mm_mul_ps(x, x), _mm_mul_ps(y, y))));  // its corner rounded off
                ml[i] = _mm_add_ps(ml[i], _mm_mul_ps(saw, gl)), mr[i] = _mm_add_ps(mr[i], _mm_mul_ps(saw, gr));
            }
            _mm_storeu_ps(ph + v * 4, p), X[v] = _mm_loadu_ps(sa + v * 4), Y[v] = _mm_loadu_ps(sb + v * 4);
        }
        auto add = [](__m128 a) { a = _mm_add_ps(a, _mm_movehl_ps(a, a)); return _mm_cvtss_f32(_mm_add_ss(a, _mm_shuffle_ps(a, a, 1))); };
        __m128 C1_[4], C2_[4], C3_[4], O[4], B[4], H[4];
        for (int v = 0; v < 4; v++) C1_[v] = _mm_loadu_ps(c1 + v * 4), C2_[v] = _mm_loadu_ps(c2 + v * 4), C3_[v] = _mm_loadu_ps(c3 + v * 4), O[v] = _mm_loadu_ps(out + v * 4), B[v] = _mm_loadu_ps(buzz + v * 4), H[v] = _mm_mul_ps(_mm_loadu_ps(hiss + v * 4), _mm_set1_ps(top * 3));
        for (int i = 0; i < n; i++) {
            float o[2];
            __m128 total[2], in[2] = {_mm_set1_ps(add(ml[i])), _mm_set1_ps(add(mr[i]))}, air[2] = {_mm_set1_ps(rnd()), _mm_set1_ps(rnd())};
            for (int v = 0; v < 4; v++) {
                __m128 k3 = _mm_sub_ps(_mm_add_ps(_mm_mul_ps(in[v >> 1], B[v]), _mm_mul_ps(air[v >> 1], H[v])), Y[v]), a1 = C1_[v], a2 = C2_[v], a3 = C3_[v];
                __m128 v1 = _mm_add_ps(_mm_mul_ps(a1, X[v]), _mm_mul_ps(a2, k3)), v2 = _mm_add_ps(Y[v], _mm_add_ps(_mm_mul_ps(a2, X[v]), _mm_mul_ps(a3, k3)));
                X[v] = _mm_sub_ps(_mm_mul_ps(two, v1), X[v]), Y[v] = _mm_sub_ps(_mm_mul_ps(two, v2), Y[v]);
                __m128 y = _mm_mul_ps(v1, O[v]);
                total[v >> 1] = v & 1 ? _mm_add_ps(total[v >> 1], y) : y;
            }
            for (int c = 0; c < 2; c++) o[c] = add(total[c]) * level;
            if (which) for (float& x : o) x = soft(x * (1 + tone * 2)) * (.62f - tone * .2f);
            l[i] += o[0], r[i] += o[1];
        }
        for (int v = 0; v < 4; v++) _mm_storeu_ps(sa + v * 4, X[v]), _mm_storeu_ps(sb + v * 4, Y[v]);
        std::memcpy(amp, amp1, sizeof amp);
        t += dt;
        if (off && (top < 5e-4f || gone > 9) || stab < 1e-4f) over = true;
    }

    // ── a ball, and what it hits ──
    struct Mode { float f, amp, fall, x, y, l, r; } m[MODES];
    struct Air { float at, up, fall, amp, e, side, hz, to, q; int kind, grains; float next; Svf f[2]; } w[AIRS];
    float bend = 0, drop = 0, fast = .02f, touch = .004f, hit = 0, hit_t = 9, next = 0, gap = 0, keep = .76f, force = 0, fat = 0, blown = 0, blow_t = .1f, sq = 0, sqf = 0, sqto = 0, sqt = 0, sqa = 0, sqp = 0, sqw = 0;
    int bounces = 0;
    void mode(float f, float a, float secs, float pan = 0) {
        if (modes < MODES && f < rate * .42f) m[modes++] = {f, a, 6.9f / secs, 0, 0, std::sqrt(std::fmax(0.f, 1 - pan)), std::sqrt(std::fmax(0.f, 1 + pan))};
    }
    /** air: kind 0 low, 1 band, 2 high; grains a second makes it many small hits (hands, cords of a net). */
    Air& air(float f, float q, int kind, float a, float up, float fall, float at = 0, int grains = 0, float side = .5f) {
        Air& o = w[airs++];
        o = {at, up, fall, a, 0, side, f, f, q, kind, grains, at, {}};
        for (Svf& s : o.f) s.set(f, q, rate);
        return o;
    }
    void strike(float v) { force = v, hit_t = 0, bend = drop * std::sqrt(v); }
    void squeak(float f, float to, float secs, float a) { sqf = f, sqto = to, sqt = secs, sqa = a, sq = 1; }
    void ball(float f, float secs, float bright) {  // a hollow sphere's own notes: 1, then the cavity at 2, 3.21, 4.32 ...
        static const float at[] = {1, 2, 3.211f, 4.316f, 4.337f, 5.426f, 5.707f}, a[] = {1, .42f, .34f, .20f, .20f, .13f, .13f}, d[] = {1, .55f, .34f, .27f, .25f, .2f, .18f}, p[] = {0, 0, -.3f, .35f, -.35f, .5f, -.5f};
        for (int k = 0; k < 7; k++) mode(f * at[k], a[k] * (k ? .4f + 2.2f * bright : 1), secs * d[k], p[k]);
    }
    void dribble() {
        float low = clamp((72 - 12 * std::log2(hz / 65.4f)) / 72, 0, 1), secs = (.16f + 1.5f * ring * ring) * mix(.55f, 1.25f, low);
        ball(hz, secs, tone * mix(.6f, 1.1f, vel));
        drop = .06f * low, fast = .006f, touch = clamp(mix(.55f, .14f, tone * .5f + vel * .5f) / hz, .0004f, .006f);
        air(1700 + 3800 * tone, .9f, 1, .10f + .30f * tone, .0004f, .012f);
        if (hz > 150) mode(82, .22f * (1.2f - tone), .09f);  // the floor
        gap = mix(.23f, .40f, ring), keep = mix(.66f, .84f, ring), next = gap, bounces = ring < .08f ? 0 : 40, level = .62f;
        strike(vel);
    }
    void swish() {
        float secs = .12f + .9f * ring;
        mode(hz, 1, .10f + 1.3f * ring, 0), mode(hz * 2, .5f, .08f + 1.0f * ring, -.4f), mode(hz * 2 + 1.1f, .4f, .08f + .9f * ring, .4f), mode(hz * 3, .30f, .06f + .7f * ring, .5f), mode(hz * 4, .2f, .05f + .6f * ring, -.5f), mode(hz + .5f, .8f, .10f + 1.2f * ring, .8f), mode(hz - .5f, .8f, .10f + 1.2f * ring, -.8f);
        air(1500 + 1500 * tone, 1.1f, 1, .30f * (.5f + tone), .035f, secs * .55f, 0, 0, .9f).to = 3500 + 4500 * tone;
        air(3000 + 3000 * tone, 1.4f, 1, .55f * (.5f + tone), .012f, secs, .02f, 74, 1);
        blow_t = secs * .8f, blown = 1, level = .42f;
    }
    void kit(int key) {
        float v = vel, b = .5f + tone, d = .55f + .9f * ring, air_in = std::exp2((tone - .5f) * .7f);  // pumped up hard it sits higher, half flat it sags
        level = key == 11 ? 1.4f : 1, touch = .0022f * (1.5f - .7f * v), drop = 0, fast = .02f;
        auto rebound = [&](float after, float much) { gap = after, keep = .62f, next = after, bounces = 1 + (int)(ring * 5), hit = much * clamp(ring * 1.5f - .3f, 0, 1); };
        switch (key) {
            case 0:  // kick: the ball at full weight
                mode(49 * air_in, .95f, .60f * d), mode(98 * air_in, .20f, .14f), mode(410, .10f * b, .05f), mode(970, .10f * b, .035f, .1f), mode(1572, .06f * b, .025f, -.1f), mode(2111, .04f * b, .02f);
                drop = 3.4f, fast = .021f, fat = .9f, air(3400, .7f, 1, .5f * b, .0003f, .006f), rebound(.118f, .30f); break;
            case 1:  // rim: iron, and the bracket behind it
                level = 1.4f, mode(523, .10f, .22f * d, -.2f), mode(1214, .15f, .26f * d, .25f), mode(1893, .12f, .20f * d, -.35f), mode(2951, .11f * b, .16f * d, .4f), mode(4127, .08f * b, .11f * d, -.4f), mode(5630, .05f * b, .08f * d, .3f), mode(310, .14f, .04f);
                touch = .0007f, air(4800, 1, 1, .5f, .0002f, .004f); break;
            case 2:  // snare: a hard pass onto the boards, and the gym answering
                mode(186 * air_in, .85f, .13f * d), mode(410 * air_in, .22f, .085f, .1f), mode(970, .16f * b, .05f, -.2f), mode(1572, .10f * b, .04f, .2f), mode(2111, .06f * b, .03f, -.1f), mode(590, .16f, .04f), drop = .9f, fast = .012f, touch = .0012f, fat = .4f;
                air(2300 + 1800 * tone, .55f, 1, 1.15f, .0003f, .045f), air(5600, .7f, 1, .55f * b, .0006f, .13f * d, .001f, 0, .8f), air(1500, .8f, 1, .30f * d, .006f, .20f * d, .019f, 0, 1); break;
            case 3:  // clap: a few rows of the crowd
                air(1350, 1.3f, 1, 1.5f, .0004f, .0065f, 0, 420, 1).to = 2300, air(1500 + 700 * tone, .8f, 1, .62f, .004f, .17f * d, .014f, 0, 1), air(4600, .8f, 1, .22f * b, .003f, .10f * d, .012f, 0, 1); break;
            case 4:  // snap: two fingers on the leather
                mode(1480, .34f, .035f, -.1f), mode(2376, .20f * b, .03f, .1f), mode(740, .16f, .03f), touch = .0008f, air(2600, 2.4f, 1, 1.0f, .0003f, .022f * d, 0, 0, .7f); break;
            case 5:  // low tom: from the rafters
                ball(66 * air_in, 1.0f * d, .10f * b), drop = 1.4f, fast = .035f, fat = .55f, air(2600, .7f, 1, .22f * b, .0004f, .008f), rebound(.20f, .44f), level = .85f; break;
            case 6:  // hat: a short squeak of rubber
                squeak(4300, 5400, .030f * d, .10f * b), air(8800, 1.1f, 1, .95f, .0004f, .030f * d, 0, 0, .35f), air(6200, 2, 1, .30f * b, .0004f, .016f); break;
            case 7:  // tom: waist high
                ball(124 * air_in, .42f * d, .16f * b), drop = .8f, fast = .025f, fat = .4f, air(2900, .7f, 1, .25f * b, .0004f, .008f), rebound(.142f, .46f), level = .8f; break;
            case 8:  // shaker: through the net
                air(5200, .9f, 1, .55f, .016f, .040f * d, 0, 0, .8f), air(7400, 1.2f, 1, .7f * b, .006f, .055f * d, .008f, 150, .9f); break;
            case 9:  // perc: a sneaker stopping dead
                squeak(2300, 3150, .115f * d, .5f), air(3600, 1.4f, 1, .22f * b, .01f, .05f * d), mode(210, .16f, .05f), touch = .002f; break;
            case 10:  // open hat: all net, and it has chains
                air(8400, 1.0f, 1, .62f, .002f, .20f * d, 0, 0, .8f), air(5600, 1.4f, 1, .55f * b, .004f, .26f * d, .004f, 95, 1);
                mode(5210, .030f, .24f * d, -.6f), mode(6480, .028f, .2f * d, .6f), mode(7920, .022f, .17f * d, -.3f), mode(9130, .018f, .14f * d, .3f), touch = .0004f; break;
            default:  // crash: off the glass, and the place goes up
                static const float g[] = {412, 743, 1187, 1720, 2390, 3110, 4020, 5230, 6410, 7700};
                for (int k = 0; k < 10; k++) mode(g[k], .055f, (1.1f - k * .06f) * d, (k & 1 ? .7f : -.7f) * (k / 10.f + .1f));
                touch = .0006f, air(6200, .6f, 1, .50f * b, .001f, .70f * d, 0, 0, 1), air(1000, .8f, 1, .38f, .09f, .75f * d, .02f, 0, 1), air(2300, 1.1f, 1, .30f, .12f, .60f * d, .04f, 60, 1);
        }
        strike(mix(.45f, 1, v));
        level *= .72f;
    }
    void knock(float* l, float* r, int n, float ratio, bool held) {
        float dt = n / rate, L[16]{}, R[16]{}, push[16]{}, top = 0;
        if (which < 4 && !held) bounces = 0, blown *= std::exp(-dt * 14);
        if (bounces > 0 && t >= next) {
            bounces--;
            if (which == 1) hit = force * std::sqrt(keep) * .97f, gap *= keep, next += gap, strike(hit), bounces = gap < .022f ? 0 : bounces;
            else strike(hit), gap *= keep, next += gap, hit *= .55f;
            if (airs) w[0].at = t, w[0].e = 0, w[0].next = t;
        }
        if (hit_t < touch) for (int i = 0; i < n; i++, hit_t += 1 / rate) if (hit_t < touch) { float s = std::sin(PI * hit_t / touch); push[i] = s * s * 2 * force / (touch * rate); }
        if (blown > 0) {
            float e = std::fmin(1, t / .02f) * std::exp(-t / blow_t) * blown * .010f * std::sqrt(48000 / rate);
            for (int i = 0; i < n; i++) push[i] += rnd() * e;
        }
        bend *= std::exp(-dt / fast);
        for (int k = 0; k < modes; k++) {
            Mode& o = m[k];
            float a = TAU * std::fmin(.45f, o.f * ratio * (1 + bend * (k < 2 || which == 1 ? 1 : .15f)) / rate), e = std::exp(-o.fall / rate), c = std::cos(a) * e, s = std::sin(a) * e, x = o.x, y = o.y;
            for (int i = 0; i < n; i++) { x += push[i] * o.amp; float q = x * c - y * s; y = x * s + y * c, x = q, L[i] += y * o.l, R[i] += y * o.r; }
            o.x = x, o.y = y, top = std::fmax(top, std::fabs(x) + std::fabs(y));
        }
        if (fat > 0) for (int i = 0; i < n; i++) L[i] = soft(L[i] * (1 + fat)) * (1 - .22f * fat), R[i] = soft(R[i] * (1 + fat)) * (1 - .22f * fat);
        for (int k = 0; k < airs; k++) {
            Air& o = w[k];
            float s = t - o.at, live;
            if (s < 0) { top = 1; continue; }
            float env = s < o.up ? s / o.up : std::exp(-(s - o.up) / o.fall), env1 = s + dt < o.up ? (s + dt) / o.up : std::exp(-(s + dt - o.up) / o.fall);
            if (o.grains) {  // many small hits: each at its own time, pitch and place
                live = std::exp(-dt / (o.grains > 200 ? .0075f : .010f)), env = env1 = 1;
                float a = o.e, over_all = o.grains > 200 ? (s < .032f ? 1.f : 0.f) : std::exp(-s / o.fall) * std::fmin(1, s / o.up + .1f);
                if (t >= o.next && over_all > 1e-3f) {
                    o.next += from(.4f, 1.6f) / o.grains, a = std::fmax(a, over_all * from(.45f, 1.05f));
                    float f = mix(o.hz, std::fmax(o.to, o.hz * 1.35f), rnd.up());
                    for (Svf& q : o.f) q.set(f * from(.94f, 1.06f), o.q, rate);
                }
                env = o.e, env1 = a * live, o.e = env1, top = std::fmax(top, std::fmax(env1, over_all > 1e-3f ? 1.f : 0.f));
            } else {
                top = std::fmax(top, env1 * o.amp);
                if (o.to != o.hz) { float f = mix(o.hz, o.to, std::fmin(1, s / (o.up + o.fall * .6f))); for (Svf& q : o.f) q.set(f, o.q, rate); }
            }
            if (which == 1) env *= force, env1 *= force;
            for (int i = 0; i < n; i++) {
                float e = mix(env, env1, (i + 1.f) / n) * o.amp, a = rnd(), b = mix(a, rnd(), o.side);
                auto x = o.f[0](a), y = o.f[1](b);
                L[i] += (o.kind == 0 ? x.low : o.kind == 1 ? x.band : x.high) * e, R[i] += (o.kind == 0 ? y.low : o.kind == 1 ? y.band : y.high) * e;
            }
        }
        if (sqa > 0) {  // rubber letting go of the floor thousands of times a second
            float s = t / sqt, e0 = s < 2.2f ? std::fmin(1, t / .004f) * std::exp(-s * s * 2.2f) : 0, e1 = s < 2.2f ? std::fmin(1, (t + dt) / .004f) * std::exp(-(t + dt) / sqt * (t + dt) / sqt * 2.2f) : 0;
            sqw += (rnd() - sqw) * std::fmin(1, dt * 900);
            float f = mix(sqf, sqto, std::fmin(1, s * .8f)) * (1 + sqw * .05f) * ratio;
            for (int i = 0; i < n; i++) {
                sqp += f / rate, sqp -= (int)sqp;
                float x = std::sin(TAU * sqp + 1.1f * std::sin(TAU * sqp)) * mix(e0, e1, (float)i / n) * sqa * (.75f + .5f * sqw);
                L[i] += x, R[i] += x;
            }
            if (s < 2.2f) top = 1;
        }
        for (int i = 0; i < n; i++) l[i] += L[i] * level, r[i] += R[i] * level;
        t += dt;
        if ((top < 2e-4f && bounces <= 0) || t > 14) over = true;
    }

    void start(int kind, float note, float v, float to, float rg, float rt, uint32_t seed) {
        float was[MODES][2]{};
        if (kind == 1 && which == 1 && !over) for (int k = 0; k < modes; k++) was[k][0] = m[k].x, was[k][1] = m[k].y;  // still ringing: the next bounce lands on top of it
        which = kind, rate = rt, vel = clamp(v, 0, 1), tone = to, ring = rg, hz = key_hz(note), rnd.s = seed | 1;
        over = off = false, t = gone = 0, tick = 0, modes = airs = bounces = 0, bend = drop = fat = blown = sqa = sqp = sqw = hit = 0, hit_t = 9;
        for (int i = 0; i < 4; i++) rnd.bits();
        if (kind == 0 || kind == 3) {
            for (int i = 0; i < VOX; i++) amp[i] = drift[i] = sa[i] = sb[i] = 0;
            wp = rnd.up() * TAU;
            if (kind) horn(); else choir();
        } else if (kind == 1) { dribble(); for (int k = 0; k < modes; k++) m[k].x = was[k][0], m[k].y = was[k][1]; }
        else if (kind == 2) swish();
        else kit(((int)std::lround(note) % 12 + 12) % 12);
    }
    void run(float* l, float* r, int n, float ratio, bool held) {
        if (over) return;
        if (which == 0 || which == 3) sing(l, r, n, ratio, held); else knock(l, r, n, ratio, held);
    }
    bool done() const { return over; }
};
