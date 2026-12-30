// 修正した後の支払額の計算（検証に成功する）
function Pay(total: nat, coupon: nat): int
  ensures 0 <= Pay(total, coupon) <= total
{
  var due := total - total / 10 - coupon;
  if due < 0 then 0 else due
}
