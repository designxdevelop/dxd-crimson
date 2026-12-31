// Keep footage in Core Image, in the caller's working space. Only the graphic elements
// themselves are rasterized as sRGB. A preview and a 4K export can share the same instructions.
#import "crimson_motion.h"
#import "crimson_blood.h"
#import <AppKit/AppKit.h>
#import <CoreText/CoreText.h>
#import <ImageIO/ImageIO.h>

#pragma clang diagnostic ignored "-Wdeprecated-declarations" // Core Image Kernel Language for local masks & primary grade

static double limit(double x, double lo, double hi) { return fmin(fmax(x, lo), hi); }
static BOOL numeric(id x) { return [x isKindOfClass:NSNumber.class] && isfinite([x doubleValue]); }
static double num(id x, double fallback) { return numeric(x) ? [x doubleValue] : fallback; }
static double percent(id x, double fallback) { return limit(num(x, fallback), -100000, 100000) / 100; }
static NSDictionary *dict(id x) { return [x isKindOfClass:NSDictionary.class] ? x : nil; }
static NSArray *list(id x) { return [x isKindOfClass:NSArray.class] ? x : nil; }
static NSString *str(id x) { return [x isKindOfClass:NSString.class] ? x : @""; }
static CGRect bounds(CGSize size) { return (CGRect){ CGPointZero, size }; }
static CIImage *empty(CGSize size) { return [CIImage.clearImage imageByCroppingToRect:bounds(size)]; }

// ---- Time ---------------------------------------------------------------------------------

static double ease(NSDictionary *key, double t) {
    NSString *mode = str(key[@"easing"]);
    int32_t code = 0;
    double x1 = 0.25, y1 = 0.1, x2 = 0.25, y2 = 1.0;
    if ([mode isEqual:@"hold"]) code = 1;
    else if ([mode isEqual:@"easeIn"]) code = 2;
    else if ([mode isEqual:@"easeOut"]) code = 3;
    else if ([mode isEqual:@"easeInOut"]) code = 4;
    else if ([mode isEqual:@"spring"]) code = 5;
    else if ([mode isEqual:@"bounce"]) code = 6;
    else if ([mode isEqual:@"bezier"]) {
        NSArray *curve = list(key[@"curve"]);
        if (curve.count == 4) {
            code = 7;
            x1 = num(curve[0], .25);
            y1 = num(curve[1], .1);
            x2 = num(curve[2], .25);
            y2 = num(curve[3], 1);
        }
    }
    return crimson_blood_keyframe_ease(t, code, x1, y1, x2, y2);
}

// Random numbers that come out the same in the editor (the native Motion editor), in every export and on every Mac.
static uint32_t hash(uint32_t seed, uint32_t n) {
    uint32_t h = (seed ^ (n * 0x9e3779b1u)) * 0x85ebca6bu;
    h = (h ^ (h >> 13)) * 0xc2b2ae35u;
    return h ^ (h >> 16);
}
static double chance(uint32_t seed, int64_t n) { return hash(seed, (uint32_t)n) / 2147483647.5 - 1; }  // -1 to 1
static uint32_t seedOf(id x) { return (uint32_t)(int64_t)limit(num(x, 0), -9e15, 9e15); }

/// What a property is when nobody has set it, as in the editor.
static double unset(NSDictionary *spec, NSString *p) {
    static NSDictionary *plain, *sizes;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        plain = @{@"x":@50, @"y":@50, @"scale":@100, @"opacity":@100, @"anchorX":@50, @"anchorY":@50, @"speed":@100,
            @"maskWidth":@100, @"maskHeight":@100, @"maskX":@50, @"maskY":@50, @"contrast":@100, @"saturation":@100,
            @"trim":@100, @"padding":@8, @"reveal":@100, @"fontSize":@6, @"weight":@700, @"activeWord":@-1};
        sizes = @{@"text":@[@60, @16], @"caption":@[@60, @16], @"callout":@[@60, @16], @"shape":@[@25, @20],
            @"image":@[@25, @20], @"video":@[@25, @20], @"cursor":@[@5, @8], @"null":@[@4.5, @8]};
    });
    NSString *type = str(spec[@"type"]);
    if ([p isEqual:@"width"] || [p isEqual:@"height"]) return num(sizes[type][[p isEqual:@"height"]], 100);
    if ([p isEqual:@"radius"] && ([type isEqual:@"caption"] || [type isEqual:@"callout"])) return 10;
    return num(plain[p], 0);
}

static void addWiggle(NSMutableDictionary *d, id wiggle, double ms) {
    NSArray *all = list(wiggle) ?: dict(wiggle) ? @[wiggle] : @[];
    for (NSUInteger n = 0; n < MIN(all.count, 16u); n++) {
        NSDictionary *w = dict(all[n]);
        NSString *p = str(w[@"property"]);
        double speed = limit(num(w[@"perSecond"], 0), 0, 1000);
        if (!p.length || speed <= 0 || !numeric(w[@"amount"])) continue;
        uint32_t seed = seedOf(w[@"seed"]);
        for (NSUInteger i = 0; i < p.length; i++) seed = hash(seed, [p characterAtIndex:i]);
        double t = (ms - num(w[@"offset"], 0)) * speed / 1000, u = t - floor(t);
        int64_t i = (int64_t)limit(floor(t), -9e15, 9e15);
        // A smooth line through one random value per step.
        double a = chance(seed, i - 1), b = chance(seed, i), c = chance(seed, i + 1), e = chance(seed, i + 2);
        double at = b + u / 2 * (c - a + u * (2 * a - 5 * b + 4 * c - e + u * (3 * (b - c) + e - a)));
        d[p] = @(num(d[p], unset(d, p)) + [w[@"amount"] doubleValue] * at);
    }
}

/// After the last key a loop starts over, or runs back and forth. Before the first one it waits.
static NSDictionary *loopedTimes(NSArray *keys, id loop, double ms) {
    if (![loop isKindOfClass:NSString.class] && !dict(loop)) return nil;
    NSMutableDictionary *ends = [NSMutableDictionary dictionary], *times = [NSMutableDictionary dictionary];
    for (id raw in keys) {
        NSDictionary *k = dict(raw);
        NSString *p = str(k[@"property"]);
        if (!p.length || !numeric(k[@"time"]) || !numeric(k[@"value"])) continue;
        double t = [k[@"time"] doubleValue];
        NSArray *old = ends[p];
        ends[p] = @[@(old ? MIN(t, [old[0] doubleValue]) : t), @(old ? MAX(t, [old[1] doubleValue]) : t)];
    }
    for (NSString *p in ends) {
        NSString *mode = str(dict(loop) ? loop[p] : loop);
        double first = [ends[p][0] doubleValue], last = [ends[p][1] doubleValue], span = last - first;
        BOOL cycle = [mode isEqual:@"cycle"];
        if (ms <= last || span <= 0 || (!cycle && ![mode isEqual:@"pingpong"])) continue;
        double phase = fmod(ms - first, cycle ? span : 2 * span);
        times[p] = @(first + (phase > span ? 2 * span - phase : phase));
    }
    return times;
}

static NSDictionary *forAspect(NSDictionary *spec, CGSize canvas) {
    NSDictionary *overrides = dict(spec[@"overrides"]);
    if (!overrides.count) return spec;
    NSDictionary *patch = nil;
    // Preview textures can be rounded by a pixel. Prefer the closest matching ratio.
    double best = 1.1 / MIN(canvas.width, canvas.height);
    for (NSString *ratio in overrides) {
        NSArray *sides = [str(ratio) componentsSeparatedByString:@":"];
        if (sides.count != 2 || [sides[0] doubleValue] <= 0 || [sides[1] doubleValue] <= 0) continue;
        double error = fabs(canvas.height * [sides[0] doubleValue] / (canvas.width * [sides[1] doubleValue]) - 1);
        if (error < best) { best = error; patch = dict(overrides[ratio]); }
    }
    if (!patch) return spec;
    NSMutableDictionary *copy = [spec mutableCopy];
    [copy addEntriesFromDictionary:patch];
    if (!patch[@"keyframes"] && list(spec[@"keyframes"]).count) {
        NSMutableArray *inherited = [NSMutableArray array];
        for (id raw in list(spec[@"keyframes"])) {
            if (!patch[str(dict(raw)[@"property"])]) [inherited addObject:raw];
        }
        copy[@"keyframes"] = inherited;
    }
    return copy;
}

static NSDictionary *atTime(NSDictionary *spec, double ms) {
    NSArray *keys = list(spec[@"keyframes"]);
    NSDictionary *beat = dict(spec[@"beat"]);
    if (!keys.count && !beat && !spec[@"wiggle"]) return spec;
    NSDictionary *times = loopedTimes(keys, spec[@"loop"], ms);
    // Keyframes on different properties can be interleaved or unsorted. At an exact
    // key, use that value (including on a hold). Before and after the track, hold the end.
    NSMutableDictionary *before = [NSMutableDictionary dictionary], *after = [NSMutableDictionary dictionary];
    for (id raw in keys) {
        NSDictionary *k = dict(raw);
        NSString *p = str(k[@"property"]);
        if (!p.length || !numeric(k[@"time"]) || !numeric(k[@"value"])) continue;
        double t = [k[@"time"] doubleValue];
        if (t <= num(times[p], ms)) {
            if (!before[p] || t >= [before[p][@"time"] doubleValue]) before[p] = k;
        } else if (!after[p] || t <= [after[p][@"time"] doubleValue]) after[p] = k;
    }
    NSMutableDictionary *d = [spec mutableCopy];
    for (NSString *p in after) d[p] = after[p][@"value"];
    for (NSString *p in before) {
        NSDictionary *a = before[p], *b = after[p];
        double value = [a[@"value"] doubleValue], t0 = [a[@"time"] doubleValue], now = num(times[p], ms);
        if (b && now > t0) {
            double t = (now - t0) / ([b[@"time"] doubleValue] - t0);
            value += ([b[@"value"] doubleValue] - value) * ease(a, t);
        }
        d[p] = @(value);
    }
    double delta = ms - num(beat[@"offset"], 0), bpm = num(beat[@"bpm"], 0);
    if (bpm > 0 && delta >= 0) {
        NSString *p = str(beat[@"property"]);
        if (!p.length) p = @"scale";
        double base = [p isEqual:@"scale"] || [p isEqual:@"opacity"] ? 100 : 0;
        double phase = fmod(delta * bpm / 60000, 1);
        d[p] = @(num(d[p], base) + num(beat[@"amount"], 8) * exp(-7 * phase));
    }
    addWiggle(d, spec[@"wiggle"], ms);
    return d;
}

// ---- Text animators -----------------------------------------------------------------------

/// Where one letter, word or line stands. Distances and blur are in percent of the type size.
typedef struct { double x, y, scale, rotation, opacity, blur; } Pose;
static const Pose still = { 0, 0, 100, 0, 100, 0 };

/// Whose turn it is: a rank for each of n parts. Returns the highest one.
static int turns(int *rank, int n, NSString *order, uint32_t seed) {
    BOOL center = [order isEqual:@"center"];
    for (int i = 0; i < n; i++) rank[i] = [order isEqual:@"backward"] ? n - 1 - i : center ? abs(2 * i - (n - 1)) / 2 : i;
    if ([order isEqual:@"random"]) {
        typedef struct { uint32_t key; int i; } Draw;
        Draw *drawn = calloc((size_t)n, sizeof(Draw));
        if (!drawn) return n - 1;
        for (int i = 0; i < n; i++) drawn[i] = (Draw){ hash(seed, (uint32_t)i), i };
        qsort_b(drawn, (size_t)n, sizeof(Draw), ^(const void *a, const void *b) {
            const Draw *p = a, *q = b;
            return p->key != q->key ? (p->key < q->key ? -1 : 1) : p->i - q->i;
        });
        for (int place = 0; place < n; place++) rank[drawn[place].i] = place;
        free(drawn);
    }
    return center ? (n - 1) / 2 : n - 1;
}

/// The pose of all n parts. Returns NO when each one is at rest, as in the text without an animator.
static BOOL animate(NSDictionary *animator, int n, double ms, double duration, Pose *out) {
    for (int i = 0; i < n; i++) out[i] = still;
    int *rank = calloc((size_t)MAX(n, 1), sizeof(int));
    if (!rank || n < 1) { free(rank); return NO; }
    NSDictionary *phases[] = { dict(animator[@"in"]), duration > 0 ? dict(animator[@"out"]) : nil };
    double length[2] = {}, gap[2] = {}, span[2] = {};
    for (int k = 0; k < 2; k++) if (phases[k]) {
        length[k] = limit(num(phases[k][@"duration"], 500), 0, 600000);
        gap[k] = limit(num(phases[k][@"stagger"], 40), 0, 600000);
        span[k] = length[k] + gap[k] * turns(rank, n, str(phases[k][@"order"]), 0);
    }
    // A layer too short for both ends plays them faster.
    double pace = duration > 0 ? MAX(1, (span[0] + span[1]) / duration) : 1;
    BOOL moving = NO;
    for (int k = 0; k < 2; k++) if (phases[k]) {
        NSDictionary *phase = phases[k];
        uint32_t seed = seedOf(phase[@"seed"]);
        turns(rank, n, str(phase[@"order"]), seed);
        NSMutableDictionary *curve = [phase mutableCopy];
        if (!curve[@"easing"]) curve[@"easing"] = k ? @"easeIn" : @"easeOut";
        BOOL scatter = num(phase[@"scatter"], 0);
        double x = num(phase[@"x"], 0), y = num(phase[@"y"], 0), rotation = num(phase[@"rotation"], 0);
        double scale = num(phase[@"scale"], 100), fade = num(phase[@"opacity"], 100), blur = num(phase[@"blur"], 0);
        for (int i = 0; i < n; i++) {
            double elapsed = ms * pace - (k ? duration * pace - span[1] : 0) - rank[i] * gap[k];
            double t = length[k] > 0 ? limit(elapsed / length[k], 0, 1) : elapsed >= 0;
            double eased = t <= 0 || t >= 1 ? t : ease(curve, t), away = k ? eased : 1 - eased;
            if (away == 0 && t == (k ? 0 : 1)) continue;
            moving = YES;
            out[i].x += x * away * (scatter ? chance(seed + 1, i) : 1);
            out[i].y += y * away * (scatter ? chance(seed + 2, i) : 1);
            out[i].rotation += rotation * away * (scatter ? chance(seed + 4, i) : 1);
            out[i].scale += (scale - 100) * away;
            // A bounce would flicker. Opacity goes evenly.
            out[i].opacity += (fade - 100) * (k ? t : 1 - t);
            out[i].blur += blur * away;
        }
    }
    for (int i = 0; i < n; i++) {
        out[i].opacity = limit(out[i].opacity, 0, 100);
        out[i].blur = MAX(0, out[i].blur);
        out[i].scale = MAX(0, out[i].scale);
    }
    free(rank);
    return moving;
}

// ---- Artwork ------------------------------------------------------------------------------

// NSCache is thread-safe. Keep immutable artwork only, never a frame of the viewer or an edit
// list. Movement, rotation and effects can all be animated without laying out text again.
static NSCache *artCache(void) {
    static NSCache *cache;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        cache = [NSCache new];
        cache.countLimit = 160;
        cache.totalCostLimit = 96 * 1024 * 1024;
    });
    return cache;
}

static CGColorSpaceRef sRGB(void) {
    static CGColorSpaceRef space;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ space = CGColorSpaceCreateWithName(kCGColorSpaceSRGB); });
    return space;
}

static CGColorRef newColor(id value, NSString *fallback) CF_RETURNS_RETAINED {
    NSString *hex = str(value);
    if ([hex hasPrefix:@"#"]) hex = [hex substringFromIndex:1];
    unsigned long long n = 0;
    NSScanner *scanner = [NSScanner scannerWithString:hex];
    if (![scanner scanHexLongLong:&n] || !scanner.isAtEnd ||
        (hex.length != 3 && hex.length != 4 && hex.length != 6 && hex.length != 8)) {
        n = strtoull(fallback.UTF8String, NULL, 16);  // fallbacks always have eight digits
    } else if (hex.length <= 4) {
        if (hex.length == 3) n = (n << 4) | 15;
        n = ((n & 0xf000) << 12 | (n & 0xf00) << 8 | (n & 0xf0) << 4 | (n & 15)) * 17;
    } else if (hex.length == 6) n = (n << 8) | 255;
    CGFloat rgba[] = { (n >> 24 & 255) / 255., (n >> 16 & 255) / 255., (n >> 8 & 255) / 255., (n & 255) / 255. };
    return CGColorCreate(sRGB(), rgba);
}

static CIImage *solid(CGSize size, id value, NSString *fallback) {
    CGColorRef color = newColor(value, fallback);
    CIColor *c = [CIColor colorWithCGColor:color];
    CGColorRelease(color);
    return [[CIImage imageWithColor:c] imageByCroppingToRect:bounds(size)];
}

static void roundRect(CGContextRef ctx, CGRect rect, CGFloat radius) {
    CGFloat r = limit(radius, 0, MIN(rect.size.width, rect.size.height) * .5);
    CGPathRef path = CGPathCreateWithRoundedRect(rect, r, r, NULL);
    CGContextAddPath(ctx, path);
    CGPathRelease(path);
}

static NSFont *fontFor(NSDictionary *d, CGFloat size) {
    NSString *name = str(d[@"font"]);
    double weight = limit(num(d[@"weight"], 700), 100, 900);
    const CGFloat weights[] = { NSFontWeightUltraLight, NSFontWeightThin, NSFontWeightLight,
        NSFontWeightRegular, NSFontWeightMedium, NSFontWeightSemibold, NSFontWeightBold,
        NSFontWeightHeavy, NSFontWeightBlack };
    CGFloat trait = weights[(int)round(weight / 100) - 1];
    if (name.length) {
        NSFontDescriptor *descriptor = [NSFontDescriptor fontDescriptorWithFontAttributes:@{
            NSFontFamilyAttribute: name, NSFontTraitsAttribute: @{ NSFontWeightTrait: @(trait) }
        }];
        NSFont *family = [NSFont fontWithDescriptor:descriptor size:size];
        if (family && [family.familyName caseInsensitiveCompare:name] == NSOrderedSame) return family;
        NSFont *named = [NSFont fontWithName:name size:size];
        if (named) return named;
    }
    return [NSFont systemFontOfSize:size weight:trait];
}

/// The box behind a text: all of the layer, or with `hug` only as much as the lines need.
static void drawPanel(CGContextRef ctx, CGSize size, NSDictionary *d, CTFrameRef frame, double em) {
    BOOL panel = ![d[@"type"] isEqual:@"text"];
    CGRect box = bounds(size);
    if (num(d[@"hug"], 0)) {
        if (!frame) return;
        NSArray *lines = (__bridge NSArray *)CTFrameGetLines(frame);
        CGRect at = CGPathGetBoundingBox(CTFrameGetPath(frame)), text = CGRectNull;
        for (NSUInteger i = 0; i < lines.count; i++) {
            CTLineRef line = (__bridge CTLineRef)lines[i];
            CGPoint o;
            CGFloat up, down;
            CTFrameGetLineOrigins(frame, CFRangeMake((CFIndex)i, 1), &o);
            double w = CTLineGetTypographicBounds(line, &up, &down, NULL) - CTLineGetTrailingWhitespaceWidth(line);
            text = CGRectUnion(text, CGRectMake(at.origin.x + o.x, at.origin.y + o.y - down, w, up + down));
        }
        if (CGRectIsNull(text)) return;
        box = CGRectIntersection(CGRectInset(text, -em * .5, -em * .22), box);
    }
    double side = MIN(box.size.width, box.size.height);
    if (panel || str(d[@"background"]).length) {
        CGColorRef bg = newColor(d[@"background"], panel ? @"151518e6" : @"00000000");
        CGContextSetFillColorWithColor(ctx, bg);
        CGColorRelease(bg);
        roundRect(ctx, box, side * percent(d[@"radius"], 10));
        CGContextFillPath(ctx);
    }
}

/// Wrap, color and shrink the text to its box. Still and animated text both start here.
static CTFrameRef newTextFrame(CGSize size, NSDictionary *d, double canvasHeight, double *fitted) CF_RETURNS_RETAINED {
    double side = MIN(size.width, size.height);
    NSString *text = str(d[@"text"]);
    if (!text.length || num(d[@"reveal"], 100) <= 0) return NULL;
    double inset = side * limit(percent(d[@"padding"], 8), 0, .49);
    CGRect box = CGRectInset(bounds(size), inset, inset);
    double pointSize = limit(canvasHeight * percent(d[@"fontSize"], 6), 1, 8192);
    NSString *align = str(d[@"align"]);
    CTTextAlignment alignment = [align isEqual:@"left"] ? kCTTextAlignmentLeft :
        [align isEqual:@"right"] ? kCTTextAlignmentRight : kCTTextAlignmentCenter;
    CTParagraphStyleSetting option = { kCTParagraphStyleSpecifierAlignment, sizeof(alignment), &alignment };
    CTParagraphStyleRef style = CTParagraphStyleCreate(&option, 1);
    CGColorRef fg = newColor(d[@"color"], @"ffffffff");
    NSMutableAttributedString *rich = [[NSMutableAttributedString alloc] initWithString:text attributes:@{
        (id)kCTParagraphStyleAttributeName: (__bridge id)style, (id)kCTForegroundColorAttributeName: (__bridge id)fg }];
    CFRelease(style);
    CGColorRelease(fg);
    NSInteger word = floor(limit(num(d[@"activeWord"], -1), -1, text.length) + .5);
    NSRange whole = NSMakeRange(0, text.length);
    if (word >= 0) {
        // WebVTT imports track whitespace-delimited words, including their punctuation.
        static NSRegularExpression *words;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            words = [NSRegularExpression regularExpressionWithPattern:@"\\S+" options:0 error:nil];
        });
        __block NSInteger index = 0;
        [words enumerateMatchesInString:text options:0 range:whole
            usingBlock:^(NSTextCheckingResult *match, NSMatchingFlags flags __unused, BOOL *stop) {
                if (index++ != word) return;
                CGColorRef highlight = newColor(d[@"highlight"], @"ff2e4cff");
                [rich addAttribute:(id)kCTForegroundColorAttributeName value:(__bridge id)highlight range:match.range];
                CGColorRelease(highlight);
                *stop = YES;
            }];
    }
    // Hide complete graphemes, keeping the full string in the layout to avoid rewrapping on reveal.
    double reveal = limit(percent(d[@"reveal"], 100), 0, 1);
    if (reveal < 1) {
        __block NSUInteger visible = 0;
        NSRange target = NSMakeRange(0, (NSUInteger)round(reveal * text.length));
        [text enumerateSubstringsInRange:whole options:NSStringEnumerationByComposedCharacterSequences | NSStringEnumerationSubstringNotRequired
            usingBlock:^(NSString *s __unused, NSRange range, NSRange enclosing __unused, BOOL *stop) {
                if (NSMaxRange(range) > target.length) *stop = YES;
                else visible = NSMaxRange(range);
            }];
        CGColorRef clear = CGColorGetConstantColor(kCGColorClear);
        [rich addAttribute:(id)kCTForegroundColorAttributeName value:(__bridge id)clear range:NSMakeRange(visible, text.length - visible)];
    }
    // Fit to the layer box, preserving the requested size when the text fits at that size.
    CTFramesetterRef setter = NULL;
    CGSize used = CGSizeZero;
    for (int pass = 0; pass < 10; pass++) {
        if (setter) CFRelease(setter);
        [rich addAttribute:(id)kCTFontAttributeName value:fontFor(d, pointSize) range:whole];
        [rich addAttribute:(id)kCTKernAttributeName value:@(pointSize * percent(d[@"tracking"], 0)) range:whole];
        setter = CTFramesetterCreateWithAttributedString((__bridge CFAttributedStringRef)rich);
        used = CTFramesetterSuggestFrameSizeWithConstraints(setter, CFRangeMake(0, 0), NULL,
            CGSizeMake(box.size.width, CGFLOAT_MAX), NULL);
        if ((used.height <= box.size.height && used.width <= box.size.width) || pointSize <= 1) break;
        pointSize = MAX(1, pointSize * limit(sqrt(box.size.height / MAX(used.height, 1)), .1, .94));
    }
    double height = MIN(ceil(used.height) + 1, box.size.height);
    CGRect layout = CGRectMake(box.origin.x, CGRectGetMidY(box) - height / 2, box.size.width, height);
    CGPathRef path = CGPathCreateWithRect(layout, NULL);
    CTFrameRef frame = CTFramesetterCreateFrame(setter, CFRangeMake(0, 0), path, NULL);
    CGPathRelease(path);
    CFRelease(setter);
    if (fitted) *fitted = pointSize;
    return frame;
}

static void drawText(CGContextRef ctx, CGSize size, NSDictionary *d, double canvasHeight) {
    double em = 0;
    CTFrameRef frame = newTextFrame(size, d, canvasHeight, &em);
    drawPanel(ctx, size, d, frame, em);
    if (!frame) return;
    CGContextSetTextMatrix(ctx, CGAffineTransformIdentity);
    CTFrameDraw(frame, ctx);
    CFRelease(frame);
}

/// Number the parts of a text. Spaces belong to none (-1), so that they take no turn.
static int textParts(NSString *text, NSString *by, NSArray *lines, int *part) {
    __block int n = 0;
    for (NSUInteger i = 0; i < text.length; i++) part[i] = -1;
    if ([by isEqual:@"line"]) {
        for (id line in lines) {
            CFRange r = CTLineGetStringRange((__bridge CTLineRef)line);
            for (CFIndex i = r.location; i < r.location + r.length; i++) part[i] = n;
            n++;
        }
        return n;
    }
    BOOL words = [by isEqual:@"word"];
    __block BOOL inside = NO;
    NSCharacterSet *space = NSCharacterSet.whitespaceAndNewlineCharacterSet;
    [text enumerateSubstringsInRange:NSMakeRange(0, text.length) options:NSStringEnumerationByComposedCharacterSequences
        usingBlock:^(NSString *s, NSRange range, NSRange enclosing __unused, BOOL *stop __unused) {
            if (![s stringByTrimmingCharactersInSet:space].length) { inside = NO; return; }
            if (!words || !inside) n++;
            inside = YES;
            for (NSUInteger i = range.location; i < NSMaxRange(range); i++) part[i] = n - 1;
        }];
    return n;
}

// Blur has six strengths, closer together near zero. Letters of one strength are blurred at once.
enum { blurs = 6 };
static int blurLevel(double blur, double most) { return blur > 0 && most > 0 ? (int)limit(round(sqrt(blur / most) * blurs), 0, blurs) : 0; }

/// Draw each glyph where the still text has it, moved with its part. Kerning and wrapping never change.
static void drawParts(CGContextRef ctx, CTFrameRef frame, const int *part, const Pose *poses, double em,
                      double mostBlur, int level, BOOL clip) {
    NSArray *lines = (__bridge NSArray *)CTFrameGetLines(frame);
    CGRect box = CGPathGetBoundingBox(CTFrameGetPath(frame));
    CGPoint *origins = calloc(MAX(lines.count, 1u), sizeof(CGPoint));
    if (!origins) return;
    CTFrameGetLineOrigins(frame, CFRangeMake(0, 0), origins);
    CGContextSetTextMatrix(ctx, CGAffineTransformIdentity);
    for (NSUInteger l = 0; l < lines.count; l++) {
        CTLineRef line = (__bridge CTLineRef)lines[l];
        CGPoint o = CGPointMake(box.origin.x + origins[l].x, box.origin.y + origins[l].y);
        CGContextSaveGState(ctx);
        if (clip) {
            CGFloat up, down;
            CTLineGetTypographicBounds(line, &up, &down, NULL);
            CGContextClipToRect(ctx, CGRectMake(-1e5, o.y - down, 2e5, up + down));
        }
        // Parts turn and grow around their middle: half way along, and half way up a capital.
        NSMutableDictionary<NSNumber *, NSArray *> *reach = [NSMutableDictionary dictionary];
        for (int pass = 0; pass < 2; pass++) for (id raw in (__bridge NSArray *)CTLineGetGlyphRuns(line)) {
            CTRunRef run = (__bridge CTRunRef)raw;
            CFIndex count = CTRunGetGlyphCount(run);
            NSDictionary *look = (__bridge NSDictionary *)CTRunGetAttributes(run);
            CTFontRef font = (__bridge CTFontRef)look[(id)kCTFontAttributeName];
            CGColorRef color = (__bridge CGColorRef)look[(id)kCTForegroundColorAttributeName];
            if (count < 1 || !font || (color && CGColorGetAlpha(color) == 0)) continue;
            size_t all = (size_t)count;
            CGGlyph *glyphs = calloc(all, sizeof(CGGlyph));
            CGPoint *at = calloc(all, sizeof(CGPoint));
            CGSize *wide = calloc(all, sizeof(CGSize));
            CFIndex *from = calloc(all, sizeof(CFIndex));
            if (glyphs && at && wide && from) {
                CTRunGetGlyphs(run, CFRangeMake(0, 0), glyphs);
                CTRunGetPositions(run, CFRangeMake(0, 0), at);
                CTRunGetAdvances(run, CFRangeMake(0, 0), wide);
                CTRunGetStringIndices(run, CFRangeMake(0, 0), from);
                if (pass && color) CGContextSetFillColorWithColor(ctx, color);
                double middle = CTFontGetCapHeight(font) / 2;
                for (CFIndex g = 0; g < count; g++) {
                    int n = part[from[g]];
                    if (n < 0) continue;
                    if (!pass) {
                        NSArray *old = reach[@(n)];
                        double a = at[g].x, b = a + wide[g].width;
                        reach[@(n)] = @[@(old ? MIN(a, [old[0] doubleValue]) : a), @(old ? MAX(b, [old[1] doubleValue]) : b)];
                        continue;
                    }
                    Pose p = poses[n];
                    if (blurLevel(p.blur, mostBlur) != level || p.opacity <= 0 || p.scale <= 0) continue;
                    double x = o.x + ([reach[@(n)][0] doubleValue] + [reach[@(n)][1] doubleValue]) / 2, y = o.y + middle;
                    CGContextSaveGState(ctx);
                    CGContextSetAlpha(ctx, p.opacity / 100);
                    // Whole positions are sharper for letters at rest, and make moving ones tremble.
                    CGContextSetShouldSubpixelQuantizeFonts(ctx, p.x == 0 && p.y == 0 && p.scale == 100 && p.rotation == 0);
                    CGContextTranslateCTM(ctx, x + p.x * em / 100, y - p.y * em / 100);
                    CGContextRotateCTM(ctx, -p.rotation * M_PI / 180);
                    CGContextScaleCTM(ctx, p.scale / 100, p.scale / 100);
                    CTFontDrawGlyphs(font, &glyphs[g], &(CGPoint){ o.x + at[g].x - x, o.y + at[g].y - y }, 1, ctx);
                    CGContextRestoreGState(ctx);
                }
            }
            free(glyphs); free(at); free(wide); free(from);
        }
        CGContextRestoreGState(ctx);
    }
    free(origins);
}

// Polyline progress is measured in distance so unevenly spaced vertices draw at a steady speed.
static void drawPath(CGContextRef ctx, CGRect box, NSArray *raw, double trim, BOOL closed) {
    NSUInteger n = MIN(raw.count, 8192u);
    if (n < 2 || trim <= 0) return;
    CGPoint *points = calloc(n + 1, sizeof(CGPoint));
    if (!points) return;
    double total = 0;
    for (NSUInteger i = 0; i < n; i++) {
        NSArray *pair = list(raw[i]);
        if (pair.count < 2) { free(points); return; }
        points[i] = CGPointMake(box.origin.x + percent(pair[0], 0) * box.size.width,
                                CGRectGetMaxY(box) - percent(pair[1], 0) * box.size.height);
    }
    if (closed) { points[n] = points[0]; n++; }
    for (NSUInteger i = 1; i < n; i++)
        total += hypot(points[i].x - points[i-1].x, points[i].y - points[i-1].y);
    double left = total * trim;
    CGContextMoveToPoint(ctx, points[0].x, points[0].y);
    for (NSUInteger i = 1; i < n && left > 0; i++) {
        double dx = points[i].x - points[i-1].x, dy = points[i].y - points[i-1].y;
        double length = hypot(dx, dy);
        if (length < .0001) continue;
        double f = MIN(left / length, 1);
        CGContextAddLineToPoint(ctx, points[i-1].x + f * dx, points[i-1].y + f * dy);
        left -= length;
    }
    if (closed && trim == 1) CGContextClosePath(ctx);
    free(points);
}

static void drawShape(CGContextRef ctx, CGSize size, NSDictionary *d) {
    NSString *shape = str(d[@"shape"]);
    BOOL cursor = [d[@"type"] isEqual:@"cursor"], arrow = [shape isEqual:@"arrow"];
    BOOL line = [shape isEqual:@"line"] || arrow, path = [shape isEqual:@"path"];
    BOOL open = line || (path && !num(d[@"closed"], 0));
    double trim = limit(percent(d[@"trim"], 100), 0, 1);
    if (trim <= 0) return;
    double side = MIN(size.width, size.height);
    double width = side * limit(percent(d[@"strokeWidth"], open ? 5 : cursor ? 4 : 0), 0, .95);
    CGColorRef fill = newColor(d[@"color"], @"ffffffff");
    CGColorRef edge = newColor(d[@"stroke"], @"161619ff");
    // Filled artwork is revealed across its box. Hollow ellipses and paths trace
    // their perimeter. Open strokes always draw in the order of the supplied points.
    if (!open && trim < 1 && (CGColorGetAlpha(fill) > 0 || (!path && ![shape isEqual:@"ellipse"]))) {
        CGContextClipToRect(ctx, CGRectMake(0, 0, size.width * trim, size.height));
        trim = 1;
    }
    CGContextSetFillColorWithColor(ctx, fill);
    CGContextSetStrokeColorWithColor(ctx, open && !str(d[@"stroke"]).length ? fill : edge);
    CGColorRelease(fill);
    CGColorRelease(edge);
    CGContextSetLineWidth(ctx, width);
    CGContextSetLineJoin(ctx, kCGLineJoinRound);
    CGContextSetLineCap(ctx, kCGLineCapRound);
    CGRect box = CGRectInset(bounds(size), width / 2, width / 2);
    if (cursor) {
        drawPath(ctx, box, @[@[@0,@0],@[@3,@79],@[@25,@61],@[@45,@99],@[@62,@91],@[@43,@55],@[@78,@53]], 1, YES);
    } else if ([shape isEqual:@"ellipse"]) {
        if (trim < 1) {
            CGContextSaveGState(ctx);
            CGContextTranslateCTM(ctx, CGRectGetMidX(box), CGRectGetMidY(box));
            CGContextScaleCTM(ctx, box.size.width / 2, box.size.height / 2);
            CGContextAddArc(ctx, 0, 0, 1, M_PI_2, M_PI_2 - 2 * M_PI * trim, true);
            CGContextRestoreGState(ctx);
            open = YES;
        } else CGContextAddEllipseInRect(ctx, box);
    } else if ([shape isEqual:@"star"]) {
        for (int i = 0; i < 10; i++) {
            double a = i * M_PI / 5, r = i % 2 ? .21 : .5;
            double x = CGRectGetMidX(box) + sin(a) * box.size.width * r;
            double y = CGRectGetMidY(box) + cos(a) * box.size.height * r;
            if (i == 0) CGContextMoveToPoint(ctx, x, y);
            else CGContextAddLineToPoint(ctx, x, y);
        }
        CGContextClosePath(ctx);
    } else if (path) {
        drawPath(ctx, box, list(d[@"points"]), trim, !open);
        if (trim < 1) open = YES;
    } else if (line) {
        double x = box.origin.x + trim * box.size.width, y = CGRectGetMidY(box);
        CGContextMoveToPoint(ctx, box.origin.x, y);
        CGContextAddLineToPoint(ctx, x, y);
        if (arrow && trim > 0) {
            double r = MIN(side * .4, (x - box.origin.x) / 2);
            CGContextMoveToPoint(ctx, x - r, y + r);
            CGContextAddLineToPoint(ctx, x, y);
            CGContextAddLineToPoint(ctx, x - r, y - r);
        }
    } else {
        roundRect(ctx, box, side * percent(d[@"radius"], 0));
    }
    if (open && width == 0) return;
    CGContextDrawPath(ctx, open ? kCGPathStroke : width > 0 ? kCGPathFillStroke : kCGPathFill);
}

/// Draw into a picture of this size, with a margin around it for letters that come from outside.
static CIImage *bitmap(CGSize size, double margin, double quality, void (^draw)(CGContextRef)) {
    // A malformed or extremely large layer must not allocate an unbounded bitmap.
    // Supersample small vector artwork so rotated strokes and title push-ins stay sharp.
    double requested = quality * (size.width * size.height <= 1048576 ? 2 : 1);
    CGSize all = CGSizeMake(size.width + 2 * margin, size.height + 2 * margin);
    double factor = MIN(requested, MIN(8192 / MAX(all.width, all.height), sqrt(16777216 / (all.width * all.height))));
    size_t w = MAX(1, ceil(size.width * factor)), h = MAX(1, ceil(size.height * factor)), edge = (size_t)ceil(margin * factor);
    CGContextRef ctx = CGBitmapContextCreate(NULL, w + 2 * edge, h + 2 * edge, 8, 0, sRGB(), (CGBitmapInfo)kCGImageAlphaPremultipliedLast);
    if (!ctx) return nil;
    CGContextTranslateCTM(ctx, edge, edge);
    CGContextScaleCTM(ctx, w / size.width, h / size.height);
    draw(ctx);
    CGImageRef drawn = CGBitmapContextCreateImage(ctx);
    CGContextRelease(ctx);
    if (!drawn) return nil;
    CIImage *image = [CIImage imageWithCGImage:drawn];
    CGImageRelease(drawn);
    if (edge || w != size.width || h != size.height)
        image = [image imageByApplyingTransform:CGAffineTransformMake(size.width / w, 0, 0, size.height / h,
            -(double)edge * size.width / w, -(double)edge * size.height / h)];
    return image;
}

/// The text while its animator moves it, or nil while it stands still. Drawn anew for each frame.
static CIImage *animatedText(NSDictionary *d, NSDictionary *style, CGSize size, double canvasHeight, double ms) {
    NSDictionary *animator = dict(d[@"animator"]);
    if (!animator) return nil;
    double em = 0;
    CTFrameRef frame = newTextFrame(size, style, canvasHeight, &em);
    if (!frame) return nil;
    NSString *text = style[@"text"];
    int *part = calloc(text.length, sizeof(int));
    int n = part ? textParts(text, str(animator[@"by"]), (__bridge NSArray *)CTFrameGetLines(frame), part) : 0;
    Pose *poses = calloc((size_t)MAX(n, 1), sizeof(Pose));
    CIImage *image = nil;
    if (part && poses && animate(animator, n, ms, num(d[@"duration_ms"], 0), poses)) {
        double most = 0, reach = 0, grow = 1;
        for (NSString *end in @[@"in", @"out"]) most = MAX(most, limit(num(dict(animator[end])[@"blur"], 0), 0, 1000));
        for (int i = 0; i < n; i++) {
            Pose p = poses[i];
            if (p.opacity <= 0) continue;
            reach = MAX(reach, MAX(fabs(p.x), fabs(p.y)));
            grow = MAX(grow, p.scale / 100);
        }
        BOOL lines = ![animator[@"by"] isEqual:@"character"];
        double margin = limit(em * (1 + reach / 100) + (grow - 1) * (lines ? size.width : em), 0, 2 * MAX(size.width, canvasHeight));
        BOOL clip = num(animator[@"clip"], 0);
        image = bitmap(size, margin, 1, ^(CGContextRef ctx) {
            drawPanel(ctx, size, style, frame, em);
            drawParts(ctx, frame, part, poses, em, most, 0, clip);
        });
        for (int level = 1; level <= blurs && image; level++) {
            BOOL used = NO;
            for (int i = 0; i < n; i++) used |= blurLevel(poses[i].blur, most) == level && poses[i].opacity > 0;
            if (!used) continue;
            CIImage *soft = bitmap(size, margin, .5, ^(CGContextRef ctx) { drawParts(ctx, frame, part, poses, em, most, level, clip); });
            double sigma = limit(most * level * level / (blurs * blurs) * em / 100, 0, 300);
            image = [[soft imageByApplyingGaussianBlurWithSigma:sigma] imageByCompositingOverImage:image] ?: image;
        }
    }
    free(poses); free(part);
    CFRelease(frame);
    return image;
}

static CIImage *artwork(NSDictionary *d, CGSize size, double canvasHeight, double ms) {
    NSMutableDictionary *style = [NSMutableDictionary dictionary];
    for (NSString *key in @[@"type", @"shape", @"color", @"stroke", @"strokeWidth", @"radius",
        @"points", @"closed", @"trim", @"background", @"text", @"font", @"fontSize", @"weight",
        @"align", @"padding", @"tracking", @"activeWord", @"highlight", @"reveal", @"hug"]) {
        if (d[key]) style[key] = d[key];
    }
    NSArray *times = list(d[@"wordTimes"]);
    if (times.count && !numeric(d[@"activeWord"])) {
        NSInteger active = -1;
        for (NSUInteger i = 0; i < times.count; i++) if (num(times[i], INFINITY) <= ms) active = i;
        style[@"activeWord"] = @(active);
    }
    BOOL drawn = [d[@"type"] isEqual:@"shape"] || [d[@"type"] isEqual:@"cursor"];
    CIImage *moving = drawn ? nil : animatedText(d, style, size, canvasHeight, ms);
    if (moving) return moving;
    NSArray *key = @[@"art", @(size.width), @(size.height), @(canvasHeight), style];
    CIImage *image = [artCache() objectForKey:key];
    if (image) return image;
    image = bitmap(size, 0, 1, ^(CGContextRef ctx) {
        if (drawn) drawShape(ctx, size, style);
        else drawText(ctx, size, style, canvasHeight);
    });
    double w = size.width * size.height <= 1048576 ? 2 : 1;
    if (image) [artCache() setObject:image forKey:key cost:(NSUInteger)MIN(size.width * size.height * w * w, 16777216) * 4];
    return image;
}

static CIImage *localImage(NSString *path, CGSize size) {
    if (!path.absolutePath) return nil;
    NSDictionary *attrs = [NSFileManager.defaultManager attributesOfItemAtPath:path error:nil];
    if (![attrs.fileType isEqual:NSFileTypeRegular]) return nil;
    BOOL vector = [path.pathExtension.lowercaseString isEqual:@"svg"];
    NSArray *key = @[@"file", path, attrs.fileModificationDate ?: @0, @(attrs.fileSize),
                     @(vector ? size.width : 0), @(vector ? size.height : 0)];
    CIImage *image = [artCache() objectForKey:key];
    if (image) return image;
    NSURL *url = [NSURL fileURLWithPath:path];
    if (vector) {
        NSImage *svg = [[NSImage alloc] initWithContentsOfURL:url];
        if (svg.size.width <= 0 || svg.size.height <= 0) return nil;
        double scale = MIN(4096 / MAX(svg.size.width, svg.size.height),
                           MAX(size.width / svg.size.width, size.height / svg.size.height));
        CGRect proposed = CGRectMake(0, 0, ceil(svg.size.width * scale), ceil(svg.size.height * scale));
        CGImageRef bitmap = [svg CGImageForProposedRect:&proposed context:nil hints:nil];
        if (bitmap) image = [CIImage imageWithCGImage:bitmap];
    } else {
        image = [CIImage imageWithContentsOfURL:url options:@{ kCIImageApplyOrientationProperty:@YES }];
    }
    if (!image || CGRectIsEmpty(image.extent) || CGRectIsInfinite(image.extent)) return nil;
    if (image.extent.size.width * image.extent.size.height <= 24000000)
        [artCache() setObject:image forKey:key cost:image.extent.size.width * image.extent.size.height * 4];
    return image;
}

// ---- Compositing --------------------------------------------------------------------------

static CIImage *opacity(CIImage *image, double value) {
    if (value >= 1) return image;
    return [image imageByApplyingFilter:@"CIColorMatrix" withInputParameters:@{
        @"inputAVector": [CIVector vectorWithX:0 Y:0 Z:0 W:MAX(0, value)] }];
}

static CIImage *cropped(CIImage *image, NSDictionary *d) {
    if (!image) return nil;
    CGRect r = image.extent;
    double left = limit(percent(d[@"cropLeft"], 0), 0, 1), right = limit(percent(d[@"cropRight"], 0), 0, 1);
    double top = limit(percent(d[@"cropTop"], 0), 0, 1), bottom = limit(percent(d[@"cropBottom"], 0), 0, 1);
    if (left + right >= 1 || top + bottom >= 1) return nil;
    if (left + right + top + bottom == 0) return image;
    return [image imageByCroppingToRect:CGRectMake(r.origin.x + left * r.size.width, r.origin.y + bottom * r.size.height,
        (1 - left - right) * r.size.width, (1 - top - bottom) * r.size.height)];
}

/// Where the JSON puts a picture on its canvas. All zero when it is too small to see.
static CGAffineTransform placement(CGRect source, CGSize canvas, NSDictionary *d, NSString *fit) {
    double sx = 1, sy = 1;
    if (fit) {
        sx = canvas.width / source.size.width;
        sy = canvas.height / source.size.height;
        if (![fit isEqual:@"stretch"]) sx = sy = [fit isEqual:@"fit"] ? MIN(sx, sy) : MAX(sx, sy);
    }
    double zoom = limit(percent(d[@"scale"], 100), 0, 100);
    if (zoom < .0001) return (CGAffineTransform){};
    // JSON coordinates run from top to bottom, Core Image from bottom to top.
    CGAffineTransform t = CGAffineTransformMakeTranslation(percent(d[@"x"], 50) * canvas.width,
        (1 - percent(d[@"y"], 50)) * canvas.height);
    t = CGAffineTransformRotate(t, -num(d[@"rotation"], 0) * (M_PI / 180));
    t = CGAffineTransformScale(t, sx * zoom, sy * zoom);
    t = CGAffineTransformTranslate(t, -source.origin.x - percent(d[@"anchorX"], 50) * source.size.width,
        -source.origin.y - (1 - percent(d[@"anchorY"], 50)) * source.size.height);
    return t;
}

static CIImage *moved(CIImage *image, CGAffineTransform t, CGSize canvas) {
    if (t.a == 0 && t.b == 0 && t.c == 0 && t.d == 0) return empty(canvas);
    return [image imageByApplyingTransform:t highQualityDownsample:YES];
}

static CIImage *place(CIImage *image, CGRect source, CGSize canvas, NSDictionary *d, NSString *fit) {
    return moved(image, placement(source, canvas, d, fit), canvas);
}

/// The length of a frame, and whether this is a preview, which looks at fewer moments.
typedef struct { double ms; BOOL draft; } Shutter;

/// Place a picture, and with motion blur on, average it over the time the shutter is open. That time
/// lies around the frame, so blur never moves a picture. What stands still is drawn once.
static CIImage *exposed(NSDictionary *spec, CGRect box, CGSize canvas, double ms, Shutter shutter, BOOL alive,
                        CGAffineTransform (^where)(double), CIImage *(^picture)(double)) {
    double open = num(spec[@"motionBlur"], 0) ? shutter.ms * limit(num(spec[@"shutter"], 180), 0, 720) / 360 : 0;
    int n = 1;
    if (open > 0) {
        // Follow the corners through eight steps, not just both ends: a shake may end where it began.
        double far = 0;
        CGPoint old[4] = {};
        for (int i = 0; i <= 8; i++) {
            CGAffineTransform t = where(ms + open * (i / 8. - .5));
            double step = 0;
            for (int c = 0; c < 4; c++) {
                CGPoint p = CGPointApplyAffineTransform(CGPointMake(c % 2 ? CGRectGetMaxX(box) : box.origin.x,
                    c > 1 ? CGRectGetMaxY(box) : box.origin.y), t);
                if (i) step = MAX(step, hypot(p.x - old[c].x, p.y - old[c].y));
                old[c] = p;
            }
            far += step;
        }
        if (far > .5) n = (int)limit(ceil(far / 2), 2, shutter.draft ? 6 : 32);
        if (alive) n = MAX(n, shutter.draft ? 4 : 12);
    }
    if (n == 1) return moved(picture(ms), where(ms), canvas);
    CIImage *sum = nil;
    for (int i = 0; i < n; i++) {
        double at = ms + open * ((i + .5) / n - .5);
        CIImage *one = moved(picture(at), where(at), canvas);
        // Each moment counts as much as the ones before it together, divided by their number.
        sum = !sum ? one : [sum imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
            kCIInputTargetImageKey:one, kCIInputTimeKey:@(1. / (i + 1)) }];
    }
    return sum;
}

static BOOL hasMaskSpec(NSDictionary *d);
static CIImage *masked(CIImage *image, CIImage *outside, CGRect box, NSDictionary *d);

static NSData *loadCubeLut(NSString *path, NSUInteger *outSize) {
    if (!path.length) return nil;
    NSDictionary *attrs = [NSFileManager.defaultManager attributesOfItemAtPath:path error:nil];
    if (![attrs.fileType isEqual:NSFileTypeRegular]) return nil;
    static NSCache *cache;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ cache = [NSCache new]; cache.countLimit = 16; });
    NSArray *key = @[path, attrs.fileModificationDate ?: @0, @(attrs.fileSize)];
    NSDictionary *hit = [cache objectForKey:key];
    if (hit) {
        if (outSize) *outSize = [hit[@"size"] unsignedIntegerValue];
        return hit[@"data"];
    }
    NSData *raw = [NSData dataWithContentsOfFile:path];
    if (!raw.length) return nil;
    int32_t side = crimson_blood_cube_size((const uint8_t *)raw.bytes, raw.length, 65u);
    if (side < 2 || side > 65) return nil;
    NSUInteger size = (NSUInteger)side;
    NSUInteger count = size * size * size;
    NSMutableData *data = [NSMutableData dataWithLength:count * 4 * sizeof(float)];
    float dom[6] = {0, 0, 0, 1, 1, 1};
    int32_t loaded = crimson_blood_cube_load((const uint8_t *)raw.bytes, raw.length, 65u, 1,
                                             data.mutableBytes, count * 4, dom, 6);
    if (loaded != side) return nil;
    [cache setObject:@{@"size":@(size), @"data":data} forKey:key];
    if (outSize) *outSize = size;
    return data;
}

static CIImage *workingToSRGB(CIImage *img) {
    return [img imageByColorMatchingWorkingSpaceToColorSpace:sRGB()];
}

static CIImage *srgbToWorking(CIImage *img) {
    return [img imageByColorMatchingColorSpaceToWorkingSpace:sRGB()];
}

static CIColor *colorFromHex(NSString *hex) {
    const char *utf8 = hex ? hex.UTF8String : "";
    uint32_t v = crimson_blood_parse_hex((const uint8_t *)utf8, utf8 ? strlen(utf8) : 0, 0x00ff00ffu);
    return [CIColor colorWithRed:((v >> 24) & 0xff) / 255.0
                           green:((v >> 16) & 0xff) / 255.0
                            blue:((v >> 8) & 0xff) / 255.0
                           alpha:(v & 0xff) / 255.0];
}

static CIImage *advancedMask(CIImage *image, CIImage *outside, CGRect box, NSDictionary *m, id mattePic) {
    NSString *type = str(m[@"type"]);
    BOOL invert = num(m[@"invert"], 0) != 0;
    double w = box.size.width, h = box.size.height;
    CIImage *mask = nil;
    if ([type isEqual:@"rect"] || [type isEqual:@"ellipse"]) {
        NSMutableDictionary *flat = [NSMutableDictionary dictionary];
        flat[@"mask"] = type;
        if (m[@"x"]) flat[@"maskX"] = @([m[@"x"] doubleValue] * 100.0);
        if (m[@"y"]) flat[@"maskY"] = @([m[@"y"] doubleValue] * 100.0);
        if (m[@"w"]) flat[@"maskWidth"] = @([m[@"w"] doubleValue] * 100.0);
        if (m[@"h"]) flat[@"maskHeight"] = @([m[@"h"] doubleValue] * 100.0);
        if (m[@"radius"]) flat[@"maskRadius"] = @([m[@"radius"] doubleValue] * 100.0);
        if (m[@"feather"]) flat[@"maskFeather"] = @([m[@"feather"] doubleValue] * 1000.0);
        if (invert) flat[@"maskInvert"] = @YES;
        return masked(image, outside, box, flat);
    }
    if ([type isEqual:@"polygon"]) {
        NSArray *pts = list(m[@"points"]);
        if (pts.count < 3) return image;
        mask = bitmap(box.size, 0, 1, ^(CGContextRef ctx) {
            CGContextSetFillColorWithColor(ctx, CGColorGetConstantColor(kCGColorWhite));
            CGContextBeginPath(ctx);
            for (NSUInteger i = 0; i < pts.count; i++) {
                NSArray *pt = list(pts[i]);
                if (pt.count < 2) continue;
                CGFloat px = [pt[0] doubleValue] * w;
                CGFloat py = (1.0 - [pt[1] doubleValue]) * h;
                if (i == 0) CGContextMoveToPoint(ctx, px, py);
                else CGContextAddLineToPoint(ctx, px, py);
            }
            CGContextClosePath(ctx);
            CGContextFillPath(ctx);
        });
        if (!mask) return image;
        mask = [mask imageByApplyingTransform:CGAffineTransformMakeTranslation(box.origin.x, box.origin.y)];
        double sigma = limit(num(m[@"feather"], 0.0) * h, 0, 200);
        if (sigma > 0.2) mask = [[mask imageByClampingToExtent] imageByApplyingGaussianBlurWithSigma:sigma];
        mask = [mask imageByCroppingToRect:box];
    } else if ([type isEqual:@"linear"]) {
        double angle = num(m[@"angle"], 0.0) * M_PI / 180.0;
        double pos = limit(num(m[@"position"], 0.5), 0, 1);
        double f = limit(num(m[@"feather"], 0.15), 0.005, 0.5) * hypot(w, h);
        double dx = cos(angle), dy = -sin(angle);
        double cx = box.origin.x + pos * w, cy = box.origin.y + (1.0 - pos) * h;
        mask = [[CIFilter filterWithName:@"CILinearGradient" withInputParameters:@{
            @"inputPoint0":[CIVector vectorWithX:cx - dx * f * 0.5 Y:cy - dy * f * 0.5],
            @"inputPoint1":[CIVector vectorWithX:cx + dx * f * 0.5 Y:cy + dy * f * 0.5],
            @"inputColor0":CIColor.whiteColor, @"inputColor1":CIColor.blackColor
        }].outputImage imageByCroppingToRect:box];
    } else if ([type isEqual:@"alpha_file"]) {
        if (![mattePic isKindOfClass:CIImage.class]) return image;
        CIImage *mt = (CIImage *)mattePic;
        double sx = w / MAX(1.0, mt.extent.size.width), sy = h / MAX(1.0, mt.extent.size.height);
        mt = [[mt imageByApplyingTransform:CGAffineTransformTranslate(CGAffineTransformMakeScale(sx, sy), -mt.extent.origin.x, -mt.extent.origin.y)]
              imageByApplyingTransform:CGAffineTransformMakeTranslation(box.origin.x, box.origin.y)];
        double sigma = limit(num(m[@"feather"], 0.0) * h, 0, 100);
        if (sigma > 0.2) mt = [[mt imageByClampingToExtent] imageByApplyingGaussianBlurWithSigma:sigma];
        mask = [mt imageByCroppingToRect:box];
        // Convert grayscale luminance to alpha mask in sRGB space.
        mask = [workingToSRGB(mask) imageByApplyingFilter:@"CIColorMatrix"
            withInputParameters:@{ @"inputAVector":[CIVector vectorWithX:0.2126 Y:0.7152 Z:0.0722 W:0] }];
    } else if ([type isEqual:@"luma"]) {
        double lo = limit(num(m[@"min"], 0.15), 0, 1), hi = limit(num(m[@"max"], 1.0), 0, 1);
        double soft = limit(num(m[@"softness"], 0.08), 0.005, 0.5);
        static CIColorKernel *lumaKernel;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            NSString *src = @"kernel vec4 lumaMask(__sample s, float lo, float hi, float soft, float inv) {"
                "float y = dot(s.rgb, vec3(0.2126, 0.7152, 0.0722));"
                "float a1 = smoothstep(lo - soft, lo + soft, y);"
                "float a2 = 1.0 - smoothstep(hi - soft, hi + soft, y);"
                "float a = clamp(min(a1, a2), 0.0, 1.0);"
                "if (inv > 0.5) a = 1.0 - a;"
                "return vec4(s.rgb * a, s.a * a); }";
            lumaKernel = [CIColorKernel kernelWithString:src];
        });
        if (!lumaKernel) return image;
        CIImage *srgb = workingToSRGB(image);
        CIImage *out = [lumaKernel applyWithExtent:box arguments:@[srgb, @(lo), @(hi), @(soft), @(invert ? 1.0 : 0.0)]];
        return [srgbToWorking(out) imageByCroppingToRect:box];
    } else if ([type isEqual:@"chroma"]) {
        CIColor *key = colorFromHex(str(m[@"color"]));
        double tol = limit(num(m[@"tolerance"], 0.28), 0.02, 0.9);
        double soft = limit(num(m[@"softness"], 0.12), 0.01, 0.5);
        double spill = limit(num(m[@"spill"], 0.6), 0, 1);
        static CIColorKernel *chromaKernel;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            NSString *src = @"kernel vec4 chromaKey(__sample s, vec3 key, float tol, float soft, float spill, float inv) {"
                "vec3 c = s.a > 0.0001 ? s.rgb / s.a : vec3(0.0);"
                "float d = distance(c, key);"
                "float a = smoothstep(tol, tol + soft, d);"
                "if (inv > 0.5) a = 1.0 - a;"
                "if (spill > 0.0 && key.g > max(key.r, key.b)) {"
                "  float lim = 0.5 * (c.r + c.b);"
                "  if (c.g > lim) c.g = mix(c.g, lim, spill);"
                "} else if (spill > 0.0 && key.b > max(key.r, key.g)) {"
                "  float lim = 0.5 * (c.r + c.g);"
                "  if (c.b > lim) c.b = mix(c.b, lim, spill);"
                "}"
                "return vec4(c * a * s.a, s.a * a); }";
            chromaKernel = [CIColorKernel kernelWithString:src];
        });
        if (!chromaKernel) return image;
        CIImage *srgb = workingToSRGB(image);
        CIImage *out = [chromaKernel applyWithExtent:box arguments:@[srgb, [CIVector vectorWithX:key.red Y:key.green Z:key.blue], @(tol), @(soft), @(spill), @(invert ? 1.0 : 0.0)]];
        return [srgbToWorking(out) imageByCroppingToRect:box];
    }
    if (!mask) return image;
    return [[(invert ? outside : image) imageByApplyingFilter:@"CIBlendWithAlphaMask" withInputParameters:@{
        kCIInputMaskImageKey:mask, kCIInputBackgroundImageKey:(invert ? image : outside)
    }] imageByCroppingToRect:box];
}

static CIImage *masked(CIImage *image, CIImage *outside, CGRect box, NSDictionary *d) {
    NSDictionary *mdict = dict(d[@"mask"]);
    if (mdict.count) return advancedMask(image, outside, box, mdict, d[@"_maskPicture"]);
    NSString *kind = str(d[@"mask"]);
    BOOL ellipse = [kind isEqual:@"ellipse"];
    if (!ellipse && ![kind isEqual:@"rect"]) return image;
    BOOL invert = num(d[@"maskInvert"], 0);
    double w = limit(percent(d[@"maskWidth"], 100), 0, 10) * box.size.width;
    double h = limit(percent(d[@"maskHeight"], 100), 0, 10) * box.size.height;
    if (w < .01 || h < .01) return invert ? image : outside;
    double x = box.origin.x + percent(d[@"maskX"], 50) * box.size.width - w / 2;
    double y = box.origin.y + (1 - percent(d[@"maskY"], 50)) * box.size.height - h / 2;
    double mw = ellipse ? MAX(w, h) : w, mh = ellipse ? mw : h;
    double r = ellipse ? mw / 2 : MIN(w, h) * limit(percent(d[@"maskRadius"], 0), 0, .5);
    CIImage *mask = [CIFilter filterWithName:@"CIRoundedRectangleGenerator" withInputParameters:@{
        kCIInputExtentKey:[CIVector vectorWithX:0 Y:0 Z:mw W:mh], kCIInputRadiusKey:@(r), kCIInputColorKey:CIColor.whiteColor
    }].outputImage;
    mask = [mask imageByApplyingTransform:CGAffineTransformMake(w / mw, 0, 0, h / mh, x, y)];
    double sigma = limit(num(d[@"maskFeather"], 0) * box.size.height / 1000, 0, 300);
    if (sigma > 0) mask = [mask imageByApplyingGaussianBlurWithSigma:sigma];
    return [[(invert ? outside : image) imageByApplyingFilter:@"CIBlendWithAlphaMask" withInputParameters:@{
        kCIInputMaskImageKey:mask, kCIInputBackgroundImageKey:(invert ? image : outside)
    }] imageByCroppingToRect:box];
}

// Multiplicative, monochrome film grain keeps the alpha channel and HDR headroom. A fixed
// random field translated at 24 Hz gives repeatable frames when scrubbing or exporting.
static CIImage *filmGrain(CIImage *image, double amount, double ms) {
    static CIImage *field;
    static dispatch_once_t once;
    dispatch_once(&once, ^{
        const int side = 1024;
        NSMutableData *data = [NSMutableData dataWithLength:side * side];
        uint8_t *pixels = data.mutableBytes;
        uint32_t state = 0x6d7137;
        for (int i = 0; i < side * side; i++) {
            state ^= state << 13; state ^= state >> 17; state ^= state << 5;
            pixels[i] = state >> 24;
        }
        field = [CIImage imageWithBitmapData:data bytesPerRow:side size:CGSizeMake(side, side)
                                     format:kCIFormatL8 colorSpace:nil];
    });
    CIImage *noise = [field imageByApplyingFilter:@"CIAffineTile"];
    double tick = floor(ms * .024);
    noise = [noise imageByApplyingTransform:CGAffineTransformMakeTranslation(fmod(tick * 571, 4096), fmod(tick * 631, 4096))];
    CIVector *rgb = [CIVector vectorWithX:amount Y:0 Z:0 W:0];
    double bias = 1 - amount / 2;
    noise = [noise imageByApplyingFilter:@"CIColorMatrix" withInputParameters:@{
        @"inputRVector":rgb, @"inputGVector":rgb, @"inputBVector":rgb,
        @"inputBiasVector":[CIVector vectorWithX:bias Y:bias Z:bias W:1],
        @"inputAVector":[CIVector vectorWithX:0 Y:0 Z:0 W:0] }];
    return [image imageByApplyingFilter:@"CIMultiplyCompositing" withInputParameters:@{
        kCIInputBackgroundImageKey:[noise imageByCroppingToRect:image.extent] }];
}

static CIImage *effects(CIImage *image, NSDictionary *d, double height, BOOL clamp, double ms) {
    CGRect box = image.extent;
    double exposure = limit(num(d[@"exposure"], 0), -10, 10);
    if (exposure) image = [image imageByApplyingFilter:@"CIExposureAdjust" withInputParameters:@{ kCIInputEVKey:@(exposure) }];
    double brightness = limit(percent(d[@"brightness"], 0), -1, 1);
    double saturation = limit(percent(d[@"saturation"], 100), 0, 4);
    double contrast = limit(percent(d[@"contrast"], 100), 0, 4);
    if (brightness != 0 || saturation != 1 || contrast != 1) {
        image = [image imageByApplyingFilter:@"CIColorControls" withInputParameters:@{
            kCIInputBrightnessKey:@(brightness), kCIInputSaturationKey:@(saturation), kCIInputContrastKey:@(contrast)
        }];
    }
    double temp = limit(num(d[@"temperature"], 0), -100, 100) / 100.0;
    double tint = limit(num(d[@"tint"], 0), -100, 100) / 100.0;
    if (fabs(temp) > 0.001 || fabs(tint) > 0.001) {
        double rm = MAX(0.2, 1.0 + temp * 0.35 + tint * 0.08);
        double gm = MAX(0.2, 1.0 - tint * 0.25);
        double bm = MAX(0.2, 1.0 - temp * 0.35 + tint * 0.08);
        image = [image imageByApplyingFilter:@"CIColorMatrix" withInputParameters:@{
            @"inputRVector":[CIVector vectorWithX:rm Y:0 Z:0 W:0],
            @"inputGVector":[CIVector vectorWithX:0 Y:gm Z:0 W:0],
            @"inputBVector":[CIVector vectorWithX:0 Y:0 Z:bm W:0],
            @"inputAVector":[CIVector vectorWithX:0 Y:0 Z:0 W:1],
        }];
    }
    double shadows = limit(num(d[@"shadows"], 0), -100, 100) / 100.0;
    double highlights = limit(num(d[@"highlights"], 0), -100, 100) / 100.0;
    NSArray *lift = list(d[@"lift"]), *gamma = list(d[@"gamma"]), *gain = list(d[@"gain"]);
    BOOL hasCDL = (lift.count == 3 || gamma.count == 3 || gain.count == 3);
    if (fabs(shadows) > 0.001 || fabs(highlights) > 0.001 || hasCDL) {
        double lr = lift.count == 3 ? [lift[0] doubleValue] : 0, lg = lift.count == 3 ? [lift[1] doubleValue] : 0, lb = lift.count == 3 ? [lift[2] doubleValue] : 0;
        double gr = gamma.count == 3 ? MAX(0.2, [gamma[0] doubleValue]) : 1, gg = gamma.count == 3 ? MAX(0.2, [gamma[1] doubleValue]) : 1, gb = gamma.count == 3 ? MAX(0.2, [gamma[2] doubleValue]) : 1;
        double kr = gain.count == 3 ? MAX(0, [gain[0] doubleValue]) : 1, kg = gain.count == 3 ? MAX(0, [gain[1] doubleValue]) : 1, kb = gain.count == 3 ? MAX(0, [gain[2] doubleValue]) : 1;
        static CIColorKernel *gradeKernel;
        static dispatch_once_t once;
        dispatch_once(&once, ^{
            NSString *src = @"kernel vec4 primaryGrade(__sample s, float sh, float hi, vec3 lift, vec3 invGam, vec3 gain) {"
                "vec3 c = s.a > 0.0001 ? max(vec3(0.0), s.rgb / s.a) : vec3(0.0);"
                "c = max(vec3(0.0), c * gain + lift);"
                "c = pow(c, invGam);"
                "float y = dot(c, vec3(0.2126, 0.7152, 0.0722));"
                "float shW = (1.0 - smoothstep(0.0, 0.55, y));"
                "float hiW = smoothstep(0.45, 1.0, y);"
                "c = clamp(c + vec3(sh * 0.25 * shW + hi * 0.25 * hiW), 0.0, 1.0);"
                "return vec4(c * s.a, s.a); }";
            gradeKernel = [CIColorKernel kernelWithString:src];
        });
        if (gradeKernel) {
            CIImage *srgb = workingToSRGB(image);
            CIImage *graded = [gradeKernel applyWithExtent:box arguments:@[srgb, @(shadows), @(highlights),
                [CIVector vectorWithX:lr Y:lg Z:lb], [CIVector vectorWithX:1.0/gr Y:1.0/gg Z:1.0/gb], [CIVector vectorWithX:kr Y:kg Z:kb]]];
            image = [srgbToWorking(graded) imageByCroppingToRect:box];
        }
    }
    NSString *lutPath = str(d[@"lutPath"]);
    if (lutPath.length) {
        NSUInteger lutSize = 0;
        NSData *lutData = loadCubeLut(lutPath, &lutSize);
        if (lutData && lutSize >= 2) {
            double intensity = limit(d[@"lutIntensity"] ? num(d[@"lutIntensity"], 1.0) : 1.0, 0, 1);
            if (intensity > 0.001) {
                CGColorSpaceRef srgb = CGColorSpaceCreateWithName(kCGColorSpaceSRGB);
                CIImage *lutImg = [image imageByApplyingFilter:@"CIColorCubeWithColorSpace" withInputParameters:@{
                    @"inputCubeDimension":@(lutSize), @"inputCubeData":lutData, @"inputColorSpace":(__bridge id)srgb
                }];
                CGColorSpaceRelease(srgb);
                if (intensity >= 0.999) image = lutImg;
                else image = [[image imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
                    kCIInputTargetImageKey:lutImg, kCIInputTimeKey:@(intensity)}] imageByCroppingToRect:box];
            }
        }
    }
    double sigma = limit(num(d[@"blur"], 0) * height / 1000, 0, 300);
    double glow = limit(percent(d[@"glow"], 0), 0, 1);
    if (sigma > 0 || glow > 0) {
        if (clamp) image = [image imageByClampingToExtent];
        if (sigma > 0) image = [image imageByApplyingGaussianBlurWithSigma:sigma];
        if (glow > 0) image = [image imageByApplyingFilter:@"CIBloom" withInputParameters:@{
            kCIInputIntensityKey:@(glow), kCIInputRadiusKey:@(height * .02) }];
        if (clamp) image = [image imageByCroppingToRect:box];
    }
    double vignette = limit(percent(d[@"vignette"], 0), 0, 1);
    if (vignette > 0) image = [image imageByApplyingFilter:@"CIVignette" withInputParameters:@{
        kCIInputIntensityKey:@(vignette * 2), kCIInputRadiusKey:@1 }];
    double grain = limit(percent(d[@"grain"], 0), 0, 1);
    if (grain > 0) image = filmGrain(image, grain * .5, ms);
    return image;
}

static CIImage *over(CIImage *image, CIImage *under, NSDictionary *d) {
    NSString *mode = str(d[@"blend"]);
    if (mode.length) {
        NSString *filter = @{ @"screen":@"CIScreenBlendMode", @"multiply":@"CIMultiplyBlendMode",
            @"overlay":@"CIOverlayBlendMode", @"add":@"CIAdditionCompositing", @"difference":@"CIDifferenceBlendMode" }[mode];
        if (filter) return [image imageByApplyingFilter:filter withInputParameters:@{ kCIInputBackgroundImageKey:under }];
    }
    return [image imageByCompositingOverImage:under];
}

// A camera transforms the composite below it. Both camera and shot share the same crop, mask
// and placement math. Keep their original source extents separate from the filter graph's extent.
static CIImage *frame(CIImage *source, CGSize canvas, NSDictionary *spec, NSDictionary *d, double ms, Shutter shutter,
                      CGAffineTransform (^link)(double)) {
    CIImage *image = cropped(source, d);
    if (!image || CGRectIsEmpty(image.extent) || CGRectIsInfinite(image.extent)) return empty(canvas);
    CGRect box = image.extent;
    image = masked(image, [CIImage.clearImage imageByCroppingToRect:box], box, d);
    CIImage *whole = image;
    image = exposed(spec, box, canvas, ms, shutter, NO, ^(double at) {
        CGAffineTransform t = placement(box, canvas, at == ms ? d : atTime(spec, at), str(d[@"fit"]));
        return link ? CGAffineTransformConcat(t, link(at)) : t;
    }, ^(double at __unused) { return whole; });
    image = effects(image, d, canvas.height, !hasMaskSpec(d) && CGRectContainsRect(image.extent, bounds(canvas)), ms);
    return [opacity(image, percent(d[@"opacity"], 100)) imageByCroppingToRect:bounds(canvas)];
}

// ---- Parents and mattes -------------------------------------------------------------------

/// The parents of a layer, nearest first. A circle counts as no parent.
static NSArray *lineage(NSDictionary *layer, NSDictionary *byId) {
    if (!str(layer[@"parent"]).length) return nil;
    NSMutableSet *seen = [NSMutableSet setWithObject:str(layer[@"id"])];
    NSMutableArray *found = [NSMutableArray array];
    for (NSDictionary *p = byId[str(layer[@"parent"])]; p; p = byId[str(p[@"parent"])]) {
        if ([seen containsObject:p[@"id"]]) return nil;
        [seen addObject:p[@"id"]];
        [found addObject:p];
    }
    return found;
}

/// What the parents of a layer do to it at a time. A parent at rest in the middle changes nothing. Its own
/// anchor, size and opacity stay out of it, and it works while it is hidden or over.
static CGAffineTransform linkOf(NSArray *parents, CGSize canvas, CGSize root, double clock) {
    CGAffineTransform t = CGAffineTransformIdentity;
    for (NSDictionary *layer in parents) {
        NSDictionary *spec = forAspect(layer, root), *d = atTime(spec, clock - num(spec[@"start_ms"], 0));
        NSMutableDictionary *pose = [NSMutableDictionary dictionary];
        for (NSString *p in @[@"x", @"y", @"scale", @"rotation"]) if (d[p]) pose[p] = d[p];
        t = CGAffineTransformConcat(t, placement(bounds(canvas), canvas, pose, nil));
    }
    return t;
}

static BOOL draws(NSDictionary *layer) {
    return [@[@"text", @"caption", @"callout", @"shape", @"image", @"video", @"cursor", @"group"] containsObject:str(layer[@"type"])];
}

/// The layer that cuts out this one, or nil when it names none that can.
static NSDictionary *matteOf(NSDictionary *layer, NSDictionary *byId) {
    NSDictionary *matte = dict(layer[@"matte"]), *other = byId[str(matte[@"layer"])];
    NSString *type = str(layer[@"type"]);
    if (!draws(other) || other == layer || !(draws(layer) || [type isEqual:@"adjustment"] || [type isEqual:@"mask"])) return nil;
    id mode = matte[@"mode"];
    return !mode || mode == NSNull.null || [@[@"alpha", @"alphaInverted", @"luma", @"lumaInverted"] containsObject:mode] ? other : nil;
}

/// Keep a picture where the matte has something, and the outside elsewhere.
static CIImage *matted(CIImage *image, CIImage *outside, CIImage *matte, NSString *mode, CGSize canvas) {
    if ([mode hasPrefix:@"luma"]) {
        // Brightness as the eye has it: half gray lets half through. The working space is linear.
        matte = [[matte imageByCompositingOverImage:[CIImage.blackImage imageByCroppingToRect:bounds(canvas)]]
            imageByApplyingFilter:@"CIColorClamp"];
        matte = [[matte imageByApplyingFilter:@"CILinearToSRGBToneCurve"] imageByApplyingFilter:@"CIColorMatrix"
            withInputParameters:@{ @"inputAVector":[CIVector vectorWithX:.2126 Y:.7152 Z:.0722 W:0] }];
    }
    BOOL invert = [mode hasSuffix:@"Inverted"];
    return [[(invert ? outside : image) imageByApplyingFilter:@"CIBlendWithAlphaMask" withInputParameters:@{
        kCIInputMaskImageKey:matte, kCIInputBackgroundImageKey:(invert ? image : outside)
    }] imageByCroppingToRect:bounds(canvas)];
}

/// Draw layers over a scene, from back to front. With only, draw just that one, as a matte.
static CIImage *stack(CIImage *scene, CGSize canvas, CGSize root, NSArray *layers, double clock, int depth, Shutter shutter,
                      NSDictionary *only) {
    if (depth >= 12) return scene;
    NSMutableDictionary *byId = nil;
    NSMutableSet *cutouts = [NSMutableSet set];
    BOOL linked = NO;
    for (id raw in layers) linked |= dict(raw)[@"parent"] || dict(raw)[@"matte"];
    if (linked) {
        byId = [NSMutableDictionary dictionary];
        for (id raw in layers) if (str(dict(raw)[@"id"]).length) byId[raw[@"id"]] = raw;
        for (id raw in layers) {
            NSDictionary *matte = matteOf(dict(raw), byId);
            if (matte) [cutouts addObject:matte[@"id"]];
        }
    }
    for (id raw in layers) {
        if (only ? raw != only : [cutouts containsObject:str(dict(raw)[@"id"])]) continue;
        @autoreleasepool {
            NSDictionary *spec = forAspect(dict(raw), root);
            double ms = clock - num(spec[@"start_ms"], 0), duration = num(spec[@"duration_ms"], 0);
            if (!spec || (num(spec[@"hidden"], 0) && !only) || ms < 0 || (duration > 0 && ms >= duration)) continue;
            NSArray *parents = lineage(raw, byId);
            CGAffineTransform (^link)(double) = !parents.count ? nil : ^(double at) { return linkOf(parents, canvas, root, clock + at - ms); };
            NSDictionary *matteLayer = matteOf(raw, byId);
            NSString *mode = str(dict(raw[@"matte"])[@"mode"]);
            NSDictionary *d = atTime(spec, ms);
            NSString *type = str(d[@"type"]);
            double alpha = limit(percent(d[@"opacity"], 100), 0, 1);
            if ([type isEqual:@"camera"]) {
                scene = [frame(scene, canvas, spec, d, ms, shutter, link) imageByCompositingOverImage:empty(canvas)];
                continue;
            }
            if (alpha == 0) continue;
            CIImage *matte = matteLayer ? stack(empty(canvas), canvas, root, layers, clock, depth + 1, shutter, matteLayer) : nil;
            if ([type isEqual:@"adjustment"] || [type isEqual:@"mask"]) {
                CIImage *result;
                if ([type isEqual:@"mask"]) result = masked(scene, empty(canvas), bounds(canvas), d);
                else result = masked(effects(scene, d, canvas.height, YES, ms), scene, bounds(canvas), d);
                if (matte) result = matted(result, scene, matte, mode, canvas);
                if (alpha < 1) result = [scene imageByApplyingFilter:@"CIDissolveTransition" withInputParameters:@{
                    kCIInputTargetImageKey:result, kCIInputTimeKey:@(alpha) }];
                scene = [result imageByCroppingToRect:bounds(canvas)];
                continue;
            }
            BOOL group = [type isEqual:@"group"], cursor = [type isEqual:@"cursor"];
            BOOL text = [type isEqual:@"text"] || [type isEqual:@"caption"] || [type isEqual:@"callout"];
            double w = percent(d[@"width"], group ? 100 : text ? 60 : cursor ? 5 : 25) * canvas.width;
            double h = percent(d[@"height"], group ? 100 : text ? 16 : cursor ? 8 : 20) * canvas.height;
            CGSize size = CGSizeMake(MIN(16384, w), MIN(16384, h));
            if (size.width < .1 || size.height < .1) continue;
            CIImage *image;
            if (group) {
                image = stack(empty(size), size, root, list(d[@"layers"]), ms, depth + 1, shutter, nil);
            } else if ([type isEqual:@"image"] || [type isEqual:@"video"]) {
                // Who calls this decodes the films and puts their pictures in (see CrimsonFrames).
                id film = d[@"picture"];
                image = [type isEqual:@"image"] ? localImage(str(d[@"path"]), size) : [film isKindOfClass:CIImage.class] ? film : nil;
                image = cropped(image, d);
                if (!image || CGRectIsEmpty(image.extent)) continue;
                NSString *fit = str(d[@"fit"]);
                image = place(image, image.extent, size, nil, fit.length ? fit : @"fit");
                image = [image imageByCroppingToRect:bounds(size)];
            } else if (text || cursor || [type isEqual:@"shape"]) {
                image = artwork(d, size, canvas.height, ms);
                if (!image) continue;
                double pulse = limit(percent(d[@"pulse"], 0), 0, 1);
                if (cursor && pulse > 0 && pulse < 1) {
                    double r = size.width * (.15 + pulse * .84);
                    CIImage *ring = artwork(@{@"type":@"shape", @"shape":@"ellipse", @"color":@"#00000000",
                        @"stroke":d[@"highlight"] ?: @"#ff2e4c", @"strokeWidth":@6}, CGSizeMake(2 * r, 2 * r), canvas.height, 0);
                    ring = [ring imageByApplyingTransform:CGAffineTransformMakeTranslation(-r, size.height - r)];
                    if (ring) image = [image imageByCompositingOverImage:opacity(ring, 1 - pulse)];
                }
            } else continue;
            image = masked(image, empty(size), bounds(size), d);
            CIImage *now = image;
            BOOL alive = text && dict(d[@"animator"]) && num(spec[@"motionBlur"], 0);
            image = exposed(spec, bounds(size), canvas, ms, shutter, alive, ^(double at) {
                CGAffineTransform t = placement(bounds(size), canvas, at == ms ? d : atTime(spec, at), nil);
                return link ? CGAffineTransformConcat(t, link(at)) : t;
            }, ^(double at) {
                return alive && at != ms ? masked(artwork(d, size, canvas.height, at) ?: now, empty(size), bounds(size), d) : now;
            });
            image = effects(image, d, canvas.height, NO, ms);
            if (matte) image = matted(image, empty(canvas), matte, mode, canvas);
            scene = [over(opacity(image, alpha), scene, d) imageByCroppingToRect:bounds(canvas)];
        }
    }
    return scene;
}

CIImage *CrimsonComposite(CIImage *source, CGSize size, NSDictionary *motion, NSArray *layers,
                          double localMS, double globalMS, BOOL transparent) {
    return CrimsonCompositeFrame(source, size, motion, layers, localMS, globalMS, transparent, 1000. / 30, NO);
}

static BOOL hasMaskSpec(NSDictionary *d) {
    return dict(d[@"mask"]).count > 0 || str(d[@"mask"]).length > 0;
}

static BOOL keepBackgroundMask(NSDictionary *d) {
    NSDictionary *m = dict(d[@"mask"]);
    return m.count > 0 && num(m[@"keepBackground"], 0) != 0;
}

CIImage *CrimsonCompositeFrame(CIImage *source, CGSize size, NSDictionary *motion, NSArray *layers,
                               double localMS, double globalMS, BOOL transparent, double frameMS, BOOL draft) {
    if (!isfinite(size.width) || !isfinite(size.height) || size.width <= 0 || size.height <= 0) return CIImage.emptyImage;
    NSDictionary *spec = forAspect(dict(motion), size), *d = atTime(spec, localMS);
    Shutter shutter = { limit(frameMS, 0, 1000), draft };
    CIImage *back = transparent ? empty(size) : [CIImage.blackImage imageByCroppingToRect:bounds(size)];
    if (!transparent && str(d[@"background"]).length)
        back = [solid(size, d[@"background"], @"000000ff") imageByCompositingOverImage:back];
    NSArray *allLayers = list(layers);
    NSMutableArray *behindLayers = [NSMutableArray array];
    NSMutableArray *frontLayers = [NSMutableArray array];
    for (id raw in allLayers) {
        if (num(dict(raw)[@"behindSubject"], 0) != 0) [behindLayers addObject:raw];
        else [frontLayers addObject:raw];
    }
    CIImage *scene = back;
    if (source && !num(d[@"hidden"], 0)) {
        if (behindLayers.count && keepBackgroundMask(d)) {
            // Sandwich: unmasked background -> behindSubject layers -> masked foreground -> normal layers.
            NSMutableDictionary *bgSpec = [spec mutableCopy];
            [bgSpec removeObjectForKey:@"mask"];
            NSMutableDictionary *bgD = [d mutableCopy];
            [bgD removeObjectForKey:@"mask"];
            scene = [frame(source, size, bgSpec, bgD, localMS, shutter, nil) imageByCompositingOverImage:back];
            scene = stack(scene, size, size, behindLayers, globalMS, 0, shutter, nil);
            CIImage *fg = frame(source, size, spec, d, localMS, shutter, nil);
            scene = [fg imageByCompositingOverImage:scene];
            scene = stack(scene, size, size, frontLayers, globalMS, 0, shutter, nil);
        } else {
            scene = [frame(source, size, spec, d, localMS, shutter, nil) imageByCompositingOverImage:back];
            scene = stack(scene, size, size, allLayers, globalMS, 0, shutter, nil);
        }
    } else {
        scene = stack(scene, size, size, allLayers, globalMS, 0, shutter, nil);
    }
    if (!transparent) scene = [scene imageByCompositingOverImage:back];
    return [scene imageByCroppingToRect:bounds(size)];
}
