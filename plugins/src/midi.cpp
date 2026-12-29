// MIDI keyboards, straight from Windows or the Mac: a key sounds in the driver's own call, before anything
// else hears of it. The page is told after, for its picture and what is being recorded.
#include "os.h"
#ifdef _WIN32
#include <mmsystem.h>
#else
#include <CoreFoundation/CoreFoundation.h>
#include <CoreMIDI/CoreMIDI.h>
#include <thread>
#endif
#include <algorithm>
#include <atomic>
#include <cctype>
#include <chrono>
#include <condition_variable>
#include <cstdio>
#include <cstring>
#include <deque>
#include <mutex>
#include <string>
#include <vector>

void host_key(int track, int key, float vel);  // host.cpp
void host_move(int track, int what, float v);

namespace {
struct Said { int64_t when; int b[3]; };  // the status byte has its port's number above it
#ifdef _WIN32
struct Port { HMIDIIN h; std::string name; HMIDIOUT lights; };
#else
struct Port { MIDIEndpointRef h; std::string name; MIDIEndpointRef lights; };
#endif
std::mutex doing, telling;
std::vector<Port> ports;
std::vector<std::string> seen;
std::vector<char> missed;                     // of those, the ones another program had
std::atomic<bool> lost{false}, closing{false};  // Windows closed one: its cable was pulled out
std::deque<Said> said;
std::condition_variable more;
std::atomic<bool> quiet[16];                 // knobs and buttons only: its notes play nothing
std::atomic<unsigned char> own[16][2][2048];  // [port][note, control][channel * 128 + number]: linked to something else
std::atomic<int> to{-1}, one{-1};  // the channel that plays, and the one key it plays, if it does

void took(size_t who, size_t a) {  // a port's number (and 256 for a DJ's), and its three bytes in one number
    unsigned char s = a & 0xF0, n = (a >> 8) & 127, v = (a >> 16) & 127;
    int all = a & 0xFF, port = who & 255, ch = a & 15;
    if (all >= 0xF0 && all != 0xFA && all != 0xFB && all != 0xFC) return;  // clocks and the like: only start, continue and stop
    if (s == 0xF0 || s == 0xC0) v = 0, n = s == 0xF0 ? 0 : n;
    int t = to;
    bool mine = port < 16 && (quiet[port] || ((s == 0x90 || s == 0x80 || s == 0xB0) && own[port][s == 0xB0][ch * 128 + n]));
    if (t >= 0 && !(who & 256) && !mine) {  // a DJ controller's knobs and pads play no instrument
        if (s == 0x90 || s == 0x80) host_key(t, one >= 0 ? one.load() : n, s == 0x90 ? v / 127.f : 0);
        else if (s == 0xE0) host_move(t, 0, ((v << 7 | n) - 8192) / 8192.f * 2);
        else if (s == 0xB0 && n == 1) host_move(t, 1, v / 127.f);
        else if (s == 0xB0 && n == 64) host_move(t, 2, v / 127.f);
    }
    if (s != 0x90 && s != 0x80 && s != 0xB0 && s != 0xE0 && s != 0xC0 && s != 0xF0) return;
    {
        std::lock_guard hold(telling);
        said.push_back({ticks(), {(int)(a & 0xFF) | (int)(who & 255) << 8, n, v}});
        if (said.size() > 1024) said.pop_front();
    }
    more.notify_one();
}
#ifdef _WIN32
void CALLBACK heard(HMIDIIN, UINT msg, DWORD_PTR who, DWORD_PTR a, DWORD_PTR) {
    if (msg == MIM_CLOSE && !closing) lost = true;
    if (msg == MIM_DATA) took(who, a);
}
#else
MIDIClientRef client = 0;
MIDIPortRef ears = 0, mouth = 0;
void heard(const MIDIPacketList* list, void*, void* from) {
    size_t who = (size_t)from - 1;
    const MIDIPacket* p = &list->packet[0];
    for (UInt32 i = 0; i < list->numPackets; i++, p = MIDIPacketNext(p)) {
        unsigned char now = 0;
        for (int at = 0; at < p->length;) {
            unsigned char b = p->data[at];
            if (b == 0xF0) { while (at < p->length && p->data[at] != 0xF7) at++; at++, now = 0; continue; }
            if (b >= 0x80) now = b, at++;
            if (!now) { at++; continue; }  // the rest of a long message
            int many = now >= 0xF0 ? (now == 0xF2 ? 2 : now == 0xF1 || now == 0xF3 ? 1 : 0) : (now & 0xE0) == 0xC0 ? 1 : 2;
            if (at + many > p->length) break;
            took(who, now | (size_t)(many > 0 ? p->data[at] : 0) << 8 | (size_t)(many > 1 ? p->data[at + 1] : 0) << 16);
            at += many;
            if (now >= 0xF0) now = 0;
        }
    }
}
bool ready() {  // a thread that the Mac can tell about cables: without it the list never changes
    static const bool did = [] {
        std::mutex m;
        std::condition_variable c;
        bool done = false;
        std::thread([&] {
            MIDIClientCreate(CFSTR("FruityLang"), nullptr, nullptr, &client);
            if (client) MIDIInputPortCreate(client, CFSTR("in"), heard, nullptr, &ears), MIDIOutputPortCreate(client, CFSTR("out"), &mouth);
            { std::lock_guard hold(m); done = true; c.notify_one(); }
            for (;;) if (CFRunLoopRunInMode(kCFRunLoopDefaultMode, 1e9, false) == kCFRunLoopRunFinished) std::this_thread::sleep_for(std::chrono::seconds(1));
        }).detach();
        std::unique_lock hold(m);
        c.wait_for(hold, std::chrono::seconds(5), [&] { return done; });
        return ears != 0;
    }();
    return did;
}
std::string called(MIDIObjectRef o) {
    CFStringRef s = nullptr;
    char n[160] = "";
    if (MIDIObjectGetStringProperty(o, kMIDIPropertyDisplayName, &s) == noErr && s) CFStringGetCString(s, n, sizeof n, kCFStringEncodingUTF8), CFRelease(s);
    return n;
}
#endif
void wipe(int port) {
    quiet[port] = false;
    for (auto& kind : own[port]) for (auto& x : kind) x = 0;
}
void shut() {
    closing = true;
    for (Port& p : ports) {
#ifdef _WIN32
        midiInStop(p.h), midiInReset(p.h), midiInClose(p.h);
        if (p.lights) midiOutClose(p.lights);
#else
        MIDIPortDisconnectSource(ears, p.h);
#endif
    }
    ports.clear();
    closing = false;
}
std::string small(std::string n) {
    std::transform(n.begin(), n.end(), n.begin(), [](unsigned char c) { return (char)std::tolower(c); });
    return n;
}
bool decks(const std::string& name) {  // made for DJs, by what its maker calls it
    std::string n = small(name);
    for (const char* k : {"ddj", "xdj", "cdj", "djm", "dj", "traktor", "mixtrack", "mixstream", "party mix", "prime", "sc live", "mc7000", "mc6000", "inpulse", "serato", "reloop", "beatmix", "scratch"})
        if (n.find(k) != n.npos) return true;
    return false;
}
bool ours(std::string n) {  // a cable between programs isn't a keyboard
    n = small(n);
    return n.find("fruitylang") != n.npos || n.find("loopmidi") != n.npos || n.find("through") != n.npos || n.find("iac driver") != n.npos;
}
}  // namespace

// Listen to every keyboard there is (again when one came or went), or to none. Their names, one a line
API int lang_midi(int on, char* names, int room) {
    std::lock_guard hold(doing);
    std::vector<std::string> all;
#ifndef _WIN32
    static std::vector<MIDIEndpointRef> which;
    std::vector<MIDIEndpointRef> were = std::move(which);
    unsigned many = on && ready() ? (unsigned)MIDIGetNumberOfSources() : 0;
    which.clear();
    for (unsigned i = 0; i < many; i++) which.push_back(MIDIGetSource(i)), all.push_back(called(which.back()));
    if (which != were) lost = true;  // a cable went in or out, maybe of one with the same name
    auto take = [&](unsigned i) {
        size_t who = ports.size() | (decks(all[i]) ? 256 : 0);
        if (all[i].empty() || ours(all[i])) return true;
        if (MIDIPortConnectSource(ears, which[i], (void*)(who + 1)) != noErr) return false;
        ports.push_back({which[i], all[i], 0});
        return true;
    };
#else
    UINT many = on ? midiInGetNumDevs() : 0;
    for (UINT i = 0; i < many; i++) {
        MIDIINCAPSW c{};
        char n[160] = "";
        if (midiInGetDevCapsW(i, &c, sizeof c) == MMSYSERR_NOERROR) WideCharToMultiByte(CP_UTF8, 0, c.szPname, -1, n, sizeof n, nullptr, nullptr);
        all.push_back(n);
    }
    auto take = [&](UINT i) {
        HMIDIIN h = nullptr;
        DWORD_PTR who = ports.size() | (decks(all[i]) ? 256 : 0);
        if (all[i].empty() || ours(all[i])) return true;
        if (midiInOpen(&h, i, (DWORD_PTR)heard, who, CALLBACK_FUNCTION) != MMSYSERR_NOERROR) return false;
        ports.push_back({h, all[i], nullptr}), midiInStart(h);
        return true;
    };
#endif
    std::vector<std::string> before;
    for (Port& p : ports) before.push_back(p.name);
    if (lost.exchange(false) || all != seen) {
        shut(), seen = all, missed.assign(many, 0);
        for (unsigned i = 0; i < many; i++) missed[i] = !take(i);
    } else {
        for (unsigned i = 0; i < many; i++) if (missed[i]) missed[i] = !take(i);  // it may be free by now
    }
    for (size_t i = 0; i < ports.size() && i < 16; i++) if (i >= before.size() || before[i] != ports[i].name) wipe((int)i);
    std::string s;
    for (Port& p : ports) s += (s.empty() ? "" : "\n") + p.name;
    if (names && room > 0) snprintf(names, room, "%s", s.c_str());
    return (int)ports.size();
}
// Which channel of the rack the keyboard plays, -1 none; `key`: the only one it has, or -1
API void lang_midi_to(int track, int key) {
    int was = to.exchange(-1);
    if (was >= 0 && was != track) for (int k = 0; k < 128; k++) host_key(was, k, 0);
    one = key, to = track;
}
// What was played since the last time: how long ago (ms), and its three bytes, four numbers each
API int lang_midi_wait(int ms) {  // until something is played, or for so long. Is there something?
    std::unique_lock hold(telling);
    return more.wait_for(hold, std::chrono::milliseconds(ms), [] { return !said.empty(); });
}
API int lang_midi_take(double* out, int most) {
    static const double tick = 1000. / ticks_a_second();
    std::lock_guard hold(telling);
    int n = 0;
    for (int64_t t = ticks(); n < most && !said.empty(); n++, said.pop_front()) {
        *out++ = (t - said.front().when) * tick;
        for (int b : said.front().b) *out++ = b;
    }
    return n;
}
// What on a port is linked to a knob or a button here, so it plays nothing: status * 256 + number each.
// `still`: none of its notes play
API void lang_midi_own(int port, int still, const int* rows, int many) {
    std::lock_guard hold(doing);
    if (port < 0 || port >= 16) return;
    wipe(port), quiet[port] = still != 0;
    for (int i = 0; i < many; i++) {
        int s = rows[i] >> 8 & 0xF0, ch = rows[i] >> 8 & 15, n = rows[i] & 127;
        if (s == 0x90 || s == 0xB0) own[port][s == 0xB0][ch * 128 + n] = 1;
    }
}
// Is this port (its place in the list of names) a DJ controller?
API int lang_midi_decks(int port) {
    std::lock_guard hold(doing);
    return port >= 0 && port < (int)ports.size() && decks(ports[port].name);
}
// Send short messages to a port that also listens: the lights of a controller. Three bytes each
API int lang_midi_send(int port, const unsigned char* rows, int many) {
    std::lock_guard hold(doing);
    if (port < 0 || port >= (int)ports.size()) return 0;
    Port& p = ports[port];
#ifndef _WIN32
    for (ItemCount i = 0; !p.lights && i < MIDIGetNumberOfDestinations(); i++)
        if (called(MIDIGetDestination(i)) == p.name) p.lights = MIDIGetDestination(i);
    if (!p.lights) return 0;
    for (int i = 0; i < many; i++, rows += 3) {
        MIDIPacketList list;
        MIDIPacketListAdd(&list, sizeof list, MIDIPacketListInit(&list), 0, 3, rows);
        MIDISend(mouth, p.lights, &list);
    }
    return many;
#else
    for (UINT i = 0; !p.lights && i < midiOutGetNumDevs(); i++) {
        MIDIOUTCAPSW c{};
        char n[160] = "";
        if (midiOutGetDevCapsW(i, &c, sizeof c) != MMSYSERR_NOERROR) continue;
        WideCharToMultiByte(CP_UTF8, 0, c.szPname, -1, n, sizeof n, nullptr, nullptr);
        if (p.name == n && midiOutOpen(&p.lights, i, 0, 0, CALLBACK_NULL) != MMSYSERR_NOERROR) p.lights = nullptr;
    }
    if (!p.lights) return 0;
    for (int i = 0; i < many; i++, rows += 3) midiOutShortMsg(p.lights, rows[0] | rows[1] << 8 | rows[2] << 16);
    return many;
#endif
}
