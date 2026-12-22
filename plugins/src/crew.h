// Several processor cores on one moment of music. The caller works along and waits for the last one,
// so what comes out is the same as from one core, only sooner.
#pragma once
#include <windows.h>
#include <immintrin.h>
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <thread>

class Crew {
    using Job = void (*)(void*, int);
    // which round it is, how many jobs it has, and the next one to take: one number, so a late
    // hand never takes a job of the round after
    std::atomic<uint64_t> board{0};
    std::atomic<int> left{0}, asleep{0};
    std::atomic<Job> job{nullptr};
    std::atomic<void*> with{nullptr};
    int hands = -1;
    bool take(uint64_t& now, uint32_t round) {
        now = board.load(std::memory_order_acquire);
        while ((uint32_t)(now >> 32) == round && (now & 0xffff) < (now >> 16 & 0xffff))
            if (board.compare_exchange_weak(now, now + 1, std::memory_order_acq_rel)) return true;
        return false;
    }
    void work(uint32_t round) {
        for (uint64_t now; take(now, round);) {
            job.load(std::memory_order_relaxed)(with.load(std::memory_order_relaxed), (int)(now & 0xffff));
            left.fetch_sub(1, std::memory_order_release);
        }
    }
    void hand(bool live) {
        if (live) SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_TIME_CRITICAL);
        _mm_setcsr(_mm_getcsr() | 0x8040);
        LARGE_INTEGER hz, from, at;
        QueryPerformanceFrequency(&hz);
        const int64_t patience = hz.QuadPart / 5000;  // 0.2 ms awake: the next step of a block comes sooner
        for (uint64_t was = 0;;) {
            QueryPerformanceCounter(&from);
            uint64_t now;
            while ((now = board.load(std::memory_order_acquire)) >> 32 == was >> 32) {
                for (int i = 0; i < 32; i++) _mm_pause();
                QueryPerformanceCounter(&at);
                if (at.QuadPart - from.QuadPart < patience) continue;
                asleep.fetch_add(1);
                if (board.load() >> 32 == was >> 32) board.wait(now);
                asleep.fetch_sub(1);
                QueryPerformanceCounter(&from);
            }
            was = now;
            work((uint32_t)(now >> 32));
        }
    }

public:
    int size = -1;  // hands beside the caller's; -1: what this computer has to spare
    // job(with, i) for every i below n, at most 65535
    void run(int n, Job what, void* how, bool live) {
        if (hands < 0) {
            hands = size >= 0 ? size : std::clamp((int)std::thread::hardware_concurrency() / 2, 0, 3);
            for (int i = 0; i < hands; i++) std::thread([this, live] { hand(live); }).detach();
        }
        if (!hands || n < 2) {
            for (int i = 0; i < n; i++) what(how, i);
            return;
        }
        job.store(what, std::memory_order_relaxed), with.store(how, std::memory_order_relaxed);
        left.store(n, std::memory_order_relaxed);
        uint32_t round = (uint32_t)(board.load() >> 32) + 1;
        board.store((uint64_t)round << 32 | (uint64_t)n << 16);
        if (asleep.load()) board.notify_all();
        work(round);
        for (int i = 0; left.load(std::memory_order_acquire); i++) i < 4000 ? _mm_pause() : (void)SwitchToThread();
    }
};
