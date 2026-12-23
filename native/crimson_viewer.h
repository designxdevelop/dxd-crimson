#pragma once
#import <Foundation/Foundation.h>
#import <CoreVideo/CoreVideo.h>

/// One frame in flight. The host requests the latest position again when the worker wakes it.
@interface CrimsonViewer : NSObject
+ (instancetype)viewerForEdit:(NSDictionary *)edit wake:(void (^)(void))wake;
- (CVPixelBufferRef)copyFrameAt:(int64_t)frame CF_RETURNS_RETAINED;
@end
