# TECH NOTES — Amazon Linux 2023 セキュリティ更新の実測

2026年12月7日に実施した、ALAS2023-2026-3578 / 3566 / 3560 / 3514を起点とする独自検証のコードと実測ログです。合同会社博福社のTECH NOTES記事「AWSのサーバーは本当に更新されているのか――Amazon Linux 2023で検証するNode.js・OpenSSL・Tomcatの脆弱性対応」の証跡を公開します。

- [初版Release v1.0.0](https://github.com/hakufukusha/tech-notes-al2023-security/releases/tag/v1.0.0)
- [検証一式ZIP](https://github.com/hakufukusha/tech-notes-al2023-security/releases/download/v1.0.0/al2023-security-evidence.zip)
- [ZIPのSHA-256](https://github.com/hakufukusha/tech-notes-al2023-security/releases/download/v1.0.0/ARCHIVE_SHA256.txt)
- [測定結果の集計](results/summary.json)
- [公開範囲と実行コードの照合](PUBLICATION_MANIFEST.json)

実行済みの測定コードと実測ログは変更していません。公式ページ全文は手元に保管し、公開分には公式URL・取得記録・ハッシュを収録しています。ローカルの制作管理記録、記事HTML・テーマCSS・プレビュー・記事生成処理は公開配布分に含めていません。記事本文は別途WordPressで公開する予定です。

## 結果

旧リポジトリで対象4パッケージの更新候補は表示されず、2023.12.20261204を指定すると検出しました。4勧告の限定更新で18パッケージが更新されました。実行中のNode.js 24とTomcatは旧版を返し続け、再起動後に新版へ変化しました。手動配置のNode.js/Tomcatは、DNF適用後も再起動後もファイルのハッシュとバージョンが同じでした。

Node.js 22とOpenSSLの表示バージョンは変わりませんでしたが、RPMリリース番号、ライブラリのハッシュ・inodeは変わりました。既存プロセスが旧inodeを保持し、再起動後に新inodeを読み込むことを照合しています。

## ファイルと証拠の読み方

`results/export-20261207T065748Z/run-20261207T065402Z/` が採用した完走データです。時刻はUTCで、JSTは9時間を加算します。before / after-update-before-restart / after-restartのJSON、全コマンドと終了コード・実行時間、DNFログ、HTTP応答、プロセス開始時刻、maps、ファイルの完全なSHA-256を保存しています。

実験コード内の照合は27項目すべてtrueです。記事生成時にはさらに、4件の勧告のリポジトリ別表示、DNF終了コード0/100、適用後の対象勧告の残存なし、ライブラリinodeの対応、実行コードのSHA-256、全体更新後の固定先を独立に照合しています。HTTP疎通は機能確認であり、個別CVEの攻撃再現や対処完了の証明ではありません。

初回実行は、RPM管理外の2ファイルに対する `rpm -qf` の終了コード2を測定コードが許容せず、パッケージ更新前に停止しました。`results/attempt-01/` と `logs/20261207T065141.054102Z-experiment.log` に記録を保持しています。許容コードとTomcat検証用設定を補正し、同じ未更新のRPMを照合して再実行しました。初回の実行コードの完全なスナップショットは保存していません。完走時のコードは、コンテナ内で採取したSHA-256と納品コードが一致します。

公式資料は sources/manifest.json に公式URL、取得時のハッシュ、保存完了時刻を記録しています。時刻はローカル保存ファイルのmtimeであり、厳密なHTTPリクエスト開始時刻ではありません。ALASのレスポンスヘッダーも公開します。公式ページ全文のスナップショットはローカルに保管し、このリポジトリと配布ZIPには含めていません。既存の自社記事は形式確認にのみ使用し、技術的な根拠としていません。

## 再現

使い捨てのローカルLinux Docker環境で、展開したルートから実行します。`scripts/experiment.py`を業務用AL2023ホストで直接実行しないでください。

```sh
bash scripts/reproduce-linux.sh /tmp/al2023-reproduction
```

この入口はローカルUnixソケット以外を拒否し、新しいコンテナだけを変更します。イメージdigestとlinux/amd64を固定し、ホストフォルダをマウントせず、HTTPポートも公開しません。出力先は未作成のディレクトリを指定します。終了時は証跡回収とコンテナ停止を行い、停止したコンテナは削除しません。初回は公式配布物とRPMの取得が必要です。

このLinux Docker用シェルは構文確認済みですが、本測定の実行経路ではありません。本測定は `scripts/host-lab.py` → 専用Lima VM → nerdctl → AL2023コンテナです。host-lab.pyのVM名・一時パスは今回の実機用に固定されています。取得済み配布物は、初回実行のURL・レスポンス記録とチェックサムを保持したまま、2回目で検証して再利用しました。

ファイルの検証：

```sh
shasum -a 256 -c SHA256SUMS.txt
shasum -a 256 -c ARCHIVE_SHA256.txt
```

2つ目はReleaseのZIPとARCHIVE_SHA256.txtを同じディレクトリに置いた場合の確認用です。SHA256SUMS.txtは公開配布分を対象とし、一覧自身・ZIP自身・ZIP用チェックサムファイルを除きます。GitHubが自動生成するSource code ZIPとは別に、検証一式をal2023-security-evidence.zipとしてReleaseに添付しています。

## 検証範囲と停止状態

本測定は完走1回、6プロセス×3時点の比較です。Ubuntu VMのカーネルを共有するAL2023コンテナで、PID 1はsleep、smart-restartは未導入でした。EC2カーネル・AMI・systemdの自動再起動は未検証です。TomcatのTLS-PSKやEncryptInterceptorも構成していません。

4勧告の限定更新後、別段階で全体更新を行い、追加20パッケージとsystem-releaseの変更を確認しました。その全体更新後のプロセス反映は再測定していません。10.1.62のTLS 1.3-PSKなど、公式資料にある追加条件は本文に記載しています。

検証用コンテナと専用VMは2026年12月7日15:58 JST台に停止済みです。本番・顧客環境への接続・変更は行っていません。
