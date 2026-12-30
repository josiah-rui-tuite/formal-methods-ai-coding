from hypothesis import given
from hypothesis import strategies as st


def pay(total, coupon):
    return max(0, total - total // 10 - coupon)


def test_example():
    assert pay(3000, 500) == 2200


@given(total=st.integers(0, 100_000), coupon=st.integers(0, 1_000))
def test_never_negative(total, coupon):
    assert pay(total, coupon) >= 0
