---- MODULE Ticket ----
EXTENDS Naturals
VARIABLE held
Person == 1..2
Init == held = [p \in Person |-> 0]
Buy(p, n) == /\ held[p] + n <= 2
             /\ held' = [held EXCEPT ![p] = held[p] + n]
Refuse(p, n) == /\ held[p] + n > 2
                /\ UNCHANGED held
Next == \E p \in Person, n \in 1..3 :
          Buy(p, n) \/ Refuse(p, n)
TotalLimit == \A p \in Person : held[p] <= 2
====
