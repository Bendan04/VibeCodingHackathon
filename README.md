# VibeCodingHackathon

For the second BCU hackathon of the year, the theme being vibe coding and the challange being smart care home monitoring.

URL For Application:

[bendan04.pythonanywhere.com](https://bendan04.pythonanywhere.com/)

## Run locally

```powershell
python -m pip install -r requirements.txt
python app.py
```

Open `http://127.0.0.1:5000/` for the monitoring dashboard. The application
accepts JSON telemetry with `POST /` (also available at `POST /telemetry`) and
provides the current state at `GET /api/telemetry`. It acknowledges heartbeat
messages without treating them as device data.

The receiver supports `state_snapshot`, `state_change` and `fall_detected`
messages from the Stage 1 brief. Repeated deliveries of the same possible-fall
report are shown only once. Telemetry is kept in process memory, so readings
are cleared when the application restarts.

For PythonAnywhere, install the packages from `requirements.txt` in the web
app's virtual environment and configure its WSGI file to import `app` from this
project's `app.py` (`from app import app as application`).

Conversation	Tool	Used for
Smart care home monitoring dashboard
Claude web or app	UI redesign and submission prep
