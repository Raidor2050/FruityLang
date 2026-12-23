// Plugins of other makers (any VST 3), played by FruityLang's own host (host.cpp) like ours: the
// rack and the mixer hold one as an Engine, so it sounds, mixes and renders the same way.
//
// How a host is meant to talk to a VST 3, and how this one does:
//  - Everything but the sound itself runs on one thread of its own with a message loop (loading,
//    initialize, bus setup, setActive, state, the controller, the editor window): many plugins
//    (JUCE, VSTGUI) tie their windows and timers to the thread they were made on. The audio thread
//    only calls process() (and setProcessing() just before the first one).
//  - Notes go in as VST 3's own event list, knob moves as parameter changes at the start of the
//    block, both to the processor; the controller is told the same on its own thread.
//  - A component and a controller that are two objects are joined through their connection points,
//    with messages this host makes (IHostApplication::createInstance), as the SDK's own host does.
//  - Every call into the plugin is guarded: a plugin that crashes goes quiet and stays loaded,
//    FruityLang goes on. Before one is loaded here at all, it is tried in another process
//    (lang_probeW, run by rundll32): one that crashes or hangs there never comes in.
#include <windows.h>
#include <immintrin.h>
#include <atomic>
#include <bit>
#include <cstdio>
#include <deque>
#include <functional>
#include <map>
#include <mutex>
#include <string>
#include <thread>
#include <type_traits>
#include <vector>
#include "engine.h"
#include "vst3.h"

using namespace vst;

extern "C" __declspec(dllimport) HRESULT __stdcall OleInitialize(void*);  // ole2.h, whose macros clash

std::mutex& host_lock();          // host.cpp: what the rack and the speakers hold
void host_held(Engine* e, uint32_t id, float v);  // a hand on something the automation moves
Engine* engine_of(void* unit);    // host.cpp

namespace {

// ── calls that may crash ────────────────────────────────────────────────
using Thunk = void (*)(void*);
bool seh(Thunk f, void* c) {
    __try {
        f(c);
        return true;
    } __except (EXCEPTION_EXECUTE_HANDLER) {
        return false;
    }
}
template <class F>
bool guard(F&& f) {
    using G = std::remove_reference_t<F>;
    struct C { G* f; bool ok; } c{&f, true};
    bool fine = seh([](void* p) {
        C* c = (C*)p;
        try {
            (*c->f)();
        } catch (...) {
            c->ok = false;
        }
    }, &c);
    return fine && c.ok;
}

// ── the plugins' own thread ─────────────────────────────────────────────
struct Ui {
    std::once_flag once;
    DWORD id = 0;
    HWND post = nullptr;  // a message-only window: jobs still arrive while a plugin's menu is open
    std::mutex m;
    std::deque<std::function<void()>> jobs;
} ui;
constexpr UINT JOB = WM_APP + 41;

void drain() {
    for (;;) {
        std::function<void()> f;
        {
            std::lock_guard hold(ui.m);
            if (ui.jobs.empty()) return;
            f = std::move(ui.jobs.front());
            ui.jobs.pop_front();
        }
        f();
    }
}
LRESULT CALLBACK poster(HWND h, UINT m, WPARAM w, LPARAM l) {
    if (m == JOB) return drain(), 0;
    return DefWindowProcW(h, m, w, l);
}
void ui_start() {
    std::call_once(ui.once, [] {
        HANDLE up = CreateEventW(nullptr, TRUE, FALSE, nullptr);
        std::thread([up] {
            OleInitialize(nullptr);  // drag and drop, clipboards: what plugin windows expect
            WNDCLASSW wc{};
            wc.lpfnWndProc = poster, wc.hInstance = GetModuleHandleW(nullptr), wc.lpszClassName = L"FruityLangJobs";
            RegisterClassW(&wc);
            ui.post = CreateWindowExW(0, wc.lpszClassName, L"", 0, 0, 0, 0, 0, HWND_MESSAGE, nullptr, wc.hInstance, nullptr);
            ui.id = GetCurrentThreadId();
            SetEvent(up);
            MSG msg;
            while (GetMessageW(&msg, nullptr, 0, 0) > 0) TranslateMessage(&msg), DispatchMessageW(&msg);
        }).detach();
        WaitForSingleObject(up, INFINITE);
        CloseHandle(up);
    });
}
// f on the plugins' thread; `wait`: until it is done
void on_ui(std::function<void()> f, bool wait = true) {
    ui_start();
    if (GetCurrentThreadId() == ui.id) return f();
    if (!wait) {
        {
            std::lock_guard hold(ui.m);
            ui.jobs.push_back(std::move(f));
        }
        PostMessageW(ui.post, JOB, 0, 0);
        return;
    }
    HANDLE done = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    {
        std::lock_guard hold(ui.m);
        ui.jobs.push_back([&f, done] { f(), SetEvent(done); });
    }
    PostMessageW(ui.post, JOB, 0, 0);
    WaitForSingleObject(done, INFINITE);
    CloseHandle(done);
}

// ── what this host hands a plugin ──────────────────────────────────────
struct Attrs final : Attributes {
    std::atomic<uint32_t> refs{1};
    std::map<std::string, int64_t> ints;
    std::map<std::string, double> floats;
    std::map<std::string, std::u16string> texts;
    std::map<std::string, std::string> blobs;
    Result __stdcall queryInterface(const char* iid, void** o) override {
        if (Unknown::iid.is(iid) || Attributes::iid.is(iid)) return *o = this, addRef(), OK;
        return *o = nullptr, NONE;
    }
    uint32_t __stdcall addRef() override { return ++refs; }
    uint32_t __stdcall release() override {
        uint32_t n = --refs;
        if (!n) delete this;
        return n;
    }
    Result __stdcall setInt(const char* id, int64_t v) override { return id ? (ints[id] = v, OK) : BAD; }
    Result __stdcall getInt(const char* id, int64_t& v) override {
        auto i = id ? ints.find(id) : ints.end();
        return i == ints.end() ? NO : (v = i->second, OK);
    }
    Result __stdcall setFloat(const char* id, double v) override { return id ? (floats[id] = v, OK) : BAD; }
    Result __stdcall getFloat(const char* id, double& v) override {
        auto i = id ? floats.find(id) : floats.end();
        return i == floats.end() ? NO : (v = i->second, OK);
    }
    Result __stdcall setString(const char* id, const char16_t* s) override { return id && s ? (texts[id] = s, OK) : BAD; }
    Result __stdcall getString(const char* id, char16_t* s, uint32_t bytes) override {
        auto i = id ? texts.find(id) : texts.end();
        if (i == texts.end() || !s || bytes < 2) return NO;
        size_t n = std::min<size_t>(i->second.size(), bytes / 2 - 1);
        memcpy(s, i->second.data(), n * 2), s[n] = 0;
        return OK;
    }
    Result __stdcall setBinary(const char* id, const void* d, uint32_t n) override { return id ? (blobs[id] = std::string((const char*)d, n), OK) : BAD; }
    Result __stdcall getBinary(const char* id, const void*& d, uint32_t& n) override {
        auto i = id ? blobs.find(id) : blobs.end();
        return i == blobs.end() ? NO : (d = i->second.data(), n = (uint32_t)i->second.size(), OK);
    }
};
struct Msg final : Message {
    std::atomic<uint32_t> refs{1};
    std::string id;
    Attrs* a = new Attrs;
    ~Msg() { a->release(); }
    Result __stdcall queryInterface(const char* iid, void** o) override {
        if (Unknown::iid.is(iid) || Message::iid.is(iid)) return *o = this, addRef(), OK;
        return *o = nullptr, NONE;
    }
    uint32_t __stdcall addRef() override { return ++refs; }
    uint32_t __stdcall release() override {
        uint32_t n = --refs;
        if (!n) delete this;
        return n;
    }
    const char* __stdcall getMessageID() override { return id.c_str(); }
    void __stdcall setMessageID(const char* s) override { id = s ? s : ""; }
    Attributes* __stdcall getAttributes() override { return a; }
};
struct App final : HostApp {
    Result __stdcall queryInterface(const char* iid, void** o) override {
        if (Unknown::iid.is(iid) || HostApp::iid.is(iid)) return *o = this, OK;
        return *o = nullptr, NONE;
    }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    Result __stdcall getName(char16_t* name) override {
        const char16_t me[] = u"FruityLang";
        memcpy(name, me, sizeof me);
        return OK;
    }
    Result __stdcall createInstance(const char* cid, const char* iid, void** o) override {
        if (Message::iid.is(cid) || Message::iid.is(iid)) return *o = static_cast<Message*>(new Msg), OK;
        if (Attributes::iid.is(cid) || Attributes::iid.is(iid)) return *o = static_cast<Attributes*>(new Attrs), OK;
        return *o = nullptr, NONE;
    }
} app;

struct Bytes final : Stream {
    std::string d;
    size_t at = 0;
    Result __stdcall queryInterface(const char* iid, void** o) override {
        if (Unknown::iid.is(iid) || Stream::iid.is(iid)) return *o = this, OK;
        return *o = nullptr, NONE;
    }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    Result __stdcall read(void* to, int32_t n, int32_t* got) override {
        size_t m = n <= 0 || at >= d.size() ? 0 : std::min((size_t)n, d.size() - at);
        if (m) memcpy(to, d.data() + at, m);
        at += m;
        if (got) *got = (int32_t)m;
        return OK;
    }
    Result __stdcall write(void* from, int32_t n, int32_t* put) override {
        if (n < 0) return BAD;
        if (at > d.size()) d.resize(at);
        d.replace(at, std::min((size_t)n, d.size() - at), (const char*)from, n), at += n;
        if (put) *put = n;
        return OK;
    }
    Result __stdcall seek(int64_t p, int32_t how, int64_t* now) override {
        int64_t to = how == 0 ? p : how == 1 ? (int64_t)at + p : (int64_t)d.size() + p;
        if (to < 0) return BAD;
        at = (size_t)to;
        if (now) *now = to;
        return OK;
    }
    Result __stdcall tell(int64_t* p) override { return p ? (*p = (int64_t)at, OK) : BAD; }
};
struct Notes final : Events {
    std::vector<Event> all;
    Result __stdcall queryInterface(const char* iid, void** o) override {
        if (Unknown::iid.is(iid) || Events::iid.is(iid)) return *o = this, OK;
        return *o = nullptr, NONE;
    }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    int32_t __stdcall getEventCount() override { return (int32_t)all.size(); }
    Result __stdcall getEvent(int32_t i, Event& e) override { return i < 0 || i >= (int32_t)all.size() ? BAD : (e = all[i], OK); }
    Result __stdcall addEvent(Event& e) override { return all.size() < 4096 ? (all.push_back(e), OK) : NO; }
};
struct Queue final : Points {
    uint32_t id = 0;
    std::vector<std::pair<int32_t, double>> pts;
    Result __stdcall queryInterface(const char* iid, void** o) override {
        if (Unknown::iid.is(iid) || Points::iid.is(iid)) return *o = this, OK;
        return *o = nullptr, NONE;
    }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    uint32_t __stdcall getParameterId() override { return id; }
    int32_t __stdcall getPointCount() override { return (int32_t)pts.size(); }
    Result __stdcall getPoint(int32_t i, int32_t& at, double& v) override {
        if (i < 0 || i >= (int32_t)pts.size()) return BAD;
        at = pts[i].first, v = pts[i].second;
        return OK;
    }
    Result __stdcall addPoint(int32_t at, double v, int32_t& i) override {
        if (pts.size() >= 64) return NO;
        i = (int32_t)pts.size(), pts.push_back({at, v});
        return OK;
    }
};
struct Moves final : Changes {
    static constexpr int MOST = 256;
    Queue qs[MOST];
    int used = 0;
    Result __stdcall queryInterface(const char* iid, void** o) override {
        if (Unknown::iid.is(iid) || Changes::iid.is(iid)) return *o = this, OK;
        return *o = nullptr, NONE;
    }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    int32_t __stdcall getParameterCount() override { return used; }
    Points* __stdcall getParameterData(int32_t i) override { return i >= 0 && i < used ? &qs[i] : nullptr; }
    Points* __stdcall addParameterData(const uint32_t& id, int32_t& i) override {
        for (i = 0; i < used; i++) if (qs[i].id == id) return &qs[i];
        if (used == MOST) return nullptr;
        qs[used].id = id, qs[used].pts.clear(), i = used;
        return &qs[used++];
    }
    void clear() { used = 0; }
};

std::string utf8(const char16_t* s, size_t most = 128) {
    size_t n = 0;
    while (n < most && s[n]) n++;
    if (!n) return {};
    int m = WideCharToMultiByte(CP_UTF8, 0, (const wchar_t*)s, (int)n, nullptr, 0, nullptr, nullptr);
    std::string o(m, 0);
    WideCharToMultiByte(CP_UTF8, 0, (const wchar_t*)s, (int)n, o.data(), m, nullptr, nullptr);
    return o;
}
std::string esc(const std::string& s) {
    std::string o;
    for (unsigned char c : s) {
        if (c == '"' || c == '\\') o += '\\', o += (char)c;
        else if (c < 0x20) {
            char b[8];
            snprintf(b, sizeof b, "\\u%04x", c), o += b;
        } else o += (char)c;
    }
    return o;
}
std::string hex(const char* b, int n) {
    std::string o;
    char t[3];
    for (int i = 0; i < n; i++) snprintf(t, 3, "%02X", (unsigned char)b[i]), o += t;
    return o;
}

struct Module { HMODULE h = nullptr; Factory3* f = nullptr; bool three = false, two = false; std::string vendor; };
std::map<std::wstring, Module> modules;  // loaded once, never let go: a plugin's threads may outlive it

// The file inside a VST 3 bundle (a folder ending in .vst3), or the file itself.
std::wstring binary(std::wstring path) {
    DWORD a = GetFileAttributesW(path.c_str());
    if (a != INVALID_FILE_ATTRIBUTES && (a & FILE_ATTRIBUTE_DIRECTORY)) {
        size_t s = path.find_last_of(L"\\/");
        std::wstring name = path.substr(s + 1);
        return path + L"\\Contents\\x86_64-win\\" + name;
    }
    return path;
}
Module* module(const std::wstring& path, std::string& why) {
    auto at = modules.find(path);
    if (at != modules.end()) return at->second.f ? &at->second : (why = "it didn't load before", nullptr);
    Module& m = modules[path];
    std::wstring file = binary(path);
    bool ok = guard([&] {
        m.h = LoadLibraryExW(file.c_str(), nullptr, LOAD_WITH_ALTERED_SEARCH_PATH);
        if (!m.h) return;
        if (auto init = (bool (*)())GetProcAddress(m.h, "InitDll")) init();
        auto get = (Factory3 * (__stdcall*)()) GetProcAddress(m.h, "GetPluginFactory");
        if (!get) return;
        m.f = get();
        if (!m.f) return;
        void* o = nullptr;
        if (m.f->queryInterface((const char*)&Factory3::iid3, &o) == OK && o) {
            m.three = true, ((Unknown*)o)->release();
            m.f->setHostContext(&app);
        } else if (m.f->queryInterface((const char*)&Factory3::iid2, &o) == OK && o) m.two = true, ((Unknown*)o)->release();
        FactoryInfo fi{};
        if (m.f->getFactoryInfo(&fi) == OK) fi.vendor[63] = 0, m.vendor = fi.vendor;
    });
    if (!ok) m.f = nullptr, why = "it crashed while loading";
    else if (!m.h) why = "Windows can't load it (" + std::to_string(GetLastError()) + ")";
    else if (!m.f) why = "it isn't a VST 3";
    return m.f ? &m : nullptr;
}

// ── the plugin, as one of the host's engines ────────────────────────────
std::vector<Param> no_knobs;
const Def& blank() {  // the host asks nothing of it: where it goes is FruityLang's to say
    static Def a;
    static bool once = [] { return a.params = &no_knobs, a.id = "vst3", a.name = "VST 3", true; }();
    (void)once;
    return a;
}

struct Foreign;
struct Handle final : Handler {
    Foreign* f = nullptr;
    Result __stdcall queryInterface(const char* iid, void** o) override {
        if (Unknown::iid.is(iid) || Handler::iid.is(iid)) return *o = this, OK;
        return *o = nullptr, NONE;
    }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    Result __stdcall beginEdit(uint32_t) override { return OK; }
    Result __stdcall performEdit(uint32_t id, double v) override;
    Result __stdcall endEdit(uint32_t) override;
    Result __stdcall restartComponent(int32_t flags) override;
};
struct Edge final : Frame {
    Foreign* f = nullptr;
    Result __stdcall queryInterface(const char* iid, void** o) override {
        if (Unknown::iid.is(iid) || Frame::iid.is(iid)) return *o = this, OK;
        return *o = nullptr, NONE;
    }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    Result __stdcall resizeView(View* v, Rect* r) override;
};

constexpr int MOST = 4096;  // the most samples in one block

struct Foreign final : Engine {
    std::string name, vendor, kinds, cid_hex;
    Component* comp = nullptr;
    Processor* proc = nullptr;
    Controller* ctrl = nullptr;
    Connection *cc = nullptr, *kc = nullptr;
    bool single = false, active = false, start = true, instrument = true;
    std::atomic<bool> dead{false};
    double rate = 0;
    Handle handle;
    Edge edge;
    // buses: every channel of every one gets room, whether the plugin uses it or not
    std::vector<std::vector<std::vector<float>>> inroom, outroom;
    std::vector<std::vector<float*>> inptr, outptr;
    std::vector<Buffers> ins, outs;
    Notes notes;
    bool held[128]{};
    std::mutex pm;
    std::vector<std::pair<uint32_t, double>> pending;  // knobs to tell the processor
    Moves chin, chout;
    Context ctx{};
    std::atomic<int> rev{0};
    std::atomic<int> edits{0};  // knobs moved in its own window, not yet seen
    std::atomic<int> late{0};   // samples it looks ahead
    uint32_t wheels[3]{};       // its knobs for a keyboard's bend, modulation wheel and pedal
    bool wheeled[3]{};
    HWND win = nullptr;
    View* view = nullptr;
    bool sizing = false;

    Foreign() : Engine(blank()) { handle.f = this, edge.f = this; }

    // on the plugins' thread
    bool open(Module& m, const char* cid, double r, std::string& why) {
        int many = m.f->countClasses();
        ClassInfo ci{};
        int found = -1;
        for (int i = 0; i < many && found < 0; i++)
            if (m.f->getClassInfo(i, &ci) == OK && !strcmp(ci.category, "Audio Module Class") && (!cid || !memcmp(ci.cid, cid, 16))) found = i;
        if (found < 0) return why = "it has no such sound in it", false;
        ci.name[63] = 0, name = ci.name, vendor = m.vendor, cid_hex = hex(ci.cid, 16);
        if (m.two || m.three) {
            ClassInfo2 c2{};
            if (m.f->getClassInfo2(found, &c2) == OK) c2.kinds[127] = 0, c2.vendor[63] = 0, kinds = c2.kinds, vendor = *c2.vendor ? c2.vendor : vendor;
        }
        void* o = nullptr;
        if (m.f->createInstance(ci.cid, (const char*)&Component::iid, &o) != OK || !o) return why = "it wouldn't start", false;
        comp = (Component*)o;
        if (comp->initialize(&app) != OK) return why = "it wouldn't start", false;
        if (comp->queryInterface((const char*)&Processor::iid, &o) != OK || !o) return why = "it makes no sound", false;
        proc = (Processor*)o;
        if (comp->queryInterface((const char*)&Controller::iid, &o) == OK && o) ctrl = (Controller*)o, single = true;
        else {
            char kid[16]{};
            if (comp->getControllerClassId(kid) == OK && m.f->createInstance(kid, (const char*)&Controller::iid, &o) == OK && o) {
                ctrl = (Controller*)o;
                if (ctrl->initialize(&app) != OK) ctrl->release(), ctrl = nullptr;
            }
        }
        if (ctrl && !single) {
            if (comp->queryInterface((const char*)&Connection::iid, &o) == OK) cc = (Connection*)o;
            if (ctrl->queryInterface((const char*)&Connection::iid, &o) == OK) kc = (Connection*)o;
            if (cc && kc) cc->connect(kc), kc->connect(cc);
        }
        if (ctrl) {
            ctrl->setComponentHandler(&handle);
            Bytes s;
            if (comp->getState(&s) == OK) s.at = 0, ctrl->setComponentState(&s);
        }
        int audio_in = comp->getBusCount(0, 0), events = comp->getBusCount(1, 0);
        if (kinds.find("Instrument") != std::string::npos) instrument = true;
        else if (kinds.find("Fx") != std::string::npos) instrument = false;
        else instrument = audio_in == 0;
        buses();
        if (events > 0) comp->activateBus(1, 0, 0, 1);
        if (ctrl && ctrl->queryInterface((const char*)&MidiMap::iid, &o) == OK && o) {
            const int16_t cc[3] = {129, 1, 64};
            for (int i = 0; i < 3; i++) wheeled[i] = ((MidiMap*)o)->getMidiControllerAssignment(0, 0, cc[i], wheels[i]) == OK;
            ((MidiMap*)o)->release();
        }
        if (proc->canProcessSampleSize(0) != OK) return why = "it only takes 64-bit sound", false;
        return configure(r, why);
    }
    void buses() {
        int nin = comp->getBusCount(0, 0), nout = comp->getBusCount(0, 1);
        std::vector<uint64_t> a(std::max(1, nin)), b(std::max(1, nout));
        for (int i = 0; i < nin; i++) if (proc->getBusArrangement(0, i, a[i]) != OK) a[i] = STEREO;
        for (int i = 0; i < nout; i++) if (proc->getBusArrangement(1, i, b[i]) != OK) b[i] = STEREO;
        std::vector<uint64_t> wa = a, wb = b;
        if (nin) wa[0] = STEREO;
        if (nout) wb[0] = STEREO;
        if (proc->setBusArrangements(wa.data(), nin, wb.data(), nout) != OK) {  // keep what it has
            for (int i = 0; i < nin; i++) proc->getBusArrangement(0, i, a[i]);
            for (int i = 0; i < nout; i++) proc->getBusArrangement(1, i, b[i]);
        } else a = wa, b = wb;
        auto room = [&](int dir, int n, std::vector<uint64_t>& arr, auto& keep, auto& ptr, auto& bufs) {
            keep.assign(n, {}), ptr.assign(n, {}), bufs.assign(n, Buffers{});
            for (int i = 0; i < n; i++) {
                BusInfo bi{};
                int ch = std::popcount(arr[i]);
                if (!ch && comp->getBusInfo(0, dir, i, bi) == OK) ch = bi.channels;
                ch = std::max(0, std::min(ch, 32));
                keep[i].assign(ch, std::vector<float>(MOST));
                for (auto& c : keep[i]) ptr[i].push_back(c.data());
                bufs[i].channels = ch, bufs[i].silent = 0, bufs[i].f = ptr[i].data();
                bool on = i == 0 || (comp->getBusInfo(0, dir, i, bi) == OK && (bi.flags & 1));
                comp->activateBus(0, dir, i, on);
            }
        };
        room(0, nin, a, inroom, inptr, ins);
        room(1, nout, b, outroom, outptr, outs);
    }
    bool configure(double r, std::string& why) {
        if (active) comp->setActive(0), active = false;
        Setup s{0, 0, MOST, r};
        if (proc->setupProcessing(s) != OK) return why = "it won't play at " + std::to_string((int)r) + " Hz", false;
        if (comp->setActive(1) != OK) return why = "it won't switch on", false;
        rate = r, active = true, start = true;
        measure();
        return true;
    }
    void measure() { late = proc ? (int)std::min(proc->getLatencySamples(), 192000u) : 0; }
    bool rests() const override { return false; }  // some play along by themselves
    int latency() const override { return dead ? 0 : late.load(); }
    void glide(uint32_t id, double v) override { turn_now(id, std::min(1., std::max(0., v))); }
    void wheel_to(int i, double v) { if (wheeled[i]) glide(wheels[i], v); }
    void bend(float st) override { wheel_to(0, .5 + st / 4); }
    void wheel(float v) override { wheel_to(1, v); }
    void pedal(bool down) override { wheel_to(2, down); }
    void close() {  // on the plugins' thread
        shut();
        if (dead) return;  // what crashed is left alone
        guard([&] {
            if (active) comp->setActive(0), active = false;
            if (cc && kc) cc->disconnect(kc), kc->disconnect(cc);
            if (cc) cc->release();
            if (kc) kc->release();
            if (ctrl) ctrl->setComponentHandler(nullptr);
            if (ctrl && !single) ctrl->terminate();
            if (ctrl) ctrl->release();
            if (proc) proc->release();
            if (comp) comp->terminate(), comp->release();
        });
        comp = nullptr, proc = nullptr, ctrl = nullptr;
    }
    ~Foreign() override {
        on_ui([this] { close(); });
    }

    // ── the sound (on the audio thread, the host's lock held) ──
    void prepare(double r) override {
        if (dead || r == rate || !comp) return;
        on_ui([&] {
            std::string why;
            if (!guard([&] { configure(r, why); })) dead = true;
        });
    }
    void reset() override {
        for (int k = 0; k < 128; k++) if (held[k]) note(k, 0);
    }
    void note(int key, float vel) override {
        if (key < 0 || key > 127) return;
        Event e{};
        e.flags = 1, e.type = vel > 0 ? 0 : 1;
        if (vel > 0) e.on = {0, (int16_t)key, 0, std::min(1.f, vel), 0, -1};
        else e.off = {0, (int16_t)key, 0, -1, 0};
        held[key] = vel > 0;
        if (notes.all.size() < 1024) notes.all.push_back(e);
    }
    void turn_now(uint32_t id, double v) {
        std::lock_guard hold(pm);
        for (auto& p : pending) if (p.first == id) return void(p.second = v);
        if (pending.size() < 1024) pending.push_back({id, v});
    }
    void run(const float* const* in, float** out, int n, const Timing& t) override {
        for (int at = 0; at < n; at += MOST) {
            int m = std::min(MOST, n - at);
            const float* i2[2] = {in[0] ? in[0] + at : nullptr, in[1] ? in[1] + at : nullptr};
            float* o2[2] = {out[0] + at, out[1] + at};
            Timing now = t;
            now.beat += at / std::max(1., rate) * t.tempo / 60;
            block(i2, o2, m, now);
        }
    }
    void block(const float* const* in, float** out, int n, const Timing& t) {
        if (dead || !active || outs.empty() || outs[0].channels < 1) {
            memset(out[0], 0, n * 4), memset(out[1], 0, n * 4), notes.all.clear();
            return;
        }
        for (size_t b = 0; b < ins.size(); b++)
            for (int c = 0; c < ins[b].channels; c++) {
                const float* from = b == 0 ? in[std::min(c, 1)] : nullptr;
                if (from) memcpy(inptr[b][c], from, n * 4);
                else memset(inptr[b][c], 0, n * 4);
            }
        for (auto& bus : outptr) for (float* c : bus) memset(c, 0, n * 4);
        chin.clear(), chout.clear();
        {
            std::lock_guard hold(pm);
            for (auto& [id, v] : pending) {
                int32_t i;
                if (Points* q = chin.addParameterData(id, i)) q->addPoint(0, v, i);
            }
            pending.clear();
        }
        double secs = t.beat * 60 / std::max(1., t.tempo);
        ctx.state = CTX_TEMPO | CTX_MUSIC | CTX_BAR | CTX_SIG | CTX_CONT | (t.playing ? CTX_PLAYING : 0);
        ctx.rate = rate, ctx.tempo = t.tempo, ctx.from = 0, ctx.to = 0;
        ctx.beat = t.beat, ctx.bar = std::floor(t.beat / 4) * 4, ctx.num = 4, ctx.den = 4;
        ctx.samples = (int64_t)(secs * rate);
        ctx.steady += n;
        Data d{};
        d.mode = 0, d.size = 0, d.n = n;
        d.ins = (int32_t)ins.size(), d.outs = (int32_t)outs.size();
        d.in = ins.empty() ? nullptr : ins.data(), d.out = outs.data();
        d.changesIn = &chin, d.changesOut = &chout, d.eventsIn = &notes, d.eventsOut = nullptr, d.context = &ctx;
        for (auto& b : ins) b.silent = 0;
        for (auto& b : outs) b.silent = 0;
        unsigned was = _mm_getcsr();
        bool ok = guard([&] {
            if (start) proc->setProcessing(1), start = false;
            proc->process(d);
        });
        _mm_setcsr(was);
        notes.all.clear();
        if (!ok) {
            dead = true, rev++;
            memset(out[0], 0, n * 4), memset(out[1], 0, n * 4);
            return;
        }
        float* l = outptr[0][0];
        float* r = outs[0].channels > 1 ? outptr[0][1] : l;
        for (int i = 0; i < n; i++) {  // nothing wild gets through: no NaN, nothing past +24 dB
            float a = l[i], b = r[i];
            out[0][i] = a == a ? std::fmax(-16.f, std::fmin(16.f, a)) : 0;
            out[1][i] = b == b ? std::fmax(-16.f, std::fmin(16.f, b)) : 0;
        }
        show(out[0], out[1], n);
        if (chout.used && ctrl) {  // what the sound moved by itself: its knobs follow
            std::vector<std::pair<uint32_t, double>> told;
            for (int i = 0; i < chout.used; i++) {
                int32_t at;
                double v;
                int k = chout.qs[i].getPointCount();
                if (k && chout.qs[i].getPoint(k - 1, at, v) == OK) told.push_back({chout.qs[i].id, v});
            }
            on_ui([this, told] { if (!dead && ctrl) guard([&] { for (auto& [id, v] : told) ctrl->setParamNormalized(id, v); }); }, false);
        }
    }

    // ── the knobs (on the plugins' thread) ──
    std::string params() {
        std::string o = "[";
        if (!ctrl) return "[]";
        int n = ctrl->getParameterCount();
        bool first = true;
        for (int i = 0; i < n && i < 20000; i++) {
            ParamInfo p{};
            if (ctrl->getParameterInfo(i, p) != OK) continue;
            char16_t text[128]{};
            double v = ctrl->getParamNormalized(p.id);
            ctrl->getParamStringByValue(p.id, v, text);
            char num[160];
            snprintf(num, sizeof num, "{\"index\":%d,\"id\":%u,\"steps\":%d,\"def\":%.6g,\"flags\":%d,\"unit\":%d,\"value\":%.6g,", i, p.id, p.steps, p.value, p.flags, p.unit, v);
            o += first ? "" : ",", first = false;
            o += num;
            o += "\"name\":\"" + esc(utf8(p.title)) + "\",\"short\":\"" + esc(utf8(p.small)) + "\",\"units\":\"" + esc(utf8(p.units)) + "\",\"text\":\"" + esc(utf8(text)) + "\"}";
        }
        return o + "]";
    }
    std::string save() {  // [component bytes][controller bytes], each after its length
        Bytes a, b;
        comp->getState(&a);
        if (ctrl && !single) ctrl->getState(&b);
        uint32_t na = (uint32_t)a.d.size(), nb = (uint32_t)b.d.size();
        std::string o((char*)&na, 4);
        o += a.d, o.append((char*)&nb, 4), o += b.d;
        return o;
    }
    bool load(const char* data, size_t n) {
        if (n < 8) return false;
        uint32_t na, nb;
        memcpy(&na, data, 4);
        if (8ull + na > n) return false;
        memcpy(&nb, data + 4 + na, 4);
        if (8ull + na + nb > n) return false;
        Bytes a, b;
        a.d.assign(data + 4, na), b.d.assign(data + 8 + na, nb);
        if (comp->setState(&a) != OK && na) return false;
        if (ctrl) {
            a.at = 0, ctrl->setComponentState(&a);
            if (nb && !single) ctrl->setState(&b);
        }
        rev++;
        return true;
    }

    // ── its own window ──
    bool docked = false;  // without a frame, kept over a box of the page
    bool edit(bool inside = false);
    void shut() {
        if (view) guard([&] { view->removed(), view->setFrame(nullptr), view->release(); });
        view = nullptr;
        if (win) DestroyWindow(win);
        win = nullptr;
    }
    Result fit(Rect* r) {
        if (!win || !r) return BAD;
        RECT w{0, 0, r->right - r->left, r->bottom - r->top};
        DWORD style = (DWORD)GetWindowLongPtrW(win, GWL_STYLE);
        AdjustWindowRectEx(&w, style, FALSE, 0);
        sizing = true;
        SetWindowPos(win, nullptr, 0, 0, w.right - w.left, w.bottom - w.top, SWP_NOMOVE | SWP_NOZORDER | SWP_NOACTIVATE);
        sizing = false;
        Result got = OK;
        guard([&] { got = view->onSize(r); });
        return got;
    }
};

Result Handle::performEdit(uint32_t id, double v) {
    f->turn_now(id, v), f->rev++;
    return OK;
}
Result Handle::endEdit(uint32_t) { return f->edits++, OK; }
Result Handle::restartComponent(int32_t flags) {
    if (flags & (RESTART_VALUES | RESTART_TITLES)) f->rev++, f->edits++;
    if (flags & RESTART_LATENCY) f->measure();
    return OK;
}
Result Edge::resizeView(View* v, Rect* r) { return v == f->view ? f->fit(r) : BAD; }

LRESULT CALLBACK holder(HWND h, UINT m, WPARAM w, LPARAM l) {
    auto* f = (Foreign*)GetWindowLongPtrW(h, GWLP_USERDATA);
    if (f && m == WM_CLOSE) return f->shut(), 0;
    if (f && m == WM_SIZE && !f->sizing && f->view && w != SIZE_MINIMIZED) {
        Rect r{0, 0, LOWORD(l), HIWORD(l)};
        guard([&] {
            if (f->view->checkSizeConstraint(&r) == OK && (r.right != LOWORD(l) || r.bottom != HIWORD(l))) f->fit(&r);
            else f->view->onSize(&r);
        });
        return 0;
    }
    if (m == WM_ERASEBKGND) return 1;
    return DefWindowProcW(h, m, w, l);
}
bool Foreign::edit(bool inside) {
    if (win && inside != docked) shut();
    if (win) {
        if (inside) return true;
        ShowWindow(win, IsIconic(win) ? SW_RESTORE : SW_SHOW), SetForegroundWindow(win);
        return true;
    }
    if (!ctrl || dead) return false;
    docked = inside;
    static bool made = [] {
        WNDCLASSW wc{};
        wc.lpfnWndProc = holder, wc.hInstance = GetModuleHandleW(nullptr), wc.lpszClassName = L"FruityLangPluginWindow";
        wc.hCursor = LoadCursor(nullptr, IDC_ARROW), wc.hbrBackground = (HBRUSH)GetStockObject(BLACK_BRUSH);
        wc.hIcon = LoadIcon(nullptr, IDI_APPLICATION);
        return RegisterClassW(&wc) != 0;
    }();
    (void)made;
    bool ok = guard([&] {
        view = ctrl->createView("editor");
        if (view && view->isPlatformTypeSupported("HWND") != OK) view->release(), view = nullptr;
    });
    if (!ok || !view) return view = nullptr, false;
    Rect r{0, 0, 640, 400};
    bool big = false;
    guard([&] { view->setFrame(&edge), view->getSize(&r), big = view->canResize() == OK; });
    DWORD style = WS_OVERLAPPED | WS_CAPTION | WS_SYSMENU | WS_MINIMIZEBOX | WS_CLIPCHILDREN | (big ? WS_THICKFRAME | WS_MAXIMIZEBOX : 0);
    if (inside) style = WS_POPUP | WS_CLIPCHILDREN;  // no frame: the page's box is around it
    RECT w{0, 0, std::max(80, r.right - r.left), std::max(40, r.bottom - r.top)};
    AdjustWindowRectEx(&w, style, FALSE, 0);
    int wide = MultiByteToWideChar(CP_UTF8, 0, name.c_str(), -1, nullptr, 0);
    std::wstring title(std::max(1, wide), 0);
    MultiByteToWideChar(CP_UTF8, 0, name.c_str(), -1, title.data(), wide);
    title.resize(wcslen(title.c_str())), title += L"  \u00b7  FruityLang";
    win = CreateWindowExW(inside ? WS_EX_TOOLWINDOW : 0, L"FruityLangPluginWindow", title.c_str(), style, CW_USEDEFAULT, CW_USEDEFAULT, w.right - w.left, w.bottom - w.top, nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
    if (!win) return shut(), false;
    SetWindowLongPtrW(win, GWLP_USERDATA, (LONG_PTR)this);
    if (HMODULE dwm = LoadLibraryW(L"dwmapi.dll")) {  // a dark title bar, like the app
        using Set = HRESULT(WINAPI*)(HWND, DWORD, LPCVOID, DWORD);
        BOOL dark = TRUE;
        if (auto set = (Set)GetProcAddress(dwm, "DwmSetWindowAttribute")) set(win, 20, &dark, sizeof dark);
    }
    Result got = NO;
    if (!guard([&] { got = view->attached(win, "HWND"); }) || got != OK) {
        if (got != OK) view->setFrame(nullptr), view->release();  // not attached: no removed()
        view = nullptr;
        return shut(), false;
    }
    if (!inside) ShowWindow(win, SW_SHOW), SetForegroundWindow(win);
    return true;
}

Foreign* open_one(const wchar_t* path, const char* cid, double rate, std::string& why) {
    Foreign* out = nullptr;
    on_ui([&] {
        Module* m = module(path, why);
        if (!m) return;
        auto* f = new Foreign;
        bool done = false;
        if (!guard([&] { done = f->open(*m, cid, rate, why); })) why = "it crashed while starting", f->dead = true;
        if (!done) {
            f->close();
            if (!f->dead) delete f;  // a crashed one is left as it is
            return;
        }
        out = f;
    });
    return out;
}
Foreign* of(void* unit) { return unit ? dynamic_cast<Foreign*>(engine_of(unit)) : nullptr; }
int give(const std::string& s, char* to, int room) {
    if (to && (int)s.size() < room) memcpy(to, s.c_str(), s.size() + 1);
    return (int)s.size();
}
}  // namespace

// What host.cpp's lang_open makes: an engine, or null with the reason in `why`.
Engine* foreign_open(const wchar_t* path, const char* cid, double rate, std::string& why) { return open_one(path, cid, rate, why); }

#define API extern "C" __declspec(dllexport)
// {name, vendor, kinds, cid, instrument, ins, outs, dead}
API int lang_finfo(void* unit, char* to, int room) {
    Foreign* f = of(unit);
    if (!f) return -1;
    char b[160];
    snprintf(b, sizeof b, "\"instrument\":%s,\"ins\":%d,\"outs\":%d,\"dead\":%s,\"window\":%s,\"rate\":%g}", f->instrument ? "true" : "false", f->ins.empty() ? 0 : f->ins[0].channels,
             f->outs.empty() ? 0 : f->outs[0].channels, f->dead ? "true" : "false", f->win ? "true" : "false", f->rate);
    return give("{\"name\":\"" + esc(f->name) + "\",\"vendor\":\"" + esc(f->vendor) + "\",\"kinds\":\"" + esc(f->kinds) + "\",\"cid\":\"" + f->cid_hex + "\"," + b, to, room);
}
// Every knob: [{index, id, name, short, units, steps, def, flags, unit, value, text}]
API int lang_fparams(void* unit, char* to, int room) {
    Foreign* f = of(unit);
    if (!f || f->dead) return -1;
    std::string s = "[]";
    on_ui([&] { guard([&] { s = f->params(); }); });
    return give(s, to, room);
}
// A knob, 0..1: heard from the next block, and its controller told
API void lang_fset(void* unit, unsigned id, double v) {
    Foreign* f = of(unit);
    if (!f || f->dead) return;
    v = v < 0 ? 0 : v > 1 ? 1 : v;
    f->turn_now(id, v);
    { std::lock_guard hold(host_lock()); host_held(f, id, (float)v); }
    on_ui([f, id, v] { if (f->ctrl && !f->dead) guard([&] { f->ctrl->setParamNormalized(id, v); }); }, false);
}
API double lang_fget(void* unit, unsigned id) {
    Foreign* f = of(unit);
    double v = -1;
    if (f && !f->dead && f->ctrl) on_ui([&] { guard([&] { v = f->ctrl->getParamNormalized(id); }); });
    return v;
}
// What the plugin calls that value, in its own words
API int lang_ftext(void* unit, unsigned id, double v, char* to, int room) {
    Foreign* f = of(unit);
    std::string s;
    if (f && !f->dead && f->ctrl) on_ui([&] { guard([&] { char16_t t[128]{}; if (f->ctrl->getParamStringByValue(id, v, t) == OK) s = utf8(t); }); });
    return give(s, to, room);
}
// Its whole state: the component's, then the controller's, each after its length (4 bytes)
API int lang_fsave(void* unit, char* to, int room) {
    Foreign* f = of(unit);
    if (!f || f->dead) return -1;
    std::string s;
    bool ok = false;
    on_ui([&] { ok = guard([&] { s = f->save(); }); });
    if (!ok) return -1;
    if (to && (int)s.size() <= room) memcpy(to, s.data(), s.size());
    return (int)s.size();
}
API int lang_fload(void* unit, const char* data, int n) {
    Foreign* f = of(unit);
    if (!f || f->dead || n < 0) return 0;
    bool ok = false;
    std::lock_guard hold(host_lock());
    on_ui([&] { if (!guard([&] { ok = f->load(data, (size_t)n); })) f->dead = true; });
    return ok;
}
// Its own window, on the screen or not. 1: it shows
API int lang_fedit(void* unit, int on) {
    Foreign* f = of(unit);
    if (!f) return 0;
    int shows = 0;
    on_ui([&] {
        if (on) shows = f->edit();
        else f->shut();
    });
    return shows;
}
// Its window without a frame at a place on the screen, or hidden; 0 when it has none
API void* lang_fdock(void* unit, int x, int y, int show, int* w, int* h) {
    Foreign* f = of(unit);
    if (!f) return nullptr;
    void* out = nullptr;
    on_ui([&] {
        if (!f->edit(true)) return;
        RECT at{};
        GetWindowRect(f->win, &at);
        *w = at.right - at.left, *h = at.bottom - at.top, out = f->win;
        SetWindowPos(f->win, show ? HWND_TOPMOST : HWND_NOTOPMOST, x, y, 0, 0, SWP_NOSIZE | SWP_NOACTIVATE | (show ? SWP_SHOWWINDOW : SWP_HIDEWINDOW));
    });
    return out;
}
// How often something moved since it was made; `open`: whether its window shows
API int lang_fseen(void* unit, int* open) {
    Foreign* f = of(unit);
    if (!f) return -1;
    if (open) *open = f->win != nullptr;
    return f->rev + (f->dead ? 1 << 30 : 0);
}

// ── trying a plugin in a process of its own (rundll32), before FruityLang loads it ──
// rundll32 "FruityLangSound.dll",lang_probe <answer.json>|<plugin.vst3>
API void CALLBACK lang_probeW(HWND, HINSTANCE, LPWSTR line, int) {
    std::wstring all;
    for (const wchar_t* c = line ? line : L""; *c; c++) if (*c != L'"') all += *c;  // however it was quoted
    while (!all.empty() && all.front() == L' ') all.erase(0, 1);
    std::wstring out = all.substr(0, all.find(L'|')), path = all.find(L'|') == std::wstring::npos ? L"" : all.substr(all.find(L'|') + 1);
    while (!path.empty() && path.back() == L' ') path.pop_back();
    auto write = [&](const std::string& s) {
        std::wstring tmp = out + L".part";
        if (FILE* f = _wfopen(tmp.c_str(), L"wb")) fwrite(s.data(), 1, s.size(), f), fclose(f), MoveFileExW(tmp.c_str(), out.c_str(), MOVEFILE_REPLACE_EXISTING);
    };
    SetErrorMode(SEM_FAILCRITICALERRORS | SEM_NOGPFAULTERRORBOX | SEM_NOOPENFILEERRORBOX);
    std::string why, json = "{\"classes\":[";
    std::vector<std::string> ids;
    on_ui([&] {
        Module* m = module(path, why);
        if (!m) return;
        json = "{\"vendor\":\"" + esc(m->vendor) + "\",\"classes\":[";
        int n = 0;
        guard([&] { n = m->f->countClasses(); });
        for (int i = 0; i < n; i++) {
            ClassInfo ci{};
            if (m->f->getClassInfo(i, &ci) == OK && !strcmp(ci.category, "Audio Module Class")) ids.push_back(std::string(ci.cid, 16));
        }
    });
    if (ids.empty() && why.empty()) why = "it has no sounds in it";
    bool first = true;
    for (const std::string& cid : ids) {
        std::string w;
        Foreign* f = open_one(path.c_str(), cid.data(), 48000, w);
        std::string one = "{\"cid\":\"" + hex(cid.data(), 16) + "\"";
        if (!f) one += ",\"ok\":false,\"why\":\"" + esc(w) + "\"}";
        else {
            float top = 0;
            Timing t{120, 0, true};
            std::vector<float> l(64), r(64), a(64), b(64);
            double turn = 0;
            for (int k = 0; k < 600 && !f->dead; k++) {  // 0.8 s: a note held, or a buzz through it
                if (k == 0 && f->instrument) f->note(60, .85f);
                if (k == 300 && f->instrument) f->note(60, 0);
                for (int s = 0; s < 64; s++) a[s] = b[s] = f->instrument ? 0 : (float)(.3 * std::fmod(turn += 220. / 48000, 1.) - .15);
                const float* in[2] = {a.data(), b.data()};
                float* o[2] = {l.data(), r.data()};
                f->run(in, o, 64, t);
                t.beat += 64 / 48000. * 2;
                for (int s = 0; s < 64; s++) top = std::fmax(top, std::fmax(std::fabs(l[s]), std::fabs(r[s])));
            }
            std::string params = "[]", state;
            bool back = false;
            on_ui([&] {
                guard([&] { params = f->params(); });
                guard([&] { state = f->save(); });
                guard([&] { back = f->load(state.data(), state.size()); });
            });
            char b2[200];
            snprintf(b2, sizeof b2, ",\"ok\":%s,\"instrument\":%s,\"peak\":%.5f,\"state\":%d,\"restores\":%s,\"ins\":%d,\"outs\":%d", f->dead ? "false" : "true", f->instrument ? "true" : "false", top,
                     (int)state.size(), back ? "true" : "false", f->ins.empty() ? 0 : f->ins[0].channels, f->outs.empty() ? 0 : f->outs[0].channels);
            one += b2;
            one += ",\"name\":\"" + esc(f->name) + "\",\"vendor\":\"" + esc(f->vendor) + "\",\"kinds\":\"" + esc(f->kinds) + "\",\"params\":" + params;
            if (f->dead) one += ",\"why\":\"it crashed while playing\"";
            one += "}";
            if (!f->dead) delete f;
        }
        json += (first ? "" : ",") + one, first = false;
    }
    json += "]";
    if (!why.empty()) json += ",\"why\":\"" + esc(why) + "\"";
    write(json + "}");
    TerminateProcess(GetCurrentProcess(), 0);  // nothing of the plugin's gets to hang on the way out
}
