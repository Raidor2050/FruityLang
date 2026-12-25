// Beatmaker: a drum machine and a bassline in one instrument. Twelve drums sit where General MIDI
// puts them (C3 to B3 in FL: kick, rim, snare, clap, ...), the bass plays on the keys around them.
// Every sound is made here from oscillators and noise, the way the classic drum machines did it:
// no samples, so nothing to license and nothing to load.
#include "dsp.h"
#include "engine.h"
#include "waves.h"
#include <array>
#include <map>
#include <sstream>
#include <string>

namespace {

constexpr int PADS = 12, HITS = 18, CHUNK = 32;

// ── one drum of a kit, as beats.txt describes it ────────────────────────────
struct Spec {
    float f = 0, drop = 0, pd = .03f, d = .3f, hold = 0, f2 = 0, l2 = 0, d2 = 1, tri = 0, tone = 0;  // the skin: a pitch that falls
    float noise = 0, nd = .1f, na = 0, hz = 5000, q = .7f, hp = 0, claps = 0, gap = .0095f, tail = 1;  // the snares, the hands
    float metal = 0, md = .08f, mhz = 205.3f, mbp = 8000, mn = 6;                                    // six square waves: hats, bells
    float click = 0, ck = 1800, drive = 0, level = 1, pan = 0, slide = 0, lp = 0, send = 0;
    int kind = 1, choke = 0;  // kind: how the noise is filtered, 0 low, 1 band, 2 high
};
struct Kit {
    std::array<Spec, PADS> pad{};
    float crush = 0, lp = 0, sat = 0;
};
const char* PAD_NAMES[PADS] = {"kick", "rim", "snare", "clap", "snap", "lotom", "hat", "perc", "shaker", "tom", "open", "cymbal"};

const std::vector<Kit>& kits() {
    static std::vector<Kit> all = [] {
        std::vector<Kit> out;
        size_t size;
        const char* t = resource(4, size);
        std::istringstream in(std::string(t, size));
        std::string line;
        static const std::map<std::string, float Spec::*> at{{"f", &Spec::f}, {"drop", &Spec::drop}, {"pd", &Spec::pd}, {"d", &Spec::d}, {"hold", &Spec::hold}, {"f2", &Spec::f2},
            {"l2", &Spec::l2}, {"d2", &Spec::d2}, {"tri", &Spec::tri}, {"tone", &Spec::tone}, {"noise", &Spec::noise}, {"nd", &Spec::nd}, {"na", &Spec::na}, {"hz", &Spec::hz},
            {"q", &Spec::q}, {"hp", &Spec::hp}, {"claps", &Spec::claps}, {"gap", &Spec::gap}, {"tail", &Spec::tail}, {"metal", &Spec::metal}, {"md", &Spec::md},
            {"mhz", &Spec::mhz}, {"mbp", &Spec::mbp}, {"mn", &Spec::mn}, {"click", &Spec::click}, {"ck", &Spec::ck}, {"drive", &Spec::drive}, {"level", &Spec::level},
            {"pan", &Spec::pan}, {"slide", &Spec::slide}, {"lp", &Spec::lp}, {"send", &Spec::send}};
        while (std::getline(in, line)) {  // "& Name" starts a kit as a copy of the first; then "kick f=50 d=.4 …"
            std::istringstream w(line);
            std::string word;
            if (!(w >> word) || word[0] == '#') continue;
            if (word == "&") { out.push_back(out.empty() ? Kit{} : out[0]); continue; }
            if (out.empty()) continue;
            Kit& k = out.back();
            int which = -1;
            for (int i = 0; i < PADS; i++) if (word == PAD_NAMES[i]) which = i;
            while (w >> word) {
                size_t eq = word.find('=');
                std::string key = word.substr(0, eq);
                float v = (float)atof(word.c_str() + eq + 1);
                if (which < 0) {
                    if (key == "crush") k.crush = v;
                    else if (key == "lp") k.lp = v;
                    else if (key == "sat") k.sat = v;
                    continue;
                }
                Spec& s = k.pad[which];
                if (auto i = at.find(key); i != at.end()) s.*(i->second) = v;
                else if (key == "kind") s.kind = (int)v;
                else if (key == "choke") s.choke = (int)v;
            }
        }
        if (out.empty()) out.push_back(Kit{});
        return out;
    }();
    return all;
}

// What the knobs say about one hit
struct Touch {
    float tune = 1, decay = 1, gain = 1, punch = .5f, snap = .5f, body = .5f, air = .5f, rate = 44100;
};

struct Hit {
    int pad = -1;
    const Spec* s = nullptr;
    float t = 0, ph = 0, ph2 = 0, amp = 1, amp2 = 1, namp = 1, mamp = 1, pe = 1, off = 1, fade = 1, c1 = 0, c2 = 0, sq[6]{}, seen = 0;
    float f = 60, drop = 0, da = 1, da2 = 1, dn = 1, dm = 1, dp = 1, dc1 = 1, dc2 = 1, gain = 1, tone = 0, nl = 0, ml = 0, cl = 0, gl = 1, gr = 1, drv = 0, mhz = 200;
    float gaps[8]{}, burst = 0, end_bursts = 0, slide = 0, send = 0;
    Svf nf, nh, mb, mh;
    OnePole lp;
    Noise n;

    void start(int which, const Spec& sp, float vel, const Touch& k, uint32_t seed) {
        pad = which, s = &sp, n.s = seed | 1, t = 0, ph = ph2 = 0, amp = amp2 = namp = mamp = pe = off = fade = 1, seen = 0;
        for (float& q : sq) q = n.up();
        float r = k.rate, body = std::exp2((k.body - .5f) * 1.6f), life = k.decay * (sp.tone > 0 ? body : std::sqrt(body));
        f = sp.f * k.tune, drop = sp.drop * (.45f + 1.1f * k.punch), tone = sp.tone, slide = sp.slide;
        da = std::exp(-6.9f / (std::fmax(sp.d * life, .005f) * r)), da2 = std::exp(-6.9f / (std::fmax(sp.d * sp.d2 * life, .004f) * r));
        dp = std::exp(-1 / (std::fmax(sp.pd, .0005f) * r));
        float snappy = sp.noise > 0 && sp.metal == 0 ? .55f + .9f * k.snap : 1, airy = sp.metal > 0 || pad == 8 ? .45f + 1.1f * k.air : 1;
        nl = sp.noise * snappy * airy * (.75f + .35f * vel), ml = sp.metal * airy;
        dn = std::exp(-6.9f / (std::fmax(sp.nd * life * (sp.metal > 0 ? 1 : 1.2f - .4f * k.snap), .004f) * r));
        dm = std::exp(-6.9f / (std::fmax(sp.md * k.decay, .004f) * r));
        cl = sp.click * (.3f + 1.4f * k.punch) * (.6f + .5f * vel), dc1 = std::exp(-1 / (.0011f * r)), dc2 = std::exp(-1 / (.0005f * r)), c1 = c2 = 1;
        float bright = std::exp2((k.snap - .5f) * (sp.metal > 0 ? 0 : 1.1f) + (sp.metal > 0 || pad == 8 ? (k.air - .5f) * 1.2f : 0) + (vel - .8f) * .5f);
        nf.clear(), nh.clear(), mb.clear(), mh.clear(), lp.z = 0;
        nf.set(sp.hz * bright * std::sqrt(k.tune), sp.q, r), nh.set(sp.hp > 0 ? sp.hp * bright : 20, .7f, r);
        mhz = sp.mhz * k.tune, mb.set(sp.mbp * bright, 1.4f, r), mh.set(sp.mbp * bright * .72f, .8f, r);
        if (sp.lp > 0) lp.low(sp.lp, r);
        drv = sp.drive, gain = sp.level * k.gain * std::pow(mix(1, vel, .8f), 1.3f), send = sp.send;
        float pan = clamp(sp.pan, -1, 1);
        gl = std::sqrt(.5f * (1 - pan)) * 1.414f, gr = std::sqrt(.5f * (1 + pan)) * 1.414f;
        // hands are not all at once: each clap lands a little early or late
        int c = (int)clamp(sp.claps, 0, 7);
        float at = 0;
        for (int i = 0; i < c; i++) gaps[i] = at, at += sp.gap * (.75f + .5f * n.up());
        burst = (float)c, end_bursts = c ? at : 0;
    }
    void stop(float ms, float rate) { float k = std::exp(-1 / (ms * .001f * rate)); fade = std::fmin(fade, k); if (off >= 1) off = .9999f; }

    // adds into l, r and the room's send; false when it is over
    bool run(float* l, float* r, float* sl, float* sr, int many, float rate) {
        const Spec& p = *s;
        static const float ratio8[6] = {1, 1.4827f, 1.8003f, 2.5460f, 2.6303f, 3.8968f}, ratio2[2] = {1, 1.4815f};
        float inv = 1 / rate, peak = 0;
        for (int i = 0; i < many; i++) {
            float o = 0;
            if (tone > 0) {
                float hz = f * (1 + drop * pe) * (slide != 0 ? semis(slide * std::fmin(t / .25f, 1)) : 1);
                ph += hz * inv, ph -= (int)ph;
                float x = std::sin(TAU * ph);
                if (p.tri > 0) { float q = ph + .25f; q -= (int)q; x = mix(x, 4 * std::fabs(q - .5f) - 1, p.tri); }
                o += x * amp * tone;
                if (p.l2 > 0) { ph2 += hz * p.f2 * inv, ph2 -= (int)ph2, o += std::sin(TAU * ph2) * amp2 * p.l2 * tone, amp2 *= da2; }
                if (t >= p.hold) amp *= da;
                pe *= dp;
            }
            if (cl > 0 && c1 > 1e-4f) o += cl * (std::sin(TAU * p.ck * t) * c1 + n() * .45f * c2), c1 *= dc1, c2 *= dc2;
            if (nl > 0) {
                auto y = nf(n());
                float w = p.kind == 0 ? y.low : p.kind == 1 ? y.band * 1.6f : y.high;
                if (p.hp > 0) w = nh(w).high;
                float env;
                if (burst > 0 && t < end_bursts) {
                    int k = 0;
                    while (k + 1 < (int)burst && t >= gaps[k + 1]) k++;
                    env = std::exp(-(t - gaps[k]) * 230);
                } else env = namp * (burst > 0 ? p.tail : 1), namp *= dn;
                if (p.na > 0 && t < p.na) env *= t / p.na;
                o += w * env * nl;
            }
            if (ml > 0) {
                float m = 0;
                int many_sq = p.mn < 3 ? 2 : 6;
                const float* rt = many_sq == 2 ? ratio2 : ratio8;
                for (int j = 0; j < many_sq; j++) sq[j] += mhz * rt[j] * inv, sq[j] -= (int)sq[j], m += sq[j] < .5f ? .2f : -.2f;
                o += mh(mb(m).band * 1.4f).high * mamp * ml * 1.6f, mamp *= dm;
            }
            if (drv > 0) { float g = 1 + drv * 5; o = soft(o * g) / std::pow(g, .55f); }
            if (p.lp > 0) o = lp.lp(o);
            if (off < 1) off *= fade;
            o *= gain * off;
            l[i] += o * gl, r[i] += o * gr;
            if (send > 0) sl[i] += o * gl * send, sr[i] += o * gr * send;
            peak = std::fmax(peak, std::fabs(o));
            t += inv;
        }
        seen = std::fmax(seen * .8f, std::fmin(1.f, peak * 2.2f));
        float left = std::fmax(tone > 0 ? amp * (1 + p.l2) : 0, std::fmax(nl > 0 ? (t < end_bursts ? 1 : namp) : 0, ml > 0 ? mamp : 0));
        if (tone > 0 && t < p.hold) left = 1;
        return left * off > 2e-4f && off > 1e-4f;
    }
};

// ── the bass: one voice, so lines slide ─────────────────────────────────────
enum BassType { B808, SUB, REESE, ACID, DONK, LOG };

struct Bass {
    float now = 36, to = 36, amp = 0, fenv = 0, pe = 0, menv = 0, knock = 0, vel = 1, drift = 0, ph[4]{};
    bool gate = false, up = false;  // up: the attack is still rising
    int key = -1;
    Svf f1, f2, kn;
    Noise n;
};

struct Beat final : Engine {
    using Engine::Engine;
    double sr = 44100, free_beat = 0;
    bool asleep = true;  // nothing is heard: the next hit finds every knob where it is now, not on its way there
    float rate = 44100, still = 1e9f, duck_env = 0, vis[PADS]{};
    int made = 0;
    std::vector<float> val;
    Hit hit_[HITS];
    Bass b;
    std::vector<int> held;  // bass keys down, in order
    int bass_of[128];       // what each key started: a bass pitch, -1 a drum or nothing
    Noise rnd;
    Drive drv;
    Room room;
    Shelf air[2];
    OnePole kit_lp[2];
    Crush cr;
    Glide g_vol, g_dl, g_bl, g_drive, g_width, g_room;

    void prepare(double r) override {
        if (!made || r != sr) {
            sr = r, rate = (float)r, made = 1;
            room.size(rate), drv.rate(rate);
            for (Glide* g : {&g_vol, &g_dl, &g_bl, &g_drive, &g_width, &g_room}) g->rate(rate, 20);
            g_vol.v = g_dl.v = g_bl.v = 1, g_width.v = .5f, asleep = true;
            val.assign(count, 0);
            for (int& k : bass_of) k = -1;
            Waves::all(), kits();
        }
        look();
    }
    void reset() override {
        for (Hit& h : hit_) h.s = nullptr;
        b.gate = false, b.amp = 0, held.clear(), duck_env = 0;
        for (int& k : bass_of) k = -1;
        room.clear(), asleep = true;
        for (auto& l : lit) l = 0;
        for (float& v : vis) v = 0;
    }
    double tail() const override { return 4; }
    void look() { for (int i = 1; i < count; i++) val[i] = (*def.params)[i].value(knob(i)); }
    float x(int i) const { return val[i]; }
    int pick(int i) const { return (int)val[i]; }

    // ── keys ──
    void note(int key, float vel) override {
        if (key < 0 || key > 127) return;
        lit[key] = vel > 0;
        look();
        int layout = pick(BK::layout), shift = (pick(BK::b_oct) - 3) * 12;
        if (vel <= 0) {
            if (bass_of[key] >= 0) release(key);
            return;
        }
        if (layout == 1 || (layout == 0 && key >= 36 && key < 48)) return strike(layout == 1 ? key % 12 : key - 36, vel);
        int pitch = layout == 2 || key >= 48 ? key + shift : key;
        press(key, clamp((float)pitch, 0, 127), vel);
    }
    void strike(int pad, float vel) {
        const Kit& k = kits()[(size_t)std::min(pick(BK::kit), (int)kits().size() - 1)];
        const Spec& s = k.pad[pad];
        for (Hit& h : hit_) {  // one at a time per pad, as on the machines; and the closed hat shuts the open one
            if (!h.s) continue;
            if (h.pad == pad) h.stop(4, rate);
            else if (s.choke && h.s->choke == s.choke) h.stop(14, rate);
        }
        Hit* best = &hit_[0];
        for (Hit& h : hit_) { if (!h.s) { best = &h; break; } if (h.t > best->t) best = &h; }
        int base = BK::kick_tune + pad * 3;
        Touch t;
        t.tune = semis(x(base)), t.decay = std::exp2((knob(base + 1) - .5f) * 4), t.gain = std::pow(knob(base + 2) / .8f, 2.f);
        t.punch = x(BK::punch), t.snap = x(BK::snap_amt), t.body = x(BK::body), t.air = x(BK::air), t.rate = rate;
        best->start(pad, s, vel, t, rnd.bits());
        if (pad == 0 && pick(BK::layout) != 1) duck_env = 1;
    }
    void press(int key, float pitch, float vel) {
        bool slide = pick(BK::b_slide) == 1 ? b.amp > .001f : !held.empty() && b.gate;
        for (size_t i = 0; i < held.size(); i++) if (held[i] == key) held.erase(held.begin() + i--);
        held.push_back(key), bass_of[key] = (int)pitch;
        b.to = pitch, b.key = key;
        if (!slide || x(BK::glide) < .002f) b.now = pitch;
        bool legato = !held.empty() && held.size() > 1 && pick(BK::b_slide) == 0 && b.gate;
        if (!legato) {
            b.up = true, b.fenv = 1, b.pe = 1, b.menv = 1, b.knock = 1, b.vel = vel;
            if (b.amp < .02f) for (float& p : b.ph) p = 0;
            b.f1.clear(), b.f2.clear();
        }
        b.gate = true;
    }
    void release(int key) {
        bass_of[key] = -1;
        for (size_t i = 0; i < held.size(); i++) if (held[i] == key) held.erase(held.begin() + i--);
        if (!held.empty()) {
            if (key == b.key) b.key = held.back(), b.to = (float)bass_of[held.back()];
            return;
        }
        b.gate = false;
    }

    // ── the bass, a few samples at a time ──
    void bass(float* o, int n) {
        int type = pick(BK::b_type);
        if (b.amp < 1e-5f && !b.gate && !b.up) return;
        const Waves& w = Waves::all();
        float glide = x(BK::glide), tone = x(BK::tone), res = x(BK::b_res), env = x(BK::b_env), punch = x(BK::b_punch) * (.4f + 1.2f * x(BK::punch));
        float decay = x(BK::b_decay), sus = type == DONK || type == LOG ? 0 : x(BK::b_sus), dirt = x(BK::drive);
        float dk = std::exp(-6.9f / (decay * rate)), rk = std::exp(-6.9f / ((type == B808 || type == LOG ? .16f : .09f) * rate));
        float ak = 1 - std::exp(-1 / ((type == REESE || type == SUB ? .004f : .0012f) * rate)), gk = glide > .002f ? 1 - std::exp(-3 / (glide * rate)) : 1;
        float pk = std::exp(-1 / ((type == LOG ? .03f : type == DONK ? .012f : .022f) * rate)), fk = std::exp(-1 / ((.06f + decay * .06f) * rate));
        float mk = std::exp(-1 / (.045f * rate)), kk = std::exp(-1 / (.006f * rate)), accent = b.vel > .85f ? 1.5f : 1;
        float touch = mix(.75f, 1.f, b.vel) * (type == ACID ? (accent > 1 ? 1.2f : .9f) : 1);
        for (int i = 0; i < n; i++) {
            b.now += (b.to - b.now) * gk;
            float hz = key_hz(b.now + punch * b.pe), st = hz / rate, y = 0;
            b.pe *= pk, b.fenv *= fk, b.menv *= mk;
            switch (type) {
                case B808: {
                    b.ph[0] += st, b.ph[0] -= (int)b.ph[0];
                    float s = std::sin(TAU * b.ph[0]), g = 1 + dirt * 9 + tone * 1.6f;
                    s = soft(s * g) / soft(std::fmin(g, 3.f));
                    if (g > 1.5f) { b.f1.set(std::fmin(hz * (2 + tone * tone * 34 + env * b.fenv * 20), 18000), .7f, rate); s = b.f1(s).low; }
                    y = s;
                    break;
                }
                case SUB: {
                    b.ph[0] += st, b.ph[0] -= (int)b.ph[0];
                    y = std::sin(TAU * b.ph[0]) + tone * .32f * std::sin(2 * TAU * b.ph[0]) + tone * tone * .12f * std::sin(3 * TAU * b.ph[0]);
                    y = soft(y * (1 + dirt * 3)) * .95f;
                    break;
                }
                case REESE: {
                    b.drift += .23f / rate, b.drift -= (int)b.drift;
                    float spread = .11f + .05f * std::sin(TAU * b.drift), s1 = st * semis(spread), s2 = st * semis(-spread);
                    b.ph[0] += s1, b.ph[0] -= (int)b.ph[0], b.ph[1] += s2, b.ph[1] -= (int)b.ph[1], b.ph[2] += st, b.ph[2] -= (int)b.ph[2];
                    float s = (Waves::look(w.table(2, s1), b.ph[0]) + Waves::look(w.table(2, s2), b.ph[1])) * .5f;
                    float fc = std::fmin(70 * std::exp2(tone * 7.4f + env * b.fenv * 4), 16000), q = .6f + res * 3.5f;
                    b.f1.set(fc, .62f, rate), b.f2.set(fc, q, rate);
                    s = b.f2(b.f1(s).low).low;
                    y = soft((s * 1.3f + std::sin(TAU * b.ph[2]) * .55f) * (1 + dirt * 4)) * .9f;
                    break;
                }
                case ACID: {
                    b.ph[0] += st, b.ph[0] -= (int)b.ph[0];
                    float s = Waves::look(w.table(2, st), b.ph[0]);
                    float fc = std::fmin(90 * std::exp2(tone * 5.2f + env * b.fenv * 5.6f * accent), 15000), q = .7f + res * 13;
                    b.f1.set(fc, .7f, rate), b.f2.set(fc, q, rate);
                    s = b.f2(b.f1(s).low).low;
                    y = soft(s * (1.2f + dirt * 6 + res * .8f)) * .85f;
                    break;
                }
                case DONK: {
                    b.ph[0] += st, b.ph[0] -= (int)b.ph[0], b.ph[1] += st * 2, b.ph[1] -= (int)b.ph[1];
                    float idx = (.8f + tone * 3.6f) * b.menv + env * .6f;
                    y = std::sin(TAU * b.ph[0] + idx * std::sin(TAU * b.ph[1]));
                    y = soft(y * (1 + dirt * 4));
                    break;
                }
                default: {  // log drum: a hollow knock, a falling note and a growl
                    b.ph[0] += st, b.ph[0] -= (int)b.ph[0];
                    float s = std::sin(TAU * b.ph[0]) + .22f * std::sin(2 * TAU * b.ph[0] + .5f);
                    if (b.knock > 1e-4f) { b.kn.set(std::fmin(hz * 5, 4000), 1.2f, rate); s += b.kn(b.n()).band * b.knock * 1.1f; b.knock *= kk; }
                    float g = 1 + tone * 4 + dirt * 4;
                    s = soft(s * g) / soft(std::fmin(g, 3.f));
                    b.f1.set(std::fmin(hz * (3 + tone * 22), 16000), .8f, rate);
                    y = b.f1(s).low;
                }
            }
            if (b.up) { b.amp += (1.02f - b.amp) * ak; if (b.amp >= 1) b.amp = 1, b.up = false; }
            else if (b.gate) b.amp = sus + (b.amp - sus) * dk;
            else b.amp *= rk;
            o[i] = y * b.amp * touch;
        }
        if (!b.gate && b.amp < 1e-5f) b.amp = 0;
    }

    void run(const float* const*, float** out, int n, const Timing& t) override {
        look();
        double per = t.tempo / 60 / sr;
        if (t.playing) free_beat = t.beat;
        const Kit& k = kits()[(size_t)std::min(pick(BK::kit), (int)kits().size() - 1)];
        int layout = pick(BK::layout);
        float duck_k = std::exp(-1 / (.085f * rate)), duck = x(BK::duck), roomy = x(BK::room), wide = x(BK::width);
        float lift = (x(BK::air) - .5f) * 9;
        for (int c = 0; c < 2; c++) air[c].set(lift, 6500, rate, true), kit_lp[c].low(k.lp > 0 ? k.lp : 20000, rate);
        Room::Set rs;
        rs.size = .32f + .2f * x(BK::body), rs.decay = .45f + .5f * x(BK::body), rs.tone = .5f + .35f * x(BK::air), rs.pre = .006f, rs.move = .2f;
        float peaks[PADS]{}, top[2]{};
        float kick = 0, snare = 0, hats = 0, toms = 0;
        for (int at = 0; at < n; at += CHUNK) {
            int m = std::min(CHUNK, n - at);
            free_beat += m * per;
            float dl[CHUNK]{}, dr[CHUNK]{}, sl[CHUNK]{}, sr_[CHUNK]{}, bo[CHUNK]{};
            bool any = false;
            for (Hit& h : hit_) {
                if (!h.s) continue;
                any = true;
                if (!h.run(dl, dr, sl, sr_, m, rate)) h.s = nullptr;
                peaks[h.pad] = std::fmax(peaks[h.pad], h.seen);
            }
            if (layout != 1) bass(bo, m);
            if (b.amp > 0 || b.gate) any = true;
            still = any ? 0 : still + m;
            float* o0 = out[0] + at, *o1 = out[1] + at;
            if (still > rate * 5) {
                asleep = true;
                for (int i = 0; i < m; i++) o0[i] = o1[i] = bo[i] = 0;
                g_vol(db(x(BK::volume))), g_room(roomy);
                show(bo, bo, m);
                continue;
            }
            float dlev = db(x(BK::d_level)), blev = db(x(BK::b_level)), vol = db(x(BK::volume)), dirt = x(BK::drive) * .62f + k.sat;
            if (any && asleep) g_vol.land(vol), g_dl.land(dlev), g_bl.land(blev), g_drive.land(dirt), g_width.land(wide), g_room.land(roomy);
            asleep = true;
            for (int i = 0; i < m; i++) {
                float a = dl[i], c = dr[i];
                if (k.crush > .001f) cr.run(a, c, k.crush, k.crush * .5f);
                if (k.lp > 0) a = kit_lp[0].lp(a), c = kit_lp[1].lp(c);
                float dg = g_drive(dirt);
                if (dg > .003f) drv.run(a, c, 0, dg * .8f);
                if (lift != 0) a = air[0](a), c = air[1](c);
                float wet = g_room(roomy);
                if (wet > .0005f || still < rate * 2) { float ra, rb; room.run(sl[i], sr_[i], ra, rb, rs); a += ra * wet * 1.1f, c += rb * wet * 1.1f; }
                float mid = (a + c) * .5f, side = (a - c) * .5f * g_width(wide) * 2;
                float dg2 = g_dl(dlev);
                a = (mid + side) * dg2, c = (mid - side) * dg2;
                float bg = g_bl(blev) * (1 - duck * duck_env * .9f);
                duck_env *= duck_k;
                float bv = bo[i] * bg * .62f, g = g_vol(vol) * .36f;  // room above it, like the other plugins
                o0[i] = ceiling((a + bv) * g), o1[i] = ceiling((c + bv) * g);
                if (std::fabs(o0[i]) + std::fabs(o1[i]) > 3e-4f) asleep = false;
                top[0] = std::fmax(top[0], std::fabs(o0[i])), top[1] = std::fmax(top[1], std::fabs(o1[i]));
                bo[i] = bv * 1.4f;
            }
            show(bo, bo, m);  // the picture's wave is the bass alone: the drums light the pads
        }
        for (int p = 0; p < PADS; p++) vis[p] = std::fmax(peaks[p], vis[p] * .85f);
        kick = vis[0], snare = std::fmax(std::fmax(vis[1], vis[2]), std::fmax(vis[3], vis[4]));
        hats = std::fmax(std::fmax(vis[6], vis[10]), std::fmax(vis[8], vis[11])), toms = std::fmax(std::fmax(vis[5], vis[9]), vis[7]);
        extra[0] = kick, extra[1] = snare, extra[2] = hats, extra[3] = std::fmin(1.f, b.amp), extra[4] = clamp((b.now - 24) / 48, 0, 1), extra[5] = toms;
        float lo = 0, hi = 0;  // every pad as four bits, six to a number: the window lights them
        for (int p = 5; p >= 0; p--) lo = lo * 16 + std::round(clamp(vis[p], 0, 1) * 15);
        for (int p = 11; p >= 6; p--) hi = hi * 16 + std::round(clamp(vis[p], 0, 1) * 15);
        extra[6] = lo, extra[7] = hi;
        beat = (float)free_beat;
        float fall = std::exp(-n / 9000.f);  // but how loud is all of it, as show() would have it
        level[0] = std::fmax(top[0], level[0] * fall), level[1] = std::fmax(top[1], level[1] * fall);
    }
};

}  // namespace

Engine* make_beatmaker(const Def& d) { return new Beat(d); }
