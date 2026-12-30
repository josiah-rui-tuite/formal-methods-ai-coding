from hypothesis import given
from hypothesis import strategies as st


def cancel(remaining, reserved, n):
    return remaining + n, reserved - n


@given(
    remaining=st.integers(0, 100),
    reserved=st.integers(0, 100),
    n=st.integers(0, 100),
)
def test_capacity_unchanged(remaining, reserved, n):
    new_remaining, new_reserved = cancel(
        remaining, reserved, n
    )
    total = remaining + reserved
    assert new_remaining + new_reserved == total
