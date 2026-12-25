// Dopamine's knobs. Songs save them by position: only ever add at the end. The first eight are on the front.
#pragma once
#include "defs.h"

#define DOPA_TABLES "Classic,Pulse,Opening,Stack,Fifths,Vowels,Choir,Robot,Strings,Brass,Reed,Organ,Electric,Glass,Bells,Metal,Growl,Fold,Sync,Squelch,Comb,Ripple,Digital,Aurora,Prism,My table"
#define DOPA_WARPS "Off,Bend,Squeeze,Sync,Mirror,Fold,Steps,FM,Ring"
#define DOPA_FILTERS "Off,Low 12,Low 24,Ladder,High 12,High 24,Band 12,Band 24,Notch,Peak,Comb,Hollow comb,Vowel,Phaser"
#define DOPA_NOISES "White,Pink,Brown,Air,Breath,Dust,Grit,Tape"
#define DOPA_SHAPES "Sine,Triangle,Fall,Rise,Square,Random,Drift"
#define DOPA_FROM "Off,Envelope 1,Envelope 2,Envelope 3,LFO 1,LFO 2,LFO 3,Velocity,Key,Mod wheel,Random,Hold,Rush,Bright,Warm,Chills,Tension,Bounce,Space,Sweet"
#define DOPA_TO "Off,A Position,A Warp,A Level,A Pitch,A Detune,A Pan,B Position,B Warp,B Level,B Pitch,B Detune,B Pan,Pitch,Sub,Noise,Filter 1 Cutoff,Filter 1 Resonance,Filter 2 Cutoff,Filter 2 Resonance,Filter Drive,Volume,Pan,LFO 1 Speed,LFO 2 Speed,LFO 3 Speed,LFO 1 Amount,LFO 2 Amount,LFO 3 Amount,Decay,Drive,Polish,Chorus,Phaser,Echo,Reverb,Shimmer,Width"

#define DOPA_OSC(o, O, level) \
    PICKS(o##_table, O " Table", 0, DOPA_TABLES) PCT(o##_pos, O " Position", .6666667f) PICKS(o##_warp, O " Warp", 0, DOPA_WARPS) PCT(o##_amt, O " Warp Amount", 0) \
    KNOB(o##_oct, O " Octave", "", WHOLE, -3, 3, 0) KNOB(o##_semi, O " Semi", "st", WHOLE, -12, 12, 0) KNOB(o##_fine, O " Fine", "ct", LIN, -100, 100, 0) \
    PCT(o##_level, O " Level", level) KNOB(o##_pan, O " Pan", "%", LIN, -1, 1, 0) KNOB(o##_uni, O " Voices", "", WHOLE, 1, 9, 1) PCT(o##_det, O " Detune", .25f) \
    PCT(o##_blend, O " Blend", .75f) PCT(o##_wide, O " Width", .8f) PCT(o##_phase, O " Phase", 0) PCT(o##_rand, O " Random Start", 1)
#define DOPA_FILTER(f, F, type) \
    PICKS(f##_type, F, type, DOPA_FILTERS) KNOB(f##_cut, F " Cutoff", "Hz", EXP, 20, 20000, 20000) PCT(f##_res, F " Resonance", 0) PCT(f##_drive, F " Drive", 0) \
    PCT(f##_key, F " Key Follow", 0) KNOB(f##_env, F " Envelope", "%", LIN, -1, 1, 0)
#define DOPA_ENV(e, E, d, s, r) \
    KNOB(e##_a, E " Attack", "s", CUBE, 0, 10, .002f) KNOB(e##_d, E " Decay", "s", CUBE, .001f, 15, d) PCT(e##_s, E " Sustain", s) KNOB(e##_r, E " Release", "s", CUBE, .002f, 15, r) \
    KNOB(e##_c, E " Curve", "%", LIN, -1, 1, 0)
#define DOPA_LFO(l, N, shapes) \
    PICKS(l##_shape, N " Shape", 0, shapes) PICKS(l##_sync, N " Sync", 0, SYNCS) KNOB(l##_rate, N " Speed", "Hz", EXP, .02f, 30, 2) \
    PICKS(l##_mode, N " Starts", 0, "Free,Each note,Once") KNOB(l##_fade, N " Fade In", "s", CUBE, 0, 8, 0) PCT(l##_smooth, N " Smooth", .1f)
#define DOPA_SLOT(n) PICKS(m##n##_src, "Slot " #n " From", 0, DOPA_FROM) PICKS(m##n##_to, "Slot " #n " To", 0, DOPA_TO) KNOB(m##n##_amt, "Slot " #n " Amount", "%", LIN, -1, 1, 0)

// after these come s1_1 … s1_16, s2_1 … s2_16 (the drawn LFO shapes) and u1_1 … u4_32 (the user's own table)
#define DOPA_KNOBS \
    PICKS(preset, "Preset", 0, "") PCT(rush, "Rush", 0) PCT(bright, "Bright", .5f) PCT(warm, "Warm", 0) PCT(chills, "Chills", 0) \
    PCT(tension, "Tension", 0) PCT(bounce, "Bounce", 0) PCT(space, "Space", 0) PCT(sweet, "Sweet", 0) KNOB(volume, "Volume", "dB", DB, -36, 12, 0) \
    DOPA_OSC(a, "A", .8f) DOPA_OSC(b, "B", 0) \
    PCT(sub, "Sub", 0) PICKS(sub_wave, "Sub Wave", 0, "Sine,Triangle,Saw,Square") PICKS(sub_oct, "Sub Octave", 1, "-2,-1,0") PICKS(sub_way, "Sub Goes", 0, "Straight out,Through the filters") \
    PCT(noise, "Noise", 0) PICKS(noise_type, "Noise Colour", 0, DOPA_NOISES) PCT(noise_tone, "Noise Tone", 1) \
    PCT(snap, "Snap", 0) PCT(snap_tone, "Snap Tone", .5f) \
    DOPA_FILTER(f, "Filter 1", 2) DOPA_FILTER(f2, "Filter 2", 0) PICKS(route, "Filters Run", 0, "One after the other,Side by side,A to 1 and B to 2") PCT(f_mix, "Filter Balance", .5f) \
    DOPA_ENV(e, "Volume", .5f, .8f, .2f) DOPA_ENV(g, "Envelope 2", .4f, 0, .3f) DOPA_ENV(h, "Envelope 3", .3f, 0, .3f) \
    PCT(vel, "Touch", .6f) KNOB(p_amt, "Pitch Drop", "st", LIN, -48, 48, 0) KNOB(p_time, "Drop Time", "s", CUBE, .002f, 2, .05f) \
    PCT(vib, "Vibrato", 0) KNOB(vib_rate, "Vibrato Rate", "Hz", LIN, .5f, 9, 5.3f) KNOB(vib_fade, "Vibrato Waits", "s", CUBE, 0, 5, .4f) PCT(life, "Life", .1f) \
    PICKS(mode, "Voices", 0, "Poly,Mono,Legato") KNOB(glide, "Glide", "s", CUBE, 0, 2, 0) \
    PICKS(chord, "Chord", 0, "Off,Octave,Fifth,Major,Minor,Sus 2,Sus 4,Major 7,Minor 7,Seventh,Major 9,Minor 9,Minor 11") \
    PICKS(arp, "Arp", 0, "Off,Up,Down,Up and down,Random,Repeat,As played") PICKS(arp_rate, "Arp Rate", 3, "1/4,1/8,1/8 trip,1/16,1/16 trip,1/32") \
    KNOB(arp_oct, "Arp Octaves", "", WHOLE, 1, 4, 1) PCT(arp_gate, "Arp Length", .6f) PCT(arp_swing, "Arp Swing", 0) \
    DOPA_LFO(l1, "LFO 1", DOPA_SHAPES ",Drawn") DOPA_LFO(l2, "LFO 2", DOPA_SHAPES ",Drawn") DOPA_LFO(l3, "LFO 3", DOPA_SHAPES) \
    DOPA_SLOT(1) DOPA_SLOT(2) DOPA_SLOT(3) DOPA_SLOT(4) DOPA_SLOT(5) DOPA_SLOT(6) DOPA_SLOT(7) DOPA_SLOT(8) DOPA_SLOT(9) DOPA_SLOT(10) \
    PICKS(drive_type, "Drive Type", 0, "Warm,Tube,Hard,Fold,Fuzz") PCT(drive, "Drive", 0) PCT(crush, "Crush", 0) \
    KNOB(low, "Low", "dB", LIN, -12, 12, 0) KNOB(mid, "Middle", "dB", LIN, -12, 12, 0) KNOB(mid_f, "Middle At", "Hz", EXP, 200, 8000, 1200) KNOB(high, "High", "dB", LIN, -12, 12, 0) KNOB(locut, "Low Cut", "Hz", EXP, 10, 2000, 10) \
    PCT(polish, "Polish", 0) PCT(chorus, "Chorus", 0) KNOB(cho_rate, "Chorus Rate", "Hz", EXP, .05f, 6, .55f) PCT(phaser, "Phaser", 0) KNOB(pha_rate, "Phaser Rate", "Hz", EXP, .02f, 6, .22f) \
    PCT(delay, "Echo", 0) PICKS(d_time, "Echo Time", 3, ECHOES) PCT(d_fb, "Echo Repeats", .4f) PCT(d_tone, "Echo Tone", .5f) PCT(d_cross, "Ping Pong", 1) \
    PCT(rev, "Reverb", 0) PCT(rev_size, "Reverb Size", .6f) PCT(rev_tone, "Reverb Tone", .5f) PCT(shimmer, "Shimmer", 0) \
    PCT(pump, "Pump", 0) PICKS(pump_rate, "Pump Rate", 0, "1/4,1/2,1/8,1/16") PCT(glue, "Glue", 0) PCT(anchor, "Solid Lows", .6f) PCT(width, "Width", .5f)

namespace DK { enum {
#define X(id, ...) id,
    DOPA_KNOBS
#undef X
    steps, user = steps + 32, COUNT = user + 128 }; }
namespace FROM { enum { OFF, E1, E2, E3, L1, L2, L3, VEL, KEY, WHEEL, RANDOM, HOLD, RUSH, COUNT = RUSH + 8 }; }
namespace TO { enum { OFF, A_POS, A_WARP, A_LEVEL, A_PITCH, A_DET, A_PAN, B_POS, B_WARP, B_LEVEL, B_PITCH, B_DET, B_PAN, PITCH, SUB, NOISE, CUT1, RES1, CUT2, RES2, DRIVE_F, VOLUME, PAN,
    SPEED1, SPEED2, SPEED3, AMOUNT1, AMOUNT2, AMOUNT3, DECAY, DRIVE, POLISH, CHORUS, PHASER, ECHO, REVERB, SHIMMER, WIDTH, COUNT }; }
enum Warp { NONE, BEND, SQUEEZE, SYNC, MIRROR, FOLD, STEPS, FM, RING };
enum FilterType { F_OFF, LOW12, LOW24, LADDER, HIGH12, HIGH24, BAND12, BAND24, NOTCH, PEAK, COMB, HOLLOW, VOWEL, PHASE };
