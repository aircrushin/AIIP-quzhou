import Foundation
import Vision
import CoreImage
import AVFoundation
import ImageIO
import UniformTypeIdentifiers

// Run entirely on this Mac. One mask and one mouth bounding box per original frame.
let root=URL(fileURLWithPath:FileManager.default.currentDirectoryPath)
let output=root.appendingPathComponent("work")
let ctx=CIContext(options:[.cacheIntermediates:false])
let fm=FileManager.default
func extract(_ key:String) throws {
    let path=root.appendingPathComponent("../assets/avatar/actions/action_\(key)_25fps.mp4").standardizedFileURL
    let dir=output.appendingPathComponent(key)
    try fm.createDirectory(at:dir,withIntermediateDirectories:true)
    let movie=AVURLAsset(url:path)
    let rd=try AVAssetReader(asset:movie)
    guard let track=movie.tracks(withMediaType:.video).first else {throw NSError(domain:"missing video",code:1)}
    let stream=AVAssetReaderTrackOutput(track:track,outputSettings:[kCVPixelBufferPixelFormatTypeKey as String:kCVPixelFormatType_32BGRA])
    rd.add(stream);rd.startReading()
    let mask=VNGeneratePersonSegmentationRequest();mask.qualityLevel = .accurate
    mask.outputPixelFormat=kCVPixelFormatType_OneComponent8
    let handler=VNSequenceRequestHandler()
    var i=0, boxes=[[Double]]()
    while let frame=stream.copyNextSampleBuffer(){
        try autoreleasepool {
            let buffer=CMSampleBufferGetImageBuffer(frame)!
            let w=CVPixelBufferGetWidth(buffer),h=CVPixelBufferGetHeight(buffer)
            try handler.perform([mask],on:buffer)
            guard let buf=mask.results?.first?.pixelBuffer else {throw NSError(domain:"no matte",code:2)}
            let im=CIImage(cvPixelBuffer:buf)
            try ctx.writePNGRepresentation(of:im,to:dir.appendingPathComponent(String(format:"%03d.png",i)),format:.L8,colorSpace:CGColorSpaceCreateDeviceGray())
            let face=VNDetectFaceLandmarksRequest()
            var box=[Double]()
            if (try? VNImageRequestHandler(cvPixelBuffer:buffer,options:[:]).perform([face])) != nil, let person=face.results?.first, let marks=person.landmarks {
                for region in [marks.outerLips,marks.innerLips] {
                    if let pts=region?.pointsInImage(imageSize:CGSize(width:w,height:h)), pts.count>0 {
                        let xs=pts.map{Double($0.x)}, ys=pts.map{Double(h)-Double($0.y)}
                        box += [xs.min()!,ys.min()!,xs.max()!,ys.max()!]
                    }
                }
            }
            boxes.append(box); i += 1
        }
    }
    try JSONSerialization.data(withJSONObject:boxes).write(to:dir.appendingPathComponent("mouth.json"))
    print(key,i,"frames, lips:",boxes.filter{$0.count==8}.count)
}
for key in CommandLine.arguments.dropFirst() { try extract(key) }
