// The editor and the offline renderer use the same image graph. All distances are relative
// to the output canvas, and time is in milliseconds. See docs/motion.md for the JSON fields.
#pragma once
#import <CoreImage/CoreImage.h>
#import <Foundation/Foundation.h>

/// Supply an upright source at its original resolution. A nil source renders just the layers.
/// The caller chooses the CIContext and output color space, including extended-range HDR.
CIImage *CrimsonComposite(CIImage *source, CGSize size, NSDictionary *motion, NSArray *layers,
                          double localMS, double globalMS, BOOL transparent);

/// The same, for motion blur at another rate than 30 frames a second. A draft blurs with fewer samples.
CIImage *CrimsonCompositeFrame(CIImage *source, CGSize size, NSDictionary *motion, NSArray *layers,
                               double localMS, double globalMS, BOOL transparent, double frameMS, BOOL draft);
