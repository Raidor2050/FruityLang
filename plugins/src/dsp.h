// The building blocks every plugin's sound is made of.
#pragma once
#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

constexpr float PI = 3.14159265f, TAU = 6.28318531f;
inline float clamp(float v, float lo, float hi) { return v < lo ? lo : v > hi ? hi : v; }
inline float mix(float a, float b, float t) { return a + (b - a) * t; }
inline float db(float v) { return std::exp(v * .11512925f); }
inline float soft(float x) { x = clamp(x, -3, 3); return x * (27 + x * x) / (27 + 9 * x * x); }  // close to tanh
inline float semis(float st) { return std::exp2(st / 12); }
inline float key_hz(float key) { return 440 * std::exp2((key - 69) / 12); }

struct Noise {
    uint32_t s = 0x2F6E2B1;
    uint32_t bits() { return s ^= s << 13, s ^= s >> 17, s ^= s << 5; }
    float operator()() { return (int32_t)bits() * 4.6566129e-10f; }  // -1..1
    float up() { return bits() * 2.3283064e-10f; }                   // 0..1
};

/** No bad number among them; else all are made silent. By their bits: fast maths takes such numbers for impossible. */
inline bool whole(float* l, float* r, int n) {
    for (int i = 0; i < n; i++) {
        uint32_t a, b;
        std::memcpy(&a, l + i, 4), std::memcpy(&b, r + i, 4);
        if ((a & 0x7f800000u) == 0x7f800000u || (b & 0x7f800000u) == 0x7f800000u) { std::memset(l, 0, sizeof(float) * n), std::memset(r, 0, sizeof(float) * n); return false; }
    }
    return true;
}
inline float sane(float v) { return std::isfinite(v) && std::fabs(v) < 1e4f ? v : 0; }  // one bad number would stay in an effect for good

struct Glide {  // a knob's value, without steps
    void land(float to) { if (std::fabs(v - to) > .001f) v = to; }  // straight there, if it isn't already
    float v = 0, k = .001f;
    void rate(double r, float ms = 12) { k = 1 - std::exp(-1000 / (float)(r * ms)); }
    float operator()(float to) { return v += (to - v) * k; }
};

struct OnePole {
    float z = 0, a = 1;
    void low(float hz, float rate) { a = 1 - std::exp(-TAU * std::min(hz, rate * .45f) / rate); }
    float lp(float x) { return z += (x - z) * a; }
    float hp(float x) { return x - lp(x); }
};

struct Svf {  // Andrew Simper's state variable filter
    float a = 0, b = 0, g = 0, k = 1, a1 = 1, a2 = 0, a3 = 0;
    void set(float hz, float q, float rate) {
        g = std::tan(PI * clamp(hz, 10, rate * .45f) / rate), k = 1 / q;
        a1 = 1 / (1 + g * (g + k)), a2 = g * a1, a3 = g * a2;
    }
    struct Out { float low, band, high; };
    Out operator()(float x) {
        float v3 = x - b, v1 = a1 * a + a2 * v3, v2 = b + a2 * a + a3 * v3;
        a = 2 * v1 - a, b = 2 * v2 - b;
        return {v2, v1, x - k * v1 - v2};
    }
    void clear() { a = b = 0; }
};

struct Shelf {  // tone: +-dB below or above a pitch
    Svf s;
    float gain = 1, last = 1e9f;
    bool top = false;
    void set(float dbs, float hz, float rate, bool high) {
        top = high;
        if (dbs == last) return;
        last = dbs, gain = db(dbs), s.set(hz, .6f, rate);
    }
    float operator()(float x) {
        auto o = s(x);
        return x + (gain - 1) * (top ? o.high : o.low);
    }
};

struct Line {  // a delay line, read anywhere between samples
    std::vector<float> d;
    int mask = 0, at = 0;
    void size(int n) {
        int m = 1;
        while (m < n + 4) m <<= 1;
        d.assign(m, 0), mask = m - 1, at = 0;
    }
    void clear() { std::fill(d.begin(), d.end(), 0.f); }
    void put(float v) { at = (at + 1) & mask, d[at] = v; }
    float whole(int back) const { return d[(at - back) & mask]; }
    float get(float back) const {  // smooth: four points
        int i = (int)back;
        float f = back - i, a = whole(i - 1), b = whole(i), c = whole(i + 1), e = whole(i + 2);
        float c1 = .5f * (c - a), c2 = a - 2.5f * b + 2 * c - .5f * e, c3 = .5f * (e - a) + 1.5f * (b - c);
        return ((c3 * f + c2) * f + c1) * f + b;
    }
};

struct Env {  // attack, decay, sustain, release; curved like an analogue one
    enum { IDLE, UP, DOWN, REST, OUT } stage = IDLE;
    float v = 0, a = 1, d = 1, s = 1, r = 1;
    static float coef(float sec, float rate, float target) { return sec <= 0 ? 1 : 1 - std::exp(-target / (sec * rate)); }
    void set(float at, float de, float su, float re, float rate) {
        a = at < .0004f ? 1 : coef(at, rate, 1.6f), d = coef(de, rate, 4.6f), s = su, r = coef(re, rate, 4.6f);
    }
    void on() { stage = UP; }
    void off() { if (stage != IDLE) stage = OUT; }
    float step() {
        switch (stage) {
            case UP: if ((v += (1.25f - v) * a) >= 1) v = 1, stage = DOWN; break;
            case DOWN: v += (s - v) * d; if (std::fabs(v - s) < 1e-4f) stage = REST; break;
            case REST: v += (s - v) * .002f; if (s <= 0) stage = IDLE, v = 0; break;
            case OUT: v += (0 - v) * r; if (v < 2e-5f) v = 0, stage = IDLE; break;
            default: break;
        }
        return v;
    }
};

// ── effects ─────────────────────────────────────────────────────────────────

struct Halfband {  // up and back down by two, so distortion doesn't fold back as whistles
    static constexpr int N = 8;
    float up[2][2 * N]{}, down[2][4 * N]{};
    int u = 0, w = 0;
    static const float* taps() {
        static float t[4 * N - 1];
        static bool made = [] {
            float sum = 0;
            for (int i = 0; i < 4 * N - 1; i++) {
                float x = (float)(i - (2 * N - 1)), win = .5f + .5f * std::cos(PI * x / (2 * N));
                t[i] = (x == 0 ? .5f : std::sin(PI * x / 2) / (PI * x)) * win, sum += t[i];
            }
            for (float& v : t) v /= sum;
            return true;
        }();
        (void)made;
        return t;
    }
    template <class F> float run(float x, F f) {  // f is run at twice the rate
        const float* t = taps();
        constexpr int H = 2 * N;
        u = (u + H - 1) % H, up[0][u] = x;
        float a = 0, b = 0;
        for (int i = 0; i < H; i++) a += up[0][(u + i) % H] * t[i * 2 < 4 * N - 1 ? i * 2 : 0] * (i * 2 < 4 * N - 1);
        for (int i = 0; i < H; i++) b += up[0][(u + i) % H] * (i * 2 + 1 < 4 * N - 1 ? t[i * 2 + 1] : 0);
        constexpr int D = 4 * N;
        w = (w + D - 1) % D, down[0][w] = f(a * 2);
        w = (w + D - 1) % D, down[0][w] = f(b * 2);
        float o = 0;
        for (int i = 0; i < 4 * N - 1; i++) o += down[0][(w + i) % D] * t[i];
        return o;
    }
};

inline float shape(int type, float x) {
    switch (type) {
        case 1: return x > 0 ? soft(x * .8f) * 1.1f : std::fmax(x * .92f, -.92f + .3f * soft((x + 1) * .5f));  // tube: lopsided
        case 2: return clamp(x, -1, 1);
        case 3: return std::sin(x * 1.5708f);            // fold
        case 4: return soft(x * 3) * .7f + soft(x * 12) * .3f;  // fuzz
        case 5: return soft(std::fabs(x) * 1.6f - .5f);  // rectify
        default: return soft(x);
    }
}

struct Drive {
    Halfband h[2];
    OnePole dc[2];
    void run(float& l, float& r, int type, float amount, float bias = 0) {
        float g = 1 + amount * amount * 30, back = 1 / (1 + amount * (type == 3 ? .6f : 1.9f) * (g > 4 ? 1 : g / 4));
        float* c[2] = {&l, &r};
        for (int i = 0; i < 2; i++) {
            float o = h[i].run(*c[i], [&](float x) { return shape(type, x * g + bias); });
            *c[i] = dc[i].hp(o) * back * 1.4f;
        }
    }
    void rate(float r) { for (auto& d : dc) d.low(8, r); }
};

struct Crush {
    float held[2]{}, t = 0;
    void run(float& l, float& r, float bits, float down) {
        t += 1;
        float every = 1 + down * down * 40;
        if (t >= every) t -= every, held[0] = l, held[1] = r;
        if (down > .001f) l = held[0], r = held[1];
        if (bits > .001f) {
            float q = std::exp2(mix(13, 2.2f, std::sqrt(bits)));
            l = std::round(l * q) / q, r = std::round(r * q) / q;
        }
    }
};

struct Chorus {
    Line d[2];
    float p = 0, rate = 44100;
    void size(float r) { rate = r; for (auto& x : d) x.size((int)(r * .05f)); }
    void clear() { for (auto& x : d) x.clear(); }
    void run(float& l, float& r, float amount, float hz) {
        d[0].put(l), d[1].put(r);
        p += hz / rate, p -= (int)p;
        float wl = 0, wr = 0, depth = rate * .0022f, mid = rate * .0095f;
        for (int i = 0; i < 3; i++) {
            float q = std::sin(TAU * (p + i / 3.f)), w = std::sin(TAU * (p * 1.37f + i / 3.f + .2f));
            wl += d[0].get(mid + i * rate * .0021f + q * depth), wr += d[1].get(mid * 1.13f + i * rate * .0019f + w * depth);
        }
        float wet = amount * .5f, dry = 1 - amount * .35f;
        l = l * dry + wl * wet * .8f + (wl - wr) * wet * .25f, r = r * dry + wr * wet * .8f + (wr - wl) * wet * .25f;
    }
};

struct Phaser {
    float z[2][6]{}, fb[2]{}, p = 0;
    void run(float& l, float& r, float amount, float hz, float rate) {
        p += hz / rate, p -= (int)p;
        float* c[2] = {&l, &r};
        for (int ch = 0; ch < 2; ch++) {
            float sweep = 300 * std::exp2(2.2f + 2.1f * std::sin(TAU * (p + ch * .18f))), t = std::tan(PI * std::min(sweep, rate * .4f) / rate), a = (t - 1) / (t + 1);
            float x = *c[ch] + fb[ch] * .55f * amount;
            for (float& s : z[ch]) { float y = a * x + s; s = x - a * y; x = y; }
            fb[ch] = x, *c[ch] = *c[ch] * (1 - .4f * amount) + x * .6f * amount;
        }
    }
};

struct Tape {  // wow and flutter: the pitch never quite still
    Line d[2];
    float a = 0, b = 0, c = 0, wander = 0, to = 0, rate = 44100;
    Noise n;
    void size(float r) { rate = r; for (auto& x : d) x.size((int)(r * .06f)); }
    void clear() { for (auto& x : d) x.clear(); }
    void run(float& l, float& r, float wow, float flutter) {
        d[0].put(l), d[1].put(r);
        a += .55f / rate, b += 6.3f / rate, c += 11.7f / rate;
        a -= (int)a, b -= (int)b, c -= (int)c;
        if ((n.bits() & 8191) == 0) to = n();
        wander += (to - wander) * .00004f;
        float m = 2 + rate * (wow * wow * (.0062f * (1 + std::sin(TAU * a)) + .004f * (1 + wander)) + flutter * flutter * .0006f * (2 + std::sin(TAU * b) + std::sin(TAU * c)));
        l = d[0].get(m), r = d[1].get(m + rate * wow * .0004f);
    }
};

struct Dust {  // vinyl: a bed of hiss with ticks and pops
    Noise n;
    OnePole hiss, body;
    Svf tick;
    float pop = 0;
    void rate(float r) { hiss.low(5200, r), body.low(900, r), tick.set(2600, 1.4f, r), per = 4.f / r, big = .5f / r; }
    float per = 1e-4f, big = 1e-5f;
    float run(float amount) {
        float u = n.up();
        if (u < per * (1 + amount * 3)) pop = n() * .9f;
        else if (u > 1 - big) pop = n() * 2.4f;
        float t = tick(pop).band;
        pop *= .72f;
        float h = n();
        return amount * amount * (t * .35f + (hiss.lp(h) - body.lp(h)) * .016f);
    }
};

struct Room {  // an eight-line reverb with a drifting tail and an octave-up shimmer
    Line pre, in[4], line[8];
    OnePole damp[8], cutl;
    float len[8]{}, phase[8]{}, rate = 44100, shim[2]{}, sh = 0;
    Line oct;
    void size(float r) {
        rate = r;
        pre.size((int)(r * .3f)), oct.size((int)(r * .1f)), cutl.low(150, r);
        static const float a[4] = {.0047f, .0036f, .0127f, .0093f};
        for (int i = 0; i < 4; i++) in[i].size((int)(r * a[i]) + 8);
        for (auto& l : line) l.size((int)(r * .16f));
    }
    void clear() {
        pre.clear(), oct.clear();
        for (auto& l : in) l.clear();
        for (auto& l : line) l.clear();
        for (auto& d : damp) d.z = 0;
    }
    struct Set { float decay = 2, size = .6f, tone = .5f, shimmer = 0, pre = 0, move = .4f; bool freeze = false; };
    void run(float l, float r, float& ol, float& orr, const Set& s) {
        static const float ms[8] = {.0297f, .0371f, .0411f, .0437f, .0533f, .0617f, .0683f, .0797f};
        static const float a[4] = {.0047f, .0036f, .0127f, .0093f};
        float x = s.freeze ? 0 : (l + r) * .5f, side = s.freeze ? 0 : (l - r) * .35f;
        x += shim[0] * s.shimmer * .62f;
        pre.put(x), x = pre.get(std::fmax(1, s.pre * rate));
        for (int i = 0; i < 4; i++) {
            float d = in[i].whole((int)(rate * a[i])), g = i < 2 ? .75f : .62f, y = x - g * d;
            in[i].put(y), x = d + g * y;
        }
        float v[8], sum = 0, scale = mix(.42f, 1.75f, s.size), hz = mix(1400, 15000, s.tone * s.tone);
        for (int i = 0; i < 8; i++) {
            phase[i] += (.21f + i * .073f) / rate, phase[i] -= (int)phase[i];
            float n = ms[i] * scale * rate, m = s.move * rate * .00035f * (1 + std::sin(TAU * phase[i]));
            damp[i].a = 1 - std::exp(-TAU * hz / rate);
            float o = line[i].get(n + m);
            v[i] = s.freeze ? o : damp[i].lp(o) * std::exp(-6.9f * ms[i] * scale / s.decay);
            sum += v[i];
        }
        sum *= -.25f;
        for (int i = 0; i < 8; i++) line[i].put(v[(i + 3) & 7] + sum + (i & 1 ? x + side : x - side) * .32f);
        ol = v[0] - v[2] + v[4] - v[6] + v[1] * .5f, orr = v[1] - v[3] + v[5] - v[7] + v[0] * .5f;
        // an octave up, from two overlapping heads running at double speed
        oct.put(cutl.hp((ol + orr) * .5f));
        float w = rate * .05f;
        sh += 1 / w, sh -= (int)sh;
        float q = sh + .5f;
        q -= (int)q;
        float o = oct.get(2 + (1 - sh) * w) * std::sin(PI * sh) + oct.get(2 + (1 - q) * w) * std::sin(PI * q);
        shim[0] = o;
        ol += o * s.shimmer * .5f, orr += o * s.shimmer * .5f;
    }
};

struct Echo {
    Line d[2];
    OnePole hi[2], lo[2];
    float now[2]{}, rate = 44100;
    void size(float r) { rate = r; for (auto& x : d) x.size((int)(r * 4.2f)); for (auto& x : lo) x.low(140, r); now[0] = now[1] = 0; }
    void clear() { for (auto& x : d) x.clear(); }
    // times in seconds; `grit` drives the repeats, `cross` sends each to the other side
    void run(float l, float r, float& ol, float& orr, float tl, float tr, float fb, float tone, float grit, float cross, float wob = 0) {
        float want[2] = {std::min(tl, 4.f) * rate, std::min(tr, 4.f) * rate};
        for (int i = 0; i < 2; i++) now[i] = now[i] < 1 ? want[i] : now[i] + (want[i] - now[i]) * .0003f;
        float a = d[0].get(std::fmax(2, now[0] + wob)), b = d[1].get(std::fmax(2, now[1] + wob * .8f));
        float g = 1 + grit * 5, q = 1 / (1 + grit * 2.2f), hz = mix(700, 14000, tone * tone);
        hi[0].low(hz, rate), hi[1].low(hz, rate);
        // what goes round is never louder than it was, so every echo dies away; what is heard of it is made up for
        float up = 1;
        if (grit > .001f) a = soft(a * g) / g, b = soft(b * g) / g, up = g * q * 1.3f;
        a = lo[0].hp(hi[0].lp(a)), b = lo[1].hp(hi[1].lp(b));
        float in = (l + r) * .5f;
        d[0].put(mix(l, in, cross) + fb * mix(a, b, cross)), d[1].put(mix(r, 0, cross) + fb * mix(b, a, cross));
        ol = a * up, orr = b * up;
    }
};

struct Glue {  // a gentle bus compressor, then a ceiling nothing gets over
    float env = 0;
    void run(float& l, float& r, float amount, float rate) {
        float x = std::fmax(std::fabs(l), std::fabs(r)), k = x > env ? 120 / rate : 9 / rate;
        env += (x - env) * std::min(k, 1.f);
        float over = env / mix(1, .14f, amount), g = over > 1 ? std::pow(over, -.62f * amount) : 1;
        g *= 1 + amount * .9f;
        l *= g, r *= g;
    }
};
inline float ceiling(float x) {  // clean up to -3 dB, then bends to never pass 0
    float a = std::fabs(x);
    return a < .7f ? x : std::copysign(.7f + .3f * std::tanh((a - .7f) / .3f), x);
}

// how loud it is `at` this point of a beat that ducks: 0 at the kick, back up to 1
inline float duck(float phase, float curve, float hold = 0) {
    float t = clamp((phase - hold) / std::fmax(1 - hold, .02f) * 1.15f, 0, 1);
    return std::pow(t * t * (3 - 2 * t), mix(.35f, 2.2f, curve));
}
inline float sync_beats(int i) {  // SYNCS after "Free"
    static const float b[] = {0, 16, 8, 4, 2, 1.5f, 1, .75f, .6666667f, .5f, .3333333f, .25f, .1666667f, .125f};
    return b[clamp(i, 0, 13) < 0 ? 0 : (int)clamp((float)i, 0, 13)];
}
inline float echo_beats(int i) {  // ECHOES
    static const float b[] = {2, 1.5f, 1, .75f, .6666667f, .5f, .3333333f, .25f};
    return b[(int)clamp((float)i, 0, 7)];
}
