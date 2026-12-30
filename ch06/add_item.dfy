// 商品を1つ追加すると、合計金額はその価格だけ増える（証明を補助する記述なし。検証に失敗する）
function Total(prices: seq<nat>): nat
{
  if |prices| == 0 then 0 else prices[0] + Total(prices[1..])
}
lemma AddItem(prices: seq<nat>, price: nat)
  ensures Total(prices + [price]) == Total(prices) + price
{
}
