// Things on a desk: 0 Click pen, 1 Nib, 2 Pencil, 3 Marker, 4 Stapler, 5 Glass pen, 6 Desk kit. See things.h.
// Three makers: ringing parts (`re`, `im`: what is hit), puffs of filtered noise (`puff`: what touches or
// rubs), and a hand that writes in strokes. The marker's squeak is an oscillator of its own.
#pragma once
#include <xmmintrin.h>
#include "dsp.h"

struct DeskThing {
    static constexpr int MODES = 16, PUFFS = 7, HITS = 6;
    alignas(16) float re[MODES]{}, im[MODES]{}, c[MODES]{}, s[MODES]{}, l[MODES]{}, r[MODES]{};
    float hz[MODES]{}, fall[MODES]{};
    struct Puff { float at, up, fall, hz, hz2, slide, q, gain, pan, pan2, grains, e; int kind; bool gone; Svf f; } puff[PUFFS];  // kind: 0 low, 1 band, 2 high. grains: a second, 0 is smooth
    struct Hit { float at, power, roof; } hits[HITS];
    int kind = 0, n = 0, puffs = 0, hit_n = 0, hit_at = 0, looked = 0;
    float rate = 48000, t = 0, bent = 1, drop = 0, drop_t = .02f, hard = .5f, bright = 1, off = 0, let = 1;
    bool over = true, was_held = true;
    Noise noise;
    // the hand
    float sx = 1, sd = .1f, gap = 0, press = 0, level = 0, pan0 = 0, pan1 = 0, due = 0, tooth = 0, place = 0;
    int strokes = 0, word = 0, most = 0;
    Svf tip[3];
    OnePole rough, dull;
    // the squeak
    float ph = 0, jit = 0, jit_to = 0, shiver = 0, life = 1, life_k = 1, f0 = 440;

    float some(float amount) { return 1 + amount * noise(); }
    void mode(float f, float amp, float t60, float pan) {
        if (n >= MODES || f > rate * .42f || f > 16000) return;
        re[n] = im[n] = 0, hz[n] = f, fall[n] = std::exp(-6.9f / (std::fmax(t60, .008f) * rate));
        l[n] = amp * std::sqrt(.5f * std::fmax(0.f, 1 - pan)) * 1.414f, r[n] = amp * std::sqrt(.5f * std::fmax(0.f, 1 + pan)) * 1.414f, n++;
    }
    void add(float at, int k, float f, float q, float up, float down, float gain, float pan = 0, float f2 = 0, float slide = .1f, float pan2 = 9, float grains = 0) {
        if (puffs < PUFFS) puff[puffs++] = {at, up, down, f, f2 > 0 ? f2 : f, slide, q, gain, pan, pan2 > 2 ? pan : pan2, grains, 0, k, false, {}};
    }
    float whole(float at) const { return std::fmax(1, std::round(at * f0)) / f0; }  // a second hit that never meets the first upside down
    void strike(float at, float power, float roof) { if (hit_n < HITS) hits[hit_n++] = {at, power, roof}; }
    void tune(float ratio) {
        bent = ratio;
        for (int i = 0; i < n; i++) { float w = TAU * std::fmin(hz[i] * ratio, rate * .48f) / rate; c[i] = std::cos(w) * fall[i], s[i] = std::sin(w) * fall[i]; }
    }

    void start(int which, float note, float vel, float tone, float ring, float sr, uint32_t seed) {
        noise.s = seed * 2654435761u | 1, noise.bits(), noise.bits();
        kind = which, rate = sr, n = puffs = hit_n = hit_at = looked = 0, t = drop = off = 0, let = 1, over = false, was_held = true;
        hard = clamp(tone * .75f + vel * .5f - .12f, .02f, 1), bright = std::exp2((tone - .5f) * 1.5f + (vel - .7f) * .6f), f0 = key_hz(note);
        std::memset(l, 0, sizeof l), std::memset(r, 0, sizeof r), std::memset(re, 0, sizeof re), std::memset(im, 0, sizeof im), std::memset(c, 0, sizeof c), std::memset(s, 0, sizeof s);
        float last = std::exp2((ring - .5f) * 4), side = clamp((note - 62) / 70, -.5f, .5f), high = std::exp2(-(note - 60) / 26), roof = 700 * std::exp2(hard * 4.2f) + f0 * 1.2f, lean = .22f * noise();
        switch (which) {
            case 0: {  // the button lands, the cam drops into its latch a moment later, and the barrel rings on the note
                static const float q[5] = {1, 2.756f, 5.404f, 8.933f, 13.34f}, a[5] = {.23f, .10f, .055f, .03f, .015f};
                for (int i = 0; i < 5; i++) mode(f0 * q[i] * (i ? some(.002f) : 1), a[i], .72f * high * last / std::pow(q[i], .62f), side + (i & 1 ? .3f : -.3f) * (i > 0));
                mode(f0 * 2, .045f, .34f * high * last, side);
                for (float f : {3150.f, 4420.f, 6130.f}) mode(f * some(.025f), .016f + .02f * hard, .055f, noise() * .6f);  // its spring
                float gap1 = whole(mix(.030f, .015f, vel) * some(.12f));
                strike(0, .62f, roof * .8f), strike(gap1, .62f, roof * 1.25f);
                add(0, 1, 1350 * bright * some(.05f), 1.1f, 0, .0030f, .20f * (.5f + hard), -.35f + lean), add(gap1, 1, 2700 * bright * some(.05f), 1.2f, 0, .0022f, .21f * (.4f + hard), .35f + lean);
                add(0, 0, 420, .7f, .0004f, .007f, .05f, lean);
                break;
            }
            case 1: case 2: {  // a hand writing: how fast it moves is how loud and how bright it is
                level = 0, sx = 1, strokes = word = 0, place = 0, press = 0, due = 0, tooth = 0, gap = .02f * noise.up(), rough.z = dull.z = 0;
                most = ring > .9f ? 1 << 30 : 1 + (int)(24 * ring * ring), bright = std::exp2((tone - .5f) * 1.8f + (vel - .7f) * .8f + (note - 60) / 60 - .5f);
                for (auto& f : tip) f.clear();
                mode(196 * some(.03f), .060f, .055f, lean), mode(415 * some(.03f), .035f, .035f, lean), mode((which == 1 ? 1480 : 930) * some(.03f), .022f, .025f, -lean);  // the desk under the paper
                break;
            }
            case 3:  // felt that sticks and slips, once for every wave of the note
                ph = 0, jit = jit_to = shiver = 0, life = 1, life_k = ring > .95f ? 1 : std::exp(-6.9f / (.22f * std::exp2(ring * 5) * rate));
                add(0, 1, 1700 * bright, .8f, .004f, .035f, .035f, lean);
                for (auto& f : tip) f.clear();
                break;
            case 4: {  // down through the paper, then the staple folds against its plate
                static const float q[7] = {1, 2, 2.92f, 4.16f, 5.43f, 6.79f, 8.21f}, a[7] = {.24f, .09f, .075f, .05f, .04f, .028f, .02f};
                for (int i = 0; i < 7; i++) mode(f0 * q[i] * (i ? some(.0015f) : 1), a[i], .46f * high * last / std::pow(q[i], .5f), side + (i & 1 ? .4f : -.4f) * (i > 0));
                mode(f0 * .5f, .10f, .16f * last, 0);
                float gap1 = whole(mix(.042f, .022f, vel) * some(.1f));
                strike(0, .75f, roof * .45f), strike(gap1, .55f, roof * 1.4f), strike(gap1 + whole(.011f), .2f, roof * 1.6f);
                add(0, 0, 520, .8f, .0005f, .012f, .11f, lean), add(gap1, 1, 2700 * bright, .8f, 0, .009f, .09f * (.4f + hard), .3f), add(gap1 + .011f, 2, 5200 * bright, .7f, 0, .012f, .028f * (.4f + hard), -.4f);
                add(gap1, 1, 1500, .9f, .001f, .022f, .035f, -.2f, 0, .1f, 9, 1600);
                break;
            }
            case 5: {  // a glass pen on the rim of an ink bottle: it bounces, and the glass is never quite round
                static const float q[5] = {1, 2.828f, 5.424f, 8.77f, 12.86f}, a[5] = {.20f, .085f, .05f, .026f, .012f};
                for (int i = 0; i < 5; i++) {
                    float life1 = std::fmin(6, 3.6f * std::exp2(-(note - 60) / 34) * last) / std::pow(q[i], .85f), d = (.8f + .5f * noise.up()) / 100, p = .55f - .05f * i;
                    mode(f0 * q[i] * semis(-d), a[i] * .55f, life1, side - p), mode(f0 * q[i] * semis(d), a[i] * .55f, life1 * .93f, side + p);
                }
                mode(f0 * 2.02f, .02f, .5f * last, 0);
                float hop = mix(.050f, .075f, vel) * some(.12f);
                strike(0, .95f, roof * 1.7f), strike(hop, .20f, roof * 1.5f), strike(hop * 1.62f, .09f, roof * 1.3f), strike(hop * 2.02f, .04f, roof);
                add(0, 1, 4300 * bright, 1.1f, 0, .0014f, .07f * (.3f + hard), lean), add(0, 0, 900, .8f, .0004f, .004f, .04f, lean), add(hop, 1, 5000 * bright, 1.3f, 0, .0012f, .016f, -lean);
                break;
            }
            default: kit(((int)std::lround(note) % 12 + 12) % 12, vel, std::exp2((ring - .5f) * 2.2f), lean);
        }
        while (n & 3) hz[n] = fall[n] = 0, n++;
        tune(semis(drop));
    }
    void kit(int key, float vel, float last, float lean) {
        float b = bright, h = .5f + .8f * hard, bare = 16000;
        switch (key) {
            case 0:  // kick: a thick book put down flat
                drop = 15 + 5 * vel, drop_t = .019f, mode(50, .40f, .40f * last, 0), mode(101, .07f, .15f * last, 0), mode(187 * some(.02f), .035f, .07f, 0), strike(0, 1, bare);
                add(0, 0, 480 * b, .7f, .0006f, .011f, .13f * h, 0), add(.004f, 1, 1500 * b, .7f, .002f, .016f, .030f * h, .3f);
                break;
            case 1:  // rim: a pen, clicked
                mode(1240 * some(.01f), .10f, .06f * last, -.2f), mode(2380 * some(.01f), .10f, .045f * last, .2f), mode(4650 * some(.02f), .05f, .03f * last, .3f), mode(620, .07f, .05f * last, 0);
                strike(0, .7f, 2600 * b), strike(.017f * some(.1f), .8f, 7000 * b), add(0, 1, 2400 * b, 1, 0, .002f, .12f * h, -.3f), add(.017f, 1, 4600 * b, 1.3f, 0, .0016f, .12f * h, .3f);
                break;
            case 2:  // snare: the stapler, right through
                drop = 3, drop_t = .012f, mode(182, .24f, .16f * last, 0), mode(334, .11f, .11f * last, .1f), mode(1130 * some(.01f), .035f, .07f * last, -.3f), mode(2360 * some(.01f), .03f, .09f * last, .35f), mode(3710 * some(.01f), .02f, .08f * last, -.35f);
                strike(0, 1, 2200 * b), strike(.012f, .5f, 9000 * b), add(0, 0, 900, .7f, .0004f, .013f, .13f * h, 0), add(.010f, 1, 2500 * b, .6f, .0008f, .038f * last, .13f * h, .15f), add(.012f, 1, 6000 * b, .8f, .0005f, .024f * last, .055f * h, -.25f);
                break;
            case 3:  // clap: a few sheets, snapped flat
                for (int i = 0; i < 3; i++) add(i * .0095f * some(.15f), 1, (1250 + 260 * i) * b, .9f, .0004f, .0042f, .19f * h, (i - 1) * .5f);
                add(.028f, 1, 1650 * b, .7f, .001f, .040f * last, .13f * h, .1f), add(.028f, 1, 3300 * b, .8f, .004f, .055f * last, .045f * h, -.35f, 0, .1f, .35f, 2600);
                mode(410, .05f, .05f, 0), strike(0, 1, bare);
                break;
            case 4:  // snap: a sticker, or a cap, letting go
                drop = -9, drop_t = .011f, mode(980 * some(.015f), .30f, .075f * last, lean), mode(1960, .05f, .04f * last, -lean), strike(0, 1, 6000 * b), add(0, 1, 3000 * b, 1, 0, .0018f, .09f * h, lean);
                break;
            case 5:  // low tom: a roll of tape
                drop = 6, drop_t = .03f, mode(86, .34f, .34f * last, -.15f), mode(151, .09f, .17f * last, .15f), mode(268, .04f, .09f, 0), strike(0, 1, bare), add(0, 0, 640 * b, .7f, .0005f, .009f, .11f * h, -.1f);
                break;
            case 6:  // hat: a pencil's tip
                for (float f : {3850.f, 6240.f, 8910.f}) mode(f * some(.03f), .035f, .035f * last, noise() * .5f);
                mode(1360 * some(.02f), .03f, .02f, 0), strike(0, 1, 9000 * b), add(0, 1, 6300 * b, .8f, .0002f, .0095f * last, .19f * h, lean), add(0, 1, 2900 * b, 1, 0, .003f, .05f * h, -lean);
                break;
            case 7:  // tom: the mug the pens live in
                drop = 4, drop_t = .024f, mode(163, .28f, .30f * last, .2f), mode(437, .07f, .20f * last, -.2f), mode(1236, .025f, .16f * last, .3f), strike(0, 1, 7000 * b), add(0, 0, 900 * b, .7f, .0004f, .007f, .10f * h, .1f);
                break;
            case 8:  // shaker: a pull of tape
                add(0, 1, 3500 * b, .8f, .020f, .022f * last, .17f * h, -.3f, 4700 * b, .03f, .3f, 1500), add(.004f, 1, 6900 * b, .9f, .024f, .018f * last, .055f * h, .35f, 0, .1f, 9, 2600), add(0, 1, 1500 * b, .8f, .016f, .018f, .035f * h, 0, 0, .1f, 9, 900);
                break;
            case 9:  // perc: a glass pen on its bottle
                for (int i = 0; i < 2; i++) { float d = semis(i ? .012f : -.012f), p = i ? .5f : -.5f; mode(1568 * d, .10f, .95f * last, p), mode(4434 * d, .045f, .5f * last, -p), mode(8505 * d, .02f, .28f * last, p); }
                strike(0, 1, 7000 * b), strike(.058f * some(.1f), .2f, 7000 * b), add(0, 1, 6400 * b, 1.2f, 0, .001f, .07f * h, lean);
                break;
            case 10:  // open hat: scissors, all the way along the blades
                for (float f : {3870.f, 5230.f, 7810.f, 10350.f}) mode(f * some(.012f), .022f, .30f * last, noise() * .7f);
                strike(0, .8f, 11000 * b), strike(.135f * last, .5f, 11000 * b), add(0, 1, 3600 * b, 1.8f, .003f, .085f * last, .10f * h, -.5f, 8200 * b, .09f * last, .5f, 5000), add(0, 1, 7600 * b, .8f, .002f, .060f * last, .06f * h, .3f, 0, .1f, -.3f), add(.135f * last, 1, 3200 * b, 1.4f, 0, .003f, .05f * h, .4f);
                break;
            default:  // crash: a big page, turned
                add(0, 1, 820 * b, .7f, .035f, .150f * last, .08f * h, -.6f, 2900 * b, .16f * last, .6f, 3400), add(0, 1, 3800 * b, .8f, .050f, .130f * last, .065f * h, -.5f, 6400 * b, .2f, .5f, 1500), add(0, 0, 420, .7f, .045f, .10f * last, .10f * h, -.3f, 0, .1f, .3f);
                add(.30f * last, 0, 900 * b, .7f, .003f, .022f, .07f * h, .5f), add(.31f * last, 1, 2100 * b, .8f, .004f, .045f, .035f * h, .5f, 0, .1f, 9, 1200);
        }
    }

    void release() {  // the key comes up: the pen clicks back, the stapler springs open
        float up = rate > 0 ? t : 0;
        if (kind == 0) hit_n = hit_at = 0, puffs = std::min(puffs, 4), strike(up, .16f, 5200 * bright), strike(up + .009f * some(.15f), .13f, 9000 * bright), add(up, 1, 2100 * bright, 1.2f, 0, .0022f, .045f * (.5f + hard), .4f), add(up + .009f, 1, 3300 * bright, 1.3f, 0, .0018f, .040f * (.4f + hard), -.3f);
        if (kind == 4) hit_n = hit_at = 0, puffs = std::min(puffs, 5), strike(up, .10f, 3000 * bright), add(up, 1, 1900 * bright, 1.1f, .0005f, .006f, .035f * (.5f + hard), -.3f);
        if (kind == 5 && t < .25f) hit_at = hit_n;  // lifted before it could bounce
    }

    void write(float* ol, float* orr, int many, bool held) {
        bool nib = kind == 1;
        if (sx >= 1 && gap <= 0) {  // the next stroke
            if (!held || strokes >= most) { off = 1; return; }
            if (word <= 0) word = nib ? 3 + (int)(noise.up() * 5) : 6 + 2 * (int)(noise.up() * 2), re[0] += .8f, re[1] += .8f, re[2] += .8f * press + .4f, place = nib && place < .5f ? place : 0;
            static const float beat[8] = {1, 1, 1.6f, 1, 1.3f, .9f, 2, 1};
            sx = 0, sd = nib ? .105f * beat[noise.bits() & 7] * some(.10f) : (strokes & 1 ? .118f : .130f) * some(.05f), press = (nib ? .62f + .38f * noise.up() : strokes & 1 ? .72f : 1) * some(.08f), strokes++, word--;
            pan0 = nib ? -.45f + place : strokes & 1 ? -.32f : .32f, place += .11f, pan1 = nib ? pan0 + .2f : -pan0;
            gap = word > 0 ? nib ? .012f + .03f * noise.up() : .006f : nib ? .14f + .16f * noise.up() : .20f + .10f * noise.up();
        }
        float v = 0;
        if (sx < 1) { float q = std::fmax(0, std::sin(PI * clamp(sx, 0, 1))); v = q * std::sqrt(q), sx += many / (sd * rate); }
        else gap -= many / rate;
        float want = v * press * let, pan = mix(pan0, pan1, clamp(sx, 0, 1)), gl = std::sqrt(.5f * std::fmax(0.f, 1 - pan)) * 1.414f, gr = std::sqrt(.5f * std::fmax(0.f, 1 + pan)) * 1.414f, was = level, up = (strokes & 1 ? .92f : 1.12f) * bright * (.72f + .4f * v);
        level = want;
        if (want + was < 1e-5f) return;
        tip[0].set((nib ? 1150 : 760) * up, nib ? 1.1f : .8f, rate), tip[1].set((nib ? 2500 : 1750) * up, nib ? 1.5f : .9f, rate), tip[2].set((nib ? 5200 : 3900) * up, nib ? 3.5f : .8f, rate), rough.low(nib ? 90 : 260 * (.3f + v), rate), dull.low((500 + (nib ? 5200 : 3600) * v) * bright, rate);  // the faster it moves, the brighter it rubs
        float every = rate / (620 * (.18f + v)), k = std::sqrt(rate / 48000), a = nib ? 1.0f : 1.1f, b = nib ? .55f : .50f, d = nib ? .05f : .09f, g = nib ? .80f : .62f;
        for (int i = 0; i < many; i++) {
            float x = noise() * (nib ? .16f : .5f);
            if (nib) { if ((due -= 1) <= 0) due += every * (.55f + .9f * noise.up()), tooth = (.8f + .9f * noise.up()) * k; x += tooth, tooth *= -.35f; }  // the tines catch on the paper's fibres
            else tooth += (std::fabs(rough.lp(noise())) * 9 - tooth) * .05f, x *= .35f + tooth * 1.2f;                                              // graphite, over grain
            x = dull.lp(x * k) * 1.5f;
            float w = tip[0](x).band * a, y = tip[1](x).band * b, z = tip[2](x).band * d, e = mix(was, level, (float)i / many) * g;
            ol[i] += (w + y * .8f + z * 1.2f) * e * gl, orr[i] += (w + y * 1.2f + z * .8f) * e * gr;
        }
    }
    void squeak(float* ol, float* orr, int many, float ratio, bool held) {
        if (!held && off <= 0) off = 1e-4f;
        if (off > 0) off += many / rate;
        jit_to += (noise() - jit_to) * .06f, jit += (jit_to - jit) * std::fmin(1, 90.f * many / rate), shiver += (noise() - shiver) * std::fmin(1, 260.f * many / rate);
        float st = -3.2f * std::exp(-t / .016f) + .22f * std::sin(TAU * 31 * t) * std::exp(-t / .09f) + jit * .10f - (off > 0 ? 2.5f * std::fmin(1, off / .05f) : 0);
        float f = f0 * ratio * semis(st), step = f / rate, a[12], sum = .0001f;
        int most_k = std::min(12, (int)(rate * .42f / f));
        for (int k = 0; k < most_k; k++) {
            float fk = f * (k + 1), x1 = std::log2(fk / (1500 * bright)), x2 = std::log2(fk / (3300 * bright));
            a[k] = std::pow(k + 1.f, -1.75f + .55f * hard) * (.55f + 1.3f * std::exp(-x1 * x1 * 3) + 1.0f * std::exp(-x2 * x2 * 5)), sum += a[k];
        }
        float up = 1 - std::exp(-t / .006f), end = off > 0 ? std::exp(-off / .018f) : 1, e0 = up * end * (1 + .16f * shiver) * .30f / std::pow(sum, .8f);
        tip[0].set(clamp(f * 3, 900, 5200), 1.2f, rate);
        float air = .10f * std::sqrt(rate / 48000) * (.6f + hard);
        if (level == 0) level = e0;
        for (int i = 0; i < many; i++) {
            float p = TAU * ph, s1 = std::sin(p), c2 = 2 * std::cos(p), s0 = 0, o = 0;
            for (int k = 0; k < most_k; k++) { o += s1 * a[k]; float s2 = c2 * s1 - s0; s0 = s1, s1 = s2; }
            float slip = ph < .34f ? 1.f : .35f, rub = tip[0](noise() * slip).band * air, e = mix(level, e0, (float)i / many) * life;
            life *= life_k, ol[i] += (o + rub) * e, orr[i] += (o + rub * .55f) * e;
            ph += step, ph -= (int)ph;
        }
        level = e0;
        if (off > .16f || life < 3e-4f) over = true;
    }

    void run(float* ol, float* orr, int many, float ratio, bool held) {
        if (over) return;
        if (was_held && !held) was_held = false, release();
        float dt = many / rate;
        float now = ratio;
        if (std::fabs(drop) > .01f) drop *= std::exp(-dt / drop_t), now *= semis(drop);
        if (std::fabs(now / bent - 1) > 2e-5f) tune(now);
        for (int k = 0; k < many && n; k++) {
            while (hit_at < hit_n && (hits[hit_at].at - t) * rate <= k) {
                const Hit& h = hits[hit_at++];
                for (int i = 0; i < n; i++) if (hz[i] > 0) { float x = hz[i] / h.roof; re[i] += h.power / (1 + x * x); }
            }
            __m128 sl = _mm_setzero_ps(), sr = sl;
            for (int i = 0; i < n; i += 4) {
                __m128 a = _mm_load_ps(re + i), b = _mm_load_ps(im + i), co = _mm_load_ps(c + i), si = _mm_load_ps(s + i);
                __m128 x = _mm_sub_ps(_mm_mul_ps(a, co), _mm_mul_ps(b, si)), y = _mm_add_ps(_mm_mul_ps(a, si), _mm_mul_ps(b, co));
                _mm_store_ps(re + i, x), _mm_store_ps(im + i, y);
                sl = _mm_add_ps(sl, _mm_mul_ps(y, _mm_load_ps(l + i))), sr = _mm_add_ps(sr, _mm_mul_ps(y, _mm_load_ps(r + i)));
            }
            alignas(16) float q[4], w[4];
            _mm_store_ps(q, sl), _mm_store_ps(w, sr), ol[k] += q[0] + q[1] + q[2] + q[3], orr[k] += w[0] + w[1] + w[2] + w[3];
        }
        int busy = hit_n - hit_at;
        for (int j = 0; j < puffs; j++) {
            Puff& p = puff[j];
            if (p.gone) continue;
            busy++;
            float at = t - p.at;
            if (at < 0) continue;
            float end = at + dt, e1 = end < p.up ? end / p.up : std::exp(-(end - p.up) / p.fall), f = p.hz2 != p.hz ? p.hz * std::pow(p.hz2 / p.hz, 1 - std::exp(-at / p.slide)) : p.hz;
            if (at < dt && p.up <= 0) p.e = 1;
            f = std::fmin(f, rate * .42f), p.f.set(f, p.q, rate);
            float same = 1.73f / (p.kind == 0 ? std::sqrt(PI * f * p.q / rate) : p.kind == 1 ? std::sqrt(PI * f * p.q / rate) : std::sqrt(1 - 1.9f * f / rate));  // as loud whatever its band and the sample rate
            float x = clamp(at / (p.up + p.fall * 3), 0, 1), pan = mix(p.pan, p.pan2, x), g = p.gain * same, gl = g * std::sqrt(.5f * std::fmax(0.f, 1 - pan)) * 1.414f, gr = g * std::sqrt(.5f * std::fmax(0.f, 1 + pan)) * 1.414f;
            float each = p.grains > 0 ? std::fmin(1, p.grains / rate) : 1, tall = std::fmin(1 / std::sqrt(each), 3.2f) / 3;
            for (int i = 0; i < many; i++) {
                float in = each >= 1 ? noise() : noise.up() < each ? std::copysign(std::fmin(1 / (noise.up() + 1e-3f), 5), noise()) * tall * .58f : 0;  // paper crackles by a power law: many small, a few big
                auto o = p.f(in);
                float y = (p.kind == 0 ? o.low : p.kind == 1 ? o.band : o.high) * mix(p.e, e1, (float)i / many);
                ol[i] += y * gl, orr[i] += y * gr;
            }
            p.e = e1;
            if (at > p.up && e1 < 5e-4f) p.gone = true;
        }
        if (kind == 1 || kind == 2) write(ol, orr, many, held);
        if (kind == 3) squeak(ol, orr, many, ratio, held);
        if (!held) let *= std::exp(-dt / .05f);  // the hand lifts
        t += dt;
        if ((++looked & 31) || busy || kind == 3 || ((kind == 1 || kind == 2) && off <= 0)) return;
        float left = 0;
        for (int i = 0; i < n; i++) left = std::fmax(left, (re[i] * re[i] + im[i] * im[i]) * (l[i] * l[i] + r[i] * r[i]));
        if (left < 1e-10f || (!held && t > 60)) over = true;
    }
    bool done() const { return over; }
};
