import Foundation

public extension UsageMetric {
    var displayValue: String {
        value.map { "\($0) \(unit)" } ?? "未取得"
    }

    var compactDisplayValue: String {
        guard let value else { return "未取得" }
        guard let number = Double(value), number.isFinite else { return displayValue }
        switch unit {
        case "%":
            guard let percent = Int(exactly: number.rounded()) else { return displayValue }
            return "\(percent)%"
        case "USD":
            return String(format: "$%.2f", locale: Locale(identifier: "en_US_POSIX"), number)
        case "JPY":
            return "¥" + number.rounded().formatted(.number.locale(Locale(identifier: "en_US")))
        default:
            return displayValue
        }
    }

    var quotaProgress: Double? {
        guard kind == .quota, unit == "%", let value, let percent = Double(value),
              percent.isFinite else { return nil }
        return min(1, max(0, percent / 100))
    }

    func resetCountdown(now: Date = Date()) -> String? {
        guard let resetsAt else { return nil }
        let minutes = Int(ceil(resetsAt.timeIntervalSince(now) / 60))
        if minutes <= 0 { return "リセット予定時刻経過" }
        if minutes < 60 { return "あと\(minutes)分" }
        return "あと\(minutes / 60)時間\(minutes % 60)分"
    }

    func compactResetCountdown(now: Date = Date()) -> String? {
        guard let resetsAt else { return nil }
        let minutes = Int(ceil(resetsAt.timeIntervalSince(now) / 60))
        if minutes <= 0 { return "まもなくリセット" }
        if minutes < 60 { return "あと\(minutes)分" }
        if minutes < 1440 {
            let hours = minutes / 60
            let remainder = minutes % 60
            return remainder == 0 ? "あと\(hours)時間" : "あと\(hours)時間\(remainder)分"
        }
        let days = minutes / 1440
        let hours = (minutes % 1440) / 60
        return hours == 0 ? "あと\(days)日" : "あと\(days)日\(hours)時間"
    }
}
