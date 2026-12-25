// 0 Tonewheel, 1 Reed piano, 2 Clav, 3 String machine, 4 Choir tape. See things.h.
// Tone moves the drawbars, the hammer, the pickups, the stops, the vowel. Ring is how long the reed and the
// string go on; for the organ it is how fast its speaker turns, for the strings and the tape how much they swim.
#pragma once
#include <xmmintrin.h>
#include "dsp.h"

struct KeysThing {
    static constexpr int MOST = 40, BUF = 2048;
    alignas(16) float re[MOST], im[MOST], c[MOST], s[MOST], l[MOST], r[MOST], g[MOST], to[MOST];
    float hz[MOST], fall[MOST], late[MOST], d[2][BUF];
    int n = 0, kind = 0, at = 0;
    float sr = 48000, bent = 1, t = 0, up = 1, f = 440, hard = 1, tone = .5f, ring = .5f, gain = 1, k_on = 1;
    float knock = 0, knock_k = 0, push = 0, x0 = 0, p[4], q[4], turn[2], speed[2], goal[2], tap[6], step_[4], wander = 0, aim = 0, left_ = 1;
    Svf bang, form[2][4], a[2], b[2];
    OnePole dc[2], air[2], tilt[2];
    Noise rnd;
    bool over = true, was = true;

    void add(float w, float amp, float t60, float x, float y, float ph = 0) {  // x and y: how much of it on each side (the organ: horn and drum)
        if (n >= MOST || w > sr * .45f || w > 15000 || std::fabs(amp) < 1e-5f) return;
        re[n] = std::cos(ph), im[n] = std::sin(ph), hz[n] = w, fall[n] = t60 > 0 ? std::exp(-6.9f / (t60 * sr)) : 1;
        l[n] = amp * x, r[n] = amp * y, g[n] = to[n] = 1, late[n] = 0, n++;
    }
    void tune(float ratio) {
        bent = ratio;
        for (int i = 0; i < n; i++) { float w = TAU * std::fmin(hz[i] * ratio, sr * .48f) / sr; c[i] = std::cos(w) * fall[i], s[i] = std::sin(w) * fall[i]; }
    }
    void pad() { while (n & 3) re[n] = im[n] = c[n] = s[n] = l[n] = r[n] = g[n] = to[n] = hz[n] = fall[n] = late[n] = 0, n++; }
    void bump(float at_hz, float wide, float amount, float q_ = 1.2f) { bang.clear(), bang.set(at_hz, q_, sr), knock = amount, knock_k = std::exp(-1 / (wide * sr)); }

    void start(int which, float note, float vel, float tone_, float ring_, float rate, uint32_t seed) {
        kind = which, sr = rate, n = 0, t = 0, up = 1, bent = -1, tone = clamp(tone_, 0, 1), ring = clamp(ring_, 0, 1), over = false, was = true, left_ = 1;
        rnd.s = seed * 2654435761u | 1, rnd(), rnd(), f = key_hz(note), hard = clamp(vel, .02f, 1), knock = push = x0 = wander = aim = 0, at = 0, k_on = 1;
        std::memset(d, 0, sizeof d);
        for (auto& x : form) for (auto& y : x) y.clear();
        for (int i = 0; i < 2; i++) a[i].clear(), b[i].clear(), dc[i].z = air[i].z = tilt[i].z = 0;
        switch (which) {
            case 0: wheel_on(); break;
            case 1: reed_on(note); break;
            case 2: clav_on(note); break;
            case 3: strings_on(); break;
            default: tape_on(); break;
        }
        pad(), tune(1);
    }
    bool done() const { return over; }

    // ── tonewheels: nine drawbars, a fading percussion, and the speaker that turns ──
    void wheel_on() {
        static const float pipe[9] = {.5f, 1.4983f, 1, 2, 2.9966f, 4, 5.0397f, 5.9932f, 8};
        static const float set[5][9] = {{7, 2, 8, 2, 0, 0, 0, 0, 0}, {8, 8, 8, 0, 0, 0, 0, 0, 0}, {8, 8, 8, 6, 4, 2, 0, 0, 4}, {8, 6, 8, 8, 5, 6, 4, 4, 6}, {8, 8, 8, 8, 8, 8, 8, 8, 8}};
        float x = tone * 3.999f, sum = 0, amp[9];
        int j = (int)x;
        for (int i = 0; i < 9; i++) {  // each step of a drawbar is 3 dB
            float pull = mix(set[j][i], set[j + 1][i], x - j);
            amp[i] = pull < .05f ? 0 : db(-3 * (8 - pull)) * std::fmin(1, pull), sum += amp[i] * amp[i];
        }
        gain = .155f / std::pow(sum, .36f);
        auto pipes = [&](float w, float amp_, float t60) {
            while (w > 5925) w *= .5f;  // the top wheels are used twice
            while (w < 31) w *= 2;
            float horn = 1 / (1 + std::pow(800 / w, 3.f)), old = (float)n;
            add(w, amp_, t60, std::sqrt(horn), std::sqrt(1 - horn), rnd.up() * TAU);
            if (n > old) g[n - 1] = 0, late[n - 1] = .0045f * rnd.up() * (1.3f - .6f * hard);  // nine contacts, never quite together: that is the click
        };
        for (int i = 0; i < 9; i++) if (amp[i] > 0) pipes(f * pipe[i], amp[i], 0);
        pipes(f * 2.9966f, 1.1f * hard * hard * clamp(1.5f - tone * 1.6f, 0, 1), .62f);  // percussion, the harder the more
        for (float st : {-1.f, 1.f, 6.f}) pipes(f * 2 * semis(st), .006f, 0);             // the neighbours leak in
        k_on = 1 - std::exp(-1 / (.0005f * sr)), push = .5f + .9f * hard;
        bump(2600, .0018f, .10f * hard);
        float fast = clamp((ring - .35f) / .28f, 0, 1);
        fast = fast * fast * (3 - 2 * fast);
        goal[0] = .672f * std::pow(10.5f, fast), goal[1] = .60f * std::pow(9.92f, fast);  // horn and drum, turns a second
        speed[0] = mix(goal[0], .672f, .35f), speed[1] = mix(goal[1], .6f, .55f);
        turn[0] = .6f + .16f * rnd(), turn[1] = .1f + .16f * rnd();
        x0 = clamp(ring * 7, 0, 1);  // at the very bottom it stands still
        dc[0].low(18, sr), dc[1].low(18, sr), tilt[0].low(1500, sr), tilt[1].low(1500, sr), air[0].low(6800, sr), air[1].low(6800, sr);
    }
    // ── a steel reed, struck by a felt hammer, swinging into a charged plate ──
    void reed_on(float note) {
        float life = clamp(6.2f * std::exp2(-(note - 60) / 22), .5f, 15) * std::exp2((ring - .5f) * 3), high = clamp((note - 60) / 40, -1, 1);
        float felt = 380 + 3800 * hard * hard * (.4f + tone) + f;  // how short the hammer's touch is
        push = clamp((.12f + .80f * std::pow(hard, 1.4f) * (.45f + .75f * tone)) * (1 - .42f * std::fmax(0, high)) * (1 + .12f * rnd()), .06f, .86f);
        add(f, 1, life, 1, 1);
        float two = 6.9f + .5f * high, three = 19.2f + 1.5f * high;  // a bar held at one end with a weight of solder on the other
        add(f * two, .20f * hard / (1 + std::pow(f * two / felt, 2.f)), life * .085f + .02f, 1, .9f);
        add(f * three, .10f * hard / (1 + std::pow(f * three / felt, 2.f)), life * .025f + .01f, .9f, 1);
        push *= 1 - .16f * std::fmax(0, -high), gain = .118f / std::pow(push, .45f) * (1 + .35f * std::fmax(0, high));
        for (int i = 0; i < 2; i++) dc[i].low(clamp(f * .9f, 60, 900), sr), tilt[i].low(22, sr), b[i].set(2700 + 4600 * tone, .75f, sr), a[i].set(118, .8f, sr);
        bump(clamp(f * 2.2f, 260, 1500), .006f, .16f * (.25f + hard), 1);
        k_on = 1 - std::exp(-1 / (sr * mix(.0016f, .0004f, hard)));
        x0 = 0;
    }
    // ── a tangent that pins a string to an anvil, two pickups, and yarn to stop it ──
    void clav_on(float note) {
        float life = clamp(4.4f * std::exp2(-(note - 60) / 24), .5f, 11) * std::exp2((ring - .55f) * 4.2f), dull = 1 + 5 * std::fmax(0, .45f - ring);
        float roof = 900 + 7200 * hard * hard * (.35f + .9f * tone) + f * 1.5f, B = .00006f + .00004f * std::exp2((note - 60) / 12), sum = 0;
        float neck = tone < .5f ? 1 : mix(1, -.62f, (tone - .5f) * 2), bridge = tone < .5f ? tone * 1.6f : .9f + (tone - .5f) * .5f;  // out of phase at the top: the thin, quacking one
        for (int i = 1; i <= 36 && f * i < 11000; i++) {
            float w = f * i * std::sqrt(1 + B * i * i), see = neck * std::sin(PI * i * .235f) + bridge * std::sin(PI * i * .098f);
            float amp = see / std::pow((float)i, .82f) / (1 + (w / roof) * (w / roof)) * (1 + .10f * rnd());
            add(w, amp, life / (1 + (.09f * i + w * .00022f) * dull), 1 + .10f * (i & 1), 1.10f - .10f * (i & 1), rnd.up() * .5f), sum += amp * amp;
        }
        gain = .28f * (.45f + .55f * hard) / std::sqrt(std::fmax(sum, .02f)) * .62f, push = .22f + .5f * hard;
        for (int i = 0; i < 2; i++) dc[i].low(35, sr);
        bump(clamp(f * 6, 1500, 4200), .0022f, .16f * hard, 1.4f);
        k_on = 1 - std::exp(-1 / (sr * .00035f));
    }
    // ── one master pitch divided down into three stops, then three moving delays ──
    void strings_on() {
        p[0] = rnd.up(), turn[0] = rnd.up(), turn[1] = rnd.up(), x0 = 0;
        for (int i = 0; i < 6; i++) tap[i] = 0;
        float open = 1100 + 6800 * std::pow(tone, 1.4f) * (.75f + .25f * hard);
        for (int i = 0; i < 2; i++) b[i].set(open, .62f, sr), a[i].set(clamp(f * .7f, 90, 420), .7f, sr), air[i].low(9000, sr);
        bang.clear(), bang.set(1500 + 1300 * tone, 1.1f, sr);
        k_on = 1 - std::exp(-1 / (sr * mix(.045f, .012f, hard)));
        gain = .15f * (.8f + .2f * hard);
    }
    // ── four singers on a strip of tape that only lasts eight seconds ──
    void tape_on() {
        static const float V[3][4] = {{370, 800, 2600, 3300}, {500, 920, 2650, 3400}, {770, 1220, 2850, 3700}}, A[3][4] = {{1, .34f, .06f, .03f}, {1, .5f, .11f, .06f}, {1, .72f, .30f, .20f}};
        static const float cents[4] = {-7.5f, 7, -2.5f, 3};
        float v = clamp(tone * .85f + hard * .15f, 0, 1) * 1.999f;
        int j = (int)v;
        for (int i = 0; i < 4; i++) {
            p[i] = rnd.up(), q[i] = rnd.up(), step_[i] = cents[i] + rnd() * 1.2f;
            float w = mix(V[j][i], V[j + 1][i], v - j), wide = i < 2 ? 5.f + i : 7.f;
            if (i == 0) w = std::fmax(w, f * 1.04f); else if (i == 1) w = std::fmax(w, f * 1.9f);
            for (int ch = 0; ch < 2; ch++) form[ch][i].set(w * (ch ? 1.035f : .985f), wide, sr);
            tap[i] = mix(A[j][i], A[j + 1][i], v - j) / wide * (i ? 1.5f : 1);
        }
        turn[0] = rnd.up(), turn[1] = rnd.up(), aim = rnd();
        for (int i = 0; i < 2; i++) tilt[i].low(260 + f + 900 * tone * hard, sr), air[i].low(4200 + 3600 * tone, sr), dc[i].low(110, sr);
        k_on = 1 - std::exp(-1 / (sr * mix(.060f, .022f, hard)));
        gain = .46f * std::fmin(1, std::pow(330 / f, .4f));
    }

    // one sample of everything that rings
    void bank(float& x, float& y) {
        __m128 sx = _mm_setzero_ps(), sy = sx;
        for (int i = 0; i < n; i += 4) {
            __m128 A = _mm_load_ps(re + i), B = _mm_load_ps(im + i), co = _mm_load_ps(c + i), si = _mm_load_ps(s + i);
            __m128 u = _mm_sub_ps(_mm_mul_ps(A, co), _mm_mul_ps(B, si)), v = _mm_add_ps(_mm_mul_ps(A, si), _mm_mul_ps(B, co));
            _mm_store_ps(re + i, u), _mm_store_ps(im + i, v);
            __m128 e = _mm_mul_ps(v, _mm_load_ps(g + i));
            sx = _mm_add_ps(sx, _mm_mul_ps(e, _mm_load_ps(l + i))), sy = _mm_add_ps(sy, _mm_mul_ps(e, _mm_load_ps(r + i)));
        }
        alignas(16) float u[4], v[4];
        _mm_store_ps(u, sx), _mm_store_ps(v, sy), x = u[0] + u[1] + u[2] + u[3], y = v[0] + v[1] + v[2] + v[3];
    }
    float read(int ch, float back) const {
        int i = (int)back;
        float m = back - i, z = d[ch][(at - i + 1) & (BUF - 1)], w = d[ch][(at - i) & (BUF - 1)], x = d[ch][(at - i - 1) & (BUF - 1)], y = d[ch][(at - i - 2) & (BUF - 1)];
        float c1 = .5f * (x - z), c2 = z - 2.5f * w + 2 * x - .5f * y, c3 = .5f * (y - z) + 1.5f * (w - x);
        return ((c3 * m + c2) * m + c1) * m + w;
    }
    static float saw(float ph, float st) {  // no whistles: the jump is rounded off
        float x = 2 * ph - 1;
        if (ph < st) { float u = ph / st; x -= u + u - u * u - 1; } else if (ph > 1 - st) { float u = (ph - 1) / st; x -= u * u + u + u + 1; }
        return x;
    }
    float thump() {
        if (knock < 1e-5f) return 0;
        float x = bang(rnd() * knock).band;
        return knock *= knock_k, x;
    }

    void run(float* ol, float* orr, int many, float ratio, bool held) {
        if (over) return;
        if (!held && was) { was = false; if (kind == 0) knock += .05f; if (kind == 2) knock += .05f; if (kind == 1) knock += .02f; }
        float last = held ? 1 : std::exp(-6.9f / ((kind == 0 ? 4.f : kind == 1 ? 3.f : kind == 2 ? 2.f : 4.5f) * sr));
        if (kind < 3 && std::fabs(ratio / bent - 1) > 2e-5f) tune(ratio);
        switch (kind) {
            case 0: wheel(ol, orr, many, last); break;
            case 1: case 2: ringing(ol, orr, many, last); break;
            case 3: strings(ol, orr, many, last, ratio); break;
            default: tape(ol, orr, many, last, ratio); break;
        }
        t += many / sr;
        if (up < 1e-4f || left_ < 2e-5f) over = true;
    }
    void wheel(float* ol, float* orr, int many, float last) {
        for (int i = 0; i < n; i++) to[i] = t >= late[i];
        float ms = sr / 343, a0[4], a1[4], g0[4], g1[4];
        auto place = [&](float* back, float* loud) {
            for (int ch = 0; ch < 2; ch++) {
                float h = std::cos(TAU * (turn[0] + ch * .31f)) * x0, w = std::cos(TAU * (turn[1] + ch * .27f)) * x0;
                back[ch] = 2 + .192f * ms * (1 - h), loud[ch] = .74f + .26f * h, back[2 + ch] = 2 + .10f * ms * (1 - w), loud[2 + ch] = .86f + .14f * w;
            }
        };
        place(a0, g0);
        float dt = many / sr;
        for (int i = 0; i < 2; i++) speed[i] += (goal[i] - speed[i]) * (1 - std::exp(-dt / (i ? 2.2f : .3f))), turn[i] -= speed[i] * dt * (i ? -1 : 1), turn[i] -= std::floor(turn[i]);
        place(a1, g1);
        for (int i = 0; i < many; i++) {
            float x, y, m = (i + 1.f) / many;
            for (int k = 0; k < n; k++) g[k] += (to[k] - g[k]) * k_on;
            bank(x, y);
            x += thump();
            at = (at + 1) & (BUF - 1), d[0][at] = x, d[1][at] = y;
            float gl = mix(g0[0], g1[0], m), gr = mix(g0[1], g1[1], m), L = read(0, mix(a0[0], a1[0], m)), R = read(0, mix(a0[1], a1[1], m));
            L = mix(tilt[0].lp(L), L, 1.6f * gl - .6f) * gl + read(1, mix(a0[2], a1[2], m)) * mix(g0[2], g1[2], m);  // the horn is loudest and brightest as it passes
            R = mix(tilt[1].lp(R), R, 1.6f * gr - .6f) * gr + read(1, mix(a0[3], a1[3], m)) * mix(g0[3], g1[3], m);
            L = air[0].lp(L), R = air[1].lp(R);  // then a valve amplifier, leaning on one side
            L += push * .10f * L * L * (L > 0 ? 1.f : -.4f), R += push * .10f * R * R * (R > 0 ? 1.f : -.4f);
            up *= last, ol[i] += dc[0].hp(soft(L * .42f) * 2.38f) * gain * up, orr[i] += dc[1].hp(soft(R * .42f) * 2.38f) * gain * up;
        }
    }
    void ringing(float* ol, float* orr, int many, float last) {
        for (int i = 0; i < many; i++) {
            float x, y, k = thump();
            bank(x, y);
            x0 += (1 - x0) * k_on;
            if (kind == 1) {  // the closer the reed swings to the plate, the more it barks
                x *= push * x0, y *= push * x0;
                x = clamp(x, -.93f, .9f), y = clamp(y, -.93f, .9f);
                x = x / (1 - x) + k * .5f, y = y / (1 - y) + k * .5f;
                x = tilt[0].hp(x), y = tilt[1].hp(y), x = .45f * x + .85f * dc[0].hp(x), y = .45f * y + .85f * dc[1].hp(y);
                x = b[0](x).low, y = b[1](y).low, x += a[0](x).band * .25f, y += a[1](y).band * .25f;
            } else {
                x = x * gain * x0 * 3, y = y * gain * x0 * 3;
                x = (x + push * .55f * x * x) / 3 + k * .16f, y = (y + push * .55f * y * y) / 3 + k * .16f, x = dc[0].hp(x), y = dc[1].hp(y);
            }
            float o = kind == 1 ? gain : 1;
            up *= last, ol[i] += x * o * up, orr[i] += y * o * up;
        }
        float e = 0;
        for (int i = 0; i < n; i++) e = std::fmax(e, (re[i] * re[i] + im[i] * im[i]) * l[i] * l[i]);
        left_ = std::sqrt(e) * (kind == 1 ? push : gain);
    }
    void strings(float* ol, float* orr, int many, float last, float ratio) {
        float deep = .30f + 1.15f * ring, st = f * ratio * .5f / sr, low = clamp(.95f - 1.9f * tone, 0, 1) * .8f, mid = 1 - .25f * tone, top = clamp(tone * 1.15f - .18f, 0, 1) * .75f;
        float was_[3], now[3];
        auto place = [&](float* back) {
            for (int i = 0; i < 3; i++) back[i] = sr * (.0052f + deep * (.00085f * std::sin(TAU * (turn[0] + i / 3.f)) + .000105f * std::sin(TAU * (turn[1] + i / 3.f))));
        };
        place(was_);
        turn[0] += .62f * many / sr, turn[1] += 6.05f * many / sr, turn[0] -= (int)turn[0], turn[1] -= (int)turn[1];
        place(now);
        for (int i = 0; i < many; i++) {
            p[0] += st, p[0] -= (int)p[0];
            float two = p[0] * 2, four = p[0] * 4, x;
            two -= (int)two, four -= (int)four;
            x = saw(two, st * 2) * mid;
            if (low > 0) x += saw(p[0], st) * low;
            if (top > 0) x += saw(four, std::fmin(st * 4, .49f)) * top;
            x0 += (1 - x0) * k_on;
            x = b[0](x).low, x += bang(x).band * .45f, x = a[0](x).high * x0;
            at = (at + 1) & (BUF - 1), d[0][at] = x;
            float m = (i + 1.f) / many, u = read(0, mix(was_[0], now[0], m)), v = read(0, mix(was_[1], now[1], m)), w = read(0, mix(was_[2], now[2], m));
            float L = air[0].lp(u * .62f + v * .5f + w * .16f), R = air[1].lp(u * .16f + v * .5f + w * .62f);
            up *= last, ol[i] += L * gain * up, orr[i] += R * gain * up;
        }
    }
    void tape(float* ol, float* orr, int many, float last, float ratio) {
        float dt = many / sr, deep = .25f + 1.5f * ring;
        turn[0] += (.68f + .2f * wander) * dt, turn[1] += 8.7f * dt, turn[0] -= std::floor(turn[0]), turn[1] -= (int)turn[1];
        if (rnd.up() < dt * 2.5f) aim = rnd();
        wander += (aim - wander) * std::fmin(1, dt * 3);
        // the reel is never round, and the roller has to catch the tape first
        float swim = deep * (6 * std::sin(TAU * turn[0]) + 2.2f * std::sin(TAU * turn[1]) + 3.5f * wander) - 42 * std::exp(-t / .022f), st[4];
        for (int i = 0; i < 4; i++) q[i] += (5.0f + .33f * i) * dt, q[i] -= (int)q[i], st[i] = f * ratio * semis((step_[i] + swim + 11 * std::sin(TAU * q[i])) / 100) / sr;
        float run_out = t > 8 ? std::exp(-(t - 8) / .05f) : 1, breath = .035f + .05f * hard * tone;
        if (run_out < 1e-4f) left_ = 0;
        aim = clamp(aim, -1, 1);
        for (int i = 0; i < many; i++) {
            float v[4], in[2], out[2];
            for (int k = 0; k < 4; k++) p[k] += st[k], p[k] -= (int)p[k], v[k] = saw(p[k], st[k]);
            in[0] = v[0] + v[2] * .75f + v[1] * .3f + v[3] * .55f, in[1] = v[1] + v[3] * .75f + v[0] * .3f + v[2] * .55f;
            x0 += (1 - x0) * k_on;
            for (int ch = 0; ch < 2; ch++) {
                float x = tilt[ch].lp(in[ch]) + rnd() * breath, o = 0;
                for (int k = 0; k < 4; k++) o += form[ch][k](x).band * tap[k];
                o = (o + tilt[ch].z * .14f) * x0 * (1 + .10f * wander);
                o = dc[ch].hp(air[ch].lp(soft(o * 1.6f) * .75f)) + rnd() * .0012f * x0;  // tape: soft on top, a little hiss
                out[ch] = o * gain * run_out;
            }
            up *= last, ol[i] += out[0] * up, orr[i] += out[1] * up;
        }
    }
};
