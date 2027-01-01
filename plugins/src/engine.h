// The sound of one plugin: knobs in, audio out. No Windows, no VST in here.
#pragma once
#include <atomic>
#include <memory>
#include <cmath>
#include "defs.h"

struct Timing {
    double tempo = 120, beat = 0;  // where the song is, in beats
    bool playing = false;
};

struct Engine {
    explicit Engine(const Def& d);
    virtual ~Engine() = default;
    static Engine* make(const Def& d);

    virtual void prepare(double rate) = 0;
    virtual void reset() = 0;
    virtual void note(int key, float velocity) { (void)key, (void)velocity; }  // 0 = let go
    virtual void bend(float semitones) { (void)semitones; }
    virtual void wheel(float amount) { (void)amount; }
    virtual void pedal(bool down) { (void)down; }
    virtual void run(const float* const* in, float** out, int n, const Timing& t) = 0;
    virtual double tail() const { return 4; }  // seconds that go on ringing
    virtual int latency() const { return 0; }  // samples it hands its sound back late
    virtual void hurry(bool on) { (void)on; }   // someone hears themselves through it: as little wait as it can
    virtual bool rests() const { return true; }  // silent till it is played: then nobody has to ask it
    int64_t still = 0;                           // samples nothing came in or out (host.cpp)
    virtual void glide(uint32_t id, double v) { (void)id, (void)v; }  // automation, a knob by its own number

    float knob(int i) const { return p[i].load(std::memory_order_relaxed); }
    void turn(int i, float norm);  // knob 0 is the preset: turning it moves all the others
    void load(int preset);
    std::string save() const;                // the state FL keeps in the project
    bool restore(const std::string& state);
    void show(const float* l, const float* r, int n);  // feeds the picture in the window

    const Def& def;
    int count;
    std::unique_ptr<std::atomic<float>[]> p;
    std::atomic<int> preset{0};
    std::atomic<int> changed{0};  // goes up when knobs moved by themselves (a preset was picked)
    // for the window
    static constexpr int SCOPE = 1024;
    int slow = 1, skipped = 0;  // the picture keeps every so many samples: a bass wave is long
    std::atomic<float> scope[SCOPE]{}, level[2]{}, extra[8]{};
    std::atomic<int> scope_at{0};
    std::atomic<uint8_t> lit[128]{};
    std::atomic<float> beat{0};
};
