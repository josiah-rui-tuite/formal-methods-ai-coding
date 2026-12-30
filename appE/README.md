# 付録Eのサンプル: 検査をまとめて実行するスクリプトと、CI の設定例

第3章から第7章のサンプルの検査を順に実行し、結果を1件につき1行で表示するスクリプトです。

| ファイル | 説明している節 | 内容 |
|---|---|---|
| run_checks.py | E.2、E.3 | 一覧に書かれた検査を順に実行するスクリプト |
| checks.json | E.2 | 合格するはずの検査の一覧 |
| checks_fail.json | E.4 | スクリプトが不合格を知らせることを確認するための検査の一覧 |
| order_in_total.txt | E.2 | ZLive に実行させる計算 |
| buy_per_order.txt | E.4 | わざと失敗させるために ZLive に実行させる計算 |
| expected.txt | E.2 | ZLive の計算結果と照合する、正しい結果 |
| get_tools.ps1 | E.5 | CI で CZT、TLC、Dafny を入手するスクリプト |
| checks.yml | E.5 | GitHub Actions の設定例。GitHub Actions で実際に実行して確認したものではない |

`appE` だけをコピーしても動きません。checks.json と checks_fail.json に書かれた検査は、`ch03` から `ch07` と `appA` のファイルを使います。

## 実行方法

付録Aの A.1 から A.3 に従って、サンプルとツールを `C:\fm` のフォルダに置いてから、PowerShell で実行します。

```
cd C:\fm
.\.venv\Scripts\Activate.ps1
$env:CZT_JAR = "C:\fm\tools\czt.jar"
$env:TLA2TOOLS_JAR = "C:\fm\tools\tla2tools.jar"
$env:DAFNY = "C:\fm\tools\dafny\Dafny.exe"
python samples\appE\run_checks.py samples\appE\checks.json
$LASTEXITCODE
```

## 正しい結果

| 検査の一覧 | 最後の行 | 終了コード |
|---|---|---|
| checks.json | `7件の検査のうち、不合格は0件` | 0 |
| checks_fail.json | `7件の検査のうち、不合格は6件` | 1 |

checks_fail.json の検査は7件とも誤りを含んでいますが、`ch07/after/pay.dfy` の検査だけは合格になります。条件も緩められているので、Dafny の証明に成功するからです。
検査に合格しても、条件が要件に合っているとは限りません。条件が変わっていないかを、人が差分で確認してください。

## CI で使うとき

checks.yml と get_tools.ps1 は、自分のリポジトリに合わせて変更してから使います。変更する箇所は、付録Eの E.5 で説明しています。
