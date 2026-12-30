// わざと入れた誤り: 割引率を5%にする
function Expected(total: nat, coupon: nat): int
{
  if total - total / 10 - coupon < 0 then 0
  else total - total / 10 - coupon
}

function Pay(total: nat, coupon: nat): int
  ensures 0 <= Pay(total, coupon) <= total
  ensures Pay(total, coupon) == Expected(total, coupon)
{
  var due := total - total / 20 - coupon;
  if due < 0 then 0 else due
}
