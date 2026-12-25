// What the player gets from a film when the graphics card is missing, does not know the film, fails in the middle, or never
// answers: every picture once and in order, from the next card or the processor, and no second try. This program is its own
// ffmpeg. Under that name it hands out pictures which say their number, and fails as its card is called.
#include "../native/port/media.c"
#include <unistd.h>

enum { RATE = 30, FILM = 300, CUT = 280 }; // CUT is all that is really there of a film that says it has 300

static const char *after(char **argv, const char *name) { // the value of an option
    for (; *argv; argv++) if (!strcmp(*argv, name)) return argv[1];
    return "";
}
static int fake_ffmpeg(char **argv) {
    const char *card = after(argv, "-hwaccel"), *scale = strstr(after(argv, "-vf"), "scale=");
    int from = (int)ceil(strtod(after(argv, "-ss"), NULL) * RATE - 1e-3), there = strstr(after(argv, "-i"), "cut") ? CUT : FILM, w = 1920, h = 1080;
    bool stays = *after(argv, "-hwaccel_output_format"), fetched = strstr(after(argv, "-vf"), ",hwdownload,format=nv12");
    FILE *log = fopen(getenv("STARTS"), "a");
    fprintf(log, "%s%s@%d ", *card ? card : "cpu", stays ? "+" : "", from);
    fclose(log);
    if (stays != fetched) return fputs("Impossible to convert between the formats.\n", stderr), 218;
    if (!strcmp(card, "slow")) sleep(1);
    if (!strcmp(card, "missing")) return fputs("Device creation failed: -5.\n", stderr), 251;
    if (!strcmp(card, "hangs")) for (;;) pause();
    if (!strcmp(card, "strange")) fputs("[hevc @ 0x1] Failed setup for format vaapi: hwaccel initialisation returned error.\n", stderr);
    if (scale) sscanf(scale, "scale=%d:%d", &w, &h);
    size_t size = (size_t)w * h * 3 / 2;
    uint32_t *px = calloc(1, size);
    for (int n = from; n < there; n++) {
        if (strcmp(card, "mute")) fprintf(stderr, "[Parsed_showinfo_1 @ 0x1] n:%4d pts:%7d pts_time:%-7g fmt:nv12\n", n - from, (int)(n * 1000000LL / RATE), (double)n / RATE);
        if (!strcmp(card, "breaks") && n == from + 7) return 69; // after it was announced
        *px = (uint32_t)n;
        if (fwrite(px, size, 1, stdout) != 1) return 1;
    }
    return 0;
}

static int bad;
/// Plays 20 pictures of a film from `begin` on, or backwards from there, then jumps about in it and past its end. `due` are
/// the first starts of ffmpeg: by whom, and from which picture on.
static void play(const char *what, const char *film, int most, int begin, const char *first, const char *second, const char *due) {
    static const int jumps[] = { 200, 201, 100, 250, 20, 21, 22, 150, 299, 310 };
    remove(getenv("STARTS"));
    cards[0] = first;
    cards[1] = second;
    for (int i = 1; i <= HEAVY; i++) atomic_store(&first_card[i], 0);
    atomic_store(&card_works, false);
    Reader *r = reader_new(most);
    int last = (strstr(film, "cut") ? CUT : FILM) - 1, wrong = 0;
    for (int i = 0; i < 30; i++) {
        int n = i >= 20 ? jumps[i - 20] : begin ? begin - i : i, is = n < last ? n : last;
        const Frame *f = reader_frame(r, film, (double)n / RATE, begin && i < 20 ? 20 : 0);
        int got = f ? (int)*(const uint32_t *)f->plane[0] : -1;
        if (got != is) wrong++, printf("    picture %d instead of %d %s\n", got, is, r->error ? r->error : "");
    }
    reader_free(r);
    char starts[1000] = "";
    FILE *log = fopen(getenv("STARTS"), "r");
    if (log) { if (!fgets(starts, sizeof starts, log)) *starts = 0; fclose(log); }
    bool ok = !wrong && !strncmp(starts, due, strlen(due));
    printf("%s %s: %s\n", ok ? "ok " : "BAD", what, starts);
    bad += !ok;
}

/// A reader that is told to give up does so at once, blames neither the film nor the card, and works again afterwards.
static void give_up(void) {
    remove(getenv("STARTS"));
    cards[0] = "slow";
    cards[1] = "other";
    for (int i = 1; i <= HEAVY; i++) atomic_store(&first_card[i], 0);
    atomic_bool quit = true;
    Reader *r = reader_new(1280);
    reader_quits(r, &quit);
    double t = now_ms();
    bool ok = !reader_frame(r, "film", 1, 0) && now_ms() - t < 800 && !reader_error(r);
    atomic_store(&quit, false);
    const Frame *f = reader_frame(r, "film", 1, 0);
    ok = ok && f && *(const uint32_t *)f->plane[0] == RATE && !strcmp(cards[r->card], "slow");
    reader_free(r);
    printf("%s a reader that gives up\n", ok ? "ok " : "BAD");
    bad += !ok;
}

int main(int argc, char **argv) {
    const char *me = strrchr(argv[0], '/');
    if (me && !strcmp(me, "/ffmpeg")) return fake_ffmpeg(argv);
    if (me && !strcmp(me, "/ffprobe")) return printf("{\"streams\":[{\"codec_type\":\"video\",\"codec_name\":\"%s\",\"width\":1920,\"height\":1080,\"pix_fmt\":\"yuv420p\",\"avg_frame_rate\":\"30/1\","
        "%s\"duration\":\"10\"}],\"format\":{\"format_name\":\"mov,mp4\",\"start_time\":\"0\",\"duration\":\"10\"}}", strstr(argv[argc - 1], "light") ? "h264" : "hevc",
        strstr(argv[argc - 1], "turned") ? "\"side_data_list\":[{\"rotation\":-90}]," : "") < 0;
    play("a card that works", "film", 1280, 0, "fine", "other", "fine@0 fine@198 fine@98 fine@248 fine@18 fine@148 fine@297 ");
    play("the first card is missing", "film", 1280, 0, "missing", "fine", "missing@0 fine@0 fine@198 ");
    play("both are missing", "film", 1280, 0, "missing", "missing", "missing@0 missing@0 cpu@0 cpu@198 ");
    play("a card that does not know the film", "film", 1280, 0, "strange", "missing", "strange@0 missing@0 cpu@0 cpu@198 ");
    play("a card that says no times", "film", 1280, 0, "mute", "fine", "mute@0 fine@0 fine@198 ");
    play("a card that fails in the middle", "film", 1280, 0, "breaks", "missing", "breaks@0 missing@7 cpu@7 cpu@198 ");
    play("both fail while the film runs backwards", "film", 1280, 100, "breaks", "breaks", "breaks@81 breaks@88 cpu@95 cpu@198 ");
    play("a card that never answers", "film", 1280, 0, "hangs", "fine", "hangs@0 fine@0 fine@198 ");
    play("a film that ends early is not the card's fault", "cut", 1280, 0, "fine", "other", "fine@0 fine@198 fine@98 fine@248 fine@18 fine@148 fine@297 fine@290 fine@261 ");
    play("VA-API keeps the pictures it only passes", "film", 1280, 0, "vaapi", "other", "vaapi+@0 vaapi+@198 vaapi+@98 ");
    play("but not those that ffmpeg turns", "turned", 1280, 0, "vaapi", "other", "vaapi@0 vaapi@198 vaapi@98 ");
    play("pictures at rest may come from VA-API", "film", WHOLE, 0, "vaapi", "other", "vaapi+@0 vaapi+@198 ");
    play("but from no other card", "film", WHOLE, 0, "fine", "other", "cpu@0 cpu@198 ");
    play("nor when ffmpeg turns them", "turned", WHOLE, 0, "vaapi", "other", "cpu@0 cpu@198 ");
    give_up();
    play("light footage is not for a card", "light", 1280, 0, "fine", "other", "cpu@0 cpu@198 ");
    play("neither are exports", "film", 0, 0, "fine", "other", "cpu@0 cpu@198 ");
    return bad != 0;
}
