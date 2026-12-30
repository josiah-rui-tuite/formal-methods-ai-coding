# 誤り: クーポンの額を先に引いてから、その残りに10%の割引をしている
# 根拠: 「支払額は、合計金額から、この割引の額とクーポンの額を引いた金額とする。」
# 例: pay(1000, 100)
def pay(total, coupon):
    rest = total - coupon
    return max(0, rest - rest // 10)
