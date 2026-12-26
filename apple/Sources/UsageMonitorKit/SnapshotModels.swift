import Foundation

public struct UsageSnapshot: Codable, Identifiable, Sendable {
    public let version: Int
    public let accounts: [UsageAccount]
    public var id: Int { version }

    public static func decode(_ data: Data) throws -> Self {
        let decoder = JSONDecoder()
        decoder.dateDecodingStrategy = .custom { decoder in
            let container = try decoder.singleValueContainer()
            let text = try container.decode(String.self)
            let parser = ISO8601DateFormatter()
            if let date = parser.date(from: text) { return date }
            parser.formatOptions.insert(.withFractionalSeconds)
            guard let date = parser.date(from: text) else {
                throw DecodingError.dataCorruptedError(in: container, debugDescription: "Invalid UTC date")
            }
            return date
        }
        let snapshot = try decoder.decode(Self.self, from: data)
        guard snapshot.version == 1 else { throw URLError(.cannotParseResponse) }
        return snapshot
    }
}

public struct UsageAccount: Codable, Identifiable, Sendable {
    public let id: String
    public let name: String
    public let metrics: [UsageMetric]
}

public struct UsageMetric: Codable, Identifiable, Sendable {
    public let id: String
    public let label: String
    public let kind: MetricKind
    public let value: String?
    public let unit: String
    public let observedAt: Date?
    public let resetsAt: Date?

    enum CodingKeys: String, CodingKey {
        case id, label, kind, value, unit
        case observedAt = "observed_at"
        case resetsAt = "resets_at"
    }
}

public enum MetricKind: String, Codable, Identifiable, Sendable {
    case quota, balance, budget, cost, credits, requests, tokens, custom
    case estimatedBalance = "estimated_balance"
    public var id: String { rawValue }

    public init(from decoder: Decoder) throws {
        let value = try decoder.singleValueContainer().decode(String.self)
        self = Self(rawValue: value) ?? .custom
    }
}

public struct CachedSnapshot: Codable, Sendable {
    public let snapshot: UsageSnapshot
    public let fetchedAt: Date

    public init(snapshot: UsageSnapshot, fetchedAt: Date) {
        self.snapshot = snapshot
        self.fetchedAt = fetchedAt
    }

    public func isStale(now: Date = Date(), maxAge: TimeInterval = 1800) -> Bool {
        now.timeIntervalSince(fetchedAt) >= maxAge
    }
}
