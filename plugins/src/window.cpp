// The window of a plugin: its moving picture (scenes.txt, on the graphics card) with the knobs,
// presets and keys drawn over it. Everything is laid out for 960 x 600 and scaled to fit.
#include "window.h"
#include <windowsx.h>
#include <d2d1.h>
#include <d3d11.h>
#include <d3dcompiler.h>
#include <dwrite.h>
#include <dxgi1_2.h>
#include <algorithm>
#include <cmath>
#include <map>

using namespace vst;

namespace {
constexpr float W = 960, H = 600;

template <class T> struct Com {  // lets go by itself
    T* p = nullptr;
    Com() = default;
    Com(const Com&) = delete;
    Com& operator=(const Com&) = delete;
    ~Com() { drop(); }
    void drop() { if (p) p->Release(), p = nullptr; }
    T** operator&() { return drop(), &p; }
    T* operator->() const { return p; }
    operator T*() const { return p; }
};

const char* HEAD = R"(
cbuffer Now : register(b0) { float4 size; float4 now; float4 tint[3]; float4 knobs[3]; float4 extras[2]; };
Texture1D wave : register(t0); SamplerState soft : register(s0);
#define vec2 float2
#define vec3 float3
#define mix lerp
#define fract frac
#define line glowing
#define V3(x) float3(x, x, x)
static float T, L, B; static float3 C1, C2, C3;
float mod(float a, float b) { return a - b * floor(a / b); }
float M(int i) { return knobs[(uint)i / 4][(uint)i % 4]; }
float X(int i) { return extras[(uint)i / 4][(uint)i % 4]; }
float W(float x) { return wave.SampleLevel(soft, saturate(x), 0).r; }
float R(float x) { return W(1 - abs(2 * x - 1)); }
)";
const char* FOOT = R"(
float4 corner(uint i : SV_VertexID) : SV_Position { return float4(i == 2 ? 3 : -1, i == 1 ? 3 : -1, 0, 1); }
float4 draw(float4 at : SV_Position) : SV_Target {
  T = now.x; L = now.y; B = now.z; C1 = tint[0].rgb; C2 = tint[1].rgb; C3 = tint[2].rgb;
  float s = size.z; float2 p = float2(at.x - size.x * 0.5, 250 * s - at.y) / (215 * s);
  float3 o = scene(p); o = 1 - exp(-o * 1.35);
  o *= lerp(1, 0.90 + 0.10 * sin(at.y * 2.094 / max(1, s)), 0.8);
  o *= lerp(1, now.w, smoothstep(330 * s, 470 * s, at.y)); o *= smoothstep(-10 * s, 150 * s, at.y) * 0.5 + 0.5;
  return float4(pow(saturate(o), 1.05), 1);
}
)";

struct Block { float size[4], now[4], tint[3][4], knobs[3][4], extras[2][4]; };
struct Color { float r = 1, g = 1, b = 1; };

ID3DBlob* compiled(int scene, const char* entry, const char* target) {  // once per scene, not per window
    static std::map<std::string, ID3DBlob*> kept;
    std::string key = std::to_string(scene) + entry;
    if (auto it = kept.find(key); it != kept.end()) return it->second;
    size_t size;
    const char* text = resource(3, size);
    std::string all = "#define SCENE " + std::to_string(scene) + "\n" + HEAD + std::string(text, size) + FOOT, said;
    ID3DBlob *code = nullptr, *bad = nullptr;
    if (FAILED(D3DCompile(all.c_str(), all.size(), "scene", nullptr, nullptr, entry, target, D3DCOMPILE_OPTIMIZATION_LEVEL2, 0, &code, &bad)) && bad) OutputDebugStringA((const char*)bad->GetBufferPointer()), fprintf(stderr, "%s", (const char*)bad->GetBufferPointer());
    if (bad) bad->Release();
    return kept[key] = code;
}

enum What { NOTHING, KNOB, SWITCH, NEXT, PREV, OPEN, SHUT, GROUP, PRESET, PAGE, KEYS, STEPS, GRIP, RECORD, PANEL };
struct Spot { float x, y, w, h; int what, arg; };

struct Window final : View {
    std::atomic<uint32_t> refs{1};
    Panel& panel;
    Engine& e;
    const Def& def;
    const std::vector<Param>& knobs;
    Frame* frame = nullptr;
    HWND hwnd = nullptr;
    Rect rect{};
    Color tint[3];

    Com<ID3D11Device> dev;
    Com<ID3D11DeviceContext> ctx;
    Com<IDXGISwapChain1> chain;
    Com<ID3D11RenderTargetView> target;
    Com<ID3D11VertexShader> vs;
    Com<ID3D11PixelShader> ps;
    Com<ID3D11Buffer> block;
    Com<ID3D11Texture1D> wave;
    Com<ID3D11ShaderResourceView> wave_view;
    Com<ID3D11SamplerState> soft;
    Com<ID2D1Factory> d2;
    Com<ID2D1RenderTarget> g;
    Com<ID2D1SolidColorBrush> ink;
    Com<ID2D1StrokeStyle> round;
    Com<IDWriteFactory> write;
    std::map<int, IDWriteTextFormat*> fonts;

    std::vector<Spot> spots;
    std::vector<float> shown, hot;  // each knob as drawn, on its way to where it is
    std::vector<std::string> groups;
    float mx = -1, my = -1, scale = 1, loud = 0, browse = 0, flash = 0, lit[128]{}, scroll = 0, scroll_to = 0, deep = 0, deep_to = 0, open_fade = 0, name_in = 1;
    double start = 0, last = 0;
    bool browsing = false, sound = false, tracking = false;
    int group = 0, held = -1, held_what = 0, held_key = -1, lane = -1, ticks = 0, was_preset = -1;
    float held_y = 0, held_v = 0, held_x = 0;
    Rect held_rect{};

    explicit Window(Panel& p) : panel(p), e(p.sound()), def(e.def), knobs(*e.def.params), shown(e.count), hot(e.count) {
        panel.hold();
        float k = GetDpiForSystem() / 96.f;
        rect = {0, 0, (int)(W * k), (int)(H * k)};
        unsigned c[3] = {0xffffff, 0xffffff, 0xffffff};
        sscanf(def.look.c_str(), "%x %x %x", &c[0], &c[1], &c[2]);
        for (int i = 0; i < 3; i++) tint[i] = {(c[i] >> 16) / 255.f, (c[i] >> 8 & 255) / 255.f, (c[i] & 255) / 255.f};
        for (const Preset& s : def.presets) if (std::find(groups.begin(), groups.end(), s.group) == groups.end()) groups.push_back(s.group);
        for (int i = 0; i < e.count; i++) shown[i] = e.knob(i);
        start = clock();
    }
    ~Window() {
        removed();
        for (auto& f : fonts) if (f.second) f.second->Release();
        panel.let_go();
    }
    static double clock() {
        LARGE_INTEGER t, f;
        QueryPerformanceCounter(&t), QueryPerformanceFrequency(&f);
        return (double)t.QuadPart / f.QuadPart;
    }

    // ── what the host asks ──
    Result __stdcall queryInterface(const char* iid, void** obj) override {
        bool yes = View::iid.is(iid) || Unknown::iid.is(iid);
        *obj = yes ? this : nullptr;
        return yes ? (addRef(), OK) : NONE;
    }
    uint32_t __stdcall addRef() override { return ++refs; }
    uint32_t __stdcall release() override {
        uint32_t n = --refs;
        if (!n) delete this;
        return n;
    }
    Result __stdcall isPlatformTypeSupported(const char* t) override { return strcmp(t, "HWND") ? NO : OK; }
    Result __stdcall attached(void* parent, const char* t) override {
        if (hwnd || isPlatformTypeSupported(t) != OK) return NO;
        static bool once = [] {
            WNDCLASSEXW c{sizeof c};
            c.style = CS_DBLCLKS, c.lpfnWndProc = proc, c.hInstance = module(), c.hCursor = LoadCursor(nullptr, IDC_ARROW), c.lpszClassName = L"FruityLangPlugin";
            return RegisterClassExW(&c) != 0;
        }();
        (void)once;
        hwnd = CreateWindowExW(0, L"FruityLangPlugin", L"", WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS, 0, 0, rect.right - rect.left, rect.bottom - rect.top, (HWND)parent, nullptr, module(), this);
        if (!hwnd) return NO;
        ready();
        SetTimer(hwnd, 1, 10, nullptr);
        return OK;
    }
    Result __stdcall removed() override {
        if (hwnd) {
            KillTimer(hwnd, 1), SetWindowLongPtrW(hwnd, GWLP_USERDATA, 0);
            DestroyWindow(hwnd), hwnd = nullptr;
        }
        ink.drop(), g.drop(), target.drop(), chain.drop();
        return OK;
    }
    Result __stdcall onWheel(float) override { return NO; }
    Result __stdcall onKeyDown(char16_t, int16_t, int16_t) override { return NO; }  // FL's own keys keep working
    Result __stdcall onKeyUp(char16_t, int16_t, int16_t) override { return NO; }
    Result __stdcall getSize(Rect* r) override { return *r = rect, OK; }
    Result __stdcall onSize(Rect* r) override {
        rect = *r;
        if (hwnd) SetWindowPos(hwnd, nullptr, 0, 0, r->right - r->left, r->bottom - r->top, SWP_NOZORDER | SWP_NOACTIVATE), resize();
        return OK;
    }
    Result __stdcall onFocus(uint8_t) override { return OK; }
    Result __stdcall setFrame(Frame* f) override { return frame = f, OK; }
    Result __stdcall canResize() override { return OK; }
    Result __stdcall checkSizeConstraint(Rect* r) override {
        float w = std::clamp((float)(r->right - r->left), W * .7f, W * 2.2f);
        r->right = r->left + (int)w, r->bottom = r->top + (int)(w * H / W);
        return OK;
    }

    // ── the graphics card ──
    void ready() {
        D3D_DRIVER_TYPE kinds[] = {D3D_DRIVER_TYPE_HARDWARE, D3D_DRIVER_TYPE_WARP};
        for (auto k : kinds) if (!dev && SUCCEEDED(D3D11CreateDevice(nullptr, k, nullptr, D3D11_CREATE_DEVICE_BGRA_SUPPORT, nullptr, 0, D3D11_SDK_VERSION, &dev, nullptr, &ctx))) break;
        if (!dev) return;
        Com<IDXGIDevice> dx;
        Com<IDXGIAdapter> card;
        Com<IDXGIFactory2> maker;
        dev->QueryInterface(IID_PPV_ARGS(&dx)), dx->GetAdapter(&card), card->GetParent(IID_PPV_ARGS(&maker));
        DXGI_SWAP_CHAIN_DESC1 d{};
        d.Format = DXGI_FORMAT_B8G8R8A8_UNORM, d.SampleDesc.Count = 1, d.BufferUsage = DXGI_USAGE_RENDER_TARGET_OUTPUT, d.BufferCount = 2, d.SwapEffect = DXGI_SWAP_EFFECT_FLIP_DISCARD, d.Scaling = DXGI_SCALING_STRETCH;
        if (!maker || FAILED(maker->CreateSwapChainForHwnd(dev, hwnd, &d, nullptr, nullptr, &chain))) {
            d.SwapEffect = DXGI_SWAP_EFFECT_DISCARD, d.BufferCount = 1;
            if (!maker || FAILED(maker->CreateSwapChainForHwnd(dev, hwnd, &d, nullptr, nullptr, &chain))) return;
        }
        maker->MakeWindowAssociation(hwnd, DXGI_MWA_NO_ALT_ENTER);
        if (ID3DBlob* v = compiled(def.index, "corner", "vs_4_0")) dev->CreateVertexShader(v->GetBufferPointer(), v->GetBufferSize(), nullptr, &vs);
        if (ID3DBlob* v = compiled(def.index, "draw", "ps_4_0")) dev->CreatePixelShader(v->GetBufferPointer(), v->GetBufferSize(), nullptr, &ps);
        D3D11_BUFFER_DESC b{sizeof(Block), D3D11_USAGE_DEFAULT, D3D11_BIND_CONSTANT_BUFFER};
        dev->CreateBuffer(&b, nullptr, &block);
        D3D11_TEXTURE1D_DESC t{256, 1, 1, DXGI_FORMAT_R16_FLOAT, D3D11_USAGE_DEFAULT, D3D11_BIND_SHADER_RESOURCE};
        dev->CreateTexture1D(&t, nullptr, &wave), dev->CreateShaderResourceView(wave, nullptr, &wave_view);
        D3D11_SAMPLER_DESC s{D3D11_FILTER_MIN_MAG_MIP_LINEAR, D3D11_TEXTURE_ADDRESS_CLAMP, D3D11_TEXTURE_ADDRESS_CLAMP, D3D11_TEXTURE_ADDRESS_CLAMP};
        s.ComparisonFunc = D3D11_COMPARISON_NEVER, s.MaxLOD = D3D11_FLOAT32_MAX;
        dev->CreateSamplerState(&s, &soft);
        D2D1CreateFactory(D2D1_FACTORY_TYPE_SINGLE_THREADED, __uuidof(ID2D1Factory), nullptr, (void**)&d2);
        D2D1_STROKE_STYLE_PROPERTIES st{D2D1_CAP_STYLE_ROUND, D2D1_CAP_STYLE_ROUND, D2D1_CAP_STYLE_ROUND, D2D1_LINE_JOIN_ROUND, 10, D2D1_DASH_STYLE_SOLID, 0};
        if (d2) d2->CreateStrokeStyle(st, nullptr, 0, &round);
        DWriteCreateFactory(DWRITE_FACTORY_TYPE_SHARED, __uuidof(IDWriteFactory), (::IUnknown**)&write);
        resize();
    }
    void resize() {
        if (!chain || !d2) return;
        ink.drop(), g.drop(), target.drop(), ctx->ClearState();
        chain->ResizeBuffers(0, 0, 0, DXGI_FORMAT_UNKNOWN, 0);
        Com<ID3D11Texture2D> back;
        Com<IDXGISurface> face;
        if (FAILED(chain->GetBuffer(0, IID_PPV_ARGS(&back)))) return;
        dev->CreateRenderTargetView(back, nullptr, &target);
        back->QueryInterface(IID_PPV_ARGS(&face));
        D2D1_RENDER_TARGET_PROPERTIES p{D2D1_RENDER_TARGET_TYPE_DEFAULT, {DXGI_FORMAT_UNKNOWN, D2D1_ALPHA_MODE_IGNORE}, 96, 96};
        if (SUCCEEDED(d2->CreateDxgiSurfaceRenderTarget(face, p, &g))) g->CreateSolidColorBrush(D2D1::ColorF(1, 1, 1), &ink), g->SetTextAntialiasMode(D2D1_TEXT_ANTIALIAS_MODE_GRAYSCALE);
        scale = (rect.right - rect.left) / W;
    }
    void lost() {  // the driver was updated or the card went away: begin again
        ink.drop(), g.drop(), target.drop(), chain.drop(), vs.drop(), ps.drop(), block.drop(), wave.drop(), wave_view.drop(), soft.drop(), round.drop(), d2.drop(), ctx.drop(), dev.drop();
        ready();
    }

    // ── drawing ──
    IDWriteTextFormat* font(float size, int weight, int align) {
        int key = (int)(size * 2) * 100 + weight / 100 * 10 + align;
        auto& f = fonts[key];
        if (!f && write) {
            write->CreateTextFormat(L"Bahnschrift", nullptr, (DWRITE_FONT_WEIGHT)weight, DWRITE_FONT_STYLE_NORMAL, DWRITE_FONT_STRETCH_NORMAL, size, L"en", &f);
            if (f) {
                f->SetTextAlignment((DWRITE_TEXT_ALIGNMENT)align), f->SetParagraphAlignment(DWRITE_PARAGRAPH_ALIGNMENT_CENTER), f->SetWordWrapping(DWRITE_WORD_WRAPPING_NO_WRAP);
                DWRITE_TRIMMING cut{DWRITE_TRIMMING_GRANULARITY_CHARACTER, 0, 0};
                f->SetTrimming(&cut, nullptr);
            }
        }
        return f;
    }
    ID2D1SolidColorBrush* pen(Color c, float a) { return ink->SetColor(D2D1::ColorF(c.r, c.g, c.b, a)), ink.p; }
    void text(const std::string& s, float x, float y, float w, float h, float size, Color c, float a = 1, int align = 0, int weight = 400) {
        wchar_t to[160];
        int n = MultiByteToWideChar(CP_UTF8, 0, s.c_str(), (int)s.size(), to, 160);
        if (auto* f = font(size, weight, align)) g->DrawText(to, n, f, D2D1::RectF(x, y, x + w, y + h), pen(c, a), D2D1_DRAW_TEXT_OPTIONS_CLIP);
    }
    void pill(float x, float y, float w, float h, Color c, float a, float r = -1) { g->FillRoundedRectangle({D2D1::RectF(x, y, x + w, y + h), r < 0 ? h / 2 : r, r < 0 ? h / 2 : r}, pen(c, a)); }
    void edge(float x, float y, float w, float h, Color c, float a, float r, float t = 1) { g->DrawRoundedRectangle({D2D1::RectF(x, y, x + w, y + h), r, r}, pen(c, a), t); }
    void arc(float x, float y, float r, float from, float to, float t, Color c, float a) {
        if (std::fabs(to - from) < .004f) return;
        Com<ID2D1PathGeometry> path;
        Com<ID2D1GeometrySink> s;
        d2->CreatePathGeometry(&path), path->Open(&s);
        auto at = [&](float k) { float v = (k * 270 - 225) * 3.14159265f / 180; return D2D1::Point2F(x + std::cos(v) * r, y + std::sin(v) * r); };
        s->BeginFigure(at(from), D2D1_FIGURE_BEGIN_HOLLOW);
        s->AddArc({at(to), {r, r}, 0, to > from ? D2D1_SWEEP_DIRECTION_CLOCKWISE : D2D1_SWEEP_DIRECTION_COUNTER_CLOCKWISE, std::fabs(to - from) * 270 > 180 ? D2D1_ARC_SIZE_LARGE : D2D1_ARC_SIZE_SMALL});
        s->EndFigure(D2D1_FIGURE_END_OPEN), s->Close();
        g->DrawGeometry(path, pen(c, a), t, round);
    }
    bool over(float x, float y, float w, float h) const { return mx >= x && my >= y && mx < x + w && my < y + h; }
    bool spot(float x, float y, float w, float h, int what, int arg = 0) { return spots.push_back({x, y, w, h, what, arg}), over(x, y, w, h) && (held < 0 && held_what == 0); }

    std::string name_of(int i) const { return !def.effect() && i >= K::m1 && i < K::m1 + (int)def.macros.size() ? def.macros[i - K::m1].name : knobs[i].name; }
    void knob(int i, float x, float y, float r, float fade = 1, bool names = true) {
        const Param& k = knobs[i];
        float w = r * 2 + 18, v = shown[i], &h = hot[i];
        if (k.kind == LIST && k.count == 2) {  // on or off
            bool on = e.knob(i) > .5f, near_ = spot(x - w / 2, y - r, w, r * 2 + 24, SWITCH, i);
            h += ((near_ || on ? 1.f : 0.f) - h) * .22f;
            float sw = std::min(46.f, r * 1.7f), sh = sw * .56f;
            pill(x - sw / 2, y - sh / 2, sw, sh, on ? tint[0] : Color{1, 1, 1}, (on ? .9f : .13f) * fade);
            g->FillEllipse({{x - sw / 2 + sh / 2 + (sw - sh) * v, y}, sh * .34f, sh * .34f}, pen(on ? Color{0, 0, 0} : Color{1, 1, 1}, fade));
            if (names) text(name_of(i), x - 60, y + r + 3, 120, 16, r > 26 ? 13.f : 11.5f, {1, 1, 1}, (.62f + .38f * h) * fade, 2);
            return;
        }
        bool near_ = spot(x - w / 2, y - r - 6, w, r * 2 + 30, KNOB, i) || (held == i && held_what == KNOB);
        h += ((near_ ? 1.f : 0.f) - h) * .2f;
        bool both = k.kind != LIST && k.lo < 0 && k.lo == -k.hi;
        g->FillEllipse({{x, y}, r - 7, r - 7}, pen({0, 0, 0}, .62f * fade));
        arc(x, y, r, 0, 1, 3, {1, 1, 1}, .13f * fade);
        for (float glow : {9.f, 3.2f}) arc(x, y, r, both ? .5f : 0, v, glow, tint[0], (glow > 5 ? .10f + .22f * h : .95f) * fade);
        float a = (v * 270 - 225) * 3.14159265f / 180, c = std::cos(a), s = std::sin(a);
        g->DrawLine({x + c * (r - 17 - h * 3), y + s * (r - 17 - h * 3)}, {x + c * (r - 9), y + s * (r - 9)}, pen({1, 1, 1}, fade), 2.6f, round);
        std::string t = k.text(e.knob(i));
        if (r > 26 || h > .02f) text(t, x - 40, y - 9, 80, 18, r > 26 ? 12.5f : 11, {1, 1, 1}, (r > 26 ? .35f + .65f * h : h) * fade, 2);
        if (names) text(name_of(i), x - 60, y + r + 3, 120, 16, r > 26 ? 13.f : 11.5f, {1, 1, 1}, (.62f + .38f * h) * fade, 2);
    }

    void header() {
        text(def.name, 30, 18, 420, 40, 31, {1, 1, 1}, 1, 0, 600);
        text(def.line, 31, 55, 430, 18, 13, {1, 1, 1}, .6f);
        float x = 590, y = 24, w = 340, h = 42;
        int n = std::clamp(e.preset.load(), 0, (int)def.presets.size() - 1);
        if (n != was_preset) name_in = was_preset < 0 ? 1.f : 0.f, was_preset = n;
        name_in += (1 - name_in) * .16f;
        bool near_ = over(x, y, w, h);
        pill(x, y, w, h, {0, 0, 0}, .66f), edge(x + .5f, y + .5f, w - 1, h - 1, tint[0], near_ ? .75f : .32f, h / 2);
        spot(x + 40, y, w - 80, h, OPEN);
        if (n >= 0 && n < (int)def.presets.size()) {
            text(def.presets[n].name, x + 44, y + 4 + (1 - name_in) * 12, w - 88, 20, 15, {1, 1, 1}, name_in, 2, 600);
            text(def.presets[n].group, x + 44, y + 22, w - 88, 15, 11.5f, tint[0], .85f * name_in, 2);
        }
        for (int d : {0, 1}) {
            float ax = d ? x + w - 24 : x + 24, s = d ? 1.f : -1.f, k = spot(d ? x + w - 44 : x, y, 44, h, d ? NEXT : PREV) ? 1.f : .6f;
            g->DrawLine({ax - s * 3, y + h / 2 - 6}, {ax + s * 3, y + h / 2}, pen({1, 1, 1}, k), 2, round), g->DrawLine({ax + s * 3, y + h / 2}, {ax - s * 3, y + h / 2 + 6}, pen({1, 1, 1}, k), 2, round);
        }
        if (def.effect()) return;
        for (int i : {0, 1}) {
            float px = 440 + i * 68.f;
            bool on = sound == (i == 1), hit = spot(px, 30, 64, 30, PAGE, i);
            if (on) pill(px, 30, 64, 30, tint[0], .95f);
            else if (hit) pill(px, 30, 64, 30, {1, 1, 1}, .12f);
            text(i ? "Sound" : "Play", px, 30, 64, 30, 13.5f, on ? Color{0, 0, 0} : Color{1, 1, 1}, on ? 1.f : .75f, 2, on ? 600 : 400);
        }
    }
    void keys() {
        const float x = 30, y = 536, w = 900, h = 46, one = w / 35;
        static const int whites[] = {0, 2, 4, 5, 7, 9, 11};
        spots.push_back({x, y, w, h, KEYS, 0});
        for (int i = 0; i < 128; i++) lit[i] += ((e.lit[i] ? 1.f : 0.f) - lit[i]) * (e.lit[i] ? .6f : .14f);
        for (int i = 0; i < 35; i++) {
            int key = 36 + i / 7 * 12 + whites[i % 7];
            pill(x + i * one + 1, y, one - 2, h, {1, 1, 1}, .13f, 4);
            if (lit[key] > .01f) pill(x + i * one + 1, y, one - 2, h, tint[0], lit[key], 4);
        }
        for (int i = 0; i < 35; i++) {
            if (i % 7 == 2 || i % 7 == 6) continue;
            int key = 37 + i / 7 * 12 + whites[i % 7];
            float bx = x + (i + 1) * one - one * .3f;
            pill(bx, y - 1, one * .6f, h * .6f, {.02f, .02f, .02f}, 1, 3), edge(bx, y - 1, one * .6f, h * .6f, {1, 1, 1}, .2f, 3);
            if (lit[key] > .01f) pill(bx, y - 1, one * .6f, h * .6f, tint[1], lit[key], 3);
        }
    }
    int key_at(float x, float y) const {
        const float one = 900 / 35.f;
        static const int whites[] = {0, 2, 4, 5, 7, 9, 11};
        float k = std::clamp((x - 30) / one, 0.f, 34.99f);
        int i = (int)k;
        if (y < 536 + 46 * .6f) {
            int b = k - i > .7f ? i : k - i < .3f ? i - 1 : -1;
            if (b >= 0 && b % 7 != 2 && b % 7 != 6) return 37 + b / 7 * 12 + whites[b % 7];
        }
        return 36 + i / 7 * 12 + whites[i % 7];
    }

    void play_page(float fade) {
        std::vector<int> all;
        int to = def.effect() ? def.role == Def::TIMEPEEL ? 10 : e.count : K::m1 + (int)def.macros.size();
        for (int i = 1; i < to; i++) if (def.role != Def::TAKEONE || i > 1) all.push_back(i);
        int n = (int)all.size();
        float y = def.effect() ? 524.f : 462.f, r = n > 10 ? 25.f : n > 9 ? 28.f : 32.f, gap = 900.f / n;
        if (def.role == Def::TIMEPEEL) steps(fade);
        for (int i = 0; i < n; i++) knob(all[i], 30 + gap * (i + .5f), y, r, fade);
        if (def.role == Def::TAKEONE) {
            float on = e.extra[0], secs = e.extra[1];
            char t[32];
            snprintf(t, sizeof t, on > .5f ? "%d:%02d.%d" : "Record", (int)secs / 60, (int)secs % 60, (int)(secs * 10) % 10);
            spot(480 - 74, 250 - 74, 148, 148, RECORD);
            text(t, 380, 236, 200, 30, on > .5f ? 27.f : 23.f, {1, 1, 1}, fade, 2, 600);
            snprintf(t, sizeof t, e.extra[2] >= 1 ? "%d saved" : "", (int)e.extra[2]);
            text(t, 380, 266, 200, 18, 12, {1, 1, 1}, .7f * fade, 2);
        }
    }
    static constexpr float SX = 92, SW = 838, SY[3] = {262, 338, 402}, SH[3] = {68, 56, 48};
    void steps(float fade) {  // Timepeel's three rows of 32
        static const char* names[] = {"Back", "Speed", "Volume"};
        int first = def.find("t1"), now = (int)(e.extra[0] * 32);
        for (int l = 0; l < 3; l++) {
            pill(SX - 4, SY[l] - 3, SW + 8, SH[l] + 6, {0, 0, 0}, .6f * fade, 8);
            text(names[l], 28, SY[l], 60, SH[l], 13, {1, 1, 1}, .75f * fade);
            spots.push_back({SX, SY[l], SW, SH[l], STEPS, l});
            float one = SW / 32;
            for (int i = 0; i < 32; i++) {
                float v = shown[first + l * 32 + i], x = SX + i * one + 1.5f, w = one - 3, h = SH[l], top, tall;
                pill(x, SY[l], w, h, {1, 1, 1}, (i % 4 == 0 ? .09f : .05f) * fade, 3);
                if (l == 1) top = SY[l] + h * (1 - std::max(v, .5f)), tall = std::max(2.f, std::fabs(v - .5f) * h);
                else tall = std::max(2.f, v * h), top = SY[l] + h - tall;
                pill(x, top, w, tall, tint[l == 0 ? 0 : l == 1 ? 2 : 1], (i == now ? 1.f : .62f) * fade, 3);
                if (i == now) edge(x, SY[l], w, h, {1, 1, 1}, .8f * fade, 3);
            }
        }
    }
    void sound_page(float fade) {  // every knob the engine has, in the order the sound goes through them
        struct Part { const char* name; int from, to; };
        static const Part parts[] = {{"Oscillator A", K::a_wave, K::a_wide}, {"Oscillator B", K::b_wave, K::fm}, {"Sub and noise", K::sub, K::noise_tone}, {"Body", K::body, K::body_decay}, {"Filter", K::f_type, K::f_vel},
            {"Volume over time", K::e_a, K::e_r}, {"Filter over time", K::g_a, K::g_r}, {"Pitch and touch", K::p_amt, K::vel}, {"LFO", K::l_rate, K::l_fade}, {"Vibrato", K::vib, K::vib_rate}, {"Voices", K::mode, K::chord},
            {"Arp and drums", K::arp, K::kit}, {"Dirt", K::drive_type, K::dust}, {"Tone", K::low, K::locut}, {"Chorus and echo", K::chorus, K::d_tone}, {"Reverb", K::rev, K::shimmer}, {"Output", K::pump, K::volume}};
        pill(24, 92, 912, 428, {0, 0, 0}, .74f * fade, 22);
        g->PushAxisAlignedClip(D2D1::RectF(24, 96, 936, 516), D2D1_ANTIALIAS_MODE_ALIASED);
        deep += (deep_to - deep) * .22f;
        float x = 44, y = 112 - deep, widest = 0;
        const float cell = 73, tall = 104;
        for (const Part& p : parts) {
            int n = p.to - p.from + 1;
            if (x > 44 && x + n * cell > 924) x = 44, y += tall;
            if (y > -tall && y < 520) {
                text(p.name, x + 6, y, 240, 16, 12.5f, tint[0], fade, 0, 600);
                for (int i = 0; i < n; i++) {
                    float cx = x + cell * (i + .5f), cy = y + 46;
                    if (cy > 70 && cy < 540) knob(p.from + i, cx, cy, 21, fade);
                }
            }
            x += n * cell + 14, widest = y + deep + tall;
        }
        deep_to = std::clamp(deep_to, 0.f, std::max(0.f, widest - 505));
        g->PopAxisAlignedClip();
        float room = widest - 505;
        if (room > 4) pill(927, 104 + 340 * deep / room, 3, 64, tint[0], .7f * fade);
    }
    void browser() {
        float a = browse;
        spots.push_back({0, 0, W, H, SHUT, 0});
        g->FillRectangle(D2D1::RectF(0, 0, W, H), pen({0, 0, 0}, .72f * a));
        float up = (1 - a) * 26;
        pill(24, 84 + up, 912, 492, {.03f, .03f, .035f}, .96f * a, 26), edge(24.5f, 84.5f + up, 911, 491, tint[0], .35f * a, 26);
        spots.push_back({24, 84, 912, 492, PANEL, 0});
        for (size_t i = 0; i < groups.size(); i++) {
            float y = 104 + up + i * std::min(34.f, 452.f / groups.size()), h = std::min(31.f, 450.f / groups.size() - 2);
            bool on = (int)i == group, hit = spot(42, y, 168, h, GROUP, (int)i);
            if (on) pill(42, y, 168, h, tint[0], .95f * a);
            else if (hit) pill(42, y, 168, h, {1, 1, 1}, .1f * a);
            text(groups[i], 58, y, 150, h, 14, on ? Color{0, 0, 0} : Color{1, 1, 1}, (on ? 1.f : .78f) * a, 0, on ? 600 : 400);
        }
        scroll += (scroll_to - scroll) * .22f;
        g->PushAxisAlignedClip(D2D1::RectF(224, 98 + up, 930, 566 + up), D2D1_ANTIALIAS_MODE_ALIASED);
        int n = 0, now = e.preset;
        for (size_t i = 0; i < def.presets.size(); i++) {
            if (def.presets[i].group != groups[group]) continue;
            float in = std::clamp(a * 2.2f - n * .05f, 0.f, 1.f), x = 232 + n % 3 * 230.f, y = 104 + up + n / 3 * 46.f - scroll + (1 - in) * 14;
            bool on = (int)i == now, seen = y > 60 && y < 570, hit = seen && spot(x, y, 222, 40, PRESET, (int)i);
            if (seen) {
                pill(x, y, 222, 40, on ? tint[0] : Color{1, 1, 1}, (on ? .22f : hit ? .13f : .05f) * in, 13);
                if (on) edge(x + .5f, y + .5f, 221, 39, tint[0], .9f * in, 13);
                text(def.presets[i].name, x + 16, y, 196, 40, 14.5f, on ? tint[1] : Color{1, 1, 1}, (on || hit ? 1.f : .84f) * in);
            }
            n++;
        }
        scroll_to = std::clamp(scroll_to, 0.f, std::max(0.f, (n + 2) / 3 * 46.f - 456));
        g->PopAxisAlignedClip();
    }

    void draw() {
        if (!chain || !target || !g || !ps) return;
        double t = clock();
        float level = std::max(e.level[0].load(), e.level[1].load());
        loud += (std::min(1.f, level * 1.6f) - loud) * (level * 1.6f > loud ? .5f : .12f);
        for (int i = 0; i < e.count; i++) shown[i] += (e.knob(i) - shown[i]) * (held == i ? .7f : .24f);
        browse += ((browsing ? 1.f : 0.f) - browse) * .2f, open_fade += ((sound ? 1.f : 0.f) - open_fade) * .2f;

        float w = (float)(rect.right - rect.left), h = (float)(rect.bottom - rect.top);
        Block b{};
        b.size[0] = w, b.size[1] = h, b.size[2] = scale;
        b.now[0] = (float)std::fmod(t - start, 4096), b.now[1] = loud, b.now[2] = e.beat, b.now[3] = .16f;
        for (int i = 0; i < 3; i++) b.tint[i][0] = tint[i].r, b.tint[i][1] = tint[i].g, b.tint[i][2] = tint[i].b;
        for (int i = 0; i < 12 && i < e.count; i++) b.knobs[i / 4][i % 4] = shown[i];
        for (int i = 0; i < 8; i++) b.extras[i / 4][i % 4] = e.extra[i];
        ctx->UpdateSubresource(block, 0, nullptr, &b, 0, 0);
        uint16_t line[256];
        int at = e.scope_at, from = 0;  // begins where the wave crosses zero, so it stands still
        for (int i = 1; i < 500; i++) if (e.scope[(at + i) % Engine::SCOPE] <= 0 && e.scope[(at + i + 1) % Engine::SCOPE] > 0) { from = i; break; }
        for (int i = 0; i < 256; i++) line[i] = half(std::clamp(e.scope[(at + from + i * 2) % Engine::SCOPE].load(), -1.f, 1.f) * .8f);
        ctx->UpdateSubresource(wave, 0, nullptr, line, sizeof line, 0);
        D3D11_VIEWPORT vp{0, 0, w, h, 0, 1};
        ctx->OMSetRenderTargets(1, &target.p, nullptr), ctx->RSSetViewports(1, &vp);
        ctx->IASetPrimitiveTopology(D3D11_PRIMITIVE_TOPOLOGY_TRIANGLELIST);
        ctx->VSSetShader(vs, nullptr, 0), ctx->PSSetShader(ps, nullptr, 0), ctx->PSSetConstantBuffers(0, 1, &block.p);
        ctx->PSSetShaderResources(0, 1, &wave_view.p), ctx->PSSetSamplers(0, 1, &soft.p);
        ctx->Draw(3, 0);

        spots.clear();
        g->BeginDraw();
        g->SetTransform(D2D1::Matrix3x2F::Scale(scale, scale));
        header();
        if (open_fade < .98f && !sound) play_page(1 - open_fade);
        if (sound) sound_page(open_fade);
        if (!def.effect()) keys();
        spots.push_back({W - 22, H - 22, 22, 22, GRIP, 0});
        for (int i = 0; i < 3; i++) g->FillEllipse({{W - 7 - i * 5.f, H - 7}, 1.1f, 1.1f}, pen({1, 1, 1}, .4f)), g->FillEllipse({{W - 7, H - 7 - i * 5.f}, 1.1f, 1.1f}, pen({1, 1, 1}, .4f));
        if (browse > .01f) {
            if (!browsing) { auto keep = spots; browser(), spots = keep; }  // on its way out it no longer listens
            else browser(), header();
        }
        if (g->EndDraw() == D2DERR_RECREATE_TARGET) return lost();
        HRESULT r = chain->Present(0, 0);
        if (r == DXGI_ERROR_DEVICE_REMOVED || r == DXGI_ERROR_DEVICE_RESET) lost();
    }
    static uint16_t half(float v) {
        uint32_t x;
        memcpy(&x, &v, 4);
        int ex = (int)(x >> 23 & 255) - 112;
        return ex <= 0 ? 0 : (uint16_t)(x >> 16 & 0x8000 | ex << 10 | x >> 13 & 0x3FF);
    }

    // ── the mouse ──
    const Spot* hit() const {
        for (size_t i = spots.size(); i--;) if (over(spots[i].x, spots[i].y, spots[i].w, spots[i].h)) return &spots[i];
        return nullptr;
    }
    void set(int i, double v) { panel.grab(i), panel.turn(i, v), panel.drop(i); }
    void pick(int n) {
        int many = (int)def.presets.size();
        if (many > 1) set(0, (double)((n % many + many) % many) / (many - 1));
        group = (int)(std::find(groups.begin(), groups.end(), def.presets[(n % many + many) % many].group) - groups.begin());
    }
    double snapped(int i, double v) const {
        const Param& k = knobs[i];
        v = std::clamp(v, 0., 1.);
        return k.count > 1 ? std::round(v * (k.count - 1)) / (k.count - 1) : v;
    }
    void paint_step(bool back) {
        if (lane < 0) return;
        int i = std::clamp((int)((mx - SX) / (SW / 32)), 0, 31), knob = def.find("t1") + lane * 32 + i;
        double v = back ? knobs[knob].norm(knobs[knob].def) : 1 - (my - SY[lane]) / SH[lane];
        if (lane == 1 && std::fabs(v - .5) < .05) v = .5;
        v = snapped(knob, v);
        if (std::fabs(v - e.knob(knob)) > 1e-4) set(knob, v);
    }
    void down(bool twice) {
        const Spot* s = hit();
        if (!s) return;
        SetCapture(hwnd);
        int i = s->arg;
        held_x = mx, held_y = my;
        switch (s->what) {
            case KNOB:
                if (twice) return set(i, knobs[i].norm(i >= K::m1 && !def.effect() && i < K::m1 + (int)def.macros.size() ? def.macros[i - K::m1].def : knobs[i].def));
                held = i, held_what = KNOB, held_v = e.knob(i), panel.grab(i);
                break;
            case SWITCH: set(i, e.knob(i) > .5f ? 0 : 1); break;
            case NEXT: pick(e.preset + 1); break;
            case PREV: pick(e.preset - 1); break;
            case OPEN: browsing = !browsing, scroll = scroll_to = 0; if (browsing) group = (int)(std::find(groups.begin(), groups.end(), def.presets[e.preset].group) - groups.begin()); break;
            case SHUT: browsing = false; break;
            case GROUP: group = i, scroll = scroll_to = 0, browse = .45f; break;
            case PRESET: pick(i); if (twice) browsing = false; break;
            case PAGE: sound = i == 1; break;
            case KEYS: held_what = KEYS, held_key = key_at(mx, my), panel.play(held_key, .85f); break;
            case STEPS: held_what = STEPS, lane = i, paint_step(false); break;
            case GRIP: held_what = GRIP, held_rect = rect; break;
            case RECORD: set(def.find("rec"), e.knob(def.find("rec")) > .5f ? 0 : 1); break;
        }
    }
    void move() {
        if (held >= 0) {
            const Param& k = knobs[held];
            float reach = GetKeyState(VK_SHIFT) < 0 ? 1100.f : k.count > 1 && k.count < 12 ? 110.f : 190.f;
            held_v = std::clamp(held_v + (held_y - my) / reach, 0.f, 1.f), held_y = my;
            double v = snapped(held, held_v);
            if (std::fabs(v - e.knob(held)) > 1e-5) panel.turn(held, v);
        } else if (held_what == KEYS) {
            int k = key_at(mx, my);
            if (k != held_key) panel.play(held_key, 0), panel.play(held_key = k, .85f);
        } else if (held_what == STEPS) paint_step(GetKeyState(VK_RBUTTON) < 0);
        else if (held_what == GRIP && frame) {
            POINT p;
            GetCursorPos(&p), ScreenToClient(hwnd, &p);
            Rect r = held_rect;
            r.right = r.left + std::max((int)p.x, (int)(p.y * W / H)), checkSizeConstraint(&r);
            if (r.right != rect.right && frame->resizeView(this, &r) == OK && rect.right != r.right) onSize(&r);
        }
    }
    void up() {
        if (held >= 0) {
            const Param& k = knobs[held];
            if (k.kind == LIST && std::fabs(my - held_y) < 1 && std::fabs(mx - held_x) < 2 && std::fabs(held_v - e.knob(held)) < 1e-4 && k.count > 1 && clicked) panel.turn(held, std::fmod(std::round(e.knob(held) * (k.count - 1)) + 1, k.count) / (k.count - 1));
            panel.drop(held);
        }
        if (held_what == KEYS && held_key >= 0) panel.play(held_key, 0);
        held = held_key = lane = -1, held_what = 0;
        if (GetCapture() == hwnd) ReleaseCapture();
    }
    bool clicked = false;
    void wheel(float d) {
        if (browsing) { scroll_to -= d * 92; return; }
        const Spot* s = hit();
        if (sound) { deep_to -= d * 104; return; }
        if (!s || (s->what != KNOB && s->what != SWITCH)) return;
        const Param& k = knobs[s->arg];
        set(s->arg, snapped(s->arg, e.knob(s->arg) + (k.count > 1 ? (d > 0 ? 1. : -1.) / (k.count - 1) : d * (GetKeyState(VK_SHIFT) < 0 ? .005 : .03))));
    }

    static LRESULT CALLBACK proc(HWND hw, UINT m, WPARAM wp, LPARAM lp) {
        if (m == WM_NCCREATE) SetWindowLongPtrW(hw, GWLP_USERDATA, (LONG_PTR)((CREATESTRUCTW*)lp)->lpCreateParams);
        Window* w = (Window*)GetWindowLongPtrW(hw, GWLP_USERDATA);
        if (!w) return DefWindowProcW(hw, m, wp, lp);
        auto at = [&] { w->mx = GET_X_LPARAM(lp) / w->scale, w->my = GET_Y_LPARAM(lp) / w->scale; };
        switch (m) {
            case WM_TIMER: {
                w->panel.tick();
                bool quiet = w->loud < .003f && w->mx < 0 && w->browse < .01f;
                if (IsWindowVisible(hw) && !(quiet && ++w->ticks % 3)) w->draw();  // slower when nothing happens
                return 0;
            }
            case WM_PAINT: ValidateRect(hw, nullptr); return 0;
            case WM_ERASEBKGND: return 1;
            case WM_MOUSEMOVE:
                at();
                if (!w->tracking) {
                    TRACKMOUSEEVENT t{sizeof t, TME_LEAVE, hw, 0};
                    w->tracking = TrackMouseEvent(&t);
                }
                if (std::fabs(w->mx - w->held_x) + std::fabs(w->my - w->held_y) > 2) w->clicked = false;
                w->move();
                return 0;
            case WM_MOUSELEAVE: w->tracking = false; if (!w->held_what) w->mx = w->my = -1; return 0;
            case WM_LBUTTONDOWN: at(), w->clicked = true, w->down(false); return 0;
            case WM_LBUTTONDBLCLK: at(), w->clicked = false, w->down(true); return 0;
            case WM_LBUTTONUP: at(), w->up(); return 0;
            case WM_CAPTURECHANGED: if (w->held_what) w->clicked = false, w->up(); return 0;
            case WM_RBUTTONDOWN: at(); if (auto* s = w->hit(); s && s->what == STEPS) w->lane = s->arg, w->paint_step(true), w->held_what = STEPS; return 0;
            case WM_RBUTTONUP: if (w->held_what == STEPS) w->up(); return 0;
            case WM_MOUSEWHEEL: w->wheel(GET_WHEEL_DELTA_WPARAM(wp) / 120.f); return 0;
            case WM_SETCURSOR: {
                auto* s = w->hit();
                SetCursor(LoadCursor(nullptr, !s || s->what == PANEL || s->what == SHUT ? IDC_ARROW : s->what == GRIP ? IDC_SIZENWSE : IDC_HAND));
                return 1;
            }
        }
        return DefWindowProcW(hw, m, wp, lp);
    }
};
constexpr float Window::SY[3], Window::SH[3];
}  // namespace

vst::View* open_window(Panel& panel) { return new Window(panel); }

// Test it without a host: a window of its own on the screen, for tools/show_plugin.py
extern "C" __declspec(dllexport) const char* lang_scene(size_t* size) { return resource(3, *size); }
