"""One shared game of Whack-a-Light, timed by the Pi."""

import random
from threading import Event
from time import monotonic
from uuid import uuid4

from lights import off, on


COUNTDOWN = 3
DEFAULT_SECONDS = 2
FEEDBACK_SECONDS = 0.7


class WhackGame:
    def __init__(self, lights, seconds=DEFAULT_SECONDS):
        # Easy gives us 3 seconds, Medium 2, Hard 1 and Ultra Hard half a second.
        # Keep this choice for all 16 turns, even if another phone joins.
        self.seconds = seconds

        # A fresh name for this game keeps a slow tap from a previous
        # game from landing on the same turn of the new one.
        self.id = uuid4().hex
        self.targets = []

        # Shuffle two packs of eight. Everyone gets two turns. Swap the
        # first two cards if the same light would come up twice in a row.
        for pack in range(2):
            cards = lights.copy()
            random.shuffle(cards)
            if self.targets and cards[0] == self.targets[-1]:
                cards[0], cards[1] = cards[1], cards[0]
            self.targets.extend(cards)

        self.turn = 0
        self.target = None
        self.results = []
        self.phase = "ready"
        self.deadline = monotonic() + COUNTDOWN
        self.answered = Event()

    def status(self):
        # Keep the answer on the Pi. Players have to look at the house!
        # Send the time left because the phone's clock might be different.
        return {
            "id": self.id,
            "phase": self.phase,
            "turn": self.turn,
            "total": len(self.targets),
            "seconds": self.seconds,
            "results": self.results.copy(),
            "score": self.results.count("hit"),
            "remaining": max(0, self.deadline - monotonic()),
        }

    def tap(self, turn, light_id):
        # The first tap wins the chance to answer, even with two phones.
        # A late answer must never count against the next decoration.
        if self.phase != "lit" or turn != self.turn or monotonic() >= self.deadline:
            return

        if light_id == self.target:
            self.phase = "hit"
        else:
            self.phase = "wrong"
        self.results.append(self.phase)
        self.answered.set()

    def run(self, lights_lock, stop):
        # The lock keeps the lights and scoreboard together. Always let
        # go before waiting so the phone can read the board or send a tap.
        if stop.wait(max(0, self.deadline - monotonic())):
            return

        for light in self.targets:
            with lights_lock:
                self.answered.clear()
                if stop.is_set():
                    return
                on(light)
                self.target = light.id
                self.turn += 1
                self.phase = "lit"
                # monotonic is a stopwatch. A clock correction won't add
                # or take away a child's time to answer.
                self.deadline = monotonic() + self.seconds

            # Give the relay a short minimum on time even for a fast tap.
            # A stop command can interrupt either wait.
            if not stop.wait(0.35):
                self.answered.wait(max(0, self.deadline - monotonic()))

            with lights_lock:
                off(light)
                if stop.is_set():
                    return
                if self.phase == "lit":
                    self.phase = "miss"
                    self.results.append("miss")
                self.deadline = monotonic() + FEEDBACK_SECONDS

            # Leave the result visible before the next light comes on.
            if stop.wait(FEEDBACK_SECONDS):
                return

        with lights_lock:
            self.phase = "finished"
            self.target = None
