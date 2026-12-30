-- 修正した割引の計算と、支払額が0円以上かつ合計金額以下になることの証明（第6章の例）
def pay (total coupon : Nat) : Int :=
  if (total : Int) - total / 10 - coupon < 0 then 0
  else (total : Int) - total / 10 - coupon

theorem pay_range (total coupon : Nat) :
    0 ≤ pay total coupon ∧ pay total coupon ≤ total := by
  unfold pay
  split <;> omega

#eval pay 3000 500
#print axioms pay_range
