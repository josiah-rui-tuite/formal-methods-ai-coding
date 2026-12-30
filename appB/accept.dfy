function Accept(
  accepted: set<int>, reserved: nat, id: int
): (set<int>, nat)
{
  if id in accepted then (accepted, reserved)
  else (accepted + {id}, reserved + 1)
}
lemma AcceptTwice(
  accepted: set<int>, reserved: nat, id: int
)
  ensures var first := Accept(accepted, reserved, id);
          Accept(first.0, first.1, id) == first
{
}
