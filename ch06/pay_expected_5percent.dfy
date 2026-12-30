// 支払額の求め方の条件がある記述で、計算の割引率だけを誤って5%にした例（検証に失敗する）
function Expected(total: nat, coupon: nat): int
{
  if total - total / 10 - coupon < 0 then 0
  else total - total / 10 - coupon
}

function Pay(total: nat, coupon: nat): int
  ensures 0 <= Pay(total, coupon) <= total  // 条件1
  ensures Pay(total, coupon)
    == Expected(total, coupon)  // 条件2
{
  var due := total - total / 20 - coupon;
  if due < 0 then 0 else due
}
