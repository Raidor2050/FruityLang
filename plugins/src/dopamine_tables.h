// Dopamine's wavetables: families of single waves you can walk through. Made once from their overtones,
// each frame kept in ten versions with fewer and fewer of them, so high notes don't whistle.
#pragma once
#include <complex>
#include "dsp.h"

struct Bank {
    static constexpr int TOP = 512, MIPS = 10, FRAMES = 16, MANY = 25;
    static constexpr int size(int m) { return m < 2 ? 2048 : m < 5 ? 4096 >> m : 256; }
    static constexpr int start(int m) { int at = 0; for (int i = 0; i < m; i++) at += size(i) + 2; return at; }
    static constexpr int FRAME = 2048 * 2 + 1024 + 512 + 256 * 6 + 20;  // every version of one frame
    using C = std::complex<float>;

    static int pick(float step) {  // step: how much of the cycle one moment covers. The few overtones that fold land above 16 kHz
        int m = 0;
        for (float top = TOP * step; top > .62f && m < MIPS - 1; top *= .5f) m++;
        return m;
    }
    struct Fft {
        static constexpr int MOST = 4096;
        std::vector<C> w = std::vector<C>(MOST / 2);
        Fft() { for (int i = 0; i < MOST / 2; i++) w[i] = std::polar(1.f, TAU * i / MOST); }
        void run(C* a, int n) const {
            for (int i = 1, j = 0; i < n; i++) {
                int bit = n >> 1;
                for (; j & bit; bit >>= 1) j ^= bit;
                j ^= bit;
                if (i < j) std::swap(a[i], a[j]);
            }
            for (int len = 2; len <= n; len <<= 1)
                for (int i = 0, by = MOST / len; i < n; i += len)
                    for (int k = 0; k < len / 2; k++) {
                        C u = a[i + k], t = w[k * by];
                        float re = a[i + k + len / 2].real(), im = a[i + k + len / 2].imag();
                        C v(re * t.real() - im * t.imag(), re * t.imag() + im * t.real());
                        a[i + k] = u + v, a[i + k + len / 2] = u - v;
                    }
        }
    };
    static const Fft& fft() { static const Fft f; return f; }

    // two frames at once from their overtones; `loud` is found on the fullest version and kept for the rest
    static void draw(const C* one, const C* two, int m, float* a, float* b, float* loud, C* room, float most = 8) {
        int n = size(m), top = TOP >> m;
        std::fill(room, room + n, C(0));
        for (int k = 1; k <= top; k++) {
            C x = one[k], y = two[k], i(0, 1);
            room[k] += (x + i * y) * .5f, room[n - k] += (std::conj(x) + i * std::conj(y)) * .5f;
        }
        fft().run(room, n);
        if (!m) for (int c = 0; c < 2; c++) {
            float peak = 1e-9f, sq = 1e-9f;
            for (int i = 0; i < n; i++) { float v = c ? room[i].imag() : room[i].real(); peak = std::fmax(peak, std::fabs(v)), sq += v * v; }
            loud[c] = std::fmin(most, std::fmin(1.15f / peak, .40f / std::sqrt(sq / n)));
        }
        a += start(m), b += start(m);
        for (int i = 0; i < n; i++) a[i] = room[i].real() * loud[0], b[i] = room[i].imag() * loud[1];
        for (int i = 0; i < 2; i++) a[n + i] = a[i], b[n + i] = b[i];
    }
    static void hear(const float* wave, int n, C* over, C* room) {  // the other way: a drawn cycle into its overtones
        for (int i = 0; i < n; i++) room[i] = wave[i];
        fft().run(room, n);
        for (int k = 0; k <= TOP; k++) over[k] = k && k < n / 2 ? std::conj(room[k]) * (2.f / n) : C(0);
    }

    std::vector<float> d = std::vector<float>((size_t)MANY * FRAMES * FRAME);
    const float* table(int t) const { return &d[(size_t)t * FRAMES * FRAME]; }
    static const Bank& all() { static const Bank b; return b; }

private:
    static float bump(float f, float at, float wide) { float x = (f - at) / wide; return std::exp(-x * x); }
    static float rnd(int a, int b) { Noise n; n.s = 1 + a * 7919u + b * 104729u; n.bits(), n.bits(), n.bits(); return n.up(); }
    static float vowel(float hz, float x, float wide) {  // oo, oh, ah, eh, ee
        static const float f[5][3] = {{320, 720, 2300}, {450, 830, 2600}, {760, 1180, 2650}, {500, 1880, 2550}, {290, 2250, 3050}}, g[5][3] = {{1, .35f, .05f}, {1, .55f, .10f}, {1, .75f, .22f}, {1, .5f, .3f}, {1, .4f, .32f}};
        float at = x * 3.999f, o = 0;
        int i = (int)at;
        at -= i, at = at * at * (3 - 2 * at);
        for (int k = 0; k < 3; k++) o += mix(g[i][k], g[i + 1][k], at) * bump(hz, mix(f[i][k], f[i + 1][k], at), wide * (90 + 50 * k));
        return o;
    }
    static bool drawn(int t) { return t == 12 || t == 15 || t == 16 || t == 17 || t == 18 || t == 22; }
    static float cycle(int t, float x, float p) {  // the ones made by bending a sine
        float s = std::sin(TAU * p);
        switch (t) {
            case 12: return std::sin(TAU * p + 2.4f * x * s) + .22f * x * std::sin(TAU * 14 * p) * (1 - .4f * x);  // a tine
            case 15: return std::sin(TAU * p + (.25f + 3.2f * x) * std::sin(TAU * 5 * p)) + (.2f + .5f * x) * std::sin(TAU * 3 * p + 2 * x * std::sin(TAU * 11 * p));
            case 16: return soft(1.6f * std::sin(TAU * p + 5.5f * x * s + 2.2f * x * x * std::sin(TAU * 2 * p + 1)) + .6f * x * std::sin(TAU * 3 * p + 3 * x * s));
            case 17: return std::sin(1.5708f * (1 + 6.5f * x) * (s + .22f * x));
            case 18: { float r = 1 + 6 * x, q = p * r; q -= std::floor(q); return (1 - 2 * q) * (1 - .55f * p * std::fmin(1, x * 5)); }
            default: { float steps = std::exp2(5.5f - 4 * x), q = (std::floor(p * steps * 2) + .5f) / (steps * 2); return mix(s, std::round(std::sin(TAU * q) * steps * .5f) / (steps * .5f), std::fmin(1, .3f + x * 2)); }
        }
    }
    static C partial(int t, float x, int n) {
        float f = (float)n, a = 0, ph = 0, odd = (float)(n & 1), hz = f * 130;
        auto saw = [&](int by) { return n % by ? 0.f : (float)by / n; };
        switch (t) {
            case 0: {
                float w[4] = {n == 1 ? 1.f : 0, odd / (f * f) * (n % 4 == 1 ? 1.f : -1.f) * .81f, .55f / f, odd * .9f / f}, at = x * 2.9999f;
                a = mix(w[(int)at], w[(int)at + 1], at - (int)at);
                break;
            }
            case 1: a = std::sin(PI * f * mix(.5f, .035f, std::pow(x, .7f))) / f, ph = .25f; break;
            case 2: a = 1 / f / std::sqrt(1 + std::pow(f / std::exp2(.4f + x * 8), 6.f)); break;
            case 3: a = saw(1) * (1 - .45f * x) + saw(2) * clamp(x * 3, 0, 1) * .55f + saw(4) * clamp(x * 3 - 1, 0, 1) * .45f + saw(8) * clamp(x * 3 - 2, 0, 1) * .4f; break;
            case 4: a = saw(1) * (1 - .6f * x) + saw(3) * x * .7f + saw(6) * x * x * .5f, a /= 1 + f * f * mix(.02f, .0005f, x); break;
            case 5: a = (.05f + 1.6f * vowel(hz, x, 1)) / std::pow(f, .35f) + (n == 1) * .25f, ph = f * f * .0021f; break;
            case 6: a = (.06f + vowel(hz, .2f + .45f * x, 1.9f) + .16f * x * bump(hz, 3000, 900)) / std::pow(f, .55f) + (n == 1) * .3f, ph = rnd(n, 6); break;
            case 7: a = .1f * (n < 48) + 1.3f * bump(f, 2 + 20 * x * x + 3 * x, 1.1f + x) + .6f * bump(f, 7 + 30 * x, 1.6f), ph = f * f * .004f; break;
            case 8: a = std::pow(f, -1.55f + .55f * x) * (1 + 1.1f * bump(std::log2(f), 1.6f + .5f * x, .35f) + .8f * bump(std::log2(f), 3.3f, .4f) * x + .5f * std::sin(f * 1.9f)) * .7f, ph = rnd(n, 8) * .35f; break;
            case 9: a = 1 / (1 + std::pow(f / (1.3f + 13 * x * x), 2.3f)) * (.6f + .9f * bump(f, 4 + 3 * x, 2.5f)) / std::pow(f, .25f), ph = f * f * .0015f; break;
            case 10: a = (n & 1 ? 1.f : .06f + .8f * x) / f * (1 + 1.7f * bump(f, 5, 2) + 1.2f * bump(f, 11, 3) * x) / (1 + f * f * mix(.006f, .0008f, x)); break;
            case 11: {  // drawbars: five settings, from a flute to all of them out
                static const float bars[5][8] = {{1, .15f, 0, 0, 0, 0, 0, 0}, {1, .3f, .7f, 0, 0, 0, 0, 0}, {.9f, .8f, .5f, .5f, 0, .1f, 0, .3f}, {.8f, .9f, .7f, .7f, .35f, .5f, 0, .5f}, {.9f, 1, .9f, .9f, .7f, .8f, 0, .9f}};
                float at = x * 3.999f;
                int i = (int)at;
                a = n <= 8 ? mix(bars[i][n - 1], bars[i + 1][n - 1], at - i) : n == 12 || n == 16 ? .28f * x * x : 0;
                break;
            }
            case 13: { static const int on[6] = {1, 4, 9, 14, 20, 27}; for (int i = 0; i < 6; i++) if (n == on[i]) a = i ? .62f * bump((float)i, .4f + 5 * x, 1.1f) + .06f : 1; break; }
            case 14: { static const int on[9] = {1, 3, 5, 8, 11, 16, 23, 31, 42}; for (int i = 0; i < 9; i++) if (n == on[i]) a = (i ? .75f * bump((float)i, 1 + 6 * x, 1.7f) + .05f : .8f), ph = rnd(i, 14); break; }
            case 19: { float c = std::exp2(.6f + x * 5.6f); a = 1 / f / (1 + std::pow(f / c, 4.f)) + 1.9f * bump(f, c, .5f + c * .09f) / std::sqrt(c); break; }
            case 20: a = std::pow(f, -.85f) * (.5f + .5f * std::cos(TAU * (f - 1) * mix(.5f, .045f, std::sqrt(x)))); break;
            case 21: a = std::pow(f, -.8f) * std::pow(.5f + .5f * std::cos(TAU * (std::log2(f) * .8f - x)), 1.6f) + (n == 1) * .35f, ph = f * f * .0011f; break;
            case 23: {  // each overtone comes and goes in its own time
                float at = x * 5, i = std::floor(at), u = at - i;
                u = u * u * (3 - 2 * u), a = std::pow(f, -1.05f) * std::pow(mix(rnd(n, 30 + (int)i), rnd(n, 31 + (int)i), u), 2.f) * 2 + (n == 1) * .5f, ph = rnd(n, 23);
                break;
            }
            case 24: a = std::pow(f, -.75f) * std::pow(.5f + .5f * std::cos(TAU * ((n % 5) / 5.f - x)), 3.f) / (1 + f * f * .0006f) + (n == 1) * .6f; break;
        }
        return std::polar(a, TAU * ph - PI / 2);
    }
    Bank() {
        std::vector<C> room(4096), a(TOP + 1), b(TOP + 1);
        std::vector<float> w(4096);
        for (int t = 0; t < MANY; t++)
            for (int f = 0; f < FRAMES; f += 2) {
                float loud[2], *to = &d[(size_t)(t * FRAMES + f) * FRAME];
                for (int c = 0; c < 2; c++) {
                    float x = (f + c) / (FRAMES - 1.f);
                    C* over = c ? b.data() : a.data();
                    if (drawn(t)) { for (int i = 0; i < 4096; i++) w[i] = cycle(t, x, i / 4096.f); hear(w.data(), 4096, over, room.data()); }
                    else for (int n = 1; n <= TOP; n++) over[n] = partial(t, x, n);
                }
                for (int m = 0; m < MIPS; m++) draw(a.data(), b.data(), m, to, to + FRAME, loud, room.data());
            }
    }
};

// The table someone draws: four frames of 32 points. Rebuilt a slice at a time next to the one that is playing,
// so drawing never stops the music, or all at once while nothing sounds.
struct Drawing {
    std::vector<float> bank[2] = {std::vector<float>(4 * Bank::FRAME), std::vector<float>(4 * Bank::FRAME)};
    std::vector<Bank::C> room = std::vector<Bank::C>(4096), over[4] = {std::vector<Bank::C>(Bank::TOP + 1), std::vector<Bank::C>(Bank::TOP + 1), std::vector<Bank::C>(Bank::TOP + 1), std::vector<Bank::C>(Bank::TOP + 1)};
    float point[128]{}, loud[4]{}, wave[2048]{};
    int live = 0, job = -1;
    bool stale = false;
    const float* table() const { return bank[live].data(); }
    void begin() { job = 0, stale = false; }
    bool step() {  // false when there is nothing left to do
        if (job < 0) return false;
        if (job < 4) {
            for (int i = 0; i < 2048; i++) {
                float at = i / 64.f - .5f, f = at - std::floor(at);
                int k = (int)std::floor(at) & 31;
                wave[i] = mix(point[job * 32 + k], point[job * 32 + ((k + 1) & 31)], f);
            }
            Bank::hear(wave, 2048, over[job].data(), room.data());
        } else {
            int m = (job - 4) / 2, two = (job & 1) * 2;
            float* to = bank[1 - live].data() + two * Bank::FRAME;
            Bank::draw(over[two].data(), over[two + 1].data(), m, to, to + Bank::FRAME, loud + two, room.data(), 3);
        }
        if (++job == 4 + 2 * Bank::MIPS) live = 1 - live, job = -1;
        return true;
    }
};
