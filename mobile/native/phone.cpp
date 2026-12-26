// The way to the phone's speaker (AAudio), and the calls from Java (Core.java).
//
// The stream asks for the shortest way out. When it doesn't come in time the buffer grows by one
// burst, and when the headphones go in or out it is opened again on whatever plays now.
#include <aaudio/AAudio.h>
#include <android/log.h>
#include <dlfcn.h>
#include <jni.h>
#include <pthread.h>
#include <time.h>
#include <unistd.h>

#include <algorithm>
#include <atomic>
#include <mutex>
#include <thread>
#include <vector>

#include "api.h"
#include "pocket.h"

#define SAY(...) __android_log_print(ANDROID_LOG_INFO, "FruityLang", __VA_ARGS__)

namespace {
AAudioStream* stream = nullptr;
std::mutex gate;            // who opens and closes; never held while sound is made
std::atomic<bool> want{false}, light{false};
std::atomic<uint32_t> turn{0};  // a stream that was closed since doesn't get reopened
float left_[4096], right_[4096];
int seen_cracks = 0;
int64_t calls = 0;

int64_t now_ns() {
    timespec t;
    clock_gettime(CLOCK_MONOTONIC, &t);
    return t.tv_sec * 1000000000LL + t.tv_nsec;
}

/// Android 13 and newer: tell the phone how long a block takes, so it doesn't slow the cores down.
struct Hint {
    void *manager = nullptr, *session = nullptr;
    void* (*make)(void*, const int32_t*, size_t, int64_t) = nullptr;
    int (*report)(void*, int64_t) = nullptr;
    void (*close)(void*) = nullptr;
    int64_t goal = 0;
    Hint() {
        void* lib = dlopen("libandroid.so", RTLD_NOW);
        auto get = lib ? (void* (*)())dlsym(lib, "APerformanceHint_getManager") : nullptr;
        if (!get) return;
        make = (decltype(make))dlsym(lib, "APerformanceHint_createSession");
        report = (decltype(report))dlsym(lib, "APerformanceHint_reportActualWorkDuration");
        close = (decltype(close))dlsym(lib, "APerformanceHint_closeSession");
        if (make && report && close) manager = get();
    }
    void start(int64_t ns) {  // from the sound's own thread
        stop();
        if (!manager) return;
        std::vector<int32_t> who = pocket::helpers();
        who.push_back(gettid());
        goal = ns, session = make(manager, who.data(), who.size(), ns);
    }
    void stop() { if (session) close(session), session = nullptr; }
};
Hint& hint() { static Hint h; return h; }

aaudio_data_callback_result_t sound(AAudioStream* s, void*, void* data, int32_t frames) {
    int64_t began = now_ns();
    float* out = (float*)data;
    const double rate = AAudioStream_getSampleRate(s);
    if (++calls == 8) hint().start((int64_t)(frames / rate * .7e9));
    for (int at = 0; at < frames;) {
        int n = std::min(frames - at, 4096);
        pk_process(left_, right_, n);
        for (int i = 0; i < n; i++) *out++ = left_[i], *out++ = right_[i];
        at += n;
    }
    if (calls % 32 == 0) {
        int64_t frame, when;
        if (AAudioStream_getTimestamp(s, CLOCK_MONOTONIC, &frame, &when) == AAUDIO_OK) {
            double late = (AAudioStream_getFramesWritten(s) + frames - frame) / rate + (when - now_ns()) * 1e-9;
            if (late > 0 && late < 1) pk_late = pk_late <= 0 ? late : pk_late + (late - pk_late) * .2;
        }
        int cracks = AAudioStream_getXRunCount(s);
        if (cracks > seen_cracks) {
            pk_cracks += cracks - seen_cracks, seen_cracks = cracks;
            AAudioStream_setBufferSizeInFrames(s, std::min(AAudioStream_getBufferCapacityInFrames(s), AAudioStream_getBufferSizeInFrames(s) + AAudioStream_getFramesPerBurst(s)));
        }
    }
    if (hint().session) hint().report(hint().session, std::max<int64_t>(1, now_ns() - began));
    return AAUDIO_CALLBACK_RESULT_CONTINUE;
}

void shut() {  // with `gate`
    turn++;
    if (!stream) return;
    AAudioStream_requestStop(stream);
    AAudioStream_close(stream);
    stream = nullptr;
    hint().stop();
}
void gone(AAudioStream*, void*, aaudio_result_t why);
bool open() {  // with `gate`
    shut();
    AAudioStreamBuilder* b;
    if (AAudio_createStreamBuilder(&b) != AAUDIO_OK) return false;
    aaudio_result_t got = AAUDIO_ERROR_UNAVAILABLE;
    for (int plain = 0; plain < 2 && got != AAUDIO_OK; plain++) {
        AAudioStreamBuilder_setDirection(b, AAUDIO_DIRECTION_OUTPUT);
        AAudioStreamBuilder_setFormat(b, AAUDIO_FORMAT_PCM_FLOAT);
        AAudioStreamBuilder_setChannelCount(b, 2);
        AAudioStreamBuilder_setSampleRate(b, light ? 32000 : plain ? 48000 : AAUDIO_UNSPECIFIED);
        AAudioStreamBuilder_setSharingMode(b, plain ? AAUDIO_SHARING_MODE_SHARED : AAUDIO_SHARING_MODE_EXCLUSIVE);
        AAudioStreamBuilder_setPerformanceMode(b, plain ? AAUDIO_PERFORMANCE_MODE_NONE : AAUDIO_PERFORMANCE_MODE_LOW_LATENCY);
        AAudioStreamBuilder_setDataCallback(b, sound, nullptr);
        AAudioStreamBuilder_setErrorCallback(b, gone, nullptr);
        got = AAudioStreamBuilder_openStream(b, &stream);
    }
    AAudioStreamBuilder_delete(b);
    if (got != AAUDIO_OK) return stream = nullptr, SAY("no way to the speaker: %s", AAudio_convertResultToText(got)), false;
    int rate = AAudioStream_getSampleRate(stream), burst = AAudioStream_getFramesPerBurst(stream), cores = (int)std::thread::hardware_concurrency();
    AAudioStream_setBufferSizeInFrames(stream, std::max(burst * 2, rate / 100));
    hint(), calls = 0, seen_cracks = 0, pk_late = 0;
    pk_open(rate, std::clamp(cores / 2 - 1, 0, 3));
    got = AAudioStream_requestStart(stream);
    SAY("sound: %d Hz, %d a burst, %s, %s", rate, burst, AAudioStream_getSharingMode(stream) == AAUDIO_SHARING_MODE_EXCLUSIVE ? "exclusive" : "shared", AAudio_convertResultToText(got));
    if (got != AAUDIO_OK) shut();
    return got == AAUDIO_OK;
}
void gone(AAudioStream*, void*, aaudio_result_t why) {
    SAY("the speaker went away: %s", AAudio_convertResultToText(why));
    std::thread([mine = turn.load()] {
        std::lock_guard<std::mutex> hold(gate);
        for (int i = 0; i < 5 && want && turn == mine + i; i++) {
            if (open()) break;
            usleep(200000);
        }
    }).detach();
}

struct Text {  // a Java string as UTF-8
    JNIEnv* e;
    jstring s;
    const char* c;
    Text(JNIEnv* env, jstring str) : e(env), s(str), c(str ? env->GetStringUTFChars(str, nullptr) : nullptr) {}
    ~Text() { if (c) e->ReleaseStringUTFChars(s, c); }
    operator const char*() const { return c ? c : ""; }
};
}  // namespace

#define JAVA(type, name) extern "C" JNIEXPORT type JNICALL Java_com_fruitylang_app_Core_##name
JAVA(jboolean, start)(JNIEnv*, jclass) {
    std::lock_guard<std::mutex> hold(gate);
    want = true;
    return stream || open();
}
JAVA(void, rest)(JNIEnv*, jclass) {
    std::lock_guard<std::mutex> hold(gate);
    want = false, shut();
}
JAVA(void, light)(JNIEnv*, jclass, jboolean on) {
    std::lock_guard<std::mutex> hold(gate);
    if (light.exchange(on) != (bool)on && stream) open();
}
JAVA(void, ready)(JNIEnv*, jclass) {  // the instruments, before there is a speaker
    std::lock_guard<std::mutex> hold(gate);
    if (!stream) pk_open(48000, 0);
}
JAVA(jstring, catalog)(JNIEnv* e, jclass) { return e->NewStringUTF(pk_catalog()); }
JAVA(jstring, knobs)(JNIEnv* e, jclass, jint p) { return e->NewStringUTF(pk_knobs(p)); }
JAVA(void, timeline)(JNIEnv* e, jclass, jstring t, jint when, jdouble from) { pk_timeline(Text(e, t), when, from); }
JAVA(void, play)(JNIEnv*, jclass, jdouble from) { pk_play(from); }
JAVA(void, stop)(JNIEnv*, jclass) { pk_stop(); }
JAVA(void, sound)(JNIEnv* e, jclass, jint slot, jint p, jint n, jstring knobs) { pk_sound(slot, p, n, Text(e, knobs)); }
JAVA(void, effect)(JNIEnv*, jclass, jint slot, jint p, jint n) { pk_effect(slot, p, n); }
JAVA(void, clear)(JNIEnv*, jclass, jint slot) { pk_clear(slot); }
JAVA(void, mix)(JNIEnv*, jclass, jint slot, jint what, jdouble v) { pk_mix(slot, what, (float)v); }
JAVA(void, set)(JNIEnv*, jclass, jint what, jdouble v) { pk_set(what, (float)v); }
JAVA(jdouble, tap)(JNIEnv*, jclass, jint slot, jint key, jdouble vel) { return pk_tap(slot, key, (float)vel); }
JAVA(void, turn)(JNIEnv*, jclass, jint slot, jint fx, jint knob, jdouble v) { pk_turn(slot, fx, knob, (float)v); }
JAVA(jstring, read)(JNIEnv* e, jclass, jint slot, jint fx) { return e->NewStringUTF(pk_read(slot, fx)); }
JAVA(jstring, text)(JNIEnv* e, jclass, jint slot, jint fx, jint knob, jdouble v) { return e->NewStringUTF(pk_text(slot, fx, knob, (float)v)); }
JAVA(jint, frame)(JNIEnv* e, jclass, jfloatArray to) {
    float v[64];
    int n = pk_frame(v);
    e->SetFloatArrayRegion(to, 0, n, v);
    return n;
}
JAVA(jboolean, bounce)(JNIEnv* e, jclass, jstring text, jstring path, jdouble tail, jint bits, jint only) { return pk_bounce(Text(e, text), Text(e, path), tail, bits, only) != 0; }
JAVA(jfloat, progress)(JNIEnv*, jclass) { return pk_progress(); }
JAVA(void, cancel)(JNIEnv*, jclass) { pk_cancel(); }
