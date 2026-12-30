function Order(held: nat, n: nat): nat
  requires held <= 2
  ensures Order(held, n) <= 2
  ensures held + n <= 2 ==> Order(held, n) == held + n
  ensures held + n > 2 ==> Order(held, n) == held
{
  if held + n <= 2 then held + n else held
}
