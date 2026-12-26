# Usage Monitor の配置

ホストで `deploy/incus/create-container.sh --dry-run` を実行し、空き容量と default プロファイルの root ディスク、プール、NIC を確認する。同じコマンドから `--dry-run` を外して作成する。

## Incus 制限付きプロジェクト向けのプールボリュームマウント手順

制限付きプロジェクトではホストの任意のパスを直接 bind mount できない場合がある。カスタムボリュームが許可されていれば、コンテナ作成後、初回バックアップ前にホストの同じプロジェクトで実行する。保存先が空であることを確認し、`<POOL>` は利用可能なプール名に置き換える。

```bash
pool='<POOL>'
incus storage volume create "$pool" usage-backups
incus storage volume attach "$pool" usage-backups usage-monitor backups /var/lib/usage-monitor/backups
incus exec usage-monitor -- chown usage-monitor:usage-monitor /var/lib/usage-monitor/backups
incus exec usage-monitor -- chmod 700 /var/lib/usage-monitor/backups
incus exec usage-monitor -- runuser -u usage-monitor -- test -w /var/lib/usage-monitor/backups
```

[ボリュームを接続](https://linuxcontainers.org/incus/docs/main/reference/manpages/incus/storage/volume/attach/)すると、暗号化バックアップはコンテナのルートディスクから独立して残る。同一プールの障害にも備える場合は別の保存先にも複製する。

## コンテナ内の初期設定

以降はコンテナ内で root として作業する。Python 3.12、OpenSSL、Tailscale を用意し、リポジトリを `/opt/usage-monitor` に配置する。API は `usage_monitor.cli serve`、収集は `usage_monitor.collect` を使用し、どちらも Python 標準ライブラリで動作する。

```bash
cd /opt/usage-monitor
cli=(runuser -u usage-monitor -- env PYTHONPATH=/opt/usage-monitor/src python3 -m usage_monitor.cli --db /var/lib/usage-monitor/usage.db)
"${cli[@]}" init-db
"${cli[@]}" create-token --name admin --role admin
```

表示された管理トークンは安全に保管する。`/etc/usage-monitor/providers.json` は初期値 `[]`。下記のサービス起動後に管理画面でアカウントを登録し、同じ ID で収集設定を追加する。`secret_ref` と同名のファイルを `/etc/usage-monitor/secrets` に置く（`root:usage-monitor`、`0640`）。同名の環境変数があればそちらが優先される。API と収集の共通環境変数は任意で `/etc/usage-monitor/env` に設定する。

`/var/lib/usage-monitor/backups` にコンテナ外の保存領域をマウントし、usage-monitor が書き込めるようにする。鍵は初回のみ生成し、別の安全な場所にも保管する。

```bash
cd /opt/usage-monitor
key=/etc/usage-monitor/secrets/backup.key
(umask 077; set -C; openssl rand -base64 32 > "$key")
chown root:usage-monitor "$key"
chmod 640 "$key"
systemctl enable --now tailscaled
tailscale up
deploy/tailscale/setup-serve.sh
install -m 644 deploy/systemd/* /etc/systemd/system/
systemctl daemon-reload
systemctl enable --now usage-monitor-api.service usage-monitor-{collect,backup}.timer
```

ログインは tailscale up の案内に従う。端末から Serve の表示 URL を開いて確認する。

## 復元テスト

DB 作成後に同じディレクトリで実行する。復元先は新規ファイルに限る。CBC 暗号化には改ざん認証がないため、信頼できる保存先のバックアップだけを使う。

```bash
cd /opt/usage-monitor
key=/etc/usage-monitor/secrets/backup.key
file=$(runuser -u usage-monitor -- deploy/backup/backup-sqlite.sh /var/lib/usage-monitor/usage.db "$key" /var/lib/usage-monitor/backups)
testdir=$(mktemp -d)
deploy/backup/restore-sqlite.sh "$file" "$key" "$testdir/check.db" && echo '整合性確認済み'
rm -f "$testdir/check.db"
rmdir "$testdir"
```

## Push 端末側の定期実行（systemd user timer）

Codex / Antigravity にログインした Linux ユーザーで、サービスごとに同名の `.service` と `.timer` を `~/.config/systemd/user/` に作る。以下は Codex の例。スクリプトの配置先、送信先、アカウント ID を合わせ、`USAGE_PUSH_TOKEN` は専用の環境ファイル（権限 `0600`）に設定する。

```ini
# usage-codex.service
[Service]
Type=oneshot
EnvironmentFile=%h/.config/usage-monitor/codex.env
ExecStart=/usr/bin/python3 /opt/usage-monitor/collectors/codex_push.py https://usage-monitor.<tailnet>.ts.net/api/v1/ingest/push codex --from-codex-sessions
```

```ini
# usage-codex.timer
[Timer]
OnStartupSec=1min
OnUnitActiveSec=15min

[Install]
WantedBy=timers.target
```

Antigravity は両ファイルを `usage-antigravity` 名で作り、環境ファイルを分け、スクリプトを `antigravity_push.py`、URL の後を `antigravity --from-agy` に変更する。サービスの `PATH` から `agy` を実行できるようにする。[Push の設定](../docs/providers.md)を確認し、利用するタイマーだけを有効にする。

```bash
systemctl --user daemon-reload
systemctl --user enable --now usage-codex.timer usage-antigravity.timer
systemctl --user list-timers 'usage-*'
```

## 任意：Cloudflare Workers による管理画面リダイレクト入口

公開 URL `https://usage-monitor.<subdomain>.workers.dev/` から管理画面へ 302 転送する。
**転送先のホスト名は公開される。** これを許容できる場合だけ、リポジトリ外の空の作業ディレクトリで実行する。
`<tailnet>` を置き換え、認証済みの [Cloudflare CLI](https://developers.cloudflare.com/cf/projects/) で配置先を確認する。Worker 用のコードや依存パッケージは不要。

```sh
mkdir dist
cat > dist/_redirects <<'EOF'
/ https://usage-monitor.<tailnet>.ts.net/admin 302
EOF
cat > dist/_headers <<'EOF'
/*
  X-Robots-Tag: noindex, nofollow
EOF
printf '%s\n' 'Not found' > dist/404.html
cf deploy ./dist
```

[転送規則がヘッダーより優先](https://developers.cloudflare.com/workers/static-assets/redirects/)されるため、`_headers` は静的ファイル用。公開するのはこのディレクトリだけにし、API のプロキシは設けない。API と DB は非公開のまま、端末は Tailscale 経由で Serve に接続する。Apple アプリと Push には Serve の URL を直接指定する。
