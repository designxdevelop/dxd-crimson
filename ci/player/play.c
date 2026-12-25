// Drives the player like the editor does, and reads from every picture which one it is. play EDIT.json CHECK...
//   rest scrub end jump      the right picture at rest, a quick hand, the end, a jump while playing
//   FROM:PERCENT:SECONDS     plays, and compares what was shown with where the playhead was
//   first:HOW:PERCENT:TIMES  the first two seconds of playing. HOW: rest, again (after a pause), seek (at once after a jump), end (again after the end), cut
//   pause:TIMES              plays and stops at random moments.
// SLOW=25,5 makes a picture take 25 ms, give or take 5, and now and then 15 more. DRAW=4: the window needs 4 ms to draw itself.
#include "port.h"
#include <math.h>
#include <poll.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>
extern uint64_t crimson_av_open(uint64_t), crimson_av_load(const uint8_t *, size_t), crimson_av_seek(uint64_t), crimson_av_play(int64_t), crimson_av_pull(void), crimson_av_paint(const uint8_t *, size_t);
typedef struct { double t; int clip, frame, head, w, h, slot; } Shown;
static Shown seen[400000]; static int count; static uint8_t *strip_px; static int strip_w, strip_h;
static double slow, jitter, draw_ms = 0;

// What stands in for the rest of the window.
void desk_open(void) {}
bool answered(void) { return false; }

// ---- The bent calls ----
static atomic_int drawn_count; static double drawn_ms[400000];
void drawn(const Take takes[2], const J *layers, int w, int h, double local, double global, uint8_t *out) {
    double t = now_ms(); screen_picture(takes, layers, w, h, local, global, out);
    int n = atomic_fetch_add(&drawn_count, 1); double is = now_ms() - t;
    if (slow > 0 && w <= 1280) { // the first picture after a start keeps its time, the others get theirs
        double want = slow + (rand() % 2001 - 1000) / 1000. * jitter + (rand() % 20 == 0 ? 15 : 0);
        if (is < want) sleep_ms(want - is);
    }
    if (n < 400000) drawn_ms[n] = now_ms() - t;
}
typedef struct { double t, at; int n; } Heard;
static Heard heard_[1000000]; static atomic_int heards;
void heard(float *out, int n) {
    double t = now_ms(); play_into(out, n);
    int k = atomic_load(&heards); if (k >= 1000000 || n < 300) return;
    int i = n - 1; float r = out[i * 2 + 1], l = out[i * 2], b = out[(i - 1) * 2];
    double at = -1; // seconds of the edit at the first sample, -1 for silence
    if (r != 0 && l > b) { double step = (l - b) * 32768 / 65000; at = round((r * 32768 + 15000) / 500) + (l * 32768 + 32500) / 65000 - step * i; }
    heard_[k] = (Heard){ t, at, n }; atomic_store(&heards, k + 1);
}
/// Where the sound is at a moment, in frames; -1 when there is none.
static double sound_at(double t, double fps, double rate) {
    int k = atomic_load(&heards) - 1; while (k >= 0 && heard_[k].t > t) k--;
    if (k < 0 || heard_[k].at < 0) return -1;
    return (heard_[k].at + fmin(t - heard_[k].t, heard_[k].n / 48.) / 1000 * rate) * fps;
}

static int read_no(const uint8_t *px, int w, int h) {
    int no = 0; double b = w / 16.;
    for (int i = 0; i < 16; i++) { const uint8_t *p = px + ((size_t)(b / 2) * (size_t)w + (size_t)((i + .5) * b)) * 4; no = no << 1 | (p[1] > 128); }
    return no;
}
uint64_t blood_linux_image(uint64_t host, uint64_t image, const uint8_t *px, uint64_t n, uint64_t w, uint64_t h) {
    int slot = (int)(image & 0xffff);
    if (slot == SLOT_TIMELINE) { free(strip_px); strip_px = memcpy(zalloc(n), px, n); strip_w = (int)w; strip_h = (int)h; }
    int no = slot == SLOT_VIEWER ? read_no(px, (int)w, (int)h) : 0;
    seen[count++] = (Shown){ now_ms(), no >> 12, no & 4095, -1, (int)w, (int)h, slot };
    return 1;
}
static int fd; static uint64_t last; static int media, ended, pulls;

// ---- The editor: what .Wake and sync_player in src/desktop.blood do ----
static struct { int64_t head, total; int speed, sent; int64_t seek; } ed = { .seek = -1 };
static void ed_wake(void) {
    int before = count;
    last = crimson_av_pull(); pulls++;
    int64_t frame = (int64_t)(last & 0xffffffff); bool end = last >> 33 & 1;
    if (count > before) seen[count - 1].head = (int)frame;
    media += last >> 34 & 1; ended += end;
    if (ed.speed != 0 && ed.sent == ed.speed) {
        ed.head = frame;
        if (end || (ed.speed < 0 && frame == 0)) { if (end) ed.head = ed.total; ed.speed = 0; }
    }
}
static void ed_draw(void) {
    // sync_player freezes the last playhead position the editor displayed before a pause.
    if (!ed.speed && ed.sent && ed.seek < 0) ed.seek = ed.head;
    if (ed.seek >= 0) { crimson_av_seek((uint64_t)ed.seek); ed.seek = -1; }
    if (ed.speed != ed.sent) { crimson_av_play(ed.speed); ed.sent = ed.speed; }
}
static void ed_go(int64_t f) { ed.head = f > ed.total ? ed.total : f; ed.seek = ed.head; }

static void pump(double ms) { // the window's loop
    for (double end = now_ms() + ms;;) {
        double left = end - now_ms();
        if (left <= 0) return;
        struct pollfd p = { fd, POLLIN, 0 };
        if (poll(&p, 1, (int)ceil(left)) <= 0) continue;
        ed_wake(); ed_draw(); sleep_ms(draw_ms);
    }
}
static const J *edit;
/// Which picture belongs to a frame of the edit.
static void due(int64_t frame, int *clip, int *pic) {
    double fps = num(get(edit, "fps"), 30), begin = 0, len; const J *c = get(edit, "video")->child;
    for (; c; c = c->next, begin += len) if ((double)frame < begin + (len = num(get(c, "len"), 0))) break;
    if (!c) { *clip = *pic = -1; return; }
    double at = source_time(c, get(c, "motion") && get(c, "motion")->type == J_DICT ? get(c, "motion") : NULL, ((double)frame - begin) * 1000 / fps, false); // seconds
    const char *p = str(get(c, "path")), *n = strrchr(p, '/') + 1;
    *clip = *n == 'e' ? 4 : *n - 'a' + 1; double f = *n == 'c' ? 24 : 30; int most = *n == 'c' ? 239 : 299;
    *pic = (int)limit(floor(at * f + 1e-3), 0, most);
}
static int bad; static double slowest, right, fine_; static int waits; // when the right picture came, and the good one
static void rest(int64_t f, const char *how) {
    int clip, pic; due(f, &clip, &pic); Shown *s; int head; bool ok; double t0 = now_ms();
    do { // the right one comes, and stays
        s = count ? &seen[count - 1] : NULL; head = (int)(crimson_av_pull() & 0xffffffff);
        ok = s && s->clip == clip && s->frame == pic && head == f;
        if (!ok) pump(10);
    } while (!ok && now_ms() - t0 < 4000);
    double took = now_ms() - t0; right = s ? s->t : 0; if (took > slowest) slowest = took; waits++;
    if (ok) { bool fine = false; for (double t1 = now_ms(); !(fine = seen[count - 1].w >= 1900 || num(get(edit, "w"), 0) < 1900) && now_ms() - t1 < 4000;) pump(10);
        s = &seen[count - 1]; fine_ = s->t; ok = fine && s->clip == clip && s->frame == pic; if (!fine) printf("no good picture: "); }
    if (!ok) { bad++; printf("BAD %s at %lld: due %d/%d, seen %d/%d, playhead %d\n", how, (long long)f, clip, pic, s ? s->clip : -1, s ? s->frame : -1, head); }
}
static int by(const void *a, const void *b) { double x = *(const double *)a, y = *(const double *)b; return (x > y) - (x < y); }
/// Plays, and compares what was shown with where the playhead was.
static void run_at(int64_t from, int percent, double seconds) {
    crimson_av_seek((uint64_t)from); pump(600);
    int first = count; double t0 = now_ms(); crimson_av_play(percent); pump(seconds * 1000);
    int64_t stop = (int64_t)(crimson_av_pull() & 0xffffffff); crimson_av_play(0); int lastone = count; double took = now_ms() - t0;
    static double late[100000]; int n = 0, wrong = 0, far = 0; double gap = 0, longest = 0, later = 0; int where = 0;
    for (int i = first; i < lastone; i++) {
        Shown *s = &seen[i]; if (s->slot != SLOT_VIEWER || s->head < 0) continue;
        int clip, pic; due(s->head, &clip, &pic);
        double off = s->clip == clip ? pic - s->frame : 99; late[n++] = fabs(off);
        if (s->clip != clip) wrong++; else if (fabs(off) > (abs(percent) > 100 ? 4 : 2)) far++;
        gap = i > first ? s->t - seen[i - 1].t : s->t - t0; if (s->t - t0 > 1000) later = fmax(later, gap); if (gap > longest) { longest = gap; where = s->head; }
    }
    qsort(late, (size_t)n, sizeof *late, by);
    printf("%5d%% from %4lld to %4lld: %3d pictures in %.1f s (%.1f a second), off by %.0f in the middle, %.0f at worst, wrong clip %d, far off %d, longest gap %.0f ms at %d, %.0f ms after the first second\n", percent, (long long)from, (long long)stop, n, took / 1000, n / took * 1000,
        n ? late[n / 2] : -1, n ? late[n - 1] : -1, wrong, far, longest, where, later);
    // Backwards every batch of pictures starts at a key frame. A processor with two cores still shows that many.
    if (percent < 0 && n < took / 1000 * 5) { bad++; printf("BAD too few pictures backwards\n"); }
    pump(500); rest((int64_t)(crimson_av_pull() & 0xffffffff), "pause");
}

/// The first two seconds. Which pictures came, out of all that had their time, and how close to the sound and the playhead.
static void first(const char *how, int percent, int times) {
    double fps = num(get(edit, "fps"), 30), rate = percent / 100.; int64_t frames = (int64_t)num(get(edit, "frames"), 0);
    static double off_sound[400000], off_head[400000], lost[1000], starts[1000], gaps[1000]; int ns = 0, nh = 0; int all_due = 0, all_shown = 0;
    for (int k = 0; k < times; k++) {
        ed.speed = 0; ed_draw();
        int64_t span = (int64_t)(2.9 * fps * fabs(rate)), from = percent > 0 ? rand() % (int)fmax(1, (double)(frames - span)) : span + rand() % (int)fmax(1, (double)(frames - span));
        if (!strcmp(how, "cut")) { // just before a place where the clip changes
            int cuts[100], n = 0; double at = 0; for (const J *c = get(edit, "video")->child; c->next; c = c->next) { at += num(get(c, "len"), 0); cuts[n++] = (int)at; }
            from = (int64_t)limit(cuts[k % n] - 15 * rate, percent > 0 ? 0 : (double)span, (double)frames - 1);
        }
        if (!strcmp(how, "end")) { // plays to the end, stops, and starts over
            ed_go(percent > 0 ? frames - 12 : 12); ed_draw(); pump(400); ed.speed = percent; ed_draw(); pump(1200); from = percent > 0 ? 0 : frames - 1;
            if (ed.speed) printf("BAD it did not stop at the end\n");
            ed_go(from); ed.speed = percent;
        } else if (!strcmp(how, "seek")) { ed_go((from + frames / 2) % frames); ed_draw(); pump(500); ed_go(from); ed.speed = percent; }
        else { ed_go(from); ed_draw(); pump(600); ed.speed = percent;
            if (!strcmp(how, "again")) { ed_draw(); pump(500 + rand() % 40); ed.speed = 0; ed_draw(); pump(300); from = ed.head; ed.speed = percent; } }
        int b = count; double t0 = now_ms(); ed_draw();
        // The clock runs from the first sound on, or the first frame the playhead leaves.
        double began = 0; while (now_ms() - t0 < 1500 && !began) { pump(2); if (ed.head != from) began = now_ms(); }
        starts[k] = began - t0; pump(2000); double t1 = now_ms(); int64_t stop = (int64_t)(last & 0xffffffff);
        ed.speed = 0; ed_draw(); int e = count;
        int64_t lo = percent > 0 ? from : stop, hi = percent > 0 ? stop : from; int d = 0, s = 0; int pc = -1, pp = -1;
        for (int64_t f = lo; f <= hi; f++) { int c, p; due(f, &c, &p); if (c == pc && p == pp) continue; pc = c; pp = p; d++;
            for (int i = b; i < e; i++) if (seen[i].clip == c && seen[i].frame == p) { s++; break; } }
        // the one that was on the screen before counts as shown
        { int c, p; due(from, &c, &p); bool in = false; for (int i = b; i < e; i++) in |= seen[i].clip == c && seen[i].frame == p; if (!in && b && seen[b - 1].clip == c && seen[b - 1].frame == p) s++; }
        double prev = began, longest = 0;
        for (int i = b; i < e; i++) { if (seen[i].t < began || seen[i].t > t1) continue;
            longest = fmax(longest, seen[i].t - prev); prev = seen[i].t; int c, p; due(seen[i].head, &c, &p);
            off_head[nh++] = c == seen[i].clip ? p - seen[i].frame : 99;
            double at = sound_at(seen[i].t, fps, rate); // the frame whose picture this is, as far as clips of 30 a second tell it
            if (at >= 0 && percent > 0) { int bc, bp; double best = 99; for (int64_t f = lo - 3; f <= hi + 12; f++) { due(f, &bc, &bp); if (bc == seen[i].clip && bp == seen[i].frame && fabs(at - (double)f) < fabs(best)) best = at - (double)f; } off_sound[ns++] = best; } }
        longest = fmax(longest, t1 - prev);
        lost[k] = 100. * (d - s) / d; gaps[k] = longest; all_due += d; all_shown += s; pump(300);
    }
    qsort(lost, (size_t)times, sizeof *lost, by); qsort(starts, (size_t)times, sizeof *starts, by); qsort(gaps, (size_t)times, sizeof *gaps, by); qsort(off_sound, (size_t)ns, sizeof *off_sound, by); qsort(off_head, (size_t)nh, sizeof *off_head, by);
    // A half-speed start must fail even when the eventual pause lands perfectly.
    if (percent == 100 && (all_due < times * fps * 1.5 || all_shown < all_due * .75)) bad++;
    printf("first 2 s, %-4s %5d%%: %4d of %4d pictures shown, lost %5.1f%% (middle %4.1f%%, worst %4.1f%%); starts after %3.0f ms (worst %4.0f); longest gap %3.0f ms (worst %4.0f)", how, percent, all_shown, all_due, 100. * (all_due - all_shown) / all_due, lost[times / 2], lost[times - 1], starts[times / 2], starts[times - 1], gaps[times / 2], gaps[times - 1]);
    if (nh) printf("; picture behind the playhead by %.0f (worst %.0f, best %.0f)", off_head[nh / 2], off_head[nh - 1], off_head[0]);
    if (ns) printf("; sound ahead of it by %.2f frames (5%% %.2f, 95%% %.2f, worst %.2f)", off_sound[ns / 2], off_sound[ns / 20], off_sound[ns * 19 / 20], off_sound[ns - 1]);
    printf("\n");
}

/// Plays and stops at random moments. What the clock says, where a split would fall, where the player rests and what is on the screen
/// have to be the same frame.
static void pauses(int times) {
    static const int speeds[] = { 100, 100, 100, 200, -100, 400, -200 }; int64_t frames = (int64_t)num(get(edit, "frames"), 0);
    int off_player = 0, off_picture = 0, moved = 0, by_one = 0, back = 0, per[7][2] = { 0 };
    for (int k = 0; k < times; k++) {
        int w = rand() % 7, v = speeds[w]; int64_t from = v > 0 ? rand() % (int)(frames * 2 / 3) : frames / 3 + rand() % (int)(frames * 2 / 3);
        ed_go(from); ed.speed = 0; ed_draw(); pump(120 + rand() % 100); ed.speed = v; ed_draw(); pump(150 + rand() % 700 + (rand() % 1000) / 1000.);
        if (!ed.speed) { k--; continue; } // it got to the end
        Shown was = seen[count - 1]; int b = count;
        ed.speed = 0; int64_t split = ed.head; if (rand() % 4 == 0) ed_wake(); ed_draw(); // Space, and S at once; now and then the player says something in between
        pump(400); int64_t player = (int64_t)(crimson_av_pull() & 0xffffffff); int c, p; due(ed.head, &c, &p); Shown s = seen[count - 1];
        bool a = player != ed.head, q = s.clip != c || s.frame != p, m = split != ed.head; off_player += a; off_picture += q; moved += m; per[w][0]++; per[w][1] += q || a;
        if (q) printf("Late at %d%% from %lld: wanted %d/%d, saw %d/%d before pause and %d/%d after 400 ms\n",
                      v, (long long)from, c, p, was.clip, was.frame, s.clip, s.frame);
        if (a && llabs(player - ed.head) == 1) by_one++;
        bool jump = false; for (int i = b; i < count; i++) jump |= seen[i].clip != was.clip || seen[i].frame != was.frame; back += jump;
    }
    printf("%d pauses: the player rests on another frame than the clock says %d times (%d of them by one), the picture is another one %d times, a split at once falls elsewhere %d times; the picture still changed after the pause %d times\n   by speed:", times, off_player, by_one, off_picture, moved, back);
    for (int w = 0; w < 7; w++) printf(" %d%%: %d of %d;", speeds[w], per[w][1], per[w][0]);
    printf("\n"); bad += off_player || off_picture || moved;
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (getenv("SLOW")) sscanf(getenv("SLOW"), "%lf,%lf", &slow, &jitter);
    if (getenv("DRAW")) draw_ms = atof(getenv("DRAW"));
    srand(getenv("SEED") ? (unsigned)atoi(getenv("SEED")) : 1);
    size_t n; char *json = run_text((const char *[]){ "cat", argv[1], NULL }, &n); Doc d;
    if (!json || !doc_read(&d, (uint8_t *)json, n)) return 2;
    edit = d.root; ed.total = (int64_t)num(get(edit, "frames"), 0); fd = (int)crimson_av_open(7);
    double t = now_ms(); crimson_av_load((uint8_t *)json, n); crimson_av_seek(0); int c0 = count;
    while (count == c0 && now_ms() - t < 5000) pump(5);
    printf("first picture after %.0f ms\n", now_ms() - t); pump(1500); rest(0, "open"); // the sound has come in by then
    int64_t frames = (int64_t)num(get(edit, "frames"), 0);
    for (int a = 2; a < argc; a++) {
        char how[16]; int percent, times;
        if (sscanf(argv[a], "first:%15[a-z]:%d:%d", how, &percent, &times) == 3) first(how, percent, times);
        else if (sscanf(argv[a], "pause:%d", &times) == 1) pauses(times);
        else if (!strcmp(argv[a], "seek")) {
            // Move in both directions, including the near misses that used to decode a few seconds through a pipe.
            // The first one is far behind the key frame of a-pq.mp4.
            const int places[] = { 215, 53, 111, 46, 117, 193, 92 };
            for (int i = 0; i < 7; i++) {
                int64_t f = places[i] % frames;
                double t1 = now_ms();
                crimson_av_seek((uint64_t)f);
                rest(f, "seek");
                printf("seek %lld: right picture in %.1f ms, good one in %.1f ms\n", (long long)f, right - t1, fine_ - t1);
            }
        } else if (!strcmp(argv[a], "rest")) {
            double begin = 0; int k = 0; double cost = 0, most = 0;
            for (const J *c = get(edit, "video")->child; c; c = c->next) {
                double len = num(get(c, "len"), 0);
                for (int i = -1; i < 3; i++) { int64_t f = (int64_t)(i < 2 ? begin + i : begin + floor(len / 3)); if (f < 0 || f >= frames) continue;
                    int b = count; double t1 = now_ms(); crimson_av_seek((uint64_t)f); while (count == b && now_ms() - t1 < 3000) pump(2); double ms = now_ms() - t1; cost += ms; if (ms > most) most = ms; k++; pump(320); rest(f, "seek"); }
                begin += len;
            }
            printf("at rest: %d places, first picture after %.0f ms in the middle, %.0f at worst\n", k, cost / k, most);
        } else if (!strcmp(argv[a], "scrub")) {
            for (int way = 1; way > -2; way -= 2) {
                int b = count; double t1 = now_ms(); int64_t f = way > 0 ? 0 : frames - 1; int asked = 0;
                for (; now_ms() - t1 < 4000 && f >= 0 && f < frames; f += way * 3, asked++) { crimson_av_seek((uint64_t)f); pump(16); }
                int got = count - b; double t2 = now_ms(); pump(10); rest(f - way * 3, "scrub"); printf("(a good one %.0f ms after it) ", now_ms() - t2); double behind = 0; int m = 0;
                for (int i = b; i < b + got; i++) if (seen[i].head >= 0) { int clip, pic; due(seen[i].head, &clip, &pic); if (clip == seen[i].clip) { behind += abs(pic - seen[i].frame); m++; } }
                printf("scrubbing %s: %d places asked, %d pictures (%.1f a second), %.1f frames behind\n", way > 0 ? "forwards" : "backwards", asked, got, got / 4., m ? behind / m : -1);
            }
        } else if (!strcmp(argv[a], "end")) {
            ended = 0; crimson_av_seek((uint64_t)(frames > 20 ? frames - 20 : 0)); pump(400); crimson_av_play(100); pump(1500);
            uint64_t v = crimson_av_pull(); bool ok = ended == 1 && !(v >> 32 & 1) && (int64_t)(v & 0xffffffff) == frames - 1; bad += !ok; printf("%s the end: said %d times, plays %d, playhead %d of %lld\n", ok ? "ok " : "BAD", ended, (int)(v >> 32 & 1), (int)(v & 0xffffffff), (long long)frames);
        } else if (!strcmp(argv[a], "jump")) {
            crimson_av_seek(0); pump(300); crimson_av_play(100); pump(700); int64_t to = frames * 2 / 3; crimson_av_seek((uint64_t)to); pump(1000); uint64_t v = crimson_av_pull(); int f = (int)(v & 0xffffffff);
            bool ok = (v >> 32 & 1) && f > to + 5 && f < to + 40; bad += !ok; printf("%s a jump while it plays: goes on from %lld, a second later at %d\n", ok ? "ok " : "BAD", (long long)to, f); crimson_av_play(0); pump(400); rest((int64_t)(crimson_av_pull() & 0xffffffff), "jump");
        } else { int from; double s; if (sscanf(argv[a], "%d:%d:%lf", &from, &percent, &s) == 3) run_at(from, percent, s); }
    }
    int m = atomic_load(&drawn_count) < 400000 ? atomic_load(&drawn_count) : 400000; qsort(drawn_ms, (size_t)m, sizeof *drawn_ms, by);
    printf("%d bad; of %d pictures at rest the slowest came %.0f ms late; a picture took %.1f ms in the middle, %.1f for one of ten; %d pulls\n", bad, waits, slowest, m ? drawn_ms[m / 2] : 0, m ? drawn_ms[m * 9 / 10] : 0, pulls);
    return bad != 0;
}
