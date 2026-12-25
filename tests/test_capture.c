// The recorder of native/port/capture.c on its own, for tests/test_capture.py: every line of input is something that
// src/recorder.blood says to it, or a press of the mouse for it to see; every line of output a reply.
#include "../native/port/capture.c"
#ifndef _WIN32
#include <assert.h>
#include <sys/mman.h>
void hear_signals(void) {} // No editor in this recorder harness.

/// Pictures as a desktop may share them, right and wrong. A wrong one is left out, and nothing is read that is not there.
static struct pw_buffer *g_next;
static struct pw_buffer *next_buffer(struct pw_stream *s) { (void)s; struct pw_buffer *b = g_next; g_next = NULL; return b; }
static int give_back(struct pw_stream *s, struct pw_buffer *b) { (void)s, (void)b; return 0; }
static void check_shared(void) {
    enum { W = 8, H = 4, STRIDE = 48, OFFSET = 4096 + 16, MOST = OFFSET + STRIDE * H };
    uint8_t all[MOST], lines[MOST];
    for (int i = 0; i < MOST; i++) all[i] = (uint8_t)(i * 7);
    int fd = memfd_create("picture", 0);
    assert(write(fd, all, MOST) == MOST);
    pw.stream_dequeue_buffer = next_buffer;
    pw.stream_queue_buffer = give_back;
    cast.w = W;
    cast.h = H;
    struct spa_chunk chunk;
    struct spa_data d;
    struct spa_meta_region part;
    struct spa_meta meta = { SPA_META_VideoCrop, sizeof part, &part };
    struct spa_buffer buffer;
    struct pw_buffer b = { .buffer = &buffer };
    // What PipeWire maps when the sender names no rights, as xdg-desktop-portal-wlr does.
    void *closed = mmap(NULL, MOST, PROT_NONE, MAP_SHARED, fd, 0);
    assert(closed != MAP_FAILED);
#define SEND(taken, ...) do { \
        chunk = (struct spa_chunk){ .offset = OFFSET, .size = STRIDE * H, .stride = STRIDE }; \
        d = (struct spa_data){ .type = SPA_DATA_MemFd, .flags = SPA_DATA_FLAG_MAPPABLE, .fd = fd, .maxsize = MOST, .data = closed, .chunk = &chunk }; \
        part = (struct spa_meta_region){ { { 0, 0 }, { W, H } } }; \
        buffer = (struct spa_buffer){ .n_metas = 1, .n_datas = 1, .metas = &meta, .datas = &d }; \
        __VA_ARGS__; \
        int64_t before = r.count; \
        g_next = &b; \
        cast_picture(NULL); \
        assert(r.count == before + (taken)); \
    } while (0)
#define SHOWS(row) do { for (int y = 0; y < H; y++) assert(!memcmp(r.px[1] + y * W * 4, all + OFFSET + (row) * STRIDE, W * 4)); } while (0)
    SEND(1, (void)0);
    SHOWS(y);
    SEND(1, chunk.stride = -STRIDE);
    SHOWS(H - 1 - y);
    memcpy(lines, all, MOST);
    SEND(1, d.type = SPA_DATA_MemPtr; d.data = lines);
    SHOWS(y);
    SEND(1, part.region = (struct spa_region){ { 2, 1 }, { 3, 2 } });
    assert(!memcmp(r.px[1], all + OFFSET + STRIDE + 8, 12) && !r.px[1][12] && !r.px[1][2 * W * 4]);
    SEND(0, chunk.offset = OFFSET + STRIDE);
    SEND(0, chunk.offset = UINT32_MAX);
    SEND(0, chunk.stride = W * 4 - 1);
    SEND(0, chunk.stride = INT32_MIN);
    SEND(0, chunk.stride = INT32_MAX);
    SEND(0, chunk.size = 0);
    SEND(0, chunk.flags = SPA_CHUNK_FLAG_CORRUPTED);
    SEND(0, part.region = (struct spa_region){ { 1, 0 }, { INT32_MAX, H } });
    SEND(0, part.region = (struct spa_region){ { -1, 0 }, { 4, H } });
    SEND(0, d.type = SPA_DATA_DmaBuf);
    SEND(0, d.type = SPA_DATA_MemPtr; d.data = NULL);
    SEND(0, d.fd = -1);
    SEND(0, buffer.n_datas = 0);
    assert(!ftruncate(fd, OFFSET + STRIDE)); // shorter than it still says
    SEND(0, (void)0);
    munmap(closed, MOST);
    close(fd);
}
#endif

static Lock *g_out;
void poke(void) {
    static uint8_t room[1 << 20];
    lock(g_out);
    uint64_t crimson_av_reply(uint8_t *out, size_t cap);
    for (uint64_t n; (n = crimson_av_reply(room, sizeof room));) printf("%.*s\n", (int)n, (char *)room);
    fflush(stdout);
    unlock(g_out);
}
bool media_probe(const char *path, Media *out) { (void)path, (void)out; return false; }
void play_into(float *stereo, int n) { (void)stereo, (void)n; }

/// Puts the pointer somewhere and presses or lets go.
static void press(int x, int y, bool down) {
#ifdef _WIN32
    SetCursorPos(x, y);
    SendInput(1, &(INPUT){ .type = INPUT_MOUSE, .mi.dwFlags = down ? MOUSEEVENTF_LEFTDOWN : MOUSEEVENTF_LEFTUP }, sizeof(INPUT));
#else
    void *lib = dlopen("libxcb-xtest.so.0", RTLD_NOW);
    xcb_void_cookie_t (*fake)(xcb_connection_t *, uint8_t, uint8_t, uint32_t, xcb_window_t, int16_t, int16_t, uint8_t) = lib ? dlsym(lib, "xcb_test_fake_input") : NULL;
    if (!x_server() || !fake) return;
    fake(g_x, XCB_MOTION_NOTIFY, 0, 0, g_root, (int16_t)x, (int16_t)y, 0);
    fake(g_x, down ? XCB_BUTTON_PRESS : XCB_BUTTON_RELEASE, 1, 0, g_root, 0, 0, 0);
    xcb_flush(g_x);
#endif
}

int main(int argc, char **argv) {
    g_out = lock_new();
#ifndef _WIN32
    if (argc > 1 && !strcmp(argv[1], "shared")) {
        r.l = lock_new();
        check_shared();
        return 0;
    }
#endif
    (void)argc, (void)argv;
#ifdef _WIN32
    SetProcessDpiAwarenessContext(DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2); // as the manifest of Crimson says
#endif
    static char line[1 << 16];
    while (fgets(line, sizeof line, stdin)) {
        Doc d;
        if (!doc_read(&d, (const uint8_t *)line, strcspn(line, "\r\n"))) continue;
        if (!strcmp(str(get(d.root, "step")), "press")) press((int)num(get(d.root, "x"), 0), (int)num(get(d.root, "y"), 0), num(get(d.root, "down"), 0) != 0);
        else if (!capture(d.root)) answer(copy_str("{\"type\":\"refused\"}"));
        doc_free(&d);
    }
    return 0;
}
