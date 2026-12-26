# 構成と運用

```text
ブラウザー ← 任意の公開入口（Cloudflare Workers が /admin へ 302）
    │
    ├─ iPhone / Mac（SwiftUI アプリ、メニューバー、ウィジェット）
    └─ ログイン済み端末（Codex / Antigravity の Push）
    ↓ HTTPS（各端末から Tailscale 経由）
Incus コンテナ usage-monitor（Ubuntu 24.04）
    Tailscale Serve → 127.0.0.1:8787（Web 管理画面・HTTP API）
                                      ↕
    systemd timer → Pull 収集処理 → SQLite（WAL）
                                      ↓
    バックアップ用 timer → 整合性のあるコピーを暗号化 → 外部ボリューム
```

API と収集処理は Python 3.12 標準ライブラリだけで動作します。HTTP サーバーは
`ThreadingHTTPServer` で、外部 Python パッケージは不要です。SQLite はコンテナ内の
プロセスが直接読み書きします。Cloudflare Workers を使う場合も、ブラウザーが転送先へ
直接接続するため Tailscale が必要です。API や DB をインターネットに公開しません。

## アクセス権とデータの流れ

- **管理** — `/admin` で管理画面を開き、`admin` でアカウント、トークン、通知ルールを管理します。
- **Pull** — systemd timer が収集処理を起動し、更新時期を迎えたアカウントを処理します。認証情報はサーバー側で解決し、REST のリダイレクトは拒否します。
- **Push** — 端末は利用枠と時刻を `POST /api/v1/ingest/push` に送ります。`push` の送信元 ID とアカウントの `push_source_id` を照合します。セッションファイルや Incus 管理ソケットの共有は不要です。
- **閲覧** — `read` で `GET /api/v1/snapshot`、`/api/v1/history`、`/api/v1/costs/summary` を取得できます。Apple アプリとウィジェットは[スナップショット](snapshot.md)を共有キャッシュに保存します。

Pull と Push の取り込み時に通知条件を評価します。Webhook を使う場合は
`USAGE_MONITOR_WEBHOOK_URL` を API と収集の両方に設定します。再通知の間隔はルールごとに指定できます。

## サービスの追加と保守

管理画面でアカウントを作り、同じ ID で[収集方法](providers.md)を設定します。
単純な HTTPS JSON は `rest_generic`、手動の値は `manual`、独自の変換が必要な場合は専用の収集処理を使います。
バックアップの保存先と鍵を分け、[配置手順](../deploy/README.md)に沿って別ファイルへの復元を確認します。
