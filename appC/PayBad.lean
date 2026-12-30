-- 修正する前の割引の計算（支払額が0円を下回ることがあるので、証明に失敗する）
def pay (total coupon : Nat) : Int :=
  (total : Int) - total / 10 - coupon

theorem pay_range (total coupon : Nat) :
    0 ≤ pay total coupon ∧ pay total coupon ≤ total := by
  unfold pay
  omega
