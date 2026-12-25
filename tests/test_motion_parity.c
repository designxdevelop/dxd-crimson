// The same editor fixtures and tolerance as test_motion_parity.m, using the portable compositor.
#include "../native/port/motion.c"

static int wrong, seen;
static void same(double got, const J *want, const char *what) {
    double expected = num(want, NAN);
    seen++;
    if (fabs(got - expected) <= 1e-4 * fmax(1, fabs(expected))) return;
    if (wrong++ < 5) fprintf(stderr, "%s at check %d: editor %.6f, compositor %.6f\n", what, seen, expected, got);
}

int main(void) {
    Buf data = { 0 };
    uint8_t chunk[65536];
    size_t n;
    while ((n = fread(chunk, 1, sizeof chunk, stdin))) put(&data, chunk, n);
    Doc doc;
    if (!doc_read(&doc, (uint8_t *)data.p, data.n)) return 1;
    free(data.p);
    const J *values = get(doc.root, "values"), *poses = get(doc.root, "poses"), *boxes = get(doc.root, "boxes");
    if (!values || !values->count || !poses || !poses->count || !boxes || !boxes->count) return 1;
    for (const J *c = values->child; c; c = c->next) {
        Spec d = { get(c, "spec"), NULL, num(get(c, "time"), 0) };
        const char *key = str(get(c, "property"));
        same(val(&d, key, unset(&d, key)), get(c, "want"), key);
    }
    for (const J *c = poses->child; c; c = c->next) {
        int count = (int)num(get(c, "n"), 0);
        Pose *parts = zalloc((size_t)count * sizeof *parts);
        animate(get(c, "animator"), count, num(get(c, "time"), 0), num(get(c, "duration"), 0), parts);
        const J *row = get(c, "want")->child;
        for (int i = 0; i < count; i++, row = row->next) {
            Pose p = parts[i];
            const double got[] = { p.x, p.y, p.scale, p.rotation, p.opacity, p.blur };
            const J *v = row->child;
            for (int k = 0; k < 6; k++, v = v->next) same(got[k], v, "text animation");
        }
        free(parts);
    }
    for (const J *c = boxes->child; c; c = c->next) {
        const J *size = get(c, "size")->child;
        double w = num(size, 0), h = num(size->next, 0);
        Scene s = { .layers = get(c, "layers"), .clock = num(get(c, "time"), 0), .w = w, .h = h, .root_w = w, .root_h = h };
        const char *id = str(get(c, "id"));
        Spec d;
        if (!active(&s, named_layer(&s, id), &d)) return 1;
        Box b = { 0, 0, w * pct(&d, "width", unset(&d, "width")), h * pct(&d, "height", unset(&d, "height")) };
        Affine t = linked(&s, &d, place(b, w, h, &d, NULL, false));
        const J *v = get(c, "want")->child;
        for (int i = 0; i < 4; i++, v = v->next->next) {
            Point p = move(t, i == 1 || i == 2 ? b.w : 0, i >= 2 ? b.h : 0);
            same(p.x, v, id);
            same(p.y, v->next, id);
        }
    }
    doc_free(&doc);
    if (wrong) { fprintf(stderr, "%d of %d numbers differ\n", wrong, seen); return 1; }
    printf("Editor and compositor agree on %d numbers\n", seen);
    return 0;
}
