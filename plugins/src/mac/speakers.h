// The speakers on a Mac, by Core Audio. Part of host.cpp, inside its own namespace: `live` and
// `block` are there.
std::string utf(CFStringRef s) {
    char n[512] = "";
    if (s) CFStringGetCString(s, n, sizeof n, kCFStringEncodingUTF8), CFRelease(s);
    return n;
}
AudioObjectPropertyAddress what(AudioObjectPropertySelector s, AudioObjectPropertyScope in = kAudioObjectPropertyScopeGlobal) { return {s, in, kAudioObjectPropertyElementMain}; }
template <class T> bool ask(AudioObjectID who, AudioObjectPropertyAddress a, T& to) {
    UInt32 size = sizeof to;
    return AudioObjectGetPropertyData(who, &a, 0, nullptr, &size, &to) == noErr;
}
std::string called(AudioObjectID dev, AudioObjectPropertySelector by) {
    CFStringRef s = nullptr;
    return ask(dev, what(by), s) ? utf(s) : "";
}
bool sounds(AudioObjectID dev) {  // has it a way out?
    auto a = what(kAudioDevicePropertyStreams, kAudioObjectPropertyScopeOutput);
    UInt32 size = 0;
    return AudioObjectGetPropertyDataSize(dev, &a, 0, nullptr, &size) == noErr && size;
}
std::vector<AudioObjectID> devices() {
    auto a = what(kAudioHardwarePropertyDevices);
    UInt32 size = 0;
    AudioObjectGetPropertyDataSize(kAudioObjectSystemObject, &a, 0, nullptr, &size);
    std::vector<AudioObjectID> all(size / sizeof(AudioObjectID));
    if (all.empty() || AudioObjectGetPropertyData(kAudioObjectSystemObject, &a, 0, nullptr, &size, all.data()) != noErr) return {};
    all.erase(std::remove_if(all.begin(), all.end(), [](AudioObjectID d) { return !sounds(d); }), all.end());
    return all;
}
AudioObjectID pick() {
    std::wstring want;
    {
        std::lock_guard hold(live.which);
        want = live.want;
    }
    if (!want.empty()) for (AudioObjectID d : devices()) {
        std::string id = called(d, kAudioDevicePropertyDeviceUID);
        if (std::wstring(id.begin(), id.end()) == want) return d;
    }
    AudioObjectID d = kAudioObjectUnknown;
    ask(kAudioObjectSystemObject, what(kAudioHardwarePropertyDefaultOutputDevice), d);
    return d;
}
std::atomic<bool> look{false};    // speakers came, went or were chosen
std::atomic<int> late{0};         // times the sound wasn't ready
std::atomic<float> speed{48000};  // samples a second
OSStatus moved(AudioObjectID, UInt32, const AudioObjectPropertyAddress*, void*) { return look = true, noErr; }
OSStatus tripped(AudioObjectID, UInt32, const AudioObjectPropertyAddress*, void*) { return late++, noErr; }
// the last of what went out, for the lights that move with it: listening to the whole Mac needs a permission
constexpr uint64_t KEPT = 1 << 14;
float kept[KEPT * 2];
std::atomic<uint64_t> gone{0};
OSStatus pull(void*, AudioUnitRenderActionFlags*, const AudioTimeStamp*, UInt32, UInt32 n, AudioBufferList* to) {
    float *l = (float*)to->mBuffers[0].mData, *r = (float*)to->mBuffers[to->mNumberBuffers > 1].mData;
    auto was = calm();
    int64_t t0 = ticks();
    block(l, r, (int)n);
    float used = (float)((ticks() - t0) * (double)speed / ticks_a_second() / n), old = live.load, g = live.gain;
    live.load = old + (used - old) * (used > old ? .2f : .02f);
    uint64_t at = gone.load(std::memory_order_relaxed);
    for (UInt32 i = 0; i < n; i++, at++) {
        l[i] *= g, r[i] *= g;
        kept[at % KEPT * 2] = l[i], kept[at % KEPT * 2 + 1] = r[i];
    }
    gone.store(at, std::memory_order_release);
    uncalm(was);
    return noErr;
}
void speak() {  // opens the speakers, and again when they change; the music is made in `pull`
    pthread_setname_np("fruity speakers");
    const AudioObjectPropertyAddress watched[] = {what(kAudioHardwarePropertyDefaultOutputDevice), what(kAudioHardwarePropertyDevices)};
    for (auto& a : watched) AudioObjectAddPropertyListener(kAudioObjectSystemObject, &a, moved, nullptr);
    UInt32 frames = 256;
    AudioObjectID here = kAudioObjectUnknown;  // which speakers these are
    while (live.go) {
        live.again = false, look = false;
        AudioObjectID dev = pick();
        AudioUnit unit = nullptr;
        Float64 rate = 0;
        const auto rated = what(kAudioDevicePropertyNominalSampleRate), over = what(kAudioDeviceProcessorOverload), many = what(kAudioDevicePropertyBufferFrameSize);
        AudioComponentDescription kind{kAudioUnitType_Output, kAudioUnitSubType_HALOutput, kAudioUnitManufacturer_Apple, 0, 0};
        AudioComponent part = AudioComponentFindNext(nullptr, &kind);
        bool ok = dev != kAudioObjectUnknown && part && ask(dev, rated, rate) && rate > 7000 && AudioComponentInstanceNew(part, &unit) == noErr;
        if (ok) {
            AudioStreamBasicDescription f{rate, kAudioFormatLinearPCM, (AudioFormatFlags)kAudioFormatFlagsNativeFloatPacked | kAudioFormatFlagIsNonInterleaved, 4, 1, 4, 2, 32, 0};
            AURenderCallbackStruct call{pull, nullptr};
            UInt32 most = 4096;
            AudioValueRange can{64, 4096};
            ask(dev, what(kAudioDevicePropertyBufferFrameSizeRange), can);
            UInt32 want = (UInt32)std::clamp<double>(frames * (rate > 50000 ? 2 : 1), can.mMinimum, std::min(4096., can.mMaximum));
            AudioObjectSetPropertyData(dev, &many, 0, nullptr, sizeof want, &want);
            ok = AudioUnitSetProperty(unit, kAudioOutputUnitProperty_CurrentDevice, kAudioUnitScope_Global, 0, &dev, sizeof dev) == noErr &&
                 AudioUnitSetProperty(unit, kAudioUnitProperty_StreamFormat, kAudioUnitScope_Input, 0, &f, sizeof f) == noErr &&
                 AudioUnitSetProperty(unit, kAudioUnitProperty_MaximumFramesPerSlice, kAudioUnitScope_Global, 0, &most, sizeof most) == noErr &&
                 AudioUnitSetProperty(unit, kAudioUnitProperty_SetRenderCallback, kAudioUnitScope_Input, 0, &call, sizeof call) == noErr &&
                 AudioUnitInitialize(unit) == noErr;
        }
        if (ok) {
            if (here != kAudioObjectUnknown && here != dev) mic.elsewhere();
            here = dev;
            {
                std::lock_guard hold(live.lock);
                live.rate = rate, speed = (float)rate;
                if (live.play) live.play->prepare(rate);
                if (live.through) live.through->prepare(rate);
                for (Track& x : live.rack.tracks) if (x.play) x.play->prepare(rate);
                for (Bus& u : live.rack.buses) for (Engine* e : u.fx) e->prepare(rate);
                lay_out(live.rack);
            }
            os_workgroup_t group = nullptr;  // the hands work to the same deadline as the speakers
            ask(dev, what(kAudioDevicePropertyIOThreadOSWorkgroup), group);
            crew.together(group);
            AudioObjectAddPropertyListener(dev, &rated, moved, nullptr);
            AudioObjectAddPropertyListener(dev, &over, tripped, nullptr);
            ok = AudioOutputUnitStart(unit) == noErr;
            UInt32 now = frames, delay = 0;
            ask(dev, many, now), ask(dev, what(kAudioDevicePropertyLatency, kAudioObjectPropertyScopeOutput), delay);
            live.wait = (float)((now + delay) * 1000. / rate), live.works = ok;
            mic.ahead = live.wait / 1000;
            int64_t since = ticks();
            for (late = 0; ok && live.go && !live.again;) {
                usleep(15000);
                if (nap()) {
                    AudioOutputUnitStop(unit), doze(look), live.quiet = 0;
                    if (live.go && AudioOutputUnitStart(unit) != noErr) break;
                }
                if (look.exchange(false)) {
                    Float64 r = 0;
                    if (pick() != dev || !ask(dev, rated, r) || r != rate) break;
                }
                if (ticks() - since > 10 * ticks_a_second()) since = ticks(), late = 0;
                if (late > 2 && frames < 1024) { frames *= 2; break; }  // too much for this Mac at once: more time for each piece
            }
            AudioOutputUnitStop(unit), live.works = false;
            AudioObjectRemovePropertyListener(dev, &rated, moved, nullptr);
            AudioObjectRemovePropertyListener(dev, &over, tripped, nullptr);
            crew.together(nullptr);
            if (!ok) usleep(400000);
        } else usleep(400000);
        if (unit) AudioUnitUninitialize(unit), AudioComponentInstanceDispose(unit);
    }
    for (auto& a : watched) AudioObjectRemovePropertyListener(kAudioObjectSystemObject, &a, moved, nullptr);
}
