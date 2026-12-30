"""H4 src/booking.py の reserve を1つずつ続けて呼んだとき、Y6（= T4）と Y10（= Z11B）を満たすか。

申し込みは1つの接続で順に処理する（同時の申し込みは test_h9 で調べる）。
入力の範囲は test_h3_capacity.py と同じ（価格は1〜1,000,000円）。
"""

import sys
from pathlib import Path

from hypothesis import example, given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import booking  # noqa: E402


# ---- 条件（fm-out/examples/test_conditions.py と同じ文） ----


def per_person_limit(held):
    """Y6（= T4）1人が予約した枚数の合計は2枚以下（要件3、解釈B）。"""
    return all(v <= 2 for v in held.values())


def z11b_ok(before, after, p, n):
    """Y10（= Z11B）その人の合計が2枚を超える申し込みは全部を断り、記録は変わらない（要件3、答え1、3、9）。"""
    return not (before.get(p, 0) + n > 2) or after == before


# ---- 例（examples/test_conditions.py と同じ値） ----


def test_y6_examples():
    assert per_person_limit({1: 2, 2: 1}) is True
    assert per_person_limit({1: 3}) is False


def test_y10_examples():
    assert z11b_ok({1: 2}, {1: 2}, 1, 1) is True
    assert z11b_ok({1: 2}, {1: 3}, 1, 1) is False
    assert z11b_ok({1: 1}, {1: 2}, 1, 2) is False
    assert z11b_ok({1: 2}, {1: 2, 2: 2}, 2, 2) is True


# ---- コードを呼ぶための道具（条件ではない） ----


def held_of(conn):
    rows = conn.execute(
        "SELECT member_id, SUM(quantity) FROM reservations GROUP BY member_id").fetchall()
    return {m: q for m, q in rows if q}


def try_reserve(conn, p, n, c):
    try:
        return booking.reserve(conn, p, n, c)
    except ValueError:  # 入力の誤り（設計）。記録が変わらないかは条件で調べる
        return None


requests = st.lists(
    st.tuples(st.integers(1, 4), st.integers(-1, 4), st.integers(-2, 1002)), max_size=12)


@settings(max_examples=300, deadline=None)
@given(cap=st.integers(1, 10), price=st.integers(min_value=1, max_value=1_000_000), reqs=requests)
@example(cap=4, price=1005, reqs=[(1, 2, 0), (1, 1, 0)])            # I2
@example(cap=4, price=1_000_000, reqs=[(1, 2, 0), (1, 1, 0)])       # 価格の上限
@example(cap=4, price=1005, reqs=[(1, 1, 0), (1, 1, 0)])            # 合計2枚（境界）
@example(cap=4, price=1005, reqs=[(1, 3, 0)])                       # B4
def test_per_person(cap, price, reqs):
    conn = booking.connect(":memory:")
    try:
        booking.set_up(conn, cap, price)
        for p, n, c in reqs:
            before = held_of(conn)
            try_reserve(conn, p, n, c)
            after = held_of(conn)
            assert per_person_limit(after)
            assert z11b_ok(before, after, p, n)
    finally:
        conn.close()
