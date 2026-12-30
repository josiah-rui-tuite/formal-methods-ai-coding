// わざと入れた誤り: 引いた結果が0円を下回っても、そのまま返す
function Expected(total: nat, coupon: nat): int
{
  if total - total / 10 - coupon < 0 then 0
  else total - total / 10 - coupon
}

function Pay(total: nat, coupon: nat): int
  ensures 0 <= Pay(total, coupon) <= total
  ensures Pay(total, coupon) == Expected(total, coupon)
{
  total - total / 10 - coupon
}
