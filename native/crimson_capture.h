#pragma once

#import <Foundation/Foundation.h>

NS_ASSUME_NONNULL_BEGIN

/// Present settings and then the macOS sharing picker. No recording starts without a selection.
/// Supply a new absolute MP4 path in an existing project directory. Always import the returned
/// path (it can differ if a file appeared there during capture). Called once on the main thread
/// with (path, nil) for a finished movie, (nil, message) on failure or (nil, nil) on cancel.
typedef void (^CrimsonCaptureCompletion)(NSString *_Nullable path, NSString *_Nullable message);
void CrimsonStartCapture(NSString *outputPath, CrimsonCaptureCompletion completion);

/// True from opening settings until the movie is finalized or the attempt cancelled.
BOOL CrimsonIsCapturing(void);
/// Save the current take. Cancels if still in settings, choosing a source or counting down.
void CrimsonStopCapture(void);
/// Discard an unfinished take. Use only for an explicit cancellation.
void CrimsonCancelCapture(void);

NS_ASSUME_NONNULL_END
