// 目標の個数に足りない商品を、12個入りの箱で発注する計算
function Boxes(stock: nat, target: nat): nat
  requires stock <= target
  ensures stock + Boxes(stock, target) * 12 >= target
  ensures stock + Boxes(stock, target) * 12 < target + 12
{
  var shortage := target - stock;
  if shortage % 12 == 0 then shortage / 12
  else shortage / 12 + 1
}

lemma Examples()
{
  assert Boxes(30, 50) == 2;
  assert Boxes(26, 50) == 2;
  assert Boxes(50, 50) == 0;
}
