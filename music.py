"""Play one Christmas song using the Pi's stopwatch and a matching CSV."""

from pathlib import Path
from time import monotonic
from uuid import uuid4

from lights import off, on
from sequences import read_sequence_file

SONG = Path(__file__).with_name("static") / "music" / "Jingle Bells.csv"


class MusicShow:
    def __init__(self, lights):
        self.id = uuid4().hex
        self.before = [(light, light.state) for light in lights]
        self.rows = read_sequence_file(SONG, lights).rows
        self.duration = sum(row.time for row in self.rows)
        # Leave time for the reply to reach the phone before the first note.
        self.start = monotonic() + 1.5

    def status(self):
        # Negative time means we are counting down. The phone and Pi
        # don't need to agree on the time of day.
        return {"id": self.id, "duration": self.duration, "elapsed": monotonic() - self.start}

    def switch(self, light, state):
        if light.state != state:
            if state:
                on(light)
            else:
                off(light)

    def restore(self):
        for light, state in self.before:
            self.switch(light, state)

    def run(self, lock, stop):
        with lock:
            for light, state in self.before:
                self.switch(light, False)

        # Each row has a fixed place in the song. If the Pi wakes up
        # late, skip expired rows instead of rushing through old flashes.
        cue = self.start
        for row in self.rows:
            if stop.wait(max(0, cue - monotonic())):
                return
            cue += row.time
            with lock:
                if monotonic() < cue:
                    for step in row.values:
                        self.switch(step.light, step.state)

        if not stop.wait(max(0, cue - monotonic())):
            with lock:
                self.restore()
