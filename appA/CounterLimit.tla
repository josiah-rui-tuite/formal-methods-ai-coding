---- MODULE CounterLimit ----
\* 再試行の回数に上限が無い設計のまま、TLC が調べる範囲だけを制限したモデル
EXTENDS Naturals
VARIABLE retries
Init == retries = 0
Retry == retries' = retries + 1
Next == Retry
NotNegative == retries >= 0
Limit == retries <= 3
====
