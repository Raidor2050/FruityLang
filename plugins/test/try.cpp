// A tiny host: loads a plugin the way FL Studio does, plays it, saves and restores it, opens its
// window off the screen and writes a picture of it.   try.exe plugin.vst3 [picture.bmp] [x,y ...]
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>
#include "../src/vst3.h"

using namespace vst;
static int wrong = 0;
static void check(bool ok, const char* what) {
    if (!ok) wrong++, printf("WRONG: %s\n", what);
}
struct Bytes final : Stream {  // what FL keeps in the project
    std::vector<char> d;
    size_t at = 0;
    Result __stdcall queryInterface(const char*, void** o) override { return *o = nullptr, NONE; }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    Result __stdcall read(void* to, int32_t n, int32_t* got) override {
        int32_t m = (int32_t)std::min((size_t)n, d.size() - at);
        memcpy(to, d.data() + at, m), at += m;
        if (got) *got = m;
        return OK;
    }
    Result __stdcall write(void* from, int32_t n, int32_t* put) override {
        d.insert(d.end(), (char*)from, (char*)from + n), at = d.size();
        if (put) *put = n;
        return OK;
    }
    Result __stdcall seek(int64_t p, int32_t how, int64_t* now) override {
        at = how == 0 ? (size_t)p : how == 1 ? at + (size_t)p : d.size() + (size_t)p;
        if (now) *now = at;
        return OK;
    }
    Result __stdcall tell(int64_t* p) override { return *p = at, OK; }
};
struct Notes final : Events {
    std::vector<Event> all;
    Result __stdcall queryInterface(const char*, void** o) override { return *o = nullptr, NONE; }
    uint32_t __stdcall addRef() override { return 1; }
    uint32_t __stdcall release() override { return 1; }
    int32_t __stdcall getEventCount() override { return (int32_t)all.size(); }
    Result __stdcall getEvent(int32_t i, Event& e) override { return e = all[i], OK; }
    Result __stdcall addEvent(Event& e) override { return all.push_back(e), OK; }
};

static void picture(HWND w, int wide, int high, const char* to) {
    HDC screen = GetDC(nullptr), mem = CreateCompatibleDC(screen);
    BITMAPINFO bi{{sizeof(BITMAPINFOHEADER), wide, high, 1, 32, BI_RGB}};
    void* bits;
    HBITMAP bmp = CreateDIBSection(mem, &bi, DIB_RGB_COLORS, &bits, nullptr, 0);
    SelectObject(mem, bmp), PrintWindow(w, mem, PW_CLIENTONLY | 2), GdiFlush();
    if (FILE* f = fopen(to, "wb")) {
        BITMAPFILEHEADER h{0x4D42, (DWORD)(54 + wide * high * 4), 0, 0, 54};
        fwrite(&h, 14, 1, f), fwrite(&bi.bmiHeader, 40, 1, f), fwrite(bits, wide * high * 4, 1, f), fclose(f);
    }
    long long sum = 0;
    for (int i = 0; i < wide * high; i += 7) sum += ((unsigned char*)bits)[i * 4 + 1];
    check(sum > wide * high / 20, "the window is black");
    DeleteObject(bmp), DeleteDC(mem), ReleaseDC(nullptr, screen);
}

int main(int argc, char** argv) {
    HMODULE lib = LoadLibraryA(argv[1]);
    if (!lib) return printf("WRONG: it doesn't load (%lu)\n", GetLastError()), 1;
    ((bool (*)())GetProcAddress(lib, "InitDll"))();
    auto* factory = ((Factory3 * (__stdcall*)()) GetProcAddress(lib, "GetPluginFactory"))();
    check(factory->countClasses() == 1, "one class");
    ClassInfo2 info;
    check(factory->getClassInfo2(0, &info) == OK, "class info");
    Component* c = nullptr;
    check(factory->createInstance(info.cid, (const char*)&Component::iid, (void**)&c) == OK && c, "an instance");
    if (!c) return 1;
    Processor* p = nullptr;
    Controller* k = nullptr;
    check(c->queryInterface((const char*)&Processor::iid, (void**)&p) == OK && c->queryInterface((const char*)&Controller::iid, (void**)&k) == OK, "its parts");
    bool effect = strstr(info.kinds, "Effect") != nullptr;
    c->initialize(nullptr);
    Setup s{0, 0, 512, 48000};
    check(p->setupProcessing(s) == OK, "setup");
    c->activateBus(0, 1, 0, 1), c->setActive(1), p->setProcessing(1);

    std::vector<float> l(512), r(512);
    float top = 0;
    double turn = 0;
    auto blocks = [&](int n, int key, bool keep) {
        for (int b = 0; b < n; b++) {
            float *ch[2] = {l.data(), r.data()}, *ich[2];
            std::vector<float> il(512), ir(512);
            ich[0] = il.data(), ich[1] = ir.data();
            for (int i = 0; i < 512; i++) il[i] = ir[i] = (float)(.35 * std::sin(turn += 220 * 6.2832 / 48000) * (std::fmod(turn / 1382 * 4, 1.) < .5));
            Buffers in{2, 0, ich}, out{2, 0, ch};
            Notes notes;
            Event e{};
            if (b == 0 && key) e.type = 0, e.on = {0, (int16_t)key, 0, .85f, 0, -1}, notes.all.push_back(e);
            if (b == n - 1 && key && !keep) e = {}, e.type = 1, e.off = {0, (int16_t)key, 0, -1, 0}, notes.all.push_back(e);
            Context x{};
            static double beat = 0;
            x.state = 2 | 1 << 9 | 1 << 10, x.rate = 48000, x.tempo = 124, x.beat = beat, beat += 512 / 48000. * 124 / 60;
            Data d{};
            d.n = 512, d.ins = effect, d.outs = 1, d.in = &in, d.out = &out, d.eventsIn = &notes, d.context = &x;
            check(p->process(d) == OK, "process");
            for (int i = 0; i < 512; i++) top = std::max(top, std::fabs(l[i]));
        }
    };
    blocks(40, effect ? 0 : 60, false);
    check(top > .01f && top < 2, "it makes a sound");

    Bytes was, now;
    int many = k->getParameterCount();
    check(many > 5, "knobs");
    ParamInfo pi;
    for (int i = 0; i < many; i++) check(k->getParameterInfo(i, pi) == OK && pi.title[0], "a knob's name");
    k->setParamNormalized(2, .77);
    check(c->getState(&was) == OK && was.d.size() > 40, "it saves");
    k->setParamNormalized(2, .1), was.at = 0;
    check(c->setState(&was) == OK && std::fabs(k->getParamNormalized(2) - .77) < .35, "it restores");
    check(c->getState(&now) == OK && now.d == was.d, "saved twice, the same");

    if (argc > 2) {
        View* v = k->createView("editor");
        check(v != nullptr, "a window");
        WNDCLASSA wc{0, DefWindowProcA, 0, 0, GetModuleHandleA(nullptr), nullptr, nullptr, nullptr, nullptr, "try"};
        RegisterClassA(&wc);
        Rect rc;
        v->getSize(&rc);
        HWND top_ = CreateWindowExA(WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE, "try", "", WS_POPUP, -6000, 0, rc.right, rc.bottom, nullptr, nullptr, wc.hInstance, nullptr);
        ShowWindow(top_, SW_SHOWNOACTIVATE);
        LARGE_INTEGER f, a, b;
        QueryPerformanceFrequency(&f), QueryPerformanceCounter(&a);
        check(v->attached(top_, "HWND") == OK, "the window opens");
        QueryPerformanceCounter(&b);
        printf("opens in %.0f ms, ", (b.QuadPart - a.QuadPart) * 1000. / f.QuadPart);
        HWND inside = GetWindow(top_, GW_CHILD);
        auto wait = [&](int ms) {
            ULONGLONG end = GetTickCount64() + ms;
            MSG m;
            while (GetTickCount64() < end) {
                while (PeekMessageA(&m, nullptr, 0, 0, PM_REMOVE)) DispatchMessageA(&m);
                blocks(1, 0, true), Sleep(8);
            }
        };
        if (!effect) blocks(1, 60, true), blocks(1, 64, true), blocks(1, 67, true);
        wait(700);
        for (int i = 3; i < argc; i++) {
            int x = 0, y = 0;
            if (sscanf(argv[i], "%d,%d", &x, &y) != 2) continue;
            for (UINT m : {WM_MOUSEMOVE, WM_LBUTTONDOWN, WM_LBUTTONUP}) SendMessageA(inside, m, 0, MAKELPARAM(x, y));
            wait(600);
        }
        if (argc > 3) {  // after the clicks: what plays now saves, comes back, and sounds
            Bytes after, again;
            check(c->getState(&after) == OK, "it saves after the clicks");
            std::string head(after.d.begin(), after.d.end());
            printf("now: %.*s, ", (int)std::min<size_t>(head.find('\n'), 40), head.c_str());
            after.at = 0;
            check(c->setState(&after) == OK && c->getState(&again) == OK && again.d == after.d, "and comes back the same");
            top = 0, blocks(20, 36, false);
            check(top > .01f && top < 2, "what plays inside makes a sound");
        }
        FILETIME x0, x1, k0, u0, k1, u1;
        GetProcessTimes(GetCurrentProcess(), &x0, &x1, &k0, &u0);
        QueryPerformanceCounter(&a);
        for (int i = 0; i < 60; i++) SendMessageA(inside, WM_TIMER, 1, 0);
        QueryPerformanceCounter(&b);
        printf("%.2f ms a picture\n", (b.QuadPart - a.QuadPart) * 1000. / f.QuadPart / 60);
        picture(inside, rc.right, rc.bottom, argv[2]);
        Rect big{0, 0, rc.right * 5 / 4, rc.bottom * 5 / 4};
        check(v->onSize(&big) == OK, "it grows");
        wait(60);
        check(v->removed() == OK, "the window closes");
        v->release(), DestroyWindow(top_);
    }
    p->setProcessing(0), c->setActive(0), c->terminate();
    p->release(), k->release();
    check(c->release() == 0, "nothing is left behind");
    ((bool (*)())GetProcAddress(lib, "ExitDll"))();
    printf("%s: %s\n", info.name, wrong ? "PROBLEMS" : "ok");
    return wrong != 0;
}
