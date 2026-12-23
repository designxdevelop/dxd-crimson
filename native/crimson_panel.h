#pragma once
#import <Foundation/Foundation.h>

/// Project edits are returned to the Blood editor, which owns undo, validation and persistence.
void CrimsonOpenPanel(NSDictionary *payload, void (^completion)(NSDictionary *));
