import json

from flask import Flask, jsonify, request

from app import App
from whack import DEFAULT_SECONDS

# Flask listens for messages from the phone. Our App controls the lights.
api = Flask(__name__)
app = App()


# A route is an address the phone can visit. "/" is the front page.
# Flask still serves the same file at /static/index.html for old bookmarks.
@api.route("/")
def home():
    return api.send_static_file("index.html")


# GET asks a question. Here the question is "Which lights are on?"
# jsonify turns Python's answer into JSON, a format the browser understands.
@api.route("/static/lights", methods=["GET"])
def get_lights():
    return jsonify(app.get_lights())


# The new page asks for the lights and the pattern in one trip.
@api.route("/api/status")
def status():
    reply = jsonify(app.get_status())
    reply.headers["Cache-Control"] = "no-store"
    return reply


# POST asks us to do something. For example, this turns on the Christmas tree:
# {"id": 1, "state": true}
@api.route("/static/lights", methods=["POST"])
def set_light():
    data = request.get_json()
    if not isinstance(data, dict) or not isinstance(data.get("state"), bool):
        return jsonify(error="Choose true for on or false for off."), 400

    # Python treats True like the number 1. Only accept real relay numbers.
    if type(data.get("id")) is not int:
        return jsonify(error="Choose a relay number."), 400

    light = app.set_light(data["id"], data["state"])
    if light is None:
        return jsonify(error="Unknown light."), 404
    return jsonify(light)


# One tap sends one message. The Pi does all eight switches for us.
@api.route("/api/all-off", methods=["POST"])
def all_off():
    app.all_off()
    return jsonify(ok=True)


@api.route("/static/sequences", methods=["GET"])
def get_sequences():
    return jsonify(get_json(app.get_sequences()))


@api.route("/static/sequences", methods=["POST"])
def start_seq():
    data = request.get_json()
    if not isinstance(data, dict):
        return jsonify(error="Choose a sequence."), 400

    seq = app.start_seq(data.get("name"))
    if seq is None:
        return jsonify(error="Sequence missing or empty."), 404
    return jsonify(get_json(seq))


@api.route("/static/inorout", methods=["POST"])
def start_inorout():
    game = app.game_inorout()
    return jsonify(get_json(game))


@api.route("/api/last-light-standing", methods=["POST"])
def start_last_light_standing():
    # Keep the upcoming rows a surprise. Phones get just the current
    # players from /api/status as each light goes out.
    app.game_last_light_standing()
    return jsonify(ok=True)


@api.route("/api/music/start", methods=["POST"])
def start_music():
    app.start_music()
    return status()


@api.route("/api/music/stop", methods=["POST"])
def stop_music():
    data = request.get_json(silent=True)
    if not isinstance(data, dict) or not isinstance(data.get("id"), str):
        return jsonify(error="Choose a music show."), 400
    app.stop_music(data["id"])
    return status()


# Game commands return the same scoreboard as a normal status check.
# This lets the phone show the result without waiting for its next check.
@api.route("/api/whack/start", methods=["POST"])
def start_whack():
    # Older phones may still send an empty start message. Keep their
    # original two-second turns. Check new choices before stopping a show.
    data = request.get_json(silent=True) if request.get_data() else {}
    if not isinstance(data, dict):
        return jsonify(error="Choose a difficulty."), 400
    seconds = data.get("seconds", DEFAULT_SECONDS)
    if type(seconds) not in (int, float) or seconds not in (0.5, 1, 2, 3):
        return jsonify(error="Choose 0.5, 1, 2 or 3 seconds."), 400
    app.start_whack(seconds)
    return status()


@api.route("/api/whack/tap", methods=["POST"])
def whack_tap():
    data = request.get_json()
    if not isinstance(data, dict) or not isinstance(data.get("game"), str):
        return jsonify(error="Choose a game."), 400
    if type(data.get("turn")) is not int or type(data.get("light")) is not int:
        return jsonify(error="Choose a turn and a light."), 400
    if not 1 <= data["light"] <= len(app.lights):
        return jsonify(error="Unknown light."), 400
    app.whack_tap(data["game"], data["turn"], data["light"])
    return status()


@api.route("/api/whack/stop", methods=["POST"])
def end_whack():
    data = request.get_json()
    if not isinstance(data, dict) or not isinstance(data.get("game"), str):
        return jsonify(error="Choose a game."), 400
    app.end_whack(data["game"])
    return status()


# Each browser has a player number. Its nickname is for the leaderboard.
# A refresh can recover the same player without giving them a second try.
@api.route("/api/memory")
def memory_status():
    reply = jsonify(app.memory_status(request.headers.get("X-Player")))
    reply.headers["Cache-Control"] = "no-store"
    return reply


@api.route("/api/memory/join", methods=["POST"])
def join_memory():
    key = request.headers.get("X-Player")
    data = request.get_json(silent=True)
    if not key or len(key) > 64 or not isinstance(data, dict):
        return jsonify(error="Choose a player."), 400
    name = data.get("name")
    if not isinstance(name, str) or not 1 <= len(name.strip()) <= 16 or not name.isprintable():
        return jsonify(error="Choose a nickname of 1 to 16 characters."), 400
    error = app.join_memory(key, name.strip(), data.get("game"))
    if error:
        return jsonify(error=error), 409
    return memory_status()


@api.route("/api/memory/tap", methods=["POST"])
def memory_tap():
    key = request.headers.get("X-Player")
    data = request.get_json(silent=True)
    if not key or not isinstance(data, dict) or not isinstance(data.get("game"), str):
        return jsonify(error="Choose a player and game."), 400
    for field in ("round", "index", "light"):
        if type(data.get(field)) is not int:
            return jsonify(error="Choose a round, position and light."), 400
    if not 1 <= data["light"] <= len(app.lights):
        return jsonify(error="Unknown light."), 400
    app.memory_tap(key, data["game"], data["round"], data["index"], data["light"])
    return memory_status()


def get_json(obj):
    # A sequence contains rows, and each row contains steps and lights.
    # vars gives Python a dictionary of each object's details to send.
    return json.loads(json.dumps(obj, default=vars))


# Run these lines when we start server.py, but skip them during tests.
if __name__ == "__main__":
    app.start_schedule()
    api.run(host="0.0.0.0", port=5000)
