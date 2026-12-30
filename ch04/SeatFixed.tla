---- MODULE SeatFixed ----
\* 書籍の 4.5 で説明する修正した設計（残席の確認と予約の確定を、1つの操作にしている）
EXTENDS Naturals, FiniteSets
VARIABLE state
Guests == {"A", "B"}
Seats == 1
Booked == Cardinality({g \in Guests : state[g] = "booked"})
Init == state = [g \in Guests |-> "start"]
Reserve(g) == /\ state[g] = "start" /\ Booked < Seats
              /\ state' = [state EXCEPT ![g] = "booked"]
Next == \E g \in Guests : Reserve(g)
NoOverbooking == Booked <= Seats
====
