---- MODULE Counter ----
\* 再試行の回数に上限が無いので、TLC の検査が終わらないモデル
EXTENDS Naturals
VARIABLE retries
Init == retries = 0
Retry == retries' = retries + 1
Next == Retry
NotNegative == retries >= 0
====
