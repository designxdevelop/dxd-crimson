// The native side of src/player.blood on Linux and Windows.
#define _GNU_SOURCE
#include <stddef.h>
#include <stdint.h>
#ifdef _WIN32
extern uint64_t blood_ui_post_event(uint64_t host, uint64_t kind, uint64_t mods, int64_t a, int64_t b);
#else
#include <fcntl.h>
#include <unistd.h>
#endif

uint64_t crimson_av_open(uint64_t host) {
#ifdef _WIN32
    // Windows cannot watch a pipe. The window takes this event as if descriptor 3 had something to read.
    blood_ui_post_event(host, 0x4001, 0, 3, 0);
    return 3;
#else
    static int ends[2] = { -1, -1 };
    (void)host;
    if (ends[0] < 0 && pipe2(ends, O_NONBLOCK | O_CLOEXEC) != 0) return 0;
    return (uint64_t)ends[0];
#endif
}
uint64_t crimson_av_voice(const uint8_t *a, size_t n, const uint8_t *k, size_t m, uint8_t *o, size_t c) { return 0; }
uint64_t crimson_av_document(const uint8_t *a, size_t n) { return 0; }
uint64_t crimson_av_recent(uint8_t *o, size_t c) { if (c >= 2) { o[0] = '['; o[1] = ']'; } return 2; }
uint64_t crimson_av_panel(const uint8_t *a, size_t n) { return 0; }
uint64_t crimson_av_reply(uint8_t *o, size_t c) { return 0; }
uint64_t crimson_av_key(const uint8_t *a, size_t n, uint8_t *o, size_t c) { return 0; }
uint64_t crimson_av_encode(const uint8_t *a, size_t n, uint8_t *o, size_t c) { return 0; }
uint64_t crimson_av_preview(const uint8_t *a, size_t n, uint8_t *o, size_t c) { return 0; }
uint64_t crimson_av_inset(void) { return 0; }
uint64_t crimson_av_fill(void) { return 0; }
uint64_t crimson_av_load(const uint8_t *a, size_t n) { return 1; }
uint64_t crimson_av_seek(uint64_t f) { return 1; }
uint64_t crimson_av_play(int64_t p) { return 1; }
uint64_t crimson_av_pull(void) { return 0; }
uint64_t crimson_av_is_app(void) { return 0; }
uint64_t crimson_av_tell(void) { return 0; }
uint64_t crimson_av_follow(void) { return 0; }
uint64_t crimson_av_paint(const uint8_t *a, size_t n) { return 1; }
uint64_t crimson_text_show(const uint8_t *a, size_t n) { return 1; }
uint64_t crimson_text_read(uint8_t *o, size_t c) { return 0; }
