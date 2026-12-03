// Đọc chữ từ PDF hoặc ảnh bằng công cụ có sẵn của macOS (PDFKit + Vision), không cần mạng.
//   swift cong-cu/doc-chu.swift <file.pdf|file.png|file.jpg>
// PDF có chữ: lấy chữ trực tiếp. Trang PDF dạng scan và ảnh: nhận dạng chữ (OCR) tiếng Việt.
import AppKit
import PDFKit
import Vision

func ocr(_ img: CGImage) -> [String] {
    let req = VNRecognizeTextRequest()
    req.recognitionLevel = .accurate
    req.usesLanguageCorrection = true
    req.recognitionLanguages = ["vi-VT", "en-US"]
    try? VNImageRequestHandler(cgImage: img, options: [:]).perform([req])
    let obs = (req.results ?? []).compactMap { o -> (CGRect, String)? in
        guard let t = o.topCandidates(1).first?.string else { return nil }
        return (o.boundingBox, t)
    }
    // ghép các mảnh cùng một dòng (bảng nhiều cột) theo toạ độ, đọc từ trên xuống, trái sang phải
    var rows: [(lo: CGFloat, hi: CGFloat, items: [(CGFloat, String)])] = []
    for (b, t) in obs.sorted(by: { $0.0.midY > $1.0.midY }) {
        // cùng hàng nếu chồng nhau theo chiều dọc ít nhất 40% chiều cao mảnh thấp hơn
        if let i = rows.firstIndex(where: { r in
            let ov = min(r.hi, b.maxY) - max(r.lo, b.minY)
            return ov > 0.4 * min(r.hi - r.lo, b.height)
        }) {
            rows[i].items.append((b.minX, t))
        } else {
            rows.append((b.minY, b.maxY, [(b.minX, t)]))
        }
    }
    return rows.map { $0.items.sorted { $0.0 < $1.0 }.map { $0.1 }.joined(separator: " | ") }
}

func render(_ p: PDFPage) -> CGImage? {
    let r = p.bounds(for: .mediaBox), s: CGFloat = 2.5
    let w = Int(r.width * s), h = Int(r.height * s)
    guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: 0,
                              space: CGColorSpaceCreateDeviceRGB(), bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
    ctx.setFillColor(.white); ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    ctx.scaleBy(x: s, y: s)
    p.draw(with: .mediaBox, to: ctx)
    return ctx.makeImage()
}

let path = CommandLine.arguments[1]
let url = URL(fileURLWithPath: path)
// DOC_CHU_OCR=1: nhận dạng chữ cả trang PDF có sẵn chữ (bảng đọc đúng hàng hơn), chỉ với PDF tới 8 trang
let ocrPdf = ProcessInfo.processInfo.environment["DOC_CHU_OCR"] == "1"
if let d = PDFDocument(url: url) {
    for i in 0..<d.pageCount {
        guard let p = d.page(at: i) else { continue }
        print("=== Trang \(i + 1)")
        let t = (p.string ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
        if t.count > 40 && !(ocrPdf && d.pageCount <= 8) { print(t) }
        else if let img = render(p) { print("(chữ nhận dạng từ ảnh)"); ocr(img).forEach { print($0) } }
    }
} else if let im = NSImage(contentsOf: url), let cg = im.cgImage(forProposedRect: nil, context: nil, hints: nil) {
    print("(chữ nhận dạng từ ảnh)")
    // ảnh rất dài (infographic): cắt thành nhiều đoạn chồng nhau một chút để chữ không quá nhỏ
    let w = cg.width, h = cg.height, step = Int(Double(w) * 1.3), lap = 160
    if h <= step + lap { ocr(cg).forEach { print($0) } }
    else {
        var y = 0, recent: [String] = []
        while y < h {
            let hh = min(step + lap, h - y)
            if let part = cg.cropping(to: CGRect(x: 0, y: y, width: w, height: hh)) {
                for l in ocr(part) where !recent.contains(l) {
                    print(l); recent.append(l); if recent.count > 12 { recent.removeFirst() }
                }
            }
            if y + hh >= h { break }
            y += step
        }
    }
} else {
    FileHandle.standardError.write("Không đọc được file: \(path)\n".data(using: .utf8)!)
    exit(1)
}
