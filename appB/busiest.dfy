method Busiest(visitors: seq<nat>) returns (most: nat)
  requires |visitors| > 0
  ensures forall i ::
    0 <= i < |visitors| ==> visitors[i] <= most
  ensures most in visitors
{
  most := visitors[0];
  var n := 1;
  while n < |visitors|
    invariant 1 <= n <= |visitors|
    invariant forall i :: 0 <= i < n ==> visitors[i] <= most
    invariant most in visitors
  {
    if visitors[n] > most {
      most := visitors[n];
    }
    n := n + 1;
  }
}
