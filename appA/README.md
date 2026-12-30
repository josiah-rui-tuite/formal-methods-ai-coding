# 付録Aのサンプル: エラーが表示される検査と、終わらない検査

検査でエラーが表示されたときや、検査が終わらないときの対処を、付録Aの A.14 から A.19 で説明するための例です。
多くのファイルは、エラーが表示されることや、検査が終わらないことを確かめるために、わざとそのように記述しています。

## 正しい結果

| ファイル | 説明している節 | 内容 | 正しい結果 |
|---|---|---|---|
| ticketbad.tex | A.14 | 型の誤りがある Z の記述 | 型検査のエラーが1つ表示される |
| Counter.tla | A.16 | 再試行の回数に上限が無いモデル | 検査が終わらず、`Progress` で始まる行が何度も表示される |
| CounterMax.tla | A.16 | 再試行の回数の上限を、操作の条件に記述したモデル | 違反は見つからない |
| CounterLimit.tla | A.16 | TLC が調べる範囲だけを制限したモデル | 違反は見つからない |
| no_cube_sum.dfy | A.18 | Dafny の証明が制限時間内に終わらない例 | 時間切れになる |
| add_item_assume.dfy | A.18 | `assume` で証明を省略した例 | `2 verified, 0 errors`。証明を省略しているので、合格と扱ってはいけない |
| contradiction_example.dfy | A.19 | 事前条件が互いに矛盾している例 | `2 verified, 1 error` |

.cfg のファイルは、同じ名前の .tla のファイルを TLC で調べるときの設定ファイルです。

## 実行方法

付録Aの A.1 から A.3 に従って、サンプルを `C:\fm\samples` に、ツールを `C:\fm\tools` に置いてから、PowerShell で実行します。

```
cd C:\fm\samples\appA
java "-Duser.language=en" -jar ..\..\tools\czt.jar zedtypecheck ticketbad.tex
java -cp ..\..\tools\tla2tools.jar tlc2.TLC -deadlock CounterMax.tla
java -cp ..\..\tools\tla2tools.jar tlc2.TLC -deadlock CounterLimit.tla
..\..\tools\dafny\Dafny.exe verify --verification-time-limit 5 no_cube_sum.dfy
..\..\tools\dafny\Dafny.exe verify add_item_assume.dfy
..\..\tools\dafny\Dafny.exe audit add_item_assume.dfy
..\..\tools\dafny\Dafny.exe verify contradiction_example.dfy
```

`audit` は、証明を省略した箇所を表示するコマンドです。add_item_assume.dfy では、9行目の `assume` について警告が表示されます。

`Counter.tla` は、次のコマンドで調べます。`Progress` で始まる行が2回か3回表示されたら、Ctrl キーを押しながら C キーを押して停止し、`states` のフォルダを削除してください。

```
java -cp ..\..\tools\tla2tools.jar tlc2.TLC -deadlock Counter.tla
```
