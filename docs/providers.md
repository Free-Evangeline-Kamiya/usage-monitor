# プロバイダーの設定

## 共通
- Pull はアカウントごとに `id`、`provider`、`interval_seconds` を設定する。
- キーは環境変数か `/etc/usage-monitor/secrets/<名前>` に置き、設定には
  `secret_ref` で名前だけを指定する。環境変数が優先される。
- 手動の `metrics` は各要素に `id`、`kind`、`value`、`unit` を指定する。
  REST では `value` の代わりに応答内の `path` を指定する。

## Push の共通設定

管理画面でアカウントの `push_source_id` と一致する送信元 ID の `push` トークンを発行し、端末の環境変数 `USAGE_PUSH_TOKEN` に設定する。各スクリプトの第1引数は HTTPS の送信先、第2引数は登録済みアカウント ID。以下の例では端末ごとの値に置き換える。

```sh
url='https://usage-monitor.<tailnet>.ts.net/api/v1/ingest/push'
python3 collectors/codex_push.py "$url" codex --from-codex-sessions
python3 collectors/antigravity_push.py "$url" antigravity --from-agy
```

従来の JSON 入力では取得オプションを外し、第3引数にファイルを指定するか標準入力に渡す。各枠には `remaining_percent` または `used_percent`、任意で `resets_at` を設定する。

## Codex（Push）

`--from-codex-sessions [DIR]` は既定で `~/.codex/sessions/` 以下の `*.jsonl` を再帰的に探す。`CODEX_HOME` 設定時はその直下の `sessions/` を使う。更新の新しいファイルから順に調べ、最初に枠が見つかったファイルの最後の有効な `payload.rate_limits` を使う。

| `window_minutes` | 表示 |
| --- | --- |
| 360 以下 | 5時間枠 |
| 1440 以上 | weekly |
| その間 | 分数に応じた枠 |
| なし | `primary` は5時間枠、`secondary` は weekly |

従来形式は `observed_at`、`five_hour`、`weekly` を指定する。

## Antigravity（Push）

`--from-agy` はログイン済み端末で `agy usage --json` を実行する。グループ内で `5h` を `weekly`（表示は `1w`）より先に並べ、`remaining_fraction` を100倍して小数第2位までの残率に丸める。従来形式は `observed_at` とモデル ID をキーに各枠を格納した `models` を指定する。

## X API v2（rest_generic）

App-only Bearer Token を `X_API_BEARER_TOKEN` という名前で保管し、`GET https://api.x.com/2/usage/credits` を定期取得する設定例。既定の認証方式は Bearer。合計と内訳を重複して足さないこと。以下を [providers.json の配列](../examples/providers.example.json)の1要素として追加する。

```json
{
  "id": "x-api",
  "provider": "rest_generic",
  "interval_seconds": 3600,
  "url": "https://api.x.com/2/usage/credits",
  "secret_ref": "X_API_BEARER_TOKEN",
  "metrics": [
    {"id": "total", "label": "合計", "kind": "balance", "unit": "USD", "path": "data.total_balance"},
    {"id": "prepaid", "label": "前払い", "kind": "balance", "unit": "USD", "path": "data.prepaid_balance"},
    {"id": "free", "label": "無料枠", "kind": "balance", "unit": "USD", "path": "data.free_balance"}
  ]
}
```

## xAI（xai_api）
公式 Management API は `team_id` と管理キーの `secret_ref` を指定する。
既定でプリペイド残高をセントから USD に換算する。独自の HTTPS `url` では
`balance_path`、`cost_path` と任意の `balance_scale`、`cost_scale`、または
`metrics` を指定できる。

## Gemini API（gemini_api）
請求額は手動で更新する。`budget_usd` から `spent_usd`（省略時は 0）を引き、
指定時のみ消費額も表示する。手動の `metrics` があれば優先する。
ゲートウェイを使う場合は HTTPS `url` と `metrics` を指定し、必要に応じて
`secret_ref` を設定する。既定の認証ヘッダーは `x-goog-api-key`。

## Muse（muse_api）
Meta Model API / Muse Code の残高は手動の `metrics` で管理する。
ゲートウェイでは HTTPS `url` と `credits_path`（既定は `credits`）または
`balance_path`（`unit` の既定は USD）を指定する。換算には `scale` を使う。

## 手動登録（manual）

`metrics` に固定値を指定する。未取得なら `value` は `null` にする。観測日時を固定するには各指標の `observed_at` を指定する。省略すると収集時刻を使う。
