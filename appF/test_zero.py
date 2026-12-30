from hypothesis import given
from hypothesis import strategies as st


def pay(total, coupon):
    return max(0, total - total // 10 - coupon)


amounts = given(
    total=st.integers(0, 100_000),
    coupon=st.integers(0, 1_000),
)


@amounts
def test_formula(total, coupon):
    discounted = total - total // 10
    if coupon > discounted:
        assert pay(total, coupon) == 0
    else:
        assert pay(total, coupon) == discounted - coupon


@amounts
def test_never_negative(total, coupon):
    assert pay(total, coupon) >= 0


@amounts
def test_not_over_total(total, coupon):
    assert pay(total, coupon) <= total


def test_confirmed_examples():
    assert pay(3000, 500) == 2200
    assert pay(555, 0) == 500
    assert pay(500, 500) == 0
