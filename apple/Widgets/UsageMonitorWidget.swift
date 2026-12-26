import SwiftUI
import WidgetKit
import UsageMonitorKit

private struct Entry: TimelineEntry {
    let date: Date
    let cached: CachedSnapshot?
    let offline: Bool
}

private struct Provider: TimelineProvider {
    func placeholder(in context: Context) -> Entry {
        Entry(date: Date(), cached: nil, offline: false)
    }

    func getSnapshot(in context: Context, completion: @escaping (Entry) -> Void) {
        completion(Entry(date: Date(), cached: SnapshotClient.saved()?.store.load(), offline: false))
    }

    func getTimeline(in context: Context, completion: @escaping (Timeline<Entry>) -> Void) {
        Task {
            let result = try? await SnapshotClient.saved()?.fetch()
            let now = Date()
            let entry = Entry(date: now, cached: result?.cached, offline: result?.isOfflineFallback ?? true)
            var entries = [entry]
            if let cached = entry.cached, !entry.offline {
                entries.append(Entry(date: cached.fetchedAt.addingTimeInterval(1800),
                                     cached: cached, offline: false))
            }
            completion(Timeline(entries: entries, policy: .after(now.addingTimeInterval(900))))
        }
    }
}

private struct MetricRow: Identifiable {
    let account: UsageAccount
    let metric: UsageMetric
    var id: [String] { [account.id, metric.id] }
}

private struct UsageView: View {
    @Environment(\.widgetFamily) private var family
    let entry: Entry

    var body: some View {
        Group {
            if let cached = entry.cached {
                let rows = cached.snapshot.accounts.flatMap { account in
                    account.metrics.map { MetricRow(account: account, metric: $0) }
                }
                if rows.isEmpty {
                    prompt
                } else {
                    metrics(rows, cached: cached)
                }
            } else {
                prompt
            }
        }
        .containerBackground(.background, for: .widget)
    }

    private var prompt: some View {
        VStack(spacing: 6) {
            Text("Usage Monitor").font(.headline)
            Text("アプリで接続設定を保存してください")
                .font(.caption)
                .foregroundStyle(.secondary)
                .multilineTextAlignment(.center)
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
    }

    private func metrics(_ rows: [MetricRow], cached: CachedSnapshot) -> some View {
        let candidates = family == .systemSmall ? rows.prefix(2) : rows[...]
        let quotas = candidates.filter { $0.metric.quotaProgress != nil }
        let balances = candidates.filter { $0.metric.quotaProgress == nil }
        let quotaLimit = family == .systemLarge ? (balances.isEmpty ? 6 : 5) : (balances.isEmpty ? 3 : 2)
        let visibleQuotas = quotas.prefix(quotaLimit)
        let balanceLimit = family == .systemLarge ? 2 : 3 - visibleQuotas.count

        return VStack(alignment: .leading, spacing: 0) {
            header(cached)
            ForEach(visibleQuotas) { row in
                Spacer(minLength: 4)
                if let progress = row.metric.quotaProgress {
                    quotaRow(row, progress: progress)
                }
            }
            if !visibleQuotas.isEmpty && !balances.isEmpty {
                Spacer(minLength: 4)
                Divider().opacity(0.35)
            }
            ForEach(balances.prefix(balanceLimit)) { row in
                Spacer(minLength: 4)
                HStack(spacing: 0) {
                    label(row).fontWeight(.medium)
                    Spacer(minLength: 6)
                    value(row)
                }
            }
        }
        .lineLimit(1)
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
    }

    private func header(_ cached: CachedSnapshot) -> some View {
        HStack(spacing: 4) {
            if family != .systemSmall {
                Text("Usage Monitor").font(.caption.weight(.semibold))
            }
            Spacer(minLength: 0)
            if entry.offline || cached.isStale(now: entry.date) {
                Text("古い値")
                    .foregroundStyle(.orange)
                    .padding(.horizontal, 5)
                    .padding(.vertical, 1)
                    .background(.orange.opacity(0.15), in: Capsule())
            }
            if family != .systemSmall { Text("更新") }
            Text(cached.fetchedAt, style: .time)
        }
        .font(.caption2)
        .foregroundStyle(.secondary)
        .monospacedDigit()
    }

    private func label(_ row: MetricRow) -> some View {
        (Text(row.account.name).foregroundStyle(.secondary)
         + Text(" · ").foregroundStyle(.tertiary)
         + Text(row.metric.label).fontWeight(.medium))
            .font(.caption)
            .truncationMode(.tail)
    }

    private func value(_ row: MetricRow) -> some View {
        Text(row.metric.compactDisplayValue)
            .font(.subheadline.weight(.bold))
            .monospacedDigit()
            .layoutPriority(2)
    }

    private func quotaRow(_ row: MetricRow, progress: Double) -> some View {
        let warning: Color? = progress <= 0.15 ? .red : (progress <= 0.30 ? .orange : nil)
        return VStack(alignment: .leading, spacing: 4) {
            HStack(spacing: 0) {
                label(row)
                Spacer(minLength: 6)
                if family != .systemSmall, let reset = row.metric.compactResetCountdown(now: entry.date) {
                    Text(reset)
                        .font(.caption2)
                        .foregroundStyle(.secondary)
                        .monospacedDigit()
                        .padding(.trailing, 6)
                        .layoutPriority(1)
                }
                value(row).foregroundStyle(warning ?? .primary)
            }
            GeometryReader { geometry in
                Capsule()
                    .fill(.primary.opacity(0.14))
                    .overlay(alignment: .leading) {
                        Capsule()
                            .fill(warning ?? .cyan)
                            .frame(width: geometry.size.width * max(0, min(1, progress)))
                    }
            }
            .frame(height: 5)
        }
    }
}

@main
struct UsageMonitorWidget: Widget {
    var body: some WidgetConfiguration {
        StaticConfiguration(kind: "UsageMonitor", provider: Provider()) { entry in
            UsageView(entry: entry)
        }
        .configurationDisplayName("Usage Monitor")
        .description("利用枠と残高を表示します。")
        .supportedFamilies([.systemSmall, .systemMedium, .systemLarge])
    }
}
