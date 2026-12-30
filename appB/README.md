# 付録Bのサンプル: 4つのツールの記述の書き方と、条件の型ごとの例

付録Bで説明する、Z、TLA+、Hypothesis、Dafny の記述です。

## 書き方の例

| 節 | ファイル | 内容 |
|---|---|---|
| B.1 | Ticket.tla、test_order.py、order.dfy | 同じ条件を TLA+、Hypothesis、Dafny で記述した例。Z の記述は `ch03` の ticket.tex |
| B.2 | shelf.tex、more.tex | Z の書き方の入門と、次に覚えるとよい書き方 |
| B.3 | Tally.tla、TallyFixed.tla、Desk.tla | TLA+ の書き方の入門と、次に覚えるとよい書き方。Tally.tla には誤りがあり、TallyFixed.tla は修正した後のモデル |
| B.4 | test_split.py、next_examples.py | Hypothesis の書き方の入門と、次に覚えるとよい書き方 |
| B.5 | boxes.dfy、busiest.dfy、status.dfy | Dafny の書き方の入門と、次に覚えるとよい書き方 |

## 条件の型ごとの例

| 節 | 条件の型 | ファイル |
|---|---|---|
| B.26 | 決まった求め方と一致する条件 | test_pay.py、larger_coupon.dfy |
| B.27 | 合計が変わらない条件 | test_cancel.py、cancel.dfy |
| B.28 | 決まった順序を守る条件 | Cancel.tla |
| B.29 | 2回実行しても結果が変わらない条件 | test_accept.py、Resend.tla、accept.dfy |
| B.30 | 想定していない例外が起きない条件 | test_parse_quantity_bad.py、test_parse_quantity.py、unit_price_bad.dfy、unit_price.dfy |
| B.31 | 元に戻すと一致する条件 | test_save_load_bad.py、test_save_load.py |
| B.32 | いずれ終わる条件 | Finish.tla |
| B.33 | 状態機械テスト | test_ticket_store_bad.py、test_ticket_store.py |

.cfg のファイルは、同じ名前の .tla のファイルを TLC で調べるときの設定ファイルです。

## 実行方法

付録Aの A.1 から A.3 に従って、サンプルを `C:\fm\samples` に、ツールを `C:\fm\tools` に置き、PowerShell で次のように移動して、Python の環境を有効にします。

```
cd C:\fm
.\.venv\Scripts\Activate.ps1
cd C:\fm\samples\appB
```

ファイルの拡張子に応じて、次のコマンドで実行します。`ファイル名` は、実行するファイルの名前に置き換えます。

| 拡張子 | コマンド |
|---|---|
| .tex | `java "-Duser.language=en" -jar ..\..\tools\czt.jar zedtypecheck ファイル名` |
| .tla | `java -cp ..\..\tools\tla2tools.jar tlc2.TLC -deadlock ファイル名` |
| .py | `python -m pytest ファイル名 -q --tb=short` |
| .dfy | `..\..\tools\dafny\Dafny.exe verify ファイル名` |

## 正しい結果

次の5つのファイルは誤りの例なので、違反や不合格が表示されるのが正しい結果です。

| ファイル | 正しい結果 |
|---|---|
| Tally.tla | 条件 `AllCounted` の違反が表示される |
| test_parse_quantity_bad.py | テストが1件不合格になる |
| test_save_load_bad.py | テストが1件不合格になる |
| test_ticket_store_bad.py | テストが1件不合格になる。誤りが起きる操作の順序を Hypothesis が選ばず、合格することがまれにある。そのときは、もう一度実行する |
| unit_price_bad.dfy | 0で割る可能性があるというエラーが表示される |

ほかのファイルでは、違反もエラーも表示されません。
status.dfy は証明する条件が無い記述なので、`0 verified, 0 errors` と表示されます。
