// A voice, taken apart and put back together: which note is sung, where each of its periods sits, and the
// pieces to lay them down again somewhere else. VoiceNox and Pitch are made of this.
#pragma once
#include "dsp.h"

namespace {
inline float decibel(float v) {  // near enough (a hundredth of a dB), and quick: it is asked for every sample
    union { float f; uint32_t i; } u{v + 1e-7f};
    float e = (float)((int)(u.i >> 23) - 127);
    u.i = (u.i & 0x7FFFFF) | 0x3F800000;
    float m = u.f - 1;
    return 6.0206f * (e + m * (1.4419f + m * (-.7096f + m * (.4157f + m * (-.1936f + m * .0456f)))));
}
inline float gain_of(float dbs) {  // and back
    float x = clamp(dbs * .16609640f, -40, 20), w = std::floor(x), f = x - w;
    union { uint32_t i; float f; } u{(uint32_t)((int)w + 127) << 23};
    return u.f * (1 + f * (.693147f + f * (.240227f + f * (.0555041f + f * .0111218f))));
}
struct Oven {  // up by two and back down, 15 samples late (Halfband, laid out to be quick)
    static constexpr int N = 31;
    float up[2 * 16]{}, dn[2 * 32]{};
    int u = 0, w = 0;
    template <class F> float run(float x, F f) {
        const float* t = Halfband::taps();
        u = (u + 15) & 15, up[u] = up[u + 16] = x;
        float a = 0, b = 0, o = 0;
        for (int i = 0; i < 16; i++) a += up[u + i] * even[i], b += up[u + i] * odd[i];
        w = (w + 31) & 31, dn[w] = dn[w + 32] = f(a * 2);
        for (int i = 0; i < N; i++) o += dn[w + i] * t[i];  // between the two, so it is late by whole samples
        w = (w + 31) & 31, dn[w] = dn[w + 32] = f(b * 2);
        return o;
    }
    float even[16]{}, odd[16]{};
    Oven() { const float* t = Halfband::taps(); for (int i = 0; i < 16; i++) even[i] = t[i * 2], odd[i] = i < 15 ? t[i * 2 + 1] : 0; }
};
inline float pace(float sec, float rate) { return 1 - std::exp(-1 / (std::fmax(sec, 1e-5f) * rate)); }

struct Tables {
    float sinc[513][8], hann[1025];
    Tables() {
        for (int p = 0; p <= 512; p++) {
            float sum = 0;
            for (int i = 0; i < 8; i++) {
                float x = i - 3 - p / 512.f, u = x / 4.2f;
                sum += sinc[p][i] = (std::fabs(x) < 1e-6f ? 1 : std::sin(PI * x) / (PI * x)) * (.5f + .5f * std::cos(PI * clamp(u, -1, 1)));
            }
            for (float& v : sinc[p]) v /= sum;
        }
        for (int i = 0; i <= 1024; i++) hann[i] = .5f + .5f * std::cos(PI * i / 1024.f);
    }
};
const Tables& tables() { static const Tables t; return t; }

struct Kept {  // what was sung, by its own sample number
    std::vector<float> d;
    int64_t mask = 0;
    void size(int n) { int m = 1; while (m < n) m <<= 1; d.assign(m, 0), mask = m - 1; }
    void clear() { std::fill(d.begin(), d.end(), 0.f); }
    void put(int64_t i, float v) { d[(size_t)(i & mask)] = v; }
    float at(int64_t i) const { return d[(size_t)(i & mask)]; }
    float read(const Tables& tb, double p) const {
        int64_t i = (int64_t)std::floor(p);
        int f = (int)((p - (double)i) * 512 + .5);
        if (!f) return at(i);
        const float* t = tb.sinc[f];
        float o = 0;
        for (int k = 0; k < 8; k++) o += at(i - 3 + k) * t[k];
        return o;
    }
};

// ── which note is sung: YIN on a slowed-down copy, 40 ms at a time ───────────
template <int ROOM, int MOST> struct FinderOf {  // how much of the slow copy it can hold, and how long a period can be
    static constexpr int W = ROOM, LAGS = MOST, HOP = 44;
    int down = 4, win = 480, top = 182, low = 10, count = 0, at = 0, fresh = 0;
    float rate = 12000, ring[W * 2]{}, x[W]{}, d[LAGS]{};
    Svf hp, lp[2];
    bool voiced = false;
    float tau = 80, rms = 0;
    void size(float r) {
        down = std::max(1, (int)(r / 11000)), rate = r / down, win = std::min(W, (int)(rate * .040f)), top = std::min(LAGS - 4, (int)(rate / 66)), low = std::max(3, (int)(rate / 1100));
        hp.set(55, .7f, r), lp[0].set(2600, .5412f, r), lp[1].set(2600, 1.3066f, r), clear();
    }
    void reach(float r, float secs, float lowest, float highest) {  // other singers than the one above. Same maths, yet written out twice: VoiceNox stays as it was to the last bit
        size(r), win = std::min(W, (int)(rate * secs)), top = std::min(LAGS - 4, (int)(rate / lowest)), low = std::max(3, (int)(rate / highest)), hp.set(lowest * .8f, .7f, r);
    }
    void clear() { std::fill(ring, ring + 2 * W, 0.f), hp.clear(), lp[0].clear(), lp[1].clear(), count = at = fresh = 0, voiced = false, tau = rate / 150, rms = 0; }
    float back(int64_t n) const { return ring[(at + W - 1 - n) % W]; }  // the slow copy, so many ago
    bool put(float v) {  // true when there is something new to know
        v = lp[1](lp[0](hp(v).high).low).low;
        if (++count < down) return false;
        count = 0, ring[at] = ring[at + W] = v, at = (at + 1) % W;
        if (++fresh < HOP) return false;
        return fresh = 0, find(), true;
    }
    float dip(int i, float* depth = nullptr) const {  // between the steps
        float a = d[i - 1], b = d[i], c = d[i + 1], q = a - 2 * b + c, m = q > 1e-9f ? clamp(.5f * (a - c) / q, -1, 1) : 0;
        if (depth) *depth = b - .25f * (a - c) * m;
        return i + m;
    }
    bool valley(int t) const { return d[t] <= d[t - 1] && d[t] <= d[t + 1]; }
    void find() {
        std::memcpy(x, ring + at + W - win, win * 4);
        float e = 0, sum = 0, least = 9;
        for (int i = 0; i < win; i++) e += x[i] * x[i];
        rms = std::sqrt(e / win);
        if (rms < 3e-4f) return void(voiced = false);
        int n = win - top - 2;
        d[0] = 1;
        for (int t = 1; t <= top + 1; t++) {
            const float *a = x + (win - n - t) / 2, *b = a + t;
            float s = 0;
            for (int i = 0; i < n; i++) { float q = a[i] - b[i]; s += q * q; }
            sum += s, d[t] = s * t / (sum + 1e-9f);
        }
        for (int t = low; t <= top; t++) least = std::fmin(least, d[t]);
        float under = std::fmax(.06f, least + .05f);
        int best = 0;
        for (int t = low; t <= top && !best; t++) if (d[t] <= under && valley(t)) best = t;
        if (!best) return void(voiced = false);
        if (voiced && std::fabs(best / tau - 1) > .3f)  // it seldom leaps: is the old one still nearly as good?
            for (int t = std::max(low, (int)(tau * .9f)); t <= std::min(top, (int)(tau * 1.1f)); t++) if (d[t] < least + .1f && valley(t)) { best = t; break; }
        float depth, T = dip(best, &depth);
        for (int k = std::min(12, (int)(top / T)); k > 1; k--) {  // many periods on, the same small error is shared by all of them
            int c = (int)(k * T + .5f), r = std::max(1, (int)(T * .12f)), m = std::min(c, top);
            for (int i = std::max(low, c - r); i <= std::min(top, c + r); i++) if (d[i] < d[m]) m = i;
            if (m <= low || m >= top || !valley(m) || d[m] > depth + .12f) continue;
            T = dip(m) / k;
            break;
        }
        voiced = depth < (voiced ? .38f : .2f), tau = T;
    }
};

struct Mark { double at = 0; bool voiced = false; };
template <class Ear, class Tone> struct Marks {  // the marks and the moments all voices share. Tone: one moment, with T, voiced and same
    Kept mid, side;
    Ear ear;
    Mark marks[256];
    Tone told[128];
    int64_t now = 0, many = 1, said = 0;
    double heard = 0;  // the moment the newest one is about
    float rate = 48000, late = 1032, hop = 128, quiet = 250;
    bool wide = false;
    Noise dice;
    const Tables* tb = nullptr;
    void size(float r, float wait) {
        tb = &tables(), rate = r, late = wait, ear.size(r), hop = (float)(Ear::HOP * ear.down), mid.size((int)(r * .3f)), side.size((int)(r * .3f)), clear();
    }
    void clear() {
        mid.clear(), side.clear(), ear.clear(), now = (int64_t)(rate * .3f), many = 1, said = 0, wide = false, quiet = std::floor(rate * .006f), marks[0] = {(double)now - late - std::floor(rate * .06f), false}, heard = (double)now;
        for (auto& s : told) s = {}, s.T = quiet;
        dice.s = 0x2F6E2B1;
    }
    const Tone& moment(double t) const { int64_t b = (int64_t)std::floor((heard - t) / hop + .5); return told[(said - (b < 0 ? 0 : b > 120 ? 120 : b)) & 127]; }
    const Mark& mark(int64_t i) const { return marks[i & 255]; }
    int64_t slow(double t) const { double b = ((double)now - t) / ear.down; return b < 0 ? 0 : b > Ear::W - 1 ? Ear::W - 1 : (int64_t)b; }
    bool put(double at, bool voiced, float T) { marks[many++ & 255] = {at, voiced}; if (voiced) quiet = clamp(T, rate * .003f, rate * .009f); return true; }
    bool grow() {  // marks sit at the same place in every period, as near its loudest point as they can
        const Mark last = mark(many - 1);
        const Tone& s = moment(last.at + quiet * .5);
        if (!s.voiced) return last.at + quiet + 8 < now && put(last.at + quiet, false, 0);
        float T = s.T, most = -1;
        if (!last.voiced) {
            if (last.at + 1.5 * T + 8 > now) return false;
            double best = last.at + T;
            for (int i = 0; i < 48; i++) { double q = last.at + T * (.5 + i / 48.); float v = std::fabs(ear.back(slow(q))); if (v > most) most = v, best = q; }
            return put(best, true, T);
        }
        int r = std::max(3, (int)(T * .12f)), half = (int)(T * .35f), skip = std::max(1, (int)(T / 80)), big = std::max(1, r / 10), best = 0;
        double from = last.at + T, loud = 0;
        if (from + half + r + 8 > now) return false;
        int64_t a = (int64_t)std::floor(last.at + .5), b = (int64_t)std::floor(from + .5);
        auto like = [&](int o) {
            float ab = 0, aa = 0, bb = 1e-9f;
            for (int i = -half; i <= half; i += skip) { float x = mid.at(a + i), y = mid.at(b + o + i); ab += x * y, aa += x * x, bb += y * y; }
            return ab / std::sqrt(aa * bb + 1e-12f);
        };
        most = -9;
        for (int o = -r; o <= r; o += big) if (float v = like(o) - .02f * std::fabs(o / (float)r); v > most) most = v, best = o;
        for (int o = best - big + 1, e = best + big; o < e; o++) if (float v = like(o); v > most) most = v, best = o;
        float l = like(best - 1), m = like(best), n = like(best + 1), q = l - 2 * m + n, bit = q < -1e-9f ? clamp(.5f * (l - n) / q, -.5f, .5f) : 0;
        double at = m > .4f ? (double)(b + best) + bit + (last.at - (double)a) : from;
        float peak = 0;  // drift to the loudest point, so slowly nobody hears it
        loud = at;
        for (int i = 0; i < 24; i++) { double z = at + T * (i / 24. - .5); float v = std::fabs(ear.back(slow(z))) * (1 - .3f * std::fabs(i / 12.f - 1)); if (v > peak) peak = v, loud = z; }
        return put(at + clamp((float)(loud - at) * .01f, -.002f * T, .002f * T), true, T);
    }
    void need(double upto) { for (int i = 0; i < 64 && mark(many - 1).at < upto && grow(); i++) {} }
    double after(double a, double gap) {  // the mark that follows this one
        need(a + gap * 1.6);
        double found = a + gap;
        for (int64_t i = many - 1, e = std::max<int64_t>(many - 250, 0); i >= e && mark(i).at > a + gap * .4; i--) found = mark(i).at;
        return found;
    }
    double near(double s, double gap) {
        need(s + gap * .6);
        double best = mark(many - 1).at;
        for (int64_t i = many - 1, e = std::max<int64_t>(many - 250, 0); i >= e; i--) { if (std::fabs(mark(i).at - s) < std::fabs(best - s)) best = mark(i).at; if (mark(i).at < s - gap * 2) break; }
        if (late < rate * .02f && best < s - .6 * gap && mark(many - 1).voiced) return best + std::round((s - best) / gap) * gap;  // Live: not sung yet, so where it will be
        return best < s - 1.2 * gap ? s : best;
    }
};
}  // namespace
