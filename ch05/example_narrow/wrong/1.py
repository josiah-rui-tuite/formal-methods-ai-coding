# 誤り: 引いた結果が0円を下回るときに0円にする処理が抜けている
# 根拠: 「引いた結果が0円を下回るときは、支払額を0円とする。」
# 例: pay(500, 1000)
def pay(total, coupon):
    return total - total // 10 - coupon
