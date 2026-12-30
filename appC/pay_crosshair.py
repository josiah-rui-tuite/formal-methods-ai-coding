# 割引の計算を CrossHair で調べる（第5章の例）
def pay(total: int, coupon: int) -> int:
    """
    pre: total >= 0 and coupon >= 0
    post: __return__ >= 0
    """
    return total - total // 10 - coupon


def pay_fixed(total: int, coupon: int) -> int:
    """
    pre: total >= 0 and coupon >= 0
    post: __return__ >= 0
    """
    return max(0, total - total // 10 - coupon)
