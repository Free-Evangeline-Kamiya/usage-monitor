import Foundation
import Security

public struct AppGroupSnapshotStore: Sendable {
    public static let defaultGroup = "group.com.example.UsageMonitor"

    public static var group: String {
        resolveGroup(from: Bundle.main.infoDictionary)
    }

    public static var keychainAccessGroup: String {
        resolveKeychainAccessGroup(from: Bundle.main.infoDictionary)
    }

    public static func resolveGroup(from infoDictionary: [String: Any]?) -> String {
        trimmedGroup(infoDictionary?["UsageMonitorAppGroup"]) ?? defaultGroup
    }

    public static func resolveKeychainAccessGroup(from infoDictionary: [String: Any]?) -> String {
        trimmedGroup(infoDictionary?["UsageMonitorKeychainAccessGroup"]) ?? resolveGroup(from: infoDictionary)
    }

    private static func trimmedGroup(_ value: Any?) -> String? {
        guard let group = (value as? String)?.trimmingCharacters(in: .whitespacesAndNewlines),
              !group.isEmpty else { return nil }
        return group
    }

    private let key: String
    private var defaults: UserDefaults? { UserDefaults(suiteName: Self.group) }

    public init(connectionID: UUID) {
        key = "snapshot." + connectionID.uuidString
    }

    public func load() -> CachedSnapshot? {
        guard let data = defaults?.data(forKey: key) else { return nil }
        return try? JSONDecoder().decode(CachedSnapshot.self, from: data)
    }

    public func save(_ cached: CachedSnapshot) throws {
        let data = try JSONEncoder().encode(cached)
        defaults?.set(data, forKey: key)
    }
}

public struct SnapshotClient: Codable, Sendable {
    public let baseURL: URL
    public let token: String
    private let connectionID: UUID
    public var store: AppGroupSnapshotStore { .init(connectionID: connectionID) }

    public init(baseURL: URL, token: String) throws {
        guard baseURL.scheme?.lowercased() == "https", baseURL.host != nil,
              baseURL.user == nil, baseURL.password == nil, baseURL.query == nil,
              baseURL.fragment == nil, !token.isEmpty, !token.contains(where: { $0.isWhitespace })
        else { throw URLError(.badURL) }
        self.baseURL = baseURL
        self.token = token
        connectionID = UUID()
    }

    public func fetch() async throws -> (cached: CachedSnapshot, isOfflineFallback: Bool) {
        var request = URLRequest(url: baseURL.appending(path: "api/v1/snapshot"),
                                 cachePolicy: .reloadIgnoringLocalCacheData, timeoutInterval: 12)
        request.setValue("Bearer " + token, forHTTPHeaderField: "Authorization")
        do {
            let (data, response) = try await URLSession.shared.data(for: request, delegate: NoRedirect())
            guard (response as? HTTPURLResponse)?.statusCode == 200 else {
                throw URLError(.badServerResponse)
            }
            let cached = CachedSnapshot(snapshot: try UsageSnapshot.decode(data), fetchedAt: Date())
            try store.save(cached)
            return (cached, false)
        } catch {
            guard let cached = store.load() else { throw error }
            return (cached, true)
        }
    }

    private static var query: [String: Any] {
        [kSecClass as String: kSecClassGenericPassword,
         kSecAttrService as String: "UsageMonitor",
         kSecAttrAccount as String: "reader",
         kSecAttrAccessGroup as String: AppGroupSnapshotStore.keychainAccessGroup,
         kSecUseDataProtectionKeychain as String: true]
    }

    public static func saved() -> Self? {
        var query = Self.query
        query[kSecReturnData as String] = true
        var result: CFTypeRef?
        guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess,
              let data = result as? Data else { return nil }
        return try? JSONDecoder().decode(Self.self, from: data)
    }

    public func saveConnection() throws {
        let attributes: [String: Any] = [
            kSecValueData as String: try JSONEncoder().encode(self),
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
        ]
        var status = SecItemUpdate(Self.query as CFDictionary, attributes as CFDictionary)
        if status == errSecItemNotFound {
            let item = Self.query.merging(attributes) { _, new in new }
            status = SecItemAdd(item as CFDictionary, nil)
        }
        guard status == errSecSuccess else { throw NSError(domain: NSOSStatusErrorDomain, code: Int(status)) }
    }
}

private final class NoRedirect: NSObject, URLSessionTaskDelegate {
    func urlSession(_ session: URLSession, task: URLSessionTask,
                    willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest,
                    completionHandler: @escaping (URLRequest?) -> Void) {
        completionHandler(nil)
    }
}
