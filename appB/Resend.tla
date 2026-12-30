---- MODULE Resend ----
EXTENDS Naturals, FiniteSets
VARIABLES accepted, reserved
Requests == {"r1", "r2"}
Init == accepted = {} /\ reserved = 0
Receive(r) == /\ reserved' = IF r \in accepted
                             THEN reserved
                             ELSE reserved + 1
              /\ accepted' = accepted \cup {r}
Next == \E r \in Requests : Receive(r)
ReservedOnce == reserved = Cardinality(accepted)
====
