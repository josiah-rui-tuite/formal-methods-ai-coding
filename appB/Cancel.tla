---- MODULE Cancel ----
VARIABLE state
Init == state = "reserved"
Cancel == state = "reserved" /\ state' = "cancelled"
Use == state = "reserved" /\ state' = "used"
Next == Cancel \/ Use
NoUseAfterCancel ==
  [][state = "cancelled" => state' = "cancelled"]_state
====
