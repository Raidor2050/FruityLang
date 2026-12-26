// What the screen can ask of the band. The same calls come from the phone (phone.cpp) and, on a PC,
// from tools/mobile_dev.py.
#pragma once
#include <string>
#ifdef _WIN32
#define PK extern "C" __declspec(dllexport)
#else
#define PK extern "C" __attribute__((visibility("default")))
#endif
PK void pk_open(double rate, int hands);
PK void pk_process(float* l, float* r, int n);
PK const char* pk_catalog();
PK const char* pk_knobs(int plugin);
// "beats loop id" and then a line for each track: "slot at,len,key,vel at,len,key,vel …", in 16ths and 0-127
PK void pk_timeline(const char* text, int when, double from);
PK void pk_play(double from);
PK void pk_stop();
PK void pk_sound(int slot, int plugin, int preset, const char* knobs);
PK void pk_effect(int slot, int plugin, int preset);
PK void pk_clear(int slot);
PK void pk_mix(int slot, int what, float v);  // 0 volume 1 pan 2 room 3 echo 4 pump 5 effect 6 quiet 7 is a kit
PK void pk_set(int what, float v);            // 0 tempo 1 volume 2 metronome 3 effect under the finger 4 x 5 y 6 master preset 7 its push
PK double pk_tap(int slot, int key, float vel);  // the beat that was heard when it was tapped
PK void pk_turn(int slot, int fx, int knob, float v);
PK const char* pk_read(int slot, int fx);        // where all the knobs of a sound are
PK const char* pk_text(int slot, int fx, int knob, float v);
PK int pk_frame(float* to);  // beat, playing, load, peaks, late (s), timeline, ended, then peak, hits, key of each track
PK int pk_bounce(const char* text, const char* path, double tail, int bits, int only);
PK float pk_progress();
PK void pk_cancel();
extern double pk_late;       // seconds from here to the ear
extern int pk_cracks;        // how often the sound didn't come in time
