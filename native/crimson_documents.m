// Finder may launch Crimson with an open request before Blood has created its window.
// Queue that request without replacing the application's delegate or owning its files.
#import "crimson_documents.h"
#import <AppKit/AppKit.h>
#import <UniformTypeIdentifiers/UniformTypeIdentifiers.h>
#import <sys/stat.h>

static NSString *const projectType = @"com.designxdevelop.crimson.project";
static NSString *const projectExtension = @"crimson";

static UTType *documentType(void) {
    // A development executable outside its .app has no exported type declarations.
    return [UTType typeWithIdentifier:projectType] ?:
        [UTType typeWithFilenameExtension:projectExtension conformingToType:UTTypePackage] ?: UTTypePackage;
}

static BOOL hasProjectExtension(NSURL *url) {
    return [url.pathExtension.lowercaseString isEqual:projectExtension] &&
        [url.lastPathComponent.stringByDeletingPathExtension stringByTrimmingCharactersInSet:
            NSCharacterSet.whitespaceAndNewlineCharacterSet].length > 0;
}

// A package, a legacy project directory, or its project.json all represent one
// project. Never claim arbitrary JSON files or the old hidden .crimson workspace.
static NSURL *existingProject(NSURL *url) {
    if (!url.isFileURL || !url.path.isAbsolutePath) return nil;
    url = url.URLByStandardizingPath;
    NSFileManager *files = NSFileManager.defaultManager;
    BOOL directory = NO;
    if (![files fileExistsAtPath:url.path isDirectory:&directory]) return nil;
    if (directory && hasProjectExtension(url)) return url;
    if (!directory && ![url.lastPathComponent isEqual:@"project.json"]) return nil;
    NSURL *folder = directory ? url : url.URLByDeletingLastPathComponent;
    NSURL *projects = folder.URLByDeletingLastPathComponent;
    if (![projects.lastPathComponent isEqual:@"projects"]) return nil;
    NSURL *json = [folder URLByAppendingPathComponent:@"project.json" isDirectory:NO];
    if (![files fileExistsAtPath:json.path isDirectory:&directory] || directory) return nil;
    NSURL *root = projects.URLByDeletingLastPathComponent;
    return hasProjectExtension(root) ? root : folder;
}

static BOOL unusedDestination(NSURL *url) {
    if (!url.isFileURL || !url.path.isAbsolutePath || !hasProjectExtension(url)) return NO;
    // Also reject a dangling symlink. Blood checks again when it creates the package.
    struct stat st;
    return lstat(url.fileSystemRepresentation, &st) == -1 && errno == ENOENT;
}

static NSString *projectFilename(NSString *suggested, BOOL duplicate, NSURL *workspace) {
    NSString *name = [suggested stringByTrimmingCharactersInSet:NSCharacterSet.whitespaceAndNewlineCharacterSet];
    if ([name.pathExtension.lowercaseString isEqual:projectExtension]) name = name.stringByDeletingPathExtension;
    name = [[name componentsSeparatedByCharactersInSet:
        [NSCharacterSet characterSetWithCharactersInString:@"/:\n\r"]] componentsJoinedByString:@"-"];
    if (!name.length || [name hasPrefix:@"."]) name = @"Untitled";
    if (duplicate && ![name.lowercaseString hasSuffix:@" copy"]) name = [name stringByAppendingString:@" Copy"];
    NSString *file = [name stringByAppendingPathExtension:projectExtension];
    for (int n = 2; n < 1000 && workspace; n++) {
        NSURL *candidate = [workspace URLByAppendingPathComponent:file];
        if (![NSFileManager.defaultManager fileExistsAtPath:candidate.path]) break;
        file = [NSString stringWithFormat:@"%@ %d.%@", name, n, projectExtension];
    }
    return file;
}

static NSString *projectTitle(NSURL *project) {
    return hasProjectExtension(project) ? project.lastPathComponent.stringByDeletingPathExtension : project.lastPathComponent;
}

static NSWindow *studioWindow(void) {
    NSWindow *main = NSApp.mainWindow;
    if (main && !main.sheetParent && ![main isKindOfClass:NSPanel.class]) return main;
    // The window exists before the toolkit presents its first frame.
    for (NSWindow *window in NSApp.windows) {
        if (![window isKindOfClass:NSPanel.class] && !window.sheetParent && window.canBecomeMainWindow) return window;
    }
    return nil;
}

static NSArray<NSString *> *projectPaths(NSArray<NSURL *> *recent, NSURL *workspace) {
    NSMutableOrderedSet<NSString *> *paths = [NSMutableOrderedSet orderedSet];
    for (NSURL *url in recent) {
        NSURL *project = existingProject(url);
        if (project) [paths addObject:project.path];
    }
    if (!workspace) return paths.array;
    // Direct packages also belong on the start screen even when Open Recent was
    // cleared. Do not descend into projects, their media, or other user folders.
    NSMutableArray<NSURL *> *packages = [NSMutableArray array];
    for (NSURL *folder in @[workspace, [workspace URLByAppendingPathComponent:@"projects" isDirectory:YES]]) {
        NSArray<NSURL *> *files = [NSFileManager.defaultManager contentsOfDirectoryAtURL:folder
            includingPropertiesForKeys:@[NSURLIsDirectoryKey, NSURLContentModificationDateKey]
            options:NSDirectoryEnumerationSkipsHiddenFiles error:nil];
        for (NSURL *url in files) {
            NSNumber *directory = nil;
            if (hasProjectExtension(url) && [url getResourceValue:&directory forKey:NSURLIsDirectoryKey error:nil] &&
                directory.boolValue && ![packages containsObject:url]) [packages addObject:url];
        }
    }
    [packages sortUsingComparator:^NSComparisonResult(NSURL *a, NSURL *b) {
        NSDate *ad = nil, *bd = nil;
        [a getResourceValue:&ad forKey:NSURLContentModificationDateKey error:nil];
        [b getResourceValue:&bd forKey:NSURLContentModificationDateKey error:nil];
        NSComparisonResult order = [(bd ?: NSDate.distantPast) compare:(ad ?: NSDate.distantPast)];
        return order ?: [a.lastPathComponent localizedStandardCompare:b.lastPathComponent];
    }];
    for (NSURL *url in packages) [paths addObject:url.URLByStandardizingPath.path];
    return paths.array;
}

@interface CrimsonDocuments : NSObject <NSMenuDelegate, NSMenuItemValidation, NSOpenSavePanelDelegate>
@property (copy) void (^handler)(NSString *action, NSString *path);
@property (copy) NSString *pendingOpen;
@property (strong) NSURL *workspace;
@property (strong) NSURL *current;
@property (strong) NSMenu *recentMenu;
@property (strong) NSSavePanel *picker;
- (void)receiveOpen:(NSAppleEventDescriptor *)event reply:(NSAppleEventDescriptor *)reply;
- (void)flush;
@end

static CrimsonDocuments *documents(void) {
    static CrimsonDocuments *bridge;
    static dispatch_once_t once;
    dispatch_once(&once, ^{ bridge = [CrimsonDocuments new]; });
    return bridge;
}

@implementation CrimsonDocuments

+ (void)load {
    // Do not initialize NSApplication in the command-line tools.
    @autoreleasepool {
        [NSNotificationCenter.defaultCenter addObserver:self selector:@selector(listen:)
            name:NSApplicationWillFinishLaunchingNotification object:nil];
    }
}

+ (void)listen:(NSNotification *)notification {
    [NSAppleEventManager.sharedAppleEventManager setEventHandler:documents()
        andSelector:@selector(receiveOpen:reply:) forEventClass:kCoreEventClass andEventID:kAEOpenDocuments];
}

- (BOOL)busy {
    if (self.picker || NSApp.modalWindow) return YES;
    for (NSWindow *window in NSApp.windows) if (window.attachedSheet) return YES;
    return NO;
}

- (void)flush {
    if (!self.handler || !self.pendingOpen.length || self.busy) return;
    NSString *path = self.pendingOpen;
    self.pendingOpen = nil;
    NSWindow *window = studioWindow();
    if (window.miniaturized) [window deminiaturize:nil];
    if (window.visible) {
        [NSApp activate];
        [window makeKeyAndOrderFront:nil];
    }
    self.handler(@"path", path);
}

- (void)resume:(NSNotification *)notification {
    // End-sheet notifications can arrive before the parent detaches its sheet.
    if (self.pendingOpen) dispatch_async(dispatch_get_main_queue(), ^{ [self flush]; });
}

- (void)receiveOpen:(NSAppleEventDescriptor *)event reply:(NSAppleEventDescriptor *)reply {
    NSAppleEventDescriptor *direct = [event paramDescriptorForKeyword:keyDirectObject];
    BOOL list = direct.descriptorType == typeAEList;
    NSInteger count = list ? direct.numberOfItems : 1;
    for (NSInteger i = 1; i <= count; i++) {
        NSURL *url = (list ? [direct descriptorAtIndex:i] : direct).fileURLValue;
        // Startup and running Apple events share the same route. Crimson has
        // one editor, so a multi-selection opens the first supported project.
        if (!url.isFileURL) continue;
        if (!hasProjectExtension(url)) url = existingProject(url);
        if (!url) continue;
        self.pendingOpen = url.URLByStandardizingPath.path;
        [self flush];
        return;
    }
    if (reply.descriptorType != typeNull) [reply setParamDescriptor:
        [NSAppleEventDescriptor descriptorWithInt32:errAEWrongDataType] forKeyword:keyErrorNumber];
}

- (NSMenuItem *)add:(NSMenu *)menu title:(NSString *)title action:(NSString *)action key:(NSString *)key {
    NSMenuItem *item = [menu addItemWithTitle:title action:@selector(choose:) keyEquivalent:key];
    item.target = self;
    item.representedObject = action;
    return item;
}

- (void)installMenu:(NSMenu *)main {
    if (!main || self.recentMenu) return;
    NSMenuItem *heading = [main itemWithTitle:@"File"];
    if (!heading) heading = [main insertItemWithTitle:@"File" action:nil keyEquivalent:@"" atIndex:MIN(1, main.numberOfItems)];
    NSMenu *file = heading.submenu ?: [[NSMenu alloc] initWithTitle:@"File"];
    heading.submenu = file;
    [self add:file title:@"New Project…" action:@"new" key:@"n"];
    [self add:file title:@"Open Project…" action:@"open" key:@"o"];
    [self add:file title:@"Explore Demo Project" action:@"demo" key:@""];
    self.recentMenu = [[NSMenu alloc] initWithTitle:@"Open Recent"];
    self.recentMenu.delegate = self;
    [self.recentMenu addItemWithTitle:@"No Recent Projects" action:nil keyEquivalent:@""].enabled = NO;
    [file addItemWithTitle:@"Open Recent" action:nil keyEquivalent:@""].submenu = self.recentMenu;
    [file addItem:NSMenuItem.separatorItem];
    [self add:file title:@"Close Project" action:@"close" key:@"w"];
    [self add:file title:@"Save Project" action:@"save" key:@"s"];
    [self add:file title:@"Duplicate Project As…" action:@"duplicate" key:@"s"].keyEquivalentModifierMask =
        NSEventModifierFlagCommand | NSEventModifierFlagShift;
    [file addItem:NSMenuItem.separatorItem];
    [self add:file title:@"Show in Finder" action:@"reveal" key:@""];
}

- (NSArray<NSURL *> *)recents {
    return NSDocumentController.sharedDocumentController.recentDocumentURLs;
}

- (void)menuNeedsUpdate:(NSMenu *)menu {
    if (menu != self.recentMenu) return;
    [menu removeAllItems];
    NSArray<NSString *> *paths = projectPaths(self.recents, nil);
    for (NSString *path in paths) {
        NSURL *url = [NSURL fileURLWithPath:path isDirectory:YES];
        NSMenuItem *item = [self add:menu title:projectTitle(url) action:@"path" key:@""];
        item.representedObject = url;
        item.toolTip = path;
        item.state = [self.current.path isEqual:path] ? NSControlStateValueOn : NSControlStateValueOff;
    }
    if (!paths.count) [menu addItemWithTitle:@"No Recent Projects" action:nil keyEquivalent:@""].enabled = NO;
    [menu addItem:NSMenuItem.separatorItem];
    [self add:menu title:@"Clear Menu" action:@"clear" key:@""];
}

- (BOOL)validateMenuItem:(NSMenuItem *)item {
    if (!self.handler || self.busy) return NO;
    id command = item.representedObject;
    if ([command isKindOfClass:NSURL.class] || [command isEqual:@"new"] || [command isEqual:@"open"] || [command isEqual:@"demo"]) return YES;
    if ([command isEqual:@"clear"]) return self.recents.count > 0;
    if ([command isEqual:@"reveal"] && [self.current.path containsString:@"crimson-demo-sandbox-"]) return NO;
    return self.current != nil;
}

- (void)choose:(NSMenuItem *)sender {
    if (![self validateMenuItem:sender]) return;
    id command = sender.representedObject;
    if ([command isKindOfClass:NSURL.class]) self.handler(@"path", [command path]);
    else if ([command isEqual:@"clear"]) [NSDocumentController.sharedDocumentController clearRecentDocuments:nil];
    else self.handler(command, @"");
}

- (BOOL)panel:(id)sender shouldEnableURL:(NSURL *)url {
    return url.isFileURL && (url.hasDirectoryPath || hasProjectExtension(url) || [url.lastPathComponent isEqual:@"project.json"]);
}

- (BOOL)panel:(id)sender validateURL:(NSURL *)url error:(NSError **)outError {
    BOOL opening = [sender isKindOfClass:NSOpenPanel.class];
    if (opening ? existingProject(url) != nil : unusedDestination(url)) return YES;
    if (outError) {
        NSString *message = opening ? @"Choose a Crimson project, a legacy project folder or its project.json file." :
            @"Choose a new name for the .crimson project. Existing files and folders are kept.";
        *outError = [NSError errorWithDomain:@"com.designxdevelop.crimson.documents" code:1
                                     userInfo:@{NSLocalizedDescriptionKey:message}];
    }
    return NO;
}
@end

void CrimsonInstallDocuments(void (^handler)(NSString *, NSString *)) {
    if (!NSThread.isMainThread) {
        dispatch_async(dispatch_get_main_queue(), ^{ CrimsonInstallDocuments(handler); });
        return;
    }
    CrimsonDocuments *bridge = documents();
    if (!bridge.handler) {
        NSNotificationCenter *notes = NSNotificationCenter.defaultCenter;
        [notes addObserver:bridge selector:@selector(resume:) name:NSWindowDidEndSheetNotification object:nil];
        [notes addObserver:bridge selector:@selector(resume:) name:NSWindowDidBecomeKeyNotification object:nil];
    }
    bridge.handler = handler;
    [bridge installMenu:NSApp.mainMenu];
    [CrimsonDocuments listen:nil];
    [bridge flush];
}

static void configurePanel(NSSavePanel *panel, BOOL duplicate, NSString *suggested, NSURL *workspace) {
    if ([panel isKindOfClass:NSOpenPanel.class]) {
        NSOpenPanel *open = (NSOpenPanel *)panel;
        open.treatsFilePackagesAsDirectories = NO;
        open.allowedContentTypes = @[documentType(), UTTypeJSON, UTTypeFolder];
        open.canChooseDirectories = YES;
        open.canChooseFiles = YES;
        open.allowsMultipleSelection = NO;
        open.canCreateDirectories = NO;
        open.title = @"Open Project";
        open.message = @"Choose a .crimson project or an existing Crimson project folder.";
    } else {
        panel.allowedContentTypes = @[documentType()];
        panel.allowsOtherFileTypes = NO;
        panel.canSelectHiddenExtension = NO;
        panel.extensionHidden = NO;
        panel.treatsFilePackagesAsDirectories = NO;
        panel.title = duplicate ? @"Duplicate Project As" : @"New Project";
        panel.prompt = duplicate ? @"Duplicate" : @"Create";
        panel.nameFieldStringValue = projectFilename(suggested, duplicate, workspace);
    }
    panel.directoryURL = workspace;
}

void CrimsonPickProject(NSString *action, NSString *workspace, NSString *suggested, void (^completion)(NSString *)) {
    if (!NSThread.isMainThread) {
        dispatch_async(dispatch_get_main_queue(), ^{ CrimsonPickProject(action, workspace, suggested, completion); });
        return;
    }
    CrimsonDocuments *bridge = documents();
    NSWindow *owner = studioWindow();
    BOOL opening = [action isEqual:@"open"], duplicate = [action isEqual:@"duplicate"];
    if (!owner || bridge.busy || (!opening && !duplicate && ![action isEqual:@"new"])) { completion(@""); return; }
    if (workspace.length) bridge.workspace = [NSURL fileURLWithPath:workspace isDirectory:YES];
    NSSavePanel *panel = opening ? NSOpenPanel.openPanel : NSSavePanel.savePanel;
    configurePanel(panel, duplicate, suggested, bridge.workspace);
    bridge.picker = panel;
    panel.delegate = bridge;
    [panel beginSheetModalForWindow:owner completionHandler:^(NSModalResponse result) {
        NSURL *url = result == NSModalResponseOK ? panel.URL : nil;
        BOOL valid = opening ? existingProject(url) != nil : unusedDestination(url);
        bridge.picker = nil;
        if (valid) bridge.pendingOpen = nil;
        completion(valid ? url.URLByStandardizingPath.path : @"");
        [bridge resume:nil];
    }];
}

void CrimsonNoteDocument(NSString *path, NSString *displayName) {
    if (!NSThread.isMainThread) {
        dispatch_async(dispatch_get_main_queue(), ^{ CrimsonNoteDocument(path, displayName); });
        return;
    }
    CrimsonDocuments *bridge = documents();
    NSURL *url = path.length ? existingProject([NSURL fileURLWithPath:path]) : nil;
    BOOL ephemeral = path.length && [path containsString:@"crimson-demo-sandbox-"];
    NSWindow *window = studioWindow();
    window.representedURL = ephemeral ? nil : url;
    window.title = url ? (displayName.length ? displayName : projectTitle(url)) : @"Crimson";
    if (url && !ephemeral && ![bridge.current.path isEqual:url.path])
        [NSDocumentController.sharedDocumentController noteNewRecentDocumentURL:url];
    bridge.current = url;
}

NSArray<NSString *> *CrimsonRecentDocuments(void) {
    if (!NSThread.isMainThread) {
        __block NSArray<NSString *> *result;
        dispatch_sync(dispatch_get_main_queue(), ^{ result = CrimsonRecentDocuments(); });
        return result;
    }
    NSString *home = NSProcessInfo.processInfo.environment[@"CRIMSON_HOME"];
    if (!home.length) home = [NSHomeDirectory() stringByAppendingPathComponent:@"Movies/Crimson"];
    NSURL *workspace = documents().workspace ?: [NSURL fileURLWithPath:home isDirectory:YES];
    return projectPaths(documents().recents, workspace);
}
