import os
from pathlib import Path
from threading import Event, Lock, Thread

from games import inorout
from lights import load_lights, off, on, setup_gpio, setup_pins
from sequences import Sequence, load_sequences


class App:
    def __init__(self):
        # Python runs this once when we make our controller.
        # First tell the Pi which pins to use. Then read the CSV files.
        setup_gpio()
        self.lights = load_lights()
        setup_pins(self.lights)
        self.sequences = load_sequences(self.lights)

        # A thread lets Python work on two jobs at once. The phone can
        # ask questions while a helper plays a pattern in the background.
        # Both jobs use the SAME eight Light objects.
        self.player = None
        self.stop_signal = Event()
        self.pattern_name = None

        # A lock lets one job take a turn. "with" gives the lock back
        # automatically, even when we return from inside the block.
        self.command_lock = Lock()  # Two phones might tap buttons at once.
        self.lights_lock = Lock()   # Read a whole row after it has finished.

    def start_configured_sequence(self):
        # A name in startup.txt wins over the name in the Pi's service.
        # An empty file means we want to choose a pattern ourselves.
        config = Path(__file__).with_name("startup.txt")
        if config.exists():
            name = config.read_text(encoding="utf-8").strip()
        else:
            name = os.environ.get("STARTUP_SEQUENCE", "")

        if not name:
            return

        for seq in self.sequences:
            if seq.name == name and seq.rows:
                return self.start_seq_direct(seq)
        print(f"Startup sequence {name!r} missing or empty. Manual control available.")

    def get_lights(self):
        # Take a snapshot, like a photo of the eight switches.
        # Copy the details so the next row can't change our answer.
        with self.lights_lock:
            snapshot = []
            for light in self.lights:
                snapshot.append(vars(light).copy())
            return snapshot

    def get_status(self):
        # Two phones can watch the same show. Tell both of them its name.
        # Wait for any button press to finish before taking the snapshot.
        with self.command_lock:
            playing = None
            if self.player is not None and self.player.is_alive():
                playing = self.pattern_name
            return {"lights": self.get_lights(), "playing": playing}

    def get_sequences(self):
        return self.sequences

    def set_light(self, light_id, state):
        # Find the right light before stopping the show. A wrong number
        # should leave the show running.
        chosen = None
        for light in self.lights:
            if light.id == light_id:
                chosen = light
                break

        if chosen is None:
            return None

        with self.command_lock:
            self.stop_current_seq()
            with self.lights_lock:
                if state:
                    on(chosen)
                else:
                    off(chosen)
                return vars(chosen).copy()

    def all_off(self):
        # Stop the player FIRST. Otherwise its next row could turn a
        # light back on just after we switched it off!
        with self.command_lock:
            self.stop_current_seq()
            with self.lights_lock:
                # Visit every relay, even ones missing from the CSV files.
                for light in self.lights:
                    off(light)

    def game_inorout(self):
        # The game chooses from just these five decorations.
        lights_in_play = []
        for light in self.lights:
            if light.seq_code in ["cc", "ws", "hh", "li", "sm"]:
                lights_in_play.append(light)

        # The game makes its own rows. We can play them just like a CSV.
        game = inorout(lights_in_play, 50)
        return self.start_seq_direct(game)

    def start_seq(self, name):
        # Look for the file name that matches the button on the phone.
        for seq in self.sequences:
            if seq.name == name:
                return self.start_seq_direct(seq)
        return None

    def start_seq_direct(self, seq: Sequence):
        # Without rows our loop would spin forever with nothing to do.
        if not seq.rows:
            return None

        with self.command_lock:
            self.stop_current_seq()
            self.stop_signal.clear()

            # target is the job. args holds the things we give to the job.
            # daemon=True means the player cannot keep the server alive.
            self.pattern_name = seq.name
            self.player = Thread(target=self.run_sequence, args=(seq,), daemon=True)
            self.player.start()
            return seq

    def run_sequence(self, seq: Sequence):
        # Imagine reading a sheet of music. Play one row at a time.
        # At the bottom of the page, start again at the top.
        while not self.stop_signal.is_set():
            for row in seq.rows:
                with self.lights_lock:
                    for step in row.values:
                        # step.state is what the file asks for.
                        # step.light.state is what we last told the Pi to do.
                        if step.state == step.light.state:
                            continue
                        if step.state:
                            on(step.light)
                        else:
                            off(step.light)

                # Let go of the lights lock before waiting so the phone
                # can read the lights during a long pause. wait() wakes
                # up early and returns True if someone presses Stop.
                if self.stop_signal.wait(row.time):
                    return

    def stop_current_seq(self):
        # The caller holds the command lock. The player only needs the
        # lights lock, so it can still finish its row while we wait here.
        if self.player is not None:
            self.stop_signal.set()  # Ask the player to stop.
            self.player.join()      # Wait until it really has stopped.
            self.player = None
