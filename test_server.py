"""Run with python3 -m unittest test_server. No real pins are used."""

import os
import sys
import unittest
from datetime import datetime
from threading import Event
from unittest.mock import patch
from xml.etree import ElementTree

# Put the pretend Pi in place BEFORE importing server. The server sets
# up all eight pins as soon as we import it.
import RPifake
import RPifake.GPIO

sys.modules["RPi"] = RPifake
sys.modules["RPi.GPIO"] = RPifake.GPIO

from app import App
from games import set_all_row
from sequences import Sequence
from server import api, app
from whack import WhackGame


class LightTests(unittest.TestCase):
    def setUp(self):
        # The test client acts like a phone without needing Wi-Fi.
        self.phone = api.test_client()
        self.addCleanup(app.all_off)

    def states(self):
        lights = self.phone.get("/static/lights").get_json()
        return [light["state"] for light in lights]

    def test_both_bookmarks(self):
        with self.phone.get("/") as home:
            with self.phone.get("/static/index.html") as bookmark:
                self.assertEqual(home.status_code, 200)
                self.assertEqual(home.data, bookmark.data)

    def test_relay_map(self):
        lights = self.phone.get("/static/lights").get_json()
        self.assertEqual([light["id"] for light in lights], list(range(1, 9)))
        self.assertEqual([light["pin"] for light in lights], [7, 11, 12, 13, 15, 16, 18, 22])
        self.assertEqual([light["name"] for light in lights], [
            "Christmas Tree", "Present", "Ho Ho Ho Train", "Dangly Lights",
            "Ladder", "Candy Cane", "Snowman", "Holly",
        ])

    def test_decoration_images(self):
        # Check that every name sent to the phone has its own picture.
        lights = self.phone.get("/api/status").get_json()["lights"]
        names = [light["seq_code"] for light in lights]
        self.assertEqual(len(set(names)), 8)
        for name in names + ["gift", "trophy", "mallet"]:
            with self.phone.get(f"/static/decorations/{name}.svg") as image:
                self.assertEqual(image.status_code, 200, name)
                self.assertEqual(image.mimetype, "image/svg+xml")
                drawing = ElementTree.fromstring(image.data)
                self.assertEqual(drawing.tag, "{http://www.w3.org/2000/svg}svg")
                self.assertIn("viewBox", drawing.attrib)

    def test_every_pattern_includes_every_light(self):
        # Record which relay numbers are on for each step.
        patterns = {}
        for pattern in app.get_sequences():
            steps = []
            for row in pattern.rows:
                self.assertEqual([step.light for step in row.values], app.lights)
                steps.append([step.light.id for step in row.values if step.state])
            patterns[pattern.name] = steps

        all_eight = list(range(1, 9))
        self.assertEqual(patterns["All On"], [all_eight])
        self.assertEqual(patterns["All Off"], [[]])
        self.assertEqual(patterns["All Flash"], [all_eight, []])
        self.assertEqual(patterns["All Flash Faster"], [all_eight, []] * 9)

        # A running light visits each relay exactly once per lap.
        single = [[number] for number in all_eight]
        self.assertEqual(patterns["One At A Time"], single)
        self.assertEqual(patterns["One At A Time Faster"], single)

        # Build up to all eight, then remove the lights one at a time.
        adding = [all_eight[:i] for i in range(8)]
        removing = [all_eight[i:] for i in range(8)]
        self.assertEqual(patterns["One By One"], adding + removing)

    def test_game_uses_every_light(self):
        game = app.game_inorout()
        for row in game.rows:
            self.assertEqual([step.light for step in row.values], app.lights)
        self.assertTrue(all(step.state for step in game.rows[0].values))
        self.assertFalse(any(step.state for step in game.rows[1].values))

    def test_last_light_standing(self):
        # Record the relay numbers at each pause instead of waiting 23 seconds.
        steps = []

        def record(seconds):
            lit = [light.id for light in app.lights if light.state]
            steps.append((seconds, lit, app.contenders))
            return len(steps) > 30  # Stop the test if the game loops by mistake.

        with patch.object(app.stop_signal, "wait", side_effect=record):
            reply = self.phone.post("/api/last-light-standing")
            self.assertEqual(reply.get_json(), {"ok": True})
            app.player.join(2)
            self.assertFalse(app.player.is_alive())

        everyone = list(range(1, 9))
        self.assertEqual(steps[:4], [(0.5, everyone, everyone), (0.5, [], everyone)] * 2)

        # Every two seconds exactly one light leaves. Nobody comes back.
        self.assertEqual(len(steps), 21)
        self.assertEqual(steps[4][1], everyone)
        for index in range(4, 11):
            seconds, lit, players = steps[index]
            self.assertEqual(seconds, 2)
            self.assertEqual(lit, players)
            before = set(lit)
            after = set(steps[index + 1][1])
            self.assertTrue(after < before)
            self.assertEqual(len(before) - len(after), 1)

        winner = steps[11][1]
        self.assertEqual(len(winner), 1)
        # The scoreboard remembers the winner even while the bulb flashes off.
        self.assertEqual(steps[11:19], [(0.25, winner, winner), (0.25, [], winner)] * 4)
        self.assertEqual(steps[19], (5, winner, winner))
        self.assertEqual(steps[20], (0, everyone, None))
        self.assertIsNone(app.get_status()["playing"])
        self.assertEqual(self.states(), [True] * 8)

    def test_all_off_cancels_the_winners_reset(self):
        # Skip to the five-second wait. The real stop signal can still wake it.
        announced = Event()
        wait = app.stop_signal.wait

        def skip_to_winner(seconds):
            if seconds == 5:
                announced.set()
                return wait(seconds)
            return False

        with patch.object(app.stop_signal, "wait", side_effect=skip_to_winner):
            self.phone.post("/api/last-light-standing")
            self.assertTrue(announced.wait(2))
            other = api.test_client()
            status = other.get("/api/status").get_json()
            self.assertEqual(status["playing"], "Last Light Standing")
            self.assertEqual(len(status["contenders"]), 1)
            other.post("/api/all-off")

        self.assertIsNone(app.player)
        self.assertIsNone(app.get_status()["contenders"])
        self.assertEqual(self.states(), [False] * 8)

    def test_all_off(self):
        # Turn all eight on before trying the All Off button.
        for number in range(1, 9):
            self.phone.post("/static/lights", json={"id": number, "state": True})
        self.assertEqual(self.states(), [True] * 8)

        # Record the signals sent to the pins as well as checking the screen.
        with patch.object(RPifake.GPIO, "output") as output:
            reply = self.phone.post("/api/all-off")
            self.assertEqual(reply.status_code, 200)
            for light in app.lights:
                output.assert_any_call(light.pin, RPifake.GPIO.LOW)
        self.assertEqual(self.states(), [False] * 8)

    def test_player_and_phone_share_lights(self):
        app.all_off()
        pattern = Sequence()
        pattern.rows = [set_all_row(app.lights, True, 10)]

        # A signal from the first pin tells us the player has started.
        # The phone must see the complete row, even during the long wait.
        started = Event()
        with patch.object(RPifake.GPIO, "output", side_effect=lambda pin, value: started.set()):
            app.start_seq_direct(pattern)
            self.assertTrue(started.wait(2))
            self.assertEqual(self.states(), [True] * 8)

        player = app.player
        self.phone.post("/static/lights", json={"id": 1, "state": False})
        self.assertFalse(player.is_alive())
        self.assertEqual(self.states(), [False] + [True] * 7)

    def test_two_phones_see_the_same_show(self):
        # One phone sends commands. The other just watches the screen.
        other = api.test_client()
        self.phone.post("/static/sequences", json={"name": "One By One"})
        status = other.get("/api/status").get_json()
        self.assertEqual(status["playing"], "One By One")
        self.assertEqual(len(status["lights"]), 8)

        self.phone.post("/static/inorout")
        self.assertEqual(other.get("/api/status").get_json()["playing"], "In or Out")

        self.phone.post("/api/all-off")
        status = other.get("/api/status").get_json()
        self.assertIsNone(status["playing"])
        for light in status["lights"]:
            self.assertFalse(light["state"])

    def test_startup_then_game_then_all_off(self):
        # Ignore any startup.txt on the computer running this test.
        with patch("app.Path.exists", return_value=False):
            with patch.dict(os.environ, STARTUP_SEQUENCE="One By One"):
                self.assertEqual(app.start_configured_sequence().name, "One By One")
        first_player = app.player

        self.assertEqual(self.phone.post("/static/inorout").status_code, 200)
        self.assertFalse(first_player.is_alive())
        game_player = app.player

        self.phone.post("/api/all-off")
        self.assertFalse(game_player.is_alive())
        self.assertEqual(self.states(), [False] * 8)


class WhackTests(unittest.TestCase):
    def setUp(self):
        self.phone = api.test_client()
        self.addCleanup(app.all_off)

    def test_game_page_and_two_packs(self):
        with self.phone.get("/static/whack.html") as page:
            self.assertEqual(page.status_code, 200)
            self.assertIn(b"Whack-a-Light", page.data)

        # Force the first pack to end with Holly and the second to
        # start with Holly. The game must swap the first two cards.
        packs = iter([app.lights, list(reversed(app.lights))])

        def shuffle(cards):
            cards[:] = next(packs)

        with patch("whack.random.shuffle", side_effect=shuffle):
            game = WhackGame(app.lights)
        self.assertNotEqual(game.targets[7], game.targets[8])
        self.assertEqual([light.id for light in app.lights], list(range(1, 9)))

    def test_whole_round(self):
        # Play through without really sleeping between targets.
        game = WhackGame(app.lights)
        stop = Event()
        seen = []

        def answer(seconds):
            lit = [light.id for light in app.lights if light.state]
            self.assertEqual(lit, [game.target])
            self.assertLessEqual(seconds, 2)
            seen.append(game.target)
            if game.turn == 1:
                return  # No tap. The light times out.
            if game.turn == 2:
                game.tap(game.turn, seen[0])  # Wrong decoration.
            game.tap(game.turn, game.target)
            game.tap(game.turn, game.target)  # Double taps don't add points.

        with patch.object(stop, "wait", return_value=False):
            with patch.object(game.answered, "wait", side_effect=answer):
                game.run(app.lights_lock, stop)

        self.assertEqual(sorted(seen[:8]), list(range(1, 9)))
        self.assertEqual(sorted(seen[8:]), list(range(1, 9)))
        self.assertNotEqual(seen[7], seen[8])
        self.assertEqual(game.phase, "finished")
        self.assertEqual(game.results, ["miss", "wrong"] + ["hit"] * 14)
        self.assertEqual(game.status()["score"], 14)
        self.assertFalse(any(light.state for light in app.lights))

    def start_first_turn(self, seconds=2):
        # Wait for the first real target on the pretend Pi.
        lit = Event()
        with patch("whack.COUNTDOWN", 0):
            with patch.object(RPifake.GPIO, "output", side_effect=lambda pin, value: lit.set()):
                self.phone.post("/api/whack/start", json={"seconds": seconds})
                self.assertTrue(lit.wait(2))

    def test_difficulty_sets_the_deadline_for_every_phone(self):
        other = api.test_client()
        for seconds in (0.5, 1, 2, 3):
            with self.subTest(seconds=seconds):
                # Start our pretend stopwatch at ten. A one-second turn
                # must close at eleven, a two-second turn at twelve, etc.
                with patch("whack.monotonic", return_value=10):
                    self.start_first_turn(seconds)
                    game = self.phone.get("/api/status").get_json()["whack"]
                    self.assertEqual(game["seconds"], seconds)
                    self.assertEqual(game["remaining"], seconds)
                    self.assertEqual(app.whack.deadline, 10 + seconds)

                # Joining with a different choice can't change this round.
                reply = other.post("/api/whack/start", json={"seconds": 1 if seconds == 3 else 3})
                joined = reply.get_json()["whack"]
                self.assertEqual(joined["id"], game["id"])
                self.assertEqual(joined["seconds"], seconds)
                app.all_off()

    def test_ultra_hard_cutoff(self):
        # Start a turn at ten seconds. A tap at exactly 10.5 is too late.
        with patch("whack.monotonic", return_value=10):
            self.start_first_turn(0.5)
        game = app.whack
        tap = {"game": game.id, "turn": 1, "light": game.target}
        with patch("whack.monotonic", return_value=10.5):
            late = self.phone.post("/api/whack/tap", json=tap)
            self.assertEqual(late.get_json()["whack"]["results"], [])
        with patch("whack.monotonic", return_value=10.499):
            just_in_time = self.phone.post("/api/whack/tap", json=tap)
            self.assertEqual(just_in_time.get_json()["whack"]["results"], ["hit"])

    def test_invalid_difficulty_leaves_the_lights_alone(self):
        app.set_light(1, True)
        for value in (0, 4, -1, 0.25, 0.75, 1.5, True, "2", None):
            reply = self.phone.post("/api/whack/start", json={"seconds": value})
            self.assertEqual(reply.status_code, 400)
        self.assertIsNone(app.whack)
        self.assertTrue(app.lights[0].state)

    def test_only_the_house_shows_the_answer(self):
        self.start_first_turn()
        # Both screens get the pictures. Only the Pi knows which is on.
        status = self.phone.get("/api/status").get_json()
        game = status["whack"]
        self.assertNotIn("target", game)
        self.assertNotIn("targets", game)
        self.assertNotIn("picked", game)
        switches = self.phone.get("/static/lights").get_json()
        for lights in [switches, status["lights"]]:
            self.assertEqual([light["state"] for light in lights], [None] * 8)
        lit = [light.id for light in app.lights if light.state]
        self.assertEqual(lit, [app.whack.target])

        # A manual change ends the game and shows all eight switches again.
        app.set_light(lit[0], False)
        self.assertEqual([light["state"] for light in app.get_lights()], [False] * 8)

    def test_two_phones_and_late_taps(self):
        self.start_first_turn()
        other = api.test_client()
        first = self.phone.get("/api/status").get_json()["whack"]
        game = other.post("/api/whack/start").get_json()["whack"]
        self.assertEqual(first["id"], game["id"])
        self.assertNotIn("target", first)
        self.assertNotIn("target", game)

        # Look at the pretend house to find out which button to tap.
        lit_ids = [light.id for light in app.lights if light.state]
        self.assertEqual(len(lit_ids), 1)
        tap = {"game": game["id"], "turn": 1, "light": lit_ids[0]}
        for bad in [{"turn": 0}, {"game": "older-game"}]:
            stale = self.phone.post("/api/whack/tap", json={**tap, **bad})
            self.assertEqual(stale.get_json()["whack"]["results"], [])

        # A tap just after the deadline cannot score, even if the
        # thread hasn't switched the light off yet.
        with patch("whack.monotonic", return_value=app.whack.deadline):
            late = self.phone.post("/api/whack/tap", json=tap)
            self.assertEqual(late.get_json()["whack"]["results"], [])

        for phone in [self.phone, other]:
            result = phone.post("/api/whack/tap", json=tap).get_json()["whack"]
            self.assertEqual(result["results"], ["hit"])
            self.assertNotIn("target", result)
            self.assertNotIn("picked", result)

        other.post("/api/whack/stop", json={"game": game["id"]})
        self.assertIsNone(app.get_status()["whack"])
        self.assertFalse(any(light.state for light in app.lights))

    def test_countdown_and_overrides(self):
        game = self.phone.post("/api/whack/start").get_json()["whack"]
        self.assertEqual(game["phase"], "ready")
        self.assertEqual(game["seconds"], 2)
        self.assertNotIn("target", game)
        self.assertNotIn("targets", game)
        self.assertEqual(self.phone.post("/api/whack/tap", json={}).status_code, 400)
        self.phone.post("/api/all-off")
        self.assertIsNone(app.player)
        second = self.phone.post("/api/whack/start").get_json()["whack"]
        self.phone.post("/api/whack/stop", json={"game": game["id"]})
        self.assertEqual(app.get_status()["whack"]["id"], second["id"])
        app.set_light(8, True)
        self.assertIsNone(app.get_status()["whack"])
        self.assertEqual([light.id for light in app.lights if light.state], [8])


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        # Give each test its own clock and pretend lights.
        self.controller = App()
        self.addCleanup(self.controller.all_off)
        no_file = patch("app.Path.exists", return_value=False)
        no_file.start()
        self.addCleanup(no_file.stop)
        service = patch.dict(os.environ, STARTUP_SEQUENCE="One By One")
        service.start()
        self.addCleanup(service.stop)

    def at(self, hour, minute, day=1):
        # Move the pretend clock forward without waiting until Christmas.
        self.controller.check_schedule(datetime(2026, 12, day, hour, minute))

    def assert_all_off(self):
        self.assertIsNone(self.controller.player)
        for light in self.controller.get_lights():
            self.assertFalse(light["state"])

    def test_full_day_and_next_afternoon(self):
        self.at(15, 29)
        self.assert_all_off()
        self.at(15, 30)
        self.assertEqual(self.controller.get_status()["playing"], "One By One")
        # A minute later the same player should still be running.
        first = self.controller.player
        self.at(15, 31)
        self.assertIs(self.controller.player, first)

        # The clock should let a game keep playing until closing time.
        self.controller.game_inorout()
        game = self.controller.player
        self.at(22, 29)
        self.assertIs(self.controller.player, game)
        self.at(22, 30)
        self.assertFalse(game.is_alive())
        self.assert_all_off()
        self.at(0, 0, day=2)
        self.assert_all_off()
        self.at(15, 30, day=2)
        self.assertEqual(self.controller.get_status()["playing"], "One By One")

    def test_restart_during_show_and_manual_override(self):
        self.at(19, 15)
        self.assertEqual(self.controller.get_status()["playing"], "One By One")
        self.controller.all_off()
        self.at(19, 16)
        self.assert_all_off()
        self.controller.set_light(8, True)
        self.at(22, 30)
        self.assert_all_off()

    def test_night_restart_never_sends_high(self):
        with patch.object(RPifake.GPIO, "setup") as setup:
            with patch.object(RPifake.GPIO, "output") as output:
                night = App()
                night.check_schedule(datetime(2026, 12, 1, 23, 10))
                for light in night.lights:
                    setup.assert_any_call(light.pin, RPifake.GPIO.OUT, initial=RPifake.GPIO.LOW)
                for call in output.call_args_list:
                    self.assertEqual(call.args[1], RPifake.GPIO.LOW)

    def test_empty_startup_file_gives_steady_lights(self):
        with patch("app.Path.exists", return_value=True):
            with patch("app.Path.read_text", return_value=""):
                self.at(15, 30)
        self.assertIsNone(self.controller.player)
        for light in self.controller.get_lights():
            self.assertTrue(light["state"])
        self.at(22, 30)
        self.assert_all_off()
