import json
import os
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock
from uuid import uuid4

from flask import Blueprint, jsonify, request

notes_api = Blueprint("notes", __name__)
NOTES_FILE = Path(__file__).with_name("notes.json")
RESIDENT_IDS = ("resident-01", "resident-02", "resident-03")
lock = Lock()


def load_notes():
    if not NOTES_FILE.exists():
        return []
    return json.loads(NOTES_FILE.read_text(encoding="utf-8"))


def save_notes(notes):
    temporary = NOTES_FILE.with_suffix(".tmp")
    temporary.write_text(json.dumps(notes), encoding="utf-8")
    os.replace(temporary, NOTES_FILE)


@notes_api.get("/api/notes")
def get_notes():
    return jsonify(load_notes())


@notes_api.post("/api/notes")
def add_note():
    body = request.get_json(silent=True)
    if not isinstance(body, dict) or body.get("residentId") not in RESIDENT_IDS:
        return jsonify({"error": "unknown resident"}), 400
    author, text = body.get("author"), body.get("text")
    if not isinstance(author, str) or not 0 < len(author.strip()) <= 40:
        return jsonify({"error": "author must be 1 to 40 characters"}), 400
    if not isinstance(text, str) or not 0 < len(text.strip()) <= 500:
        return jsonify({"error": "text must be 1 to 500 characters"}), 400
    note = {
        "id": uuid4().hex,
        "residentId": body["residentId"],
        "author": author.strip(),
        "text": text.strip(),
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    with lock:
        save_notes([note] + load_notes())
    return jsonify(note), 201


@notes_api.delete("/api/notes/<note_id>")
def delete_note(note_id):
    with lock:
        notes = load_notes()
        remaining = [n for n in notes if n["id"] != note_id]
        if len(remaining) == len(notes):
            return jsonify({"error": "note not found"}), 404
        save_notes(remaining)
    return "", 204
