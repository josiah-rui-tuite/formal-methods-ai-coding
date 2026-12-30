---- MODULE Finish ----
VARIABLE state
Init == state = "pending"
Confirm == state = "pending" /\ state' = "confirmed"
Expire == state = "pending" /\ state' = "expired"
Next == Confirm \/ Expire
Spec == Init /\ [][Next]_state /\ WF_state(Next)
Finishes == <>(state \in {"confirmed", "expired"})
====
