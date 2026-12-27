// Draws the app icon: a trail of steps climbing to a marker.
// Usage: swift mac/make-icon.swift out.png
import AppKit

let size = 1024
let context = CGContext(data: nil, width: size, height: size, bitsPerComponent: 8, bytesPerRow: 0,
                        space: CGColorSpace(name: CGColorSpace.sRGB)!,
                        bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!

func color(_ hex: Int, _ alpha: CGFloat = 1) -> CGColor {
    CGColor(srgbRed: CGFloat(hex >> 16 & 255) / 255, green: CGFloat(hex >> 8 & 255) / 255,
            blue: CGFloat(hex & 255) / 255, alpha: alpha)
}

// The rounded square of the macOS icon grid.
let tile = CGPath(roundedRect: CGRect(x: 100, y: 100, width: 824, height: 824),
                  cornerWidth: 186, cornerHeight: 186, transform: nil)
context.saveGState()
context.addPath(tile)
context.clip()
let gradient = CGGradient(colorsSpace: nil, colors: [color(0x0B1F33), color(0x0F5C63)] as CFArray,
                          locations: [0, 1])!
context.drawLinearGradient(gradient, start: CGPoint(x: 100, y: 100), end: CGPoint(x: 924, y: 924), options: [])
context.restoreGState()

// The trail: dots along an S curve, growing as they climb.
let points = [CGPoint(x: 262, y: 262), CGPoint(x: 660, y: 270), CGPoint(x: 310, y: 690), CGPoint(x: 700, y: 706)]
func along(_ t: CGFloat) -> CGPoint {
    let u = 1 - t
    let w = [u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t]
    return CGPoint(x: zip(w, points).reduce(0) { $0 + $1.0 * $1.1.x },
                   y: zip(w, points).reduce(0) { $0 + $1.0 * $1.1.y })
}
func dot(_ centre: CGPoint, _ radius: CGFloat, _ fill: CGColor) {
    context.setFillColor(fill)
    context.fillEllipse(in: CGRect(x: centre.x - radius, y: centre.y - radius, width: radius * 2, height: radius * 2))
}
// Placed by distance along the curve, so the spacing is even and the last one stops short of the marker.
let samples = (0...1000).map { along(CGFloat($0) / 1000) }
var travelled: [CGFloat] = [0]
for (a, b) in zip(samples, samples.dropFirst()) { travelled.append(travelled.last! + hypot(b.x - a.x, b.y - a.y)) }
let count = 7
let span = travelled.last! - 168
for i in 0..<count {
    let f = CGFloat(i) / CGFloat(count - 1)
    let index = travelled.firstIndex { $0 >= span * f }!
    dot(samples[index], 22 + 18 * f, color(0x7FE3C8, 0.45 + 0.55 * f))
}

// The marker at the end: where you are on the trail.
let end = along(1)
dot(end, 104, color(0xFFC857))
dot(end, 46, color(0x0F4A57))

let image = NSBitmapImageRep(cgImage: context.makeImage()!)
try image.representation(using: .png, properties: [:])!.write(to: URL(filePath: CommandLine.arguments[1]))
