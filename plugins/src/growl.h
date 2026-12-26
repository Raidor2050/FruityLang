// What makes a bass talk: a mouth of three rings that opens and shuts, dirt in front of it and dirt behind it.
// And the two players that turn one held key into a part: rolling notes, and a wobble that changes speed as it goes.
#pragma once
#include "dsp.h"

struct GrowlKind {
    float mouth[4][3];   // from shut to wide open: where the three rings are
    float q, dry;        // how sharply they ring, and how much goes past them
    int first, then;     // the kind of dirt before and after (shape() in dsp.h)
    float in, out, pipe; // how much of each, and of a short pipe behind it
};
inline const GrowlKind& growl_kind(int i) {
    static const GrowlKind all[] = {
        {{{300, 870, 2240}, {500, 900, 2400}, {730, 1090, 2440}, {660, 1720, 2410}}, 6, .16f, 0, 0, 3, 2.6f, 0},            // Talk
        {{{470, 800, 2500}, {700, 1200, 2600}, {530, 1840, 2480}, {290, 2300, 3000}}, 7, .12f, 1, 0, 4, 3, 0},              // Yoi
        {{{700, 1150, 2600}, {850, 1650, 2700}, {900, 1900, 3200}, {950, 2300, 3600}}, 5, .16f, 0, 2, 5, 2.4f, 0},          // Yell
        {{{900, 1800, 3400}, {1200, 2400, 4200}, {1600, 3100, 5200}, {2100, 4000, 6500}}, 7, .10f, 3, 0, 4, 4, 0},          // Scream
        {{{250, 600, 1800}, {700, 1000, 2000}, {300, 1500, 2600}, {800, 2200, 3100}}, 8, .14f, 0, 3, 4, 1.6f, 0},           // Chew
        {{{220, 480, 1100}, {380, 700, 1500}, {520, 900, 2100}, {640, 1300, 2500}}, 6, .20f, 4, 0, 2, 3, .35f},             // Gargle
        {{{160, 420, 900}, {260, 560, 1200}, {400, 800, 1700}, {600, 1000, 2300}}, 5, .24f, 1, 1, 3, 3, 0},                 // Throat
        {{{400, 800, 1600}, {600, 1200, 2400}, {800, 1600, 3200}, {1000, 2000, 4000}}, 9, .10f, 2, 2, 3, 2, .6f},           // Robot
        {{{120, 1400, 3000}, {200, 1900, 3600}, {350, 2600, 4400}, {500, 3300, 5600}}, 6, .18f, 3, 2, 3, 3, .8f},           // Machine
        {{{300, 1200, 4800}, {600, 2400, 6400}, {1200, 4200, 8000}, {2400, 6400, 10000}}, 12, .05f, 0, 3, 4, 2.2f, 0},      // Zap
        {{{520, 1370, 2730}, {610, 1810, 3390}, {790, 2150, 4110}, {930, 2690, 5230}}, 14, .08f, 5, 0, 3, 3, .7f},          // Metal
        {{{350, 1000, 2600}, {500, 1500, 3100}, {800, 2100, 3800}, {1300, 2900, 5000}}, 3, .34f, 4, 4, 4, 3, 0},            // Tear
    };
    return all[i < 0 ? 0 : i > 11 ? 11 : i];
}

struct Growl {
    Halfband h[2];
    Svf ring[3], top, side;
    Line pipe, wide;
    OnePole dc;
    float at = 0, w = 0, way = 0;
    void size(float rate) { pipe.size((int)(rate * .012f)), wide.size((int)(rate * .02f)); }
    void clear() { h[0] = {}, h[1] = {}, ring[0] = ring[1] = ring[2] = top = side = {}, dc = {}, pipe.clear(), wide.clear(), at = -1; }
    /** l and r in place. open: how wide the mouth is, bite: how dirty, both 0..1. */
    void run(float* l, float* r, int n, int kind, float open, float bite, float apart, float hz, float rate) {
        const GrowlKind& k = growl_kind(kind);
        open = clamp(open, 0, 1);
        at = at < 0 ? open : at + (open - at) * .45f;
        float m = at * 2.999f, f = m - (int)m;
        int a = (int)m;
        for (int i = 0; i < 3; i++) ring[i].set(mix(k.mouth[a][i], k.mouth[a + 1][i], f), k.q * (i ? 1.15f : .8f), rate);
        top.set(9500 + 5500 * bite, .6f, rate), side.set(520, .7f, rate), dc.low(18, rate);
        const float g1 = 1 + k.in * bite * bite * 5, g2 = 1 + k.out * bite * 2.4f, k1 = 1 / (k.q * .8f), k2 = 1 / (k.q * 1.15f), after = 1 / std::pow(g2, .35f);
        const float back = std::fmin(rate / std::fmax(hz, 25) * mix(.5f, .08f, at), rate * .011f);
        w += (back - w) * .3f;
        for (int i = 0; i < n; i++) {
            float x = (l[i] + r[i]) * .5f, s = (l[i] - r[i]) * .5f;
            x = h[0].run(x, [&](float v) { return shape(k.first, v * g1); });
            float y = (ring[0](x).band * k1 * 1.5f + ring[1](x).band * k2 * 1.5f + ring[2](x).band * k2 * 1.1f) * 1.6f + x * k.dry;
            if (k.pipe > 0) { float d = pipe.get(std::fmax(2, w)); pipe.put(soft(y + d * k.pipe * .55f)), y += d * k.pipe; }
            y = h[1].run(y, [&](float v) { return shape(k.then, v * g2); }) * after;
            y = top(dc.hp(y)).low;
            // what is high is sent round the head, what is low stays in the middle
            float u = side(y).high;
            wide.put(u), way += .23f / rate, way -= (int)way;
            u = wide.get(rate * (.0065f + .0016f * std::sin(TAU * way))) * apart * .75f + s * .4f * (1 - bite * .5f);
            l[i] = y + u, r[i] = y - u;
        }
    }
};

/** A wobble that changes speed: how many turns fall in each stretch of a bar (or two). Lengths in sixteenths. */
struct Wobble { int many; float len[12], turns[12]; };
inline const Wobble& wobble(int i) {  // WOBBLES after "Steady"
    static const Wobble all[] = {
        {4, {4, 4, 4, 4}, {1, 2, 4, 8}},                                     // Speeding up
        {4, {4, 4, 4, 4}, {8, 4, 2, 1}},                                     // Slowing down
        {4, {4, 4, 4, 4}, {3, 3, 4, 6}},                                     // Trips and rolls
        {8, {2, 1, 1, 2, 1, 1, 4, 4}, {1, 1, 1, 1, 1, 1, 6, 1}},             // Stutter
        {2, {8, 8}, {2, 6}},                                                 // Half and half
        {12, {2, 1, 1, 2, 1, 1, 2, 1, 1, 2, 1, 1}, {1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1}},  // Gallop
        {6, {8, 8, 4, 4, 4, 4}, {1, 4, 1, 1, 3, 8}},                         // Call and answer
        {2, {12, 4}, {3, 8}},                                                // Machine gun
        {6, {3, 3, 2, 3, 3, 2}, {1, 1, 1, 1, 1, 1}},                         // Lopsided
        {7, {6, 2, 4, 4, 6, 6, 4}, {1, 2, 3, 1, 2, 1, 6}},                   // Conversation
        {5, {16, 4, 4, 4, 4}, {4, 3, 4, 6, 8}},                              // Fill at the end
    };
    return all[i < 0 ? 0 : i > 10 ? 10 : i];
}
/** Where the wobble is on this beat: phase 0..1, and which stretch, so each can be said differently. */
inline float wobbling(int kind, double beat, int& stretch) {
    const Wobble& w = wobble(kind);
    float all = 0;
    for (int i = 0; i < w.many; i++) all += w.len[i];
    double at = std::fmod(beat * 4, (double)all);
    if (at < 0) at += all;
    int i = 0;
    for (; i < w.many - 1 && at >= w.len[i]; i++) at -= w.len[i];
    float p = (float)at / w.len[i] * w.turns[i];
    stretch = i;
    return p - (int)p;
}

/** One held key, played over and over: 1..9 how hard, a dot rests. `each`: how long a step is, in beats. */
struct RollKind { const char* steps; float each; };
inline const RollKind& roll_kind(int i) {  // ROLLS after "Off"
    static const RollKind all[] = {
        {".768", .25f},                 // After the kick
        {".97.", .25f},                 // Two behind
        {"9.78", .25f},                 // Gallop
        {"9676", .25f},                 // Straight sixteenths
        {"9797", .5f},                  // Straight eighths
        {"..9.", .25f},                 // Offbeat
        {".78", 1 / 3.f},               // Triplets
        {".768.768.768.798", .25f},     // Tumble
        {"9..8..7.9..8..79", .25f},     // Three and three
        {".76.876..76.8798", .25f},     // Warehouse
        {"9.687.689.687.98", .25f},     // Long road
        {"8787878798989899", .125f},    // Thirty-seconds
        {"9...7...9...7.68", .25f},     // Slow walk
    };
    return all[i < 0 ? 0 : i > 12 ? 12 : i];
}
