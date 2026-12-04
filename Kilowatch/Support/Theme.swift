import SwiftUI
import UIKit

/// Design tokens shared with the Kilowatch web page (web/index.html).
/// Names and hex values mirror its CSS custom properties, light and dark.
enum KW {
    static let bg = Color(light: 0xF6F7F9, dark: 0x0E1013)
    static let surface = Color(light: 0xFFFFFF, dark: 0x161A1F)
    static let ink = Color(light: 0x0D0F12, dark: 0xF1F3F6)
    static let ink2 = Color(light: 0x3B4049, dark: 0xC9CED6)
    static let muted = Color(light: 0x646B77, dark: 0x98A0AC)
    static let line = Color(light: 0xE3E6EB, dark: 0x2A2F37)
    static let soft = Color(light: 0xEEF1F5, dark: 0x1E232A)
    static let accent = Color(light: 0x3B5BFD, dark: 0x7D92FF)
    static let accentSoft = Color(light: 0xE9EDFF, dark: 0x1F2647)
    static let good = Color(light: 0x1D8A4E, dark: 0x45C07E)
    static let goodSoft = Color(light: 0xE3F4EA, dark: 0x15301F)
    static let warn = Color(light: 0xA45F00, dark: 0xE5A84A)
    static let warnSoft = Color(light: 0xFFF1D6, dark: 0x33270F)
    static let bad = Color(light: 0xD63A3F, dark: 0xFF6E73)
    static let badSoft = Color(light: 0xFCE8E8, dark: 0x3A1A1C)
    static let band = Color(light: 0xDCE3FF, dark: 0x26305C)
    static let bolt = Color(light: 0xFFD43B, dark: 0xFFD43B)
}

extension Color {
    init(light: UInt32, dark: UInt32) {
        self.init(uiColor: UIColor { traits in
            UIColor(hex: traits.userInterfaceStyle == .dark ? dark : light)
        })
    }
}

extension UIColor {
    convenience init(hex: UInt32) {
        self.init(red: CGFloat((hex >> 16) & 0xFF) / 255,
                  green: CGFloat((hex >> 8) & 0xFF) / 255,
                  blue: CGFloat(hex & 0xFF) / 255,
                  alpha: 1)
    }
}

/// The lightning bolt from the Kilowatch mark, drawn on a 16-unit grid.
struct BoltShape: Shape {
    func path(in rect: CGRect) -> Path {
        let s = min(rect.width, rect.height) / 16
        let points: [(CGFloat, CGFloat)] = [(9.2, 1.5), (3.6, 9), (7.5, 9), (6.6, 14.5), (12.4, 7), (8.5, 7)]
        var path = Path()
        for (index, p) in points.enumerated() {
            let point = CGPoint(x: rect.minX + p.0 * s, y: rect.minY + p.1 * s)
            if index == 0 { path.move(to: point) } else { path.addLine(to: point) }
        }
        path.closeSubpath()
        return path
    }
}

/// Rounded square with the bolt: the brand mark used on web and in the app.
struct BrandMark: View {
    var size: CGFloat = 30

    var body: some View {
        RoundedRectangle(cornerRadius: size * 0.3, style: .continuous)
            .fill(KW.ink)
            .frame(width: size, height: size)
            .overlay(BoltShape().fill(KW.bolt).frame(width: size * 16 / 30, height: size * 16 / 30))
            .accessibilityHidden(true)
    }
}

/// White card with a hairline border and soft shadow.
struct KWCard: ViewModifier {
    var padding: CGFloat = 20

    func body(content: Content) -> some View {
        content
            .padding(padding)
            .frame(maxWidth: .infinity, alignment: .leading)
            .background(KW.surface, in: RoundedRectangle(cornerRadius: 18, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 18, style: .continuous).stroke(KW.line, lineWidth: 1))
            .shadow(color: .black.opacity(0.06), radius: 12, x: 0, y: 6)
    }
}

/// Bordered input field background.
struct KWField: ViewModifier {
    func body(content: Content) -> some View {
        content
            .background(KW.surface, in: RoundedRectangle(cornerRadius: 12, style: .continuous))
            .overlay(RoundedRectangle(cornerRadius: 12, style: .continuous).stroke(KW.line, lineWidth: 1))
    }
}

extension View {
    func kwCard(padding: CGFloat = 20) -> some View { modifier(KWCard(padding: padding)) }
    func kwField() -> some View { modifier(KWField()) }
}
