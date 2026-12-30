// 支払額の求め方の条件を追加した記述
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
  var due := total - total / 10 - coupon;
  if due < 0 then 0 else due
}
