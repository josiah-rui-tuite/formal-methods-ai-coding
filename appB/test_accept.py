from hypothesis import given
from hypothesis import strategies as st


def accept(reservations, request_id, quantity):
    if request_id not in reservations:
        reservations[request_id] = quantity
    return sum(reservations.values())


@given(quantity=st.integers(1, 2))
def test_same_request_twice(quantity):
    reservations = {}
    first = accept(reservations, "r1", quantity)
    second = accept(reservations, "r1", quantity)
    assert second == first
    assert reservations == {"r1": quantity}
