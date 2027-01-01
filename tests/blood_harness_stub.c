// Link-satisfaction stub for offline C player/decoding harnesses built in
// bloodless containers where `motion=None` and none of the Blood compositor
// primitives are invoked. When `blood` is installed, harnesses link the real
// `libcrimson_blood.{dylib,so}` built via `blood build --emit cdylib`.
#include "../native/crimson_blood.h"
#include <stdlib.h>

static void blood_stub_unreached(void) { abort(); }

double crimson_blood_ease(double t, int32_t kind) { (void)t; (void)kind; blood_stub_unreached(); return 0.0; }
double crimson_blood_keyframe_ease(double t, int32_t mode, double x1, double y1, double x2, double y2) {
    (void)t; (void)mode; (void)x1; (void)y1; (void)x2; (void)y2; blood_stub_unreached(); return 0.0;
}
double crimson_blood_speed_source_ms(const double *pts, size_t pts_len, uint64_t count, double len_ms, double t_in, int32_t past) {
    (void)pts; (void)pts_len; (void)count; (void)len_ms; (void)t_in; (void)past; blood_stub_unreached(); return 0.0;
}
int32_t crimson_blood_cube_size(const uint8_t *text, size_t text_len, uint32_t max_side) {
    (void)text; (void)text_len; (void)max_side; blood_stub_unreached(); return 0;
}
int32_t crimson_blood_cube_load(const uint8_t *text, size_t text_len, uint32_t max_side, int32_t pack_rgba,
                                float *out, size_t out_len, float *domain, size_t domain_len) {
    (void)text; (void)text_len; (void)max_side; (void)pack_rgba;
    (void)out; (void)out_len; (void)domain; (void)domain_len; blood_stub_unreached(); return 0;
}
void crimson_blood_grade_rgba(float *rgba, size_t rgba_len, uint64_t pixel_count,
                              const float *params, size_t params_len,
                              uint32_t lut_side, const float *lut_rgb, size_t lut_rgb_len,
                              const float *lut_dom, size_t lut_dom_len) {
    (void)rgba; (void)rgba_len; (void)pixel_count; (void)params; (void)params_len;
    (void)lut_side; (void)lut_rgb; (void)lut_rgb_len; (void)lut_dom; (void)lut_dom_len; blood_stub_unreached();
}
uint32_t crimson_blood_parse_hex(const uint8_t *text, size_t text_len, uint32_t fallback) {
    (void)text;
    if (text_len == 0) return fallback;
    blood_stub_unreached();
    return fallback;
}
void crimson_blood_luma_key(float *rgba, size_t rgba_len, uint64_t pixel_count,
                            float lo, float hi, float soft, int32_t invert) {
    (void)rgba; (void)rgba_len; (void)pixel_count; (void)lo; (void)hi; (void)soft; (void)invert; blood_stub_unreached();
}
void crimson_blood_chroma_key(float *rgba, size_t rgba_len, uint64_t pixel_count,
                              uint32_t key_rgba, float tol, float soft, float spill, int32_t invert) {
    (void)rgba; (void)rgba_len; (void)pixel_count; (void)key_rgba; (void)tol; (void)soft; (void)spill; (void)invert; blood_stub_unreached();
}
void crimson_blood_transition_rows(float *dst, size_t dst_len,
                                   const float *src_a, size_t src_a_len,
                                   const float *src_b, size_t src_b_len,
                                   int32_t w, int32_t h, int32_t from_y, int32_t to_y,
                                   int32_t kind, int32_t dir, float u, float feather,
                                   const float *color_rgba, size_t color_len) {
    (void)dst; (void)dst_len; (void)src_a; (void)src_a_len; (void)src_b; (void)src_b_len;
    (void)w; (void)h; (void)from_y; (void)to_y; (void)kind; (void)dir; (void)u; (void)feather;
    (void)color_rgba; (void)color_len; blood_stub_unreached();
}
void crimson_blood_blend_frames(float *dst, size_t dst_len,
                                const float *a, size_t a_len,
                                const float *b, size_t b_len,
                                uint64_t pixel_count, float alpha) {
    (void)dst; (void)dst_len; (void)a; (void)a_len; (void)b; (void)b_len;
    (void)pixel_count; (void)alpha; blood_stub_unreached();
}
void crimson_blood_optical_flow_blend(float *dst, size_t dst_len,
                                      const float *a, size_t a_len,
                                      const float *b, size_t b_len,
                                      int32_t w, int32_t h, float alpha) {
    (void)dst; (void)dst_len; (void)a; (void)a_len; (void)b; (void)b_len;
    (void)w; (void)h; (void)alpha; blood_stub_unreached();
}
