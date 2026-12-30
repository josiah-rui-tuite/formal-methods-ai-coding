function Cancel(
  remaining: nat, reserved: nat, n: nat
): (nat, nat)
  requires n <= reserved
  ensures Cancel(remaining, reserved, n).0
          + Cancel(remaining, reserved, n).1
          == remaining + reserved
{
  (remaining + n, reserved - n)
}
