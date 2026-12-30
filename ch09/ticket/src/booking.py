"""チケットの申し込みを受け付け、予約を SQLite に記録する。"""

import sqlite3
from dataclasses import dataclass

from pricing import MAX_COUPON, pay

TICKET_LIMIT = 2

SCHEMA = """
CREATE TABLE performance (
    capacity INTEGER NOT NULL,
    price INTEGER NOT NULL
);
CREATE TABLE reservations (
    id INTEGER PRIMARY KEY,
    member_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL,
    payment INTEGER NOT NULL
);
"""


@dataclass(frozen=True)
class Result:
    """申し込みの結果。断ったときは、payment が None になる。"""

    accepted: bool
    message: str
    payment: int | None = None


def connect(path: str) -> sqlite3.Connection:
    """データベースに接続する。接続は、スレッドごとに分ける。"""
    return sqlite3.connect(path)


def set_up(conn: sqlite3.Connection, capacity: int, price: int) -> None:
    """表を作り、公演の定員とチケット1枚の価格を登録する。"""
    if capacity < 1 or price < 1:
        raise ValueError("定員と価格は1以上にしてください")
    conn.executescript(SCHEMA)
    with conn:
        conn.execute("INSERT INTO performance VALUES (?, ?)", (capacity, price))


def remaining_seats(conn: sqlite3.Connection) -> int:
    """残席の数を返す。"""
    row = conn.execute(
        "SELECT capacity - (SELECT COALESCE(SUM(quantity), 0) FROM reservations) FROM performance"
    ).fetchone()
    return int(row[0])


def reserved_quantity(conn: sqlite3.Connection, member_id: int) -> int:
    """会員が予約した枚数の合計を返す。"""
    row = conn.execute(
        "SELECT COALESCE(SUM(quantity), 0) FROM reservations WHERE member_id = ?", (member_id,)
    ).fetchone()
    return int(row[0])


def reserve(conn: sqlite3.Connection, member_id: int, quantity: int, coupon: int = 0) -> Result:
    """申し込みを1件処理する。クーポンを使わないときは、coupon を0にする。"""
    if quantity < 1:
        raise ValueError("枚数は1以上にしてください")
    if not 0 <= coupon <= MAX_COUPON:
        raise ValueError("クーポンの額が範囲の外です")

    if quantity > TICKET_LIMIT:
        return Result(False, "購入できる枚数の上限を超えています")
    if remaining_seats(conn) < quantity:
        return Result(False, "残席が足りません")

    price = conn.execute("SELECT price FROM performance").fetchone()[0]
    payment = pay(price * quantity, coupon)
    with conn:
        conn.execute(
            "INSERT INTO reservations (member_id, quantity, payment) VALUES (?, ?, ?)",
            (member_id, quantity, payment),
        )
    return Result(True, "予約を確定しました", payment)
