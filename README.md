<img src="assets/icon.svg" width="64" height="64" alt="">

# Usage Monitor

AIのサブスク利用枠、次のリセット時刻、API残高を iPhone・Mac・Web で一覧するための個人用モニターです。

<img src="assets/widget-preview.png" width="360" alt="Usage Monitor iPhone Widget Preview">

## できること

- **Web 管理画面だけでもすぐ使える**: Python 3.12 標準ライブラリの HTTP API と SQLite（WAL）だけで動作し、外部パッケージは不要です。まずは Web 管理画面と Webhook 通知だけで始め、後から iPhone / Mac ウィジェットを追加する段階導入ができます。
- **Pull と Push の併用**: サーバーから API を定期取得する Pull（xAI、Gemini API、Muse、X API v2 などの汎用 REST、手動登録）と、ログイン済み端末から利用枠を送る Push（Codex、Antigravity）を併用できます。
- **費用予測と Webhook 通知**: 月額固定費と当月の従量料金から通貨別に月末費用を予測し、枠の回復・残り枠の低下・残高不足を Webhook で通知します。
- **iPhone / Mac 連携（任意）**: SwiftUI の Multiplatform App、Mac のメニューバー、iOS / macOS のウィジェットで同じデータを確認できます。
- **非公開前提の運用**: 手元の Mac / Linux / VPS での単体起動のほか、Incus コンテナ + Tailscale Serve による非公開運用、暗号化 SQLite バックアップ、任意の Cloudflare Workers 転送入口にも対応しています。

## 自分の AI にセットアップを任せる

このリポジトリは Python 標準ライブラリのみで動作し、構成・収集・配置・Apple アプリの仕様を `docs/`・`deploy/`・`apple/` に分けて記載しています。お使いの AI コーディングエージェント（Codex、Claude Code、Antigravity 等）にこのリポジトリ URL を渡して、次のプロンプトをそのまま投げると環境に合わせて構築できます。

```text
このリポジトリ（Usage Monitor）を読んで、私の環境に合わせてセットアップしてください。
まず作業を始める前に、次の4点だけ確認してください。
1. サーバーを動かす環境（手元のMac / Linux / VPS / Docker / Incus など）
2. 監視したいサービス（Codex / Antigravity / xAI / Gemini API / X API / その他REST・手動）
3. まずは Web 管理画面＋通知だけで始めるか、iPhone / Mac ウィジェットまで入れるか
4. 外部からのアクセス方法（ローカルのみ / Tailscale Serve など）
確認後、docs/・deploy/・apple/README.md に沿って最小手順で構築と動作確認を進めてください。
```

## 最小構成で試す（Incus なし・数分で起動）

Python 3.12 が入っている Mac / Linux なら、リポジトリのルートでそのまま起動できます。

```sh
# 1. DB 初期化と管理トークン発行（表示されたトークンを控える）
PYTHONPATH=src python3 -m usage_monitor.cli --db ./usage.db init-db
PYTHONPATH=src python3 -m usage_monitor.cli --db ./usage.db create-token --name admin --role admin

# 2. HTTP API と Web 管理画面を起動
PYTHONPATH=src python3 -m usage_monitor.cli --db ./usage.db serve --host 127.0.0.1 --port 8787
```

ブラウザーで `http://127.0.0.1:8787/admin` を開き、発行した管理トークンでログインしてアカウントや通知ルールを登録できます。

- 常時運用（Incus + Tailscale Serve + systemd + 暗号化バックアップ）は [deploy/README.md](deploy/README.md) を参照してください。
- 各サービスの収集設定（Pull / Push）は [docs/providers.md](docs/providers.md) を参照してください。
- iPhone / Mac アプリとウィジェットの組み込みは [apple/README.md](apple/README.md) を参照してください。

## テストとサンプル表示

架空データ（[examples/snapshot.json](examples/snapshot.json)）のプレビューとテストも標準ライブラリだけで実行できます。

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
python3 examples/preview.py
```

Mac では Swift パッケージのテストも実行できます。

```sh
swift test --package-path apple
```

## リポジトリとガイド

| ディレクトリ | 内容 |
| --- | --- |
| `src/` | HTTP API、Web 管理画面、SQLite、Pull、費用集計、通知 |
| `collectors/` | 端末からの Push。[プロバイダー設定](docs/providers.md) |
| `apple/` | Swift パッケージと各ターゲットのソース。[Xcode への組み込み](apple/README.md) |
| `deploy/` | [Incus、Tailscale Serve、systemd、バックアップの手順](deploy/README.md) |
| `docs/` | [システム構成](docs/architecture.md)と[表示データ仕様](docs/snapshot.md) |
| `examples/` | 収集設定、表示データ、プレビュー |
| `tests/` | Python の単体・結合テスト |

## 認証情報の扱い

Bearer トークンは管理用の `admin`、閲覧用の `read`、送信元別の `push` に分けます。アプリとウィジェットには `read` だけを渡してください。トークン、事業者の認証情報、Webhook URL、暗号鍵はリポジトリ外に保管します。

## ライセンス

[MIT License](LICENSE)
