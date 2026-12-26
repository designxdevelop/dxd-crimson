// Exercise the production WebKit message bridge using only synthetic project data.
// Run in a WindowServer session. No screen capture, Keychain or paid requests.
#import "../native/crimson_panel.m"
#include <stdio.h>

static NSWindow *parent;
static NSString *root;
static NSString *snapshots;
static NSDictionary *project;
static NSDictionary *catalog;

static void check(BOOL ok, NSString *message) {
    if (!ok) { fprintf(stderr,"FAILED: %s\n",message.UTF8String); exit(1); }
}

static void later(double seconds, dispatch_block_t block) {
    dispatch_after(dispatch_time(DISPATCH_TIME_NOW, (int64_t)(seconds * NSEC_PER_SEC)), dispatch_get_main_queue(), block);
}

static void runPanel(NSString *kind, NSString *script, void (^verify)(NSDictionary *)) {
    NSDictionary *data = @{@"kind":kind, @"project":project, @"selectedId":@"shot", @"currentTakeId":@"first", @"headMS":@600,
                           @"repo_root":root, @"assets":NSTemporaryDirectory(), @"native":@YES,
                           @"timeline":@{@"total_frames":@180, @"total_ms":@6000},
                           @"providers":@[@{@"id":@"zen",@"status":@"ready"}],
                           @"unmade":@1, @"silent":@1, @"cents":@0, @"busy":@NO};
    CrimsonOpenPanel(data, ^(NSDictionary *result) {
        if ([result[@"type"] isEqual:@"models"]) {
            check([result[@"provider"] isEqual:@"zen"], @"Only Zen should refresh automatically");
            CrimsonOpenPanel(@{@"kind":@"catalog", @"catalog":@[catalog]}, ^(NSDictionary *unused) {});
            return;
        }
        check(!result[@"error"], result[@"error"]);
        later(.25, ^{ verify(result); });
    });
    WKWebView *web = activePanel.web;
    check(web != nil, @"Opening sheet");
    web.configuration.preferences.inactiveSchedulingPolicy = WKInactiveSchedulingPolicyNone;
    if ([kind isEqual:@"motion"] || [kind isEqual:@"compare"]) {
        // A locked Mac hides the test window. WebKit then stops scheduling
        // animation frames, including the first compositor request. Drive the
        // same callback on the test clock only while the page is hidden.
        NSString *clock = @"(() => { const frame = window.requestAnimationFrame.bind(window);"
            "window.requestAnimationFrame = fn => document.hidden ? setTimeout(() => fn(performance.now()), 16) : frame(fn); })();";
        WKUserScript *testClock = [[WKUserScript alloc] initWithSource:clock injectionTime:WKUserScriptInjectionTimeAtDocumentStart forMainFrameOnly:YES];
        [web.configuration.userContentController addUserScript:testClock];
    }
    NSString *condition = [kind isEqual:@"motion"] ? @"document.getElementById('preview')?.naturalWidth > 0" :
        @"document.getElementById('project')?.textContent === 'Product walkthrough'";
    if ([kind isEqual:@"compare"]) {
        condition = @"document.querySelectorAll('#images img').length === 2 && !document.querySelector('#useB').disabled";
    }
    if ([kind isEqual:@"providers"]) {
        NSUInteger count = [catalog[@"models"] count];
        for (NSString *key in @[@"images", @"videos", @"voices", @"captions"]) count -= [catalog[key] count];
        condition = [NSString stringWithFormat:
          @"document.getElementById('catalogStatus')?.textContent.includes('Zen') && document.querySelectorAll('#model option[value]:not([value=\"\"])').length === %lu",
          (unsigned long) count];
    }
    NSString *wait = [NSString stringWithFormat:
       @"for(let i=0; i<400; i++) { if (%@) { return true; } await new Promise(r=>setTimeout(r,50)); } return document.body.innerText",condition];
    __block void (^poll)(void);
    poll = ^{
        if (web.loading) { later(.1,poll); return; }
        poll = nil;
        [web callAsyncJavaScript:wait arguments:@{} inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:^(id v, NSError *error) {
            check(!error, error.description);
            check([v isEqual:@YES], [NSString stringWithFormat:@"%@ panel did not initialize (%@)", kind,v]);
            void (^exercise)(void) = ^{
                [web evaluateJavaScript:script completionHandler:^(id value, NSError *err) {
                    if (err && activePanel.web == web) check(NO,err.description);
                }];
            };
            if (!snapshots.length) { exercise(); return; }
            [web takeSnapshotWithConfiguration:nil completionHandler:^(NSImage *image, NSError *e) {
                check(image != nil, e.description);
                NSBitmapImageRep *rep = [NSBitmapImageRep imageRepWithData:image.TIFFRepresentation];
                NSData *png = [rep representationUsingType:NSBitmapImageFileTypePNG properties:@{}];
                NSString *path = [snapshots stringByAppendingPathComponent:[kind stringByAppendingString:@".png"]];
                check([png writeToFile:path atomically:YES], @"Unable to write panel screenshot");
                exercise();
            }];
        }];
    };
    later(.4,poll);
}

static void testReviews(void) {
    runPanel(@"output", @"document.querySelector('.review-note').click()", ^(NSDictionary *m) {
        check([m[@"type"] isEqual:@"reviewAt"] && [m[@"at_ms"] isEqual:@375] && [m[@"project_id"] isEqual:@"test"], @"Review seek");
        puts("PASS export checks · jump to time");
        runPanel(@"compare", @"document.getElementById('beside').click();document.getElementById('useB').click()", ^(NSDictionary *choice) {
            check([choice[@"type"] isEqual:@"chooseTake"] && [choice[@"takeId"] isEqual:@"second"] &&
                  [choice[@"shotId"] isEqual:@"shot"] && [choice[@"project_id"] isEqual:@"test"], @"Compare selection");
            puts("PASS compare · both pictures decoded and take B chosen");
            exit(0);
        });
    });
}

static void testAll(void) {
    runPanel(@"output",
        @"{const $=id=>document.getElementById(id); const set=(id,v)=>{$(id).value=v;$(id).dispatchEvent(new Event('change'))};"
        "set('preset','1'); $('add').click(); set('preset','3'); $('add').click();"
        "$('newPreset').click();$('presetName').value='Vertical';$('store').click();$('apply').click();}",
        ^(NSDictionary *msg) {
        NSArray *versions = msg[@"deliveries"];
        check([msg[@"type"] isEqual:@"export"] && versions.count == 2 && [msg[@"presets"] count] == 1 &&
              [versions[0][@"color"] isEqual:@"pq"] && [versions[0][@"width"] isEqual:@3840] && [versions[1][@"height"] isEqual:@1920], @"Batch");
        puts("PASS export · 4K PQ, vertical batch and preset");
        runPanel(@"canvas", @"document.querySelector('[data-value=\"2160\"]').click(); document.getElementById('swap').click();document.getElementById('apply').click()", ^(NSDictionary *m) {
            check([m[@"type"] isEqual:@"canvas"] && [m[@"width"] isEqual:@2160] && [m[@"height"] isEqual:@3840], @"Sizing");
            puts("PASS canvas · resize and transpose");
            runPanel(@"providers",
                     @"{const $=id=>document.getElementById(id); $('kit').value='kit-1'; $('kit').dispatchEvent(new Event('change')); $('allZen').click(); $('saveKit').click(); $('kitName').value='Demo'; $('storeKit').click(); $('apply').click();}",
                     ^(NSDictionary *m) {
                check([m[@"provider"][@"active"] isEqual:@"zen"] && [m[@"provider"][@"zen_model"] length], @"Providers");
                for (NSString *key in @[@"active",@"director",@"images",@"videos",@"image_video",@"voices"])
                    check([m[@"provider"][key] isEqual:@"zen"], @"Zen kit");
                check([m[@"provider"][@"zen_image_model"] isEqual:@"gemini-nano-banana-3"] && [m[@"kits"] count] == 1, @"Nano Banana and saved preset");
                check([m[@"provider"][@"image_video_model"] isEqual:@"seedance-2.5"] && [m[@"provider"][@"zen_video_model"] isEqual:@"gemini-omni-1.2-flash"], @"Video task routing");
                puts("PASS providers · all Zen, separate video models, saved kit");
                runPanel(@"motion", @"document.querySelector('[data-op=cancel]').click()", ^(NSDictionary *m) {
                    check([m[@"type"] isEqual:@"cancel"], @"Motion");
                    puts("PASS motion · composited preview and discard");
                    testReviews();
                });
            });
        });
    });
}

static void testCopies(void) {
    NSFileManager *manager = NSFileManager.defaultManager;
    NSURL *tmp = [[manager temporaryDirectory] URLByAppendingPathComponent:NSUUID.UUID.UUIDString isDirectory:YES];
    NSURL *assets = [tmp URLByAppendingPathComponent:@"assets"];
    NSURL *out = [tmp URLByAppendingPathComponent:@"exports"];
    NSURL *seq = [out URLByAppendingPathComponent:@"sequence"];
    NSURL *file = [seq URLByAppendingPathComponent:@"frame-0000001.png"];
    NSURL *master = [out URLByAppendingPathComponent:@"sample.mp4"];
    NSURL *srt = [out URLByAppendingPathComponent:@"sample.srt"];
    NSURL *other = [assets URLByAppendingPathComponent:@"outside.mov"];
    NSURL *link = [out URLByAppendingPathComponent:@"link.mp4"];
    check([manager createDirectoryAtURL:seq withIntermediateDirectories:YES attributes:nil error:nil], @"Test export folder");
    check([manager createDirectoryAtURL:assets withIntermediateDirectories:YES attributes:nil error:nil], @"Test assets folder");
    for (NSURL *url in @[file, master, srt, other]) check([@"test" writeToURL:url atomically:YES encoding:NSUTF8StringEncoding error:nil], @"Fixture");
    check([manager createSymbolicLinkAtURL:link withDestinationURL:other error:nil], @"Fixture link");
    NSDictionary *payload = @{@"assets":assets.path, @"project":@{@"exports":@{@"files":@[master.path,file.path,other.path,link.path],@"subtitles":srt.path}}};
    NSArray *files = deliveryFiles(payload);
    check(files.count == 3, @"Only current project's own export, frames and subtitle are eligible");
    check(!copyDeliveries(files, seq), @"Cannot copy a sequence inside itself");
    check([[manager contentsOfDirectoryAtPath:seq.path error:nil] count] == 1, @"No copy artefacts in original");
    NSURL *a = copyDeliveries(files, tmp);
    NSURL *b = copyDeliveries(files, tmp);
    check(a && b && ![a isEqual:b], @"A second copy cannot overwrite the first");
    check([manager fileExistsAtPath:[a URLByAppendingPathComponent:@"sequence/frame-0000001.png"].path], @"Copied sequence");
    check([manager fileExistsAtPath:[a URLByAppendingPathComponent:@"sample.srt"].path], @"Copied SRT");
    check(![manager fileExistsAtPath:[a URLByAppendingPathComponent:@"link.mp4"].path], @"Ignored outside link");
    [manager removeItemAtURL:tmp error:nil];
    puts("PASS copy · isolated batch, subtitles and sequence");
}

int main(int argc, char **argv) {
    @autoreleasepool {
        testCopies();
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        root = NSFileManager.defaultManager.currentDirectoryPath;
        if (argc > 1) snapshots = [NSString stringWithUTF8String:argv[1]];
        // Optional pre-filtered model IDs only, never API keys or live requests.
        NSString *path = NSProcessInfo.processInfo.environment[@"CRIMSON_TEST_CATALOG"];
        if (path) {
            catalog = [NSJSONSerialization JSONObjectWithData:[NSData dataWithContentsOfFile:path] options:0 error:nil];
            check([catalog[@"id"] isEqual:@"zen"] && [catalog[@"models"] count] > 2, @"Test catalog");
        } else {
            catalog = @{@"id":@"zen", @"models":@[@"gemini-4-neon", @"claude-sonnet-5-6", @"gpt-5.4-mini",
                            @"extra-text-model", @"gemini-nano-banana-3", @"gemini-omni-1.2-flash", @"seedance-2.5",
                            @"gemini-3.8-flash-tts", @"whisper-large-v3-turbo"],
                        @"images":@[@"gemini-nano-banana-3"], @"videos":@[@"gemini-omni-1.2-flash", @"seedance-2.5"],
                        @"voices":@[@"gemini-3.8-flash-tts"], @"captions":@[@"whisper-large-v3-turbo"]};
        }
        NSArray *takes = @[
            @{@"id":@"first", @"duration_ms":@1000, @"video_path":NSProcessInfo.processInfo.environment[@"CRIMSON_TEST_TAKE_A"] ?: [root stringByAppendingPathComponent:@"web/looks/world.png"]},
            @{@"id":@"second", @"duration_ms":@1000, @"video_path":NSProcessInfo.processInfo.environment[@"CRIMSON_TEST_TAKE_B"] ?: [root stringByAppendingPathComponent:@"web/looks/product_turntable.png"]}
        ];
        project = @{@"id":@"test", @"name":@"Product walkthrough",
                    @"format":@{@"width":@1920,@"height":@1080,@"fps":@30},
                    @"provider":@{@"active":@"zen",@"zen_model":@"gemini-4-neon"},
                    @"shots":@[@{@"id":@"shot", @"name":@"Intro", @"duration_ms":@1000,@"kind":@"bloodshot_3d", @"takes":takes,
                                 @"video_path":takes[0][@"video_path"]}],
                    @"exports":@{@"reviews":@[@{@"name":@"Product.mp4", @"summary":@"1 moment to check.", @"has_audio":@NO,
                                   @"notes":@[@{@"kind":@"freeze", @"text":@"Little movement. Check for a frozen picture.", @"at_ms":@375, @"end_ms":@900}]}]},
                    @"layers":@[@{@"id":@"title",@"type":@"text",@"text":@"Meet Crimson.", @"x":@50,@"y":@50,@"duration_ms":@4000}]};
        parent = [[NSWindow alloc] initWithContentRect:NSMakeRect(0,0,1040,750) styleMask:NSWindowStyleMaskTitled
                                             backing:NSBackingStoreBuffered defer:NO];
        parent.title = @"Crimson panel tests";
        [parent center];
        [parent makeKeyAndOrderFront:nil];
        later(.2,^{ testAll(); });
        later(35,^{ check(NO,@"Panel test timed out"); });
        [NSApp run];
    }
    return 1;
}
