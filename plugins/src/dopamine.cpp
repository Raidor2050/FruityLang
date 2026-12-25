// Dopamine: a wavetable synth that can be asked for a sound, or built into one.
#include "dsp.h"
#include "engine.h"
#include "dopamine_tables.h"
#include "dopamine_voice.h"
#include <deque>
#include <emmintrin.h>
#include <string>

static float first_shape(int lfo, int i) {  // what the drawn shapes start as: a groove, and a staircase
    static const float a[16] = {1, -.4f, .2f, -.8f, .7f, -1, .4f, -.6f, 1, -.4f, .6f, -.8f, .2f, .8f, -.2f, -1};
    return lfo ? i % 8 / 3.5f - 1 : a[i];
}
static float first_wave(int frame, int i) {  // my table before anyone draws in it: sine, triangle, saw, and a wave with teeth
    float p = (i + .5f) / 32, saw = 1 - 2 * p;
    switch (frame) {
        case 0: return std::sin(TAU * p);
        case 1: return p < .25f ? 4 * p : p < .75f ? 2 - 4 * p : 4 * p - 4;
        case 2: return saw;
        default: return clamp(saw * .7f + (i % 4 < 2 ? .3f : -.3f), -1, 1);
    }
}
#define X(id, name, unit, kind, lo, hi, def, all) {#id, name, unit, kind, (float)(lo), (float)(hi), (float)(def), all},
std::vector<Param>& dopamine_knobs() {
    static std::vector<Param> ps = [] {
        static std::deque<std::string> words;  // the names have to outlive this
        std::vector<Param> all{DOPA_KNOBS};
        auto add = [&](std::string id, std::string name, float def) {
            words.push_back(id), words.push_back(name);
            all.push_back({words[words.size() - 2].c_str(), words.back().c_str(), "", LIN, -1, 1, def, ""});
        };
        for (int l = 0; l < 2; l++) for (int i = 0; i < 16; i++) add("s" + std::to_string(l + 1) + "_" + std::to_string(i + 1), "LFO " + std::to_string(l + 1) + " Step " + std::to_string(i + 1), first_shape(l, i));
        for (int f = 0; f < 4; f++) for (int i = 0; i < 32; i++) add("u" + std::to_string(f + 1) + "_" + std::to_string(i + 1), "Wave " + std::to_string(f + 1) + " Point " + std::to_string(i + 1), first_wave(f, i));
        return all;
    }();
    return ps;
}
#undef X

namespace {

constexpr int VOICES = 20, MOST = 16;  // four spare, so a stolen note can fade

struct Voice {
    int key = -1;
    float at = 60, to = 60, vel = 1, age = 0, held_for = 0, luck = 0, tune = 0, side = 0, wander = 0, vib = 0, drop = 0, tremble = 0, drift = 0;
    bool on = false, down = false, held = false, going = false, fresh = true;
    int os = 1;
    Curve amp, mod, free;
    float pa[9]{}, pb[9]{}, ps = 0, ghost[4]{};
    float turn[3]{}, slow[3]{};  // each LFO: how far round, and its value with the corners off
    int laps[3]{};
    float was_a = 0, was_b = 0, amt_a = 0, amt_b = 0, la = 0, lb = 0, ls = 0, ln = 0, gl = 0, gr = 0, c1 = 0, c2 = 0;  // where the last sixteen samples left off
    float heard_a[TWICE]{}, heard_b[TWICE]{};
    Filter f1, f2;
    Halve half;
    Noise n;
    OnePole tone[2];
    float pink[2][3]{}, brown[2]{}, bit[2]{}, bit_t = 0, pop[2]{};
    Svf breath[2], tick;
};

struct Dopamine final : Engine {
    using Engine::Engine;
    double sr = 44100;
    float rate = 44100;
    bool made = false;
    std::vector<Voice> v = std::vector<Voice>(VOICES);
    Voice* newest = nullptr;
    std::vector<float> seen, val;
    struct Slot { int from, to; float amt; } slots[10];
    int many_slots = 0, waves_on = 0;
    Drawing mine;
    bool swapped = false;  // a freshly drawn wave took over under a sounding note
    float seam[2]{}, left_off[2]{};
    int stack[128]{}, stacked = 0;
    float stack_vel[128]{};
    bool pedal_down = false;
    float bent = 0, bend_to = 0, wheel_v = 0, last_pitch = 0, front[9]{}, laps_free[3]{};
    int laps_n[3]{};
    float arp_left = 0;
    int arp_n = -1, last_arp[8]{}, last_many = 0;
    double free_beat = 0, beat_at = 0, per_sample = 0;
    int64_t quiet = 0;
    bool slept = true;  // nothing sounded for so long that the effects were left alone
    Noise rnd;
    float bl[CHUNK], br[CHUNK], gm[TO::COUNT]{}, pic[6]{};

    Drive drv; Crush cr; Shelf lo[2], hi[2]; Svf cut_[2], bell[2], edge[2], anchor; Chorus cho; Phaser pha; Echo ech; Hall room; Glue gl; OnePole dc[2];
    Glide g_drive, g_crush, g_pol, g_cho, g_pha, g_del, g_fb, g_rev, g_shim, g_pump, g_glue, g_width, g_vol, g_anchor, g_mid, g_edge;
    struct Polish {  // three bands: the quiet in each brought up, the loud held
        Svf lo[2], hi[2];
        float e[3]{}, g[3]{1, 1, 1};
        int t = 0;
        void rate(float r) { for (int i = 0; i < 2; i++) lo[i].set(160, .7f, r), hi[i].set(2600, .7f, r); for (int k = 0; k < 3; k++) { static const float up[3] = {140, 220, 500}, down[3] = {7, 12, 20}; a[k] = up[k] / r, d[k] = down[k] / r; } }
        float a[3]{}, d[3]{};
        void run(float& l, float& r, float amount) {
            float* c[2] = {&l, &r}, b[2][3];
            for (int i = 0; i < 2; i++) b[i][0] = lo[i](*c[i]).low, b[i][2] = hi[i](*c[i]).high, b[i][1] = *c[i] - b[i][0] - b[i][2];
            static const float want[3] = {.20f, .13f, .055f};
            l = r = 0;
            for (int k = 0; k < 3; k++) {
                float x = std::fmax(std::fabs(b[0][k]), std::fabs(b[1][k]));
                e[k] += (x - e[k]) * (x > e[k] ? a[k] : d[k]);
                if ((t & 7) == 0) to[k] = clamp(std::pow(want[k] / (e[k] + .004f), .45f * amount), .35f, 1 + 2.3f * amount);
                g[k] += (to[k] - g[k]) * .12f, l += b[0][k] * g[k], r += b[1][k] * g[k];
            }
            t++;
        }
        float to[3]{1, 1, 1};
        void fresh() { for (int k = 0; k < 3; k++) e[k] = 0, g[k] = to[k] = 1; }
    } shine;

    float x(int i) const { return val[i]; }
    int pick(int i) const { return (int)val[i]; }

    void prepare(double r) override {
        if (!made || r != sr) {
            sr = r, rate = (float)r, made = true;
            for (Voice& o : v) o.f1.size(rate * 2), o.f2.size(rate * 2);
            cho.size(rate), ech.size(rate), room.size(rate), drv.rate(rate), shine.rate(rate);
            for (Glide* g : {&g_drive, &g_crush, &g_pol, &g_cho, &g_pha, &g_del, &g_fb, &g_rev, &g_shim, &g_pump, &g_glue, &g_width, &g_vol, &g_anchor, &g_mid, &g_edge}) g->rate(rate);
            for (int c = 0; c < 2; c++) dc[c].low(7, rate), edge[c].set(3300, .8f, rate);
            anchor.set(140, .7f, rate), g_vol.v = 1, g_width.v = .5f, g_mid.v = 1;
            seen.assign(count, -1), val.assign(count, 0);
            Bank::all(), Bank::fft(), Halve::taps(), Halfband::taps();
        }
        look();
    }
    void reset() override {
        for (Voice& o : v) o.on = false, o.key = -1;
        stacked = 0, last_many = 0, arp_n = -1, pedal_down = false, newest = nullptr, slept = true;
        room.clear(), ech.clear(), cho.clear();
        for (auto& l : lit) l = 0;
    }
    double tail() const override { return 8; }
    void look() {
        bool drew = false;
        for (int i = 1; i < count; i++) {
            float n = knob(i);
            if (n == seen[i]) continue;
            seen[i] = n, val[i] = (*def.params)[i].value(n);
            if (i >= DK::user) drew = true;
        }
        many_slots = waves_on = 0;
        for (int i = 0; i < 10; i++) {
            Slot s{pick(DK::m1_src + i * 3), pick(DK::m1_to + i * 3), x(DK::m1_amt + i * 3)};
            if (s.from && s.to && std::fabs(s.amt) > .0005f) { slots[many_slots++] = s; if (s.from >= FROM::L1 && s.from <= FROM::L3) waves_on |= 1 << (s.from - FROM::L1); }
        }
        if (drew) mine.stale = true;
        if (!mine.stale && mine.job < 0) return;
        bool busy = false;
        for (Voice& o : v) busy |= o.on;
        if (mine.stale && (mine.job < 0 || !busy)) { std::memcpy(mine.point, &val[DK::user], sizeof mine.point); mine.begin(); }
        const int was = mine.live;
        for (int i = busy ? 2 : 64; i > 0 && mine.step(); i--) {}
        swapped |= busy && mine.live != was;
    }

    // ── keys ──
    void forget(int key) {
        int k = 0;
        for (int i = 0; i < stacked; i++) if (stack[i] != key) stack[k] = stack[i], stack_vel[k++] = stack_vel[i];
        stacked = k;
    }
    void note(int key, float vel) override {
        if (key < 0 || key > 127) return;
        lit[key] = vel > 0;
        look();
        forget(key);
        if (vel > 0) {
            if (!stacked) arp_n = -1, arp_left = 0;
            stack[stacked] = key, stack_vel[stacked++] = vel;
            if (!pick(DK::arp)) press(key, vel);
        } else lift(key);  // also when the arp came on in between
    }
    static int shape_of(int chord, const int*& notes) {
        static const int all[13][5] = {{0}, {0, 12}, {0, 7, 12}, {0, 4, 7, 12}, {0, 3, 7, 12}, {0, 2, 7, 12}, {0, 5, 7, 12}, {0, 7, 11, 16}, {0, 7, 10, 15}, {0, 7, 10, 16}, {0, 7, 11, 14, 16}, {0, 7, 10, 14, 15}, {0, 7, 10, 15, 17}}, many[13] = {1, 2, 3, 4, 4, 4, 4, 4, 4, 4, 5, 5, 5};
        notes = all[chord];
        return many[chord];
    }
    void press(int key, float vel) {
        const int* notes;
        int n = shape_of(pick(DK::chord), notes);
        float each = 1 / std::pow((float)n, .35f);
        for (int i = 0; i < n; i++) start(key, key + notes[i], vel * each, n == 1);
    }
    void let(Voice& o) { o.held = o.down = false, o.amp.off(), o.mod.off(), o.free.off(); }
    void lift(int key) {
        if (pick(DK::mode) && stacked && !pick(DK::arp)) {  // back to the key still held
            for (Voice& o : v) if (o.on && o.down && !o.going) o.to = (float)stack[stacked - 1] + (o.to - o.key), o.key = stack[stacked - 1];
            return;
        }
        for (Voice& o : v) if (o.on && o.key == key && o.down) { if (pedal_down) o.down = false, o.held = true; else let(o); }
    }
    void pedal(bool down) override {
        pedal_down = down;
        if (!down) for (Voice& o : v) if (o.held) let(o);
    }
    void bend(float st) override { bend_to = st; }
    void wheel(float a) override { wheel_v = a; }
    void hush(Voice& o) { o.going = true, o.down = o.held = false, o.amp.go(0, .006f, 1, Curve::OUT); }
    void start(int key, int pitch, float vel, bool one) {
        int mode = one ? pick(DK::mode) : 0;
        bool sounding = false;
        for (Voice& o : v) if (o.on && !o.going) {
            if (mode && (o.down || o.held)) {
                o.key = key, o.to = (float)pitch, o.down = true, o.held = false, last_pitch = o.to, newest = &o;
                if (x(DK::glide) < .001f) o.at = o.to;
                if (mode == 1) o.vel = vel, o.age = 0, strike(o);
                return;
            }
            sounding = true;
            if (mode) hush(o);
            else if (o.key == key && o.to == pitch) { if (o.down) hush(o); else o.amp.r = std::fmin(o.amp.r, .15f), o.amp.stage = Curve::REST, o.amp.off(); }  // the same key again: the old one makes room
        }
        int busy = 0;
        Voice *best = nullptr, *old = nullptr;
        float worst = 1e9f;
        for (Voice& o : v) {
            if (!o.on) { best = &o; continue; }
            if (o.going) continue;
            float worth = (o.down ? 2 : 0) + o.amp.v + 1 / (1 + o.age);
            busy++;
            if (worth < worst) worst = worth, old = &o;
        }
        if (old && busy >= MOST) hush(*old);
        if (!best) { best = &v[0]; for (Voice& o : v) if (o.amp.v < best->amp.v) best = &o; }
        Voice& o = *best;
        o.key = key, o.to = (float)pitch, o.at = x(DK::glide) > .001f && last_pitch > 0 && (mode || sounding || one) ? last_pitch : (float)pitch;
        last_pitch = (float)pitch, newest = &o;
        o.vel = vel, o.down = true, o.held = o.going = false, o.on = o.fresh = true, o.age = o.held_for = 0;
        o.n.s = rnd.bits() | 1, o.luck = rnd(), o.tune = rnd(), o.side = rnd(), o.wander = 0, o.vib = 0;
        for (int i = 0; i < 9; i++) {
            o.pa[i] = x(DK::a_phase) + x(DK::a_rand) * rnd.up(), o.pa[i] -= (int)o.pa[i];
            o.pb[i] = x(DK::b_phase) + x(DK::b_rand) * rnd.up(), o.pb[i] -= (int)o.pb[i];
        }
        o.ps = 0;
        for (int i = 0; i < 4; i++) o.ghost[i] = i * .21f;
        for (int i = 0; i < 3; i++) o.turn[i] = 0, o.laps[i] = rnd.bits() & 1023;
        o.f1.clear(pick(DK::f_type)), o.f2.clear(pick(DK::f2_type)), o.half.clear(), o.tick.clear();
        std::memset(o.heard_a, 0, sizeof o.heard_a), std::memset(o.heard_b, 0, sizeof o.heard_b);
        int wa = pick(DK::a_warp), wb = pick(DK::b_warp);
        auto folds = [](int w) { return w == FOLD || w == STEPS || w == FM || w == RING; };
        float dirt = std::fmax(x(DK::f_drive), x(DK::f2_drive));
        bool high = pitch > 78;
        o.os = folds(wa) || folds(wb) || dirt > .2f || (high && (wa || wb || dirt > .05f)) ? 2 : 1;  // high notes fold sooner
        if (rate > 80000) o.os = 1;
        o.amp.v = o.mod.v = o.free.v = 0, o.amp.rate = o.mod.rate = o.free.rate = rate;
        strike(o);
    }
    void shape(Voice& o, float slower) {
        o.amp.set(x(DK::e_d) * slower, x(DK::e_s), std::fmin(15, x(DK::e_r) * slower), x(DK::e_c));
        o.mod.set(x(DK::g_d) * slower, x(DK::g_s), x(DK::g_r) * slower, x(DK::g_c)), o.free.set(x(DK::h_d) * slower, x(DK::h_s), x(DK::h_r) * slower, x(DK::h_c));
    }
    void strike(Voice& o) {
        o.drop = 1, shape(o, 1);
        o.amp.on(std::fmax(x(DK::e_a), .0008f)), o.mod.on(x(DK::g_a)), o.free.on(x(DK::h_a));
    }

    // ── the arp, on the song's own beat ──
    void lift_voice(int pitch) { for (Voice& o : v) if (o.on && o.down && o.key == 1000 + pitch) let(o); }
    void lift_arp() { for (int i = 0; i < last_many; i++) lift_voice(last_arp[i]); last_many = 0; }
    void arpeggio(double beats) {
        static const float len[] = {1, .5f, 1 / 3.f, .25f, 1 / 6.f, .125f};
        float step = len[pick(DK::arp_rate)], late = x(DK::arp_swing) * .5f;
        if (arp_left > 0 && (arp_left -= (float)beats) <= 0) lift_arp();
        if (!stacked) return lift_arp();
        auto count_at = [&](double b) { double s = b / step + 1e-6, f = std::floor(s); if (((long long)f & 1) && s - f < late) f -= 1; return (long long)f; };
        if (arp_n >= 0 && count_at(beat_at) == count_at(beat_at - beats)) return;
        int kind = pick(DK::arp), order[128], notes[128 * 4], many = 0;
        std::memcpy(order, stack, sizeof(int) * stacked);
        if (kind != 6) std::sort(order, order + stacked);
        const int* chord;
        int n = shape_of(pick(DK::chord), chord);
        for (int o = 0; o < pick(DK::arp_oct); o++) for (int k = 0; k < stacked && many < 500; k++) for (int c = 0; c < n; c++) if (chord[c] < 12 || pick(DK::chord) == 1) if (order[k] + chord[c] + 12 * o < 128) notes[many++] = order[k] + chord[c] + 12 * o;
        lift_arp(), arp_n++;
        if (!many) return;
        if (kind == 5) while (last_many < std::min(many, 8)) last_arp[last_many] = notes[last_many], last_many++;
        else {
            int i = arp_n % many, span = std::max(1, 2 * many - 2);
            if (kind == 2) i = many - 1 - i;
            if (kind == 3) i = arp_n % span, i = i < many ? i : span - i;
            if (kind == 4) i = (int)(rnd.up() * many) % many;
            last_arp[last_many++] = notes[i];
        }
        float vel = stack_vel[stacked - 1] * (arp_n % 4 ? .84f : 1);
        for (int i = 0; i < last_many; i++) start(1000 + last_arp[i], last_arp[i], vel, kind != 5);
        arp_left = step * mix(.12f, 1.02f, x(DK::arp_gate));
    }

    // ── the oscillators ──
    struct Osc { const float* d; float last; int warp, uni; float hz, p0, p1, a0, a1, l0, l1, pan, det, blend, wide; const float* other; };  // p: place in the table, a: how bent, l: how loud
    static void oscillator(const Osc& o, float* phase, float* L, float* R, float* mono, int n, float r) {
        float step = o.hz / r, hard = std::fmax(o.a0, o.a1), reach = 1;
        switch (o.warp) {
            case BEND: reach = 1 / (1 - .8f * hard); break;
            case SQUEEZE: reach = 1 / (1 - .9f * hard); break;
            case SYNC: reach = 1 + 7 * hard; break;
            case MIRROR: reach = hard > .01f ? 2.f : 1.f; break;
            case FOLD: reach = 1 + 2 * hard; break;
            case FM: reach = 1 + 5 * hard * hard; break;
            default: break;
        }
        const int m = Bank::pick(step * reach), M = Bank::size(m);
        const float* bank = o.d + Bank::start(m);
        const __m128 size4 = _mm_set1_ps((float)M), full = _mm_set1_ps(1), half4 = _mm_set1_ps(.5f), none = _mm_setzero_ps();
        auto whole = [](__m128 q) { return _mm_cvtepi32_ps(_mm_cvttps_epi32(q)); };
        auto look = [&](__m128 q, const float* t, __m128 fr) {  // four moments at once, between two points of two frames
            alignas(16) int at[4];
            __m128 s = _mm_mul_ps(q, size4);
            __m128i i = _mm_cvttps_epi32(s);
            _mm_store_si128((__m128i*)at, i), s = _mm_sub_ps(s, _mm_cvtepi32_ps(i));
            auto line = [&](const float* t) {
                __m128 lo = _mm_loadh_pi(_mm_loadl_pi(none, (const __m64*)(t + at[0])), (const __m64*)(t + at[1])), hi = _mm_loadh_pi(_mm_loadl_pi(none, (const __m64*)(t + at[2])), (const __m64*)(t + at[3]));
                __m128 u = _mm_shuffle_ps(lo, hi, 0x88), w = _mm_shuffle_ps(lo, hi, 0xDD);
                return _mm_add_ps(u, _mm_mul_ps(_mm_sub_ps(w, u), s));
            };
            __m128 u = line(t), w = line(t + Bank::FRAME);
            return _mm_add_ps(u, _mm_mul_ps(_mm_sub_ps(w, u), fr));
        };
        auto blend4 = [](__m128 mask, __m128 yes, __m128 no) { return _mm_or_ps(_mm_and_ps(mask, yes), _mm_andnot_ps(mask, no)); };
        auto mix4 = [](__m128 a, __m128 b, __m128 t) { return _mm_add_ps(a, _mm_mul_ps(_mm_sub_ps(b, a), t)); };
        auto times = [](__m128 a, float b) { return _mm_mul_ps(a, _mm_set1_ps(b)); };
        auto plus = [](__m128 a, float b) { return _mm_add_ps(a, _mm_set1_ps(b)); };
        const __m128 no_sign = _mm_castsi128_ps(_mm_set1_epi32(0x7FFFFFFF));
        auto sine = [&](__m128 x) {  // of x turns, near enough
            x = _mm_sub_ps(x, _mm_cvtepi32_ps(_mm_cvtps_epi32(x)));
            __m128 z = _mm_mul_ps(x, _mm_sub_ps(_mm_set1_ps(8), times(_mm_and_ps(x, no_sign), 16)));
            return _mm_mul_ps(z, plus(times(_mm_and_ps(z, no_sign), .225f), .775f));
        };
        const float stairs = std::exp2(6.5f - 4.7f * o.a1);
        float sum = 0, weigh[9], pl[9], pr[9];
        for (int u = 0; u < o.uni; u++) {
            float place = o.uni > 1 ? u * 2.f / (o.uni - 1) - 1 : 0;
            weigh[u] = std::fabs(place) < .01f ? 1 : mix(1, o.blend, std::pow(std::fabs(place), .3f)), sum += weigh[u] * weigh[u];
            float pan = clamp(place * o.wide * (std::min(u, o.uni - 1 - u) & 1 ? 1.f : -1.f) + o.pan, -1, 1);
            pl[u] = std::sqrt(.5f * (1 - pan)) * 1.4142f, pr[u] = std::sqrt(.5f * (1 + pan)) * 1.4142f;
        }
        float even = 1 / std::sqrt(sum), dp = (o.p1 - o.p0) / n * o.last, da = (o.a1 - o.a0) / n, dl = (o.l1 - o.l0) / n;
        for (int u = 0; u < o.uni; u++) {
            float place = o.uni > 1 ? u * 2.f / (o.uni - 1) - 1 : 0;
            float st = std::fmin(.49f, step * semis(place * (.35f + .65f * std::fabs(place)) * o.det * o.det * .85f + place * o.det * .06f));
            const float gl = weigh[u] * even * pl[u], gr = weigh[u] * even * pr[u], gm = weigh[u] * even;
            const __m128 ramp = _mm_setr_ps(0, 1, 2, 3);
            auto each = [&](auto wave) {  // N is never more than the room there is, so rounding up to four is safe
                for (int i = 0; i < n; i += 4) {
                    __m128 q = plus(times(ramp, st), phase[u] + i * st), a = plus(times(ramp, da), o.a0 + i * da), l = plus(times(ramp, dl), o.l0 + i * dl);
                    float f = o.p0 * o.last + i * dp;
                    int k = std::min((int)f, (int)o.last - 1);
                    q = _mm_sub_ps(q, whole(q)), q = _mm_and_ps(q, _mm_cmplt_ps(q, full));
                    __m128 s = wave(q, bank + k * Bank::FRAME, plus(times(ramp, dp), f - k), a, i), t = _mm_mul_ps(s, l);
                    _mm_storeu_ps(L + i, _mm_add_ps(_mm_loadu_ps(L + i), times(t, gl))), _mm_storeu_ps(R + i, _mm_add_ps(_mm_loadu_ps(R + i), times(t, gr))), _mm_storeu_ps(mono + i, _mm_add_ps(_mm_loadu_ps(mono + i), times(s, gm)));
                }
            };
            using V = __m128;
            switch (o.warp) {
                case BEND: each([&](V q, const float* t, V fr, V a, int) {
                    V e = _mm_sub_ps(half4, times(a, .46f));
                    return look(blend4(_mm_cmplt_ps(q, e), _mm_div_ps(times(q, .5f), e), _mm_add_ps(half4, _mm_div_ps(times(_mm_sub_ps(q, e), .5f), _mm_sub_ps(full, e)))), t, fr);
                }); break;
                case SQUEEZE: each([&](V q, const float* t, V fr, V a, int) { return look(_mm_min_ps(_mm_div_ps(q, _mm_sub_ps(full, times(a, .9f))), full), t, fr); }); break;
                case SYNC: each([&](V q, const float* t, V fr, V a, int) {
                    V ratio = plus(times(a, 7), 1), z = _mm_mul_ps(q, ratio), s = look(_mm_sub_ps(z, whole(z)), t, fr), first = _mm_cmplt_ps(q, _mm_set1_ps(st)), last = _mm_cmpgt_ps(q, _mm_set1_ps(1 - st));
                    if (_mm_movemask_ps(_mm_or_ps(first, last))) {  // smooth the jump where it starts again
                        V jump = _mm_sub_ps(look(none, t, fr), look(_mm_sub_ps(ratio, whole(ratio)), t, fr)), x = _mm_div_ps(q, _mm_set1_ps(st)), y = _mm_div_ps(_mm_sub_ps(q, full), _mm_set1_ps(st));
                        V up = _mm_sub_ps(_mm_sub_ps(_mm_add_ps(x, x), _mm_mul_ps(x, x)), full), to = _mm_add_ps(_mm_add_ps(_mm_mul_ps(y, y), _mm_add_ps(y, y)), full);
                        s = _mm_add_ps(s, _mm_mul_ps(times(jump, .5f), blend4(first, up, _mm_and_ps(last, to))));
                    }
                    return s;
                }); break;
                case MIRROR: each([&](V q, const float* t, V fr, V a, int) { V two = _mm_add_ps(q, q); return mix4(look(q, t, fr), look(_mm_min_ps(two, _mm_sub_ps(_mm_set1_ps(2), two)), t, fr), a); }); break;
                case FOLD: each([&](V q, const float* t, V fr, V a, int) { V s = look(q, t, fr); return mix4(s, times(sine(_mm_mul_ps(s, plus(times(a, 7 / TAU), 1.2f / TAU))), .6f), _mm_min_ps(full, times(a, 6))); }); break;
                case STEPS: each([&](V q, const float* t, V fr, V, int) { return look(_mm_min_ps(times(plus(whole(times(q, stairs)), .5f), 1 / stairs), full), t, fr); }); break;
                case FM: each([&](V q, const float* t, V fr, V a, int i) { q = plus(_mm_add_ps(q, _mm_mul_ps(_mm_loadu_ps(o.other + i), times(_mm_mul_ps(a, a), 2.2f))), 8); return look(_mm_sub_ps(q, whole(q)), t, fr); }); break;
                case RING: each([&](V q, const float* t, V fr, V a, int i) { return _mm_mul_ps(look(q, t, fr), mix4(full, times(_mm_loadu_ps(o.other + i), 2.2f), a)); }); break;
                default: each([&](V q, const float* t, V fr, V, int) { return look(q, t, fr); });
            }
            float p = phase[u] + n * st;
            p -= (int)p;
            phase[u] = p;
        }
    }

    void hiss(Voice& o, float* L, float* R, int n, float r, float l0, float l1, float hz) {
        int type = pick(DK::noise_type);
        float* c[2] = {L, R}, dl = (l1 - l0) / n;
        for (int ch = 0; ch < 2; ch++) o.tone[ch].low(200 * std::exp2(x(DK::noise_tone) * 6.7f), r);
        if (type == 4) for (Svf& s : o.breath) s.set(clamp(hz * 3, 300, 9000), 1.6f, r);
        if (type == 5) for (Svf& s : o.breath) s.set(3200, 1.2f, r);
        for (int i = 0; i < n; i++, l0 += dl) {
            if (type == 6 && (o.bit_t += hz * 6 / r) >= 1) o.bit_t -= (int)o.bit_t, o.bit[0] = o.n(), o.bit[1] = o.n();
            for (int ch = 0; ch < 2; ch++) {
                float w = o.n(), s = w, *z = o.pink[ch];
                switch (type) {
                    case 1: case 7: z[0] = .99765f * z[0] + w * .0990460f, z[1] = .963f * z[1] + w * .2965164f, z[2] = .57f * z[2] + w * 1.0526913f, s = (z[0] + z[1] + z[2] + w * .1848f) * (type == 1 ? .28f : .16f) + (type == 7 ? w * .22f : 0); break;
                    case 2: o.brown[ch] = o.brown[ch] * .995f + w * .06f, s = o.brown[ch] * 1.7f; break;
                    case 3: z[0] += (w - z[0]) * std::fmin(1, 30000 / r), s = (w - z[0]) * 1.4f; break;
                    case 4: s = o.breath[ch](w).band * 1.1f + w * .12f; break;
                    case 5: if (o.n.up() < 26 / r) o.pop[ch] = w * 9; s = o.breath[ch](o.pop[ch]).band, o.pop[ch] *= .8f; break;
                    case 6: s = o.bit[ch]; break;
                    default: break;
                }
                c[ch][i] += o.tone[ch].lp(s) * l0;
            }
        }
    }

    // ── the slow waves ──
    static float chance(int lap, int lfo) { uint32_t h = lap * 2654435761u + lfo * 40503u; h ^= h >> 15, h *= 2246822519u, h ^= h >> 13; return (int32_t)h * 4.6566129e-10f; }
    float wave_of(int i, float p, int lap) const {
        switch (pick(DK::l1_shape + i * 6)) {
            case 0: return std::sin(TAU * p);
            case 1: return p < .25f ? 4 * p : p < .75f ? 2 - 4 * p : 4 * p - 4;
            case 2: return 1 - 2 * p;
            case 3: return 2 * p - 1;
            case 4: return p < .5f ? 1.f : -1.f;
            case 5: return chance(lap, i);
            case 6: return mix(chance(lap, i), chance(lap + 1, i), p * p * (3 - 2 * p));
            default: {
                float at = p * 16, f = at - (int)at, round = std::fmax(.02f, x(DK::l1_smooth + i * 6));
                int k = (int)at & 15, base = DK::steps + 16 * i;
                float t = clamp((f - 1 + round) / round, 0, 1);
                return mix(val[base + k], val[base + ((k + 1) & 15)], t * t * (3 - 2 * t));
            }
        }
    }
    float lfo(Voice& o, int i, int n, float faster) {
        int s = pick(DK::l1_sync + i * 6), mode = pick(DK::l1_mode + i * 6), lap;
        float hz = s ? 1 / sync_beats(s) * (float)(per_sample * sr) : x(DK::l1_rate + i * 6) * faster, p;
        if (!mode) {
            if (s) { double t = beat_at / sync_beats(s), f = std::floor(t); p = (float)(t - f), lap = (int)f; }
            else p = laps_free[i], lap = laps_n[i];
        } else {
            p = o.turn[i], lap = o.laps[i];
            if (mode == 2) o.turn[i] = std::fmin(.9999f, p + hz * n / rate);
            else if ((o.turn[i] += hz * n / rate) >= 1) o.turn[i] -= (int)o.turn[i], o.laps[i]++;
        }
        float to = wave_of(i, p, lap), smooth = x(DK::l1_smooth + i * 6), fade = x(DK::l1_fade + i * 6);
        bool own = pick(DK::l1_shape + i * 6) == 7;
        float ms = .8f + (own ? 0 : smooth * smooth * 260 / std::fmax(hz, .3f));
        o.slow[i] = o.fresh ? to : o.slow[i] + (to - o.slow[i]) * (1 - std::exp(-n * 1000 / (rate * ms)));
        return fade > .001f ? o.slow[i] * clamp(o.age / fade, 0, 1) : o.slow[i];
    }

    void voice(Voice& o, int n) {
        const float sec = n / rate, gone = o.down || o.held ? 1.f : 0.f;
        float src[FROM::COUNT], to[TO::COUNT]{}, env[CHUNK];
        // what moves
        src[FROM::OFF] = 0, src[FROM::VEL] = o.vel, src[FROM::KEY] = (o.at - 60) / 48, src[FROM::WHEEL] = wheel_v, src[FROM::RANDOM] = o.luck, src[FROM::HOLD] = std::fmin(1, o.held_for / 4);
        for (int i = 0; i < 8; i++) src[FROM::RUSH + i] = i == 1 ? (front[2] - .5f) * 2 : front[i + 1];
        src[FROM::E2] = o.mod.v, src[FROM::E3] = o.free.v, src[FROM::E1] = o.amp.v;
        float speed[3] = {1, 1, 1}, deep[3] = {1, 1, 1}, slower = 1;
        for (int i = 0; i < many_slots; i++) {  // the ones that move the movers go first
            const Slot& s = slots[i];
            if (s.from >= FROM::L1 && s.from <= FROM::L3) continue;
            float a = s.amt * src[s.from];
            if (s.to >= TO::SPEED1 && s.to <= TO::SPEED3) speed[s.to - TO::SPEED1] *= std::exp2(a * 3);
            if (s.to >= TO::AMOUNT1 && s.to <= TO::AMOUNT3) deep[s.to - TO::AMOUNT1] += a;
            if (s.to == TO::DECAY) slower *= std::exp2(a * 3);
        }
        float rush = front[1], warm = front[3], chills = front[4], tense = front[5], jump = front[6], sweet = front[8];
        for (int i = 0; i < 3; i++) src[FROM::L1 + i] = !(waves_on >> i & 1) ? 0 : lfo(o, i, n, speed[i] * (1 + rush * .6f)) * clamp(deep[i], 0, 2);
        shape(o, slower);
        for (int i = 0; i < n; i++) env[i] = o.amp.step();
        src[FROM::E1] = o.amp.v, src[FROM::E2] = o.mod.run(n), src[FROM::E3] = o.free.run(n);
        for (int i = 0; i < many_slots; i++) {
            const Slot& s = slots[i];
            bool pitch = s.to == TO::A_PITCH || s.to == TO::B_PITCH || s.to == TO::PITCH;
            to[s.to] += (pitch ? s.amt * std::fabs(s.amt) * 24 : s.amt) * src[s.from];
        }
        if (&o == newest) std::memcpy(gm, to, sizeof gm);
        // the pitch
        o.age += sec, o.held_for = gone ? o.held_for + sec : o.held_for * std::exp(-sec * 9);
        float glide = x(DK::glide);
        if (glide > .001f) o.at += (o.to - o.at) * (1 - std::exp(-n * 3.2f / (glide * rate))); else o.at = o.to;
        o.drop *= std::exp(-n * 1.6f / (x(DK::p_time) * rate));
        o.vib += x(DK::vib_rate) * sec, o.vib -= (int)o.vib;
        float wait = x(DK::vib_fade), vib = x(DK::vib) * clamp((o.age - wait * .5f) / std::fmax(.02f, wait * .5f), 0, 1) + wheel_v * .5f + chills * .16f * clamp(o.age - .8f, 0, 1), life = x(DK::life);
        if ((o.n.bits() & 1023) < 1 + (uint32_t)o.fresh * 1023) o.drift = o.n();
        o.wander += (o.drift - o.wander) * std::fmin(1, sec * 2);
        float tight = 1 - std::exp(-o.held_for / 1.5f);  // tension: how far it has wound itself up
        float key = o.at + bent + x(DK::p_amt) * o.drop + std::sin(TAU * o.vib) * vib * vib * .8f + life * (o.tune * .06f + o.wander * .11f) + to[TO::PITCH] + jump * 1.5f * std::exp(-o.age * 11) * std::sin(TAU * 6.5f * o.age - 1.307f);
        const float r = rate * o.os, hz = key_hz(key);
        const int N = n * o.os;
        float A[2][TWICE]{}, B[2][TWICE]{}, ma[TWICE]{}, mb[TWICE]{};

        auto ramp = [&](float& was, float now) { float a = o.fresh ? now : was; was = now; return a; };
        auto one = [&](int first, const int t, float* phase, float& was, float& was_amt, float& was_l, float* L, float* R, float* mono, const float* other, bool needed) {
            float pos = clamp(x(first + 1) + to[t] + (front[2] - .5f) * .26f, 0, 1), amt = clamp(x(first + 3) + to[t + 1], 0, 1), lev = clamp(x(first + 7) + to[t + 2], 0, 1.4f);
            float p0 = ramp(was, pos), a0 = ramp(was_amt, amt), l0 = ramp(was_l, lev);
            if (l0 < .0005f && lev < .0005f && !needed) return;
            int table = pick(first), uni = pick(first + 9);
            bool own = table == Bank::MANY;
            Osc c{own ? mine.table() : Bank::all().table(table), own ? 3.f : Bank::FRAMES - 1.f, pick(first + 2), uni, hz * semis(x(first + 4) * 12 + x(first + 5) + x(first + 6) / 100 + to[t + 3]), p0, pos, a0, amt, l0, lev,
                  x(first + 8) + to[t + 5], clamp(x(first + 10) + to[t + 4] + (uni > 1 ? rush * .22f + tense * .12f * tight : 0), 0, 1.3f), clamp(x(first + 11) + rush * .2f, 0, 1.2f), x(first + 12), other};
            oscillator(c, phase, L, R, mono, N, r);
        };
        auto a = [&](const float* other, bool needed) { one(DK::a_table, TO::A_POS, o.pa, o.was_a, o.amt_a, o.la, A[0], A[1], ma, other, needed); };
        auto b = [&](const float* other, bool needed) { one(DK::b_table, TO::B_POS, o.pb, o.was_b, o.amt_b, o.lb, B[0], B[1], mb, other, needed); };
        bool a_hears = pick(DK::a_warp) >= FM, b_hears = pick(DK::b_warp) >= FM;
        if (a_hears) b(o.heard_a, true), a(mb, b_hears); else a(nullptr, b_hears), b(ma, false);
        if (b_hears) std::memcpy(o.heard_a, ma, sizeof ma);

        float ln = clamp(x(DK::noise) + to[TO::NOISE] + tense * tight * .10f, 0, 1), l0 = ramp(o.ln, ln);
        if (l0 > .0005f || ln > .0005f) hiss(o, A[0], A[1], N, r, l0, ln, hz);
        float ls = clamp(x(DK::sub) + to[TO::SUB], 0, 1), s0 = ramp(o.ls, ls), S[TWICE];
        bool subbed = s0 > .0005f || ls > .0005f;
        if (subbed) {
            float st = hz * semis((pick(DK::sub_oct) - 2) * 12.f) / r, dl = (ls - s0) / N;
            const int m = Bank::pick(st), M = Bank::size(m);
            const float* t = Bank::all().table(0) + pick(DK::sub_wave) * 5 * Bank::FRAME + Bank::start(m);
            for (int i = 0; i < N; i++, s0 += dl) { float q = o.ps * M; int k = (int)q; S[i] = (t[k] + (t[k + 1] - t[k]) * (q - k)) * s0 * .9f, o.ps += st, o.ps -= (int)o.ps; }
            if (pick(DK::sub_way)) for (int i = 0; i < N; i++) A[0][i] += S[i], A[1][i] += S[i];
        }
        // the filters
        float more = (front[2] - .5f) * 2.4f + rush * .7f + tense * (tight * 4 - 1.7f) + jump * 1.6f * std::exp(-o.age * 9);
        float cut1 = std::log2(x(DK::f_cut)) + x(DK::f_env) * 8 * src[FROM::E2] + x(DK::f_key) * (key - 60) / 12 + to[TO::CUT1] * 6;
        float cut2 = std::log2(x(DK::f2_cut)) + x(DK::f2_env) * 8 * src[FROM::E2] + x(DK::f2_key) * (key - 60) / 12 + to[TO::CUT2] * 6;
        int t1 = pick(DK::f_type), t2 = pick(DK::f2_type), way = pick(DK::route);
        auto moves = [&](int t) { return t == COMB || t == HOLLOW ? 0 : t == HIGH12 || t == HIGH24 ? more * .3f : more; };  // a comb is in tune: leave it there
        cut1 += moves(t1), cut2 += moves(t2);
        float push = to[TO::DRIVE_F], bite = tense * (.34f + .2f * tight);
        float q1 = clamp(x(DK::f_res) + to[TO::RES1] + bite, 0, 1), q2 = clamp(x(DK::f2_res) + to[TO::RES2] + bite * .5f, 0, 1), d1 = clamp(x(DK::f_drive) + push, 0, 1), d2 = clamp(x(DK::f2_drive) + push, 0, 1);
        if (way != 2) for (int c = 0; c < 2; c++) for (int i = 0; i < N; i++) A[c][i] += B[c][i];
        if (way == 1) std::memcpy(B, A, sizeof A);
        o.f1.run(t1, A[0], A[1], N, cut1, q1, d1, r);
        if (way) {
            o.f2.run(t2, B[0], B[1], N, cut2, q2, d2, r);
            float m = x(DK::f_mix), ga = way == 2 ? 1 : std::cos(m * PI / 2) * 1.2f, gb = way == 2 ? 1 : std::sin(m * PI / 2) * 1.2f;
            for (int c = 0; c < 2; c++) for (int i = 0; i < N; i++) A[c][i] = A[c][i] * ga + B[c][i] * gb;
        } else o.f2.run(t2, A[0], A[1], N, cut2, q2, d2, r);
        if (subbed && !pick(DK::sub_way)) for (int i = 0; i < N; i++) A[0][i] += S[i], A[1][i] += S[i];
        if (o.os == 2) o.half.run(0, A[0], n), o.half.run(1, A[1], n);
        // the small things on top: sweet's bells, and the light behind chills
        if (sweet > .001f || chills > .001f) {
            float dx = clamp(1.4f - hz / 2600, .15f, 1), rise = (1 - std::exp(-o.age * .9f)) * chills * .17f * dx, s1 = sweet * .36f * dx * (std::exp(-o.age * 2) + .14f), s2 = sweet * .22f * dx * std::exp(-o.age * 4.5f);
            float st = hz / rate, *g = o.ghost;
            for (int i = 0; i < n; i++) {
                float e = std::sin(TAU * g[0]) * s1 + std::sin(TAU * 2 * g[0]) * s2, u = std::sin(TAU * g[1]) + .5f * std::sin(TAU * g[2]), w = std::sin(TAU * g[3]) + .5f * std::sin(TAU * g[2] + 1.6f);
                A[0][i] += e + u * rise, A[1][i] += e + w * rise;
                g[0] += 2 * st, g[1] += 1.9985f * st, g[2] += 3 * st, g[3] += 2.0015f * st;
                for (int k = 0; k < 4; k++) g[k] -= (int)g[k];
            }
        }
        float touch = mix(1, std::pow(o.vel, 1.4f), x(DK::vel)), level = clamp(1 + to[TO::VOLUME], 0, 2) * (1 - tense * (.3f + .7f * tight) * .5f * (.5f + .5f * std::sin(TAU * o.tremble)));
        o.tremble += (3 + 9 * tight) * sec, o.tremble -= (int)o.tremble;
        float pan = clamp(to[TO::PAN] + life * o.side * .25f, -1, 1), gl = touch * level * std::sqrt(1 - pan), gr = touch * level * std::sqrt(1 + pan), a0 = ramp(o.gl, gl), b0 = ramp(o.gr, gr), da = (gl - a0) / n, db_ = (gr - b0) / n;
        for (int i = 0; i < n; i++, a0 += da, b0 += db_) bl[i] += A[0][i] * env[i] * a0 * .42f, br[i] += A[1][i] * env[i] * b0 * .42f;
        if (float hard = x(DK::snap); hard > .001f && o.age < .12f) {  // the tick
            float far = x(DK::snap_tone), fall = mix(.011f, .0035f, far), t = o.age - sec, g = hard * hard * 1.3f * std::pow(o.vel, 1.3f);
            o.tick.set(clamp(500 * std::exp2(far * 3.7f + (o.at - 60) / 30), 100, 15000), mix(1.1f, 2.2f, far), rate);
            for (int i = 0; i < n; i++, t += 1 / rate) { float s = o.tick(o.n()).band * std::exp(-t / fall) * std::fmin(1, t * 3000) * g; bl[i] += s, br[i] += s; }
        }
        if (o.amp.stage == Curve::IDLE && env[n - 1] <= 0) o.on = false;
        if (&o == newest) {
            pic[0] = o.was_a, pic[1] = o.was_b, pic[2] = clamp((cut1 - 5) / 9.3f, 0, 1), pic[4] = clamp(o.at / 96, 0, 1), pic[5] = src[FROM::L1] * .5f + .5f;
        }
        pic[3] = std::fmax(pic[3], o.amp.v), o.fresh = false;
    }

    void run(const float* const*, float** out, int n, const Timing& t) override {
        look();
        per_sample = t.tempo / 60 / sr;
        if (t.playing) free_beat = t.beat;
        for (int at = 0; at < n; at += CHUNK) {
            int m = std::min(CHUNK, n - at);
            beat_at = free_beat, free_beat += m * per_sample;
            bent += (bend_to - bent) * .1f;
            for (int i = 1; i <= 8; i++) front[i] += (x(i) - front[i]) * std::fmin(1, m * 60 / rate);
            for (int i = 0; i < 3; i++) if ((laps_free[i] += x(DK::l1_rate + i * 6) * m / rate) >= 1) laps_free[i] -= (int)laps_free[i], laps_n[i]++;
            std::memset(bl, 0, sizeof bl), std::memset(br, 0, sizeof br);
            if (pick(DK::arp)) arpeggio(m * per_sample); else if (last_many) lift_arp();
            bool any = false;
            pic[3] = 0;
            for (Voice& o : v) if (o.on) voice(o, m), any = true;
            if (swapped) seam[0] = left_off[0] - bl[0], seam[1] = left_off[1] - br[0], swapped = false;
            if (std::fabs(seam[0]) + std::fabs(seam[1]) > 1e-6f) {  // carry on from where the old wave was, so drawing never clicks
                const float fade = std::exp(-1 / (.003f * rate));
                for (int i = 0; i < m; i++) bl[i] += seam[0], br[i] += seam[1], seam[0] *= fade, seam[1] *= fade;
            }
            left_off[0] = bl[m - 1], left_off[1] = br[m - 1];
            quiet = any ? 0 : quiet + m;
            if (quiet < rate * 14) { if (slept) wake(); effects(bl, br, m, t); } else slept = true;
            for (int i = 0; i < m; i++) out[0][at + i] = bl[i], out[1][at + i] = br[i];
        }
        beat = (float)free_beat;
        for (int i = 0; i < 6; i++) extra[i] = pic[i];
        extra[6] = pick(DK::a_table) / 25.f, extra[7] = clamp(x(DK::b_level) + gm[TO::B_LEVEL], 0, 1);
        show(out[0], out[1], n);
    }

    void wake() {  // the first note must not hear the knobs still sliding over from the last preset
        slept = false, shine.fresh(), gl.env = 0;
        g_vol.v = db(x(DK::volume)), g_width.v = x(DK::width), g_anchor.v = x(DK::anchor), g_glue.v = x(DK::glue), g_pol.v = x(DK::polish), g_drive.v = x(DK::drive), g_crush.v = x(DK::crush);
        g_cho.v = x(DK::chorus), g_pha.v = x(DK::phaser), g_del.v = x(DK::delay), g_fb.v = x(DK::d_fb), g_rev.v = x(DK::rev), g_shim.v = x(DK::shimmer), g_pump.v = x(DK::pump), g_mid.v = db(x(DK::mid)) - 1;
    }
    void effects(float* l, float* r, int n, const Timing& t) {
        float rush = front[1], bright = (front[2] - .5f) * 2, warm = front[3], chills = front[4], jump = front[6], space = front[7], sweet = front[8];
        auto with = [&](int k, int to, float more) { return clamp(x(k) + gm[to] + more, 0, 1); };
        int dt = pick(DK::drive_type);
        static const float every[] = {1, 2, .5f, .25f};
        float sec = (float)(60 / t.tempo), beats = every[pick(DK::pump_rate)], lc = x(DK::locut);
        float drive = with(DK::drive, TO::DRIVE, rush * .20f + warm * .16f + std::fmax(0, bright) * .10f), polish = with(DK::polish, TO::POLISH, rush * .5f), chorus = with(DK::chorus, TO::CHORUS, sweet * .34f), phase = with(DK::phaser, TO::PHASER, 0);
        float echo = with(DK::delay, TO::ECHO, space * .24f), rev = with(DK::rev, TO::REVERB, space * .5f + chills * .22f), shimmer = with(DK::shimmer, TO::SHIMMER, chills * .75f), wide = with(DK::width, TO::WIDTH, space * .12f + rush * .08f), pump = clamp(x(DK::pump) + jump * .7f, 0, 1);
        float vol = db(x(DK::volume)), mid = db(x(DK::mid)) - 1, dip = db(-7 * sweet) - 1, time = echo_beats(pick(DK::d_time)) * sec;
        for (int c = 0; c < 2; c++) lo[c].set(x(DK::low) + 5 * warm, 180, rate, false), hi[c].set(x(DK::high) + 8 * bright - 5 * warm, 4200, rate, true), cut_[c].set(lc, .7f, rate), bell[c].set(x(DK::mid_f), .9f, rate);
        bool lows = std::fabs(lo[0].gain - 1) > .001f, highs = std::fabs(hi[0].gain - 1) > .001f;
        Hall::Set rs;
        rs.size = clamp(x(DK::rev_size) + space * .25f, 0, 1), rs.decay = .5f * std::exp2(rs.size * 4.7f), rs.tone = x(DK::rev_tone), rs.pre = .014f, room.set(rs);
        for (int i = 0; i < n; i++) {
            float a = dc[0].hp(l[i]), b = dc[1].hp(r[i]), k = g_drive(drive);
            if (k > .002f) drv.run(a, b, dt, k);
            k = g_crush(x(DK::crush));
            if (k > .002f) cr.run(a, b, k, k * .7f);
            if (lows) a = lo[0](a), b = lo[1](b);
            if (highs) a = hi[0](a), b = hi[1](b);
            if ((k = g_mid(mid)) > .001f || k < -.001f) a += bell[0](a).band * bell[0].k * k, b += bell[1](b).band * bell[1].k * k;
            if ((k = g_edge(dip)) < -.001f) a += edge[0](a).band * edge[0].k * k, b += edge[1](b).band * edge[1].k * k;
            if (lc > 11) a = cut_[0](a).high, b = cut_[1](b).high;
            if ((k = g_pol(polish)) > .002f) shine.run(a, b, k);
            if ((k = g_cho(chorus)) > .002f) cho.run(a, b, k, x(DK::cho_rate));
            if ((k = g_pha(phase)) > .002f) pha.run(a, b, k, x(DK::pha_rate), rate);
            float wet = g_del(echo), fb = g_fb(x(DK::d_fb));
            if (wet > .001f) { float ea, eb; ech.run(a, b, ea, eb, time, time, fb * .92f, x(DK::d_tone), 0, x(DK::d_cross)), a += ea * wet, b += eb * wet; }
            wet = g_rev(rev);
            float glow = g_shim(shimmer);
            if (wet > .001f) { float ra, rb; room.run(a, b, ra, rb, glow), a = a * (1 - wet * .35f) + ra * wet * .72f, b = b * (1 - wet * .35f) + rb * wet * .72f; }
            if ((k = g_pump(pump)) > .002f) { double at = (beat_at + i * per_sample) / beats; float d = 1 - k * (1 - duck((float)(at - std::floor(at)), .45f)); a *= d, b *= d; }
            if ((k = g_glue(x(DK::glue))) > .002f) gl.run(a, b, k, rate);
            float side = (a - b) * g_width(wide), m = (a + b) * .5f;
            if ((k = g_anchor(x(DK::anchor))) > .002f) side = mix(side, anchor(side).high, k);
            float g = g_vol(vol);
            l[i] = ceiling((m + side) * g), r[i] = ceiling((m - side) * g);
        }
    }
};

}  // namespace

Engine* make_dopamine(const Def& d) { return new Dopamine(d); }
