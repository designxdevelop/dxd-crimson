#pragma once
#import <AVFoundation/AVFoundation.h>
#import <CoreImage/CoreImage.h>

// One decoder per playback/export queue. The clock and transforms are shared between all views.
@interface CrimsonFrames : NSObject
@property(nonatomic, readonly) CGSize sourceSize;
@property(nonatomic, readonly) NSString *error;
- (CIImage *)picture:(NSDictionary *)clip layers:(NSArray *)layers size:(CGSize)size
               local:(double)localMS global:(double)globalMS hdr:(BOOL)hdr
               alpha:(BOOL)alpha graphicsOnly:(BOOL)graphicsOnly;
- (NSDictionary *)preview:(NSDictionary *)request clip:(NSDictionary *)clip;
@end

CIContext *CrimsonContext(void);
BOOL CrimsonRetimed(NSDictionary *motion);
NSDictionary *CrimsonClip(NSDictionary *shot);
