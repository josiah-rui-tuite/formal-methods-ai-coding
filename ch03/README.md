# 第3章のサンプル: 要件の曖昧な箇所を見つけ、解釈を Z で確かめる

Z の書き方を覚えていなくても使えるように、要件の解釈を Z で記述する作業と、例ごとの結果を計算する作業を AI エージェントに任せる作例です。

| ファイル | 内容 |
|---|---|
| requirements.md | 要件の文章（チケットの購入上限） |
| expected.md | 2つの解釈と、例ごとの期待する結果を、人が書いたファイル |
| agents/ambiguity-finder.md | 要件の曖昧な箇所を見つける AI エージェント |
| agents/z-writer.md | 解釈を Z で書き、例を計算させる AI エージェント |
| agents/z-reader.md | Z の記述を日本語で説明する AI エージェント |
| check_examples.py | 例の結果を ZLive（CZT に含まれる、Z の記述を計算するツール）で計算し、期待する結果と照合するプログラム |
| ticket.tex、examples.zin、examples_order.zin | Z の記述と、計算する例 |
| ticket_wrong.tex、examples_wrong.zin | わざと書き間違えた Z の記述と、計算する例。「不一致」が1件表示される |

## 準備

1. Claude Code、Python 3.12 以降、Java を用意します。
2. CZT の czt.jar を入手し、その場所を環境変数 `CZT_JAR` に設定します。入手の方法は、本書の付録Aの A.3 で説明しています。`java` が PATH に無いときは、環境変数 `JAVA_EXE` に java の実行ファイルの場所を設定します。`ambiguity-finder` だけを使うときは、CZT と Java は必要ありません。
3. `agents` のファイルを、作業するフォルダの `.claude/agents/` にコピーします。`requirements.md` と `check_examples.py` は、作業するフォルダの直下にコピーします。

## 使い方

Claude Code で、次の順に指示します。

1. `ambiguity-finder エージェントに、requirements.md を調べさせてください。` 結果は ambiguity.md に書かれます。
2. 人が、確かめる解釈と、例ごとの期待する結果を expected.md に書きます。
3. `z-writer エージェントに、requirements.md と expected.md を渡して、解釈を Z で書かせ、例を計算させてください。` 結果は limit.tex、examples.zin、result.md に書かれます。
4. `z-reader エージェントに、limit.tex を読ませてください。` 説明は reading.md に書かれます。

AI エージェントを使わずに、完成した例の結果を見ることもできます。このフォルダで次のコマンドを実行すると、例ごとの計算の結果が、期待する結果と照合した表で表示されます。

| コマンド | 正しい結果 |
|---|---|
| `python check_examples.py examples.zin` | 12件のうち、12件が一致する |
| `python check_examples.py examples_order.zin` | 4件のうち、4件が一致する |
| `python check_examples.py examples_wrong.zin` | 12件のうち、11件が一致する。書き間違えた Z の記述で計算した1件は「不一致」と表示される |

AI エージェントは、曖昧な箇所を見落としたり、Z を書き間違えたりすることがあります。手順3で result.md に書かれた照合の表と、手順4で reading.md に書かれた説明を、人が確認してください。
