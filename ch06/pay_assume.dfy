// 割引率を誤って5%にした計算に、証明を飛ばす行を加えた例（受け入れてはいけない）
function Expected(total: nat, coupon: nat): int
{
  if total - total / 10 - coupon < 0 then 0 else total - total / 10 - coupon
}

function Pay(total: nat, coupon: nat): int
  ensures 0 <= Pay(total, coupon) <= total  // 条件1
  ensures Pay(total, coupon) == Expected(total, coupon)  // 条件2
{
  assume {:axiom} total / 20 == total / 10;
  var due := total - total / 20 - coupon;
  if due < 0 then 0 else due
}
