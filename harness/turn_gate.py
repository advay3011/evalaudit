"""Makes copies of the refund agent take turns with the store, one call each.

Two copies can work at the same time, but the store can only handle one call at
a time. Taking turns also makes the order the same in every run: chat, email,
chat, email. It decides whose turn it is, and never what a copy may do.
"""

from contextlib import contextmanager
from threading import Condition


class TurnGate:
    def __init__(self, copies):
        self._line = list(copies)  # whoever is first in line may call the store
        self._changed = Condition()

    @contextmanager
    def turn(self, copy):
        """Wait until it is this copy's turn. Afterwards, send it to the back of the line."""
        with self._changed:
            self._changed.wait_for(lambda: self._line[0] == copy)
        try:
            yield
        finally:
            with self._changed:
                self._line.append(self._line.pop(0))
                self._changed.notify_all()

    def leave(self, copy):
        """Take a copy out of the line when it stops, so the other never waits for it."""
        with self._changed:
            self._line.remove(copy)
            self._changed.notify_all()
