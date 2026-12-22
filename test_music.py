"""Check the light show with a pretend stopwatch, without sleeping for a song."""

from datetime import datetime
from threading import Event
from unittest import TestCase
from unittest.mock import patch

from test_server import api, app
from music import MusicShow


class MusicTests(TestCase):
    def setUp(self):
        self.phone = api.test_client()
        self.addCleanup(app.all_off)

    def test_song_and_csv_match(self):
        show = MusicShow(app.lights)
        self.assertEqual(show.duration, 74)
        self.assertEqual(len(show.rows), 114)
        for row in show.rows:
            self.assertGreaterEqual(row.time, 0.25)
            self.assertEqual(len(row.values), 8)
        for index in range(8):
            self.assertEqual({row.values[index].state for row in show.rows}, {True, False})
        with self.phone.get("/static/music/jingle-bells.mp3") as audio:
            self.assertEqual(audio.status_code, 200)
            self.assertEqual(audio.mimetype, "audio/mpeg")

    def test_slow_relay_does_not_move_the_next_beat(self):
        app.set_light(8, True)
        stop = Event()
        with patch("music.monotonic", return_value=0) as clock:
            show = MusicShow(app.lights)
            times = []

            def wait(seconds):
                clock.return_value += seconds
                times.append(clock.return_value)
                if len(times) == 1:
                    clock.return_value += 0.1  # Imagine a slow first change.
                return False

            with patch.object(stop, "wait", side_effect=wait):
                show.run(app.lights_lock, stop)
            self.assertEqual(times[:3], [1.5, 2, 2.5])
            self.assertEqual(times[-1], 75.5)
            self.assertEqual([light.id for light in app.lights if light.state], [8])

    def test_join_stop_and_overrides(self):
        app.set_light(3, True)
        show = self.phone.post("/api/music/start").get_json()["music"]
        self.assertLess(show["elapsed"], 0)
        other = self.phone.post("/api/music/start").get_json()["music"]
        self.assertEqual(show["id"], other["id"])
        self.phone.post("/api/music/stop", json={"id": show["id"]})
        self.assertEqual([light.id for light in app.lights if light.state], [3])
        self.phone.post("/api/music/start")
        self.phone.post("/api/music/stop", json={"id": show["id"]})
        self.assertEqual(app.get_status()["playing"], "Jingle Bells")
        with patch.object(app, "evening", True):
            app.check_schedule(datetime(2026, 12, 24, 22, 30))
        self.assertIsNone(app.get_status()["music"])
        self.assertFalse(any(light.state for light in app.lights))
