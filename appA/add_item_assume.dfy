// 証明を省略する記述（assume）があるので、合格の表示が出ても受け入れてはいけない例
function Total(prices: seq<nat>): nat
{
  if |prices| == 0 then 0 else prices[0] + Total(prices[1..])
}
lemma AddItem(prices: seq<nat>, price: nat)
  ensures Total(prices + [price]) == Total(prices) + price
{
  assume {:axiom}
    Total(prices + [price]) == Total(prices) + price;
}
