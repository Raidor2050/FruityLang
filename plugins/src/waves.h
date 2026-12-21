// Single-cycle waves, each kept in eleven versions with fewer and fewer overtones, so high notes
// never whistle. Made once, from their overtones.
#pragma once
#include <complex>
#include "dsp.h"

struct Waves {
    static constexpr int N = 2048, MIPS = 11, MANY = 20;
    std::vector<float> d = std::vector<float>((size_t)MANY * MIPS * (N + 1));
    const float* table(int wave, float step) const {  // step: how much of the cycle one sample covers
        int m = 0;
        for (float top = 1024 * step; top > .47f && m < MIPS - 1; top *= .5f) m++;
        return &d[(size_t)(wave * MIPS + m) * (N + 1)];
    }
    static float look(const float* t, float p) {
        float x = p * N;
        int i = (int)x;
        float f = x - i;
        i &= N - 1;
        return t[i] + (t[i + 1] - t[i]) * f;
    }
    static const Waves& all() {
        static const Waves w;
        return w;
    }

private:
    static void fft(std::vector<std::complex<float>>& a) {
        for (int i = 1, j = 0; i < N; i++) {
            int bit = N >> 1;
            for (; j & bit; bit >>= 1) j ^= bit;
            j ^= bit;
            if (i < j) std::swap(a[i], a[j]);
        }
        for (int len = 2; len <= N; len <<= 1) {
            std::complex<float> w0 = std::polar(1.f, TAU / len);
            for (int i = 0; i < N; i += len) {
                std::complex<float> w = 1;
                for (int k = 0; k < len / 2; k++) {
                    auto u = a[i + k], v = a[i + k + len / 2] * w;
                    a[i + k] = u + v, a[i + k + len / 2] = u - v, w *= w0;
                }
            }
        }
    }
    static float bump(float f, float at, float wide) { float x = (f - at) / wide; return std::exp(-x * x); }
    static std::complex<float> partial(int wave, int n, Noise& r) {
        float x = (float)n, a = 0, ph = 0, odd = (float)(n & 1), hz = x * 130;
        switch (wave) {
            case 0: a = n == 1; break;
            case 1: a = odd / (x * x) * (n % 4 == 1 ? 1 : -1); break;
            case 2: a = 1 / x; break;
            case 3: a = odd / x; break;
            case 4: a = std::sin(PI * x * .22f) / x * 1.2f, ph = .25f; break;
            case 5: a = 1 / std::pow(x, 1.5f); break;
            case 6: a = 1 / (x * x) + (n == 2) * .2f + (n == 3) * .1f; break;
            case 7: a = odd / x * (n == 3 ? 1.6f : n == 5 ? 1.2f : 1) / (1 + x * x * .004f); break;
            case 8: a = (1 / x) * (.25f + 2.2f * bump(x, 6, 2.4f) + 1.1f * bump(x, 13, 4)); break;
            case 9: a = n == 1 ? 1.f : n == 2 ? .8f : n == 3 ? .55f : n == 4 ? .45f : n == 6 ? .28f : n == 8 ? .32f : 0; break;
            case 10: a = n == 1 ? 1.f : n == 5 ? .32f : n == 9 ? .2f : n == 14 ? .13f : n == 21 ? .07f : 0; break;
            case 11: a = (n == 1 || n == 7 || n == 11 || n == 13 || n == 17 || n == 23 || n == 29 || n == 37) ? .75f / std::sqrt(x) : 0, ph = r.up(); break;
            case 12: a = (.25f + 3 * bump(hz, 720, 160) + 1.9f * bump(hz, 1150, 200) + .9f * bump(hz, 2600, 420) + .4f * bump(hz, 3500, 500)) / std::sqrt(x) * .5f; break;
            case 13: a = (.35f + 3 * bump(hz, 430, 130) + 1.7f * bump(hz, 820, 150) + .35f * bump(hz, 2700, 420)) / std::sqrt(x) * .5f; break;
            case 14: a = (.45f + 2.4f * bump(hz, 290, 110) + 1.5f * bump(hz, 2250, 300) + 1.2f * bump(hz, 3000, 420)) / std::sqrt(x) * .5f; break;
            case 15: a = (n % 5 == 1 || n % 7 == 3) ? 1 / std::pow(x, .72f) : 0, ph = (n % 3) * .33f; break;
            case 16: a = (.5f + bump(x, 4, 1.6f) * 1.8f + bump(x, 11, 2.2f) * 1.6f + bump(x, 23, 4) * 1.2f) / x * (n % 4 ? 1.f : .2f), ph = x * x * .013f; break;
            case 17: a = n < 40 ? .22f : 0; break;
            case 18: a = .6f / std::pow(x, .62f); break;
            case 19: a = 1 / x, ph = r.up(); break;
        }
        ph -= (int)ph;
        return std::polar(a, TAU * ph - PI / 2);
    }
    Waves() {
        std::vector<std::complex<float>> a(N);
        for (int w = 0; w < MANY; w++) {
            float loud = 1;
            for (int m = 0; m < MIPS; m++) {
                Noise r;
                std::fill(a.begin(), a.end(), 0.f);
                for (int n = 1; n < N / 2 && n <= (1024 >> m); n++) a[n] = partial(w, n, r);
                if (m == MIPS - 1) a[1] = partial(w, 1, r);
                fft(a);
                float* t = &d[(size_t)(w * MIPS + m) * (N + 1)];
                float peak = 0, sq = 0;
                for (int i = 0; i < N; i++) peak = std::fmax(peak, std::fabs(a[i].real())), sq += a[i].real() * a[i].real();
                if (!m) loud = std::fmin(1 / peak, .42f / std::sqrt(sq / N));  // all as loud as each other
                for (int i = 0; i < N; i++) t[i] = a[i].real() * loud;
                t[N] = t[0];
            }
        }
    }
};
