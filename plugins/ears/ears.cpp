// What the Mix/DJ tab's listeners do most: spectra, a few hundred thousand of them for each song.
// djlook.py has the same sums in numpy, and uses these when this library is there.
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include "../src/simd.h"
#include <vector>

#ifdef _WIN32
#define OUT extern "C" __declspec(dllexport)
#else
#define OUT extern "C" __attribute__((visibility("default")))
#endif
typedef __m128 V;  // four pieces of the song side by side
static inline V add(V a, V b) { return _mm_add_ps(a, b); }
static inline V sub(V a, V b) { return _mm_sub_ps(a, b); }
static inline V mul(V a, V b) { return _mm_mul_ps(a, b); }

struct Room {  // sixteen-byte aligned floats
    std::vector<__m128> v;
    explicit Room(size_t n) : v(n) {}
    V* at() { return v.data(); }
};

// Four complex transforms at once (Stockham, radix 4). Forward; the way back swaps re and im.
struct Fft {
    int n;
    std::vector<float> c, s;
    Room r1, i1;
    explicit Fft(int size) : n(size), c(size), s(size), r1(size), i1(size) {
        for (int k = 0; k < n; k++) {
            double a = -6.283185307179586 * k / n;
            c[k] = (float)std::cos(a), s[k] = (float)std::sin(a);
        }
    }
    void run(V* re, V* im) {
        V *xr = re, *xi = im, *yr = r1.at(), *yi = i1.at();
        int len = n, st = 1;
        for (; len >= 4; len /= 4, st *= 4) {
            int m = len / 4;
            for (int p = 0; p < m; p++) {
                int t = p * st;
                V c1 = _mm_set1_ps(c[t]), s1 = _mm_set1_ps(s[t]), c2 = _mm_set1_ps(c[2 * t]), s2 = _mm_set1_ps(s[2 * t]);
                V c3 = _mm_set1_ps(c[3 * t]), s3 = _mm_set1_ps(s[3 * t]);
                const V *ar = xr + st * p, *ai = xi + st * p;
                const V *br = ar + st * m, *bi = ai + st * m, *cr = br + st * m, *ci = bi + st * m, *dr = cr + st * m, *di = ci + st * m;
                V *or_ = yr + st * 4 * p, *oi = yi + st * 4 * p;
                for (int q = 0; q < st; q++) {
                    V pr = add(ar[q], cr[q]), pi = add(ai[q], ci[q]), mr = sub(ar[q], cr[q]), mi = sub(ai[q], ci[q]);
                    V ur = add(br[q], dr[q]), ui = add(bi[q], di[q]), jr = sub(di[q], bi[q]), ji = sub(br[q], dr[q]);  // j (b - d)
                    or_[q] = add(pr, ur), oi[q] = add(pi, ui);
                    V r = sub(mr, jr), i = sub(mi, ji);
                    or_[q + st] = sub(mul(r, c1), mul(i, s1)), oi[q + st] = add(mul(r, s1), mul(i, c1));
                    r = sub(pr, ur), i = sub(pi, ui);
                    or_[q + 2 * st] = sub(mul(r, c2), mul(i, s2)), oi[q + 2 * st] = add(mul(r, s2), mul(i, c2));
                    r = add(mr, jr), i = add(mi, ji);
                    or_[q + 3 * st] = sub(mul(r, c3), mul(i, s3)), oi[q + 3 * st] = add(mul(r, s3), mul(i, c3));
                }
            }
            std::swap(xr, yr), std::swap(xi, yi);
        }
        if (len == 2) {
            for (int q = 0; q < st; q++) {
                V a = xr[q], b = xr[q + st], e = xi[q], f = xi[q + st];
                yr[q] = add(a, b), yr[q + st] = sub(a, b), yi[q] = add(e, f), yi[q + st] = sub(e, f);
            }
            std::swap(xr, yr), std::swap(xi, yi);
        }
        if (xr != re) std::memcpy(re, xr, sizeof(V) * n), std::memcpy(im, xi, sizeof(V) * n);
    }
};

// numpy's hanning
static std::vector<float> hann(int n) {
    std::vector<float> w(n);
    for (int i = 0; i < n; i++) w[i] = (float)(.5 - .5 * std::cos(6.283185307179586 * i / (n - 1)));
    return w;
}

// Eight looks at a time, two in each transform: how loud each frequency is. told(first, mag, stride of 8)
template <class F> static void looks(const float* x, int64_t n, int size, int hop, int top, F told) {
    Fft fft(size);
    Room re(size), im(size), mag((size_t)top * 2);
    std::vector<float> w = hann(size);
    int64_t many = 1 + n / hop;
    V half = _mm_set1_ps(.5f);
    for (int64_t a = 0; a < many; a += 8) {
        float *r = (float*)re.at(), *i = (float*)im.at();
        for (int l = 0; l < 8; l++) {
            int64_t from = (a + l) * hop - size / 2;
            float* to = (l & 1 ? i : r) + l / 2;
            int lo = (int)std::clamp<int64_t>(-from, 0, size), hi = a + l < many ? (int)std::clamp<int64_t>(n - from, lo, size) : lo;
            for (int k = 0; k < lo; k++) to[k * 4] = 0;
            for (int k = lo; k < hi; k++) to[k * 4] = x[from + k] * w[k];
            for (int k = hi; k < size; k++) to[k * 4] = 0;
        }
        fft.run(re.at(), im.at());
        for (int k = 0; k < top; k++) {
            int o = (size - k) & (size - 1);
            V ar = re.at()[k], ai = im.at()[k], br = re.at()[o], bi = im.at()[o];
            V er = mul(add(ar, br), half), ei = mul(sub(ai, bi), half), dr = mul(add(ai, bi), half), di = mul(sub(br, ar), half);
            V one = _mm_sqrt_ps(add(mul(er, er), mul(ei, ei))), two = _mm_sqrt_ps(add(mul(dr, dr), mul(di, di)));
            mag.at()[k * 2] = _mm_unpacklo_ps(one, two), mag.at()[k * 2 + 1] = _mm_unpackhi_ps(one, two);
        }
        told(a, (const float*)mag.at());
    }
}

OUT int ears_version() { return 1; }

// one channel at half the rate, from both at 16 bits. out: n / 2
OUT void ears_half(const int16_t* x, int64_t n, float* out) {
    const float k = 1 / (4 * 65534.f);
    int64_t m = n / 2;
    int before = 0;
    for (int64_t i = 0; i < m; i++) {
        int here = x[i * 4] + x[i * 4 + 1], after = x[i * 4 + 2] + x[i * 4 + 3];
        out[i] = (float)(before + 2 * here + after) * k;
        before = after;
    }
}

// out: (1 + n / hop) looks of `top` frequencies
OUT void ears_looks(const float* x, int64_t n, int size, int hop, int top, float* out) {
    int64_t many = 1 + n / hop;
    looks(x, n, size, hop, top, [&](int64_t a, const float* mag) {
        for (int l = 0; l < 8 && a + l < many; l++) {
            float* to = out + (a + l) * top;
            for (int k = 0; k < top; k++) to[k] = mag[k * 8 + l];
        }
    });
}

// how much louder than two looks ago, in three zones. out: 3 rows of 1 + n / hop
OUT void ears_strikes(const float* x, int64_t n, int size, int hop, const int* zones, float much, float* out) {
    int64_t many = 1 + n / hop;
    int top = std::max({zones[1], zones[3], zones[5]});
    std::vector<float> was((size_t)top * 2), now((size_t)top * 8);
    looks(x, n, size, hop, top, [&](int64_t a, const float* mag) {
        for (int k = 0; k < top * 8; k++) now[k] = std::log(1 + mag[k] * much);
        for (int z = 0; z < 3; z++) {
            int lo = zones[z * 2], hi = zones[z * 2 + 1];
            float sum[8] = {};
            for (int k = lo; k < hi; k++) {
                const float *p = &now[(size_t)k * 8], *q = &was[(size_t)k * 2];
                sum[0] += std::max(0.f, p[0] - q[0]), sum[1] += std::max(0.f, p[1] - q[1]);
                for (int l = 2; l < 8; l++) sum[l] += std::max(0.f, p[l] - p[l - 2]);
            }
            for (int l = 0; l < 8 && a + l < many; l++) out[z * many + a + l] = a + l < 2 ? 0 : sum[l] / (hi - lo);
        }
        for (int k = 0; k < top; k++) was[k * 2] = now[(size_t)k * 8 + 6], was[k * 2 + 1] = now[(size_t)k * 8 + 7];
    });
}

// the power of each look as an ear weighs it (`ear`: size of them), both sides together
OUT void ears_power(const int16_t* x, int size, int hop, int64_t many, const float* ear, double* out) {
    Fft fft(size);
    Room re(size), im(size);
    std::vector<float> w = hann(size);
    for (int64_t a = 0; a < many; a += 4) {
        float *r = (float*)re.at(), *i = (float*)im.at();
        for (int l = 0; l < 4; l++) {
            const int16_t* from = x + std::min(a + l, many - 1) * hop * 2;
            for (int k = 0; k < size; k++) r[k * 4 + l] = from[k * 2] * w[k], i[k * 4 + l] = from[k * 2 + 1] * w[k];
        }
        fft.run(re.at(), im.at());
        V sum = _mm_setzero_ps();
        for (int k = 0; k < size; k++) sum = add(sum, mul(_mm_set1_ps(ear[k]), add(mul(re.at()[k], re.at()[k]), mul(im.at()[k], im.at()[k]))));
        float got[4];
        _mm_storeu_ps(got, sum);
        for (int l = 0; l < 4 && a + l < many; l++) out[a + l] = got[l];
    }
}

// the waveform in three colours. low, high: what each lets through (size / 2 + 1). out: 3 rows of n levels
OUT void ears_picture(const float* x, int64_t len, int size, int pad, int step, const float* low, const float* high, int64_t n, float* out) {
    Fft fft(size);
    Room re(size), im(size), lr(size), li(size);
    int each = (size - 2 * pad) / step, body = each * step;
    int64_t many = (n + each - 1) / each;
    float back = 1.f / size;
    std::vector<float> dry((size_t)size * 4);
    for (int64_t a = 0; a < many; a += 4) {
        float* r = (float*)re.at();
        for (int l = 0; l < 4; l++) {
            int64_t from = (a + l) * body - pad;
            for (int k = 0; k < size; k++) {
                int64_t at = from + k;
                r[k * 4 + l] = at >= 0 && at < len ? x[at] : 0;
            }
        }
        std::memcpy(dry.data(), r, sizeof(float) * dry.size());
        std::memset(im.at(), 0, sizeof(V) * size);
        fft.run(re.at(), im.at());
        // back again with low as the real side and high as the other, and re and im changed over
        for (int k = 0; k < size; k++) {
            int f = std::min(k, size - k);
            V g = _mm_set1_ps(low[f] * back), h = _mm_set1_ps(high[f] * back), p = re.at()[k], q = im.at()[k];
            li.at()[k] = sub(mul(p, g), mul(q, h)), lr.at()[k] = add(mul(q, g), mul(p, h));
        }
        fft.run(lr.at(), li.at());
        const float *lows = (const float*)li.at(), *highs = (const float*)lr.at();
        for (int l = 0; l < 4; l++)
            for (int j = 0; j < each; j++) {
                int64_t to = (a + l) * each + j;
                if (to >= n) break;
                float top[3] = {}, sum[3] = {};
                for (int k = pad + j * step; k < pad + (j + 1) * step; k++) {
                    float b = lows[k * 4 + l], t = highs[k * 4 + l], m = dry[(size_t)k * 4 + l] - b - t;
                    top[0] = std::max(top[0], std::fabs(b)), top[1] = std::max(top[1], std::fabs(m)), top[2] = std::max(top[2], std::fabs(t));
                    sum[0] += b * b, sum[1] += m * m, sum[2] += t * t;
                }
                for (int z = 0; z < 3; z++) out[z * n + to] = .6f * top[z] + .64f * std::sqrt(sum[z] / step);
            }
    }
}
