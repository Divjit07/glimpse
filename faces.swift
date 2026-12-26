// Reads every face in a picture with Apple's Vision framework (built into macOS, nothing to install).
// swift faces.swift < paths   (one image path per line) → one JSON line per image, in the same order:
// {"image": path, "faces": [{"box": [x, y, w, h], "yaw": deg, "pitch": deg, "roll": deg, "quality": 0-1, "gaze": [dx, dy]}]}
// box: shares of the picture from its top left. yaw/pitch: the head's turn (0, 0 = facing the lens).
// gaze: where the pupils sit in the eyes, as a share of the eye's width and height from its centre (null if not found).
import Foundation
import ImageIO
import Vision

func degrees(_ n: NSNumber?) -> Any { n.map { $0.doubleValue * 180 / .pi } ?? NSNull() }

func pupilOffset(_ eye: VNFaceLandmarkRegion2D?, _ pupil: VNFaceLandmarkRegion2D?) -> (Double, Double)? {
    guard let e = eye?.normalizedPoints, e.count > 2, let p = pupil?.normalizedPoints.first else { return nil }
    let xs = e.map { Double($0.x) }, ys = e.map { Double($0.y) }
    let w = xs.max()! - xs.min()!, h = ys.max()! - ys.min()!
    guard w > 0, h > 0 else { return nil }
    return ((Double(p.x) - (xs.max()! + xs.min()!) / 2) / w, ((ys.max()! + ys.min()!) / 2 - Double(p.y)) / h)
}

func gaze(_ marks: VNFaceLandmarks2D?) -> Any {
    let both = [pupilOffset(marks?.leftEye, marks?.leftPupil), pupilOffset(marks?.rightEye, marks?.rightPupil)].compactMap { $0 }
    guard !both.isEmpty else { return NSNull() }
    return [both.map { $0.0 }.reduce(0, +) / Double(both.count), both.map { $0.1 }.reduce(0, +) / Double(both.count)]
}

func nearest(_ face: VNFaceObservation, in list: [VNFaceObservation]) -> VNFaceObservation? {
    list.min { a, b in
        abs(a.boundingBox.midX - face.boundingBox.midX) + abs(a.boundingBox.midY - face.boundingBox.midY)
            < abs(b.boundingBox.midX - face.boundingBox.midX) + abs(b.boundingBox.midY - face.boundingBox.midY)
    }
}

func read(_ path: String) -> [[String: Any]] {
    guard let src = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(src, 0, nil) else { return [] }
    let handler = VNImageRequestHandler(cgImage: image)
    let rects = VNDetectFaceRectanglesRequest()
    rects.revision = VNDetectFaceRectanglesRequestRevision3  // the revision that gives pitch as well as yaw and roll
    try? handler.perform([rects])
    let found = rects.results ?? []
    guard !found.isEmpty else { return [] }
    let marks = VNDetectFaceLandmarksRequest(), quality = VNDetectFaceCaptureQualityRequest()
    marks.inputFaceObservations = found
    quality.inputFaceObservations = found
    try? handler.perform([marks, quality])
    return found.map { f in
        let b = f.boundingBox  // Vision measures from the bottom left
        return ["box": [b.minX, 1 - b.maxY, b.width, b.height], "yaw": degrees(f.yaw), "pitch": degrees(f.pitch),
                "roll": degrees(f.roll), "gaze": gaze(nearest(f, in: marks.results ?? [])?.landmarks),
                "quality": nearest(f, in: quality.results ?? [])?.faceCaptureQuality.map { Double($0) } ?? NSNull()]
    }
}

while let line = readLine() {
    let path = line.trimmingCharacters(in: .whitespacesAndNewlines)
    guard !path.isEmpty else { continue }
    let row: [String: Any] = ["image": path, "faces": read(path)]
    if let data = try? JSONSerialization.data(withJSONObject: row), let text = String(data: data, encoding: .utf8) {
        print(text)
        fflush(stdout)
    }
}
