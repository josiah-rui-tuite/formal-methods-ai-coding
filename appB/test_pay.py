from hypothesis import given
from hypothesis import strategies as st


def pay(total, coupon):
    return max(0, total - total // 10 - coupon)


def expected(total, coupon):
    discounted = total - total // 10
    if coupon >= discounted:
        return 0
    return discounted - coupon


@given(
    total=st.integers(0, 100_000),
    coupon=st.integers(0, 1_000),
)
def test_expected(total, coupon):
    assert pay(total, coupon) == expected(total, coupon)


@given(
    total=st.integers(0, 100_000),
    coupon=st.integers(0, 999),
)
def test_larger_coupon(total, coupon):
    assert pay(total, coupon + 1) <= pay(total, coupon)
