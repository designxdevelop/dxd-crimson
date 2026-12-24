// The editor draws its handles with web/motion/model.js, the compositor its pictures with this file.
// Both must get the same numbers. Usage: test_motion_parity <cases from tests/test_motion_parity.js>
#import "../native/crimson_motion.m"

static int wrong = 0, seen = 0;
static void same(double got, double want, NSString *what, NSDictionary *c) {
    seen++;
    if (fabs(got - want) <= 1e-4 * MAX(1, fabs(want))) return;
    if (wrong++ < 5) fprintf(stderr, "%s: the editor has %.6f, the compositor %.6f\n%.600s\n", what.UTF8String, want, got, c.description.UTF8String);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        NSData *data = argc == 2 ? [NSData dataWithContentsOfFile:@(argv[1])] : nil;
        NSDictionary *cases = data ? [NSJSONSerialization JSONObjectWithData:data options:0 error:nil] : nil;
        if (![cases[@"values"] count] || ![cases[@"poses"] count] || ![cases[@"boxes"] count]) { fputs("no cases\n", stderr); return 1; }
        for (NSDictionary *c in cases[@"values"]) {
            NSString *p = c[@"property"];
            same(num(atTime(c[@"spec"], [c[@"time"] doubleValue])[p], unset(c[@"spec"], p)), [c[@"want"] doubleValue], p, c);
        }
        for (NSDictionary *c in cases[@"poses"]) {
            int n = [c[@"n"] intValue];
            Pose *poses = calloc((size_t)n, sizeof(Pose));
            if (!poses) return 1;
            animate(c[@"animator"], n, [c[@"time"] doubleValue], [c[@"duration"] doubleValue], poses);
            for (int i = 0; i < n; i++) {
                const double got[] = { poses[i].x, poses[i].y, poses[i].scale, poses[i].rotation, poses[i].opacity, poses[i].blur };
                for (int k = 0; k < 6; k++) same(got[k], [c[@"want"][i][k] doubleValue], [NSString stringWithFormat:@"part %d, value %d", i, k], c);
            }
            free(poses);
        }
        for (NSDictionary *c in cases[@"boxes"]) {
            CGSize canvas = CGSizeMake([c[@"size"][0] doubleValue], [c[@"size"][1] doubleValue]);
            double clock = [c[@"time"] doubleValue];
            NSMutableDictionary *byId = [NSMutableDictionary dictionary];
            for (NSDictionary *layer in c[@"layers"]) byId[layer[@"id"]] = layer;
            NSDictionary *raw = byId[c[@"id"]], *spec = forAspect(raw, canvas), *d = atTime(spec, clock - num(spec[@"start_ms"], 0));
            CGSize size = CGSizeMake(percent(d[@"width"], unset(d, @"width")) * canvas.width, percent(d[@"height"], unset(d, @"height")) * canvas.height);
            CGAffineTransform t = CGAffineTransformConcat(placement(bounds(size), canvas, d, nil), linkOf(lineage(raw, byId), canvas, canvas, clock));
            const CGPoint corners[] = { {0, size.height}, {size.width, size.height}, {size.width, 0}, {0, 0} };
            for (int i = 0; i < 4; i++) {
                CGPoint p = CGPointApplyAffineTransform(corners[i], t);
                same(p.x, [c[@"want"][2 * i] doubleValue], [c[@"id"] stringByAppendingFormat:@" corner %d x", i], c);
                same(canvas.height - p.y, [c[@"want"][2 * i + 1] doubleValue], [c[@"id"] stringByAppendingFormat:@" corner %d y", i], c);
            }
        }
        if (wrong) { fprintf(stderr, "%d of %d numbers differ\n", wrong, seen); return 1; }
        printf("Editor and compositor agree on %d numbers\n", seen);
    }
}
