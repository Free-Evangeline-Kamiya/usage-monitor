# Usage Monitor の組み込み

Xcode プロジェクトは Git リポジトリの外（例 `~/XcodeProjects/UsageMonitor`）に置き、以下の手順でソースを参照する。

1. Xcode 15 以降で SwiftUI の Multiplatform App を作り、iOS 17 / macOS 14 以上に設定する。各 OS に Widget Extension を追加し、設定用 Intent と Live Activity は選択しない。
2. File → Add Package Dependencies → Add Local でこの `apple` フォルダを選び、アプリと各拡張に `UsageMonitorKit` をリンクする。
3. 生成されたアプリのエントリを `MacMenuBar/MenuBarApp.swift` に置き換える。iPhone では設定と一覧の画面、Mac ではメニューバーとして動作する。Mac で Dock アイコンを隠すには Info の Application is agent (UIElement) を YES にする。各拡張の生成 Swift ファイルは `Widgets/UsageMonitorWidget.swift` に置き換え、各ターゲットの `@main` は1つにする。
4. Signing & Capabilities で同じ Team と自動署名を選び、各ターゲットに固有の Bundle ID を指定する。各 OS のアプリと Widget Extension で同じ App Group を登録し、各ターゲットの Info.plist に文字列 `UsageMonitorAppGroup` としてその ID を設定する。共有キャッシュにこの ID を使う。
   - iOS では `group.com.example.UsageMonitor` のように `group.` で始まる ID を使う。
   - macOS では `<TEAMID>.com.example.UsageMonitor` のように Team ID を先頭に付けたコンテナを使い、アプリと拡張の両方で Keychain Sharing と App Sandbox の Outgoing Connections (Client) を有効にする。
   - キーチェーンには既定で App Group と同じ ID を使う。署名時のキーチェーンアクセスグループが異なる場合は、アプリと拡張の Info.plist に文字列 `UsageMonitorKeychainAccessGroup` としてその完全な ID を設定する。
5. Tailscale 接続中に各端末でアプリを起動し、Serve の HTTPS ベース URL と閲覧専用トークンを保存してウィジェットを追加する。更新要求は約15分ごとで、通信失敗時または取得から30分経過時に「古い値」を表示する。

## ウィジェットの表示

Small は先頭2件が対象。Medium は最大3件、Large は利用枠だけなら最大6件、残高などがある場合は利用枠最大5件とその他最大2件を表示する。割合の利用枠は左右の端を揃えた全幅のバーにし、残高などは下部にまとめる。残率は整数の `%`、USD は小数2桁の `$`、JPY は整数の `¥` で表示し、リセットまでの時間は「あと2日3時間」などに短縮する。

## Personal Team での継続利用

[Personal Team のプロビジョニングプロファイル](https://developer.apple.com/help/account/basics/about-your-developer-account/)は発行から7日で失効する。期限前に再ビルドして実機へ再インストールする。

MacBook で自動化する場合は、定期実行とスリープ復帰後のネットワーク再接続を契機に、`launchd` から更新スクリプトを呼ぶ構成が考えられる。`xcodebuild -allowProvisioningUpdates` で自動署名してビルドし、Xcode でペアリング済みの iPhone に同じ Wi-Fi 経由で `xcrun devicectl device install app --device <DEVICE> <APP_PATH>` を実行する。新しい有効期限とインストール結果を確認する。自動化スクリプトは同梱していない。週ごとの更新を避けたい場合は有料の Apple Developer Program も選択肢になる。
