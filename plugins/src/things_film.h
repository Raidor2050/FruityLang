// Sounds for the screen: 1 Braam … 17 Trailer kit, by their place in FILM (defs.h).
// Each is a recipe of a few layers: moving tones, moving air, sheets of metal (body.h) and a brass section played far
// too loud (things_stage.h). What rises or falls lasts as many bars as asked, so it lands on the beat.
#pragma once
#include "things_stage.h"

struct FilmThing {
    enum Shape : uint8_t { HIT, RISE, SINK, BELL, HOLD };  // struck; growing to its end; dying to its end; passing by; for as long as the key is down
    enum Wave : uint8_t { SINE, SAW, LOW, BAND, HIGH };    // two tones, three kinds of air
    struct Layer {
        Wave w = SINE;
        Shape s = HIT;
        float a = 0, f0 = 100, f1 = 100, bend = .05f;  // from f0 to f1: hits get there with this time constant, the rest over their whole length
        float up = .001f, t60 = .5f, q = .8f, drive = 0, pan0 = 0, pan1 = 0, at = 0, beat0 = 0, beat1 = 0, curve = 2;  // at: how late; beat: a tremble, in Hz
        float t = 0, p = 0, p2 = 0, p3 = 0, bp = 0, e = 1;
        Svf v;
    };
    static constexpr int MOST = 18;
    Layer lay[MOST];
    int many = 0, which = 0, count = 0;
    float rate = 48000, hz = 65, note = 36, vel = 1, tone = .5f, weight = .5f, grit = .3f, span = 2, t = 0, gone = 0, rel = 1, wet[2]{}, lfo = 0, slide = 0;
    long long last = -1;
    double born = 0;
    float every = 0;
    bool over = true, off = false, sung = false, metal = false;
    StageThing brass;
    Body sheet;
    Drive dirt;
    Svf open[2], lift, floor_;
    float shep = 0, sp[9][2]{};
    Noise rnd;
    float from(float a, float b) { return a + (b - a) * rnd.up(); }

    Layer& add(Wave w, Shape s, float a, float f0, float f1, float bend, float up, float t60, float q = .8f) {
        Layer& o = lay[many < MOST ? many++ : MOST - 1];
        o = {}, o.w = w, o.s = s, o.a = a, o.f0 = f0, o.f1 = f1, o.bend = bend, o.up = up, o.t60 = t60, o.q = q;
        o.p = w == SAW ? rnd.up() : 0, o.p2 = rnd.up(), o.p3 = rnd.up();
        return o;
    }
    void plate(int n, float lo, float hi, float a, float life, float wide, float hard) {
        metal = true;
        for (int i = 0; i < n; i++) {
            float f = lo * std::pow(hi / lo, (i + rnd.up()) / n), tilt = std::pow(f / lo, (hard - 1) * .55f);
            sheet.add(f, a * from(.3f, 1) * tilt / std::sqrt((float)n) * 2, life * from(.4f, 1) * std::pow(lo / f, .3f), rnd() * wide);
        }
    }
    void drum(float at, float big, float hit, float pan, float wide) {  // one player with two heavy sticks
        float f = 62 * big * from(.96f, 1.04f), v = hit * from(.85f, 1);
        auto& a = add(SINE, HIT, .95f * v, f * 2.1f, f, .028f, .0012f, 1.1f / big); a.at = at, a.pan0 = a.pan1 = pan, a.drive = .35f;
        auto& b = add(SINE, HIT, .34f * v, f * 2.5f, f * 1.62f, .03f, .0012f, .45f / big); b.at = at, b.pan0 = b.pan1 = pan;
        auto& c = add(BAND, HIT, .75f * v * (.35f + tone), 1500 * wide, 420 * wide, .02f, .0004f, .055f, .7f); c.at = at, c.pan0 = c.pan1 = pan;
    }

    /** which: its place in FILM. secs: how long it takes, for what rises, falls or passes. beat: the song's own. */
    void start(int w, float key, float v, float to, float we, float gr, float secs, float sr, uint32_t seed, double beat) {
        which = w, note = key, vel = v, tone = to, weight = we, grit = gr, span = std::fmax(secs, .05f), rate = sr, rnd.s = seed | 1;
        hz = key_hz(key), t = gone = 0, rel = 1, off = false, over = false, count = 0, born = beat, last = -1, shep = 0;
        for (auto& p : sp) for (float& x : p) x = rnd.up();
        dirt.rate(sr);
        for (auto& o : open) o = {};
        lift = {}, floor_ = {};
        again();
    }
    void again() {  // from the top: once for most, on every beat for a clock
        const float v = mix(.45f, 1, vel), far = clamp(std::pow(hz / 130.8f, .35f), .6f, 2), hard = clamp(tone * .75f + vel * .4f, .05f, 1), low = .35f + weight * 1.1f;
        many = 0, every = 0, sung = false, metal = false;
        sheet.rate = rate, sheet.n = 0, sheet.noise.s = rnd.bits() | 1, sheet.soft_in = 0, sheet.soft_k = 1, sheet.bark = 0, sheet.drop = 0, sheet.knock = 0;
        std::memset(sheet.l, 0, sizeof sheet.l), std::memset(sheet.r, 0, sizeof sheet.r);
        int k = which;
        const bool in_kit = k == 17;
        if (in_kit) {  // twelve of them, one a key
            static const int keys[12] = {3, 4, 100, 5, 101, 102, 103, 11, 8, 7, 6, 104};
            k = keys[(int)note % 12];
        }
        const float f = in_kit ? 65.4f : hz, r = in_kit ? 1 : far;
        switch (k) {
            case 1: case 2: {  // a braam: low brass, an octave of saws and the floor under them
                sung = true;
                brass.start(k == 1 ? 21 : 20, StageThing::LONG, note, 1, clamp(tone * .8f + .35f, 0, 1), .8f, .85f, .5f, .1f, rate, rnd.bits());
                for (int i = 0; i < 3; i++) { auto& o = add(SAW, HOLD, .16f, f * (i == 2 && k == 1 ? 2 : 1) * semis((i - 1) * .11f), f * (i == 2 && k == 1 ? 2 : 1) * semis((i - 1) * .11f), 1, .012f, 1); o.pan0 = o.pan1 = (i - 1) * .8f; }
                float s = f; while (s > 62) s *= .5f;
                add(SINE, HOLD, .62f * low, s, s, 1, .02f, 1).drive = .5f;
                if (k == 2) add(SAW, HOLD, .3f, f * .5f, f * .5f, 1, .02f, 1);
                add(SINE, HIT, .7f * low, 150, 42, .05f, .001f, 1.1f), add(BAND, HIT, .5f * hard, 2400, 500, .05f, .001f, .35f, .6f);
                break;
            }
            case 3: {  // the impact every trailer ends on
                add(SINE, HIT, 1.25f * low, 165 * r, 33 * r, .075f, .0008f, 2.6f).drive = .6f, add(SINE, HIT, .55f * low, 62 * r, 27 * r, .5f, .01f, 4.5f);
                add(LOW, HIT, 1.1f, 3200, 130, .05f, .0005f, .9f, .7f), add(BAND, HIT, .9f * hard, 5200, 1300, .02f, .0003f, .12f, .6f);
                auto& a = add(BAND, HIT, .30f * hard, 1700, 380, .8f, .03f, 2.8f, .6f); a.beat0 = 17, a.beat1 = 3, a.pan0 = -.7f, a.pan1 = .5f;
                auto& b = add(HIGH, HIT, .10f * hard, 5200, 3000, .7f, .02f, 1.8f, .6f); b.beat0 = 13, b.beat1 = 5, b.pan0 = .8f, b.pan1 = -.4f;
                plate(22, 95 * r, 2600, .22f * hard, 3.2f, .8f, hard);
                break;
            }
            case 4: drum(0, r, 1, 0, 1), drum(.004f, r * 1.03f, .5f, -.4f, 1.2f), add(LOW, HIT, .35f * low, 260, 90, .03f, .001f, .5f); break;
            case 5: {  // five drummers and the hall floor
                static const float side[5] = {-.75f, .7f, -.3f, .35f, 0};
                for (int i = 0; i < 5; i++) drum(from(0, .022f), r * from(.86f, 1.22f), .62f, side[i], from(.8f, 1.3f));
                add(SINE, HIT, .8f * low, 88 * r, 41 * r, .05f, .002f, 1.6f).drive = .4f, add(LOW, HIT, .6f * low, 520, 95, .05f, .002f, 1.1f);
                break;
            }
            case 6:  // a girder, dropped
                plate(48, 74 * r, 8200, 1.5f, 5.5f, .9f, hard), sheet.soft_k = 1;
                add(SINE, HIT, .7f * low, 140 * r, 46 * r, .03f, .0008f, .9f), add(BAND, HIT, 1.0f * hard, 4200, 2100, .02f, .0003f, .10f, .7f);
                break;
            case 7: {  // rises over its whole length, then stops dead
                for (int i = 0; i < 3; i++) { auto& o = add(SAW, RISE, .17f, f * semis((i - 1) * .16f), f * 4 * semis((i - 1) * .10f), 1, .01f, 1); o.pan0 = 0, o.pan1 = (i - 1) * .9f, o.curve = 1.5f; }
                auto& a = add(BAND, RISE, .85f, 260, 7800, 1, .01f, 1, 1.1f); a.curve = 2.2f; auto& b = add(HIGH, RISE, .28f * (.4f + tone), 3000, 9000, 1, .01f, 1, .7f); b.curve = 3;
                auto& c = add(SINE, RISE, .32f * low, f * .5f, f * 2, 1, .01f, 1); c.drive = .5f, c.beat0 = 3, c.beat1 = 16, c.curve = 1.2f; a.beat0 = 2, a.beat1 = 14;
                break;
            }
            case 8: {
                for (int i = 0; i < 3; i++) { auto& o = add(SAW, SINK, .15f, f * 4 * semis((i - 1) * .12f), f * .5f * semis((i - 1) * .2f), 1, .004f, 1); o.pan0 = (i - 1) * .9f, o.curve = 1.3f; }
                add(BAND, SINK, .7f, 7200, 160, 1, .002f, 1, .9f).curve = 1.6f, add(SINE, SINK, .8f * low, 130, 28, 1, .004f, 1).drive = .5f;
                break;
            }
            case 9: {  // something large goes past
                float s = in_kit ? .7f : span, d = rnd() > 0 ? 1.f : -1.f;
                span = s;
                auto& a = add(BAND, BELL, 1.7f, 380 * r, 2100 * r, 1, .01f, 1, 1.0f); a.pan0 = -d, a.pan1 = d; auto& b = add(LOW, BELL, 1.1f * low, 130, 420, 1, .01f, 1, 1.2f); b.pan0 = -d * .6f, b.pan1 = d * .6f;
                auto& c = add(HIGH, BELL, .22f * (.3f + tone), 3800, 7200, 1, .01f, 1); c.pan0 = -d, c.pan1 = d, c.curve = 3;
                break;
            }
            case 10: {  // the tail of a hit, backwards
                if (in_kit) span = 1;
                add(SINE, RISE, .5f * low, 40 * r, 58 * r, 1, .01f, 1).curve = 3, add(BAND, RISE, .75f, 900, 3600, 1, .01f, 1, .6f).curve = 4;
                auto& a = add(HIGH, RISE, .34f * (.4f + tone), 4200, 6200, 1, .01f, 1); a.curve = 5;
                for (int i = 0; i < 4; i++) { auto& o = add(SINE, RISE, .11f, f * (1 + i) * 2.02f, f * (1 + i) * 2, 1, .01f, 1); o.curve = 3.5f, o.pan0 = o.pan1 = (i - 1.5f) * .5f; }
                break;
            }
            case 11: break;  // always climbing, never there: see run
            case 12: {  // a clock, on the song's eighths
                every = .5f; float up = count & 1 ? 1.f : .84f;
                for (float q : {1.f, 1.52f, 2.31f, 3.9f}) sheet.add(1750 * r * q * up, .5f / q * v, .05f, 0);
                metal = true; add(BAND, HIT, 1.1f * v, 4300 * up, 3600 * up, .01f, .0002f, .022f, 1.6f), add(SINE, HIT, .3f * low, 240 * up, 180 * up, .01f, .0005f, .05f);
                break;
            }
            case 13: {  // a heart, once every two beats
                every = 2;
                for (int i = 0; i < 2; i++) { auto& o = add(SINE, HIT, (i ? .75f : 1.05f) * low * 1.2f, (i ? 88 : 74) * r, (i ? 50 : 41) * r, .03f, .006f, i ? .22f : .30f); o.at = i * .27f, o.drive = .5f; auto& b = add(LOW, HIT, .45f, 340, 110, .03f, .004f, .12f); b.at = i * .27f; }
                break;
            }
            case 14: {  // a machine the size of a house, thinking
                every = .75f;
                plate(14, from(110, 340) * r, 5200, .55f * from(.5f, 1), from(.12f, .9f), .9f, hard);
                float a = from(90, 420) * r, b = a * semis(from(-14, 14)); auto& o = add(SAW, HIT, .30f, a, b, from(.05f, .25f), .012f, from(.3f, .8f)); o.pan0 = o.pan1 = rnd() * .8f, o.beat0 = from(18, 46), o.beat1 = from(8, 60), o.drive = .6f;
                add(BAND, HIT, .5f * hard, from(900, 5200), from(300, 1500), .06f, .004f, from(.08f, .5f), 2.4f).pan0 = rnd(), add(SINE, HIT, .55f * low, 95, 44, .03f, .001f, .35f).drive = .5f;
                break;
            }
            case 15: {  // everything switches on
                for (int i = 0; i < 3; i++) { auto& o = add(SAW, RISE, .17f, f * .25f * semis((i - 1) * .3f), f * 2 * semis((i - 1) * .1f), 1, .01f, 1); o.pan0 = o.pan1 = (i - 1) * .7f, o.curve = .8f, o.drive = .4f, o.beat0 = 6, o.beat1 = 48; }
                add(SINE, RISE, .55f * low, 30, 72, 1, .01f, 1).drive = .6f, add(BAND, RISE, .4f, 200, 4200, 1, .01f, 1, 3).curve = 1.4f;
                plate(10, 180 * r, 4200, .35f, .5f, .8f, hard);
                break;
            }
            case 16: {  // the room before anything happens
                for (int i = 0; i < 4; i++) { float q = i == 0 ? 1 : i == 1 ? 1.004f : i == 2 ? .5f : 1.498f; auto& o = add(SAW, HOLD, i == 3 ? .06f : .13f, f * q, f * q, 1, 1.2f, 1); o.pan0 = o.pan1 = (i - 1.5f) * .55f, o.beat0 = o.beat1 = .07f + .05f * i; }
                float s = f; while (s > 62) s *= .5f;
                add(SINE, HOLD, .6f * low, s, s, 1, .9f, 1).drive = .3f; auto& a = add(BAND, HOLD, .32f, 320, 320, 1, 1.8f, 1, 2.2f); a.beat0 = a.beat1 = .11f;
                break;
            }
            case 100: add(SINE, HIT, 1.3f * low, 190, 31, .32f, .002f, 2.4f).drive = .7f; break;                                                                                      // sub drop
            case 101: for (int i = 0; i < 5; i++) { auto& o = add(BAND, HIT, .8f * v, from(1100, 2300), from(900, 1500), .02f, .0005f, .10f, 1.2f); o.at = from(0, .03f), o.pan0 = o.pan1 = rnd() * .8f; } add(BAND, HIT, .3f, 1500, 1200, .1f, .01f, .5f, .8f); break;  // a room of hands
            case 102: drum(0, 1.75f, .9f, -.1f, 1.5f); break;                                                                                                                          // a high taiko
            case 103: plate(40, 380, 11500, 1.0f, 4, .95f, 1), add(HIGH, HIT, .5f * v, 5200, 4200, .3f, .002f, 2.2f); break;                                                         // a crash
            case 104: for (float q : {1.f, 1.52f, 2.31f}) sheet.add(1900 * q, .5f / q, .05f, 0); metal = true, add(BAND, HIT, 1.0f, 4600, 3900, .01f, .0002f, .02f, 1.6f); break;    // one tick
        }
        sheet.tune(1);
        if (in_kit) every = 0;
        count++;
    }
    void run(float* l, float* r, int n, float ratio, bool held, double beat, float tempo) {
        if (over) return;
        const float dt = n / rate, v = mix(.45f, 1, vel);
        if (!held && !off) off = true, gone = 0;
        if (every > 0) {
            long long now = (long long)std::floor(beat / every + 1e-6);
            if (last < 0) last = now;
            if (now != last && held) last = now, again();
        }
        bool any = every > 0 && held;
        float L[64]{}, R[64]{};
        if (sung) {
            const float roar = std::exp(-t / .5f);
            brass.run(L, R, n, ratio, held);
            for (int i = 0; i < n; i++) L[i] *= 1.25f, R[i] *= 1.25f;
            any |= !brass.done();
            // the bell of every horn turns towards you, then slowly away
            float want = (900 + 7800 * tone) * (.35f + .65f * (1 - std::exp(-t / .07f))) * (.55f + .6f * roar) ;
            for (int c = 0; c < 2; c++) open[c].set(want, .8f, rate);
        }
        if (which == 11) any |= climbing(L, R, n, ratio, held);
        for (int i = 0; i < many; i++) any |= layer(lay[i], L, R, n, ratio, held);
        if (metal) {
            float a[2][64]{};
            sheet.run(a[0], a[1], n, 1, 1);
            for (int i = 0; i < n; i++) L[i] += a[0][i], R[i] += a[1][i];
            any |= sheet.left() > 2e-5f;
        }
        const float dirty = grit * grit * .8f;
        for (int i = 0; i < n; i++) {
            float a = L[i], b = R[i];
            if (sung) a = open[0](a).low, b = open[1](b).low;
            if (dirty > .001f) {
                float x = a * 1.2f, y = b * 1.2f;
                dirt.run(x, y, which == 14 ? 3 : 1, dirty);
                a = mix(a, x, .85f), b = mix(b, y, .85f);
            }
            l[i] += a * v, r[i] += b * v;
        }
        t += dt, gone += dt;
        (void)tempo;
        if (!any) over = true;
    }
    bool layer(Layer& o, float* l, float* r, int n, float ratio, bool held) {
        const float dt = n / rate;
        if (o.at > 0) { o.at -= dt; return true; }
        float u = o.s == HIT ? 1 - std::exp(-o.t / o.bend) : clamp(o.t / span, 0, 1), a;
        switch (o.s) {
            case HIT: a = std::fmin(1, (o.t + dt) / o.up) * std::exp(-6.9f * o.t / (o.t60 * (which == 17 ? .8f : 1))); break;
            case RISE: a = o.t >= span ? 0 : .02f + .98f * std::pow(u, o.curve); break;
            case SINK: a = o.t >= span ? 0 : std::pow(1 - u, o.curve) * std::fmin(1, (o.t + dt) / o.up); break;
            case BELL: { float w = std::sin(PI * std::pow(u, .8f)); a = o.t >= span ? 0 : std::pow(std::fmax(0, w), o.curve + 1); break; }
            default: a = 1 - std::exp(-(o.t + dt) / o.up); if (off) a *= std::exp(-gone / .5f); break;
        }
        const float air = o.w >= LOW ? mix(.55f, 1.6f, tone) : 1, at = o.s == BELL ? std::sin(PI * u) : u;
        float f = (o.w >= LOW ? 1 : ratio) * air * o.f0 * std::pow(o.f1 / o.f0, at);
        if (o.beat0 > 0) {
            o.bp += mix(o.beat0, o.beat1, u) * dt, o.bp -= (int)o.bp;
            a *= .45f + .55f * (.5f + .5f * std::sin(TAU * o.bp));
        }
        a *= o.a;
        float pan = mix(o.pan0, o.pan1, u), gl = std::sqrt(.5f * (1 - pan)) * 1.414f, gr = std::sqrt(.5f * (1 + pan)) * 1.414f, st = std::fmin(.45f, f / rate), e = o.e, de = (a - e) / n;
        if (o.t <= 0) e = o.s == HIT ? a : 0, de = (a - e) / n;
        if (o.w == SINE) {
            float g = 1 + (o.drive + grit * .6f) * 3, k = 1 / soft(g);
            for (int i = 0; i < n; i++) { o.p += st, o.p -= (int)o.p; float x = soft(std::sin(TAU * o.p) * g) * k * (e += de); l[i] += x * gl, r[i] += x * gr; }
        } else if (o.w == SAW) {
            o.v.set(std::fmin(rate * .4f, std::fmax(f * 1.5f, (500 + 9000 * tone * tone) * (o.s == RISE ? .15f + .85f * u : o.s == SINK ? 1.05f - .9f * u : 1))), .7f, rate);
            for (int i = 0; i < n; i++) {
                o.p += st, o.p -= (int)o.p;
                float x = std::fmax(0.f, 1 - o.p / st), y = std::fmax(0.f, 1 - (1 - o.p) / st), s = o.p + o.p - 1 + x * x - y * y;
                if (o.drive > 0) s = soft(s * (1 + o.drive * 4)) * .8f;
                s = o.v(s).low * (e += de), l[i] += s * gl, r[i] += s * gr;
            }
        } else {
            o.v.set(std::fmin(f, 16000), o.q, rate);
            for (int i = 0; i < n; i++) { auto q = o.v(rnd()); float s = (o.w == LOW ? q.low : o.w == BAND ? q.band * 1.3f : q.high) * (e += de); l[i] += s * gl, r[i] += s * gr; }
        }
        o.e = a, o.t += dt;
        return o.s == HIT ? o.t < o.up || a > 2e-5f : o.s == HOLD ? held || a > 2e-5f : o.t < span;
    }
    bool climbing(float* l, float* r, int n, float ratio, bool held) {  // each octave fades in at the bottom as another leaves at the top
        const float dt = n / rate, up = 1 - std::exp(-t / .6f), a = up * (off ? std::exp(-gone / .25f) : 1), base = hz * .5f * ratio;
        shep += dt / span, shep -= (int)shep;
        for (int k = 0; k < 9; k++) {
            float place = (k + shep) / 9, w = std::sin(PI * place), f = base * std::exp2(place * 9 - 1.5f), g = a * w * w * .20f * mix(1, .5f + 1.2f * place, tone);
            if (f > rate * .4f) continue;
            if (k == 0 && shep < dt / span * 1.5f) for (int j = 8; j > 0; j--) sp[j][0] = sp[j - 1][0], sp[j][1] = sp[j - 1][1];
            float st = f / rate, su = st * 1.4983f, pan = (k & 1 ? .5f : -.5f);
            for (int i = 0; i < n; i++) {
                sp[k][0] += st, sp[k][0] -= (int)sp[k][0], sp[k][1] += su, sp[k][1] -= (int)sp[k][1];
                float x = soft((std::sin(TAU * sp[k][0]) + .45f * std::sin(TAU * sp[k][1])) * (1.2f + 1.6f * tone)) * g;
                l[i] += x * (1 - pan), r[i] += x * (1 + pan);
            }
        }
        return held || a > 1e-4f;
    }
    bool done() const { return over; }
};
