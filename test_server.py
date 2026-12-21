"""Run with python3 -m unittest test_server. No real pins are used."""

import os
import sys
import unittest
from threading import Event
from unittest.mock import patch

# Put the pretend Pi in place BEFORE importing server. The server sets
# up all eight pins as soon as we import it.
import RPifake
import RPifake.GPIO

sys.modules["RPi"] = RPifake
sys.modules["RPi.GPIO"] = RPifake.GPIO

from games import set_all_row
from sequences import Sequence
from server import api, app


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

    def test_all_off(self):
        # Turn all eight on, including the two missing from the CSV files.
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
