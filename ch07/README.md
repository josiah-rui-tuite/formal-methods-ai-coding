# 第7章のサンプル: 変更のレビューとリリースの判定

保存した検査を変更のたびに再実行し、検査に使う条件が弱められていないかを確認するためのサンプルです。
検査の実行と、変更した所を取り出す作業はプログラムが、変更の意味の説明と、検査の記録の案を書く作業は AI エージェントが行います。変更を承認するかどうかは、人が決めます。

| ファイル | 内容 |
|---|---|
| requirements.md | 注文サイトの要求仕様書（第5章の requirements_answered.md と同じ内容） |
| before | 変更の前のコードと、保存した検査 |
| after | 割引率を誤って5%に変え、Dafny の条件も弱めた後のコードと検査 |
| rewrite | 割引の計算の結果を変えずに、書き方だけを修正した後のコードと検査 |
| 各フォルダの check-list.txt | 保存した検査の一覧 |
| check_change.py | 検査のファイルの変更を取り出し、保存した検査を実行するプログラム |
| agents/change-reader.md | 検査のファイルの変更の意味を、日本語で説明する AI エージェント |
| agents/record-writer.md | 検査の記録の案を書く AI エージェント |

## 準備

1. Python 3.12 以降、pytest、Hypothesis、Dafny、Claude Code を用意します。Dafny の場所を、環境変数 `DAFNY` に設定します。pytest、Hypothesis、Dafny を入手する方法は、本書の付録Aの A.3 で説明しています。
2. 作業するフォルダを作り、`agents` のファイルを `.claude/agents/` に、`before`、`after`、`requirements.md`、`check_change.py` を直下にコピーします。

## 使い方

1. 開発者: `python check_change.py compare before after` と `python check_change.py run after` を実行し、changes.md と check-result.md を読みます。
2. 開発者: Claude Code に、`record-writer エージェントに、check-result.md と changes.md を読ませて、after フォルダの検査の記録の案を、record.md に書かせてください。` と指示し、空いている欄を自分で書き入れます。
3. レビュー担当者: 開発者から受け取った check-result.md と record.md を、作業するフォルダにコピーし、`python check_change.py same after` で、検査した後に変わったファイルが無いかを調べます。すべての検査が合格し、照合の欄が埋まっていることも確認します。
4. レビュー担当者: `python check_change.py compare before after` を自分で実行します。検査のファイルに変更があれば、Claude Code に、`change-reader エージェントに、changes.md を読ませて、before から after への検査のファイルの変更を、change-report.md に説明させてください。` と指示します。
5. レビュー担当者: `python check_change.py report before after` で、書き漏らした変更が無いかを調べてから、change-report.md を、承認する人が自分で書いた承認の内容と照合します。
6. リリースの担当者: `python check_change.py same リリースするコードのフォルダの名前` で、検査した後に変わったファイルが無いかを調べます。

`after` では、test_pay.py が不合格に、pay.dfy が合格になるのが正しい結果です。`rewrite` では、2件とも合格になります。
`rewrite` を試すときは、別の作業するフォルダを作り、`rewrite` を `after` という名前でコピーします。`before`、`requirements.md`、`check_change.py` も、そのフォルダにコピーします。
一覧に書いたファイルが見つからないとき、check_change.py は「調べることができなかった」と表示します。`run` の「合格」だけでは、検査が弱められていないことは分からないので、`compare` の結果も必ず確認します。
check_change.py は、変更の意味や、条件が弱くなったかどうかを判定しません。
