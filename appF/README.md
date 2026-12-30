# 付録Fのサンプル: コードから見つけた条件の候補を調べるテスト

要件の文章が残っていない割引の計算について、AI が挙げた条件の候補を、Hypothesis で調べる例です。付録Fの F.4 で説明しています。

| ファイル | 内容 | 正しい結果 |
|---|---|---|
| test_candidates.py | 今のコードを、条件の候補で調べるテスト | `1 failed, 2 passed`。「支払額は0円以上である」という候補を調べる `test_never_negative` だけが不合格になる |
| test_zero.py | 担当者が「支払額を0円とする」と答えた場合の、修正したコードとテスト | `4 passed` |
| test_coupon_limit.py | 担当者が「割引後の金額を超えるクーポンは使えない」と答え、クーポンの額を確認する処理がある場合のテスト | `4 passed` |

test_candidates.py が不合格になっても、それだけでは、コードが誤っているとは言えません。「支払額は0円以上である」は AI の推測なので、その条件が正しいかどうかを担当者に確認します。

## 実行方法

付録Aの A.1 から A.3 に従って Python の環境と Hypothesis、pytest を準備してから、PowerShell で実行します。

```
cd C:\fm
.\.venv\Scripts\Activate.ps1
cd C:\fm\samples\appF
python -m pytest test_candidates.py -q --tb=short
python -m pytest test_zero.py -q --tb=short
python -m pytest test_coupon_limit.py -q --tb=short
```
