import XCTest
import UsageMonitorKit

final class SnapshotModelsTests: XCTestCase {
    private func example() throws -> UsageSnapshot {
        let json = """
        {"version":1,"accounts":[{"id":"demo","name":"デモ","metrics":[
          {"id":"short","label":"5時間枠","kind":"quota","value":"0","unit":"%",
           "observed_at":"2026-12-01T10:00:00Z","resets_at":"2026-12-01T12:00:00Z"},
          {"id":"month","label":"予算残額","kind":"budget","value":null,"unit":"USD",
           "observed_at":null}
        ]}]}
        """
        return try UsageSnapshot.decode(Data(json.utf8))
    }

    func testAppGroupFormats() {
        for group in ["group.com.example.ios", "TEAM.com.example.mac"] {
            XCTAssertEqual(AppGroupSnapshotStore.resolveGroup(from: [
                "UsageMonitorAppGroup": " \t\(group)\n"
            ]), group)
        }
    }

    func testAppGroupFallback() {
        let inputs: [[String: Any]?] = [
            nil, [:], ["UsageMonitorAppGroup": ""],
            ["UsageMonitorAppGroup": " \n"], ["UsageMonitorAppGroup": 123]
        ]
        XCTAssertEqual(AppGroupSnapshotStore.defaultGroup, "group.com.example.UsageMonitor")
        for input in inputs {
            XCTAssertEqual(AppGroupSnapshotStore.resolveGroup(from: input), AppGroupSnapshotStore.defaultGroup)
        }
    }

    func testKeychainAccessGroupOverrideAndFallback() {
        var info: [String: Any] = ["UsageMonitorAppGroup": " TEAM.com.example.mac\n"]
        XCTAssertEqual(AppGroupSnapshotStore.resolveKeychainAccessGroup(from: info), "TEAM.com.example.mac")
        info["UsageMonitorKeychainAccessGroup"] = " TEAM.com.example.keys\n"
        XCTAssertEqual(AppGroupSnapshotStore.resolveKeychainAccessGroup(from: info), "TEAM.com.example.keys")
        for value in ["", " \n", 123] as [Any] {
            info["UsageMonitorKeychainAccessGroup"] = value
            XCTAssertEqual(AppGroupSnapshotStore.resolveKeychainAccessGroup(from: info), "TEAM.com.example.mac")
        }
        XCTAssertEqual(AppGroupSnapshotStore.resolveKeychainAccessGroup(from: nil), AppGroupSnapshotStore.defaultGroup)
    }

    func testDecode() throws {
        let snapshot = try example()
        XCTAssertEqual(snapshot.version, 1)
        let account = try XCTUnwrap(snapshot.accounts.first)
        XCTAssertEqual(account.name, "デモ")
        let quota = try XCTUnwrap(account.metrics.first)
        XCTAssertEqual(quota.kind, .quota)
        let start = try XCTUnwrap(quota.observedAt)
        XCTAssertEqual(quota.resetsAt, start.addingTimeInterval(7200))
    }

    func testZeroAndMissing() throws {
        let account = try XCTUnwrap(example().accounts.first)
        let zero = try XCTUnwrap(account.metrics.first)
        let missing = try XCTUnwrap(account.metrics.last)
        XCTAssertEqual(zero.value, "0")
        XCTAssertEqual(zero.displayValue, "0 %")
        XCTAssertEqual(zero.quotaProgress, 0)
        XCTAssertNil(missing.value)
        XCTAssertNil(missing.observedAt)
        XCTAssertNil(missing.resetsAt)
        XCTAssertEqual(missing.displayValue, "未取得")
    }

    func testCompactDisplayValue() throws {
        for (value, unit, expected) in [
            ("95.0", "%", "95%"), ("81.97", "%", "82%"), ("100.00", "%", "100%"),
            ("0", "%", "0%"), ("9.77", "USD", "$9.77"), ("2", "USD", "$2.00"),
            ("3000", "JPY", "¥3,000"), ("12.6", "JPY", "¥13"),
            ("NaN", "%", "NaN %"), ("42", "tokens", "42 tokens")
        ] {
            let json = """
            {"id":"test","label":"test","kind":"custom","value":"\(value)","unit":"\(unit)"}
            """
            let metric = try JSONDecoder().decode(UsageMetric.self, from: Data(json.utf8))
            XCTAssertEqual(metric.compactDisplayValue, expected)
        }
        let missing = try XCTUnwrap(example().accounts.first?.metrics.last)
        XCTAssertEqual(missing.compactDisplayValue, "未取得")
    }

    func testCompactResetCountdown() throws {
        let account = try XCTUnwrap(example().accounts.first)
        let metric = try XCTUnwrap(account.metrics.first)
        let reset = try XCTUnwrap(metric.resetsAt)
        for (minutes, expected) in [
            (-1, "まもなくリセット"), (0, "まもなくリセット"), (59, "あと59分"),
            (60, "あと1時間"), (125, "あと2時間5分"), (1439, "あと23時間59分"),
            (1440, "あと1日"), (159 * 60 + 41, "あと6日15時間")
        ] {
            let now = reset.addingTimeInterval(-Double(minutes) * 60)
            XCTAssertEqual(metric.compactResetCountdown(now: now), expected)
        }
        XCTAssertNil(account.metrics.last?.compactResetCountdown(now: reset))
    }

    func testStaleBoundary() throws {
        let date = Date(timeIntervalSince1970: 1000)
        let cached = CachedSnapshot(snapshot: try example(), fetchedAt: date)
        XCTAssertFalse(cached.isStale(now: date.addingTimeInterval(59), maxAge: 60))
        XCTAssertTrue(cached.isStale(now: date.addingTimeInterval(60), maxAge: 60))
    }
}
