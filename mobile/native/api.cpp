#include "api.h"
#include <cstdlib>
#include <cstring>
#include <mutex>
#include "pocket.h"

using namespace pocket;
static Band& band() {
    static Band* one = new Band;  // it lives as long as the app
    return *one;
}
double pk_late = 0;
int pk_cracks = 0;
static std::atomic<float> done{0};
static std::mutex hall;  // a new instrument isn't brought in while everything is tuned to another speaker
#define ALONE std::lock_guard<std::mutex> hold(hall);

static std::unique_ptr<Timeline> read(const char* s) {
    auto t = std::make_unique<Timeline>();
    char* e = nullptr;
    t->beats = std::max(1., strtod(s, &e)), t->loop = strtol(e, &e, 10) != 0, t->id = (int)strtol(e, &e, 10);
    for (const char* at = strchr(e, '\n'); at && *at; at = strchr(e, '\n')) {
        int slot = (int)strtol(at + 1, &e, 10);
        if (e == at + 1 || slot < 0 || slot >= TRACKS) break;
        for (; *e == ' ';) {
            Ev v{};
            v.at = strtod(e, &e) / 4, e += *e == ',', v.len = strtod(e, &e) / 4, e += *e == ',', v.key = (int)strtol(e, &e, 10), e += *e == ',', v.vel = (float)strtod(e, &e) / 127.f;
            if (v.at >= 0 && v.at < t->beats && v.key >= 0 && v.key < 128 && v.vel > 0) t->notes[slot].push_back(v);
        }
        std::stable_sort(t->notes[slot].begin(), t->notes[slot].end(), [](const Ev& a, const Ev& b) { return a.at < b.at; });
    }
    return t;
}
static Engine* one(int slot, int fx) { return slot < 0 || slot >= TRACKS ? nullptr : fx ? band().now_fx(slot) : band().now(slot); }

PK void pk_open(double rate, int hands) { ALONE band().prepare(rate, hands); }
PK void pk_process(float* l, float* r, int n) { band().process(l, r, n); }
PK const char* pk_catalog() { static std::string s = catalog(); return s.c_str(); }
PK const char* pk_knobs(int plugin) { static std::string s; return s = knobs_of(plugin), s.c_str(); }
PK void pk_timeline(const char* text, int when, double from) { band().timeline(read(text), when, from); }
PK void pk_play(double from) { band().play(from); }
PK void pk_stop() { band().stop(); }
PK void pk_sound(int slot, int plugin, int preset, const char* knobs) { ALONE band().sound(slot, plugin, preset, knobs); }
PK void pk_effect(int slot, int plugin, int preset) { ALONE band().effect(slot, plugin, preset); }
PK void pk_clear(int slot) { ALONE if (slot >= 0 && slot < TRACKS) band().clear(slot); }
PK void pk_mix(int slot, int what, float v) {
    if (slot < 0 || slot >= TRACKS) return;
    Slot& s = band().slots[slot];
    switch (what) {
        case 0: s.vol = v; break;
        case 1: s.pan = v; break;
        case 2: s.rev = v; break;
        case 3: s.echo = v; break;
        case 4: s.pump = v; break;
        case 5: s.fx_mix = v; break;
        case 6: s.quiet = v > .5f; break;
        case 7: s.kit = v > .5f; break;
    }
}
PK void pk_set(int what, float v) {
    Band& b = band();
    switch (what) {
        case 0: b.tempo = clamp(v, 20, 400); break;
        case 1: b.master = clamp(v, 0, 1); break;
        case 2: b.metro = v > .5f; break;
        case 3: b.touch = (int)v; break;
        case 4: b.tx = clamp(v, 0, 1); break;
        case 5: b.ty = clamp(v, 0, 1); break;
        case 6: b.finish((int)v, -1); break;
        case 7: b.finish(-1, clamp(v, 0, 1)); break;
    }
}
PK double pk_tap(int slot, int key, float vel) {
    Band& b = band();
    if (key >= 0 && key < 128) b.tap(slot, key, vel);
    return b.beat - pk_late * b.tempo / 60;
}
PK void pk_turn(int slot, int fx, int knob, float v) { if (Engine* e = one(slot, fx); e && knob > 0 && knob < e->count) e->turn(knob, v); }
PK const char* pk_read(int slot, int fx) {
    static std::string s;
    s.clear();
    if (Engine* e = one(slot, fx)) for (int i = 0; i < e->count; i++) { char n[24]; snprintf(n, sizeof n, i ? " %.4g" : "%.4g", e->knob(i)); s += n; }
    return s.c_str();
}
PK const char* pk_text(int slot, int fx, int knob, float v) {
    static std::string s;
    Engine* e = one(slot, fx);
    s = e && knob > 0 && knob < e->count ? (*e->def.params)[knob].text(v) : "";
    return s.c_str();
}
PK int pk_frame(float* to) {
    Band& b = band();
    b.tidy();
    float* at = to;
    *at++ = (float)b.beat, *at++ = b.on, *at++ = b.load, *at++ = b.top_l, *at++ = b.top_r, *at++ = (float)pk_late, *at++ = (float)b.shown, *at++ = b.ended.exchange(false), *at++ = (float)pk_cracks;
    for (Slot& s : b.slots) *at++ = s.quiet ? 0 : s.peak * s.vol, *at++ = (float)s.hits, *at++ = (float)s.key;
    return (int)(at - to);
}
PK int pk_bounce(const char* text, const char* path, double tail, int bits, int only) { return done = 0, bounce(band(), read(text), path, tail, bits, only, done); }
PK float pk_progress() { return done; }
PK void pk_cancel() { done = -1; }
