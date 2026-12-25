// Things that are struck or plucked, built from their overtones: pianos, bells, strings, wood.
// Each overtone is a point going round a circle that shrinks at its own speed.
#pragma once
#include <xmmintrin.h>
#include "dsp.h"

struct Body {
    static constexpr int MOST = 64;
    alignas(16) float re[MOST]{}, im[MOST]{}, c[MOST]{}, s[MOST]{}, l[MOST]{}, r[MOST]{};
    float hz[MOST]{}, fall[MOST]{};  // fall: how much is left after one sample
    int n = 0;
    float rate = 44100, bent = 1, soft_in = 0, soft_k = 1, knock = 0, knock_fall = 0, bark = 0, drop = 0, drop_k = 0;
    Svf knocked;
    Noise noise;
    bool holds = false;  // sounds for as long as the key is down

    void add(float f, float amp, float t60, float pan) {
        if (n >= MOST || f > rate * .45f || f > 17000 || amp < 1e-5f) return;
        float ph = noise.up() * .6f;  // not all at once: softer at the very start
        re[n] = std::cos(ph), im[n] = std::sin(ph), hz[n] = f;
        fall[n] = std::exp(-6.9f / (std::fmax(t60, .01f) * rate));
        pan = clamp(pan, -1, 1);
        l[n] = amp * std::sqrt(.5f * std::fmax(0.f, 1 - pan)) * 1.4f, r[n] = amp * std::sqrt(.5f * std::fmax(0.f, 1 + pan)) * 1.4f;
        n++;
    }
    void tune(float ratio) {
        bent = ratio;
        for (int i = 0; i < n; i++) {
            float w = TAU * std::fmin(hz[i] * ratio, rate * .48f) / rate;
            c[i] = std::cos(w) * fall[i], s[i] = std::sin(w) * fall[i];
        }
        while (n & 3) l[n] = r[n] = re[n] = im[n] = c[n] = s[n] = hz[n] = fall[n] = 0, n++;
    }

    // kind: position in the Body list. All of tone, ring, vel are 0..1
    void strike(int kind, float key, float vel, float tone, float ring, float sr, uint32_t seed) {
        rate = sr, n = 0, knock = 0, bark = 0, soft_in = 0, soft_k = 1, drop = 0, holds = false, noise.s = seed | 1;
        std::memset(l, 0, sizeof l), std::memset(r, 0, sizeof r);
        float f = key_hz(key), last = std::exp2((ring - .5f) * 3.6f), side = clamp((key - 62) / 70, -.6f, .6f);
        float hard = clamp(tone * .75f + vel * .5f - .12f, .02f, 1);
        auto rnd = [&] { return noise(); };
        auto ratios = [&](std::initializer_list<std::pair<float, float>> all, float t, float slope, float wide, float twin = 0) {
            int i = 0;
            for (auto [q, a] : all) {
                float tilt = q > 1 ? std::pow(q, (tone - .6f) * 1.6f) * mix(.55f, 1.15f, vel) : 1, pan = side * .5f + (i++ & 1 ? wide : -wide);
                float life = t * last / std::pow(std::fmax(q, 1), slope);
                add(f * q, a * tilt, life, pan);
                if (twin > 0) add(f * q * semis(twin * (1 + .3f * rnd())), a * tilt * .7f, life * 1.1f, -pan);
            }
        };
        auto bump = [&](float hz_, float wide, float amount) { knock = amount, knock_fall = std::exp(-1 / (wide * rate)), knocked.clear(), knocked.set(hz_, .9f, rate); };
        switch (kind) {
            case 1: case 2: {  // grand, felt
                bool felt = kind == 2;
                float B = .00017f * std::exp(std::fmax(0, key - 45) * .072f) + .00025f * std::exp(-std::fmax(0, key - 21) * .12f);
                float t = clamp(17 * std::exp2(-(key - 30) / 15.f), .55f, 22) * last * (felt ? .7f : 1);
                float roof = felt ? 260 + 1500 * hard * hard + f * .8f : 520 + 8200 * hard * hard + f * 1.1f, slope = felt ? 1.15f : .82f;
                int most = std::min(28, (int)(14000 / f) + 1);
                float sum = 0, amp[29];
                for (int i = 1; i <= most; i++) {
                    float fi = f * i * std::sqrt(1 + B * i * i);
                    amp[i] = (.12f + std::fabs(std::sin(i * PI * .1217f))) / std::pow((float)i, slope) / (1 + (fi / roof) * (fi / roof)) * (1 + .22f * rnd());
                    sum += amp[i];
                }
                float g = 1.15f / std::pow(std::fmax(sum, .2f), .8f);
                for (int i = 1; i <= most; i++) {
                    float fi = f * i * std::sqrt(1 + B * i * i), life = t / (1 + fi * .00042f + i * .05f), pan = side + (i & 1 ? .22f : -.22f) + .1f * rnd();
                    float cents = (.35f + .25f * rnd()) / 100;
                    add(fi * semis(-cents), amp[i] * g * .68f, life * .24f, pan);
                    add(fi * semis(cents), amp[i] * g * .42f, life * 1.15f, -pan * .6f);
                }
                for (float w : {88.f, 143.f, 231.f}) add(w * (1 + .02f * rnd()), .05f * (felt ? 1.5f : 1) * vel * vel, .16f, .2f * rnd());
                bump(felt ? 700 : clamp(f * 5, 1100, 6000), felt ? .010f : .005f, (felt ? .30f : .22f) * (.3f + hard));
                soft_k = 1 - std::exp(-1 / (rate * (felt ? .0032f : mix(.0011f, .0002f, hard))));
                break;
            }
            case 3:  // electric
                ratios({{1, 1.f}, {2, .10f + .34f * vel * tone}, {3, .05f + .16f * vel * tone}, {4, .06f * vel}, {5, .03f * vel}}, 5.5f * std::exp2(-(key - 60) / 28), .75f, .12f, .006f);
                add(f * 7.02f, .20f * hard, .35f * last, side), add(f * 14.1f, .11f * hard * vel, .12f * last, -side);
                bump(f * 3, .004f, .08f * vel), bark = .3f + 1.9f * vel * tone;
                break;
            case 4:  // bell
                ratios({{.5f, .28f}, {1, 1.f}, {1.19f, .5f}, {1.5f, .3f}, {2, .62f}, {2.51f, .28f}, {2.66f, .22f}, {3.01f, .3f}, {4.1f, .2f}, {5.43f, .13f}, {6.79f, .08f}, {8.21f, .05f}}, 7, .8f, .35f, .012f);
                bump(f * 6, .002f, .14f * hard);
                break;
            case 5:  // music box
                ratios({{1, 1.f}, {2.01f, .10f}, {2.757f, .30f}, {5.404f, .22f}, {8.933f, .11f}, {13.34f, .05f}}, 2.6f, .75f, .25f, .004f);
                bump(5200, .0016f, .26f * hard);
                break;
            case 6:  // marimba
                ratios({{1, 1.f}, {3.99f, .32f}, {9.6f, .13f}, {16.7f, .05f}}, .95f * std::exp2(-(key - 60) / 26), 1.05f, .15f);
                bump(clamp(f * 3, 500, 3200), .005f, .30f * hard);
                break;
            case 7:  // kalimba
                ratios({{1, 1.f}, {2, .05f}, {5.84f, .24f}, {6.21f, .1f}, {11.6f, .07f}}, 1.9f, .9f, .2f, .003f);
                add(180, .07f, .09f, 0), bump(3400, .003f, .22f * hard);
                break;
            case 8:  // glass
                ratios({{1, 1.f}, {2.32f, .34f}, {4.25f, .22f}, {6.63f, .11f}, {9.38f, .06f}}, 9, .55f, .5f, .03f);
                soft_k = 1 - std::exp(-1 / (rate * .018f));
                break;
            case 9: case 10: case 11: {  // pluck, harp, guitar
                float at = kind == 9 ? .21f : kind == 10 ? .43f : .165f, slope = kind == 9 ? 1.05f : kind == 10 ? 1.5f : 1.1f;
                float t = (kind == 9 ? 1.7f : kind == 10 ? 4.6f : 3.6f) * std::exp2(-(key - 55) / 30) * last, roof = 500 + 9500 * hard * hard + f;
                for (int i = 1; i <= std::min(26, (int)(15000 / f) + 1); i++) {
                    float fi = f * i * std::sqrt(1 + .00009f * i * i), a = std::fabs(std::sin(i * PI * at)) / std::pow((float)i, slope) / (1 + (fi / roof) * (fi / roof));
                    if (kind == 11) a *= 1 + 1.1f * std::exp(-std::pow((fi - 210) / 90, 2.f)) + .6f * std::exp(-std::pow((fi - 420) / 120, 2.f));
                    add(fi * semis(.004f * rnd()), a * .95f, t / (1 + .16f * i + fi * .0002f), side + (i & 1 ? .2f : -.2f));
                    if (kind == 10) add(fi * semis(.011f), a * .4f, t * .8f / (1 + .16f * i), -side);
                }
                bump(kind == 11 ? 1900 : 2900, .0028f, (kind == 11 ? .30f : .2f) * hard);
                break;
            }
            case 12: {  // organ
                static const float q[9] = {.5f, 1.498f, 1, 2, 2.997f, 4, 5.04f, 5.99f, 8};
                for (int i = 0; i < 9; i++) add(f * q[i], (i == 2 ? .5f : i < 2 ? .42f : .52f * std::pow(tone * 1.25f, (float)(i - 2) * .55f)) * .8f, 1e6f, (i & 1 ? .15f : -.15f));
                bump(2400, .0018f, .12f), holds = true;
                soft_k = 1 - std::exp(-1 / (rate * .003f));
                break;
            }
            case 13:  // log drum: hollow wood with a falling note and a growl
                ratios({{1, 1.f}, {2.02f, .30f}, {3.07f, .15f}, {4.6f, .06f}}, .95f, .55f, .06f);
                bump(clamp(f * 4, 240, 1500), .007f, .5f * hard), bark = 1 + 4.2f * tone * (.4f + vel);
                drop = 9.5f * (.4f + .6f * vel), drop_k = std::exp(-16 / (.030f * rate));
                break;
        }
        tune(semis(drop));
    }
    void run(float* ol, float* orr, int many, float ratio, float gain) {
        if (drop > .01f) drop *= std::pow(drop_k, many / 16.f), ratio *= semis(drop);
        if (std::fabs(ratio / bent - 1) > 2e-5f) tune(ratio);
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
            soft_in += (1 - soft_in) * soft_k;
            float a = (q[0] + q[1] + q[2] + q[3]) * soft_in, b = (w[0] + w[1] + w[2] + w[3]) * soft_in;
            if (knock > 1e-4f) { float t = knocked(noise() * knock).band * 1.6f; knock *= knock_fall, a += t, b += t; }
            if (bark > 0) { float g = 1 + bark; a = soft(a * g) / std::sqrt(g), b = soft(b * g) / std::sqrt(g); }
            ol[k] += a * gain, orr[k] += b * gain;
        }
    }
    float left() const {  // is there still something to hear
        float e = 0;
        for (int i = 0; i < n; i++) e = std::fmax(e, (re[i] * re[i] + im[i] * im[i]) * (l[i] * l[i] + r[i] * r[i]));
        return std::sqrt(e);
    }
};
