// What FruityLang itself calls: the same sounds, played straight to the speakers, so a plugin can
// be heard and tried in the app before (or without) FL having it.
#include <windows.h>
#include <audioclient.h>
#include <avrt.h>
#include <mmdeviceapi.h>
#include <immintrin.h>
#include <algorithm>
#include <cstring>
#include <mutex>
#include <thread>
#include <tuple>
#include <utility>
#include <vector>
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
struct Track {
    Engine* play = nullptr;
    std::shared_ptr<Wave> wave;
    float vol = .78f, pan = 0, peak = 0;
    int bus = 0, next = 0;
    bool cut = false, mute = false, holds = false;  // holds: the sample stops when its note does
    Hit hits[24];
};
struct Bus {
    std::vector<Engine*> fx;
    std::vector<float> mix;
    float vol = 1, pan = 0, peak = 0;
    bool mute = false;
    std::vector<float> l, r;
};
struct Event { double beat, len; int track, key; float vel; };
struct Curve {  // automation: one thing that moves with the song, straight from point to point
    int kind = 0, index = 0, slot = 0;  // 0 channel volume, 1 its pan, 2 mixer volume, 3 pan, 4 an effect's mix, 5 a knob of `what`
    Engine* what = nullptr;
    float rest = 0, now = 0;  // how it stands outside the song
    std::vector<std::pair<double, float>> points;
};
struct Rack {
    std::vector<Curve> curves;
    bool moved = false;
    std::vector<Track> tracks;
    std::vector<Bus> buses{1};
    std::vector<Event> notes;  // by when they start
    std::vector<std::tuple<double, int, int>> ends;  // beat, track, key
    double beat = 0, from = 0, to = 4, tempo = 120;
    size_t at = 0;
    bool on = false, loop = true, over = false;
    float rest = 0;  // how long nothing has been heard
    float cut = 0;  // FL takes over: from 1 to 0 in a moment, then nothing rings on
};
struct Live {
    Rack rack;
    std::mutex lock;
    Engine *play = nullptr, *through = nullptr;  // the instrument, and an effect behind it
    std::vector<Note> phrase;                    // loops, when there is one
    std::vector<std::pair<double, int>> ends;
    double beats = 0, beat = 0, tempo = 120, rate = 48000;
    bool once = false;
    std::atomic<bool> go{false}, works{false}, aside{false};  // aside: a file is being made, not sound
    std::atomic<float> gain{.9f};
    std::thread th;
} live;

const float kLevel = .776f;  // a channel at rest is as loud as in FL, so nothing jumps when it takes over

void strike(Track& t, int key, float vel) {
    if (t.play) return t.play->note(key, vel);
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
void ring(Track& t, float* l, float* r, int n) {  // a sample channel's own sound, added to l and r
    const Wave& w = *t.wave;
    int size = (int)w.l.size();
    for (Hit& h : t.hits) {
        if (!h.on) continue;
        for (int i = 0; i < n; i++) {
            int a = (int)h.at;
            if (a + 1 >= size || h.fade <= 0) { h.on = false; break; }
            float f = (float)(h.at - a), g = h.gain * h.fade;
            l[i] += (w.l[a] + (w.l[a + 1] - w.l[a]) * f) * g, r[i] += (w.r[a] + (w.r[a + 1] - w.r[a]) * f) * g;
            h.at += h.step, h.fade -= h.down;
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
    } else if (c.what) c.what->turn(c.slot, v);
}
void move(Rack& k) {  // where the automation has everything at this beat
    if (!k.on && !k.moved) return;
    for (Curve& c : k.curves) {
        if (!k.on || c.points.empty() || k.beat < c.points[0].first) { put(k, c, c.rest); continue; }
        auto b = std::upper_bound(c.points.begin(), c.points.end(), k.beat, [](double x, auto& p) { return x < p.first; });
        auto a = b - 1;
        put(k, c, b == c.points.end() || b->first <= a->first ? a->second : a->second + (b->second - a->second) * (float)((k.beat - a->first) / (b->first - a->first)));
    }
    k.moved = k.on;
}
void song(Rack& k, float* l, float* r, int n) {  // adds the whole rack, n <= 64 at a time so notes are on time
    const float* none[2] = {nullptr, nullptr};
    static thread_local float a[64], b[64], c[64], d[64];
    move(k);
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
    for (Track& x : k.tracks) {
        if (!x.play && !x.wave) continue;
        float* o[2] = {a, b};
        std::memset(a, 0, n * 4), std::memset(b, 0, n * 4);
        if (x.play) x.play->run(none, o, n, t);
        else ring(x, a, b, n);
        if (x.mute) continue;
        Bus& u = k.buses[(size_t)x.bus < k.buses.size() ? x.bus : 0];
        // FL's own volume knob and pan, measured: as loud in the middle as at the sides
        float g = (std::exp(2.4f * x.vol) - 1) / 5.501f * kLevel, way = (1 + x.pan) * .785398f;
        float gl = g * 1.41421f * std::cos(way), gr = g * 1.41421f * std::sin(way);
        for (int i = 0; i < n; i++) {
            float p = a[i] * gl, q = b[i] * gr;
            u.l[i] += p, u.r[i] += q;
            x.peak = std::fmax(x.peak, std::fmax(std::fabs(p), std::fabs(q)));
        }
    }
    for (size_t i = k.buses.size(); i--;) {  // the master, 0, comes last
        Bus& u = k.buses[i];
        for (size_t j = 0; j < u.fx.size(); j++) {
            float* o[2] = {c, d};
            const float* in[2] = {u.l.data(), u.r.data()};
            u.fx[j]->run(in, o, n, t);
            float m = u.mix[j];
            for (int s = 0; s < n; s++) u.l[s] += (c[s] - u.l[s]) * m, u.r[s] += (d[s] - u.r[s]) * m;
        }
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
    if (!k.on) return;
    k.beat += n / live.rate * k.tempo / 60;
    if (k.beat >= k.to) {
        if (k.loop && k.to > k.from) {
            double past = k.beat - k.to;
            let_go(k), find(k, k.from), k.beat = k.from + past;
        } else let_go(k), k.on = false, k.over = true;
    }
}
float soft(float x) {  // nothing louder than full, and no hard edge on the way there
    float a = std::fabs(x);
    return a < .8f ? x : std::copysign(.8f + .2f * std::tanh((a - .8f) / .2f), x);
}

void block(float* l, float* r, int n) {
    std::memset(l, 0, n * sizeof(float)), std::memset(r, 0, n * sizeof(float));
    std::lock_guard hold(live.lock);
    if (!live.rack.tracks.empty()) for (int i = 0; i < n; i += 64) song(live.rack, l + i, r + i, std::min(64, n - i));
    if (!live.rack.tracks.empty()) for (int i = 0; i < n; i++) l[i] = soft(l[i]), r[i] = soft(r[i]);
    if (live.rack.cut > 0) {
        float step = 1.f / (float)(live.rate * .012), g = live.rack.cut;
        for (int i = 0; i < n; i++) l[i] *= g, r[i] *= g, g = std::max(0.f, g - step);
        if ((live.rack.cut = g) <= 0) clear(live.rack);
    }
    Timing t{live.tempo, live.beat, !live.phrase.empty()};
    double span = n / live.rate * live.tempo / 60;
    if (live.play) {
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
        if (live.rack.tracks.empty()) {
            live.play->run(none, o, n, t);
            if (live.through) live.through->run((const float* const*)o, o, n, t);
        }
        else {
            static thread_local std::vector<float> a, b;
            a.assign(n, 0), b.assign(n, 0);
            float* q[2] = {a.data(), b.data()};
            live.play->run(none, q, n, t);
            if (live.through) live.through->run((const float* const*)q, q, n, t);  // what is tried, not the song
            for (int i = 0; i < n; i++) l[i] += a[i], r[i] += b[i];
        }
    }
    live.beat += span;
}

void speak() {  // the speaker's own thread
    if (FAILED(CoInitializeEx(nullptr, COINIT_MULTITHREADED))) return;
    IMMDeviceEnumerator* all = nullptr;
    CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&all);
    DWORD task = 0;
    HANDLE fast = AvSetMmThreadCharacteristicsA("Pro Audio", &task);
    _mm_setcsr(_mm_getcsr() | 0x8040);
    std::vector<float> l, r;
    while (all && live.go) {  // again from the start when the speakers change
        IMMDevice* dev = nullptr;
        IAudioClient* ac = nullptr;
        IAudioRenderClient* out = nullptr;
        WAVEFORMATEX* f = nullptr;
        HANDLE ready = CreateEventA(nullptr, FALSE, FALSE, nullptr);
        UINT32 size = 0;
        bool ok = SUCCEEDED(all->GetDefaultAudioEndpoint(eRender, eConsole, &dev)) && SUCCEEDED(dev->Activate(__uuidof(IAudioClient), CLSCTX_ALL, nullptr, (void**)&ac)) && SUCCEEDED(ac->GetMixFormat(&f)) && f->wBitsPerSample == 32 && f->nChannels >= 1;
        if (ok) {
            IAudioClient3* lean = nullptr;
            UINT32 usual, step, least, most;
            bool quick = SUCCEEDED(ac->QueryInterface(__uuidof(IAudioClient3), (void**)&lean)) && SUCCEEDED(lean->GetSharedModeEnginePeriod(f, &usual, &step, &least, &most)) &&
                         SUCCEEDED(lean->InitializeSharedAudioStream(AUDCLNT_STREAMFLAGS_EVENTCALLBACK, least, f, nullptr));
            if (lean) lean->Release();
            ok = quick || SUCCEEDED(ac->Initialize(AUDCLNT_SHAREMODE_SHARED, AUDCLNT_STREAMFLAGS_EVENTCALLBACK, 200000, 0, f, nullptr));
            ok = ok && SUCCEEDED(ac->SetEventHandle(ready)) && SUCCEEDED(ac->GetBufferSize(&size)) && SUCCEEDED(ac->GetService(__uuidof(IAudioRenderClient), (void**)&out));
        }
        if (ok) {
            {
                std::lock_guard hold(live.lock);
                live.rate = f->nSamplesPerSec;
                if (live.play) live.play->prepare(live.rate);
                if (live.through) live.through->prepare(live.rate);
                for (Track& x : live.rack.tracks) if (x.play) x.play->prepare(live.rate);
                for (Bus& u : live.rack.buses) for (Engine* e : u.fx) e->prepare(live.rate);
            }
            l.resize(size), r.resize(size), ac->Start(), live.works = true;
            while (live.go) {
                if (WaitForSingleObject(ready, 500) != WAIT_OBJECT_0) break;
                UINT32 full = 0;
                BYTE* to = nullptr;
                if (FAILED(ac->GetCurrentPadding(&full))) break;
                UINT32 n = size - full;
                if (!n) continue;
                if (FAILED(out->GetBuffer(n, &to))) break;
                block(l.data(), r.data(), (int)n);
                float *o = (float*)to, g = live.gain;
                for (UINT32 i = 0; i < n; i++)
                    for (int c = 0; c < f->nChannels; c++) *o++ = c == 0 ? l[i] * g : c == 1 ? r[i] * g : 0;
                out->ReleaseBuffer(n, 0);
            }
            ac->Stop(), live.works = false;
        } else Sleep(400);
        if (out) out->Release();
        if (ac) ac->Release();
        if (dev) dev->Release();
        if (f) CoTaskMemFree(f);
        CloseHandle(ready);
    }
    if (all) all->Release();
    if (fast) AvRevertMmThreadCharacteristics(fast);
    CoUninitialize();
}
}  // namespace

static void speaker(bool on) {
    static std::mutex one;
    std::lock_guard hold(one);
    if (live.aside) on = false;
    if (on && !live.go) live.go = true, live.th = std::thread(speak);
    if (!on && live.go) live.go = false, live.th.join();
}

#define API extern "C" __declspec(dllexport)
std::mutex& host_lock() { return live.lock; }
Engine* engine_of(void* unit) { return unit ? ((Unit*)unit)->e.get() : nullptr; }
Engine* foreign_open(const wchar_t* path, const char* cid, double rate, std::string& why);  // foreign.cpp
// A VST 3 of another maker, as a unit like ours: `cid` (16 bytes) picks one class of the file, or
// null the first. Null when it can't be played, and the reason in `why`.
API Unit* lang_open(const wchar_t* path, const char* cid, double rate, char* why, int room) {
    std::string said;
    Engine* e = foreign_open(path, cid, rate, said);
    if (!e) {
        if (why && room > 0) strncpy_s(why, room, said.c_str(), _TRUNCATE);
        return nullptr;
    }
    Unit* u = new Unit;
    u->e.reset(e), u->rate = rate;
    return u;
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
    for (Curve& c : live.rack.curves) if (c.what == u->e.get()) c.what = nullptr;
    for (Track& x : live.rack.tracks) if (x.play == u->e.get()) x.play = nullptr;
    for (Bus& b : live.rack.buses)
        for (size_t i = b.fx.size(); i--;) if (b.fx[i] == u->e.get()) b.fx.erase(b.fx.begin() + i), b.mix.erase(b.mix.begin() + i);
    delete u;
}
API void lang_turn(Unit* u, int knob, float v) {
    if (knob < 0 || knob >= u->e->count) return;
    std::lock_guard hold(live.lock);
    u->e->turn(knob, v);
}
API float lang_knob(Unit* u, int knob) { return knob < 0 || knob >= u->e->count ? 0 : u->e->knob(knob); }
API void lang_preset(Unit* u, int n) {
    std::lock_guard hold(live.lock);
    u->e->load(n);
}
API void lang_note(Unit* u, int key, float vel) {
    if (key < 0 || key > 127) return;
    std::lock_guard hold(live.lock);
    u->e->note(key, vel);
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
    unsigned was = _mm_getcsr();
    _mm_setcsr(was | 0x8040);
    for (int at = 0; at < n; at += 512) {
        int m = n - at < 512 ? n - at : 512;
        float* o[2] = {l + at, r + at};
        const float* in[2] = {l + at, r + at};
        u->e->run(in, o, m, {tempo, beat + at / u->rate * tempo / 60, playing != 0});
    }
    _mm_setcsr(was);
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
    }
    speaker(play || through || !live.rack.tracks.empty());
}
API int lang_works() { return live.works; }
API void lang_loud(float gain) { live.gain = gain; }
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
        auto fresh = [&](Engine* e) { if (std::find(had.begin(), had.end(), e) == had.end()) e->prepare(live.rate); };
        k.tracks.resize(tracks);
        for (int i = 0; i < tracks; i++) {
            Track& x = k.tracks[i];
            Engine* e = t[i].play ? t[i].play->e.get() : nullptr;
            if (e) fresh(e);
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
        for (Bus& u : k.buses) u.l.resize(64), u.r.resize(64);
        k.moved = false;  // the levels are as given: the automation sets its own again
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
    if (k.moved) for (Curve& x : k.curves) put(k, x, x.rest);
    k.curves.clear(), k.moved = false;
    for (int i = 0; i < many; i++) {
        Curve x{c[i].kind, c[i].index, c[i].slot, c[i].what ? c[i].what->e.get() : nullptr, c[i].rest, c[i].rest, {}};
        for (int j = 0; j < c[i].many; j++) x.points.push_back({c[i].points[j * 2], (float)c[i].points[j * 2 + 1]});
        k.curves.push_back(std::move(x));
    }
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
    if (on) find(k, beat);
    else for (Track& x : k.tracks) for (Hit& h : x.hits) h.down = 1.f / (float)(live.rate * .03);
    k.on = on != 0;
}
// where the song is, and how loud everything was since the last look. Below 0: it is over
API double lang_now(float* tracks, int n, float* buses, int m) {
    std::lock_guard hold(live.lock);
    Rack& k = live.rack;
    for (int i = 0; i < n; i++) tracks[i] = i < (int)k.tracks.size() ? std::exchange(k.tracks[i].peak, 0.f) : 0;
    for (int i = 0; i < m; i++) buses[i] = i < (int)k.buses.size() ? std::exchange(k.buses[i].peak, 0.f) : 0;
    return k.over ? -1 : k.beat;
}
API void lang_hit(int track, int key, float vel) {  // a key on one channel, into the mixer like the song
    std::lock_guard hold(live.lock);
    if (track >= 0 && track < (int)live.rack.tracks.size() && key >= 0 && key < 128) strike(live.rack.tracks[track], key, vel);
}
// The song into memory, faster than it plays: for export without FL. The speakers have to be quiet.
API void lang_render(float* l, float* r, int n) {
    unsigned was = _mm_getcsr();
    _mm_setcsr(was | 0x8040);
    for (int at = 0; at < n; at += 512) block(l + at, r + at, std::min(512, n - at));
    _mm_setcsr(was);
}
// from now on `lang_render` alone pulls the music, at this rate. 0: the speakers have it again
API void lang_rate(double rate) {
    live.aside = rate > 0;
    if (rate <= 0) return;
    speaker(false);
    std::lock_guard hold(live.lock);
    live.rate = rate;
    for (Track& x : live.rack.tracks) if (x.play) x.play->prepare(rate);
    for (Bus& u : live.rack.buses) for (Engine* e : u.fx) e->prepare(rate);
}
