---- MODULE Desk ----
EXTENDS Naturals, Sequences
VARIABLES queue, done
vars == <<queue, done>>
Requests == {[id |-> 1, urgent |-> FALSE],
             [id |-> 2, urgent |-> TRUE]}
Waiting == {queue[i] : i \in 1..Len(queue)}
Init == /\ queue = << >>
        /\ done = {}
Arrive(r) == /\ r \notin Waiting \cup done
             /\ queue' = Append(queue, r)
             /\ UNCHANGED done
Handle == /\ queue # << >>
          /\ LET first == Head(queue)
             IN  done' = done \cup {first}
          /\ queue' = Tail(queue)
Next == Handle \/ \E r \in Requests : Arrive(r)
Spec == Init /\ [][Next]_vars /\ WF_vars(Handle)
TypeOK == /\ queue \in Seq(Requests)
          /\ done \in SUBSET Requests
AllHandled ==
  \A r \in Requests : (r \in Waiting) ~> (r \in done)
====
