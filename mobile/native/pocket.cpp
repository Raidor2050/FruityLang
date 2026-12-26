#include "pocket.h"
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#ifdef __ANDROID__
#include <sys/resource.h>
#include <unistd.h>
#endif
#if defined(__x86_64__) || defined(_M_X64)
#include <immintrin.h>
#endif

namespace pocket {
namespace {
inline void breathe() {
#if defined(__x86_64__) || defined(_M_X64)
    _mm_pause();
#else
    __asm__ __volatile__("yield");
#endif
}
inline void no_crumbs() {  // numbers too small to hear would only make the processor slow
#if defined(__x86_64__) || defined(_M_X64)
    _mm_setcsr(_mm_getcsr() | 0x8040);
#else
    uint64_t v;
    __asm__ __volatile__("mrs %0, fpcr" : "=r"(v));
    __asm__ __volatile__("msr fpcr, %0" : : "r"(v | (1ull << 24)));
#endif
}
inline double seconds() { return std::chrono::duration<double>(std::chrono::steady_clock::now().time_since_epoch()).count(); }
}  // namespace

// ── hands ───────────────────────────────────────────────────────────────────
static std::mutex who_gate;
static std::vector<int> who;
std::vector<int> helpers() { std::lock_guard<std::mutex> hold(who_gate); return who; }
void Hands::start(int many) {
    if ((int)all.size() == many) return;
    quit = true, board.fetch_add(1ull << 32), board.notify_all();
    for (auto& t : all) t.join();
    all.clear(), quit = false;
    for (int i = 0; i < many; i++) all.emplace_back([this] { hand(); });
}
Hands::~Hands() { start(0); }
void Hands::work(uint32_t round) {  // round, how many jobs and the next one are one number: nobody takes a job of the round after
    for (uint64_t now = board.load(std::memory_order_acquire); (uint32_t)(now >> 32) == round && (now & 0xffff) < (now >> 16 & 0xffff);)
        if (board.compare_exchange_weak(now, now + 1, std::memory_order_acq_rel)) job(with, (int)(now & 0xffff)), left.fetch_sub(1, std::memory_order_release), now = board.load(std::memory_order_acquire);
}
void Hands::hand() {
#ifdef __ANDROID__
    setpriority(PRIO_PROCESS, gettid(), -19);  // as urgent as sound
    { std::lock_guard<std::mutex> hold(who_gate); who.push_back(gettid()); }
#endif
    no_crumbs();
    uint64_t was = board.load();
    while (!quit) {
        uint64_t now = board.load(std::memory_order_acquire);
        for (int i = 0; i < 400 && now >> 32 == was >> 32; i++) breathe(), now = board.load(std::memory_order_acquire);
        while (now >> 32 == was >> 32) board.wait(now), now = board.load(std::memory_order_acquire);
        was = now;
        if (!quit) work((uint32_t)(now >> 32));
    }
#ifdef __ANDROID__
    std::lock_guard<std::mutex> hold(who_gate);
    who.erase(std::remove(who.begin(), who.end(), gettid()), who.end());
#endif
}
void Hands::run(int n, void (*what)(void*, int), void* how) {
    if (all.empty() || n < 2) {
        for (int i = 0; i < n; i++) what(how, i);
        return;
    }
    job = what, with = how, left.store(n, std::memory_order_relaxed);
    uint32_t round = (uint32_t)(board.load() >> 32) + 1;
    board.store((uint64_t)round << 32 | (uint64_t)n << 16);
    board.notify_all();
    work(round);
    for (int i = 0; left.load(std::memory_order_acquire); i++) i < 20000 ? breathe() : std::this_thread::yield();
}

// ── from the screen to the music ────────────────────────────────────────────
Band::~Band() {
    hands.start(0);
    for (Slot& s : slots) delete s.e.load(), delete s.next.load(), delete s.fx.load(), delete s.next_fx.load();
    for (uint32_t i = o_got; i != o_put; i++) delete orders[i % 64].t;
    tidy(), delete line, delete wait;
}
void Band::prepare(double r, int many) {
    hands.start(many);
    if (r == rate) return;
    rate = r;
    auto& all = plugins();
    auto make = [&](std::unique_ptr<Engine>& to, const char* id, const char* preset, std::initializer_list<std::pair<const char*, float>> knobs) {
        if (!to) {
            int p = find_plugin(id);
            to.reset(Engine::make(all[p])), to->load(std::max(0, find_preset(p, preset)));
            for (auto& [k, v] : knobs) if (int i = to->def.find(k); i > 0) to->turn(i, v);
        }
        to->prepare(r), to->reset();
    };
    make(room, "halo", "Vocal Hall", {{"mix", 1}, {"duck", 0}});
    make(repeat, "boomerang", "Dotted Eighth", {{"mix", 1}, {"duck", 0}});
    make(last, "coldpress", "Finished", {});
    for (Slot& s : slots) for (auto* e : {s.e.load(), s.next.load(), s.fx.load(), s.next_fx.load()}) if (e) e->prepare(r);
    for (auto& t : tape) t.assign((size_t)(r * 6), 0);
    tape_at = 0, behind = 0, g_master = 0;
}
void Band::finish(int preset, float push) {
    if (!last) return;
    if (preset >= 0) last->load(preset);
    if (int i = last->def.find("push"); i > 0 && push >= 0) last->turn(i, push);
}
void Band::order(Order o) {
    std::lock_guard hold(screen);
    for (int i = 0; o_put - o_got >= 60 && i < 200; i++) std::this_thread::sleep_for(std::chrono::milliseconds(1));
    if (o_put - o_got >= 60) return (void)delete o.t;  // nothing is taking them: the sound is off
    orders[o_put % 64] = o, o_put.fetch_add(1);
}
void Band::timeline(std::unique_ptr<Timeline> t, int when, double from) { order({0, from, t.release(), when}); }
void Band::play(double from) { ended = false, order({1, from, nullptr, 0}); }
void Band::stop() { order({2, 0, nullptr, 0}); }
static void set(Engine* e, const std::string& knobs) {  // "id=0.5 id=1 ..."
    for (size_t at = 0; at < knobs.size();) {
        size_t to = knobs.find(' ', at), eq = knobs.find('=', at);
        if (to == std::string::npos) to = knobs.size();
        if (eq < to) if (int i = e->def.find(knobs.substr(at, eq - at)); i > 0) e->turn(i, (float)atof(knobs.c_str() + eq + 1));
        at = to + 1;
    }
}
void Band::sound(int slot, int plugin, int preset, const std::string& knobs) {
    auto& all = plugins();
    if (slot < 0 || slot >= TRACKS || plugin < 0 || plugin >= (int)all.size() || all[plugin].effect()) return;
    std::lock_guard hold(screen);
    Slot& s = slots[slot];
    if (Engine* e = now(slot); e && &e->def == &all[plugin] && !s.gone) return e->load(preset), set(e, knobs);
    Engine* e = Engine::make(all[plugin]);
    e->load(preset), set(e, knobs), e->prepare(rate > 0 ? rate : 48000);
    s.gone = false;
    delete s.next.exchange(e);
}
void Band::effect(int slot, int plugin, int preset) {
    auto& all = plugins();
    if (slot < 0 || slot >= TRACKS || plugin >= (int)all.size()) return;
    std::lock_guard hold(screen);
    Slot& s = slots[slot];
    if (plugin < 0) return delete s.next_fx.exchange(nullptr), (void)(s.no_fx = true);
    if (!all[plugin].effect()) return;
    if (Engine* e = now_fx(slot); e && &e->def == &all[plugin] && !s.no_fx) return e->load(preset);
    Engine* e = Engine::make(all[plugin]);
    e->load(preset);
    if (all[plugin].role == Def::HALO || all[plugin].role == Def::BOOMERANG) e->turn(1, 1);  // how much is fx_mix's
    e->prepare(rate > 0 ? rate : 48000), s.no_fx = false;
    delete s.next_fx.exchange(e);
}
void Band::clear(int slot) {
    effect(slot, -1, 0);
    std::lock_guard hold(screen);
    delete slots[slot].next.exchange(nullptr), slots[slot].gone = true;
}
void Band::tap(int slot, int key, float vel) {
    if (slot < 0 || slot >= TRACKS) return;
    std::lock_guard hold(screen);
    Slot& s = slots[slot];
    if (s.put - s.got >= 60) return;
    s.taps[s.put % 64] = {key, vel}, s.put.fetch_add(1);
}
void Band::copy(Band& to, int only) {
    std::lock_guard hold(screen);
    auto twin = [&](Engine* e) -> Engine* {
        if (!e) return nullptr;
        Engine* n = Engine::make(e->def);
        n->preset = e->preset.load();
        for (int i = 0; i < e->count; i++) n->p[i] = e->knob(i);
        n->prepare(to.rate);
        return n;
    };
    for (int i = 0; i < TRACKS; i++) {
        if (only >= 0 && i != only) continue;
        Slot &a = slots[i], &b = to.slots[i];
        if (!a.gone) b.e = twin(now(i));
        if (!a.no_fx) b.fx = twin(now_fx(i));
        b.vol = a.vol.load(), b.pan = a.pan.load(), b.rev = a.rev.load(), b.echo = a.echo.load(), b.pump = a.pump.load();
        b.fx_mix = a.fx_mix.load(), b.quiet = a.quiet.load(), b.kit = a.kit.load();
    }
    for (int k = 0; k < last->count; k++) to.last->p[k] = last->knob(k);
    to.last->preset = last->preset.load(), to.tempo = tempo.load(), to.master = master.load();
}
void Band::bury(int kind, void* what) {  // the music never waits for the memory
    if (what) for (Dead& d : dead) if (!d.kind.load()) return d.what = what, d.kind.store(kind);
}
void Band::tidy() {
    std::lock_guard hold(screen);
    for (Dead& d : dead) {
        int kind = d.kind.load();
        if (!kind) continue;
        kind == 1 ? delete (Engine*)d.what : delete (Timeline*)d.what;
        d.kind.store(0);
    }
}

// ── the music ───────────────────────────────────────────────────────────────
void Band::let_go() {
    for (Slot& s : slots) {
        if (Engine* e = s.e) for (int i = 0; i < s.holds; i++) e->note(s.held[i].key, 0);
        s.holds = 0;
    }
}
void Band::chase() {  // it starts in the middle: what is held there is heard
    if (!line) return;
    for (int i = 0; i < TRACKS; i++) {
        Slot& s = slots[i];
        Engine* e = s.e;
        if (!e || s.kit) continue;
        for (const Ev& v : line->notes[i]) {
            if (v.at >= pos - 1e-6) break;
            if (v.at + v.len < pos + .05 || s.holds >= 48) continue;
            e->still = 0, e->note(v.key, v.vel), s.held[s.holds++] = {v.at + v.len - pos, v.key};
        }
    }
}
void Band::swap(Timeline* t, double from) {
    bury(2, line), line = t, shown = t->id;
    if (from >= 0) let_go(), pos = from, chase();
    if (pos >= t->beats) pos = std::fmod(pos, t->beats);
}
void Band::obey() {
    for (; o_got != o_put; o_got.fetch_add(1)) {
        Order& o = orders[o_got % 64];
        if (o.what == 0) {
            if (wait) bury(2, wait), wait = nullptr;
            if (!playing || !o.when) swap(o.t, playing ? o.a : -1);
            else wait = o.t, wait_when = o.when, wait_from = o.a;
        } else if (o.what == 1) {
            let_go();
            if (wait) swap(wait, -1), wait = nullptr;
            playing = true, pos = line && o.a >= line->beats ? 0 : o.a, ended = false, since_kick = 1e9, chase();
        } else {
            let_go(), playing = false, behind = 0;
            if (wait) swap(wait, -1), wait = nullptr;
        }
        o.t = nullptr;
    }
}
int Band::work(Engine* e, const float* const* in, float** out, int n, const Timing& t) {
    float top = 0;
    if (in[0] && e->rests()) for (int i = 0; i < n; i++) top = std::fmax(top, std::fmax(std::fabs(in[0][i]), std::fabs(in[1][i])));
    bool fed = top > 1e-6f;
    if (e->rests() && !fed && e->still > 0 && e->still > (int64_t)((e->tail() + 1) * 48000)) return std::memset(out[0], 0, n * 4), std::memset(out[1], 0, n * 4), 0;
    e->run(in, out, n, t);
    top = 0;
    for (int i = 0; i < n; i++) top = std::fmax(top, std::fmax(std::fabs(out[0][i]), std::fabs(out[1][i])));
    e->still = fed || top > 1e-5f ? 0 : e->still + n;
    return 1;
}
void Band::track(int i) {
    Slot& s = slots[i];
    int n = n_now;
    s.kicked = 0;
    if (Engine* e = s.next.exchange(nullptr)) bury(1, s.e.exchange(e)), s.holds = 0, s.fade = 0;
    if (Engine* e = s.next_fx.exchange(nullptr)) bury(1, s.fx.exchange(e));
    if (s.no_fx && s.fx.load()) bury(1, s.fx.exchange(nullptr));
    if (s.gone && s.e.load()) bury(1, s.e.exchange(nullptr)), s.holds = 0;
    std::memset(s.l, 0, n * 4), std::memset(s.r, 0, n * 4);
    Engine* e = s.e;
    if (!e) { s.got = s.put.load(); s.peak = 0; return; }
    const bool kit = s.kit;
    auto hit = [&](int key, float vel, int at) {
        e->still = 0, e->note(key, vel), s.hits.fetch_add(1, std::memory_order_relaxed), s.key.store(key, std::memory_order_relaxed);
        if (kit && key % 12 == 0 && !s.quiet && s.kicked < 8) s.kicks[s.kicked++] = at;
    };
    for (; s.got != s.put; s.got.fetch_add(1)) {
        auto [key, vel] = s.taps[s.got % 64];
        if (vel > 0) hit(key, vel, 0); else e->still = 0, e->note(key, 0);
    }
    const double per = tempo / 60. / rate;
    const std::vector<Ev>* notes = playing && line ? &line->notes[i] : nullptr;
    size_t at_note = notes ? std::lower_bound(notes->begin(), notes->end(), pos - per * .5, [](const Ev& v, double b) { return v.at < b; }) - notes->begin() : 0;
    const double end = pos + n * per - per * .5;
    for (int at = 0; at < n;) {
        double here = pos + at * per;
        for (int k = 0; k < s.holds; k++) if (s.held[k].left <= per * 4) e->note(s.held[k].key, 0), s.held[k--] = s.held[--s.holds];
        for (; notes && at_note < notes->size() && (*notes)[at_note].at < std::min(end, here + per * 4); at_note++) {
            const Ev& v = (*notes)[at_note];
            for (int k = 0; k < s.holds; k++) if (s.held[k].key == v.key) e->note(v.key, 0), s.held[k--] = s.held[--s.holds];
            hit(v.key, v.vel, at);
            if (s.holds < 48) s.held[s.holds++] = {std::max(v.len, per * 32), v.key}; else e->note(v.key, 0);
        }
        int m = n - at;
        auto until = [&](double beats) { if (double x = beats / per; x < m) m = std::max(8, (int)x); };
        for (int k = 0; k < s.holds; k++) until(s.held[k].left);
        if (notes && at_note < notes->size()) until((*notes)[at_note].at - here);
        m = std::min(m, n - at);
        const float* none[2] = {nullptr, nullptr};
        float* o[2] = {s.l + at, s.r + at};
        Timing t{tempo, playing ? here : free_pos + at * per, playing};
        work(e, none, o, m, t);
        for (int k = 0; k < s.holds; k++) s.held[k].left -= m * per;
        at += m;
    }
    if (Engine* x = s.fx) {
        float a[BLOCK], b[BLOCK], *o[2] = {a, b}, want = s.fx_mix;
        const float* in[2] = {s.l, s.r};
        work(x, in, o, n, {tempo, playing ? pos : free_pos, playing});
        for (int k = 0; k < n; k++) { float m = s.g_fx + (want - s.g_fx) * k / n; s.l[k] += (a[k] - s.l[k]) * m, s.r[k] += (b[k] - s.r[k]) * m; }
        s.g_fx = want;
    }
    float top = 0;
    for (int k = 0; k < n; k++) {
        if (s.fade < 1) s.fade = std::fmin(1, s.fade + 1 / 300.f), s.l[k] *= s.fade, s.r[k] *= s.fade;
        top = std::fmax(top, std::fmax(std::fabs(s.l[k] = sane(s.l[k])), std::fabs(s.r[k] = sane(s.r[k]))));
    }
    if (float was = s.peak.load(std::memory_order_relaxed) * std::exp(-n / (float)(rate * .09)); true) s.peak.store(std::fmax(top, was), std::memory_order_relaxed);
}
void Band::finger(int n) {  // what the finger on the pad does to all of it
    int want = touch;
    float to = want ? 1.f : 0.f;
    if (want && want != f_kind) f_on = 0, f_kind = want, f_x = tx, f_y = ty, brake = 1, behind = 0, slice = 0;
    size_t size = tape[0].size();
    const double spb = rate * 60 / tempo;
    const float quick = 1 - std::exp(-1 / (float)(rate * .006)), slow = 1 - std::exp(-1 / (float)(rate * .02));
    const bool idle = !want && f_on < 1e-4f;
    if (idle) f_on = 0;
    for (int at = 0; at < n; at += 16) {
        int m = std::min(16, n - at);
        float x = f_x, y = f_y;
        if (f_kind == 1 && !idle) {
            float hz = x < .5f ? 20000 * std::pow(.0045f, (.5f - x) * 2) : 20 * std::pow(350.f, (x - .5f) * 2);
            for (auto& c : sweep) c[0].set(hz, .6f + y * y * 7, (float)rate), c[1].set(hz, .7f, (float)rate);
        }
        for (int i = at; i < at + m; i++) {
            float in[2] = {dry[0][i], dry[1][i]}, out[2] = {in[0], in[1]};
            for (int c = 0; c < 2; c++) tape[c][tape_at] = in[c];
            if (!idle) {
                f_on += (to - f_on) * quick, f_x += (tx - f_x) * slow, f_y += (ty - f_y) * slow;
                float mixed = f_on;
                switch (f_kind) {
                    case 1:  // sweep: left closes from above, right from below
                        for (int c = 0; c < 2; c++) {
                            auto a = sweep[c][0](in[c]);
                            auto b = sweep[c][1](x < .5f ? a.low : a.high);
                            out[c] = x < .5f ? b.low : b.high;
                        }
                        mixed *= clamp(std::fabs(x - .5f) * 12, 0, 1);
                        break;
                    case 2: {  // stutter: the last moment, again and again
                        static const double long_[] = {1, .5, .25, .125, .0625};
                        double len = long_[std::min(4, (int)(tx * 5))] * spb;
                        if (len != slice) {
                            if (!slice) slice_from = (double)tape_at - len;
                            slice = len, slice_at = std::fmod(slice_at, len);
                        }
                        double p = std::fmod(slice_from + slice_at + 2. * size, (double)size);
                        size_t a = (size_t)p, b = (a + 1) % size;
                        float f = (float)(p - a), edge = (float)std::fmin(1, std::fmin(slice_at, len - slice_at) / 90 + .02);
                        for (int c = 0; c < 2; c++) out[c] = (tape[c][a] + (tape[c][b] - tape[c][a]) * f) * edge;
                        slice_at += std::exp2(std::round(f_y * 12) / 12);
                        if (slice_at >= len) slice_at -= len;
                        break;
                    }
                    case 3:  // throw: into the echo
                        for (int c = 0; c < 2; c++) far_[c][i] += in[c] * y * f_on * .8f, out[c] = in[c] * (1 - x);
                        break;
                    case 4: {  // crush
                        int hold = 1 + (int)(x * x * 46);
                        float steps = std::exp2(13 - y * 10.5f);
                        if (--keep_n <= 0) keep_n = hold, keep[0] = std::round(in[0] * steps) / steps, keep[1] = std::round(in[1] * steps) / steps;
                        out[0] = keep[0], out[1] = keep[1];
                        break;
                    }
                    case 5: {  // brake: a hand on the record
                        double goal = want ? 0 : 1;
                        brake += (goal - brake) * (want ? 1 - std::exp(-1 / (rate * (.08 + x * .9))) : quick);
                        behind += 1 - brake;
                        if (behind > size - 4) behind = (double)size - 4;
                        double p = std::fmod((double)tape_at - behind + 2. * size, (double)size);
                        size_t a = (size_t)p, b = (a + 1) % size;
                        float f = (float)(p - a), g = (float)std::fmin(1, brake * 6);
                        for (int c = 0; c < 2; c++) out[c] = (behind < 1.5 ? in[c] : tape[c][a] + (tape[c][b] - tape[c][a]) * f) * g;
                        break;
                    }
                    case 6: {  // chop
                        static const double cuts[] = {1, .5, 1 / 3., .25, .125};
                        double b = (playing ? pos : free_pos) + i / spb, len = cuts[std::min(4, (int)(tx * 5))], ph = b / len - std::floor(b / len);
                        gate += ((ph < .5 ? 1.f : 1 - y) - gate) * .02f;
                        out[0] = in[0] * gate, out[1] = in[1] * gate;
                        break;
                    }
                    default:  // space: into the hall
                        for (int c = 0; c < 2; c++) wet[c][i] += in[c] * y * f_on * .8f, out[c] = in[c] * (1 - x);
                }
                for (int c = 0; c < 2; c++) dry[c][i] = in[c] + (out[c] - in[c]) * mixed;
            }
            if (++tape_at == size) tape_at = 0;
        }
    }
}
void Band::moment(float* l, float* r, int n) {
    n_now = n;
    hands.run(TRACKS, [](void* me, int i) { ((Band*)me)->track(i); }, this);
    // the kick pushes the others down
    const double per = tempo / 60. / rate, room_for = .42;
    int next = 0, kicks[16], many = 0;
    for (Slot& s : slots) for (int k = 0; k < s.kicked && many < 16; k++) kicks[many++] = s.kicks[k];
    std::sort(kicks, kicks + many);
    for (int i = 0; i < n; i++, since_kick += per) {
        while (next < many && kicks[next] <= i) since_kick = 0, next++;
        float x = (float)std::fmin(1, since_kick / room_for), in = (float)std::fmin(1, since_kick / (per * 60));
        dip[i] = (1 - x * x * (3 - 2 * x)) * in;
    }
    for (auto* b : {&dry, &wet, &far_}) std::memset(*b, 0, sizeof *b);
    for (Slot& s : slots) {
        if (!s.e.load()) continue;
        float vol = s.quiet ? 0 : s.vol.load(), pan = s.pan, rev = s.rev, echo = s.echo, pump = s.pump, k = 1.f / n;
        if (vol + s.g_vol < 1e-5f) { s.g_vol = vol; continue; }
        float dv = (vol - s.g_vol) * k, dp = (pan - s.g_pan) * k, dr = (rev - s.g_rev) * k, de = (echo - s.g_echo) * k, du = (pump - s.g_pump) * k;
        for (int i = 0; i < n; i++) {
            s.g_vol += dv, s.g_pan += dp, s.g_rev += dr, s.g_echo += de, s.g_pump += du;
            float g = s.g_vol * (1 - s.g_pump * dip[i]), a = s.l[i] * g * std::fmin(1, 1 - s.g_pan), b = s.r[i] * g * std::fmin(1, 1 + s.g_pan);
            dry[0][i] += a, dry[1][i] += b;
            wet[0][i] += a * s.g_rev, wet[1][i] += b * s.g_rev, far_[0][i] += a * s.g_echo, far_[1][i] += b * s.g_echo;
        }
    }
    finger(n);
    hands.run(2, [](void* me, int i) {
        Band& b = *(Band*)me;
        float* o[2] = {b.back[i][0], b.back[i][1]};
        const float* in[2] = {(i ? b.far_ : b.wet)[0], (i ? b.far_ : b.wet)[1]};
        work((i ? b.repeat : b.room).get(), in, o, b.n_now, {b.tempo, b.playing ? b.pos : b.free_pos, b.playing});
    }, this);
    for (int c = 0; c < 2; c++) for (int i = 0; i < n; i++) dry[c][i] += back[0][c][i] + back[1][c][i];
    const float* in[2] = {dry[0], dry[1]};
    float* o[2] = {l, r};
    last->run(in, o, n, {tempo, playing ? pos : free_pos, playing});
    float want = master * 1.25f, a = 0, b = 0;
    const bool ticks = metro && playing;
    for (int i = 0; i < n; i++) {
        g_master += (want - g_master) * .002f;
        l[i] = clamp(l[i] * g_master, -1, 1), r[i] = clamp(r[i] * g_master, -1, 1);
        if (ticks) {
            double now = pos + i * per, was = now - per;
            if (std::floor(now + 1e-9) > std::floor(was + 1e-9)) click_amp = .5f, click_ph = 0, click_hz = std::fmod(std::floor(now + 1e-9), 4) < .5 ? 1760.f : 1175.f;
        }
        if (click_amp > 1e-4f) { float c = (float)std::sin(6.2831853 * click_ph) * click_amp; click_ph += click_hz / rate, click_amp *= .9985f, l[i] += c, r[i] += c; }
        a = std::fmax(a, std::fabs(l[i])), b = std::fmax(b, std::fabs(r[i]));
    }
    float fall = std::exp(-n / (float)(rate * .12));
    top_l = std::fmax(a, top_l * fall), top_r = std::fmax(b, top_r * fall);
    free_pos += n * per;
    if (playing) pos += n * per;
}
void Band::process(float* l, float* r, int n) {
    double began = seconds();
    static thread_local bool set = false;
    if (!set) no_crumbs(), set = true;
    int all = n;
    while (n > 0) {
        obey();
        int m = std::min(n, BLOCK);
        if (playing && line) {
            const double per = tempo / 60. / rate;
            double stop = line->beats;
            if (wait && wait_when == 1) stop = std::min(stop, std::ceil((pos - per * .5) / 4 - 1e-9) * 4);
            if (double left = (stop - pos) / per; left < .5) {  // the end of a round, or the bar somebody waits for
                bool round = stop >= line->beats - 1e-9;
                if (wait && (wait_when == 1 || round)) {
                    Timeline* t = wait;
                    double from = wait_from >= 0 ? wait_from : round ? 0 : pos;
                    wait = nullptr, swap(t, from);
                } else if (line->loop) pos -= line->beats, pos = pos < 0 ? 0 : pos;
                else let_go(), playing = false, ended = true, pos = 0;
                continue;
            } else m = std::min(m, std::max(1, (int)std::ceil(left - .5)));
        }
        moment(l, r, m);
        l += m, r += m, n -= m;
    }
    beat = pos, on = playing;
    float used = (float)((seconds() - began) * rate / all);
    load = load + (used - load) * .05f;
}

// ── what there is to play ───────────────────────────────────────────────────
static std::string in_quotes(const std::string& s) {
    std::string o = "\"";
    for (char c : s) { if (c == '"' || c == '\\') o += '\\'; o += c; }
    return o + "\"";
}
int find_plugin(const std::string& id) {
    for (const Def& d : plugins()) if (d.id == id || d.name == id) return d.index;
    return -1;
}
int find_preset(int plugin, const std::string& name) {
    auto& all = plugins();
    if (plugin < 0 || plugin >= (int)all.size()) return -1;
    for (size_t i = 0; i < all[plugin].presets.size(); i++) if (all[plugin].presets[i].name == name) return (int)i;
    return -1;
}
std::string catalog() {
    std::string o = "[";
    for (const Def& d : plugins()) {
        if (d.role == Def::TAKEONE) continue;  // it records to a PC's folder
        if (o.size() > 1) o += ",";
        o += "\n{\"i\":" + std::to_string(d.index) + ",\"id\":" + in_quotes(d.id) + ",\"name\":" + in_quotes(d.name) + ",\"line\":" + in_quotes(d.line) + ",\"genre\":" + in_quotes(d.genre) + ",\"look\":" + in_quotes(d.look) + ",\"fx\":" + (d.effect() ? "1" : "0") + ",\"macros\":[";
        for (size_t i = 0; i < d.macros.size(); i++) o += (i ? "," : "") + in_quotes(d.macros[i].name);
        o += "],\"presets\":[";
        std::string group;
        for (size_t i = 0; i < d.presets.size(); i++) {
            const Preset& p = d.presets[i];
            if (i) o += ",";
            o += p.group == group ? in_quotes(p.name) : "[" + in_quotes(p.group) + "," + in_quotes(p.name) + "]", group = p.group;  // a new group is said once
        }
        o += "]}";
    }
    return o + "]";
}
std::string knobs_of(int plugin) {
    auto& all = plugins();
    if (plugin < 0 || plugin >= (int)all.size()) return "[]";
    const Def& d = all[plugin];
    std::string o = "[";
    static const char* kinds[] = {"lin", "exp", "cube", "int", "list", "db"};
    for (int i = 1; i < (int)d.params->size(); i++) {
        const Param& p = (*d.params)[i];
        std::string name = p.name;
        if (d.role == Def::SYNTH && i <= 8) { if (i > (int)d.macros.size()) continue; name = d.macros[i - 1].name; }
        char s[64];
        snprintf(s, sizeof s, "%.5g", p.norm(p.def));
        o += (o.size() > 1 ? "," : "") + std::string("{\"i\":") + std::to_string(i) + ",\"id\":" + in_quotes(p.id) + ",\"name\":" + in_quotes(name) + ",\"kind\":\"" + kinds[p.kind] + "\",\"def\":" + s + ",\"says\":" + in_quotes(d.says(i)) + (p.kind == LIST ? ",\"list\":" + in_quotes(p.choices) : "") + "}";
    }
    return o + "]";
}

// ── a file of it ────────────────────────────────────────────────────────────
bool bounce(Band& from, std::unique_ptr<Timeline> song, const char* path, double tail, int bits, int only, std::atomic<float>& progress) {
    auto b = std::make_unique<Band>();
    b->prepare(48000, std::min(3, std::max(0, (int)std::thread::hardware_concurrency() / 2 - 1)));
    from.copy(*b, only);
    if (only >= 0) b->slots[only].quiet = false;
    FILE* f = fopen(path, "wb");
    if (!f) return false;
    const uint32_t rate = 48000, step = bits / 8 * 2;
    auto head = [&](uint32_t bytes) {
        uint8_t h[44];
        auto u4 = [&](int at, uint32_t v) { for (int i = 0; i < 4; i++) h[at + i] = (uint8_t)(v >> 8 * i); };
        std::memcpy(h, "RIFF", 4), u4(4, bytes + 36), std::memcpy(h + 8, "WAVEfmt ", 8), u4(16, 16), u4(20, 1 | 2 << 16), u4(24, rate), u4(28, rate * step), u4(32, step | bits << 16), std::memcpy(h + 36, "data", 4), u4(40, bytes);
        fseek(f, 0, SEEK_SET), fwrite(h, 1, 44, f);
    };
    head(0);
    const int late = b->finish_late();
    double secs = song->beats * 60 / b->tempo;
    int64_t body = (int64_t)(secs * rate), most = body + (int64_t)(tail * rate), done = 0, quiet = 0;
    song->loop = false;
    b->timeline(std::move(song), 0, 0), b->play(0);
    float l[BLOCK], r[BLOCK];
    std::vector<uint8_t> raw(BLOCK * step);
    uint32_t seed = 1, bytes = 0;
    auto rnd = [&] { return (float)(int32_t)(seed = seed * 1664525 + 1013904223) / 4294967296.f; };
    int skip = late;
    bool ok = true;
    for (; done < most && ok;) {
        if (progress < 0) { ok = false; break; }
        b->process(l, r, BLOCK);
        int at = std::min(skip, BLOCK);
        skip -= at;
        float top = 0;
        size_t w = 0;
        for (int i = at; i < BLOCK; i++) for (float v : {l[i], r[i]}) {
            top = std::fmax(top, std::fabs(v));
            if (bits == 16) { int q = (int)std::lround(clamp(v * 32767 + rnd() + rnd(), -32768, 32767)); raw[w++] = (uint8_t)q, raw[w++] = (uint8_t)(q >> 8); }
            else { int q = (int)std::lround(clamp(v, -1, 1) * 8388607); raw[w++] = (uint8_t)q, raw[w++] = (uint8_t)(q >> 8), raw[w++] = (uint8_t)(q >> 16); }
        }
        ok = fwrite(raw.data(), 1, w, f) == w, bytes += (uint32_t)w, done += BLOCK - at;
        quiet = top > 3e-4f ? 0 : quiet + BLOCK;
        if (done > body && quiet > rate / 2) break;  // it has rung out
        progress = std::min(.999f, (float)done / (float)(body + rate));
        b->tidy();
    }
    if (ok) head(bytes);
    fclose(f);
    if (!ok) remove(path);
    else progress = 1;
    return ok;
}

}  // namespace pocket
