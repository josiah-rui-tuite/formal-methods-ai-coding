---- MODULE TallyFixed ----
EXTENDS Naturals
VARIABLES count, step, seen
Staff == 1..2
Init == /\ count = 0
        /\ step = [s \in Staff |-> "start"]
        /\ seen = [s \in Staff |-> 0]
Open(s) == /\ step[s] = "start"
           /\ \A t \in Staff : step[t] # "opened"
           /\ seen' = [seen EXCEPT ![s] = count]
           /\ step' = [step EXCEPT ![s] = "opened"]
           /\ UNCHANGED count
Save(s) == /\ step[s] = "opened"
           /\ count' = seen[s] + 1
           /\ step' = [step EXCEPT ![s] = "saved"]
           /\ UNCHANGED seen
Next == \E s \in Staff : Open(s) \/ Save(s)
AllCounted == (\A s \in Staff : step[s] = "saved")
              => count = 2
====
