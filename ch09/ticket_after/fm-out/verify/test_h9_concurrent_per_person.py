"""H9 同時の申し込み: 同じ会員の2件の申し込みで、src/booking.py の reserve の途中に別の接続（別のスレッド）の申し込みが入っても、
Y6（= T4）を満たすか。

調べ方は test_h8_concurrent_capacity.py と同じ。入れる申し込みは、元の申し込みと同じ会員の申し込みにする
（作業7の後の確認の答え3「同じ人が2つ以上のスレッドで同時に申し込むことは起こり得る」）。
入力の範囲: 定員1〜6、価格は1〜1,000,000円（作業12の後の確認の答え3）、会員の番号1〜4、初めの行は0〜6件（枚数1〜2）、
2件の申し込みの枚数は1〜2、元の申し込みのクーポンの額は0〜1,000円、入れる申し込みはクーポン無し。
"""

import sqlite3
import sys
import tempfile
from pathlib import Path

from hypothesis import example, given, settings
from hypothesis import strategies as st

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

import booking  # noqa: E402


# ---- 条件（fm-out/examples/test_conditions.py と同じ文） ----


def per_person_limit(held):
    """Y6（= T4）1人が予約した枚数の合計は2枚以下（要件3、解釈B）。"""
    return all(v <= 2 for v in held.values())


def apply_allowed(held, cap, p, n):
    """Y8（= Z11B と Z12。Z10 の会員の確認は、設計の前提でシステムの外）申し込みを受け付けてよい。"""
    return 1 <= n <= 2 and held.get(p, 0) + n <= 2 and n <= cap - sum(held.values())


# ---- 例（examples/test_conditions.py と同じ値） ----


def test_y6_examples():
    assert per_person_limit({1: 2, 2: 1}) is True
    assert per_person_limit({1: 3}) is False


def test_y8_examples():
    assert apply_allowed({}, 3, 1, 2) is True
    assert apply_allowed({}, 3, 1, 3) is False
    assert apply_allowed({1: 2}, 3, 2, 2) is False
    assert apply_allowed({1: 2}, 3, 2, 1) is True
    assert apply_allowed({1: 2}, 4, 1, 1) is False
    assert apply_allowed({}, 3, 1, 0) is False


# ---- コードを呼ぶための道具（条件ではない） ----


def held_of(conn):
    rows = conn.execute(
        "SELECT member_id, SUM(quantity) FROM reservations GROUP BY member_id").fetchall()
    return {m: q for m, q in rows if q}


def try_reserve(conn, p, n, c):
    try:
        return booking.reserve(conn, p, n, c)
    except ValueError:  # 入力の誤り（設計）
        return None


class Interleave:
    """reserve が execute を呼ぶ直前の at 回目に、other を1回実行する接続の代わり。"""

    def __init__(self, conn, at, other):
        self.__dict__.update(_conn=conn, _at=at, _other=other, _calls=0)

    def execute(self, *args, **kwargs):
        if self._calls == self._at:
            self._other()
        self.__dict__["_calls"] += 1
        return self._conn.execute(*args, **kwargs)

    def __enter__(self):
        return self._conn.__enter__()

    def __exit__(self, *exc):
        return self._conn.__exit__(*exc)

    def __getattr__(self, name):
        return getattr(self._conn, name)

    def __setattr__(self, name, value):
        setattr(self._conn, name, value)


def initial_rows(cap, wanted):
    held, rows = {}, []
    for p, n in wanted:
        if apply_allowed(held, cap, p, n):
            held[p] = held.get(p, 0) + n
            rows.append((p, n))
    return rows


def run_pair(cap, price, init, main, other, at):
    """main を reserve で処理し、その途中に other を別の接続で処理した後の、人ごとの枚数を返す。"""
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        path = str(Path(folder) / "shop.db")
        conn = booking.connect(path)
        other_conn = sqlite3.connect(path, timeout=0)
        try:
            booking.set_up(conn, cap, price)
            with conn:
                conn.executemany(
                    "INSERT INTO reservations (member_id, quantity, payment) VALUES (?, ?, 0)",
                    initial_rows(cap, init))
            waiting = []

            def run_other():
                try:
                    try_reserve(other_conn, other[0], other[1], 0)
                except sqlite3.OperationalError:  # 排他で入れなかった。後でもう一度
                    waiting.append(other)

            try_reserve(Interleave(conn, at, run_other), *main)
            for p, n in waiting:
                try_reserve(other_conn, p, n, 0)
            return held_of(conn)
        finally:
            other_conn.close()
            conn.close()


people = st.integers(1, 4)
counts = st.integers(1, 2)
coupons = st.one_of(st.just(0), st.integers(min_value=1, max_value=1000))


@settings(max_examples=150, deadline=None)
@given(cap=st.integers(1, 6), price=st.integers(min_value=1, max_value=1_000_000),
       init=st.lists(st.tuples(people, counts), max_size=6),
       p=people, n=counts, coupon=coupons, n2=counts, at=st.integers(0, 6))
@example(cap=4, price=1005, init=[], p=1, n=1, coupon=0, n2=2, at=1)
@example(cap=4, price=1005, init=[], p=1, n=2, coupon=0, n2=2, at=0)
@example(cap=4, price=1_000_000, init=[], p=1, n=1, coupon=1000, n2=2, at=2)
def test_concurrent_per_person(cap, price, init, p, n, coupon, n2, at):
    assert per_person_limit(run_pair(cap, price, init, (p, n, coupon), (p, n2), at))
