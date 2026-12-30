"""H7 受け付けてはならない申し込み（Y8、Y13、Y14 のどれかを満たさない）のとき、
src/booking.py の reserve が予約の記録を変えないか（Y12）。

入力の範囲は test_h3_capacity.py と同じ（価格は1〜1,000,000円）。
"""

import sys
from pathlib import Path

from hypothesis import example, given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import booking  # noqa: E402


# ---- 条件（fm-out/examples/test_conditions.py と同じ文） ----


def apply_allowed(held, cap, p, n):
    """Y8（= Z11B と Z12。Z10 の会員の確認は、設計の前提でシステムの外）申し込みを受け付けてよい。"""
    return 1 <= n <= 2 and held.get(p, 0) + n <= 2 and n <= cap - sum(held.values())


def rejected_unchanged(rows_before, rows_after):
    """Y12 断ったときと入力の誤りのときは、予約の記録が変わらない（確認の答え9、設計の入力の誤り）。"""
    return rows_before == rows_after


def coupon_input_ok(coupon):
    """Y13（= Z4、Z5 と設計）クーポンの額は、無し（0円）か1円以上1,000円以下（要件10、答え4）。"""
    return coupon == 0 or 1 <= coupon <= 1000


def quantity_input_ok(n):
    """Y14 設計の入力の範囲: 枚数は1以上の整数（範囲の外は入力の誤り）。"""
    return isinstance(n, int) and not isinstance(n, bool) and n >= 1


# ---- 例（examples/test_conditions.py と同じ値） ----


def test_y8_examples():
    assert apply_allowed({}, 3, 1, 2) is True
    assert apply_allowed({}, 3, 1, 3) is False
    assert apply_allowed({1: 2}, 3, 2, 2) is False
    assert apply_allowed({1: 2}, 3, 2, 1) is True
    assert apply_allowed({1: 2}, 4, 1, 1) is False
    assert apply_allowed({}, 3, 1, 0) is False


def test_y12_examples():
    rows = [(1, 1, 2, 1809)]
    assert rejected_unchanged(rows, list(rows)) is True
    assert rejected_unchanged(rows, rows + [(2, 2, 2, 1809)]) is False


def test_y13_examples():
    assert coupon_input_ok(0) is True
    assert coupon_input_ok(1) is True
    assert coupon_input_ok(1000) is True
    assert coupon_input_ok(1001) is False
    assert coupon_input_ok(-1) is False


def test_y14_examples():
    assert quantity_input_ok(1) is True
    assert quantity_input_ok(3) is True
    assert quantity_input_ok(0) is False
    assert quantity_input_ok(-1) is False


# ---- コードを呼ぶための道具（条件ではない） ----


def held_of(conn):
    rows = conn.execute(
        "SELECT member_id, SUM(quantity) FROM reservations GROUP BY member_id").fetchall()
    return {m: q for m, q in rows if q}


def rows_of(conn):
    return conn.execute(
        "SELECT id, member_id, quantity, payment FROM reservations ORDER BY id").fetchall()


def try_reserve(conn, p, n, c):
    try:
        return booking.reserve(conn, p, n, c)
    except ValueError:  # 入力の誤り（設計）。記録が変わらないかは条件で調べる
        return None


requests = st.lists(
    st.tuples(st.integers(1, 4), st.integers(-1, 4), st.integers(-2, 1002)), max_size=12)


@settings(max_examples=300, deadline=None)
@given(cap=st.integers(1, 10), price=st.integers(min_value=1, max_value=1_000_000), reqs=requests)
@example(cap=3, price=1005, reqs=[(1, 2, 0), (1, 1, 0)])            # I2
@example(cap=3, price=1_000_000, reqs=[(1, 2, 0), (2, 2, 0)])       # 価格の上限
@example(cap=3, price=1005, reqs=[(1, 2, 0), (2, 2, 0)])            # B9
@example(cap=3, price=1005, reqs=[(1, 3, 0), (1, 0, 0), (1, 1, 1001), (1, 1, -1)])  # B4、0枚、E13
def test_reject_unchanged(cap, price, reqs):
    conn = booking.connect(":memory:")
    try:
        booking.set_up(conn, cap, price)
        for p, n, c in reqs:
            before, rows_before = held_of(conn), rows_of(conn)
            try_reserve(conn, p, n, c)
            if not (quantity_input_ok(n) and coupon_input_ok(c)
                    and apply_allowed(before, cap, p, n)):
                assert rejected_unchanged(rows_before, rows_of(conn))
    finally:
        conn.close()
