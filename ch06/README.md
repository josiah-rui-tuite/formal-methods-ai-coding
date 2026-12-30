# 第6章のサンプル: 重要な計算を Dafny で証明し、意味のある成功かどうかを確認する

Dafny の書き方を覚えていなくても使えるように、要求仕様書から条件を書き出す作業、計算と条件を Dafny で書く作業、検証を、AI エージェントに任せる作例です。
書き出された条件を要求仕様書と照合することと、期待する結果を計算することは、人が行います。

| ファイル | 内容 |
|---|---|
| requirements.md | 要求仕様書（会員の注文の支払い）。金額の下限と上限は書かれていない |
| requirements_answered.md | AI エージェントの質問への答えを書き加えた後の要求仕様書 |
| conditions.md | 条件、期待する結果の例、わざと入れる誤りを書いた、完成した例。人が確認し、期待する結果を計算した物 |
| agents/condition-extractor.md | 要求仕様書から、条件、例の入力、わざと入れる誤りを conditions.md に書き出す AI エージェント |
| agents/dafny-writer.md | 計算と条件を Dafny で書き、検証する AI エージェント |
| agents/dafny-reader.md | Dafny の条件を日本語で説明する AI エージェント |
| check_proof.py | 証明の結果、証明を飛ばす書き方、入力の制限、例の結果、わざと入れた誤りを調べて、result.md に表を書くプログラム |
| pay_expected.dfy | 完成した記述の例 |
| wrong/1.dfy から 3.dfy | わざと誤りを入れた計算 |
| pay.py | 第5章で修正した後の Python の計算 |
| pay.dfy、pay_bad.dfy、pay_5percent.dfy、pay_expected_5percent.dfy、pay_assume.dfy、pay_limited.dfy、contradiction.dfy、add_item.dfy、add_item_ok.dfy | 書籍の本文と付録で説明する Dafny の記述。わざと誤りを入れた記述も含む。正しい結果は「サンプルの記述を調べる」で説明する |

## 準備

1. Claude Code、Python 3.12 以降、Dafny 4.11.0 を用意します。Dafny を入手する方法は、本書の付録Aの A.3 で説明しています。
2. 環境変数 `DAFNY` に、Dafny.exe の場所を設定します。Python への変換も AI に任せるときは、Dafny.exe のあるフォルダを `Path` に加えます。
3. 作業するフォルダを作り、`requirements.md`、`check_proof.py`、`pay.py` をコピーします。`conditions.md` は AI エージェントが書くので、コピーしません。`agents` のファイルは、作業するフォルダの `.claude/agents/` にコピーします。

## 使い方

1. Claude Code で、次のように指示します。結果は conditions.md に書かれます。

   ```
   condition-extractor エージェントに、requirements.md を読ませて、
   支払額の計算の条件を conditions.md に書き出させてください。
   計算のファイルは pay.dfy、関数は Pay(total, coupon) とします。
   total は合計金額、coupon はクーポンの額、結果は支払額です。
   ```

2. 人が、conditions.md を requirements.md と照合します。「要求仕様書から決まらないこと」に質問があれば、答えを requirements.md に書き加え、`requirements.md に、質問への答えを書き加えました。condition-extractor エージェントに、答えを conditions.md に反映させてください。` と指示します。すべての質問の答えが反映されると、この項目は「- 無し」の1行だけになります。
3. 人が、「期待する結果の例」の空欄に、要求仕様書から計算した結果を書きます。AI には計算させません。表の値は、数か「はい」「いいえ」で書き、単位を付けるなら、1つの列で同じ単位にそろえます。
4. Claude Code で、`dafny-writer エージェントに、requirements.md と conditions.md を渡して、計算と条件を Dafny で書かせ、検証させてください。` と指示します。結果は result.md に書かれます。
5. `dafny-reader エージェントに、pay.dfy を読ませてください。` と指示します。説明は reading.md に書かれます。
6. 人が、result.md と reading.md を、要件と条件の文と照合します。
7. 条件を確認したら、人が pay.dfy を approved フォルダにコピーし、`python check_proof.py` をもう一度実行します。result.md の「人が確認した後の、条件の変更」に「変わっていない」と表示されることを確認します。その後は、検証するたびに、確認した条件が変わっていないかも調べます。「変わっている」と表示されたら、理由を確認する前に approved フォルダへコピーしてはいけません。conditions.md を修正していなければ、dafny-writer に、条件を conditions.md に合わせて修正させます。要件が変わって conditions.md を修正した後なら、人が手順5と手順6の確認をやり直してから、approved フォルダの pay.dfy を新しい記述に置き換えます。

conditions.md に間違いが見つかったときは、`conditions.md の条件3は、要求仕様書に根拠がありません。condition-extractor エージェントに、conditions.md から条件3を取り除かせてください。` のように、修正する所を示して修正させます。

「要求仕様書から決まらないこと」が「- 無し」の1行だけになっていないときや、期待する結果の例に、空欄か、読み取ることができない値（「100万円」など）があるときは、check_proof.py は「確認が必要」と表示し、理由か、その行を示して、検証を始めません。


result.md に「確認が必要な所は無い」と表示されても、条件が要件に合っているとは限りません。`pay_limited.dfy` は、条件に誤りがあるのに、そう表示される例です。reading.md を、人が確認してください。
「型のほかに、入力を制限する条件」の行に、conditions.md に無い制限があっても、「確認が必要」とは表示されません。この行は、人が conditions.md と照合してください。

## サンプルの記述を調べる

サンプルのうち、支払額の計算の記述（add_item.dfy と add_item_ok.dfy のほかの物）は、`python check_proof.py pay_expected.dfy` のように、ファイルの名前を付けて調べることができます。
Dafny の検証だけを実行するときは、PowerShell で `& $env:DAFNY verify pay_expected.dfy` のように入力します。検証の正しい結果は、次のとおりです。

| ファイル | 検証の正しい結果 |
|---|---|
| pay.dfy、pay_expected.dfy、add_item_ok.dfy | 成功する |
| pay_bad.dfy、pay_expected_5percent.dfy、wrong/1.dfy から 3.dfy | 失敗する。計算に誤りがある例である |
| add_item.dfy | 失敗する。計算は正しいが、証明を補助する記述が無い例である。その記述を加えた物が add_item_ok.dfy である |
| pay_5percent.dfy、pay_assume.dfy、pay_limited.dfy、contradiction.dfy | 成功する。計算か条件に誤りがあっても、検証に成功する場合があることを示す例である |

check_proof.py が読み取るのは、function、predicate、lemma だけで書いた記述です。ほかの書き方があると、「読み取ることができない書き方」と表示し、「確認が必要」とします。
