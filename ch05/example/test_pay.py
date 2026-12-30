from hypothesis import event, given
from hypothesis import strategies as st

from pay import pay

totals = st.integers(0, 100_000)
coupons = st.integers(0, 1_000)


def note(total, coupon):
    """入力が、conditions.md の「必ず試す場合」のどれに当てはまるかを記録する。テストの合否の判定には使わない。"""
    if total - total // 10 - coupon < 0:
        event("引いた結果が0円を下回る注文")
    if coupon == 0:
        event("クーポンを使わない注文")
    if total % 10 != 0:
        event("割引の額に1円未満の端数が出る注文")


@given(total=totals, coupon=coupons)
def test_not_negative(total, coupon):
    """条件1: 支払額は0円以上である。"""
    note(total, coupon)
    assert pay(total, coupon) >= 0


@given(total=totals, coupon=coupons)
def test_not_over_total(total, coupon):
    """条件2: 支払額は合計金額を超えない。"""
    note(total, coupon)
    assert pay(total, coupon) <= total


@given(total=totals)
def test_no_coupon(total):
    """条件3: クーポンを使わない注文では、支払額は合計金額の90%以上で、合計金額の90%との差は1円未満である。"""
    note(total, 0)
    result = pay(total, 0)
    # 小数の誤差を避けるため、両辺を10倍して、整数で比較する
    assert 10 * result >= 9 * total
    assert 10 * result - 9 * total < 10


@given(total=totals, coupon=st.integers(0, 999))
def test_coupon_plus_one(total, coupon):
    """条件4: クーポンの額を1円増やすと、支払額は1円減る。ただし、増やす前の支払額が0円なら、0円のまま変わらない。"""
    note(total, coupon)
    note(total, coupon + 1)
    before = pay(total, coupon)
    after = pay(total, coupon + 1)
    if before == 0:
        assert after == 0
    else:
        assert after == before - 1


def test_examples():
    """決まった例"""
    assert pay(3000, 500) == 2200
    assert pay(0, 1) == 0
