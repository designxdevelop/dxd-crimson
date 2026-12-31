// macOS offline Vision matte generator for Crimson background removal.
// Usage: matte <input_video_or_image> <output_matte.mp4> [person|subject]
import AVFoundation
import CoreImage
import Foundation
import Vision

let args = CommandLine.arguments
guard args.count >= 3 else {
    fputs("Usage: matte <input> <output.mp4> [person|subject]\n", stderr)
    exit(2)
}
let inputURL = URL(fileURLWithPath: args[1])
let outputURL = URL(fileURLWithPath: args[2])
let mode = args.count >= 4 ? args[3] : "person"
let fm = FileManager.default
try? fm.removeItem(at: outputURL)

let asset = AVURLAsset(url: inputURL, options: [AVURLAssetPreferPreciseDurationAndTimingKey: true])
guard let track = asset.tracks(withMediaType: .video).first else {
    fputs("No video track found in \(args[1])\n", stderr)
    exit(1)
}
let natural = track.naturalSize.applying(track.preferredTransform)
let outW = max(2, Int(abs(natural.width).rounded()) / 2 * 2)
let outH = max(2, Int(abs(natural.height).rounded()) / 2 * 2)
let ciCtx = CIContext()

let reader = try AVAssetReader(asset: asset)
let readSettings: [String: Any] = [kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA]
let readerOutput = AVAssetReaderTrackOutput(track: track, outputSettings: readSettings)
reader.add(readerOutput)

let writer = try AVAssetWriter(outputURL: outputURL, fileType: .mp4)
let writeSettings: [String: Any] = [
    AVVideoCodecKey: AVVideoCodecType.h264,
    AVVideoWidthKey: outW,
    AVVideoHeightKey: outH,
]
let writerInput = AVAssetWriterInput(mediaType: .video, outputSettings: writeSettings)
let adaptor = AVAssetWriterInputPixelBufferAdaptor(
    assetWriterInput: writerInput,
    sourcePixelBufferAttributes: [
        kCVPixelBufferPixelFormatTypeKey as String: kCVPixelFormatType_32BGRA,
        kCVPixelBufferWidthKey as String: outW,
        kCVPixelBufferHeightKey as String: outH,
    ]
)
writer.add(writerInput)
guard reader.startReading(), writer.startWriting() else {
    fputs("Failed to start reader or writer\n", stderr)
    exit(1)
}
writer.startSession(atSourceTime: .zero)

let personReq = VNGeneratePersonSegmentationRequest()
personReq.qualityLevel = .balanced
personReq.outputPixelFormat = kCVPixelFormatType_OneComponent8

while let sample = readerOutput.copyNextSampleBuffer() {
    guard let pb = CMSampleBufferGetImageBuffer(sample) else { continue }
    let pts = CMSampleBufferGetPresentationTimeStamp(sample)
    var maskCI: CIImage? = nil
    let handler = VNImageRequestHandler(cvPixelBuffer: pb, options: [:])
    if mode == "subject" {
        if #available(macOS 14.0, *) {
            let req = VNGenerateForegroundInstanceMaskRequest()
            if (try? handler.perform([req])) != nil, let obs = req.results?.first, !obs.allInstances.isEmpty {
                if let maskPB = try? obs.generateScaledMaskForImage(forInstances: obs.allInstances, from: handler) {
                    maskCI = CIImage(cvPixelBuffer: maskPB)
                }
            }
        }
    }
    if maskCI == nil {
        if (try? handler.perform([personReq])) != nil, let obs = personReq.results?.first {
            maskCI = CIImage(cvPixelBuffer: obs.pixelBuffer)
        }
    }
    guard let rawMask = maskCI else { continue }
    let scaleX = CGFloat(outW) / max(1, rawMask.extent.width)
    let scaleY = CGFloat(outH) / max(1, rawMask.extent.height)
    let scaled = rawMask.transformed(by: CGAffineTransform(scaleX: scaleX, y: scaleY))
        .cropped(to: CGRect(x: 0, y: 0, width: outW, height: outH))

    while !writerInput.isReadyForMoreMediaData { Thread.sleep(forTimeInterval: 0.002) }
    var outPB: CVPixelBuffer?
    if let pool = adaptor.pixelBufferPool, CVPixelBufferPoolCreatePixelBuffer(nil, pool, &outPB) == kCVReturnSuccess, let dst = outPB {
        ciCtx.render(scaled, to: dst, bounds: CGRect(x: 0, y: 0, width: outW, height: outH), colorSpace: CGColorSpaceCreateDeviceRGB())
        adaptor.append(dst, withPresentationTime: pts)
    }
}
writerInput.markAsFinished()
let done = DispatchSemaphore(value: 0)
writer.finishWriting { done.signal() }
done.wait()
if writer.status != .completed {
    fputs("Matte write failed: \(writer.error?.localizedDescription ?? "unknown")\n", stderr)
    exit(1)
}
