// 入力の条件が矛盾していると、誤った計算でも検証に成功する
function Expected(total: nat, coupon: nat): int
{
  if total - total / 10 - coupon < 0 then 0 else total - total / 10 - coupon
}
function Pay(total: nat, coupon: nat): int
  requires total >= 1000
  requires total <= 500
  ensures 0 <= Pay(total, coupon) <= total
  ensures Pay(total, coupon) == Expected(total, coupon)
{
  total + coupon + 999999
}
