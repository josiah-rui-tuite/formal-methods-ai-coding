def pay(total, coupon):
    return max(0, total - total // 10 - coupon)
