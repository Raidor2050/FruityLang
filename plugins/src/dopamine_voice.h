// The parts of one Dopamine note: envelopes with a curve, filters, and the way back from double rate.
#pragma once
#include <emmintrin.h>
#include "dsp.h"
#include "dopamine_knobs.h"

constexpr int CHUNK = 16, TWICE = CHUNK * 2;

struct Curve {  // an envelope whose lines can bend either way; each ends exactly when it says
    enum { IDLE, UP, DOWN, REST, OUT } stage = IDLE;
    float v = 0, to = 0, aim = 0, k = 0, d = 1, s = 1, r = 1, bend = 0, rate = 44100;
    int left = 0;
    void go(float want, float sec, float c, int now) {
        left = std::max(1, (int)(sec * rate)), stage = (decltype(stage))now, to = want;
        c = std::fabs(c) < .05f ? .05f : c;
        k = -std::expm1(-c / left), aim = v - (want - v) / std::expm1(-c);
    }
    void set(float de, float su, float re, float c) { d = de, s = su, r = re, bend = c; }
    float fall() const { return bend < 0 ? 5 + 9 * bend : 5 + 5 * bend; }
    void on(float a) { go(1, a, 1.5f + 5.5f * bend, UP); }
    void off() { if (stage != IDLE && stage != OUT) go(0, r, fall(), OUT); }
    float step() {
        if (stage == IDLE) return v = 0;
        if (stage == REST) { v += (s - v) * .002f; if (s <= 0 && v < 1e-4f) stage = IDLE; return v; }
        v += (aim - v) * k;
        if (--left <= 0) {
            v = to;
            if (stage == UP) go(s, d, fall(), DOWN);
            else stage = stage == DOWN && s > 0 ? REST : IDLE;
        }
        return v;
    }
    float run(int n) { for (int i = 1; i < n; i++) step(); return step(); }
};

struct Halve {  // two samples in, one out; everything that would fold is gone
    static constexpr int SIDE = 8;  // pairs of taps; every second one is zero
    float d[2][4 * SIDE + TWICE]{};
    static const float* taps() {
        static float t[SIDE];
        static bool made = [] {
            float sum = 0;
            for (int i = 0; i < SIDE; i++) {
                float x = 2 * i + 1.f, w = x / (2 * SIDE), win = .42f + .5f * std::cos(PI * w) + .08f * std::cos(TAU * w);
                t[i] = std::sin(PI * x / 2) / (PI * x) * win, sum += t[i];
            }
            for (float& v : t) v *= .25f / sum;
            return true;
        }();
        (void)made;
        return t;
    }
    void clear() { std::memset(d, 0, sizeof d); }
    void run(int c, float* x, int n) {  // x: 2n in, n out
        const float* t = taps();
        constexpr int H = 4 * SIDE;
        float* b = d[c];
        std::memcpy(b + H, x, sizeof(float) * 2 * n);
        for (int i = 0; i < n; i++) {
            const float* m = b + H + 2 * i - 2 * SIDE + 1;
            float o = m[0] * .5f;
            for (int k = 0; k < SIDE; k++) o += t[k] * (m[2 * k + 1] + m[-2 * k - 1]);
            x[i] = o;
        }
        std::memmove(b, b + 2 * n, sizeof(float) * H);
    }
};

struct Filter {
    using V = __m128;  // both sides at once
    V a[2]{}, b[2]{}, s4[4]{};
    float z[2][8]{}, g = -1, kept = -1;
    static V all(float v) { return _mm_set1_ps(v); }
    static V bent(V x) {  // soft()
        x = _mm_max_ps(all(-3), _mm_min_ps(all(3), x));
        V q = _mm_mul_ps(x, x);
        return _mm_div_ps(_mm_mul_ps(x, _mm_add_ps(all(27), q)), _mm_add_ps(all(27), _mm_mul_ps(all(9), q)));
    }
    Svf vow[2][3];
    OnePole dull[2];
    Line comb[2];
    void size(float rate) { for (Line& c : comb) c.size((int)(rate / 20)); }
    void clear(int type) {
        std::memset(a, 0, sizeof a), std::memset(b, 0, sizeof b), std::memset(s4, 0, sizeof s4), std::memset(z, 0, sizeof z), g = kept = -1;
        for (auto& c : vow) for (Svf& s : c) s.clear();
        for (OnePole& d : dull) d.z = 0;
        if (type == COMB || type == HOLLOW) for (Line& c : comb) c.clear();
    }
    void run(int type, float* l, float* r, int n, float cut, float res, float push, float rate) {  // cut: log2 of Hz
        if (type == F_OFF) return;
        if (type <= LOW24 && cut > 14.1f && res < .02f && push < .01f) { g = -1; return; }  // wide open
        float* c[2] = {l, r};
        if (push > .01f) {
            float in = 1 + push * push * 14, back = 1 / std::pow(in, .55f);
            for (int ch = 0; ch < 2; ch++) for (int i = 0; i < n; i++) c[ch][i] = soft(c[ch][i] * in) * back;
        }
        cut = clamp(cut, 4.4f, 14.3f);
        float hz = std::exp2(cut), to = std::tan(PI * std::fmin(hz, rate * .44f) / rate);
        if (g < 0) g = to, kept = hz;
        float dg = (to - g) / n, q = .6f + res * res * 14;
        switch (type) {
            case LADDER: {
                float fb = res * 4.1f, lift = 1 + fb * .32f;
                for (int i = 0; i < n; i++) {
                    g += dg;
                    float G = g / (1 + g), G2 = G * G, h = 1 / (1 + g), down = 1 / (1 + fb * G2 * G2);
                    V S = _mm_add_ps(s4[3], _mm_mul_ps(all(G), _mm_add_ps(s4[2], _mm_mul_ps(all(G), _mm_add_ps(s4[1], _mm_mul_ps(all(G), s4[0]))))));
                    V x = _mm_mul_ps(_mm_sub_ps(_mm_mul_ps(_mm_setr_ps(l[i], r[i], 0, 0), all(lift)), _mm_mul_ps(S, all(fb * h))), all(down * .7f));
                    x = _mm_mul_ps(bent(x), all(1.4286f));
                    for (V& k : s4) { V v = _mm_mul_ps(_mm_sub_ps(x, k), all(G)), y = _mm_add_ps(v, k); k = _mm_add_ps(y, v), x = y; }
                    _mm_store_ss(l + i, x), _mm_store_ss(r + i, _mm_shuffle_ps(x, x, 1));
                }
                break;
            }
            case COMB: case HOLLOW: {
                dull[0].low(9000, rate), dull[1].a = dull[0].a;
                float late = (1 - dull[0].a) / dull[0].a, was = std::fmax(3, rate / kept - late), now = std::fmax(3, rate / hz - late), rest = .003f + .447f * (1 - res) * (1 - res), keep = (1 - rest) * (type == COMB ? 1.f : -1.f), back = .65f * std::pow(rest, .2f), by = (now - was) / n;
                if (type == HOLLOW) was = was * .5f - late * .5f, by *= .5f;  // one that hears itself upside down sounds an octave lower
                for (int ch = 0; ch < 2; ch++) {
                    float d = was;
                    for (int i = 0; i < n; i++, d += by) { float y = c[ch][i] + dull[ch].lp(comb[ch].get(d - 1)) * keep; comb[ch].put(soft(y * .4f) * 2.5f), c[ch][i] = y * back; }
                }
                kept = hz, g = to;
                break;
            }
            case VOWEL: {
                static const float V[5][3] = {{320, 720, 2300}, {450, 830, 2600}, {760, 1180, 2650}, {500, 1880, 2550}, {290, 2250, 3050}};
                float at = clamp((cut - 6.6f) / 7, 0, 1) * 3.999f;
                int k = (int)at;
                at -= k;
                for (int ch = 0; ch < 2; ch++) {
                    for (int j = 0; j < 3; j++) vow[ch][j].set(mix(V[k][j], V[k + 1][j], at), 4 + 7 * res, rate);
                    for (int i = 0; i < n; i++) { float x = c[ch][i]; c[ch][i] = (vow[ch][0](x).band * 1.4f + vow[ch][1](x).band + vow[ch][2](x).band * .6f) * .5f + x * .07f; }
                }
                g = to;
                break;
            }
            case PHASE: {
                for (int i = 0; i < n; i++) {
                    g += dg;
                    float p = (g - 1) / (g + 1);
                    for (int ch = 0; ch < 2; ch++) {
                        float x = c[ch][i] + z[ch][6] * res * .72f, in = x;
                        for (int k = 0; k < 6; k++) { float y = p * x + z[ch][k]; z[ch][k] = x - p * y, x = y; }
                        z[ch][6] = soft(x), c[ch][i] = (in + x) * .5f;
                    }
                }
                break;
            }
            default: {
                bool four = type == LOW24 || type == HIGH24 || type == BAND24;
                if (type == PEAK) q = 1 + res * 5;
                float k2 = 1 / q, k1 = four ? 1 / std::fmin(q, .6f + res * 1.2f) : k2;
                // what comes out is so much of the low, the band and what went in
                float low = 0, band = 0, dry = 0;
                switch (type) {
                    case LOW12: case LOW24: low = 1; break;
                    case HIGH12: case HIGH24: dry = 1, band = -k1, low = -1; break;
                    case BAND12: band = k1 * (1 + res); break;
                    case BAND24: band = k1 * (1 + res) * 1.3f; break;
                    case NOTCH: dry = 1, band = -k1; break;
                    default: dry = 1, band = k1 * (1.5f + 6 * res);
                }
                float low2 = type == LOW24 ? 1.f : type == HIGH24 ? -1.f : 0, band2 = type == LOW24 ? 0 : type == HIGH24 ? -k2 : k2 * 1.3f, dry2 = type == HIGH24 ? 1.f : 0;
                bool tame = res > .3f || type == PEAK;
                auto stage = [&](V x, int j, float k, float lo, float ba, float dr) {
                    float a1 = 1 / (1 + g * (g + k));
                    V A1 = all(a1), A2 = all(g * a1), A3 = all(g * g * a1), v3 = _mm_sub_ps(x, b[j]);
                    V v1 = _mm_add_ps(_mm_mul_ps(A1, a[j]), _mm_mul_ps(A2, v3)), v2 = _mm_add_ps(b[j], _mm_add_ps(_mm_mul_ps(A2, a[j]), _mm_mul_ps(A3, v3)));
                    a[j] = _mm_sub_ps(_mm_add_ps(v1, v1), a[j]), b[j] = _mm_sub_ps(_mm_add_ps(v2, v2), b[j]);
                    return _mm_add_ps(_mm_mul_ps(v2, all(lo)), _mm_add_ps(_mm_mul_ps(v1, all(ba)), _mm_mul_ps(x, all(dr))));
                };
                for (int i = 0; i < n; i++) {
                    g += dg;
                    V x = stage(_mm_setr_ps(l[i], r[i], 0, 0), 0, k1, low, band, dry);
                    if (four) x = stage(x, 1, k2, low2, band2, dry2);
                    if (tame) x = _mm_mul_ps(bent(_mm_mul_ps(x, all(.6f))), all(1.6667f));
                    _mm_store_ss(l + i, x), _mm_store_ss(r + i, _mm_shuffle_ps(x, x, 1));
                }
            }
        }
    }
};

struct Hall {  // the Room of dsp.h with everything slow worked out sixteen samples at a time
    Line pre, in[4], line[8], oct;
    OnePole damp[8], cutl;
    float keep[8]{}, len[8]{}, by[8]{}, wave[8]{}, rate = 44100, last = 0, sh = 0;
    int skip[4]{}, wait = 1;
    struct Set { float size = .6f, decay = 2, tone = .5f, pre = 0; };
    void size(float r) {
        rate = r, pre.size((int)(r * .1f)), oct.size((int)(r * .1f)), cutl.low(150, r);
        static const float a[4] = {.0047f, .0036f, .0127f, .0093f};
        for (int i = 0; i < 4; i++) skip[i] = (int)(r * a[i]), in[i].size(skip[i] + 8);
        for (Line& l : line) l.size((int)(r * .16f));
        for (int i = 0; i < 8; i++) len[i] = 0, wave[i] = i * .13f;
    }
    void clear() {
        pre.clear(), oct.clear(), last = 0;
        for (Line& l : in) l.clear();
        for (Line& l : line) l.clear();
        for (OnePole& d : damp) d.z = 0;
    }
    void set(const Set& s) {
        static const float ms[8] = {.0297f, .0371f, .0411f, .0437f, .0533f, .0617f, .0683f, .0797f};
        float scale = mix(.42f, 1.75f, s.size), a = 1 - std::exp(-TAU * mix(1400, 15000, s.tone * s.tone) / rate);
        wait = std::max(1, (int)(s.pre * rate));
        for (int i = 0; i < 8; i++) {
            wave[i] += (.21f + i * .073f) * 16 / rate, wave[i] -= (int)wave[i];
            float want = ms[i] * scale * rate + .4f * rate * .00035f * (1 + std::sin(TAU * wave[i]));
            if (len[i] < 1) len[i] = want;
            by[i] = clamp((want - len[i]) / 16, -.25f, .25f), damp[i].a = a, keep[i] = std::exp(-6.9f * ms[i] * scale / s.decay);
        }
    }
    void run(float l, float r, float& ol, float& orr, float shimmer) {
        float x = (l + r) * .5f + last * shimmer * .62f, side = (l - r) * .35f, v[8], sum = 0;
        pre.put(x), x = pre.whole(wait);
        for (int i = 0; i < 4; i++) { float d = in[i].whole(skip[i]), g = i < 2 ? .75f : .62f, y = x - g * d; in[i].put(y), x = d + g * y; }
        for (int i = 0; i < 8; i++) v[i] = damp[i].lp(line[i].get(len[i] += by[i])) * keep[i], sum += v[i];
        sum *= -.25f;
        for (int i = 0; i < 8; i++) line[i].put(v[(i + 3) & 7] + sum + (i & 1 ? x + side : x - side) * .32f);
        ol = v[0] - v[2] + v[4] - v[6] + v[1] * .5f, orr = v[1] - v[3] + v[5] - v[7] + v[0] * .5f;
        oct.put(cutl.hp((ol + orr) * .5f));
        if (shimmer < .001f) { last = 0; return; }
        float w = rate * .05f;  // an octave up, from two overlapping heads running at double speed
        sh += 1 / w, sh -= (int)sh;
        float q = sh + .5f, e = std::sin(PI * sh);
        q -= (int)q;
        last = oct.get(2 + (1 - sh) * w) * e + oct.get(2 + (1 - q) * w) * std::sqrt(std::fmax(0, 1 - e * e));
        ol += last * shimmer * .5f, orr += last * shimmer * .5f;
    }
};
