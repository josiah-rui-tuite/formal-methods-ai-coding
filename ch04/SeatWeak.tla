---- MODULE SeatWeak ----
\* 条件をわざと書き間違えた例（修正する前の設計。予約した人数を、定員ではなく申し込みの件数と比較している）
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
NoOverbooking == Booked <= NumGuests
====
