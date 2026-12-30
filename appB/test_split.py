from hypothesis import example, given, settings
from hypothesis import strategies as st


def split(total, people):
    share = total // people
    rest = total % people
    return [share + 1] * rest + [share] * (people - rest)


def test_example():
    assert split(3000, 3) == [1000, 1000, 1000]


totals = st.integers(0, 100_000)
counts = st.integers(1, 20)


@settings(max_examples=1000)
@given(total=totals, people=counts)
def test_count(total, people):
    assert len(split(total, people)) == people


@settings(max_examples=1000)
@given(total=totals, people=counts)
@example(total=1, people=2)
def test_sum(total, people):
    assert sum(split(total, people)) == total


@settings(max_examples=1000)
@given(total=totals, people=counts)
@example(total=2, people=3)
def test_difference(total, people):
    shares = split(total, people)
    assert max(shares) - min(shares) <= 1
