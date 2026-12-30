---- MODULE SeatN ----
\* 誤った設計（残席の確認と予約の確定が、別の操作になっている。申し込みの件数と定員は、設定ファイルで指定する）
EXTENDS Naturals, FiniteSets
CONSTANTS NumGuests, Seats
VARIABLE state
Guests == 1..NumGuests
Booked == Cardinality({g \in Guests : state[g] = "booked"})
Init == state = [g \in Guests |-> "start"]
Check(g) == /\ state[g] = "start" /\ Booked < Seats
            /\ state' = [state EXCEPT ![g] = "checked"]
Confirm(g) == /\ state[g] = "checked"
              /\ state' = [state EXCEPT ![g] = "booked"]
Next == \E g \in Guests : Check(g) \/ Confirm(g)
NoOverbooking == Booked <= Seats
====
