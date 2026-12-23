// Reads a picture with Apple Vision. Runs on this Mac: no key, no network.
//
//   read page <picture> <out.json>
//   read crop <picture> <degrees> <x> <y> <w> <h> <scale> <out.png>
//
// "page" saves every piece of text with its position and confidence.
// "crop" turns the picture straight, cuts one row out and enlarges it.
// Positions are in pixels from the top left corner.
import AppKit
import Vision

func fail(_ message: String) -> Never {
    FileHandle.standardError.write((message + "\n").data(using: .utf8)!)
    exit(1)
}

func load(_ path: String) -> CGImage {
    guard let source = CGImageSourceCreateWithURL(URL(fileURLWithPath: path) as CFURL, nil),
          let image = CGImageSourceCreateImageAtIndex(source, 0, nil) else { fail("cannot open \(path)") }
    return image
}

func readPage(_ path: String, _ out: String) throws {
    let image = load(path)
    let w = Double(image.width), h = Double(image.height)
    func box(_ r: CGRect) -> [Double] {
        [r.minX * w, (1 - r.maxY) * h, r.width * w, r.height * h].map { ($0 * 10).rounded() / 10 }
    }
    let request = VNRecognizeTextRequest()
    request.recognitionLevel = .accurate
    request.usesLanguageCorrection = false   // a dictionary must not "fix" numbers
    request.automaticallyDetectsLanguage = false
    request.recognitionLanguages = ["en-US"]
    try VNImageRequestHandler(cgImage: image).perform([request])

    var pieces: [[String: Any]] = []
    for seen in request.results ?? [] {
        guard let best = seen.topCandidates(1).first else { continue }
        var words: [[String: Any]] = []
        for part in best.string.split(separator: " ") {
            let range = part.startIndex..<part.endIndex
            guard let place = try best.boundingBox(for: range) else { continue }
            words.append(["text": String(part), "box": box(place.boundingBox)])
        }
        pieces.append(["text": best.string, "box": box(seen.boundingBox), "words": words,
                       "confidence": (Double(best.confidence) * 100).rounded() / 100])
    }
    let result: [String: Any] = [
        "engine": "Apple Vision, text revision \(request.revision), macOS \(ProcessInfo.processInfo.operatingSystemVersionString)",
        "width": image.width, "height": image.height, "pieces": pieces]
    let data = try JSONSerialization.data(withJSONObject: result, options: [.prettyPrinted, .sortedKeys])
    try data.write(to: URL(fileURLWithPath: out))
}

func crop(_ path: String, _ n: [Double], _ out: String) throws {
    let image = load(path)
    let (degrees, x, y, w, h, scale) = (n[0], n[1], n[2], n[3], n[4], n[5])
    let width = Int(w * scale), height = Int(h * scale)
    guard let c = CGContext(data: nil, width: width, height: height, bitsPerComponent: 8, bytesPerRow: 0,
                            space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0) else { fail("no canvas") }
    c.interpolationQuality = .high
    c.setFillColor(gray: 1, alpha: 1)
    c.fill(CGRect(x: 0, y: 0, width: width, height: height))
    // Work with y going down, then turn about the top left corner of the page.
    c.translateBy(x: 0, y: CGFloat(height)); c.scaleBy(x: scale, y: -scale)
    c.translateBy(x: -x, y: -y)
    c.rotate(by: -degrees * .pi / 180)
    c.translateBy(x: 0, y: CGFloat(image.height)); c.scaleBy(x: 1, y: -1)
    c.draw(image, in: CGRect(x: 0, y: 0, width: image.width, height: image.height))
    guard let cut = c.makeImage(),
          let png = NSBitmapImageRep(cgImage: cut).representation(using: .png, properties: [:]) else { fail("no crop") }
    try png.write(to: URL(fileURLWithPath: out))
}

let a = CommandLine.arguments
if a.count == 4, a[1] == "page" {
    try readPage(a[2], a[3])
} else if a.count == 10, a[1] == "crop" {
    let numbers = a[3...8].compactMap(Double.init)
    if numbers.count != 6 { fail("crop needs six numbers") }
    try crop(a[2], numbers, a[9])
} else {
    fail("usage: read page <picture> <out.json> | read crop <picture> <degrees> <x> <y> <w> <h> <scale> <out.png>")
}
