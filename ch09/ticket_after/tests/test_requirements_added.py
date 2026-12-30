"""要件と確認の答えから決めた、足りなかったテスト（fm-out/verify/test_h11_added_cases.py の A1〜A11）。

期待する結果は要件の文から求め、形式手法の検証（fm-out/04-result.md の作業18）で人が確認した値である。
"""

import pytest
from booking import connect, remaining_seats, reserve, reserved_quantity, set_up
from pricing import pay


@pytest.fixture
def conn(tmp_path):
    connection = connect(str(tmp_path / "ticket.db"))
    set_up(connection, capacity=4, price=1500)
    yield connection
    connection.close()


def rows_of(connection):
    return connection.execute(
        "SELECT id, member_id, quantity, payment FROM reservations ORDER BY id").fetchall()


# A1、A2 要件9: 引いた結果が0円を下回るときは0円（合計金額1000円、割引100円）


@pytest.mark.parametrize("coupon, expected", [(1000, 0), (900, 0), (899, 1)])
def test_payment_is_not_below_zero(coupon, expected):
    assert pay(1000, coupon) == expected


def test_reserve_records_zero_payment(tmp_path):
    connection = connect(str(tmp_path / "zero.db"))
    try:
        set_up(connection, capacity=3, price=1000)
        result = reserve(connection, member_id=1, quantity=1, coupon=1000)
        assert result.accepted
        assert result.payment == 0
        assert rows_of(connection)[0][3] == 0
    finally:
        connection.close()


# A3、A4 要件3: 1人の合計で2枚まで。超える申し込みは全部を断る


def test_two_then_one_is_rejected(conn):
    assert reserve(conn, member_id=1, quantity=2).accepted
    rows = rows_of(conn)
    assert not reserve(conn, member_id=1, quantity=1).accepted
    assert rows_of(conn) == rows
    assert reserved_quantity(conn, member_id=1) == 2
    assert remaining_seats(conn) == 2


def test_one_then_two_is_rejected_entirely(conn):
    assert reserve(conn, member_id=1, quantity=1).accepted
    rows = rows_of(conn)
    assert not reserve(conn, member_id=1, quantity=2).accepted
    assert rows_of(conn) == rows
    assert reserved_quantity(conn, member_id=1) == 1


def test_one_then_one_is_accepted(conn):
    assert reserve(conn, member_id=1, quantity=1).accepted
    assert reserve(conn, member_id=1, quantity=1).accepted
    assert reserved_quantity(conn, member_id=1) == 2
    assert reserve(conn, member_id=2, quantity=2).accepted


# A5 要件10: クーポンの額の境界（1円、1,000円）。価格1500円、1枚


@pytest.mark.parametrize("coupon, expected", [(1, 1349), (1000, 350)])
def test_coupon_bounds_are_accepted(conn, coupon, expected):
    result = reserve(conn, member_id=1, quantity=1, coupon=coupon)
    assert result.accepted
    assert result.payment == expected


# A6、A7 受け付けない入力は ValueError、ほかの断る申し込みは Result(False)。どちらも記録は変わらない


@pytest.mark.parametrize("quantity, coupon", [(0, 0), (-1, 0), (1, -1), (1, 1001)])
def test_invalid_input_raises_and_leaves_records_unchanged(conn, quantity, coupon):
    assert reserve(conn, member_id=1, quantity=1).accepted
    rows = rows_of(conn)
    with pytest.raises(ValueError):
        reserve(conn, member_id=2, quantity=quantity, coupon=coupon)
    assert rows_of(conn) == rows


def test_over_limit_is_rejected_and_leaves_records_unchanged(conn):
    assert reserve(conn, member_id=1, quantity=1).accepted
    rows = rows_of(conn)
    result = reserve(conn, member_id=2, quantity=3)
    assert result.accepted is False
    assert result.payment is None
    assert rows_of(conn) == rows


def test_seats_short_leaves_records_unchanged(conn):
    assert reserve(conn, member_id=1, quantity=2).accepted
    assert reserve(conn, member_id=2, quantity=1).accepted
    rows = rows_of(conn)
    assert not reserve(conn, member_id=3, quantity=2).accepted
    assert rows_of(conn) == rows


# A8、A9 要件6、7: 1枚の支払額。同じ会員の2回目の申し込みにも割引が付く


def test_discount_on_every_application(conn):
    first = reserve(conn, member_id=1, quantity=1)
    second = reserve(conn, member_id=1, quantity=1)
    assert first.payment == 1350
    assert second.payment == 1350


# A10 記録した支払額は、返した支払額と同じ


def test_recorded_payment_matches_result(conn):
    result = reserve(conn, member_id=1, quantity=2, coupon=500)
    assert result.payment == 2200
    assert [(m, q, p) for _, m, q, p in rows_of(conn)] == [(1, 2, 2200)]


# A11 要件3を、別々の接続で（スレッドごとに別の接続を使う）


def test_per_person_limit_across_connections(tmp_path):
    path = str(tmp_path / "shared.db")
    first = connect(path)
    second = connect(path)
    try:
        set_up(first, capacity=4, price=1500)
        assert reserve(first, member_id=1, quantity=2).accepted
        assert not reserve(second, member_id=1, quantity=1).accepted
        assert reserved_quantity(first, member_id=1) == 2
    finally:
        first.close()
        second.close()
