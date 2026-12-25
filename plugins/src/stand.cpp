// Stands in for FL Studio's everyday effects while FruityLang plays the song itself: filter, EQ,
// compressor, soft clip, limiter, balance and stereo, in the order FL's own would do them, and what
// its rarer ones do: transients, another pitch, shifted frequencies, crossed channels, a gate in
// time with the song. It isn't one of the plugins and never goes to FL. studio/stock.py turns FL's knobs into these.
#include <cstdio>
#include "dsp.h"
#include "engine.h"

#define BAND(n) KNOB(t##n, "Type", "", WHOLE, 0, 7, 0) KNOB(f##n, "Freq", "Hz", EXP, 10, 22000, 1000) KNOB(g##n, "Gain", "dB", LIN, -36, 36, 0) KNOB(q##n, "Q", "", EXP, .05f, 40, .7f)
#define STAND_KNOBS                                                                                                       \
    KNOB(preset, "", "", LIN, 0, 1, 0) PCT(mix, "Mix", 1) KNOB(pre, "Input", "dB", LIN, -60, 36, 0)                        \
    PCT(lp, "Low pass", 0) PCT(bp, "Band pass", 0) PCT(hp, "High pass", 0) KNOB(cut, "Cutoff", "Hz", EXP, 10, 22000, 22000) \
    KNOB(res, "Resonance", "", EXP, .05f, 30, .7f) PCT(twice, "Twice", 0)                                                   \
    BAND(1) BAND(2) BAND(3) BAND(4) BAND(5) BAND(6) BAND(7)                                                                \
    KNOB(thr, "Threshold", "dB", LIN, -80, 0, 0) KNOB(ratio, "Ratio", "", EXP, 1, 100, 1) KNOB(knee, "Knee", "dB", LIN, 0, 24, 0) \
    KNOB(att, "Attack", "s", CUBE, 0, 1, .002f) KNOB(rel, "Release", "s", CUBE, .001f, 5, .1f) KNOB(up, "Gain", "dB", LIN, -36, 36, 0) \
    KNOB(clip, "Clip", "dB", LIN, -36, 0, 0) KNOB(top, "Ceiling", "dB", LIN, -36, 12, 12) KNOB(let, "Limiter release", "s", CUBE, .001f, 3, .09f) \
    KNOB(wide, "Width", "", LIN, 0, 2, 1) KNOB(pan, "Pan", "", LIN, -1, 1, 0) KNOB(out, "Output", "dB", LIN, -80, 24, 0) \
    KNOB(snap, "Attack", "", LIN, -1, 1, 0) KNOB(tail, "Release", "", LIN, -1, 1, 0) KNOB(pitch, "Pitch", "", LIN, -24, 24, 0) KNOB(grain, "Grain", "s", LIN, .02f, .15f, .085f) \
    KNOB(shift, "Shift", "Hz", LIN, -20000, 20000, 0) PCT(ring, "Ring", 0) PCT(blend, "Shifted", 1)                          \
    KNOB(ll, "Left", "", LIN, -4, 4, 1) KNOB(rr, "Right", "", LIN, -4, 4, 1) KNOB(rl, "Right to left", "", LIN, -4, 4, 0) KNOB(lr, "Left to right", "", LIN, -4, 4, 0) \
    KNOB(late, "Later", "s", LIN, -.5f, .5f, 0) PCT(gate, "Gate", 0) KNOB(step, "Step", "", LIN, .0625f, 4, .5f) PCT(duty, "Open", .5f) KNOB(bend, "Shape", "", WHOLE, 0, 3, 0)

namespace {
enum {
#define X(id, ...) S_##id,
    STAND_KNOBS
#undef X
};
std::vector<Param>& knobs() {
    static std::vector<Param> all{
#define X(id, name, unit, kind, lo, hi, def, list) {#id, name, unit, kind, (float)(lo), (float)(hi), (float)(def), list},
        STAND_KNOBS
#undef X
    };
    return all;
}
const Def& what() {
    static Def d = [] { Def x; x.id = "stand", x.name = "Stand", x.role = Def::HALO, x.params = &knobs(); return x; }();
    return d;
}

struct Band {  // one band of an EQ, both sides
    enum { OFF, LOW, BAND, HIGH, NOTCH, LSHELF, PEAK, HSHELF };  // in FL's order
    Svf s[2];
    int type = 0;
    float hz = 0, gain = 0, q = 0, a = 1;
    void set(int t, float f, float g, float width, float rate) {
        if (t == type && f == hz && g == gain && width == q) return;
        if (!type) s[0].clear(), s[1].clear();
        type = t, hz = f, gain = g, q = width, a = std::pow(10.f, g / 40);
        float at = t == LSHELF ? f / std::sqrt(a) : t == HSHELF ? f * std::sqrt(a) : f;
        for (Svf& x : s) x.set(at, t == PEAK ? q * a : q, rate);
    }
    float run(int c, float x) {
        if (!type || (type >= LSHELF && gain == 0)) return x;
        auto o = s[c](x);
        float k = s[c].k;
        switch (type) {
            case LOW: return o.low;
            case BAND: return o.band * k;
            case HIGH: return o.high;
            case NOTCH: return x - o.band * k;
            case LSHELF: return x + k * (a - 1) * o.band + (a * a - 1) * o.low;
            case PEAK: return x + k * (a * a - 1) * o.band;
            default: return a * a * x + k * (1 - a) * a * o.band + (1 - a * a) * o.low;
        }
    }
};

struct Turned {  // the same sound a quarter turn apart, from which frequencies can be moved
    float a[4][4]{}, b[4][4]{}, last = 0;
    static float pass(float (*s)[4], const float* k, float x) {
        for (int i = 0; i < 4; i++) {
            float* z = s[i];
            float y = k[i] * (x + z[3]) - z[1];
            z[1] = z[0], z[0] = x, z[3] = z[2], z[2] = y, x = y;
        }
        return x;
    }
    void operator()(float x, float& i, float& q) {
        static const float ka[4] = {.4794009f, .8762185f, .9765976f, .9974993f}, kb[4] = {.1617585f, .7330289f, .9453497f, .9905992f};
        i = last, last = pass(a, ka, x), q = pass(b, kb, x);
    }
};

struct Stand final : Engine {
    using Engine::Engine;
    float rate = 48000, val[S_bend + 1]{}, env = 0, held = 0, gr = 1;
    Svf f[2][2];
    Band eq[7];
    Turned turned[2];
    Line line[2], side[2];
    float fast[2]{}, slow[2]{}, grain = 0, open = 1;
    double wave = 0;
    Glide g_pre, g_out, g_mix, g_up, g_wide, g_pan;
    void prepare(double r) override {
        rate = (float)r, look();
        for (Glide* g : {&g_pre, &g_out, &g_mix, &g_up, &g_wide, &g_pan}) g->rate(r);
        g_pre.v = db(val[S_pre]), g_out.v = db(val[S_out]), g_mix.v = val[S_mix], g_up.v = db(val[S_up]), g_wide.v = val[S_wide], g_pan.v = val[S_pan];
        for (Band& b : eq) b.type = 0;
        for (int c = 0; c < 2; c++) line[c].size((int)(rate * .2f)), side[c].size((int)(rate * .52f));
        reset();
    }
    void reset() override { env = held = 0, gr = 1; for (auto& two : f) for (Svf& s : two) s.clear(); for (Band& b : eq) b.s[0].clear(), b.s[1].clear(); for (int c = 0; c < 2; c++) line[c].clear(), side[c].clear(), turned[c] = {}, fast[c] = slow[c] = 0; open = 1; }
    void look() { for (int i = 1; i <= S_bend; i++) val[i] = knobs()[i].value(knob(i)); }
    void run(const float* const* in, float** out, int n, const Timing& t) override {
        for (int at = 0; at < n; at += 32) part(in, out, at, std::min(n, at + 32), t);
        show(out[0], out[1], n);
    }
    void part(const float* const* in, float** out, int from, int to, const Timing& t) {
        look();
        float sum = val[S_lp] + val[S_bp] + val[S_hp];
        bool filter = sum > .001f && !(val[S_lp] > .999f * sum && val[S_cut] > 20500), twice = val[S_twice] > .5f;
        if (filter) for (auto& two : f) for (Svf& s : two) s.set(val[S_cut], val[S_res], rate);
        for (int i = 0; i < 7; i++) { const float* v = val + S_t1 + i * 4; eq[i].set((int)v[0], v[1], v[2], v[3], rate); }
        bool squeeze = val[S_ratio] > 1.01f && val[S_thr] < -.05f;
        float att = 1 - std::exp(-1 / (std::fmax(val[S_att], .00005f) * rate)), rel = 1 - std::exp(-1 / (val[S_rel] * rate)), slope = 1 - 1 / val[S_ratio];
        float knee = val[S_knee], thr = val[S_thr], top = db(val[S_top]), let = 1 - std::exp(-1 / (val[S_let] * rate)), clip = db(val[S_clip]);
        float pre = db(val[S_pre]), end = val[S_out] < -79 ? 0 : db(val[S_out]), up = db(val[S_up]), low = 0;
        bool hits = val[S_snap] != 0 || val[S_tail] != 0, tuned = std::fabs(val[S_pitch]) > .004f, moved = std::fabs(val[S_shift]) > .004f || val[S_ring] > 0;
        bool crossed = val[S_ll] != 1 || val[S_rr] != 1 || val[S_lr] != 0 || val[S_rl] != 0, late = std::fabs(val[S_late]) > .00001f, gated = val[S_gate] > 0 && t.playing;
        auto after = [&](float ms) { return 1 - std::exp(-1000 / (ms * rate)); };
        float quick = after(.6f), calm = after(18), drop = after(45), hang = after(260), slide = (1 - std::exp2(val[S_pitch] / 12)) / (val[S_grain] * rate), ease = after(1.5f);
        for (int i = from; i < to; i++) {
            float l = sane(in[0][i]), r = sane(in[1][i]), x[2] = {l * g_pre(pre), r * g_pre.v}, m = g_mix(val[S_mix]);
            for (int c = 0; c < 2; c++) {
                if (filter) for (int j = 0; j <= (int)twice; j++) {
                    auto o = f[j][c](x[c]);
                    x[c] = o.low * val[S_lp] + o.band * f[j][c].k * val[S_bp] + o.high * val[S_hp];
                }
                for (Band& b : eq) x[c] = b.run(c, x[c]);
            }
            if (hits) {  // [0] rises at once and [1] late: apart while a hit lands; then one falls sooner
                float p = std::fmax(std::fabs(x[0]), std::fabs(x[1])) + 1e-6f, g = 0;
                fast[0] += (p - fast[0]) * (p > fast[0] ? quick : drop), slow[0] += (p - slow[0]) * (p > slow[0] ? calm : drop);
                fast[1] += (p - fast[1]) * (p > fast[1] ? quick : drop), slow[1] += (p - slow[1]) * (p > slow[1] ? quick : hang);
                g += val[S_snap] * std::fmin(14.f, std::fmax(0.f, 20 * std::log10((fast[0] + 1e-6f) / (slow[0] + 1e-6f))));
                g += val[S_tail] * std::fmin(14.f, std::fmax(0.f, 20 * std::log10((slow[1] + 1e-6f) / (fast[1] + 1e-6f))));
                x[0] *= db(g), x[1] *= db(g);
            }
            if (tuned) {  // two heads over what just came in, faster or slower than it, one fading as the other jumps
                grain += slide, grain -= std::floor(grain);
                float other = grain + .5f - (grain >= .5f), long_ = val[S_grain] * rate, w = .5f - .5f * std::cos(TAU * grain);
                for (int c = 0; c < 2; c++) line[c].put(x[c]), x[c] = line[c].get(2 + grain * long_) * w + line[c].get(2 + other * long_) * (1 - w);
            }
            if (moved) {
                wave += val[S_shift] / rate, wave -= std::floor(wave);
                float co = std::cos(TAU * (float)wave), si = std::sin(TAU * (float)wave), a, b;
                for (int c = 0; c < 2; c++) turned[c](x[c], a, b), x[c] = mix(x[c], mix(a * co + b * si, x[c] * co, val[S_ring]), val[S_blend]);
            }
            if (squeeze) {
                float p = std::fmax(std::fabs(x[0]), std::fabs(x[1]));
                env += (p - env) * (p > env ? att : rel);
                float over = 20 * std::log10(env + 1e-6f) - thr, cut = 0;
                if (knee > .1f && std::fabs(over) < knee / 2) cut = (over + knee / 2) * (over + knee / 2) / (2 * knee) * slope;
                else if (over > 0) cut = over * slope;
                float g = db(-cut);
                x[0] *= g, x[1] *= g, low = cut;
            }
            float u = g_up(up);
            for (float& s : x) {
                s *= u;
                if (clip < .999f && std::fabs(s) > clip) s = std::copysign(clip + (1 - clip) * std::tanh((std::fabs(s) - clip) / (1 - clip)), s);
            }
            if (val[S_top] < 11.9f) {
                float p = std::fmax(std::fabs(x[0]), std::fabs(x[1])), want = p > top ? top / p : 1;
                gr = want < gr ? want : gr + (1 - gr) * let, gr = std::fmin(gr, want);
                x[0] *= gr, x[1] *= gr;
            }
            if (crossed) { float a = x[0], b = x[1]; x[0] = a * val[S_ll] + b * val[S_rl], x[1] = b * val[S_rr] + a * val[S_lr]; }
            if (late) {
                for (int c = 0; c < 2; c++) side[c].put(x[c]);
                int c = val[S_late] > 0;
                x[c] = side[c].get(1 + std::fabs(val[S_late]) * rate);
            }
            if (gated || open < .999f) {
                float want = 1;
                if (gated) {
                    double b = (t.beat + i * t.tempo / 60 / rate) / val[S_step];
                    float at = (float)(b - std::floor(b)), d = std::fmax(.01f, val[S_duty]);
                    want = val[S_bend] < .5f ? at < d : val[S_bend] < 1.5f ? std::fmin(1.f, at / d) : val[S_bend] < 2.5f ? 1 - at : .5f + .5f * std::cos(TAU * at);
                    want = mix(1, want, val[S_gate]);
                }
                open += (want - open) * ease, x[0] *= open, x[1] *= open;
            }
            float mid = (x[0] + x[1]) * .5f, side = (x[0] - x[1]) * .5f * g_wide(val[S_wide]), p = g_pan(val[S_pan]), g = g_out(end);
            l = mix(l, (mid + side) * std::fmin(1, 1 - p) * g, m), r = mix(r, (mid - side) * std::fmin(1, 1 + p) * g, m);
            out[0][i] = std::isfinite(l) ? l : 0, out[1][i] = std::isfinite(r) ? r : 0;
        }
        extra[0] = low, extra[1] = gr;
    }
};
}  // namespace

Engine* make_stand() { return new Stand(what()); }
std::string about_stand() {  // its knobs as JSON: [id, kind, lowest, highest, where it starts]
    static const char* kinds[] = {"lin", "exp", "cube", "int", "list", "db"};
    std::string o = "[";
    char s[160];
    for (const Param& p : knobs()) snprintf(s, sizeof s, "%s[\"%s\",\"%s\",%g,%g,%g]", o.size() > 1 ? "," : "", p.id, kinds[p.kind], p.lo, p.hi, p.norm(p.def)), o += s;
    return o + "]";
}
