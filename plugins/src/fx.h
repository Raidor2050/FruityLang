// What every effect is made of: its knobs, and one sample at a time.
#pragma once
#include "dsp.h"
#include "engine.h"

namespace {

struct Fx : Engine {
    using Engine::Engine;
    double sr = 44100, free_beat = 0;
    float rate = 44100;
    std::vector<float> val;
    void prepare(double r) override {
        if (r != sr || val.empty()) sr = r, rate = (float)r, val.assign(count, 0), look(), setup();
        look();
    }
    void reset() override {}
    virtual void setup() = 0;
    void look() { for (int i = 1; i < count; i++) val[i] = (*def.params)[i].value(knob(i)); }
    float x(int i) const { return val[i]; }
    int pick(int i) const { return (int)val[i]; }
    virtual void one(float& l, float& r, const Timing& t, double beat) = 0;  // one sample
    virtual void block(int, const Timing&) {}                                // before a run of samples
    void run(const float* const* in, float** out, int n, const Timing& t) override {
        look();
        double per = t.tempo / 60 / sr;
        if (t.playing) free_beat = t.beat;
        for (int at = 0; at < n; at += 32) {
            int m = std::min(32, n - at);
            block(m, t);
            for (int i = at; i < at + m; i++) {
                float l = sane(in[0][i]), r = sane(in[1][i]);
                one(l, r, t, free_beat), free_beat += per;
                out[0][i] = std::isfinite(l) ? l : 0, out[1][i] = std::isfinite(r) ? r : 0;
            }
        }
        beat = (float)free_beat;
        show(out[0], out[1], n);
    }
};

}  // namespace
