// What every plugin is: its knobs, presets, colours and scene. The same facts drive the sound,
// the window in FL and the page in FruityLang (as JSON, see describe()).
#pragma once
#include <cstdint>
#include <string>
#include <vector>

enum Kind : uint8_t { LIN, EXP, CUBE, WHOLE, LIST, DB };  // how a knob's 0..1 becomes a value

struct Param {
    const char *id, *name, *unit;
    Kind kind;
    float lo, hi, def;      // in real units; for LIST, `def` is the position in the list
    const char* choices;    // LIST: "Off,Low,High"
    int count = 0;          // LIST and WHOLE: how many steps
    std::vector<std::string> names;

    float value(double norm) const;    // 0..1 -> real units (a LIST gives its position)
    double norm(float value) const;
    std::string text(double norm) const;
    float parse(const std::string& s) const;  // "12", "-3" or a LIST's choice
};

struct Macro {  // one signature knob, moving several of the engine's
    std::string name;
    float def = 0;
    std::vector<std::pair<int, float>> moves;  // knob, how far it moves at full turn (0..1 scale)
};

struct Preset {
    std::string name, group;
    std::vector<float> norm;  // one per knob
};

struct Def {
    int index = 0;
    std::string id, name, tag, line, look;  // look: "scene colour colour colour knob"
    std::string genre;                      // FruityLang's genre id, when it has one
    enum Role : uint8_t { SYNTH, HALO, BOOMERANG, JUICER, PULP, BREATHER, DRIFT, TIMEPEEL, TAKEONE, BEATMAKER, PARING, GRIP, COLDPRESS, VOICENOX, DOPAMINE, PITCH } role = SYNTH;
    std::vector<Param>* params = nullptr;
    std::vector<Macro> macros;
    std::vector<Preset> presets;
    int stays = -1;                         // a knob that is about the singer, not the sound: presets leave it alone
    int find(const std::string& id) const;
    std::string says(int i) const;  // what a knob does, in a line
    bool effect() const { return role != SYNTH && role != BEATMAKER && role != DOPAMINE; }
};

std::vector<Param>& voicenox_knobs();  // voicenox.cpp
std::vector<Param>& dopamine_knobs();  // dopamine.cpp
std::vector<Param>& pitch_knobs();     // pitch.cpp
std::vector<Def>& plugins();   // parsed once from the plugins.txt inside the DLL
std::string describe();        // all of it as JSON
const char* resource(int id, size_t& size);  // a file packed into the DLL
int which();                   // which plugin this copy of the DLL is (see PICK in plugin.cpp)

// ── the synth's knobs. Songs save them by position: only ever add at the end ──
#define WAVES "Sine,Triangle,Saw,Square,Pulse,Soft saw,Warm,Hollow,Reed,Organ,Glass,Metal,Voice Ah,Voice Oh,Voice Ee,Digital,Growl,Buzz,Bright,Super"
#define SYNCS "Free,4 bars,2 bars,1 bar,1/2,1/4 dot,1/4,1/8 dot,1/4 trip,1/8,1/8 trip,1/16,1/16 trip,1/32"
#define ECHOES "1/2,1/4 dot,1/4,1/8 dot,1/4 trip,1/8,1/8 trip,1/16"
#define KITS "Off,Trap,Drill,House,Trance,Techno,Drum and bass,Lo-fi,Boom bap,Future bass,Synthwave,Reggaeton,Afrobeats,Amapiano"
// Things that aren't synths or strings (things.h). This list is saved by position too: it never grows, a new one would.
#define THINGS "Off,Steel tine,Bamboo tine,Buzz tine,Glass tine,Meow,Purr,Trill,Collar bell,Paw kit,Church choir,Dribble,Swish,Court horn,Court kit,Click pen,Nib,Pencil,Marker,Stapler,Glass pen,Desk kit,Tonewheel,Reed piano,Clav,String machine,Choir tape"
// The same goes for these: complete from the start (growl.h, things_stage.h, things_film.h)
#define ROLLS "Off,After the kick,Two behind,Gallop,Straight 16ths,Straight 8ths,Offbeat,Triplets,Tumble,Three and three,Warehouse,Long road,32nds,Slow walk"
#define GROWLS "Off,Talk,Yoi,Yell,Scream,Chew,Gargle,Throat,Robot,Machine,Zap,Metal,Tear"
#define WOBBLES "Steady,Speeding up,Slowing down,Trips and rolls,Stutter,Half and half,Gallop,Call and answer,Machine gun,Lopsided,Conversation,Fill at the end"
#define STAGE "Off,Violins,Violas,Cellos,Basses,Full strings,Solo violin,Solo cello,Flute,Piccolo,Oboe,Cor anglais,Clarinet,Bassoon,Horn,Horns,Trumpet,Trumpets,Trombones,Tuba,Low brass,Full brass,Woodwinds,Timpani,Celesta,Glockenspiel,Xylophone,Tubular bells,Orchestra kit"
#define STAGE_HOW "Long,Slow,Short,Plucked,Tremolo,Swell,Sforzando,Trill,Muted"
#define FILM "Off,Braam,Deep braam,Impact,Taiko,War drums,Metal hit,Riser,Downer,Whoosh,Swell back,Endless riser,Clock,Heartbeat,Machine,Power up,Drone,Trailer kit"
#define KNOB(id, name, unit, kind, lo, hi, def) X(id, name, unit, kind, lo, hi, def, "")
#define PCT(id, name, def) X(id, name, "%", LIN, 0, 1, def, "")
#define PICKS(id, name, def, all) X(id, name, "", LIST, 0, 0, def, all)
#define OSC(o, O, level) \
    PICKS(o##_wave, O " Wave", 2, WAVES) PCT(o##_shape, O " Shape", 0) KNOB(o##_semi, O " Pitch", "st", WHOLE, -36, 36, 0) \
    KNOB(o##_fine, O " Fine", "ct", LIN, -100, 100, 0) PCT(o##_level, O " Level", level) KNOB(o##_uni, O " Voices", "", WHOLE, 1, 9, 1) \
    PCT(o##_det, O " Detune", .25f) PCT(o##_wide, O " Width", .8f)
#define SYNTH_KNOBS \
    PICKS(preset, "Preset", 0, "") PCT(m1, "Macro 1", 0) PCT(m2, "Macro 2", 0) PCT(m3, "Macro 3", 0) PCT(m4, "Macro 4", 0) \
    PCT(m5, "Macro 5", 0) PCT(m6, "Macro 6", 0) PCT(m7, "Macro 7", 0) PCT(m8, "Macro 8", 0) \
    OSC(a, "A", .8f) OSC(b, "B", 0) \
    PCT(fm, "B bends A", 0) \
    PCT(sub, "Sub", 0) PICKS(sub_wave, "Sub Wave", 0, "Sine,Triangle,Square,Saw") PICKS(sub_oct, "Sub Octave", 1, "-2,-1,0") \
    PCT(noise, "Noise", 0) PCT(noise_tone, "Noise Tone", .6f) \
    PICKS(body, "Body", 0, "Off,Grand,Felt,Electric,Bell,Music box,Marimba,Kalimba,Glass,Pluck,Harp,Guitar,Organ,Log") \
    PCT(body_level, "Body Level", .8f) PCT(body_tone, "Body Tone", .5f) PCT(body_decay, "Body Ring", .5f) \
    PICKS(f_type, "Filter", 1, "Off,Low 12,Low 24,Band,High 12,High 24,Notch,Vowel,Comb") KNOB(f_cut, "Cutoff", "Hz", EXP, 20, 20000, 20000) \
    PCT(f_res, "Resonance", 0) PCT(f_drive, "Filter Drive", 0) PCT(f_key, "Key Follow", 0) KNOB(f_env, "Filter Env", "%", LIN, -1, 1, 0) \
    PCT(f_vel, "Filter Touch", 0) \
    KNOB(e_a, "Attack", "s", CUBE, 0, 10, .002f) KNOB(e_d, "Decay", "s", CUBE, .001f, 15, .4f) PCT(e_s, "Sustain", .8f) KNOB(e_r, "Release", "s", CUBE, .002f, 15, .15f) \
    KNOB(g_a, "Mod Attack", "s", CUBE, 0, 10, 0) KNOB(g_d, "Mod Decay", "s", CUBE, .001f, 15, .3f) PCT(g_s, "Mod Sustain", 0) KNOB(g_r, "Mod Release", "s", CUBE, .002f, 15, .2f) \
    KNOB(p_amt, "Pitch Drop", "st", LIN, -48, 48, 0) KNOB(p_time, "Drop Time", "s", CUBE, .002f, 2, .05f) PCT(vel, "Touch", .6f) \
    KNOB(l_rate, "LFO Rate", "Hz", EXP, .02f, 30, 4) PICKS(l_sync, "LFO Sync", 0, SYNCS) PICKS(l_shape, "LFO Shape", 0, "Sine,Triangle,Fall,Rise,Square,Random,Drift") \
    PCT(l_pitch, "LFO to Pitch", 0) KNOB(l_cut, "LFO to Cutoff", "%", LIN, -1, 1, 0) PCT(l_amp, "LFO to Volume", 0) PCT(l_warp, "LFO to Shape", 0) PCT(l_pan, "LFO to Pan", 0) \
    KNOB(l_fade, "LFO Fade In", "s", CUBE, 0, 5, 0) PCT(vib, "Vibrato", 0) KNOB(vib_rate, "Vibrato Rate", "Hz", LIN, .5f, 9, 5.4f) \
    PICKS(mode, "Voices", 0, "Poly,Mono,Legato") KNOB(glide, "Glide", "s", CUBE, 0, 2, 0) \
    PICKS(chord, "Chord", 0, "Off,Octave,Fifth,Major,Minor,Sus 2,Sus 4,Major 7,Minor 7,Seventh,Major 9,Minor 9,Minor 11") \
    PICKS(arp, "Arp", 0, "Off,Up,Down,Up and down,Random,Repeat") PICKS(arp_rate, "Arp Rate", 3, "1/4,1/8,1/8 trip,1/16,1/16 trip,1/32") \
    KNOB(arp_oct, "Arp Octaves", "", WHOLE, 1, 4, 1) PCT(arp_gate, "Arp Length", .6f) PICKS(kit, "Drum Kit", 0, KITS) \
    PICKS(drive_type, "Drive Type", 0, "Warm,Tube,Hard,Fold,Fuzz") PCT(drive, "Drive", 0) PCT(crush, "Crush", 0) PCT(wow, "Wow", 0) PCT(dust, "Dust", 0) \
    KNOB(low, "Low", "dB", LIN, -12, 12, 0) KNOB(high, "High", "dB", LIN, -12, 12, 0) KNOB(locut, "Low Cut", "Hz", EXP, 10, 2000, 10) \
    PCT(chorus, "Chorus", 0) PCT(phaser, "Phaser", 0) PCT(delay, "Echo", 0) PICKS(d_time, "Echo Time", 3, ECHOES) PCT(d_fb, "Echo Repeats", .4f) PCT(d_tone, "Echo Tone", .5f) \
    PCT(rev, "Reverb", 0) PCT(rev_size, "Reverb Size", .6f) PCT(rev_tone, "Reverb Tone", .5f) PCT(shimmer, "Shimmer", 0) \
    PCT(pump, "Pump", 0) PICKS(pump_rate, "Pump Rate", 0, "1/4,1/2,1/8,1/16") PCT(glue, "Glue", 0) PCT(width, "Width", .5f) KNOB(volume, "Volume", "dB", DB, -36, 12, 0) \
    PCT(life, "Life", 0) PCT(strike, "Strike", 0) PICKS(strike_type, "Strike With", 0, "Click,Pick,Key,Breath,Thump,Chiff") PCT(spread, "Key Spread", 0) PCT(polish, "Polish", 0) \
    PCT(quake, "Impact", 0) KNOB(quake_len, "Impact Length", "s", CUBE, .05f, 5, .9f) KNOB(fall, "Fall Away", "st", LIN, 0, 36, 0) \
    PCT(speakers, "Small Speakers", 0) PCT(anchor, "Solid Lows", 0) \
    PICKS(thing, "Object", 0, THINGS) PCT(thing_level, "Object Level", .8f) PCT(thing_tone, "Object Tone", .5f) PCT(thing_ring, "Object Ring", .5f) \
    PICKS(roll, "Roll", 0, ROLLS) PCT(roll_len, "Roll Length", .5f) PCT(roll_accent, "Roll Accents", .5f) PCT(roll_move, "Roll Movement", 0) PCT(roll_swing, "Roll Swing", 0) \
    PCT(sub_clean, "Clean Sub", 0) \
    PICKS(growl, "Growl", 0, GROWLS) PCT(growl_open, "Mouth", .3f) PCT(growl_move, "LFO to Mouth", .6f) PCT(growl_bite, "Bite", .5f) PCT(growl_wide, "Growl Width", .4f) \
    PICKS(wob, "Wobble", 0, WOBBLES) PCT(wob_vary, "Wobble Variety", 0) \
    PICKS(stage, "Orchestra", 0, STAGE) PICKS(stage_how, "Playing", 0, STAGE_HOW) PCT(stage_level, "Orchestra Level", .8f) PCT(stage_tone, "Dynamics", .5f) \
    PCT(stage_size, "Section Size", .6f) PCT(stage_air, "Bow and Breath", .4f) PCT(stage_shake, "Section Vibrato", .5f) PCT(stage_ring, "Orchestra Ring", .5f) \
    PICKS(film, "Film", 0, FILM) PCT(film_level, "Film Level", .8f) PCT(film_tone, "Film Tone", .5f) PCT(film_weight, "Film Weight", .6f) PCT(film_grit, "Film Grit", .2f) \
    PICKS(film_time, "Film Length", 0, "Free,1/2 bar,1 bar,2 bars,4 bars,8 bars") KNOB(film_len, "Film Seconds", "s", CUBE, .1f, 30, 3)

namespace K {
enum {
#define X(id, ...) id,
    SYNTH_KNOBS
#undef X
    COUNT
};
}

// ── Beatmaker's knobs: the eight on its front, the kit, the bass, then three for each pad ──
// Songs save them by position: only ever add at the end.
#define BEAT_KITS "Analog,Club,Trap,Drill,Phonk,Boom bap,Lo-fi,House,Techno,Afrobeats,Amapiano,Jungle,Garage,Reggaeton"
#define BEAT_PADS(P) P(kick, "Kick", .8f) P(rim, "Rim", .7f) P(snare, "Snare", .8f) P(clap, "Clap", .8f) P(snap, "Snap", .7f) P(lotom, "Low Tom", .7f) \
    P(hat, "Hat", .7f) P(perc, "Perc", .7f) P(shaker, "Shaker", .6f) P(tom, "Tom", .7f) P(open, "Open Hat", .65f) P(cymbal, "Cymbal", .6f)
#define BEAT_PAD(v, V, lvl) KNOB(v##_tune, V " Tune", "st", LIN, -12, 12, 0) PCT(v##_decay, V " Decay", .5f) PCT(v##_level, V " Level", lvl)
#define BEAT_KNOBS \
    PICKS(preset, "Preset", 0, "") PCT(punch, "Punch", .5f) PCT(snap_amt, "Snap", .5f) PCT(body, "Body", .5f) PCT(air, "Air", .5f) \
    PCT(drive, "Drive", .15f) KNOB(glide, "Bass Glide", "s", CUBE, 0, .6f, .06f) PCT(tone, "Bass Tone", .5f) PCT(room, "Room", .12f) \
    PICKS(layout, "Layout", 0, "Kit and bass,Kit only,Bass only") PICKS(kit, "Kit", 0, BEAT_KITS) KNOB(d_level, "Drum Level", "dB", DB, -24, 6, 0) \
    PCT(width, "Width", .5f) KNOB(volume, "Volume", "dB", DB, -36, 12, 0) \
    PICKS(b_type, "Bass", 0, "808,Sub,Reese,Acid,Donk,Log drum") PICKS(b_oct, "Bass Octave", 1, "-3,-2,-1,0,+1") PICKS(b_slide, "Slide", 0, "When held,Always") \
    KNOB(b_level, "Bass Level", "dB", DB, -24, 6, 0) PCT(duck, "Kick Duck", .3f) \
    KNOB(b_decay, "Bass Decay", "s", CUBE, .05f, 8, 1.6f) PCT(b_sus, "Bass Sustain", 0) KNOB(b_punch, "Bass Punch", "st", LIN, 0, 36, 12) \
    PCT(b_res, "Bass Resonance", .2f) PCT(b_env, "Bass Filter Env", .35f) \
    BEAT_PADS(BEAT_PAD)

namespace BK {
enum {
#define X(id, ...) id,
    BEAT_KNOBS
#undef X
    COUNT
};
}
