# 会員の支払額の計算（第5章で誤りを修正した後のコード）
def pay(total, coupon):
    return max(0, total - total // 10 - coupon)
