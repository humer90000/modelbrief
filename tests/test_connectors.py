"""Calendar, sheets, and n8n are webhooks the owner already has."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from fastapi.testclient import TestClient

from app.db import Base, SessionLocal, init_db
from app.main import app

SEEN = []


def _wipe():
    init_db()
    db = SessionLocal()
    try:
        for table in reversed(Base.metadata.sorted_tables):
            db.execute(table.delete())
        db.commit()
    finally:
        db.close()


def _client():
    _wipe()
    client = TestClient(app)
    client.__enter__()
    res = client.post("/api/setup", json={"password": "correct horse"})
    assert res.status_code == 200, res.text
    return client


def _close(client):
    client.__exit__(None, None, None)
    _wipe()


class Hook(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) or b"{}"
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {}
        SEEN.append(body)
        if self.path.startswith("/bounce"):
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        out = json.dumps({"ok": True, "name": body.get("name"), "args": body.get("args")}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(out)))
        self.end_headers()
        self.wfile.write(out)


def test_calendar_sheets_and_n8n_call_the_saved_webhook():
    SEEN.clear()
    client = _client()
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Hook)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    try:
        listed = client.get("/api/connectors")
        assert listed.status_code == 200, listed.text
        ids = [row["id"] for row in listed.json()]
        assert ids == ["calendar", "stock", "sheets", "n8n", "zapier", "make"]
        assert all(row["tool_id"] is None for row in listed.json())
        assert client.post("/api/connectors/nope", json={"url": base + "/hook"}).status_code == 404
        assert client.post("/api/connectors/calendar/try").status_code == 400
        blocked = client.post("/api/connectors/calendar", json={"url": "http://169.254.169.254/latest"})
        assert blocked.status_code == 400
        secret = client.post("/api/connectors/sheets", json={"url": "https://user:pass@example.com/hook"})
        assert secret.status_code == 400

        saved = client.post("/api/connectors/calendar", json={"url": base + "/cal"})
        assert saved.status_code == 200, saved.text
        assert saved.json()["name"] == "calendar"
        again = client.post("/api/connectors/calendar", json={"url": base + "/cal2"})
        assert again.json()["id"] == saved.json()["id"]
        assert again.json()["url"].endswith("/cal2")
        assert len(client.get("/api/tools").json()) == 1

        called = client.post("/api/connectors/calendar/try")
        assert called.status_code == 200, called.text
        assert called.json()["ok"] is True
        assert SEEN[-1]["name"] == "calendar"
        assert SEEN[-1]["args"] == {"day": "thursday"}
        assert SEEN[-1]["text"] == "ping"

        sheet = client.post("/api/connectors/sheets", json={"url": base + "/sheet"})
        assert sheet.status_code == 200
        ping = client.post("/api/connectors/sheets/try")
        assert ping.status_code == 200, ping.text
        assert SEEN[-1]["name"] == "sheets"
        assert SEEN[-1]["args"] == {"values": ["ping"]}

        flow = client.post("/api/connectors/n8n", json={"url": base + "/flow"})
        assert flow.status_code == 200
        ran = client.post("/api/connectors/n8n/try")
        assert ran.status_code == 200, ran.text
        assert SEEN[-1]["name"] == "n8n"
        assert SEEN[-1]["args"] == {"event": "ping"}

        client.post("/api/connectors/zapier", json={"url": base + "/zap"})
        client.post("/api/connectors/make", json={"url": base + "/make"})
        assert client.post("/api/connectors/zapier/try").json()["ok"] is True
        assert client.post("/api/connectors/make/try").json()["ok"] is True
        assert {row["name"] for row in SEEN[-2:]} == {"zapier", "make"}

        names = {row["name"] for row in client.get("/api/tools").json()}
        assert names == {"calendar", "sheets", "n8n", "zapier", "make"}
        hooked = {row["id"]: row["url"] for row in client.get("/api/connectors").json()}
        assert hooked["n8n"].endswith("/flow")

        client.post("/api/connectors/n8n", json={"url": base + "/bounce"})
        failed = client.post("/api/connectors/n8n/try")
        assert failed.status_code == 400
        assert "redirect" in failed.text
    finally:
        httpd.shutdown()
        _close(client)
