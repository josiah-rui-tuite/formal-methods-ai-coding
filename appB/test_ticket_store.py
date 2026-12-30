from hypothesis import strategies as st
from hypothesis.stateful import (
    RuleBasedStateMachine,
    invariant,
    rule,
)


class TicketStore:
    def __init__(self):
        self.remaining = 3
        self.bought = 0

    def buy(self, n):
        if n <= self.remaining:
            self.remaining -= n
            self.bought += n

    def cancel(self):
        self.remaining += self.bought
        self.bought = 0


class TicketMachine(RuleBasedStateMachine):
    def __init__(self):
        super().__init__()
        self.store = TicketStore()

    @rule(n=st.integers(1, 3))
    def buy(self, n):
        self.store.buy(n)

    @rule()
    def cancel(self):
        self.store.cancel()

    @invariant()
    def remaining_in_capacity(self):
        assert 0 <= self.store.remaining <= 3


TestTicket = TicketMachine.TestCase
