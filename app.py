from datetime import datetime
from math import isfinite
from notes import notes_api
from flask import Flask, jsonify, render_template, request
from auth import init_auth

app = Flask(__name__)
app.register_blueprint(notes_api)
init_auth(app)

RESIDENTS = {
    "wearable-01": {"id": "resident-01", "name": "Alice Morgan", "room": "A"},
    "wearable-02": {"id": "resident-02", "name": "Daniel Reed", "room": "B"},
    "wearable-03": {"id": "resident-03", "name": "Priya Shah", "room": "C"},
}
DEVICE_STATES = {
    **{
        "{}-{}".format(room, device): {"open", "closed"}
        for room in "ABC"
        for device in ("door", "pillbox")
    },
    **{
        "{}-kettle".format(room): {"heating", "idle"}
        for room in "ABC"
    },
    **{
        "{}-bed".format(room): {"occupied", "unoccupied"}
        for room in "ABC"
    },
}


def new_telemetry():
    return {
        "residents": {
            details["id"]: {
                **details,
                "deviceId": device_id,
                "position": None,
                "lastUpdated": None,
            }
            for device_id, details in RESIDENTS.items()
        },
        "devices": {
            device_id: {"state": None, "lastUpdated": None}
            for device_id in DEVICE_STATES
        },
        "falls": [],
        "lastMessage": None,
    }


telemetry = new_telemetry()
seen_falls = set()


def valid_utc_time(value):
    if not isinstance(value, str) or not value.endswith("Z"):
        return False
    try:
        datetime.fromisoformat(value[:-1] + "+00:00")
    except ValueError:
        return False
    return True


def valid_position(position):
    if not isinstance(position, dict) or set(position) != {"x", "y"}:
        return False
    return all(
        isinstance(position[axis], (int, float))
        and not isinstance(position[axis], bool)
        and isfinite(position[axis])
        for axis in ("x", "y")
    )


def validate_room_reading(device_id, state):
    return (
        isinstance(device_id, str)
        and device_id in DEVICE_STATES
        and isinstance(state, str)
        and state in DEVICE_STATES[device_id]
    )


def error_response(message, status=400):
    return jsonify({"error": message}), status


def handle_snapshot(message):
    if not valid_utc_time(message.get("time")):
        return error_response("time must be a UTC timestamp ending in Z")
    readings = message.get("devices")
    if not isinstance(readings, list):
        return error_response("devices must be an array")

    normalized = []
    for reading in readings:
        if not isinstance(reading, dict):
            return error_response("each device reading must be an object")
        device_id = reading.get("deviceId")
        if isinstance(device_id, str) and device_id in RESIDENTS:
            position = reading.get("position")
            if not valid_position(position) or set(reading) != {"deviceId", "position"}:
                return error_response("wearable readings require a numeric x/y position")
            normalized.append(("resident", RESIDENTS[device_id]["id"], position))
        elif isinstance(device_id, str) and device_id in DEVICE_STATES:
            state = reading.get("state")
            if (
                not validate_room_reading(device_id, state)
                or set(reading) != {"deviceId", "state"}
            ):
                return error_response("room device reading has an invalid state")
            normalized.append(("device", device_id, state))
        else:
            return error_response("unknown deviceId")

    timestamp = message["time"]
    for kind, identifier, value in normalized:
        if kind == "resident":
            telemetry["residents"][identifier]["position"] = value
            telemetry["residents"][identifier]["lastUpdated"] = timestamp
        else:
            telemetry["devices"][identifier] = {
                "state": value,
                "lastUpdated": timestamp,
            }
    return None


def handle_state_change(message):
    device_id = message.get("deviceId")
    state = message.get("state")
    if not valid_utc_time(message.get("time")):
        return error_response("time must be a UTC timestamp ending in Z")
    if set(message) != {"type", "time", "deviceId", "state"}:
        return error_response("state_change requires type, time, deviceId and state")
    if not validate_room_reading(device_id, state):
        return error_response("unknown room device or invalid state")
    telemetry["devices"][device_id] = {
        "state": state,
        "lastUpdated": message["time"],
    }
    return None


def handle_fall(message):
    device_id = message.get("deviceId")
    if not valid_utc_time(message.get("time")) or not valid_utc_time(
        message.get("occurredAt")
    ):
        return error_response("time and occurredAt must be UTC timestamps ending in Z")
    if set(message) != {
        "type",
        "time",
        "deviceId",
        "occurredAt",
        "position",
    }:
        return error_response("fall_detected requires a device, occurredAt and position")
    if (
        not isinstance(device_id, str)
        or device_id not in RESIDENTS
        or not valid_position(message.get("position"))
    ):
        return error_response("fall_detected has an unknown wearable or invalid position")

    report_id = (device_id, message["occurredAt"])
    if report_id not in seen_falls:
        seen_falls.add(report_id)
        resident = RESIDENTS[device_id]
        telemetry["falls"].insert(
            0,
            {
                "residentId": resident["id"],
                "residentName": resident["name"],
                "deviceId": device_id,
                "occurredAt": message["occurredAt"],
                "receivedAt": message["time"],
                "position": message["position"],
            },
        )
        del telemetry["falls"][20:]
    return None


@app.get("/")
def index():
    return render_template("index.html")


@app.get("/api/telemetry")
def get_telemetry():
    return jsonify(telemetry)


@app.post("/")
@app.post("/telemetry")
def receive_telemetry():
    message = request.get_json(silent=True)
    if not isinstance(message, dict):
        return error_response("request body must be a JSON object")

    message_type = message.get("type")
    if message_type == "heartbeat":
        return jsonify({"status": "ok", "message": "heartbeat received"})
    if message_type == "state_snapshot":
        error = handle_snapshot(message)
    elif message_type == "state_change":
        error = handle_state_change(message)
    elif message_type == "fall_detected":
        error = handle_fall(message)
    else:
        return error_response("unsupported message type")

    if error:
        return error
    telemetry["lastMessage"] = {
        "type": message_type,
        "time": message.get("time"),
    }
    return jsonify({"status": "ok", "message": "telemetry received"})


if __name__ == "__main__":
    app.run(debug=True)
