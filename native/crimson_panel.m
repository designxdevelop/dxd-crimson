#import "crimson_panel.h"
#import "crimson_render.h"
#import <AppKit/AppKit.h>
#import <WebKit/WebKit.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>

// The main window has a custom menu. Supply standard text shortcuts in system fields and WebKit.
static BOOL textShortcut(NSEvent *event) {
    if ((event.modifierFlags & NSEventModifierFlagDeviceIndependentFlagsMask) != NSEventModifierFlagCommand) return NO;
    NSString *name = @{@"a":@"selectAll:",@"c":@"copy:",@"v":@"paste:",@"x":@"cut:"}[event.charactersIgnoringModifiers.lowercaseString];
    return name && [NSApp sendAction:NSSelectorFromString(name) to:nil from:nil];
}
@interface CrimsonSecret : NSSecureTextField @end
@implementation CrimsonSecret
- (BOOL)performKeyEquivalent:(NSEvent *)e { return textShortcut(e) || [super performKeyEquivalent:e]; }
@end
@interface CrimsonWeb : WKWebView @end
@implementation CrimsonWeb
- (BOOL)performKeyEquivalent:(NSEvent *)e { return textShortcut(e) || [super performKeyEquivalent:e]; }
@end

// Never return keys to a web view, a project file, logs or the clipboard. The only consumer
// of this synchronous reply is the native credential store. 1 means forget, 0 means cancel.
uint64_t crimson_av_key(const uint8_t *json, size_t len, uint8_t *out, size_t cap) {
    @autoreleasepool {
        NSDictionary *info = [NSJSONSerialization JSONObjectWithData:[NSData dataWithBytes:json length:len] options:0 error:nil];
        NSAlert *alert = [NSAlert new];
        alert.messageText = [info[@"name"] stringByAppendingString:@" API key"];
        alert.informativeText = @"Saved in your Mac’s Keychain. An environment variable takes precedence over a saved key.";
        CrimsonSecret *field = [[CrimsonSecret alloc] initWithFrame:NSMakeRect(0,0,350,26)];
        field.placeholderString = @"Paste a new key";
        field.bezelStyle = NSTextFieldRoundedBezel;
        alert.accessoryView = field;
        [alert addButtonWithTitle:@"Save"];
        [alert addButtonWithTitle:@"Cancel"];
        if ([info[@"ready"] boolValue]) [alert addButtonWithTitle:@"Forget saved key"];
        alert.window.initialFirstResponder = field;
        NSModalResponse action = alert.runModal;
        if (action == NSAlertThirdButtonReturn) return 1;
        if (action != NSAlertFirstButtonReturn) return 0;
        NSString *secret = [field.stringValue stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
        field.stringValue = @"";
        NSData *data = [secret dataUsingEncoding:NSUTF8StringEncoding];
        if (data.length < 2 || data.length > cap || [secret rangeOfCharacterFromSet:NSCharacterSet.controlCharacterSet].location != NSNotFound)
            return cap + 1;
        memcpy(out,data.bytes,data.length);
        return data.length;
    }
}

@interface CrimsonPanel : NSObject <WKScriptMessageHandler, WKNavigationDelegate, WKUIDelegate, NSWindowDelegate>
@property(nonatomic) NSWindow *window;
@property(nonatomic) CrimsonWeb *web;
@property(nonatomic) NSURL *page;
@property(nonatomic) NSString *channel;
@property(nonatomic) NSDictionary *payload;
@property(nonatomic,copy) void (^finish)(NSDictionary *);
@property(nonatomic) CrimsonFrames *frames;
@property(nonatomic) CrimsonFrames *otherFrames;
@property(nonatomic) dispatch_queue_t queue;
@end

static CrimsonPanel *activePanel;

// Compare the rendered takes before layers and effects. Only the active take
// has the latest trim on the timeline, the other takes keep their own in points.
static NSDictionary *comparisonTake(NSDictionary *payload, NSDictionary *request) {
    NSString *takeId = request[@"takeId"];
    if (![takeId isKindOfClass:NSString.class] || !takeId.length || ![payload[@"selectedId"] length] ||
        ![request[@"shotId"] isEqual:payload[@"selectedId"]]) return nil;
    for (NSDictionary *shot in payload[@"project"][@"shots"]) {
        if (![shot[@"id"] isEqual:payload[@"selectedId"]]) continue;
        for (NSDictionary *take in shot[@"takes"]) {
            if (![take[@"id"] isEqual:takeId]) continue;
            NSDictionary *source = [takeId isEqual:payload[@"currentTakeId"]] ? shot : take;
            return [source[@"video_path"] length] ? source : nil;
        }
    }
    return nil;
}

// Never accept paths from the web view. A manifest can be shared by another
// editor, so only copy regular deliveries under this project's own exports.
static NSArray<NSURL *> *deliveryFiles(NSDictionary *payload) {
    NSString *assets = payload[@"assets"];
    if (!assets.length) return @[];
    NSURL *project = [NSURL fileURLWithPath:assets.stringByDeletingLastPathComponent isDirectory:YES].URLByResolvingSymlinksInPath;
    NSURL *root = [project URLByAppendingPathComponent:@"exports" isDirectory:YES];
    if (![root.URLByResolvingSymlinksInPath.path isEqual:root.path]) return @[];
    NSDictionary *ex = payload[@"project"][@"exports"];
    NSMutableOrderedSet<NSURL *> *items = [NSMutableOrderedSet orderedSet];
    NSArray *batch = [ex[@"files"] count] ? ex[@"files"] : @[ex[@"master_mp4"] ?: @""];
    for (NSString *path in [batch arrayByAddingObjectsFromArray:@[ex[@"subtitles"] ?: @"", ex[@"fcpxml_path"] ?: @"", ex[@"edl_path"] ?: @""]]) {
        if (!path.length) continue;
        NSURL *file = [NSURL fileURLWithPath:path].URLByStandardizingPath;
        if ([file.pathExtension.lowercaseString isEqualToString:@"png"] && [file.lastPathComponent hasPrefix:@"frame-"])
            file = file.URLByDeletingLastPathComponent;
        if (![file.URLByDeletingLastPathComponent.URLByResolvingSymlinksInPath.path isEqual:root.path]) continue;
        NSNumber *isLink = nil, *regular = nil, *directory = nil;
        if (![file getResourceValue:&isLink forKey:NSURLIsSymbolicLinkKey error:nil] || isLink.boolValue) continue;
        [file getResourceValue:&regular forKey:NSURLIsRegularFileKey error:nil];
        [file getResourceValue:&directory forKey:NSURLIsDirectoryKey error:nil];
        if (regular.boolValue && [@[@"mp4",@"mov",@"srt",@"fcpxml",@"edl"] containsObject:file.pathExtension.lowercaseString]) {
            [items addObject:file];
        } else if (directory.boolValue) {
            // Only copy a real PNG sequence. A package could contain other files here.
            NSArray *frames = [NSFileManager.defaultManager contentsOfDirectoryAtURL:file
                includingPropertiesForKeys:@[NSURLIsRegularFileKey,NSURLIsSymbolicLinkKey] options:0 error:nil];
            BOOL sequence = frames.count > 0;
            for (NSURL *frame in frames) {
                if (![frame.lastPathComponent hasPrefix:@"frame-"] || ![frame.pathExtension isEqual:@"png"] ||
                    ![frame getResourceValue:&regular forKey:NSURLIsRegularFileKey error:nil] || !regular.boolValue ||
                    ![frame getResourceValue:&isLink forKey:NSURLIsSymbolicLinkKey error:nil] || isLink.boolValue) {
                    sequence = NO;
                    break;
                }
            }
            if (sequence) [items addObject:file];
        }
    }
    return items.array;
}

static NSURL *copyDeliveries(NSArray<NSURL *> *files, NSURL *parent) {
    if (!files.count || !parent.isFileURL) return nil;
    NSFileManager *fm = NSFileManager.defaultManager;
    // Finder can select a sequence itself (or an alias to it) as the destination.
    // Never create the output folder within the directory we are about to copy.
    NSURL *resolvedParent = parent.URLByResolvingSymlinksInPath;
    for (NSURL *file in files) {
        NSNumber *isDirectory = nil;
        if (![file getResourceValue:&isDirectory forKey:NSURLIsDirectoryKey error:nil]) return nil;
        if (!isDirectory.boolValue) continue;
        NSURLRelationship relationship;
        if (![fm getRelationship:&relationship ofDirectoryAtURL:file.URLByResolvingSymlinksInPath
                     toItemAtURL:resolvedParent error:nil] || relationship != NSURLRelationshipOther) return nil;
    }
    NSURL *folder = nil;
    for (NSInteger i = 1; i < 10000; i++) {
        NSString *name = i == 1 ? @"Crimson Export" : [NSString stringWithFormat:@"Crimson Export %ld",(long)i];
        NSURL *dest = [parent URLByAppendingPathComponent:name isDirectory:YES];
        NSError *error = nil;
        if ([fm createDirectoryAtURL:dest withIntermediateDirectories:NO attributes:nil error:&error]) { folder = dest; break; }
        if (![error.domain isEqual:NSCocoaErrorDomain] || error.code != NSFileWriteFileExistsError) return nil;
    }
    if (!folder) return nil;
    for (NSURL *file in files) {
        NSURL *dest = [folder URLByAppendingPathComponent:file.lastPathComponent];
        if (![fm copyItemAtURL:file toURL:dest error:nil]) return nil;
    }
    return folder;
}

@implementation CrimsonPanel
- (void)copyExports {
    NSOpenPanel *panel = NSOpenPanel.openPanel;
    panel.canChooseFiles = NO;
    panel.canChooseDirectories = YES;
    panel.canCreateDirectories = YES;
    panel.allowsMultipleSelection = NO;
    panel.prompt = @"Copy Here";
    panel.message = @"Save the last export and available subtitle and timeline files in a new folder.";
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse response) {
        NSURL *dir = response == NSModalResponseOK ? panel.URL : nil;
        dispatch_async(self.queue, ^{
            @autoreleasepool {
                NSURL *folder = dir ? copyDeliveries(deliveryFiles(self.payload), dir) : nil;
                dispatch_async(dispatch_get_main_queue(), ^{
                    if (folder) [NSWorkspace.sharedWorkspace activateFileViewerSelectingURLs:@[folder]];
                    if (!self.finish) return;
                    [self.web callAsyncJavaScript:@"window.CrimsonOutput.onCopy(message, error)"
                        arguments:@{@"message":folder ? @"Copied exports to a new folder." : @"",
                                    @"error":dir && !folder ? @"Could not copy all files. Check the original export and folder permissions." : @""}
                        inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:nil];
                });
            }
        });
    }];
}

- (void)end:(NSDictionary *)result {
    if (!self.finish) return;
    void (^finish)(NSDictionary *) = self.finish;
    self.finish = nil;
    [self.web.configuration.userContentController removeScriptMessageHandlerForName:self.channel];
    self.web.navigationDelegate = nil;
    self.web.UIDelegate = nil;
    [self.web stopLoading];
    [self.window.sheetParent endSheet:self.window];
    [self.window orderOut:nil];
    finish(result);
    activePanel = nil;
}

- (void)send:(NSDictionary *)data open:(BOOL)open {
    if (!self.finish) return;
    NSString *api = [self.channel isEqual:@"motion"] ? @"CrimsonMotion" : [self.channel isEqual:@"compare"] ? @"CrimsonCompare" : @"CrimsonOutput";
    NSString *js = [NSString stringWithFormat:@"window.%@.%@(data)", api, open ? @"open" : @"receive"];
    [self.web callAsyncJavaScript:js arguments:@{@"data":data} inFrame:nil inContentWorld:WKContentWorld.pageWorld
        completionHandler:^(id value, NSError *err) {
            if (err && open) [self end:@{@"type":@"error",@"error":@"The editor could not open its project."}];
        }];
}

- (void)webView:(WKWebView *)web decidePolicyForNavigationAction:(WKNavigationAction *)action decisionHandler:(void (^)(WKNavigationActionPolicy))handler {
    BOOL local = action.targetFrame.mainFrame && [action.request.URL.URLByStandardizingPath isEqual:self.page.URLByStandardizingPath];
    handler(local ? WKNavigationActionPolicyAllow : WKNavigationActionPolicyCancel);
}
- (void)webView:(WKWebView *)web didFailNavigation:(WKNavigation *)nav withError:(NSError *)error {
    [self end:@{@"type":@"error",@"error":error.localizedDescription}];
}
- (void)webView:(WKWebView *)web didFailProvisionalNavigation:(WKNavigation *)nav withError:(NSError *)error {
    [self end:@{@"type":@"error",@"error":error.localizedDescription}];
}
- (void)webViewWebContentProcessDidTerminate:(WKWebView *)web {
    [self end:@{@"type":@"error",@"error":@"The editor closed unexpectedly. Reopen it to try again."}];
}
- (void)webView:(WKWebView *)web runOpenPanelWithParameters:(WKOpenPanelParameters *)params initiatedByFrame:(WKFrameInfo *)frame
 completionHandler:(void (^)(NSArray<NSURL *> *))handler {
    NSOpenPanel *panel = NSOpenPanel.openPanel;
    panel.allowsMultipleSelection = NO;
    panel.allowedContentTypes = @[UTTypeJSON, UTTypePlainText, [UTType typeWithFilenameExtension:@"srt"], [UTType typeWithFilenameExtension:@"vtt"]];
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse result) {
        handler(result == NSModalResponseOK ? panel.URLs : nil);
    }];
}

- (void)pickImage {
    NSOpenPanel *panel = NSOpenPanel.openPanel;
    panel.allowedContentTypes = @[UTTypePNG,UTTypeJPEG,UTTypeSVG,UTTypeHEIC,UTTypeWebP,UTTypeTIFF];
    panel.allowsMultipleSelection = NO;
    [panel beginSheetModalForWindow:self.window completionHandler:^(NSModalResponse action) {
        if (action != NSModalResponseOK) { [self send:@{@"type":@"pickImage",@"path":@""} open:NO]; return; }
        NSURL *file = panel.URL.URLByResolvingSymlinksInPath;
        NSURL *dir = [NSURL fileURLWithPath:self.payload[@"assets"] isDirectory:YES];
        NSURL *to = [[dir URLByAppendingPathComponent:NSUUID.UUID.UUIDString] URLByAppendingPathExtension:file.pathExtension];
        NSError *err = nil;
        if (![NSFileManager.defaultManager copyItemAtURL:file toURL:to error:&err]) {
            [self send:@{@"type":@"pickImage",@"path":@"",@"error":err.localizedDescription} open:NO];
            return;
        }
        NSImage *image = [[NSImage alloc] initWithContentsOfURL:to];
        [self send:@{@"type":@"pickImage",@"path":to.path,@"width":@(image.size.width),@"height":@(image.size.height)} open:NO];
    }];
}

- (void)preview:(NSDictionary *)request {
    NSDictionary *project = self.payload[@"project"];
    NSMutableDictionary *shot = [NSMutableDictionary new];
    CrimsonFrames *reader = self.frames;
    if ([self.channel isEqual:@"compare"]) {
        NSDictionary *take = comparisonTake(self.payload, request);
        if (!take) {
            [self send:@{@"type":@"preview", @"id":request[@"id"] ?: @0, @"error":@"That take is unavailable."} open:NO];
            return;
        }
        if ([request[@"side"] isEqual:@1]) reader = self.otherFrames;
        shot[@"video_path"] = take[@"video_path"];
        shot[@"trim_in_ms"] = take[@"trim_in_ms"] ?: @0;
        shot[@"duration_ms"] = take[@"duration_ms"] ?: @0;
        request = @{@"id":request[@"id"] ?: @0, @"width":request[@"width"] ?: @0, @"height":request[@"height"] ?: @0,
                    @"localMS":request[@"localMS"] ?: @0};
    } else {
        for (NSDictionary *s in project[@"shots"]) {
            if ([s[@"id"] isEqual:request[@"shotId"]]) { [shot addEntriesFromDictionary:s]; break; }
        }
        shot[@"motion"] = request[@"motion"] ?: @{};
    }
    shot[@"fps"] = project[@"format"][@"fps"] ?: @30;
    dispatch_async(self.queue, ^{
        @autoreleasepool {
            NSMutableDictionary *result;
            @try { result = [[reader preview:request clip:CrimsonClip(shot)] mutableCopy]; }
            @catch (NSException *e) { result = [@{@"error":@"Cannot preview this frame."} mutableCopy]; }
            result[@"type"] = @"preview";
            result[@"id"] = request[@"id"] ?: @0;
            dispatch_async(dispatch_get_main_queue(), ^{ [self send:result open:NO]; });
        }
    });
}

- (void)userContentController:(WKUserContentController *)controller didReceiveScriptMessage:(WKScriptMessage *)message {
    if (!message.frameInfo.mainFrame || ![message.body isKindOfClass:NSDictionary.class] || !self.finish) return;
    NSDictionary *data = message.body;
    NSString *type = data[@"type"];
    if ([type isEqual:@"copyExports"] && [self.payload[@"kind"] isEqual:@"output"]) { [self copyExports]; return; }
    if ([type isEqual:@"models"] && [self.payload[@"kind"] isEqual:@"providers"]) {
        self.finish(@{@"type":@"models", @"provider":[data[@"provider"] isEqual:@"zen"] ? @"zen" : @""});
        return;
    }
    if ([type isEqual:@"ready"]) { [self send:self.payload open:YES]; return; }
    if ([type isEqual:@"cancel"]) { [self end:@{@"type":@"cancel"}]; return; }
    if ([self.channel isEqual:@"compare"]) {
        if ([type isEqual:@"preview"]) [self preview:data];
        else if ([type isEqual:@"chooseTake"] && comparisonTake(self.payload, data)) {
            [self end:@{@"type":type, @"project_id":self.payload[@"project"][@"id"] ?: @"",
                        @"shotId":self.payload[@"selectedId"], @"takeId":data[@"takeId"]}];
        }
    } else if ([self.channel isEqual:@"motion"]) {
        if ([type isEqual:@"preview"]) [self preview:data];
        else if ([type isEqual:@"pickImage"]) [self pickImage];
        else if ([type isEqual:@"apply"]) [self end:data];
    } else if ([@[@"save",@"export",@"draft",@"resolve",@"last",@"reveal",@"sheet",@"canvas",@"providers",@"srt",@"transcribe",@"xml",@"subtitles",@"reviewAt"] containsObject:type]) {
        [self end:data];
    }
}
- (BOOL)windowShouldClose:(NSWindow *)sender {
    if ([self.channel isEqual:@"motion"]) {
        [self.web evaluateJavaScript:@"document.querySelector('[data-op=cancel]')?.click()" completionHandler:nil];
    } else [self end:@{@"type":@"cancel"}];
    return NO;
}
@end

void CrimsonOpenPanel(NSDictionary *payload, void (^completion)(NSDictionary *)) {
    if ([payload[@"kind"] isEqual:@"catalog"]) {
        if (activePanel.finish && [activePanel.payload[@"kind"] isEqual:@"providers"]) {
            [activePanel.web callAsyncJavaScript:@"window.CrimsonOutput.onModels(rows, error)"
                arguments:@{@"rows":payload[@"catalog"] ?: @[], @"error":payload[@"error"] ?: @""}
                inFrame:nil inContentWorld:WKContentWorld.pageWorld completionHandler:nil];
        }
        return;
    }
    NSWindow *parent = NSApp.mainWindow ?: NSApp.keyWindow;
    if (!parent) {
        for (NSWindow *w in NSApp.windows) {
            if (w.visible && w.canBecomeMainWindow && !w.sheetParent) { parent = w; break; }
        }
    }
    if (!parent || parent.attachedSheet || activePanel) { completion(@{@"type":@"error",@"error":@"Close the open sheet first."}); return; }
    BOOL motion = [payload[@"kind"] isEqual:@"motion"];
    BOOL compare = [payload[@"kind"] isEqual:@"compare"];
    BOOL output = [payload[@"kind"] isEqual:@"output"];
    BOOL models = [payload[@"kind"] isEqual:@"providers"];
    CrimsonPanel *panel = [CrimsonPanel new];
    panel.finish = completion;
    panel.channel = motion ? @"motion" : compare ? @"compare" : @"output";
    panel.payload = payload;
    panel.queue = dispatch_queue_create("com.designxdevelop.crimson.motion-preview", DISPATCH_QUEUE_SERIAL);
    panel.frames = [CrimsonFrames new];
    panel.frames.draft = YES;
    if (compare) {
        panel.otherFrames = [CrimsonFrames new];
        panel.otherFrames.draft = YES;
    }
    NSURL *root = [NSURL fileURLWithPath:payload[@"repo_root"] isDirectory:YES];
    NSURL *dir = [[root URLByAppendingPathComponent:@"web" isDirectory:YES] URLByAppendingPathComponent:panel.channel isDirectory:YES];
    panel.page = [dir URLByAppendingPathComponent:@"index.html"];
    if (![panel.page checkResourceIsReachableAndReturnError:nil]) { completion(@{@"type":@"error",@"error":@"Editor resources are missing."}); return; }
    WKWebViewConfiguration *config = [WKWebViewConfiguration new];
    config.websiteDataStore = WKWebsiteDataStore.nonPersistentDataStore;
    [config.userContentController addScriptMessageHandler:panel name:panel.channel];
    NSSize available = (parent.screen ?: NSScreen.mainScreen).visibleFrame.size;
    NSSize bounds = NSMakeSize(MIN(available.width - 36, motion ? 1320 : compare ? 1120 : models ? 790 : output ? 740 : 550),
                               MIN(available.height - 100, motion ? 834 : compare ? 760 : models ? 738 : output ? 684 : 520));
    NSRect rect = (NSRect){NSZeroPoint,bounds};
    panel.window = [[NSWindow alloc] initWithContentRect:rect styleMask:NSWindowStyleMaskTitled | NSWindowStyleMaskResizable |
                    NSWindowStyleMaskClosable backing:NSBackingStoreBuffered defer:NO];
    panel.window.appearance = [NSAppearance appearanceNamed:NSAppearanceNameDarkAqua];
    panel.window.title = motion ? @"Motion" : compare ? @"Compare takes" : output ? @"Export" : [payload[@"kind"] isEqual:@"canvas"] ? @"Canvas" : @"AI providers";
    panel.window.titleVisibility = NSWindowTitleHidden;
    panel.window.titlebarAppearsTransparent = YES;
    panel.window.releasedWhenClosed = NO;
    panel.window.contentMinSize = motion ? NSMakeSize(820,530) : NSMakeSize(460,360);
    panel.window.delegate = panel;
    panel.web = [[CrimsonWeb alloc] initWithFrame:rect configuration:config];
    panel.web.navigationDelegate = panel;
    panel.web.UIDelegate = panel;
    panel.web.underPageBackgroundColor = [NSColor colorWithWhite:.085 alpha:1];
    panel.window.contentView = panel.web;
    activePanel = panel;
    [parent beginSheet:panel.window completionHandler:nil];
    [panel.window makeFirstResponder:panel.web];
    [panel.web loadFileURL:panel.page allowingReadAccessToURL:dir];
}
