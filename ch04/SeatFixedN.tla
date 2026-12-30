---- MODULE SeatFixedN ----
\* 修正した設計（残席の確認と予約の確定を、1つの操作にしている。申し込みの件数と定員は、設定ファイルで指定する）
EXTENDS Naturals, FiniteSets
CONSTANTS NumGuests, Seats
VARIABLE state
Guests == 1..NumGuests
Booked == Cardinality({g \in Guests : state[g] = "booked"})
Init == state = [g \in Guests |-> "start"]
Reserve(g) == /\ state[g] = "start" /\ Booked < Seats
              /\ state' = [state EXCEPT ![g] = "booked"]
Next == \E g \in Guests : Reserve(g)
NoOverbooking == Booked <= Seats
====
