---- MODULE SeatFixedWeak ----
\* 条件をわざと書き間違えた例（修正した設計。予約した人数を、定員ではなく申し込みの件数と比較している）
EXTENDS Naturals, FiniteSets
CONSTANTS NumGuests, Seats
VARIABLE state
Guests == 1..NumGuests
Booked == Cardinality({g \in Guests : state[g] = "booked"})
Init == state = [g \in Guests |-> "start"]
Reserve(g) == /\ state[g] = "start" /\ Booked < Seats
              /\ state' = [state EXCEPT ![g] = "booked"]
Next == \E g \in Guests : Reserve(g)
NoOverbooking == Booked <= NumGuests
====
