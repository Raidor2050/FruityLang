// The VST 3 side: one object that is the sound, its knobs and its window, and the factory.
#include <windows.h>
#include <immintrin.h>
#include <mutex>
#include <string>
#include <vector>
#include "engine.h"
#include "vst3.h"
#include "window.h"

using namespace vst;

// One DLL holds every plugin. A copy becomes one of them by its number here, written into the
// file when FruityLang installs it.
#pragma section(".pick", read)
extern "C" __declspec(allocate(".pick")) __declspec(dllexport) volatile const char PICK[16] = "LANGPICK:00";
int which() { return (PICK[9] - '0') * 10 + (PICK[10] - '0'); }

static HMODULE self;
const char* resource(int id, size_t& size) {
    HRSRC r = FindResourceA(self, MAKEINTRESOURCEA(id), MAKEINTRESOURCEA(10));
    size = r ? SizeofResource(self, r) : 0;
    return r ? (const char*)LockResource(LoadResource(self, r)) : "";
}
HMODULE module() { return self; }

static const Def& me() {
    auto& all = plugins();
    return all[(size_t)which() < all.size() ? which() : 0];
}
static void wide(char16_t* to, const std::string& s, size_t most) {
    size_t i = 0;
    for (; i + 1 < most && i < s.size(); i++) to[i] = (unsigned char)s[i];
    to[i] = 0;
}
static void make_id(char* to) {
    static const char base[16] = {'F', 'r', 'u', 'i', 't', 'y', 'L', 'a', 'n', 'g', 'V', 'S', 'T', '3', 0, 0};
    memcpy(to, base, 16);
    to[15] = (char)(which() + 1);
}

enum : uint32_t { BEND = 1000, WHEEL, PEDAL, EXTRAS = 3 };

struct Plugin final : Component, Processor, Controller, Needs, MidiMap, Panel {
    std::atomic<uint32_t> refs{1};
    std::unique_ptr<Engine> engine{Engine::make(me())};
    const Def& def() const { return engine->def; }
    // The LangLibrary can run any of our instruments in its place. FL keeps one list of knobs per
    // plugin, so it always has the LangLibrary's: knob N is knob N of whatever plays inside (the
    // genre synths share the very same list), and the ones past its last are hidden.
    const int knobs = which() == 0 ? most_knobs() : engine->count;
    std::mutex swap;                              // held while the sound is swapped, and while it plays
    std::vector<std::unique_ptr<Engine>> retired;  // swapped out, kept until the window has let go of it
    const Engine* shown = nullptr;
    std::atomic<bool> swapped{false};
    static int most_knobs() {
        int n = 0;
        for (const Def& d : plugins()) if (!d.effect()) n = std::max(n, (int)d.params->size());
        return n;
    }
    Handler* handler = nullptr;
    double rate = 44100;
    double loose[EXTRAS] = {.5, 0, 0};
    int seen = 0, late = -1;  // late: the delay the host was last told of
    std::atomic<int> asked[32]{};  // notes from the window, for the audio thread
    std::atomic<unsigned> put{0};
    unsigned took = 0;

    ~Plugin() {
        if (handler) handler->release();
    }

    // ── what it can be asked as ──
    Result __stdcall queryInterface(const char* iid, void** obj) override {
        *obj = nullptr;
        if (Component::iid.is(iid) || Unknown::iid.is(iid) || PluginBase::iid.is(iid)) *obj = static_cast<Component*>(this);
        else if (Processor::iid.is(iid)) *obj = static_cast<Processor*>(this);
        else if (Controller::iid.is(iid)) *obj = static_cast<Controller*>(this);
        else if (Needs::iid.is(iid)) *obj = static_cast<Needs*>(this);
        else if (MidiMap::iid.is(iid)) *obj = static_cast<MidiMap*>(this);
        else return NONE;
        return addRef(), OK;
    }
    uint32_t __stdcall addRef() override { return ++refs; }
    uint32_t __stdcall release() override {
        uint32_t left = --refs;
        if (!left) delete this;
        return left;
    }
    Result __stdcall initialize(Unknown*) override { return OK; }
    Result __stdcall terminate() override { return OK; }

    // ── the sound ──
    Result __stdcall getControllerClassId(char*) override { return NO; }  // it's this same object
    Result __stdcall setIoMode(int32_t) override { return OK; }
    int32_t __stdcall getBusCount(int32_t media, int32_t dir) override {
        if (media) return dir == 0 && !def().effect();
        return dir || def().effect();
    }
    Result __stdcall getBusInfo(int32_t media, int32_t dir, int32_t i, BusInfo& b) override {
        if (i || !getBusCount(media, dir)) return BAD;
        b.media = media, b.dir = dir, b.channels = media ? 16 : 2, b.type = 0, b.flags = 1;
        wide(b.name, media ? "Notes" : dir ? "Out" : "In", 128);
        return OK;
    }
    Result __stdcall getRoutingInfo(Routing&, Routing&) override { return TODO; }
    Result __stdcall activateBus(int32_t, int32_t, int32_t, uint8_t) override { return OK; }
    Result __stdcall setActive(uint8_t on) override {
        if (on) engine->prepare(rate);
        return OK;
    }
    Result __stdcall setState(Stream* s) override {
        std::string all;
        char part[4096];
        int32_t got = 0;
        while (all.size() < (1 << 20) && s && s->read(part, sizeof part, &got) == OK && got > 0) all.append(part, got);
        if (size_t at = all.find("LANG1 "); which() == 0 && at != std::string::npos) {  // which of ours plays inside
            size_t end = all.find_first_of("\r\n", at + 6);
            std::string id = all.substr(at + 6, end == std::string::npos ? std::string::npos : end - at - 6);
            for (const Def& d : plugins()) if (d.id == id && !d.effect()) host(d.index);
        }
        return engine->restore(all) ? OK : NO;
    }
    Result __stdcall getState(Stream* s) override {
        std::string all = engine->save();
        if (which() == 0 && engine->def.index != 0) all += "inside=" + plugins()[0].id + "\n";  // the app reads the sound inside
        int32_t put = 0;
        return s->write(all.data(), (int32_t)all.size(), &put);
    }
    Result __stdcall setBusArrangements(uint64_t* in, int32_t ins, uint64_t* out, int32_t outs) override {
        return outs == 1 && out[0] == 3 && ins == (def().effect() ? 1 : 0) && (!ins || in[0] == 3) ? OK : NO;
    }
    Result __stdcall getBusArrangement(int32_t, int32_t i, uint64_t& a) override { return i ? BAD : (a = 3, OK); }
    Result __stdcall canProcessSampleSize(int32_t size) override { return size == 0 ? OK : NO; }
    uint32_t __stdcall getLatencySamples() override { return (uint32_t)(late = engine->latency()); }
    void delayed() {  // on the window's thread: a switch made it later or sooner, so the host lines it up again
        if (int now = engine->latency(); late >= 0 && now != late && handler) late = now, handler->restartComponent(1 << 3);
    }
    uint32_t __stdcall getTailSamples() override { return (uint32_t)(engine->tail() * rate); }
    uint32_t __stdcall getProcessContextRequirements() override { return 1 << 2 | 1 << 6 | 1 << 10; }  // place, tempo, playing
    Result __stdcall setupProcessing(Setup& s) override {
        rate = s.rate;
        engine->prepare(rate);
        return OK;
    }
    Result __stdcall setProcessing(uint8_t on) override {
        if (!on) engine->reset();
        return OK;
    }
    void apply(uint32_t id, double v) {
        if (id < (uint32_t)engine->count) return engine->turn((int)id, (float)v);
        if (id >= BEND && id < BEND + EXTRAS) loose[id - BEND] = v;
        if (id == BEND) engine->bend((float)(v - .5) * 4);
        if (id == WHEEL) engine->wheel((float)v);
        if (id == PEDAL) engine->pedal(v >= .5);
    }
    Result __stdcall process(Data& d) override {
        std::unique_lock<std::mutex> busy(swap, std::try_to_lock);
        if (!busy.owns_lock()) {  // the sound is being swapped this very moment: one quiet block
            if (d.outs && d.out[0].channels >= 2 && d.out[0].f) for (int c = 0; c < 2; c++) memset(d.out[0].f[c], 0, sizeof(float) * d.n);
            return OK;
        }
        unsigned was = _mm_getcsr();
        _mm_setcsr(was | 0x8040);  // no crawling through numbers too small to hear
        if (d.changesIn)
            for (int32_t i = 0, n = d.changesIn->getParameterCount(); i < n; i++) {
                Points* q = d.changesIn->getParameterData(i);
                int32_t at, many = q ? q->getPointCount() : 0;
                double v;
                if (many && q->getPoint(many - 1, at, v) == OK) apply(q->getParameterId(), v);
            }
        for (; took != put; took++) {
            int a = asked[took % 32];
            engine->note(a >> 8 & 127, (a & 127) / 127.f);
        }
        Timing t;
        if (d.context) {
            if (d.context->state & 1 << 10) t.tempo = d.context->tempo;
            if (d.context->state & 1 << 9) t.beat = d.context->beat;
            t.playing = d.context->state & 2;
        }
        float** out = d.outs && d.out[0].channels >= 2 ? d.out[0].f : nullptr;
        const float* silent[2] = {nullptr, nullptr};
        const float* const* in = d.ins && d.in[0].channels >= 2 ? (const float* const*)d.in[0].f : silent;
        int at = 0, many = d.eventsIn ? d.eventsIn->getEventCount() : 0;
        for (int i = 0; i <= many; i++) {  // the audio up to each note, then the note
            Event e{};
            int until = d.n;
            if (i < many) {
                if (d.eventsIn->getEvent(i, e) != OK) continue;
                until = e.at < at ? at : e.at > d.n ? d.n : e.at;
            }
            if (out && until > at && def().effect() && !(in[0] && in[1])) {  // a host that gives it nothing to work on
                for (int c = 0; c < 2; c++) memset(out[c] + at, 0, sizeof(float) * (until - at));
                at = until;
            } else if (out && until > at) {
                float* o[2] = {out[0] + at, out[1] + at};
                const float* q[2] = {in[0] ? in[0] + at : nullptr, in[1] ? in[1] + at : nullptr};
                Timing now = t;
                now.beat += at / rate * t.tempo / 60;
                engine->run(q, o, until - at, now);
                at = until;
            }
            if (i == many) break;
            if (e.type == 0) engine->note(e.on.pitch, e.on.velocity);
            if (e.type == 1) engine->note(e.off.pitch, 0);
        }
        if (d.outs) d.out[0].silent = 0;
        _mm_setcsr(was);
        return OK;
    }

    // ── the knobs ──
    Result __stdcall setComponentState(Stream* s) override { return setState(s); }
    int32_t __stdcall getParameterCount() override { return knobs + EXTRAS; }
    Result __stdcall getParameterInfo(int32_t i, ParamInfo& o) override {
        memset(&o, 0, sizeof o);
        if (i < 0 || i >= knobs + EXTRAS) return BAD;
        if (i >= knobs) {
            static const char* names[] = {"Pitch Bend", "Mod Wheel", "Pedal"};
            o.id = BEND + i - knobs, o.flags = CAN_AUTOMATE | HIDDEN, o.value = i == knobs ? .5 : 0;
            return wide(o.title, names[i - knobs], 128), OK;
        }
        if (i >= engine->count) return o.id = i, o.flags = HIDDEN, wide(o.title, "Unused", 128), OK;  // past the knobs of the sound inside
        const Param& p = (*def().params)[i];
        o.id = i, o.flags = CAN_AUTOMATE | (p.kind == LIST ? IS_LIST : 0);
        std::string name = p.name;
        if (def().role == Def::SYNTH && i >= K::m1 && i <= K::m8) {
            size_t m = i - K::m1;
            if (m < def().macros.size()) name = def().macros[m].name;
            else o.flags = HIDDEN;
        }
        wide(o.title, name, 128), wide(o.small, name, 24), wide(o.units, p.unit, 16);
        o.steps = i == 0 ? (int)def().presets.size() - 1 : p.count ? p.count - 1 : 0;
        o.value = p.norm(p.def);
        return OK;
    }
    Result __stdcall getParamStringByValue(uint32_t id, double v, char16_t* s) override {
        std::string t = id == 0 && def().presets.size() ? def().presets[(size_t)(v * (def().presets.size() - 1) + .5)].name
                        : id < (uint32_t)engine->count ? (*def().params)[id].text(v) : std::to_string((int)(v * 100)) + "%";
        return wide(s, t, 128), OK;
    }
    Result __stdcall getParamValueByString(uint32_t id, char16_t* s, double& v) override {
        if (id >= (uint32_t)engine->count || !id) return NO;
        std::string t;
        for (; *s; s++) t += (char)*s;
        const Param& p = (*def().params)[id];
        v = p.norm(p.parse(t) / (strcmp(p.unit, "%") ? 1 : 100));
        return OK;
    }
    double __stdcall normalizedParamToPlain(uint32_t id, double v) override { return id && id < (uint32_t)engine->count ? (*def().params)[id].value(v) : v; }
    double __stdcall plainParamToNormalized(uint32_t id, double v) override { return id && id < (uint32_t)engine->count ? (*def().params)[id].norm((float)v) : v; }
    double __stdcall getParamNormalized(uint32_t id) override { return id < (uint32_t)engine->count ? engine->knob(id) : id - BEND < (uint32_t)EXTRAS ? loose[id - BEND] : 0; }
    Result __stdcall setParamNormalized(uint32_t id, double v) override { return apply(id, v), delayed(), OK; }
    Result __stdcall setComponentHandler(Handler* h) override {
        if (handler) handler->release();
        if ((handler = h)) h->addRef();
        return OK;
    }
    Result __stdcall getMidiControllerAssignment(int32_t bus, int16_t, int16_t cc, uint32_t& id) override {
        if (bus || def().effect()) return NO;
        id = cc == 129 ? BEND : cc == 1 ? WHEEL : cc == 64 ? PEDAL : 0;
        return id ? OK : NO;
    }
    vst::View* __stdcall createView(const char*) override { return open_window(*this); }

    // ── what its window does ──
    Engine& sound() override { return *engine; }
    void hold() override { addRef(); }
    void let_go() override { release(); }
    void grab(int i) override { if (handler) handler->beginEdit(i); }
    void turn(int i, double v) override {
        engine->turn(i, (float)v);
        if (handler) handler->performEdit(i, v);
        delayed();
    }
    void play(int key, float vel) override { asked[put % 32] = key << 8 | (int)(vel * 127), put++; }
    void drop(int i) override { if (handler) handler->endEdit(i); }
    void tick(const Engine* in_window) override {  // a preset moved the other knobs: FL has to look at them again
        shown = in_window, delayed();
        int now = engine->changed;
        bool names = swapped.exchange(false);
        if ((now != seen || names) && handler) handler->restartComponent(1 << 2 | (names ? 1 << 4 : 0));  // values, and titles
        seen = now;
        if (!retired.empty()) {
            std::lock_guard<std::mutex> hold(swap);
            for (size_t i = retired.size(); i--;) if (retired[i].get() != shown) retired.erase(retired.begin() + i);
        }
    }
    void host(int i) override {  // The LangLibrary plays another of our instruments, or itself again
        auto& all = plugins();
        if (which() != 0 || i < 0 || i >= (int)all.size() || all[i].effect() || engine->def.index == i) return;
        std::unique_ptr<Engine> next{Engine::make(all[i])};
        next->prepare(rate);
        {
            std::lock_guard<std::mutex> hold(swap);
            for (size_t k = retired.size(); k--;) if (retired[k].get() != shown) retired.erase(retired.begin() + k);
            retired.push_back(std::move(engine));
            engine = std::move(next);
        }
        seen = -1, swapped = true;
    }
};

// ── the factory ─────────────────────────────────────────────────────────────
static const char *SITE = "https://raidor2050.github.io/FruityLang/", *VERSION = "1.0.0", *SDK = "VST 3.7.0";
struct Factory final : Factory3 {
    Result __stdcall queryInterface(const char* iid, void** obj) override {
        bool yes = Unknown::iid.is(iid) || iid1.is(iid) || iid2.is(iid) || iid3.is(iid);
        *obj = yes ? this : nullptr;
        return yes ? OK : NONE;
    }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    Result __stdcall getFactoryInfo(FactoryInfo* i) override {
        memset(i, 0, sizeof *i);
        strcpy_s(i->vendor, "FruityLang"), strcpy_s(i->url, SITE), i->flags = 1 << 4;  // names are Unicode
        return OK;
    }
    int32_t __stdcall countClasses() override { return 1; }
    static const char* kinds() { return me().tag.c_str(); }
    Result __stdcall getClassInfo(int32_t n, ClassInfo* i) override {
        memset(i, 0, sizeof *i);
        if (n) return BAD;
        make_id(i->cid), i->many = 0x7FFFFFFF;
        strcpy_s(i->category, "Audio Module Class"), strcpy_s(i->name, me().name.c_str());
        return OK;
    }
    Result __stdcall getClassInfo2(int32_t n, ClassInfo2* i) override {
        memset(i, 0, sizeof *i);
        if (n) return BAD;
        getClassInfo(n, (ClassInfo*)i);
        strcpy_s(i->kinds, kinds()), strcpy_s(i->vendor, "FruityLang"), strcpy_s(i->version, VERSION), strcpy_s(i->sdk, SDK);
        return OK;
    }
    Result __stdcall getClassInfoUnicode(int32_t n, ClassInfoW* i) override {
        memset(i, 0, sizeof *i);
        if (n) return BAD;
        make_id(i->cid), i->many = 0x7FFFFFFF;
        strcpy_s(i->category, "Audio Module Class"), wide(i->name, me().name, 64);
        strcpy_s(i->kinds, kinds()), wide(i->vendor, "FruityLang", 64), wide(i->version, VERSION, 64), wide(i->sdk, SDK, 64);
        return OK;
    }
    Result __stdcall setHostContext(Unknown*) override { return OK; }
    Result __stdcall createInstance(const char* cid, const char* iid, void** obj) override {
        char mine[16];
        make_id(mine);
        *obj = nullptr;
        if (memcmp(mine, cid, 16)) return NONE;
        Plugin* p = new Plugin;
        Result r = p->queryInterface(iid, obj);
        p->release();
        return r;
    }
};

extern "C" __declspec(dllexport) Factory3* __stdcall GetPluginFactory() {
    static Factory f;
    return &f;
}
extern "C" __declspec(dllexport) bool InitDll() { return true; }
extern "C" __declspec(dllexport) bool ExitDll() { return true; }
BOOL WINAPI DllMain(HINSTANCE h, DWORD why, void*) {
    if (why == DLL_PROCESS_ATTACH) self = h, DisableThreadLibraryCalls(h);
    return TRUE;
}
