// Pitch: puts what was sung on the note, or anywhere else.
#include "dsp.h"
#include "engine.h"
#include "fx.h"
#include "simd.h"
#include "voice.h"

// Songs save them by position: only ever add at the end. These lists are complete from the start
#define PITCH_HARMONY "Off,Third up,Third down,Fourth up,Fourth down,Fifth up,Fifth down,Sixth up,Octave up,Octave down,Two octaves up"
#define PITCH_KNOBS \
    PICKS(preset, "Preset", 0, "") PCT(tune, "Correct", .8f) PCT(speed, "Speed", .5f) PICKS(key, "Key", 0, "C,C#,D,D#,E,F,F#,G,G#,A,A#,B") \
    PICKS(scale, "Scale", 0, "Chromatic,Major,Minor,Major pentatonic,Minor pentatonic,Harmonic minor,Blues,Dorian,Mixolydian,My notes") \
    KNOB(shift, "Pitch", "st", LIN, -24, 24, 0) KNOB(formant, "Formant", "st", LIN, -12, 12, 0) PICKS(harm, "Harmony", 0, PITCH_HARMONY) PCT(mix, "Mix", 1) \
    PCT(vib, "Keep Vibrato", .8f) PCT(human, "Human", .2f) PCT(flex, "Leave Near", 0) KNOB(fine, "Fine", "ct", LIN, -100, 100, 0) KNOB(ref, "Tuning", "Hz", LIN, 420, 460, 440) \
    PICKS(n0, "C", 1, "Off,On") PICKS(n1, "C#", 1, "Off,On") PICKS(n2, "D", 1, "Off,On") PICKS(n3, "D#", 1, "Off,On") PICKS(n4, "E", 1, "Off,On") PICKS(n5, "F", 1, "Off,On") PICKS(n6, "F#", 1, "Off,On") PICKS(n7, "G", 1, "Off,On") PICKS(n8, "G#", 1, "Off,On") PICKS(n9, "A", 1, "Off,On") PICKS(n10, "A#", 1, "Off,On") PICKS(n11, "B", 1, "Off,On") \
    PICKS(source, "Source", 0, "Voice,Low voice,Instrument,Anything") PCT(h_level, "Harmony Level", .5f) PICKS(harm2, "Harmony Two", 0, PITCH_HARMONY) \
    PCT(h_wide, "Harmony Width", .7f) PCT(twin, "Double", 0) \
    KNOB(v_depth, "Vibrato", "ct", LIN, 0, 200, 0) KNOB(v_rate, "Vibrato Rate", "Hz", LIN, 2, 10, 5.5f) KNOB(v_wait, "Vibrato Delay", "s", CUBE, 0, 2, .25f) \
    KNOB(glide, "Glide", "s", CUBE, 0, 1, 0) PICKS(robot, "Robot", 0, "Off,One note,The key") KNOB(r_note, "Robot Note", "", WHOLE, 24, 84, 48) PCT(whisper, "Whisper", 0) \
    PICKS(steps, "Steps", 0, "Off,Octaves,Fifths,Climb,Fall,Trill,Dice") PICKS(s_rate, "Step Rate", 5, ECHOES) PCT(tape, "Tape Stop", 0) PCT(grit, "Grit", 0) \
    KNOB(out, "Output", "dB", DB, -24, 12, 0) PICKS(live, "Live", 0, "Off,On")
namespace PK { enum {
#define X(id, ...) id,
    PITCH_KNOBS
#undef X
    COUNT }; }

#define X(id, name, unit, kind, lo, hi, def, all) {#id, name, unit, kind, (float)(lo), (float)(hi), (float)(def), all},
std::vector<Param>& pitch_knobs() {
    static std::vector<Param> ps{PITCH_KNOBS};
    return ps;
}
#undef X

namespace {
constexpr int MY_NOTES = 9;
using Ear = FinderOf<1024, 330>;

// ── scales ───────────────────────────────────────────────────────────────────
struct Scale {  // bit n of a mask: n semitones above its key
    int mask = 0xFFF, key = 0, home = 0xAB5, home_key = 0;  // what may be sung, and seven notes to build harmonies from
    bool minor = false;
    void set(int kind, int k, int mine) {
        static constexpr int MASK[9] = {0xFFF, 0xAB5, 0x5AD, 0x295, 0x4A9, 0x9AD, 0x4E9, 0x6AD, 0x6B5};
        static constexpr int HOME[9] = {0xAB5, 0xAB5, 0x5AD, 0xAB5, 0x5AD, 0x9AD, 0x5AD, 0x6AD, 0x6B5};
        home_key = k;
        if (kind != MY_NOTES) { mask = MASK[kind], key = k, home = HOME[kind], minor = home >> 3 & 1; return; }
        mask = mine ? mine : 0xFFF, key = 0, home = 0xAB5;
        int best = -1;
        for (int i = 0; i < 12; i++) {  // the major scale that holds most of them. Of equals: this key's, then its minor's
            int fits = 0;
            for (int n = 0; n < 12; n++) fits += mask >> n & 1 && home >> ((n - i + 12) % 12) & 1;
            fits = fits * 4 + (i == k ? 2 : i == (k + 3) % 12 ? 1 : 0);
            if (fits > best) best = fits, home_key = i;
        }
        minor = mask >> ((k + 3) % 12) & 1 && !(mask >> ((k + 4) % 12) & 1);
    }
    static bool in(int mask, int key, int note) { return mask >> ((note - key + 240) % 12) & 1; }
    static int nearest(float v, int mask, int key) {
        int best = (int)std::lround(v);
        float far = 99;
        for (int k = (int)std::floor(v) - 6; k <= (int)std::floor(v) + 7; k++) if (in(mask, key, k) && std::fabs(k - v) < far) far = std::fabs(k - v), best = k;
        return best;
    }
    int climb(int note, int steps) const {  // so many notes up (or down) the scale
        int k = nearest((float)note, home, home_key), way = steps < 0 ? -1 : 1;
        for (int left = steps * way; left;) if (k += way, in(home, home_key, k)) left--;
        return k;
    }
    float harmony(int kind, int note) const {  // how far to that singer's note
        static constexpr int STEPS[11] = {0, 2, -2, 3, -3, 4, -4, 5, 0, 0, 0};
        if (kind >= 8) return kind == 8 ? 12.f : kind == 9 ? -12.f : 24.f;
        return kind ? (float)(climb(note, STEPS[kind]) - note) : 0;
    }
};

// ── from what was heard to what should have been sung ────────────────────────
struct Tone { float T = 300, y = 60, vib = 0, iv[2]{}; int note = 60; bool voiced = false, same = true; };
struct Wish { float amount = 0, speed = 0, keep = 0, human = 0, flex = 0, glide = 0, ref = 440, shift = 0, v_depth = 0, v_rate = 5, v_wait = 0; int kinds[2]{}, ahead = 0; bool holds = false; Scale scale; };
struct Reading { float p = 60, T = 300, rms = 0, least = 1; bool voiced = false; };
struct Singer {
    Reading raw[32];
    int64_t k = 0;
    float young = 1, c = 60, q = 60, p1 = 60, offs = 0, target = 60, slide = 60, near = 1, off = 0, iv[2]{}, past[16]{}, age = 0, held = 0, phase = 0, deep = 0, T = 300;
    int n = 0, away = 0, gone = 999, count = 0, at = 0;
    bool sings = false;
    void clear() { *this = {}; }
    const Reading& back(int i) const { return raw[(k - i) & 31]; }
    bool sung(int i, int ahead) const {  // was it a note, so many readings ago? Later ones may say so, or take it back
        const Reading& r = back(i);
        if (r.voiced) {
            if (!ahead) return true;
            return back(i + 1).voiced || (back(i - 1).voiced && (ahead < 2 || back(i - 2).voiced));
        }
        for (int j = 1; j <= ahead; j++) if (const Reading& l = back(i - j); l.voiced && r.least < .45f && r.rms > l.rms * .25f) return true;
        return false;
    }
    float pitch(int i, int ahead) const {  // without the odd stray one
        float v[5];
        int m = 0;
        for (int j = i + 2; j >= i - std::min(ahead, 2); j--) if (back(j).voiced) v[m++] = back(j).p;
        if (!m) { for (int j = 1; j <= ahead; j++) if (back(i - j).voiced) return back(i - j).p; return p1; }
        std::sort(v, v + m);
        float mid = v[m / 2];
        return back(i).voiced && std::fabs(back(i).p - mid) < .8f ? back(i).p : mid;
    }
    Tone step(const Ear& f, float dt, float rate, float quiet, const Wish& w) {
        Reading r;
        r.voiced = f.voiced, r.rms = f.rms, r.T = f.tau * f.down, r.p = 69 + 12 * std::log2(rate / r.T / w.ref);
        if (f.rms > 3e-4f) for (int i = f.low; i <= f.top; i++) r.least = std::fmin(r.least, f.d[i]);
        raw[++k & 31] = r;
        int i = w.ahead;
        bool on = sung(i, i);
        if (!on && w.holds && back(i).rms > 1e-3f && (gone < 60 || sung(0, 0))) on = true;  // an instrument: all of it has a pitch
        sings = on;
        if (!on) {
            gone++, held = 0, deep = 0, off *= .9f;
            return {quiet, slide, 0, {iv[0], iv[1]}, (int)target, false, true};
        }
        bool real = sung(i, i);
        float p = real ? pitch(i, i) : sung(0, 0) ? pitch(0, 0) : p1;
        T = rate / (w.ref * std::exp2((p - 69) / 12));
        float lead = i && sung(0, 0) && back(0).voiced && std::fabs(back(0).p - p) < 7 ? back(0).p : p;  // what is coming already counts
        bool fresh = gone * dt > .05f || !n, next = fresh;
        if (real) gone = 0; else gone++;
        p1 = p;
        if (fresh) { c = q = lead, n = away = 0; for (float& v : past) v = lead; }
        n++, young = 1 - clamp(n * dt * 5 - .25f, 0, 1), c += (lead - c) * std::fmax(n < 4 ? 1.f / n : 0, 1 - std::exp(-dt / (.16f - .13f * young))),  // young, it is still on its way to the note; later it may swing around it
            q += (lead - q) * (1 - std::exp(-dt / .03f));
        away = std::fabs(q - c) > .6f ? away + 1 : 0;
        if (away * dt > .03f) c = q, n = 5, away = 0;  // a new note, not vibrato
        if (std::fabs(lead - past[(at - 4) & 15]) > 45 * dt * 4) c = q = lead, n = 1, away = 0;  // on its way there: the note begins where the slide ends
        past[at++ & 15] = lead, count = fresh ? 0 : count + 1;
        if (n * dt < .3f && count >= 10) {  // it holds still: that is the note, whatever the first readings said
            float lo = lead, hi = lead, sum = 0;
            for (int j = 1; j <= 10; j++) { float v = past[(at - j) & 15]; lo = std::fmin(lo, v), hi = std::fmax(hi, v), sum += v; }
            if (hi - lo < .05f) c = q = sum * .1f;
        }
        const Scale& s = w.scale;
        float hard = clamp((w.speed - .7f) / .3f, 0, 1), src = mix(c, lead, std::fmax(hard * (1 - w.keep), .6f * young));
        int to = Scale::nearest(src, s.mask, s.key);
        if (fresh || !Scale::in(s.mask, s.key, (int)target) || std::fabs(to - src) + (n * dt < .1f ? .03f : age > .15f ? .14f : .1f) < std::fabs(target - src)) next |= to != (int)target, target = (float)to;
        if (fresh && (gone * dt > .25f || w.glide < .001f)) slide = target;
        if (next) age = held = 0;
        age += dt, held += dt;
        slide += (target - slide) * (w.glide < .001f ? 1 : 1 - std::exp(-dt * 3 / w.glide));
        // how much of the way to go: notes that are close already may stay, long ones are not held so tightly
        float way = target - c, edge = w.flex * .45f, t = edge > .001f ? clamp((std::fabs(way) / edge - .8f) * 2.5f, 0, 1) : 1, lazy = w.human * clamp((held - .25f) / .75f, 0, 1);
        t = t * t * (3 - 2 * t), near = fresh ? t : near + (t - near) * (1 - std::exp(-dt / .04f));
        way *= near * (1 - .3f * lazy);
        float slow = .17f * (1 - w.speed) * (1 - w.speed) * (1 + 2 * lazy);
        if (fresh) offs = way * .5f;
        offs += (way - offs) * (slow < .0005f ? 1 : 1 - std::exp(-dt / slow));
        // wobble around the note: what is vibrato may stay, and while a note is still being reached a slow hand lets it
        float snap = clamp((w.speed - .5f) * 2, 0, 1), calm = clamp(age / .15f, 0, 1);
        snap = std::fmax(snap * snap * (3 - 2 * snap), clamp(w.glide * 25, 0, 1)), calm = calm * calm * (3 - 2 * calm);
        float flat = mix(snap, (1 - w.keep) * clamp(w.speed * 1.6f, 0, 1) * (1 - lazy), calm) * near;
        float y = p + w.amount * clamp(offs + slide - target - flat * (p - c), -24, 24);
        off = target - p;
        for (int h = 0; h < 2; h++) if (w.kinds[h]) { float d = s.harmony(w.kinds[h], (int)std::lround(target + w.shift)); iv[h] = fresh || std::fabs(d - iv[h]) > 6 ? d : iv[h] + (d - iv[h]) * (1 - std::exp(-dt / .025f)); }
        float full = clamp((age - w.v_wait) / .3f, 0, 1);
        if (deep < 1e-4f) phase = 0;
        deep += (full * full * (3 - 2 * full) - deep) * (1 - std::exp(-dt / .03f));
        phase += w.v_rate * dt, phase -= std::floor(phase);
        return {T, y, std::sin(TAU * phase) * deep * w.v_depth, {iv[0], iv[1]}, (int)target, true, w.amount < .002f};
    }
};

// ── pieces of a voice, laid down again ───────────────────────────────────────
struct Fine {  // the sinc of Tables, at any width: reading faster than it was sung mustn't fold the top back down
    static constexpr int STEPS = 256;
    float k[4 * STEPS + STEPS + 2]{};
    Fine() { for (int i = 0; i <= 4 * STEPS; i++) { float x = i / (float)STEPS; k[i] = (i ? std::sin(PI * x) / (PI * x) : 1) * (.5f + .5f * std::cos(PI * std::fmin(1, x / 4.2f))); } }
    float read(const Kept& from, double p, float f) const {
        float back = 1 / f, o = 0, sum = 0;
        int64_t a = (int64_t)std::ceil(p - 4 * f), b = (int64_t)std::floor(p + 4 * f);
        float x = (float)((double)a - p) * back * STEPS, by = back * STEPS;
        for (int64_t i = a; i <= b; i++, x += by) { float g = k[(int)(std::fabs(x) + .5f)]; o += from.at(i) * g, sum += g; }
        return o / sum;
    }
};
const Fine& fine() { static const Fine f; return f; }

struct Piece { double s = 0, a = 0; float l = 1, r = 1, f = 1, g = 1; };  // laid at s, taken from a; its halves, how fast it is read, how loud
struct Part { int harm = -1; float cents = 0, loose = 0; int key = -1; }; // who it is: a harmony, a double, a robot's note
struct Mouth {
    static constexpr int N = 32;
    Piece p[N];
    int first = 0, last = 0;
    double next = 0, off = 0, slip = 0, held = -1e18, keep = 0;
    float top = 0, held_to = 1, cap = 1, moved = 0, heard = 0, made = 0, even = 1, far = 0, lean = 0, reach = 1, wander = 0, to = 0, off_to = 0;
    bool on = false, sang = false;
};
struct Stream : Marks<Ear, Tone> {
    // what moves every voice alike
    float shift = 0, throat = 1, tuned = 0;  // tuned: how far the song's A is from 440, in semitones
    bool any = false;   // not a voice at all
    bool plain = true;  // nobody asked for anything: as it was sung
    int steps = 0;
    double beat = 0, per = 0, each = .5;
    Scale scale;
    double soon(double s, float T) {  // the first mark of a note that just began
        need(s + 1.3 * T);
        double found = s;
        for (int64_t i = many - 1, e = std::max<int64_t>(many - 40, 0); i >= e && mark(i).at > s - .1 * T; i--) if (mark(i).voiced && mark(i).at < s + 1.3 * T) found = mark(i).at;
        return found;
    }
    float pitch(double t, const Tone& m) const {  // between two readings
        if (m.same) return m.y + m.vib;
        double b = std::max(0., (heard - t) / hop);
        int64_t i = (int64_t)b;
        const Tone &a = told[(said - i) & 127], &o = told[(said - i - 1) & 127];
        if (!a.voiced || !o.voiced || std::fabs(a.y - o.y) > .7f) return m.y + m.vib;
        return mix(a.y + a.vib, o.y + o.vib, (float)(b - (double)i));
    }
    float step_at(double t, int note) const {  // the pattern, on the song's beat
        if (!steps) return 0;
        int64_t i = (int64_t)std::floor((beat - ((double)now - t) * per) / each + 1e-6);
        static constexpr int rise[4] = {0, 2, 4, 7}, luck[8] = {0, 4, -3, 7, 2, -7, 5, 3};  // in notes of the scale: 0 4 7 12 and 0 7 -5 12 4 -12 9 5, had it been major
        auto up = [&](int n) { return n ? (float)(scale.climb(note, n) - note) : 0.f; };
        switch (steps) {
            case 1: return i & 1 ? 12.f : 0.f;
            case 2: return i & 1 ? 7.f : 0.f;
            case 3: return up(rise[i & 3]);
            case 4: return up(rise[3 - (i & 3)]);
            case 5: return up((int)(i & 1));
            default: return up(luck[((i & 15) * 5 + (i >> 4) * 3) & 7]);  // the order the page draws
        }
    }
    void step(Mouth& v, const Part& who, double t) {
        const Tone& m = moment(v.next);
        Piece q;
        q.s = v.next, q.f = throat;
        float start = (float)std::fmax(1., v.next - t);
        if (who.loose > 0 && (dice.bits() & 31) == 0) v.to = dice() * 6 * who.loose;
        v.wander += (v.to - v.wander) * .03f;
        double by;
        bool whole = !m.voiced || !v.sang;  // it stands where it was sung, so it can reach back to the piece before it: no hole
        if (!m.voiced) {  // no note: exactly as it was, and where it was
            q.a = q.s, by = q.l = q.r = quiet, v.sang = false;
        } else {
            bool as_is = plain && m.same && who.harm < 0 && who.cents == 0 && who.key < 0;
            if (as_is && q.f == 1) {  // the next piece follows the last one, and what they are apart is pulled together so slowly nobody hears it
                double pull = m.T * .004;
                v.slip = v.sang ? v.slip > pull ? v.slip - pull : v.slip < -pull ? v.slip + pull : 0 : 0;
                q.a = q.s - v.slip, by = m.T, q.l = q.r = m.T, whole = true;
            } else if (!v.sang) q.a = soon(q.s, m.T), q.s = q.a, start = (float)std::fmax(1., q.s - t);
            else q.a = near(q.s, m.T);
            if (any && who.key >= 0) {  // no one's voice: the same moment over and over, a new one now and then, or it would have no note
                if (q.s - v.held > rate * .07f) v.held = q.s, v.keep = q.a;
                q.a = v.keep;
            }
            v.sang = true;
            if (!as_is || q.f != 1) {
                float y = (who.key >= 0 ? who.key + m.vib : pitch(q.s, m) + (who.harm >= 0 ? m.iv[who.harm] : 0)) + shift + step_at(q.s, m.note) + (who.cents + v.wander) * .01f + tuned;
                float T = as_is ? m.T : clamp(rate / key_hz(y), rate / 4200, rate / 20), up = m.T / T;
                if (float high = rate / T / std::fmax(700, rate / m.T); high > 1 && !as_is) q.f *= std::exp2(.65f * std::log2(high));  // a singer up there opens the mouth, or the note would miss it
                v.moved = clamp(std::fabs(std::log2(up)) * 6 + std::fabs(std::log2(q.f)) * 6, 0, 1), v.slip = q.s - q.a;
                by = T, q.l = q.r = std::fmin(m.T / q.f, 4 * T);
            }
            if (double most = q.s + late - 6 - (q.f - 1) * q.r; q.a > most) q.a -= m.T * std::ceil((q.a - most) / m.T);  // not sung yet: a period back is as good
        }
        if (whole && v.last > v.first) q.l = std::fmax(q.l, (float)(q.s - v.p[(v.last - 1) & (Mouth::N - 1)].s));
        q.l = std::fmin(q.l, start);
        v.p[v.last & (Mouth::N - 1)] = q;
        if (++v.last - v.first > Mouth::N) v.first++;
        v.next = q.s + by;
        v.reach = m.voiced ? (float)std::fmin(m.T / throat, 4 * by) : (float)by;
    }
    double time(Mouth& v, double lag, float loose) {
        double t = (double)now - late - std::floor(lag);
        if (loose > 0) {  // never quite together
            if (dice.up() < 1.4f / rate) v.off_to = dice() * loose * .004f * rate;
            v.off += (v.off_to - v.off) * (1.6f / rate), t += v.off;
        }
        if (!v.on) v.on = true, v.sang = false, v.first = v.last = 0, v.slip = 0, v.even = 1, v.far = v.lean = 0, v.heard = v.made = v.top = 0, v.held_to = v.cap = 1, v.next = t + 1, v.reach = 1;
        return t;
    }
    float read(const Kept& from, double p, float f) const { return f > 1.01f ? fine().read(from, p, f) : from.read(*tb, p); }
    void run(Mouth& v, const Part& who, float& l, float& r, double lag) {
        double t = time(v, lag, who.loose);
        while (t >= v.next - v.reach) step(v, who, t);
        float all = 0;
        double limit = (double)now - 5;
        l = r = 0;
        for (int i = v.first; i != v.last; i++) {
            const Piece& q = v.p[i & (Mouth::N - 1)];
            float u = (float)(t - q.s), w = u < 0 ? -u / q.l : u / q.r;
            if (w >= 1) { if (u > 0 && i == v.first) v.first++; continue; }
            float at = w * 1024, k = at - (int)at, g = tb->hann[(int)at] * (1 - k) + tb->hann[(int)at + 1] * k;
            double from = std::min(limit, q.a + u * (double)q.f);
            all += g, g *= q.g, l += g * read(mid, from, q.f);
            if (wide) r += g * read(side, from, q.f);
        }
        float less = 1 / std::fmax(all, .5f);
        l *= less, r *= less;
        // moved far, a note meets other parts of the mouth's shape, and could be much louder or softer than it was sung
        float was = mid.at((int64_t)t), k = 22 / rate;
        v.heard += (was * was - v.heard) * k, v.made += (l * l - v.made) * k;
        float to = v.sang && v.heard > 1e-9f ? std::sqrt(clamp((v.heard + 1e-9f) / (v.made + 1e-9f), .1f, 30)) : 1;
        v.even += (mix(1, to, v.moved) - v.even) * k, l *= v.even, r *= v.even;
        // single periods further apart than they were sung lean to one side: only what stands still is taken out
        v.far += (v.moved - v.far) * 4 * k, v.lean += (l - v.lean) * 9 * k, l -= v.lean * v.far;
        // what was made louder may not stand out above what was sung: a drum behind the singer would
        v.top = std::fmax(std::fabs(mid.at((int64_t)(t + late * .5f))), v.top * (1 - 7 / rate)), v.cap += (1 - v.cap) * (3 / rate);
        if (float most = v.top * 1.35f; std::fabs(l) * v.cap > most) v.cap = most / std::fabs(l);
        v.held_to += (v.cap - v.held_to) * std::fmin(1, 3500 / rate);  // not in one step, which would click
        l *= v.held_to, r *= v.held_to;
    }
    // breath instead of tone: single short pieces, thrown down by chance. Each still has the shape of the mouth
    void breathe(Mouth& v, float& l, float& r) {
        double t = time(v, 0, 0);
        float every = rate * .0008f;
        while (t >= v.next - v.reach) {
            const Tone& m = moment(v.next);
            Piece q;
            float half = std::fmin(rate * .004f, m.T);
            q.s = std::floor(v.next), q.a = std::floor(q.s - dice.up() * std::fmin(m.T, late * .5f)), q.f = throat, q.l = std::fmin(half, (float)std::fmax(1., q.s - t)), q.r = half;
            q.g = (dice.bits() & 1 ? 1.f : -1.f) * std::sqrt(every / half) * 1.15f;
            v.p[v.last & (Mouth::N - 1)] = q;
            if (++v.last - v.first > Mouth::N) v.first++;
            v.next += every * (.25f + 1.5f * dice.up()), v.reach = half;
        }
        l = r = 0;
        for (int i = v.first; i != v.last; i++) {
            const Piece& q = v.p[i & (Mouth::N - 1)];
            float u = (float)(t - q.s), w = u < 0 ? -u / q.l : u / q.r;
            if (w >= 1) { if (u > 0 && i == v.first) v.first++; continue; }
            float g = tb->hann[(int)(w * 1024)] * q.g;
            double from = q.a + u * (double)q.f;
            l += g * read(mid, from, q.f);
            if (wide) r += g * read(side, from, q.f);
        }
    }
};

// ── chords and whole mixes: a phase vocoder ──────────────────────────────────
// Every piece is read faster or slower, which moves its pitch but also its length; then each peak of its spectrum is
// turned on to where that tone would be by now, everything around the peak with it. Hits are found in the sound
// itself: a piece never reaches across one, so nothing smears ahead of it.
struct Fft {
    int most = 0;
    std::vector<float> c, s;  // for each length of butterflies, one after the other
    std::vector<int> turned;
    void size(int n) {
        most = n, c.resize(n), s.resize(n), turned.resize(n);
        int bits = 0;
        while (1 << bits < n) bits++;
        for (int i = 0; i < n; i++) { int r = 0; for (int b = 0; b < bits; b++) r |= (i >> b & 1) << (bits - 1 - b); turned[i] = r; }
        for (int h = 1; h < n; h *= 2) for (int i = 0; i < h; i++) { double a = 3.14159265358979 * i / h; c[h + i] = (float)std::cos(a), s[h + i] = (float)-std::sin(a); }
    }
    void run(float* re, float* im, int n) const {  // backwards: hand it im and re
        int skip = most / n;
        for (int i = 0; i < n; i++) if (int j = turned[i * skip]; j > i) std::swap(re[i], re[j]), std::swap(im[i], im[j]);
        for (int i = 0; i < n; i += 4) {
            float ar = re[i] + re[i + 1], ai = im[i] + im[i + 1], br = re[i] - re[i + 1], bi = im[i] - im[i + 1], cr = re[i + 2] + re[i + 3], ci = im[i + 2] + im[i + 3], dr = im[i + 2] - im[i + 3], di = re[i + 3] - re[i + 2];
            re[i] = ar + cr, im[i] = ai + ci, re[i + 2] = ar - cr, im[i + 2] = ai - ci, re[i + 1] = br + dr, im[i + 1] = bi + di, re[i + 3] = br - dr, im[i + 3] = bi - di;
        }
        for (int h = 4; h < n; h *= 2) {
            const float *wc = &c[h], *ws = &s[h];
            for (int i = 0; i < n; i += 2 * h) {
                float *ar = re + i, *ai = im + i, *br = ar + h, *bi = ai + h;
                for (int k = 0; k < h; k += 4) {
                    __m128 xr = _mm_loadu_ps(br + k), xi = _mm_loadu_ps(bi + k), co = _mm_loadu_ps(wc + k), si = _mm_loadu_ps(ws + k), pr = _mm_loadu_ps(ar + k), pi = _mm_loadu_ps(ai + k);
                    __m128 tr = _mm_sub_ps(_mm_mul_ps(xr, co), _mm_mul_ps(xi, si)), ti = _mm_add_ps(_mm_mul_ps(xr, si), _mm_mul_ps(xi, co));
                    _mm_storeu_ps(ar + k, _mm_add_ps(pr, tr)), _mm_storeu_ps(ai + k, _mm_add_ps(pi, ti)), _mm_storeu_ps(br + k, _mm_sub_ps(pr, tr)), _mm_storeu_ps(bi + k, _mm_sub_ps(pi, ti));
                }
            }
        }
    }
};
struct Desk {  // room to work, shared by all of them
    Fft fft;
    std::vector<float> loud, lobe, gain, bell;
    std::vector<double> sum;
    std::vector<int> tops;
    int most = 0;
    static int span(float rate) { int m = 8192; while (m * 8.4f < rate) m *= 2; return m; }  // 170 ms, half of it before and half after
    static int both(float rate, bool live) { return span(rate) / 8 * (live ? 4 : 12); }
    void size(float rate) {
        most = span(rate), fft.size(most);
        for (auto* v : {&loud, &lobe, &gain}) v->assign(most / 2 + 2, 0);
        sum.assign(most / 2 + 3, 0), tops.assign(most / 2 + 2, 0), bell.resize(2050);
        for (int i = 0; i < 2050; i++) bell[i] = .5f + .5f * std::cos(PI * std::min(i, 2048) / 2048.f);
    }
};
struct Hits {  // where something is struck
    int64_t at[16]{};
    int n = 0;
    float was = 0, fast = 0, slow = 0;
    int rest = 0;
    void clear() { *this = {}; for (auto& a : at) a = -(1LL << 40); }
    void put(float x, int64_t now, float rate) {
        float d = x - was;
        was = x, d *= d, fast += (d - fast) * (1400 / rate), slow += (std::fmin(d, slow * 30 + 1e-9f) - slow) * (40 / rate);
        if (rest) rest--;
        else if (fast > slow * 9 + 1e-8f) at[n++ & 15] = now - (int64_t)(rate * .0006f), rest = (int)(rate * .05f);
    }
};
struct Bulk {
    static constexpr float LEAST = .2f, MOST = 5;
    static constexpr int PARTS = 9;  // a piece is made bit by bit, or it would take longer than the speakers wait
    std::vector<float> out[2], norm, much, mr, mi, pr, pi, turn, next;
    int64_t mask = 0, centre = 0, hit = 0, done = 0;  // done: what has been heard already
    int m = 8192, all = 12288, hop = 0;  // the transform, what goes in and what comes out of a piece together, how far apart they are
    float was = 1, up = 1, throat = 1;
    double from = 0, to = 0;  // it may not reach past these
    double past = 0;          // a later piece leaves the hit itself to the one that stands on it: it listens only from here
    float soft = 1;
    float in_fade = 48, out_fade = 48, share = 1, shared = 1;  // how much of the window was open: less before a hit
    bool on = false, struck = false, same = false;
    int part = 0, age = 0;
    void size(int most) {
        for (auto* v : {&out[0], &out[1], &norm, &much}) v->assign(most * 2, 0);
        for (auto* v : {&mr, &mi, &pr, &pi}) v->assign(most, 0);
        turn.assign(most / 2 + 2, 0), next = turn, mask = most * 2 - 1;
    }
    void start(int size, int both, int64_t now) {
        m = size, all = both, on = true, hop = part = age = 0, was = share = shared = 1, hit = 0;
        for (auto* v : {&out[0], &out[1], &norm, &much, &pr, &pi, &turn}) std::fill(v->begin(), v->end(), 0.f);
        centre = now - all / 2 - 32, done = -(1LL << 40);
    }
    static float ratio(float st) { return clamp(semis(st), LEAST, MOST); }
    float since() const {  // from when the first pieces are there
        return clamp((float)(age - (PARTS + 4) * m / 256) / (m * .06f), 0, 1); }
    float comes(float up) const { return std::fmin(all / (1 + up), (float)m); }  // how long a piece is where it is laid down
    void begin(float u, float t, double a, double b, float fa, float fb, bool hard) { in_fade = fa, out_fade = fb, same = std::fabs(u - 1) < 1e-5f, up = same ? 1 : u, throat = t, from = a, to = b, struck = hard, part = 1, past = -1e18, soft = fa * 4;
        if (up > 1 && !hard && (double)centre - a > 2 && a > -1e17) past = a + fa * 2, from = (double)centre - ((double)centre - a) / up;  // and before this it has only what was there before the hit
    }
    void more(Desk& d, const Kept& l, const Kept& r, bool wide, float rate) {  // the next part of the piece around `centre`
        int half = (int)(comes(up) / 2);
        if (part <= 4) hear(d, l, r, wide, half, 1 - half + (2 * half - 1) * (part - 1) / 4, 1 - half + (2 * half - 1) * part / 4);
        else if (part == 5) d.fft.run(mr.data(), mi.data(), m);
        else if (part == 6) move(d, rate, half);
        else if (part == 7) d.fft.run(mi.data(), mr.data(), m);
        else lay(d, half, part == 8 ? 1 - half : 0, part == 8 ? 0 : half);
        if (++part <= PARTS) return;
        part = 0, was = up, shared = share, hop = std::max(32, (int)(std::fmin(comes(up) * up, comes(up)) * .25f));
        // one piece ends right at a hit and the next begins there: read faster, one from further away would run out of sound before it
        if (to <= (double)(centre + hop)) hop = std::max(1, (int)((to - (double)centre > 2 ? std::floor(to) - 1 : std::ceil(to)) - (double)centre));
        centre += hop;
    }
    float ear(double in) const { return edge(in) * clamp((float)(in - past) / soft, 0, 1); }
    float edge(double in) const { return clamp((float)(to - in) / out_fade, 0, 1); }  // closes just before the next hit
    void hear(Desk& d, const Kept& l, const Kept& r, bool wide, int half, int a, int z) {
        float *re = mr.data(), *im = mi.data(), step = 2048.f / half;
        if (part == 1) std::memset(re, 0, m * 4), std::memset(im, 0, m * 4), share = 0;
        for (int j = a; j < z; j++) {
            double p = (double)centre + j * (double)up;
            float w = d.bell[(int)(std::abs(j) * step)] * ear(p);
            if (w <= 0) continue;
            share += w / half;
            int k = j & (m - 1);
            if (same) re[k] = l.at(centre + j) * w, im[k] = wide ? r.at(centre + j) * w : 0;
            else re[k] = fine().read(l, p, std::fmax(up, 1)) * w, im[k] = wide ? fine().read(r, p, std::fmax(up, 1)) * w : 0;
        }
    }
    void move(Desk& d, float rate, int half) {
        float *re = mr.data(), *im = mi.data(), *q = d.loud.data();
        int top = m / 2;
        for (int k = 1; k < top; k++) q[k] = re[k] * re[k] + im[k] * im[k] + re[m - k] * re[m - k] + im[m - k] * im[m - k];
        q[0] = q[top] = 0;
        // the shape of the sound, and where it should be: pitch goes, the shape stays (or goes where Formant says)
        float far = up / throat, *e = d.lobe.data();
        bool shaped = std::fabs(far - 1) > 1e-3f;
        if (shaped) {
            double* s = d.sum.data();
            float wide_b = 220.f * up * m / rate;
            s[0] = 0;
            for (int k = 0; k <= top; k++) s[k + 1] = s[k] + q[k];
            for (int k = 0; k <= top; k++) { int b = (int)(wide_b + k * .1f), a = std::max(0, k - b), z = std::min(top, k + b); e[k] = (float)((s[z + 1] - s[a]) / (z - a + 1)); }
            s[0] = 0;
            for (int k = 0; k <= top; k++) s[k + 1] = s[k] + e[k];
            for (int k = 0; k <= top; k++) { int b = (int)(wide_b * .5f + k * .05f), a = std::max(0, k - b), z = std::min(top, k + b); e[k] = (float)((s[z + 1] - s[a]) / (z - a + 1)) + 1e-12f; }
        }
        // the peaks, and how far each has turned
        int reach = std::max(2, m / (2 * half)), many = 0;
        for (int k = 2; k < top - 1; k++) {
            if (q[k] < 1e-10f) continue;
            bool is = true;
            for (int i = 1; i <= reach && is; i++) is = q[k] > q[std::max(0, k - i)] && q[k] >= q[std::min(top, k + i)];
            if (is) d.tops[many++] = k;
        }
        float mean = .5f * (up + was), back = was / up, x = struck ? (float)(from - (double)centre) * (1 - 1 / up) : 0;
        int a = 0;
        float evened = clamp(share * share / std::fmax(shared * shared, 1e-6f), .1f, 10);
        if (!many) std::fill(next.begin(), next.end(), 0.f);
        for (int i = 0; i < many; i++) {
            int k = d.tops[i], z = i + 1 < many ? (k + d.tops[i + 1]) / 2 : top, o = std::min(top - 1, (int)(k * back + .5f));
            float prior = pr[o] * pr[o] + pi[o] * pi[o] + pr[m - o] * pr[m - o] + pi[m - o] * pi[m - o], t = 0;
            prior *= evened;
            bool fresh = !hop || (struck && q[k] > prior * 3);
            if (!fresh) {
                float cr = re[k] * pr[o] + im[k] * pi[o] + re[m - k] * pr[m - o] + im[m - k] * pi[m - o], ci = im[k] * pr[o] - re[k] * pi[o] - im[m - k] * pr[m - o] + re[m - k] * pi[m - o];
                double go = 6.283185307179586 * k * hop / (m * (double)mean), wrong = std::atan2(ci, cr) - go;
                wrong -= 6.283185307179586 * std::floor(wrong / 6.283185307179586 + .5);
                double all = turn[o] + (mean - 1) * (go + wrong);
                t = (float)(all - 6.283185307179586 * std::floor(all / 6.283185307179586 + .5));
            }
            for (; a <= z; a++) next[a] = fresh ? -TAU * (float)a / m * x : t;
        }
        for (; a <= top; a++) next[a] = 0;
        std::memcpy(pr.data(), re, m * 4), std::memcpy(pi.data(), im, m * 4), std::swap(turn, next);
        float last = 1e9f, co = 1, si = 0;
        float *loud = d.gain.data(), in = 1e-12f, made = 1e-12f, even = 1;
        auto shape = [&](int k) { float at = std::fmin(k * far, top * .96f); int i = (int)at; return clamp(mix(e[i], e[i + 1], at - i) / e[k], 1 / 400.f, 60); };
        if (shaped) { for (int k = 1; k < top; k++) in += q[k], made += q[k] * (loud[k] = shape(k)); }
        even = clamp(std::sqrt(in / made), .25f, 5);
        for (int k = 1; k < top; k++) {
            if (turn[k] != last) last = turn[k], co = std::cos(last), si = std::sin(last);
            float g = shaped ? std::sqrt(loud[k]) * even : 1;
            float xr = re[k], xi = im[k], yr = re[m - k], yi = im[m - k], c = co * g, s = si * g;
            re[k] = xr * c - xi * s, im[k] = xr * s + xi * c, re[m - k] = yr * c + yi * s, im[m - k] = yi * c - yr * s;
        }
    }
    void lay(Desk& d, int half, int a, int z) {
        const float *re = mr.data(), *im = mi.data();
        float each = 1.f / m, step = 2048.f / half;
        for (int j = a; j < z; j++) {
            double t = (double)centre + j;
            float w = d.bell[(int)(std::abs(j) * step)], open = edge(t) * (t < from ? std::fmax(.02f, 1 - (float)(from - t) / in_fade) : 1);
            if (w * open <= 0) continue;
            if (centre + j <= done) continue;
            size_t at = (size_t)((centre + j) & mask);
            int k = j & (m - 1);
            out[0][at] += re[k] * each * w * open, out[1][at] += im[k] * each * w * open, norm[at] += w * w * open * ear((double)centre + j * (double)up), much[at] += w * open;
        }
    }
    void take(int64_t t, float& l, float& r) {
        size_t at = (size_t)(t & mask);
        float g = 1 / std::fmax(std::fmax(norm[at], .5f * much[at]), .03f);  // where little was heard but much laid down, it is only what spread there
        age++, done = t;
        l = out[0][at] * g, r = out[1][at] * g, out[0][at] = out[1][at] = norm[at] = much[at] = 0;
    }
};

// ── the whole of it ──────────────────────────────────────────────────────────
struct Follow { float v = 0; float operator()(float x, float up, float down) { x = std::fabs(x); return v += (x - v) * (x > v ? up : down); } };
struct Reel {  // a tape that can stop. Let go, it is back where the song is
    std::vector<float> d[2];
    int64_t at = 0, mask = 0;
    double late = 0, old = 0;
    float swap = 0, by = .001f;
    void size(float rate) { int m = 1; while (m < rate * 5) m *= 2; for (auto& x : d) x.assign(m, 0); mask = m - 1, by = 1 / (rate * .025f); }
    void clear() { for (auto& x : d) std::fill(x.begin(), x.end(), 0.f); late = old = swap = 0; }
    float read(const Tables& tb, int c, double back) const {
        double p = (double)at - back;
        int64_t i = (int64_t)std::floor(p);
        const float* t = tb.sinc[(int)((p - (double)i) * 512 + .5)];
        float o = 0;
        for (int k = 0; k < 8; k++) o += d[c][(size_t)((i - 3 + k) & mask)] * t[k];
        return o;
    }
    void jump(double to) { old = late, late = to, swap = 1; }
    void run(const Tables& tb, float& l, float& r, float stop) {
        at++, d[0][(size_t)(at & mask)] = l, d[1][(size_t)(at & mask)] = r;
        if (stop < .002f && late <= 0 && swap <= 0) return;
        float speed = 1 - stop, loud = clamp(speed * 6 - .1f, 0, 1);
        if (stop >= .002f) { if (late < 5 && swap <= 0) jump(5); late += stop; }  // ahead of it there is nothing to read
        else if (late > 0 && swap <= 0) jump(0);
        if (late > (double)mask - 64) { if (loud > 0 && swap <= 0) jump(by > 0 ? 2 / by : 5); else late = (double)mask - 64; }
        float in[2] = {l, r};
        for (int c = 0; c < 2; c++) {
            float v = late > 0 ? read(tb, c, late) : in[c];
            if (swap > 0) { float w = swap * swap * (3 - 2 * swap); v = mix(v, old < 5 ? in[c] : read(tb, c, std::fmin(old, (double)mask - 64)), w); }
            (c ? r : l) = v * loud;
        }
        if (swap > 0) swap -= by;
    }
};

struct Pitch final : Fx {
    using Fx::Fx;
    enum { VOICE, LOW, INSTRUMENT, ANYTHING };
    Stream s;
    Singer singer;
    Wish wish;
    Hits hits;
    Desk desk;
    Bulk bulk[3];
    Mouth lead, beside[4], twins[2], chord[2], air;
    Oven oven[2];
    Line straight[2], dry[2], thick[2];
    OnePole dc[2], chest[2];
    Reel reel;
    Glide g_shift, g_throat, g_harm, g_wide, g_twin, g_air, g_grit, g_mix, g_out, g_tape, g_robot, g_chord, g_sing[2], g_bulk;
    Follow lit[2], calm_in, calm_out, body;
    std::atomic<bool> quick{false};
    int kinds[2]{}, source = 0, stereo = 0, still_for = 0, robot = 0, every = 32, hold = 0;
    bool live = false, bulky = false;
    float hide = 1, solid = 0, k_up = 0, k_down = 0, k_slow = 0, shift_to = 0, throat_to = 1, out_to = 1, fine_st = 0, swing = 0, sway[2]{}, sway_to[2]{};
    double beat_at = 0, beat_by = 0;

    bool soon() const { return knob(PK::live) > .5f || quick; }
    int wanted() const { return (int)((*def.params)[PK::source].value(knob(PK::source)) + .5f); }
    /** How long it holds the sound back. Live: as little as it can, and then the note it hears is older than the sound. */
    int beat_of(bool now) const { return Desk::span(rate) / (now ? 1024 : 256); }  // how far apart the parts of a piece are made
    int wait(int what, bool now) const {
        if (what == ANYTHING) return Desk::both(rate, now) / 2 + 24 + (Bulk::PARTS + 1) * beat_of(now);
        return (int)(rate * (now ? .008f : what == VOICE ? .036f : .048f));
    }
    void hurry(bool on) override { quick = on; }
    int latency() const override { return wait(wanted(), soon()) + 15; }
    double tail() const override { return 7; }  // the tape may still be turning
    void setup() override {
        s.size(rate, (float)wait(VOICE, false)), desk.size(rate), reel.size(rate);
        for (Bulk& b : bulk) b.size(desk.most);
        for (auto& l : straight) l.size(64);
        for (auto& l : dry) l.size(64);
        for (auto& l : thick) l.size((int)(rate * .04f));
        for (Glide* g : {&g_harm, &g_wide, &g_twin, &g_air, &g_grit, &g_mix, &g_out, &g_robot, &g_chord, &g_sing[0], &g_sing[1]}) g->rate(sr, 20);
        for (Glide* g : {&g_shift, &g_throat, &g_tape, &g_bulk}) g->rate(sr, 12);
        for (auto& d : dc) d.low(8, rate);
        for (auto& c : chest) c.low(350, rate);
        k_up = pace(.002f, rate), k_down = pace(.05f, rate), k_slow = pace(.06f, rate);
        reset();
    }
    void begin() {  // another source, or another wait
        source = wanted(), s.any = source == ANYTHING, live = soon(), every = beat_of(live);
        s.late = (float)wait(source, live);
        if (source == LOW) s.ear.reach(rate, .052f, 42, 700); else if (source == INSTRUMENT) s.ear.reach(rate, .052f, 38, 2200); else s.ear.size(rate);
        s.clear(), singer.clear(), hits.clear(), solid = 0;
        for (Mouth* m : {&lead, &beside[0], &beside[1], &beside[2], &beside[3], &twins[0], &twins[1], &chord[0], &chord[1], &air}) *m = {};
        for (Bulk& b : bulk) b.on = false;
        bulky = false, still_for = 0, g_bulk.v = 0;
    }
    void reset() override {
        if (!desk.most) return;
        look(), begin(), reel.clear(), hide = 1, hold = 0;
        for (auto& o : oven) o = {};
        for (auto* l : {&straight[0], &straight[1], &dry[0], &dry[1], &thick[0], &thick[1]}) l->clear();
        for (auto& d : dc) d.z = 0;
        for (auto& c : chest) c.z = 0;
        for (Follow* f : {&lit[0], &lit[1], &calm_in, &calm_out, &body}) f->v = 0;
        targets();
        g_shift.v = shift_to, g_throat.v = throat_to, g_harm.v = x(PK::h_level), g_wide.v = x(PK::h_wide), g_twin.v = x(PK::twin), g_air.v = x(PK::whisper), g_grit.v = x(PK::grit), g_mix.v = x(PK::mix), g_out.v = out_to, g_tape.v = x(PK::tape);
        g_robot.v = pick(PK::robot) ? 1.f : 0.f, g_chord.v = pick(PK::robot) == 2 ? 1.f : 0.f, robot = pick(PK::robot), g_sing[0].v = g_sing[1].v = 0, kinds[0] = kinds[1] = 0, stereo = 0;
        for (auto& e : extra) e = 0;
    }
    void targets() {
        shift_to = x(PK::shift) + x(PK::fine) * .01f, throat_to = semis(x(PK::formant)), out_to = db(x(PK::out));
        int mine = 0;
        for (int i = 0; i < 12; i++) mine |= (x(PK::n0 + i) > .5f) << i;
        wish.scale.set(pick(PK::scale), pick(PK::key), mine), s.scale = wish.scale;
        wish.amount = x(PK::tune), wish.speed = x(PK::speed), wish.keep = x(PK::vib), wish.human = x(PK::human), wish.flex = x(PK::flex), wish.glide = x(PK::glide), wish.ref = x(PK::ref), s.tuned = 12 * std::log2(wish.ref / 440);
        wish.shift = x(PK::shift), wish.v_depth = x(PK::v_depth) * .01f, wish.v_rate = x(PK::v_rate), wish.v_wait = x(PK::v_wait);
        wish.holds = source == INSTRUMENT, wish.ahead = live ? 0 : 3;
        s.steps = pick(PK::steps), s.each = echo_beats(pick(PK::s_rate));
        if (int r = pick(PK::robot)) robot = r;
    }
    int root() const { return Scale::nearest(x(PK::r_note), 1, pick(PK::key)); }
    void block(int, const Timing& t) override {
        targets(), beat_by = t.tempo / 60 / sr;
        bool any = source == ANYTHING, on = any ? false : singer.sings && lit[0].v > 3e-4f;
        float move = g_shift.v + (on ? s.step_at((double)s.now - s.late, (int)singer.target) : 0);
        const Tone& m = s.told[s.said & 127];
        bool machine = pick(PK::robot) > 0 && on;
        float notes[3] = {on ? machine ? (float)(pick(PK::robot) == 2 ? root() : (int)x(PK::r_note)) + move : m.y + m.vib + move : 0, 0, 0};
        for (int i = 0; i < 2; i++) if (on && pick(i ? PK::harm2 : PK::harm) && !machine) notes[1 + i] = m.y + singer.iv[i] + move;
        if (machine && pick(PK::robot) == 2) notes[1] = notes[0] + (wish.scale.minor ? 3 : 4), notes[2] = notes[0] + 7;
        // the note sung, the note it should be, how far off, what comes out, the two beside it, then 0 to 1: in, out
        extra[0] = on ? singer.p1 : 0, extra[1] = on ? singer.target : 0, extra[2] = on ? singer.off : 0, extra[3] = notes[0], extra[4] = notes[1], extra[5] = notes[2];
        extra[6] = clamp((decibel(lit[0].v) + 60) / 60, 0, 1), extra[7] = clamp((decibel(lit[1].v) + 60) / 60, 0, 1);
    }
    void think() {  // every few milliseconds: what is sung, and what it should be
        float dt = s.hop / rate;
        bool any = source == ANYTHING;
        for (int i = 0; i < 2; i++) { if (int k = pick(i ? PK::harm2 : PK::harm)) kinds[i] = k; else if (g_sing[i].v < .002f) kinds[i] = 0; wish.kinds[i] = kinds[i]; }
        s.said++;
        if (any) {  // no single note in it: even pieces, for the robot to lay down
            s.heard = (double)s.now, swing += wish.v_rate * dt, swing -= std::floor(swing);
            s.told[s.said & 127] = {std::floor(rate * .006f), 60, std::sin(TAU * swing) * wish.v_depth, {0, 0}, 60 + pick(PK::key), true, false}, solid = 1;
            return;
        }
        s.heard = (double)s.now - s.ear.win * s.ear.down * .5 - rate * .0004 - wish.ahead * s.hop;
        s.told[s.said & 127] = singer.step(s.ear, dt, rate, s.quiet, wish);
        solid += ((singer.sings ? 1.f : 0.f) - solid) * (1 - std::exp(-dt / .012f));
    }

    float moved(double t, int harm) {  // in Anything: how far up, at this moment
        float st = g_shift.v + s.step_at(t, 60 + pick(PK::key)) + s.moment(t).vib;
        return st + (harm >= 0 ? wish.scale.harmony(kinds[harm], 60 + pick(PK::key)) : 0);
    }
    void work(Bulk& b, int harm) {
        if (b.on && b.part) { if ((s.now + (harm + 1) * 11) % every == 0) b.more(desk, s.mid, s.side, s.wide, rate); return; }
        if (!b.on) b.start(live ? desk.most / 2 : desk.most, Desk::both(rate, live), s.now);
        {
            float up = Bulk::ratio(moved((double)b.centre, harm)), lays = b.comes(up), in = lays * up;
            if ((double)s.now < (double)b.centre + in * .5 + 23) return;
            double from = -1e18, to = 1e18;
            float fa = rate * .001f, fb = fa;  // a hit is sharp, a step of the pattern a little softer
            int64_t last = 0;
            for (int64_t h : hits.at) if (h > b.centre) to = std::min(to, (double)h); else if ((double)h > from) from = (double)h, last = h;
            bool struck = last && last != b.hit && (double)b.centre - from < lays * .5;
            if (struck) b.hit = last;
            if (s.steps && s.per > 0) {  // a step is an edge as well
                double at = (s.beat - ((double)s.now - (double)b.centre) * s.per) / s.each + 1e-6, n = std::floor(at);
                double a = (double)b.centre - (at - n) * s.each / s.per, z = (double)b.centre + (n + 1 - at) * s.each / s.per;
                if (a > from) from = a, fa = rate * .006f;
                if (z < to) to = z, fb = rate * .006f;
            }
            b.begin(up, g_throat.v * (harm >= 0 ? 1.02f : 1), from, to, fa, fb, struck);
        }
    }

    void one(float& l, float& r, const Timing&, double beat) override {
        if (source != wanted() || live != soon()) {  // out, over, and in again
            if ((hide -= 200 / rate) <= 0) hide = 0, begin(), targets(), hold = (int)std::fmax(s.late, rate * .05f) + 64;  // nothing comes before that long
        } else if (hold > 0) hold--;
        else if (hide < 1) hide = std::fmin(1, hide + 200 / rate);
        lit[0](std::fmax(std::fabs(l), std::fabs(r)), .02f, .0002f);
        float m = (l + r) * .5f, d = (l - r) * .5f;
        if (std::fabs(d) > 1e-6f) stereo = (int)(rate * .5f); else if (stereo) stereo--;
        s.wide = stereo > 0, s.beat = beat, s.per = beat_by;
        s.now++, s.mid.put(s.now, m), s.side.put(s.now, d);
        bool any = source == ANYTHING, told = false;
        if (any) { hits.put(m, s.now, rate); if (++still_for >= (int)s.hop) still_for = 0, told = true; }
        else told = s.ear.put(m);
        if (told) think();

        float shift = g_shift(shift_to), throat = g_throat(throat_to);
        if (std::fabs(throat - 1) < 1e-4f) throat = 1;
        if (std::fabs(shift - shift_to) < 1e-4f) shift = shift_to;
        s.shift = shift, s.throat = throat, s.plain = std::fabs(shift) < 1e-4f && !s.steps && wish.v_depth < 1e-4f;
        int64_t then = s.now - (int64_t)s.late;
        float dm = s.mid.at(then), ds = s.side.at(then), a = 0, b = 0, L = 0, R = 0, p, q;
        float hr = g_harm(x(PK::h_level)), wide = g_wide(x(PK::h_wide)), tw = g_twin(x(PK::twin)), wh = g_air(x(PK::whisper)), rob = g_robot(pick(PK::robot) ? 1.f : 0.f), key3 = g_chord(pick(PK::robot) == 2 ? 1.f : 0.f);

        // the voice itself
        if (any) {
            bool moves = std::fabs(shift) > 1e-4f || throat != 1 || s.steps || wish.v_depth > 1e-4f;
            float in = g_bulk(moves && bulk[0].on ? bulk[0].since() : 0.f);
            if (moves || in > 1e-3f) { work(bulk[0], -1), bulk[0].take(then, p, q), a = mix(dm, p, in), b = mix(ds, q, in); }
            else bulk[0].on = false, a = dm, b = ds;
            bulky = true;
        } else if (rob < .999f) s.run(lead, {}, a, b, 0);
        else lead.on = false;
        if (rob > .001f) {  // a machine on its own note, or on the key's three
            float n = key3 > .5f ? (float)root() : std::floor(x(PK::r_note) + .5f), three = wish.scale.minor ? 3.f : 4.f;
            s.run(twins_key[0], {-1, 0, 0, (int)n}, p, q, 0);
            a = mix(a, p, rob), b = mix(b, q, rob);
            if (key3 > .001f) {
                float c, e;
                s.run(chord[0], {-1, 0, 0, (int)(n + three)}, c, q, 0), s.run(chord[1], {-1, 0, 0, (int)n + 7}, e, q, 0);
                float with = key3 * rob * solid, pan = wide * .5f;
                a *= 1 - .3f * with, b *= 1 - .3f * with, L += .6f * with * (c * (1 + pan) + e * (1 - pan)), R += .6f * with * (c * (1 - pan) + e * (1 + pan));
            } else chord[0].on = chord[1].on = false;
        } else twins_key[0].on = chord[0].on = chord[1].on = false;
        if (wh > .001f) {  // breath instead of tone
            s.breathe(air, p, q), p = chest[0].hp(p) * 1.25f, q = s.wide ? chest[1].hp(q) * 1.25f : 0;
            float w = wh * solid * PI * .5f, keep = std::cos(w), put = std::sin(w);
            a = a * keep + p * put, b = b * keep + q * put;
        } else air.on = false;

        // who sings along. One alone is sung twice, left and right; two stand on either side
        int k1 = pick(PK::harm), k2 = pick(PK::harm2);
        for (int i = 0; i < 2; i++) {
            float in = g_sing[i]((i ? k2 : k1) && kinds[i] ? 1.f : 0.f) * hr, near = .5f - .5f * wide, far = 1 - near;
            bool pair = !(k1 && k2);
            if (!kinds[i] || in < .001f) { beside[i].on = beside[2 + i].on = bulk[1 + i].on = false; continue; }
            if (any) {
                work(bulk[1 + i], i), bulk[1 + i].take(then, p, q), in *= bulk[1 + i].since(), p *= in, q *= in;
                if (pair) L += p + q * wide, R += p - q * wide; else L += p * 1.41f * (i ? near : far), R += p * 1.41f * (i ? far : near);
                continue;
            }
            in *= .3f + .7f * solid;
            s.run(beside[i], {i, 0, .8f}, p, q, rate * (i ? .019f : .013f)), p *= in;
            if (pair) { float o; s.run(beside[2 + i], {i, 5, 1}, o, q, rate * .023f), o *= in, L += p * far + o * near, R += p * near + o * far; }
            else beside[2 + i].on = false, L += p * 1.41f * (i ? near : far), R += p * 1.41f * (i ? far : near);
        }
        if (any) {  // doubled: two echoes too short to hear as such, never still
            thick[0].put(a + b), thick[1].put(a - b);
            if (tw > .001f) for (int i = 0; i < 2; i++) {
                if (s.dice.up() < 1.2f / rate) sway_to[i] = s.dice();
                sway[i] += (sway_to[i] - sway[i]) * (1.5f / rate), (i ? R : L) += thick[i].get(rate * ((i ? .021f : .014f) + .0035f * sway[i])) * tw * .85f;
            }
        } else for (int i = 0; i < 2; i++) {
            if (tw < .001f) { twins[i].on = false; continue; }
            s.run(twins[i], {-1, i ? 7.f : -7.f, 1}, p, q, rate * (i ? .021f : .014f)), (i ? R : L) += p * tw * .85f * (.55f + .45f * solid);
        }
        float o[2] = {a + b + L, a - b + R}, in[2] = {dm + ds, dm - ds};

        // dirt, at twice the rate, as loud as it was without
        float gr = g_grit(x(PK::grit)), mx = g_mix(x(PK::mix)), hot = 1 + gr * gr * 40, before = calm_in(std::fmax(std::fabs(o[0]), std::fabs(o[1])), k_up, k_slow);
        float w = clamp(gr * 5 - .01f, 0, 1), made[2];
        auto burn = [&](float y) { y *= hot; return soft(y + .18f * y * y / (1 + std::fabs(y))) * (1 - .35f * gr) + .35f * gr * soft(y * 5); };
        for (int i = 0; i < 2; i++) {
            straight[i].put(o[i]), o[i] = straight[i].whole(15);
            if (gr > .0005f) made[i] = dc[i].hp(oven[i].run(straight[i].whole(0), burn)); else made[i] = 0;
        }
        if (gr > .0005f) {
            float now = calm_out(std::fmax(std::fabs(made[0]), std::fabs(made[1])), k_up, k_slow), even = clamp((before + 1e-6f) / (now + 1e-6f), 0, 2);
            for (int i = 0; i < 2; i++) o[i] += (made[i] * even - o[i]) * w;
        }
        for (int i = 0; i < 2; i++) dry[i].put(in[i]), o[i] = mix(dry[i].whole(15), o[i], mx);
        float og = g_out(out_to) * hide;
        l = o[0] * og, r = o[1] * og;
        reel.run(*s.tb, l, r, g_tape(x(PK::tape)));
        lit[1](std::fmax(std::fabs(l), std::fabs(r)), .02f, .0002f);
    }
    Mouth twins_key[1];
};
}  // namespace

Engine* make_pitch(const Def& d) { return new Pitch(d); }
