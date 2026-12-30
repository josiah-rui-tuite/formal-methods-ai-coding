# 誤り: クーポンの額を500円までしか引いていない
# 根拠: 「支払額は、合計金額から、この割引の額とクーポンの額を引いた金額とする。」
# 例: pay(10000, 1000)
def pay(total, coupon):
    return max(0, total - total // 10 - min(coupon, 500))
