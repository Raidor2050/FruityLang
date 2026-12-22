// The part of the VST 3 binary interface our plugins use, written out by hand so a build needs
// nothing but the compiler. Layouts and ids follow Steinberg's public interface (MIT since 3.8).
// VST is a trademark of Steinberg Media Technologies GmbH.
#pragma once
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace vst {

typedef char ID[16];
typedef int32_t Result;
typedef char16_t Name[128];
enum : Result { OK = 0, NO = 1, BAD = (Result)0x80070057, NONE = (Result)0x80004002, TODO = (Result)0x80004001 };

struct Iid {
    char b[16];
    constexpr Iid(uint32_t a, uint32_t c, uint32_t d, uint32_t e)
        : b{(char)a, (char)(a >> 8), (char)(a >> 16), (char)(a >> 24), (char)(c >> 16), (char)(c >> 24),
            (char)c, (char)(c >> 8), (char)(d >> 24), (char)(d >> 16), (char)(d >> 8), (char)d,
            (char)(e >> 24), (char)(e >> 16), (char)(e >> 8), (char)e} {}
    bool is(const char* other) const { return !memcmp(b, other, 16); }
};

struct Unknown {
    virtual Result __stdcall queryInterface(const char* iid, void** obj) = 0;
    virtual uint32_t __stdcall addRef() = 0;
    virtual uint32_t __stdcall release() = 0;
    static constexpr Iid iid{0x00000000, 0x00000000, 0xC0000000, 0x00000046};
};

struct Stream : Unknown {
    virtual Result __stdcall read(void* to, int32_t n, int32_t* got) = 0;
    virtual Result __stdcall write(void* from, int32_t n, int32_t* put) = 0;
    virtual Result __stdcall seek(int64_t pos, int32_t mode, int64_t* now) = 0;
    virtual Result __stdcall tell(int64_t* pos) = 0;
    static constexpr Iid iid{0xC3BF6EA2, 0x30994752, 0x9B6BF990, 0x1EE33E9B};
};

struct PluginBase : Unknown {
    virtual Result __stdcall initialize(Unknown* host) = 0;
    virtual Result __stdcall terminate() = 0;
    static constexpr Iid iid{0x22888DDB, 0x156E45AE, 0x8358B348, 0x08190625};
};

// ── factory ─────────────────────────────────────────────────────────────
struct FactoryInfo { char vendor[64], url[256], email[128]; int32_t flags; };
struct ClassInfo { ID cid; int32_t many; char category[32], name[64]; };
struct ClassInfo2 {
    ID cid; int32_t many; char category[32], name[64]; uint32_t flags;
    char kinds[128], vendor[64], version[64], sdk[64];
};
struct ClassInfoW {
    ID cid; int32_t many; char category[32]; char16_t name[64]; uint32_t flags;
    char kinds[128]; char16_t vendor[64], version[64], sdk[64];
};
struct Factory3 : Unknown {
    virtual Result __stdcall getFactoryInfo(FactoryInfo*) = 0;
    virtual int32_t __stdcall countClasses() = 0;
    virtual Result __stdcall getClassInfo(int32_t, ClassInfo*) = 0;
    virtual Result __stdcall createInstance(const char* cid, const char* iid, void** obj) = 0;
    virtual Result __stdcall getClassInfo2(int32_t, ClassInfo2*) = 0;
    virtual Result __stdcall getClassInfoUnicode(int32_t, ClassInfoW*) = 0;
    virtual Result __stdcall setHostContext(Unknown*) = 0;
    static constexpr Iid iid1{0x7A4D811C, 0x52114A1F, 0xAED9D2EE, 0x0B43BF9F};
    static constexpr Iid iid2{0x0007B650, 0xF24B4C0B, 0xA464EDB9, 0xF00B2ABB};
    static constexpr Iid iid3{0x4555A2AB, 0xC1234E57, 0x9B122910, 0x36878931};
};

// ── what comes with each block of audio ─────────────────────────────────
struct NoteOn { int16_t channel, pitch; float tuning, velocity; int32_t length, id; };
struct NoteOff { int16_t channel, pitch; float velocity; int32_t id; float tuning; };
struct Event {  // 48 bytes: the SDK's union holds pointers, so it starts at 24
    int32_t bus, at; double ppq; uint16_t flags, type;
    union { NoteOn on; NoteOff off; char room[24]; const void* text; };
};
static_assert(sizeof(Event) == 48 && offsetof(Event, on) == 24, "VST 3's own layout");
struct Events : Unknown {
    virtual int32_t __stdcall getEventCount() = 0;
    virtual Result __stdcall getEvent(int32_t, Event&) = 0;
    virtual Result __stdcall addEvent(Event&) = 0;
    static constexpr Iid iid{0x3A2C4214, 0x346349FE, 0xB2C4F397, 0xB9695A44};
};
struct Points : Unknown {
    virtual uint32_t __stdcall getParameterId() = 0;
    virtual int32_t __stdcall getPointCount() = 0;
    virtual Result __stdcall getPoint(int32_t, int32_t& at, double& value) = 0;
    virtual Result __stdcall addPoint(int32_t at, double value, int32_t& index) = 0;
    static constexpr Iid iid{0x01263A18, 0xED074F6F, 0x98C9D356, 0x4686F9BA};
};
struct Changes : Unknown {
    virtual int32_t __stdcall getParameterCount() = 0;
    virtual Points* __stdcall getParameterData(int32_t) = 0;
    virtual Points* __stdcall addParameterData(const uint32_t& id, int32_t& index) = 0;
    static constexpr Iid iid{0xA4779663, 0x0BB64A56, 0xB44384A8, 0x466FEB9D};
};
struct Context {
    uint32_t state; double rate; int64_t samples, system, steady;
    double beat, bar, from, to, tempo; int32_t num, den;
    struct { uint8_t key, root; int16_t mask; } chord;
    int32_t smpte; struct { uint32_t fps, flags; } frames; int32_t clock;
};
struct Buffers { int32_t channels; uint64_t silent; union { float** f; double** d; }; };
struct Setup { int32_t mode, size, most; double rate; };
struct Data {
    int32_t mode, size, n, ins, outs; Buffers *in, *out;
    Changes *changesIn, *changesOut; Events *eventsIn, *eventsOut; Context* context;
};

// ── the plugin ──────────────────────────────────────────────────────────
struct BusInfo { int32_t media, dir, channels; Name name; int32_t type; uint32_t flags; };
struct Routing { int32_t media, bus, channel; };
struct Component : PluginBase {
    virtual Result __stdcall getControllerClassId(char* cid) = 0;
    virtual Result __stdcall setIoMode(int32_t) = 0;
    virtual int32_t __stdcall getBusCount(int32_t media, int32_t dir) = 0;
    virtual Result __stdcall getBusInfo(int32_t media, int32_t dir, int32_t i, BusInfo&) = 0;
    virtual Result __stdcall getRoutingInfo(Routing&, Routing&) = 0;
    virtual Result __stdcall activateBus(int32_t media, int32_t dir, int32_t i, uint8_t on) = 0;
    virtual Result __stdcall setActive(uint8_t) = 0;
    virtual Result __stdcall setState(Stream*) = 0;
    virtual Result __stdcall getState(Stream*) = 0;
    static constexpr Iid iid{0xE831FF31, 0xF2D54301, 0x928EBBEE, 0x25697802};
};
struct Processor : Unknown {
    virtual Result __stdcall setBusArrangements(uint64_t* in, int32_t ins, uint64_t* out, int32_t outs) = 0;
    virtual Result __stdcall getBusArrangement(int32_t dir, int32_t i, uint64_t&) = 0;
    virtual Result __stdcall canProcessSampleSize(int32_t) = 0;
    virtual uint32_t __stdcall getLatencySamples() = 0;
    virtual Result __stdcall setupProcessing(Setup&) = 0;
    virtual Result __stdcall setProcessing(uint8_t) = 0;
    virtual Result __stdcall process(Data&) = 0;
    virtual uint32_t __stdcall getTailSamples() = 0;
    static constexpr Iid iid{0x42043F99, 0xB7DA453C, 0xA569E79D, 0x9AAEC33D};
};
struct Needs : Unknown {
    virtual uint32_t __stdcall getProcessContextRequirements() = 0;
    static constexpr Iid iid{0x2A654303, 0xEF764E3D, 0x95B5FE83, 0x730EF6D0};
};

// ── its knobs and its window ────────────────────────────────────────────
struct ParamInfo { uint32_t id; Name title, small, units; int32_t steps; double value; int32_t unit, flags; };
enum { CAN_AUTOMATE = 1, READ_ONLY = 2, IS_LIST = 8, HIDDEN = 16, IS_PROGRAM = 1 << 15 };
struct Handler : Unknown {
    virtual Result __stdcall beginEdit(uint32_t) = 0;
    virtual Result __stdcall performEdit(uint32_t, double) = 0;
    virtual Result __stdcall endEdit(uint32_t) = 0;
    virtual Result __stdcall restartComponent(int32_t) = 0;
    static constexpr Iid iid{0x93A0BEA3, 0x0BD045DB, 0x8E890B0C, 0xC1E46AC6};
};
struct Rect { int32_t left, top, right, bottom; };
struct View;
struct Frame : Unknown {
    virtual Result __stdcall resizeView(View*, Rect*) = 0;
    static constexpr Iid iid{0x367FAF01, 0xAFA94693, 0x8D4DA2A0, 0xED0882A3};
};
struct View : Unknown {
    virtual Result __stdcall isPlatformTypeSupported(const char*) = 0;
    virtual Result __stdcall attached(void* parent, const char*) = 0;
    virtual Result __stdcall removed() = 0;
    virtual Result __stdcall onWheel(float) = 0;
    virtual Result __stdcall onKeyDown(char16_t, int16_t, int16_t) = 0;
    virtual Result __stdcall onKeyUp(char16_t, int16_t, int16_t) = 0;
    virtual Result __stdcall getSize(Rect*) = 0;
    virtual Result __stdcall onSize(Rect*) = 0;
    virtual Result __stdcall onFocus(uint8_t) = 0;
    virtual Result __stdcall setFrame(Frame*) = 0;
    virtual Result __stdcall canResize() = 0;
    virtual Result __stdcall checkSizeConstraint(Rect*) = 0;
    static constexpr Iid iid{0x5BC32507, 0xD06049EA, 0xA6151B52, 0x2B755B29};
};
struct Controller : PluginBase {
    virtual Result __stdcall setComponentState(Stream*) = 0;
    virtual Result __stdcall setState(Stream*) = 0;
    virtual Result __stdcall getState(Stream*) = 0;
    virtual int32_t __stdcall getParameterCount() = 0;
    virtual Result __stdcall getParameterInfo(int32_t, ParamInfo&) = 0;
    virtual Result __stdcall getParamStringByValue(uint32_t, double, char16_t*) = 0;
    virtual Result __stdcall getParamValueByString(uint32_t, char16_t*, double&) = 0;
    virtual double __stdcall normalizedParamToPlain(uint32_t, double) = 0;
    virtual double __stdcall plainParamToNormalized(uint32_t, double) = 0;
    virtual double __stdcall getParamNormalized(uint32_t) = 0;
    virtual Result __stdcall setParamNormalized(uint32_t, double) = 0;
    virtual Result __stdcall setComponentHandler(Handler*) = 0;
    virtual View* __stdcall createView(const char*) = 0;
    static constexpr Iid iid{0xDCD7BBE3, 0x7742448D, 0xA874AACC, 0x979C759E};
};
struct MidiMap : Unknown {
    virtual Result __stdcall getMidiControllerAssignment(int32_t bus, int16_t channel, int16_t cc, uint32_t& id) = 0;
    static constexpr Iid iid{0xDF0FF9F7, 0x49B74669, 0xB63AB732, 0x7ADBF5E5};
};

// ── what a host gives the plugins it loads ──────────────────────────────
struct Attributes : Unknown {
    virtual Result __stdcall setInt(const char* id, int64_t) = 0;
    virtual Result __stdcall getInt(const char* id, int64_t&) = 0;
    virtual Result __stdcall setFloat(const char* id, double) = 0;
    virtual Result __stdcall getFloat(const char* id, double&) = 0;
    virtual Result __stdcall setString(const char* id, const char16_t*) = 0;
    virtual Result __stdcall getString(const char* id, char16_t*, uint32_t bytes) = 0;
    virtual Result __stdcall setBinary(const char* id, const void*, uint32_t bytes) = 0;
    virtual Result __stdcall getBinary(const char* id, const void*&, uint32_t& bytes) = 0;
    static constexpr Iid iid{0x1E5F0AEB, 0xCC7F4533, 0xA2544011, 0x38AD5EE4};
};
struct Message : Unknown {
    virtual const char* __stdcall getMessageID() = 0;
    virtual void __stdcall setMessageID(const char*) = 0;
    virtual Attributes* __stdcall getAttributes() = 0;
    static constexpr Iid iid{0x936F033B, 0xC6C047DB, 0xBB0882F8, 0x13C1E613};
};
struct Connection : Unknown {
    virtual Result __stdcall connect(Connection* other) = 0;
    virtual Result __stdcall disconnect(Connection* other) = 0;
    virtual Result __stdcall notify(Message*) = 0;
    static constexpr Iid iid{0x70A4156F, 0x6E6E4026, 0x989148BF, 0xAA60D8D1};
};
struct HostApp : Unknown {
    virtual Result __stdcall getName(char16_t* name) = 0;  // 128
    virtual Result __stdcall createInstance(const char* cid, const char* iid, void** obj) = 0;
    static constexpr Iid iid{0x58E595CC, 0xDB2D4969, 0x8B6AAF8C, 0x36A664E5};
};
enum : uint32_t { CTX_PLAYING = 1 << 1, CTX_MUSIC = 1 << 9, CTX_TEMPO = 1 << 10, CTX_BAR = 1 << 11, CTX_SIG = 1 << 13, CTX_CONT = 1 << 17 };
enum : int32_t { RESTART_VALUES = 1 << 2, RESTART_LATENCY = 1 << 3, RESTART_TITLES = 1 << 4 };
enum : uint64_t { STEREO = 3, MONO = 1 << 19 };

}  // namespace vst
