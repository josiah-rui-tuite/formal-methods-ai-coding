"""H6 受け付けてよい申し込み（Y8、Y13、Y14）を、src/booking.py の reserve が受け付け、
Y11（= ApplyB の held'）のとおりに記録し、記録した支払額が Y2（= D2、Z6〜Z9）を満たすか。

入力の範囲は test_h3_capacity.py と同じ（価格は1〜1,000,000円）。
"""

import sys
from pathlib import Path

from hypothesis import example, given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import booking  # noqa: E402


# ---- 条件（fm-out/examples/test_conditions.py と同じ文） ----


def discount_ok(total, d):
    """Y1（= D1）割引の額は、合計金額の10%の1円未満を切り捨てた額（要件7）。"""
    return d * 100 <= total * 10 < (d + 1) * 100


def pay_ok(price, n, coupon, d, pay):
    """Y2（= D2）支払額は、合計金額から割引の額とクーポンの額を引いた額。負なら0円（要件6、8、9）。"""
    t = price * n
    return (discount_ok(t, d)
            and (t - d - coupon < 0 or pay == t - d - coupon)
            and (t - d - coupon >= 0 or pay == 0))


def apply_allowed(held, cap, p, n):
    """Y8（= Z11B と Z12。Z10 の会員の確認は、設計の前提でシステムの外）申し込みを受け付けてよい。"""
    return 1 <= n <= 2 and held.get(p, 0) + n <= 2 and n <= cap - sum(held.values())


def accepted_ok(before, after, p, n):
    """Y11（= ApplyB の held'）受け付けたときは、その人の枚数だけが n 枚増える。"""
    want = dict(before)
    want[p] = before.get(p, 0) + n
    return {q: v for q, v in after.items() if v} == {q: v for q, v in want.items() if v}


def coupon_input_ok(coupon):
    """Y13（= Z4、Z5 と設計）クーポンの額は、無し（0円）か1円以上1,000円以下（要件10、答え4）。"""
    return coupon == 0 or 1 <= coupon <= 1000


def quantity_input_ok(n):
    """Y14 設計の入力の範囲: 枚数は1以上の整数（範囲の外は入力の誤り）。"""
    return isinstance(n, int) and not isinstance(n, bool) and n >= 1


# ---- 例（examples/test_conditions.py と同じ値） ----


def test_y2_examples():
    assert pay_ok(1005, 1, 0, 100, 905) is True
    assert pay_ok(1005, 2, 1000, 201, 809) is True
    assert pay_ok(1005, 2, 1000, 201, 1809) is False
    assert pay_ok(1005, 2, 1000, 201, 1010) is False
    assert pay_ok(1005, 2, 0, 201, 1809 - 1005) is False
    assert pay_ok(1005, 1, 1000, 100, 0) is True
    assert pay_ok(1005, 1, 1000, 100, -95) is False
    assert pay_ok(1005, 1, 1000, 100, 95) is False
    assert pay_ok(1005, 1, 905, 100, 0) is True
    assert pay_ok(1005, 1, 904, 100, 1) is True
    assert pay_ok(1005, 1, 0, 101, 904) is False


def test_y8_examples():
    assert apply_allowed({}, 3, 1, 2) is True
    assert apply_allowed({}, 3, 1, 3) is False
    assert apply_allowed({1: 2}, 3, 2, 2) is False
    assert apply_allowed({1: 2}, 3, 2, 1) is True
    assert apply_allowed({1: 2}, 4, 1, 1) is False
    assert apply_allowed({}, 3, 1, 0) is False


def test_y11_examples():
    assert accepted_ok({1: 2}, {1: 2, 2: 1}, 2, 1) is True
    assert accepted_ok({1: 2}, {1: 2}, 2, 1) is False
    assert accepted_ok({1: 2}, {1: 2, 2: 2}, 2, 1) is False
    assert accepted_ok({1: 2}, {1: 1, 2: 1}, 2, 1) is False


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
    except ValueError:  # 入力の誤り（設計）
        return None


requests = st.lists(
    st.tuples(st.integers(1, 4), st.integers(-1, 4), st.integers(-2, 1002)), max_size=12)


@settings(max_examples=300, deadline=None)
@given(cap=st.integers(1, 10), price=st.integers(min_value=1, max_value=1_000_000), reqs=requests)
@example(cap=3, price=1005, reqs=[(1, 2, 0), (2, 1, 0)])            # B8、B10
@example(cap=3, price=1_000_000, reqs=[(1, 2, 1000), (2, 1, 0)])    # 価格の上限
@example(cap=3, price=1005, reqs=[(1, 1, 1000)])                    # E8 支払額0円
@example(cap=3, price=1005, reqs=[(1, 2, 1000), (2, 1, 905)])       # E5、E11
@example(cap=3, price=1005, reqs=[(1, 1, 904), (2, 1, 1)])          # E12、E14
def test_accept(cap, price, reqs):
    conn = booking.connect(":memory:")
    try:
        booking.set_up(conn, cap, price)
        for p, n, c in reqs:
            before, rows_before = held_of(conn), rows_of(conn)
            try_reserve(conn, p, n, c)
            after, rows_after = held_of(conn), rows_of(conn)
            if quantity_input_ok(n) and coupon_input_ok(c) and apply_allowed(before, cap, p, n):
                assert accepted_ok(before, after, p, n)
                new_rows = [r for r in rows_after if r not in rows_before]
                assert len(new_rows) == 1
                payment = new_rows[0][3]
                assert pay_ok(price, n, c, (price * n * 10) // 100, payment)
    finally:
        conn.close()
