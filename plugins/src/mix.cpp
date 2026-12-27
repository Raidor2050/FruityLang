// What finishes a song: Paring (EQ), Grip (compressor), Cold Press (master), and the meter and
// mastering that exports use. Loudness is ITU-R BS.1770, peaks are read between the samples.
#include "fx.h"
#include <algorithm>
#include <cstring>
#include <vector>

namespace {

struct Band {  // a bell or a shelf (Simper's), for both sides
    Svf s[2];
    float m0 = 1, m1 = 0, m2 = 0;
    bool on = false;
    void shape(int kind, float dbs, float hz, float q, float rate) {  // 0 bell, 1 low shelf, 2 high shelf
        on = std::fabs(dbs) > .02f;
        float a = std::pow(10.f, dbs / 40), w = clamp(hz, 10, rate * .45f), k = 1 / q;
        float g = std::tan(PI * w / rate) * (kind == 1 ? 1 / std::sqrt(a) : kind == 2 ? std::sqrt(a) : 1);
        if (kind == 0) k /= a;
        for (Svf& f : s) f.g = g, f.k = k, f.a1 = 1 / (1 + g * (g + k)), f.a2 = g * f.a1, f.a3 = g * f.a2;
        if (kind == 0) m0 = 1, m1 = k * (a * a - 1), m2 = 0;
        else if (kind == 1) m0 = 1, m1 = k * (a - 1), m2 = a * a - 1;
        else m0 = a * a, m1 = k * (1 - a) * a, m2 = 1 - a * a;
    }
    float operator()(int c, float x) {
        Svf::Out o = s[c](x);
        return m0 * x + m1 * o.band + m2 * o.low;
    }
};

struct Steep {  // 24 dB an octave
    Svf s[2][2];
    void set(float hz, float rate) { for (auto& c : s) c[0].set(hz, .5412f, rate), c[1].set(hz, 1.3066f, rate); }
    float high(int c, float x) { return s[c][1](s[c][0](x).high).high; }
    float low(int c, float x) { return s[c][1](s[c][0](x).low).low; }
};

struct Biquad {
    double b0 = 1, b1 = 0, b2 = 0, a1 = 0, a2 = 0, x1 = 0, x2 = 0, y1 = 0, y2 = 0;
    double operator()(double x) {
        double y = b0 * x + b1 * x1 + b2 * x2 - a1 * y1 - a2 * y2;
        return x2 = x1, x1 = x, y2 = y1, y1 = y;
    }
};
struct Ear {  // BS.1770's K weighting
    Biquad head, floor;
    void rate(double r) {
        double k = std::tan(3.14159265358979 * 1681.974450955533 / r), q = .7071752369554196, v = std::pow(10, 3.999843853973347 / 20), w = std::pow(v, .4996667741545416), a0 = 1 + k / q + k * k;
        head = {(v + w * k / q + k * k) / a0, 2 * (k * k - v) / a0, (v - w * k / q + k * k) / a0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0};
        k = std::tan(3.14159265358979 * 38.13547087602444 / r), q = .5003270373238773, a0 = 1 + k / q + k * k;
        floor = {1, -2, 1, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0};
    }
    double operator()(double x) { return floor(head(x)); }
};

struct Between {  // the highest the sound gets around a sample, four times finer than the samples
    static constexpr int N = 16;
    float at[2 * N]{};
    int w = 0;
    static const float (*taps())[N] {
        static float t[3][N];
        static bool made = [] {
            for (int p = 0; p < 3; p++) {
                float sum = 0;
                for (int i = 0; i < N; i++) {
                    float x = i - (N / 2 - 1) - (p + 1) / 4.f, u = x / (N / 2);
                    sum += t[p][i] = std::sin(PI * x) / (PI * x) * (.5f + .5f * std::cos(PI * clamp(u, -1, 1)));
                }
                for (float& v : t[p]) v /= sum;
            }
            return true;
        }();
        (void)made;
        return t;
    }
    float operator()(float x) {  // about the sample eight ago
        at[w] = at[w + N] = x, w = (w + 1) % N;
        const float* h = at + w;
        const auto t = taps();
        float most = std::fabs(h[N / 2 - 1]);
        for (int p = 0; p < 3; p++) {
            float s = 0;
            for (int i = 0; i < N; i++) s += h[i] * t[p][i];
            most = std::fmax(most, std::fabs(s));
        }
        return most;
    }
};

struct Lid {  // a limiter that sees peaks coming: nothing passes the ceiling, not even between samples
    int look = 220, hold = 0, at = 0, head = 0, tail = 0;
    std::vector<float> l, r, gains, q;
    std::vector<int64_t> when;
    int64_t now = 0;
    double sum = 0;
    float env = 1, usual = 1, slow = 0, last = 1;
    Between up[2];
    void rate(float hz) {
        look = (int)(hz * .005f), hold = look + 16;
        l.assign(look + 8, 0), r = l, gains.assign(look, 1), q.assign(hold + 2, 0), when.assign(hold + 2, 0);
        at = head = tail = 0, now = 0, sum = look, env = usual = last = 1, up[0] = up[1] = {};
        slow = 1 - std::exp(-1 / (hz * .7f));
    }
    int late() const { return look + 7; }
    void run(float& a, float& b, float top, float fast) {
        float p = std::fmax(up[0](a), up[1](b)), g = p > top ? top / p : 1;
        int size = (int)q.size();
        while (tail != head && q[(tail + size - 1) % size] >= g) tail = (tail + size - 1) % size;
        q[tail] = g, when[tail] = now, tail = (tail + 1) % size;
        while (when[head] <= now - hold) head = (head + 1) % size;
        float low = q[head];
        // back up quickly to where it usually is, and gently from there
        env = low < env ? low : env + (low - env) * (env < usual ? fast : fast * .22f);
        usual += (env - usual) * slow;
        float& old = gains[now % look];
        sum += env - old, old = env;
        last = (float)(sum / look);
        int size2 = (int)l.size(), from = (at + size2 - late()) % size2;
        l[at] = a, r[at] = b;
        a = clamp(l[from] * last, -top, top), b = clamp(r[from] * last, -top, top);
        at = (at + 1) % size2, now++;
    }
};

struct Heat {  // rounds the peaks off, clean below them
    Halfband h[2];
    float z[2]{}, k = 0;
    void rate(float hz) { k = 1 - std::exp(-TAU * 6 / hz); }
    void run(float& l, float& r, float amount) {
        auto f = [&](float x) { float y = std::fabs(x) < .35f ? x : std::copysign(.35f + .65f * std::tanh((std::fabs(x) - .35f) / .65f), x); return x + (y - x) * amount + amount * .03f * (x * x > 1 ? 1 : x * x); };
        l = h[0].run(l, f), r = h[1].run(r, f);
        l -= z[0] += (l - z[0]) * k, r -= z[1] += (r - z[1]) * k;  // what the lopsided part leaves behind
    }
};

// ── Paring: seven ways to shape a tone ───────────────────────────────────────
struct Paring final : Fx {
    using Fx::Fx;
    enum { LOCUT = 1, LOW, BODY, MID, BITE, AIR, HICUT, OUT, LOW_F, BODY_F, MID_F, BITE_F, AIR_F, BODY_Q, MID_Q, BITE_Q };
    Band band[5];
    Steep under, over;
    std::vector<float> seen;
    Glide g_out;
    bool cut = false, shut = false;
    void setup() override { g_out.rate(sr), g_out.v = 1, seen.clear(); }
    void block(int, const Timing&) override {
        if (seen == val) return;
        seen = val;
        band[0].shape(1, x(LOW), x(LOW_F), .7071f, rate), band[1].shape(0, x(BODY), x(BODY_F), x(BODY_Q), rate);
        band[2].shape(0, x(MID), x(MID_F), x(MID_Q), rate), band[3].shape(0, x(BITE), x(BITE_F), x(BITE_Q), rate);
        band[4].shape(2, x(AIR), x(AIR_F), .7071f, rate);
        cut = x(LOCUT) > 11, shut = x(HICUT) < 21500;
        under.set(x(LOCUT), rate), over.set(x(HICUT), rate);
        for (int i = 0; i < 8; i++) {  // the curve in the picture, from 30 Hz to 16 kHz
            float hz = 30 * std::pow(533.f, i / 7.f), d = 0;
            auto bell = [&](float dbs, float at, float q) { float o = std::log2(hz / at) * q; d += dbs / (1 + o * o * 1.6f); };
            d += x(LOW) / (1 + std::pow(hz / x(LOW_F), 2.f)) + x(AIR) / (1 + std::pow(x(AIR_F) / hz, 2.f));
            bell(x(BODY), x(BODY_F), x(BODY_Q)), bell(x(MID), x(MID_F), x(MID_Q)), bell(x(BITE), x(BITE_F), x(BITE_Q));
            if (cut) d -= 10 * std::log10(1 + std::pow(x(LOCUT) / hz, 8.f));
            if (shut) d -= 10 * std::log10(1 + std::pow(hz / x(HICUT), 8.f));
            extra[i] = clamp(d / 18, -1, 1);
        }
    }
    void one(float& l, float& r, const Timing&, double) override {
        float g = g_out(db(x(OUT)));
        float* c[2] = {&l, &r};
        for (int i = 0; i < 2; i++) {
            float v = *c[i];
            if (cut) v = under.high(i, v);
            for (Band& b : band) if (b.on) v = b(i, v);
            if (shut) v = over.low(i, v);
            *c[i] = v * g;
        }
    }
};

// how many dB to take off something `over` the threshold, softly round the knee
inline float bent(float over, float ratio, float knee) {
    float slope = 1 - 1 / ratio;
    if (over <= -knee * .5f) return 0;
    if (over >= knee * .5f) return over * slope;
    float t = over + knee * .5f;
    return slope * t * t / (2 * std::fmax(knee, .01f));
}
struct Squeeze {  // how far a sound is held down right now, in dB
    float level = 0, down = 0;
    float operator()(float peak, float at, float ratio, float knee, float up, float back) {
        level += (peak - level) * (peak > level ? .25f : .01f);
        float want = bent(20 * std::log10(level + 1e-6f) - at, ratio, knee);
        return down += (want - down) * (want > down ? up : back);
    }
};
inline float pace(float seconds, float rate) { return 1 - std::exp(-1 / (std::fmax(seconds, 1e-5f) * rate)); }

// ── Grip: a compressor ───────────────────────────────────────────────────────
struct Grip final : Fx {
    using Fx::Fx;
    enum { AT = 1, RATIO, ATTACK, RELEASE, KNEE, MAKEUP, HEAR, MIX, OUT };
    Squeeze hold;
    Svf ear[2];
    Glide g_out, g_mix;
    float up = 0, back = 0, make = 1;
    void setup() override { g_out.rate(sr), g_mix.rate(sr), g_out.v = 1, g_mix.v = 1; }
    void block(int, const Timing&) override {
        for (Svf& f : ear) f.set(x(HEAR), .7071f, rate);
        up = pace(x(ATTACK), rate), back = pace(x(RELEASE), rate);
        make = db(bent(-x(AT) * .5f, x(RATIO), x(KNEE)) * x(MAKEUP));
        extra[0] = hold.down / 24, extra[1] = clamp((20 * std::log10(hold.level + 1e-6f) + 60) / 60, 0, 1), extra[2] = 1 + x(AT) / 60;
    }
    void one(float& l, float& r, const Timing&, double) override {
        float a = l, b = r;
        if (x(HEAR) > 21) a = ear[0](a).high, b = ear[1](b).high;
        float g = db(-hold(std::fmax(std::fabs(a), std::fabs(b)), x(AT), x(RATIO), x(KNEE), up, back)) * make, m = g_mix(x(MIX)), o = g_out(db(x(OUT)));
        l *= mix(1, g, m) * o, r *= mix(1, g, m) * o;
    }
};

// ── Cold Press: the last thing a song goes through ───────────────────────────
struct ColdPress final : Fx {
    using Fx::Fx;
    enum { PUSH = 1, TOP, GLUE, WARM, LOW, HIGH, WIDTH, MONO, SPEED };
    Band low, high;
    Squeeze glue;
    Heat heat;
    Lid lid;
    Svf bass, ear;
    Ear hears[2];
    Glide g_push, g_width, g_mono;
    double loud_now = 0, quick = 0;
    float fast = 0, up = 0, back = 0;
    void setup() override {
        lid.rate(rate), heat.rate(rate), bass.set(130, .7071f, rate), ear.set(90, .7071f, rate), g_push.rate(sr), g_width.rate(sr), g_mono.rate(sr), g_width.v = .5f;
        g_push.v = db(x(PUSH)), hears[0].rate(sr), hears[1].rate(sr), quick = 1 - std::exp(-1 / (sr * .4)), up = pace(.03f, rate), back = pace(.25f, rate);
    }
    int latency() const override { return lid.late() + 15; }
    void block(int, const Timing&) override {
        low.shape(1, x(LOW), 110, .7071f, rate), high.shape(2, x(HIGH), 7500, .7071f, rate);
        fast = pace(mix(.25f, .02f, x(SPEED)), rate);
        extra[0] = clamp(-20 * std::log10(lid.last + 1e-6f) / 12, 0, 1);
        extra[1] = clamp(((float)(10 * std::log10(loud_now + 1e-12) - .691) + 36) / 36, 0, 1);
        extra[2] = glue.down / 6;
    }
    void one(float& l, float& r, const Timing&, double) override {
        if (low.on) l = low(0, l), r = low(1, r);
        if (high.on) l = high(0, l), r = high(1, r);
        float push = g_push(db(x(PUSH)));
        if (x(GLUE) > .002f) {
            float peak = std::fabs(ear((l + r) * .5f * push).high), g = db(-glue(peak, -14, 1 + 1.4f * x(GLUE), 10, up, back) + 1.5f * x(GLUE));
            l *= g, r *= g;
        }
        float mid = (l + r) * .5f, side = (l - r) * g_width(x(WIDTH));  // half way is as it was
        side -= bass(side).low * g_mono(x(MONO));
        l = (mid + side) * push, r = (mid - side) * push;
        heat.run(l, r, x(WARM));
        lid.run(l, r, db(x(TOP)), fast);
        double a = hears[0](l), b = hears[1](r);
        loud_now += (a * a + b * b - loud_now) * quick;
    }
};

// ── loudness, of something that's there from start to end ────────────────────
struct Read { float loud, peak, range; };
double lufs(double power) { return 10 * std::log10(power + 1e-12) - .691; }
Read measure(const float* l, const float* r, int64_t n, double rate) {
    Ear a, b;
    a.rate(rate), b.rate(rate);
    Between ua, ub;
    int step = (int)(rate / 10);
    std::vector<double> tenth;
    double sum = 0;
    float peak = 0;
    int64_t i = 0;
    for (; i < n; i++) {
        double x = a(l[i]), y = b(r[i]);
        sum += x * x + y * y;
        peak = std::fmax(peak, std::fmax(ua(l[i]), ub(r[i])));
        if (i % step == step - 1) tenth.push_back(sum / step), sum = 0;
    }
    auto over = [&](int many, double gate, std::vector<double>* kept) {  // blocks of so many tenths, the quiet ones left out
        std::vector<double> p;
        for (size_t at = 0; at + many <= tenth.size(); at++) { double s = 0; for (int k = 0; k < many; k++) s += tenth[at + k]; p.push_back(s / many); }
        for (double floor = -70, pass = 0; pass < 2; pass++) {
            double s = 0; std::vector<double> q;
            for (double v : p) if (lufs(v) > floor) q.push_back(v), s += v;
            if (q.empty()) return -70.;
            p = q, floor = lufs(s / (double)q.size()) - gate;
        }
        double s = 0; std::vector<double> q;
        double mean = 0; for (double v : p) mean += v / (double)p.size();
        for (double v : p) if (lufs(v) > lufs(mean) - gate) q.push_back(v), s += v;
        if (kept) *kept = p;
        return lufs(s / (double)std::max<size_t>(1, q.size()));
    };
    std::vector<double> q;
    Read out{(float)over(4, 10, nullptr), 20 * std::log10(peak + 1e-9f), 0};
    over(30, 20, &q), std::sort(q.begin(), q.end());
    if (q.size() > 4) out.range = (float)(lufs(q[(size_t)(q.size() * .95)]) - lufs(q[(size_t)(q.size() * .1)]));
    return out;
}

}  // namespace

Engine* make_mix(const Def& d) {
    if (d.role == Def::PARING) return new Paring(d);
    if (d.role == Def::GRIP) return new Grip(d);
    return new ColdPress(d);
}

// how loud (LUFS), how high between the samples (dBTP) and how wide its range is (LU)
#ifdef _WIN32
#define OUT_OF_DLL __declspec(dllexport)
#else
#define OUT_OF_DLL __attribute__((visibility("default")))
#endif
extern "C" OUT_OF_DLL void lang_measure(const float* l, const float* r, int n, double rate, float* to) {
    Read m = measure(l, r, n, rate);
    to[0] = m.loud, to[1] = m.peak, to[2] = m.range;
}
// a finished song at just that loudness, its peaks under the ceiling. to: as lang_measure, and the most it was held down (dB)
extern "C" OUT_OF_DLL void lang_finish(float* l, float* r, int n, double rate, float target, float top, float* to) {
    Read was = measure(l, r, n, rate);
    if (was.loud < -60) { to[0] = was.loud, to[1] = was.peak, to[2] = was.range, to[3] = 0; return; }
    float gain = target - was.loud, lid_at = db(top - .05f), deep = 0;
    std::vector<float> a(n), b(n);
    Read now = was;
    for (int pass = 0; pass < 6; pass++) {
        Lid lid;
        Heat heat;
        lid.rate((float)rate), heat.rate((float)rate), deep = 0;
        float g = db(gain), fast = pace(.09f, (float)rate), warm = clamp((was.peak + gain - top) / 12, 0, .5f);
        int lag = lid.late() + 15;
        for (int i = 0; i < n + lag; i++) {
            float x = i < n ? l[i] * g : 0, y = i < n ? r[i] * g : 0;
            heat.run(x, y, warm);
            lid.run(x, y, lid_at, fast), deep = std::fmax(deep, 1 - lid.last);
            if (i >= lag) a[i - lag] = x, b[i - lag] = y;
        }
        now = measure(a.data(), b.data(), n, rate);
        if (std::fabs(target - now.loud) < .1f) break;
        gain += clamp(target - now.loud, -3, 3);
    }
    std::memcpy(l, a.data(), n * 4), std::memcpy(r, b.data(), n * 4);
    to[0] = now.loud, to[1] = now.peak, to[2] = now.range, to[3] = -20 * std::log10(1 - deep + 1e-6f);
}
