// Four numbers at once. On a PC that is SSE; on an ARM phone the same names, made of NEON.
#pragma once
#if defined(_M_X64) || defined(__x86_64__)
#include <emmintrin.h>
#else
#include <arm_neon.h>
using __m128 = float32x4_t;
using __m128i = int32x4_t;
using __m64 = float32x2_t;
inline __m128 _mm_setzero_ps() { return vdupq_n_f32(0); }
inline __m128 _mm_set1_ps(float v) { return vdupq_n_f32(v); }
inline __m128 _mm_setr_ps(float a, float b, float c, float d) { return __m128{a, b, c, d}; }
inline __m128 _mm_load_ps(const float* p) { return vld1q_f32(p); }
inline __m128 _mm_loadu_ps(const float* p) { return vld1q_f32(p); }
inline void _mm_store_ps(float* p, __m128 a) { vst1q_f32(p, a); }
inline void _mm_storeu_ps(float* p, __m128 a) { vst1q_f32(p, a); }
inline void _mm_store_ss(float* p, __m128 a) { *p = vgetq_lane_f32(a, 0); }
inline __m128 _mm_add_ps(__m128 a, __m128 b) { return vaddq_f32(a, b); }
inline __m128 _mm_sub_ps(__m128 a, __m128 b) { return vsubq_f32(a, b); }
inline __m128 _mm_mul_ps(__m128 a, __m128 b) { return vmulq_f32(a, b); }
inline __m128 _mm_div_ps(__m128 a, __m128 b) { return vdivq_f32(a, b); }
inline __m128 _mm_min_ps(__m128 a, __m128 b) { return vbslq_f32(vcltq_f32(a, b), a, b); }  // as SSE: b when either is no number
inline __m128 _mm_max_ps(__m128 a, __m128 b) { return vbslq_f32(vcgtq_f32(a, b), a, b); }
inline __m128i _mm_castps_si128(__m128 a) { return vreinterpretq_s32_f32(a); }
inline __m128 _mm_castsi128_ps(__m128i a) { return vreinterpretq_f32_s32(a); }
inline __m128 _mm_and_ps(__m128 a, __m128 b) { return _mm_castsi128_ps(vandq_s32(_mm_castps_si128(a), _mm_castps_si128(b))); }
inline __m128 _mm_andnot_ps(__m128 a, __m128 b) { return _mm_castsi128_ps(vbicq_s32(_mm_castps_si128(b), _mm_castps_si128(a))); }
inline __m128 _mm_or_ps(__m128 a, __m128 b) { return _mm_castsi128_ps(vorrq_s32(_mm_castps_si128(a), _mm_castps_si128(b))); }
inline __m128 _mm_cmplt_ps(__m128 a, __m128 b) { return vreinterpretq_f32_u32(vcltq_f32(a, b)); }
inline __m128 _mm_cmpgt_ps(__m128 a, __m128 b) { return vreinterpretq_f32_u32(vcgtq_f32(a, b)); }
inline __m128 _mm_cmpge_ps(__m128 a, __m128 b) { return vreinterpretq_f32_u32(vcgeq_f32(a, b)); }
inline __m128 _mm_movehl_ps(__m128 a, __m128 b) { return vcombine_f32(vget_high_f32(b), vget_high_f32(a)); }
inline __m128 _mm_add_ss(__m128 a, __m128 b) { return vsetq_lane_f32(vgetq_lane_f32(a, 0) + vgetq_lane_f32(b, 0), a, 0); }
inline float _mm_cvtss_f32(__m128 a) { return vgetq_lane_f32(a, 0); }
inline int _mm_movemask_ps(__m128 a) {
    static const int32_t by[4] = {0, 1, 2, 3};
    return (int)vaddvq_u32(vshlq_u32(vshrq_n_u32(vreinterpretq_u32_f32(a), 31), vld1q_s32(by)));
}
inline __m128 _mm_sqrt_ps(__m128 a) { return vsqrtq_f32(a); }
inline __m128 _mm_unpacklo_ps(__m128 a, __m128 b) { return vzip1q_f32(a, b); }
inline __m128 _mm_unpackhi_ps(__m128 a, __m128 b) { return vzip2q_f32(a, b); }
inline __m128i _mm_set1_epi32(int v) { return vdupq_n_s32(v); }
inline __m128i _mm_cvttps_epi32(__m128 a) { return vcvtq_s32_f32(a); }   // towards zero
inline __m128i _mm_cvtps_epi32(__m128 a) { return vcvtnq_s32_f32(a); }   // to the nearest
inline __m128 _mm_cvtepi32_ps(__m128i a) { return vcvtq_f32_s32(a); }
inline void _mm_store_si128(__m128i* p, __m128i a) { vst1q_s32((int32_t*)p, a); }
inline __m128 _mm_loadl_pi(__m128 a, const __m64* p) { return vcombine_f32(vld1_f32((const float*)p), vget_high_f32(a)); }
inline __m128 _mm_loadh_pi(__m128 a, const __m64* p) { return vcombine_f32(vget_low_f32(a), vld1_f32((const float*)p)); }
#define _mm_shuffle_ps(a, b, m) __builtin_shufflevector(a, b, (m) & 3, (m) >> 2 & 3, ((m) >> 4 & 3) + 4, ((m) >> 6 & 3) + 4)
#endif
