// VoiceNox: everything between a singer and a finished vocal, in one row.
#include "dsp.h"
#include "engine.h"
#include "fx.h"

// Songs save them by position: only ever add at the end.
#define NOX_HARMONY "Off,Third up,Third down,Fifth up,Octave up,Octave down"
#define NOX_KNOBS \
    PICKS(preset, "Preset", 0, "") PCT(tune, "Tune", .7f) PCT(speed, "Tune Speed", .4f) PICKS(key, "Key", 0, "C,C#,D,D#,E,F,F#,G,G#,A,A#,B") \
    PICKS(scale, "Scale", 0, "Chromatic,Major,Minor,Major pentatonic,Minor pentatonic,Harmonic minor,Blues") \
    PCT(level, "Level", .5f) PCT(deess, "De-ess", .4f) PCT(air, "Air", .3f) PCT(twin, "Double", 0) PICKS(harm, "Harmony", 0, NOX_HARMONY) \
    PCT(room, "Room", .1f) PCT(plate, "Plate", .1f) PCT(echo, "Echo", 0) \
    PCT(vib, "Keep Vibrato", .85f) KNOB(throat, "Throat", "st", LIN, -5, 5, 0) PICKS(harm2, "Harmony Two", 0, NOX_HARMONY) PCT(h_level, "Harmony Level", .5f) \
    KNOB(gain, "Input", "dB", DB, -24, 24, 0) PICKS(ride, "Auto Input", 1, "Off,On") KNOB(locut, "Low Cut", "Hz", EXP, 20, 800, 85) \
    PCT(hush, "Room Noise", .5f) PCT(breath, "Breaths", .35f) KNOB(body, "Body", "dB", DB, -9, 9, 0) PCT(mud, "Mud", .35f) KNOB(front, "Presence", "dB", DB, -9, 9, 1.5f) \
    KNOB(hicut, "High Cut", "Hz", EXP, 1500, 20000, 20000) PCT(peaks, "Peaks", .5f) PCT(warm, "Warmth", .15f) \
    KNOB(pre, "Pre-delay", "s", CUBE, 0, .2f, .03f) KNOB(decay, "Reverb Length", "s", EXP, .3f, 8, 1.8f) PICKS(e_time, "Echo Time", 2, ECHOES) \
    PCT(e_fb, "Echo Repeats", .3f) PCT(duck, "Duck", .5f) KNOB(out, "Output", "dB", DB, -24, 12, 0) PICKS(live, "Live", 0, "Off,On")
namespace NK { enum {
#define X(id, ...) id,
    NOX_KNOBS
#undef X
    COUNT }; }

#define X(id, name, unit, kind, lo, hi, def, all) {#id, name, unit, kind, (float)(lo), (float)(hi), (float)(def), all},
std::vector<Param>& voicenox_knobs() {
    static std::vector<Param> ps{NOX_KNOBS};
    return ps;
}
#undef X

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
struct Finder {
    static constexpr int W = 512, LAGS = 200, HOP = 44;
    int down = 4, win = 480, top = 182, low = 10, count = 0, at = 0, fresh = 0;
    float rate = 12000, ring[W * 2]{}, x[W]{}, d[LAGS]{};
    Svf hp, lp[2];
    bool voiced = false;
    float tau = 80, rms = 0;
    void size(float r) {
        down = std::max(1, (int)(r / 11000)), rate = r / down, win = std::min(W, (int)(rate * .040f)), top = std::min(LAGS - 4, (int)(rate / 66)), low = std::max(3, (int)(rate / 1100));
        hp.set(55, .7f, r), lp[0].set(2600, .5412f, r), lp[1].set(2600, 1.3066f, r), clear();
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

struct Sung { float T = 300, y = 60, iv[2]{}; bool voiced = false, same = true; };  // one moment of the tune, as it should come out
struct Mark { double at = 0; bool voiced = false; };
struct Choir;
struct Head {  // one voice: pieces of what was sung, each one period around a mark, laid down at the new pitch
    double t = 0, s0 = 0, s1 = 0, a0 = 0, a1 = 0;
    float h = 1, f = 1, wander = 0, to = 0, off = 0, off_to = 0;
    bool on = false;
    void step(Choir& c, int harmony, float cents, float loose);
};

struct Choir {  // the marks and the moments all voices share
    Kept mid, side;
    Finder ear;
    Mark marks[256];
    Sung told[128];
    int64_t now = 0, many = 1, said = 0;
    double heard = 0;  // the moment the newest one is about
    float rate = 48000, late = 1032, hop = 128, quiet = 250;
    bool wide = false;
    Noise dice;
    const Tables* tb = nullptr;
    void size(float r, float wait) {
        tb = &tables(), rate = r, late = wait, ear.size(r), hop = (float)(Finder::HOP * ear.down), mid.size((int)(r * .3f)), side.size((int)(r * .3f)), clear();
    }
    void clear() {
        mid.clear(), side.clear(), ear.clear(), now = (int64_t)(rate * .3f), many = 1, said = 0, wide = false, quiet = std::floor(rate * .006f), marks[0] = {(double)now - late - std::floor(rate * .06f), false}, heard = (double)now;
        for (auto& s : told) s = {quiet, 60, {0, 0}, false, true};
        dice.s = 0x2F6E2B1;
    }
    const Sung& moment(double t) const { int64_t b = (int64_t)std::floor((heard - t) / hop + .5); return told[(said - (b < 0 ? 0 : b > 120 ? 120 : b)) & 127]; }
    const Mark& mark(int64_t i) const { return marks[i & 255]; }
    int64_t slow(double t) const { double b = ((double)now - t) / ear.down; return b < 0 ? 0 : b > Finder::W - 1 ? Finder::W - 1 : (int64_t)b; }
    bool put(double at, bool voiced, float T) { marks[many++ & 255] = {at, voiced}; if (voiced) quiet = clamp(T, rate * .003f, rate * .009f); return true; }
    bool grow() {  // marks sit at the same place in every period, as near its loudest point as they can
        const Mark last = mark(many - 1);
        const Sung& s = moment(last.at + quiet * .5);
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
    void run(Head& v, float& l, float& r, double lag, float throat, int harmony, float cents, float loose) {
        if (!v.on) v = {}, v.on = true, v.t = (double)now - late - std::floor(lag), v.s0 = v.a0 = v.t - 1, v.s1 = v.a1 = v.t;
        v.f = throat;
        if (loose > 0) {  // never quite together
            if (dice.up() < 1.4f / rate) v.off_to = dice() * loose * .004f * rate;
            float d = (v.off_to - v.off) * (1.6f / rate);
            v.off += d, v.t += d;
        }
        while (v.t >= v.s1) v.step(*this, harmony, cents, loose);
        float u = (float)(v.t - v.s0), w = (float)(v.s1 - v.t);
        double limit = (double)now - 5;
        l = r = 0;
        if (u < v.h) { float g = tb->hann[(int)(u / v.h * 1024)]; double p = std::min(limit, v.a0 + u * v.f); l += g * mid.read(*tb, p); if (wide) r += g * side.read(*tb, p); }
        if (w < v.h) { float g = tb->hann[(int)(w / v.h * 1024)]; double p = std::min(limit, v.a1 - w * v.f); l += g * mid.read(*tb, p); if (wide) r += g * side.read(*tb, p); }
        v.t += 1;
    }
};
void Head::step(Choir& c, int harmony, float cents, float loose) {
    s0 = s1, a0 = a1;
    const Sung& m = c.moment(s0);
    if (loose > 0 && (c.dice.bits() & 31) == 0) to = c.dice() * 6 * loose;
    wander += (to - wander) * .03f;
    if (!m.voiced || (m.same && harmony < 0 && cents == 0)) {  // as it was sung: the next piece follows the last one
        a1 = c.after(a0, m.voiced ? m.T : c.quiet);
        double way = a1 - a0, slip = s0 - a0, pull = way * (m.voiced ? .004 : .03);
        s1 = s0 + way - (slip > pull ? pull : slip < -pull ? -pull : slip), h = (float)(s1 - s0);
        return;
    }
    float hz = key_hz(m.y + (harmony >= 0 ? m.iv[harmony] : 0) + (cents + wander) * .01f), T = clamp(c.rate / hz, c.rate / 2400, c.rate / 32);
    s1 = s0 + T, a1 = c.near(s1, m.T), h = std::fmin(T, m.T);
}

// ── what the note should have been ───────────────────────────────────────────
struct Tuner {
    static constexpr int MASK[7] = {0xFFF, 0xAB5, 0x5AD, 0x295, 0x4A9, 0x9AD, 0x4E9};  // bit n: n semitones above the key
    static constexpr int HOME[7] = {0xAB5, 0xAB5, 0x5AD, 0xAB5, 0x5AD, 0x9AD, 0x5AD};  // seven notes to build harmonies from
    float p1 = 60, p2 = 60, past[16]{}, c = 60, q = 60, offs = 0, iv[2]{}, target = 60, cents = 0;
    int n = 0, away = 0, gone = 999, at = 0, count = 0;
    void clear() { n = away = 0, gone = 999, offs = cents = 0; }
    static bool in(int mask, int key, int note) { return mask >> ((note - key + 120) % 12) & 1; }
    static int nearest(float v, int mask, int key) {
        int best = (int)std::lround(v);
        float far = 99;
        for (int k = (int)std::floor(v) - 3; k <= (int)v + 4; k++) if (in(mask, key, k) && std::fabs(k - v) < far) far = std::fabs(k - v), best = k;
        return best;
    }
    static float apart(int kind, float note, int scale, int key) {  // to the harmony's note
        if (kind >= 4) return kind == 4 ? 12.f : -12.f;
        int home = HOME[scale], left = kind == 3 ? 4 : 2, way = kind == 2 ? -1 : 1, k = nearest(note, home, key);
        while (left) if (k += way, in(home, key, k)) left--;
        return (float)k - note;
    }
    Sung step(const Finder& f, float dt, float amount, float speed, float keep, int key, int scale, const int* kinds, float rate, float quiet) {
        if (!f.voiced) return gone++, cents *= .9f, Sung{quiet, p1, {iv[0], iv[1]}, false, true};
        float T = f.tau * f.down, p = 69 + 12 * std::log2(rate / T / 440);
        bool fresh = gone * dt > .05f || !n;
        gone = 0;
        if (fresh) { p1 = p2 = c = q = p, n = away = 0; for (float& v : past) v = p; }
        float mid = std::fmax(std::fmin(p, p1), std::fmin(std::fmax(p, p1), p2));
        p2 = p1, p1 = p;
        if (std::fabs(p - mid) > .8f) p = mid, T = rate / key_hz(p);  // one stray reading
        n++, c += (p - c) * std::fmax(1.f / n, 1 - std::exp(-dt / .16f)), q += (p - q) * (1 - std::exp(-dt / .03f));
        away = std::fabs(q - c) > .6f ? away + 1 : 0;
        if (away * dt > .03f) c = q, n = 5, away = 0;  // a new note, not vibrato
        if (std::fabs(p - past[(at - 4) & 15]) > 45 * dt * 4) c = q = p, n = 1, away = 0;  // on its way there: the note begins where the slide ends
        past[at++ & 15] = p, count = fresh ? 0 : count + 1;
        if (n * dt < .3f && count >= 10) {  // it holds still: that is the note, whatever the first readings said
            float lo = p, hi = p, sum = 0;
            for (int i = 1; i <= 10; i++) { float v = past[(at - i) & 15]; lo = std::fmin(lo, v), hi = std::fmax(hi, v), sum += v; }
            if (hi - lo < .05f) c = q = sum * .1f;
        }
        float hard = clamp((speed - .7f) / .3f, 0, 1), src = mix(c, p, hard);
        int next = nearest(src, MASK[scale], key);
        if (fresh || !in(MASK[scale], key, (int)target) || std::fabs(next - src) + (n * dt < .1f ? .03f : .1f) < std::fabs(target - src)) target = (float)next;
        float slow = .17f * (1 - speed) * (1 - speed), way = target - c;
        if (fresh) offs = way * .5f;
        offs += (way - offs) * (slow < .0005f ? 1 : 1 - std::exp(-dt / slow));
        float flat = (1 - keep) * clamp(speed * 1.6f, 0, 1), y = p + amount * clamp(offs - flat * (p - c), -4, 4);
        for (int i = 0; i < 2; i++) if (kinds[i]) { float to = apart(kinds[i], target, scale, key); iv[i] = fresh ? to : iv[i] + (to - iv[i]) * (1 - std::exp(-dt / .025f)); }
        cents = target - p;
        return {T, y, {iv[0], iv[1]}, true, amount < .002f};
    }
};

// ── tone, space, ceiling ─────────────────────────────────────────────────────
struct Bell {  // a bell, or a shelf at the top (Simper's), for the voice and for what stands beside it
    Svf s[4];
    float m0 = 1, m1 = 0, m2 = 0, last = 1e9f;
    void set(float dbs, float hz, float q, float rate, bool shelf = false) {
        if (std::fabs(dbs - last) < .01f) return;
        last = dbs;
        float a = std::pow(10.f, dbs / 40), g = std::tan(PI * clamp(hz, 10, rate * .45f) / rate) * (shelf ? std::sqrt(a) : 1), k = 1 / q / (shelf ? 1 : a);
        for (Svf& f : s) f.g = g, f.k = k, f.a1 = 1 / (1 + g * (g + k)), f.a2 = g * f.a1, f.a3 = g * f.a2;
        if (shelf) m0 = a * a, m1 = k * (1 - a) * a, m2 = 1 - a * a;
        else m0 = 1, m1 = k * (a * a - 1), m2 = 0;
    }
    float operator()(int c, float x) { auto o = s[c](x); return m0 * x + m1 * o.band + m2 * o.low; }
    void clear() { for (auto& f : s) f.clear(); }
};
struct Follow { float v = 0; float operator()(float x, float up, float down) { x = std::fabs(x); return v += (x - v) * (x > v ? up : down); } };

struct Tank {  // eight echoes that feed each other: a room when short, a plate when bright
    Line pre, in[4], ln[8];
    float z[8]{}, g[8]{}, len[8]{}, c[2]{1, 0}, s[2]{0, 1}, damp = .5f, rate = 48000, wait = 1, turn = 0, lows = 0, cut = .01f;
    int ap[4]{};
    void size(float r) {
        rate = r, pre.size((int)(r * .25f)), turn = TAU * .7f / r, cut = 1 - std::exp(-TAU * 190 / r);
        static const float a[4] = {.0047f, .0036f, .0127f, .0093f};
        for (int i = 0; i < 4; i++) ap[i] = (int)(r * a[i]), in[i].size(ap[i] + 4);
        for (auto& l : ln) l.size((int)(r * .13f));
    }
    void clear() { pre.clear(); for (auto& l : in) l.clear(); for (auto& l : ln) l.clear(); std::fill(z, z + 8, 0.f), lows = 0, c[0] = s[1] = 1, c[1] = s[0] = 0; }
    void set(float scale, float decay, float hz, float pre_s) {
        static const float ms[8] = {.0297f, .0371f, .0411f, .0437f, .0533f, .0617f, .0683f, .0797f};
        for (int i = 0; i < 8; i++) len[i] = ms[i] * scale * rate, g[i] = std::exp(-6.9f * ms[i] * scale / decay);
        damp = 1 - std::exp(-TAU * std::min(hz, rate * .45f) / rate), wait = std::fmax(1, pre_s * rate);
    }
    void run(float l, float r, float& ol, float& orr) {
        float x = (l + r) * .5f, side = (l - r) * .35f;
        x -= lows += (x - lows) * cut, pre.put(x), x = pre.whole((int)wait);
        for (int i = 0; i < 4; i++) { float d = in[i].whole(ap[i] - 1), k = i < 2 ? .75f : .62f, y = x - k * d; in[i].put(y), x = d + k * y; }
        for (int i = 0; i < 2; i++) { float k = turn * (1 + i * .6f); c[i] -= k * s[i], s[i] += k * c[i]; }
        float v[8], sum = 0, far = rate * .0004f;
        for (int i = 0; i < 8; i++) {
            float o = i < 4 ? ln[i].get(len[i] + far * (1 + (i & 1 ? s : c)[i >> 1])) : ln[i].whole((int)len[i]);
            v[i] = (z[i] += (o - z[i]) * damp) * g[i], sum += v[i];
        }
        sum *= -.25f;
        for (int i = 0; i < 8; i++) ln[i].put(v[(i + 3) & 7] + sum + (i & 1 ? x + side : x - side) * .32f);
        ol = v[0] - v[2] + v[4] - v[6] + v[1] * .5f, orr = v[1] - v[3] + v[5] - v[7] + v[0] * .5f;
    }
};

struct Roof {  // sees peaks coming, also between the samples: nothing gets over it
    static constexpr int N = 12;
    int look = 60, hold = 74, at = 0, head = 0, tail = 0, w = 0, near = 0;
    std::vector<float> d[2], box, q;
    std::vector<int64_t> when;
    int64_t now = 0;
    double sum = 0;
    float env = 1, fast = .001f, taps[3][N]{}, was[2][2 * N]{};
    void size(float r) {
        look = (int)(r * .0012f), hold = look + N, fast = pace(.06f, r);
        for (int p = 0; p < 3; p++) {
            float s = 0;
            for (int i = 0; i < N; i++) { float x = i - (N / 2 - 1) - (p + 1) / 4.f; s += taps[p][i] = std::sin(PI * x) / (PI * x) * (.5f + .5f * std::cos(PI * clamp(x / (N / 2), -1, 1))); }
            for (float& v : taps[p]) v /= s;
        }
        for (auto& x : d) x.resize(look + N);
        box.resize(look), q.resize(hold + 2), when.resize(hold + 2), clear();
    }
    void clear() { for (auto& x : d) std::fill(x.begin(), x.end(), 0.f); std::fill(box.begin(), box.end(), 1.f), std::memset(was, 0, sizeof was), at = head = tail = w = 0, now = 0, sum = look, env = 1; }
    void run(float& l, float& r, float top) {
        float in[2] = {l, r}, p = 0;
        for (int c = 0; c < 2; c++) {
            was[c][w] = was[c][w + N] = in[c];
            const float* h = was[c] + w + 1;
            p = std::fmax(p, std::fabs(h[N / 2 - 1]));
            if (std::fabs(in[c]) > top * .5f) near = N; else if (!c && near) near--;
            if (!near) continue;
            for (auto& t : taps) { float s = 0; for (int i = 0; i < N; i++) s += h[i] * t[i]; p = std::fmax(p, std::fabs(s)); }
        }
        w = (w + 1) % N;
        float g = p > top ? top / p : 1;
        int size = (int)q.size(), room = (int)d[0].size(), from = (at + room - look - N / 2) % room;
        while (tail != head && q[(tail + size - 1) % size] >= g) tail = (tail + size - 1) % size;
        q[tail] = g, when[tail] = now, tail = (tail + 1) % size;
        while (when[head] <= now - hold) head = (head + 1) % size;
        env = q[head] < env ? q[head] : env + (q[head] - env) * fast;
        float& old = box[(size_t)(now % look)];
        sum += env - old, old = env;
        float k = (float)(sum / look);
        d[0][at] = l, d[1][at] = r, l = clamp(d[0][from] * k, -top, top), r = clamp(d[1][from] * k, -top, top), at = (at + 1) % room, now++;
    }
};

// ── the chain ────────────────────────────────────────────────────────────────
struct VoiceNox final : Fx {
    using Fx::Fx;
    Choir choir;
    Tuner tuner;
    Head lead, beside[4];  // two harmonies, two doubles
    Svf cut[2][2], shut[4][2], hiss_in, ess[4], edge, mudband;
    Bell body, mud, front, air;
    Oven oven[2];
    OnePole dc[2];
    Tank room, plate;
    Echo echo;
    Roof roof;
    Glide g_in, g_out, g_twin, g_harm, g_room, g_plate, g_echo, g_warm, g_pan, g_throat, g_steady, g_sing[2];
    int kinds[2]{};  // a harmony switched off still fades on its own notes
    Follow env, all_in, hiss, voice, sib, mid_env, mud_env, loud, peak, ducker, lit[2];
    std::vector<float> seen;
    static constexpr int EASED[8] = {NK::locut, NK::hicut, NK::body, NK::front, NK::air, NK::decay, NK::pre, NK::duck};
    float eased[8]{};
    bool easing = true;
    float ride = 0, sung = -20, noise = -50, least = 0, least2 = 0, gate = 1, gate_to = 1, calm = 1, calm_to = 1, press = 0, deepest = 0, grab = 0, bite = 0, muddy = 0, solid = 0, heard = 0, beat_sec = .5f;
    int windowed = 0, open_for = 0, plain = 0, stereo = 0, echoing = 0, slowly = 0, settled = 0;
    float steady = 1, rode = 1, due = 0, k_press = 0, throat = 1, k_in = 1, k_out = 1, up_env = 0, dn_env = 0, hide = 1, k10 = 0, k60 = 0, k90 = 0, k900 = 0, k_grab = 0, k_let = 0, k_ess = 0, k_ess2 = 0, k_slow = 0;

    // the delay the pieces need. Live has under half of it: the pitch heard is then older than the sound, so fast vibrato is followed less closely
    float wait() const { return std::floor(rate * (knob(NK::live) > .5f ? .008f : .0215f)); }
    int latency() const override { return (int)wait() + 15 + (int)(rate * .0012f) + Roof::N / 2; }
    double tail() const override { return 14; }
    void setup() override {
        choir.size(rate, wait()), room.size(rate), plate.size(rate), echo.size(rate), roof.size(rate);
        for (Glide* g : {&g_in, &g_out, &g_twin, &g_harm, &g_room, &g_plate, &g_echo, &g_warm, &g_pan, &g_throat, &g_steady, &g_sing[0], &g_sing[1]}) g->rate(sr, 20);
        hiss_in.set(4800, .7f, rate), mudband.set(300, 1, rate);
        edge.set(6000, .7f, rate);
        for (auto& f : ess) f.set(4500, .7f, rate);
        for (auto& d : dc) d.low(8, rate);
        up_env = pace(.002f, rate), dn_env = pace(.05f, rate), k10 = pace(.01f, rate), k60 = pace(.06f, rate), k90 = pace(.09f, rate / 8), k900 = pace(.9f, rate / 8), k_press = pace(.01f, rate / 8);
        k_grab = pace(.0003f, rate), k_let = pace(.07f, rate), k_ess = pace(.0006f, rate), k_ess2 = pace(.03f, rate), k_slow = pace(.4f, rate);
        seen.clear(), reset();
    }
    void reset() override {
        if (!choir.tb) return;
        choir.late = wait(), hide = 1, choir.clear(), tuner.clear(), room.clear(), plate.clear(), echo.clear(), roof.clear(), lead = {};
        for (auto& h : beside) h = {};
        for (auto& c : cut) for (auto& f : c) f.clear();
        for (auto& c : shut) for (auto& f : c) f.clear();
        for (auto& f : ess) f.clear();
        for (auto* b : {&body, &mud, &front, &air}) b->clear();
        for (auto& o : oven) o = {};
        for (auto& d : dc) d.z = 0;
        hiss_in.clear(), edge.clear(), mudband.clear();
        for (Follow* f : {&env, &all_in, &hiss, &voice, &sib, &mid_env, &mud_env, &loud, &peak, &ducker, &lit[0], &lit[1]}) f->v = 0;
        ride = 0, sung = -20, noise = -50, least = least2 = 0, gate = gate_to = calm = calm_to = 1, press = deepest = grab = bite = muddy = solid = heard = 0, windowed = open_for = plain = stereo = echoing = slowly = settled = 0, steady = rode = 1;
        g_in.v = db(x(NK::gain)), g_out.v = db(x(NK::out)), g_twin.v = x(NK::twin), g_harm.v = x(NK::h_level), g_pan.v = 0, g_room.v = x(NK::room), g_plate.v = x(NK::plate), g_echo.v = x(NK::echo), g_warm.v = x(NK::warm), g_throat.v = semis(x(NK::throat)), g_steady.v = 1, kinds[0] = kinds[1] = 0;
        for (auto& e : extra) e = 0;
    }
    void block(int, const Timing& t) override {
        if (seen != val) {
            if (seen.empty()) for (int i = 0; i < 8; i++) eased[i] = x(EASED[i]);
            seen = val, easing = true;
            throat = semis(x(NK::throat)), k_in = db(x(NK::gain)), k_out = db(x(NK::out));
        }
        if (easing) {  // another preset while someone sings: these slide over, or it clicks
            easing = false;
            for (int i = 0; i < 8; i++) {
                float to = x(EASED[i]), d = to - eased[i];
                if (std::fabs(d) < .0005f * std::fmax(1, std::fabs(to))) eased[i] = to; else eased[i] += d * std::fmin(1, 32 / (rate * (i < 5 ? .012f : .05f))), easing = true;
            }
            for (auto& c : cut) c[0].set(eased[0], .5412f, rate), c[1].set(eased[0], 1.3066f, rate);
            for (auto& c : shut) c[0].set(eased[1], .5412f, rate), c[1].set(eased[1], 1.3066f, rate);
            body.set(eased[2], 170, .7f, rate), front.set(eased[3], 3600, .75f, rate), air.set(eased[4] * 10, 10500, .6f, rate, true);
            room.set(.5f, std::fmin(1.1f, .25f + eased[5] * .28f), 5200, eased[6] * .4f), plate.set(1.05f, eased[5], 9500, eased[6]);
        }
        rode = db(ride), due = wait();
        muddy += (clamp((decibel(mud_env.v) - decibel(mid_env.v) + 7) * 1.3f, 0, 9) * x(NK::mud) * (mid_env.v > .003f) - muddy) * std::fmin(1, 384 / rate);
        g_steady.k = pace(.004f, rate);
        mud.set(-muddy, 300, .9f, rate), beat_sec = (float)(60 / t.tempo);
        bool on = choir.ear.voiced && gate_to > .5f;
        // the note sung, the note it became, how far off (in semitones), then 0 to 1: held down, S, open, in, out
        extra[0] = on ? tuner.p1 : 0, extra[1] = on ? tuner.target : 0, extra[2] = on ? tuner.cents : 0, extra[3] = clamp((press + grab) / 24, 0, 1), extra[4] = clamp(bite / 18, 0, 1), extra[5] = gate * calm;
        extra[6] = clamp((decibel(lit[0].v) + 60) / 60, 0, 1), extra[7] = clamp((decibel(lit[1].v) + 60) / 60, 0, 1);
    }

    void think() {  // every few milliseconds: the note, the room, the breaths, how loud the singer is
        Finder& f = choir.ear;
        float dt = choir.hop / rate, now = decibel(env.v), full = decibel(all_in.v), high = decibel(hiss.v);
        for (int i = 0; i < 2; i++) if (int k = pick(i ? NK::harm2 : NK::harm)) kinds[i] = k; else if (g_sing[i].v < .002f) kinds[i] = 0;
        choir.heard = (double)choir.now - rate * .0204, choir.said++;
        choir.told[choir.said & 127] = tuner.step(f, dt, x(NK::tune), x(NK::speed), x(NK::vib), pick(NK::key), pick(NK::scale), kinds, rate, choir.quiet);
        bool sings = f.voiced && now > noise + 10 && now > -58;
        solid += ((sings ? 1.f : 0.f) - solid) * (1 - std::exp(-dt / .012f));
        if (sings) {
            heard += dt;
            float k = 1 - std::exp(-dt / clamp(heard, .05f, 1.2f));
            sung += (now - sung) * k;
            if (pick(NK::ride)) {  // bring the voice to where the rest of the chain expects it
                float most = (heard < .5f ? 30 : 3) * dt;
                ride = clamp(ride + clamp((-15 - now) * k, -most, most), -14, 14);
            }
        }
        if (!pick(NK::ride)) ride *= .985f;
        // the room is what is left in the quietest moments of the last seconds
        settled = full > -80 ? settled + 1 : 0;
        if (settled * dt > .15f) least = std::fmin(least, full), least2 = std::fmin(least2, full), windowed++;  // no sound at all says nothing about it
        if (windowed * dt > 1.6f) noise = clamp(least, -90, -30), least = least2, least2 = 0, windowed = 0;
        else noise = std::fmin(noise, std::fmax(least, -90));
        float line = std::fmin(std::fmin(noise + 15, sung - 20), -34), deep = x(NK::hush);
        if (full > line + (open_for ? -3 : 0)) open_for = (int)(.09f / dt); else if (open_for) open_for--;
        gate_to = open_for ? 1 : deep > .001f ? db(-46 * std::sqrt(deep)) : 1;
        // a breath: air without a note, softer than the voice and without the edge of an S, for longer than a consonant
        bool airy = !f.voiced && full < sung - 7 && full > line && high < full - 1.2f;
        plain = airy ? plain + 1 : 0;
        calm_to = plain * dt > .045f ? db(-22 * x(NK::breath)) : 1;
    }

    void one(float& l, float& r, const Timing&, double) override {
        float g = g_in(k_in) * rode;
        l *= g, r *= g;
        lit[0](std::fmax(std::fabs(l), std::fabs(r)), .02f, .0002f);
        float m = (l + r) * .5f, s = (l - r) * .5f;
        if (std::fabs(s) > 1e-5f) { if (!stereo) oven[1] = oven[0], dc[1] = dc[0]; stereo = (int)rate; } else if (stereo) stereo--;
        choir.wide = stereo > 0;
        bool told = choir.ear.put(m);
        float cm = cut[0][1](cut[0][0](m).high).high, cs = choir.wide ? cut[1][1](cut[1][0](s).high).high : 0;
        choir.now++, choir.mid.put(choir.now, cm), choir.side.put(choir.now, cs);
        env(m, up_env, dn_env), all_in(cm, up_env, dn_env), hiss(hiss_in(cm).high, up_env, dn_env);
        if (told) think();
        gate += (gate_to - gate) * (gate_to > gate ? 260 / rate : 22 / rate), calm += (calm_to - calm) * (calm_to > calm ? 160 / rate : 40 / rate);

        // the voice itself, then whoever sings along: all from the same pieces
        float size = g_throat(throat), a, b, L = 0, R = 0;
        int k1 = pick(NK::harm), k2 = pick(NK::harm2);
        bool sings = false;
        if (std::fabs(size - 1) < 1e-4f) size = 1;
        choir.run(lead, a, b, 0, size, -1, 0, 0);
        float tw = g_twin(x(NK::twin)), hr = g_harm(x(NK::h_level)), both = g_pan(k1 && k2 ? .75f : 0);
        for (int i = 0; i < 2; i++) {
            int kind = kinds[i];
            float in = g_sing[i]((i ? k2 : k1) && kind ? 1.f : 0.f);
            if (!kind || in * hr < .001f) { beside[i].on = false; continue; }
            float p, q;
            sings = true, choir.run(beside[i], p, q, rate * (i ? .019f : .013f), size * (kind == 2 || kind == 5 ? .97f : 1.03f), i, 0, .8f);
            p *= hr * in * (.3f + .7f * solid), L += p * (i ? 1 - both : 1), R += p * (i ? 1 : 1 - both);
        }
        for (int i = 0; i < 2; i++) {
            if (tw < .001f) { beside[2 + i].on = false; continue; }
            float p, q;
            choir.run(beside[2 + i], p, q, rate * (i ? .021f : .014f), size * (i ? 1.012f : .988f), -1, i ? 6.f : -6.f, 1);
            (i ? R : L) += p * tw * .85f * (.55f + .45f * solid);
        }
        bool along = tw > .001f || sings;
        int many = along ? 4 : choir.wide ? 2 : 1;
        if (choir.late != due) {  // Live was switched: out, over, and in again
            if ((hide -= 200 / rate) <= 0) { hide = 0, choir.late = due, lead.on = false; for (auto& h : beside) h.on = false; }
        } else if (hide < 1) hide = std::fmin(1, hide + 200 / rate);
        float open = gate * calm * hide, v[4] = {a * open, b * open, L * open, R * open}, high[4];

        // S sounds: only their own band steps back, against how loud the voice is
        for (int i = 0; i < many; i++) { auto e = ess[i](v[i]); high[i] = e.high + ess[i].k * e.band; }
        float sh = sib(edge(v[0]).high, k_ess * 2, k_ess2), sv = voice(v[0], up_env, k_slow);
        if (float amount = x(NK::deess); amount > .001f) {
            float want = clamp(decibel(sh) - std::fmax(decibel(sv) - 13 - 11 * amount, -56), 0, 20 * std::sqrt(amount));
            bite += (want - bite) * (want > bite ? k_ess : k_ess2);
            float gone = 1 - gain_of(-bite);
            for (int i = 0; i < many; i++) v[i] -= high[i] * gone;
        } else bite = 0;

        // tone. Mud only goes when there is more of it than a voice needs
        mud_env(mudband(v[0]).band, up_env, dn_env), mid_env(v[0], up_env, dn_env);
        for (int i = 0; i < many; i++) {
            v[i] = air(i, front(i, mud(i, body(i, v[i]))));
            if (eased[1] >= 19500) { shut[i][0].a = shut[i][1].a = 0, shut[i][0].b = shut[i][1].b = v[i]; continue; }  // ready to come in without a step
            v[i] = shut[i][1](shut[i][0](v[i]).low).low;
        }

        // level: a slow hand that lets go fast half way and gently after, then a quick one for what slips through
        float want;
        loud(v[0], k10, k60);
        if (!(slowly = (slowly + 1) & 7)) {
            float slope = .78f * x(NK::level), ld = decibel(loud.v);
            want = std::fmax(0, ld + 36) * slope;
            if (gate_to > .5f && ld > -54) press += (want - press) * (want > press ? k_press : press > deepest * .5f ? k90 : k900), deepest = std::fmax(press, deepest * (1 - k900));
            steady = gain_of(17 * slope - press);
        }
        float pk = x(NK::peaks), gain1 = g_steady(steady);
        want = pk > .001f ? std::fmax(0, decibel(peak(v[0] * gain1, 1, k_let)) + 9 + 6 * pk) * .85f * std::fmin(1, pk * 2) : 0;
        grab += (want - grab) * (want > grab ? k_grab : k_let), gain1 *= gain_of(-grab);
        for (int i = 0; i < many; i++) v[i] *= gain1;

        // warmth, at twice the rate, on the voice alone
        float w = g_warm(x(NK::warm)), push = 1 + w * w * 14, back = 1 / (1 + w * w * 5.5f), idle = shape(1, .12f * w), o[2] = {v[0] + (choir.wide ? v[1] : 0), 0};
        auto heat = [&](float y) { return std::fabs(y) < 1e-7f ? y : y + ((shape(1, y * push + .12f * w) - idle) * back - y) * std::fmin(1, w * 1.6f); };
        auto bake = [&](int i) { o[i] = oven[i].run(o[i], heat); if (w > .001f) o[i] = dc[i].hp(o[i]); };
        if (choir.wide) o[1] = v[0] - v[1], bake(0), bake(1);
        else bake(0), o[1] = o[0];
        if (along) o[0] += v[2], o[1] += v[3];

        // the space around it steps back while there is singing
        float held = clamp(ducker((o[0] + o[1]) * .5f, up_env, k_let * .35f) * 4.5f, 0, 1) * eased[7], wl = 0, wr = 0, ea = 0, eb = 0, p, q;
        float rm = g_room(x(NK::room)), pl = g_plate(x(NK::plate)), ec = g_echo(x(NK::echo));
        room.run(o[0] * rm, o[1] * rm, p, q), wl += p * 1.1f, wr += q * 1.1f;
        if (ec > .0005f || echoing > 0) {
            float each = echo_beats(pick(NK::e_time)) * beat_sec, down = 1 - held * .7f;
            echoing = ec > .0005f ? (int)(rate * 13) : echoing - 1;
            echo.run(o[0] * ec, o[1] * ec, ea, eb, each, each, x(NK::e_fb) * .9f, .5f, .08f, .75f), ea *= down, eb *= down, wl += ea * .9f, wr += eb * .9f;
        }
        plate.run(o[0] * pl + ea * .25f, o[1] * pl + eb * .25f, p, q), wl += p * 1.2f * (1 - held * .85f), wr += q * 1.2f * (1 - held * .85f);
        float og = g_out(k_out);
        l = (o[0] + wl) * og, r = (o[1] + wr) * og, roof.run(l, r, .888f);
        lit[1](std::fmax(std::fabs(l), std::fabs(r)), .02f, .0002f);
    }
};
}  // namespace

Engine* make_voicenox(const Def& d) { return new VoiceNox(d); }
