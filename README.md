# 「AIコーディングのための形式手法入門」のサンプル

書籍「AIコーディングのための形式手法入門」で説明する、コード、テスト、モデル、AI エージェントの指示、Claude Code のスキルです。

## 最初に読む所

1. 付録Aの A.1 に従って、サンプルとツールのフォルダを用意します。
2. 付録Aの A.2 から A.4 に従って、試したい章のサンプルで使うツールを準備します。すべてのツールを一度に準備する必要はありません。
3. 試したい章のフォルダの README.md を読み、書かれている手順で実行します。

初めて試すときは、第3章のサンプルの `ch03` から始めると、本書の説明の順に進めることができます。

## フォルダの一覧

| フォルダ | 内容 | 主に使うツール |
|---|---|---|
| ch03 | 要件の曖昧な箇所を見つけ、解釈を Z で確かめる例 | Claude Code、CZT、Python |
| ch04 | 要求仕様書から並行処理の設計を書き出し、TLA+ のモデルを TLC で調べる例 | Claude Code、TLC、Python |
| ch05 | 要求仕様書から条件を書き出し、Hypothesis でコードの誤りを見つける例 | Claude Code、Hypothesis、pytest |
| ch06 | 割引の計算を Dafny で証明する例 | Claude Code、Dafny、Python |
| ch07 | 変更した後のコードと、検査のファイルの変更を調べる例 | Claude Code、Python、Hypothesis、pytest、Dafny |
| ch08 | 形式手法のツールを Claude Code に使わせるスキル `fm-spec-check` | Claude Code、CZT、TLC、Hypothesis、pytest、Dafny |
| ch09 | チケットの販売システムの例題と、スキルを使って工程を進めた後のファイル | ch08 と同じ |
| appA | エラーが表示される検査や、終わらない検査の例 | CZT、TLC、Dafny |
| appB | 4つのツールの記述の書き方の例と、条件の型ごとの例 | CZT、TLC、Hypothesis、pytest、Dafny |
| appC | 第3章から第6章の問題を、類似ツールで記述した例 | VDMJ、Alloy、SPIN、CrossHair、fast-check、z3-solver、Lean |
| appE | 保存した検査をまとめて実行するスクリプトと、CI の設定例 | CZT、TLC、Hypothesis、pytest、Dafny |
| appF | すでにあるコードから見つけた条件の候補を調べるテスト | Hypothesis、pytest |

サンプルには、誤りをわざと含めたファイルも入っています。検査が不合格になるのが正しい結果のファイルは、それぞれのフォルダの README.md で説明しています。

## 実行するときの注意

- コマンドは、Windows の PowerShell に入力する書き方で示しています。
- 動作を確認したツールの版は、付録Aと付録Cに書いてあります。
- サンプルは、本書の説明のために作った例です。業務で使うシステムに、そのまま組み込むことは想定していません。

## ライセンス

MIT License です。検査に使うツールは、このサンプルに含まれていません。ツールのライセンスは、それぞれの配布元で確認してください。
