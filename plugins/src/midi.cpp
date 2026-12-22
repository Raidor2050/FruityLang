// MIDI keyboards, straight from Windows: a key sounds in the driver's own call, before anything
// else hears of it. The page is told after, for its picture and what is being recorded.
#include <windows.h>
#include <mmsystem.h>
#include <algorithm>
#include <atomic>
#include <cctype>
#include <cstring>
#include <deque>
#include <mutex>
#include <string>
#include <vector>

void host_key(int track, int key, float vel);  // host.cpp
void host_move(int track, int what, float v);

namespace {
struct Said { LONGLONG when; unsigned char b[3]; };
struct Port { HMIDIIN h; std::string name; };
std::mutex doing, telling;
std::vector<Port> ports;
std::vector<std::string> seen;
std::deque<Said> said;
std::atomic<int> to{-1}, one{-1};  // the channel that plays, and the one key it plays, if it does

LONGLONG now() { LARGE_INTEGER t; QueryPerformanceCounter(&t); return t.QuadPart; }
void CALLBACK heard(HMIDIIN, UINT msg, DWORD_PTR, DWORD_PTR a, DWORD_PTR) {
    if (msg != MIM_DATA) return;
    unsigned char s = a & 0xF0, n = (a >> 8) & 127, v = (a >> 16) & 127;
    if ((a & 0xFF) >= 0xF0) return;  // clocks and the like
    int t = to;
    if (t >= 0) {
        if (s == 0x90 || s == 0x80) host_key(t, one >= 0 ? one.load() : n, s == 0x90 ? v / 127.f : 0);
        else if (s == 0xE0) host_move(t, 0, ((v << 7 | n) - 8192) / 8192.f * 2);
        else if (s == 0xB0 && n == 1) host_move(t, 1, v / 127.f);
        else if (s == 0xB0 && n == 64) host_move(t, 2, v / 127.f);
    }
    if (s != 0x90 && s != 0x80 && s != 0xB0 && s != 0xE0) return;
    std::lock_guard hold(telling);
    said.push_back({now(), {s, n, v}});
    if (said.size() > 512) said.pop_front();
}
void shut() {
    for (Port& p : ports) midiInStop(p.h), midiInReset(p.h), midiInClose(p.h);
    ports.clear();
}
bool ours(std::string n) {  // a cable between programs isn't a keyboard
    std::transform(n.begin(), n.end(), n.begin(), [](unsigned char c) { return (char)std::tolower(c); });
    return n.find("fruitylang") != n.npos || n.find("loopmidi") != n.npos || n.find("through") != n.npos;
}
}  // namespace

#define API extern "C" __declspec(dllexport)
// Listen to every keyboard there is (again when one came or went), or to none. Their names, one a line
API int lang_midi(int on, char* names, int room) {
    std::lock_guard hold(doing);
    std::vector<std::string> all;
    UINT many = on ? midiInGetNumDevs() : 0;
    for (UINT i = 0; i < many; i++) {
        MIDIINCAPSW c{};
        char n[160] = "";
        if (midiInGetDevCapsW(i, &c, sizeof c) == MMSYSERR_NOERROR) WideCharToMultiByte(CP_UTF8, 0, c.szPname, -1, n, sizeof n, nullptr, nullptr);
        all.push_back(n);
    }
    if (all != seen) {
        shut(), seen = all;
        for (UINT i = 0; i < many; i++) {
            HMIDIIN h = nullptr;
            if (all[i].empty() || ours(all[i]) || midiInOpen(&h, i, (DWORD_PTR)heard, 0, CALLBACK_FUNCTION) != MMSYSERR_NOERROR) continue;
            midiInStart(h), ports.push_back({h, all[i]});
        }
    }
    std::string s;
    for (Port& p : ports) s += (s.empty() ? "" : "\n") + p.name;
    if (names && room > 0) strncpy_s(names, room, s.c_str(), _TRUNCATE);
    return (int)ports.size();
}
// Which channel of the rack the keyboard plays, -1 none; `key`: the only one it has, or -1
API void lang_midi_to(int track, int key) {
    int was = to.exchange(-1);
    if (was >= 0 && was != track) for (int k = 0; k < 128; k++) host_key(was, k, 0);
    one = key, to = track;
}
// What was played since the last time: how long ago (ms), and its three bytes, four numbers each
API int lang_midi_take(double* out, int most) {
    static const double tick = [] { LARGE_INTEGER f; QueryPerformanceFrequency(&f); return 1000. / f.QuadPart; }();
    std::lock_guard hold(telling);
    int n = 0;
    for (LONGLONG t = now(); n < most && !said.empty(); n++, said.pop_front()) {
        *out++ = (t - said.front().when) * tick;
        for (unsigned char b : said.front().b) *out++ = b;
    }
    return n;
}
