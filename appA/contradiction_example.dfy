// 事前条件が互いに矛盾している関数 Pay を、要件の例の値で呼び出し、矛盾を見つける例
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

method Example()
{
  var p := Pay(3000, 500);
}
