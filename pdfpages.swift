// Renders every page of a PDF to PNG with Apple's PDFKit (built into macOS, nothing to install).
// swift pdfpages.swift <file.pdf> <out folder>   → prints one PNG path per page
import AppKit
import PDFKit

let args = CommandLine.arguments
guard args.count == 3, let doc = PDFDocument(url: URL(fileURLWithPath: args[1])) else {
    FileHandle.standardError.write("Can't open the PDF: \(args.dropFirst().first ?? "")\n".data(using: .utf8)!)
    exit(1)
}
let out = URL(fileURLWithPath: args[2], isDirectory: true)
try FileManager.default.createDirectory(at: out, withIntermediateDirectories: true)
for i in 0..<doc.pageCount {
    guard let page = doc.page(at: i) else { continue }
    let box = page.bounds(for: .mediaBox)
    let scale = 1600 / max(box.width, box.height)  // long side 1600 px: small type stays readable
    let image = page.thumbnail(of: NSSize(width: box.width * scale, height: box.height * scale), for: .mediaBox)
    guard let tiff = image.tiffRepresentation, let bitmap = NSBitmapImageRep(data: tiff),
          let png = bitmap.representation(using: .png, properties: [:]) else { continue }
    let file = out.appendingPathComponent(String(format: "page-%02d.png", i + 1))
    try png.write(to: file)
    print(file.path)
}
