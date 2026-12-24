// The recorder of native/port/capture.c on its own, for tests/test_capture.py: every line of input is something that
// src/recorder.blood says to it, or a press of the mouse for it to see; every line of output a reply.
#include "../native/port/capture.c"
#ifndef _WIN32
void hear_signals(void) {} // No editor in this recorder harness.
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

int main(void) {
    g_out = lock_new();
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
