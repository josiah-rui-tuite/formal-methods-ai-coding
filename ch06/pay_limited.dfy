// 条件に誤りがある例（条件2が、合計金額が2,000,000円以下の注文だけを対象にしている。検証には成功する）
function Expected(total: nat, coupon: nat): int
{
  if total - total / 10 - coupon < 0 then 0
  else total - total / 10 - coupon
}

function Pay(total: nat, coupon: nat): int
  ensures 0 <= Pay(total, coupon) <= total  // 条件1
  ensures total <= 2000000 ==>
    Pay(total, coupon)
      == Expected(total, coupon)  // 条件2
{
  var due := total - total / 10 - coupon;
  if due < 0 then 0 else due
}
