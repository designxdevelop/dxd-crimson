#ifndef CRIMSON_BLOOD_H
#define CRIMSON_BLOOD_H

#include <stddef.h>
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

// Shared pure-Blood compositor engine exported from src/compositor_blood.blood.
// Always linked in all Crimson builds and native compositor tests.
double crimson_blood_ease(double t, int32_t kind);
double crimson_blood_keyframe_ease(double t, int32_t mode, double x1, double y1, double x2, double y2);
double crimson_blood_speed_source_ms(const double *pts, size_t pts_len, uint64_t count, double len_ms, double t_in, int32_t past);
int32_t crimson_blood_cube_size(const uint8_t *text, size_t text_len, uint32_t max_side);
int32_t crimson_blood_cube_load(const uint8_t *text, size_t text_len, uint32_t max_side, int32_t pack_rgba,
                                float *out, size_t out_len, float *domain, size_t domain_len);
void crimson_blood_grade_rgba(float *rgba, size_t rgba_len, uint64_t pixel_count,
                              const float *params, size_t params_len,
                              uint32_t lut_side, const float *lut_rgb, size_t lut_rgb_len,
                              const float *lut_dom, size_t lut_dom_len);
uint32_t crimson_blood_parse_hex(const uint8_t *text, size_t text_len, uint32_t fallback);
void crimson_blood_luma_key(float *rgba, size_t rgba_len, uint64_t pixel_count,
                            float lo, float hi, float soft, int32_t invert);
void crimson_blood_chroma_key(float *rgba, size_t rgba_len, uint64_t pixel_count,
                              uint32_t key_rgba, float tol, float soft, float spill, int32_t invert);
void crimson_blood_transition_rows(float *dst, size_t dst_len,
                                   const float *src_a, size_t src_a_len,
                                   const float *src_b, size_t src_b_len,
                                   int32_t w, int32_t h, int32_t from_y, int32_t to_y,
                                   int32_t kind, int32_t dir, float u, float feather,
                                   const float *color_rgba, size_t color_len);
void crimson_blood_blend_frames(float *dst, size_t dst_len,
                                const float *a, size_t a_len,
                                const float *b, size_t b_len,
                                uint64_t pixel_count, float alpha);
void crimson_blood_optical_flow_blend(float *dst, size_t dst_len,
                                      const float *a, size_t a_len,
                                      const float *b, size_t b_len,
                                      int32_t w, int32_t h, float alpha);

#ifdef __cplusplus
}
#endif

#endif
