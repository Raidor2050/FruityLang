// The band in your pocket: up to twelve tracks of FruityLang's own plugins, a timeline, a room, an
// echo, effects you play with a finger, and a master. No Android in here: tools/mobile_dev.py runs
// the very same code on a PC.
#pragma once
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <memory>
#include <mutex>
#include <string>
#include <thread>
#include <vector>
#include "dsp.h"
#include "engine.h"

namespace pocket {

constexpr int TRACKS = 12, BLOCK = 256;

struct Ev { double at, len; int key; float vel; };  // in beats
struct Timeline {
    std::vector<Ev> notes[TRACKS];
    double beats = 16;      // how long a round is
    bool loop = true;       // or stop there
    int id = 0;
};

// Several cores on one moment of music: the caller works along and waits for the last one.
class Hands {
public:
    void start(int many);
    ~Hands();
    void run(int n, void (*what)(void*, int), void* with);
private:
    void hand();
    void work(uint32_t round);
    std::vector<std::thread> all;
    std::atomic<uint64_t> board{0};
    std::atomic<int> left{0};
    std::atomic<bool> quit{false};
    void (*job)(void*, int) = nullptr;
    void* with = nullptr;
};

std::vector<int> helpers();  // on the phone: the ids of the threads that help

struct Slot {
    // from the screen
    std::atomic<Engine*> next{nullptr}, next_fx{nullptr};  // a new sound, waiting for the next moment
    std::atomic<bool> gone{false}, no_fx{false};
    std::atomic<float> vol{.7f}, pan{0}, rev{0}, echo{0}, pump{0}, fx_mix{1};
    std::atomic<bool> quiet{false}, kit{false};
    struct Tap { int key; float vel; } taps[64];
    std::atomic<uint32_t> put{0}, got{0};
    // for the picture
    std::atomic<float> peak{0};
    std::atomic<int> hits{0}, key{0};
    // the music's own
    std::atomic<Engine*> e{nullptr}, fx{nullptr};
    struct Held { double left; int key; } held[48];  // left: beats until it is let go
    int holds = 0;
    float g_vol = 0, g_pan = 0, g_rev = 0, g_echo = 0, g_pump = 0, g_fx = 1, fade = 1;
    int kicks[8], kicked = 0;  // where in this moment the kick fell
    float l[BLOCK], r[BLOCK];
};

class Band {
public:
    Band() = default;
    ~Band();
    void prepare(double rate, int hands);  // while nothing plays
    void process(float* l, float* r, int n);
    // the song
    void timeline(std::unique_ptr<Timeline> t, int when, double from);  // when: 0 now, 1 at the next bar, 2 at the round's end
    void play(double from);
    void stop();
    void sound(int slot, int plugin, int preset, const std::string& knobs);
    void effect(int slot, int plugin, int preset);  // plugin -1: none
    void clear(int slot);
    void tap(int slot, int key, float vel);
    void copy(Band& to, int only = -1);  // the same sounds and faders, for making a file
    void tidy();          // deletes what the music has let go of
    Engine* now(int slot) { Engine* e = slots[slot].next.load(); return e ? e : slots[slot].e.load(); }
    Engine* now_fx(int slot) { Engine* e = slots[slot].next_fx.load(); return e ? e : slots[slot].fx.load(); }
    void finish(int preset, float push);  // how the master sounds
    int finish_late() const { return last ? last->latency() : 0; }

    std::atomic<float> tempo{120}, master{.8f};
    std::atomic<bool> metro{false};
    std::atomic<int> touch{0};  // which effect the finger is on, 0: none
    std::atomic<float> tx{.5f}, ty{0};
    // for the picture
    std::atomic<double> beat{0};
    std::atomic<bool> on{false}, ended{false};
    std::atomic<float> load{0}, top_l{0}, top_r{0};
    std::atomic<int> shown{0};  // the timeline that is playing
    Slot slots[TRACKS];
    double rate = 0;

private:
    struct Order { int what; double a; Timeline* t; int when; };
    struct Dead { std::atomic<int> kind{0}; void* what = nullptr; };
    void moment(float* l, float* r, int n);
    void track(int i);
    void order(Order o);
    void obey();
    void swap(Timeline* t, double from);
    void chase();
    void let_go();
    void finger(int n);
    void bury(int kind, void* what);
    static int work(Engine* e, const float* const* in, float** out, int n, const Timing& t);
    Hands hands;
    Order orders[64];
    std::atomic<uint32_t> o_put{0}, o_got{0};
    std::mutex screen;  // only between the screen's own threads
    Dead dead[128];
    Timeline *line = nullptr, *wait = nullptr;
    int wait_when = 0;
    double wait_from = -1, pos = 0, free_pos = 0;
    bool playing = false;
    int n_now = 0;
    double since_kick = 1e9;
    std::unique_ptr<Engine> room, repeat, last;
    float dry[2][BLOCK], wet[2][BLOCK], far_[2][BLOCK], back[2][2][BLOCK], dip[BLOCK];
    double click_ph = 0;
    float click_amp = 0, click_hz = 1000, g_master = 0;
    // the finger's effects
    int f_kind = 0;
    float f_on = 0, f_x = .5f, f_y = 0, keep[2]{}, gate = 1;
    int keep_n = 0;
    Svf sweep[2][2];
    std::vector<float> tape[2];
    size_t tape_at = 0;
    double brake = 1, behind = 0, slice = 0, slice_at = 0, slice_from = 0;
};

std::string catalog();             // every plugin, its presets and its macros, as JSON
std::string knobs_of(int plugin);  // all of one plugin's knobs
int find_plugin(const std::string& id);
int find_preset(int plugin, const std::string& name);
// a song as a WAV file; progress goes from 0 to 1, and a negative one stops it
bool bounce(Band& from, std::unique_ptr<Timeline> song, const char* path, double tail, int bits, int only, std::atomic<float>& progress);

}  // namespace pocket
