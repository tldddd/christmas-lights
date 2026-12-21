import json

from flask import Flask, jsonify, request

from app import App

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
    return jsonify(app.get_status())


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


def get_json(obj):
    # A sequence contains rows, and each row contains steps and lights.
    # vars gives Python a dictionary of each object's details to send.
    return json.loads(json.dumps(obj, default=vars))


# Run these lines when we start server.py, but skip them during tests.
if __name__ == "__main__":
    app.start_schedule()
    api.run(host="0.0.0.0", port=5000)
