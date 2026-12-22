import os
from datetime import datetime, time
from pathlib import Path
from threading import Event, Lock, Thread
from time import sleep

from games import inorout, last_light_standing
from lights import load_lights, off, on, setup_gpio, setup_pins
from memory import Leaderboard, MemoryGame
from music import MusicShow
from sequences import Sequence, load_sequences
from whack import DEFAULT_SECONDS, WhackGame


# These are times on the Pi's own 24-hour clock.
LIGHTS_ON = time(15, 30)
LIGHTS_OFF = time(22, 30)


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
        self.whack = None
        self.memory = None
        self.music = None
        self.leaders = Leaderboard()
        self.contenders = None
        self.evening = None  # We haven't looked at the clock yet.

        # A lock lets one job take a turn. "with" gives the lock back
        # automatically, even when we return from inside the block.
        self.command_lock = Lock()  # Two phones might tap buttons at once.
        self.lights_lock = Lock()   # Read a whole row after it has finished.

    def start_schedule(self):
        # Check straight away, even if the Pi starts halfway through a show.
        self.check_schedule(datetime.now())
        Thread(target=self.watch_clock, daemon=True).start()

    def watch_clock(self):
        while True:
            now = datetime.now()
            try:
                self.check_schedule(now)
            except (OSError, RuntimeError) as error:
                # If a pin fails, keep the clock running and try again.
                print(f"Schedule could not switch the lights: {error}")

            # For example, at 15:29:45 sleep for 15 seconds.
            # The phone and player can keep working while we wait.
            sleep(60 - now.second)

    def check_schedule(self, now):
        # Include 15:30, but stop as soon as the clock reaches 22:30.
        evening = LIGHTS_ON <= now.time() < LIGHTS_OFF

        # Only act when we cross a boundary. If someone presses All Off
        # at 19:00, the clock mustn't turn the lights back on at 19:01.
        if evening == self.evening:
            return

        if evening:
            self.start_configured_sequence()
        else:
            self.all_off()
        self.evening = evening

    def start_configured_sequence(self):
        # A name in startup.txt wins over the name in the Pi's service.
        config = Path(__file__).with_name("startup.txt")
        name = os.environ.get("STARTUP_SEQUENCE", "One By One")
        try:
            if config.exists():
                name = config.read_text(encoding="utf-8").strip()
        except (OSError, UnicodeError) as error:
            # Keep the clock running so we can still switch off tonight.
            print(f"Could not read startup.txt. Using {name!r}. {error}")

        # Use exactly the same pattern as the Start button on the phone.
        if name:
            pattern = self.start_seq(name)
            if pattern is None:
                print(f"Startup sequence {name!r} missing or empty. Manual control available.")
            return pattern

        # An empty startup.txt requests steady lights without a pattern.
        with self.command_lock:
            self.stop_current_seq()
            with self.lights_lock:
                for light in self.lights:
                    on(light)

    def get_lights(self):
        # Take a snapshot, like a photo of the eight switches.
        # Copy the details so the next row can't change our answer.
        with self.lights_lock:
            return self.copy_lights()

    def copy_lights(self):
        snapshot = []
        game = self.whack or self.memory
        for light in self.lights:
            details = vars(light).copy()
            # Someone watching the switches on a second phone could see
            # the answer. Hide it in the copy we send to every screen.
            # The real light keeps its state so the game can switch it off.
            if game and game.phase != "finished":
                details["state"] = None
            snapshot.append(details)
        return snapshot

    def get_status(self):
        # Two phones can watch the same show. Tell both of them its name.
        # Wait for any button press to finish before taking the snapshot.
        with self.command_lock:
            playing = None
            if self.player is not None and self.player.is_alive():
                playing = self.pattern_name
            # Take both readings from the same row, even during a fast flash.
            with self.lights_lock:
                return {
                    "lights": self.copy_lights(),
                    "playing": playing,
                    "music": self.music.status() if self.music and playing else None,
                    "contenders": self.contenders,
                    "whack": self.whack.status() if self.whack else None,
                }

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
                # Visit all eight relays no matter which pattern was playing.
                for light in self.lights:
                    off(light)

    def start_music(self):
        with self.command_lock:
            # Another listener can join without restarting the house.
            if self.music and self.player.is_alive():
                return
            self.stop_current_seq()
            self.stop_signal.clear()
            self.music = MusicShow(self.lights)
            self.pattern_name = "Jingle Bells"
            self.player = Thread(target=self.music.run,
                                 args=(self.lights_lock, self.stop_signal),
                                 daemon=True)
            self.player.start()

    def stop_music(self, show_id):
        with self.command_lock:
            # Ignore a delayed Stop if someone has started another show.
            if self.music and self.music.id == show_id:
                show = self.music
                self.stop_current_seq()
                with self.lights_lock:
                    show.restore()

    def start_whack(self, seconds=DEFAULT_SECONDS):
        with self.command_lock:
            # A second phone joining a live round mustn't restart it.
            if self.whack and self.player.is_alive():
                return
            self.stop_current_seq()
            self.stop_signal.clear()
            with self.lights_lock:
                for light in self.lights:
                    if light.state:
                        off(light)
                self.whack = WhackGame(self.lights, seconds)

            self.pattern_name = "Whack-a-Light"
            self.player = Thread(target=self.whack.run,
                                 args=(self.lights_lock, self.stop_signal),
                                 daemon=True)
            self.player.start()

    def whack_tap(self, game_id, turn, light_id):
        with self.command_lock:
            if self.whack and self.whack.id == game_id:
                with self.lights_lock:
                    self.whack.tap(turn, light_id)

    def end_whack(self, game_id):
        # Don't stop a newer game or pattern if this message arrived late.
        with self.command_lock:
            if self.whack and self.whack.id == game_id:
                self.stop_current_seq()

    def memory_status(self, key):
        with self.command_lock:
            with self.lights_lock:
                return {
                    "game": self.memory.status(key) if self.memory else None,
                    "leaders": self.leaders.rows,
                    "warning": self.leaders.warning,
                    "lights": self.copy_lights(),
                }

    def join_memory(self, key, name, previous_id):
        # Only the first phone starts the countdown. All the others join
        # the same game, even if two Start requests arrive together.
        with self.command_lock:
            with self.lights_lock:
                if self.memory and self.memory.phase != "finished":
                    return self.memory.join(key, name)
                # Don't let a delayed Join start a game after a switch-off.
                if previous_id != (self.memory.id if self.memory else None):
                    return "That game has ended. Please try again."

            self.stop_current_seq()
            self.stop_signal.clear()
            with self.lights_lock:
                for light in self.lights:
                    if light.state:
                        off(light)
                self.memory = MemoryGame(self.lights, self.leaders)
                self.memory.join(key, name)
            self.pattern_name = "Christmas Light Memory"
            self.player = Thread(target=self.memory.run,
                                 args=(self.lights_lock, self.stop_signal),
                                 daemon=True)
            self.player.start()

    def memory_tap(self, key, game_id, round_number, index, light_id):
        with self.command_lock:
            if self.memory and self.memory.id == game_id:
                with self.lights_lock:
                    self.memory.tap(key, round_number, index, light_id)

    def game_inorout(self):
        # Every decoration joins the game. Each round picks one to go dark.
        game = inorout(self.lights, 50)
        return self.start_seq_direct(game)

    def game_last_light_standing(self):
        game = last_light_standing(self.lights)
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
        # At the bottom of the page, check whether we should repeat.
        while not self.stop_signal.is_set():
            for row in seq.rows:
                with self.lights_lock:
                    self.contenders = row.contenders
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

            # The last row of Last Light Standing has already reset the
            # lights. Stop here so we don't start a second game.
            if not seq.repeat:
                return

    def stop_current_seq(self):
        # The caller holds the command lock. The player only needs the
        # lights lock, so it can still finish its row while we wait here.
        if self.player is not None:
            self.stop_signal.set()  # Ask the player to stop.
            if self.whack:
                self.whack.answered.set()  # Wake a player waiting for a tap.
            if self.memory:
                self.memory.answered.set()  # Wake the whole group too.
            self.player.join()      # Wait until it really has stopped.
            self.whack = None
            self.memory = None
            self.music = None
            self.player = None
            self.contenders = None
