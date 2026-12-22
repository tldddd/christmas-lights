"""Christmas Light Memory. The Pi keeps the secret order and the clock."""

import json
import random
from pathlib import Path
from threading import Event
from time import monotonic
from uuid import uuid4

from lights import off, on


JOIN_SECONDS = 5
SECONDS_PER_LIGHT = 2
FLASH_SECONDS = 0.65
GAP_SECONDS = 0.3
NEXT_ROUND_SECONDS = 1.4
FINALE_SECONDS = 0.35


class Leaderboard:
    """Keep one personal best per nickname, even after a Pi restart."""

    def __init__(self, path=None):
        self.path = path or Path.home() / ".christmas-lights-memory.json"
        self.rows = []
        self.warning = ""
        try:
            rows = json.loads(self.path.read_text(encoding="utf-8"))
            if not isinstance(rows, list):
                raise ValueError("Expected a list of scores")
            for row in rows:
                if not isinstance(row, dict) or not isinstance(row.get("name"), str):
                    raise ValueError("Missing nickname")
                if type(row.get("score")) is not int or row["score"] < 0:
                    raise ValueError("Bad score")
            self.rows = rows
        except FileNotFoundError:
            pass  # A brand new game has no scores yet.
        except (OSError, ValueError) as error:
            self.warning = "Could not read the saved high scores."
            print(self.warning, error)

    def record(self, players):
        # "Holly" and "holly" share a record. A lower score never replaces it.
        best = {row["name"].casefold(): row for row in self.rows}
        for player in players:
            key = player["name"].casefold()
            if key not in best or player["score"] > best[key]["score"]:
                best[key] = {"name": player["name"], "score": player["score"]}

        # Sort from highest to lowest. Tied scores stay in arrival order.
        rows = sorted(best.values(), key=lambda row: row["score"], reverse=True)[:10]
        if rows == self.rows and not self.warning:
            return
        self.rows = rows
        try:
            # Finish writing a new file before replacing the old one.
            # That way a power cut mid-write won't leave half a scoreboard.
            temp = self.path.with_suffix(".tmp")
            temp.write_text(json.dumps(rows, indent=2), encoding="utf-8")
            temp.replace(self.path)
            self.warning = ""
        except OSError as error:
            self.warning = "Scores are only saved until the Pi restarts."
            print(self.warning, error)


class MemoryGame:
    def __init__(self, lights, leaders):
        self.id = uuid4().hex
        self.lights = lights
        self.leaders = leaders
        self.players = {}  # One entry per browser, even if it reloads.
        self.sequence = []
        self.phase = "joining"
        self.deadline = monotonic() + JOIN_SECONDS
        self.answered = Event()

    def join(self, key, name):
        if key in self.players:
            return None
        if self.phase != "joining" or monotonic() >= self.deadline:
            return "Joining has closed. Watch this game and play the next one."
        for player in self.players.values():
            if player["name"].casefold() == name.casefold():
                return "That nickname is playing already. Choose another name."
        self.players[key] = {"name": name, "score": 0, "count": 0, "state": "playing"}
        return None

    def status(self, key):
        # Give each player their own progress. Never send the order, the
        # other phones' identifiers or which buttons anyone else tapped.
        players = []
        for other, player in self.players.items():
            players.append({
                "name": player["name"],
                "score": player["score"],
                "state": player["state"],
                "you": key == other,
            })
        return {
            "id": self.id,
            "phase": self.phase,
            "round": len(self.sequence),
            "remaining": max(0, self.deadline - monotonic()),
            "seconds": len(self.sequence) * SECONDS_PER_LIGHT,
            "count": self.players[key]["count"] if key in self.players else 0,
            "players": players,
        }

    def tap(self, key, round_number, index, light_id):
        # A delayed tap from another round or a duplicate Wi-Fi request
        # mustn't knock a player out. Check the number of taps so far too.
        if self.phase != "answer" or monotonic() >= self.deadline:
            return
        if key not in self.players or round_number != len(self.sequence):
            return
        player = self.players[key]
        if player["state"] != "playing" or index != player["count"]:
            return

        if light_id != self.sequence[index].id:
            player["state"] = "wrong"
        else:
            player["count"] += 1
            if player["count"] == len(self.sequence):
                player["state"] = "done"
                player["score"] += 1

        # Someone who finishes early waits for everyone else.
        if not any(p["state"] == "playing" for p in self.players.values()):
            self.answered.set()

    def add_light(self):
        choices = self.lights.copy()
        if self.sequence:
            # Two identical flashes in a row could look like one long flash.
            choices.remove(self.sequence[-1])
        self.sequence.append(random.choice(choices))

    def flash(self, bulbs, seconds, gap, lock, stop):
        # The same helper can light one decoration or the whole house.
        # Never hold the lock while waiting. Phones need it to read the game.
        with lock:
            if stop.is_set():
                return False
            for bulb in bulbs:
                on(bulb)
        stop.wait(seconds)
        with lock:
            for bulb in bulbs:
                off(bulb)
        return not stop.wait(gap)

    def run(self, lock, stop):
        # Manual controls and the daily schedule can interrupt every wait.
        if stop.wait(max(0, self.deadline - monotonic())):
            return
        while not stop.is_set():
            with lock:
                self.phase = "watch"
                self.add_light()
                for player in self.players.values():
                    if player["state"] == "done":
                        player["state"] = "playing"
                    player["count"] = 0

            # Replay the whole pattern from the beginning, including the
            # one new light. Nobody can enter an answer during playback.
            for light in self.sequence:
                if not self.flash([light], FLASH_SECONDS, GAP_SECONDS, lock, stop):
                    return

            with lock:
                # Clear last round's signal before checking Stop so a
                # switch-off can always wake us, even between these lines.
                self.answered.clear()
                if stop.is_set():
                    return
                self.phase = "answer"
                # One shared finish line. Four lights give everyone eight
                # seconds in total. A correct tap doesn't reset the clock.
                self.deadline = monotonic() + len(self.sequence) * SECONDS_PER_LIGHT
            self.answered.wait(max(0, self.deadline - monotonic()))

            with lock:
                if stop.is_set():
                    return
                for player in self.players.values():
                    if player["state"] == "playing":
                        player["state"] = "timeout"
                survivors = any(p["state"] == "done" for p in self.players.values())
                self.phase = "next" if survivors else "over"
                self.leaders.record(self.players.values())

            if not survivors:
                break
            if stop.wait(NEXT_ROUND_SECONDS):
                return

        # Show Game over as the house flashes three times, then leave it off.
        for flash in range(3):
            if not self.flash(self.lights, FINALE_SECONDS, FINALE_SECONDS, lock, stop):
                return
        with lock:
            self.phase = "finished"
