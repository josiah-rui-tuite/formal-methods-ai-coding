// チケットの購入上限の2つの解釈（第3章の例）
one sig Order { held, n, newHeld: Int }

pred buyPerOrder {
  Order.n <= 2
  Order.newHeld = plus[Order.held, Order.n]
}
pred buyInTotal {
  plus[Order.held, Order.n] <= 2
  Order.newHeld = plus[Order.held, Order.n]
}
// すでに2枚買った人が、もう2枚注文する
pred example { Order.held = 2 and Order.n = 2 }
// まだ1枚も買っていない人が、2枚注文する
// （どちらの解釈でも受け付ける）
pred firstOrder { Order.held = 0 and Order.n = 2 }
// 業務で起こり得る注文
// （0枚から4枚まで買った人が、1枚以上注文する）
pred possible {
  Order.held >= 0 and Order.held <= 4 and Order.n >= 1
}

perOrder: run { example and buyPerOrder } for 5 Int
inTotal: run { example and buyInTotal } for 5 Int
// 2つの解釈で、受け付けるかどうかが分かれる注文を探す
differ: run {
  possible and buyPerOrder and not buyInTotal
} for 5 Int
// 制約が矛盾していないことの確認
perOrderFirst: run { firstOrder and buyPerOrder } for 5 Int
inTotalFirst: run { firstOrder and buyInTotal } for 5 Int
