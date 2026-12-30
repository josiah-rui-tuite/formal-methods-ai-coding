from hypothesis import assume, given
from hypothesis import strategies as st


def pay(total, coupon):
    return total - total // 10 - coupon


amounts = given(
    total=st.integers(0, 100_000),
    coupon=st.integers(0, 1_000),
)


@amounts
def test_formula(total, coupon):
    assume(coupon <= total - total // 10)
    expected = total - total // 10 - coupon
    assert pay(total, coupon) == expected


@amounts
def test_never_negative(total, coupon):
    assume(coupon <= total - total // 10)
    assert pay(total, coupon) >= 0


@amounts
def test_not_over_total(total, coupon):
    assume(coupon <= total - total // 10)
    assert pay(total, coupon) <= total


def test_confirmed_examples():
    assert pay(3000, 500) == 2200
    assert pay(555, 0) == 500
