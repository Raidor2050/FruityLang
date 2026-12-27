// What a PC and a Mac do differently, under one name each: clocks, urgent threads, numbers too
// small to hear, and the lock the sound waits at.
#pragma once
#include <cstdint>
#ifdef _WIN32
#include <windows.h>
#include <immintrin.h>
#include <mutex>
#define API extern "C" __declspec(dllexport)
using Gate = std::mutex;
inline unsigned calm() { unsigned was = _mm_getcsr(); _mm_setcsr(was | 0x8040); return was; }  // tiny numbers become 0
inline void uncalm(unsigned was) { _mm_setcsr(was); }
inline void breathe() { _mm_pause(); }
inline void step_aside() { SwitchToThread(); }
inline int64_t ticks() { LARGE_INTEGER t; QueryPerformanceCounter(&t); return t.QuadPart; }
inline int64_t ticks_a_second() { LARGE_INTEGER f; QueryPerformanceFrequency(&f); return f.QuadPart; }
inline void urgent() { SetThreadPriority(GetCurrentThread(), THREAD_PRIORITY_TIME_CRITICAL); }
#else
#include <mach/mach.h>
#include <mach/mach_time.h>
#include <mach/thread_policy.h>
#include <os/lock.h>
#include <pthread.h>
#include <sched.h>
#include <time.h>
#define API extern "C" __attribute__((visibility("default")))
// Whoever holds this is hurried along while the sound waits for it. A std::mutex isn't
struct Gate {
    os_unfair_lock at = OS_UNFAIR_LOCK_INIT;
    void lock() { os_unfair_lock_lock(&at); }
    void unlock() { os_unfair_lock_unlock(&at); }
    bool try_lock() { return os_unfair_lock_trylock(&at); }
};
#if defined(__aarch64__)
inline uint64_t calm() { uint64_t was; __asm__ volatile("mrs %0, fpcr" : "=r"(was)); __asm__ volatile("msr fpcr, %0" : : "r"(was | 1ull << 24)); return was; }
inline void uncalm(uint64_t was) { __asm__ volatile("msr fpcr, %0" : : "r"(was)); }
inline void breathe() { __asm__ volatile("yield"); }
#else
#include <immintrin.h>
inline unsigned calm() { unsigned was = _mm_getcsr(); _mm_setcsr(was | 0x8040); return was; }
inline void uncalm(unsigned was) { _mm_setcsr(was); }
inline void breathe() { _mm_pause(); }
#endif
inline void step_aside() { sched_yield(); }
inline int64_t ticks() { return (int64_t)clock_gettime_nsec_np(CLOCK_UPTIME_RAW); }
inline int64_t ticks_a_second() { return 1000000000; }
inline void urgent() {  // the way a Mac wants sound threads: how often, how long, and by when
    mach_timebase_info_data_t t;
    mach_timebase_info(&t);
    auto ms = [&](double x) { return (uint32_t)(x * 1e6 * t.denom / t.numer); };
    thread_time_constraint_policy_data_t p{ms(5), ms(2.5), ms(5), 1};
    thread_policy_set(pthread_mach_thread_np(pthread_self()), THREAD_TIME_CONSTRAINT_POLICY, (thread_policy_t)&p, THREAD_TIME_CONSTRAINT_POLICY_COUNT);
}
#endif
