# 誤り: 合計金額が50,000円以上のときだけ、クーポンの額を引いていない
# 根拠: 「支払額は、合計金額から、この割引の額とクーポンの額を引いた金額とする。」
# 例: pay(50000, 100)
def pay(total, coupon):
    if total >= 50000:
        coupon = 0
    return max(0, total - total // 10 - coupon)
