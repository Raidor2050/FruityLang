// The sound of one program, or of all of them, straight from the Mac (process taps, macOS 14.2 and
// up). And answers for what only the PC version has.
#import <AppKit/AppKit.h>
#import <AVFoundation/AVFoundation.h>
#import <CoreAudio/CATapDescription.h>
#import <CoreAudio/AudioHardwareTapping.h>
#include <CoreAudio/CoreAudio.h>
#include <dlfcn.h>
#include <libproc.h>
#include <unistd.h>
#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstring>
#include <map>
#include <mutex>
#include <string>
#include <vector>
#include "../os.h"
#include "../engine.h"

namespace {
AudioObjectPropertyAddress what(AudioObjectPropertySelector s) { return {s, kAudioObjectPropertyScopeGlobal, kAudioObjectPropertyElementMain}; }
template <class T> bool ask(AudioObjectID who, AudioObjectPropertySelector s, T& to) {
    UInt32 size = sizeof to;
    auto a = what(s);
    return AudioObjectGetPropertyData(who, &a, 0, nullptr, &size, &to) == noErr;
}
struct One { AudioObjectID id; pid_t pid; bool on; std::string app; };
// /Applications/Browser.app/…/Helper.app/… is the browser; WebKit's own helper plays for a window of ours or Safari's
std::string app_of(pid_t pid) {
    char path[PROC_PIDPATHINFO_MAXSIZE] = "";
    if (proc_pidpath(pid, path, sizeof path) <= 0) return "";
    std::string p = path;
    size_t at = p.find(".app/");
    return at == p.npos ? p : p.substr(0, at + 4);
}
pid_t answers_to(pid_t pid) {  // the program a helper works for, as the Mac's own privacy box sees it
    static auto ask = (pid_t(*)(pid_t))dlsym(RTLD_DEFAULT, "responsibility_get_pid_responsible_for_pid");
    return ask ? ask(pid) : 0;
}
std::vector<One> playing() {
    std::vector<One> out;
    if (@available(macOS 14.2, *)) {
        auto a = what(kAudioHardwarePropertyProcessObjectList);
        UInt32 size = 0;
        if (AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &a, 0, nullptr, &size) != noErr) return out;
        std::vector<AudioObjectID> all(size / sizeof(AudioObjectID));
        if (all.empty() || AudioObjectGetPropertyData(kAudioObjectSystemObject, &a, 0, nullptr, &size, all.data()) != noErr) return out;
        for (AudioObjectID id : all) {
            pid_t pid = 0;
            UInt32 on = 0;
            if (!ask(id, kAudioProcessPropertyPID, pid)) continue;
            ask(id, kAudioProcessPropertyIsRunningOutput, on);
            out.push_back({id, pid, on != 0, app_of(pid)});
        }
    }
    return out;
}
struct Tap {
    static constexpr int TAPS = 24, STEPS = 256;
    std::atomic<int> state{0};  // 0 starting, 1 runs, 2 over, below 0 what went wrong
    std::mutex hold;
    std::vector<float> got;  // 44100 a second, both sides
    AudioObjectID tap = 0, dev = 0;
    AudioDeviceIOProcID proc = nullptr;
    dispatch_queue_t line = nullptr;
    double rate = 48000, at = 0;
    std::vector<float> in, k;

    Tap(int pid, bool dim) {
        if (@available(macOS 14.2, *)) {
            @autoreleasepool { state = open(pid, dim); }
        } else state = -2;
    }
    int open(int pid, bool dim) API_AVAILABLE(macos(14.2)) {
        CATapDescription* d = nil;
        if (pid <= 0) d = [[CATapDescription alloc] initStereoGlobalTapButExcludeProcesses:@[]];
        else {
            std::string app = app_of(pid);
            NSMutableArray<NSNumber*>* own = [NSMutableArray array];
            // FruityLang's window and its sound engine are the same app: there, one of them is meant
            bool ours = app == app_of(getpid());
            for (const One& o : playing()) if (o.pid == pid || (ours ? pid != getpid() && o.pid != getpid() && answers_to(o.pid) == pid : !app.empty() && o.app == app)) [own addObject:@(o.id)];
            if (!own.count) return 2;
            d = [[CATapDescription alloc] initStereoMixdownOfProcesses:own];
        }
        d.privateTap = YES;
        d.muteBehavior = dim ? CATapMutedWhenTapped : CATapUnmuted;
        if (AudioHardwareCreateProcessTap(d, &tap) != noErr || !tap) return -1;
        AudioStreamBasicDescription f{};
        if (ask(tap, kAudioTapPropertyFormat, f) && f.mSampleRate > 7000) rate = f.mSampleRate;
        NSDictionary* how = @{
            @kAudioAggregateDeviceNameKey: @"FruityLang listens",
            @kAudioAggregateDeviceUIDKey: NSUUID.UUID.UUIDString,
            @kAudioAggregateDeviceIsPrivateKey: @YES,
            @kAudioAggregateDeviceTapAutoStartKey: @YES,
            @kAudioAggregateDeviceTapListKey: @[@{@kAudioSubTapUIDKey: d.UUID.UUIDString, @kAudioSubTapDriftCompensationKey: @YES}],
        };
        if (AudioHardwareCreateAggregateDevice((__bridge CFDictionaryRef)how, &dev) != noErr) return -3;
        Float64 r = 0;
        if (ask(dev, kAudioDevicePropertyNominalSampleRate, r) && r > 7000) rate = r;
        k.resize((STEPS + 1) * TAPS);
        double cut = std::min(1., 44100 / rate) * .97;
        for (int s = 0; s <= STEPS; s++) for (int t = 0; t < TAPS; t++) {
            double x = t - (TAPS / 2 - 1) - (double)s / STEPS, u = x / (TAPS / 2), y = M_PI * x * cut;
            k[s * TAPS + t] = (float)((std::fabs(y) < 1e-9 ? 1 : std::sin(y) / y) * cut * (std::fabs(u) >= 1 ? 0 : .42 + .5 * std::cos(M_PI * u) + .08 * std::cos(2 * M_PI * u)));
        }
        in.assign(TAPS * 2, 0);
        line = dispatch_queue_create("fruity.tap", dispatch_queue_attr_make_with_qos_class(nullptr, QOS_CLASS_USER_INTERACTIVE, 0));
        if (AudioDeviceCreateIOProcIDWithBlock(&proc, dev, line, ^(const AudioTimeStamp*, const AudioBufferList* b, const AudioTimeStamp*, AudioBufferList*, const AudioTimeStamp*) { take(b); }) != noErr) return -4;
        return AudioDeviceStart(dev, proc) == noErr ? 1 : -5;
    }
    void take(const AudioBufferList* b) {
        if (!b->mNumberBuffers || !b->mBuffers[0].mData) return;
        const AudioBuffer &p = b->mBuffers[0], &q = b->mBuffers[b->mNumberBuffers > 1];
        int ch = std::max(1u, p.mNumberChannels), n = (int)(p.mDataByteSize / 4 / ch);
        const float *l = (const float*)p.mData, *r = b->mNumberBuffers > 1 ? (const float*)q.mData : ch > 1 ? l + 1 : l;
        int by = b->mNumberBuffers > 1 ? (int)std::max(1u, q.mNumberChannels) : ch;
        for (int i = 0; i < n; i++) in.push_back(l[i * ch]), in.push_back(r[i * by]);
        std::lock_guard g(hold);
        if (got.size() > 44100 * 2 * 2) got.clear();
        const double step = rate / 44100;
        for (int have = (int)in.size() / 2; (int)at + TAPS <= have; at += step) {
            int a = (int)at;
            const float* c = &k[(int)((at - a) * STEPS + .5) * TAPS];
            float x = 0, y = 0;
            for (int t = 0; t < TAPS; t++) x += in[(a + t) * 2] * c[t], y += in[(a + t) * 2 + 1] * c[t];
            got.push_back(x), got.push_back(y);
        }
        int used = std::min((int)at, (int)in.size() / 2);
        in.erase(in.begin(), in.begin() + used * 2), at -= used;
    }
    ~Tap() {
        if (proc) AudioDeviceStop(dev, proc), AudioDeviceDestroyIOProcID(dev, proc);
        if (line) dispatch_sync(line, ^{});
        if (dev) AudioHardwareDestroyAggregateDevice(dev);
        if (@available(macOS 14.2, *)) if (tap) AudioHardwareDestroyProcessTap(tap);
    }
};
}  // namespace

/** What plays or could: one line each, "pid|loud now|its volume|on|file". */
API int lang_tap_list(char* out, int room) {
    @autoreleasepool {
        std::string own = app_of(getpid()), text;
        std::map<std::string, One> all;
        for (const One& o : playing()) {
            if (o.app.empty() || o.app == own) continue;
            One& a = all.try_emplace(o.app, o).first->second;
            if (o.on && !a.on) a = o;
        }
        for (auto& [app, o] : all) {
            char line[96];
            snprintf(line, sizeof line, "%d|%d|1|%d|", o.pid, o.on, o.on);
            text += line + app + "\n";
        }
        int n = std::min(room, (int)text.size());
        memcpy(out, text.data(), n);
        return n;
    }
}
API float lang_tap_volume(int, float) { return -1; }  // a Mac has no mixer of programs: a tap mutes what it takes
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

// May we hear the microphone? 1 yes, 0 not decided yet (then the Mac asks, once), -1 no. A Mac that
// says no doesn't say so to whoever opens it: it only ever hands over silence
int mac_may_listen() {
    @autoreleasepool {
        AVAuthorizationStatus s = [AVCaptureDevice authorizationStatusForMediaType:AVMediaTypeAudio];
        if (s == AVAuthorizationStatusAuthorized) return 1;
        if (s != AVAuthorizationStatusNotDetermined) return -1;
        // without the line that says what it is for, asking would end the program: then opening it has to ask
        if (![NSBundle.mainBundle objectForInfoDictionaryKey:@"NSMicrophoneUsageDescription"]) return 1;
        static std::atomic<bool> asked{false};
        if (!asked.exchange(true)) [AVCaptureDevice requestAccessForMediaType:AVMediaTypeAudio completionHandler:^(BOOL){}];
        return 0;
    }
}

const char* resource(int id, size_t& size);
API const char* lang_scene(size_t* size) { return resource(3, *size); }  // what the plugins look like

Engine* foreign_open(const wchar_t*, const char*, double, std::string& why) {
    return why = "Other makers' plugins play on Windows so far", nullptr;
}
