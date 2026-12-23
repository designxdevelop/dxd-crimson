// Standalone AppKit checks. No picker is presented, no app is launched, and the
// fake recent list contains only temporary synthetic project files.
#import "../native/crimson_documents.m"
#import <assert.h>
#import <unistd.h>

// NSSavePanel is hosted by a separate XPC service. Record its configuration
// without opening that service or allowing access to any real files.
@interface PanelSettings : NSObject
@property BOOL opening, allowsOtherFileTypes, canSelectHiddenExtension, extensionHidden, treatsFilePackagesAsDirectories;
@property BOOL canChooseDirectories, canChooseFiles, allowsMultipleSelection, canCreateDirectories;
@property (copy) NSString *title, *message, *nameFieldStringValue, *prompt;
@property (copy) NSArray<UTType *> *allowedContentTypes;
@property (copy) NSURL *directoryURL;
@end
@implementation PanelSettings
- (BOOL)isKindOfClass:(Class)cls {
    return cls == NSOpenPanel.class ? self.opening : [super isKindOfClass:cls];
}
@end

@interface TestDocuments : CrimsonDocuments
@property (copy) NSArray<NSURL *> *testRecents;
@property BOOL blocked;
@end
@implementation TestDocuments
- (BOOL)busy { return self.blocked; }
- (NSArray<NSURL *> *)recents { return self.testRecents; }
@end

static NSURL *folder(NSURL *parent, NSString *relative) {
    NSURL *url = [parent URLByAppendingPathComponent:relative isDirectory:YES];
    assert([NSFileManager.defaultManager createDirectoryAtURL:url withIntermediateDirectories:YES attributes:nil error:nil]);
    return url;
}

static NSAppleEventDescriptor *openEvent(NSArray<NSURL *> *urls, BOOL list) {
    NSAppleEventDescriptor *event = [NSAppleEventDescriptor appleEventWithEventClass:kCoreEventClass
        eventID:kAEOpenDocuments targetDescriptor:nil returnID:kAutoGenerateReturnID transactionID:kAnyTransactionID];
    NSAppleEventDescriptor *values = NSAppleEventDescriptor.listDescriptor;
    for (NSURL *url in urls) [values insertDescriptor:[NSAppleEventDescriptor descriptorWithFileURL:url] atIndex:0];
    [event setParamDescriptor:list ? values : [values descriptorAtIndex:1] forKeyword:keyDirectObject];
    return event;
}

static void testRegistration(void) {
    NSDictionary *info = [NSDictionary dictionaryWithContentsOfURL:
        [NSURL fileURLWithPath:@"macos/Info.plist"] error:nil];
    NSDictionary *doc = [info[@"CFBundleDocumentTypes"] firstObject];
    NSDictionary *type = [info[@"UTExportedTypeDeclarations"] firstObject];
    assert([doc[@"LSTypeIsPackage"] boolValue]);
    assert([doc[@"LSItemContentTypes"] isEqual:@[projectType]]);
    assert([doc[@"CFBundleTypeRole"] isEqual:@"Editor"]);
    assert([type[@"UTTypeIdentifier"] isEqual:projectType]);
    assert([type[@"UTTypeConformsTo"] containsObject:UTTypePackage.identifier]);
    assert([type[@"UTTypeTagSpecification"][@"public.filename-extension"] isEqual:@[projectExtension]]);
}

static void testPicker(NSURL *root, NSURL *package, NSURL *legacy, NSURL *json) {
    PanelSettings *save = [PanelSettings new];
    configurePanel((NSSavePanel *)(id)save, NO, @"Demo", root);
    assert(!save.allowsOtherFileTypes && !save.extensionHidden);
    assert([save.nameFieldStringValue isEqual:@"Demo 2.crimson"]);
    assert([save.allowedContentTypes.firstObject conformsToType:UTTypePackage]);
    assert([projectFilename(@"Demo.crimson", YES, root) isEqual:@"Demo Copy.crimson"]);
    assert([projectFilename(@"", NO, root) isEqual:@"Untitled.crimson"]);
    assert([projectFilename(@"A/B:C", NO, root) isEqual:@"A-B-C.crimson"]);
    NSError *error = nil;
    assert(![documents() panel:save validateURL:package error:&error] && error);
    NSURL *next = [root URLByAppendingPathComponent:@"Fresh.crimson"];
    assert([documents() panel:save validateURL:next error:nil]);
    assert(![NSFileManager.defaultManager fileExistsAtPath:next.path]);
    NSURL *broken = [root URLByAppendingPathComponent:@"Broken.crimson"];
    assert([NSFileManager.defaultManager createSymbolicLinkAtURL:broken withDestinationURL:next error:nil]);
    assert(!unusedDestination(broken));
    PanelSettings *open = [PanelSettings new];
    open.opening = YES;
    configurePanel((NSSavePanel *)(id)open, NO, @"", root);
    assert(open.canChooseDirectories && open.canChooseFiles && !open.allowsMultipleSelection);
    assert(!open.treatsFilePackagesAsDirectories);
    for (NSURL *url in @[package, legacy, json]) assert([documents() panel:open validateURL:url error:nil]);
    assert(![documents() panel:open validateURL:root error:nil]);
    assert(![documents() panel:open shouldEnableURL:[root URLByAppendingPathComponent:@"other.json" isDirectory:NO]]);
    assert(!existingProject(folder(root, @".crimson")));
    assert(!existingProject(folder(root, @"projects/empty")));
    assert(!unusedDestination([root URLByAppendingPathComponent:@"old.mov"]));
}

static void testMenu(NSURL *root, NSURL *package, NSURL *legacy, NSURL *json) {
    TestDocuments *bridge = [TestDocuments new];
    NSMenu *main = [[NSMenu alloc] initWithTitle:@"Test"];
    [main addItemWithTitle:@"Crimson" action:nil keyEquivalent:@""];
    [bridge installMenu:main];
    [bridge installMenu:main];
    assert(main.numberOfItems == 2);
    NSMenu *file = [main itemWithTitle:@"File"].submenu;
    NSMenuItem *new = [file itemWithTitle:@"New Project…"], *save = [file itemWithTitle:@"Save Project"];
    NSMenuItem *copy = [file itemWithTitle:@"Duplicate Project As…"];
    assert([new.keyEquivalent isEqual:@"n"] && [save.keyEquivalent isEqual:@"s"]);
    assert([copy.keyEquivalent isEqual:@"s"] && (copy.keyEquivalentModifierMask & NSEventModifierFlagShift));
    assert([[file itemWithTitle:@"Open Project…"].keyEquivalent isEqual:@"o"]);
    assert([[file itemWithTitle:@"Close Project"].keyEquivalent isEqual:@"w"]);
    NSMutableArray *events = [NSMutableArray array];
    bridge.handler = ^(NSString *action, NSString *path) {
        assert(NSThread.isMainThread);
        [events addObject:path.length ? path : action];
    };
    [bridge choose:save];
    [bridge choose:new];
    assert([events isEqual:@[@"new"]]);
    bridge.current = package;
    [bridge choose:save];
    [bridge choose:copy];
    [bridge choose:[file itemWithTitle:@"Show in Finder"]];
    assert(([events isEqual:@[@"new", @"save", @"duplicate", @"reveal"]]));
    NSURL *second = folder(root, @"New Tour.crimson");
    bridge.testRecents = @[package, legacy, json, [root URLByAppendingPathComponent:@"Missing.crimson"]];
    assert(([projectPaths(bridge.recents, root) isEqual:@[package.path, legacy.path, second.path]]));
    [bridge menuNeedsUpdate:bridge.recentMenu];
    assert([bridge.recentMenu itemWithTitle:@"Demo"].state == NSControlStateValueOn);
    [bridge choose:[bridge.recentMenu itemWithTitle:projectTitle(legacy)]];
    assert([events.lastObject isEqual:legacy.path]);
    bridge.blocked = YES;
    assert(![bridge validateMenuItem:new]);
    [bridge receiveOpen:openEvent(@[second], NO) reply:nil];
    assert([bridge.pendingOpen isEqual:second.path] && events.count == 5);
    bridge.blocked = NO;
    [bridge flush];
    [bridge flush];
    assert([events.lastObject isEqual:second.path] && events.count == 6);
    bridge.testRecents = @[];
    [bridge menuNeedsUpdate:bridge.recentMenu];
    assert([bridge.recentMenu itemWithTitle:@"No Recent Projects"]);
}

int main(int argc, const char *argv[]) {
    @autoreleasepool {
        alarm(10);
        assert(argc == 2);
        testRegistration();
        [NSApplication sharedApplication];
        [NSApp setActivationPolicy:NSApplicationActivationPolicyAccessory];
        NSURL *root = [NSURL fileURLWithPath:[NSString stringWithUTF8String:argv[1]] isDirectory:YES].URLByStandardizingPath;
        NSURL *package = folder(root, @"Demo.crimson");
        NSURL *legacy = folder(root, @"projects/legacy");
        NSURL *json = [legacy URLByAppendingPathComponent:@"project.json"];
        assert([@"{}" writeToURL:json atomically:YES encoding:NSUTF8StringEncoding error:nil]);
        assert([existingProject(json).path isEqual:legacy.path]);
        // A cold Finder open arrives before the editor's handler. Only one
        // project should be delivered, including if the toolkit re-installs.
        [documents() receiveOpen:openEvent(@[package, legacy], YES) reply:nil];
        assert([documents().pendingOpen isEqual:package.path]);
        __block int count = 0;
        void (^handler)(NSString *, NSString *) = ^(NSString *action, NSString *path) {
            assert([action isEqual:@"path"] && [path isEqual:package.path]);
            count++;
        };
        CrimsonInstallDocuments(handler);
        CrimsonInstallDocuments(handler);
        assert(count == 1);
        [documents() receiveOpen:openEvent(@[package], NO) reply:nil];
        assert(count == 2);
        testPicker(root, package, legacy, json);
        testMenu(root, package, legacy, json);
        puts("Crimson package, picker, menu, recents and Finder checks passed");
    }
}
