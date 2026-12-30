# 会員の支払額の計算
def pay(total, coupon):
    discount = total // 10
    due = total - discount - coupon
    return due if due > 0 else 0
