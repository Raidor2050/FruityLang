// The synth behind The LangLibrary and every genre plugin.
#include "body.h"
#include "things.h"
#include "things_film.h"
#include "growl.h"
#include "engine.h"
#include "waves.h"
#include <array>
#include <map>
#include <sstream>
#include <string>

namespace {

constexpr int CHUNK = 16, VOICES = 20, DRUMS = 16;

// ── drums: twelve sounds per kit, one for each key of an octave ─────────────
struct Hit {
    float f = 60, drop = 0, pd = .03f, d = .3f, tone = 0, noise = 0, nd = .1f, hz = 4000, q = .8f, metal = 0, md = .1f, mhz = 540, click = 0, drive = 0, claps = 0, pan = 0, level = 1, slide = 0;
    int kind = 1, choke = 0;  // kind: 0 low-passed noise, 1 band, 2 high
};
const char* DRUM_NAMES[12] = {"kick", "rim", "snare", "clap", "snap", "low", "hat", "tom", "shaker", "perc", "open", "crash"};

std::vector<std::array<Hit, 12>>& kits() {
    static std::vector<std::array<Hit, 12>> all = [] {
        std::vector<std::array<Hit, 12>> out;
        size_t size;
        const char* t = resource(2, size);
        std::istringstream in(std::string(t, size));
        std::string line;
        std::array<Hit, 12> base{};
        while (std::getline(in, line)) {  // "& Name" starts a kit from the first one; then "kick f=50 d=.4 …"
            std::istringstream w(line);
            std::string word;
            if (!(w >> word) || word[0] == '#') continue;
            if (word == "&") { out.push_back(out.empty() ? base : out[0]); continue; }
            if (out.empty()) continue;
            int which = -1;
            for (int i = 0; i < 12; i++) if (word == DRUM_NAMES[i]) which = i;
            if (which < 0) continue;
            Hit& h = out.back()[which];
            static const std::map<std::string, float Hit::*> at{{"f", &Hit::f}, {"drop", &Hit::drop}, {"pd", &Hit::pd}, {"d", &Hit::d}, {"tone", &Hit::tone}, {"noise", &Hit::noise}, {"nd", &Hit::nd},
                {"hz", &Hit::hz}, {"q", &Hit::q}, {"metal", &Hit::metal}, {"md", &Hit::md}, {"mhz", &Hit::mhz}, {"click", &Hit::click}, {"drive", &Hit::drive}, {"claps", &Hit::claps}, {"pan", &Hit::pan}, {"level", &Hit::level}, {"slide", &Hit::slide}};
            while (w >> word) {
                size_t eq = word.find('=');
                std::string k = word.substr(0, eq);
                float v = (float)atof(word.c_str() + eq + 1);
                if (auto i = at.find(k); i != at.end()) h.*(i->second) = v;
                else if (k == "kind") h.kind = (int)v;
                else if (k == "choke") h.choke = (int)v;
            }
        }
        if (out.empty()) out.push_back(base);
        return out;
    }();
    return all;
}

struct Drum {
    const Hit* h = nullptr;
    float vel = 0, t = 0, ph = 0, sq[6]{}, amp = 0, namp = 0, mamp = 0, drop = 0, pitch = 1, off = 1;
    Svf nf, mf, mf2;
    Noise n;
    void start(const Hit& hit, float v, float st, float rate, uint32_t seed) {
        h = &hit, vel = v, t = 0, ph = 0, amp = 1, namp = 1, mamp = 1, drop = 1, pitch = semis(st), off = 1, n.s = seed | 1;
        nf.clear(), mf.clear(), mf2.clear();
        nf.set(hit.hz * (.85f + .15f * v), hit.q, rate), mf.set(7200, .8f, rate), mf2.set(hit.mhz * 13, 1.2f, rate);
    }
    void run(float* l, float* r, int many, float rate, float ring) {
        const Hit& k = *h;
        float da = std::exp(-6.9f / (k.d * ring * rate)), dn = std::exp(-6.9f / (k.nd * ring * rate)), dm = std::exp(-6.9f / (k.md * ring * rate)), dd = std::exp(-1 / (k.pd * rate));
        float level = k.level * vel * (.55f + .45f * vel), pl = std::sqrt(.5f * (1 - k.pan)) * 1.41f, pr = std::sqrt(.5f * (1 + k.pan)) * 1.41f;
        static const float ratio[6] = {1, 1.342f, 1.6535f, 1.9523f, 2.1523f, 3.1034f};
        for (int i = 0; i < many; i++) {
            float o = 0;
            if (k.tone > 0) {
                float f = k.f * pitch * (1 + k.drop * drop) * (k.slide != 0 ? semis(k.slide * std::fmin(t / .22f, 1)) : 1);
                ph += f / rate, ph -= (int)ph;
                float x = std::sin(TAU * ph);
                if (k.drive > 0) x = soft(x * (1 + k.drive * 6)) * (1 - k.drive * .25f);
                o += x * amp * k.tone, amp *= da, drop *= dd;
            }
            if (k.click > 0 && t < .004f) o += (n() * .6f + .5f) * k.click * (1 - t / .004f);
            if (k.noise > 0) {
                auto q = nf(n());
                float env = namp;
                if (k.claps > 0) {  // a few hands, not quite together
                    int c = (int)(t / .0105f);
                    env = c < k.claps ? std::exp(-(t - c * .0105f) * 260) : namp;
                    if (c >= k.claps) namp *= dn;
                } else namp *= dn;
                o += (k.kind == 0 ? q.low : k.kind == 1 ? q.band * 1.5f : q.high) * env * k.noise;
            }
            if (k.metal > 0) {
                float m = 0;
                for (int j = 0; j < 6; j++) sq[j] += k.mhz * pitch * ratio[j] / rate, sq[j] -= (int)sq[j], m += sq[j] < .5f ? .17f : -.17f;
                o += mf(mf2(m).band * 1.3f + m * .25f).high * mamp * k.metal * 1.5f, mamp *= dm;
            }
            t += 1 / rate;
            if (off < 1) off *= .996f;
            o *= level * off;
            l[i] += o * pl, r[i] += o * pr;
        }
        float left = std::fmax(k.tone > 0 ? amp : 0, std::fmax(k.noise > 0 ? namp : 0, k.metal > 0 ? mamp : 0));
        if (left * off < 1e-4f) h = nullptr;
    }
};

// ── one note ─────────────────────────────────────────────────────────────────
struct Voice {
    int key = -1;
    float at = 60, to = 60, from = 60, vel = 1, pan = 0, age = 0;  // from: the note its body and object were struck on
    bool down = false, held = false, on = false, plain = true;
    Env amp, mod;
    float drop = 0, lfo = 0, hold_rnd = 0, next_rnd = 0, vib = 0, cut = 0, rel = 1, in = 0;
    float pa[9]{}, pb[9]{}, ps = 0;
    float tune = 0, tone = 0, side = 0, late = 0, wander = 0, hit_t = 1, hit_p = 0, qk = 0, qk_t = 0, qk_p = 0, fell = 0;  // how this note differs from the last, and what it starts with
    Svf hf;
    OnePole qn;
    Svf f[2][2], vow[2][3];
    Line comb[2];
    OnePole nz[2], cd[2];
    Body body;
    Things things;
    StageThing stage;
    FilmThing film;
    Growl growl;
    float rolled = 0;  // how far this step of a roll opens the filter
    Noise n;
};

struct Synth final : Engine {
    using Engine::Engine;
    double sr = 44100;
    float rate = 44100;
    std::vector<Voice> v = std::vector<Voice>(VOICES);
    Drum drum[DRUMS];
    std::vector<float> seen, val;   // each knob as last looked at, and in its own units
    std::vector<int> stack;         // keys held down, for mono and the arp
    std::vector<float> stack_vel;
    bool pedal_down = false;
    float bent = 0, bend_to = 0, wheel_v = 0, clock = 0, arp_left = 0, dust_on = 0;
    int arp_n = -1, arp_way = 1, last_arp[8]{}, last_many = 0, made = 0;
    float roll_left = 0, roll_now = 0;
    double roll_from = 0;
    long long roll_n = -1;
    bool rolls = false, live = false;
    double free_beat = 0, beat_at = 0;
    Noise rnd;

    Drive drv; Crush cr; Shelf lo[2], hi[2]; Svf cut_[2]; Chorus cho; Phaser pha; Echo ech; Room room; Glue gl; Tape tape; Dust dust;
    Glide g_drive, g_crush, g_wow, g_cho, g_pha, g_del, g_rev, g_shim, g_pump, g_glue, g_width, g_vol, g_fb, g_ring;
    bool asleep = true;  // nothing is heard: the next note finds every knob where it is now, not on its way there
    float bl[CHUNK], br[CHUNK], bs[CHUNK], still = 1, pic[4]{};  // pic: the boom, the pitch, the slide and the loudness, for the picture
    struct Polish {  // three bands, the quiet in each brought up and the loud held: an even sheen
        Svf lo[2], hi[2];
        float e[3]{};
        void run(float& l, float& r, float amount, float rate) {
            float* c[2] = {&l, &r};
            float b[2][3];
            for (int i = 0; i < 2; i++) {
                lo[i].set(170, .7f, rate), hi[i].set(2600, .7f, rate);
                b[i][0] = lo[i](*c[i]).low, b[i][2] = hi[i](*c[i]).high, b[i][1] = *c[i] - b[i][0] - b[i][2];
            }
            static const float want[3] = {.20f, .13f, .05f}, up[3] = {140, 220, 500}, down[3] = {7, 12, 20};
            for (int k = 0; k < 3; k++) {
                float x = std::fmax(std::fabs(b[0][k]), std::fabs(b[1][k]));
                e[k] += (x - e[k]) * std::fmin(1, (x > e[k] ? up[k] : down[k]) / rate);
                float g = clamp(std::pow(want[k] / (e[k] + .004f), .42f * amount), .35f, 1 + 2.2f * amount);
                b[0][k] *= g, b[1][k] *= g;
            }
            l = b[0][0] + b[0][1] + b[0][2], r = b[1][0] + b[1][1] + b[1][2];
        }
    } shine;
    Glide g_polish, g_speak, g_anchor;
    Svf sp_lo, sp_hp, sp_lp, an;

    void prepare(double r) override {
        if (!made || r != sr) {
            sr = r, rate = (float)r, made = 1;
            for (Voice& o : v) { for (Line& c : o.comb) c.size((int)(rate / 30)); o.growl.size(rate); }
            cho.size(rate), ech.size(rate), room.size(rate), tape.size(rate), dust.rate(rate), drv.rate(rate);
            for (Glide* g : {&g_drive, &g_crush, &g_wow, &g_cho, &g_pha, &g_del, &g_rev, &g_shim, &g_pump, &g_glue, &g_width, &g_vol, &g_fb, &g_polish, &g_speak, &g_anchor}) g->rate(rate);
            slow = def.id == "subbass" || def.id == "nightfreight" ? 4 : 1;
            g_vol.v = 1, g_width.v = .5f, asleep = true;
            seen.assign(count, -1), val.assign(count, 0);
            Waves::all(), kits();
        }
        look();
    }
    void wipe() {  // a bad number got into the effects: they start afresh, or all would stay silent
        for (int c = 0; c < 2; c++) lo[c] = {}, hi[c] = {}, cut_[c] = {};
        sp_lo = {}, sp_hp = {}, sp_lp = {}, an = {}, shine = {}, pha = {}, gl = {}, cr = {}, drv = {}, tape = {}, dust = {}, cho = {}, ech = {}, room = {};
        for (Glide* g : {&g_drive, &g_crush, &g_wow, &g_cho, &g_pha, &g_del, &g_rev, &g_shim, &g_pump, &g_glue, &g_width, &g_vol, &g_fb, &g_polish, &g_speak, &g_anchor}) g->v = 0;
        cho.size(rate), ech.size(rate), room.size(rate), tape.size(rate), dust.rate(rate), drv.rate(rate), asleep = true;
    }
    void reset() override {
        for (Voice& o : v) o.on = false, o.key = -1;
        for (Drum& d : drum) d.h = nullptr;
        stack.clear(), stack_vel.clear(), last_many = 0, arp_n = -1, pedal_down = false, asleep = true, rolls = false;
        room.clear(), ech.clear(), cho.clear();
        for (auto& l : lit) l = 0;
    }
    double tail() const override { return 6; }
    void look() {  // knobs and macros, into their own units
        for (int i = 1; i < count; i++) {
            float n = knob(i);
            for (size_t m = 0; m < def.macros.size(); m++) {
                float turned = knob(K::m1 + (int)m) - def.macros[m].def;
                if (turned != 0) for (auto& [k, far] : def.macros[m].moves) if (k == i) n += turned * far;
            }
            if (n != seen[i]) seen[i] = n, val[i] = (*def.params)[i].value(n);
        }
    }
    float x(int i) const { return val[i]; }
    int pick(int i) const { return (int)val[i]; }

    // ── keys ──
    void note(int key, float vel) override {
        if (key < 0 || key > 127) return;
        lit[key] = vel > 0;
        look();  // the preset may have changed since the last sound
        if (vel > 0) {
            if (pick(K::kit)) return hit(key, vel);
            for (size_t i = 0; i < stack.size(); i++) if (stack[i] == key) stack.erase(stack.begin() + i), stack_vel.erase(stack_vel.begin() + i), i--;
            if (stack.empty()) arp_n = -1, arp_left = 0, arp_way = 1, roll_n = -1, roll_from = live ? 0 : beat_at;  // on its own a roll starts with the key; in a song it keeps to the bar
            stack.push_back(key), stack_vel.push_back(vel);
            if (!pick(K::arp) && !pick(K::roll)) press(key, vel);
        } else {
            for (size_t i = 0; i < stack.size(); i++) if (stack[i] == key) stack.erase(stack.begin() + i), stack_vel.erase(stack_vel.begin() + i), i--;
            if (!pick(K::arp) && !pick(K::roll)) lift(key);
        }
    }
    static const std::vector<int>& shape_of(int chord) {
        static const std::vector<int> all[] = {{0}, {0, 12}, {0, 7, 12}, {0, 4, 7, 12}, {0, 3, 7, 12}, {0, 2, 7, 12}, {0, 5, 7, 12}, {0, 7, 11, 16}, {0, 7, 10, 15}, {0, 7, 10, 16}, {0, 7, 11, 14, 16}, {0, 7, 10, 14, 15}, {0, 7, 10, 15, 17}};
        return all[(int)clamp((float)chord, 0, 12)];
    }
    void press(int key, float vel) {
        auto& notes = shape_of(pick(K::chord));
        float each = notes.size() > 1 ? 1 / std::pow((float)notes.size(), .35f) : 1;
        for (size_t i = 0; i < notes.size(); i++) start(key, key + notes[i], vel * each, notes.size() == 1);
    }
    void lift(int key) {
        int mode = pick(K::mode);
        if (mode && !stack.empty()) {  // back to the key still held
            for (Voice& o : v) if (o.on && o.down) o.to = (float)stack.back() + (o.to - o.key), o.key = stack.back(), o.down = true, o.fell = 0;
            return;
        }
        for (Voice& o : v) if (o.on && o.key == key && o.down) { o.down = false; if (!pedal_down) let(o); else o.held = true; }
    }
    void let(Voice& o) { o.held = false, o.amp.off(), o.mod.off(); }
    void pedal(bool down) override {
        pedal_down = down;
        if (!down) for (Voice& o : v) if (o.held) let(o);
    }
    void bend(float st) override { bend_to = st; }
    void wheel(float a) override { wheel_v = a; }
    void start(int key, int pitch, float vel, bool one) {
        int mode = one ? pick(K::mode) : 0;
        if (mode)
            for (Voice& o : v)
                if (o.on && o.amp.stage != Env::OUT) {
                    o.key = key, o.to = (float)pitch, o.down = true, o.held = false;
                    if (x(K::glide) < .001f) o.at = o.to;
                    if (mode == 1) o.vel = vel, begin(o, false);
                    return;
                }
        Voice* best = nullptr;
        for (Voice& o : v) if (o.on && o.key == key && o.to == pitch && !o.down) let(o);  // the same key again: the old one makes room
        float worst = 1e9f;
        for (Voice& o : v) {
            float worth = !o.on ? -1 : (o.down ? 2 : 0) + o.amp.v + 1 / (1 + o.age);
            if (worth < worst) worst = worth, best = &o;
        }
        Voice& o = *best;
        float was = -1;
        for (Voice& q : v) if (&q != &o && q.on) was = q.to;
        o.key = key, o.to = (float)pitch, o.at = x(K::glide) > .001f && last_pitch > 0 && (mode || was >= 0 || one) ? last_pitch : (float)pitch;
        last_pitch = (float)pitch;
        o.vel = vel, o.down = true, o.held = false, o.age = 0, o.on = true;
        begin(o, true);
    }
    float last_pitch = 0, tempo = 120;
    void begin(Voice& o, bool fresh) {
        o.amp.on(), o.mod.on(), o.mod.v = fresh ? 0 : o.mod.v, o.drop = 1, o.in = 0, o.rel = 1;
        if (fresh) {
            o.amp.v = 0, o.lfo = 0, o.vib = 0, o.n.s = rnd.bits() | 1, o.pan = 0;
            for (auto& c : o.f) for (auto& s : c) s.clear();
            for (auto& c : o.vow) for (auto& s : c) s.clear();
            if (pick(K::f_type) == 8) for (Line& c : o.comb) c.clear();
            bool many = pick(K::a_uni) > 1 || pick(K::b_uni) > 1;
            for (int i = 0; i < 9; i++) o.pa[i] = many ? rnd.up() : 0, o.pb[i] = many ? rnd.up() : 0;
            o.ps = 0, o.growl.clear();
            o.tune = rnd(), o.tone = rnd(), o.side = rnd(), o.late = rnd(), o.wander = 0;
        }
        o.hit_t = 0, o.hit_p = 0, o.hf.clear(), o.fell = 0, o.from = o.to;
        if (x(K::quake) > .001f) o.qk = 1, o.qk_t = 0, o.qk_p = 0;
        if (int kind = pick(K::body)) {
            float touch = mix(1, o.vel, x(K::vel));
            o.body.strike(kind, o.to, touch, x(K::body_tone), x(K::body_decay), rate, rnd.bits());
        } else o.body.n = 0;
        if (int kind = pick(K::thing)) o.things.start(kind, o.to, mix(1, o.vel, x(K::vel)), x(K::thing_tone), x(K::thing_ring), rate, rnd.bits());
        else o.things.kind = 0;
        float touch = mix(1, o.vel, x(K::vel));
        o.rolled = roll_now;
        if (int kind = pick(K::stage)) o.stage.start(kind, pick(K::stage_how), o.to, touch, x(K::stage_tone), x(K::stage_ring), x(K::stage_size), x(K::stage_air), x(K::stage_shake), rate, rnd.bits());
        else o.stage.over = true;
        if (int kind = pick(K::film)) {
            static const float bars[] = {0, 2, 4, 8, 16, 32};
            int len = pick(K::film_time);
            o.film.start(kind, o.to, touch, x(K::film_tone), x(K::film_weight), x(K::film_grit), len ? bars[len] * 60 / tempo : x(K::film_len), rate, rnd.bits(), beat_at);
        } else o.film.over = true;
    }
    void hit(int key, float vel) {
        auto& all = kits();
        const Hit& h = all[(size_t)std::min(pick(K::kit) - 1, (int)all.size() - 1)][key % 12];
        if (h.choke) for (Drum& d : drum) if (d.h && d.h->choke == h.choke) d.off = .995f;
        Drum* best = &drum[0];
        for (Drum& d : drum) { if (!d.h) { best = &d; break; } if (d.t > best->t) best = &d; }
        best->start(h, mix(1, vel, x(K::vel)), x(K::a_semi) + x(K::a_fine) / 100, rate, rnd.bits());
    }

    // ── the arp, on the song's own beat ──
    void arpeggio(int n, double beats) {
        static const float len[] = {1, .5f, 1 / 3.f, .25f, 1 / 6.f, .125f};
        float step = len[pick(K::arp_rate)];
        if (arp_left > 0 && (arp_left -= (float)beats) <= 0) for (int i = 0; i < last_many; i++) lift_voice(last_arp[i]);
        if (stack.empty()) { if (last_many) { for (int i = 0; i < last_many; i++) lift_voice(last_arp[i]); last_many = 0; } return; }
        double at = beat_at / step;
        long long now = (long long)std::floor(at + 1e-6), before = (long long)std::floor((beat_at - beats) / step + 1e-6);
        if (arp_n >= 0 && now == before) return;
        std::vector<int> notes;
        std::vector<int> sorted = stack;
        std::sort(sorted.begin(), sorted.end());
        for (int o = 0; o < pick(K::arp_oct); o++) for (int k : sorted) for (int c : shape_of(pick(K::chord))) if (c < 12 || pick(K::chord) == 1) notes.push_back(k + c + 12 * o);
        int many = (int)notes.size(), kind = pick(K::arp);
        for (int i = 0; i < last_many; i++) lift_voice(last_arp[i]);
        last_many = 0, arp_n++;
        float vel = stack_vel.back();
        if (kind == 5) for (int i = 0; i < std::min(many, 8); i++) last_arp[last_many++] = notes[i];
        else {
            int i = 0, span = std::max(1, 2 * many - 2);
            if (kind == 1) i = arp_n % many;
            if (kind == 2) i = many - 1 - arp_n % many;
            if (kind == 3) i = arp_n % span, i = i < many ? i : span - i;
            if (kind == 4) i = (int)(rnd.up() * many) % many;
            last_arp[last_many++] = notes[i];
        }
        for (int i = 0; i < last_many; i++) start(1000 + last_arp[i], last_arp[i], vel * (arp_n % 4 ? .86f : 1), kind != 5);
        arp_left = step * mix(.12f, 1.02f, x(K::arp_gate));
        (void)n;
    }
    void lift_voice(int pitch) { for (Voice& o : v) if (o.on && o.key == 1000 + pitch) o.down = false, let(o); }

    // ── one held key, rolling ──
    void rolling(double beats) {
        if (roll_left > 0 && (roll_left -= (float)beats) <= 0) unroll();
        if (stack.empty()) { if (rolls) unroll(), rolls = false; return; }
        rolls = true;
        const RollKind& k = roll_kind(pick(K::roll) - 1);
        double at = (beat_at - roll_from) / k.each + 1e-6;
        long long now = (long long)std::floor(at);
        if ((now & 1) && at - now < x(K::roll_swing) * .6f) return;  // not yet
        if (now == roll_n) return;
        roll_n = now;
        int many = (int)std::strlen(k.steps), i = (int)(((now % many) + many) % many);
        if (k.steps[i] == '.') return;
        unroll();
        static const float turn[16] = {0, .45f, .2f, .7f, .1f, .55f, .3f, 1, 0, .5f, .25f, .8f, .15f, .6f, .9f, .4f};
        float hard = (k.steps[i] - '0') / 9.f, vel = stack_vel.back() * mix(1, hard * hard * hard, x(K::roll_accent));
        roll_now = x(K::roll_move) * turn[((now % 16) + 16) % 16] * 3;
        const std::vector<int> held = stack;
        for (int key : held) for (int c : shape_of(pick(K::chord))) start(2000 + key + c, key + c, vel, held.size() == 1);
        roll_now = 0, roll_left = k.each * mix(.18f, 1.05f, x(K::roll_len));
    }
    void unroll() { for (Voice& o : v) if (o.on && o.key >= 2000 && o.down) o.down = false, let(o); roll_left = 0; }

    // ── a voice, sixteen samples at a time ──
    static void oscillator(const float* t, float* ph, int uni, float step, float det, float wide, float bend, float level, const float* fm, float* l, float* r, int n) {
        float each = level / std::pow((float)uni, .55f), m = .5f - .47f * bend;
        for (int u = 0; u < uni; u++) {
            float place = uni > 1 ? u * 2.f / (uni - 1) - 1 : 0;
            float cents = place * (.35f + .65f * std::fabs(place)) * det * det * .85f + place * det * .06f, st = step * semis(cents);
            float pan = place * wide * (std::min(u, uni - 1 - u) & 1 ? 1.f : -1.f), gl = each * std::sqrt(.5f * (1 - pan)) * 1.414f, gr = each * std::sqrt(.5f * (1 + pan)) * 1.414f, p = ph[u];
            for (int i = 0; i < n; i++) {
                float q = p;
                if (fm) q += fm[i], q -= std::floor(q);
                if (bend > .001f) q = q < m ? q * .5f / m : .5f + (q - m) * .5f / (1 - m);
                float s = Waves::look(t, q);
                l[i] += s * gl, r[i] += s * gr;
                p += st, p -= (int)p;
            }
            ph[u] = p;
        }
    }
    float lfo_wave(Voice& o, float p) {
        switch (pick(K::l_shape)) {
            case 1: return 1 - 4 * std::fabs(p - .5f);
            case 2: return 1 - 2 * p;
            case 3: return 2 * p - 1;
            case 4: return p < .5f ? 1.f : -1.f;
            case 5: return o.hold_rnd;
            case 6: return mix(o.hold_rnd, o.next_rnd, p * p * (3 - 2 * p));
            default: return std::sin(TAU * p);
        }
    }
    void voice(Voice& o, int n, const Timing& t) {
        const Waves& w = Waves::all();
        o.age += n / rate;
        o.amp.set(x(K::e_a), x(K::e_d), x(K::e_s), x(K::e_r), rate), o.mod.set(x(K::g_a), x(K::g_d), x(K::g_s), x(K::g_r), rate);
        float glide = x(K::glide);
        if (glide > .001f) o.at += (o.to - o.at) * (1 - std::exp(-n * 3.2f / (glide * rate))); else o.at = o.to;
        float drop_t = x(K::p_time);
        o.drop *= std::exp(-n * 1.6f / (drop_t * rate));
        // the slow waves
        float p, was = o.lfo;
        int stretch = 0;
        if (int w2 = pick(K::wob)) o.lfo = p = wobbling(w2 - 1, beat_at - roll_from, stretch);
        else if (int s = pick(K::l_sync)) { p = (float)std::fmod(beat_at / sync_beats(s), 1.0); if (p < 0) p += 1; o.lfo = p; }
        else o.lfo += x(K::l_rate) * n / rate, o.lfo -= (int)o.lfo, p = o.lfo;
        if (p < was || o.age * rate <= n) o.hold_rnd = o.next_rnd, o.next_rnd = rnd();
        float fade = x(K::l_fade) > .001f ? clamp(o.age / x(K::l_fade), 0, 1) : 1, l = lfo_wave(o, p) * fade;
        o.vib += x(K::vib_rate) * n / rate, o.vib -= (int)o.vib;
        float lp = x(K::l_pitch), vib = x(K::vib) + wheel_v * .5f;
        float key = o.at + bent + x(K::p_amt) * o.drop + l * lp * lp * 12 + std::sin(TAU * o.vib) * vib * vib * .9f * clamp(o.age * 2.5f, 0, 1);
        if (float far = x(K::fall); far > .01f && !o.down && !o.held) o.fell += (1 - o.fell) * (1 - std::exp(-n * 1.8f / (std::fmax(.02f, x(K::e_r)) * rate))), key -= far * o.fell;
        const float life = x(K::life);
        if (life > .001f) o.wander += (rnd() - o.wander) * std::fmin(1, n * 1.5f / rate), key += life * (o.tune * .07f + o.wander * .5f);

        float mod[CHUNK], env[CHUNK];
        for (int i = 0; i < n; i++) env[i] = o.amp.step(), mod[i] = o.mod.step();
        float touch = mix(1, std::pow(o.vel, 1.4f), x(K::vel));
        float L[CHUNK]{}, R[CHUNK]{}, fm[CHUNK], bL[CHUNK]{}, bR[CHUNK]{};
        float hz = key_hz(key), warp = x(K::l_warp) * (.5f + .5f * l);
        bool osc = o.amp.stage != Env::IDLE || env[0] > 0;
        if (osc) {
            float depth = x(K::fm), lb = x(K::b_level), la = x(K::a_level);
            if (lb > .001f || depth > .001f) {
                float st = hz * semis(x(K::b_semi) + x(K::b_fine) / 100) / rate;
                oscillator(w.table(pick(K::b_wave), st), o.pb, depth > .001f ? 1 : pick(K::b_uni), st, x(K::b_det), x(K::b_wide), clamp(x(K::b_shape) + warp, 0, 1), 1, nullptr, bL, bR, n);
                for (int i = 0; i < n; i++) fm[i] = (bL[i] + bR[i]) * .5f * depth * depth * 1.6f * (.25f + .75f * mod[i] + (x(K::g_s) > .99f)), L[i] += bL[i] * lb, R[i] += bR[i] * lb;
            }
            if (la > .001f) {
                float st = hz * semis(x(K::a_semi) + x(K::a_fine) / 100) / rate;
                oscillator(w.table(pick(K::a_wave), st * (1 + 3 * depth)), o.pa, pick(K::a_uni), st, x(K::a_det), x(K::a_wide), clamp(x(K::a_shape) + warp, 0, 1), la, depth > .001f ? fm : nullptr, L, R, n);
            }
            if (float ln = x(K::noise); ln > .001f) {
                float col = x(K::noise_tone);
                for (int c = 0; c < 2; c++) o.nz[c].low(200 * std::exp2(col * 6.6f), rate);
                for (int i = 0; i < n; i++) L[i] += o.nz[0].lp(o.n()) * ln * .8f, R[i] += o.nz[1].lp(o.n()) * ln * .8f;
            }
        }
        // the filter
        int ft = pick(K::f_type);
        float cut = std::log2(x(K::f_cut)) + x(K::f_env) * 8 * mod[n - 1] + x(K::l_cut) * 4 * l + x(K::f_key) * (o.at - 60) / 12 + x(K::f_vel) * (o.vel - 1) * 4 + life * o.tone * .35f + o.rolled;
        o.cut = o.age * rate <= n ? cut : o.cut + (cut - o.cut) * .6f;
        float fc = std::exp2(clamp(o.cut, 4, 14.4f)), res = x(K::f_res), q = .6f + res * res * 14, push = x(K::f_drive);
        bool open = ft == 0 || (ft <= 2 && fc > 18500 && res < .02f && push < .01f);
        if (osc && !open) {
            float* c[2] = {L, R};
            float g = 1 + push * push * 14, back = 1 / std::pow(g, .55f);
            for (int ch = 0; ch < 2; ch++) {
                float* s = c[ch];
                if (push > .01f) for (int i = 0; i < n; i++) s[i] = soft(s[i] * g) * back;
                if (ft == 7) {
                    static const float V[5][3] = {{290, 2250, 3000}, {430, 1980, 2550}, {740, 1200, 2600}, {470, 850, 2550}, {320, 720, 2300}};
                    float at = clamp((o.cut - 6) / 8, 0, 1) * 3.999f;
                    int a = (int)at;
                    float f = at - a;
                    for (int k = 0; k < 3; k++) o.vow[ch][k].set(mix(V[a][k], V[a + 1][k], f), 5 + 7 * res, rate);
                    for (int i = 0; i < n; i++) s[i] = (o.vow[ch][0](s[i]).band * 1.4f + o.vow[ch][1](s[i]).band + o.vow[ch][2](s[i]).band * .6f) * .55f + s[i] * .06f;
                } else if (ft == 8) {
                    float d = rate / clamp(fc * .25f, 32, 4000);
                    o.cd[ch].low(7500, rate);
                    for (int i = 0; i < n; i++) { float y = s[i] + o.cd[ch].lp(o.comb[ch].get(std::fmax(2, d))) * (.55f + .42f * res); o.comb[ch].put(soft(y * .5f) * 2); s[i] = y * .5f; }
                } else {
                    Svf &a = o.f[ch][0], &b = o.f[ch][1];
                    bool four = ft == 2 || ft == 5;
                    a.set(fc, four ? std::fmin(q, .6f + res * 1.2f) : q, rate);
                    if (four) b.set(fc, q, rate);
                    for (int i = 0; i < n; i++) {
                        auto y = a(s[i]);
                        float out = ft <= 2 ? y.low : ft == 3 ? y.band * (1 + res) : ft == 6 ? y.low + y.high : y.high;
                        if (four) { auto z = b(out); out = ft == 2 ? z.low : z.high; }
                        s[i] = out;
                    }
                    if (res > .3f) for (int i = 0; i < n; i++) s[i] = soft(s[i] * .7f) * 1.43f;
                }
            }
        }
        if (int kind = pick(K::growl); osc && kind) {
            static const float said[12] = {0, .42f, -.25f, .6f, .15f, -.4f, .5f, .3f, -.15f, .7f, -.3f, .55f};
            float open = x(K::growl_open) + (.5f + .5f * l) * x(K::growl_move) + said[stretch % 12] * x(K::wob_vary);
            o.growl.run(L, R, n, kind - 1, open, x(K::growl_bite), x(K::growl_wide), hz, rate);
            if (!whole(L, R, n)) o.growl.clear();
        }
        // under the filter: the sub and what's struck
        float under[CHUNK]{};
        const float clean = x(K::sub_clean);
        if (float ls = x(K::sub); osc && ls > .001f) {
            static const int shapes[] = {0, 1, 3, 2};
            float st = hz * semis((pick(K::sub_oct) - 2) * 12.f) / rate, q0 = o.ps;
            const float* t0 = w.table(shapes[pick(K::sub_wave)], st);
            for (int i = 0; i < n; i++) { float s = Waves::look(t0, q0) * ls * .95f; L[i] += s * (1 - clean), R[i] += s * (1 - clean), under[i] = s * clean, q0 += st, q0 -= (int)q0; }
            o.ps = q0;
        }
        float la = x(K::l_amp), dip = la > .001f ? 1 - la * (.5f - .5f * l) : 1, pan = clamp(x(K::l_pan) * l + life * o.side * .22f + x(K::spread) * clamp((o.at - 60) / 30, -1, 1) * .7f, -1, 1), gl = touch * dip * (1 - std::fmax(0, pan)), gr = touch * dip * (1 + std::fmin(0, pan));
        for (int i = 0; i < n; i++) bl[i] += L[i] * env[i] * gl * .30f, br[i] += R[i] * env[i] * gr * .30f, bs[i] += under[i] * env[i] * touch * .30f;
        if (float hard = x(K::strike); hard > .001f && o.hit_t < .25f) {  // what comes before the tone
            struct Hit { float hz, q, fall, tone, noise, drop; };
            static const Hit kinds[] = {{5200, .8f, .0035f, 0, 1.1f, 0}, {3100, 2.2f, .009f, .25f, 1.5f, 24}, {1500, 1.4f, .014f, .35f, 1, 7}, {2600, .6f, .07f, 0, .55f, 0}, {180, .9f, .03f, 1, .3f, 19}, {2100, 5, .045f, .12f, 1.6f, 0}};
            const Hit& k = kinds[std::clamp(pick(K::strike_type), 0, 5)];
            float follow = std::exp2((o.at - 60) / 36), g = hard * hard * 1.1f * std::pow(o.vel, 1.3f), fall = std::exp(-1 / (k.fall * (1 + life * o.late * .2f) * rate)), e = std::exp(-o.hit_t / k.fall);
            o.hf.set(k.hz * follow, k.q, rate);
            for (int i = 0; i < n; i++, o.hit_t += 1 / rate) {
                float up = k.fall > .04f ? std::fmin(1, o.hit_t * 160) : 1, s = o.hf(o.n()).band * k.noise;
                if (k.tone > 0) o.hit_p += hz * semis(k.drop * e) / rate, o.hit_p -= (int)o.hit_p, s += std::sin(TAU * o.hit_p) * k.tone;
                s *= e * up * g, e *= fall, bl[i] += s * gl, br[i] += s * gr;
            }
        }
        if (o.qk > 1e-4f) {  // the impact: a boom that falls to 30 Hz, the thud of air in front of it, and its rumble
            float amt = x(K::quake), len = x(K::quake_len), g = amt * (.35f + .65f * amt) * (.3f + .7f * o.vel) * .5f, fade = std::exp(-n * 4.6f / (len * rate)), e = o.qk, step = std::pow(fade, 1.f / n);
            for (int i = 0; i < n; i++, o.qk_t += 1 / rate) {
                float hz2 = 30 + 34 * std::exp(-o.qk_t / .16f) + 150 * std::exp(-o.qk_t / .018f);
                o.qk_p += hz2 / rate, o.qk_p -= (int)o.qk_p;
                if ((i & 7) == 0) o.qn.low(70 + 2600 * std::exp(-o.qk_t / .035f), rate);
                float s = soft(std::sin(TAU * o.qk_p) * 1.7f) * 1.05f + o.qn.lp(o.n()) * (.5f * std::exp(-o.qk_t / .05f) + .35f);
                s *= e * g * std::fmin(1, o.qk_t * 1500), e *= step, bl[i] += s, br[i] += s;
            }
            o.qk = e;
        }
        const bool played = !o.stage.over, shown = !o.film.over;
        if (o.body.n || o.things.kind || played || shown) {
            std::memset(L, 0, sizeof L), std::memset(R, 0, sizeof R);
            if (o.things.kind) {
                o.things.run(L, R, n, semis(key - o.from), o.down || o.held);
                if (!whole(L, R, n)) o.things.kind = 0;  // a broken object is let go, and never reaches the effects
                for (int i = 0; i < n; i++) L[i] *= x(K::thing_level), R[i] *= x(K::thing_level);
            }
            if (played) {
                float A[CHUNK]{}, B[CHUNK]{};
                o.stage.run(A, B, n, semis(key - o.from), o.down || o.held);
                if (!whole(A, B, n)) o.stage.over = true;
                for (int i = 0; i < n; i++) L[i] += A[i] * x(K::stage_level), R[i] += B[i] * x(K::stage_level);
            }
            if (shown) {
                float A[CHUNK]{}, B[CHUNK]{};
                o.film.run(A, B, n, semis(key - o.from), o.down || o.held, beat_at, tempo);
                if (!whole(A, B, n)) o.film.over = true;
                for (int i = 0; i < n; i++) L[i] += A[i] * x(K::film_level), R[i] += B[i] * x(K::film_level);
            }
            if (o.body.n) o.body.run(L, R, n, semis(key - o.from + x(K::a_fine) / 100 * 0), x(K::body_level));
            if (!whole(L, R, n)) o.body.n = 0;
            float a = o.in, b = x(K::e_a) > .005f ? a + (1 - a) * (1 - std::exp(-n * 2.2f / (x(K::e_a) * rate))) : 1, r0 = o.rel;
            bool gone = !o.down && !o.held;
            float r1 = gone ? r0 * std::exp(-n * 4.6f / (std::fmax(x(K::e_r), o.body.holds || o.things.kind || played || shown ? .01f : .06f) * rate)) : r0;
            for (int i = 0; i < n; i++) {
                float f = (float)i / n, g = mix(a, b, f) * mix(r0, r1, f) * dip;
                bl[i] += L[i] * g * touch * .42f * (1 - std::fmax(0, pan)), br[i] += R[i] * g * touch * .42f * (1 + std::fmin(0, pan));
            }
            o.in = b, o.rel = r1;
        }
        if (o.things.kind && (o.rel < 1e-4f || o.things.done())) o.things.kind = 0;
        if (o.rel < 1e-4f) o.stage.over = o.film.over = true;
        const bool more = !o.stage.over || !o.film.over;
        bool silent = !more && (!o.body.n || o.rel < 1e-4f || (((int)(o.age * rate) / CHUNK) % 64 == 0 && o.body.left() < 2e-5f)) && !o.things.kind;
        bool quiet = o.amp.stage == Env::IDLE || (x(K::a_level) + x(K::b_level) + x(K::sub) + x(K::noise) < .001f && (o.body.n != 0 || pick(K::thing) || pick(K::stage) || pick(K::film) || !o.down));
        if (silent && quiet && o.qk <= 1e-4f) o.on = false;
        pic[0] = std::fmax(pic[0], o.qk * x(K::quake)), pic[1] = key, pic[2] = std::fmax(pic[2], std::fmin(1, std::fabs(o.to - o.at) / 7)), pic[3] = std::fmax(pic[3], o.amp.v);
        (void)t;
    }

    void run(const float* const*, float** out, int n, const Timing& t) override {
        look();
        double per = t.tempo / 60 / sr;
        if (t.playing) free_beat = t.beat;
        tempo = (float)std::fmax(t.tempo, 20), live = t.playing;
        for (int at = 0; at < n; at += CHUNK) {
            int m = std::min(CHUNK, n - at);
            beat_at = free_beat, free_beat += m * per;
            bent += (bend_to - bent) * .1f;
            std::memset(bl, 0, sizeof bl), std::memset(br, 0, sizeof br), std::memset(bs, 0, sizeof bs);
            if (pick(K::roll)) rolling(m * per);
            else if (rolls) unroll(), rolls = false;
            if (pick(K::arp) && !pick(K::roll)) arpeggio(m, m * per);
            else if (last_many) { for (int i = 0; i < last_many; i++) lift_voice(last_arp[i]); last_many = 0; }
            bool any = false;
            pic[0] = pic[2] = pic[3] = 0;
            for (Voice& o : v) if (o.on) voice(o, m, t), any = true;
            float ring = mix(.45f, 1.55f, x(K::body_decay));
            for (Drum& d : drum) if (d.h) d.run(bl, br, m, rate, ring), any = true;
            still = any ? 0 : still + m;
            if (!whole(bl, br, m)) for (Voice& o : v) o.on = false;
            effects(bl, br, m, t, any);
            if (!whole(bl, br, m)) wipe();
            for (int i = 0; i < m; i++) out[0][at + i] = bl[i], out[1][at + i] = br[i];
        }
        beat = (float)free_beat;
        extra[0] = pic[0], extra[1] = clamp(pic[1] / 96, 0, 1), extra[2] = pic[2], extra[3] = pic[3];
        show(out[0], out[1], n);
    }

    void effects(float* l, float* r, int n, const Timing& t, bool any) {
        if (any && asleep) {
            g_drive.land(x(K::drive)), g_crush.land(x(K::crush)), g_wow.land(x(K::wow)), g_cho.land(x(K::chorus)), g_pha.land(x(K::phaser)), g_del.land(x(K::delay)), g_fb.land(x(K::d_fb)), g_rev.land(x(K::rev)), g_shim.land(x(K::shimmer));
            g_pump.land(x(K::pump)), g_glue.land(x(K::glue)), g_width.land(x(K::width)), g_vol.land(db(x(K::volume))), g_polish.land(x(K::polish)), g_speak.land(x(K::speakers)), g_anchor.land(x(K::anchor));
        }
        asleep = true;
        if (still > rate * 12) return;  // everything has died away: nothing to do
        int dt = pick(K::drive_type);
        float sec = (float)(60 / t.tempo), wide = x(K::width), pump = x(K::pump);
        static const float every[] = {1, 2, .5f, .25f};
        float pb = every[pick(K::pump_rate)], low = x(K::low), high = x(K::high), lc = x(K::locut);
        for (int c = 0; c < 2; c++) lo[c].set(low, 180, rate, false), hi[c].set(high, 4200, rate, true), cut_[c].set(lc, .7f, rate);
        sp_lo.set(110, .7f, rate), sp_hp.set(150, .7f, rate), sp_lp.set(1600, .7f, rate), an.set(140, .7f, rate);
        dust_on += ((any || t.playing ? 1.f : 0.f) - dust_on) * .002f;
        Room::Set rs;
        rs.size = x(K::rev_size), rs.decay = .5f * std::exp2(rs.size * 5), rs.tone = x(K::rev_tone), rs.pre = .012f;
        float vol = db(x(K::volume)), dirt = x(K::dust), echo = echo_beats(pick(K::d_time)) * sec;
        for (int i = 0; i < n; i++) {
            float a = l[i], b = r[i];
            if (dirt > .001f) { float d = dust.run(dirt) * dust_on; a += d, b += d * .92f; }
            float k = g_wow(x(K::wow));
            if (k > .002f) tape.run(a, b, k, k * .6f);
            k = g_drive(x(K::drive));
            if (k > .002f || dt) { if (k > .002f) drv.run(a, b, dt, k); }
            k = g_crush(x(K::crush));
            if (k > .002f) cr.run(a, b, k, k * .7f);
            if (low) a = lo[0](a), b = lo[1](b);
            if (high) a = hi[0](a), b = hi[1](b);
            if (lc > 11) a = cut_[0](a).high, b = cut_[1](b).high;
            k = g_polish(x(K::polish));
            if (k > .002f) shine.run(a, b, k, rate);
            k = g_cho(x(K::chorus));
            if (k > .002f) cho.run(a, b, k, .55f);
            k = g_pha(x(K::phaser));
            if (k > .002f) pha.run(a, b, k, .22f, rate);
            float ea = 0, eb = 0, wet = g_del(x(K::delay));
            ech.run(a, b, ea, eb, echo, echo, g_fb(x(K::d_fb)) * .92f, x(K::d_tone), 0, 1);
            a += ea * wet, b += eb * wet;
            wet = g_rev(x(K::rev));
            rs.shimmer = g_shim(x(K::shimmer));
            if (wet > .0005f) { float ra, rb; room.run(a, b, ra, rb, rs); a = a * (1 - wet * .35f) + ra * wet * .72f, b = b * (1 - wet * .35f) + rb * wet * .72f; }
            a += bs[i], b += bs[i];
            k = g_pump(pump);
            if (k > .002f) { double at = beat_at + i * t.tempo / 60 / sr; float d = 1 - k * (1 - duck((float)(std::fmod(at / pb, 1.0) + (at < 0)), .45f)); a *= d, b *= d; }
            k = g_glue(x(K::glue));
            if (k > .002f) gl.run(a, b, k, rate);
            k = g_speak(x(K::speakers));
            if (k > .002f) {  // the lows alone, bent till they have overtones, and only those put back
                float y = soft(sp_lo((a + b) * .5f).low * 7);
                y = sp_lp(sp_hp(y + .5f * y * y).high).low * k * .3f, a += y, b += y;
            }
            k = g_width(wide);
            float mid = (a + b) * .5f, side = (a - b) * k;
            k = g_anchor(x(K::anchor));
            if (k > .002f) side = mix(side, an(side).high, k);
            float g = g_vol(vol);
            l[i] = ceiling((mid + side) * g), r[i] = ceiling((mid - side) * g);
            if (std::fabs(l[i]) + std::fabs(r[i]) > 3e-4f) asleep = false;
        }
    }
};

}  // namespace

Engine* make_synth(const Def& d) { return new Synth(d); }
