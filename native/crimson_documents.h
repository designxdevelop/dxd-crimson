#pragma once
#import <Foundation/Foundation.h>

// AppKit owns the panels and recent documents. Blood owns the project and all file writes.
// Install on the main thread once the editor can receive a pending Finder request.
void CrimsonInstallDocuments(void (^handler)(NSString *action, NSString *path));
void CrimsonPickProject(NSString *action, NSString *workspace, NSString *suggested,
                        void (^completion)(NSString *path));
void CrimsonNoteDocument(NSString *path, NSString *displayName);
NSArray<NSString *> *CrimsonRecentDocuments(void);
