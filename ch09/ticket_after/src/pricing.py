"""会員の支払額を計算する。金額の単位は円で、すべて整数で扱う。"""

MAX_COUPON = 1_000


def pay(total: int, coupon: int) -> int:
    """合計金額とクーポンの額から、支払額を求める。"""
    discount = total // 10
    return max(total - discount - coupon, 0)
