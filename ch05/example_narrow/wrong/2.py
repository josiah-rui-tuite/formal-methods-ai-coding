# 誤り: 割引の割合が10%でなく5%になっている
# 根拠: 「会員は、合計金額の10%（1円未満は切り捨て）の割引を受けられる。」
# 例: pay(1000, 0)
def pay(total, coupon):
    return max(0, total - total // 20 - coupon)
