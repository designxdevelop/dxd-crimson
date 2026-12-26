// The server of native/port/panel.c on its own, for tests/test_panel.py: every line of input is something
// src/panels.blood says to it, every line of output a reply. Pictures and dialogs are made up.
#include "../native/port/panel.c"

static Lock *g_out;
static void say(const char *what, const char *text) {
    lock(g_out);
    printf("%s %s\n", what, text);
    fflush(stdout);
    unlock(g_out);
}

uint64_t capture(const J *ask) { (void)ask; return 0; }
void answer(char *json) { say("reply", json); free(json); }
void reader_free(Reader *r) { (void)r; }
uint64_t panel_preview(Reader **reader, const uint8_t *json, size_t n, uint8_t *dst, size_t cap) {
    (void)reader;
    char *asked = format("%.*s", (int)n, (const char *)json);
    say("picture", asked);
    free(asked);
    return (uint64_t)snprintf((char *)dst, cap, "{\"note\":\"\",\"dataURL\":\"data:\"}");
}
char *choose_one(const char *title, const char *button, const char *kind, const char *types, const char **why) {
    (void)title, (void)button, (void)kind, (void)why;
    return env(*types ? "PICK_FILE" : "PICK_FOLDER");
}
bool still_read(const char *path, double w, double h, Frame *out) {
    (void)path, (void)w, (void)h;
    *out = (Frame){ .w = 320, .h = 200 };
    return true;
}

int main(void) {
    g_out = lock_new();
    static char line[1 << 20];
    while (fgets(line, sizeof line, stdin)) {
        char done[80];
        uint64_t code = crimson_av_panel((const uint8_t *)line, strcspn(line, "\r\n"));
        snprintf(done, sizeof done, "%d http://127.0.0.1:%d/%s/", (int)code, g.port, g.token);
        say("done", done);
    }
    return 0;
}
