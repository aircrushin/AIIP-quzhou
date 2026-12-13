// Local face measurements only. Input = full original or a 75-frame trial export.
import AVFoundation
import Foundation
import Vision

func scan(_ file: String, from: Int, count: Int) throws -> [[[String: [[Double]]]]] {
    let asset = AVURLAsset(url: URL(fileURLWithPath: file))
    let reader = try AVAssetReader(asset: asset)
    guard let track = asset.tracks(withMediaType: .video).first else { throw NSError(domain: "missing video", code: 1) }
    let frames = AVAssetReaderTrackOutput(track: track, outputSettings: [kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA])
    reader.add(frames)
    guard reader.startReading() else { throw NSError(domain: "read", code: 2) }
    var rows = [[[String: [[Double]]]]]()
    var idx = -1
    while rows.count < count, let sample = frames.copyNextSampleBuffer() {
        idx += 1
        if idx < from { continue }
        try autoreleasepool {
            guard let pixels = CMSampleBufferGetImageBuffer(sample) else { throw NSError(domain: "frame", code: 3) }
            let sz = CGSize(width: CVPixelBufferGetWidth(pixels), height: CVPixelBufferGetHeight(pixels))
            let req = VNDetectFaceLandmarksRequest()
            try VNImageRequestHandler(cvPixelBuffer: pixels, options: [:]).perform([req])
            let faces: [[String: [[Double]]]] = (req.results ?? []).compactMap { obs in
                guard let f = obs.landmarks else { return nil }
                let parts = ["left":f.leftEye, "right":f.rightEye, "brow1":f.leftEyebrow, "brow2":f.rightEyebrow, "nose":f.nose, "crest":f.noseCrest, "jaw":f.faceContour, "outer":f.outerLips, "inner":f.innerLips]
                return parts.mapValues { loc in
                    (loc?.pointsInImage(imageSize: sz) ?? []).map { [Double($0.x), Double(sz.height - $0.y)] }
                }
            }
            rows.append(faces)
        }
    }
    reader.cancelReading()
    guard rows.count == count else { throw NSError(domain: "truncated", code: 4) }
    return rows
}
let args = CommandLine.arguments
let rows = try scan(args[1], from: Int(args[2])!, count: args.count > 4 ? Int(args[4])! : 75)
try JSONSerialization.data(withJSONObject: rows).write(to: URL(fileURLWithPath: args[3]), options: .atomic)
print("frames:", rows.count, "single face:", rows.filter { $0.count == 1 }.count)
