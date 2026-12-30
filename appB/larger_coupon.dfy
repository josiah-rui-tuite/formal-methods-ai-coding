function Pay(total: nat, coupon: nat): int
{
  var due := total - total / 10 - coupon;
  if due < 0 then 0 else due
}
lemma LargerCoupon(total: nat, coupon: nat)
  ensures Pay(total, coupon + 1) <= Pay(total, coupon)
{
}
