"""Test the Christmas memory game with a pretend Pi and a temporary score file."""

import unittest
from datetime import datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep
from unittest.mock import patch

# test_server connects the pretend pins before Flask creates the controller.
from test_server import api, app
from memory import Leaderboard, MemoryGame


class MemoryTests(unittest.TestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "scores.json"
        scores = patch.object(app, "leaders", Leaderboard(self.path))
        scores.start()
        self.addCleanup(scores.stop)
        self.addCleanup(app.all_off)
        self.phone = api.test_client()
        self.first = {"X-Player": "first"}
        self.second = {"X-Player": "second"}

    def join(self, headers, name, game=None):
        return self.phone.post("/api/memory/join", headers=headers,
                               json={"name": name, "game": game})

    def test_names_and_countdown(self):
        app.set_light(1, True)
        for name in ("", "   ", "x" * 17, 42):
            self.assertEqual(self.join(self.first, name).status_code, 400)
        self.assertEqual(self.join({}, "Santa").status_code, 400)
        self.assertTrue(app.lights[0].state)

        first = self.join(self.first, " Holly ").get_json()["game"]
        self.assertEqual(first["phase"], "joining")
        self.assertTrue(4 < first["remaining"] <= 5)
        deadline = app.memory.deadline
        self.assertEqual(self.join(self.second, "holly").status_code, 409)
        second = self.join(self.second, "Rudolph").get_json()["game"]
        self.assertEqual(second["id"], first["id"])
        self.assertEqual(app.memory.deadline, deadline)
        self.assertEqual([p["you"] for p in second["players"]], [False, True])
        again = self.join(self.first, "Holly").get_json()["game"]
        self.assertEqual(len(again["players"]), 2)
        with patch("memory.monotonic", return_value=deadline):
            self.assertEqual(self.join({"X-Player": "late"}, "Elf").status_code, 409)
        app.all_off()
        self.assertEqual(self.join(self.second, "Elf", first["id"]).status_code, 409)
        self.assertIsNone(app.memory)

    def test_multiple_players_and_final_flashes(self):
        # Freeze the stopwatch and skip the pauses. Record each flash so we
        # can check the order the family would actually see on the house.
        game = MemoryGame(app.lights, app.leaders)
        game.join("A", "Alice")
        game.join("B", "Ben")
        game.join("C", "Chris")
        lights_seen = []
        stop = Event()

        def pause(seconds):
            lit = [light.id for light in app.lights if light.state]
            if lit:
                lights_seen.append(lit)
            if game.phase == "watch":
                game.tap("A", len(game.sequence), 0, 1)
                self.assertEqual(game.players["A"]["count"], 0)
            return False

        def play(seconds):
            pattern = [light.id for light in game.sequence]
            size = len(pattern)
            self.assertLessEqual(size, 3)
            self.assertEqual(seconds, 2 * size)
            self.assertFalse(any(light.state for light in app.lights))
            self.assertNotIn("sequence", game.status("A"))
            self.assertNotIn("target", game.status("A"))
            self.assertNotEqual(game.status("A")["players"], game.status("B")["players"])
            # A spectator, an old round and an out-of-order tap cannot score.
            game.tap("visitor", size, 0, pattern[0])
            game.tap("A", size - 1, 0, pattern[0])
            game.tap("A", size, 1, pattern[0])
            self.assertEqual(game.players["A"]["count"], 0)
            if size == 1:
                game.tap("A", 1, 0, pattern[0])
                self.assertFalse(game.answered.is_set())
                game.tap("B", 1, 0, pattern[0])
                game.tap("C", 1, 0, pattern[0] % 8 + 1)
                self.assertTrue(game.answered.is_set())
            elif size == 2:
                # Alice can use almost all four seconds on her first light.
                with patch("memory.monotonic", return_value=103.5):
                    game.tap("A", 2, 0, pattern[0])
                    game.tap("A", 2, 0, pattern[0])  # Duplicate message.
                    self.assertEqual(game.status("A")["remaining"], 0.5)
                    self.assertEqual(game.status("A")["count"], 1)
                    game.tap("A", 2, 1, pattern[1])
                    game.tap("C", 2, 0, pattern[0])  # Already out.
                self.assertFalse(game.answered.is_set())  # Ben still has time.
                with patch("memory.monotonic", return_value=104):
                    game.tap("B", 2, 0, pattern[0])  # Too late.
                    self.assertEqual(game.players["B"]["count"], 0)
            # In round three even Alice times out. No more players!

        with patch("memory.monotonic", return_value=100):
            with patch.object(stop, "wait", side_effect=pause):
                with patch.object(game.answered, "wait", side_effect=play):
                    game.run(app.lights_lock, stop)

        a, b, c = [[light.id] for light in game.sequence]
        self.assertNotEqual(a, b)
        self.assertNotEqual(b, c)
        self.assertEqual(lights_seen, [a, a, b, a, b, c] + [list(range(1, 9))] * 3)
        self.assertEqual(game.phase, "finished")
        self.assertEqual(game.players["C"]["state"], "wrong")
        self.assertEqual(game.players["B"]["state"], "timeout")
        self.assertFalse(any(light.state for light in app.lights))
        self.assertEqual([row["score"] for row in Leaderboard(self.path).rows], [2, 1, 0])

    def test_phone_refresh_and_scheduled_stop(self):
        # Shorten the pre-game wait but use the real game thread.
        with patch("memory.JOIN_SECONDS", 0.05):
            self.join(self.first, "Holly")
        end = monotonic() + 3
        while monotonic() < end and app.memory.phase != "answer":
            if app.memory.phase == "watch":
                self.assertTrue(all(light["state"] is None for light in app.get_lights()))
            sleep(0.01)
        self.assertEqual(app.memory.phase, "answer")
        self.assertEqual(self.join(self.second, "Late").status_code, 409)
        game_id = app.memory.id
        tap = {"game": game_id, "round": 1, "index": 0, "light": app.memory.sequence[0].id}
        for bad in ({"index": True}, {"light": 9}, {"round": "1"}):
            response = self.phone.post("/api/memory/tap", headers=self.first, json={**tap, **bad})
            self.assertEqual(response.status_code, 400)
        self.phone.post("/api/memory/tap", headers=self.first, json={**tap, "game": "old"})
        self.phone.post("/api/memory/tap", headers=self.second, json=tap)
        self.assertEqual(app.memory.players["first"]["score"], 0)
        self.phone.post("/api/memory/tap", headers=self.first, json=tap)
        status = self.phone.get("/api/memory", headers=self.first).get_json()
        self.assertEqual(status["game"]["players"][0]["score"], 1)
        self.assertTrue(status["game"]["players"][0]["you"])
        with patch.object(app, "evening", True):
            app.check_schedule(datetime(2025, 12, 20, 22, 30))
        self.assertIsNone(app.memory)
        self.assertIsNone(app.player)
        self.assertFalse(any(light.state for light in app.lights))

    def test_top_ten_survive_a_restart(self):
        app.leaders.record([{"name": "Player " + str(i), "score": i} for i in range(12)])
        app.leaders.record([{"name": "PLAYER 11", "score": 1}, {"name": "Player 4", "score": 15}])
        saved = Leaderboard(self.path)
        self.assertEqual(len(saved.rows), 10)
        self.assertEqual(saved.rows[0], {"name": "Player 4", "score": 15})
        self.assertEqual(saved.rows[1], {"name": "Player 11", "score": 11})
        self.assertEqual(len({row["name"].lower() for row in saved.rows}), 10)
