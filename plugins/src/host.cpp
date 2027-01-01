// What FruityLang itself calls: the same sounds, played straight to the speakers, so a plugin can
// be heard and tried in the app before (or without) FL having it.
#ifdef _WIN32
#include <windows.h>
#include <audioclient.h>
#include <avrt.h>
#include <mmdeviceapi.h>
#include <mmsystem.h>
#include <mmreg.h>
#include <propsys.h>
#else
#include <AudioToolbox/AudioToolbox.h>
#include <CoreAudio/CoreAudio.h>
#include <unistd.h>
#endif
#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <memory>
#include <cstring>
#include <mutex>
#include <string>
#include <thread>
#include <tuple>
#include <utility>
#include <vector>
#include "crew.h"
#include "engine.h"

namespace {
struct Note { float at, len; int key; float vel; };
struct Unit {
    std::unique_ptr<Engine> e;
    double rate = 48000;
};
// ── a whole song: channels of the rack, each a plugin or a sample, into mixer tracks ──
struct Wave {
    std::vector<float> l, r;
    double rate = 48000;
};
struct Hit {  // one note of a sample channel
    double at = 0, step = 1;
    float gain = 0, fade = 1, down = 0;  // down: how much quieter every sample gets once it is let go
    int key = -1;
    bool on = false;
};
struct Late {  // holds sound back a while, so what comes the slow way isn't behind the rest
    std::vector<float> l, r;
    int at = 0, n = 0;
    void size(int want) { if (want != n) n = want, at = 0, l.assign(n, 0), r.assign(n, 0); }
    void run(float* a, float* b, int m, int want) {
        size(want);
        if (!n) return;
        for (int i = 0; i < m; i++) {
            std::swap(l[at], a[i]), std::swap(r[at], b[i]);
            if (++at == n) at = 0;
        }
    }
};
struct Track {
    Engine* play = nullptr;
    std::shared_ptr<Wave> wave;
    float vol = .78f, pan = 0, peak = 0;
    int bus = 0, next = 0;
    bool cut = false, mute = false, holds = false;  // holds: the sample stops when its note does
    Hit hits[24];
    Late late;
    float a[64], b[64];  // what it made just now
};
struct Bus {
    std::vector<Engine*> fx;
    std::vector<float> mix;
    float vol = 1, pan = 0, peak = 0;
    bool mute = false;
    std::vector<float> l, r;
    std::vector<Late> dry;  // beside each effect: what isn't mixed in
    Late late;
    int own = 0, in = 0;    // samples its effects take, and the slowest channel into it
    int wait = 0;           // and how long it waits for the slowest of the others
    bool fed = false;       // some channel goes into it
};
struct Event { double beat, len; int track, key; float vel; };
struct Curve {  // automation: one thing that moves with the song, straight from point to point
    int kind = 0, index = 0, slot = 0;  // 0 channel volume, 1 its pan, 2 mixer volume, 3 pan, 4 an effect's mix, 5 a knob of `what`, 6 one by its own number
    Engine* what = nullptr;
    float rest = 0, now = 0;  // how it stands outside the song
    std::vector<std::pair<double, float>> points;
    bool held = false;  // someone's hand is on it: the song leaves it alone until it stops
    float base = 0;     // where the song says it rests
};
struct Rack {
    std::vector<Curve> curves;
    bool moved = false;
    std::vector<Track> tracks;
    std::vector<Bus> buses{1};
    std::vector<Event> notes;  // by when they start
    std::vector<std::tuple<double, int, int>> ends;  // beat, track, key
    double beat = 0, from = 0, to = 4, tempo = 120, began = 0;  // began: where it was started, or came round
    size_t at = 0;
    bool on = false, loop = true, over = false;
    float rest = 0;  // how long nothing has been heard
    int lag = 0;    // samples everything is late by, all the same
    struct { double ph = 0, step = 0; float amp = 0, fall = 1; } tick;  // the metronome's click
    Late clicks;  // as late as the song
    float cut = 0;  // FL takes over: from 1 to 0 in a moment, then nothing rings on
};
struct Live {
    Rack rack;
    Gate lock;
    Engine *play = nullptr, *through = nullptr;  // the instrument, and an effect behind it
    std::vector<Note> phrase;                    // loops, when there is one
    std::vector<std::pair<double, int>> ends;
    double beats = 0, beat = 0, tempo = 120, rate = 48000;
    bool once = false;
    std::atomic<bool> go{false}, works{false}, aside{false}, bare{false};  // aside: a file is being made, not sound; bare: and nothing is held under full
    std::atomic<float> gain{.9f}, load{0}, wait{0};  // how much of the time it takes, and ms to the speakers
    std::atomic<float> click{1.f};                     // how loud the metronome is
    std::atomic<bool> metro{false}, again{false};     // again: other speakers were chosen
    std::mutex which;
    std::wstring want;  // the speakers that were picked, or none: Windows' own choice
    std::thread th;
    std::atomic<int64_t> quiet{0};  // samples for which there was nothing to work out
    std::atomic<int64_t> hush{0};   // and for which nothing came out of `play`
    std::atomic<bool> naps{false};  // the speakers are let go of, until something sounds
    std::mutex bed;
    std::condition_variable up;
    void wake() {  // after every call that can make a sound
        quiet = hush = 0;
        if (!naps) return;
        std::lock_guard hold(bed);
        naps = false, up.notify_all();
    }
} live;
const double kNap = 60;  // seconds of nothing, and the speakers are let go of: a laptop may sleep then
Crew crew;
// Several cores finish sooner, but it takes them half as much work again to wait for each other. So
// one core works alone until a good third of the time for a block is gone; then the others help
int64_t alone = 0;  // until when, in ticks
bool help() { return live.aside || ticks() > alone; }

const float kLevel = .776f;  // a channel at rest is as loud as in FL, so nothing jumps when it takes over

void strike(Track& t, int key, float vel) {
    live.wake();
    if (t.play) return t.play->still = 0, t.play->note(key, vel);
    if (!t.wave) return;
    float quick = 1.f / (float)(live.rate * .006);
    if (vel <= 0) {
        if (t.holds) for (Hit& h : t.hits) if (h.on && h.key == key) h.down = quick;
        return;
    }
    if (t.cut) for (Hit& h : t.hits) if (h.on) h.down = quick;
    Hit& h = t.hits[t.next++ % 24];
    h = {0, t.wave->rate / live.rate * std::pow(2., (key - 60) / 12.), (std::exp(3 * vel) - 1) / 19.0855f, 1, 0, key, true};  // FL's own curve
}
// A sample at another pitch: sixteen points through a sinc, so it stays as clean as it was. Played
// faster than it was made, what would fold back as noise is taken off first: a set for each speed.
struct Sinc {
    static constexpr int TAPS = 16, STEPS = 1024, SETS = 6;
    alignas(64) float k[SETS][STEPS + 1][TAPS];
    Sinc() {
        for (int s = 0; s < SETS; s++) {
            double cut = std::pow(2., -s / 2.) * .96;
            for (int i = 0; i <= STEPS; i++) {
                double sum = 0, v[TAPS];
                for (int t = 0; t < TAPS; t++) {
                    double x = t - (TAPS / 2 - 1) - (double)i / STEPS, u = x / (TAPS / 2), y = 3.14159265358979 * x * cut;
                    double w = std::fabs(u) >= 1 ? 0 : .35875 + .48829 * std::cos(3.14159265358979 * u) + .14128 * std::cos(6.28318530717959 * u) + .01168 * std::cos(9.42477796076938 * u);
                    sum += v[t] = (std::fabs(y) < 1e-9 ? 1 : std::sin(y) / y) * w;
                }
                for (int t = 0; t < TAPS; t++) k[s][i][t] = (float)(v[t] / sum);
            }
        }
    }
    static int set(double step) { return step <= 1.03 ? 0 : std::min(SETS - 1, (int)std::ceil(2 * std::log2(step) - .1)); }
};
const Sinc& sinc() {
    static const Sinc* one = new Sinc;
    return *one;
}
inline float between(const float* w, int a, int size, const float* k) {
    float s = 0;
    a -= Sinc::TAPS / 2 - 1;
    if (a >= 0 && a + Sinc::TAPS <= size) for (int t = 0; t < Sinc::TAPS; t++) s += w[a + t] * k[t];
    else for (int t = 0; t < Sinc::TAPS; t++) if (a + t >= 0 && a + t < size) s += w[a + t] * k[t];
    return s;
}
void ring(Track& t, float* l, float* r, int n) {  // a sample channel's own sound, added to l and r
    const Wave& w = *t.wave;
    int size = (int)w.l.size();
    for (Hit& h : t.hits) {
        if (!h.on) continue;
        bool plain = h.step == 1 && h.at == std::floor(h.at);
        const auto& k = sinc().k[Sinc::set(h.step)];
        for (int i = 0; i < n; i++) {
            int a = (int)h.at;
            if (a + 1 >= size || h.fade <= 0) { h.on = false; break; }
            float g = h.gain * h.fade;
            const float* q = k[(int)((h.at - a) * Sinc::STEPS + .5)];
            if (plain) l[i] += w.l[a] * g, r[i] += w.r[a] * g;
            else l[i] += between(w.l.data(), a, size, q) * g, r[i] += between(w.r.data(), a, size, q) * g;
            h.at += h.step, h.fade -= h.down;
            if (h.fade > 1) h.fade = 1, h.down = 0;  // it came in softly
        }
    }
}
void let_go(Rack& k) {
    for (auto& [_, t, key] : k.ends) if (t < (int)k.tracks.size()) strike(k.tracks[t], key, 0);
    k.ends.clear();
}
void clear(Rack& k) {  // no note, no echo, no reverb left
    k.ends.clear(), k.cut = 0;
    for (Track& x : k.tracks) { for (Hit& h : x.hits) h.on = false; if (x.play) x.play->reset(); }
    for (Bus& u : k.buses) for (Engine* e : u.fx) e->reset();
}
void find(Rack& k, double beat) {
    k.beat = beat, k.at = 0;
    while (k.at < k.notes.size() && k.notes[k.at].beat < beat - 1e-9) k.at++;
}
// The song starts in the middle: what began before and still sounds is taken up there. A recording
// of the whole verse is heard from bar 5 on, and a chord that is held is there.
void chase(Rack& k) {
    static thread_local std::vector<int> last;
    last.assign(k.tracks.size(), -1);
    for (size_t i = 0; i < k.at; i++) if (k.notes[i].track < (int)last.size()) last[k.notes[i].track] = (int)i;
    for (size_t i = 0; i < last.size(); i++) if (last[i] >= 0) for (Hit& h : k.tracks[i].hits) if (h.on) h.down = 1.f / (float)(live.rate * .006);
    for (size_t i = 0; i < k.at; i++) {
        const Event& e = k.notes[i];
        if (e.track >= (int)k.tracks.size()) continue;
        Track& t = k.tracks[e.track];
        bool held = e.beat + e.len > k.beat + 1e-3;
        if (t.mute || (t.play && !held)) continue;
        if (!t.play) {
            if (!t.wave || (t.cut && last[e.track] != (int)i) || (t.holds && !held)) continue;
            double at = (k.beat - e.beat) * 60 / k.tempo * t.wave->rate * std::pow(2., (e.key - 60) / 12.);
            if (at + 1 >= (double)t.wave->l.size()) continue;
            strike(t, e.key, e.vel);
            Hit& h = t.hits[(t.next + 23) % 24];
            h.at = h.step == 1 ? std::floor(at) : at, h.fade = .001f, h.down = -1.f / (float)(live.rate * .004);
        } else strike(t, e.key, e.vel);
        if (held) k.ends.push_back({e.beat + e.len, e.track, e.key});
    }
}
void put(Rack& k, Curve& c, float v) {
    if (v == c.now && k.moved) return;
    c.now = v;
    if (c.kind < 2) {
        if (c.index < (int)k.tracks.size()) (c.kind ? k.tracks[c.index].pan : k.tracks[c.index].vol) = v;
    } else if (c.kind < 5) {
        if (c.index >= (int)k.buses.size()) return;
        Bus& u = k.buses[c.index];
        if (c.kind == 2) u.vol = v;
        else if (c.kind == 3) u.pan = v;
        else if (c.slot < (int)u.mix.size()) u.mix[c.slot] = v;
    } else if (c.what && c.kind == 6) c.what->glide((uint32_t)c.slot, v);
    else if (c.what) c.what->turn(c.slot, v);
}
void move(Rack& k) {  // where the automation has everything at this beat
    if (!k.on && !k.moved) return;
    for (Curve& c : k.curves) {
        if (c.held) continue;
        if (!k.on || c.points.empty() || k.beat < c.points[0].first) { put(k, c, c.rest); continue; }
        auto b = std::upper_bound(c.points.begin(), c.points.end(), k.beat, [](double x, auto& p) { return x < p.first; });
        auto a = b - 1;
        put(k, c, b == c.points.end() || b->first <= a->first ? a->second : a->second + (b->second - a->second) * (float)((k.beat - a->first) / (b->first - a->first)));
    }
    k.moved = k.on;
}
float top(const float* l, const float* r, int n) {
    float m = 0;
    for (int i = 0; i < n; i++) m = std::max(m, std::max(std::fabs(l[i]), std::fabs(r[i])));
    return m;
}
// One plugin for a moment. One of ours that has rung out, with nothing coming in, isn't worked out
void work(Engine* e, const float* const* in, float** out, int n, const Timing& t) {
    bool rests = e->rests(), fed = in[0] && rests && top(in[0], in[1], n) > 1e-6f;
    if (rests && !fed && e->still > (int64_t)((e->tail() + 1) * live.rate)) return std::memset(out[0], 0, n * 4), (void)std::memset(out[1], 0, n * 4);
    e->run(in, out, n, t);
    if (!rests) return;
    e->still = fed || top(out[0], out[1], n) > 1e-5f ? 0 : e->still + n;
}
// how far to go in one step: a note and the loop's end fall on their own sample
int stride(const Rack& k, int n) {
    if (!k.on) return n;
    double spb = live.rate * 60 / k.tempo;
    auto at = [&](double beat) {
        double s = (beat - k.beat) * spb;
        if (s >= 8 && s < n) n = (int)s;
    };
    at(k.to);
    for (auto& e : k.ends) at(std::get<0>(e));
    for (size_t i = k.at; i < k.notes.size() && (k.notes[i].beat - k.beat) * spb < n; i++) at(k.notes[i].beat);
    return n;
}
#include "mic.h"
bool hears = false;            // the microphone is in this block
std::vector<Engine*> hurried;  // the effects it goes through, asked for their shortest wait
bool rested = false;           // the rack was emptied: the track the microphone goes into comes back in a moment
void line_up(Rack& k) {  // plugins that look ahead are late: everything else waits for the slowest
    for (Bus& u : k.buses) {
        u.own = u.in = u.wait = 0, u.fed = false;
        for (Engine* e : u.fx) u.own += e->latency();
    }
    for (Track& x : k.tracks) if (x.play || x.wave) {
        Bus& u = k.buses[(size_t)x.bus < k.buses.size() ? x.bus : 0];
        u.fed = true;
        if (x.play) u.in = std::max(u.in, x.play->latency());
    }
    int most = k.buses[0].in;
    // a track with no channel on it has nothing the others could wait for, and doesn't wait itself:
    // whoever hears themselves there hears it at once. In a file it's as it always was
    for (size_t i = 1; i < k.buses.size(); i++) if (k.buses[i].fed || live.aside) most = std::max(most, k.buses[i].in + k.buses[i].own);
    for (size_t i = 1; i < k.buses.size(); i++) if (k.buses[i].fed || live.aside) k.buses[i].wait = most - k.buses[i].in - k.buses[i].own;
    k.buses[0].in = most, k.lag = most + k.buses[0].own;
}
void lay_out(Rack& k) {  // room for that, before anything plays
    line_up(k);
    for (Track& x : k.tracks) if (x.play || x.wave) x.late.size(k.buses[(size_t)x.bus < k.buses.size() ? x.bus : 0].in - (x.play ? x.play->latency() : 0));
    for (Bus& u : k.buses) {
        if (&u != &k.buses[0]) u.late.size(u.wait);
        for (size_t j = 0; j < u.fx.size(); j++) u.dry[j].size(u.fx[j]->latency());
    }
    k.clicks.size(k.lag);
}
// The effects the microphone goes through hurry, and no others. `hurried` is the one list of them
void hasten(Rack& k) {
    std::vector<Engine*> now;
    if (!live.aside && mic.bus >= 0) for (int i : {mic.bus.load(), 0}) if (i < (int)k.buses.size())
        for (Engine* e : k.buses[i].fx) if (std::find(now.begin(), now.end(), e) == now.end()) now.push_back(e);
    for (Engine* e : hurried) if (std::find(now.begin(), now.end(), e) == now.end()) e->hurry(false);
    for (Engine* e : now) if (std::find(hurried.begin(), hurried.end(), e) == hurried.end()) e->hurry(true);
    hurried = std::move(now);
}
struct Moment {  // what the crew works on: every channel first, then every mixer track but the master
    Rack& k;
    int n;
    Timing t;
    int busy[1024];
};
void sound(Track& x, int n, const Timing& t) {
    const float* none[2] = {nullptr, nullptr};
    float* o[2] = {x.a, x.b};
    std::memset(x.a, 0, n * 4), std::memset(x.b, 0, n * 4);
    if (x.play) work(x.play, none, o, n, t);
    else ring(x, x.a, x.b, n);
}
void effects(Bus& u, int n, Timing t) {
    float c[64], d[64];
    double per = t.tempo / 60 / live.rate;
    t.beat -= u.in * per;  // what comes in now was played that long ago: a pump stays on its beat
    for (size_t j = 0; j < u.fx.size(); j++) {
        float* o[2] = {c, d};
        const float* in[2] = {u.l.data(), u.r.data()};
        work(u.fx[j], in, o, n, t);
        if (j < u.dry.size()) u.dry[j].run(u.l.data(), u.r.data(), n, u.fx[j]->latency());
        t.beat -= u.fx[j]->latency() * per;
        float m = u.mix[j];
        for (int s = 0; s < n; s++) u.l[s] += (c[s] - u.l[s]) * m, u.r[s] += (d[s] - u.r[s]) * m;
    }
}
bool heavy(const Track& x) {
    if (x.play) return !x.play->rests() || x.play->still <= (int64_t)((x.play->tail() + 1) * live.rate);
    for (const Hit& h : x.hits) if (h.on) return true;
    return false;
}
void song(Rack& k, float* l, float* r, int n) {  // adds the whole rack, n <= 64 at a time so notes are on time
    double was = k.beat;
    bool on = k.on;
    move(k), line_up(k);
    if (k.on) {
        double to = k.beat + n / live.rate * k.tempo / 60;
        for (size_t i = 0; i < k.ends.size(); i++) {
            auto [when, t, key] = k.ends[i];
            if (when > to) continue;
            if (t < (int)k.tracks.size()) strike(k.tracks[t], key, 0);
            k.ends.erase(k.ends.begin() + i--);
        }
        for (; k.at < k.notes.size() && k.notes[k.at].beat < to && k.notes[k.at].beat < k.to; k.at++) {
            const Event& e = k.notes[k.at];
            if (e.track >= (int)k.tracks.size() || k.tracks[e.track].mute) continue;
            strike(k.tracks[e.track], e.key, e.vel), k.ends.push_back({e.beat + e.len, e.track, e.key});
        }
    }
    Timing t{k.tempo, k.beat, k.on};
    for (Bus& u : k.buses) std::memset(u.l.data(), 0, n * 4), std::memset(u.r.data(), 0, n * 4);
    // other makers' plugins stay on one thread, whatever they expect. Ours go wherever there's room
    Moment now{k, n, t};
    int many = 0;
    for (int i = 0; i < (int)k.tracks.size(); i++) {
        Track& x = k.tracks[i];
        if (!x.play && !x.wave) continue;
        if (many < 1024 && heavy(x) && !(x.play && !x.play->rests())) now.busy[many++] = i;
        else sound(x, n, t);
    }
    crew.run(many, [](void* w, int i) { Moment& m = *(Moment*)w; sound(m.k.tracks[m.busy[i]], m.n, m.t); }, &now, !live.aside, help());
    for (Track& x : k.tracks) {
        if (!x.play && !x.wave) continue;
        float *a = x.a, *b = x.b;
        Bus& u = k.buses[(size_t)x.bus < k.buses.size() ? x.bus : 0];
        x.late.run(a, b, n, u.in - (x.play ? x.play->latency() : 0));
        if (x.mute) continue;
        // FL's own volume knob and pan, measured: as loud in the middle as at the sides
        float g = (std::exp(2.4f * x.vol) - 1) / 5.501f * kLevel, way = (1 + x.pan) * .785398f;
        float gl = g * 1.41421f * std::cos(way), gr = g * 1.41421f * std::sin(way);
        for (int i = 0; i < n; i++) {
            float p = a[i] * gl, q = b[i] * gr;
            u.l[i] += p, u.r[i] += q;
            x.peak = std::fmax(x.peak, std::fmax(std::fabs(p), std::fabs(q)));
        }
    }
    if (hears) {
        float m[64];
        const int i = mic.at;
        const bool there = i >= 0 && i < (int)k.buses.size() && !rested;
        mic.after = there ? (float)((i ? k.buses[i].own + k.buses[i].wait : 0) + k.buses[0].own) / (float)live.rate : 0;
        mic.read(m, n);
        if (there) {
            Bus& u = k.buses[i];
            for (int s = 0; s < n; s++) u.l[s] += m[s], u.r[s] += m[s];
        } else if (i >= 0) mic.g = 0;  // that track isn't there yet: then it comes in softly
    }
    many = 0;
    for (int i = 1; i < (int)k.buses.size(); i++) {
        Bus& u = k.buses[i];
        if (u.fx.empty()) continue;
        bool ours = std::all_of(u.fx.begin(), u.fx.end(), [](Engine* e) { return e->rests(); });
        if (many < 1024 && ours) now.busy[many++] = i;
        else effects(u, n, t);
    }
    crew.run(many, [](void* w, int i) { Moment& m = *(Moment*)w; effects(m.k.buses[m.busy[i]], m.n, m.t); }, &now, !live.aside, help());
    for (size_t i = k.buses.size(); i--;) {  // the master, 0, comes last
        Bus& u = k.buses[i];
        if (!i) effects(u, n, t);
        if (i) u.late.run(u.l.data(), u.r.data(), n, u.wait);
        float gl = u.vol, gr = u.vol, off = std::fabs(u.pan);
        if (off > 0) {  // the far side goes, the near one hardly changes
            float away = 1.41421f * std::cos((1 + off) * .785398f), close = 1 + .25f * off * (1 - off);
            gl *= u.pan > 0 ? away : close, gr *= u.pan > 0 ? close : away;
        }
        if (u.mute) gl = gr = 0;
        float *ol = i ? k.buses[0].l.data() : l, *or_ = i ? k.buses[0].r.data() : r;
        for (int s = 0; s < n; s++) {
            float p = u.l[s] * gl, q = u.r[s] * gr;
            u.peak = std::fmax(u.peak, std::fmax(std::fabs(p), std::fabs(q)));
            ol[s] += p, or_[s] += q;
        }
    }
    float c[64]{}, d[64]{};
    if (on && live.metro && !live.aside) {
        double beat = std::ceil(was - 1e-6), spb = live.rate * 60 / k.tempo;
        int from = (int)((beat - was) * spb);
        if (from < n) {
            bool one = std::fmod(beat, 4.) == 0;
            k.tick.ph = 0, k.tick.step = 6.283185307 * (one ? 1760 : 1175) / live.rate, k.tick.amp = (one ? .5f : .3f) * live.click, k.tick.fall = (float)std::exp(-1 / (live.rate * .011));
        } else from = 0;
        for (int i = std::max(0, from); i < n && k.tick.amp > .0005f; i++) {
            float v = k.tick.amp * (float)std::sin(k.tick.ph);
            c[i] = d[i] = v, k.tick.ph += k.tick.step, k.tick.amp *= k.tick.fall;
        }
    }
    if (!live.aside) {
        k.clicks.run(c, d, n, k.lag);
        for (int i = 0; i < n; i++) l[i] += c[i], r[i] += d[i];
    }
    if (!k.on) return;
    k.beat += n / live.rate * k.tempo / 60;
    if (k.beat >= k.to) {
        if (k.loop && k.to > k.from) {
            double past = k.beat - k.to;
            let_go(k), find(k, k.from), chase(k), k.beat = k.from + past, k.began = k.from;
        } else let_go(k), k.on = false, k.over = true;
    }
}
float soft(float x) {  // nothing louder than full, and no hard edge on the way there
    float a = std::fabs(x);
    return a < .8f ? x : std::copysign(.8f + .2f * std::tanh((a - .8f) / .2f), x);
}

// Nothing plays and everything has rung out. Other makers' plugins are asked all the time: some
// play along by themselves
bool silent() {
    Rack& k = live.rack;
    if (k.on || k.moved || k.cut > 0 || live.aside || mic.on()) return false;
    if (live.play) {
        double tail = std::max(live.play->tail(), live.through ? live.through->tail() : 0.);
        if (!live.phrase.empty() || !live.play->rests() || (live.through && !live.through->rests()) || live.hush <= (int64_t)((tail + 1) * live.rate)) return false;
    }
    auto rings = [](Engine* e) { return !e->rests() || e->still <= (int64_t)((e->tail() + 1) * live.rate); };
    for (const Track& x : k.tracks) if (heavy(x)) return false;
    for (const Bus& u : k.buses) if (std::any_of(u.fx.begin(), u.fx.end(), rings)) return false;
    return k.tick.amp <= .0005f;
}

// more, waited, patience: only for the microphone, see Mic::begin
void block(float* l, float* r, int n, int more = 0, float waited = 0, float patience = 0) {
    std::memset(l, 0, n * sizeof(float)), std::memset(r, 0, n * sizeof(float));
    std::lock_guard hold(live.lock);
    if (silent()) {  // a moment more, for what is held back behind plugins that look ahead
        if (live.quiet > (int64_t)(2 * live.rate)) return (void)(live.quiet += n);
        live.quiet += n;
    } else live.quiet = 0;
    alone = live.load > .6f ? 0 : ticks() + (int64_t)(n / live.rate * .35 * ticks_a_second());
    if ((hears = !live.aside && mic.on())) mic.begin(n, live.rate, more, waited, patience);
    const bool any = !live.rack.tracks.empty() || hears;
    if (any) for (int i = 0, m; i < n; i += m) {
        m = stride(live.rack, std::min(64, n - i));
        song(live.rack, l + i, r + i, m);
    }
    if (any && !(live.bare && live.aside)) for (int i = 0; i < n; i++) l[i] = soft(l[i]), r[i] = soft(r[i]);
    if (live.rack.cut > 0) {
        float step = 1.f / (float)(live.rate * .012), g = live.rack.cut;
        for (int i = 0; i < n; i++) l[i] *= g, r[i] *= g, g = std::max(0.f, g - step);
        if ((live.rack.cut = g) <= 0) clear(live.rack), mic.g = 0;
    }
    Timing t{live.tempo, live.beat, !live.phrase.empty()};
    double span = n / live.rate * live.tempo / 60;
    if (live.play) {
        float loud = 0;
        if (!live.phrase.empty()) {
            double from = live.beat, to = from + span;
            for (size_t i = 0; i < live.ends.size(); i++) if (live.ends[i].first < to) live.play->note(live.ends[i].second, 0), live.ends.erase(live.ends.begin() + i--);
            for (const Note& k : live.phrase) {
                double base = std::floor(from / live.beats) * live.beats;
                for (double at : {base + k.at, base + live.beats + k.at})
                    if (at >= from && at < to && (!live.once || at < live.beats)) live.play->note(k.key, k.vel), live.ends.push_back({at + k.len, k.key});
            }
        }
        float* o[2] = {l, r};
        const float* none[2] = {nullptr, nullptr};
        if (!any) {
            live.play->run(none, o, n, t);
            if (live.through) live.through->run((const float* const*)o, o, n, t);
            loud = top(l, r, n);
        }
        else {
            static thread_local std::vector<float> a, b;
            a.assign(n, 0), b.assign(n, 0);
            float* q[2] = {a.data(), b.data()};
            live.play->run(none, q, n, t);
            if (live.through) live.through->run((const float* const*)q, q, n, t);  // what is tried, not the song
            for (int i = 0; i < n; i++) l[i] += a[i], r[i] += b[i];
            loud = top(a.data(), b.data(), n);
        }
        if (loud > 1e-5f) live.hush = 0;
        else live.hush += n;
    }
    live.beat += span;
    if (hears) mic.came_out(l, r, n);
    crew.rest();
}
bool nap() { return live.quiet > (int64_t)(kNap * live.rate); }
// Asleep until something sounds, the speakers change or it ends. Looks up now and then by itself
void doze(const std::atomic<bool>& change) {
    std::unique_lock hold(live.bed);
    live.naps = true;
    while (live.naps && live.quiet && live.go && !live.again && !change) live.up.wait_for(hold, std::chrono::milliseconds(400));
    live.naps = false;
}

// The track it goes into is another one, or none: what belongs to that is done when its sound has faded
void settle() {
    std::lock_guard hold(live.lock);
    mic.unsettled = false;
    if (mic.at != mic.bus) mic.at = mic.bus.load(), mic.g = 0;
    hasten(live.rack), lay_out(live.rack);
}
#ifndef _WIN32
#include "mac/speakers.h"
#include "mac/mic.h"
#else
struct Changed final : IMMNotificationClient {  // headphones were plugged in, or other speakers chosen
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID id, void** o) override {
        if (id == __uuidof(IUnknown) || id == __uuidof(IMMNotificationClient)) return *o = this, S_OK;
        return *o = nullptr, E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return 1; }
    ULONG STDMETHODCALLTYPE Release() override { return 1; }
    HRESULT STDMETHODCALLTYPE OnDefaultDeviceChanged(EDataFlow flow, ERole role, LPCWSTR) override {
        std::lock_guard hold(live.which);
        if (flow == eRender && role == eConsole && live.want.empty()) live.again = true;
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE OnDeviceStateChanged(LPCWSTR id, DWORD) override {
        std::lock_guard hold(live.which);
        if (id && live.want == id) live.again = true;  // the ones that were picked came back, or went
        return S_OK;
    }
    HRESULT STDMETHODCALLTYPE OnDeviceAdded(LPCWSTR) override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnDeviceRemoved(LPCWSTR) override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnPropertyValueChanged(LPCWSTR, const PROPERTYKEY) override { return S_OK; }
} changed;
bool pick(IMMDeviceEnumerator* all, IMMDevice** dev) {
    std::wstring want;
    {
        std::lock_guard hold(live.which);
        want = live.want;
    }
    DWORD state = 0;
    if (!want.empty() && SUCCEEDED(all->GetDevice(want.c_str(), dev))) {
        if (SUCCEEDED((*dev)->GetState(&state)) && state == DEVICE_STATE_ACTIVE) return true;
        (*dev)->Release(), *dev = nullptr;
    }
    return SUCCEEDED(all->GetDefaultAudioEndpoint(eRender, eConsole, dev));
}
HANDLE came = CreateEventA(nullptr, FALSE, FALSE, nullptr);  // the microphone has handed something over
// When its next packet is due in a moment it is waited for: that saves almost a whole one
float meet(float patience) {
    if (mic.dev != 2 || mic.made_up || patience <= 0) return 0;
    const int64_t from = ticks();
    const uint64_t had = mic.mark;
    const float due = mic.period - (int32_t)(Mic::us() - (uint32_t)(had >> 32)) * 1e-6f;
    auto gone = [&] { return (float)((ticks() - from) / (double)ticks_a_second()); };
    if (due <= -.001f || due >= patience) return 0;
    for (float much = std::max(0.f, due) + .001f, left; mic.mark == had && (left = much - gone()) > 0;) WaitForSingleObject(came, (DWORD)std::ceil(left * 1000));
    return gone();
}
void speak() {  // the speaker's own thread
    if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED))) return;
    IMMDeviceEnumerator* all = nullptr;
    CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&all);
    if (all) all->RegisterEndpointNotificationCallback(&changed);
    DWORD task = 0;
    HANDLE fast = AvSetMmThreadCharacteristicsA("Pro Audio", &task);
    calm();
    std::vector<float> l, r;
    LARGE_INTEGER hz, t0, t1;
    QueryPerformanceFrequency(&hz);
    std::wstring here;  // which speakers these are
    while (all && live.go) {  // again from the start when the speakers change
        live.again = false;
        IMMDevice* dev = nullptr;
        IAudioClient* ac = nullptr;
        IAudioRenderClient* out = nullptr;
        WAVEFORMATEX* f = nullptr;
        HANDLE ready = CreateEventA(nullptr, FALSE, FALSE, nullptr);
        UINT32 size = 0, beat = 0;  // beat: what the speakers take at a time
        bool ok = pick(all, &dev) && SUCCEEDED(dev->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, (void**)&ac)) && SUCCEEDED(ac->GetMixFormat(&f)) && f->wBitsPerSample == 32 && f->nChannels >= 1;
        if (ok) {
            IAudioClient3* lean = nullptr;
            UINT32 usual, step, least, most;
            bool quick = SUCCEEDED(ac->QueryInterface(__uuidof(IAudioClient3), (void**)&lean)) && SUCCEEDED(lean->GetSharedModeEnginePeriod(f, &usual, &step, &least, &most)) &&
                         SUCCEEDED(lean->InitializeSharedAudioStream(AUDCLNT_STREAMFLAGS_EVENTCALLBACK, least, f, nullptr));
            if (lean) lean->Release();
            REFERENCE_TIME every = 0;
            beat = quick ? least : SUCCEEDED(ac->GetDevicePeriod(&every, nullptr)) ? (UINT32)(every * 1e-7 * f->nSamplesPerSec + .5) : 0;
            ok = quick || SUCCEEDED(ac->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_EVENTCALLBACK, 200000, 0, f, nullptr));
            ok = ok && SUCCEEDED(ac->SetEventHandle(ready)) && SUCCEEDED(ac->GetBufferSize(&size)) && SUCCEEDED(ac->GetService(__uuidof(IAudioRenderClient), (void**)&out));
        }
        LPWSTR name = nullptr;
        if (ok && SUCCEEDED(dev->GetId(&name)) && name) {
            if (!here.empty() && here != name) mic.elsewhere();
            here = name, CoTaskMemFree(name);
        }
        if (ok) {
            {
                std::lock_guard hold(live.lock);
                live.rate = f->nSamplesPerSec;
                if (live.play) live.play->prepare(live.rate);
                if (live.through) live.through->prepare(live.rate);
                for (Track& x : live.rack.tracks) if (x.play) x.play->prepare(live.rate);
                for (Bus& u : live.rack.buses) for (Engine* e : u.fx) e->prepare(live.rate);
                lay_out(live.rack);
            }
            l.resize(size), r.resize(size), ac->Start(), live.works = true, live.wait = size * 1000.f / f->nSamplesPerSec;
            // Someone hears themselves: not the whole buffer is kept full then, only what is taken at a
            // time and a little. Should that be too little three times in ten seconds, it is full again
            UINT32 aim = size;
            int missed = 0;
            int64_t last = 0;
            bool quickly = false, busy = false, full_up = false;  // busy: no time to wait for a packet. full_up: nor to go without a reserve
            while (live.go && !live.again) {
                if (nap()) {
                    ac->Stop(), doze(live.again), live.quiet = 0, aim = size;
                    if (!live.go || live.again || FAILED(ac->Reset()) || FAILED(ac->Start())) break;
                }
                if (WaitForSingleObject(ready, 500) != WAIT_OBJECT_0) break;
                UINT32 full = 0;
                BYTE* to = nullptr;
                if (FAILED(ac->GetCurrentPadding(&full))) break;
                int more = 0;
                float waited = 0, patience = 0;
                if (bool sings = mic.on() && beat; sings || quickly) {
                    if (sings != quickly) quickly = sings, missed = 0, sings ? timeBeginPeriod(1) : timeEndPeriod(1);
                    if (!full && aim < size) missed = ticks() - last > 10 * ticks_a_second() ? 1 : missed + 1, last = ticks();
                    busy = live.load > (busy ? .25f : .4f), full_up = live.load > (full_up ? .4f : .6f);
                    UINT32 keep = sings && missed < 3 && !full_up ? std::min(size, beat + std::max(beat / 8, (UINT32)f->nSamplesPerSec / 800)) : size;
                    if (keep != aim && sings && mic.flows) more = keep > aim ? 1 : -1, aim += more;
                    else if (keep != aim) aim = keep, more = (int)(aim - full) - (int)beat;
                    if (sings && aim > full && aim < size && !busy) waited = meet(patience = std::min(Mic::PATIENCE, .3f * beat / f->nSamplesPerSec));
                    mic.ahead = full / (float)f->nSamplesPerSec;
                    live.wait = aim * 1000.f / f->nSamplesPerSec;
                }
                if (aim <= full) continue;
                UINT32 n = aim - full;
                if (FAILED(out->GetBuffer(n, &to))) break;
                QueryPerformanceCounter(&t0);
                block(l.data(), r.data(), (int)n, more, waited, patience);
                QueryPerformanceCounter(&t1);
                float used = (float)((t1.QuadPart - t0.QuadPart) * (double)f->nSamplesPerSec / hz.QuadPart / n), old = live.load;
                live.load = old + (used - old) * (used > old ? .2f : .02f);
                float *o = (float*)to, g = live.gain;
                for (UINT32 i = 0; i < n; i++)
                    for (int c = 0; c < f->nChannels; c++) *o++ = c == 0 ? l[i] * g : c == 1 ? r[i] * g : 0;
                out->ReleaseBuffer(n, 0);
            }
            if (quickly) timeEndPeriod(1);
            ac->Stop(), live.works = false;
        } else Sleep(400);
        if (out) out->Release();
        if (ac) ac->Release();
        if (dev) dev->Release();
        if (f) CoTaskMemFree(f);
        CloseHandle(ready);
    }
    if (all) all->UnregisterEndpointNotificationCallback(&changed), all->Release();
    if (fast) AvRevertMmThreadCharacteristics(fast);
    CoUninitialize();
}
// The microphone: shared with everyone, and as often as Windows hands it over
struct Plugs final : IMMNotificationClient {  // one was plugged in or pulled out, or another is the usual one now
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID id, void** o) override {
        if (id == __uuidof(IUnknown) || id == __uuidof(IMMNotificationClient)) return *o = this, S_OK;
        return *o = nullptr, E_NOINTERFACE;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return 1; }
    ULONG STDMETHODCALLTYPE Release() override { return 1; }
    HRESULT STDMETHODCALLTYPE OnDefaultDeviceChanged(EDataFlow flow, ERole role, LPCWSTR) override { return flow == eCapture && role == eConsole ? look(nullptr) : S_OK; }
    HRESULT STDMETHODCALLTYPE OnDeviceStateChanged(LPCWSTR id, DWORD) override { return look(id); }
    HRESULT STDMETHODCALLTYPE OnDeviceAdded(LPCWSTR) override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnDeviceRemoved(LPCWSTR) override { return S_OK; }
    HRESULT STDMETHODCALLTYPE OnPropertyValueChanged(LPCWSTR, const PROPERTYKEY) override { return S_OK; }
    HRESULT look(LPCWSTR id) {
        std::lock_guard hold(mic.which);
        if (mic.dev != 2 || (id ? mic.want == id : mic.want.empty())) mic.again = true, mic.call.notify_all();
        return S_OK;
    }
};
struct Listener {
    IMMDeviceEnumerator* all = nullptr;
    HANDLE ready = CreateEventA(nullptr, FALSE, FALSE, nullptr);
    Plugs plugs;
    Sides sides;
    bool begin() {
        if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED)) || FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&all))) return false;
        all->RegisterEndpointNotificationCallback(&plugs);
        DWORD task = 0;
        AvSetMmThreadCharacteristicsA("Pro Audio", &task);
        return true;
    }
    void end() { if (all) all->UnregisterEndpointNotificationCallback(&plugs); }
    static bool reads(const WAVEFORMATEX* f) {  // the one kind of numbers that is read as it comes
        const WORD tag = f->wFormatTag == WAVE_FORMAT_EXTENSIBLE && f->cbSize >= 22 ? (WORD)((const WAVEFORMATEXTENSIBLE*)f)->SubFormat.Data1 : f->wFormatTag;
        return tag == WAVE_FORMAT_IEEE_FLOAT && f->wBitsPerSample == 32;
    }
    // One device from when it opens until it is let go. What came of it: 1 it ran, or why it didn't
    template <class Stays> int run(Stays stays) {
        std::wstring want;
        {
            std::lock_guard hold(mic.which);
            want = mic.want;
        }
        IMMDevice* dev = nullptr;
        IAudioClient* ac = nullptr;
        IAudioCaptureClient* in = nullptr;
        WAVEFORMATEX* f = nullptr;
        DWORD state = 0;
        HRESULT h = want.empty() ? all->GetDefaultAudioEndpoint(eCapture, eConsole, &dev) : all->GetDevice(want.c_str(), &dev);
        int came_of = -3;
        if (FAILED(h) || FAILED(dev->GetState(&state)) || state != DEVICE_STATE_ACTIVE) came_of = want.empty() ? -1 : -3, h = E_FAIL;
        else if (SUCCEEDED(h = dev->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, (void**)&ac)) && SUCCEEDED(h = ac->GetMixFormat(&f)) && f->nChannels >= 1) {
            const DWORD how = AUDCLNT_STREAMFLAGS_EVENTCALLBACK;
            double every = .01;
            IAudioClient3* lean = nullptr;
            UINT32 usual, step, least, most;
            WAVEFORMATEX* now = nullptr;
            bool quick = reads(f) && SUCCEEDED(ac->QueryInterface(__uuidof(IAudioClient3), (void**)&lean)) && SUCCEEDED(lean->GetSharedModeEnginePeriod(f, &usual, &step, &least, &most));
            if (quick && (h = lean->InitializeSharedAudioStream(how, least, f, nullptr)) == AUDCLNT_E_ENGINE_PERIODICITY_LOCKED && SUCCEEDED(lean->GetCurrentSharedModeEnginePeriod(&now, &least)))
                h = lean->InitializeSharedAudioStream(how, least, f, nullptr);  // another program has chosen already
            quick = quick && SUCCEEDED(h);
            if (now) CoTaskMemFree(now);
            if (lean) lean->Release();
            if (quick) every = least / (double)f->nSamplesPerSec;
            else if (h != E_ACCESSDENIED) {
                ac->Release(), ac = nullptr;  // one that was refused once isn't asked again
                if (SUCCEEDED(h = dev->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, (void**)&ac))) {
                    if (!reads(f)) {  // Windows makes of it what we read
                        int ch = std::min<int>(2, f->nChannels);
                        *f = {WAVE_FORMAT_IEEE_FLOAT, (WORD)ch, f->nSamplesPerSec, f->nSamplesPerSec * 4 * ch, (WORD)(4 * ch), 32, 0};
                        h = ac->Initialize(AUDCLNT_SHAREMODE_SHARED, how | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY, 200000, 0, f, nullptr);
                    } else h = ac->Initialize(AUDCLNT_SHAREMODE_SHARED, how, 200000, 0, f, nullptr);
                    REFERENCE_TIME t = 0;
                    if (SUCCEEDED(h) && SUCCEEDED(ac->GetDevicePeriod(&t, nullptr)) && t > 0) every = t * 1e-7;
                }
            }
            if (SUCCEEDED(h) && SUCCEEDED(h = ac->SetEventHandle(ready)) && SUCCEEDED(h = ac->GetService(__uuidof(IAudioCaptureClient), (void**)&in)) && SUCCEEDED(h = ac->Start())) {
                const int ch = f->nChannels, hz = (int)f->nSamplesPerSec;
                sides.begin(ch), mic.before = 0, mic.begins(hz, every), mic.dev = 2, live.wake();
                float lay = 0;
                int still = 0;
                while (stays() && !mic.again) {
                    if (WaitForSingleObject(ready, 500) != WAIT_OBJECT_0) {  // a Bluetooth one may take seconds to begin. One that never does isn't there
                        if (came_of == 1 || ++still >= 6) break;
                        continue;
                    }
                    UINT32 n = 0;
                    while (SUCCEEDED(h = in->GetNextPacketSize(&n)) && n) {
                        BYTE* data = nullptr;
                        DWORD flags = 0;
                        UINT64 when = 0;
                        if (FAILED(h = in->GetBuffer(&data, &n, &flags, nullptr, &when))) break;
                        const float* x = flags & AUDCLNT_BUFFERFLAGS_SILENT ? nullptr : (const float*)data;
                        const float* one = sides.take((int)n, hz, [&](int c, int i) { return x ? x[i * ch + c] : 0.f; });
                        mic.wrote(one, (int)n, Mic::us());
                        if (!(flags & AUDCLNT_BUFFERFLAGS_TIMESTAMP_ERROR) && when) {  // how long its newest sound was under way
                            float s = (float)(ticks() / (double)ticks_a_second() - when * 1e-7 - n / (double)hz);
                            if (s >= 0 && s < .5f) lay += (s - lay) * (lay ? .02f : 1.f), mic.before = lay;
                        }
                        in->ReleaseBuffer(n), SetEvent(came), came_of = 1;
                    }
                    if (FAILED(h)) break;
                }
                if (mic.again || !stays()) came_of = 1;  // it wasn't its fault
                ac->Stop();
            }
        }
        if (h == E_ACCESSDENIED) came_of = -2;
        if (in) in->Release();
        if (ac) ac->Release();
        if (dev) dev->Release();
        if (f) CoTaskMemFree(f);
        return came_of;
    }
};
#endif
}  // namespace
static void speaker(bool on, bool look = false);
namespace {
// The microphone's own thread: from the first time it is switched on. It has the device, and does
// what would hold up whoever switches it
void attend() {
    Listener it;
    const bool able = it.begin();
    int asked = -1, ran = 0;
    int64_t lost = 0;
    for (;;) {
        {
            std::unique_lock hold(mic.which);
            mic.call.wait(hold, [] { return mic.wants() || mic.unsettled || mic.leave; });
        }
        if (mic.leave) return it.end(), mic.gone = true, (void)0;
        if (asked != mic.asked) asked = mic.asked, lost = ticks(), ran = 0;
        int came_of = 0;
        if (mic.wants()) {
            mic.again = false;
            if (mic.dev >= 0) mic.dev = 1;
            came_of = !able ? -3 : it.run([&] {  // it stays open: also while its sound fades away
                if (mic.unsettled && mic.bus >= 0 && mic.settled()) settle();
                return mic.wants() || (mic.bus < 0 && !mic.settled());
            });
        }
        if (mic.unsettled) {
            while (!mic.settled()) std::this_thread::sleep_for(std::chrono::milliseconds(2));
            settle();
            if (mic.bus < 0) speaker(false, true);
        }
        if (!mic.wants()) { mic.dev = 0; continue; }
        if (asked != mic.asked) continue;
        if (came_of == 1) ran = 1, lost = ticks(), mic.dev = 1;  // another one was chosen, or it went: again, at once
        else if (came_of) {
            // not there for a moment is no reason to give up. Not allowed is
            if (came_of == -2) mic.dev = -2;
            else if (ticks() - lost > ticks_a_second() * (ran || came_of == -3 ? 5 : 1)) mic.dev = ran ? -3 : came_of;
            else mic.dev = 1;
        } else continue;
        std::unique_lock hold(mic.which);
        mic.call.wait_for(hold, std::chrono::milliseconds(came_of == 1 ? 30 : 300), [&] { return mic.again || !mic.wants() || mic.asked != asked; });
    }
}
}  // namespace

// look: only what sounds here decides, as it is now
static void speaker(bool on, bool look) {
    static std::mutex one;
    std::lock_guard hold(one);
    if (look) {
        std::lock_guard song(live.lock);
        on = !live.rack.tracks.empty() || live.play || live.through;
    }
    if (mic.bus >= 0) on = true;
#ifndef _WIN32  // a program that ends while it plays: the speakers go quiet first, or its end is a crash
    static const int quits = std::atexit([] {
        mic.bus = -1, mic.leave = true, mic.tell(), speaker(false);
        for (int i = 0; i < 100 && mic.lives && !mic.gone; i++) std::this_thread::sleep_for(std::chrono::milliseconds(5));
    });
    (void)quits;
#endif
    if (live.aside || mic.trial > 0) on = false;
    if (on && !live.go) live.go = true, live.th = std::thread(speak);
    if (!on && live.go) live.go = false, live.wake(), live.th.join();
}

Gate& host_lock() { return live.lock; }
Engine* engine_of(void* unit) { return unit ? ((Unit*)unit)->e.get() : nullptr; }
Engine* foreign_open(const wchar_t* path, const char* cid, double rate, std::string& why);  // foreign.cpp
// A VST 3 of another maker, as a unit like ours: `cid` (16 bytes) picks one class of the file, or
// null the first. Null when it can't be played, and the reason in `why`.
API Unit* lang_open(const wchar_t* path, const char* cid, double rate, char* why, int room) {
    std::string said;
    Engine* e = foreign_open(path, cid, rate, said);
    if (!e) {
        if (why && room > 0) snprintf(why, room, "%s", said.c_str());
        return nullptr;
    }
    Unit* u = new Unit;
    u->e.reset(e), u->rate = rate;
    return u;
}
static void again_at(double rate) {  // everything at this rate, under the lock
    live.rate = rate;
    for (Track& x : live.rack.tracks) if (x.play) x.play->prepare(rate);
    for (Bus& u : live.rack.buses) for (Engine* e : u.fx) e->prepare(rate);
    hasten(live.rack), lay_out(live.rack);
}
API const char* lang_describe() {
    static std::string all = describe();
    return all.c_str();
}
API Unit* lang_new(int plugin, double rate) {
    auto& all = plugins();
    if (plugin < 0 || plugin >= (int)all.size()) return nullptr;
    Unit* u = new Unit;
    u->e.reset(Engine::make(all[plugin])), u->rate = rate, u->e->prepare(rate);
    return u;
}
Engine* make_stand();  // stand.cpp
std::string about_stand();
API const char* lang_stands() {
    static std::string all = about_stand();
    return all.c_str();
}
API Unit* lang_stand(double rate) {
    Unit* u = new Unit;
    u->e.reset(make_stand()), u->rate = rate, u->e->prepare(rate);
    return u;
}
API void lang_free(Unit* u) {
    std::lock_guard hold(live.lock);
    if (live.play == u->e.get()) live.play = nullptr, live.phrase.clear(), live.ends.clear();
    if (live.through == u->e.get()) live.through = nullptr;
    std::erase(hurried, u->e.get());
    for (Curve& c : live.rack.curves) if (c.what == u->e.get()) c.what = nullptr;
    for (Track& x : live.rack.tracks) if (x.play == u->e.get()) x.play = nullptr;
    for (Bus& b : live.rack.buses)
        for (size_t i = b.fx.size(); i--;) if (b.fx[i] == u->e.get()) b.fx.erase(b.fx.begin() + i), b.mix.erase(b.mix.begin() + i);
    delete u;
}
// A hand on something the automation moves: from now until the song stops it is the hand's
static void held(int kind, int index, int slot, Engine* what, float v) {
    for (Curve& c : live.rack.curves)
        if (c.kind == kind && c.slot == slot && (kind > 4 ? c.what == what : c.index == index)) c.held = live.rack.on, c.rest = c.now = v;
}
void host_held(Engine* e, uint32_t id, float v) { held(6, 0, (int)id, e, v); }  // under the lock
API void lang_turn(Unit* u, int knob, float v) {
    if (knob < 0 || knob >= u->e->count) return;
    std::lock_guard hold(live.lock);
    u->e->turn(knob, v);
    held(5, 0, knob, u->e.get(), v);
}
API float lang_knob(Unit* u, int knob) { return knob < 0 || knob >= u->e->count ? 0 : u->e->knob(knob); }
API void lang_preset(Unit* u, int n) {
    std::lock_guard hold(live.lock);
    u->e->load(n);
}
API void lang_note(Unit* u, int key, float vel) {
    if (key < 0 || key > 127) return;
    std::lock_guard hold(live.lock);
    u->e->still = 0, u->e->note(key, vel), live.wake();
}
API void lang_hush(Unit* u) {
    std::lock_guard hold(live.lock);
    u->e->reset();
}
API int lang_state(Unit* u, char* to, int room) {
    std::string s = u->e->save();
    if (to && (int)s.size() < room) std::memcpy(to, s.c_str(), s.size() + 1);
    return (int)s.size();
}
API int lang_restore(Unit* u, const char* state) {
    std::lock_guard hold(live.lock);
    return u->e->restore(state);
}
// l and r: what goes in (an effect) and what comes out
API void lang_run(Unit* u, float* l, float* r, int n, double tempo, double beat, int playing) {
    auto was = calm();
    for (int at = 0; at < n; at += 512) {
        int m = n - at < 512 ? n - at : 512;
        float* o[2] = {l + at, r + at};
        const float* in[2] = {l + at, r + at};
        u->e->run(in, o, m, {tempo, beat + at / u->rate * tempo / 60, playing != 0});
    }
    uncalm(was);
}
API int lang_scope(Unit* u, float* to, int n, float* level) {
    int at = u->e->scope_at;
    for (int i = 0; i < n; i++) to[i] = u->e->scope[(at - n + i + 2 * Engine::SCOPE) % Engine::SCOPE];
    level[0] = u->e->level[0], level[1] = u->e->level[1], level[2] = u->e->beat;
    for (int i = 0; i < 8; i++) level[3 + i] = u->e->extra[i];
    return u->e->changed;
}
// sound on the speakers: an instrument, an effect behind it, or both
API void lang_live(Unit* play, Unit* through) {
    {
        std::lock_guard hold(live.lock);
        live.play = play ? play->e.get() : nullptr, live.through = through ? through->e.get() : nullptr;
        live.phrase.clear(), live.ends.clear();
        if (live.play) live.play->prepare(live.rate);
        if (live.through) live.through->prepare(live.rate);
        live.wake();
    }
    speaker(play || through || !live.rack.tracks.empty());
}
// The devices there are, a line each: its id, a tab, its name. Microphones: the usual one comes first
static int listed(bool mics, char* to, int room) {
    std::string s;
#ifndef _WIN32
    for (AudioObjectID d : mics ? microphones() : devices()) {
        std::string id = called(d, kAudioDevicePropertyDeviceUID), name = called(d, kAudioObjectPropertyName);
        for (std::string* x : {&id, &name}) for (char& c : *x) if (c == '\t' || c == '\n') c = ' ';
        if (!id.empty() && name != "FruityLang listens") s += (s.empty() ? "" : "\n") + id + "\t" + name;
    }
#else
    bool com = SUCCEEDED(CoInitializeEx(nullptr, COINIT_MULTITHREADED));
    auto say = [&](const wchar_t* w) {
        char n[512] = "";
        WideCharToMultiByte(CP_UTF8, 0, w, -1, n, sizeof n, nullptr, nullptr);
        for (char* c = n; *c; c++) if (*c == '\t' || *c == '\n') *c = ' ';
        s += n;
    };
    IMMDeviceEnumerator* all = nullptr;
    IMMDeviceCollection* some = nullptr;
    UINT many = 0;
    if (SUCCEEDED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&all)) && SUCCEEDED(all->EnumAudioEndpoints(mics ? eCapture : eRender, DEVICE_STATE_ACTIVE, &some))) some->GetCount(&many);
    LPWSTR usual = nullptr;
    if (IMMDevice* d = nullptr; mics && all && SUCCEEDED(all->GetDefaultAudioEndpoint(eCapture, eConsole, &d))) d->GetId(&usual), d->Release();
    for (UINT i = 0; i < many; i++) {
        IMMDevice* d = nullptr;
        IPropertyStore* p = nullptr;
        LPWSTR id = nullptr;
        std::string before;
        PROPVARIANT v;
        PropVariantInit(&v);
        const PROPERTYKEY name{{0xa45c254e, 0xdf1c, 0x4efd, {0x80, 0x20, 0x67, 0xd1, 0x46, 0xa8, 0x50, 0xe0}}, 14};
        if (SUCCEEDED(some->Item(i, &d)) && SUCCEEDED(d->GetId(&id)) && SUCCEEDED(d->OpenPropertyStore(STGM_READ, &p)) && SUCCEEDED(p->GetValue(name, &v)) && v.vt == VT_LPWSTR) {
            if (usual && !wcscmp(usual, id)) before.swap(s);
            s += s.empty() ? "" : "\n", say(id), s += "\t", say(v.pwszVal);
            if (!before.empty()) s += "\n" + before;
        }
        PropVariantClear(&v);
        if (p) p->Release();
        if (id) CoTaskMemFree(id);
        if (d) d->Release();
    }
    if (usual) CoTaskMemFree(usual);
    if (some) some->Release();
    if (all) all->Release();
    if (com) CoUninitialize();
#endif
    if (to && room > 0) snprintf(to, room, "%s", s.c_str());
    return (int)s.size();
}
API int lang_speakers(char* to, int room) { return listed(false, to, room); }
API void lang_speaker(const wchar_t* id) {  // play on these, or (none) on what Windows has chosen
    std::lock_guard hold(live.which);
    std::wstring want = id ? id : L"";
    if (want != live.want) live.want = want, live.again = true;
}
API void lang_health(float* to) { to[0] = live.works ? live.load.load() : 0, to[1] = live.works ? live.wait.load() : 0; }
API void lang_crew(int hands) { crew.size = hands; }  // before the first sound: how many cores beside this one
API void lang_metro(int on) { live.metro = on != 0; }
API void lang_click(float loud) { live.click = std::fmin(3.f, std::fmax(0.f, loud)); }
API int lang_lag() {  // samples the song comes late, because of plugins that look ahead
    std::lock_guard hold(live.lock);
    line_up(live.rack);
    return live.rack.lag;
}
void host_key(int track, int key, float vel) {  // midi.cpp
    std::lock_guard hold(live.lock);
    if (track < (int)live.rack.tracks.size()) strike(live.rack.tracks[track], key, vel);
}
void host_move(int track, int what, float v) {
    std::lock_guard hold(live.lock);
    Engine* e = track < (int)live.rack.tracks.size() ? live.rack.tracks[track].play : nullptr;
    if (e) live.wake(), what == 0 ? e->bend(v) : what == 1 ? e->wheel(v) : e->pedal(v >= .5f);
}
#ifndef _WIN32
API int lang_own(float* to, int room, uint64_t* at) {  // what went to the speakers since `at`, in stereo
    uint64_t now = gone.load(std::memory_order_acquire);
    if (now < *at || now - *at > KEPT / 2) *at = now > KEPT / 2 ? now - KEPT / 2 : 0;
    int n = 0;
    for (; n < room && *at < now; n++, ++*at) to[n * 2] = kept[*at % KEPT * 2], to[n * 2 + 1] = kept[*at % KEPT * 2 + 1];
    return n;
}
#endif
API int lang_works() { return live.works; }
API void lang_loud(float gain) { live.gain = gain; }

// ── the microphone into a mixer track ──
API int lang_mics(char* to, int room) { return listed(true, to, room); }
// Into this track, before its effects: 0 is the master, below 0 it is off. Comes back at once: the
// device is opened, and let go again, by the microphone's own thread
API void lang_mic(int bus, const wchar_t* id) {
    static std::mutex one;
    std::lock_guard alone_here(one);
    sinc();  // worked out here, not while music plays
    if (bus >= 0) {
        std::lock_guard hold(mic.which);
        std::wstring want = id ? id : L"";
        if (want != mic.want) mic.want = want, mic.again = true;
        if (mic.bus < 0 || mic.howled || mic.dev < 0) mic.asked++, mic.dry = 0, mic.dev = mic.dev == 2 ? 2 : 1;
    }
    {
        std::lock_guard hold(live.lock);
        Rack& k = live.rack;
        for (Bus& u : k.buses) u.l.resize(64), u.r.resize(64), u.dry.resize(u.fx.size());
        if (bus >= 0) mic.calm_down();
        const bool other = mic.bus != std::max(-1, bus);
        mic.bus = std::max(-1, bus), mic.since = ticks();
        if (mic.g <= 0 && bus >= 0) mic.at = bus;
        // where nothing sounds there is nothing to wait for
        if (bus >= 0 && (mic.at == bus || mic.trial > 0 || !live.works)) hasten(k), lay_out(k);
        else if (mic.trial > 0) hasten(k), lay_out(k);
        else if (other) mic.unsettled = true;
        live.wake();
    }
    if (bus >= 0) speaker(true);
    static std::once_flag first;
    if (mic.trial <= 0) std::call_once(first, [] { mic.lives = true, std::thread(attend).detach(); });
    mic.tell();
}
API void lang_mic_gain(float gain) { mic.gain = std::isfinite(gain) ? std::clamp(gain, 0.f, 64.f) : 1.f; }
// how it goes: 0 off, 1 opening, 2 on, 3 it howled, 4 other speakers play now, -1 no microphone, -2 not allowed, -3 lost; the
// loudest since the last look; ms from the microphone to the speakers; how often it ran dry
API void lang_mic_state(float* to) {
    const int bus = mic.bus, dev = mic.dev;
    to[0] = bus < 0 ? 0.f : mic.howled ? mic.away ? 4.f : 3.f : mic.made_up ? 2.f : dev ? (float)dev : 1.f;
    to[1] = mic.peak.exchange(0), to[2] = 0, to[3] = (float)mic.dry;
    if (bus >= 0 && mic.flows) to[2] = (mic.wait + mic.before + mic.after) * 1000;
}
// For tests: this sound instead of any device, once. It goes on as silence. None: the real one again
API void lang_mic_fake(const float* mono, int n, double rate) {
    mic.made_up = mono && n > 0 && rate > 0;
    for (int i = 0; i < 200 && mic.dev == 2; i++) {  // the real one lets go first
        mic.again = true;
        std::this_thread::sleep_for(std::chrono::milliseconds(5));
    }
    std::lock_guard hold(live.lock);
    mic.fake.s.assign(mono, mono + (mic.made_up ? n : 0)), mic.fake.played.assign(1 << 16, 0);
    mic.fake.rate = rate, mic.fake.time = 0, mic.fake.sent = mic.fake.packets = 0, mic.fake.ring1 = mic.fake.ring2 = mic.fake.ring3 = 0, mic.fake.dice = 1, mic.mark = 0;
    // a device says a round number, and its clock is a little off
    double said = rate;
    for (double x : {8000., 16000., 22050., 24000., 32000., 44100., 48000., 88200., 96000., 192000.}) if (std::fabs(rate / x - 1) < .01) said = x;
    mic.begins(said, mic.fake.packet);
}
// For tests: a device's channels as one. x: n times ch samples, handed over `packet` at a time
API void lang_mic_sides(const float* x, int n, int ch, double rate, int packet, float* to) {
    Sides s;
    s.begin(ch);
    for (int at = 0, m; at < n; at += m) {
        m = std::min(packet, n - at);
        const float* one = s.take(m, rate, [&](int c, int i) { return x[(at + i) * ch + c]; });
        std::copy(one, one + m, to + at);
    }
}
// For tests: no speakers, `lang_render` pulls at this rate with the microphone in it. 0: as before.
// Before lang_mic_fake. packet, jitter: ms between two packets of the made-up microphone, and how late one may be. room,
// away: how much of what comes out it hears again, and ms until then. how: 1 its sound goes round
// and round, 2 a packet that is due in a moment isn't waited for, 4 the room has one pitch of its own
API void lang_mic_trial(double rate, double packet, double jitter, double room, double away, int how) {
    mic.trial = rate > 0 ? rate : 0;
    if (rate > 0) speaker(false), mic.ahead = 0;  // nor what the real ones had kept
    {
        std::lock_guard hold(live.lock);
        mic.fake.packet = packet > 0 ? packet / 1000 : .01, mic.fake.jitter = jitter / 1000, mic.fake.room = room, mic.fake.away = away / 1000, mic.fake.round = how & 1, mic.fake.hurries = (how & 2) != 0, mic.fake.rings = (how & 4) != 0;
        if (rate > 0) again_at(rate);
    }
    if (rate <= 0) speaker(false, true);
}
// notes: (beat, length, key, velocity) each; none stops it
API void lang_phrase(const float* notes, int many, double beats, double tempo, int once) {
    std::lock_guard hold(live.lock);
    if (live.play) for (auto& e : live.ends) live.play->note(e.second, 0);
    live.phrase.clear(), live.ends.clear(), live.beat = 0, live.beats = beats, live.once = once != 0;
    if (tempo > 0) live.tempo = tempo;
    for (int i = 0; i < many; i++) live.phrase.push_back({notes[i * 4], notes[i * 4 + 1], (int)notes[i * 4 + 2], notes[i * 4 + 3]});
}

// ── the whole song ──
API std::shared_ptr<Wave>* lang_wave(const float* l, const float* r, int n, double rate) {
    auto w = std::make_shared<Wave>();
    sinc();  // worked out here, not while music plays
    w->l.assign(l, l + n), w->r.assign(r, r + n), w->rate = rate;
    return new std::shared_ptr<Wave>(w);
}
API void lang_wave_free(std::shared_ptr<Wave>* w) { delete w; }  // a channel that still plays it keeps its own hold
struct TrackIn { Unit* play; std::shared_ptr<Wave>* wave; float vol, pan; int bus, cut, mute, holds; };
struct BusIn { Unit* const* fx; const float* mix; int many; float vol, pan; int mute; };
// The rack and the mixer as they are now. What goes on sounding is not interrupted.
API void lang_rack(const TrackIn* t, int tracks, const BusIn* b, int buses) {
    {
        std::lock_guard hold(live.lock);
        Rack& k = live.rack;
        std::vector<Engine*> had;
        for (Track& x : k.tracks) had.push_back(x.play);
        for (Bus& u : k.buses) had.insert(had.end(), u.fx.begin(), u.fx.end());
        auto fresh = [&](Engine* e) { if (std::find(had.begin(), had.end(), e) == had.end()) e->prepare(live.rate), e->still = 0; };
        k.tracks.resize(tracks);
        for (int i = 0; i < tracks; i++) {
            Track& x = k.tracks[i];
            Engine* e = t[i].play ? t[i].play->e.get() : nullptr;
            if (e && std::find(had.begin(), had.end(), e) == had.end()) fresh(e), e->still = 1ll << 60;  // never played: asleep
            std::shared_ptr<Wave> w = t[i].wave ? *t[i].wave : nullptr;
            if (x.wave != w) for (Hit& h : x.hits) h.on = false;
            if (t[i].mute && !x.mute && e) e->reset();
            x.play = e, x.wave = w, x.vol = t[i].vol, x.pan = t[i].pan, x.bus = t[i].bus, x.cut = t[i].cut, x.mute = t[i].mute, x.holds = t[i].holds;
        }
        k.buses.resize(std::max(1, buses));
        for (int i = 0; i < buses; i++) {
            Bus& u = k.buses[i];
            u.fx.clear(), u.mix.assign(b[i].mix, b[i].mix + b[i].many), u.vol = b[i].vol, u.pan = b[i].pan, u.mute = b[i].mute;
            for (int j = 0; j < b[i].many; j++) fresh(b[i].fx[j]->e.get()), u.fx.push_back(b[i].fx[j]->e.get());
        }
        for (Bus& u : k.buses) u.l.resize(64), u.r.resize(64), u.dry.resize(u.fx.size());
        k.moved = false;  // the levels are as given: the automation sets its own again
        rested = !buses, hasten(k), lay_out(k), live.wake();
    }
    speaker(tracks || live.play || live.through);
}
// notes: (beat, length, channel, key, velocity 0..1) each, by when they start
API void lang_song(const double* e, int many, double from, double to, double tempo, int loop) {
    std::lock_guard hold(live.lock);
    Rack& k = live.rack;
    k.notes.clear(), k.from = from, k.to = to, k.tempo = tempo, k.loop = loop != 0;
    for (int i = 0; i < many; i++, e += 5) k.notes.push_back({e[0], e[1], (int)e[2], (int)e[3], (float)e[4]});
    find(k, k.beat);
}
struct CurveIn { int kind, index, slot; Unit* what; float rest; int many; const double* points; };  // (beat, value) each
API void lang_curves(const CurveIn* c, int many) {
    std::lock_guard hold(live.lock);
    Rack& k = live.rack;
    if (k.moved) for (Curve& x : k.curves) if (!x.held) put(k, x, x.rest);
    std::vector<Curve> was;
    was.swap(k.curves), k.moved = false;
    for (int i = 0; i < many; i++) {
        Curve x{c[i].kind, c[i].index, c[i].slot, c[i].what ? c[i].what->e.get() : nullptr, c[i].rest, c[i].rest, {}, false, c[i].rest};
        for (int j = 0; j < c[i].many; j++) x.points.push_back({c[i].points[j * 2], (float)c[i].points[j * 2 + 1]});
        for (Curve& o : was) if (o.held && o.kind == x.kind && o.index == x.index && o.slot == x.slot && o.what == x.what) {
            x.held = true;
            if (std::abs(x.base - o.base) < 1e-6f) x.rest = o.rest, x.now = o.now - 1, put(k, x, o.now);  // not in the song yet
        }
        k.curves.push_back(std::move(x));
    }
}
// One level, now, without the whole song again. kind: 0 channel volume, 1 its pan, 2 mixer volume, 3 pan, 4 an effect's mix
API void lang_level(int kind, int index, int slot, float v) {
    std::lock_guard hold(live.lock);
    if (kind < 0 || kind > 4 || index < 0 || slot < 0) return;
    Curve c{kind, index, slot};
    c.now = v - 1;  // never where it is already
    put(live.rack, c, v), held(kind, index, slot, nullptr, v);
}
// FL Studio has the music now: everything here is gone in a hundredth of a second, tails too
API void lang_cut() {
    std::lock_guard hold(live.lock);
    let_go(live.rack), live.rack.on = false;
    if (live.go && live.works) live.rack.cut = 1;
    else clear(live.rack);
}
API void lang_play(double beat, int on) {
    std::lock_guard hold(live.lock);
    Rack& k = live.rack;
    if (on && k.cut > 0) clear(k);
    let_go(k), k.over = false;
    if (on) find(k, beat), chase(k), k.began = beat;
    else for (Track& x : k.tracks) for (Hit& h : x.hits) h.down = 1.f / (float)(live.rate * .03);
    k.on = on != 0, live.wake();
    if (!on) for (Curve& c : k.curves) c.held = false;
}
// where the song is, and how loud everything was since the last look. Below 0: it is over
API double lang_now(float* tracks, int n, float* buses, int m) {
    std::lock_guard hold(live.lock);
    Rack& k = live.rack;
    for (int i = 0; i < n; i++) tracks[i] = i < (int)k.tracks.size() ? std::exchange(k.tracks[i].peak, 0.f) : 0;
    for (int i = 0; i < m; i++) buses[i] = i < (int)k.buses.size() ? std::exchange(k.buses[i].peak, 0.f) : 0;
    double heard = k.beat - (k.on ? k.lag / live.rate * k.tempo / 60 : 0);  // what is on the speakers, not what is being made
    return k.over ? -1 : std::max(std::min(k.began, k.beat), heard);
}
API void lang_hit(int track, int key, float vel) {  // a key on one channel, into the mixer like the song
    std::lock_guard hold(live.lock);
    if (track >= 0 && track < (int)live.rack.tracks.size() && key >= 0 && key < 128) strike(live.rack.tracks[track], key, vel);
}
// The song into memory, faster than it plays: for export without FL. The speakers have to be quiet.
API void lang_render(float* l, float* r, int n) {
    auto was = calm();
    for (int at = 0; at < n; at += 512) block(l + at, r + at, std::min(512, n - at));
    uncalm(was);
}
// `lang_render` as it is, over full too: for parts that are added up later
API void lang_bare(int on) { live.bare = on != 0; }
// from now on `lang_render` alone pulls the music, at this rate. 0: the speakers have it again
API void lang_rate(double rate) {
    live.aside = rate > 0;
    if (rate <= 0) {  // whoever hears themselves goes on
        if (mic.bus < 0) return;
        {
            std::lock_guard hold(live.lock);
            mic.g = 0, mic.trial > 0 ? again_at(mic.trial) : (hasten(live.rack), lay_out(live.rack));
        }
        return speaker(true);
    }
    speaker(false);
    std::lock_guard hold(live.lock);
    hasten(live.rack);  // no one is heard in a file: its effects take their time
    again_at(rate);
}
