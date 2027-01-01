// The microphone, live: from its own clock to the speakers' with as little wait as goes, and the
// guard against howling. Part of host.cpp, inside its own namespace: `sinc` is there.
//
// One thread takes the sound from the device and writes it into a ring. The speakers' thread reads
// it from there, a little faster or slower than it was made, so that the wait stays where it should.
struct Howl {  // listens to what comes in: a room that howls makes one steady tone, a voice hardly ever does
    static constexpr int N = 512, HOP = 256, KEEP = 21;  // 32 ms at 16 kHz, every 16 ms, a third of a second
    static constexpr int LONG = 125;  // two seconds
    enum { FINE, SURE, MAYBE, TONE };
    float db[LONG]{};
    struct Look { float db = -120, hz = 0, share = 0; } seen[KEEP];
    float in[N]{}, hann[N], co[N / 2], si[N / 2], sum = 0;
    int have = 0, many = 0, by = 3, looks = 0;
    double rate = 48000;
    Howl() {
        for (int i = 0; i < N; i++) hann[i] = .5f - .5f * std::cos(6.2831853f * i / N);
        for (int i = 0; i < N / 2; i++) co[i] = std::cos(6.2831853f * i / N), si[i] = -std::sin(6.2831853f * i / N);
    }
    void reset(double r) { rate = r, by = std::max(1, (int)(r / 16000 + .5)), have = many = looks = 0, sum = 0; }
    const Look& last() const { return seen[KEEP - 1]; }
    bool take(float x) {  // true: there is something new to judge
        sum += x;
        if (++many < by) return false;
        in[have++] = sum / by, sum = 0, many = 0;
        if (have < N) return false;
        look();
        std::memmove(in, in + HOP, (N - HOP) * 4), have = N - HOP;
        return true;
    }
    void look() {
        float a[N], b[N]{}, p[N / 2];
        for (int i = 0, j = 0; i < N; i++) {  // in the order the sums need them
            a[j] = in[i] * hann[i];
            int bit = N >> 1;
            for (; j & bit; bit >>= 1) j ^= bit;
            j |= bit;
        }
        for (int size = 2; size <= N; size *= 2)
            for (int from = 0, skip = N / size; from < N; from += size)
                for (int i = 0; i < size / 2; i++) {
                    int x = from + i, y = x + size / 2;
                    float r = a[y] * co[i * skip] - b[y] * si[i * skip], m = a[y] * si[i * skip] + b[y] * co[i * skip];
                    a[y] = a[x] - r, b[y] = b[x] - m, a[x] += r, b[x] += m;
                }
        float all = 1e-12f, peak = 0;
        int at = 2;
        for (int i = 2; i < N / 2; i++) {
            p[i] = a[i] * a[i] + b[i] * b[i], all += p[i];
            if (p[i] > peak) peak = p[i], at = i;
        }
        float own = 0, d = 0;
        for (int i = std::max(2, at - 2); i <= std::min(N / 2 - 1, at + 2); i++) own += p[i];
        if (at > 2 && at < N / 2 - 1) {
            float u = std::log(p[at - 1] + 1e-20f), v = std::log(peak + 1e-20f), w = std::log(p[at + 1] + 1e-20f), c = u - 2 * v + w;
            if (c < -1e-6f) d = .5f * (u - w) / c;
        }
        std::memmove(seen, seen + 1, (KEEP - 1) * sizeof(Look));
        // as loud as one plain tone with that much in it: 0 dB is full
        std::memmove(db, db + 1, (LONG - 1) * 4);
        seen[KEEP - 1] = {10 * std::log10(all * 32 / (3.f * N * N) + 1e-12f), (float)((at + d) * rate / by / N), own / all};
        db[LONG - 1] = last().db, looks++;
    }
    // A room with many pitches to howl on makes noise of it: what gives it away is how it grows, step
    // by step, and that it never lets up. Singing begins at once, and breathes
    bool swells() const {
        constexpr int TENTH = 6;
        int steps = 0;
        float from = 0;
        for (int i = std::max(LONG - looks, 0) + TENTH; i < LONG; i += TENTH) {
            bool up = db[i] > db[i - TENTH] + 1.5f && db[i] < db[i - TENTH] + 15;
            for (int j = i - TENTH + 1; j <= i; j++) up = up && db[j] > db[j - 1] - 1;
            if (up && !steps++) from = db[i - TENTH];
            if (up && steps >= 3 && db[i] - from > 10) return last().db > -18 && last().db > db[i] - 3;
            if (!up) steps = 0;
        }
        return false;
    }
    bool stays() const {
        if (looks < LONG) return false;
        auto [lo, hi] = std::minmax_element(db, db + LONG);
        return *lo > -15 && *hi - *lo < 3;
    }
    int says(bool doubt) const {  // doubt: it fell silent once already
        if (looks < KEEP) return FINE;
        float lo = 1e9f, hi = 0, soft = 99, loud = -999, share = 1;
        bool rises = true;
        for (int i = 0; i < KEEP; i++) {
            const Look& s = seen[i];
            lo = std::min(lo, s.hz), hi = std::max(hi, s.hz), soft = std::min(soft, s.db), loud = std::max(loud, s.db), share = std::min(share, s.share);
            if (i && s.db < seen[i - 1].db - .3f) rises = false;
        }
        bool one = lo > 90 && hi - lo < std::max(6.f, hi * .012f);  // a third of a second on one and the same pitch
        const float mid = seen[KEEP / 2].db;  // it grows and grows: a note begins at once, and then it's there
        if (one && share > .85f && rises && last().db - seen[0].db > 10 && last().db - mid > 3 && mid - seen[0].db > 3 && last().db > -18) return SURE;
        if (one && share > (soft > -6 ? .6f : .85f) && soft > -30 && loud - soft < 3) return TONE;  // it stays. So does a pure held note: `judge` asks the room
        if (soft > -.5f && loud - soft < 3) return TONE;  // flat against the top: no voice is that
        if (soft > (doubt ? -15 : -5) && loud - soft < 4) return MAYBE;
        return swells() || stays() ? MAYBE : FINE;
    }
};

struct Mic {
    // ── what is asked for ──
    std::atomic<int> bus{-1};         // the mixer track, 0 the master, below 0 none
    std::atomic<float> gain{1};
    std::atomic<bool> howled{false};  // held back until it is switched on again
    std::atomic<bool> away{false};    // and this is why: other speakers play now. Headphones pulled out would let it howl
    void elsewhere() { if (bus >= 0 && !made_up) away = howled = true; }
    // ── what the microphone's thread says ──
    static constexpr uint32_t SIZE = 1 << 16;
    std::vector<float> ring = std::vector<float>(SIZE);
    std::atomic<uint64_t> mark{0};    // how much was written, and when that was in µs: one number, so they belong together
    std::atomic<uint32_t> gen{0};     // goes up when a device begins: what was there before is of another clock
    std::atomic<double> rate{48000};  // of the device
    std::atomic<float> period{.01f};  // s between two packets
    std::atomic<float> before{0};     // s a sound was in the device before it was handed over
    std::atomic<int> dev{0};          // 0 closed, 1 opening, 2 runs, below 0 why it doesn't
    // ── the speakers' side, all of it under the engine's lock ──
    std::atomic<int> at{-1};  // the track it goes into now: it fades out there before it goes elsewhere
    std::atomic<float> peak{0}, wait{0}, g{0};
    std::atomic<int> dry{0};
    std::atomic<bool> flows{false};
    float ahead = 0;  // s of sound the speakers still have when they ask for more
    Howl howl;
    static constexpr int LOOK = Sinc::TAPS / 2 + 1;  // samples beyond the one that is read
    static constexpr float GUARD = .0015f, MARGIN = .001f, MOST = .025f, PATIENCE = .003f, JUMP = .008f;
    uint32_t seen = 0, head = 0, born = 0, ghost = 0;  // whole samples in the ring. born: nothing before this is ours
    double part = 0, step = 1, ghost_part = 0, out = 48000, drift = 0, goal = 0, off = 0, shown = 0, known = 0;
    float margin = MARGIN, most[6]{}, least[6]{}, bucket = 0;
    int bucket_at = 0, left = 0, set = 0;
    float seam = 0, old = 0, now_gain = 1, env = 0, dc_in = 0, dc_out = 0;
    bool back = false;
    float dip = 1, dip_to = 1, was = 0;  // turned down for a moment: does the room answer?
    double probing = 0, calm = 0, pause = 1.5, asking = 0, quiet = 0, doubt = 0;
    int probes = 0;
    bool tone = false;
    std::atomic<float> after{0};  // s its effects take

    static uint32_t us() { return (uint32_t)(uint64_t)((double)ticks() * (1e6 / (double)ticks_a_second())); }
    void wrote(const float* x, int n, uint32_t when) {  // by the one thread that has the device
        uint32_t w = (uint32_t)mark.load(std::memory_order_relaxed);
        for (int i = 0; i < n; i++) ring[(w + i) % SIZE] = x[i];
        mark.store((uint64_t)when << 32 | (uint32_t)(w + n), std::memory_order_release);
    }
    void begins(double r, double every) { rate = r, period = (float)every, gen.fetch_add(1, std::memory_order_release); }

    // ── a made-up microphone, for tests: it lives by the time of what is pulled ──
    struct {
        std::vector<float> s;
        double rate = 48000, packet = .01, jitter = 0, time = 0, room = 0, away = .005, ring1 = 0, ring2 = 0, ring3 = 0;
        uint64_t sent = 0, packets = 0;
        uint32_t dice = 1;
        bool round = false, hurries = false, rings = false;  // hurries: nobody waits for a packet, as on a Mac
        std::vector<float> x, played = std::vector<float>(1 << 16);  // played: what came out, for a room that gives it back
    } fake;
    std::atomic<bool> made_up{false};
    std::atomic<double> trial{0};  // samples a second: no speakers, a test pulls
    double arrives() {             // when the next made-up packet is there
        return (double)((fake.packets + 1) * (uint64_t)(fake.packet * rate + .5)) / fake.rate + (fake.dice >> 8 & 0xffff) / 65536. * fake.jitter;
    }
    void feed(double now) {
        for (double when; (when = arrives()) <= now;) {
            int n = (int)(fake.packet * rate + .5);
            fake.x.resize(n);
            for (int i = 0; i < n; i++, fake.sent++) {
                uint64_t j = fake.round && !fake.s.empty() ? fake.sent % fake.s.size() : fake.sent;
                float v = j < fake.s.size() ? fake.s[j] : 0;
                if (double p = (fake.sent / fake.rate - fake.away) * out; fake.room > 0 && p >= 1) {
                    int64_t a = (int64_t)p;
                    float f = (float)(p - a);
                    float e = fake.played[a & 0xffff] * (1 - f) + fake.played[(a + 1) & 0xffff] * f;
                    if (fake.rings) {  // most at one pitch, as real rooms do
                        double c = 2 * .97 * std::cos(6.283185 * 2300 / rate), y = e * .03 * 1.9 + c * fake.ring1 - .97 * .97 * fake.ring2;
                        fake.ring2 = fake.ring1, fake.ring1 = y, e = (float)(y - fake.ring3), fake.ring3 = fake.ring2;
                    }
                    v += (float)fake.room * e;
                }
                fake.x[i] = std::clamp(v, -1.f, 1.f);  // as any device does
            }
            wrote(fake.x.data(), n, (uint32_t)(uint64_t)(when * 1e6));
            fake.packets++, fake.dice = fake.dice * 1664525u + 1013904223u;
        }
    }
    void came_out(const float* l, const float* r, int n) {  // the block `begin` was called for
        if (!made_up || !(fake.room > 0)) return;
        int64_t a = (int64_t)(fake.time * out + .5) - n;
        for (int i = 0; i < n; i++) if (a + i >= 0) fake.played[(a + i) & 0xffff] = (l[i] + r[i]) * .5f;
    }

    bool on() const {  // it is heard, or will be: the engine stays awake
        return bus >= 0 ? g > 0 || (!howled && (made_up || dev >= 1)) : at >= 0 && g > 0;
    }
    void forget() {
        std::fill(most, most + 6, -1.f), std::fill(least, least + 6, 1.f);
        bucket = 0, bucket_at = 0, off = drift = goal = known = 0, margin = MARGIN, dc_in = dc_out = env = 0;
        seam = old = 0, flows = back = false;
    }
    // Once for each time the speakers ask. more: samples of these that only make the speakers' own
    // queue longer, so no time went by for them. waited: s since they asked (see `meet`)
    void begin(int n, double r, int more, float waited, float patience) {
        if (r != out) out = r, flows = back = false, howl.reset(r);
        uint32_t now;
        if (made_up) {
            double t = fake.time, next;
            feed(t);
            if (trial > 0 && !fake.hurries) patience = (float)std::min((double)PATIENCE, n / out * .3);
            if (next = arrives(); next - t < patience) feed(next), waited = (float)(next - t), t = next;  // it is waited for, as `meet` does
            now = (uint32_t)(uint64_t)(t * 1e6), fake.time += n / out;
        } else now = us();
        if (uint32_t s = gen.load(std::memory_order_acquire); s != seen) {
            seen = s, forget(), howl.reset(out);
            born = made_up ? 0 : (uint32_t)mark.load(std::memory_order_acquire);
        }
        if (!seen || back) return;
        const double ri = rate, span = std::max(1, n - more) / out, every = period;  // never no time at all: it is divided by
        uint64_t m = mark.load(std::memory_order_acquire);
        uint32_t w = (uint32_t)m;
        if (!flows && w == born) return;  // it hasn't said anything yet
        double age = std::clamp((int32_t)(now - (uint32_t)(m >> 32)) * 1e-6, 0., 1.);  // how long ago the last packet came
        // What is needed at the worst moment: how old the newest sound is when it is asked for. That
        // turns slowly, for the two clocks differ. Just before it jumps by a whole packet, the jump counts
        float ph = (float)std::min(age - waited, every + .003);
        known += span;
        if (known < .1) return;  // a device begins with a few odd packets
        most[bucket_at] = std::max(most[bucket_at], ph + (float)span), least[bucket_at] = std::min(least[bucket_at], ph);
        if ((bucket += (float)span) > .5f) bucket = 0, bucket_at = (bucket_at + 1) % 6, most[bucket_at] = -1, least[bucket_at] = 1;
        double want = *std::max_element(most, most + 6);
        if (*std::min_element(least, least + 6) < GUARD - patience) want = std::max(want, every - patience + span);
        want += LOOK / ri + margin;
        if (!flows) {
            if (known < .35) return;  // a quarter of a second to see how the two meet
            if (goal <= 0) goal = want;
            double has = (int32_t)(w - born) / ri, take = goal - (age - waited);  // so much of it, and the wait is right
            if (has < take || take <= 0) return;
            uint32_t x = (uint32_t)std::ceil(take * ri);
            head = w - x, part = 0, flows = true, seam = 0, off = 0, shown = goal, set = Sinc::set(ri / out);
        }
        double fill = (int32_t)(w - head) - part, d = fill / ri + age - waited, err = d - goal;
        if (fill > SIZE / 2 || fill < -(double)SIZE) return flows = false, born = w, (void)0;
        if (env < .01f && goal - want > .002) goal = want, err = d - goal;  // nobody sings: then it can go at once
        if (err > (env < .01f ? .002 : JUMP) && seam >= 1 && old <= 0) {  // the speakers stood still a moment: on to where it should be, one sound into the other
            ghost = head, ghost_part = part, old = 1;
            advance(head, part, err * ri), fill -= err * ri, d = goal, err = off = 0;
        }
        off += (err - off) * (1 - std::exp(-span / .25));
        shown += (d - shown) * (1 - std::exp(-span / .25));
        drift = std::clamp(drift + off * .1 * span, -.005, .005);
        double slew = std::clamp((want - goal) / span, -.001, .002);  // the goal moves so slowly that nobody hears it
        goal += slew * span;
        step = ri / out * (1 + std::clamp(off, -.002, .002) + drift - slew) * (n - more) / n;
        double have = fill - LOOK;
        left = n;
        if (have < n * step) {
            if (have > n * step * .92) step = have / n;  // almost: this once a little slower still
            else left = std::max(0, (int)(have / step)), dry++, margin = std::min(MOST, margin * 1.5f + .0003f), goal = std::max(goal + margin / 3, want);  // once is enough
        }
        wait = (float)(shown + ahead);
    }
    static void advance(uint32_t& a, double& p, double by) {
        p += by;
        double whole = std::floor(p);
        a += (uint32_t)(int32_t)whole, p -= whole;
    }
    float point(uint32_t a, double p) const {  // between two steps of the table too: a voice is one sound, there is time
        double x = p * Sinc::STEPS;
        int i = std::min((int)x, Sinc::STEPS - 1);
        float f = (float)(x - i), s = 0;
        const float *k = sinc().k[set][i], *q = sinc().k[set][i + 1];
        a -= Sinc::TAPS / 2 - 1;
        for (int t = 0; t < Sinc::TAPS; t++) s += ring[(a + t) % SIZE] * (k[t] + (q[t] - k[t]) * f);
        return s;
    }
    void read(float* to, int n) {
        const float fade = 1.f / (float)(out * .015), rise = 1.f / (float)(out * .004), slow = 1.f / (float)(out * .01), hold = (float)std::exp(-1 / (out * .08)), dcs = (float)(1 - 62.8 / out);
        const int b = bus, here = at;
        const float aim = b >= 0 && b == here && !howled ? 1.f : 0.f, want = gain;
        float top = 0, v = g;
        for (int i = 0; i < n; i++) {
            float x = 0;
            if (flows) {
                if (!left && !back) back = true;  // nothing more has come: what was heard last, backwards, as it fades. No edge anywhere
                x = point(head, part);
                if (old > 0) x = x * (1 - old) + point(ghost, ghost_part) * old, advance(ghost, ghost_part, step), old -= rise;
                x *= seam, advance(head, part, back ? -step : step);
                if (!back) left--, seam = std::min(1.f, seam + rise);
                else if ((seam -= rise) <= 0) flows = back = false, seam = old = 0, born = (uint32_t)mark.load(std::memory_order_acquire) - (uint32_t)LOOK;
            }
            float y = x - dc_in + dcs * dc_out;  // a push that isn't sound goes
            dc_in = x, dc_out = y;
            now_gain += (want - now_gain) * slow, y *= now_gain;
            float a = std::fabs(y);
            top = std::max(top, a);
            if (howl.take(y)) judge(v);
            env = std::max(a, env * hold);
            if (env > .5f) y *= std::min(std::pow(.5f / env, .667f), .8f / env);  // a bump of the microphone stays below what hurts
            v = aim > v ? std::min(aim, v + fade) : std::max(aim, v - fade);
            dip += std::clamp(dip_to - dip, -fade, fade);
            to[i] = y * v * v * (3 - 2 * v) * dip;
        }
        if (v <= 0 && b != here) at = b;
        g = v;
        if (top > peak) peak = top;
        for (double* t : {&probing, &calm, &doubt}) *t = std::max(0., *t - n / out);
        asking += n / out;
        if (probing <= 0 && dip_to < 1) dip_to = 1, howl.looks = 0, calm = pause, pause = std::min(600., pause * 3), probes++;  // it stayed as loud: someone sings
    }
    void judge(float v) {
        if (howled || v < 1) return (void)(howl.looks = 0);
        if (dip_to < 1) {
            // It went quiet when we did. Someone who sings may just have stopped: they begin again,
            // and a room can't. And if it was noise and not one tone, it has to do that twice
            if (howl.last().db > was - 5) return (void)(quiet = 0);
            if (!quiet) quiet = asking, probing += .08;
            if (asking - quiet < .07) return;
            if (bool soon = quiet < wait + after + .09; (tone && soon) || doubt > 0) howled = true;
            return dip_to = 1, probing = calm = 0, howl.looks = 0, doubt = 6, (void)0;
        }
        int s = howl.says(doubt > 0);
        if (s == Howl::SURE) howled = true;
        else if (s != Howl::FINE && calm <= 0) tone = s == Howl::TONE, asking = quiet = 0, was = howl.last().db, dip_to = .02f, probing = wait + after + (probes ? .3 : .12);  // silence for a tenth of a second: a howl is gone then, a singer isn't
    }
    void calm_down() { howled = away = false, calm = probing = 0, pause = 1.5, doubt = 0, probes = 0, dip_to = 1, howl.looks = 0; }

    // ── the device ──
    std::mutex which;
    std::condition_variable call;
    std::wstring want;                   // the one that was picked, or none: the system's own choice
    std::atomic<bool> again{false};      // another one was chosen, or one came or went
    std::atomic<bool> unsettled{false};  // the track changed: see `settle`
    std::atomic<int> asked{0};           // how often it was switched on
    std::atomic<int64_t> since{0};       // when `bus` last changed
    std::atomic<bool> lives{false}, leave{false}, gone{false};  // its thread
    bool wants() const { return bus >= 0 && !howled && !made_up && trial <= 0 && !leave; }
    bool settled() const { return at == bus || ticks() - since > ticks_a_second() * 2 / 25; }  // the fade is through, or nobody plays
    void tell() {
        { std::lock_guard hold(which); }
        call.notify_all();
    }
} mic;

// A device's channels as one: a microphone on one side of a sound card is heard in the middle, two
// of them are both heard, and the same one on both sides is taken once.
struct Sides {
    static constexpr int MOST = 8;
    float power[MOST]{}, with[MOST]{}, share[MOST]{};
    int lead = -1, many = 1;
    std::vector<float> mix;
    void begin(int ch) {
        std::fill(power, power + MOST, 0.f), std::fill(with, with + MOST, 0.f), lead = -1, many = std::clamp(ch, 1, MOST);
        for (float& s : share) s = 1.f / many;
    }
    static float sane(float x) {  // a broken driver's number that isn't one would stay in every echo and reverb behind it
        uint32_t bits;
        std::memcpy(&bits, &x, 4);  // by its bits: /fp:fast takes any other question away
        return (bits & 0x7fffffff) < 0x41000000 ? x : 0;  // 8 is eight times full
    }
    template <class X> const float* take(int n, double rate, X raw) {  // raw(channel, i): one sample
        auto x = [&](int c, int i) { return sane(raw(c, i)); };
        mix.resize(n);
        float now[MOST]{}, loud = 0;
        for (int c = 0; c < many; c++) {
            for (int i = 0; i < n; i++) now[c] += x(c, i) * x(c, i);
            loud = std::max(loud, now[c] /= std::max(1, n));
        }
        if (loud > 3e-6f || (lead < 0 && loud > 1e-9f)) {  // only while there is something: noise doesn't say who sings
            float k = lead < 0 ? 1.f : (float)(1 - std::exp(-n / (rate * .4)));
            for (int c = 0; c < many; c++) power[c] += (now[c] - power[c]) * k;
            int best = (int)(std::max_element(power, power + many) - power);
            if (lead < 0 || power[best] > power[lead] * 2) lead = best, k = 1;
            for (int c = 0; c < many; c++) {
                float s = 0;
                for (int i = 0; i < n; i++) s += x(c, i) * x(lead, i);
                with[c] += (s / std::max(1, n) - with[c]) * k;
            }
        }
        float to[MOST], by = (float)(1 / (rate * .02));
        for (int c = 0; c < many; c++) {
            bool own = lead >= 0 && power[c] > power[lead] * .0025f && with[c] * with[c] < .2f * power[c] * power[lead];
            to[c] = lead < 0 ? 1.f / many : c == lead || own ? 1.f : 0.f;
        }
        for (int i = 0; i < n; i++) {
            float s = 0;
            for (int c = 0; c < many; c++) share[c] += std::clamp(to[c] - share[c], -by, by), s += x(c, i) * share[c];
            mix[i] = s;
        }
        return mix.data();
    }
};
