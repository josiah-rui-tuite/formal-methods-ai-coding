-- 結果の型を Nat（0以上の整数）にすると、修正する前の計算でも結果が 0 を下回らないので、誤りが見つからない例
def payNat (total coupon : Nat) : Nat :=
  total - total / 10 - coupon

theorem payNat_range (total coupon : Nat) :
    0 ≤ payNat total coupon ∧ payNat total coupon ≤ total := by
  unfold payNat
  omega

#eval payNat 0 1
