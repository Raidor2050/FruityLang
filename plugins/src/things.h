// Things that aren't synths or strings, played in tune: the "Object" layer of the synth. Each family has
// its own file and its own struct: start() on a note, run() adds to l and r, done() once it is silent.
// A kit ("Paw kit", "Court kit", "Desk kit") plays a different sound on each of an octave's twelve keys.
#pragma once
#include "dsp.h"
#include "things_ball.h"
#include "things_cat.h"
#include "things_desk.h"
#include "things_keys.h"
#include "things_tine.h"

struct Things {
    int kind = 0;  // its place in THINGS (defs.h), 0 is none
    TineThing tine;
    CatThing cat;
    BallThing ball;
    DeskThing desk;
    KeysThing keys;
    /** note: midi, vel: 0..1, tone and ring: the knobs, 0..1. */
    void start(int which, float note, float vel, float tone, float ring, float rate, uint32_t seed) {
        kind = which;
        if (which <= 4) tine.start(which - 1, note, vel, tone, ring, rate, seed);
        else if (which <= 9) cat.start(which - 5, note, vel, tone, ring, rate, seed);
        else if (which <= 14) ball.start(which - 10, note, vel, tone, ring, rate, seed);
        else if (which <= 21) desk.start(which - 15, note, vel, tone, ring, rate, seed);
        else keys.start(which - 22, note, vel, tone, ring, rate, seed);
    }
    /** ratio: how far the pitch is bent from the note it started on. held: the key is still down. */
    void run(float* l, float* r, int n, float ratio, bool held) {
        if (kind <= 4) tine.run(l, r, n, ratio, held);
        else if (kind <= 9) cat.run(l, r, n, ratio, held);
        else if (kind <= 14) ball.run(l, r, n, ratio, held);
        else if (kind <= 21) desk.run(l, r, n, ratio, held);
        else keys.run(l, r, n, ratio, held);
    }
    bool done() const { return kind <= 4 ? tine.done() : kind <= 9 ? cat.done() : kind <= 14 ? ball.done() : kind <= 21 ? desk.done() : keys.done(); }
};
