// Drive the shared Linux/Windows player's actual audio callback in memory.
#include "../native/port/player.c"
#include <assert.h>

static bool on, missing;
void speakers(bool enable) { on = enable; }
bool speakers_missing(void) { return missing; }
bool answered(void) { return false; }
Mix *mix_new(const J *edit) { return NULL; }
void mix_drop(Mix *m) {}
void mix_into(Mix *m, double at, double speed, float *out, int n) { abort(); }

// The Windows linker resolves the video and window paths in player.c even
// when the test never opens a viewer. Fail if an audition calls one of them.
void desk_open(void) { abort(); }
Reader *reader_new(int most) { abort(); }
void reader_quits(Reader *r, const atomic_bool *quit) { abort(); }
const Frame *reader_frame(Reader *r, const char *path, double seconds, int back) { abort(); }
bool reader_near(const Reader *r, const char *path, double seconds) { abort(); }
double reader_first(const Reader *r) { abort(); }
const char *clip_path(const J *clip) { abort(); }
double source_time(const J *clip, const J *motion, double local_ms, bool past) { abort(); }
double past_end(const J *clip, double ms) { abort(); }
void screen_picture(const Take takes[2], const J *layers, int w, int h, double local, double global, uint8_t *out) { abort(); }

#ifdef _WIN32
uint64_t blood_ui_clear_external_texture(uint64_t host, uint64_t slot) { abort(); }
uint64_t blood_ui_post_event(uint64_t host, uint64_t kind, uint64_t mods, int64_t a, int64_t b) { return 1; }
uint64_t blood_ui_upload_external_pixels(uint64_t host, uint64_t slot, const uint8_t *px, uint64_t length, uint64_t w, uint64_t h, uint64_t stride, uint64_t order) { abort(); }
#else
uint64_t blood_linux_image(uint64_t host, uint64_t image, const uint8_t *px, uint64_t length, uint64_t w, uint64_t h) { abort(); }
#endif

static void load(void) {
    static const uint8_t edit[] = "{\"w\":1920,\"h\":1080,\"fps\":30,\"frames\":120}";
    assert(crimson_av_load(edit, sizeof(edit) - 1));
}

int main(void) {
    float x[] = {.25f, -.125f, .5f, -.25f, .125f, 0};
    float out[8] = {0};
    assert(crimson_av_audition(NULL, 0));
    assert(!crimson_av_audition(x, 6));
    g_lock = lock_new();
    assert(begin_poking());
    load();
    assert(crimson_av_seek(42));
    assert(!crimson_av_audition(NULL, 6));
    assert(!crimson_av_audition(x, 5));
    assert(!crimson_av_audition(x, 1600000));
    assert(crimson_av_audition(x, 6) && on);
    x[0] = 0;
    play_into(out, 1);
    assert(out[0] == .25f && out[1] == -.125f && crimson_av_pull() == 42);
    for (size_t i = 0; i < 8; ++i) out[i] = 1;
    play_into(out, 4);
    assert(!memcmp(out, x + 2, 4 * sizeof(float)) && !out[4] && !out[5] && !out[6] && !out[7]);

    // A pending completion must not stop a newer audition. A partial preview can be replaced too.
    assert(crimson_av_audition(x, 6));
    assert(crimson_av_pull() == 42 && on);
    play_into(out, 1);
    assert(crimson_av_audition(x + 4, 2));
    play_into(out, 1);
    assert(out[0] == .125f && !out[1]);
    assert(crimson_av_pull() == (42 | AUDITION_DONE) && !on);
    assert(crimson_av_pull() == 42);

    assert(crimson_av_audition(x, 6));
    assert(crimson_av_audition(NULL, 0));
    assert(crimson_av_pull() == (42 | AUDITION_DONE) && !on);
    assert(crimson_av_audition(x, 6));
    assert(crimson_av_seek(20));
    assert(crimson_av_pull() == (20 | AUDITION_DONE) && !on);
    assert(crimson_av_audition(x, 6));
    load();
    assert(crimson_av_pull() == AUDITION_DONE && !on);
    assert(crimson_av_audition(x, 6));
    assert(crimson_av_play(100));
    assert(!crimson_av_audition(x, 6));
    assert(crimson_av_pull() == (PLAYING | AUDITION_DONE) && on);
    assert(crimson_av_play(0));

    missing = true;
    assert(crimson_av_audition(x, 6));
    memset(out, 0, sizeof out);
    play_into(out, 4); // A clock without a card must not report a successful preview.
    for (int i = 0; i < 8; i++) assert(out[i] == 0);
    assert(crimson_av_pull() == (AUDITION_DONE | AUDITION_FAILED) && !on);
    assert(!crimson_av_pull());
    memset(out, 0, sizeof out);
    play_into(out, 4);
    for (int i = 0; i < 8; i++) assert(out[i] == 0);
}
