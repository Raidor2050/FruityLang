// 0 Steel tine, 1 Bamboo tine, 2 Buzz tine, 3 Glass tine. See things.h.
// A thin bar held at one end: a strong first tone, then overtones far above it that belong to no scale and
// die at once (measured near 5.3 to 5.9 and 11.7 on a small kalimba, 5 and 14 on an mbira). Around it: a thumb
// or a nail, a wooden box that breathes through its hole, the tines next door, and caps that rattle on the wood.
#pragma once
#include <xmmintrin.h>
#include "dsp.h"

struct TineThing {
    static constexpr int MOST = 32;
    alignas(16) float re[MOST]{}, im[MOST]{}, c[MOST]{}, s[MOST]{}, l[MOST]{}, r[MOST]{};
    float hz[MOST]{}, fall[MOST]{};
    int n = 0, tuned = 0, kind = 0, look = 0;  // tuned: the first ones follow the key, the box's own don't
    float rate = 44100, bent = 1, slow = 0, hand = 0, gone = 1, sharp = 0, in = 0, in_k = 1, two = 0, three = 0;
    float knock = 0, knock_fall = 0, slide = 0, slide_up = 0, slide_fall = 0, air_hz = 200, air_amt = 0, wood_amt = 0;
    float step = 0, cap_h[2]{}, cap_v[2]{}, cap_g[2]{}, rattle = 0, rattle_fall = 0, rattle_amt = 0;
    Svf thumb, air, wood, cap[3];
    OnePole cover[2];
    Noise noise;
    bool over = true;

    void add(float f, float amp, float t60, float pan) {
        if (n >= MOST - 3 || f > rate * .43f || f > 17000 || std::fabs(amp) < 1e-5f) return;
        re[n] = 1, im[n] = 0, hz[n] = f, fall[n] = std::exp(-6.9f / (std::fmax(t60, .008f) * rate));
        pan = clamp(pan, -1, 1), l[n] = amp * std::sqrt(1 - pan), r[n] = amp * std::sqrt(1 + pan), n++;
    }
    void tune(float ratio) {
        bent = ratio;
        for (int i = 0; i < n; i++) {
            float w = TAU * std::fmin(hz[i] * (i < tuned ? ratio : 1), rate * .47f) / rate;
            c[i] = std::cos(w) * fall[i], s[i] = std::sin(w) * fall[i];
        }
        step = TAU * std::fmin(hz[0] * ratio, rate * .47f) / rate;
    }
    void start(int which, float note, float vel, float tone, float ring, float sr, uint32_t seed) {
        struct Make { float life, key, q1, q2, q3, bright, dies, beat, twang, box[3], boxy, air, wood, roof; };
        static const Make makes[4] = {
            {3.4f, 24, 5.9f, 11.7f, 17.9f, 1.95f, .12f, .55f, .30f, {208, 440, 790}, .16f, .30f, .22f, 1700},
            {.80f, 30, 5.6f, 15.4f, 30, 1.05f, .13f, .8f, .42f, {262, 604, 1130}, .30f, .42f, .50f, 900},
            {2.7f, 26, 5.05f, 14, 24.5f, 1.9f, .15f, .9f, .42f, {104, 226, 452}, .22f, .55f, .34f, 1500},
            {6.4f, 28, 6.27f, 17.55f, 34.4f, 1.25f, .24f, 1.1f, .07f, {240, 520, 1010}, .06f, .12f, .06f, 3200}};
        kind = std::clamp(which, 0, 3), rate = sr, n = 0, look = 0, over = false, gone = 1, hand = slow = in = 0, noise.s = seed | 1;
        for (int i = 0; i < 4; i++) noise();
        std::memset(l, 0, sizeof l), std::memset(r, 0, sizeof r);
        const Make& m = makes[kind];
        auto rnd = [&] { return noise(); };
        vel = clamp(vel, 0, 1), tone = clamp(tone, 0, 1), ring = clamp(ring, 0, 1);
        float f = key_hz(note + rnd() * .008f), hard = clamp(tone * .74f + vel * .60f - .24f, .02f, 1);  // soft skin to a hard nail
        float t = clamp(m.life * std::exp2(-(note - 60) / m.key), .12f, 13) * std::exp2((ring - .5f) * 3.4f) * (1 + .08f * rnd()), side = clamp((note - 64) / 90, -.4f, .4f) + rnd() * .07f;
        float roof = m.roof + 11500 * hard * hard + f * .8f, short_ = kind == 0 ? .045f * clamp(note - 62, -8, 18) : 0;  // shorter tines: closer overtones
        auto lit = [&](float q, float a, float life) { add(f * q, a * (1 + .2f * rnd()) / (1 + (f * q / roof) * (f * q / roof)), life, side + .25f * rnd()); };
        float at = .5f + .5f * rnd();  // where along the tine the thumb lets go
        add(f * semis(-.0035f * m.beat), .62f, t, side), add(f * semis(.0075f * m.beat), .24f, t * .55f, -side - .12f);
        lit(m.q1 - short_, m.bright * (.07f + .50f * hard) * (.75f + .35f * at), t * m.dies);
        lit(m.q2 - short_ * 2, m.bright * (.015f + .26f * hard * hard) * (1.1f - .7f * at), t * m.dies * .45f);
        lit(m.q3 - short_ * 3, m.bright * .20f * hard * hard * at, t * m.dies * .25f);
        if (kind == 3) lit(m.q1 * semis(.05f), .16f * hard, t * m.dies * 1.3f), lit(2.003f, .05f + .05f * hard, t * .5f);
        if (kind == 2) lit(5.05f * semis(.16f), .20f * hard, t * m.dies * .8f), lit(9.2f, .10f * hard, t * .06f);
        for (float st : {12.f, 19.f, 24.f}) {  // the tines next door wake up slowly, and ring on
            float g = (kind == 1 ? .010f : kind == 3 ? .030f : .020f) * (.6f + .5f * vel) * (st == 19 ? .6f : 1), q = f * semis(st + .03f * rnd()), pan = rnd() * .7f, life = std::fmin(t * 1.2f, 11);
            if (f * semis(st) < 5000) add(q, g, life, pan), add(q, -g, life * .22f, pan);
        }
        tuned = n;
        float thump = m.boxy * (.35f + .65f * vel) * (.7f + .5f * tone);
        for (int i = 0; i < 5; i++) add((i < 3 ? m.box[i] : m.box[2] * (i == 3 ? 1.47f : 2.31f)) * (1 + .02f * rnd()), thump * (i == 1 ? .8f : 1 / (1 + i * .55f)), (kind == 2 ? .2f : .13f) / (1 + i * .6f), .15f * rnd());
        while (n & 3) l[n] = r[n] = re[n] = im[n] = hz[n] = fall[n] = 0, n++;
        sharp = .16f * vel * vel * (.3f + .7f * hard) * (kind == 3 ? .3f : 1), tune(semis(sharp));  // bent far, it starts a hair high and settles
        two = m.twang * (.25f + .95f * vel) * (.5f + .6f * hard), three = two * .45f;  // a hard pluck lifts it off the bridge: whole-number overtones, briefly
        in_k = 1 - std::exp(-1 / (rate * mix(.0011f, .00012f, hard)));
        bool wooden = kind == 1;
        thumb.clear(), thumb.set((wooden ? 1100 : 1500) + (wooden ? 2200 : kind == 3 ? 6500 : 4200) * hard, .8f, rate);
        knock = (.14f + 1.05f * hard) * (.30f + .70f * vel) * (kind == 3 ? .6f : 1), knock_fall = std::exp(-1 / (rate * mix(.0065f, kind == 3 ? .0012f : .0022f, hard)));
        slide = .035f * (1 + rnd()) * (.4f + hard), slide_up = 0, slide_fall = std::exp(-1 / (rate * .030f));  // skin leaving metal
        air_hz = m.box[0], air_amt = m.air, wood_amt = m.wood, air.clear(), wood.clear(), wood.set(m.box[2] * 1.3f, 1.1f, rate);
        for (auto& o : cover) o.z = 0, o.low(700 + f, rate);
        rattle = 0, rattle_amt = 0;
        if (kind == 2) {  // two caps wired loosely to the wood, thrown up by it and falling back
            rattle_amt = (.6f + 2.4f * tone) * (.45f + .55f * vel) * std::sqrt(std::sqrt(260 / std::fmax(f, 60))) * (.7f + .6f * (float)((int)(note * 7) * 37 % 101) / 101);  // some keys wake them more
            rattle_fall = std::exp(-1 / (rate * .0011f));
            for (int i = 0; i < 2; i++) cap_h[i] = cap_v[i] = 0, cap_g[i] = (i ? .035f : .10f) * (1 + .3f * rnd());
            static const float ring_hz[3] = {2350, 3900, 6300};
            for (int i = 0; i < 3; i++) cap[i].clear(), cap[i].set(ring_hz[i] * (1 + .07f * rnd()), 5.f + i, rate);
        }
    }
    void run(float* ol, float* orr, int many, float ratio, bool held) {
        if (over) return;
        // a quick wave in the pitch is a hand over the hole: the box opens and closes with it
        float st = 12 * std::log2(std::fmax(ratio, .01f)), w0 = hand;
        slow += (st - slow) * std::fmin(1, many * 9 / rate), hand += (soft((st - slow) * 7) - hand) * std::fmin(1, many * 160 / rate);
        if (sharp > 1e-4f) sharp *= std::exp(-many / (rate * .016f)), ratio *= semis(sharp);
        if (std::fabs(ratio / bent - 1) > 2e-5f) tune(ratio);
        air.set(air_hz * std::exp2(hand * .9f), 2.6f, rate);
        float air_k = air_amt * (1 + .8f * std::fabs(hand)) * air.k, wood_k = wood_amt * wood.k, off = held ? 1 : std::exp(-1 / (rate * 1.05f)), hs = (hand - w0) / many, h = w0;
        for (int k = 0; k < many; k++) {
            __m128 sl = _mm_setzero_ps(), sr = sl;
            for (int i = 0; i < n; i += 4) {
                __m128 a = _mm_load_ps(re + i), b = _mm_load_ps(im + i), co = _mm_load_ps(c + i), si = _mm_load_ps(s + i);
                __m128 x = _mm_sub_ps(_mm_mul_ps(a, co), _mm_mul_ps(b, si)), y = _mm_add_ps(_mm_mul_ps(a, si), _mm_mul_ps(b, co));
                _mm_store_ps(re + i, x), _mm_store_ps(im + i, y);
                sl = _mm_add_ps(sl, _mm_mul_ps(y, _mm_load_ps(l + i))), sr = _mm_add_ps(sr, _mm_mul_ps(y, _mm_load_ps(r + i)));
            }
            alignas(16) float q[4], w[4];
            _mm_store_ps(q, sl), _mm_store_ps(w, sr);
            in += (1 - in) * in_k;
            float a = q[0] + q[1] + q[2] + q[3], b = w[0] + w[1] + w[2] + w[3], u = re[0], v = im[0];
            float e = (2 * u * v * two + (3 * u * u - v * v) * v * three) * .6f;
            a = (a + e) * in, b = (b + e) * in;
            float mid = (a + b) * .5f;
            if (knock > 1e-5f || slide > 1e-6f) {
                slide_up += (1 - slide_up) * .002f;
                float x = thumb(noise() * (knock + slide * slide_up)).band * 1.3f;
                knock *= knock_fall, slide *= slide_fall, a += x, b += x, mid += x;
            }
            if (rattle_amt > 0) {
                float hit = 0, vs = step * u;
                for (int i = 0; i < 2; i++) {
                    cap_v[i] -= cap_g[i] * step * step, cap_h[i] += cap_v[i];
                    if (cap_h[i] < v) {
                        float imp = vs - cap_v[i];
                        if (imp > step * .06f) hit += imp / step;
                        cap_v[i] = vs + (imp > 0 ? imp * (.32f + .2f * i) : 0), cap_h[i] = v;
                    }
                }
                rattle = rattle * rattle_fall + hit * .30f;
                float x = noise() * rattle * rattle_amt, y = cap[0](x).band * .30f + cap[1](x).band * .26f + cap[2](x).band * .17f;
                a += y * .85f + x * .02f, b += y + x * .02f;
            }
            float box = air(mid).band * air_k + wood(mid).band * wood_k;
            a += box, b += box, h += hs;
            float da = cover[0].hp(a), db_ = cover[1].hp(b);
            a += da * h * .75f, b += db_ * h * .75f;
            gone *= off;
            ol[k] += a * gone * .34f, orr[k] += b * gone * .34f;
        }
        if ((++look & 15) == 0) {
            float e = knock * knock;
            for (int i = 0; i < n; i++) e = std::fmax(e, (re[i] * re[i] + im[i] * im[i]) * (l[i] * l[i] + r[i] * r[i]));
            if (e * gone * gone < 1e-8f) over = true;
        }
    }
    bool done() const { return over; }
};
