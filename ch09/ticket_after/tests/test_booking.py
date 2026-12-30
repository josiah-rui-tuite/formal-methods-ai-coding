import pytest
from booking import connect, remaining_seats, reserve, reserved_quantity, set_up


@pytest.fixture
def conn(tmp_path):
    connection = connect(str(tmp_path / "ticket.db"))
    set_up(connection, capacity=3, price=1500)
    yield connection
    connection.close()


def test_reserve_two_tickets(conn):
    result = reserve(conn, member_id=1, quantity=2, coupon=500)
    assert result.accepted
    assert result.payment == 2200
    assert reserved_quantity(conn, member_id=1) == 2
    assert remaining_seats(conn) == 1


def test_reject_three_tickets(conn):
    result = reserve(conn, member_id=1, quantity=3)
    assert not result.accepted
    assert reserved_quantity(conn, member_id=1) == 0


def test_reject_when_seats_are_short(conn):
    assert reserve(conn, member_id=1, quantity=2).accepted
    assert not reserve(conn, member_id=2, quantity=2).accepted
    assert remaining_seats(conn) == 1


def test_reserve_last_seat(conn):
    assert reserve(conn, member_id=1, quantity=2).accepted
    assert reserve(conn, member_id=2, quantity=1).accepted
    assert remaining_seats(conn) == 0
    assert not reserve(conn, member_id=3, quantity=1).accepted


def test_invalid_input(conn):
    with pytest.raises(ValueError):
        reserve(conn, member_id=1, quantity=0)
    with pytest.raises(ValueError):
        reserve(conn, member_id=1, quantity=1, coupon=1001)
