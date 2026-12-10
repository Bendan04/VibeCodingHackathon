import hmac
import json
import os
import secrets
from datetime import timedelta
from pathlib import Path

from flask import jsonify, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

HERE = Path(__file__).parent
USERS_FILE = HERE / "users.json"


def secret_key():
    path = HERE / "secret.key"
    if not path.exists():
        path.write_text(secrets.token_hex(32))
    return path.read_text()


def load_users():
    if not USERS_FILE.exists():
        return {}
    return json.loads(USERS_FILE.read_text(encoding="utf-8"))


def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


def sign_in(username, name):
    session.clear()
    session.permanent = True
    session.update(user=username, name=name)
    return redirect(url_for("index"))


def init_auth(app):
    app.secret_key = secret_key()
    app.config.update(
        SESSION_COOKIE_SAMESITE="Lax",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        SESSION_REFRESH_EACH_REQUEST=False,
    )
    app.jinja_env.globals["csrf_token"] = csrf_token

    @app.before_request
    def require_login():
        # Sensors post readings without signing in.
        if request.method == "POST" and request.path in ("/", "/telemetry"):
            return None
        if request.endpoint in ("login", "register", "static"):
            return None
        if "user" not in session:
            if request.path.startswith("/api/"):
                return jsonify({"error": "sign in required"}), 401
            return redirect(url_for("login"))
        # Sign each note with the account name, whatever the browser sent.
        if request.method == "POST" and request.path == "/api/notes":
            body = request.get_json(silent=True)
            if isinstance(body, dict):
                body["author"] = session["name"]
        return None

    def page(mode, error=None):
        return render_template("login.html", mode=mode, error=error), 400 if error else 200

    def form_expired():
        sent = request.form.get("csrf", "")
        return not hmac.compare_digest(sent.encode(), csrf_token().encode())

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if request.method == "GET":
            return page("login")
        if form_expired():
            return page("login", "The page expired. Try again.")
        username = request.form.get("username", "").strip().lower()
        user = load_users().get(username)
        if not user or not check_password_hash(user["password"], request.form.get("password", "")):
            return page("login", "Username or password is incorrect.")
        return sign_in(username, user["name"])

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if request.method == "GET":
            return page("register")
        if form_expired():
            return page("register", "The page expired. Try again.")
        form = request.form
        name = form.get("name", "").strip()
        username = form.get("username", "").strip().lower()
        password = form.get("password", "")
        code = os.environ.get("STAFF_CODE", "")
        if not code or not hmac.compare_digest(form.get("code", "").encode(), code.encode()):
            return page("register", "Staff code is incorrect. Ask your manager for it.")
        if not 0 < len(name) <= 40 or not 3 <= len(username) <= 30:
            return page("register", "Enter your name, and a username of 3 to 30 characters.")
        if len(password) < 8:
            return page("register", "Use a password of at least 8 characters.")
        users = load_users()
        if username in users:
            return page("register", "That username is taken.")
        users[username] = {"name": name, "password": generate_password_hash(password)}
        USERS_FILE.write_text(json.dumps(users), encoding="utf-8")
        return sign_in(username, name)

    @app.post("/logout")
    def logout():
        if not form_expired():
            session.clear()
        return redirect(url_for("login"))
