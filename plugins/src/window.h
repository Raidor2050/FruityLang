// The plugin's window: what it needs from the plugin it belongs to.
#pragma once
#include <windows.h>
#include "engine.h"
#include "vst3.h"

struct Panel {
    virtual Engine& sound() = 0;
    virtual void hold() = 0;
    virtual void let_go() = 0;
    virtual void grab(int knob) = 0;             // the mouse took hold of a knob
    virtual void turn(int knob, double v) = 0;
    virtual void drop(int knob) = 0;
    virtual void play(int key, float vel) = 0;   // on the keys in the window; 0 lets go
    virtual void tick(const Engine* shown) = 0;  // called with every picture, with the sound it shows
    virtual void host(int plugin) { (void)plugin; }  // The LangLibrary: run another of our instruments inside it
};
vst::View* open_window(Panel& panel);
HMODULE module();
