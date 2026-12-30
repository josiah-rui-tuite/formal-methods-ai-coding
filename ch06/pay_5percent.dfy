// 割引率を誤って5%にした計算（条件は範囲だけ）
function Pay(total: nat, coupon: nat): int
  ensures 0 <= Pay(total, coupon) <= total  // 条件1
{
  var due := total - total / 20 - coupon;
  if due < 0 then 0 else due
}
