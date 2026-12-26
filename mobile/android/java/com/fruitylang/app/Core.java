package com.fruitylang.app;

/** The band, in C++ (mobile/native). */
final class Core {
    static { System.loadLibrary("fruitylang"); }

    static native boolean start();
    static native void rest();
    static native void light(boolean on);
    static native void ready();
    static native String catalog();
    static native String knobs(int plugin);
    static native void timeline(String text, int when, double from);
    static native void play(double from);
    static native void stop();
    static native void sound(int slot, int plugin, int preset, String knobs);
    static native void effect(int slot, int plugin, int preset);
    static native void clear(int slot);
    static native void mix(int slot, int what, double v);
    static native void set(int what, double v);
    static native double tap(int slot, int key, double vel);
    static native void turn(int slot, int fx, int knob, double v);
    static native String read(int slot, int fx);
    static native String text(int slot, int fx, int knob, double v);
    static native int frame(float[] to);
    static native boolean bounce(String text, String path, double tail, int bits, int only);
    static native float progress();
    static native void cancel();

    private Core() {}
}
