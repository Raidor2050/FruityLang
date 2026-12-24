// The sound of one program, straight from Windows (process loopback, Windows 10 2004 and up), for
// a deck to play with. The program itself can be turned
// right down meanwhile, so that only the deck is heard: what comes in is turned up by as much.
#include <windows.h>
#include <mmdeviceapi.h>
#include <audioclient.h>
#include <audiopolicy.h>
#include <endpointvolume.h>
#include <avrt.h>
#include <tlhelp32.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstring>
#include <map>
#include <mutex>
#include <set>
#include <string>
#include <thread>
#include <vector>

#define API extern "C" __declspec(dllexport)
namespace {
template <class T> struct Ptr {
    T* p = nullptr;
    ~Ptr() { if (p) p->Release(); }
    T* operator->() { return p; }
    T** operator&() { return &p; }
    explicit operator bool() const { return p; }
};
// as audioclientactivationparams.h has them, for older kits too
struct Target { DWORD kind, pid, mode; };
const wchar_t* LOOP = L"VAD\\Process_Loopback";

struct Done : IActivateAudioInterfaceCompletionHandler, IAgileObject {
    std::atomic<long> refs{1};
    HANDLE over = CreateEventW(nullptr, TRUE, FALSE, nullptr);
    ~Done() { CloseHandle(over); }
    HRESULT STDMETHODCALLTYPE QueryInterface(REFIID i, void** o) override {
        if (i == __uuidof(IUnknown) || i == __uuidof(IActivateAudioInterfaceCompletionHandler)) *o = static_cast<IActivateAudioInterfaceCompletionHandler*>(this);
        else if (i == __uuidof(IAgileObject)) *o = static_cast<IAgileObject*>(this);
        else return *o = nullptr, E_NOINTERFACE;
        return AddRef(), S_OK;
    }
    ULONG STDMETHODCALLTYPE AddRef() override { return ++refs; }
    ULONG STDMETHODCALLTYPE Release() override { long n = --refs; if (!n) delete this; return n; }
    HRESULT STDMETHODCALLTYPE ActivateCompleted(IActivateAudioInterfaceAsyncOperation*) override { return SetEvent(over), S_OK; }
};

std::set<DWORD> family(DWORD pid) {  // a program and what it started: browsers play from a child
    std::vector<std::pair<DWORD, DWORD>> all;
    HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    PROCESSENTRY32W e{sizeof e};
    for (BOOL ok = Process32FirstW(s, &e); ok; ok = Process32NextW(s, &e)) all.push_back({e.th32ProcessID, e.th32ParentProcessID});
    CloseHandle(s);
    std::set<DWORD> out{pid};
    for (bool more = true; more;) {
        more = false;
        for (auto& [me, up] : all) if (out.count(up) && me && out.insert(me).second) more = true;
    }
    return out;
}

/** Every session of every pair of speakers: what plays now, and who it belongs to. */
template <class F> void sessions(F each) {
    Ptr<IMMDeviceEnumerator> devices;
    if (FAILED(CoCreateInstance(__uuidof(MMDeviceEnumerator), nullptr, CLSCTX_ALL, __uuidof(IMMDeviceEnumerator), (void**)&devices))) return;
    Ptr<IMMDeviceCollection> some;
    UINT n = 0;
    if (FAILED(devices->EnumAudioEndpoints(eRender, DEVICE_STATE_ACTIVE, &some)) || FAILED(some->GetCount(&n))) return;
    for (UINT i = 0; i < n; i++) {
        Ptr<IMMDevice> d;
        Ptr<IAudioSessionManager2> m;
        Ptr<IAudioSessionEnumerator> list;
        int many = 0;
        if (FAILED(some->Item(i, &d)) || FAILED(d->Activate(__uuidof(IAudioSessionManager2), CLSCTX_ALL, nullptr, (void**)&m)) || FAILED(m->GetSessionEnumerator(&list)) || FAILED(list->GetCount(&many))) continue;
        for (int k = 0; k < many; k++) {
            Ptr<IAudioSessionControl> c;
            Ptr<IAudioSessionControl2> c2;
            DWORD pid = 0;
            if (FAILED(list->GetSession(k, &c)) || FAILED(c->QueryInterface(__uuidof(IAudioSessionControl2), (void**)&c2)) || FAILED(c2->GetProcessId(&pid)) || !pid || c2->IsSystemSoundsSession() == S_OK) continue;
            each(pid, c.p);
        }
    }
}
float volume(IAudioSessionControl* c, float to = -1) {
    Ptr<ISimpleAudioVolume> v;
    float now = 1;
    if (FAILED(c->QueryInterface(__uuidof(ISimpleAudioVolume), (void**)&v))) return -1;
    v->GetMasterVolume(&now);
    if (to >= 0) v->SetMasterVolume(to, nullptr);
    return now;
}

const float DOWN = .001f;  // how far a program is turned down while only its deck is heard: not to be heard, and nothing is lost
struct Kept { ISimpleAudioVolume* v; std::wstring id; float was, low; };

struct Tap {
    DWORD pid; bool dim;
    std::atomic<bool> stop{false};
    std::atomic<int> state{0};             // 0 starting, 1 runs, 2 over, below 0 what went wrong
    std::atomic<float> loud{1};            // the volume the program had
    std::mutex hold;
    std::vector<float> got;                // what nobody took yet, two channels
    std::vector<Kept> kept;
    int hush = 0;                          // frames not to be let through: its volume is just being turned
    float open = 0;
    std::thread runs;
    Tap(DWORD p, bool d) : pid(p), dim(d), runs([this] { go(); }) {}
    ~Tap() { stop = true; runs.join(); }
    void go() {
        CoInitializeEx(nullptr, COINIT_MULTITHREADED);
        state = listen();
        for (Kept& k : kept) {
            float now = 0;
            if (SUCCEEDED(k.v->GetMasterVolume(&now)) && now <= k.low * 1.5f) k.v->SetMasterVolume(k.was, nullptr);
            k.v->Release();
        }
        CoUninitialize();
    }
    void look() {                          // the program may have started another stream of sound
        std::set<DWORD> own = family(pid);
        sessions([&](DWORD p, IAudioSessionControl* c) {
            if (!own.count(p)) return;
            Ptr<IAudioSessionControl2> c2;
            LPWSTR id = nullptr;
            if (FAILED(c->QueryInterface(__uuidof(IAudioSessionControl2), (void**)&c2)) || FAILED(c2->GetSessionInstanceIdentifier(&id)) || !id) return;
            std::wstring name = id;
            CoTaskMemFree(id);
            for (Kept& k : kept) if (k.id == name) return;
            ISimpleAudioVolume* v = nullptr;
            float now = 1;
            if (FAILED(c->QueryInterface(__uuidof(ISimpleAudioVolume), (void**)&v)) || FAILED(v->GetMasterVolume(&now))) return;
            float was = now > DOWN * 1.5f || now == 0 ? now : loud.load();  // turned down already: Windows remembers it for a program
            loud = was;
            kept.push_back({v, name, was, was * DOWN});
            if (now != was * DOWN) v->SetMasterVolume(was * DOWN, nullptr), hush = 4410;
        });
    }
    void take(const float* x, int n, bool none) {
        float top = 0, want = 1;
        if (!none) for (int i = 0; i < n * 2; i++) top = std::max(top, std::fabs(x[i]));
        if (dim) {
            for (Kept& k : kept) {         // someone moved its slider: that is its volume now, and down it goes
                float now = 0;
                if (SUCCEEDED(k.v->GetMasterVolume(&now)) && now > k.low * 1.5f) loud = k.was = now, k.low = now * DOWN, k.v->SetMasterVolume(k.low, nullptr), hush = 4410;
            }
            if (top > DOWN * 1.5f) hush = 2205;  // not turned down yet, whatever Windows says: never make that louder
            want = 1 / DOWN;
        }
        std::lock_guard g(hold);
        if (got.size() > 44100 * 2 * 2) got.clear();
        size_t was = got.size();
        got.resize(was + n * 2);
        for (int i = 0; i < n; i++) {
            if (hush > 0) hush--, open = 0; else open += (1 - open) * .004f;
            if (!none) for (int c = 0; c < 2; c++) got[was + i * 2 + c] = x[i * 2 + c] * want * open;
        }
    }
    int listen() {
        typedef HRESULT(WINAPI * Ask)(LPCWSTR, REFIID, PROPVARIANT*, IActivateAudioInterfaceCompletionHandler*, IActivateAudioInterfaceAsyncOperation**);
        Ask ask = (Ask)GetProcAddress(LoadLibraryExW(L"mmdevapi.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32), "ActivateAudioInterfaceAsync");
        if (!ask) return -1;
        Target t{1, pid, 0};               // AUDIOCLIENT_ACTIVATION_TYPE_PROCESS_LOOPBACK, it and what it started
        PROPVARIANT v{};
        v.vt = VT_BLOB, v.blob.cbSize = sizeof t, v.blob.pBlobData = (BYTE*)&t;
        Done* done = new Done;
        Ptr<IActivateAudioInterfaceAsyncOperation> op;
        HRESULT r = ask(LOOP, __uuidof(IAudioClient), &v, done, &op), a = E_FAIL;
        Ptr<IUnknown> made;
        if (SUCCEEDED(r)) r = WaitForSingleObject(done->over, 5000) == WAIT_OBJECT_0 ? op->GetActivateResult(&a, &made) : E_ABORT;
        done->Release();
        if (FAILED(r) || FAILED(a) || !made) return -1;
        Ptr<IAudioClient> client;
        if (FAILED(made->QueryInterface(__uuidof(IAudioClient), (void**)&client))) return -2;
        WAVEFORMATEX f{WAVE_FORMAT_IEEE_FLOAT, 2, 44100, 44100 * 8, 8, 32, 0};
        const DWORD how = AUDCLNT_STREAMFLAGS_LOOPBACK | AUDCLNT_STREAMFLAGS_EVENTCALLBACK | AUDCLNT_STREAMFLAGS_AUTOCONVERTPCM | AUDCLNT_STREAMFLAGS_SRC_DEFAULT_QUALITY;
        if (FAILED(client->Initialize(AUDCLNT_SHAREMODE_SHARED, how, 200000, 0, &f, nullptr))) return -3;
        Ptr<IAudioCaptureClient> in;
        HANDLE e = CreateEventW(nullptr, FALSE, FALSE, nullptr), it = OpenProcess(SYNCHRONIZE, FALSE, pid);
        if (FAILED(client->SetEventHandle(e)) || FAILED(client->GetService(__uuidof(IAudioCaptureClient), (void**)&in)) || FAILED(client->Start())) return CloseHandle(e), it && CloseHandle(it), -4;
        DWORD task = 0;
        HANDLE pro = AvSetMmThreadCharacteristicsW(L"Pro Audio", &task);
        state = 1;
        for (ULONGLONG next = 0; !stop;) {
            if (GetTickCount64() >= next) {
                next = GetTickCount64() + 400;
                if (it && WaitForSingleObject(it, 0) == WAIT_OBJECT_0) break;
                if (dim) look();
            }
            WaitForSingleObject(e, 50);
            UINT32 n = 0;
            while (SUCCEEDED(in->GetNextPacketSize(&n)) && n) {
                BYTE* data; DWORD flags;
                if (FAILED(in->GetBuffer(&data, &n, &flags, nullptr, nullptr))) break;
                take((float*)data, n, flags & AUDCLNT_BUFFERFLAGS_SILENT);
                in->ReleaseBuffer(n);
            }
        }
        client->Stop();
        if (pro) AvRevertMmThreadCharacteristics(pro);
        CloseHandle(e);
        if (it) CloseHandle(it);
        return 2;
    }
};
std::string name(DWORD pid) {
    HANDLE h = OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, FALSE, pid);
    if (!h) return "";
    wchar_t at[1024]; DWORD n = 1024;
    BOOL ok = QueryFullProcessImageNameW(h, 0, at, &n);
    CloseHandle(h);
    if (!ok) return "";
    char out[3072];
    int k = WideCharToMultiByte(CP_UTF8, 0, at, n, out, sizeof out, nullptr, nullptr);
    return {out, (size_t)k};
}
typedef std::map<DWORD, std::pair<DWORD, std::wstring>> Tree;
Tree tree() {
    Tree all;
    HANDLE s = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    PROCESSENTRY32W e{sizeof e};
    for (BOOL ok = Process32FirstW(s, &e); ok; ok = Process32NextW(s, &e)) all[e.th32ProcessID] = {e.th32ParentProcessID, e.szExeFile};
    CloseHandle(s);
    return all;
}
/** The oldest of its own kind: a browser's window rather than the child that plays. 0: it is FruityLang. */
DWORD above(Tree& all, DWORD pid) {
    DWORD me = GetCurrentProcessId(), up = pid;
    const std::wstring own = all[me].second;
    for (int i = 0; i < 16 && up && all.count(up); i++, up = all[up].first) if (up == me || all[up].second == own) return 0;
    for (int i = 0; i < 16; i++) {
        auto p = all.find(all[pid].first);
        if (p == all.end() || p->second.second != all[pid].second) break;
        pid = p->first;
    }
    return pid;
}
}  // namespace

/** What plays or could: one line each, "pid|loud now|its volume|on|file". */
API int lang_tap_list(char* out, int room) {
    HRESULT co = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    struct One { float loud = 0, vol = 1; bool on = false; };
    std::map<DWORD, One> all;
    Tree kin = tree();
    sessions([&](DWORD pid, IAudioSessionControl* c) {
        AudioSessionState st = AudioSessionStateInactive;
        c->GetState(&st);
        if (st == AudioSessionStateExpired) return;
        DWORD top = above(kin, pid);
        if (!top) return;
        One& o = all[top];
        Ptr<IAudioMeterInformation> m;
        float peak = 0;
        if (SUCCEEDED(c->QueryInterface(__uuidof(IAudioMeterInformation), (void**)&m))) m->GetPeakValue(&peak);
        o.loud = std::max(o.loud, peak), o.vol = std::min(o.vol, volume(c)), o.on |= st == AudioSessionStateActive;
    });
    std::string text;
    for (auto& [pid, o] : all) {
        char line[96];
        snprintf(line, sizeof line, "%lu|%.5f|%.5f|%d|", pid, o.loud, o.vol, o.on);
        if (std::string at = name(pid); !at.empty()) text += line + at + "\n";
    }
    if (SUCCEEDED(co)) CoUninitialize();
    int n = std::min<int>(room, (int)text.size());
    memcpy(out, text.data(), n);
    return n;
}
/** The volume of a program and its children in Windows' mixer. Below 0: only asks. */
API float lang_tap_volume(int pid, float to) {
    HRESULT co = CoInitializeEx(nullptr, COINIT_MULTITHREADED);
    std::set<DWORD> own = family(pid);
    float was = -1;
    sessions([&](DWORD p, IAudioSessionControl* c) { if (own.count(p)) was = std::max(was, volume(c, to)); });
    if (SUCCEEDED(co)) CoUninitialize();
    return was;
}
/** Listens to a program. `dim`: it is turned down so that only what is made of it is heard. */
API void* lang_tap(int pid, int dim) { return new Tap(pid, dim != 0); }
API int lang_tap_state(void* t) { return ((Tap*)t)->state; }
API int lang_tap_read(void* t, float* out, int room) {  // frames
    Tap& a = *(Tap*)t;
    std::lock_guard g(a.hold);
    int n = std::min<int>(room, (int)a.got.size() / 2);
    memcpy(out, a.got.data(), n * 8);
    a.got.erase(a.got.begin(), a.got.begin() + n * 2);
    return n;
}
API void lang_tap_close(void* t) { delete (Tap*)t; }
