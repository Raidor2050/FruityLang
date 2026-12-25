#include "engine.h"
#include <cmath>
#include <cstring>
#include <cstdlib>
#include <cstdio>

Engine::Engine(const Def& d) : def(d), count((int)d.params->size()), p(new std::atomic<float>[d.params->size()]) {
    for (int i = 0; i < count; i++) p[i] = (float)(*d.params)[i].norm((*d.params)[i].def);
    if (!d.presets.empty()) load(0);
}
void Engine::load(int n) {
    if (n < 0 || n >= (int)def.presets.size()) return;
    const Preset& from = def.presets[n];
    for (int i = 1; i < count; i++) if (i != def.stays) p[i] = from.norm[i];
    p[0] = def.presets.size() > 1 ? (float)n / (def.presets.size() - 1) : 0;
    preset = n, changed++;
}
void Engine::turn(int i, float v) {
    v = v < 0 ? 0 : v > 1 ? 1 : v;
    if (i) return p[i].store(v, std::memory_order_relaxed);
    int n = (int)(v * (def.presets.size() - 1) + .5f);
    if (n != preset) load(n);
}
std::string Engine::save() const {
    std::string o = "LANG1 " + def.id + "\n";
    char s[64];
    snprintf(s, sizeof s, "preset=%d\n", preset.load());
    o += s;
    for (int i = 1; i < count; i++) snprintf(s, sizeof s, "=%.6g\n", knob(i)), o += (*def.params)[i].id, o += s;
    return o;
}
bool Engine::restore(const std::string& all) {
    size_t start = all.find("LANG1 ");  // a host may put a length or its own words before it
    if (start == std::string::npos) return false;
    size_t at = all.find('\n', start);
    if (def.stays > 0) turn(def.stays, (float)(*def.params)[def.stays].norm((*def.params)[def.stays].def));  // saved before there was one
    while (at != std::string::npos && at + 1 < all.size()) {
        size_t from = at + 1, eq = all.find('=', from);
        at = all.find('\n', from);
        if (eq == std::string::npos || (at != std::string::npos && eq > at)) continue;
        std::string id = all.substr(from, eq - from);
        double v = atof(all.c_str() + eq + 1);
        if (id == "preset") load((int)v);
        else if (int i = def.find(id); i > 0) turn(i, (float)v);
    }
    changed++;
    return true;
}
void Engine::show(const float* l, const float* r, int n) {
    int at = scope_at;
    float a = 0, b = 0;
    for (int i = 0; i < n; i++) {
        if (++skipped >= slow) skipped = 0, scope[at++ % SCOPE].store((l[i] + r[i]) * .5f, std::memory_order_relaxed);
        a = std::fmax(a, std::fabs(l[i])), b = std::fmax(b, std::fabs(r[i]));
    }
    scope_at = at % SCOPE;
    float fall = std::exp(-n / 9000.f);
    level[0] = std::fmax(a, level[0] * fall), level[1] = std::fmax(b, level[1] * fall);
}
