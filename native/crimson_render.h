#pragma once
#import <AVFoundation/AVFoundation.h>
#import <CoreImage/CoreImage.h>

// One decoder per playback/export queue. The clock and transforms are shared between all views.
@interface CrimsonFrames : NSObject
@property(nonatomic, readonly) CGSize sourceSize;
@property(nonatomic, readonly) NSString *error;
/// A film among the layers that cannot be read. The rest of the picture is drawn without it.
@property(nonatomic, readonly) NSString *layerError;
/// For watching while it moves: motion blur from fewer pictures.
@property(nonatomic) BOOL draft;
/// A clip with `fade_ms` comes in over the one before it, which runs on past its cut and then holds its last
/// frame. The first comes in over the background. Layers are not faded.
- (CIImage *)picture:(NSArray<NSDictionary *> *)clips at:(NSUInteger)index layers:(NSArray *)layers size:(CGSize)size
               local:(double)localMS global:(double)globalMS hdr:(BOOL)hdr
               alpha:(BOOL)alpha graphicsOnly:(BOOL)graphicsOnly;
- (NSDictionary *)preview:(NSDictionary *)request clip:(NSDictionary *)clip;
@end

CIContext *CrimsonContext(void);
BOOL CrimsonRetimed(NSDictionary *motion);
NSDictionary *CrimsonClip(NSDictionary *shot);
