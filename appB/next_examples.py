from datetime import date

from hypothesis import given
from hypothesis import strategies as st


@st.composite
def bookings(draw):
    start = draw(st.integers(9, 17))
    end = draw(st.integers(start + 1, 18))
    return (start, end)


def overlap(a, b):
    return a[0] < b[1] and b[0] < a[1]


@given(a=bookings(), b=bookings())
def test_overlap_same_result(a, b):
    assert overlap(a, b) == overlap(b, a)


@given(a=bookings())
def test_booking_range(a):
    start, end = a
    assert 9 <= start < end <= 18


@given(day=st.dates(date(2026, 4, 1), date(2027, 3, 31)))
def test_dates(day):
    assert date(2026, 4, 1) <= day <= date(2027, 3, 31)


@given(n=st.one_of(st.none(), st.integers(1, 9)))
def test_none(n):
    assert n is None or 1 <= n <= 9


@given(n=st.integers(0, 100).map(lambda n: n * 10))
def test_map(n):
    assert n % 10 == 0 and 0 <= n <= 1000


@given(n=st.integers(1, 31).filter(lambda d: d != 15))
def test_filter(n):
    assert n != 15 and 1 <= n <= 31


@given(ids=st.lists(st.integers(1, 50), min_size=1, max_size=5, unique=True))
def test_unique(ids):
    assert 1 <= len(ids) <= 5 and len(set(ids)) == len(ids)
