import SwiftUI
import WidgetKit
import UsageMonitorKit

@main
struct UsageMonitorApp: App {
    var body: some Scene {
        #if os(macOS)
        MenuBarExtra("Usage Monitor", systemImage: "chart.bar") {
            Dashboard().frame(width: 350, height: 450)
        }
        .menuBarExtraStyle(.window)
        #else
        WindowGroup { Dashboard() }
        #endif
    }
}

private struct Dashboard: View {
    @State private var address = ""
    @State private var token = ""
    @State private var cached: CachedSnapshot?
    @State private var offline = false
    @State private var loading = false
    @State private var message: String?

    var body: some View {
        VStack(alignment: .leading) {
            HStack {
                Text("Usage Monitor").font(.headline)
                Spacer()
                Button("更新") { Task { await refresh() } }
                    .disabled(loading)
            }
            if let message { Text(message).foregroundStyle(.red) }
            if let cached {
                TimelineView(.periodic(from: .now, by: 60)) { clock in
                    HStack {
                        if offline || cached.isStale(now: clock.date) {
                            Text("古い値").foregroundStyle(.orange)
                        }
                        Text("最終取得 \(cached.fetchedAt.formatted())")
                    }
                    .font(.caption)
                    List(cached.snapshot.accounts.filter { !$0.metrics.isEmpty }) { account in
                        Section(account.name) {
                            ForEach(account.metrics) { metric in
                                VStack(alignment: .leading) {
                                    HStack {
                                        Text(metric.label)
                                        Spacer()
                                        Text(metric.compactDisplayValue).monospacedDigit()
                                    }
                                    if let progress = metric.quotaProgress {
                                        ProgressView(value: progress)
                                    }
                                    if let reset = metric.compactResetCountdown(now: clock.date) {
                                        Text(reset).font(.caption).monospacedDigit()
                                    }
                                }
                            }
                        }
                    }
                }
            }
            Spacer(minLength: 0)
            TextField("https://…ts.net", text: $address)
                .autocorrectionDisabled()
            SecureField("閲覧トークン", text: $token)
            Button("保存して更新") {
                Task { await refresh(save: true) }
            }
            .disabled(loading)
        }
        .textFieldStyle(.roundedBorder)
        .padding()
        .task {
            if let client = SnapshotClient.saved() {
                address = client.baseURL.absoluteString
                token = client.token
                cached = client.store.load()
                await refresh()
            }
        }
    }

    @MainActor
    private func refresh(save: Bool = false) async {
        guard !loading else { return }
        loading = true
        defer { loading = false }
        message = nil
        var client = SnapshotClient.saved()
        if save {
            do {
                guard let url = URL(string: address) else { throw URLError(.badURL) }
                if client?.baseURL != url || client?.token != token {
                    let updated = try SnapshotClient(baseURL: url, token: token)
                    try updated.saveConnection()
                    client = updated
                    cached = nil
                }
            } catch {
                message = "HTTPS URL・トークン・共有設定を確認してください"
                return
            }
        }
        guard let client else {
            message = "接続設定を保存してください"
            return
        }
        do {
            let result = try await client.fetch()
            cached = result.cached
            offline = result.isOfflineFallback
        } catch {
            offline = true
            message = "取得できませんでした"
        }
        WidgetCenter.shared.reloadAllTimelines()
    }
}
