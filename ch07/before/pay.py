# 会員の支払額の計算
def pay(total, coupon):
    return max(0, total - total // 10 - coupon)
