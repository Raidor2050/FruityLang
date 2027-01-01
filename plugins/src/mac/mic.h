// The microphone on a Mac, by Core Audio. Part of host.cpp, inside its own namespace, after
// mac/speakers.h: `what`, `ask`, `called` are from there, `mic` and `Sides` from mic.h.
}  // namespace
int mac_may_listen();  // tap.mm: 1 yes, 0 the Mac is asking, -1 no
namespace {
bool listens(AudioObjectID dev) {  // has it a way in?
    auto a = what(kAudioDevicePropertyStreams, kAudioObjectPropertyScopeInput);
    UInt32 size = 0;
    return AudioObjectGetPropertyDataSize(dev, &a, 0, nullptr, &size) == noErr && size;
}
AudioObjectID usual_mic() {
    AudioObjectID d = kAudioObjectUnknown;
    ask(kAudioObjectSystemObject, what(kAudioHardwarePropertyDefaultInputDevice), d);
    return d;
}
std::vector<AudioObjectID> microphones() {  // the usual one first
    auto a = what(kAudioHardwarePropertyDevices);
    UInt32 size = 0;
    AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &a, 0, nullptr, &size);
    std::vector<AudioObjectID> all(size / sizeof(AudioObjectID));
    if (all.empty() || AudioObjectGetPropertyData(kAudioObjectSystemObject, &a, 0, nullptr, &size, all.data()) != noErr) return {};
    all.resize(std::min<size_t>(all.size(), size / sizeof(AudioObjectID)));
    all.erase(std::remove_if(all.begin(), all.end(), [](AudioObjectID d) { return !listens(d); }), all.end());
    const AudioObjectID first = usual_mic();
    std::stable_partition(all.begin(), all.end(), [&](AudioObjectID d) { return d == first; });
    return all;
}
OSStatus plugged(AudioObjectID, UInt32, const AudioObjectPropertyAddress*, void*) {  // one came, went, was chosen, or has another rate
    mic.again = true, mic.call.notify_all();
    return noErr;
}
struct Listener {
    static constexpr int ROOM = 4096, MOST = 32;
    static constexpr AudioObjectPropertySelector WATCHED[] = {kAudioHardwarePropertyDefaultInputDevice, kAudioHardwarePropertyDevices};
    AudioUnit unit = nullptr;
    Sides sides;
    int many = 1;
    double rate = 48000;
    std::vector<float> got;
    std::vector<char> list_room = std::vector<char>(sizeof(AudioBufferList) + MOST * sizeof(AudioBuffer));
    bool begin() {
        pthread_setname_np("fruity microphone");
        for (AudioObjectPropertySelector by : WATCHED) {
            auto a = what(by);
            AudioObjectAddPropertyListener(kAudioObjectSystemObject, &a, plugged, nullptr);
        }
        return true;
    }
    void end() {
        for (AudioObjectPropertySelector by : WATCHED) {
            auto a = what(by);
            AudioObjectRemovePropertyListener(kAudioObjectSystemObject, &a, plugged, nullptr);
        }
    }
    static OSStatus came(void* me, AudioUnitRenderActionFlags* flags, const AudioTimeStamp* when, UInt32 bus, UInt32 n, AudioBufferList*) {
        Listener& it = *(Listener*)me;
        if (!n || n > ROOM) return noErr;
        auto& list = *(AudioBufferList*)it.list_room.data();
        list.mNumberBuffers = it.many;
        for (int c = 0; c < it.many; c++) list.mBuffers[c] = {1, (UInt32)(n * 4), it.got.data() + c * ROOM};
        if (OSStatus no = AudioUnitRender(it.unit, flags, when, bus, n, &list); no != noErr) return no;
        auto was = calm();
        const float* one = it.sides.take((int)n, it.rate, [&](int c, int i) { return ((const float*)list.mBuffers[c].mData)[i]; });
        mic.wrote(one, (int)n, Mic::us());
        uncalm(was);
        return noErr;
    }
    // One device from when it opens until it is let go. What came of it: 1 it ran, or why it didn't
    template <class Stays> int run(Stays stays) {
        int may = mac_may_listen();
        for (; !may && stays(); may = mac_may_listen()) usleep(100000);  // the question is on the screen
        if (may < 0) return -2;
        if (!may) return 0;
        std::wstring want;
        {
            std::lock_guard hold(mic.which);
            want = mic.want;
        }
        AudioObjectID dev = kAudioObjectUnknown;
        if (want.empty()) dev = usual_mic();
        else for (AudioObjectID d : microphones()) {
            std::string id = called(d, kAudioDevicePropertyDeviceUID);
            if (std::wstring(id.begin(), id.end()) == want) dev = d;
        }
        if (dev == kAudioObjectUnknown) return want.empty() ? -1 : -3;
        const auto rated = what(kAudioDevicePropertyNominalSampleRate), size = what(kAudioDevicePropertyBufferFrameSize);
        AudioComponentDescription kind{kAudioUnitType_Output, kAudioUnitSubType_HALOutput, kAudioUnitManufacturer_Apple, 0, 0};
        AudioComponent part = AudioComponentFindNext(nullptr, &kind);
        if (!part || AudioComponentInstanceNew(part, &unit) != noErr) return unit = nullptr, -3;
        UInt32 yes = 1, no = 0, most = ROOM, now = 0, one = sizeof(AudioStreamBasicDescription);
        AudioStreamBasicDescription f{};
        // its input is 1 and its output 0: only the input is wanted, and that has to be said before the device
        bool ok = AudioUnitSetProperty(unit, kAudioOutputUnitProperty_EnableIO, kAudioUnitScope_Input, 1, &yes, sizeof yes) == noErr &&
                  AudioUnitSetProperty(unit, kAudioOutputUnitProperty_EnableIO, kAudioUnitScope_Output, 0, &no, sizeof no) == noErr &&
                  AudioUnitSetProperty(unit, kAudioOutputUnitProperty_CurrentDevice, kAudioUnitScope_Global, 0, &dev, sizeof dev) == noErr &&
                  AudioUnitGetProperty(unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 1, &f, &one) == noErr && f.mSampleRate > 7000 && f.mChannelsPerFrame > 0;
        if (ok) {
            AudioValueRange can{64, 4096};
            ask(dev, what(kAudioDevicePropertyBufferFrameSizeRange), can);
            UInt32 want_size = (UInt32)std::clamp<double>(128 * (f.mSampleRate > 50000 ? 2 : 1), can.mMinimum, std::min(4096., can.mMaximum));
            AudioObjectSetPropertyData(dev, &size, 0, nullptr, sizeof want_size, &want_size);
            // its own rate (this unit can't change it: the ring does), a buffer for each channel
            many = std::min<int>(MOST, (int)f.mChannelsPerFrame), rate = f.mSampleRate;
            f = {rate, kAudioFormatLinearPCM, (AudioFormatFlags)kAudioFormatFlagsNativeFloatPacked | kAudioFormatFlagIsNonInterleaved, 4, 1, 4, (UInt32)many, 32, 0};
            got.assign((size_t)many * ROOM, 0), sides.begin(many), sides.mix.reserve(ROOM);
            AURenderCallbackStruct call{came, this};
            ok = AudioUnitSetProperty(unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Output, 1, &f, sizeof f) == noErr &&
                 AudioUnitSetProperty(unit, kAudioUnitProperty_MaximumFramesPerSlice, kAudioUnitScope_Global, 0, &most, sizeof most) == noErr &&
                 AudioUnitSetProperty(unit, kAudioOutputUnitProperty_SetInputCallback, kAudioUnitScope_Global, 0, &call, sizeof call) == noErr &&
                 AudioUnitInitialize(unit) == noErr;
        }
        int came_of = -3;
        if (ok) {
            if (!ask(dev, size, now) || !now) now = 512;
            UInt32 lay = 0, safe = 0;
            ask(dev, what(kAudioDevicePropertyLatency, kAudioObjectPropertyScopeInput), lay);
            ask(dev, what(kAudioDevicePropertySafetyOffset, kAudioObjectPropertyScopeInput), safe);
            mic.before = (float)((lay + safe) / rate);
            mic.begins(rate, now / rate);  // before the first packet
            AudioObjectAddPropertyListener(dev, &rated, plugged, nullptr);
            if (AudioOutputUnitStart(unit) == noErr) {
                mic.dev = 2, live.wake();
                uint64_t had = mic.mark;
                int64_t heard = ticks();
                while (stays()) {
                    usleep(5000);
                    if (uint64_t m = mic.mark; m != had) had = m, heard = ticks(), came_of = 1;
                    else if (ticks() - heard > ticks_a_second() * (came_of == 1 ? 1 : 3)) break;  // it doesn't say anything any more, or never did
                    if (mic.again.exchange(false)) {  // something changed. Was it this one?
                        Float64 r = 0;
                        std::wstring new_one;
                        {
                            std::lock_guard hold(mic.which);
                            new_one = mic.want;
                        }
                        if (new_one != want || !ask(dev, rated, r) || r != rate || (want.empty() && usual_mic() != dev)) { came_of = 1; break; }
                    }
                }
                if (!stays()) came_of = 1;
                AudioOutputUnitStop(unit);
            }
            AudioObjectRemovePropertyListener(dev, &rated, plugged, nullptr);
            AudioUnitUninitialize(unit);
        }
        AudioComponentInstanceDispose(unit), unit = nullptr;
        return came_of;
    }
};
