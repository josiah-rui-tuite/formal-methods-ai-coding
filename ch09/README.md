# 第9章のサンプル: 要求分析からリリースの判定まで

チケットの販売システムの例題と、その例題に第8章のスキル `fm-spec-check` を使い、要求分析からリリースの判定までの工程を進めた結果のファイルです。
条件、モデル、テスト、修正したコードは AI エージェントが書きました。AI エージェントの質問に答えて結果を確認する人の役は、実在の担当者ではなく、5件の問題の答えの一覧を知っている AI が務めました。

| フォルダ | 内容 |
|---|---|
| ticket | スキルを使う前の例題。要求仕様書（requirements.md）、設計書（design.md）、コード（src）、テスト（tests）が入っている。説明のために、問題を5件含めてある |
| ticket_after | 工程を進めた後のファイルのうち、本書の第9章で説明したファイル。5件の問題の答えを含む |

`ticket_after` の主なファイルは、次のとおりです。

| ファイル | 内容 |
|---|---|
| requirements.md | ticket と同じ要求仕様書。確認のときに人が決めた内容は追記していない |
| design.md | 残席の確認と予約の記録の間に、別の申し込みの処理が入ることを防ぐ仕組みを追加した設計書 |
| src | 修正した後のコード |
| tests | ticket にも入っている8件のテストと、AI が追加した18件のテスト（test_requirements_added.py） |
| fm-out/examples/shop.tex | 要求分析の工程で、AI が Z で書いた条件。ApplyB が、選ばれた「合計で2枚まで」の解釈 |
| fm-out/verify/ShopDesign.tla など | 設計の工程で、AI が書いたモデルと条件。PerPersonLimit が「1人の合計は2枚以下」 |
| fm-out/verify/test_h7_reject_unchanged.py など | 実装の工程で、AI が書いたテスト。`apply_allowed` が、Z の条件を Python に書き直した物 |
| fm-out/examples/same_examples.zin、same_examples.py | Z の条件と Python の条件に同じ例を当てはめて判定を比較するために、本書の説明用に用意したファイル |

AI が書いたファイルは、2026年12月24日に AI エージェントで工程を進めたときに出力されたファイルで、内容を書き換えていません。
ファイルの中の「作業5」「答え3」「H7」などは、この例題で工程を進めたときに AI が付けた、作業と確認の記録の番号です。
ファイルの中のコメントには、test_conditions.py、test_h3_capacity.py、Shop.tla、Payment.dfy、04-result.md など、このサンプルに含めていないファイルの名前も出てきます。
人が確認したという記録のファイルを含めていないので、`ticket_after` のフォルダでは、スキルの「前の工程の続き」の手順を実行できません。

## スキルを試す

`ticket` のフォルダだけを、作業する場所にコピーします。`ticket_after` を一緒に置くと、AI が答えを読むおそれがあります。
スキルをコピーする場所と設定の方法は、`ch08` のフォルダの README.md で説明しています。

~~~text
/fm-spec-check requirements.md を調べてください。
~~~

## 2つの条件の判定を比較する

環境変数 `CZT_JAR` に czt.jar の場所を設定し、Hypothesis と pytest をインストールした Python の仮想環境を有効にしてから、`ticket_after` のフォルダで次のコマンドを実行します。

~~~text
python same_examples.py
~~~

次の表が表示されれば、正しく実行できています。「わざと誤らせた条件」は、すでに予約した枚数を加え忘れた条件です。

~~~text
| すでに予約した枚数 | 申し込みの枚数 | Z の条件 | Python の条件 | わざと誤らせた条件 |
|---|---|---|---|---|
| 0枚 | 2枚 | 満たす | 満たす | 満たす |
| 1枚 | 1枚 | 満たす | 満たす | 満たす |
| 1枚 | 2枚 | 満たさない | 満たさない | 満たす |
| 2枚 | 1枚 | 満たさない | 満たさない | 満たす |

Z の条件と Python の条件の判定: すべて一致した
~~~

## テストとモデルを実行する

`ticket_after` のフォルダで、次のコマンドを実行します。

| コマンド | 正しい結果 |
|---|---|
| `python -m pytest -q` | 26件のテストに合格する |
| `python -m pytest -q fm-out/verify` | 20件のテストに合格する |

修正する前のコードで誤りが見つかることを確認するときは、`ticket_after` の `fm-out` を、コピーした `ticket` のフォルダの中にコピーし、そこで2つ目のコマンドを実行します。20件のうち5件が不合格になります。

モデルは、`ticket_after/fm-out/verify` のフォルダで、`java -cp <tla2tools.jar の場所> tlc2.TLC -deadlock ShopDesignPerPerson` のように実行します。`ShopDesignWithinCap` も同じです。どちらも違反は見つかりません。
