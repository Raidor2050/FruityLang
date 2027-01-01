// Reads plugins.txt (packed into the DLL) into Def, and writes it back out as JSON for FruityLang.
#include "defs.h"
#include "says.h"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <map>
#include <sstream>

static std::vector<std::string> cut(const std::string& s, char by) {
    std::vector<std::string> out;
    std::string one;
    std::istringstream in(s);
    while (std::getline(in, one, by)) {
        size_t a = one.find_first_not_of(" \t\r"), b = one.find_last_not_of(" \t\r");
        out.push_back(a == std::string::npos ? "" : one.substr(a, b - a + 1));
    }
    return out;
}

float Param::value(double n) const {
    n = n < 0 ? 0 : n > 1 ? 1 : n;
    switch (kind) {
        case EXP: return (float)(lo * std::pow((double)hi / lo, n));
        case CUBE: return (float)(lo + (hi - lo) * n * n * n);
        case WHOLE: return (float)std::round(lo + (hi - lo) * n);
        case LIST: return (float)std::round(n * (count > 1 ? count - 1 : 0));
        default: return (float)(lo + (hi - lo) * n);
    }
}
double Param::norm(float v) const {
    double n;
    switch (kind) {
        case EXP: n = std::log((double)v / lo) / std::log((double)hi / lo); break;
        case CUBE: n = std::cbrt((v - lo) / (hi - lo)); break;
        case LIST: n = count > 1 ? (double)v / (count - 1) : 0; break;
        default: n = (v - lo) / (hi - lo);
    }
    return n < 0 ? 0 : n > 1 ? 1 : n;
}
std::string Param::text(double n) const {
    char s[64];
    float v = value(n);
    if (kind == LIST) return (size_t)v < names.size() ? names[(size_t)v] : "";
    if (!strcmp(unit, "%")) snprintf(s, sizeof s, "%.0f%%", v * 100);
    else if (!strcmp(unit, "Hz")) snprintf(s, sizeof s, v >= 1000 ? "%.2f kHz" : v >= 20 ? "%.0f Hz" : "%.2f Hz", v >= 1000 ? v / 1000 : v);
    else if (!strcmp(unit, "s")) snprintf(s, sizeof s, v < 1 ? "%.0f ms" : "%.2f s", v < 1 ? v * 1000 : v);
    else if (kind == WHOLE) snprintf(s, sizeof s, "%.0f%s%s", v, *unit ? " " : "", unit);
    else snprintf(s, sizeof s, "%.1f%s%s", v, *unit ? " " : "", unit);
    return s;
}
float Param::parse(const std::string& s) const {
    if (kind == LIST)
        for (size_t i = 0; i < names.size(); i++)
            if (names[i] == s) return (float)i;
    float v = (float)atof(s.c_str());
    size_t end = s.find_last_not_of(" \t");
    if (!strcmp(unit, "Hz") && end != std::string::npos && s[end] == 'k') v *= 1000;
    return v;
}

int Def::find(const std::string& id) const {
    for (size_t i = 0; i < params->size(); i++)
        if (id == (*params)[i].id) return (int)i;
    return -1;
}

std::string Def::says(int i) const {
    static const char* roles[] = {"synth", "halo", "boomerang", "juicer", "pulp", "breather", "drift", "timepeel", "takeone", "beatmaker", "paring", "grip", "coldpress", "voicenox", "dopamine", "pitch"};
    auto& all = knob_says();
    if (role == SYNTH && i >= K::m1 && i < K::m1 + (int)macros.size()) {  // a macro: what it moves
        std::string o;
        for (auto& [k, far] : macros[i - K::m1].moves) o += (o.empty() ? far > 0 ? "Turns up " : "Turns down " : far > 0 ? ", " : ", less ") + std::string((*params)[k].name);
        return o;
    }
    std::string id = (*params)[i].id;
    for (const std::string& key : {role == SYNTH ? id : std::string(roles[role]) + ":" + id, ":" + id}) if (auto at = all.find(key); at != all.end()) return at->second;
    return "";
}

static void finish(std::vector<Param>& ps) {
    for (Param& p : ps) {
        if (p.kind == LIST) p.names = cut(p.choices, ','), p.count = (int)p.names.size();
        if (p.kind == WHOLE) p.count = (int)(p.hi - p.lo) + 1;
    }
}

#define X(id, name, unit, kind, lo, hi, def, all) {#id, name, unit, kind, (float)(lo), (float)(hi), (float)(def), all},
static std::vector<Param>& synth_knobs() {
    static std::vector<Param> ps{SYNTH_KNOBS};
    return ps;
}
#undef X

static std::vector<Param>& effect_knobs(Def::Role role);
#define X(id, name, unit, kind, lo, hi, def, all) {#id, name, unit, kind, (float)(lo), (float)(hi), (float)(def), all},
static std::vector<Param>& beat_knobs() {
    static std::vector<Param> ps{BEAT_KNOBS};
    return ps;
}
#undef X

static void put(const Def& d, Preset& p, const std::string& words) {
    std::istringstream in(words);
    std::string word;
    while (in >> word) {
        size_t eq = word.find('=');
        if (eq == std::string::npos) continue;
        std::string id = word.substr(0, eq), v = word.substr(eq + 1);
        for (char& c : v) if (c == '_') c = ' ';
        if (d.role == Def::TIMEPEEL && (id == "time" || id == "speed" || id == "gate")) {  // 32 steps: a short list goes round, "0,-1" ends on its last
            auto steps = cut(v, ',');
            int at = d.find(id == "time" ? "t1" : id == "speed" ? "r1" : "v1"), many = (int)steps.size();
            bool stays = many % 4 != 0;
            for (int i = 0; i < 32; i++) p.norm[at + i] = (float)(*d.params)[at + i].norm((float)atof(steps[stays ? std::min(i, many - 1) : i % many].c_str()));
            continue;
        }
        int i = d.find(id);
        if (i > 0) p.norm[i] = (float)(*d.params)[i].norm((*d.params)[i].parse(v));
        else fprintf(stderr, "%s / %s: no knob called %s\n", d.name.c_str(), p.name.c_str(), id.c_str());
    }
}

// plugins.txt: "@ id | name | role | genre | tag | line | look", then "* macro = knob+0.5 …",
// "= words shared by the presets below", then "group | preset | words"
static std::vector<Def> read() {
    size_t size;
    const char* text = resource(1, size);
    std::vector<Def> out;
    std::vector<std::string> lines = cut(std::string(text, size), '\n');
    std::map<std::string, std::string> kits;
    std::string shared;
    static const char* roles[] = {"synth", "halo", "boomerang", "juicer", "pulp", "breather", "drift", "timepeel", "takeone", "beatmaker", "paring", "grip", "coldpress", "voicenox", "dopamine", "pitch"};
    for (const std::string& l : lines) {
        if (l.empty() || l[0] == '#') continue;
        auto w = cut(l.substr(1), '|');
        if (l[0] == '@' && w.size() >= 7) {
            Def d;
            d.index = (int)out.size(), d.id = w[0], d.name = w[1], d.genre = w[3], d.tag = w[4], d.line = w[5], d.look = w[6];
            for (char& c : d.tag) if (c == '/') c = '|';
            for (int r = 0; r < (int)std::size(roles); r++) if (w[2] == roles[r]) d.role = (Def::Role)r;
            d.params = d.role == Def::SYNTH ? &synth_knobs() : d.role == Def::BEATMAKER ? &beat_knobs() : d.role == Def::VOICENOX ? &voicenox_knobs() : d.role == Def::DOPAMINE ? &dopamine_knobs() : d.role == Def::PITCH ? &pitch_knobs() : &effect_knobs(d.role);
            finish(*d.params), d.stays = d.role == Def::VOICENOX || d.role == Def::PITCH ? d.find("live") : -1;
            out.push_back(d), shared.clear();
        } else if (out.empty()) continue;
        else if (l[0] == '=') shared = l.substr(1);
        else if (l[0] == '*') {
            Macro m;
            size_t eq = l.find('=');
            auto head = cut(l.substr(1, eq - 1), ':');
            m.name = head[0], m.def = head.size() > 1 ? (float)atof(head[1].c_str()) : 0;
            std::istringstream in(l.substr(eq + 1));
            std::string word;
            while (in >> word) {
                size_t at = word.find_first_of("+-");
                int i = at == std::string::npos ? -1 : out.back().find(word.substr(0, at));
                if (i >= 0) m.moves.push_back({i, (float)atof(word.c_str() + at)});
                else fprintf(stderr, "%s: no knob for %s\n", m.name.c_str(), word.c_str());
            }
            out.back().macros.push_back(m);
        } else {
            Def& d = out.back();
            w = cut(l, '|');
            if (w.size() < 2) continue;
            Preset p;
            p.group = w[0], p.name = w[1];
            for (const Param& k : *d.params) p.norm.push_back((float)k.norm(k.def));
            for (size_t i = 0; i < d.macros.size(); i++) p.norm[K::m1 + i] = d.macros[i].def;
            put(d, p, shared);
            if (w.size() > 2) put(d, p, w[2]);
            d.presets.push_back(p);
        }
    }
    return out;
}

std::vector<Def>& plugins() {
    static std::vector<Def> all = read();
    return all;
}

// ── the effects' own knobs ─────────────────────────────────────────────────
#define X(id, name, unit, kind, lo, hi, def, all) {#id, name, unit, kind, (float)(lo), (float)(hi), (float)(def), all},
#define PRE PICKS(preset, "Preset", 0, "")
static std::vector<Param>& effect_knobs(Def::Role role) {
    static std::vector<Param> halo{
        PRE PCT(mix, "Mix", .35f) PCT(size, "Size", .6f) KNOB(decay, "Decay", "s", EXP, .2f, 30, 3.5f) KNOB(pre, "Pre-delay", "s", CUBE, 0, .25f, .012f)
        PCT(tone, "Tone", .55f) KNOB(locut, "Low Cut", "Hz", EXP, 20, 1000, 120) PCT(shimmer, "Shimmer", 0) PCT(move, "Movement", .4f)
        PCT(duck, "Duck", 0) PCT(width, "Width", 1) PICKS(freeze, "Freeze", 0, "Off,On")};
    static std::vector<Param> boom{
        PRE PCT(mix, "Mix", .3f) PICKS(time, "Time", 3, ECHOES) PICKS(time_r, "Time Right", 0, "Same," ECHOES) PCT(fb, "Repeats", .45f)
        PCT(tone, "Tone", .55f) PCT(grit, "Grit", .1f) PCT(wow, "Wow", .1f) PCT(cross, "Ping Pong", 1) PCT(back, "Backwards", 0) PCT(smear, "Smear", 0) PCT(duck, "Duck", .2f)};
    static std::vector<Param> juicer{
        PRE PCT(juice, "Juice", .4f) PCT(low, "Low", .5f) PCT(mid, "Mid", .5f) PCT(high, "High", .5f) PCT(speed, "Speed", .5f)
        PCT(clip, "Clip", .2f) PCT(width, "Width", .5f) PCT(mono, "Mono Bass", 0) PCT(mix, "Mix", 1) KNOB(out, "Output", "dB", DB, -24, 12, 0)};
    static std::vector<Param> paring{
        PRE KNOB(locut, "Low Cut", "Hz", EXP, 10, 1000, 10) KNOB(low, "Low", "dB", DB, -15, 15, 0) KNOB(body, "Body", "dB", DB, -15, 15, 0) KNOB(mid, "Middle", "dB", DB, -15, 15, 0)
        KNOB(bite, "Bite", "dB", DB, -15, 15, 0) KNOB(air, "Air", "dB", DB, -15, 15, 0) KNOB(hicut, "High Cut", "Hz", EXP, 1000, 22000, 22000) KNOB(out, "Output", "dB", DB, -24, 12, 0)
        KNOB(low_f, "Low At", "Hz", EXP, 30, 400, 90) KNOB(body_f, "Body At", "Hz", EXP, 80, 1200, 300) KNOB(mid_f, "Middle At", "Hz", EXP, 250, 5000, 1000) KNOB(bite_f, "Bite At", "Hz", EXP, 1000, 12000, 3500)
        KNOB(air_f, "Air At", "Hz", EXP, 3000, 18000, 10000) KNOB(body_q, "Body Focus", "", EXP, .3f, 10, 1) KNOB(mid_q, "Middle Focus", "", EXP, .3f, 10, 1) KNOB(bite_q, "Bite Focus", "", EXP, .3f, 10, 1)};
    static std::vector<Param> grip{
        PRE KNOB(at, "Threshold", "dB", DB, -50, 0, -18) KNOB(ratio, "Ratio", ":1", EXP, 1, 20, 3) KNOB(attack, "Attack", "s", EXP, .0002f, .1f, .01f) KNOB(release, "Release", "s", EXP, .02f, 1.5f, .15f)
        KNOB(knee, "Knee", "dB", LIN, 0, 24, 8) PCT(makeup, "Make-up", .5f) KNOB(hear, "Ignore Below", "Hz", EXP, 20, 500, 20) PCT(mix, "Mix", 1) KNOB(out, "Output", "dB", DB, -24, 12, 0)};
    static std::vector<Param> coldpress{
        PRE KNOB(push, "Push", "dB", DB, 0, 18, 4) KNOB(top, "Ceiling", "dB", DB, -6, 0, -1) PCT(glue, "Glue", .25f) PCT(warm, "Warmth", .2f) KNOB(low, "Low", "dB", DB, -6, 6, 0)
        KNOB(high, "High", "dB", DB, -6, 6, 0) PCT(width, "Width", .5f) PCT(mono, "Mono Bass", .5f) PCT(speed, "Speed", .5f)};
    static std::vector<Param> pulp{
        PRE PICKS(type, "Type", 0, "Warm,Tube,Hard,Fold,Fuzz,Rectify") PCT(drive, "Drive", .4f) PCT(bias, "Bias", 0) PCT(bits, "Crush", 0) PCT(rate, "Downsample", 0)
        KNOB(locut, "Low Cut", "Hz", EXP, 20, 1000, 20) KNOB(hicut, "High Cut", "Hz", EXP, 500, 20000, 20000) PCT(mix, "Mix", 1) KNOB(out, "Output", "dB", DB, -24, 12, 0)};
    static std::vector<Param> breather{
        PRE PCT(depth, "Depth", .8f) PICKS(rate, "Rate", 0, "1/4,1/2,1 bar,1/8,1/8 trip,1/16") PCT(hold, "Hold", .1f) PCT(curve, "Curve", .5f) KNOB(shift, "Shift", "%", LIN, -.5f, .5f, 0)
        PCT(low, "Lows Only", 0) PCT(dark, "Darken", 0) PCT(smooth, "Smooth", .2f) PCT(mix, "Mix", 1)};
    static std::vector<Param> drift{
        PRE PCT(mix, "Mix", .5f) PCT(chorus, "Chorus", .4f) KNOB(rate, "Rate", "Hz", EXP, .05f, 8, .6f) PCT(wow, "Wow", 0) PCT(flutter, "Flutter", 0) PCT(phaser, "Phaser", 0)
        PCT(age, "Age", 0) PCT(dust, "Dust", 0) PCT(width, "Width", .6f) KNOB(out, "Output", "dB", DB, -24, 12, 0)};
// each step: how far to jump back (in steps; -1 carries on), how fast it runs from there, and how loud
#define T1(n) KNOB(t##n, "Back " #n, "", WHOLE, -1, 32, 0)
#define R1(n) KNOB(r##n, "Speed " #n, "%", LIN, -1, 1, 1)
#define V1(n) PCT(v##n, "Volume " #n, 1)
#define S32(s) s(1) s(2) s(3) s(4) s(5) s(6) s(7) s(8) s(9) s(10) s(11) s(12) s(13) s(14) s(15) s(16) \
    s(17) s(18) s(19) s(20) s(21) s(22) s(23) s(24) s(25) s(26) s(27) s(28) s(29) s(30) s(31) s(32)
    static std::vector<Param> peel{
        PRE PCT(mix, "Mix", 1) PICKS(length, "Length", 1, "1/2 bar,1 bar,2 bars") PCT(time_amt, "Time", 1) PCT(gate_amt, "Volume", 1) PCT(smooth, "Smooth", .15f)
        PCT(tone, "Tape Tone", 0) KNOB(swing, "Swing", "%", LIN, 0, .5f, 0) PICKS(hold, "Hold", 0, "Off,On") KNOB(out, "Output", "dB", DB, -24, 12, 0)
        S32(T1) S32(R1) S32(V1)};
    static std::vector<Param> take{
        PRE PICKS(rec, "Record", 0, "Off,On") PICKS(follow, "With FL", 0, "Off,On") PICKS(grab, "Last Minute", 0, "Off,On") KNOB(gain, "Gain", "dB", DB, -24, 24, 0)
        PCT(gate, "Gate", 0) KNOB(locut, "Low Cut", "Hz", EXP, 20, 400, 80) PCT(deess, "De-ess", 0) PCT(level, "Level", 0) PCT(warm, "Warmth", 0) PCT(air, "Air", 0)
        PCT(room, "Room", 0) PICKS(print, "Print FX", 1, "Off,On") PICKS(monitor, "Monitor", 1, "Off,On")};
    switch (role) {
        case Def::HALO: return halo;
        case Def::BOOMERANG: return boom;
        case Def::JUICER: return juicer;
        case Def::PARING: return paring;
        case Def::GRIP: return grip;
        case Def::COLDPRESS: return coldpress;
        case Def::PULP: return pulp;
        case Def::BREATHER: return breather;
        case Def::DRIFT: return drift;
        case Def::TIMEPEEL: return peel;
        default: return take;
    }
}
#undef X

// ── as JSON ─────────────────────────────────────────────────────────────────
static std::string quoted(const std::string& s) {
    std::string o = "\"";
    for (char c : s) {
        if (c == '"' || c == '\\') o += '\\';
        o += c;
    }
    return o + "\"";
}
static std::string num(double v) {
    char s[32];
    snprintf(s, sizeof s, "%.6g", v);
    return s;
}
std::string describe() {
    static const char* kinds[] = {"lin", "exp", "cube", "int", "list", "db"};
    std::string o = "{\"plugins\":[";
    for (const Def& d : plugins()) {
        if (d.index) o += ",";
        o += "\n{\"id\":" + quoted(d.id) + ",\"name\":" + quoted(d.name) + ",\"kind\":" + (d.effect() ? "\"effect\"" : "\"instrument\"") + ",\"genre\":" + quoted(d.genre) +
             ",\"tag\":" + quoted(d.tag) + ",\"line\":" + quoted(d.line) + ",\"look\":" + quoted(d.look) + ",\"params\":[";
        for (size_t i = 0; i < d.params->size(); i++) {
            const Param& p = (*d.params)[i];
            std::string name = p.name;
            if (d.role == Def::SYNTH && (int)i >= K::m1 && (int)i < K::m1 + (int)d.macros.size()) name = d.macros[i - K::m1].name;
            o += (i ? "," : "") + std::string("{\"id\":") + quoted(p.id) + ",\"name\":" + quoted(name) + ",\"unit\":" + quoted(p.unit) + ",\"kind\":\"" + kinds[p.kind] +
                 "\",\"lo\":" + num(p.lo) + ",\"hi\":" + num(p.hi) + ",\"def\":" + num(p.norm(p.def)) + (d.says((int)i).empty() ? "" : ",\"says\":" + quoted(d.says((int)i))) + (p.kind == LIST && i ? ",\"list\":" + quoted(p.choices) : "") + "}";
        }
        o += "],\"macros\":" + std::to_string(d.macros.size()) + ",\"presets\":[";
        for (size_t i = 0; i < d.presets.size(); i++) {
            const Preset& p = d.presets[i];
            o += (i ? "," : "") + std::string("{\"name\":") + quoted(p.name) + ",\"group\":" + quoted(p.group) + ",\"v\":{";
            bool any = false;
            for (size_t k = 1; k < p.norm.size(); k++) {
                double was = (*d.params)[k].norm((*d.params)[k].def);
                if (std::fabs(p.norm[k] - was) > 1e-6) o += (any ? "," : "") + quoted((*d.params)[k].id) + ":" + num(p.norm[k]), any = true;
            }
            o += "}}";
        }
        o += "]}";
    }
    return o + "]}";
}
