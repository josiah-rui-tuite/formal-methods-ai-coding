# 誤り: クーポンの額を引かずに足している（支払額が合計金額を超える）
# 根拠: 「支払額は、合計金額から、この割引の額とクーポンの額を引いた金額とする。」
# 例: pay(1000, 500)
def pay(total, coupon):
    return max(0, total - total // 10 + coupon)
