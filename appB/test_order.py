from hypothesis import given
from hypothesis import strategies as st


def order(held, n):
    if held + n <= 2:
        return held + n
    return held


@given(held=st.integers(0, 2), n=st.integers(1, 10))
def test_total_limit(held, n):
    assert order(held, n) <= 2


@given(held=st.integers(0, 2), n=st.integers(1, 10))
def test_accept_or_refuse(held, n):
    if held + n <= 2:
        assert order(held, n) == held + n
    else:
        assert order(held, n) == held
