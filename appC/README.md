# 付録Cのサンプル: 類似ツールによる同じ問題の解法

第3章から第6章の問題を、本書の4つのツールとは別のツールで記述した例です。
使いたいツールだけを、付録Cの C.1 に従って準備してください。動作を確認した版も C.1 に書いてあります。

| ファイル | ツール | 説明している節 | 内容 |
|---|---|---|---|
| ticket.vdmpp | VDMJ | C.2 | チケットの購入上限の2つの解釈 |
| ticket.als | Alloy | C.2 | チケットの購入上限の2つの解釈 |
| seat.als | Alloy | C.3 | 最後の1席への同時の申し込み。修正する前の設計と、修正した設計の両方 |
| seat.pml | SPIN | C.3 | 最後の1席への同時の申し込み。修正する前の設計 |
| seat_fixed.pml | SPIN | C.3 | 最後の1席への同時の申し込み。修正した設計 |
| pay_crosshair.py | CrossHair | C.4 | 支払額がマイナスになる入力。修正する前の関数と、修正した関数の両方 |
| fastcheck/before.test.js | fast-check | C.4 | 支払額がマイナスになる入力。修正する前の関数 |
| fastcheck/after.test.js | fast-check | C.4 | 修正した関数のテスト |
| pay_z3.py | z3-solver | C.5 | 修正する前の計算と、修正した計算が、条件を満たすかどうかの確認 |
| Pay.lean | Lean | C.5 | 修正した計算の証明 |
| PayBad.lean | Lean | C.5 | 修正する前の計算。証明に失敗する例 |
| PayNat.lean | Lean | C.5 | 結果の型を `Nat` にしたために、計算の誤りが隠れる例 |

## 実行方法と正しい結果

PowerShell で、`C:\fm\samples\appC` のフォルダに移動して実行します。行の最後のバッククォートは、コマンドが次の行に続くことを表します。

### VDMJ

```
java -jar ..\..\tools\vdmj-4.7.0.jar -vdmpp -c UTF-8 `
  -e "new Ticket().TwicePerOrder()" ticket.vdmpp
java -jar ..\..\tools\vdmj-4.7.0.jar -vdmpp -c UTF-8 `
  -e "new Ticket().TwiceInTotal()" ticket.vdmpp
```

1つ目のコマンドは、購入枚数の `4` を表示します。2つ目のコマンドは、`Precondition failure` で始まる説明のあるエラーを表示します。

### Alloy

```
java "--enable-native-access=ALL-UNNAMED" `
  -jar ..\..\tools\org.alloytools.alloy.dist.jar `
  exec -f -o out-ticket -t text ticket.als
java "--enable-native-access=ALL-UNNAMED" `
  -jar ..\..\tools\org.alloytools.alloy.dist.jar `
  exec -f -o out-seat -t text seat.als
```

ticket.als では `inTotal` だけが、seat.als では `afterFix` だけが `UNSAT` になり、ほかは `SAT` になります。
見つかった例は、`out-ticket` と `out-seat` のフォルダに保存されます。

### SPIN

```
..\..\tools\spin.exe `
  "-P..\..\tools\zig\zig.exe cc -E -x c" -a seat.pml
..\..\tools\zig\zig.exe cc -w -o pan.exe pan.c
.\pan.exe
```

seat.pml では `errors: 1` と表示されます。`seat.pml` を `seat_fixed.pml` に変えて実行すると、`errors: 0` と表示されます。

### CrossHair と z3-solver

2つのツールをインストールした Python の環境を有効にしてから実行します。

```
crosshair check pay_crosshair.py
python pay_z3.py
```

CrossHair は、`pay(0, 1)` の結果が `-1` になることを表示します。修正した関数の `pay_fixed` についての違反は表示しません。
pay_z3.py は、修正する前の計算を `before sat`、修正した計算を `fixed unsat` と表示します。

### fast-check

```
cd C:\fm\samples\appC\fastcheck
..\..\..\tools\node\npm.cmd install
..\..\..\tools\node\node.exe --test before.test.js
..\..\..\tools\node\node.exe --test after.test.js
```

before.test.js は不合格になり、違反する入力として `Counterexample: [0,1]` を表示します。after.test.js は2つのテストに合格します。

### Lean

`C:\fm\samples\appC` のフォルダで実行します。

```
..\..\tools\lean\bin\lean.exe Pay.lean
..\..\tools\lean\bin\lean.exe PayBad.lean
..\..\tools\lean\bin\lean.exe PayNat.lean
```

Pay.lean は、`2200` と、証明の前提の一覧を表示します。PayBad.lean は、証明に失敗してエラーを表示します。
PayNat.lean は証明に成功しますが、実際のコードの誤りを隠しているので、合格と扱ってはいけません。
