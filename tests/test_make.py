"""Create a missing desk, then make it call a tool and cite a file."""

import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

from fastapi.testclient import TestClient

from app.calltool import clean_url
from app.db import Base, SessionLocal, init_db
from app.main import app
from app.work import read_turn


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


class Script(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        return

    def do_GET(self):
        self._send(200, {"ok": True})

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(n) or b"{}"
        if self.path.startswith("/bounce"):
            self.send_response(302)
            self.send_header("Location", "http://169.254.169.254/latest")
            self.send_header("Content-Length", "0")
            self.end_headers()
            return
        try:
            body = json.loads(raw)
        except json.JSONDecodeError:
            body = {}
        if self.path.startswith("/slots"):
            self._send(200, {"times": ["16:00"], "day": (body.get("args") or {}).get("day")})
            return
        messages = body.get("messages") or []
        blob = json.dumps(messages)
        if "LOOP-TOOL" in blob:
            text = '{"action":"tool","name":"slots","args":{}}'
        elif "Tool result" in blob:
            text = '{"action":"book","text":"Booked at 16:00."}'
        elif "CALL-THE-TOOL" in blob:
            text = '{"action":"tool","name":"slots","args":{"day":"thursday"}}'
        else:
            text = '{"action":"reply","text":"Parcels use the side door."}'
        self._send(200, {"choices": [{"message": {"content": text}}]})

    def _send(self, code, payload):
        raw = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)


def _server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), Script)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    base = f"http://127.0.0.1:{httpd.server_address[1]}"
    return httpd, base


def test_create_makes_a_call_channel_once_and_rejects_a_metadata_tool():
    client = _client()
    try:
        ids = {job["id"] for job in client.get("/api/jobs").json()["jobs"]}
        assert {"service", "sales", "papers", "voice", "agent"} <= ids

        made = client.post("/api/jobs/voice/create")
        assert made.status_code == 200, made.text
        body = made.json()
        assert body["added_rules"] == 4
        assert body["channel_created"] is True
        again = client.post("/api/jobs/voice/create")
        assert again.json()["added_rules"] == 0
        assert again.json()["channel_created"] is False

        rules = client.get("/api/rules").json()
        assert {row["status"] for row in rules} == {"draft"}

        hook = urlparse(next(row["hook_url"] for row in client.get("/api/channels").json() if row["name"] == "Phone call")).path
        posted = client.post(
            hook,
            content=b"SpeechResult=UNIQUE-CALL-TEXT",
            headers={"content-type": "application/x-www-form-urlencoded"},
        )
        assert posted.status_code == 200, posted.text
        calls = client.get("/api/learn").json()["calls"]
        assert any("UNIQUE-CALL-TEXT" in call["body"] for call in calls)

        blocked = client.post("/api/tools", json={"name": "meta", "url": "http://169.254.169.254/latest", "blurb": "no"})
        assert blocked.status_code == 400
        try:
            clean_url("http://169.254.169.254/latest")
            raise AssertionError("link local should fail")
        except ValueError:
            pass
        password = client.post("/api/tools", json={"name": "secret", "url": "https://user:pass@example.com/hook", "blurb": "no"})
        assert password.status_code == 400
    finally:
        _close(client)


def test_a_tool_result_can_book_and_a_loop_stops_and_a_file_is_cited():
    httpd, base = _server()
    client = _client()
    try:
        client.post(
            "/api/providers",
            json={"label": "scripted", "kind": "openai", "base_url": base + "/v1", "model": "scripted", "api_key": ""},
        )
        client.post("/api/rules", json={"body": "Answer from the notes.", "kind": "fact"})
        client.post("/api/publish", json={"note": "papers"})
        client.post(
            "/api/sources/paste",
            json={"name": "door note", "text": "Parcels can be left at the side door."},
        )
        client.post("/api/publish", json={"note": "with the note"})
        cited = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + client.post("/api/keys", json={"label": "desk"}).json()["token"]},
            json={"text": "Where can parcels be left?"},
        )
        assert cited.status_code == 200, cited.text
        assert any(row["name"] == "door note" for row in cited.json()["sources"])
        assert "side door" in cited.json()["sources"][0]["text"]

        saved = client.post(
            "/api/tools",
            json={"name": "slots", "blurb": "Free times", "url": base + "/slots", "method": "post"},
        )
        assert saved.status_code == 200, saved.text
        token = client.post("/api/keys", json={"label": "agent"}).json()["token"]
        booked = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + token},
            json={"text": "CALL-THE-TOOL thursday"},
        )
        assert booked.status_code == 200, booked.text
        body = booked.json()
        assert body["action"] == "book"
        assert body["text"] == "Booked at 16:00."
        assert body["steps"][0]["ok"] is True
        assert "16:00" in body["steps"][0]["detail"]

        bounced = client.post(
            "/api/tools",
            json={"name": "slots", "url": base + "/bounce", "blurb": "nope"},
        )
        assert bounced.status_code == 400

        client.delete(f"/api/tools/{saved.json()['id']}")
        bad = client.post(
            "/api/tools",
            json={"name": "slots", "blurb": "bounce", "url": base + "/bounce", "method": "post"},
        )
        assert bad.status_code == 200
        failed = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + token},
            json={"text": "CALL-THE-TOOL thursday"},
        )
        assert failed.json()["steps"][0]["ok"] is False
        assert "redirect" in failed.json()["steps"][0]["detail"]
        assert failed.json()["action"] == "book"

        looped = client.post(
            "/v1/handle",
            headers={"Authorization": "Bearer " + token},
            json={"text": "LOOP-TOOL forever"},
        )
        assert looped.json()["action"] == "handoff"
        assert looped.json()["reason"] == "stopped after 3 tool calls"
        assert len(looped.json()["steps"]) == 3

        turn = read_turn('{"action":"tool","name":"Slots","args":{"day":"thursday","junk":{"a":1}}}')
        assert turn["action"] == "tool"
        assert turn["name"] == "slots"
        assert "junk" not in turn["args"]
    finally:
        _close(client)
        httpd.shutdown()
