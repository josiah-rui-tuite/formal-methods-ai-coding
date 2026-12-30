// 修正する前の支払額の計算（検証に失敗する）
function Pay(total: nat, coupon: nat): int
  ensures 0 <= Pay(total, coupon) <= total
{
  total - total / 10 - coupon
}
