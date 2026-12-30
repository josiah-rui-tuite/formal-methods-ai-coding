---- MODULE CounterMax ----
\* 設計で決まっている再試行の回数の上限を、操作の条件に記述したモデル
EXTENDS Naturals
VARIABLE retries
Init == retries = 0
Retry == retries < 3 /\ retries' = retries + 1
Next == Retry
NotNegative == retries >= 0
====
