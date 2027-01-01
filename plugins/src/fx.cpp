// The effects: Halo, Boomerang, Juicer, Pulp, Breather, Drift, Timepeel and the recorder Take One.
#include "dsp.h"
#include "engine.h"
#include "fx.h"
#ifdef _WIN32
#include <windows.h>
#include <shlobj.h>
#undef OUT  // Windows has its own idea of this word
#undef IN
#endif
#include <condition_variable>
#include <cstdio>
#include <ctime>
#include <mutex>
#include <string>
#include <thread>
#ifdef __APPLE__
#include <sys/stat.h>
#include <cstdlib>
#endif
#include <cstring>

Engine* make_synth(const Def& d);
Engine* make_beatmaker(const Def& d);
Engine* make_mix(const Def& d);
Engine* make_voicenox(const Def& d);
Engine* make_dopamine(const Def& d);
Engine* make_pitch(const Def& d);

namespace {

struct Follow {  // how loud something is, quickly up and slowly down
    float v = 0;
    float operator()(float x, float up, float down) { x = std::fabs(x); return v += (x - v) * (x > v ? up : down); }
};

// ── Halo: rooms, halls and shimmer ───────────────────────────────────────────
struct Halo final : Fx {
    using Fx::Fx;
    enum { MIX = 1, SIZE, DECAY, PRE, TONE, LOCUT, SHIMMER, MOVE, DUCK, WIDTH, FREEZE };
    Room room; Svf cut[2]; Follow env; Glide g_mix, g_width; Room::Set s;
    void setup() override { room.size(rate), g_mix.rate(sr), g_width.rate(sr); }
    void reset() override { room.clear(); }
    double tail() const override { return 12; }
    void block(int, const Timing&) override {
        s.size = x(SIZE), s.decay = x(DECAY), s.tone = x(TONE), s.shimmer = x(SHIMMER), s.pre = x(PRE), s.move = x(MOVE) * 1.6f, s.freeze = pick(FREEZE) != 0;
        for (auto& c : cut) c.set(x(LOCUT), .7f, rate);
        extra[0] = env.v;
    }
    void one(float& l, float& r, const Timing&, double) override {
        float a, b, m = g_mix(x(MIX)), w = g_width(x(WIDTH));
        room.run(cut[0](l).high, cut[1](r).high, a, b, s);
        float d = 1 - x(DUCK) * clamp(env((l + r) * .5f, 60 / rate, 4 / rate) * 3.2f, 0, .94f), mid = (a + b) * .5f, side = (a - b) * .5f * w;
        a = (mid + side) * d * .8f, b = (mid - side) * d * .8f;
        float dry = std::fmin(1, 2 - 2 * m), wet = std::fmin(1, 2 * m);
        l = ceiling(l * dry + a * wet), r = ceiling(r * dry + b * wet);
    }
};

// ── Boomerang: echoes in time, side to side, backwards ───────────────────────
struct Boomerang final : Fx {
    using Fx::Fx;
    enum { MIX = 1, TIME, TIME_R, FB, TONE, GRIT, WOW, CROSS, BACK, SMEAR, DUCK };
    Echo echo; Line rev[2]; Room room; Room::Set s; Follow env; Glide g_mix, g_back, g_smear, g_fb;
    float rp = 0, w = 0, tl = .3f, tr = .3f;
    void setup() override { echo.size(rate), room.size(rate); for (auto& l : rev) l.size((int)(rate * 8.2f)); for (Glide* g : {&g_mix, &g_back, &g_smear, &g_fb}) g->rate(sr); }
    void reset() override { echo.clear(), room.clear(); for (auto& l : rev) l.clear(); }
    double tail() const override { return 14; }
    void block(int, const Timing& t) override {
        float sec = (float)(60 / t.tempo);
        tl = echo_beats(pick(TIME)) * sec, tr = pick(TIME_R) ? echo_beats(pick(TIME_R) - 1) * sec : tl;
        s.size = .5f, s.decay = 1.2f, s.tone = .6f, s.move = .6f;
        extra[0] = env.v;
    }
    void one(float& l, float& r, const Timing&, double) override {
        float m = g_mix(x(MIX)), back = g_back(x(BACK)), a, b;
        w += .7f / rate, w -= (int)w;
        rev[0].put(l), rev[1].put(r);
        float in[2] = {l, r};
        if (back > .001f) {  // two heads running backwards over what was just played, fading into each other
            float len = std::fmin(tl, 4.f) * rate;
            rp += 1 / len, rp -= (int)rp;
            float q = rp + .5f;
            q -= (int)q;
            for (int c = 0; c < 2; c++) in[c] = mix(in[c], rev[c].get(2 + rp * len * 2) * std::sin(PI * rp) + rev[c].get(2 + q * len * 2) * std::sin(PI * q), back);
        }
        echo.run(in[0], in[1], a, b, tl, tr, g_fb(x(FB)) * .98f, x(TONE), x(GRIT), x(CROSS), x(WOW) * x(WOW) * rate * .004f * (1 + std::sin(TAU * w)));
        if (float sm = g_smear(x(SMEAR)); sm > .001f) { float ra, rb; room.run(a, b, ra, rb, s), a = mix(a, ra, sm * .8f), b = mix(b, rb, sm * .8f); }
        float d = 1 - x(DUCK) * clamp(env((l + r) * .5f, 60 / rate, 5 / rate) * 3.2f, 0, .94f), dry = std::fmin(1, 2 - 2 * m), wet = std::fmin(1, 2 * m) * d;
        l = ceiling(l * dry + a * wet), r = ceiling(r * dry + b * wet);
    }
};

// ── Juicer: three bands, lifted from below and held from above ───────────────
struct Juicer final : Fx {
    using Fx::Fx;
    enum { JUICE = 1, LOW, MID, HIGH, SPEED, CLIP, WIDTH, MONO, MIX, OUT };
    struct Split {  // 24 dB apart, and the bands add up to flat
        Svf a[2], b[2];
        void set(float hz, float rate) { for (auto& f : a) f.set(hz, .7071f, rate); for (auto& f : b) f.set(hz, .7071f, rate); }
        void operator()(float x, float& low, float& high) { low = a[1](a[0](x).low).low, high = b[1](b[0](x).high).high; }
    } s1[2], s2[2], fix[2];
    float env[3]{}, gain[3]{1, 1, 1};
    Drive drv; Svf bass; Glide g_out, g_mix, g_width;
    void setup() override {
        for (int c = 0; c < 2; c++) s1[c].set(150, rate), s2[c].set(2600, rate), fix[c].set(2600, rate);
        drv.rate(rate), bass.set(130, .7f, rate), g_out.rate(sr), g_mix.rate(sr), g_width.rate(sr), g_out.v = 1;
    }
    void block(int, const Timing&) override { for (int i = 0; i < 3; i++) extra[i] = gain[i]; }
    void one(float& l, float& r, const Timing&, double) override {
        float in[2] = {l, r}, band[3][2], o[2]{}, juice = x(JUICE), sp = std::exp2((x(SPEED) - .5f) * 5);
        for (int c = 0; c < 2; c++) {
            float low, rest, mid, high, la, lb;
            s1[c](in[c], low, rest), s2[c](rest, mid, high), fix[c](low, la, lb);  // the low band turns the same way as the others
            band[0][c] = la + lb, band[1][c] = mid, band[2][c] = high;
        }
        static const float up[3] = {28, 55, 110}, down[3] = {3.2f, 6, 11}, lift[3] = {1.55f, 1.5f, 2.1f};
        for (int i = 0; i < 3; i++) {
            float p = std::fmax(std::fabs(band[i][0]), std::fabs(band[i][1]));
            env[i] += (p - env[i]) * std::fmin(1, (p > env[i] ? up[i] : down[i]) * sp / rate);
            float d = 20 * std::log10(env[i] + 1e-5f), a = juice * x(LOW + i) * 2, g = 0;
            if (d > -20) g = (-20 - d) * .72f;
            else if (d < -30 && d > -78) g = (-30 - d) * .45f * clamp((d + 78) / 14, 0, 1);
            float to = db(clamp(g, -30, 20) * std::fmin(a, 1.3f)) * mix(1, lift[i], std::fmin(a, 1));
            gain[i] += (to - gain[i]) * .004f;
            for (int c = 0; c < 2; c++) o[c] += band[i][c] * gain[i];
        }
        if (x(CLIP) > .002f) drv.run(o[0], o[1], 0, x(CLIP) * .8f);
        float mid = (o[0] + o[1]) * .5f, side = (o[0] - o[1]) * g_width(x(WIDTH)), m = g_mix(x(MIX)), g = g_out(db(x(OUT)));
        if (x(MONO) > .001f) side -= bass(side).low * x(MONO);
        l = ceiling(mix(l, mid + side, m) * g), r = ceiling(mix(r, mid - side, m) * g);
    }
};

// ── Pulp: drive and crush ────────────────────────────────────────────────────
struct Pulp final : Fx {
    using Fx::Fx;
    enum { TYPE = 1, DRIVE, BIAS, BITS, RATE, LOCUT, HICUT, MIX, OUT };
    ::Drive drv; Crush cr; Svf lo[2], hi[2]; Glide g_drive, g_mix, g_out;
    void setup() override { drv.rate(rate), g_drive.rate(sr), g_mix.rate(sr), g_out.rate(sr), g_out.v = 1; }
    void block(int, const Timing&) override { for (int c = 0; c < 2; c++) lo[c].set(x(LOCUT), .7f, rate), hi[c].set(x(HICUT), .7f, rate); }
    void one(float& l, float& r, const Timing&, double) override {
        float a = l, b = r, d = g_drive(x(DRIVE));
        drv.run(a, b, pick(TYPE), d, x(BIAS) * .8f), cr.run(a, b, x(BITS), x(RATE));
        if (x(LOCUT) > 21) a = lo[0](a).high, b = lo[1](b).high;
        if (x(HICUT) < 19500) a = hi[0](a).low, b = hi[1](b).low;
        float m = g_mix(x(MIX)), g = g_out(db(x(OUT)));
        l = ceiling(mix(l, a, m) * g), r = ceiling(mix(r, b, m) * g);
    }
};

// ── Breather: the pump of a sidechain, without one ───────────────────────────
struct Breather final : Fx {
    using Fx::Fx;
    enum { DEPTH = 1, RATE, HOLD, CURVE, SHIFT, LOWS, DARK, SMOOTH, MIX };
    Svf split[2], dark[2]; float g = 1;
    void setup() override { for (auto& s : split) s.set(170, .6f, rate); }
    void one(float& l, float& r, const Timing&, double at) override {
        static const float every[] = {1, 2, 4, .5f, 1 / 3.f, .25f};
        double p = at / every[pick(RATE)] - x(SHIFT);
        p -= std::floor(p);
        float to = duck((float)p, x(CURVE), x(HOLD) * .6f), k = 1 - std::exp(-1 / (rate * mix(.0008f, .03f, x(SMOOTH))));
        g += (to - g) * k;
        float gone = 1 - x(DEPTH) * (1 - g), a = l * gone, b = r * gone;
        if (x(LOWS) > .001f) a = mix(a, l - split[0](l).low * (1 - gone), x(LOWS)), b = mix(b, r - split[1](r).low * (1 - gone), x(LOWS));
        if (x(DARK) > .001f) {
            float hz = 20000 * std::exp2(-7 * x(DARK) * x(DEPTH) * (1 - g));
            dark[0].set(hz, .8f, rate), dark[1].set(hz, .8f, rate), a = dark[0](a).low, b = dark[1](b).low;
        }
        l = mix(l, a, x(MIX)), r = mix(r, b, x(MIX)), extra[0].store(gone, std::memory_order_relaxed), extra[1].store((float)p, std::memory_order_relaxed);
    }
};

// ── Drift: chorus, tape and age ──────────────────────────────────────────────
struct Drift final : Fx {
    using Fx::Fx;
    enum { MIX = 1, CHORUS, RATE, WOW, FLUTTER, PHASER, AGE, DUST, WIDTH, OUT };
    Chorus cho; Phaser pha; Tape tape; Dust dust; ::Drive drv; Svf lo[2], hi[2]; Glide g[8];
    float idle = 1e9f, spins = 0;  // seconds since something came in; the record turns while there's music
    void setup() override { cho.size(rate), tape.size(rate), dust.rate(rate), drv.rate(rate); for (auto& o : g) o.rate(sr, 25); g[7].v = 1; }
    void reset() override { cho.clear(), tape.clear(), idle = 1e9f, spins = 0; }
    void block(int, const Timing&) override { float a = x(AGE); for (int c = 0; c < 2; c++) hi[c].set(20000 * std::exp2(-3.3f * a), .6f, rate), lo[c].set(20 + 260 * a * a, .7f, rate); }
    void one(float& l, float& r, const Timing&, double) override {
        float a = l, b = r, age = g[0](x(AGE)), d = x(DUST), k;
        if (std::fabs(l) + std::fabs(r) > 1e-4f) idle = 0; else idle += 1 / rate;
        spins += ((idle < 2.5f) - spins) * (idle < 2.5f ? 40 : 3) / rate;
        if (d > .001f && spins > 1e-4f) { float s = dust.run(d) * spins; a += s, b += s * .9f; }
        if (age > .002f) drv.run(a, b, 0, age * .45f), a = hi[0](lo[0](a).high).low, b = hi[1](lo[1](b).high).low;
        tape.run(a, b, g[1](x(WOW)), g[2](x(FLUTTER)));
        if ((k = g[3](x(CHORUS))) > .002f) cho.run(a, b, k, x(RATE));
        if ((k = g[4](x(PHASER))) > .002f) pha.run(a, b, k, x(RATE) * .5f, rate);
        float mid = (a + b) * .5f, side = (a - b) * .5f * (x(WIDTH) * 2), m = g[6](x(MIX)), o = g[7](db(x(OUT)));
        // under half, the untouched sound stays; over half it's only the tape
        l = ceiling((l * std::fmin(1, 2 - 2 * m) + (mid + side) * std::fmin(1, 2 * m)) * mix(1, .72f, 1 - std::fabs(2 * m - 1)) * o);
        r = ceiling((r * std::fmin(1, 2 - 2 * m) + (mid - side) * std::fmin(1, 2 * m)) * mix(1, .72f, 1 - std::fabs(2 * m - 1)) * o);
    }
};

// ── Timepeel: 32 steps that jump back, change speed and shut the sound ───────
struct Timepeel final : Fx {
    using Fx::Fx;
    enum { MIX = 1, LENGTH, TIME_AMT, GATE_AMT, SMOOTH, TONE, SWING, HOLD, OUT, T, R = T + 32, V = R + 32 };
    std::vector<float> tape[2];
    long long head = 0;
    int step = -1;
    double back = 0, was = 0;  // how far behind now it plays, in samples
    float fade = 0, gate = 1, speed = 1; Glide g_mix, g_out, g_speed; Svf dull[2];
    void setup() override {
        for (auto& t : tape) t.assign((size_t)(sr * 13), 0);
        g_mix.rate(sr), g_out.rate(sr), g_speed.rate(sr, 6), g_mix.v = g_out.v = g_speed.v = 1, head = 0, step = -1, back = 0;
    }
    void reset() override { for (auto& t : tape) std::fill(t.begin(), t.end(), 0.f); step = -1, back = 0; }
    float read(int c, double at) const {
        if (at < 0) return 0;
        long long i = (long long)at;
        float f = (float)(at - i);
        long long n = (long long)tape[c].size();
        if (i + 2 >= head || head - i > n - 4) return tape[c][(size_t)(((i >= head ? head - 1 : i) % n + n) % n)] * (head - i > n - 4 ? 0 : 1);
        float a = tape[c][(size_t)((i - 1 + n) % n)], b = tape[c][(size_t)(i % n)], d = tape[c][(size_t)((i + 1) % n)], e = tape[c][(size_t)((i + 2) % n)];
        return b + .5f * f * (d - a + f * (2 * a - 5 * b + 4 * d - e + f * (3 * (b - d) + e - a)));
    }
    double behind = 0;  // Hold: how far past the last thing recorded we are
    void one(float& l, float& r, const Timing& t, double at) override {
        static const float beats[] = {2, 4, 8};
        double len = beats[pick(LENGTH)], one_step = len / 32, in = at / len;
        in = (in - std::floor(in)) * 32;
        int n = std::min(31, (int)in);
        if (x(SWING) > .001f && (n & 1) && in - n < x(SWING)) n--;  // the off steps come late
        double samples = one_step * 60 / t.tempo * sr;
        bool hold = pick(HOLD) != 0;
        long long size = (long long)tape[0].size();
        if (!hold) { tape[0][(size_t)(head % size)] = l, tape[1][(size_t)(head % size)] = r, head++, behind = 0; }
        else behind += 1;
        if (n != step) {
            step = n;
            int jump = (int)std::round(val[T + n]);
            if (jump >= 0) { double to = jump * samples * x(TIME_AMT); if (std::fabs(to - back) > 3) was = back, fade = 1, back = to; else back = to; }
        }
        speed = g_speed(mix(1, x(R + n), x(TIME_AMT)));
        back += 1 - speed, was += 1 - speed;
        back = back < 0 ? 0 : back > sr * 12.5 ? sr * 12.5 : back, was = was < 0 ? 0 : was > sr * 12.5 ? sr * 12.5 : was;
        double loop = len * 60 / t.tempo * sr, now = (double)head - 1 + (hold ? std::fmod(behind, loop) - loop : 0);
        float a = read(0, now - back), b = read(1, now - back);
        if (fade > 0) {
            float f = .5f - .5f * std::cos(PI * fade);
            a = mix(a, read(0, now - was), f), b = mix(b, read(1, now - was), f), fade -= 1 / (rate * mix(.0015f, .02f, x(SMOOTH)));
        }
        if (x(TONE) > .001f) { float hz = 20000 * std::exp2(-5 * x(TONE) * (1 - std::fmin(1, std::fabs(speed)))); dull[0].set(hz, .7f, rate), dull[1].set(hz, .7f, rate), a = dull[0](a).low, b = dull[1](b).low; }
        gate += (mix(1, x(V + n), x(GATE_AMT)) - gate) * (1 - std::exp(-1 / (rate * mix(.0004f, .03f, x(SMOOTH) * x(SMOOTH)))));
        float m = g_mix(x(MIX)), o = g_out(db(x(OUT)));
        l = mix(l, a * gate, m) * o, r = mix(r, b * gate, m) * o;
        extra[0].store((float)(in / 32), std::memory_order_relaxed), extra[1].store((float)(back / samples), std::memory_order_relaxed), extra[2].store(gate, std::memory_order_relaxed);
    }
};

#if defined(_WIN32) || defined(__APPLE__)
// ── Take One: a vocal chain that records, and keeps the last minute anyway ───
#ifdef __APPLE__
using Path = std::string;
Path recordings() {
    if (const char* set = getenv("FRUITYLANG_RECORDINGS")) return set;
    Path at = Path(getenv("HOME") ? getenv("HOME") : "/tmp") + "/FruityLang";
    mkdir(at.c_str(), 0755), at += "/Recordings", mkdir(at.c_str(), 0755);
    return at;
}
#else
using Path = std::wstring;
Path recordings() {
    PWSTR home = nullptr;
    wchar_t set[300];  // the tests keep theirs elsewhere
    if (DWORD n = GetEnvironmentVariableW(L"FRUITYLANG_RECORDINGS", set, 300); n && n < 300) return set;
    std::wstring at;
    if (SHGetKnownFolderPath(FOLDERID_Profile, 0, nullptr, &home) == S_OK) at = std::wstring(home) + L"\\FruityLang";
    CoTaskMemFree(home);
    CreateDirectoryW(at.c_str(), nullptr), at += L"\\Recordings", CreateDirectoryW(at.c_str(), nullptr);
    return at;
}
#endif
struct Wav {  // 24-bit, written as it goes; the header is right after every write
    FILE* f = nullptr;
    uint32_t bytes = 0;
    bool open(const Path& path, uint32_t rate) {
#ifdef __APPLE__
        f = fopen(path.c_str(), "wb");
#else
        f = _wfopen(path.c_str(), L"wb");
#endif
        if (!f) return false;
        bytes = 0;
        uint32_t per = rate * 6, sixteen = 16;
        uint16_t form = 1, ch = 2, align = 6, bits = 24;
        uint32_t zero = 0;
        fwrite("RIFF", 1, 4, f), fwrite(&zero, 4, 1, f), fwrite("WAVEfmt ", 1, 8, f), fwrite(&sixteen, 4, 1, f), fwrite(&form, 2, 1, f), fwrite(&ch, 2, 1, f), fwrite(&rate, 4, 1, f), fwrite(&per, 4, 1, f);
        fwrite(&align, 2, 1, f), fwrite(&bits, 2, 1, f), fwrite("data", 1, 4, f), fwrite(&zero, 4, 1, f);
        return true;
    }
    void put(const float* lr, size_t frames) {
        std::vector<uint8_t> raw(frames * 6);
        for (size_t i = 0; i < frames * 2; i++) { int v = (int)std::lround(clamp(lr[i], -1, 1) * 8388607); raw[i * 3] = (uint8_t)v, raw[i * 3 + 1] = (uint8_t)(v >> 8), raw[i * 3 + 2] = (uint8_t)(v >> 16); }
        fwrite(raw.data(), 1, raw.size(), f), bytes += (uint32_t)raw.size();
        uint32_t all = bytes + 36;
        fseek(f, 4, SEEK_SET), fwrite(&all, 4, 1, f), fseek(f, 40, SEEK_SET), fwrite(&bytes, 4, 1, f), fseek(f, 0, SEEK_END), fflush(f);
    }
    void close() { if (f) fclose(f); f = nullptr; }
};

struct Bell {  // wakes the one who waits for it, also when it rang before
    std::mutex m;
    std::condition_variable c;
    bool rang = false;
    void ring() { { std::lock_guard hold(m); rang = true; } c.notify_one(); }
    void wait(int ms) { std::unique_lock hold(m); c.wait_for(hold, std::chrono::milliseconds(ms), [this] { return rang; }), rang = false; }
};
struct TakeOne final : Fx {
    using Fx::Fx;
    enum { REC = 1, FOLLOW, GRAB, GAIN, GATE, LOCUT, DEESS, LEVEL, WARM, AIR, ROOM, PRINT, MONITOR };
    Svf cut[2], ess[2]; Shelf air[2]; ::Drive drv; Room room; Room::Set rs; Follow env, sib, loud; Glide g_gain, g_mon;
    float open = 1, press = 1;
    // the last minute, always; the writer reads from it on its own thread
    std::vector<float> ring;
    size_t frames = 0;
    std::atomic<uint64_t> head{0}, from{0}, until{0}, grab_at{0};
    std::atomic<bool> live{false}, quit{false};
    std::thread writer;
    Bell wake;
    void setup() override {
        halt(), frames = (size_t)(sr * 64), ring.assign(frames * 2, 0), head = 0, live = false;
        drv.rate(rate), room.size(rate), g_gain.rate(sr), g_mon.rate(sr), g_gain.v = 1, g_mon.v = 1;
        for (auto& e : ess) e.set(6400, .8f, rate);
        quit = false, writer = std::thread([this] { write(); });
    }
    void halt() { if (writer.joinable()) quit = true, wake.ring(), writer.join(); }
    ~TakeOne() override { halt(); }
    Path name(const char* kind) {
        std::time_t now = std::time(nullptr);
        std::tm t = *std::localtime(&now);
        char s[96];
        snprintf(s, sizeof s, "/%s %04d-%02d-%02d %02d-%02d-%02d.wav", kind, t.tm_year + 1900, t.tm_mon + 1, t.tm_mday, t.tm_hour, t.tm_min, t.tm_sec);
        return recordings() + Path(s, s + strlen(s));
    }
    void copy(Wav& w, uint64_t a, uint64_t b) {
        while (a < b) { size_t at = (size_t)(a % frames), n = (size_t)std::min<uint64_t>(b - a, frames - at); w.put(&ring[at * 2], n), a += n; }
    }
    void write() {
        Wav w;
        uint64_t done = 0;
        while (!quit) {
            wake.wait(200);
            if (uint64_t to = grab_at.exchange(0)) {
                Wav g;
                uint64_t a = to > (uint64_t)(sr * 60) ? to - (uint64_t)(sr * 60) : 0;
                float top = 0;
                for (uint64_t i = a; i < to; i += 7) top = std::fmax(top, std::fabs(ring[(size_t)(i % frames) * 2]));
                if (to - a > sr / 4 && top > .0005f && g.open(name("Last minute"), (uint32_t)sr)) copy(g, a, to), g.close(), extra[2] = extra[2] + 1;
            }
            bool on = live;
            if (on && !w.f) { done = from; if (!w.open(name("Take"), (uint32_t)sr)) live = false; }
            if (w.f) {
                uint64_t to = on ? head.load() : until.load();
                if (to > done) copy(w, done, to), done = to;
                if (!on) w.close(), extra[2] = extra[2] + 1;
            }
        }
        if (w.f) { uint64_t to = head; if (to > done) copy(w, done, to); w.close(); }
    }
    void block(int m, const Timing& t) override {
        for (int c = 0; c < 2; c++) cut[c].set(x(LOCUT), .7f, rate), air[c].set(x(AIR) * 9, 7500, rate, true);
        rs.size = .45f, rs.decay = 1.5f, rs.tone = .6f, rs.pre = .02f;
        bool want = pick(REC) || (pick(FOLLOW) && t.playing);
        if (want != live) { if (want) from = head.load(); else until = head.load(); live = want, wake.ring(); }
        if (pick(GRAB)) grab_at = head.load(), turn(GRAB, 0), changed++, wake.ring();
        extra[0] = live ? 1.f : 0.f, extra[1] = live ? (float)((head - from) / sr) : 0, extra[3] = (float)std::fmin(60, head / sr), extra[4] = loud.v;
        (void)m;
    }
    void one(float& l, float& r, const Timing&, double) override {
        float g = g_gain(db(x(GAIN))), raw[2] = {l * g, r * g}, a = cut[0](raw[0]).high, b = cut[1](raw[1]).high;
        float e = env(std::fmax(std::fabs(a), std::fabs(b)), 300 / rate, 9 / rate);
        if (x(GATE) > .001f) { float to = e > .001f * std::exp2(x(GATE) * 6) ? 1.f : .03f; open += (to - open) * (to > open ? 200 / rate : 14 / rate), a *= open, b *= open; }
        if (x(DEESS) > .001f) {
            float ha = ess[0](a).high, hb = ess[1](b).high, s = sib(std::fmax(std::fabs(ha), std::fabs(hb)), 900 / rate, 40 / rate), over = s / std::fmax(.012f, e * .35f), cutby = over > 1 ? (1 - 1 / over) * x(DEESS) : 0;
            a -= ha * cutby, b -= hb * cutby;
        }
        if (x(LEVEL) > .001f) {
            float d = 20 * std::log10(e + 1e-5f), want = d > -26 ? (-26 - d) * .7f * x(LEVEL) : 0;
            press += (db(want + 11 * x(LEVEL)) - press) * (40 / rate), a *= press, b *= press;
        }
        if (x(WARM) > .001f) drv.run(a, b, 1, x(WARM) * .5f);
        a = air[0](a), b = air[1](b);
        if (x(ROOM) > .001f) { float ra, rb; room.run(a, b, ra, rb, rs), a += ra * x(ROOM) * .7f, b += rb * x(ROOM) * .7f; }
        a = ceiling(a), b = ceiling(b), loud(std::fmax(std::fabs(a), std::fabs(b)), 200 / rate, 6 / rate);
        uint64_t h = head.load(std::memory_order_relaxed);
        size_t at = (size_t)(h % frames) * 2;
        bool print = pick(PRINT) != 0;
        ring[at] = print ? a : raw[0], ring[at + 1] = print ? b : raw[1], head.store(h + 1, std::memory_order_release);
        float m = g_mon(pick(MONITOR) ? 1.f : 0.f);
        l = a * m, r = b * m;
    }
};
#endif  // the phone (mobile/native) has no Take One

}  // namespace

Engine* Engine::make(const Def& d) {
    switch (d.role) {
        case Def::HALO: return new Halo(d);
        case Def::BOOMERANG: return new Boomerang(d);
        case Def::JUICER: return new Juicer(d);
        case Def::PULP: return new Pulp(d);
        case Def::BREATHER: return new Breather(d);
        case Def::DRIFT: return new Drift(d);
        case Def::TIMEPEEL: return new Timepeel(d);
#if defined(_WIN32) || defined(__APPLE__)
        case Def::TAKEONE: return new TakeOne(d);
#endif
        case Def::BEATMAKER: return make_beatmaker(d);
        case Def::PARING: case Def::GRIP: case Def::COLDPRESS: return make_mix(d);
        case Def::VOICENOX: return make_voicenox(d);
        case Def::DOPAMINE: return make_dopamine(d);
        case Def::PITCH: return make_pitch(d);
        default: return make_synth(d);
    }
}
