# 誤り: 割引の額の1円未満を切り捨てでなく切り上げている
# 根拠: 「会員は、合計金額の10%（1円未満は切り捨て）の割引を受けられる。」
# 例: pay(15, 0)
def pay(total, coupon):
    return max(0, total - (-(-total // 10)) - coupon)
